import time
from uuid import uuid4

from app import business_readiness, worker
from app.config import settings
from app.db import connect
from test_business_planning import job, start
from test_business_readiness import conversation
from test_source_planning import source_body
from test_native_ui import mes  # noqa: F401
from test_studio import bundle

REQUEST = "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다."


def conversations(client, mes, monkeypatch, *ideas):
    """Projects of one published source, each after its first conversation turn."""
    first = conversation(client, mes, monkeypatch, ideas[0])
    publication = bundle(client, first)["project"]["source_publication_id"]
    pids = [first]
    for idea in ideas[1:]:
        pid = start(client, source_body(mes[0], {"id": mes[1]}, start_mode="conversation",
                                        source_publication_id=publication, idea=idea))
        worker.process(bundle(client, pid)["job"]["id"])
        pids.append(pid)
    return pids


def prefetches(pid):
    with connect() as c:
        return c.execute("SELECT * FROM studio_jobs WHERE project_id=%s AND status LIKE 'prefetch%%'", (pid,)).fetchall()


def messages(pid):
    with connect() as c:
        return c.execute("SELECT count(*) AS n FROM studio_messages WHERE project_id=%s", (pid,)).fetchone()["n"]


def press_generate(client, pid, request_id=None):
    """What the '상세 기획 만들기' button sends (App.tsx writeDraft): the latest user message."""
    current = bundle(client, pid)
    request = [m for m in current["messages"] if m["role"] == "user"][-1]["content"]
    response = client.post(f"/api/projects/{pid}/jobs", json={
        "id": request_id or str(uuid4()), "base_version": current["project"]["current_version"], "kind": "generate",
        "request": request, "target_id": None, "base_proposal_id": None})
    assert response.status_code == 201, response.text
    return response.json()


def counting(monkeypatch, fail=False):
    calls = []
    generate = worker.generate

    def counted(stage, context, model_job):
        calls.append(stage)
        if fail:
            raise AssertionError(f"unexpected model call {stage}")
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", counted)
    return calls


def test_question_free_turn_prefetches_an_invisible_draft_that_the_button_adopts(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, REQUEST)
    discussion = bundle(client, pid)["job"]
    assert discussion["kind"] == "discuss" and discussion["partial"]["discussion"]["questions"] == []
    prefetch, = prefetches(pid)
    assert prefetch["status"] == "prefetch_queued" and prefetch["prompt_version"] == "business.v15"
    before = messages(pid)
    with connect() as c:
        assert [row["id"] for row in worker.ready_jobs(c)] == [prefetch["id"]]
    calls = counting(monkeypatch)
    worker.process(prefetch["id"])
    ready, = prefetches(pid)
    assert ready["status"] == "prefetch_ready" and "semantic_initial" in ready["partial"]
    assert "readiness" in calls[:2] and "policy_extract" in calls[:2]  # concurrent (business.v15)
    # Invisible: no message, no proposal, the bundle and the list still show the finished conversation.
    current = bundle(client, pid)
    assert messages(pid) == before and current["proposal"] is None
    assert current["job"]["id"] == discussion["id"]
    listed, = [p for p in client.get("/api/projects").json() if p["id"] == pid]
    assert listed["progress_status"] == "conversation"
    with connect() as c:
        assert worker.ready_jobs(c) == []

    accepted = press_generate(client, pid)
    assert accepted["status"] == "queued" and accepted["usage"] == ready["usage"]
    assert prefetches(pid) == [] and messages(pid) == before
    calls = counting(monkeypatch, fail=True)
    worker.process(accepted["id"])
    current = bundle(client, pid)
    assert calls == []
    assert current["job"]["id"] == accepted["id"] and current["job"]["status"] == "waiting_review", current["job"]
    assert current["proposal"]["job_id"] == accepted["id"]
    assert messages(pid) == before + 1  # only the draft-ready reply


def test_prefetch_does_not_block_or_preempt_user_jobs(client, mes, monkeypatch):
    first, pid = conversations(client, mes, monkeypatch, REQUEST, REQUEST)
    waiting, = prefetches(first)
    prefetch, = prefetches(pid)
    # Not in progress: a new conversation turn is accepted (no 409) and discards the prefetch of its project.
    turn = client.post(f"/api/projects/{pid}/jobs", json={"base_version": 0, "kind": "discuss", "request": "추가 설명입니다."})
    assert turn.status_code == 201, turn.text
    assert prefetches(pid) == []
    with connect() as c:  # user jobs come first, prefetches after them
        assert [str(row["id"]) for row in worker.ready_jobs(c)] == [turn.json()["id"], str(waiting["id"])]
    worker.process(turn.json()["id"])
    again, = prefetches(pid)
    assert again["partial"]["history_cutoff"] > prefetch["partial"]["history_cutoff"]


def test_questions_or_source_blocker_start_no_prefetch(client, mes, monkeypatch):
    asked, blocked = conversations(client, mes, monkeypatch, "일일 작업량을 한눈에 보는 신규 화면을 만들고 싶어요.",
                                   "생산계획 등록 원본 표의 발주번호 열을 삭제해 주세요.")
    assert bundle(client, asked)["job"]["partial"]["discussion"]["questions"]
    assert prefetches(asked) == []
    assert bundle(client, blocked)["job"]["partial"]["discussion"]["source_blocker"] == business_readiness.UNSUPPORTED_CHANGE
    assert prefetches(blocked) == []


def test_flag_off_starts_no_prefetch(client, mes, monkeypatch):
    monkeypatch.setattr(settings(), "draft_prefetch", False)
    pid = conversation(client, mes, monkeypatch, REQUEST)
    assert prefetches(pid) == []


def test_prefetch_that_needs_a_question_or_fails_ends_silently(client, mes, monkeypatch):
    pid, second = conversations(client, mes, monkeypatch, REQUEST, REQUEST)
    prefetch, = prefetches(pid)
    before = messages(pid)
    generate = worker.generate

    def asks(stage, context, model_job):
        if stage == "readiness":
            return {"questions": [{"key": "q", "title": "어느 업무인가요?", "options": ["조회", "입력"]}],
                    "screens": [], "source_blocker": None}, {"stage": stage}
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", asks)
    worker.process(prefetch["id"])
    assert prefetches(pid) == [] and messages(pid) == before
    assert bundle(client, pid)["job"]["status"] == "completed"

    prefetch, = prefetches(second)

    def broken(stage, context, model_job):
        raise RuntimeError("모델 오류")

    monkeypatch.setattr(worker, "generate", broken)
    worker.process(prefetch["id"])
    assert prefetches(second) == []
    assert bundle(client, second)["job"]["status"] == "completed"


def test_mismatched_request_or_base_discards_the_prefetch(client, mes, monkeypatch):
    pid, other = conversations(client, mes, monkeypatch, REQUEST, REQUEST)
    worker.process(prefetches(pid)[0]["id"])
    calls = counting(monkeypatch)
    # A different request stores a new user message, so the inputs differ: the draft is made anew.
    draft = job(client, pid, "generate", "다른 요청으로 상세 기획을 만들어 주세요.")
    assert prefetches(pid) == []
    assert draft["job"]["status"] == "waiting_review", draft["job"]
    assert "readiness" in calls and "prd" in calls

    prefetch, = prefetches(other)
    worker.process(prefetch["id"])
    with connect() as c:  # a prefetch made for another base revision
        c.execute("UPDATE studio_jobs SET base_version=1 WHERE id=%s", (prefetch["id"],))
    accepted = press_generate(client, other)
    assert prefetches(other) == [] and accepted["usage"] == []


def test_running_prefetch_becomes_the_users_job_without_losing_its_call(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, REQUEST)
    prefetch, = prefetches(pid)
    before = messages(pid)
    generate = worker.generate
    calls, accepted, request_id = [], {}, str(uuid4())

    def click_during_flow(stage, context, model_job):
        calls.append(stage)
        if stage == "flow" and not accepted:
            accepted.update(press_generate(client, pid, request_id))
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", click_during_flow)
    worker.process(prefetch["id"])
    # The click turned the running prefetch into the user's job: same row, user status, the flow call kept.
    assert accepted["id"] == str(prefetch["id"]) and accepted["status"] == "running"
    assert prefetches(pid) == []
    current = bundle(client, pid)
    assert current["job"]["id"] == accepted["id"] and current["job"]["status"] == "waiting_review", current["job"]
    assert current["proposal"]["job_id"] == accepted["id"]
    assert calls.count("flow") == 1 and len(current["job"]["usage"]) == len(calls)
    assert messages(pid) == before + 1  # only the draft-ready reply
    # A retried click (same request ID) is the same job, not a 409.
    assert press_generate(client, pid, request_id)["id"] == accepted["id"]
    calls.clear()
    worker.process(accepted["id"])
    assert calls == []


def test_prefetch_taken_over_after_wireframes_shows_the_draft_at_the_next_call(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, REQUEST)
    prefetch, = prefetches(pid)
    generate = worker.generate
    calls, accepted, seen = [], {}, {}

    def click_during_experience(stage, context, model_job):
        calls.append(stage)
        if stage == "experience" and not accepted:
            assert bundle(client, pid)["proposal"] is None  # still an invisible prefetch
            accepted.update(press_generate(client, pid))
        elif accepted and not seen:
            seen.update(bundle(client, pid))
            seen["stage"] = stage
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", click_during_experience)
    worker.process(prefetch["id"])
    assert accepted["id"] == str(prefetch["id"]) and accepted["status"] == "running"
    # Shown before the next post-processing call, while the job still runs.
    assert seen["stage"] == "semantic_review"
    assert seen["job"]["status"] == "running" and seen["proposal"]["job_id"] == accepted["id"]
    assert seen["proposal"]["validation"]["state"] == "running" and "planning" not in seen["proposal"]["candidate"]
    final = bundle(client, pid)
    assert final["job"]["status"] == "waiting_review" and final["proposal"]["id"] == seen["proposal"]["id"]
    assert calls.count("experience") == calls.count("semantic_review")  # nothing lost or repeated


def test_prefetch_taken_over_during_a_long_call_shows_the_draft_before_the_call_returns(client, mes, monkeypatch):
    monkeypatch.setattr(worker, "SHOW_POLL_SECONDS", 0.05)
    pid = conversation(client, mes, monkeypatch, REQUEST)
    prefetch, = prefetches(pid)
    generate = worker.generate
    accepted, seen = {}, {}

    def slow_experience(stage, context, model_job):
        if stage == "experience" and not accepted:
            accepted.update(press_generate(client, pid))
            for _ in range(100):  # a long call (repair takes ~30 s live): the draft appears while it runs
                current = bundle(client, pid)
                if current["proposal"]:
                    seen.update(current)
                    break
                time.sleep(0.05)
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", slow_experience)
    worker.process(prefetch["id"])
    assert accepted["id"] == str(prefetch["id"])
    assert seen["job"]["status"] == "running" and seen["proposal"]["job_id"] == accepted["id"]
    assert seen["proposal"]["validation"]["state"] == "running" and "planning" not in seen["proposal"]["candidate"]
    final = bundle(client, pid)
    assert final["job"]["status"] == "waiting_review" and final["proposal"]["id"] == seen["proposal"]["id"]


def test_queued_prefetch_becomes_the_users_job(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, REQUEST)
    prefetch, = prefetches(pid)
    accepted = press_generate(client, pid)
    assert accepted["id"] == str(prefetch["id"]) and accepted["status"] == "queued"
    assert prefetches(pid) == []
    with connect() as c:  # polled as a user job
        assert [str(row["id"]) for row in worker.ready_jobs(c)] == [accepted["id"]]
    worker.process(accepted["id"])
    current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review" and current["proposal"]["job_id"] == accepted["id"]


def blocked_while_finishing(client, pid):
    """Every way to change or review the shown draft while its post-processing runs."""
    current = bundle(client, pid)
    proposal = current["proposal"]
    url = f"/api/projects/{pid}/proposals/{proposal['id']}"
    token = proposal["review_token"]
    responses = {
        "approve": client.post(url + "/approve", json={"expected_version": 0, "acknowledge_warnings": True,
                                                       "review_token": token}),
        "reject": client.post(url + "/reject", json={"expected_version": 0}),
        "edit": client.post(f"/api/projects/{pid}/proposals", json={
            "base_version": 0, "snapshot": proposal["candidate"], "base_proposal_id": proposal["id"]}),
        "revise": client.post(f"/api/projects/{pid}/jobs", json={
            "base_version": 0, "kind": "revise", "request": "라벨을 바꿔 주세요.", "base_proposal_id": proposal["id"]}),
        "prepare": client.post(url + "/review/prepare"),
        "apply": client.post(url + "/review/apply", json={"id": str(uuid4()), "token": token}),
        "feedback": client.post(url + "/question-feedback", json={"result": "appropriate"}),
    }
    return current, {name: response.status_code for name, response in responses.items()}


def test_draft_is_shown_before_post_processing_and_replaced_when_it_ends(client, mes, monkeypatch):
    monkeypatch.setattr(settings(), "draft_prefetch", False)
    pid = conversation(client, mes, monkeypatch, REQUEST)
    before = messages(pid)
    accepted = press_generate(client, pid)
    generate = worker.generate
    seen = {}

    def during_post_processing(stage, context, model_job):
        if stage == "experience" and not seen:
            seen["bundle"], seen["codes"] = blocked_while_finishing(client, pid)
            seen["messages"] = messages(pid)
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", during_post_processing)
    worker.process(accepted["id"])
    shown = seen["bundle"]
    assert shown["job"]["status"] == "running" and shown["proposal"]["job_id"] == accepted["id"]
    assert "planning" not in shown["proposal"]["candidate"] and shown["proposal"]["candidate"]["screens"]
    assert shown["proposal"]["validation"]["state"] == "running"
    assert shown["question_feedback"] is None and seen["messages"] == before
    assert seen["codes"] == dict.fromkeys(seen["codes"], 409), seen["codes"]
    final = bundle(client, pid)
    assert final["job"]["status"] == "waiting_review"
    assert final["proposal"]["id"] == shown["proposal"]["id"]  # the same row now holds the checked candidate
    assert final["proposal"]["candidate"]["planning"] and final["proposal"]["validation"]["state"] != "running"
    assert messages(pid) == before + 1
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM studio_proposals WHERE project_id=%s", (pid,)).fetchone()["n"] == 1


def test_failed_or_cancelled_post_processing_withdraws_the_shown_draft(client, mes, monkeypatch):
    monkeypatch.setattr(settings(), "draft_prefetch", False)
    pid = conversation(client, mes, monkeypatch, REQUEST)
    accepted = press_generate(client, pid)
    generate = worker.generate
    shown = {}

    def fails_after_draft(stage, context, model_job):
        if stage == "experience":
            shown.update(bundle(client, pid))
            raise RuntimeError("모델 오류")
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", fails_after_draft)
    worker.process(accepted["id"])
    assert shown["proposal"]["job_id"] == accepted["id"]
    current = bundle(client, pid)
    # Unchecked, it is not kept: the project is as after any failed first draft and can generate again.
    assert current["job"]["status"] == "failed" and current["proposal"] is None
    assert current["ai_revision"]["has_draft"] is False

    retry = press_generate(client, pid)

    def cancels_after_draft(stage, context, model_job):
        if stage == "experience" and not shown.get("cancelled"):
            shown["cancelled"] = client.post(f"/api/projects/{pid}/jobs/{retry['id']}/cancel").status_code
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", cancels_after_draft)
    worker.process(retry["id"])
    current = bundle(client, pid)
    assert shown["cancelled"] == 200
    assert current["job"]["status"] == "cancelled" and current["proposal"] is None
