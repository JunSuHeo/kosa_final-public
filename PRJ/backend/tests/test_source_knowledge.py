"""Integration check with an isolated pgvector database and a real Gortex binary."""

import os
from pathlib import Path

import pytest

from app import repositories, source_knowledge
from app.config import settings
from app.db import connect
from test_source_planning import git, queue, register, repos


@pytest.mark.skipif(not os.environ.get("STUDIO_TEST_GORTEX"), reason="requires opt-in Gortex and pgvector")
def test_knowledge_index_is_commit_scoped_and_owner_only(client, repos, monkeypatch):
    sql = Path(__file__).resolve().parents[1] / "optional/source_knowledge.sql"
    with connect() as c:
        c.autocommit = True
        c.execute(sql.read_text())

    config = settings()
    monkeypatch.setattr(config, "source_gortex_binary", os.environ["STUDIO_TEST_GORTEX"])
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
    assert ["snapshot/alpha_search.py::approval", "snapshot/alpha_search.py::helper", "calls"] in graph["edges"]

    after = queue(client, source)
    assert after["id"] != before["id"]
    monkeypatch.setattr(config, "source_gortex_binary", "/does/not/exist")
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
    monkeypatch.setattr(config, "source_gortex_binary", os.environ["STUDIO_TEST_GORTEX"])
    repositories.process_analysis(retry_id)
    retry_url = detail_url.replace(before["id"], retry_id)
    assert client.get(retry_url).json()["analysis"]["knowledge_status"] == "ready"
    assert client.get(new_url).json()["analysis"]["knowledge_status"] == "failed"

    def offline(*args, **kwargs):
        pytest.fail("Planning preview must not call an embedding model")

    monkeypatch.setattr(source_knowledge, "embed", offline)
    assert client.post(retry_url + "/preview", json={"idea": "approval"}).status_code == 200
