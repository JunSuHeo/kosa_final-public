"""Integration check with an isolated pgvector database and a real Graphify binary."""

import os
from pathlib import Path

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
    assert "--code-only" in (tmp_path / "args").read_text()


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

    monkeypatch.setattr(source_knowledge, "embed", offline)
    assert client.post(retry_url + "/preview", json={"idea": "approval"}).status_code == 200
