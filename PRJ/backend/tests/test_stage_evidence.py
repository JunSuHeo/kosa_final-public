import copy
import json
from uuid import uuid4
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

from app.api_spec_schema import MASK
from app.source_api import CONSENT_SCOPE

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


def project_scope_of(pid):
    with connect() as c:
        return c.execute("SELECT code_consent_scope FROM studio_projects WHERE id=%s", (pid,)).fetchone()["code_consent_scope"]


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
        inputs[role] = role_reviews.evidence_items(report["snapshot"], report.get("evidence_pack"), report.get("consent_scope"))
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
    known = {item["id"] for item in stage_evidence.base(snapshot, CONSENT_SCOPE)["evidence"]}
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
              "snapshot": snapshot, "evidence_pack": pack, "consent_scope": CONSENT_SCOPE}
    with pytest.raises(role_reviews.ModelError):
        role_reviews.run_agent("qa", report)
    sent = seen.pop("review_qa")
    assert "implementation_evidence" not in sent["snapshot"] and "evidence" not in sent["snapshot"]["source_context"]
    assert sent["evidence_items"]["extra"] == {"quote": "order handler"}
    assert snapshot["implementation_evidence"]["evidence"][0]["id"] in sent["evidence_items"]
    # A stored implementation pack under an older scope (moved or restored data) is never sent.
    with pytest.raises(role_reviews.ModelError):
        role_reviews.run_agent("qa", {**report, "evidence_pack": None, "consent_scope": V1})
    assert not {item["id"] for item in snapshot["implementation_evidence"]["evidence"]} & set(seen["review_qa"]["evidence_items"])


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
    assert set(inputs["qa"]) == set(role_reviews.evidence_items(confirmed(pid), None, project_scope_of(pid)))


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
        qa = c.execute("SELECT status, result FROM studio_review_agents WHERE review_id=%s AND role='qa'",
                       (row["id"],)).fetchone()
    assert qa["status"] == "completed" and qa["result"]["findings"][0]["evidence"] == []
    assert qa["result"]["evidence_removed"] == [{"finding": 0, "target_id": item["id"], "reason": "unknown_evidence"}]
    assert item["quote"][:200] not in json.dumps(qa["result"], ensure_ascii=False)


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
    items = [{"id": "impl-1", "path": "svc.py", "sha256": "0" * 64, "start_line": 1, "end_line": 1, "quote": "def order(): pass"}]
    pack = {"version": stage_evidence.IMPLEMENTATION_VERSION, "snapshot_id": "s", "retrieval": "keyword", "evidence": items,
            "hash": api_spec_evidence.digest(items)}
    snapshot = stage_evidence.with_implementation({**SNAPSHOT, "source_context": {**SNAPSHOT["source_context"], "snapshot_id": "s"},
                                                  "implementation_evidence": pack}, CONSENT_SCOPE)
    good, unknown, mismatch = ({"evidence_id": "impl-1", "quote": "def order"}, {"evidence_id": "nope", "quote": "def"},
                               {"evidence_id": "impl-1", "quote": "invented"})
    value = ApiSpec.model_validate(spec("none", endpoint(evidence=[good, unknown, mismatch]))).model_dump()
    assert validate_api_spec(value, snapshot) == {"unknown_evidence": {"api-1": ["nope"]}, "quote_mismatch": {"api-1": ["impl-1"]}}
    assert value["endpoints"][0]["evidence"] == [good]
    # Policies: the worker passes base evidence only (the pack is sent to the implementation stage alone), so a policy
    # citing a pack excerpt is treated like any other unknown evidence and removed.
    policy = {"id": "p", "statement": "기존 주문", "status": "confirmed", "origin": "existing_code", "replaces": [],
              "evidence": [{"kind": "code", "id": "code-1", "quote": "@app.get"}, {"kind": "code", "id": "impl-1", "quote": "def order"}]}
    removed = validate_evidence([policy], [], SNAPSHOT["source_context"])
    assert removed == [{"policy_id": "p", "evidence": [{"kind": "code", "id": "impl-1", "reason": "unknown_evidence"}], "downgraded": False}]
    assert policy["status"] == "confirmed"



# ---- review findings (gpt-reviewer on 3005d66) ----

def test_only_the_implementation_stage_sends_the_pack(client, repos, monkeypatch, stage_on):
    sent = []
    original = worker.generate

    def generate(stage, context, job):
        # Everything the model receives, not only source_context (experience and semantic_review get the candidate).
        sent.append((stage, json.dumps(context, ensure_ascii=False)))
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", generate)
    pid, _, proposal = drafted(client, repos)
    pack = {item["id"] for item in proposal["candidate"]["implementation_evidence"]["evidence"]}
    ids = lambda text: {name for name in pack if name in text}  # noqa: E731
    assert {"experience", "semantic_review"} <= {stage for stage, _ in sent}
    assert [stage for stage, text in sent if ids(text) or "implementation_evidence" in text] == ["implementation"]
    assert approve(client, pid, proposal).status_code == 200
    # Later jobs (a revise here) keep the stored pack but never send it.
    sent.clear()
    revised = job(client, pid, "revise", "문구 수정")["proposal"]["candidate"]
    assert sent and not [stage for stage, text in sent if ids(text) or "implementation_evidence" in text]
    assert {item["id"] for item in revised["implementation_evidence"]["evidence"]} == pack


def test_a_checkpointed_implementation_never_gains_a_pack(client, repos, monkeypatch, stage_on):
    monkeypatch.setattr(settings(), "implementation_evidence_pack", False)
    routes_fixture(repos)
    pid, _, _, _ = setup_business(client, repos)
    original, calls = worker.generate, []

    def fail_after_implementation(stage, context, job):
        calls.append(stage)
        if calls[-2:-1] == ["implementation"] and calls.count("implementation") == 1:
            raise RuntimeError("구현 단계 저장 직후 중단")
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", fail_after_implementation)
    process(bundle(client, pid)["job"]["id"])
    created = client.post(f"/api/projects/{pid}/jobs", json={"id": str(uuid4()), "base_version": 0, "kind": "generate",
                                                             "request": "정리한 업무로 기획해 주세요", "base_proposal_id": None})
    assert created.status_code == 201, created.text
    jid = created.json()["id"]
    process(jid)
    assert bundle(client, pid)["job"]["status"] == "failed", calls
    # The flag is turned on before the restart: the stored implementation result was written without a pack.
    monkeypatch.setattr(settings(), "implementation_evidence_pack", True)
    monkeypatch.setattr(stage_evidence, "implementation_pack", lambda *args: pytest.fail("must not add a pack"))
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='queued' WHERE id=%s", (jid,))
    process(jid)
    result = bundle(client, pid)
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert "implementation_evidence" not in result["proposal"]["candidate"]


def test_approval_keeps_the_pack_of_a_proposal_written_without_it(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    pack = confirmed(pid)["implementation_evidence"]
    edited = {**confirmed(pid), "prd": {**confirmed(pid)["prd"], "title": "직접 편집"}}
    created = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 1, "snapshot": edited, "summary": "편집"})
    assert created.status_code == 201, created.text
    with connect() as c:  # as written by an older API or worker during a rollback
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_proposals SET candidate=candidate - 'implementation_evidence' WHERE id=%s",
                  (created.json()["id"],))
    assert approve(client, pid, created.json(), 1).status_code == 200
    assert confirmed(pid, 2)["implementation_evidence"] == pack


def test_review_results_are_stored_without_pack_quotes_and_mask_copies(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    original = role_reviews.run_agent

    def agent(role, report):
        output, usage = original(role, report)
        if role == "qa":
            item, other = report["evidence_pack"]["evidence"][-1], report["evidence_pack"]["evidence"][0]
            quote = item["quote"][:200]
            line = next(text.strip() for text in other["quote"].splitlines() if len(text.strip()) >= 8)
            output["findings"][0].update(evidence=[{"target_id": item["id"], "quote": quote}],
                                         rationale=f"발췌 {'  '.join(quote.split())} 때문입니다.")
            # An excerpt nobody cited, copied with other spacing, and a short fragment (kept: under 8 characters).
            output["summary"] = f"{'   '.join(line.split())} / def a"
        return output, usage
    monkeypatch.setattr(role_reviews, "run_agent", agent)
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).json()
    role_reviews.process_review(report["id"])
    with connect() as c:
        row = c.execute("SELECT evidence_pack FROM studio_reviews WHERE id=%s", (report["id"],)).fetchone()
        stored = c.execute("SELECT result FROM studio_review_agents WHERE review_id=%s AND role='qa'",
                           (report["id"],)).fetchone()["result"]
    item = row["evidence_pack"]["evidence"][-1]
    # What an older API would return after a rollback holds no pack quote either.
    assert item["quote"][:200] not in json.dumps(stored, ensure_ascii=False)
    assert stored["findings"][0]["evidence"] == [
        {"target_id": item["id"], **{k: item[k] for k in ("path", "start_line", "end_line")}}]
    assert stored["summary"] == f"{MASK} / def a" and stored["findings"][0]["rationale"] == f"발췌 {MASK} 때문입니다."


def test_a_damaged_pack_fails_once_and_retry_starts_a_new_review(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).json()
    with connect() as c:
        c.execute("UPDATE studio_reviews SET evidence_pack='[1, 2]'::jsonb WHERE id=%s", (report["id"],))
    monkeypatch.setattr(role_reviews, "run_agent", lambda *args: pytest.fail("must not review with a damaged pack"))
    role_reviews.process_review(report["id"])
    view = client.get(f"/api/projects/{pid}/reviews?version=1")
    assert view.status_code == 200 and view.json()["status"] == "failed" and view.json()["evidence_locations"] == []
    assert {agent["error"] for agent in view.json()["agents"]} == {role_reviews.PACK_MISMATCH}
    # Retrying keeps the failed review (under another key) and reviews the same target anew.
    monkeypatch.undo()
    retried = client.post(f"/api/projects/{pid}/reviews/{report['id']}/retry", json={"role": "qa"})
    assert retried.status_code == 200 and retried.json()["id"] != report["id"]
    assert {agent["status"] for agent in retried.json()["agents"]} == {"queued"}
    with connect() as c:
        old = c.execute("SELECT target_key, evidence_pack FROM studio_reviews WHERE id=%s", (report["id"],)).fetchone()
    assert old == {"target_key": f"revision:1:replaced:{report['id']}", "evidence_pack": [1, 2]}
    assert client.get(f"/api/projects/{pid}/reviews?version=1").json()["id"] == retried.json()["id"]
    # Sending the replaced review's ID again returns the current review: no second replacement.
    again = client.post(f"/api/projects/{pid}/reviews/{report['id']}/retry", json={"role": "qa"})
    assert again.status_code == 200 and again.json()["id"] == retried.json()["id"]
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM studio_reviews WHERE project_id=%s", (pid,)).fetchone()["n"] == 2


def test_a_cited_id_outside_the_plan_and_pack_shows_no_quote(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch, cite=False)
    secret = "숨겨야 하는 이전 발췌 원문"
    with connect() as c:  # an older result citing an ID the stored pack no longer has
        result = c.execute("SELECT result FROM studio_review_agents WHERE review_id=%s AND role='qa'",
                           (row["id"],)).fetchone()["result"]
        result["findings"][0].update(evidence=[{"target_id": "ghost-1", "quote": secret}], rationale=f"{secret}입니다.")
        c.execute("UPDATE studio_review_agents SET result=%s WHERE review_id=%s AND role='qa'", (Jsonb(result), row["id"]))
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    assert secret not in json.dumps(view, ensure_ascii=False)
    qa = next(agent for agent in view["agents"] if agent["role"] == "qa")
    assert qa["result"]["findings"][0]["evidence"] == [{"target_id": "ghost-1"}]


def test_a_review_that_ran_without_a_pack_never_gains_one(client, repos, monkeypatch, stage_on):
    monkeypatch.setattr(settings(), "review_evidence_pack", False)
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch, cite=False)
    assert row["evidence_pack"] is None
    with connect() as c:
        c.execute("UPDATE studio_review_agents SET status='failed' WHERE review_id=%s AND role='qa'", (row["id"],))
        c.execute("UPDATE studio_reviews SET status='partial' WHERE id=%s", (row["id"],))
    monkeypatch.setattr(settings(), "review_evidence_pack", True)
    monkeypatch.setattr(stage_evidence, "review_pack", lambda *args: pytest.fail("must not add a pack on retry"))
    assert client.post(f"/api/projects/{pid}/reviews/{row['id']}/retry", json={"role": "qa"}).status_code == 200
    role_reviews.process_review(row["id"])
    with connect() as c:
        again = c.execute("SELECT status, evidence_pack FROM studio_reviews WHERE id=%s", (row["id"],)).fetchone()
    assert again == {"status": "completed", "evidence_pack": None}


def test_a_changed_model_setting_builds_no_review_pack(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).json()
    monkeypatch.setattr(settings(), "ai_mode", "live")
    monkeypatch.setattr(stage_evidence, "review_pack", lambda *args: pytest.fail("must check the model first"))
    role_reviews.process_review(report["id"])
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    assert view["status"] == "failed" and all("모델 설정" in agent["error"] for agent in view["agents"])


def test_an_older_scope_never_sends_or_counts_the_implementation_pack(client, repos, monkeypatch, stage_on):
    from test_assignments import auth
    pid, source, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    client.put(f"/api/sources/{source}/assignments/dev")
    implementation = confirmed(pid)["implementation_evidence"]["evidence"]
    project_scope(pid, V1)  # data moved in with an older consent
    monkeypatch.setattr(settings(), "api_spec_evidence_pack", False)  # base evidence only, so the check is exact
    seen = {}

    def generate(row, snapshot):
        seen["ids"] = {item["id"] for item in snapshot["source_context"]["evidence"]}
        value = api_specs.mock_api_spec(snapshot)
        value["endpoints"][0].update(action="reuse", evidence=[
            {"evidence_id": implementation[-1]["id"], "quote": implementation[-1]["quote"]}])
        value["decision"] = "none"
        return value, {}
    monkeypatch.setattr(api_specs, "generate_api_spec", generate)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "completed", row["error"]
    assert not seen["ids"] & {item["id"] for item in implementation}
    assert row["result"]["unknown_evidence"] == [{"endpoint_id": row["result"]["spec"]["endpoints"][0]["id"],
                                                 "evidence_ids": [implementation[-1]["id"]]}]
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["result"]["spec"]["endpoints"][0]["evidence"] == []


def test_api_spec_view_masks_quotes_copied_into_free_text(client, repos, monkeypatch):
    from test_assignments import auth
    pid, source = approved_with_routes(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")

    def generate(row, snapshot):
        value = reuse_citing_last(snapshot)
        value["summary"] = "근거: " + snapshot["source_context"]["evidence"][-1]["quote"]
        return value, {}
    monkeypatch.setattr(api_specs, "generate_api_spec", generate)
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["status"] == "completed", rows(pid)[0]["error"]
    quote = confirmed(pid)["source_context"]["evidence"][-1]["quote"]
    with connect() as c:  # a reason quoting an excerpt line with other spacing
        c.execute("UPDATE studio_api_specs SET result=jsonb_set(result, '{verification,reason}', to_jsonb(%s::text)) "
                  "WHERE project_id=%s", ("참고: " + "  ".join(quote.splitlines()[0].split()), pid))
    value = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev")).json()
    assert value["result"]["spec"]["summary"].rstrip() == "근거: " + MASK  # a trailing newline of the copy may stay
    assert value["result"]["verification"]["reason"] == "참고: " + MASK



# ---- re-review findings (gpt-reviewer on dd560f1) ----

def test_no_pack_decision_is_stored_before_the_first_implementation_call(client, repos, monkeypatch, stage_on):
    monkeypatch.setattr(settings(), "implementation_evidence_pack", False)
    routes_fixture(repos)
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    original = worker.generate

    def interrupted(stage, context, job):
        if stage == "implementation":
            raise RuntimeError("구현 호출 중 중단")
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", interrupted)
    created = client.post(f"/api/projects/{pid}/jobs", json={"id": str(uuid4()), "base_version": 0, "kind": "generate",
                                                             "request": "정리한 업무로 기획해 주세요", "base_proposal_id": None})
    jid = created.json()["id"]
    process(jid)
    with connect() as c:
        row = c.execute("SELECT status, partial FROM studio_jobs WHERE id=%s", (jid,)).fetchone()
    assert row["status"] == "failed" and row["partial"]["implementation_evidence"] is None
    monkeypatch.setattr(worker, "generate", original)
    monkeypatch.setattr(settings(), "implementation_evidence_pack", True)
    monkeypatch.setattr(stage_evidence, "implementation_pack", lambda *args: pytest.fail("decided: no pack"))
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='queued' WHERE id=%s", (jid,))
    process(jid)
    result = bundle(client, pid)
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert "implementation_evidence" not in result["proposal"]["candidate"]


def test_a_stored_json_null_review_pack_is_damaged(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).json()
    with connect() as c:
        c.execute("UPDATE studio_reviews SET evidence_pack='null'::jsonb WHERE id=%s", (report["id"],))
    monkeypatch.setattr(stage_evidence, "review_pack", lambda *args: pytest.fail("a stored value is never rebuilt"))
    monkeypatch.setattr(role_reviews, "run_agent", lambda *args: pytest.fail("must not review"))
    role_reviews.process_review(report["id"])
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    assert view["status"] == "failed" and {agent["error"] for agent in view["agents"]} == {role_reviews.PACK_MISMATCH}


def test_a_damaged_implementation_pack_is_never_merged(client, repos, monkeypatch, stage_on):
    pid, source, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    client.put(f"/api/sources/{source}/assignments/dev")
    with connect() as c:  # moved or restored data
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_revisions SET snapshot=jsonb_set(snapshot, '{implementation_evidence}', '[1]') "
                  "WHERE project_id=%s AND version=1", (pid,))
    # Starting a review is refused with the fixed message.
    started = client.post(f"/api/projects/{pid}/reviews", json={"version": 1})
    assert started.status_code == 422 and started.json()["detail"] == stage_evidence.DAMAGED
    # The worker stores a failed job with it; the API spec fails with it instead of retrying forever.
    result = job(client, pid, "revise", "문구 수정")
    assert result["job"]["status"] == "failed" and result["job"]["error"] == stage_evidence.DAMAGED
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["status"] == "failed" and rows(pid)[0]["error"] == stage_evidence.DAMAGED



# ---- third review (gpt-reviewer on b9d5a09) ----

def test_a_foreign_or_altered_implementation_pack_never_reaches_a_model(client, repos, monkeypatch, stage_on):
    pid, source, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    client.put(f"/api/sources/{source}/assignments/dev")
    pack = confirmed(pid)["implementation_evidence"]
    altered = copy.deepcopy(pack["evidence"])
    altered[0]["quote"] = "def altered():\n    return 'not in the pinned code'"
    # Well formed, same snapshot ID and a matching hash: only the pinned code shows it is not that code.
    stored = {**pack, "evidence": altered, "hash": api_spec_evidence.digest(altered)}
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_revisions SET snapshot=jsonb_set(snapshot, '{implementation_evidence}', %s) "
                  "WHERE project_id=%s AND version=1", (Jsonb(stored), pid))
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: pytest.fail("must not reach the model"))
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["status"] == "failed" and rows(pid)[0]["error"] == stage_evidence.DAMAGED
    report = client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).json()
    monkeypatch.setattr(role_reviews, "run_agent", lambda *args: pytest.fail("must not reach the model"))
    role_reviews.process_review(report["id"])
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    assert {agent["error"] for agent in view["agents"]} == {stage_evidence.DAMAGED}
    original = worker.generate

    def generate(stage, context, job):
        assert stage != "implementation", "must not reach the implementation model"
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", generate)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "failed" and result["job"]["error"] == stage_evidence.DAMAGED
    # A pack of another code snapshot is refused before anything starts.
    foreign = {**pack, "snapshot_id": "00000000-0000-0000-0000-000000000000"}
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_revisions SET snapshot=jsonb_set(snapshot, '{implementation_evidence}', %s) "
                  "WHERE project_id=%s AND version=1", (Jsonb(foreign), pid))
        c.execute("DELETE FROM studio_review_agents WHERE review_id=%s", (report["id"],))
        c.execute("DELETE FROM studio_reviews WHERE id=%s", (report["id"],))
    started = client.post(f"/api/projects/{pid}/reviews", json={"version": 1})
    assert started.status_code == 422 and started.json()["detail"] == stage_evidence.DAMAGED


@pytest.mark.parametrize("value", [{}, [], False, 0, ""])
def test_a_falsy_implementation_pack_is_damaged(client, repos, monkeypatch, stage_on, value):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    with connect() as c:
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_revisions SET snapshot=jsonb_set(snapshot, '{implementation_evidence}', %s) "
                  "WHERE project_id=%s AND version=1", (Jsonb(value), pid))
    started = client.post(f"/api/projects/{pid}/reviews", json={"version": 1})
    assert started.status_code == 422 and started.json()["detail"] == stage_evidence.DAMAGED
    with pytest.raises(stage_evidence.DamagedPack):
        stage_evidence.with_implementation(confirmed(pid), V1)


def test_pack_excerpts_copied_into_the_plan_are_masked_for_later_models(client, repos, monkeypatch, stage_on):
    sent = {}
    original = worker.generate
    copied = {}

    def generate(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "implementation":
            pack = job["partial"]["implementation_evidence"]["evidence"]
            line = next(text.strip() for text in pack[-1]["quote"].splitlines() if len(text.strip()) >= 8)
            copied["line"] = line
            result["current_behavior"] = f"현재 {line} 로 처리한다."
            result["tasks"][0]["implementation"] = f"{line} 를 고친다."
        else:
            sent[stage] = json.dumps(context, ensure_ascii=False)
        return result, usage
    monkeypatch.setattr(worker, "generate", generate)
    pid, _, proposal = drafted(client, repos)
    # The stored draft keeps what the implementation model wrote.
    assert copied["line"] in proposal["candidate"]["implementation"]["current_behavior"]
    for stage in ("experience", "semantic_review"):
        assert copied["line"] not in sent[stage] and MASK in sent[stage], stage


def test_a_review_pack_id_wins_over_a_plan_item_with_the_same_id(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    row, _ = reviewed(client, pid, monkeypatch, cite=False)
    item = row["evidence_pack"]["evidence"][-1]
    with connect() as c:  # a plan item that happens to carry the pack excerpt's ID
        snapshot = c.execute("SELECT snapshot FROM studio_reviews WHERE id=%s", (row["id"],)).fetchone()["snapshot"]
        snapshot["requirements"][0]["id"] = item["id"]
        c.execute("SET session_replication_role=replica")
        c.execute("UPDATE studio_reviews SET snapshot=%s WHERE id=%s", (Jsonb(snapshot), row["id"]))
        result = c.execute("SELECT result FROM studio_review_agents WHERE review_id=%s AND role='qa'",
                           (row["id"],)).fetchone()["result"]
        result["findings"][0]["evidence"] = [{"target_id": item["id"], "quote": item["quote"][:200]}]
        c.execute("UPDATE studio_review_agents SET result=%s WHERE review_id=%s AND role='qa'", (Jsonb(result), row["id"]))
    view = client.get(f"/api/projects/{pid}/reviews?version=1").json()
    qa = next(agent for agent in view["agents"] if agent["role"] == "qa")
    assert qa["result"]["findings"][0]["evidence"] == [
        {"target_id": item["id"], **{k: item[k] for k in ("path", "start_line", "end_line")}}]
    # A new pack never takes an ID a plan item already has.
    built = {"version": stage_evidence.REVIEW_VERSION, "snapshot_id": "s", "retrieval": "keyword",
             "evidence": [{"id": "taken"}, {"id": "free"}], "hash": "x"}
    monkeypatch.setattr(stage_evidence, "_build", lambda *args: built)
    pack = stage_evidence.review_pack(None, None, confirmed(pid), CONSENT_SCOPE, {"taken"})
    assert pack["evidence"] == [{"id": "free"}] and pack["hash"] == api_spec_evidence.digest([{"id": "free"}])


def test_masking_changes_free_text_fields_only():
    review = {"summary": "see suggestion", "reviewed_checks": ["a"],
              "findings": [{"severity": "suggestion", "title": "suggestion", "rationale": "x", "recommendation": "y",
                            "acceptance": ["suggestion"], "evidence": [{"target_id": "suggestion", "quote": "suggestion"}]}]}
    role_reviews.conceal(review, set(), [])  # an unknown ID: its quote is dropped and masked in the free text
    finding = review["findings"][0]
    assert finding["severity"] == "suggestion" and finding["evidence"] == [{"target_id": "suggestion"}]
    assert (review["summary"], finding["title"], finding["acceptance"]) == (f"see {MASK}", MASK, [MASK])
    endpoint = {"id": "api-1", "action": "reuse", "method": "GET", "path": "/items", "current": None,
                "title": "unconfirmed", "description": "unconfirmed", "change_summary": "", "feature_ids": ["f"],
                "auth": "x", "request_fields": [], "responses": [{"status": 200, "description": "unconfirmed", "fields": []}],
                "evidence": [{"evidence_id": "code-1", "quote": "unconfirmed"}]}
    result = {"spec": {"summary": "unconfirmed", "decision": "none", "decision_reason": "r", "endpoints": [endpoint],
                       "assumptions": [], "open_questions": []},
              "verification": {"version": "v", "decision": "none", "reason": "all unconfirmed",
                               "endpoints": {"api-1": {"status": "unconfirmed", "reason": "unconfirmed"}}}}
    public = api_specs._public_result(result, {"evidence": [{"id": "code-1", "path": "a.py", "start_line": 1,
                                                              "end_line": 1, "quote": "unconfirmed"}]})
    assert public["verification"]["endpoints"]["api-1"] == {"status": "unconfirmed", "reason": "unconfirmed"}
    assert public["verification"]["reason"] == f"all {MASK}" and public["spec"]["summary"] == MASK
    assert public["spec"]["endpoints"][0]["responses"][0] == {"status": 200, "description": MASK, "fields": []}


def test_a_missing_code_snapshot_fails_the_excerpt_check(client, repos, monkeypatch, stage_on):
    pid, _, proposal = drafted(client, repos)
    snapshot = proposal["candidate"]
    assert stage_evidence.implementation(snapshot) == snapshot["implementation_evidence"]
    assert stage_evidence.implementation(snapshot, code(snapshot)) == snapshot["implementation_evidence"]
    with pytest.raises(stage_evidence.DamagedPack):
        stage_evidence.implementation(snapshot, None)  # the pinned code row was not found
