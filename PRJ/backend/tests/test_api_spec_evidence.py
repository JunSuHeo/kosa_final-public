from contextlib import nullcontext
import json
import psycopg
import pytest
from psycopg.types.json import Jsonb
from app import api_spec_evidence, api_specs, source_knowledge
from app.config import settings
from app.db import connect
from app.generation import ModelError
from test_api_specs import confirmed, ready, rows
from test_source_planning import git, repos  # noqa: F401  (fixture)
from test_studio import approve


@pytest.fixture
def pack_on(monkeypatch):
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", True)
    # Mock plans do not mention the fixture; search for its words so the pack has candidates.
    monkeypatch.setattr(api_spec_evidence, "queries", lambda plan: iter(["order handler"]))


def approved_with_routes(client, repos):
    lines = [f"def handler_{i}():\n    return 'order handler {i}'" for i in range(120)]
    (repos / "alpha" / "routes.py").write_text("\n".join(lines) + "\n")
    git(repos / "alpha", "add", "routes.py")
    git(repos / "alpha", "commit", "-qm", "routes")
    pid, source, proposal = ready(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    return pid, source


def reuse_citing_last(snapshot):
    value = api_specs.mock_api_spec(snapshot)
    cited = snapshot["source_context"]["evidence"][-1]
    value["endpoints"][0].update(action="reuse", evidence=[{"evidence_id": cited["id"], "quote": cited["quote"]}])
    value["decision"] = "none"
    return value


def test_pack_is_bounded_pinned_and_leaves_the_plan_unchanged(client, repos, pack_on):
    pid, _ = approved_with_routes(client, repos)
    plan = confirmed(pid)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    pack = row["evidence_pack"]
    base = plan["source_context"]["evidence"]
    assert row["status"] == "completed" and row["result"]["retrieval"] == pack["retrieval"] == "keyword"
    assert pack["version"] == "api_spec_pack.v1" and pack["snapshot_id"] == plan["source_context"]["snapshot_id"]
    assert pack["hash"] == api_spec_evidence.digest(pack["evidence"])
    assert 0 < len(pack["evidence"]) <= 20
    assert sum(len(json.dumps(item, ensure_ascii=False).encode()) + 2 for item in pack["evidence"]) <= 16_000
    assert not {item["id"] for item in pack["evidence"]} & {item["id"] for item in base}
    paths = [item["path"] for item in pack["evidence"]]
    assert all(paths.count(path) <= 3 for path in paths) and "routes.py" in paths
    same = api_spec_evidence.evidence_item({"id": pack["snapshot_id"]}, "routes.py", pack["evidence"][0]["start_line"] - 1,
                                           pack["evidence"][0]["quote"], pack["evidence"][0]["sha256"])
    assert same == pack["evidence"][0]
    assert confirmed(pid) == plan


def test_pack_evidence_counts_for_citations_routes_and_public_view(client, repos, monkeypatch, pack_on):
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    seen = {}
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda row, snapshot: (reuse_citing_last(snapshot), {}))
    original = api_specs.verify_routes
    monkeypatch.setattr(api_specs, "verify_routes",
                        lambda spec, context, files: seen.setdefault("context", context) and original(spec, context, files))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    pack = row["evidence_pack"]["evidence"]
    assert row["status"] == "completed", row["error"]
    assert seen["context"]["evidence"] == confirmed(pid)["source_context"]["evidence"] + pack
    cited = row["result"]["spec"]["endpoints"][0]["evidence"][0]["evidence_id"]
    assert cited == pack[-1]["id"]
    from test_assignments import auth
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["result"]["retrieval"] == "keyword"
    assert value["result"]["spec"]["endpoints"][0]["evidence"] == [
        {k: pack[-1][k] for k in ("path", "start_line", "end_line")} | {"evidence_id": cited}]


def test_stored_pack_is_reused_immutable_and_checked(client, repos, monkeypatch, pack_on):
    pid, _ = approved_with_routes(client, repos)
    def fail(*args):
        raise ModelError("일시 오류")
    monkeypatch.setattr(api_specs, "generate_api_spec", fail)
    api_specs.process_api_spec(pid, 1)
    first = rows(pid)[0]
    assert first["status"] == "failed" and first["evidence_pack"]
    with connect() as c, pytest.raises(psycopg.errors.RaiseException), c.transaction():
        c.execute("UPDATE studio_api_specs SET evidence_pack='{}' WHERE project_id=%s", (pid,))
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='queued' WHERE project_id=%s", (pid,))
    monkeypatch.setattr(api_spec_evidence, "build", lambda *args: pytest.fail("must reuse the stored pack"))
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda row, snapshot: (reuse_citing_last(snapshot), {}))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] == first["evidence_pack"]
    # A pack changed outside the application no longer matches its hash and is never used.
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        tampered = {**first["evidence_pack"], "evidence": first["evidence_pack"]["evidence"][:1]}
        c.execute("UPDATE studio_api_specs SET status='queued',result=NULL,evidence_pack=%s WHERE project_id=%s",
                  (Jsonb(tampered), pid))
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["status"] == "failed" and "코드 기준" in rows(pid)[0]["error"]


def test_pack_is_on_by_default():
    from app.config import Settings
    assert Settings().api_spec_evidence_pack is True


def test_flag_off_keeps_the_previous_result(client, repos, monkeypatch):
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", False)
    pid, _ = approved_with_routes(client, repos)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] is None and set(row["result"]) == {"spec", "verification"}


GRAPH = {"nodes": {"a": {"path": "web/OrderController.java"}, "b": {"path": "service/OrderService.java"},
                   "c": {"path": "mapper/OrderMapper.xml"}},
         "edges": [["a", "b", "calls"], ["b", "c", "mybatis_mapper"]]}
FILES = {"web/OrderController.java": "class OrderController {\n  list orders\n}\n",
         "service/OrderService.java": "class OrderService {\n  getOrders\n}\n",
         "mapper/OrderMapper.xml": "<mapper>select</mapper>\n", "README.md": "orders readme\n"}
SNAPSHOT = {"id": "snap-1", "analysis": {"manifest": [{"path": p, "sha256": "x"} for p in FILES], "files": FILES}}
PLAN = {"requirements": [{"id": "r1", "title": "주문", "description": ""}],
        "features": [{"id": "f1", "requirement_id": "r1", "title": "list", "description": ""}],
        "flow": {"nodes": [{"title": "주문 목록", "feature_ids": ["f1"]}]},
        "source_context": {"snapshot_id": "snap-1", "evidence": []}}


NO_DB = lambda: nullcontext(None)  # noqa: E731


@pytest.mark.parametrize("index,retriever,expected", [
    (None, None, "keyword"),
    ({"graph": GRAPH, "embedding_model": "m"}, "embed_fails", "keyword_graph"),
    ({"graph": GRAPH, "embedding_model": "m"}, "query_fails", "keyword_graph"),
    ({"graph": GRAPH, "embedding_model": "m"}, "works", "vector_graph"),
])
def test_retrieval_falls_back_and_records_its_path(monkeypatch, index, retriever, expected):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index", lambda c, snapshot: index)
    def embed(model, texts):
        if retriever == "embed_fails":
            raise source_knowledge.KnowledgeError("no embedding")
        return ["[1]"] * len(texts)
    def vector_paths(c, snapshot_id, vector, excluded_names=()):
        if retriever == "query_fails":
            raise psycopg.OperationalError("no vector index")
        assert vector == "[1]" and excluded_names == api_spec_evidence.RULE_FILES
        return {"mapper/OrderMapper.xml": 0}  # one best chunk per file, as the knowledge index returns
    monkeypatch.setattr(source_knowledge, "embed", embed)
    monkeypatch.setattr(source_knowledge, "vector_paths", vector_paths)
    pack = api_spec_evidence.build(NO_DB, SNAPSHOT, PLAN)
    paths = [item["path"] for item in pack["evidence"]]
    assert pack["retrieval"] == expected and "README.md" not in paths
    if expected == "keyword":
        assert paths == ["web/OrderController.java"]
    elif expected == "keyword_graph":  # the keyword match plus its graph neighbour
        assert paths == ["web/OrderController.java", "service/OrderService.java"]
    else:
        assert paths[0] == "mapper/OrderMapper.xml"


def test_no_candidates_give_an_empty_pack(monkeypatch):
    monkeypatch.setattr(api_spec_evidence, "knowledge_index", lambda c, snapshot: None)
    plan = {**PLAN, "features": [{**PLAN["features"][0], "title": "무관한 요청"}], "flow": {"nodes": []}}
    pack = api_spec_evidence.build(NO_DB, SNAPSHOT, plan)
    assert pack["evidence"] == [] and pack["retrieval"] == "keyword" and pack["hash"] == api_spec_evidence.digest([])


def test_worker_embeds_with_no_transaction_open(client, repos, monkeypatch, pack_on):
    pid, _ = approved_with_routes(client, repos)
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index",
                        lambda c, snapshot: {"graph": {"nodes": {}, "edges": []}, "embedding_model": "m"})
    seen = []
    def embed(model, texts):
        with connect() as c:
            seen.append(c.execute(
                "SELECT count(*) AS n FROM pg_stat_activity WHERE datname=current_database() "
                "AND pid<>pg_backend_pid() AND state LIKE 'idle in transaction%%'").fetchone()["n"])
        return ["[1]"] * len(texts)
    monkeypatch.setattr(source_knowledge, "embed", embed)
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded_names=(): {"routes.py": 0})
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert seen == [0]
    assert row["status"] == "completed" and row["evidence_pack"]["retrieval"] == "vector_graph"
