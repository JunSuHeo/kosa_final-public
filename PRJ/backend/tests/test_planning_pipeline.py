import copy
import pytest
from app import main, worker
from app.db import connect
from app.planning import validate_evidence, planning_issues
from app.schema import validate_snapshot
from app.main import markdown
from app.shared_api import public_snapshot
from test_source_planning import repos
from test_business_planning import setup_business, job
from test_studio import bundle, approve

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


def ready(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    worker.process(bundle(client, pid)["job"]["id"])
    return pid


def test_enhanced_snapshot_export_provenance_and_references(client, repos):
    pid = ready(client, repos)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]
    snap = result["proposal"]["candidate"]
    assert snap["planning"]["policies"] and snap["planning"]["scenarios"]
    assert not [i for i in validate_snapshot(snap) if i["severity"] == "blocking"]
    assert all("elapsed_seconds" in u for u in result["job"]["usage"])
    assert "검수 시나리오" in markdown(snap)
    from app.role_reviews import evidence_items
    items = evidence_items(snap)
    assert snap["planning"]["policies"][0]["id"] in items
    assert snap["planning"]["scenarios"][0]["id"] in items
    shared = public_snapshot(snap, result["project"])
    assert all(not p["evidence"] for p in shared["planning"]["policies"])
    assert "history_cutoff" not in str(shared)
    invalid = copy.deepcopy(snap)
    invalid["screens"][0]["blocks"] = []
    assert any(i["severity"] == "blocking" for i in planning_issues(invalid))
    assert approve(client, pid, result["proposal"]).status_code == 200
    exported = client.get(f"/api/projects/{pid}/revisions/1/export?format=json").json()
    assert exported["snapshot"]["planning"] == snap["planning"]


def test_long_history_includes_old_messages_and_resume_uses_checkpoints(client, repos, monkeypatch):
    pid = ready(client, repos)
    with connect() as c:
        old_id = c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user','오래된 정책은 보존해야 합니다') RETURNING id", (pid,)).fetchone()["id"]
        for _ in range(35):
            c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)", (pid, "대화 내용 " * 400))
    original = worker.generate
    calls = []
    def fail_once(stage, context, job):
        calls.append(stage)
        if stage == "flow" and calls.count("flow") == 1:
            raise RuntimeError("일시적인 테스트 중단")
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", fail_once)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "failed"
    jid = result["job"]["id"]
    count = calls.count("policy_extract")
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='running_v2' WHERE id=%s", (jid,))
        assert not c.execute("SELECT id FROM studio_jobs WHERE status IN ('queued','running')").fetchall()
        assert [str(row["id"]) for row in worker.ready_jobs(c)] == [jid]
    worker.process(jid)
    result = bundle(client, pid)
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert calls.count("policy_extract") == count
    assert calls.count("prd") == 1
    assert any(e["id"] == str(old_id) for p in result["proposal"]["candidate"]["planning"]["policies"] for e in p["evidence"])


@pytest.fixture
def legacy_draft(monkeypatch, legacy_business_prompts):
    monkeypatch.setitem(main.CONVERSATION_PROMPTS, "generate", "business.v3")


def test_new_draft_never_waits_for_policy_or_semantic_answers(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    calls = []

    def conflicting(stage, context, model_job):
        result, usage = original(stage, context, model_job)
        calls.append(stage)
        if stage == "policy_check":
            result["gaps"] = ["초안 가정: 현재 처리 순서를 유지합니다."]
        if stage in {"policy_check", "semantic_review"}:
            policies = result["policies"] if stage == "policy_check" else context["planning_policies"]
            result["conflicts"] = [{"key": stage, "title": "처리 기준을 정해 주세요.",
                                    "options": ["기존 방식", "새 방식"], "policy_ids": [policies[0]["id"]],
                                    "reason": "처리 기준이 미정입니다."}]
        if stage == "prd":
            assert context["policy_conflicts"][0]["key"] == "policy_check"
            assert context["policy_gaps"] == ["초안 가정: 현재 처리 순서를 유지합니다."]
        if stage == "repair":
            assert context["semantic_conflicts"][0]["key"] == "semantic_review"
        return result, usage

    monkeypatch.setattr(worker, "generate", conflicting)
    current = job(client, pid, "generate")
    assert current["job"]["prompt_version"] == "business.v8"
    assert current["job"]["status"] == "waiting_review", current["job"]
    assert current["proposal"] is not None
    assert current["job"]["questions"] == []
    assert "question_round" not in current["job"]["partial"]
    assert not any("처리 기준을 정해 주세요." in m["content"] for m in current["messages"])
    assert calls.count("prd") == calls.count("repair") == 1
    assert calls.count("semantic_review") == 2


def test_critical_conflicts_wait_answer_round_and_idempotence(client, repos, monkeypatch, legacy_draft):
    pid = ready(client, repos)
    original = worker.generate
    def conflicting(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "policy_check" and not context.get("decisions"):
            result["conflicts"] = [{"key": "limit", "title": "수량 제한을 선택해 주세요", "options": ["10개", "20개", "아직 정하지 않았어요"], "policy_ids": [result["policies"][0]["id"]], "reason": "동일 조건의 제한 수량이 다릅니다."}]
        return result, usage
    monkeypatch.setattr(worker, "generate", conflicting)
    result = job(client, pid, "generate")
    j = result["job"]
    assert j["status"] == "awaiting_answers" and result["proposal"] is None
    url = f"/api/projects/{pid}/jobs/{j['id']}/answers"
    question = j["questions"][0]
    assert question["title"] == "수량 제한을 선택해 주세요"
    assert question["description"] == "동일 조건의 제한 수량이 다릅니다."
    assert question["title"] + "\n" + question["description"] in result["messages"][-1]["content"]
    q = question["key"]
    body = {"base_version": 0, "question_round": j["partial"]["question_round"], "answers": {q: ""}}
    assert client.post(url, json={**body, "question_round": "old"}).status_code == 409
    assert client.post(url, json=body).json()["status"] == "awaiting_answers"
    assert client.post(url, json={**body, "answers": {q: "아직 정하지 않았어요"}}).json()["status"] == "awaiting_answers"
    body["answers"][q] = "10개"
    assert client.post(url, json=body).json()["status"] == "queued"
    assert client.post(url, json=body).status_code == 200
    assert client.post(url, json={**body, "answers": {q: "20개"}}).status_code == 409
    worker.process(j["id"])
    assert bundle(client, pid)["job"]["status"] == "waiting_review"
    assert client.post(url, json=body).status_code == 200


def test_all_answer_rounds_reach_generation_repair_and_semantic_review(client, repos, monkeypatch, legacy_draft):
    pid = ready(client, repos)
    original = worker.generate
    seen = {}
    def capture(stage, context, job):
        result, usage = original(stage, context, job)
        decisions = context.get("decisions", [])
        if stage == "policy_check":
            if decisions:
                result["policies"].append({"id": "policy-optional", "statement": "비고 선택은 선택 사항이다.",
                    "status": "confirmed", "origin": "user", "replaces": [],
                    "evidence": [{"kind": "message", "id": decisions[0]["message_id"], "quote": decisions[0]["content"]}]})
            if len(decisions) < 2:
                result["conflicts"] = [{"key": "optional" if not decisions else "history", "title": "비고 선택 필수 여부" if not decisions else "삭제 시 기록 처리",
                    "options": ["선택 사항", "필수"] if not decisions else ["기존 기록 보존", "삭제 금지"],
                    "policy_ids": [result["policies"][0]["id"]], "reason": "등록 조건 또는 기존 기록 처리 기준을 확인합니다."}]
        elif stage in {"prd", "features", "flow", "wireframes", "implementation", "experience", "repair", "semantic_review"}:
            seen.setdefault(stage, []).append(copy.deepcopy(decisions))
            if stage == "semantic_review":
                if len(decisions) != 2:
                    result["conflicts"] = [{"key": "optional-again", "title": "비고 선택 필수 여부", "options": ["선택 사항", "필수"],
                        "policy_ids": [context["planning_policies"][0]["id"]], "reason": "이전 답변이 입력에 없습니다."}]
                elif len(seen[stage]) == 1:
                    result["issues"] = [{"severity": "blocking", "target": "planning", "message": "합의 반영을 보정합니다."}]
        return result, usage
    monkeypatch.setattr(worker, "generate", capture)
    current = job(client, pid, "generate")
    jid = current["job"]["id"]
    for answer in ("선택 사항", "기존 기록 보존"):
        waiting = current["job"]
        assert waiting["status"] == "awaiting_answers"
        body = {"base_version": 0, "question_round": waiting["partial"]["question_round"],
                "answers": {waiting["questions"][0]["key"]: answer}}
        assert client.post(f"/api/projects/{pid}/jobs/{jid}/answers", json=body).status_code == 200
        worker.process(jid)
        current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review", current["job"]
    decisions = current["job"]["partial"]["decisions"]
    assert set(seen) == {"prd", "features", "flow", "wireframes", "implementation", "experience", "repair", "semantic_review"}
    assert all(rounds == decisions for calls in seen.values() for rounds in calls)
    assert len(seen["prd"]) == 1 and len(seen["semantic_review"]) == 2
    assert decisions[0]["questions"][0]["title"] == "비고 선택 필수 여부"
    assert "선택 사항" in decisions[0]["content"] and "기존 기록 보존" in decisions[1]["content"]
    with connect() as c:
        for decision in decisions:
            message = c.execute("SELECT content FROM studio_messages WHERE id=%s AND project_id=%s", (decision["message_id"], pid)).fetchone()
            assert message["content"] == decision["content"]


def test_semantic_blocker_repair_once_and_approval_cannot_bypass(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    calls = []
    def blocked(stage, context, job):
        calls.append(stage)
        if stage == "semantic_review":
            return {"issues": [{"severity": "blocking", "target": "planning", "message": "합의된 정책이 누락되었습니다."}], "conflicts": []}, {"mode": "mock", "stage": stage}
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", blocked)
    result = job(client, pid, "generate")
    proposal = result["proposal"]
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert calls.count("repair") == 1 and calls.count("semantic_review") == 2
    assert approve(client, pid, proposal).status_code == 409
    calls.clear()
    proposal = job(client, pid, "revise", "제품 목표 문구 수정", proposal["id"])["proposal"]
    assert calls == ["revise"]
    assert approve(client, pid, proposal).status_code == 409
    candidate = copy.deepcopy(proposal["candidate"])
    candidate["prd"]["title"] += "수동 수정"
    manual = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "base_proposal_id": proposal["id"], "snapshot": candidate})
    assert manual.status_code == 201, manual.text
    assert approve(client, pid, manual.json()).status_code == 409
    assert bundle(client, pid)["project"]["current_version"] == 0


def test_post_draft_repair_is_rejected_without_calling_the_model(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    def broken(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "features":
            result["features"][0]["requirement_id"] = "missing"
        return result, usage
    monkeypatch.setattr(worker, "generate", broken)
    proposal = job(client, pid, "generate")["proposal"]
    flagged = proposal["issues"]
    assert any(i["severity"] == "blocking" for i in flagged)
    seen = []
    def recording(stage, context, job):
        seen.append(stage)
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", recording)
    result = client.post(f"/api/projects/{pid}/jobs", json={"kind": "repair", "request": "연결 오류만 정리", "base_version": 0, "base_proposal_id": proposal["id"]})
    assert result.status_code == 409
    assert seen == []
    assert bundle(client, pid)["proposal"] == proposal

def test_initial_draft_repair_keeps_parts_the_model_dropped(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    def dropping(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "features":
            result["features"][0]["requirement_id"] = "missing"
        if stage == "repair":
            result = {**result, "requirements": [], "features": [], "screens": []}
        return result, usage
    monkeypatch.setattr(worker, "generate", dropping)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]
    candidate = result["proposal"]["candidate"]
    for key in ("requirements", "features", "screens"):
        assert candidate[key]
    assert not any(i["target"] == "snapshot" for i in result["proposal"]["issues"])


def test_provenance_rejects_assistant_claim_and_removed_policy():
    policy = {"id": "p", "statement": "승인", "status": "confirmed", "origin": "user", "evidence": [{"kind": "message", "id": "1", "quote": "승인"}], "replaces": []}
    assert validate_evidence([copy.deepcopy(policy)], [{"id": 1, "role": "user", "content": "승인"}], None) == []
    # An assistant message is not user evidence: the claim is removed and the policy can no longer be confirmed.
    claimed = copy.deepcopy(policy)
    assert validate_evidence([claimed], [{"id": 1, "role": "assistant", "content": "승인"}], None) == [
        {"policy_id": "p", "evidence": [{"kind": "message", "id": "1", "reason": "unknown_evidence"}], "downgraded": True}]
    assert (claimed["status"], claimed["origin"], claimed["evidence"]) == ("unresolved", "inference", [])
    # Provenance is checked on the output as given, before removal: a wrong kind or an inference claim still fails.
    for broken in ({**policy, "origin": "inference"}, {**policy, "evidence": []}, {**policy, "origin": "existing_code"},
                   {**policy, "origin": "existing_code", "evidence": [{"kind": "message", "id": "9", "quote": "없음"}]},
                   {**policy, "origin": "inference", "evidence": [{"kind": "message", "id": "9", "quote": "없음"}]}):
        with pytest.raises(RuntimeError):
            validate_evidence([copy.deepcopy(broken)], [{"id": 1, "role": "user", "content": "승인"}], None)


CODE = {"evidence": [{"id": "code-1", "quote": "def order(): pass"}]}


def code_policy(status, *evidence):
    return {"id": "p", "statement": "기존 주문", "status": status, "origin": "existing_code", "replaces": [],
            "evidence": [{"kind": "code", "id": i, "quote": q} for i, q in evidence]}


@pytest.mark.parametrize("bad,reason", [(("made-up", "def order"), "unknown_evidence"), (("code-1", "invented"), "quote_mismatch"),
                                        (("code-1", "  "), "quote_mismatch")])
def test_unbacked_policy_evidence_is_removed(bad, reason):
    kept = code_policy("confirmed", ("code-1", "def order"), bad)
    assert validate_evidence([kept], [], CODE) == [{"policy_id": "p", "evidence": [{"kind": "code", "id": bad[0], "reason": reason}], "downgraded": False}]
    assert (kept["status"], kept["origin"], [e["id"] for e in kept["evidence"]]) == ("confirmed", "existing_code", ["code-1"])
    emptied = code_policy("confirmed", bad)
    assert validate_evidence([emptied], [], CODE)[0]["downgraded"] is True
    assert (emptied["status"], emptied["origin"], emptied["evidence"]) == ("unresolved", "inference", [])
    # Not confirmed: only the evidence goes; status and origin stay.
    open_policy = code_policy("unresolved", bad)
    assert validate_evidence([open_policy], [], CODE)[0]["downgraded"] is False
    assert (open_policy["status"], open_policy["origin"]) == ("unresolved", "existing_code")


def test_downgraded_policy_cannot_supersede_a_confirmed_policy():
    previous = [code_policy("confirmed", ("code-1", "def order")) | {"id": "old"}]
    old = copy.deepcopy(previous[0]) | {"status": "superseded"}
    new = code_policy("confirmed", ("made-up", "x")) | {"id": "new", "replaces": ["old"]}
    removed = validate_evidence([old, new], [], CODE, previous)
    assert old["status"] == "confirmed" and (new["status"], new["origin"], new["replaces"]) == ("unresolved", "inference", [])
    assert removed == [{"policy_id": "new", "evidence": [{"kind": "code", "id": "made-up", "reason": "unknown_evidence"}],
                        "downgraded": True, "cancelled_replaces": ["old"], "restored": ["old"]}]
    # A replacement that keeps evidence still supersedes.
    old, kept = copy.deepcopy(previous[0]) | {"status": "superseded"}, code_policy("confirmed", ("code-1", "def order"), ("made-up", "x")) | {"id": "new", "replaces": ["old"]}
    validate_evidence([old, kept], [], CODE, previous)
    assert old["status"] == "superseded" and kept["replaces"] == ["old"]


def test_unbacked_policy_evidence_keeps_the_job_going(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    def fabricate(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "policy_extract":
            result["policies"].append(code_policy("confirmed", ("made-up-id", "MADE-UP-QUOTE")) | {"id": "policy-code-fake"})
        return result, usage
    monkeypatch.setattr(worker, "generate", fabricate)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]
    policy = next(p for p in result["proposal"]["candidate"]["planning"]["policies"] if p["id"] == "policy-code-fake")
    assert (policy["status"], policy["origin"], policy["evidence"]) == ("unresolved", "inference", [])
    with connect() as c:
        partial = c.execute("SELECT partial FROM studio_jobs WHERE id=%s", (result["job"]["id"],)).fetchone()["partial"]
    assert partial["policy_evidence_removed"] == {"policy_chunk_0": [{"policy_id": "policy-code-fake", "evidence": [
        {"kind": "code", "id": "made-up-id", "reason": "unknown_evidence"}], "downgraded": True}]}
    assert "MADE-UP-QUOTE" not in str(result["proposal"]["candidate"])
    # The checkpoint is cleaned before it is stored, so neither the job row nor the author's view holds the quote.
    assert "MADE-UP-QUOTE" not in str(partial) and "MADE-UP-QUOTE" not in client.get(f"/api/projects/{pid}").text


def test_superseded_policy_cannot_replace_the_policy_that_replaced_it():
    message = [{"id": 1, "role": "user", "content": "질문하면 답해요"}]
    old = {"id": "old", "statement": "미정", "status": "superseded", "origin": "user", "replaces": ["new"], "evidence": []}
    new = {"id": "new", "statement": "질문에 답한다", "status": "confirmed", "origin": "user", "replaces": ["old"],
           "evidence": [{"kind": "message", "id": "1", "quote": "질문하면 답해요"}]}
    removed = validate_evidence([old, new], message, None)
    assert (old["replaces"], new["replaces"]) == ([], ["old"])
    assert removed == [{"policy_id": "old", "evidence": [], "downgraded": False, "cancelled_replaces": ["new"]}]


def test_resumed_raw_checkpoint_is_cleaned_and_new_output_is_checked_before_storing():
    from app.planning_pipeline import call, checked
    raw = {"policies": [code_policy("confirmed", ("made-up-id", "RAW-QUOTE"))], "conflicts": [], "gaps": []}
    partial, stored = {"policy_chunk_0": copy.deepcopy(raw)}, []
    job = {"id": 1, "provider": "p", "model": "m", "ai_mode": "mock", "prompt_version": "v"}
    persist = lambda *args, **kw: stored.append(copy.deepcopy(kw.get("partial"))) or True
    result = call("policy_extract", {}, job, partial, [], persist, None, "policy_chunk_0",
                  checked(partial, "policy_chunk_0", [], CODE, []))
    assert result["policies"][0]["evidence"] == [] and "RAW-QUOTE" not in str(partial)
    generate = lambda *args: (copy.deepcopy(raw), {})
    partial = {}
    call("policy_extract", {}, job, partial, [], persist, generate, "policy_chunk_1", checked(partial, "policy_chunk_1", [], CODE, []))
    assert all("RAW-QUOTE" not in str(item) for item in stored)
    assert partial["policy_evidence_removed"]["policy_chunk_1"][0]["downgraded"] is True


def test_semantic_conflict_reopens_questions_and_old_round_cannot_resume(client, repos, monkeypatch, legacy_draft):
    pid = ready(client, repos)
    original = worker.generate
    def conflict(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "semantic_review" and len(job["partial"].get("decisions", [])) < 2:
            result["conflicts"] = [{"key": "exception", "title": "관리자 예외를 허용하나요?", "options": ["허용", "제한"], "policy_ids": [context["planning_policies"][0]["id"]], "reason": "새 정책 결정이 필요합니다."}]
        return result, usage
    monkeypatch.setattr(worker, "generate", conflict)
    result = job(client, pid, "generate")
    first = result["job"]
    assert first["status"] == "awaiting_answers" and not result["proposal"]
    url = f"/api/projects/{pid}/jobs/{first['id']}/answers"
    body = {"base_version": 0, "question_round": first["partial"]["question_round"], "answers": {first["questions"][0]["key"]: "허용"}}
    assert client.post(url, json=body).status_code == 200
    worker.process(first["id"])
    second = bundle(client, pid)["job"]
    assert second["status"] == "awaiting_answers"
    assert second["partial"]["question_round"] != body["question_round"]
    # A delayed retry returns the current wait, never queues the new question.
    assert client.post(url, json=body).json()["status"] == "awaiting_answers"
    body = {"base_version": 0, "question_round": second["partial"]["question_round"], "answers": {second["questions"][0]["key"]: "제한"}}
    client.post(url, json=body)
    worker.process(first["id"])
    assert bundle(client, pid)["job"]["status"] == "waiting_review"


def test_unresolved_scenarios_stay_documentary_and_invalid_bindings_block(client, repos):
    pid = ready(client, repos)
    snap = job(client, pid, "generate")["proposal"]["candidate"]
    p = snap["planning"]
    for policy in p["policies"]:
        policy["status"] = "unresolved"
    for action in p["simulation"]["actions"]:
        action.update(status="needs_confirmation", reason="담당자 확인 필요")
    for case in p["scenarios"]:
        case.update(status="needs_confirmation", reason="정책 확인 필요", initial=[], tables=[], steps=[])
    p["scenarios"][0]["start_screen_id"] = ""
    assert not [i for i in planning_issues(snap) if i["severity"] == "blocking"]
    ready_case = copy.deepcopy(snap)
    ready_case["planning"]["scenarios"][0]["status"] = "ready"
    assert any(i["target"] == ready_case["planning"]["scenarios"][0]["id"] and i["severity"] == "blocking" for i in planning_issues(ready_case))
    p["simulation"]["inputs"][0]["field_id"] = "missing-field"
    assert any(i["severity"] == "blocking" for i in planning_issues(snap))


def test_direct_edit_breaking_simulation_cannot_be_approved(client, repos):
    pid = ready(client, repos)
    proposal = job(client, pid, "generate")["proposal"]
    candidate = copy.deepcopy(proposal["candidate"])
    candidate["planning"]["simulation"]["inputs"][0]["block_id"] = "missing-block"
    edited = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "base_proposal_id": proposal["id"], "snapshot": candidate})
    assert edited.status_code == 201, edited.text
    assert any(i["severity"] == "blocking" for i in edited.json()["issues"])
    assert approve(client, pid, edited.json()).status_code == 409
    assert bundle(client, pid)["revision"]["version"] == 0


def test_simulation_repair_receives_invalid_previous_controls(client, repos, monkeypatch):
    pid = ready(client, repos)
    original = worker.generate
    seen = []

    def generate(stage, context, model_job):
        result, usage = original(stage, context, model_job)
        if stage == "experience":
            seen.append(context)
            if len(seen) == 1:
                sid = context["candidate"]["screens"][0]["id"]
                control = {"id": "duplicate-test", "type": "table", "label": "가상 표", "screen_id": sid, "columns": []}
                result["simulation"]["fixture_controls"] = [control, copy.deepcopy(control)]
            else:
                previous = context.get("previous_experience", {})
                assert [c["id"] for c in previous.get("simulation", {}).get("fixture_controls", [])] == ["duplicate-test", "duplicate-test"]
        return result, usage

    monkeypatch.setattr(worker, "generate", generate)
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert len(seen) == 2
    assert not [issue for issue in result["proposal"]["issues"] if issue["severity"] == "blocking"]


def test_policy_retry_keeps_previous_ids_and_limits_retries():
    from app import planning_pipeline as pipeline
    job = {"id": "example", "provider": "mock", "model": "mock", "ai_mode": "mock", "prompt_version": "revision.v1"}
    original = {"policy-a", "policy-b"}
    calls = []
    def check(result):
        missing = original - set(result["policies"])
        if missing:
            raise pipeline.MissingPoliciesError(sorted(missing))
    def generate(stage, context, unused):
        calls.append(context)
        return {"policies": ["policy-a"] if len(calls) == 1 else ["policy-a", "policy-b"]}, {"stage": stage}
    partial, usage = {}, []
    result = pipeline.call_revision({}, job, partial, usage, lambda *a, **kw: True, generate, check)
    assert result["policies"] == ["policy-a", "policy-b"]
    assert calls[1]["missing_policy_ids"] == ["policy-b"]
    assert len(usage) == 2
    attempts = []
    def always_missing(stage, context, unused):
        attempts.append(context)
        return {"policies": ["policy-a"]}, {"stage": stage}
    with pytest.raises(pipeline.MissingPoliciesError):
        pipeline.call_revision({}, job, {}, [], lambda *a, **kw: True, always_missing, check)
    assert len(attempts) == 2


def test_revision_retries_when_an_entire_draft_part_is_missing():
    from app import planning_pipeline as pipeline
    job = {"id": "example", "provider": "mock", "model": "mock", "ai_mode": "mock", "prompt_version": "revision.v1"}
    calls = []
    def check(result):
        if not result["screens"]:
            raise pipeline.MissingDraftPartsError(["screens"])
    def generate(stage, context, unused):
        calls.append(context)
        return {"screens": [] if len(calls) == 1 else ["screen-1"]}, {"stage": stage}
    result = pipeline.call_revision({}, job, {}, [], lambda *a, **kw: True, generate, check)
    assert result["screens"] == ["screen-1"]
    assert calls[1]["missing_draft_parts"] == ["screens"]


def test_complete_draft_parts_cannot_disappear_in_revision():
    before = {"prd": {"sections": [{"id": "section"}]}, "requirements": [{"id": "r"}],
              "features": [{"id": "f"}], "flow": {"nodes": [{"id": "n"}]}, "screens": [{"id": "s"}]}
    after = copy.deepcopy(before)
    after["flow"]["nodes"] = []
    after["screens"] = []
    assert worker.missing_draft_parts(before, after) == ["flow", "screens"]
    assert worker.missing_draft_parts(before, before) == []
