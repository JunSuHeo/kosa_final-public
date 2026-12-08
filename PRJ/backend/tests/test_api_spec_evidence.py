from contextlib import nullcontext
import json
import httpx
from uuid import uuid4
import psycopg
import pytest
from psycopg.types.json import Jsonb
from app import api_spec_evidence, api_specs, source_knowledge, stage_evidence
from app.config import settings
from app.source_api import CONSENT_SCOPE
from app.db import connect
from app.generation import ModelError
from test_api_specs import confirmed, ready, rows
from test_source_planning import git, repos  # noqa: F401  (fixture)
from test_studio import approve

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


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
    # The base includes the implementation pack when the plan has one (stage_evidence.base).
    assert seen["context"]["evidence"] == stage_evidence.base(confirmed(pid), CONSENT_SCOPE)["evidence"] + pack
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
    ({"graph": GRAPH, "embedding_model": "m"}, "no_candidates", "keyword_graph"),
    ({"graph": GRAPH, "embedding_model": "m"}, "unknown_file", "keyword_graph"),
    ({"graph": GRAPH, "embedding_model": "m"}, "works", "vector_graph"),
])
def test_retrieval_falls_back_and_records_its_path(monkeypatch, caplog, index, retriever, expected):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index", lambda c, snapshot: index)
    def embed(model, texts, timeout=5):
        if retriever == "embed_fails":
            raise source_knowledge.KnowledgeError("no embedding")
        return ["[1]"] * len(texts)
    def vector_paths(c, snapshot_id, vector, excluded_names=()):
        if retriever == "query_fails":
            raise psycopg.OperationalError("no vector index")
        if retriever in ("no_candidates", "unknown_file"):  # nothing the pack could quote
            return {} if retriever == "no_candidates" else {"deleted/Gone.java": 0}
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
    reason = {"embed_fails": "embedding", "query_fails": "vector_query", "no_candidates": "no_code_candidates",
              "unknown_file": "no_code_candidates"}.get(retriever)
    fallbacks = [r.getMessage() for r in caplog.records if "api_spec_pack_fallback" in r.getMessage()]
    assert [message.split()[1] for message in fallbacks] == ([f"reason={reason}"] if reason else [])
    assert all("order" not in message.lower() for message in fallbacks)  # never the query text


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
    def embed(model, texts, timeout=5):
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


@pytest.mark.parametrize("stage", ["pack", "result"])
def test_worker_that_lost_its_attempt_never_overwrites_a_newer_one(client, repos, monkeypatch, pack_on, stage):
    pid, _ = approved_with_routes(client, repos)
    def take_over():  # another worker started a newer attempt after this one's lock session was lost
        with connect() as c:
            c.execute("UPDATE studio_api_specs SET attempts = attempts || %s WHERE project_id=%s",
                      (Jsonb([{"status": "running", "started_at": "newer"}]), pid))
    build = api_spec_evidence.build
    if stage == "pack":
        monkeypatch.setattr(api_spec_evidence, "build", lambda *args: (take_over(), build(*args))[1])
    else:
        monkeypatch.setattr(api_specs, "generate_api_spec",
                            lambda row, snapshot: (take_over(), api_specs.mock_api_spec(snapshot))[1:] + ({},))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "running" and row["result"] is None and row["error"] is None
    assert row["attempts"][-1] == {"status": "running", "started_at": "newer"}
    assert (row["evidence_pack"] is None) == (stage == "pack")


def tampered(pack, field, value):
    item = {**pack["evidence"][0], field: value}
    evidence = [item, *pack["evidence"][1:]]
    return {**pack, "evidence": evidence, "hash": api_spec_evidence.digest(evidence)}


FIELDS = [("quote", "changed"), ("sha256", "0" * 64), ("start_line", 2), ("path", "missing.py"), ("id", "code-x")]


@pytest.mark.parametrize("field,value", FIELDS)
def test_stored_pack_must_match_the_code_snapshot_when_reused(client, repos, monkeypatch, pack_on, field, value):
    pid, _ = approved_with_routes(client, repos)
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (_ for _ in ()).throw(ModelError("일시 오류")))
    api_specs.process_api_spec(pid, 1)
    pack = rows(pid)[0]["evidence_pack"]
    assert api_spec_evidence.fixed(pack, code_snapshot(pid))
    with connect() as c:  # same snapshot_id and a matching hash; only the excerpt differs from the code
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_api_specs SET status='queued',evidence_pack=%s WHERE project_id=%s",
                  (Jsonb(tampered(pack, field, value)), pid))
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: pytest.fail("must not generate"))
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["status"] == "failed" and "코드 기준" in rows(pid)[0]["error"]


def test_pack_is_checked_before_it_is_stored(client, repos, monkeypatch, pack_on):
    pid, _ = approved_with_routes(client, repos)
    build = api_spec_evidence.build
    monkeypatch.setattr(api_spec_evidence, "build", lambda *args: tampered(build(*args), "quote", "changed"))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "failed" and row["evidence_pack"] is None


def code_snapshot(pid):
    with connect() as c:
        return c.execute("SELECT s.id, s.analysis FROM studio_code_snapshots s JOIN studio_projects p "
                         "ON p.code_snapshot_id=s.id WHERE p.id=%s", (pid,)).fetchone()


def test_failed_spec_with_a_stored_pack_is_retried_through_the_api(client, repos, monkeypatch, pack_on):
    from test_assignments import auth
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (_ for _ in ()).throw(ModelError("일시 오류")))
    api_specs.process_api_spec(pid, 1)
    first = rows(pid)[0]
    assert first["status"] == "failed" and first["evidence_pack"]
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    assert client.get(path, headers=auth("dev")).json()["can_generate"]
    queued = client.post(path + "/generate", headers=auth("dev"))
    assert queued.status_code == 200 and queued.json()["status"] == "queued"
    monkeypatch.setattr(api_spec_evidence, "build", lambda *args: pytest.fail("must reuse the stored pack"))
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda row, snapshot: (reuse_citing_last(snapshot), {}))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] == first["evidence_pack"]
    assert [a["status"] for a in row["attempts"]] == ["failed", "completed"]
    value = client.get(path, headers=auth("dev")).json()
    assert value["result"]["retrieval"] == first["evidence_pack"]["retrieval"]
    assert value["result"]["spec"]["endpoints"][0]["evidence"][0]["evidence_id"] == first["evidence_pack"]["evidence"][-1]["id"]


def test_completed_row_from_010_reads_after_011(client, repos, monkeypatch):
    from pathlib import Path
    import app.db as db
    from test_assignments import auth
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", False)
    api_specs.process_api_spec(pid, 1)
    done = rows(pid)[0]
    migration = Path(db.__file__).parent.parent / "migrations/011_api_spec_evidence_pack.sql"
    try:
        with connect() as c:  # back to the 010 table, then the row as the 010 worker stored it
            c.execute("DROP TRIGGER studio_api_spec_pack_immutable ON studio_api_specs")
            c.execute("ALTER TABLE studio_api_specs DROP COLUMN evidence_pack")
            c.execute("DELETE FROM studio_api_specs WHERE project_id=%s", (pid,))
            c.execute("INSERT INTO studio_api_specs(project_id,version,status,result,attempts,provider,model,ai_mode,prompt_version) "
                      "VALUES (%s,1,'completed',%s,%s,%s,%s,%s,%s)",
                      (pid, Jsonb(done["result"]), Jsonb(done["attempts"]), done["provider"], done["model"],
                       done["ai_mode"], done["prompt_version"]))
    finally:
        with connect() as c:
            c.execute(migration.read_text())
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] is None
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["status"] == "completed" and set(value["result"]) == {"spec", "verification"}


def test_plan_without_features_is_not_searched(monkeypatch):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index", lambda c, snapshot: pytest.fail("must not read the index"))
    monkeypatch.setattr(source_knowledge, "embed", lambda *args: pytest.fail("must not embed"))
    pack = api_spec_evidence.build(NO_DB, SNAPSHOT, {**PLAN, "features": []})
    assert pack["retrieval"] == "none" and pack["evidence"] == [] and pack["hash"] == api_spec_evidence.digest([])


@pytest.mark.parametrize("count,timeout", [(1, 6), (10, 15), (40, 30)])
def test_batch_embedding_timeout_grows_with_the_queries_within_a_ceiling(monkeypatch, caplog, count, timeout):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    seen = []
    def embed(model, texts, timeout=5):
        seen.append(timeout)
        raise httpx.ReadTimeout("slow")
    monkeypatch.setattr(source_knowledge, "embed", embed)
    assert api_spec_evidence.embedded({"embedding_model": "m"}, ["q"] * count) is None
    assert seen == [timeout]
    assert "api_spec_pack_fallback reason=embedding type=ReadTimeout queries=%d" % count in caplog.text



# ---- consent scope (Q47) ----

def project_row(pid):
    with connect() as c:
        return c.execute("SELECT * FROM studio_projects WHERE id=%s", (pid,)).fetchone()


def test_consent_scope_is_recorded_and_part_of_the_fingerprint(client, repos):
    from app.source_api import CONSENT_SCOPE
    from test_business_planning import setup_business
    pid, source, snapshot, _ = setup_business(client, repos)
    assert project_row(pid)["code_consent_scope"] == CONSENT_SCOPE == "plan+stage_packs.v2"
    with connect() as c:
        assert c.execute("SELECT consent_scope FROM studio_source_publications WHERE source_id=%s",
                         (source,)).fetchone()["consent_scope"] == CONSENT_SCOPE
    preview = client.post(f"/api/sources/{source}/snapshots/{snapshot['id']}/preview", json={"idea": "주문 승인"}).json()
    assert preview["consent_scope"] == CONSENT_SCOPE
    from app.role_reviews import snapshot_hash
    assert preview["fingerprint"] == snapshot_hash([preview["context"], preview["model"], "주문 승인", CONSENT_SCOPE])
    publication = client.post(f"/api/sources/{source}/snapshots/{snapshot['id']}/publication-preview", json={}).json()
    assert publication["consent_scope"] == CONSENT_SCOPE


def test_project_from_an_older_publication_keeps_the_older_scope(client, repos):
    from test_business_planning import setup_business
    pid, source, _, body = setup_business(client, repos)
    with connect() as c:  # a publication confirmed before 011 has no scope
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_source_publications SET consent_scope=NULL WHERE source_id=%s", (source,))
    result = client.post("/api/projects", json={**body, "id": str(uuid4())})
    assert result.status_code == 201, result.text
    assert project_row(result.json()["id"])["code_consent_scope"] is None


def test_older_consent_scope_uses_base_evidence_only(client, repos, monkeypatch):
    from test_assignments import auth
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    with connect() as c:  # a project confirmed before API spec excerpts were in the scope
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_projects SET code_consent_scope=NULL WHERE id=%s", (pid,))
    monkeypatch.setattr(api_spec_evidence, "build", lambda *args: pytest.fail("must not build a pack"))
    seen = {}
    original = api_specs.generate_api_spec
    monkeypatch.setattr(api_specs, "generate_api_spec",
                        lambda row, snapshot: seen.setdefault("snapshot", snapshot) and original(row, snapshot))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] is None
    assert row["result"]["retrieval"] == "consent_scope"
    assert seen["snapshot"]["source_context"] == confirmed(pid)["source_context"]
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["result"]["retrieval"] == "consent_scope"


def test_project_scope_is_immutable(client, repos):
    pid, _ = approved_with_routes(client, repos)
    with pytest.raises(psycopg.errors.RaiseException), connect() as c:
        c.execute("UPDATE studio_projects SET code_consent_scope=NULL WHERE id=%s", (pid,))


# ---- review round 2 (Q48) ----

def test_lost_lock_session_cannot_register_an_attempt(client, repos):
    pid, _ = approved_with_routes(client, repos)
    with connect() as lock:
        lock.autocommit = True
        with connect() as killer:
            killer.execute("SELECT pg_terminate_backend(%s)", (lock.info.backend_pid,))
        with pytest.raises(psycopg.OperationalError):
            api_specs._process(pid, 1, lock)
    row = rows(pid)[0]
    assert row["status"] == "queued" and row["attempts"] == []


def test_attempt_is_registered_on_the_lock_connection(client, repos, monkeypatch, pack_on):
    pid, _ = approved_with_routes(client, repos)
    seen = []
    original = api_specs._process
    def process(project_id, version, lock):
        seen.append(lock.info.backend_pid)
        return original(project_id, version, lock)
    monkeypatch.setattr(api_specs, "_process", process)
    def generate(row, snapshot):
        with connect() as c:  # the attempt was committed by the lock-holding session
            holder = c.execute("SELECT pid FROM pg_locks WHERE locktype='advisory' AND granted").fetchone()["pid"]
        seen.append(holder)
        return api_specs.mock_api_spec(snapshot), {}
    monkeypatch.setattr(api_specs, "generate_api_spec", generate)
    api_specs.process_api_spec(pid, 1)
    assert seen[0] == seen[1] and rows(pid)[0]["status"] == "completed"


def test_excerpt_past_the_end_of_the_file_is_rejected():
    files = {"a.py": "line\n" * 20}
    snapshot = {"id": "s", "analysis": {"manifest": [{"path": "a.py", "sha256": "x"}], "files": files}}
    good = api_spec_evidence.evidence_item(snapshot, "a.py", 16, "\n".join(files["a.py"].split("\n")[16:32]), "x")
    past = api_spec_evidence.evidence_item(snapshot, "a.py", 48, "", "x")
    pack = lambda items: {"evidence": items}  # noqa: E731
    assert api_spec_evidence.fixed(pack([good]), snapshot)
    assert not api_spec_evidence.fixed(pack([past]), snapshot)
    blank = {"id": "s", "analysis": {"manifest": [{"path": "b.py", "sha256": "x"}], "files": {"b.py": "x\n" + "\n" * 40}}}
    assert not api_spec_evidence.fixed(pack([api_spec_evidence.evidence_item(blank, "b.py", 16, "\n" * 15, "x")]), blank)


def test_public_view_drops_pack_locations_that_no_longer_match_the_code(client, repos, monkeypatch, pack_on):
    from test_assignments import auth
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda row, snapshot: (reuse_citing_last(snapshot), {}))
    api_specs.process_api_spec(pid, 1)
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    assert client.get(path, headers=auth("dev")).json()["result"]["spec"]["endpoints"][0]["evidence"]
    pack = rows(pid)[0]["evidence_pack"]
    changed = {**pack["evidence"][-1], "quote": "changed"}
    evidence = [*pack["evidence"][:-1], changed]
    with connect() as c:  # hash recomputed: only the comparison with the code snapshot can catch it
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_api_specs SET evidence_pack=%s WHERE project_id=%s",
                  (Jsonb({**pack, "evidence": evidence, "hash": api_spec_evidence.digest(evidence)}), pid))
    assert client.get(path, headers=auth("dev")).json()["result"]["spec"]["endpoints"][0]["evidence"] == []


def test_vector_candidates_already_in_the_base_fall_back_to_keyword_graph(monkeypatch, caplog):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index",
                        lambda c, snapshot: {"graph": GRAPH, "embedding_model": "m"})
    monkeypatch.setattr(source_knowledge, "embed", lambda model, texts, timeout=5: ["[1]"] * len(texts))
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda *args: {"mapper/OrderMapper.xml": 0})
    quote = FILES["mapper/OrderMapper.xml"]
    held = api_spec_evidence.evidence_item(SNAPSHOT, "mapper/OrderMapper.xml", 0, quote, "x")
    plan = {**PLAN, "source_context": {"snapshot_id": "snap-1", "evidence": [held]}}
    pack = api_spec_evidence.build(NO_DB, SNAPSHOT, plan)
    assert pack["retrieval"] == "keyword_graph"
    assert "reason=no_code_candidates" in caplog.text
    assert "mapper/OrderMapper.xml" not in [item["path"] for item in pack["evidence"]]


def test_excerpts_are_normalized_once_per_pack(monkeypatch):
    calls = []
    original = api_spec_evidence.folded
    monkeypatch.setattr(api_spec_evidence, "folded", lambda excerpts: calls.append(1) or original(excerpts))
    monkeypatch.setattr(api_spec_evidence, "knowledge_index", lambda c, snapshot: None)
    features = [{"id": f"f{i}", "requirement_id": "r1", "title": "ORDER list", "description": ""} for i in range(3)]
    pack = api_spec_evidence.build(NO_DB, SNAPSHOT, {**PLAN, "features": features})
    assert calls == [1] and "web/OrderController.java" in [item["path"] for item in pack["evidence"]]
    normalized = api_spec_evidence.folded({"Web/Order.java": [(0, "List ORDERS", "x")]})
    assert api_spec_evidence.keyword_scores(normalized, "order list") == {("Web/Order.java", 0): 4 * 1 + 2}



# ---- consent scope re-review ----

@pytest.mark.parametrize("flag", [True, False])
def test_stored_pack_is_not_used_for_an_older_consent_scope(client, repos, monkeypatch, flag):
    pid, _ = approved_with_routes(client, repos)
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (_ for _ in ()).throw(ModelError("일시 오류")))
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["evidence_pack"]
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_projects SET code_consent_scope=NULL WHERE id=%s", (pid,))
        c.execute("UPDATE studio_api_specs SET status='queued' WHERE project_id=%s", (pid,))
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", flag)
    seen = {}
    monkeypatch.setattr(api_specs, "generate_api_spec",
                        lambda row, snapshot: (seen.setdefault("context", snapshot["source_context"]),
                                               api_specs.mock_api_spec(snapshot))[1:] + ({},))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["result"]["retrieval"] == "consent_scope"
    assert seen["context"] == confirmed(pid)["source_context"]


def publication_body(client, source, snapshot):
    preview = client.post(f"/api/sources/{source}/snapshots/{snapshot}/publication-preview", json={}).json()
    return preview, {"snapshot_id": snapshot, "fingerprint": preview["fingerprint"],
                     "design_profile": preview["design_profile"], "consent_scope": preview["consent_scope"],
                     "model": preview["model"]}


def test_publish_requires_the_confirmed_scope_and_model(client, repos, monkeypatch):
    from test_business_planning import setup_business
    _, source, snapshot, _ = setup_business(client, repos)
    url = f"/api/sources/{source}/publish"
    preview, body = publication_body(client, source, snapshot["id"])
    stale = {k: v for k, v in body.items() if k != "consent_scope"}  # a tab opened before the scope existed
    assert client.post(url, json=stale).status_code == 409
    assert client.post(url, json={**body, "consent_scope": "plan.v0"}).status_code == 409
    monkeypatch.setattr(settings(), "ai_mode", "live")
    preview, body = publication_body(client, source, snapshot["id"])
    assert preview["model"]
    shown = {**body, "model": {"provider": "old-provider", "model": "old-model"}}
    assert client.post(url, json=shown).status_code == 409
    assert client.post(url, json={**body, "model": None}).status_code == 409
    assert client.post(url, json=body).status_code == 200
