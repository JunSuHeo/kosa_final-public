"""business.v15: policy calls overlap readiness and the draft stages (worker._process, planning_pipeline.in_background)."""
import threading
from uuid import uuid4

import pytest

from app import business_review, main, simulation_recovery, worker
from app.config import settings
from app.db import connect
from test_business_readiness import conversation
from test_native_ui import mes  # noqa: F401
from test_studio import bundle

REQUEST = "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다."


class Crash(BaseException):
    """A worker killed mid-job: not handled as a job failure, so the job stays running."""


def start(client, mes, monkeypatch):
    monkeypatch.setattr(settings(), "draft_prefetch", False)
    pid = conversation(client, mes, monkeypatch, REQUEST)
    current = bundle(client, pid)
    request = [m for m in current["messages"] if m["role"] == "user"][-1]["content"]
    response = client.post(f"/api/projects/{pid}/jobs", json={
        "id": str(uuid4()), "base_version": 0, "kind": "generate", "request": request,
        "target_id": None, "base_proposal_id": None})
    assert response.status_code == 201, response.text
    assert response.json()["prompt_version"] == "business.v15"
    return pid, response.json()["id"]


def test_policy_calls_overlap_readiness_and_the_draft_and_join_before_implementation(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    generate = worker.generate
    started = {stage: threading.Event() for stage in ("policy_extract", "readiness", "policy_check", "prd")}
    calls, seen, lock = [], {}, threading.Lock()

    def overlapping(stage, context, model_job):
        with lock:
            calls.append(stage)
        if stage in started:
            started[stage].set()
        # Each waits for its partner to be in flight: run one after the other, they would time out.
        partner = {"readiness": "policy_extract", "policy_extract": "readiness", "policy_check": "prd", "prd": "policy_check"}.get(stage)
        if partner:
            assert started[partner].wait(5), f"{stage} did not overlap {partner}"
        result = generate(stage, context, model_job)
        if stage in {"policy_extract", "policy_check", "prd", "implementation", "experience"} and stage not in seen:
            seen[stage] = (context, result[0])
        return result

    monkeypatch.setattr(worker, "generate", overlapping)
    worker.process(jid)
    current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review", current["job"]
    extracted = seen["policy_extract"][1]["policies"]
    check_context, checked = seen["policy_check"]
    # policy_check reads what the serial order gives it: readiness done, policies not yet applied.
    assert "screen_decisions" in check_context and "planning_policies" not in check_context
    assert check_context["policies"] == extracted
    # Draft stages read the extracted policies; implementation and later the checked ones.
    assert seen["prd"][0]["planning_policies"] == extracted and "policy_gaps" not in seen["prd"][0]
    for stage in ("implementation", "experience"):
        if stage in seen:
            assert seen[stage][0]["planning_policies"] == checked["policies"]
            assert seen[stage][0]["policy_gaps"] == checked["gaps"]
    assert current["proposal"]["candidate"]["planning"]["policies"] == checked["policies"]
    partial = current["job"]["partial"]
    assert partial["policy_chunk_0"] == seen["policy_extract"][1] and partial["policy_check_0"] == checked
    assert partial["policy_basis"] == checked
    assert len(current["job"]["usage"]) == len(calls)  # every call's usage kept


def test_a_crash_mid_draft_resumes_without_repeating_finished_calls(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    generate = worker.generate
    calls = []

    def crash_at_flow(stage, context, model_job):
        calls.append(stage)
        if stage == "flow":
            raise Crash()
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", crash_at_flow)
    with pytest.raises(Crash):
        worker.process(jid)
    with connect() as c:
        stored = c.execute("SELECT status,partial FROM studio_jobs WHERE id=%s", (jid,)).fetchone()
    assert stored["status"].startswith("running")
    assert {"readiness_0", "policy_chunk_0", "prd", "features"} <= stored["partial"].keys()
    check_stored = "policy_check_0" in stored["partial"]

    calls.clear()
    monkeypatch.setattr(worker, "generate", lambda stage, context, model_job: (calls.append(stage), generate(stage, context, model_job))[1])
    worker.process(jid)
    current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review", current["job"]
    assert not {"readiness", "policy_extract", "prd", "features"} & set(calls)
    assert calls.count("policy_check") == (0 if check_stored else 1) and calls.count("flow") == 1
    assert current["proposal"]["candidate"]["planning"]["policies"] == current["job"]["partial"]["policy_check_0"]["policies"]


def test_business_v14_jobs_keep_the_serial_order(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    with connect() as c:  # a job stored before business.v15
        c.execute("UPDATE studio_jobs SET prompt_version='business.v14' WHERE id=%s", (jid,))
    generate = worker.generate
    calls = []
    monkeypatch.setattr(worker, "generate", lambda stage, context, model_job: (calls.append(stage), generate(stage, context, model_job))[1])
    worker.process(jid)
    assert bundle(client, pid)["job"]["status"] == "waiting_review"
    assert calls[:4] == ["readiness", "policy_extract", "policy_check", "prd"]


def test_implementation_runs_beside_experience_and_joins_before_the_semantic_review(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    generate = worker.generate
    started = {stage: threading.Event() for stage in ("implementation", "experience")}
    seen = {}

    def overlapping(stage, context, model_job):
        if stage in started:
            started[stage].set()
            partner = "experience" if stage == "implementation" else "implementation"
            assert started[partner].wait(5), f"{stage} did not overlap {partner}"
        if stage in {"experience", "semantic_review"} and stage not in seen:
            seen[stage] = context
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", overlapping)
    worker.process(jid)
    current = bundle(client, pid)
    assert current["job"]["status"] in {"waiting_review", "completed"}, current["job"]
    assert "implementation" not in seen["experience"]["candidate"]  # experience never read the IT plan
    assert seen["semantic_review"]["candidate"]["implementation"] == current["job"]["partial"]["implementation"]
    assert current["proposal"]["candidate"]["implementation"] == current["job"]["partial"]["implementation"]


def test_semantic_only_findings_skip_the_automatic_repair(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    generate = worker.generate
    calls = []

    def semantic_finding(stage, context, model_job):
        calls.append(stage)
        result, tokens = generate(stage, context, model_job)
        if stage == "semantic_review":
            target = context["candidate"]["features"][0]["id"]
            result = {**result, "conflicts": [], "issues": [
                *result["issues"], {"severity": "blocking", "target": target, "message": "업무 기준과 기능 설명이 다릅니다."}]}
        return result, tokens

    monkeypatch.setattr(worker, "generate", semantic_finding)
    worker.process(jid)
    current = bundle(client, pid)
    assert current["job"]["status"] in {"waiting_review", "completed"}, current["job"]
    assert "repair" not in calls and calls.count("experience") == 1 and calls.count("semantic_review") == 1
    with connect() as c:
        stored = c.execute("SELECT j.partial, p.issues FROM studio_jobs j JOIN studio_proposals p ON p.job_id=j.id "
                           "WHERE j.id=%s", (jid,)).fetchone()
    assert stored["partial"]["semantic_left_for_review"] is True
    assert "repair_result" not in stored["partial"] and "semantic_final" not in stored["partial"]
    assert any(i["message"] == "업무 기준과 기능 설명이 다릅니다." for i in stored["issues"])


def test_the_draft_job_stores_the_business_review_plan_so_prepare_needs_no_model_call(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    builds = []
    build = business_review.build

    def counted(*args, **kwargs):
        builds.append(kwargs.get("fallback", False))
        return build(*args, **kwargs)

    monkeypatch.setattr(business_review, "build", counted)
    monkeypatch.setattr(main, "needs_business_review", lambda row: business_review.PLAN_KEY not in row["review_answers"])
    worker.process(jid)
    with connect() as c:
        proposal = c.execute("SELECT id,review_answers FROM studio_proposals WHERE job_id=%s", (jid,)).fetchone()
    assert business_review.PLAN_KEY in proposal["review_answers"] and builds == [False]
    response = client.post(f"/api/projects/{pid}/proposals/{proposal['id']}/review/prepare")
    assert response.status_code == 200 and response.json() == {"ready": True}
    assert builds == [False]  # the planner's prepare found the plan


def test_a_plan_built_for_another_draft_is_not_stored(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    monkeypatch.setattr(main, "needs_business_review", lambda row: business_review.PLAN_KEY not in row["review_answers"])
    prepared = worker.prepared_review

    def stale(*args):
        row, plan = prepared(*args)
        assert plan is not None
        return {**row, "issues": [*row["issues"], {"severity": "warning", "target": "prd", "message": "다른 초안"}]}, plan

    monkeypatch.setattr(worker, "prepared_review", stale)
    worker.process(jid)
    with connect() as c:
        stored = c.execute("SELECT p.review_answers, j.status FROM studio_proposals p JOIN studio_jobs j ON j.id=p.job_id "
                           "WHERE p.job_id=%s", (jid,)).fetchone()
    assert business_review.PLAN_KEY not in stored["review_answers"] and stored["status"] == "waiting_review"


def test_simulation_only_blocking_checks_become_real_screen_checks_without_a_repair(client, mes, monkeypatch):
    pid, jid = start(client, mes, monkeypatch)
    generate, repair = worker.generate, simulation_recovery.repair
    calls = []

    def broken_table(snapshot):
        snapshot, notes = repair(snapshot)
        p = snapshot["planning"]
        sim = p["simulation"]
        sim["fields"].append({"id": "sim-broken-key", "label": "모의 번호", "type": "text", "initial": None, "options": [],
                              "required": False, "minimum": None, "maximum": None})
        sim["tables"].append({"id": "sim-broken", "block_id": "missing-block", "field_ids": ["sim-broken-key"], "rows": [],
                              "select_when": {"mode": "all", "conditions": []}, "selection_message": "", "policy_ids": []})
        p["scenarios"][0]["tables"] = [*p["scenarios"][0]["tables"], {"table_id": "sim-broken", "rows": [["1"]]}]
        return snapshot, notes

    monkeypatch.setattr(simulation_recovery, "repair", broken_table)
    monkeypatch.setattr(worker, "generate", lambda stage, context, model_job: (calls.append(stage), generate(stage, context, model_job))[1])
    worker.process(jid)
    current = bundle(client, pid)
    assert current["job"]["status"] in {"waiting_review", "completed"}, current["job"]
    assert "repair" not in calls and calls.count("experience") == 1 and calls.count("semantic_review") == 1
    with connect() as c:
        stored = c.execute("SELECT candidate, issues, review_answers FROM studio_proposals WHERE job_id=%s", (jid,)).fetchone()
    assert not any(i["severity"] == "blocking" and i["target"] == "sim-broken" for i in stored["issues"])
    assert "sim-broken" not in {t["id"] for t in stored["candidate"]["planning"]["simulation"]["tables"]}
    assert stored["candidate"]["planning"]["scenarios"][0]["status"] == "unsupported"
    assert simulation_recovery.DOWNGRADE_NOTE in stored["review_answers"]["_simulation_repairs"]["notes"]


def test_implementation_plan_drops_evidence_ids_the_code_snapshot_does_not_have():
    from app.source_review import prune_unknown_evidence

    evidence = [{"id": "code-1", "path": "src/a.py", "quote": "def save():"}]
    plan = {"scope": [{"area": "저장", "disposition": "apply", "reason": "", "evidence_ids": ["code-1", "code-x"]},
                      {"area": "조회", "disposition": "apply", "reason": "", "evidence_ids": ["code-y"]}],
            "tasks": [{"id": "task-1", "evidence_ids": ["code-x", "code-1"], "existing_targets": ["src/a.py#save", "src/b.py"]},
                      {"id": "task-2", "evidence_ids": ["code-y"], "existing_targets": ["src/a.py"]}]}
    pruned = prune_unknown_evidence(plan, evidence)
    assert plan["scope"][0]["evidence_ids"] == ["code-1", "code-x"]  # a new plan
    assert [(s["evidence_ids"], s["disposition"]) for s in pruned["scope"]] == [(["code-1"], "apply"), ([], "unverified")]
    assert [(t["evidence_ids"], t["existing_targets"]) for t in pruned["tasks"]] == [
        (["code-1"], ["src/a.py#save"]), ([], [])]
    assert prune_unknown_evidence(pruned, evidence) == pruned
