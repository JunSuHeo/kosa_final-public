"""Integration check with an isolated pgvector database and a real Graphify binary."""

from contextlib import nullcontext
import json
import os
from pathlib import Path
import re
import threading
from uuid import uuid4

import httpx
import pytest

from app import generation, main, repositories, source_api, source_knowledge
from app.config import settings
from app.db import connect
from psycopg.types.json import Jsonb
from test_business_planning import setup_business
from test_source_planning import git, queue, register, repos, source_body


def test_graph_keeps_only_snapshot_files():
    graph = source_knowledge.parse_graph({
        "nodes": [
            {"id": "a", "label": "A.java", "file_type": "code", "source_file": "src/A.java", "source_location": "L1"},
            {"id": "run", "label": ".run()", "file_type": "code", "source_file": "src/A.java", "source_location": "L7"},
            {"id": "concept", "label": "Runner", "file_type": "concept", "source_file": "src/A.java"},
            {"id": "external", "label": "List", "file_type": "code", "source_file": ""},
        ],
        "edges": [
            {"source": "a", "target": "run", "relation": "method"},
            {"source": "run", "target": "external", "relation": "references"},
        ],
    }, {"src/A.java": ""})
    assert graph["nodes"] == {
        "a": {"path": "src/A.java", "name": "A.java", "kind": "file", "line": 1},
        "run": {"path": "src/A.java", "name": ".run()", "kind": "code", "line": 7},
        "concept": {"path": "src/A.java", "name": "Runner", "kind": "concept", "line": 0},
    }
    assert graph["edges"] == [["a", "run", "method"]]


def test_file_graph_keeps_best_connected_files_and_counts_links():
    node = lambda path, kind="code", **extra: {"path": path, "name": path, "kind": kind, "line": 1, **extra}
    graph = {
        "nodes": {
            "a": node("a.py", "file", community=1), "a1": node("a.py", community=2), "a2": node("a.py", community=2),
            "b": node("b.py", community=1), "c": node("c.py"), "d": node("d.py"),
        },
        "edges": [["a1", "b", "calls"], ["a2", "b", "calls"], ["a1", "a2", "calls"], ["b", "a", "imports"],
                  ["c", "a1", "calls"], ["d", "b", "calls"]],
    }
    view = source_knowledge.file_graph(graph, limit=3)
    assert view["totals"] == {"nodes": 6, "edges": 6, "files": 4}
    assert view["truncated"] is True
    # Ties on degree keep the alphabetically first file; d.py loses to c.py.
    assert view["files"] == [
        {"path": "a.py", "symbols": 2, "degree": 4, "community": 2},
        {"path": "b.py", "symbols": 1, "degree": 4, "community": 1},
        {"path": "c.py", "symbols": 1, "degree": 1, "community": None},
    ]
    assert view["links"] == [
        {"source": "a.py", "target": "b.py", "relation": "calls", "count": 2},
        {"source": "b.py", "target": "a.py", "relation": "imports", "count": 1},
        {"source": "c.py", "target": "a.py", "relation": "calls", "count": 1},
    ]
    assert source_knowledge.file_graph(graph)["truncated"] is False


def test_mybatis_mappers_link_to_their_java_interface():
    def mapper(namespace):
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE mapper PUBLIC "-//mybatis.org//DTD Mapper 3.0//EN" '
                f'"http://mybatis.org/dtd/mybatis-3-mapper.dtd">\n<mapper namespace="{namespace}"></mapper>')

    files = {
        "src/OrderMapper.java": "package com.example;\npublic interface OrderMapper {}",
        "a/SameMapper.java": "package com.example;\ninterface SameMapper {}",
        "b/SameMapper.java": "package com.example;\ninterface SameMapper {}",
        "xml/Order.xml": mapper("com.example.OrderMapper"),
        "xml/ambiguous.xml": mapper("com.example.SameMapper"),
        "xml/unknown.xml": mapper("com.example.MissingMapper"),
        "xml/broken.xml": "<mapper namespace=",
        "xml/entity.xml": '<!DOCTYPE mapper [<!ENTITY x "y">]><mapper namespace="com.example.OrderMapper"/>',
        "xml/log.xml": '<Configuration namespace="com.example.OrderMapper"/>',
    }
    paths = [path for path in files if path.endswith(".java")] + [f"src/User{i}.java" for i in range(20)]
    graph = {
        "nodes": {path: {"path": path, "name": path, "kind": "file", "line": 1} for path in paths},
        "edges": [[f"src/User{i}.java", "src/OrderMapper.java", "references"] for i in range(20)],
    }
    source_knowledge.add_mybatis_links(graph, files)
    assert [edge for edge in graph["edges"] if edge[2] == "mybatis_mapper"] == [
        ["src/OrderMapper.java", "mybatis:xml/Order.xml", "mybatis_mapper"]]
    assert {node["path"] for node in graph["nodes"].values() if node["path"].endswith(".xml")} == {"xml/Order.xml"}
    related = source_knowledge.related_paths(graph, ["src/OrderMapper.java"])
    assert len(related) == 16 and "xml/Order.xml" in related
    assert "src/OrderMapper.java" in source_knowledge.related_paths(graph, ["xml/Order.xml"])


def test_clustered_graph_keeps_communities():
    graph = source_knowledge.parse_graph({
        "nodes": [
            {"id": "a", "label": "A.java", "file_type": "code", "source_file": "A.java", "community": 2},
            {"id": "b", "label": "B.java", "file_type": "code", "source_file": "B.java", "community": 2},
        ],
        "links": [{"source": "a", "target": "b", "relation": "calls"}],
    }, {"A.java": "", "B.java": ""})
    assert graph["nodes"]["a"]["community"] == 2 and graph["edges"] == [["a", "b", "calls"]]


def graph_of(edges, communities=None):
    paths = {path for edge in edges for path in edge[:2]}
    nodes = {path: {"path": path, "name": path, "kind": "file", "line": 1} for path in paths}
    for path, community in (communities or {}).items():
        nodes[path]["community"] = community
    return {"nodes": nodes, "edges": [list(edge) for edge in edges]}


def test_test_files_are_recognised():
    tests = ["src/test/java/a/AppTest.java", "a/OrderIT.java", "backend/tests/x.py", "app/test_a.py", "pkg/a_test.go",
             "web/a.spec.ts", "web/a.test.tsx", "frontend/e2e/flow.ts"]
    production = ["src/main/java/a/Contest.java", "app/testing_tools.py", "web/spec_view.tsx", "latest.py"]
    assert all(repositories.is_test(path) for path in tests)
    assert not any(repositories.is_test(path) for path in production)


def test_two_hop_expansion_weights_edge_kinds_and_decays():
    graph = graph_of([("ctl", "svc", "calls"), ("svc", "mapper", "calls"), ("mapper", "xml", "mybatis_mapper"),
                      ("ctl", "dto", "references"), ("ctl", "util", "indexes")])
    scores = source_knowledge.expand(graph, {"ctl": 1.0})
    assert scores == pytest.approx({"svc": 0.8, "dto": 0.5, "util": 0.3, "mapper": 0.32})
    # Two seeds add up; the mapper XML is two hops from the service.
    both = source_knowledge.expand(graph, {"ctl": 1.0, "svc": 0.5})
    assert both["mapper"] == pytest.approx(0.32 + 0.4) and both["xml"] == pytest.approx(0.2)


def test_module_map_uses_best_connected_node():
    graph = graph_of([("a", "b", "calls"), ("a", "c", "calls"), ("d", "e", "calls")],
                     {"a": 1, "b": 1, "c": 1, "d": 2, "e": 2})
    assert source_knowledge.module_map(graph) == [
        {"name": "a", "path": "a", "paths": ["a", "b", "c"], "files": 3},
        {"name": "d", "path": "d", "paths": ["d", "e"], "files": 2},
    ]


def test_rrf_fuses_top_ranks_with_weights():
    assert repositories.fuse(["a", "b"], ["b", "c"]) == ["b", "a", "c"]
    assert repositories.fuse(["a"], ["b"], weights=[1, 0.5]) == ["a", "b"]
    tail = [f"x{i}" for i in range(repositories.RRF_DEPTH)] + ["late"]
    assert "late" not in repositories.fuse(tail)


def hybrid_snapshot():
    files = {
        "README.md": "order guide\n", "AGENTS.md": "rules\n", "package.json": "{}\n", "Makefile": "all:\n",
        "src/order.py": "\n".join(f"def order_{i}(): pass" for i in range(80)),
        "src/mapper.py": "def load(): pass\n", "src/other.py": "def other(): pass\n",
    }
    analysis = {"manifest": [{"path": p, "sha256": "0" * 64, "bytes": len(v)} for p, v in files.items()],
                "files": files, "excluded": {}, "knowledge_status": "ready"}
    source = {"id": "s", "name": "fixture", "repository": "fixture", "ref": "HEAD", "analysis_paths": []}
    snapshot = {"id": "snap", "commit_sha": "0" * 40, "analysis_version": "v", "analysis": analysis}
    return source, snapshot


class FakeConnection:
    """Answers the two index lookups planning_context makes."""

    def __init__(self, graph):
        self.graph = graph

    def transaction(self):
        return nullcontext()

    def execute(self, sql, *args):
        row = {"present": True} if "to_regclass" in sql else {"graph": self.graph, "embedding_model": "fixture"}
        return type("Result", (), {"fetchone": lambda _: row})()


def test_hybrid_planning_context_records_retrieval_and_rule_share(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", False)
    legacy = repositories.planning_context(source, snapshot, "order")
    assert legacy["retrieval"] == "keyword" and "modules" not in legacy
    assert [item["path"] for item in legacy["evidence"][:4]] == ["README.md", "AGENTS.md", "Makefile", "package.json"]

    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    keyword = repositories.planning_context(source, snapshot, "order")
    paths = [item["path"] for item in keyword["evidence"]]
    assert keyword["retrieval"] == "keyword" and paths[0] == "src/order.py"
    assert paths.count("src/order.py") == 3 and len(keyword["evidence"]) <= 40
    # At most three rule files, after the ranked evidence; README matched the request so it is kept.
    rules = [path for path in paths if path in {"README.md", "AGENTS.md", "package.json", "Makefile"}]
    assert len(rules) == 3 and "README.md" in rules and paths[-3:] == rules

    graph = graph_of([("src/order.py", "src/mapper.py", "calls")], {"src/order.py": 0, "src/mapper.py": 0})

    def offline(*args):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(source_knowledge, "embed", offline)
    fallback = repositories.planning_context(source, snapshot, "order", FakeConnection(graph))
    assert fallback["retrieval"] == "keyword_graph"
    assert fallback["modules"] == [{"name": "src/mapper.py", "path": "src/mapper.py",
                                    "paths": ["src/mapper.py", "src/order.py"], "files": 2}]
    assert [item["path"] for item in fallback["evidence"]][3] == "src/mapper.py"

    monkeypatch.setattr(source_knowledge, "embed", lambda model, inputs, timeout=5: ["[1,0]"])
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded=(): {"src/other.py": 0})
    hybrid = repositories.planning_context(source, snapshot, "order", FakeConnection(graph))
    assert hybrid["retrieval"] == "hybrid" and "src/other.py" in [item["path"] for item in hybrid["evidence"][:6]]
    # KEYWORD_WEIGHT halves the keyword vote only when a vector hit exists: the tied vector hit now leads.
    assert hybrid["evidence"][0]["path"] == "src/other.py"
    # A caller holding locks passes a precomputed vector, or None to skip vector search; neither embeds here.
    monkeypatch.setattr(source_knowledge, "embed", offline)
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]") == hybrid
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None) == fallback

    # Test files follow production code unless the request is about tests.
    snapshot["analysis"]["files"]["tests/test_order.py"] = "def test_order(): pass\n"
    snapshot["analysis"]["manifest"].append({"path": "tests/test_order.py", "sha256": "0" * 64, "bytes": 1})
    monkeypatch.setattr(repositories, "DEMOTE_TESTS", True)
    demoted = [item["path"] for item in repositories.planning_context(source, snapshot, "order")["evidence"]]
    assert demoted.index("tests/test_order.py") > demoted.index("src/other.py")
    asked = [item["path"] for item in repositories.planning_context(source, snapshot, "order 테스트")["evidence"]]
    assert asked.index("tests/test_order.py") < asked.index("src/mapper.py")
    # Without the keyword vote the vector hit leads; keyword scores still order chunks within a file.
    monkeypatch.setattr(repositories, "FUSE_KEYWORD", False)
    vector_led = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]")
    assert vector_led["evidence"][0]["path"] == "src/other.py"


def test_secret_scan_runs_once_per_snapshot_and_keeps_the_filter(monkeypatch):
    source, snapshot = hybrid_snapshot()
    snapshot["analysis"]["files"]["src/leak.py"] = 'order = 1\npassword = "hunter2-secret"\n'
    snapshot["analysis"]["manifest"].append({"path": "src/leak.py", "sha256": "1" * 64, "bytes": 1})
    scans = []

    class Counting:
        def search(self, text):
            scans.append(text)
            return repositories_secret.search(text)

    repositories_secret = repositories.SECRET
    monkeypatch.setattr(repositories, "SECRET", Counting())
    first = repositories.planning_context(source, snapshot, "order password")
    scanned = len(scans)
    assert scanned and "src/leak.py" not in [item["path"] for item in first["evidence"]]
    assert repositories.planning_context(source, snapshot, "order password") == first
    assert len(scans) == scanned  # the second request reuses the stored scan

    # Changed contents under the same snapshot id are scanned again, not trusted from the cache.
    snapshot["analysis"]["files"]["src/leak.py"] = "order = 1\n"
    changed = repositories.planning_context(source, snapshot, "order password")
    assert len(scans) > scanned and "src/leak.py" in [item["path"] for item in changed["evidence"]]


def test_secret_scan_is_repeated_when_only_the_digest_changes(monkeypatch):
    source, snapshot = hybrid_snapshot()
    scans = []
    real = repositories.SECRET

    class Counting:
        def search(self, text):
            scans.append(text)
            return real.search(text)

    monkeypatch.setattr(repositories, "SECRET", Counting())
    repositories.planning_context(source, snapshot, "order")
    scanned = len(scans)
    snapshot["analysis"]["manifest"][-1]["sha256"] = "1" * 64  # same size, other digest
    repositories.planning_context(source, snapshot, "order")
    assert len(scans) > scanned


def test_caches_evict_under_concurrent_requests(monkeypatch):
    monkeypatch.setattr(repositories, "MAX_SECRET_SNAPSHOTS", 1)
    monkeypatch.setattr(source_knowledge, "MAX_DERIVED", 1)
    graph = graph_of([("a.py", "b.py", "calls")], {"a.py": 0, "b.py": 0})
    errors = []

    def work(worker):
        try:
            for i in range(60):
                source, snapshot = hybrid_snapshot()
                snapshot["id"] = f"snap-{worker}-{i}"
                repositories.planning_context(source, snapshot, "order")
                links, modules = source_knowledge.derive(snapshot["id"], graph)
                assert links["a.py"] == {"b.py": 0.8} and modules
        except Exception as error:  # noqa: BLE001 - collected for the assertion
            errors.append(error)

    threads = [threading.Thread(target=work, args=(n,)) for n in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors
    assert len(repositories.SECRET_EXCERPTS) <= 1 and len(source_knowledge.DERIVED) <= 1


def test_hybrid_without_an_index_row_records_keyword(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")

    class NoIndex(FakeConnection):
        def execute(self, sql, *args):
            row = {"present": True} if "to_regclass" in sql else None
            return type("Result", (), {"fetchone": lambda _: row})()

    context = repositories.planning_context(source, snapshot, "order", NoIndex(None), "[1,0]")
    assert context["retrieval"] == "keyword" and "modules" not in context
    assert not source_knowledge.DERIVED


def test_hybrid_graph_derivatives_are_built_once_per_snapshot(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded=(): {"src/other.py": 0})
    graph = graph_of([("src/order.py", "src/mapper.py", "calls")], {"src/order.py": 0, "src/mapper.py": 0})
    reads = []

    class Counting(FakeConnection):
        def execute(self, sql, *args):
            if "FROM studio_source_knowledge" in sql and "graph" in sql.split("FROM")[0]:
                reads.append(sql)
            return super().execute(sql, *args)

    first = repositories.planning_context(source, snapshot, "order", Counting(graph), "[1,0]")
    assert len(reads) == 1 and first["retrieval"] == "hybrid" and first["modules"]
    assert repositories.planning_context(source, snapshot, "order", Counting(graph), "[1,0]") == first
    assert len(reads) == 1  # the graph is not read again for the same snapshot


def test_hybrid_records_keyword_graph_without_code_vector_hits_and_uses_first_rule_window(monkeypatch):
    source, snapshot = hybrid_snapshot()
    analysis = snapshot["analysis"]
    # README's first window is blank, so its excerpt comes from the next window.
    analysis["files"]["README.md"] = "\n" * 16 + "order guide\n"
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    graph = graph_of([("src/order.py", "src/mapper.py", "calls")])
    excluded = []

    def rule_only(c, snapshot_id, vector, names=()):
        excluded.append(names)
        return {"README.md": 0, "missing.py": 0}

    monkeypatch.setattr(source_knowledge, "vector_paths", rule_only)
    context = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]")
    assert excluded == [repositories.RULE_FILES]
    assert context["retrieval"] == "keyword_graph"
    assert context == repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None)
    readme = [item for item in context["evidence"] if item["path"] == "README.md"]
    assert [(item["start_line"], item["quote"].strip()) for item in readme] == [(17, "order guide")]


def test_graph_process_gets_no_api_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-secret")
    binary = tmp_path / "graphify"
    nodes = '{"id":"a","label":"a.py","file_type":"code","source_file":"a.py"},{"id":"b","label":"b.py","file_type":"code","source_file":"b.py"}'
    clustered = '{"id":"a","label":"a.py","file_type":"code","source_file":"a.py","community":1},{"id":"b","label":"b.py","file_type":"code","source_file":"b.py","community":0}'
    binary.write_text(f"""#!/bin/sh
if [ "$1" = "--version" ]; then echo "{source_knowledge.GRAPHIFY_VERSION}"; exit; fi
env > "{tmp_path}/env"
echo "$@" >> "{tmp_path}/args"
if [ "$1" = "cluster-only" ]; then
  echo '{{"nodes":[{clustered}],"links":[{{"source":"b","target":"a","relation":"calls"}},{{"source":"a","target":"b","relation":"imports"}}]}}' > "$2/graphify-out/graph.json"
  exit
fi
mkdir -p result/graphify-out
echo '{{"nodes":[{nodes}],"edges":[{{"source":"a","target":"b","relation":"imports"}},{{"source":"b","target":"a","relation":"calls"}}]}}' > result/graphify-out/graph.json
""")
    binary.chmod(0o755)
    files = {"a.py": "", "b.py": ""}
    plain = source_knowledge.build_graph(files, str(binary))
    environment = (tmp_path / "env").read_text()
    assert "fixture-secret" not in environment and "GRAPHIFY_BACKEND=none" in environment
    args = (tmp_path / "args").read_text()
    assert "--code-only" in args and "--no-cluster" in args and "cluster-only" not in args
    (tmp_path / "args").unlink()
    hybrid = source_knowledge.build_graph(files, str(binary), hybrid=True)
    args = (tmp_path / "args").read_text().splitlines()
    assert "--no-cluster" in args[0] and args[1].startswith("cluster-only") and "--no-label" in args[1]
    # Communities come from the clustered copy; edges keep the unclustered order knowledge search caps by.
    assert hybrid["edges"] == plain["edges"] == [["a", "b", "imports"], ["b", "a", "calls"]]
    assert {node_id: node["community"] for node_id, node in hybrid["nodes"].items()} == {"a": 1, "b": 0}
    assert not any("community" in node for node in plain["nodes"].values())


def open_transactions():
    """Other sessions of this database that are inside a transaction (an embedding must not wait in one)."""
    with connect() as other:
        return other.execute(
            "SELECT count(*) AS n FROM pg_stat_activity WHERE datname=current_database() AND pid<>pg_backend_pid() "
            "AND state LIKE 'idle in transaction%%'").fetchone()["n"]


def recorded_vectors(monkeypatch):
    calls = []

    def vector(snapshot_id, request):
        calls.append(open_transactions())
        return None

    monkeypatch.setattr(main, "planning_vector", vector)
    monkeypatch.setattr(source_api, "planning_vector", vector)
    return calls


def test_question_is_embedded_only_after_access_checks_and_outside_transactions(client, repos, monkeypatch):
    calls = recorded_vectors(monkeypatch)
    bob = {"Authorization": "Bearer local:bob"}
    alpha, beta = register(client, "alpha"), register(client, "beta")
    snapshot, other = queue(client, alpha), queue(client, beta)
    repositories.process_analysis(snapshot["id"])
    repositories.process_analysis(other["id"])
    preview = f"/api/sources/{alpha}/snapshots/{snapshot['id']}/preview"

    assert client.post(preview, json={"idea": "search"}, headers=bob).status_code == 404
    assert client.post(f"/api/sources/{alpha}/snapshots/{other['id']}/preview", json={"idea": "search"}).status_code == 404
    body = source_body(alpha, snapshot)
    assert client.post("/api/projects", json=body, headers=bob).status_code == 404
    assert client.post("/api/projects", json=source_body(alpha, other)).status_code == 404
    assert client.post("/api/projects", json=source_body(alpha, snapshot, forked_from=str(uuid4()))).status_code == 404
    assert calls == []

    assert client.post(preview, json={"idea": "search"}).status_code == 200
    assert client.post("/api/projects", json=body).status_code == 201
    assert calls == [0, 0]
    # An identical retry returns the stored project without embedding again; a different reuse of the ID is refused.
    assert client.post("/api/projects", json=body).status_code == 201
    assert client.post("/api/projects", json={**body, "idea": "another request"}).status_code == 409
    assert client.post("/api/projects", json=body, headers=bob).status_code == 404
    assert calls == [0, 0]


def test_published_work_checks_assignment_and_snapshot_before_embedding(client, repos, monkeypatch):
    _, source, snapshot, body = setup_business(client, repos)
    calls = recorded_vectors(monkeypatch)
    user = {"Authorization": "Bearer local:user1"}
    assert client.post("/api/projects", json={**body, "id": str(uuid4())}, headers=user).status_code == 404
    other = queue(client, register(client, "beta"))
    mismatch = {**body, "id": str(uuid4()), "code_snapshot_id": other["id"]}
    assert client.post("/api/projects", json=mismatch).status_code == 409
    assert calls == []
    assert client.put(f"/api/sources/{source}/assignments/user1").status_code == 200
    start_id = str(uuid4())
    assert client.post("/api/projects", json={**body, "id": start_id}, headers=user).status_code == 202
    assert calls == []  # the request only queues; the worker embeds with no transaction open
    main.process_start(start_id)
    assert client.get(f"/api/projects/starts/{start_id}", headers=user).json()["status"] == "completed"
    assert calls == [0]


def test_retrying_an_analysis_of_an_old_version_schedules_the_current_version(client, repos, monkeypatch):
    config = settings()
    monkeypatch.setattr(config, "source_graphify_binary", "/does/not/exist")
    monkeypatch.setattr(config, "source_hybrid_retrieval", False)
    source = register(client, "alpha")
    old = queue(client, source)
    assert old["analysis_version"].endswith(".knowledge-v3")
    # The deployment switched to hybrid retrieval before the worker ran the queued v3 analysis.
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    repositories.process_analysis(old["id"])
    url = f"/api/sources/{source}/snapshots/{old['id']}"
    assert client.get(url).json()["status"] == "failed"
    retry = client.post(url + "/retry", json={})
    assert retry.status_code == 200, retry.text
    new = retry.json()
    assert new["id"] != old["id"] and new["status"] == "queued"
    current = queue(client, source)
    assert current["id"] == new["id"] and current["analysis_version"].endswith(".knowledge-v4")
    repositories.process_analysis(new["id"])
    assert client.get(url.replace(old["id"], new["id"])).json()["status"] == "ready"
    assert client.get(url).json()["status"] == "failed"


@pytest.mark.skipif(not os.environ.get("STUDIO_TEST_GRAPHIFY"), reason="requires opt-in Graphify and pgvector")
def test_knowledge_index_is_commit_scoped_and_owner_only(client, repos, monkeypatch):
    sql = Path(__file__).resolve().parents[1] / "optional/source_knowledge.sql"
    with connect() as c:
        c.autocommit = True
        c.execute(sql.read_text())

    config = settings()
    monkeypatch.setattr(config, "source_graphify_binary", os.environ["STUDIO_TEST_GRAPHIFY"])
    monkeypatch.setattr(config, "source_embedding_url", "http://unused.invalid")
    monkeypatch.setattr(config, "source_embedding_model", "fixture-model")

    def embedded(model, inputs, timeout=5):
        assert model == "fixture-model"
        for item in inputs:
            assert "fixture-hidden" not in item
            assert "not in snapshot" not in item
        return ["[1,0]" if "approval" in item else "[0,1]" for item in inputs]

    monkeypatch.setattr(source_knowledge, "embed", embedded)
    repo = repos / "alpha"
    (repo / "alpha_search.py").write_text("def helper():\n    return 1\n\ndef approval():\n    return helper()\n")
    git(repo, "add", "alpha_search.py")
    git(repo, "commit", "-qm", "approval race corrected")

    source = register(client, "alpha")
    before = queue(client, source)
    git(repo, "commit", "--allow-empty", "-qm", "not in snapshot")
    repositories.process_analysis(before["id"])

    detail_url = f"/api/sources/{source}/snapshots/{before['id']}"
    detail = client.get(detail_url).json()
    assert detail["analysis"]["knowledge_status"] == "ready"
    assert detail["analysis"]["knowledge_history_count"] == 2
    url = detail_url + "/knowledge/search"
    response = client.post(url, json={"idea": "approval"})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["commit_sha"] == before["commit_sha"]
    assert any(hit["kind"] == "commit" and hit["body"] == "approval race corrected" for hit in result["hits"])
    assert "alpha_search.py" in result["related_paths"]
    assert client.post(url, json={"idea": "approval"}, headers={"Authorization": "Bearer local:bob"}).status_code == 404
    other = register(client, "beta")
    assert client.post(url.replace(source, other), json={"idea": "approval"}).status_code == 404
    with connect() as c:
        graph = c.execute("SELECT graph FROM studio_source_knowledge").fetchone()["graph"]
    calls = {(graph["nodes"][start]["name"], graph["nodes"][end]["name"])
             for start, end, kind in graph["edges"] if kind == "calls"}
    assert ("approval()", "helper()") in calls

    after = queue(client, source)
    assert after["id"] != before["id"]
    monkeypatch.setattr(config, "source_graphify_binary", "/does/not/exist")
    repositories.process_analysis(after["id"])
    new_url = detail_url.replace(before["id"], after["id"])
    new = client.get(new_url).json()
    assert new["status"] == "ready" and new["analysis"]["knowledge_status"] == "failed"
    assert client.post(new_url + "/preview", json={"idea": "approval"}).status_code == 200
    assert client.post(new_url + "/knowledge/search", json={"idea": "approval"}).status_code == 409
    assert client.post(url, json={"idea": "approval"}).json() == result
    retry = client.post(new_url + "/retry", json={})
    assert retry.status_code == 200
    retry_id = retry.json()["id"]
    assert retry_id != after["id"] and queue(client, source)["id"] == retry_id
    monkeypatch.setattr(config, "source_graphify_binary", os.environ["STUDIO_TEST_GRAPHIFY"])
    repositories.process_analysis(retry_id)
    retry_url = detail_url.replace(before["id"], retry_id)
    assert client.get(retry_url).json()["analysis"]["knowledge_status"] == "ready"
    assert client.get(new_url).json()["analysis"]["knowledge_status"] == "failed"

    def offline(*args, **kwargs):
        pytest.fail("Planning preview must not call an embedding model")

    # With hybrid retrieval off, planning evidence never calls the embedding server.
    monkeypatch.setattr(config, "source_hybrid_retrieval", False)

    monkeypatch.setattr(source_knowledge, "embed", offline)
    assert client.post(retry_url + "/preview", json={"idea": "approval"}).status_code == 200


@pytest.mark.skipif(not os.environ.get("STUDIO_TEST_GRAPHIFY"), reason="requires opt-in Graphify and pgvector")
def test_hybrid_planning_uses_clustered_index_and_falls_back(client, repos, monkeypatch):
    sql = Path(__file__).resolve().parents[1] / "optional/source_knowledge.sql"
    with connect() as c:
        c.autocommit = True
        c.execute(sql.read_text())
    config = settings()
    monkeypatch.setattr(config, "source_graphify_binary", os.environ["STUDIO_TEST_GRAPHIFY"])
    monkeypatch.setattr(config, "source_embedding_url", "http://unused.invalid")
    monkeypatch.setattr(config, "source_embedding_model", "fixture-model")
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(source_knowledge, "embed",
                        lambda model, inputs, timeout=5: ["[1,0]" if "approval" in item else "[0,1]" for item in inputs])
    repo = repos / "alpha"
    (repo / "alpha_search.py").write_text("def helper():\n    return 1\n\ndef approval():\n    return helper()\n")
    git(repo, "add", "alpha_search.py")
    git(repo, "commit", "-qm", "approval flow")
    source = register(client, "alpha")
    snapshot = queue(client, source)
    assert snapshot["analysis_version"].endswith(".knowledge-v4")
    repositories.process_analysis(snapshot["id"])
    url = f"/api/sources/{source}/snapshots/{snapshot['id']}"
    assert client.get(url).json()["analysis"]["knowledge_status"] == "ready"
    with connect() as c:
        graph = c.execute("SELECT graph FROM studio_source_knowledge").fetchone()["graph"]
    assert any("community" in node for node in graph["nodes"].values())

    context = client.post(url + "/preview", json={"idea": "approval"}).json()["context"]
    assert context["retrieval"] == "hybrid" and context["evidence"][0]["path"] == "alpha_search.py"
    assert context["modules"] and len(context["modules"]) <= 10

    def offline(*args, **kwargs):
        raise httpx.ConnectError("embedding server down")

    monkeypatch.setattr(source_knowledge, "embed", offline)
    fallback = client.post(url + "/preview", json={"idea": "approval"}).json()["context"]
    assert fallback["retrieval"] == "keyword_graph" and fallback["evidence"]


@pytest.mark.skipif(not os.environ.get("STUDIO_TEST_GRAPHIFY"), reason="requires opt-in Graphify and pgvector")
def test_project_creation_embeds_outside_locks_and_keeps_preview_retrieval(client, repos, monkeypatch):
    sql = Path(__file__).resolve().parents[1] / "optional/source_knowledge.sql"
    with connect() as c:
        c.autocommit = True
        c.execute(sql.read_text())
    config = settings()
    monkeypatch.setattr(config, "source_graphify_binary", os.environ["STUDIO_TEST_GRAPHIFY"])
    monkeypatch.setattr(config, "source_embedding_url", "http://unused.invalid")
    monkeypatch.setattr(config, "source_embedding_model", "fixture-model")
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    calls = []

    def embedded(model, inputs, timeout=5):
        if len(inputs) == 1:  # a planning question, not indexing
            with connect() as other:
                held = other.execute("SELECT count(*) AS n FROM pg_locks WHERE locktype='advisory' AND granted").fetchone()
            assert held["n"] == 0, "embedding must not run while project/source locks are held"
            calls.append(inputs[0])
        return ["[1,0]" if "approval" in item else "[0,1]" for item in inputs]

    def offline(*args, **kwargs):
        raise httpx.ConnectError("embedding server down")

    monkeypatch.setattr(source_knowledge, "embed", embedded)
    repo = repos / "alpha"
    (repo / "alpha_search.py").write_text("def approval():\n    return 1\n")
    git(repo, "add", "alpha_search.py")
    git(repo, "commit", "-qm", "approval flow")
    source = register(client, "alpha")
    snapshot = queue(client, source)
    repositories.process_analysis(snapshot["id"])
    url = f"/api/sources/{source}/snapshots/{snapshot['id']}/preview"
    monkeypatch.setattr(config, "ai_mode", "live")

    def create(fingerprint):
        calls.clear()
        response = client.post("/api/projects", json={
            "id": str(uuid4()), "idea": "approval", "source_id": source, "code_snapshot_id": snapshot["id"],
            "code_consent": fingerprint, "consent_scope": "plan+stage_packs.v2",
        })
        assert response.status_code == 201, response.text
        return client.get(f"/api/projects/{response.json()['id']}").json()["revision"]["snapshot"]["source_context"]

    # Preview fell back to keyword_graph; creation can embed again but keeps the evidence the user confirmed.
    monkeypatch.setattr(source_knowledge, "embed", offline)
    preview = client.post(url, json={"idea": "approval"}).json()
    assert preview["context"]["retrieval"] == "keyword_graph"
    monkeypatch.setattr(source_knowledge, "embed", embedded)
    assert create(preview["fingerprint"]) == preview["context"] and calls == ["approval"]

    preview = client.post(url, json={"idea": "approval"}).json()
    assert preview["context"]["retrieval"] == "hybrid"
    assert create(preview["fingerprint"]) == preview["context"] and calls == ["approval"]


@pytest.mark.skipif(not os.environ.get("STUDIO_TEST_GRAPHIFY"), reason="requires opt-in Graphify and pgvector")
def test_vector_paths_rank_files_by_best_chunk_without_rule_files(client, repos, monkeypatch):
    sql = Path(__file__).resolve().parents[1] / "optional/source_knowledge.sql"
    with connect() as c:
        c.autocommit = True
        c.execute(sql.read_text())
    config = settings()
    monkeypatch.setattr(config, "source_graphify_binary", os.environ["STUDIO_TEST_GRAPHIFY"])
    monkeypatch.setattr(config, "source_embedding_url", "http://unused.invalid")
    monkeypatch.setattr(config, "source_embedding_model", "fixture-model")
    # More "approval" words embed closer to the question vector [1,0].
    monkeypatch.setattr(source_knowledge, "embed",
                        lambda model, inputs, timeout=5: [f"[{item.count('approval')},1]" for item in inputs])
    repo = repos / "alpha"
    (repo / "README.md").write_text("approval " * 9 + "\n")
    chunk = source_knowledge.CHUNK_CHARS
    def pad(text):  # fill one chunk with short comment lines
        text += "#\n" * ((chunk - len(text)) // 2)
        return text + "\n" * (chunk - len(text))

    many = pad("# approval\n" * 5) + pad("# approval\n" * 7) + "# approval\n" * 5
    (repo / "many.py").write_text(many)
    (repo / "one.py").write_text("# approval\n" * 3)
    git(repo, "add", ".")
    git(repo, "commit", "-qm", "fixture")
    source = register(client, "alpha")
    snapshot = queue(client, source)
    repositories.process_analysis(snapshot["id"])
    monkeypatch.setattr(source_knowledge, "VECTOR_HITS", 2)
    with connect() as c:
        hits = source_knowledge.vector_paths(c, snapshot["id"], "[1,0]", repositories.RULE_FILES)
        with_rules = source_knowledge.vector_paths(c, snapshot["id"], "[1,0]")
    # The rule file is dropped before the cap and many.py takes one slot, at its best (second) chunk.
    assert list(hits.items()) == [("many.py", chunk), ("one.py", 0)]
    assert list(with_rules) == ["README.md", "many.py"]


def test_code_graph_is_owner_only_and_needs_a_stored_graph(client, repos):
    source = register(client, "alpha")
    snapshot = queue(client, source)
    repositories.process_analysis(snapshot["id"])
    url = f"/api/sources/{source}/snapshots/{snapshot['id']}/knowledge/graph"
    with connect() as c:
        present = c.execute("SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS p").fetchone()["p"]
    if not present:
        assert client.get(url).status_code == 404
    graph = {"nodes": {"a": {"path": "a.py", "name": "a.py", "kind": "file", "line": 1},
                       "b": {"path": "b.py", "name": "b()", "kind": "code", "line": 2}},
             "edges": [["a", "b", "calls"]]}
    with connect() as c:
        c.autocommit = True
        if not present:
            c.execute("CREATE TABLE studio_source_knowledge (snapshot_id uuid PRIMARY KEY REFERENCES "
                      "studio_code_snapshots(id) ON DELETE CASCADE, graph jsonb NOT NULL, graph_version text NOT NULL, "
                      "embedding_model text NOT NULL)")
    try:
        assert client.get(url).status_code == 404
        with connect() as c:
            c.execute("INSERT INTO studio_source_knowledge VALUES (%s,%s,%s,%s)",
                      (snapshot["id"], Jsonb(graph), source_knowledge.GRAPHIFY_VERSION, "fixture"))
        response = client.get(url)
        assert response.status_code == 200, response.text
        assert response.json() == {
            "graph_version": source_knowledge.GRAPHIFY_VERSION, "commit_sha": snapshot["commit_sha"],
            "totals": {"nodes": 2, "edges": 1, "files": 2}, "truncated": False,
            "files": [{"path": "a.py", "symbols": 0, "degree": 1, "community": None},
                      {"path": "b.py", "symbols": 1, "degree": 1, "community": None}],
            "links": [{"source": "a.py", "target": "b.py", "relation": "calls", "count": 1}],
        }
        assert client.get(url, headers={"Authorization": "Bearer local:bob"}).status_code == 404
        other = register(client, "beta")
        assert client.get(url.replace(source, other)).status_code == 404
    finally:
        if not present:
            with connect() as c:
                c.autocommit = True
                c.execute("DROP TABLE studio_source_knowledge")


def test_llm_pick_votes_only_in_the_hybrid_mix(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded=(): {"src/other.py": 0})
    graph = graph_of([("src/order.py", "src/mapper.py", "calls")])
    plain = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]")
    picked = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]", ["src/mapper.py"])
    assert plain["retrieval"] == picked["retrieval"] == "hybrid"
    assert plain["evidence"][0]["path"] == "src/other.py" and picked["evidence"][0]["path"] == "src/mapper.py"
    assert sorted(map(str, plain["evidence"])) == sorted(map(str, picked["evidence"]))  # same budget, new order
    # The pick goes into both fusions with LLM_PICK_WEIGHT, after the other rankings, as simulated.
    calls = []
    real = repositories.fuse
    monkeypatch.setattr(repositories, "fuse", lambda *rankings, weights: calls.append((rankings, weights)) or real(*rankings, weights=weights))
    repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]", ["src/mapper.py"])
    assert [(rankings[-1], weights[-1]) for rankings, weights in calls] == [(["src/mapper.py"], 2), (["src/mapper.py"], 2)]
    # keyword_graph (no vector) and keyword (no index) ignore the pick; an empty pick changes nothing.
    calls.clear()
    fallback = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None)
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None, ["src/mapper.py"]) == fallback
    assert all(len(rankings) == len(weights) and weights[-1] != 2 for rankings, weights in calls)
    assert (repositories.planning_context(source, snapshot, "order", None, None, ["src/mapper.py"])
            == repositories.planning_context(source, snapshot, "order", None, None))
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]", []) == plain


def test_parse_picks_keeps_listed_paths_once_and_rejects_malformed_json():
    files = ["a.py", "b.py", *[f"f{i}.py" for i in range(30)]]
    assert repositories.parse_picks('{"paths": ["b.py", "../etc/passwd", "b.py", 3, "a.py"]}', files) == ["b.py", "a.py"]
    assert repositories.parse_picks(json.dumps({"paths": files}), files) == files[:repositories.LLM_PICK_MAX]
    for text in ("not json", '{"files": []}', '["a.py"]'):
        with pytest.raises(ValueError):
            repositories.parse_picks(text, files)


def fake_snapshot_connection(paths):
    class Connection:
        def execute(self, sql, *args):
            assert "studio_code_snapshots" in sql
            return type("Result", (), {"fetchone": lambda _: {"manifest": [{"path": path} for path in paths]}})()
    return lambda: nullcontext(Connection())


def test_planning_picks_is_live_only_cached_and_falls_back_on_failure(monkeypatch, caplog):
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_llm_pick", True)
    monkeypatch.setattr(repositories, "connect", fake_snapshot_connection(["src/b.py", "src/a.py", "README.md"]))

    def forbidden(*args, **kwargs):
        pytest.fail("mock mode must not call a model")

    monkeypatch.setattr(generation, "json_completion", forbidden)
    monkeypatch.setattr(httpx, "Client", forbidden)
    assert repositories.planning_picks("snap", "order") is None  # AI_MODE=mock

    monkeypatch.setattr(config, "ai_mode", "live")
    prompts = []

    def completion(system, user, max_tokens, timeout):
        prompts.append((system, user, timeout))
        return json.dumps({"paths": ["src/b.py", "src/missing.py", "src/a.py"][len(prompts) - 1:]})  # differs per call

    monkeypatch.setattr(generation, "json_completion", completion)
    assert repositories.planning_picks("snap", "order", call=False) is None
    assert repositories.planning_picks("snap", "order") == ["src/b.py", "src/a.py"]
    system, user, timeout = prompts[0]
    assert system == repositories.LLM_PICK_SYSTEM and timeout == repositories.LLM_PICK_TIMEOUT_SECONDS
    assert "저장소 파일 목록(3개):\nREADME.md\nsrc/a.py\nsrc/b.py\n" in user and "최대 20개" in user
    # The same snapshot, request and model reuse the first pick, with or without call.
    assert repositories.planning_picks("snap", "order") == repositories.planning_picks("snap", "order", call=False) == ["src/b.py", "src/a.py"]
    assert len(prompts) == 1
    monkeypatch.setattr(config, "llm_model", "other-model")
    assert repositories.planning_picks("snap", "order", call=False) is None
    monkeypatch.setattr(config, "source_llm_pick", False)
    assert repositories.planning_picks("snap", "order") is None and len(prompts) == 1
    monkeypatch.setattr(config, "source_llm_pick", True)

    for failure in (httpx.ReadTimeout("slow"), ValueError("incomplete response")):
        def failing(*args, failure=failure):
            raise failure
        monkeypatch.setattr(generation, "json_completion", failing)
        assert repositories.planning_picks("snap", "failing " + type(failure).__name__) is None
    monkeypatch.setattr(generation, "json_completion", lambda *args: "{broken")
    caplog.clear()
    assert repositories.planning_picks("snap", "broken") is None
    assert "planning_llm_pick_failed type=JSONDecodeError" in caplog.text and "{broken" not in caplog.text
    assert not any(key[1] == __import__("hashlib").sha256(b"broken").hexdigest() for key in repositories.LLM_PICKS)


def test_project_creation_reuses_the_preview_llm_pick(client, repos, monkeypatch):
    config = settings()
    source = register(client, "alpha")
    snapshot = queue(client, source)
    repositories.process_analysis(snapshot["id"])
    detail = client.get(f"/api/sources/{source}/snapshots/{snapshot['id']}").json()
    manifest = {entry["path"] for entry in detail["analysis"]["manifest"]}
    url = f"/api/sources/{source}/snapshots/{snapshot['id']}/preview"
    for module in (source_api, main):  # a vector hit, as if the knowledge index answered
        monkeypatch.setattr(module, "planning_vector", lambda snapshot_id, request: "[1,0]")
    real = repositories.planning_context

    def context(source, snapshot, idea, c=None, vector=repositories.EMBED, picks=None, rerank=None):
        result = real(source, snapshot, idea)  # keyword evidence; the pick decides how much of it is kept
        result["evidence"] = result["evidence"][:1 + len(picks or [])]
        return result

    monkeypatch.setattr(source_api, "planning_context", context)
    calls = []

    def completion(system, user, max_tokens, timeout):
        calls.append(user)
        listed = [line for line in user.split("\n") if line in manifest]
        return json.dumps({"paths": listed[:len(calls)]})  # every call picks differently

    monkeypatch.setattr(generation, "json_completion", completion)
    assert client.post(url, json={"idea": "alpha search"}).status_code == 200 and calls == []  # mock mode

    monkeypatch.setattr(config, "ai_mode", "live")

    def create(fingerprint):
        return client.post("/api/projects", json={
            "id": str(uuid4()), "idea": "alpha search", "source_id": source, "code_snapshot_id": snapshot["id"],
            "code_consent": fingerprint, "consent_scope": "plan+stage_packs.v2",
        })

    preview = client.post(url, json={"idea": "alpha search"}).json()
    assert len(calls) == 1 and len(preview["context"]["evidence"]) == 2
    assert client.post(url, json={"idea": "alpha search"}).json() == preview and len(calls) == 1
    response = create(preview["fingerprint"])
    assert response.status_code == 201, response.text
    stored = client.get(f"/api/projects/{response.json()['id']}").json()["revision"]["snapshot"]["source_context"]
    assert stored == preview["context"] and len(calls) == 1  # creation never calls the model for a pick
    # Without the preview's pick (another process, eviction) the confirmed evidence cannot be rebuilt: 409.
    repositories.LLM_PICKS.clear()
    assert create(preview["fingerprint"]).status_code == 409 and len(calls) == 1


def test_content_rerank_reorders_only_the_hybrid_mix(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded=(): {"src/other.py": 0})
    graph = graph_of([("src/order.py", "src/mapper.py", "calls")])
    asked = []

    def rerank(ranking):
        return lambda snap, candidates, finish=None: asked.append(candidates) or (ranking(candidates) if ranking else None)

    plain = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]")
    # The final fusion's analysed, non-rule paths are the candidates; the model's order leads the evidence.
    reversed_ = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]", None,
                                              rerank(lambda candidates: candidates[::-1]))
    candidates = asked[-1]
    assert candidates and not set(candidates) & {"README.md", "AGENTS.md", "package.json", "Makefile"}
    assert candidates == repositories.rerank_candidates(candidates, snapshot["analysis"]["files"])
    code = [item["path"] for item in reversed_["evidence"] if item["path"] in candidates]
    assert list(dict.fromkeys(code)) == candidates[::-1] and reversed_["retrieval"] == "hybrid"
    assert sorted(map(str, plain["evidence"])) == sorted(map(str, reversed_["evidence"]))  # same budget, new order
    # No ranking (failure, cache miss) keeps the fused order; keyword_graph and keyword never ask.
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), "[1,0]", None, rerank(None)) == plain
    asked.clear()
    fallback = repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None)
    assert repositories.planning_context(source, snapshot, "order", FakeConnection(graph), None, None,
                                         rerank(lambda candidates: candidates[::-1])) == fallback
    repositories.planning_context(source, snapshot, "order", None, None, None, rerank(lambda candidates: candidates[::-1]))
    assert asked == []


def test_reranked_finishes_in_memory_without_a_second_basis(monkeypatch):
    source, snapshot = hybrid_snapshot()
    config = settings()
    for name, value in (("ai_mode", "live"), ("source_hybrid_retrieval", True),
                        ("source_embedding_url", "http://embedding.invalid"), ("source_content_rerank", True)):
        monkeypatch.setattr(config, name, value)
    vector_calls = []
    monkeypatch.setattr(source_knowledge, "vector_paths",
                        lambda c, snapshot_id, vector, excluded=(): vector_calls.append(1) or {"src/other.py": 0})
    graph = graph_of([("src/order.py", "src/mapper.py", "calls")])
    prompts = []

    def completion(system, user, max_tokens, timeout):
        prompts.append(user)
        return json.dumps({"paths": re.findall(r"^### \d+\. (.+)$", user, re.M)[::-1]})

    monkeypatch.setattr(generation, "json_completion", completion)
    computes = []

    def compute(rerank):  # the snapshot read, index lookup and vector search of one basis
        computes.append(1)
        return repositories.planning_context(source, snapshot, "order finish", FakeConnection(graph), "[1,0]", None, rerank)

    result = repositories.reranked(compute, "order finish")
    assert len(prompts) == 1 and len(computes) == 1 and len(vector_calls) == 1
    # The same evidence a second full pass with the cached ranking builds; the order differs from the fused one.
    again = repositories.planning_context(source, snapshot, "order finish", FakeConnection(graph), "[1,0]", None,
                                          repositories.cached_rerank("order finish"))
    plain = repositories.planning_context(source, snapshot, "order finish", FakeConnection(graph), "[1,0]")
    assert result == again and result != plain and result["retrieval"] == "hybrid"
    assert repositories.reranked(compute, "order finish") == result and len(computes) == 2 and len(prompts) == 1


def live_rerank_fixture(monkeypatch, graph):
    """hybrid_snapshot with a vector hit, live rerank settings, fresh rerank and graph caches; compute(request)."""
    source, snapshot = hybrid_snapshot()
    config = settings()
    for name, value in (("ai_mode", "live"), ("source_hybrid_retrieval", True),
                        ("source_embedding_url", "http://embedding.invalid"), ("source_content_rerank", True)):
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(repositories, "RERANKS", {})
    monkeypatch.setattr(source_knowledge, "DERIVED", {})
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded=(): {"src/other.py": 0})

    def compute(request, rerank=None):
        return repositories.planning_context(source, snapshot, request, FakeConnection(graph), "[1,0]", None, rerank)
    return compute


def test_concurrent_previews_finish_with_the_one_cached_ranking(monkeypatch):
    compute = live_rerank_fixture(monkeypatch, graph_of([("src/order.py", "src/mapper.py", "calls")]))
    request, results, calls = "order race", {}, []

    def completion(system, user, max_tokens, timeout):
        listed = re.findall(r"^### \d+\. (.+)$", user, re.M)
        calls.append(listed)
        if len(calls) == 1:  # while A waits for the model, B misses the cache too, calls it and stores first
            results["B"] = repositories.reranked(lambda rerank: compute(request, rerank), request)
            return json.dumps({"paths": listed[::-1]})  # A's own, different answer arrives later
        return json.dumps({"paths": listed[1:] + listed[:1]})

    monkeypatch.setattr(generation, "json_completion", completion)
    results["A"] = repositories.reranked(lambda rerank: compute(request, rerank), request)
    created = compute(request, repositories.cached_rerank(request))  # direct creation reads the cache only
    consent = source_api.model_consent()
    assert len(calls) == 2 and len(calls[0]) >= 3
    assert results["A"] == results["B"] == created
    assert {source_api.source_fingerprint(results[key], consent, request) for key in "AB"} == {
        source_api.source_fingerprint(created, consent, request)}


def test_preview_and_creation_fingerprints_match_through_finish(monkeypatch):
    graph = graph_of([("src/order.py", "src/mapper.py", "calls"), ("src/mapper.py", "src/other.py", "calls")],
                     {"src/order.py": 0, "src/mapper.py": 0, "src/other.py": 1})
    compute = live_rerank_fixture(monkeypatch, graph)
    request, prompts, computes = "order fingerprint", [], []

    def completion(system, user, max_tokens, timeout):
        prompts.append(user)
        return json.dumps({"paths": re.findall(r"^### \d+\. (.+)$", user, re.M)[::-1]})

    def preview_basis(rerank):  # the preview's compute: the real planning_context hands hybrid_evidence's finish over
        computes.append(1)
        return compute(request, rerank)

    monkeypatch.setattr(generation, "json_completion", completion)
    preview = repositories.reranked(preview_basis, request)
    created = compute(request, repositories.cached_rerank(request))
    plain = compute(request)
    consent = source_api.model_consent()
    assert len(prompts) == 1 and len(computes) == 1  # finished in memory, no second basis
    assert preview["retrieval"] == "hybrid" and preview["modules"] and preview == created
    fingerprint = source_api.source_fingerprint(preview, consent, request)
    assert fingerprint == source_api.source_fingerprint(created, consent, request)
    assert fingerprint != source_api.source_fingerprint(plain, consent, request)  # the rerank changed the evidence


def test_planning_rerank_is_live_only_cached_and_falls_back_on_failure(monkeypatch, caplog):
    source, snapshot = hybrid_snapshot()
    config = settings()
    monkeypatch.setattr(config, "source_content_rerank", True)
    candidates = ["src/order.py", "src/mapper.py", "src/other.py"]

    def forbidden(*args, **kwargs):
        pytest.fail("mock mode must not call a model")

    monkeypatch.setattr(generation, "json_completion", forbidden)
    monkeypatch.setattr(httpx, "Client", forbidden)
    assert repositories.planning_rerank(snapshot, "order", candidates) is None  # AI_MODE=mock

    monkeypatch.setattr(config, "ai_mode", "live")
    prompts = []

    def completion(system, user, max_tokens, timeout):
        prompts.append((system, user, max_tokens, timeout))
        return json.dumps({"paths": ["src/other.py", "../etc/passwd", "src/other.py", "src/order.py"]})

    monkeypatch.setattr(generation, "json_completion", completion)
    assert repositories.planning_rerank(snapshot, "order", candidates, call=False) is None
    # Paths outside the candidates are dropped; a candidate left out follows in its fused order.
    assert repositories.planning_rerank(snapshot, "order", candidates) == ["src/other.py", "src/order.py", "src/mapper.py"]
    system, user, max_tokens, timeout = prompts[0]
    assert system == repositories.RERANK_SYSTEM and (max_tokens, timeout) == (8_000, repositories.RERANK_TIMEOUT_SECONDS)
    assert "후보 파일 3개(현재 검색 순위 순서):\n\n### 1. src/order.py\n~~~\ndef order_0(): pass\n" in user
    assert "### 2. src/mapper.py\n~~~\ndef load(): pass\n~~~" in user
    # The same snapshot, request, model and candidates reuse the ranking, with or without call.
    assert (repositories.planning_rerank(snapshot, "order", candidates)
            == repositories.planning_rerank(snapshot, "order", candidates, call=False)
            == repositories.cached_rerank("order")(snapshot, candidates))
    assert len(prompts) == 1
    assert repositories.planning_rerank(snapshot, "order", candidates[:2], call=False) is None  # other candidates
    monkeypatch.setattr(config, "llm_model", "other-model")
    assert repositories.planning_rerank(snapshot, "order", candidates, call=False) is None
    monkeypatch.setattr(config, "source_content_rerank", False)
    assert repositories.planning_rerank(snapshot, "order", candidates) is None and len(prompts) == 1
    monkeypatch.setattr(config, "source_content_rerank", True)
    assert repositories.planning_rerank(snapshot, "order", []) is None and len(prompts) == 1

    for failure in (httpx.ReadTimeout("slow"), ValueError("incomplete response")):
        def failing(*args, failure=failure):
            raise failure
        monkeypatch.setattr(generation, "json_completion", failing)
        assert repositories.planning_rerank(snapshot, "failing " + type(failure).__name__, candidates) is None
    monkeypatch.setattr(generation, "json_completion", lambda *args: "{broken")
    caplog.clear()
    assert repositories.planning_rerank(snapshot, "broken", candidates) is None
    assert "planning_content_rerank_failed type=JSONDecodeError" in caplog.text and "{broken" not in caplog.text
    assert not any(key[1] == __import__("hashlib").sha256(b"broken").hexdigest() for key in repositories.RERANKS)


def test_project_creation_reuses_the_preview_rerank(client, repos, monkeypatch):
    config = settings()
    monkeypatch.setattr(config, "source_llm_pick", False)
    source = register(client, "alpha")
    snapshot = queue(client, source)
    repositories.process_analysis(snapshot["id"])
    url = f"/api/sources/{source}/snapshots/{snapshot['id']}/preview"
    for module in (source_api, main):  # a vector hit, as if the knowledge index answered
        monkeypatch.setattr(module, "planning_vector", lambda snapshot_id, request: "[1,0]")
    real = repositories.planning_context

    def context(source, snapshot, idea, c=None, vector=repositories.EMBED, picks=None, rerank=None):
        result = real(source, snapshot, idea)  # keyword evidence; the rerank orders it, as hybrid_evidence does
        paths = list(dict.fromkeys(item["path"] for item in result["evidence"]))
        ranking = rerank(snapshot, paths) if rerank and vector is not None else None
        if ranking:
            result["evidence"].sort(key=lambda item: ranking.index(item["path"]))
        return result

    monkeypatch.setattr(source_api, "planning_context", context)
    calls = []

    def completion(system, user, max_tokens, timeout):
        assert system == repositories.RERANK_SYSTEM
        calls.append(user)
        listed = re.findall(r"^### \d+\. (.+)$", user, re.M)
        assert len(listed) >= 2
        turn = len(calls) % len(listed)
        return json.dumps({"paths": listed[turn:] + listed[:turn]})  # every call ranks differently

    monkeypatch.setattr(generation, "json_completion", completion)
    assert client.post(url, json={"idea": "alpha search"}).status_code == 200 and calls == []  # mock mode

    monkeypatch.setattr(config, "ai_mode", "live")
    monkeypatch.setattr(config, "source_content_rerank", False)
    plain = client.post(url, json={"idea": "alpha search"}).json()
    assert calls == []  # the flag is off
    monkeypatch.setattr(config, "source_content_rerank", True)

    def create(fingerprint):
        return client.post("/api/projects", json={
            "id": str(uuid4()), "idea": "alpha search", "source_id": source, "code_snapshot_id": snapshot["id"],
            "code_consent": fingerprint, "consent_scope": "plan+stage_packs.v2",
        })

    preview = client.post(url, json={"idea": "alpha search"}).json()
    assert len(calls) == 1 and preview["fingerprint"] != plain["fingerprint"]
    assert client.post(url, json={"idea": "alpha search"}).json() == preview and len(calls) == 1
    response = create(preview["fingerprint"])
    assert response.status_code == 201, response.text
    stored = client.get(f"/api/projects/{response.json()['id']}").json()["revision"]["snapshot"]["source_context"]
    assert stored == preview["context"] and len(calls) == 1  # creation never calls the model for a rerank
    # Without the preview's rerank (another process, eviction) the confirmed evidence cannot be rebuilt: 409.
    repositories.RERANKS.clear()
    assert create(preview["fingerprint"]).status_code == 409 and len(calls) == 1
