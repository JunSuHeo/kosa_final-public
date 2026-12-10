"""business.v15: policy calls overlap readiness and the draft stages (worker._process, planning_pipeline.in_background)."""
import threading
from uuid import uuid4

import pytest

from app import worker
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
