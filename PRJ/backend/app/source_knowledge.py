"""Optional commit-scoped Gortex and semantic search for Studio source snapshots."""

from collections import defaultdict
from contextlib import contextmanager
import math
import os
from pathlib import Path, PurePosixPath
import subprocess
import tempfile
import time
from xml.etree import ElementTree

import httpx
from psycopg.types.json import Jsonb

from .config import settings

GORTEX_VERSION = "v0.64.12"
GRAPH_NS = "{http://graphml.graphdrawing.org/xmlns}"
MAX_GRAPH_BYTES = 16_000_000
MAX_HITS = 8


class KnowledgeError(RuntimeError):
    pass


def parse_graph(xml, files):
    root = ElementTree.fromstring(xml)
    nodes = {}
    for node in root.iter(GRAPH_NS + "node"):
        fields = {field.attrib["key"]: field.text or "" for field in node}
        path = fields.get("file_path", "").removeprefix("snapshot/")
        if path in files:
            nodes[node.attrib["id"]] = {
                "path": path, "name": fields.get("name", ""), "kind": fields.get("kind", ""),
                "line": int(fields.get("start_line") or 0),
            }
    edges = [
        [edge.attrib["source"], edge.attrib["target"], edge.findtext(f"{GRAPH_NS}data[@key='edge_kind']", "")]
        for edge in root.iter(GRAPH_NS + "edge")
        if edge.attrib["source"] in nodes and edge.attrib["target"] in nodes
    ]
    return {"nodes": nodes, "edges": edges}


def build_graph(files, binary):
    executable = Path(binary)
    if not executable.is_absolute():
        raise KnowledgeError("Gortex 실행 파일은 절대 경로여야 합니다.")
    with tempfile.TemporaryDirectory(prefix="studio-knowledge-") as work:
        root = Path(work).resolve()
        checkout = root / "snapshot"
        checkout.mkdir()
        for path, content in files.items():
            relative = PurePosixPath(path)
            # Ignore repository-supplied Gortex settings and other dot files.
            if relative.is_absolute() or any(part.startswith(".") for part in relative.parts):
                continue
            target = checkout.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        env = {
            "HOME": str(root), "TMPDIR": str(root), "PATH": os.defpath,
            "XDG_CONFIG_HOME": str(root / "config"), "XDG_DATA_HOME": str(root / "data"),
            "XDG_CACHE_HOME": str(root / "cache"), "DO_NOT_TRACK": "1",
            "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_ALLOW_PROTOCOL": "",
        }

        def run(*args, **options):
            return subprocess.run(
                [str(executable), *args], cwd=checkout, env=env, stdin=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, **options,
            )

        version = run("version", stdout=subprocess.PIPE, timeout=5, check=True).stdout.decode()
        if version.partition("\n")[0].split("+", 1)[0] != f"gortex {GORTEX_VERSION}":
            raise KnowledgeError("지원하는 Gortex 버전과 일치하지 않습니다.")
        with subprocess.Popen(
            [str(executable), "daemon", "start", "--tools", "readonly", "--embeddings=false",
             "--backend-path", str(root / "graph.sqlite")],
            cwd=checkout, env=env, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) as daemon:
            try:
                deadline = time.monotonic() + 10
                while run("daemon", "status", stdout=subprocess.DEVNULL, timeout=2).returncode:
                    if daemon.poll() is not None or time.monotonic() >= deadline:
                        raise KnowledgeError("Gortex 데몬을 시작할 수 없습니다.")
                    time.sleep(0.1)
                run("track", str(checkout), "--name", "snapshot", "--wait", "--wait-timeout", "30s",
                    stdout=subprocess.DEVNULL, timeout=35, check=True)
                with (root / "export.graphml").open("w+b") as output:
                    run("export", str(checkout), "--format", "graphml", "--no-synthetic",
                        stdout=output, timeout=30, check=True)
                    output.seek(0)
                    xml = output.read(MAX_GRAPH_BYTES + 1)
                if len(xml) > MAX_GRAPH_BYTES:
                    raise KnowledgeError("Gortex 결과가 분석 상한을 초과했습니다.")
                graph = parse_graph(xml, files)
                if not graph["nodes"]:
                    raise KnowledgeError("분석 가능한 Gortex 그래프 노드가 없습니다.")
                return graph
            finally:
                if daemon.poll() is None:
                    daemon.terminate()
                    try:
                        daemon.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        daemon.kill()
                        daemon.wait()


def documents(files, graph, history):
    symbols = defaultdict(list)
    for node in graph["nodes"].values():
        if node["kind"] != "file":
            symbols[node["path"]].append(node["name"])
    for path, content in files.items():
        prefix = f"{path}\n{' '.join(symbols[path][:40])}\n"
        # Keep full-file coverage within the existing snapshot byte budget.
        for start in range(0, len(content), 2000):
            yield "source", path, [path], prefix + content[start:start + 2000]
    for commit in history:
        yield "commit", commit["sha"], commit["paths"], commit["message"]


def embed(model, inputs, timeout=5):
    with httpx.Client(base_url=settings().source_embedding_url, timeout=timeout, trust_env=False) as client:
        response = client.post("/api/embed", json={"model": model, "input": inputs, "truncate": False})
        response.raise_for_status()
        vectors = response.json()["embeddings"]
    if len(vectors) != len(inputs) or not vectors:
        raise KnowledgeError("임베딩 응답 개수가 맞지 않습니다.")
    dimension = len(vectors[0])
    if not 0 < dimension <= 4096 or any(
        len(v) != dimension or not all(math.isfinite(x) and abs(x) < 1e10 for x in v) or not any(v)
        for v in vectors
    ):
        raise KnowledgeError("유효하지 않은 임베딩 응답입니다.")
    return ["[" + ",".join(str(float(x)) for x in vector) + "]" for vector in vectors]


@contextmanager
def vector_query(c):
    # Supabase commonly places the extension in extensions; local installs use public.
    with c.transaction():
        path = c.execute("SHOW search_path").fetchone()["search_path"]
        c.execute("SELECT set_config('search_path', 'public, extensions', true)")
        yield
        c.execute("SELECT set_config('search_path', %s, true)", (path,))


def save(c, snapshot_id, graph, files, history):
    model = settings().source_embedding_model
    rows = list(documents(files, graph, history))
    vectors = []
    deadline = time.monotonic() + 120
    for start in range(0, len(rows), 32):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise KnowledgeError("임베딩 작업이 시간 상한을 초과했습니다.")
        vectors.extend(embed(model, [row[3] for row in rows[start:start + 32]], min(30, remaining)))
    if len({v.count(",") for v in vectors}) > 1:
        raise KnowledgeError("임베딩 차원이 일치하지 않습니다.")
    with vector_query(c), c.cursor() as cursor:
        c.execute(
            "INSERT INTO studio_source_knowledge VALUES (%s,%s,%s,%s)",
            (snapshot_id, Jsonb(graph), GORTEX_VERSION, model),
        )
        cursor.executemany(
            "INSERT INTO studio_source_knowledge_documents VALUES (%s,%s,%s,%s,%s,%s,%s::vector)",
            [(snapshot_id, i, *row, vector) for i, (row, vector) in enumerate(zip(rows, vectors, strict=True))],
        )


def search(c, snapshot_id, question, *, include_history=False):
    with vector_query(c):
        index = c.execute(
            "SELECT graph, embedding_model FROM studio_source_knowledge WHERE snapshot_id=%s",
            (snapshot_id,),
        ).fetchone()
        if not index:
            raise KnowledgeError("저장된 지식 인덱스를 찾을 수 없습니다.")
        vector, = embed(index["embedding_model"], [question])
        # Filter by the already authorized snapshot before comparing vectors.
        hits = c.execute(
            "SELECT kind, source_ref, paths, body FROM studio_source_knowledge_documents "
            "WHERE snapshot_id=%s AND (%s OR kind='source') "
            "ORDER BY embedding <=> %s::vector, ordinal LIMIT %s",
            (snapshot_id, include_history, vector, MAX_HITS),
        ).fetchall()
    graph = index["graph"]
    paths = dict.fromkeys(path for hit in hits for path in hit["paths"])
    related = {}
    for start, end, kind in graph["edges"]:
        if kind == "defines":
            continue
        left, right = graph["nodes"][start]["path"], graph["nodes"][end]["path"]
        if left in paths and right not in paths:
            related[right] = None
        if right in paths and left not in paths:
            related[left] = None
    return hits, list(dict.fromkeys([*paths, *related]))[:16]
