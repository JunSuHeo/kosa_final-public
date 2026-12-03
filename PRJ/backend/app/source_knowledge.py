"""Optional commit-scoped Graphify and semantic search for Studio source snapshots."""

from collections import defaultdict
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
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
                "imports": 0.6, "imports_from": 0.6, "references": 0.5,
                # Added with the framework links, fixed before their only measurement.
                "mybatis_statement": 1.0, "view": 0.8}
OTHER_EDGE_WEIGHT = 0.3
HOP_DECAY = 0.5
MAX_MODULES = 10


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


def mapper_root(content):
    if "<!entity" in content.lower():
        return None
    try:
        root = ElementTree.fromstring(content.lstrip("\ufeff"))
    except (ElementTree.ParseError, ValueError):
        return None
    return root if root.tag == "mapper" else None


def add_framework_links(graph, files):
    """Static links Graphify cannot see; ambiguous names are left unlinked.

    - MyBatis statement id -> the one same-named method of the mapper interface already linked to the XML.
    - Spring MVC @Controller view name (`return "a/B"` or a static final String) -> the one JSP ending in /a/B.jsp.
    """
    nodes = graph["nodes"]
    links = []
    mapped = {edge[1]: nodes[edge[0]]["path"] for edge in graph["edges"] if edge[2] == "mybatis_mapper"}
    for xml_id, interface in mapped.items():
        root = mapper_root(files[nodes[xml_id]["path"]])
        if root is None:
            continue
        for statement in root:
            if statement.tag not in {"select", "insert", "update", "delete"} or not statement.get("id"):
                continue
            methods = [node_id for node_id, node in nodes.items()
                       if node["path"] == interface and node["name"] == "." + statement.get("id") + "()"]
            if len(methods) == 1:
                links.append([methods[0], xml_id, "mybatis_statement"])
    pages = [path for path in files if path.endswith(".jsp")]
    anchors = {}
    for node_id, node in nodes.items():
        anchors.setdefault(node["path"], node_id)
    for path, content in sorted(files.items()):
        if not path.endswith(".java") or path not in anchors or not re.search(r"^\s*@Controller\b", content, re.MULTILINE):
            continue
        views = re.findall(r'\breturn\s+"([\w./-]+)"\s*;|\bstatic\s+final\s+String\s+\w+\s*=\s*"([\w./-]+)"\s*;', content)
        for view in sorted({a or b for a, b in views}):
            targets = [page for page in pages if page == view + ".jsp" or page.endswith("/" + view + ".jsp")]
            if len(targets) != 1:
                continue
            node_id = "jsp:" + targets[0]
            nodes.setdefault(node_id, {"path": targets[0], "name": PurePosixPath(targets[0]).name, "kind": "file", "line": 1})
            links.append([anchors[path], node_id, "view"])
    # Explicit framework links go first, like the mapper links, for related_paths' capped edge order.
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
        # One worker keeps extraction in this process, so a timeout leaves no children behind.
        # Clustering is local graph community detection; GRAPHIFY_BACKEND=none keeps it free of LLM calls.
        run("extract", str(checkout), "--code-only", *([] if hybrid else ["--no-cluster"]), "--no-gitignore",
            "--max-workers", "1", "--out", str(root / "result"),
            stdout=subprocess.DEVNULL, timeout=60)
        with (root / "result/graphify-out/graph.json").open("rb") as output:
            data = output.read(MAX_GRAPH_BYTES + 1)
        if len(data) > MAX_GRAPH_BYTES:
            raise KnowledgeError("Graphify 결과가 분석 상한을 초과했습니다.")
        graph = parse_graph(json.loads(data), files)
        if not graph["nodes"]:
            raise KnowledgeError("분석 가능한 Graphify 그래프 노드가 없습니다.")
        add_mybatis_links(graph, files)
        if hybrid:
            add_framework_links(graph, files)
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


def vector_paths(c, snapshot_id, model, question):
    """Source paths ordered by their best chunk, with that chunk's character offset in the file."""
    vector, = embed(model, [question])
    with vector_query(c):
        hits = c.execute(
            "SELECT source_ref, ordinal FROM studio_source_knowledge_documents "
            "WHERE snapshot_id=%s AND kind='source' ORDER BY embedding <=> %s::vector, ordinal LIMIT %s",
            (snapshot_id, vector, VECTOR_HITS),
        ).fetchall()
        refs = list(dict.fromkeys(hit["source_ref"] for hit in hits))
        first = {row["source_ref"]: row["first"] for row in c.execute(
            "SELECT source_ref, min(ordinal) AS first FROM studio_source_knowledge_documents "
            "WHERE snapshot_id=%s AND kind='source' AND source_ref = ANY(%s) GROUP BY source_ref",
            (snapshot_id, refs),
        ).fetchall()}
    paths = {}
    for hit in hits:
        paths.setdefault(hit["source_ref"], (hit["ordinal"] - first[hit["source_ref"]]) * CHUNK_CHARS)
    return paths


def path_links(graph):
    links = defaultdict(dict)
    for start, end, kind in graph["edges"]:
        left, right = graph["nodes"][start]["path"], graph["nodes"][end]["path"]
        if left != right:
            weight = EDGE_WEIGHTS.get(kind, OTHER_EDGE_WEIGHT)
            links[left][right] = max(weight, links[left].get(right, 0))
            links[right][left] = max(weight, links[right].get(left, 0))
    return links


def expand(graph, seeds, hops=2):
    """Score paths within two hops of the seeds: edge weights multiply and each extra hop halves the score.

    Each seed contributes its strongest route to a path; contributions from different seeds add up."""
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
