"""Optional commit-scoped Graphify and semantic search for Studio source snapshots."""

from collections import Counter, defaultdict
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import threading
import tempfile
import time
from xml.etree import ElementTree

import httpx
from psycopg.types.json import Jsonb

from .config import settings

GRAPHIFY_VERSION = "graphify 0.9.124"
MAX_GRAPH_BYTES = 16_000_000
MAX_HITS = 8
CHUNK_CHARS = 2000
VECTOR_HITS = 40
# Fixed before evaluation, not fitted to the golden set: explicit links first, loose references last.
EDGE_WEIGHTS = {"mybatis_mapper": 1.0, "calls": 0.8, "implements": 0.8, "inherits": 0.8, "extends": 0.8,
                "imports": 0.6, "imports_from": 0.6, "references": 0.5}
OTHER_EDGE_WEIGHT = 0.3
HOP_DECAY = 0.5
MAX_MODULES = 10
MAX_GRAPH_FILES = 200


class KnowledgeError(RuntimeError):
    pass


def parse_graph(data, files):
    nodes = {}
    for node in data["nodes"]:
        path = node.get("source_file")
        if path in files:
            name = node["label"]
            line = re.fullmatch(r"L(\d+)", node.get("source_location") or "")
            nodes[node["id"]] = {
                "path": path, "name": name,
                "kind": "file" if name == PurePosixPath(path).name else node["file_type"],
                "line": int(line[1]) if line else 0,
            }
            if isinstance(node.get("community"), int):
                nodes[node["id"]]["community"] = node["community"]
    # Graphify writes networkx "links" when it clusters and "edges" with --no-cluster.
    edges = [
        [edge["source"], edge["target"], edge["relation"]]
        for edge in (data["edges"] if "edges" in data else data["links"])
        if edge["source"] in nodes and edge["target"] in nodes
    ]
    return {"nodes": nodes, "edges": edges}


def add_mybatis_links(graph, files):
    """Graphify skips XML, so link each mapper to the Java interface named by its namespace."""
    interfaces = defaultdict(list)
    for path, content in files.items():
        if path.endswith(".java"):
            package = re.search(r"^\s*package\s+([\w.]+)\s*;", content, re.MULTILINE)
            interfaces[(package[1] + "." if package else "") + PurePosixPath(path).stem].append(path)
    anchors = {}
    for node_id, node in graph["nodes"].items():
        anchors.setdefault(node["path"], node_id)
    links = []
    for path, content in files.items():
        if not path.endswith(".xml") or "<!entity" in content.lower():
            continue
        try:
            root = ElementTree.fromstring(content.lstrip("\ufeff"))
        except (ElementTree.ParseError, ValueError):
            continue
        targets = interfaces.get(root.get("namespace"), []) if root.tag == "mapper" else []
        if len(targets) != 1 or targets[0] not in anchors:
            continue
        node_id = "mybatis:" + path
        graph["nodes"][node_id] = {"path": path, "name": PurePosixPath(path).name, "kind": "file", "line": 1}
        links.append([anchors[targets[0]], node_id, "mybatis_mapper"])
    # related_paths() caps its result in edge order. Keep mappers ahead of ordinary references.
    graph["edges"] = links + graph["edges"]


def build_graph(files, binary, hybrid=False):
    executable = Path(binary)
    if not executable.is_absolute():
        raise KnowledgeError("Graphify 실행 파일은 절대 경로여야 합니다.")
    with tempfile.TemporaryDirectory(prefix="studio-knowledge-") as work:
        root = Path(work).resolve()
        checkout = root / "snapshot"
        checkout.mkdir()
        for path, content in files.items():
            relative = PurePosixPath(path)
            # Ignore repository-supplied Graphify settings and other dot files.
            if relative.is_absolute() or any(part.startswith(".") for part in relative.parts):
                continue
            target = checkout.joinpath(*relative.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        # Do not inherit API keys. Graphify can pick an LLM backend from the environment.
        env = {
            "HOME": str(root), "TMPDIR": str(root), "PATH": os.defpath,
            "XDG_CONFIG_HOME": str(root / "config"), "XDG_DATA_HOME": str(root / "data"),
            "XDG_CACHE_HOME": str(root / "cache"), "GRAPHIFY_BACKEND": "none",
        }

        def run(*args, **options):
            return subprocess.run(
                [str(executable), *args], cwd=root, env=env, stdin=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, check=True, **options,
            )

        version = run("--version", stdout=subprocess.PIPE, timeout=10).stdout.decode().strip()
        if version != GRAPHIFY_VERSION:
            raise KnowledgeError("지원하는 Graphify 버전과 일치하지 않습니다.")
        def read(path):
            with path.open("rb") as output:
                data = output.read(MAX_GRAPH_BYTES + 1)
            if len(data) > MAX_GRAPH_BYTES:
                raise KnowledgeError("Graphify 결과가 분석 상한을 초과했습니다.")
            return data

        # One worker keeps extraction in this process, so a timeout leaves no children behind.
        run("extract", str(checkout), "--code-only", "--no-cluster", "--no-gitignore",
            "--max-workers", "1", "--out", str(root / "result"),
            stdout=subprocess.DEVNULL, timeout=60)
        data = read(root / "result/graphify-out/graph.json")
        raw = json.loads(data)
        if hybrid:
            # Cluster a copy and keep only its communities: the stored edges stay in the unclustered order
            # that related_paths (knowledge search) caps by. GRAPHIFY_BACKEND=none and --no-label: no LLM calls.
            clustered = root / "clustered/graphify-out"
            clustered.mkdir(parents=True)
            (clustered / "graph.json").write_bytes(data)
            run("cluster-only", str(root / "clustered"), "--no-viz", "--no-label",
                stdout=subprocess.DEVNULL, timeout=60)
            communities = {node["id"]: node.get("community")
                           for node in json.loads(read(clustered / "graph.json"))["nodes"]}
            for node in raw["nodes"]:
                node["community"] = communities.get(node["id"])
        graph = parse_graph(raw, files)
        if not graph["nodes"]:
            raise KnowledgeError("분석 가능한 Graphify 그래프 노드가 없습니다.")
        add_mybatis_links(graph, files)
        return graph


def documents(files, graph, history):
    symbols = defaultdict(list)
    for node in graph["nodes"].values():
        if node["kind"] != "file":
            symbols[node["path"]].append(node["name"])
    for path, content in files.items():
        prefix = f"{path}\n{' '.join(symbols[path][:40])}\n"
        # Keep full-file coverage within the existing snapshot byte budget.
        for start in range(0, len(content), CHUNK_CHARS):
            yield "source", path, [path], prefix + content[start:start + CHUNK_CHARS]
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
            (snapshot_id, Jsonb(graph), GRAPHIFY_VERSION, model),
        )
        cursor.executemany(
            "INSERT INTO studio_source_knowledge_documents VALUES (%s,%s,%s,%s,%s,%s,%s::vector)",
            [(snapshot_id, i, *row, vector) for i, (row, vector) in enumerate(zip(rows, vectors, strict=True))],
        )


def search(c, snapshot_id, question):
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
            "WHERE snapshot_id=%s "
            "ORDER BY embedding <=> %s::vector, ordinal LIMIT %s",
            (snapshot_id, vector, MAX_HITS),
        ).fetchall()
    paths = list(dict.fromkeys(path for hit in hits for path in hit["paths"]))
    return hits, related_paths(index["graph"], paths)


def related_paths(graph, paths):
    seeds = set(paths)
    related = {}
    for start, end, kind in graph["edges"]:
        if kind == "defines":
            continue
        left, right = graph["nodes"][start]["path"], graph["nodes"][end]["path"]
        if left in seeds and right not in seeds:
            related[right] = None
        if right in seeds and left not in seeds:
            related[left] = None
    return [*paths, *related][:16]


def vector_paths(c, snapshot_id, vector, excluded_names=()):
    """Source paths ranked by their best chunk, with that chunk's character offset in the file.

    Files whose lower-case name is in excluded_names (rule files) are dropped before the cap."""
    with vector_query(c):
        rows = c.execute(
            "SELECT source_ref, ordinal - first AS chunk FROM ("
            " SELECT source_ref, ordinal, distance, min(ordinal) OVER (PARTITION BY source_ref) AS first,"
            " row_number() OVER (PARTITION BY source_ref ORDER BY distance, ordinal) AS best FROM ("
            "  SELECT source_ref, ordinal, embedding <=> %s::vector AS distance FROM studio_source_knowledge_documents"
            "  WHERE snapshot_id=%s AND kind='source' AND lower(regexp_replace(source_ref, '^.*/', '')) <> ALL(%s)"
            " ) scored"
            ") ranked WHERE best=1 ORDER BY distance, ordinal LIMIT %s",
            (vector, snapshot_id, sorted(excluded_names), VECTOR_HITS),
        ).fetchall()
    return {row["source_ref"]: row["chunk"] * CHUNK_CHARS for row in rows}


def path_links(graph):
    links = defaultdict(dict)
    for start, end, kind in graph["edges"]:
        left, right = graph["nodes"][start]["path"], graph["nodes"][end]["path"]
        if left != right:
            weight = EDGE_WEIGHTS.get(kind, OTHER_EDGE_WEIGHT)
            links[left][right] = max(weight, links[left].get(right, 0))
            links[right][left] = max(weight, links[right].get(left, 0))
    return links


def expand(graph, seeds, hops=2, links=None):
    """Score paths within two hops of the seeds: edge weights multiply and each extra hop halves the score.

    Each seed contributes its strongest route to a path; contributions from different seeds add up."""
    if links is None:
        links = path_links(graph)
    scores = defaultdict(float)
    for seed, weight in seeds.items():
        best, frontier = {}, {seed: weight}
        for hop in range(hops):
            reached = {}
            for path, value in frontier.items():
                for other, link in links.get(path, {}).items():
                    score = value * link * HOP_DECAY ** hop
                    if other != seed and score > max(reached.get(other, 0), best.get(other, 0)):
                        reached[other] = score
            best.update(reached)
            frontier = reached
        for path, score in best.items():
            scores[path] += score
    return dict(scores)


DERIVED = {}  # snapshot id -> (path_links, module_map); a stored graph is insert-only, so it never changes
MAX_DERIVED = 16
DERIVED_LOCK = threading.Lock()  # requests run in threads: lookup, store and eviction happen under it


def cached_derived(snapshot_id):
    with DERIVED_LOCK:
        return DERIVED.get(str(snapshot_id))


def derive(snapshot_id, graph):
    """path_links and module_map of a snapshot's graph, cached per process instead of rebuilt per request."""
    value = path_links(graph), module_map(graph)
    with DERIVED_LOCK:
        DERIVED[str(snapshot_id)] = value
        while len(DERIVED) > MAX_DERIVED:
            DERIVED.pop(next(iter(DERIVED)), None)
    return value


def module_map(graph):
    """Largest Graphify communities with their best-connected node as the representative."""
    degree = defaultdict(int)
    for start, end, _ in graph["edges"]:
        degree[start] += 1
        degree[end] += 1
    members = defaultdict(list)
    for node_id, node in graph["nodes"].items():
        if "community" in node:
            members[node["community"]].append(node_id)
    modules = []
    for ids in members.values():
        counts = defaultdict(int)
        for node_id in ids:
            counts[graph["nodes"][node_id]["path"]] += 1
        representative = graph["nodes"][min(ids, key=lambda node_id: (-degree[node_id], node_id))]
        modules.append({
            "name": representative["name"][:300], "path": representative["path"],
            "paths": sorted(counts, key=lambda path: (-counts[path], path))[:5], "files": len(counts),
            "size": len(ids),
        })
    modules.sort(key=lambda module: (-module["size"], module["path"], module["name"]))
    return [{k: v for k, v in module.items() if k != "size"} for module in modules[:MAX_MODULES]]


def file_graph(graph, limit=MAX_GRAPH_FILES):
    """File-level view of a stored graph: the best-connected files and the links between them."""
    files = defaultdict(lambda: {"symbols": 0, "communities": Counter(), "degree": 0})
    for node in graph["nodes"].values():
        entry = files[node["path"]]
        entry["symbols"] += node["kind"] != "file"
        if "community" in node:
            entry["communities"][node["community"]] += 1
    links = Counter()
    for start, end, relation in graph["edges"]:
        left, right = graph["nodes"][start]["path"], graph["nodes"][end]["path"]
        if left != right:
            files[left]["degree"] += 1
            files[right]["degree"] += 1
            links[left, right, relation] += 1
    kept = sorted(files, key=lambda path: (-files[path]["degree"], path))[:limit]
    keep = set(kept)
    return {
        "totals": {"nodes": len(graph["nodes"]), "edges": len(graph["edges"]), "files": len(files)},
        "files": [{
            "path": path, "symbols": files[path]["symbols"], "degree": files[path]["degree"],
            "community": min(files[path]["communities"].items(), key=lambda item: (-item[1], item[0]))[0]
            if files[path]["communities"] else None,
        } for path in kept],
        "links": [{"source": left, "target": right, "relation": relation, "count": count}
                  for (left, right, relation), count in sorted(links.items()) if left in keep and right in keep],
        "truncated": len(files) > limit,
    }
