import copy
import json
import psycopg
import pytest
from psycopg.types.json import Jsonb

from app import api_spec_evidence, api_specs, role_reviews, source_knowledge, stage_evidence, worker
from app.config import settings
from app.db import connect
from app.review import review
from app.source_review import source_markdown
from app.worker import process
from test_api_spec_evidence import approved_with_routes, reuse_citing_last  # noqa: F401
from test_api_specs import confirmed, rows
from test_business_planning import job, setup_business
from test_source_planning import git, repos  # noqa: F401  (fixture)
from test_studio import approve, bundle

V1 = "plan+api_spec_pack.v1"


@pytest.fixture
def stage_on(monkeypatch):
    monkeypatch.setattr(settings(), "implementation_evidence_pack", True)
    monkeypatch.setattr(settings(), "review_evidence_pack", True)
    # Mock plans do not mention the fixture; search for its words so the packs have candidates.
    monkeypatch.setattr(api_spec_evidence, "queries", lambda plan: iter(["order handler"]))


def cite_pack(monkeypatch):
    """The mock implementation cites the last excerpt it received (a pack excerpt when there is a pack)."""
    original = worker.generate

    def generate(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "implementation":
            item = context["source_context"]["evidence"][-1]
            result["tasks"][0].update(evidence_ids=[item["id"]], existing_targets=[item["path"]])
            result["scope"][0]["evidence_ids"] = [item["id"]]
        return result, usage
    monkeypatch.setattr(worker, "generate", generate)


def routes_fixture(repos):
    lines = [f"def handler_{i}():\n    return 'order handler {i}'" for i in range(120)]
    (repos / "alpha" / "routes.py").write_text("\n".join(lines) + "\n")
    git(repos / "alpha", "add", "routes.py")
    git(repos / "alpha", "commit", "-qm", "routes")


def drafted(client, repos):
    """A business project whose first draft (with its implementation plan) is pending."""
    routes_fixture(repos)
    pid, source, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    return pid, source, job(client, pid, "generate")["proposal"]


def project_scope(pid, scope):
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_projects SET code_consent_scope=%s WHERE id=%s", (scope, pid))


def test_implementation_pack_is_on_and_review_pack_off_by_default():
    from app.config import Settings
    assert Settings().implementation_evidence_pack is True and Settings().review_evidence_pack is False


def test_implementation_pack_is_bounded_cited_and_kept(client, repos, monkeypatch, stage_on):
    cite_pack(monkeypatch)
    pid, _, proposal = drafted(client, repos)
    candidate = proposal["candidate"]
    pack = candidate["implementation_evidence"]
    base = candidate["source_context"]["evidence"]
    assert pack["version"] == "implementation_pack.v1" and pack["retrieval"] == "keyword"
    assert pack["snapshot_id"] == candidate["source_context"]["snapshot_id"]
    assert pack["hash"] == api_spec_evidence.digest(pack["evidence"])
    assert 0 < len(pack["evidence"]) <= 20
    assert sum(len(json.dumps(item, ensure_ascii=False).encode()) + 2 for item in pack["evidence"]) <= 16_000
    assert not {item["id"] for item in pack["evidence"]} & {item["id"] for item in base}
    paths = [item["path"] for item in pack["evidence"]]
    assert all(paths.count(path) <= 3 for path in paths) and "routes.py" in paths
    # The base evidence of the plan is unchanged; the task cites a pack excerpt and passes the server checks.
    assert candidate["source_context"] == bundle(client, pid)["revision"]["snapshot"]["source_context"]
    assert candidate["implementation"]["tasks"][0]["evidence_ids"] == [pack["evidence"][-1]["id"]]
    assert not [i for i in proposal["issues"] if i["severity"] == "blocking"], proposal["issues"]
    assert approve(client, pid, proposal).status_code == 200
    revision = confirmed(pid)
    assert revision["implementation_evidence"] == pack
    assert any(pack["evidence"][-1]["id"] in line for line in source_markdown(revision))
    # A later job keeps the stored pack: it is never rebuilt or changed.
    monkeypatch.setattr(stage_evidence, "implementation_pack", lambda *args: pytest.fail("must keep the pack"))
    revised = job(client, pid, "revise", "문구 수정")["proposal"]
    assert revised["candidate"]["implementation_evidence"] == pack
    assert not [i for i in revised["issues"] if i["severity"] == "blocking"], revised["issues"]


@pytest.mark.parametrize("case", ["flag_off", "older_scope", "api_spec_scope"])
def test_implementation_pack_needs_the_flag_and_the_stage_scope(client, repos, monkeypatch, stage_on, case):
    routes_fixture(repos)
    pid, _, _, _ = setup_business(client, repos)
    if case == "flag_off":
        monkeypatch.setattr(settings(), "implementation_evidence_pack", False)
    else:
        project_scope(pid, None if case == "older_scope" else V1)
    monkeypatch.setattr(stage_evidence, "implementation_pack", lambda *args: pytest.fail("must not build a pack"))
    process(bundle(client, pid)["job"]["id"])
    assert "implementation_evidence" not in job(client, pid, "generate")["proposal"]["candidate"]


def test_source_issues_keep_the_implementation_pack_unchanged(client, repos, monkeypatch, stage_on):
    cite_pack(monkeypatch)
    pid, _, proposal = drafted(client, repos)
    before = bundle(client, pid)["revision"]["snapshot"]
    candidate = proposal["candidate"]
    pack = candidate["implementation_evidence"]

    def blocking(before, candidate):
        return sorted({i["target"] for i in review(before, candidate)[0] if i["severity"] == "blocking"})

    assert blocking(before, candidate) == []
    task = candidate["implementation"]["tasks"][0]["id"]
    # Dropping the pack leaves the task citing an unknown excerpt.
    assert task in blocking(before, {k: v for k, v in candidate.items() if k != "implementation_evidence"})
    # A changed, foreign or relabelled pack is rejected.
    changed = {**pack, "evidence": pack["evidence"][:1], "hash": api_spec_evidence.digest(pack["evidence"][:1])}
    assert "implementation_evidence" in blocking(candidate, {**candidate, "implementation_evidence": changed})
    assert "implementation_evidence" in blocking(before, {**candidate, "implementation_evidence": {**pack, "hash": "x"}})
    assert "implementation_evidence" in blocking(before, {**candidate, "implementation_evidence": {**pack, "snapshot_id": "other"}})
    assert "implementation_evidence" in blocking(before, {**candidate, "implementation_evidence": {**pack, "version": "review_pack.v1"}})
    assert "implementation_evidence" in blocking(candidate, {k: v for k, v in candidate.items() if k != "implementation_evidence"})


def test_manual_edit_cannot_add_or_change_the_implementation_pack(client, repos, monkeypatch, stage_on):
    cite_pack(monkeypatch)
    pid, _, proposal = drafted(client, repos)
    path = f"/api/projects/{pid}/proposals"
    candidate = copy.deepcopy(proposal["candidate"])
    pack = candidate["implementation_evidence"]
    body = {"base_version": 0, "base_proposal_id": proposal["id"]}
    other = {**pack, "evidence": pack["evidence"][:1], "hash": api_spec_evidence.digest(pack["evidence"][:1])}
    assert client.post(path, json={**body, "snapshot": {**candidate, "implementation_evidence": other}}).status_code == 422
    assert client.post(path, json={**body, "snapshot": {**candidate, "implementation_evidence": None}}).status_code == 422
    candidate["prd"]["title"] = "직접 편집"
    edited = client.post(path, json={**body, "snapshot": candidate})
    assert edited.status_code == 201, edited.text
    assert edited.json()["candidate"]["implementation_evidence"] == pack


def test_api_spec_counts_the_implementation_pack_as_base(client, repos, monkeypatch, stage_on):
    from test_assignments import auth
    cite_pack(monkeypatch)
    pid, source, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    client.put(f"/api/sources/{source}/assignments/dev")
    implementation = confirmed(pid)["implementation_evidence"]["evidence"]
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", True)
    seen = {}

    def generate(row, snapshot):
        seen["ids"] = [item["id"] for item in snapshot["source_context"]["evidence"]]
        value = api_specs.mock_api_spec(snapshot)
        value["endpoints"][0].update(action="reuse", evidence=[
            {"evidence_id": implementation[-1]["id"], "quote": implementation[-1]["quote"]}])
        value["decision"] = "none"
        return value, {}
    monkeypatch.setattr(api_specs, "generate_api_spec", generate)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed", row["error"]
    assert not {item["id"] for item in row["evidence_pack"]["evidence"]} & {item["id"] for item in implementation}
    assert len(seen["ids"]) == len(set(seen["ids"]))
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["result"]["spec"]["endpoints"][0]["evidence"] == [
        {k: implementation[-1][k] for k in ("path", "start_line", "end_line")} | {"evidence_id": implementation[-1]["id"]}]


def test_api_spec_scope_projects_keep_the_api_spec_pack(client, repos, monkeypatch):
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", True)
    monkeypatch.setattr(api_spec_evidence, "queries", lambda plan: iter(["order handler"]))
    pid, _ = approved_with_routes(client, repos)
    project_scope(pid, V1)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["evidence_pack"] and row["result"]["retrieval"] == "keyword"



def test_restoring_a_revision_from_before_the_pack_keeps_the_pack(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    pack = confirmed(pid)["implementation_evidence"]
    zero = client.get(f"/api/projects/{pid}/revisions/0").json()["snapshot"]
    assert "implementation_evidence" not in zero
    restored = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 1, "snapshot": zero, "summary": "복원"})
    assert restored.status_code == 201, restored.text
    assert restored.json()["candidate"]["implementation_evidence"] == pack


# ---- role review pack ----

def reviewed(client, pid, monkeypatch, cite=True):
    """Review revision 1; the qa role cites the last review pack excerpt."""
    original = role_reviews.run_agent
    inputs = {}

    def agent(role, report):
        output, usage = original(role, report)
        inputs[role] = role_reviews.evidence_items(report["snapshot"], report.get("evidence_pack"))
        pack = report.get("evidence_pack")
        if cite and role == "qa" and pack:
            item = pack["evidence"][-1]
            output["findings"][0]["evidence"] = [{"target_id": item["id"], "quote": item["quote"][:200]}]
        return output, usage
    monkeypatch.setattr(role_reviews, "run_agent", agent)
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1})
    assert report.status_code == 201, report.text
    role_reviews.process_review(report.json()["id"])
    with connect() as c:
        row = c.execute("SELECT * FROM studio_reviews WHERE id=%s", (report.json()["id"],)).fetchone()
    return row, inputs


def test_review_pack_is_stored_beside_the_hashed_snapshot(client, repos, monkeypatch, stage_on):
    cite_pack(monkeypatch)
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, inputs = reviewed(client, pid, monkeypatch)
    pack = row["evidence_pack"]
    snapshot = confirmed(pid)
    assert row["status"] == "completed"
    assert row["snapshot"] == snapshot and row["snapshot_hash"] == role_reviews.snapshot_hash(snapshot)
    assert pack["version"] == "review_pack.v1" and stage_evidence.usable(pack, snapshot["source_context"], code(snapshot))
    known = {item["id"] for item in stage_evidence.base(snapshot)["evidence"]}
    assert snapshot["implementation_evidence"]["evidence"][0]["id"] in known
    assert pack["evidence"] and not {item["id"] for item in pack["evidence"]} & known
    assert known | {item["id"] for item in pack["evidence"]} <= set(inputs["qa"])
    with pytest.raises(psycopg.errors.RaiseException), connect() as c:
        c.execute("UPDATE studio_reviews SET evidence_pack='{}' WHERE id=%s", (row["id"],))
    # A retried role reuses the stored pack.
    with connect() as c:
        c.execute("UPDATE studio_review_agents SET status='failed' WHERE review_id=%s AND role='qa'", (row["id"],))
        c.execute("UPDATE studio_reviews SET status='partial' WHERE id=%s", (row["id"],))
    assert client.post(f"/api/projects/{pid}/reviews/{row['id']}/retry", json={"role": "qa"}).status_code == 200
    monkeypatch.setattr(stage_evidence, "review_pack", lambda *args: pytest.fail("must reuse the stored pack"))
    role_reviews.process_review(row["id"])
    with connect() as c:
        again = c.execute("SELECT status, evidence_pack FROM studio_reviews WHERE id=%s", (row["id"],)).fetchone()
    assert again == {"status": "completed", "evidence_pack": pack}
    # The author's view locates review pack citations (path and lines) instead of quoting them.
    item = pack["evidence"][-1]
    location = {k: item[k] for k in ("path", "start_line", "end_line")}
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    qa = next(agent for agent in view["agents"] if agent["role"] == "qa")
    assert qa["result"]["findings"][0]["evidence"] == [{"target_id": item["id"], **location}]
    assert {"evidence_id": item["id"], **location} in view["evidence_locations"]
    assert len(view["evidence_locations"]) == len(pack["evidence"])
    assert item["quote"] not in json.dumps(view, ensure_ascii=False)


def code(snapshot):
    with connect() as c:
        return c.execute("SELECT id, analysis FROM studio_code_snapshots WHERE id=%s",
                         (snapshot["source_context"]["snapshot_id"],)).fetchone()


def test_model_input_sends_each_excerpt_once(client, repos, monkeypatch, stage_on):
    cite_pack(monkeypatch)
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    seen = {}
    monkeypatch.setattr(settings(), "ai_mode", "live")
    monkeypatch.setattr(role_reviews, "structured_completion",
                        lambda stage, context, *args, **kwargs: seen.setdefault(stage, context) and (_ for _ in ()).throw(
                            role_reviews.ModelError("중단")))
    snapshot = confirmed(pid)
    pack = {"evidence": [{"id": "extra", "quote": "order handler"}]}
    report = {"provider": settings().llm_provider, "model": settings().model, "ai_mode": "live",
              "snapshot": snapshot, "evidence_pack": pack}
    with pytest.raises(role_reviews.ModelError):
        role_reviews.run_agent("qa", report)
    sent = seen["review_qa"]
    assert "implementation_evidence" not in sent["snapshot"] and "evidence" not in sent["snapshot"]["source_context"]
    assert sent["evidence_items"]["extra"] == {"quote": "order handler"}
    assert snapshot["implementation_evidence"]["evidence"][0]["id"] in sent["evidence_items"]


@pytest.mark.parametrize("case", ["flag_off", "older_scope", "api_spec_scope"])
def test_review_pack_needs_the_flag_and_the_stage_scope(client, repos, monkeypatch, stage_on, case):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    if case == "flag_off":
        monkeypatch.setattr(settings(), "review_evidence_pack", False)
    else:
        project_scope(pid, None if case == "older_scope" else V1)
    monkeypatch.setattr(stage_evidence, "review_pack", lambda *args: pytest.fail("must not build a pack"))
    row, inputs = reviewed(client, pid, monkeypatch, cite=False)
    assert row["status"] == "completed" and row["evidence_pack"] is None
    assert set(inputs["qa"]) == set(role_reviews.evidence_items(confirmed(pid)))


def test_stored_review_pack_is_not_used_for_an_older_scope(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch)
    assert row["evidence_pack"]
    project_scope(pid, V1)
    with connect() as c:
        c.execute("UPDATE studio_review_agents SET status='failed' WHERE review_id=%s AND role='qa'", (row["id"],))
        c.execute("UPDATE studio_reviews SET status='partial' WHERE id=%s", (row["id"],))
    assert client.post(f"/api/projects/{pid}/reviews/{row['id']}/retry", json={"role": "qa"}).status_code == 200
    original, item = role_reviews.run_agent, row["evidence_pack"]["evidence"][-1]

    def agent(role, report):  # qa cites the stored pack, which this scope does not cover
        assert report["evidence_pack"] is None
        output, usage = original(role, report)
        output["findings"][0]["evidence"] = [{"target_id": item["id"], "quote": item["quote"][:200]}]
        return output, usage
    monkeypatch.setattr(role_reviews, "run_agent", agent)
    role_reviews.process_review(row["id"])
    with connect() as c:
        qa = c.execute("SELECT status, error FROM studio_review_agents WHERE review_id=%s AND role='qa'",
                       (row["id"],)).fetchone()
    assert qa["status"] == "failed" and "근거" in qa["error"]


def test_tampered_review_pack_is_never_used(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch)
    pack = row["evidence_pack"]
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_reviews SET status='queued', evidence_pack=%s WHERE id=%s",
                  (Jsonb({**pack, "hash": "changed"}), row["id"]))
        c.execute("UPDATE studio_review_agents SET status='queued' WHERE review_id=%s AND role='qa'", (row["id"],))
    monkeypatch.setattr(role_reviews, "run_agent", lambda *args: pytest.fail("must not review with a changed pack"))
    # Fails once with a fixed message instead of raising (and being retried) forever.
    role_reviews.process_review(row["id"])
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    qa = next(agent for agent in view["agents"] if agent["role"] == "qa")
    assert view["status"] == "partial" and qa["status"] == "failed" and qa["error"] == role_reviews.PACK_MISMATCH
    assert role_reviews.process_review(row["id"]) is None  # nothing is waiting any more
    # The changed pack's locations are not shown; citations of it keep only their ID.
    assert view["evidence_locations"] == []
    cited = [e for agent in view["agents"] if agent["result"] for f in agent["result"]["findings"] for e in f["evidence"]
             if e["target_id"] == pack["evidence"][-1]["id"]]
    assert cited == [{"target_id": pack["evidence"][-1]["id"]}]


# ---- embedding with no transaction open ----

def vector_mode(monkeypatch, seen):
    monkeypatch.setattr(settings(), "source_embedding_url", "http://127.0.0.1:9")
    monkeypatch.setattr(api_spec_evidence, "knowledge_index",
                        lambda c, snapshot: {"graph": {"nodes": {}, "edges": []}, "embedding_model": "m"})

    def embed(model, texts, timeout=5):
        with connect() as c:
            seen.append(c.execute(
                "SELECT count(*) AS n FROM pg_stat_activity WHERE datname=current_database() "
                "AND pid<>pg_backend_pid() AND state LIKE 'idle in transaction%%'").fetchone()["n"])
        return ["[1]"] * len(texts)
    monkeypatch.setattr(source_knowledge, "embed", embed)
    monkeypatch.setattr(source_knowledge, "vector_paths", lambda c, snapshot_id, vector, excluded_names=(): {"routes.py": 0})


def test_stage_packs_embed_with_no_transaction_open(client, repos, monkeypatch, stage_on):
    routes_fixture(repos)
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    seen = []
    vector_mode(monkeypatch, seen)
    proposal = job(client, pid, "generate")["proposal"]
    assert proposal["candidate"]["implementation_evidence"]["retrieval"] == "vector_graph"
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch, cite=False)
    assert row["evidence_pack"]["retrieval"] == "vector_graph"
    assert seen == [0, 0]


# ---- evidence removal over base + implementation pack ----

def test_removal_rules_treat_the_implementation_pack_as_given_evidence():
    from app.api_spec_schema import ApiSpec, validate_api_spec
    from app.planning import validate_evidence
    from test_api_spec_schema import SNAPSHOT, endpoint, spec
    pack = {"evidence": [{"id": "impl-1", "path": "svc.py", "start_line": 1, "end_line": 1, "quote": "def order(): pass"}]}
    snapshot = stage_evidence.with_implementation({**SNAPSHOT, "implementation_evidence": pack})
    good, unknown, mismatch = ({"evidence_id": "impl-1", "quote": "def order"}, {"evidence_id": "nope", "quote": "def"},
                               {"evidence_id": "impl-1", "quote": "invented"})
    value = ApiSpec.model_validate(spec("none", endpoint(evidence=[good, unknown, mismatch]))).model_dump()
    assert validate_api_spec(value, snapshot) == {"unknown_evidence": {"api-1": ["nope"]}, "quote_mismatch": {"api-1": ["impl-1"]}}
    assert value["endpoints"][0]["evidence"] == [good]
    # Policies (worker passes base + pack as source_context): pack citations count, unbacked ones are removed.
    policy = {"id": "p", "statement": "기존 주문", "status": "confirmed", "origin": "existing_code", "replaces": [],
              "evidence": [{"kind": "code", "id": "impl-1", "quote": "def order"}, {"kind": "code", "id": "nope", "quote": "def"}]}
    removed = validate_evidence([policy], [], snapshot["source_context"])
    assert removed == [{"policy_id": "p", "evidence": [{"kind": "code", "id": "nope", "reason": "unknown_evidence"}], "downgraded": False}]
    assert policy["status"] == "confirmed"
