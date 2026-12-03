"""Integration check with an isolated pgvector database and a real Graphify binary."""

from contextlib import nullcontext
import os
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app import repositories, source_knowledge
from app.config import settings
from app.db import connect
from test_source_planning import git, queue, register, repos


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


def test_statement_links_need_one_mapper_method():
    mapper = ('<mapper namespace="com.example.OrderMapper"><select id="find"/><insert id="save"/>'
              '<update id="missing"/><delete id="twice"/></mapper>')
    files = {"src/OrderMapper.java": "package com.example;\ninterface OrderMapper {}", "res/OrderMapper.xml": mapper}
    nodes = {
        "mapper": "OrderMapper.java", "find": ".find()", "save": ".save()", "twice1": ".twice()", "twice2": ".twice()",
    }
    graph = {"nodes": {k: {"path": "src/OrderMapper.java", "name": n, "kind": "code", "line": 1} for k, n in nodes.items()},
             "edges": []}
    source_knowledge.add_mybatis_links(graph, files)
    source_knowledge.add_framework_links(graph, files)
    assert [(graph["nodes"][a]["name"], kind) for a, _, kind in graph["edges"]] == [
        (".find()", "mybatis_statement"), (".save()", "mybatis_statement"), ("OrderMapper.java", "mybatis_mapper")]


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
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector: {"src/other.py": 0})
    hybrid = repositories.planning_context(source, snapshot, "order", FakeConnection(graph))
    assert hybrid["retrieval"] == "hybrid" and "src/other.py" in [item["path"] for item in hybrid["evidence"][:6]]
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


def test_graph_process_gets_no_api_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENAI_API_KEY", "fixture-secret")
    binary = tmp_path / "graphify"
    binary.write_text(f"""#!/bin/sh
if [ "$1" = "--version" ]; then echo "{source_knowledge.GRAPHIFY_VERSION}"; exit; fi
env > "{tmp_path}/env"
echo "$@" > "{tmp_path}/args"
mkdir -p result/graphify-out
echo '{{"nodes":[{{"id":"a","label":"a.py","file_type":"code","source_file":"a.py"}}],"edges":[]}}' > result/graphify-out/graph.json
""")
    binary.chmod(0o755)
    assert source_knowledge.build_graph({"a.py": ""}, str(binary))["nodes"]
    environment = (tmp_path / "env").read_text()
    assert "fixture-secret" not in environment and "GRAPHIFY_BACKEND=none" in environment
    assert "--code-only" in (tmp_path / "args").read_text() and "--no-cluster" in (tmp_path / "args").read_text()
    source_knowledge.build_graph({"a.py": ""}, str(binary), hybrid=True)
    assert "--no-cluster" not in (tmp_path / "args").read_text()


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
            "code_consent": fingerprint,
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
