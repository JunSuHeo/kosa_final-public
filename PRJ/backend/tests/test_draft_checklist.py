import json
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import pytest

from app import draft_checklist
from app.schema import changes
from app.worker import process
from test_studio import bundle, generated, make_project


def test_batch_after_free_revision_restores_answers_and_only_reopens_changed_items(client):
    pid, initial = generated(client)
    jobs = f"/api/projects/{pid}/jobs"
    revision = client.post(jobs, json={"kind": "revise", "request": "기획 문구 보완", "base_version": 0,
                                       "base_proposal_id": initial["proposal"]["id"]})
    assert revision.status_code == 201
    process(revision.json()["id"])
    state = bundle(client, pid)
    assert state["ai_revision"]["used"]
    before = state["proposal"]
    candidate = before["candidate"]
    candidate["prd"]["assumptions"] = ["취소 기한은 3일", "승인자는 팀장", "이메일로 안내"]
    assert client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "snapshot": candidate,
                                                               "base_proposal_id": before["id"]}).status_code == 201
    before = bundle(client, pid)["proposal"]
    url = f"/api/projects/{pid}/proposals/{before['id']}"
    accept = {"acknowledge_warnings": True, "expected_version": 0}
    assert client.post(url + "/approve", json=accept).status_code == 409
    answers = {"취소 기한은 3일": "취소 기한은 7일", "승인자는 팀장": "승인자는 부서장"}
    token = before["review_token"]
    for row in reversed(before["review_items"]):
        answer = answers.get(row["question"])
        body = {"action": "change" if answer else "confirm", "answer": answer or "", "token": token}
        path = url + "/review/items/" + row["id"]
        saved = client.put(path, json=body)
        assert saved.status_code == 200, saved.text
        token = saved.json()["token"]
        assert client.put(path, json=body).status_code == 409
    restored = bundle(client, pid)["proposal"]
    assert restored["candidate"] == before["candidate"]
    assert {r["answer"] for r in restored["review_items"] if r["status"] == "queued"} == set(answers.values())
    request = {"id": str(uuid4()), "token": token}
    assert client.post(url + "/review/apply", json=request).status_code == 200
    process(request["id"])
    assert client.post(url + "/review/apply", json=request).json()["id"] == request["id"]
    state = bundle(client, pid)
    after = state["proposal"]
    assert after["id"] != before["id"], state["job"].get("error")
    assert state["project"]["current_version"] == 0 and state["ai_revision"]["used"]
    assert [c["key"] for c in after["review_changes"]] == ["prd:assumptions"]
    assert {r["question"] for r in after["review_items"] if r["status"] == "recheck"} == set(answers.values())
    assert all(r["status"] == "confirmed" for r in after["review_items"] if r["question"] not in answers.values())
    url = f"/api/projects/{pid}/proposals/{after['id']}"
    assert client.post(url + "/approve", json=accept).status_code == 409
    token = after["review_token"]
    for row in after["review_items"]:
        if row["status"] == "recheck":
            saved = client.put(url + "/review/items/" + row["id"], json={"action": "confirm", "token": token})
            token = saved.json()["token"]
    assert client.post(url + "/approve", json=accept).json()["version"] == 1
    assert client.post(url + "/approve", json=accept).json()["version"] == 1


def example_snapshot():
    return json.loads((Path(__file__).resolve().parents[2] / "docs/spec/example-snapshot.json").read_text())


def test_apply_answers_to_first_manual_draft(client):
    pid, _ = make_project(client)
    path = f"/api/projects/{pid}"
    job = bundle(client, pid)["job"]
    assert client.post(path + f"/jobs/{job['id']}/cancel", json={}).status_code == 200
    candidate = example_snapshot()
    candidate["prd"]["assumptions"] = ["기한은 3일", "승인자는 팀장"]
    assert client.post(path + "/proposals", json={"base_version": 0, "snapshot": candidate}).status_code == 201
    before = bundle(client, pid)["proposal"]
    url = path + "/proposals/" + before["id"] + "/review"
    token = before["review_token"]
    answers = {"기한은 3일": "기한은 7일", "승인자는 팀장": "승인자는 부서장"}
    for row in before["review_items"]:
        answer = answers.get(row["question"])
        saved = client.put(url + "/items/" + row["id"], json={
            "action": "change" if answer else "confirm", "answer": answer or "", "token": token})
        assert saved.status_code == 200
        token = saved.json()["token"]
    request = {"id": str(uuid4()), "token": token}
    assert client.post(url + "/apply", json=request).status_code == 200
    process(request["id"])
    state = bundle(client, pid)
    assert state["job"]["status"] == "waiting_review", state["job"].get("error")
    assert state["proposal"]["candidate"]["prd"]["assumptions"] == list(answers.values())
    assert [c["key"] for c in state["proposal"]["review_changes"]] == ["prd:assumptions"]


def test_default_fields_preserve_confirmation_and_real_edits_reopen_it():
    before = example_snapshot()
    after = deepcopy(before)
    screen = after["screens"][0]
    block = screen["blocks"][0]
    screen["layout"] = "form"
    block.update(region="content", columns=[], rows=[], column_widths=[])
    assert changes(before, after) == []
    issues = [{"target": block["id"], "message": "문구 확인", "severity": "warning"}]
    proposal = {"candidate": before, "issues": issues, "diff": []}
    row, = draft_checklist.items(proposal)
    proposal["review_answers"] = {row["id"]: {"status": "confirmed", "fingerprint": row["fingerprint"]}}
    assert draft_checklist.carry_answers(proposal, after, issues, []) == proposal["review_answers"]
    block["label"] += " 수정"
    diff = changes(before, after)
    assert [change["key"] for change in diff] == ["screen:" + screen["id"]]
    assert draft_checklist.carry_answers(proposal, after, issues, diff)[row["id"]]["status"] == "recheck"


def test_duplicate_decisions_restore_one_answer_and_expand_to_original_questions():
    candidate = example_snapshot()
    questions = ["등록할 때 비고 입력은 필수인가요?", "등록할 때 비고를 비워도 되나요?",
                 "승인 요청할 때 비고 입력은 필수인가요?", "코드 자료에서 remark는 문자열이다."]
    candidate["prd"]["assumptions"] = questions
    proposal = {"candidate": candidate, "diff": [], "issues": [
        {"target": "prd", "severity": "warning", "message": "확인이 필요한 가정이 포함되어 있습니다."}]}
    raw = draft_checklist.source_items(proposal)
    proposal["review_answers"] = {r["id"]: {"fingerprint": r["fingerprint"], "status": "queued", "answer": answer}
                                  for r, answer in zip(raw, ["선택 입력", "필수 입력"])}
    rows = draft_checklist.items(proposal)
    assert len(rows) == 2
    batch = draft_checklist.batch(rows)
    assert [r["question"] for r in batch] == questions[:2]
    assert len({r["answer"] for r in batch}) == 1
    assert draft_checklist.batch(draft_checklist.items(proposal)) == batch


def test_retry_validation_runs_once_and_unlocks_approval(client):
    from app.db import connect
    from psycopg.types.json import Jsonb

    pid, _ = make_project(client)
    path = f"/api/projects/{pid}"
    job = bundle(client, pid)["job"]
    client.post(path + f"/jobs/{job['id']}/cancel", json={}).raise_for_status()
    snapshot = example_snapshot()
    snapshot["prd"]["assumptions"] = []
    client.post(path + "/proposals", json={"snapshot": snapshot, "base_version": 0}).raise_for_status()
    before = bundle(client, pid)["proposal"]
    old = snapshot["prd"]["sections"][0]["content"]
    plan = {"groups": [], "fixes": [{"question": old, "target": "snapshot", "answer": "비고는 선택 입력"}],
            "text_edits": [{"path": ["prd", "sections", 0, "content"], "text": "비고는 선택 입력"}]}
    with connect() as c:
        c.execute("UPDATE studio_proposals SET review_answers=%s WHERE id=%s",
                  (Jsonb({draft_checklist.PLAN_KEY: plan}), before["id"]))
    before = bundle(client, pid)["proposal"]
    assert before["validation"]["state"] == "blocked" and before["validation"]["reasons"]
    url = path + "/proposals/" + before["id"]
    approve = {"expected_version": 0, "acknowledge_warnings": True}
    assert client.post(url + "/approve", json=approve).status_code == 409
    request = {"id": str(uuid4()), "token": before["review_token"]}
    for _ in range(2):
        assert client.post(url + "/review/revalidate", json=request).json()["id"] == request["id"]
    assert bundle(client, pid)["proposal"]["validation"]["state"] == "running"
    from app.worker import ready_jobs
    with connect() as c:
        row = c.execute("SELECT prompt_version FROM studio_jobs WHERE id=%s", (request["id"],)).fetchone()
        assert row["prompt_version"] == "checklist.revalidate.v1"
        assert request["id"] in {str(j["id"]) for j in ready_jobs(c)}
        c.execute("UPDATE studio_jobs SET model='different' WHERE id=%s", (request["id"],))
        assert request["id"] in {str(j["id"]) for j in ready_jobs(c)}
        c.rollback()
    process(request["id"])
    final = bundle(client, pid)["proposal"]
    assert final["candidate"]["prd"]["sections"][0]["content"] == "비고는 선택 입력"
    assert final["validation"]["state"] == "ready" and not final["review_items"]
    assert client.post(path + "/proposals/" + final["id"] + "/approve", json=approve).json()["version"] == 1

@pytest.mark.parametrize("repair_fails", [False, True])
def test_revalidation_adds_missing_verification_without_asking_for_a_rule(client, monkeypatch, repair_fails):
    from app import worker
    from app.db import connect
    from app.review import review
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    snapshot["planning"]["scenarios"] = []
    issues, diff = review(state["revision"]["snapshot"], snapshot)
    proposal_id = state["proposal"]["id"]
    with connect() as c:
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,diff=%s,review_answers=%s,job_id=NULL WHERE id=%s",
                  (Jsonb(snapshot), Jsonb(issues), Jsonb(diff), Jsonb({draft_checklist.PLAN_KEY: {
                      "groups": [], "screen_checks": [], "simulation_reviewed": True}}), proposal_id))
    before = bundle(client, pid)["proposal"]
    assert before["validation"]["state"] == "blocked" and not before["review_items"]
    execution = {"id": str(uuid4()), "token": before["review_token"]}
    if repair_fails:
        generate = worker.generate

        def no_cases(stage, context, job):
            result, usage = generate(stage, context, job)
            if stage == "experience":
                result["scenarios"] = []
            return result, usage

        monkeypatch.setattr(worker, "generate", no_cases)
    client.post(f"/api/projects/{pid}/proposals/{proposal_id}/review/revalidate", json=execution).raise_for_status()
    process(execution["id"])
    state = bundle(client, pid)
    final = state["proposal"]
    assert final["id"] != proposal_id, state["job"]
    cases = final["candidate"]["planning"]["scenarios"]
    if repair_fails:
        assert not cases and final["validation"]["repair_exhausted"]
        retry = {"id": str(uuid4()), "token": final["review_token"]}
        assert client.post(f"/api/projects/{pid}/proposals/{final['id']}/review/revalidate", json=retry).status_code == 409
        return
    assert {key for case in cases for key in case["feature_ids"]} == {f["id"] for f in snapshot["features"]}
    assert all(case["status"] == "unsupported" and case["then"] and not case["steps"] for case in cases)
    assert final["candidate"]["planning"]["policies"] == snapshot["planning"]["policies"]
    assert final["validation"]["state"] == "ready" and state["project"]["current_version"] == 0


def test_follow_up_questions_require_answers_before_repair(client, monkeypatch):
    from app import worker
    from app.db import connect
    from app.planning import digest
    from app.planning_pipeline import checklist_findings
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    policy_row = snapshot["planning"]["policies"][0]
    source = next(message for message in state["messages"] if message["role"] == "user")
    policy_row["evidence"] = [{"kind": "message", "id": str(source["id"]), "quote": source["content"]}]
    policy = policy_row["id"]
    conflict = {"key": "same-date", "title": "계획일과 같은 날짜에도 저장할 수 있나요?",
                "reason": "같은 날 등록할 때의 기준이 필요해요.",
                "options": ["계획일과 같은 날짜를 허용해요.", "계획일 다음 날부터 허용해요."], "policy_ids": [policy]}
    other = {**conflict, "key": "old-date", "title": "기존 날짜를 지워도 되나요?",
             "reason": "기존 계획을 수정할 때 적용할 기준이에요.", "options": ["날짜를 지울 수 있어요.", "날짜를 유지해요."]}
    assessment = {"issues": [], "conflicts": [conflict, other]}
    issues = checklist_findings(assessment)
    checkpoint = {"checklist_token": "earlier", "checklist_semantic": assessment,
                  "semantic_validation": {"candidate_hash": digest(snapshot), "issues": issues}}
    proposal_id = state["proposal"]["id"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s", (Jsonb(checkpoint), state["job"]["id"]))
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers='{}' WHERE id=%s",
                  (Jsonb(snapshot), Jsonb(issues), proposal_id))
    path = f"/api/projects/{pid}/proposals/{proposal_id}/review"
    assert bundle(client, pid)["proposal"]["review_needs_preparation"]
    client.post(path + "/prepare").raise_for_status()
    before = bundle(client, pid)["proposal"]
    first, second = before["review_items"]
    assert all(item["validation_question"] for item in (first, second))
    assert first["prompt"] == conflict["title"]

    def save(item, token, action):
        body = {"token": token, "action": action}
        if action == "select":
            body["selections"] = [{"part_id": "criterion", "option_index": 0}]
        result = client.put(f"{path}/items/{item['id']}", json=body)
        result.raise_for_status()
        return result.json()["token"]

    token = save(first, before["review_token"], "select")
    token = save(second, token, "defer")
    execution = {"id": str(uuid4()), "token": token}
    assert client.post(path + "/apply", json=execution).status_code == 422
    execution["token"] = save(second, token, "select")
    assert bundle(client, pid)["proposal"]["id"] == proposal_id
    client.post(path + "/apply", json=execution).raise_for_status()
    with monkeypatch.context() as patches:
        def unavailable(*_args):
            raise RuntimeError("모델 응답을 받지 못했어요.")

        patches.setattr(worker, "generate", unavailable)
        process(execution["id"])
    failed = bundle(client, pid)
    assert failed["job"]["status"] == "failed"
    assert failed["proposal"]["id"] == proposal_id
    assert all(item["status"] == "queued" and item["answer"] for item in failed["proposal"]["review_items"])
    execution["id"] = str(uuid4())
    client.post(path + "/apply", json=execution).raise_for_status()
    process(execution["id"])
    final = bundle(client, pid)
    assert final["proposal"]["id"] != proposal_id, final["job"]
    assert final["proposal"]["validation"]["state"] == "ready", final["proposal"]["issues"]
    assert final["project"]["current_version"] == 0


def test_existing_checklist_uses_latest_candidate_review_for_display_and_approval(client):
    from psycopg.types.json import Jsonb
    from app.db import connect
    from app.planning import digest
    from app.planning_pipeline import checklist_findings

    pid, state = generated(client)
    proposal = state["proposal"]
    job_id = state["job"]["id"]
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    old = {"target":"planning.scenarios / planning.simulation","severity":"blocking","message":"수정 화면의 입력 연결이 없습니다."}
    warning = {"target":"flow","severity":"warning","message":"화면 순서를 확인해 주세요."}
    conflict = {"title":"승인 담당자","reason":"담당자를 정해 주세요."}
    fresh = {"issues":[warning], "conflicts":[conflict]}
    checkpoint = {"checklist_token":"earlier","checklist_semantic":fresh,
                  "semantic_validation":{"candidate_hash":digest(snapshot),"issues":[old, warning, *checklist_findings(fresh)[1:]]}}
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s",(Jsonb(checkpoint), job_id))
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers=%s WHERE id=%s",
                  (Jsonb(snapshot),Jsonb(checkpoint["semantic_validation"]["issues"]),
                   Jsonb({draft_checklist.PLAN_KEY:{"groups":[],"screen_checks":[],"simulation_reviewed":True}}),proposal["id"]))
    url = f"/api/projects/{pid}/proposals/{proposal['id']}/approve"
    accept = {"expected_version":0,"acknowledge_warnings":True}
    current = bundle(client,pid)["proposal"]
    assert current["issues"] == checklist_findings(fresh)
    assert current["validation"]["state"] == "blocked"
    # The semantic conflict no longer holds approval: confirming would hand it to IT as a check note.
    assert current["approval_preview"] == {"ready": True, "written": [], "notes": [
        {"kind": "check", "question": "승인 담당자 · 담당자를 정해 주세요.", "answer": ""}]}
    fresh["conflicts"] = []
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s",
                  (Jsonb({"checklist_semantic":fresh}),job_id))
    current = bundle(client,pid)["proposal"]
    assert current["issues"] == [warning]
    assert current["validation"]["state"] == "ready"
    assert client.post(url,json=accept).status_code == 200


def test_existing_date_input_with_text_value_does_not_block_approval(client):
    from psycopg.types.json import Jsonb
    from app.db import connect
    from app.planning import digest

    pid, state = generated(client)
    proposal = state["proposal"]
    job_id = state["job"]["id"]
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    snapshot["screens"][0]["blocks"].append({"id": "block-date", "type": "input", "label": "생산완료예정일",
        "content": "", "target_screen_id": None, "presentation": {"control": "date"}})
    sim = snapshot["planning"]["simulation"]
    sim["fields"].append({"id": "field-date", "label": "생산완료예정일", "type": "text", "initial": None,
                          "options": [], "required": False, "minimum": None, "maximum": None})
    sim["inputs"].append({"block_id": "block-date", "field_id": "field-date"})
    mismatch = {"target": "planning.simulation.fields[field-date]", "severity": "blocking",
        "message": "생산완료예정일 입력 블록은 날짜 입력으로 정의되어 있지만 모의 필드 type은 여전히 text입니다. "
                   "저장된 검토 답변에 따라 모의 필드도 날짜 타입과 일치시켜야 합니다."}
    missing_rule = {**mismatch, "message": "합의한 생산완료예정일 입력 가능 기간이 검수 조건에서 누락됐습니다."}

    def stored_findings(candidate, findings):
        assessment = {"issues": findings, "conflicts": []}
        checkpoint = {"checklist_token": "earlier", "checklist_semantic": assessment,
                      "semantic_validation": {"candidate_hash": digest(candidate), "issues": findings}}
        with connect() as c:
            c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s", (Jsonb(checkpoint), job_id))
            c.execute("UPDATE studio_proposals SET candidate=%s, issues=%s, review_answers=%s WHERE id=%s",
                      (Jsonb(candidate), Jsonb(findings), Jsonb({draft_checklist.PLAN_KEY: {
                          "groups": [], "screen_checks": [], "simulation_reviewed": True}}), proposal["id"]))

    url = f"/api/projects/{pid}/proposals/{proposal['id']}/approve"
    accept = {"expected_version": 0, "acknowledge_warnings": True}
    unbound = deepcopy(snapshot)
    unbound["planning"]["simulation"]["inputs"].pop()
    stored_findings(unbound, [mismatch])
    assert bundle(client, pid)["proposal"]["issues"] == [mismatch]

    stored_findings(snapshot, [mismatch, missing_rule])
    current = bundle(client, pid)["proposal"]
    assert current["validation"]["reasons"] == [missing_rule["message"]]
    # A semantic finding does not hold approval; it would go to IT as a check note.
    assert current["approval_preview"]["ready"]
    assert current["approval_preview"]["notes"] == [{"kind": "check", "question": missing_rule["message"], "answer": ""}]

    stored_findings(snapshot, [mismatch])
    assert bundle(client, pid)["proposal"]["validation"]["state"] == "ready"
    assert client.post(url, json=accept).status_code == 200


def test_failed_question_projection_shows_saved_open_business_policy(client, monkeypatch):
    from app import generation
    from app.config import settings
    from app.db import connect
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    prop = state["proposal"]
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    policy = snapshot["planning"]["policies"][0]
    policy.update(status="unresolved", statement="비고를 선택하지 않고 등록할 수 있는지 정해지지 않았습니다.")
    snapshot["planning"]["gaps"] = ["초안 가정: 비고 선택은 선택 사항으로 두어 비고를 선택하지 않아도 등록할 수 있다."]
    gap_issue = {"target":"planning","severity":"warning","message":"확인 필요: " + snapshot["planning"]["gaps"][0]}
    policy_issue = {"target":policy["id"],"severity":"warning","message":policy["statement"] + " (확인 필요)"}
    tech_issue = {"target":"implementation","severity":"blocking","message":"기존 코드 연결을 확인해야 합니다."}
    with connect() as c:
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers='{}',job_id=NULL WHERE id=%s",
                  (Jsonb(snapshot),Jsonb([policy_issue,gap_issue,tech_issue]),prop["id"]))
    monkeypatch.setattr(settings(), "ai_mode", "live")
    def unavailable(*args, **kwargs):
        with connect() as other:
            assert other.execute("SELECT id FROM studio_projects WHERE id=%s FOR UPDATE NOWAIT", (pid,)).fetchone()
        raise generation.ModelError("test model response failure")
    monkeypatch.setattr(generation, "structured_completion", unavailable)
    base=f"/api/projects/{pid}/proposals/{prop['id']}/review"
    client.post(base+"/prepare",json={}).raise_for_status()
    result = bundle(client,pid)["proposal"]
    question, = result["review_items"]
    assert question["target"] == policy["id"] and question["blocking"]
    assert tech_issue in result["issues"]
    assert not result["review_correction_pending"]


def test_saved_preview_scope_note_is_not_a_required_decision(client):
    from app.db import connect
    from app.planning import digest
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    note = "신규 입력란은 시안에 반영하되, 실제 저장이나 연동이 이미 구현됐다고 단정하지 않는다."
    policy = {"id": "policy-preview-scope", "statement": note, "status": "unresolved", "origin": "inference",
              "evidence": [], "replaces": []}
    snapshot["planning"]["policies"].append(policy)
    warning = {"target": policy["id"], "message": note + " (확인 필요)", "severity": "warning"}
    row_id = digest([policy["id"], warning["message"], False])
    answers = {draft_checklist.PLAN_KEY: {"groups": [{"members": [row_id], "question": note,
                 "options": [], "requires_answer": True}], "screen_checks": [], "simulation_reviewed": True},
               row_id: {"status": "deferred", "fingerprint": digest([row_id, policy])}}
    prop_id = state["proposal"]["id"]
    with connect() as c:
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers=%s,job_id=NULL WHERE id=%s",
                  (Jsonb(snapshot), Jsonb([warning]), Jsonb(answers), prop_id))
    current = bundle(client, pid)["proposal"]
    assert not current["review_items"] and warning in current["issues"]
    response = client.post(f"/api/projects/{pid}/proposals/{prop_id}/approve",
                           json={"expected_version": 0, "acknowledge_warnings": True})
    assert response.status_code == 200, response.text

    business_rule = {"target": "planning", "severity": "warning",
                     "message": "실제 저장 시 생산완료예정일이 비어 있어도 저장을 허용할지 정해지지 않았다."}
    actual_failure = {**warning, "severity": "blocking"}
    rows = draft_checklist.source_items({"candidate": snapshot, "issues": [warning, business_rule, actual_failure], "diff": []})
    assert [row["question"] for row in rows] == [business_rule["message"], actual_failure["message"]]


def test_validation_summary_separates_preview_checks_and_implementation_evidence():
    candidate = {**example_snapshot(), "implementation": {"tasks": [{"id": "task-003"}]}}
    issues = [
        {"target": "scenario-005", "severity": "blocking", "message": "숫자 비교에는 숫자 필드와 값이 필요합니다."},
        {"target": "candidate.planning.scenarios / scenario-003", "severity": "blocking",
         "message": "필수 입력 검수 시나리오의 steps가 비어 있고 expected 조건이 비어 있습니다."},
        {"target": "task-003", "severity": "blocking", "message": "이 코드 스냅샷에 없는 근거 ID입니다."},
    ]
    status = draft_checklist.validation_status({"candidate": candidate, "issues": issues, "review_answers": {}}, None)
    assert status == {"state": "blocked", "reasons": [
        "어떤 입력을 하고 어떤 결과를 확인할지 절차를 보완해야 해요. 시안에서 확인하기 어려운 동작은 실제 업무 화면의 확인 항목으로 남겨요.",
        "개발 담당자에게 전달할 변경 내용에서 기존 시스템의 근거를 다시 확인해야 해요.",
    ]}


def test_revalidate_confirmed_date_checks_as_actual_screen_procedures(client, monkeypatch):
    from app import worker
    from app.db import connect
    from app.planning import digest
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    snapshot["screens"][0]["title"] = "생산계획 등록"
    rule = "생산완료예정일은 필수 입력이며, 생산계획일과 같거나 이후인 날짜만 허용한다. 더 이른 날짜는 입력 오류로 안내한다."
    snapshot["planning"]["policies"][0]["statement"] = rule
    scenario = deepcopy(snapshot["planning"]["scenarios"][0])
    scenario.update(id="scenario-003", title="생산완료예정일 필수 입력 검수", status="needs_confirmation",
                    reason="시안에서는 실제 저장을 확인하지 못함", steps=[], initial=[], tables=[], expected_tables=[],
                    expected={"mode": "all", "conditions": []}, expected_message=None, expected_screen_id=None)
    snapshot["planning"]["scenarios"] = [scenario, *(
        {**scenario, "id": f"scenario-00{index}", "title": f"생산계획일보다 {word} 생산완료예정일"}
        for index, word in enumerate(("같은", "이른", "늦은"), 4)
    )]
    finding = {"target": "candidate.planning.scenarios / scenario-003", "severity": "blocking",
               "message": "필수 입력 시나리오가 여전히 검수 가능한 형태가 아닙니다. steps와 expected.conditions가 비어 있어 모의 검수에서 어떤 입력 상태를 확인하는지 판정할 수 없습니다. "
                          "모의 동작만으로 실제 오류 안내나 저장 차단을 확인했다고 주장하지 않으면서도 확정 기준을 판정할 수 있도록 입력 단계와 기대 조건을 연결해야 합니다."}
    range_finding = {**finding, "target": "candidate.planning.scenarios / scenario-004, scenario-005, scenario-006",
                     "message": "같음·이전·이후 날짜 시나리오의 steps와 expected.conditions가 비어 있습니다. 설명만으로는 날짜 문자열이 설정됐는지조차 모의 검수에서 판정할 수 없습니다. "
                                "날짜 필드를 text로 유지하면서 입력값 표시 여부를 검수하고, 실제 날짜 순서 검증은 별도 확인 대상으로 구분해야 합니다."}
    findings = [finding, range_finding]
    prop = state["proposal"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s", (Jsonb({
            "semantic_validation": {"candidate_hash": digest(snapshot), "issues": findings}}), state["job"]["id"]))
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,diff='[]',review_answers=%s WHERE id=%s",
                  (Jsonb(snapshot), Jsonb(findings), Jsonb({draft_checklist.PLAN_KEY: {
                    "groups": [], "screen_checks": [], "simulation_reviewed": True}}), prop["id"]))
    before = bundle(client, pid)["proposal"]
    assert before["validation"]["state"] == "blocked"
    execution = {"id": str(uuid4()), "token": before["review_token"]}
    base = f"/api/projects/{pid}/proposals/"
    client.post(base + prop["id"] + "/review/revalidate", json=execution).raise_for_status()

    def unexpected_model_call(*args):
        pytest.fail(f"unexpected generation stage: {args[0]}")

    monkeypatch.setattr(worker, "generate", unexpected_model_call)
    process(execution["id"])
    current = bundle(client, pid)["proposal"]
    assert current["id"] != prop["id"] and current["validation"]["state"] == "ready"
    repaired = current["candidate"]["planning"]["scenarios"][0]
    assert repaired["status"] == "unsupported" and not repaired["steps"]
    assert "저장을 누릅니다" in repaired["when"][0] and "저장되지 않습니다" in repaired["then"][0]
    assert all(case["status"] == "unsupported" for case in current["candidate"]["planning"]["scenarios"])
    from app.planning_pipeline import semantic_issues
    actual_blocker = {**finding, "message": "실제 화면에서 확인할 필수 입력 오류 안내의 기대 결과가 빠져 있습니다."}
    assert semantic_issues(current["candidate"], [actual_blocker]) == [actual_blocker]
    assert current["candidate"]["planning"]["policies"] == snapshot["planning"]["policies"]
    client.post(base + current["id"] + "/review/prepare").raise_for_status()
    prepared = bundle(client, pid)["proposal"]
    approval = client.post(base + current["id"] + "/approve", json={
        "expected_version": 0, "acknowledge_warnings": True, "review_token": prepared["review_token"]})
    assert approval.status_code == 200, approval.text


def test_failed_question_projection_keeps_code_uncertainty_out_of_business_questions():
    from app import business_review

    snapshot = example_snapshot()
    snapshot["planning"] = {"policies": [
        {"id": "business-policy", "status": "unresolved", "origin": "inference",
         "statement": "승인 전 요청을 취소할 수 있는지 정해지지 않았다."},
        {"id": "code-policy", "status": "unresolved", "origin": "inference",
         "statement": "코드 발췌로 현재 저장 동작을 확인하지 못했다."},
    ], "gaps": ["코드 발췌에 저장 동작이 없어 IT 확인이 필요하다."]}
    rows = [dict(id=policy["id"], target=policy["id"], title="", choices=[], blocking=False,
                 question=policy["statement"] + " (확인 필요)") for policy in snapshot["planning"]["policies"]]
    rows.append(dict(id="code-gap", target="planning", title="", choices=[], blocking=False,
                     question=snapshot["planning"]["gaps"][0]))
    rows.append(dict(id="code-error", target="implementation", title="", choices=[], blocking=True,
                     question="코드 근거가 연결된 파일과 다릅니다."))
    proposal = {"candidate": snapshot, "issues": []}
    plan = business_review.build(proposal, rows, {"ai_mode": "live"}, [], fallback=True)
    assert [group["members"] for group in plan["groups"]] == [["business-policy"]]
    assert any(fix["target"] == "implementation" for fix in plan["fixes"])
    assert snapshot["planning"]["policies"][1]["status"] == "unresolved"
    assert snapshot["planning"]["gaps"]


def date_decision_draft(compound=False):
    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    planning = snapshot["planning"]
    statements = [
        "생산완료예정일 입력값의 필수 여부와 날짜 유효성 조건은 확인되지 않았다.",
        "생산완료예정일을 목록이나 상세 화면에도 표시할지는 확인되지 않았다.",
    ]
    for index, statement in enumerate(statements, 1):
        planning["policies"].append({**planning["policies"][0], "id": f"policy-date-{index}",
                                     "statement": statement, "origin": "inference",
                                     "status": "unresolved", "evidence": [], "replaces": []})
    planning["gaps"] = [
        "초안 가정: 필수 여부가 미정이므로 입력란은 선택 입력으로 두고 구체적인 유효성 규칙은 미확정으로 남긴다.",
        "초안 가정: 등록 화면으로 범위를 한정하고 목록·상세 화면에는 표시하지 않는다.",
    ]
    if compound:
        statements = ["생산완료예정일 입력값의 필수 여부, 허용 날짜 범위와 기존 계획의 날짜값 처리 방식은 아직 정해지지 않았다."]
        planning["policies"][-2]["statement"] = statements[0]
        planning["policies"].pop()
        planning["gaps"] = [
            "초안 가정: 요청된 생산완료예정일 입력·저장만 변경하고, 필수 여부나 날짜 범위 검증은 기존 동작과 별도 근거가 확인되기 전까지 추가하지 않는다.",
            "초안 가정: 수정 화면에서 기존 생산완료예정일이 있으면 입력란에 표시하고, 사용자가 변경한 값은 저장 대상으로 다루되 기존 계획의 값이 없을 때의 처리 방식은 미확정으로 남긴다.",
        ]
    issues = [{"target": f"policy-date-{index}", "severity": "warning", "message": statement + " (확인 필요)"}
              for index, statement in enumerate(statements, 1)]
    issues.append({"target": "planning", "severity": "warning", "message": "확인 필요: " + "; ".join(planning["gaps"])})
    return snapshot, issues


@pytest.mark.parametrize("mode", ["live", "fallback"])
@pytest.mark.parametrize("compound", [False, True])
def test_date_decisions_offer_two_cards_and_apply_only_selected_answers(client, monkeypatch, mode, compound):
    from app import business_review, generation
    from app.db import connect
    from app.config import settings
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    before = state["proposal"]
    snapshot, issues = date_decision_draft(compound)
    proposal = {"candidate": snapshot, "issues": issues, "diff": []}
    raw = draft_checklist.source_items(proposal)
    legacy = {r["id"]: {"status": "queued", "answer": "이전 답", "fingerprint": r["fingerprint"]} for r in raw}
    legacy[business_review.PLAN_KEY] = {"groups": [
        {"members": [r["id"]], "question": r["question"], "options": [], "requires_answer": True} for r in raw
    ], "screen_checks": [], "simulation_reviewed": True, "card_version": 2 if compound else 1}
    with connect() as c:
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers=%s,job_id=NULL WHERE id=%s",
                  (Jsonb(snapshot), Jsonb(issues), Jsonb(legacy), before["id"]))

    def projected(stage, ctx, *args):
        assert stage == "business_review"
        if mode == "fallback":
            raise generation.ModelError("model unavailable")
        return {"decisions": [{"members": [r["index"]], "question": r["text"], "options": []} for r in ctx["review"]],
                "corrections": [], "screen_checks": []}, {}

    monkeypatch.setattr(settings(), "ai_mode", "live")
    monkeypatch.setattr(generation, "structured_completion", projected)
    url = f"/api/projects/{pid}/proposals/{before['id']}"
    assert bundle(client, pid)["proposal"]["review_needs_preparation"]
    client.post(url + "/review/prepare").raise_for_status()
    current = bundle(client, pid)["proposal"]
    assert current["candidate"] == snapshot
    entry, display = current["review_items"]
    if compound:
        assert entry["prompt"] == "새 계획을 등록할 때 생산완료예정일 입력이 꼭 필요한가요?"
        assert display["prompt"] == "생산완료예정일이 없는 기존 계획을 수정할 때도 날짜를 입력해야 하나요?"
        assert [part["id"] for part in display["parts"]] == ["missing"]
    else:
        assert entry["prompt"] == "생산완료예정일 입력 기준"
        assert display["prompt"] == "생산완료예정일 표시 범위"
    assert all(r["assumption"] and r["status"] == "open" and not r["answer"] for r in (entry, display))
    assert all("answer" not in option for part in entry["parts"] for option in part["options"])

    def save(item, token, action, **data):
        return client.put(f"{url}/review/items/{item['id']}", json={"token": token, "action": action, **data})

    token = current["review_token"]
    selections = [{"part_id": "required", "option_index": 1}, {"part_id": "validation", "option_index": 1}]
    assert save(entry, token, "select", selections=selections).status_code == 422
    assert save(entry, token, "select", selections=selections[:1]).status_code == 422
    saved = save(display, token, "defer")
    saved.raise_for_status()
    assert bundle(client, pid)["proposal"]["review_items"][1]["status"] == "deferred"
    assert client.post(url + "/review/apply", json={"id": str(uuid4()), "token": saved.json()["token"]}).status_code == 422
    assert client.post(url + "/approve", json={"expected_version": 0, "acknowledge_warnings": True}).status_code == 409
    selections[1]["detail"] = "계획일 이후만 허용"
    saved = save(entry, saved.json()["token"], "select", selections=selections)
    saved.raise_for_status()
    selected = saved.json()["items"][0]
    assert "계획일 이후만 허용" in selected["answer"]
    client.post(url + "/review/prepare").raise_for_status()
    assert bundle(client, pid)["proposal"]["review_items"][0]["answer"] == selected["answer"]
    response = client.post(url + "/review/apply", json={"id": str(uuid4()), "token": saved.json()["token"]})
    response.raise_for_status()
    with connect() as c:
        job = c.execute("SELECT request FROM studio_jobs WHERE id=%s", (response.json()["id"],)).fetchone()
    assert job["request"].count(selected["answer"]) == 2
    assert snapshot["planning"]["gaps"][1] not in job["request"]


def test_existing_plan_answer_does_not_apply_an_unanswered_registration_rule():
    from app import business_review, planning_mock

    snapshot, issues = date_decision_draft(compound=True)
    proposal = {"candidate": snapshot, "issues": issues, "diff": [], "review_answers": {}}
    rows = draft_checklist.source_items(proposal)
    proposal["review_answers"][business_review.PLAN_KEY] = business_review.build(
        proposal, rows, {"ai_mode": "mock"}, [])
    entry, missing = draft_checklist.items(proposal)
    answer = missing["parts"][0]["options"][0]["answer"]
    for member in missing["members"]:
        proposal["review_answers"][member["id"]] = {
            "status": "queued", "answer": answer, "fingerprint": member["fingerprint"]}
    batch = draft_checklist.batch(draft_checklist.items(proposal))
    assert batch == [{"target": "planning", "question": snapshot["planning"]["gaps"][1], "answer": answer}]
    revised = planning_mock.apply_review_answers(deepcopy(snapshot), {
        "snapshot": snapshot, "review_answers": batch, "request_message_id": "2"})
    assert revised["planning"]["policies"] == snapshot["planning"]["policies"]
    assert revised["planning"]["gaps"] == snapshot["planning"]["gaps"][:1]
    next_issues = [issue for issue in issues if issue["target"] != "planning"] + [
        {"target": "planning", "severity": "warning", "message": "확인 필요: " + revised["planning"]["gaps"][0]}]
    next_cards = draft_checklist.items({"candidate": revised, "diff": [], "issues": next_issues})
    assert [card["prompt"] for card in next_cards if card["blocking"]] == [entry["prompt"]]


def test_previous_date_cards_refresh_even_if_one_card_already_has_choices():
    from app import business_review, decision_cards

    snapshot, issues = date_decision_draft(compound=True)
    proposal = {"candidate": snapshot, "issues": issues, "diff": [], "review_answers": {}}
    rows = draft_checklist.source_items(proposal)
    entry, missing = decision_cards.date_groups(rows, snapshot)
    saved = {**entry, "members": [rows[index]["id"] for index in entry["members"]],
             "question": "생산완료예정일 입력 기준", "parts": []}
    saved["parts"] = entry["parts"][:1]
    plan = {"card_version": 2, "groups": [saved]}
    proposal["review_answers"][business_review.PLAN_KEY] = plan
    assert business_review.card_upgrade(proposal) == "choices"
    saved["members"].extend(rows[index]["id"] for index in missing["members"])
    assert business_review.card_upgrade(proposal) == "merge"


def test_date_decisions_keep_registration_and_editing_separate():
    from app.decision_cards import date_groups

    snapshot, issues = date_decision_draft()
    snapshot["planning"]["policies"][-2]["statement"] += " 등록"
    issues[0]["message"] += " 등록"
    copy = {**snapshot["planning"]["policies"][-2], "id": "policy-date-edit"}
    snapshot["planning"]["policies"].append(copy)
    issues.append({**issues[0], "target": "policy-date-edit", "message": issues[0]["message"].replace("등록", "수정")})
    snapshot["planning"]["gaps"][0] += " 등록"
    rows = draft_checklist.source_items({"candidate": snapshot, "issues": issues, "diff": []})
    groups = date_groups(rows, snapshot)
    entry = next(group for group in groups if "입력 기준" in group["question"])
    assert "등록" in entry["question"]
    assert {rows[index]["target"] for index in entry["members"]} == {"policy-date-1", "planning"}
    edit = next(group for group in groups if "수정" in group["question"])
    assert not edit["assumption"]
    assert {rows[index]["target"] for index in edit["members"]} == {"policy-date-edit"}
    display = next(group for group in groups if "표시 범위" in group["question"])
    assert [option["label"] for option in display["parts"][0]["options"]] == [
        "등록 화면만", "등록+목록", "등록+상세", "등록+목록+상세",
    ]


def test_date_display_options_keep_the_screen_scope():
    from app.decision_cards import date_groups

    snapshot, issues = date_decision_draft()
    issues[1]["message"] = issues[1]["message"].replace("목록이나", "수정 화면 외에 목록이나")
    rows = draft_checklist.source_items({"candidate": snapshot, "issues": issues, "diff": []})
    display = next(group for group in date_groups(rows, snapshot) if "표시 범위" in group["question"])
    assert not display["assumption"]
    assert {rows[index]["target"] for index in display["members"]} == {"policy-date-2"}
    assert display["parts"][0]["options"][0]["label"] == "수정 화면만"


def test_revision_missing_all_screens_and_flow_never_replaces_existing_proposal(client, monkeypatch):
    from app import worker
    pid, initial = generated(client)
    original = initial["proposal"]
    calls = []
    def missing(stage, context, job):
        assert stage == "revise"
        calls.append(context)
        candidate = deepcopy(context["snapshot"])
        candidate["flow"]["nodes"] = []
        candidate["screens"] = []
        return candidate, {"stage": stage}
    monkeypatch.setattr(worker, "generate", missing)
    response = client.post(f"/api/projects/{pid}/jobs", json={"kind":"revise", "request":"기준을 보완해 주세요",
                           "base_version":0, "base_proposal_id":original["id"]})
    assert response.status_code == 201, response.text
    process(response.json()["id"])
    result = bundle(client, pid)
    assert result["job"]["status"] == "failed"
    assert result["proposal"]["id"] == original["id"]
    assert len(calls) == 2
    assert set(calls[1]["missing_draft_parts"]) == {"flow", "screens"}


def test_renamed_feature_with_retained_references_never_replaces_existing_proposal(client, monkeypatch):
    from app import worker
    pid, initial = generated(client)
    original = initial["proposal"]
    feature_id = original["candidate"]["features"][0]["id"]
    calls = []

    def renamed(stage, context, job):
        calls.append(context)
        candidate = deepcopy(context["snapshot"])
        candidate["features"][0]["id"] = feature_id + "-renamed"
        return candidate, {"stage": stage}

    monkeypatch.setattr(worker, "generate", renamed)
    response = client.post(f"/api/projects/{pid}/jobs", json={"kind":"revise", "request":"문장을 보완해 주세요",
                           "base_version":0, "base_proposal_id":original["id"]})
    response.raise_for_status()
    process(response.json()["id"])
    result = bundle(client, pid)
    assert result["job"]["status"] == "failed"
    assert result["proposal"]["id"] == original["id"]
    assert len(calls) == 2
    assert "feature:" + feature_id in calls[1]["missing_draft_parts"]


def test_revision_can_remove_an_item_when_all_its_references_are_removed():
    from app.worker import missing_draft_parts
    snapshot = example_snapshot()
    feature = snapshot["features"][0]
    snapshot["features"].append({**feature, "id": "unreferenced-feature"})
    revised = deepcopy(snapshot)
    revised["features"] = [item for item in revised["features"] if item["id"] != "unreferenced-feature"]
    assert missing_draft_parts(snapshot, revised) == []

@pytest.mark.parametrize("invalid", [[0, 0], [0, 99], [-1]])
def test_review_projection_retries_invalid_model_indices(monkeypatch, invalid):
    from app import business_review, generation

    snapshot = example_snapshot()
    proposal = {"candidate": snapshot, "issues": []}
    rows = [dict(id="row-1", target="planning", title="", choices=[], blocking=False,
                 question="신청 기한을 정한다")]
    calls = []
    def projected(stage, context, job, system, *args):
        calls.append(system)
        members = invalid if len(calls) == 1 else [0]
        return {"decisions": [{"members": members, "question": "언제까지 신청할 수 있나요?",
                               "options": ["당일까지 신청할 수 있어요", "전날까지 신청할 수 있어요"]}],
                "corrections": [], "screen_checks": []}, {}
    monkeypatch.setattr(generation, "structured_completion", projected)
    plan = business_review.build(proposal, rows, {"ai_mode": "live"}, [])
    assert len(calls) == 2 and "중복되거나 존재하지 않는" in calls[1]
    assert plan["groups"][0]["members"] == ["row-1"]
    assert len(plan["groups"][0]["parts"][0]["options"]) == 2


def test_review_projection_drops_repeated_invalid_indices(monkeypatch):
    from app import business_review, generation

    proposal = {"candidate": example_snapshot(), "issues": []}
    rows = [dict(id="row-1", target="planning", title="", choices=[], blocking=False, question="확인")]
    calls = []
    def projected(*args):
        calls.append(1)
        return {"decisions": [{"members": [0, 0], "question": "확인할까요?", "options": []}],
                "corrections": [], "screen_checks": []}, {}
    monkeypatch.setattr(generation, "structured_completion", projected)
    plan = business_review.build(proposal, rows, {"ai_mode": "live"}, [])
    assert len(calls) == 2
    assert [group["members"] for group in plan["groups"] if "row-1" in group["members"]] == [["row-1"]]


def test_review_projection_drops_only_invalid_parts(monkeypatch):
    from app import business_review, generation

    proposal = {"candidate": example_snapshot(), "issues": []}
    rows = [dict(id="row-1", target="planning", title="", choices=[], blocking=True, question="확인")]
    def projected(*args):
        return {"decisions": [{"members": [99], "question": "확인할까요?", "options": []}],
                "corrections": [{"field": 0, "rule": 10**6, "replacement": "다른 문장"},
                                {"field": 10**6, "rule": 0, "replacement": "다른 문장"}],
                "screen_checks": []}, {}
    monkeypatch.setattr(generation, "structured_completion", projected)
    plan = business_review.build(proposal, rows, {"ai_mode": "live"}, ["업무 기준"])
    # The out-of-range decision and both corrections are dropped; the unasked blocking row becomes a fix as before.
    assert not any("row-1" in group["members"] for group in plan["groups"])
    assert plan["text_edits"] == []
    assert {"target": "planning", "question": "확인", "answer": business_review.VALIDATE_RULE} in plan["fixes"]


def test_edit_handling_does_not_set_scope_for_required_date():
    from app.decision_cards import date_groups

    snapshot, issues = date_decision_draft()
    statement = "생산완료예정일의 필수 입력 여부, 날짜 유효성·범위 규칙, 수정 시 처리 방식은 아직 정해지지 않았다."
    snapshot["planning"]["policies"][-2]["statement"] = statement
    issues[0]["message"] = statement + " (확인 필요)"
    rows = draft_checklist.source_items({"candidate": snapshot, "issues": issues, "diff": []})
    group = next(group for group in date_groups(rows, snapshot) if "입력 기준" in group["question"])
    assert group["question"] == "생산완료예정일 입력 기준"
    assert group["parts"][0]["prompt"] == "날짜를 꼭 입력해야 하나요?"


def test_semantic_issues_drop_only_pack_evidence_findings_on_the_implementation_plan():
    from app.planning_pipeline import semantic_issues

    def finding(target, message):
        return dict(target=target, message=message)

    dropped = [
        finding("task-003", "기존 대상으로 기재한 PlanSaveReq가 제공된 연결 발췌에서 심볼 원문이 확인되지 않습니다. existing_targets에 남기고"),
        finding("implementation.scope[1]", "evidence_ids에 제공된 source_context.evidence에 없는 `code-7221cd2beb270fae8fddaf0f`가 포함"),
        finding("task-add-registrant-column", "existing_targets에 지정한 productionPlanColumns 심볼은 연결된 code-… 발췌에 확인되지 않습니다"),
    ]
    kept = [
        finding("implementation.scope", "저장·조회 연동의 scope가 unverified인데도 task-003은 이를 실제 저장·수정·조회 흐름으로 구현하도록 확정적으로 지시합니다."),
        finding("implementation.tasks", "task-1은 productionPlanColumns에 열을 추가한다고 명시해 실제 코드 변경으로 읽힙니다."),
        finding("policy-registrant-column", "정책이 코드 발췌 내용과 다릅니다."),
    ]
    candidate = {"screens": [], "implementation": {"tasks": []}}
    assert semantic_issues(candidate, dropped + kept) == kept
    assert semantic_issues({"screens": []}, dropped + kept) == dropped + kept


def answered_draft():
    """An unresolved policy and the PRD assumption standing for it, asked as one card and answered with its first option."""
    from app import business_review
    from app.decision_cards import part

    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    planning = snapshot["planning"]
    statement = "승인 전 발주를 취소할 수 있는지 정해지지 않았다."
    planning["policies"].append({"id": "policy-cancel", "statement": statement, "status": "unresolved",
                                 "origin": "inference", "evidence": [], "replaces": []})
    planning["traces"].append({"policy_id": "policy-cancel", "requirement_ids": ["req-order"],
                               "feature_ids": ["feat-order"], "screen_ids": ["screen-order"]})
    snapshot["prd"]["assumptions"] = ["초안 가정: 승인 전 발주는 취소하지 않는다."]
    issues = [{"target": "policy-cancel", "severity": "warning", "message": statement + " (확인 필요)"},
              {"target": "prd", "severity": "warning", "message": "확인이 필요한 가정이 포함되어 있습니다."}]
    option = "승인 전 발주는 등록자가 취소할 수 있다."
    proposal = {"candidate": snapshot, "issues": issues, "diff": [], "review_answers": {}}
    rows = draft_checklist.source_items(proposal)
    proposal["review_answers"][business_review.PLAN_KEY] = {
        "card_version": business_review.CARD_VERSION, "simulation_reviewed": True, "screen_checks": [],
        "fixes": [], "text_edits": [], "correct_now": False, "legacy_answers": [],
        "groups": [{"members": [row["id"] for row in rows], "question": "승인 전에 발주를 취소할 수 있나요?",
                    "options": [option], "assumption": "", "parts": [part(
                        "criterion", "업무 기준", (option, option), ("취소할 수 없어요", "승인 전 발주도 취소할 수 없다."),
                        ("조건이 있어요", "승인 전 발주의 취소 조건", True))]}]}
    for row in rows:
        proposal["review_answers"][row["id"]] = {"status": "queued", "answer": option, "fingerprint": row["fingerprint"]}
    return proposal, option


def test_selected_answers_are_written_in_place_without_the_revision_model():
    proposal, option = answered_draft()
    before = deepcopy(proposal["candidate"])
    candidate = draft_checklist.direct_answers(proposal, "9")
    assert proposal["candidate"] == before
    policy = next(p for p in candidate["planning"]["policies"] if p["id"] == "policy-cancel")
    assert policy == {"id": "policy-cancel", "statement": option, "status": "confirmed", "origin": "user",
                      "evidence": [{"kind": "message", "id": "9", "quote": option}], "replaces": []}
    assert candidate["prd"]["assumptions"] == [option]
    assert {**candidate, "planning": None, "prd": None} == {**before, "planning": None, "prd": None}


@pytest.mark.parametrize("change", ["free_text", "detail", "gap_only", "fix"])
def test_answers_the_draft_cannot_take_verbatim_go_to_the_revision_model(change):
    from app import business_review

    proposal, option = answered_draft()
    answers = proposal["review_answers"]
    if change == "free_text":
        replaced = "등록자는 언제든 취소할 수 있다."
    elif change == "detail":
        replaced = "승인 전 발주의 취소 조건: 당일만"
    else:
        replaced = option
    for key, answer in answers.items():
        if not key.startswith("_"):
            answer["answer"] = replaced
    if change == "gap_only":
        gap = add_gap(proposal, option)
        answers[business_review.PLAN_KEY]["groups"][0]["members"] = [gap["id"]]
    if change == "fix":
        answers[business_review.PLAN_KEY]["fixes"] = [{"target": "snapshot", "question": "기존 문장", "answer": "확정 기준"}]
    assert draft_checklist.direct_answers(proposal, "9") is None


def test_approval_writes_selected_answers_and_keeps_free_text_as_decision_notes():
    proposal, option = answered_draft()
    before = deepcopy(proposal["candidate"])
    plan = draft_checklist.approval(proposal, [], "9")
    assert proposal["candidate"] == before
    assert plan["candidate"] == draft_checklist.direct_answers(proposal, "9")
    assert plan["written"] == [{"question": "승인 전에 발주를 취소할 수 있나요?",
                                "before": "승인 전 발주를 취소할 수 있는지 정해지지 않았다.\n초안 가정: 승인 전 발주는 취소하지 않는다.",
                                "after": option}]
    assert (plan["notes"], plan["left"], plan["rows"]) == ([], 0, 1)
    # A free-text answer leaves the draft as it is and goes to IT verbatim.
    for key, answer in proposal["review_answers"].items():
        if not key.startswith("_"):
            answer["answer"] = "등록자는 언제든 취소할 수 있다."
    plan = draft_checklist.approval(proposal, [], "9")
    assert plan["candidate"] == before and plan["written"] == []
    assert plan["notes"] == [{"kind": "answer", "question": "승인 전에 발주를 취소할 수 있나요?", "answer": "등록자는 언제든 취소할 수 있다."}]
    assert draft_checklist.approval(proposal, [], "9", write=False)["notes"] == plan["notes"]


def test_approval_links_a_confirmed_policy_without_a_trace_so_it_adds_no_blocking():
    from app.planning import planning_issues

    proposal, option = answered_draft()
    planning = proposal["candidate"]["planning"]
    planning["traces"] = [t for t in planning["traces"] if t["policy_id"] != "policy-cancel"]
    plan = draft_checklist.approval(proposal, [], "9")
    assert proposal["candidate"]["planning"]["traces"] == planning["traces"]
    assert plan["candidate"] == draft_checklist.direct_answers(proposal, "9")
    assert plan["written"] and plan["notes"] == []
    # The answer's row has no other policy: the links of the confirmed user policy (policy-order) are borrowed.
    assert {"policy_id": "policy-cancel", "requirement_ids": ["req-order"], "feature_ids": ["feat-order"],
            "screen_ids": ["screen-order"]} in plan["candidate"]["planning"]["traces"]
    assert not [i for i in planning_issues(plan["candidate"]) if i["severity"] == "blocking"]


def add_gap(proposal, answer):
    """Adds a planning gap to the draft's first card, answered with answer. Returns its row."""
    from app import business_review

    gap_text = "초안 가정: 승인 전 발주는 취소하지 않는다고 보았다. 실제 기준 확인 필요."
    proposal["candidate"]["planning"]["gaps"] = [gap_text]
    proposal["issues"].append({"target": "planning", "severity": "warning", "message": "확인 필요: " + gap_text})
    gap, = [row for row in draft_checklist.source_items(proposal) if row["target"] == "planning"]
    assert gap["question"] == gap_text
    proposal["review_answers"][business_review.PLAN_KEY]["groups"][0]["members"].append(gap["id"])
    proposal["review_answers"][gap["id"]] = {"status": "queued", "answer": answer, "fingerprint": gap["fingerprint"]}
    return gap


def test_selected_answer_also_removes_the_planning_gap_of_the_same_card():
    proposal, option = answered_draft()
    gap = add_gap(proposal, option)
    before = deepcopy(proposal["candidate"])
    plan = draft_checklist.approval(proposal, [], "9")
    candidate = plan["candidate"]
    assert proposal["candidate"] == before
    assert candidate == draft_checklist.direct_answers(proposal, "9")
    policy = next(p for p in candidate["planning"]["policies"] if p["id"] == "policy-cancel")
    assert (policy["statement"], policy["status"]) == (option, "confirmed")
    assert candidate["prd"]["assumptions"] == [option]
    assert candidate["planning"]["gaps"] == []
    assert plan["written"] == [{"question": "승인 전에 발주를 취소할 수 있나요?",
                                "before": "\n".join(["승인 전 발주를 취소할 수 있는지 정해지지 않았다.",
                                                     "초안 가정: 승인 전 발주는 취소하지 않는다.", gap["question"]]),
                                "after": option}]
    assert plan["notes"] == []


def test_a_semantic_finding_in_the_same_card_does_not_stop_the_write():
    from app import business_review

    proposal, option = answered_draft()
    finding = {"target": "req-1, feat-1", "severity": "warning", "message": "취소 기준이 요구사항과 기능에서 다르게 서술됩니다."}
    proposal["issues"].append(finding)
    semantic, = [row for row in draft_checklist.source_items(proposal) if row["target"] == finding["target"]]
    proposal["review_answers"][business_review.PLAN_KEY]["groups"][0]["members"].append(semantic["id"])
    proposal["review_answers"][semantic["id"]] = {"status": "queued", "answer": option, "fingerprint": semantic["fingerprint"]}
    plan = draft_checklist.approval(proposal, [], "9")
    assert len(plan["written"]) == 1 and plan["notes"] == []
    policy = next(p for p in plan["candidate"]["planning"]["policies"] if p["id"] == "policy-cancel")
    assert (policy["statement"], policy["status"]) == (option, "confirmed")


def test_a_card_of_only_planning_gaps_stays_a_decision_note():
    from app import business_review

    proposal, option = answered_draft()
    gap = add_gap(proposal, option)
    proposal["review_answers"][business_review.PLAN_KEY]["groups"][0]["members"] = [gap["id"]]
    plan = draft_checklist.approval(proposal, [], "9")
    assert plan["written"] == [] and plan["candidate"]["planning"]["gaps"] == [gap["question"]]
    assert plan["notes"] == [{"kind": "answer", "question": "승인 전에 발주를 취소할 수 있나요?", "answer": option}]


def test_approval_sends_unanswered_semantic_findings_to_it_and_holds_other_open_rows():
    from app import business_review

    proposal, option = answered_draft()
    finding = {"target": "planning-semantic", "severity": "blocking", "message": "취소 버튼이 승인 후에도 보입니다."}
    proposal["issues"].append(finding)
    semantic, = [row for row in draft_checklist.source_items(proposal) if row["target"] == "planning-semantic"]
    proposal["review_answers"][business_review.PLAN_KEY]["groups"].append(
        {"members": [semantic["id"]], "question": finding["message"], "options": [], "assumption": "", "parts": []})
    plan = draft_checklist.approval(proposal, [finding], "9")
    assert plan["notes"] == [{"kind": "check", "question": finding["message"], "answer": ""}]
    assert plan["left"] == 0 and len(plan["written"]) == 1
    # Not a semantic finding of the draft's review: the open row still holds approval.
    assert draft_checklist.approval(proposal, [], "9")["left"] == 1


def test_review_plan_carries_over_when_the_revision_only_took_the_answers():
    from app import business_review
    from app.schema import changes

    proposal, option = answered_draft()
    candidate = draft_checklist.direct_answers(proposal, "9")
    issues = [{"target": "prd", "severity": "warning", "message": "확인이 필요한 가정이 포함되어 있습니다."}]
    diff = changes(proposal["candidate"], candidate)
    answers = draft_checklist.carry_answers(proposal, candidate, issues, diff)
    revised = {"candidate": candidate, "issues": issues, "diff": diff, "review_answers": answers}
    plan = draft_checklist.carry_plan(proposal, revised)
    previous = proposal["review_answers"][business_review.PLAN_KEY]
    assert plan["groups"] == previous["groups"] and plan["card_version"] == previous["card_version"]
    assert (plan["fixes"], plan["text_edits"], plan["correct_now"], plan["repair_simulation"]) == ([], [], False, False)
    # The newly confirmed policy gets the standard screen check; nothing is left to ask.
    assert [(check["policy_id"], check["screen_id"]) for check in plan["screen_checks"]] == [("policy-cancel", "screen-order")]
    assert draft_checklist.items({**revised, "review_answers": {**answers, business_review.PLAN_KEY: plan}}) == []
    # A new question row means the plan is prepared again.
    added = [*issues, {"target": "feat-order", "severity": "blocking", "message": "취소 예외 동작이 없습니다."}]
    assert draft_checklist.carry_plan(proposal, {**revised, "issues": added}) is None
    # So does an answer the revision did not take (its row is still there with the same fingerprint).
    assert draft_checklist.carry_plan(proposal, {**proposal, "review_answers": draft_checklist.carry_answers(
        proposal, proposal["candidate"], proposal["issues"], [])}) is None


def test_semantic_review_scope_follows_changed_policies_and_features():
    from app.planning_pipeline import review_scope

    proposal, option = answered_draft()
    before = proposal["candidate"]
    assert review_scope(before, draft_checklist.direct_answers(proposal, "9")) == {
        "policy_ids": ["policy-cancel"], "feature_ids": ["feat-order"]}
    feature = deepcopy(before)
    feature["features"][0]["description"] += " 취소 버튼을 둔다."
    assert review_scope(before, feature) == {"policy_ids": ["policy-cancel", "policy-order"], "feature_ids": ["feat-order"]}
    text_only = deepcopy(before)
    text_only["prd"]["assumptions"] = [option]
    assert review_scope(before, text_only) is None


def test_repeated_applies_turn_new_semantic_blockers_into_confirm_only_cards():
    from app import business_review
    from app.planning_pipeline import checklist_findings, defer_new_findings

    candidate = answered_draft()[0]["candidate"]
    known = {"severity": "blocking", "target": "policy-order", "message": "수량 기준이 화면과 다릅니다."}
    same_target = {"severity": "blocking", "target": "policy-order", "message": "수량 제한이 화면에 없습니다."}
    new = {"severity": "blocking", "target": "feat-order", "message": "취소 예외 동작이 없습니다."}
    conflict = {"key": "cancel", "title": "승인 뒤에도 취소할 수 있나요?", "reason": "승인 뒤 기준이 필요해요.",
                "options": ["취소할 수 있어요", "취소할 수 없어요"], "policy_ids": ["policy-order"]}
    deferred = defer_new_findings({"issues": [known, same_target, new], "conflicts": [conflict]}, [known], candidate)
    assert deferred["conflicts"] == []
    findings = checklist_findings(deferred)
    assert [f for f in findings if f["severity"] == "blocking"] == [known, same_target]
    late = [f for f in findings if f["severity"] == "warning"]
    assert [f["message"] for f in late] == [business_review.LATE_FINDING + new["message"],
                                           business_review.LATE_FINDING + conflict["title"] + " · " + conflict["reason"]]
    assert defer_new_findings(deferred, [known], candidate) == deferred
    proposal = {"candidate": candidate, "issues": late, "diff": [], "review_answers": {}}
    proposal["review_answers"][business_review.PLAN_KEY] = business_review.build(
        proposal, draft_checklist.source_items(proposal), {"ai_mode": "mock"}, [])
    cards = draft_checklist.items(proposal)
    assert [card["question"] for card in cards] == [f["message"] for f in late]
    assert not any(card["blocking"] or card["parts"] or card["choices"] for card in cards)


def test_selected_answers_apply_without_revision_call_and_skip_review_preparation(client, monkeypatch):
    from app import business_review, worker
    from app.db import connect
    from app.planning import digest
    from app.review import review
    from psycopg.types.json import Jsonb

    pid, state = generated(client)
    proposal, option = answered_draft()
    snapshot = proposal["candidate"]
    source = next(message for message in state["messages"] if message["role"] == "user")
    snapshot["planning"]["policies"][0]["evidence"] = [{"kind": "message", "id": str(source["id"]), "quote": source["content"]}]
    with connect() as c:
        confirmed = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=0", (pid,)).fetchone()["snapshot"]
    issues, diff = review(confirmed, snapshot)
    plan = proposal["review_answers"][business_review.PLAN_KEY]
    checkpoint = {"checklist_token": "earlier", "checklist_semantic": {"issues": [], "conflicts": []},
                  "semantic_validation": {"candidate_hash": digest(snapshot), "issues": []}}
    proposal_id = state["proposal"]["id"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s", (Jsonb(checkpoint), state["job"]["id"]))
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,diff=%s,review_answers=%s WHERE id=%s",
                  (Jsonb(snapshot), Jsonb(issues), Jsonb(diff), Jsonb({business_review.PLAN_KEY: plan}), proposal_id))
    before = bundle(client, pid)["proposal"]
    assert not before["review_needs_preparation"]
    item, = before["review_items"]
    path = f"/api/projects/{pid}/proposals/{proposal_id}/review"
    saved = client.put(f"{path}/items/{item['id']}", json={
        "token": before["review_token"], "action": "select", "selections": [{"part_id": "criterion", "option_index": 0}]})
    saved.raise_for_status()
    execution = {"id": str(uuid4()), "token": saved.json()["token"]}
    client.post(path + "/apply", json=execution).raise_for_status()
    calls = []
    model = worker.generate

    def recorded(stage, context, job):
        calls.append((stage, context.get("review_scope")))
        return model(stage, context, job)

    monkeypatch.setattr(worker, "generate", recorded)
    process(execution["id"])
    final = bundle(client, pid)
    after = final["proposal"]
    assert after["id"] != proposal_id, final["job"]
    (stage, scope), = calls  # no "revise" call; the semantic review covers what the answers changed
    assert stage == "semantic_review" and "policy-cancel" in scope["policy_ids"]
    policy = next(p for p in after["candidate"]["planning"]["policies"] if p["id"] == "policy-cancel")
    assert (policy["status"], policy["statement"]) == ("confirmed", option)
    assert after["candidate"]["prd"]["assumptions"] == [option]
    assert not after["review_needs_preparation"]
    with connect() as c:
        stored = c.execute("SELECT review_answers FROM studio_proposals WHERE id=%s", (after["id"],)).fetchone()["review_answers"]
    assert stored[draft_checklist.APPLY_ROUNDS] == {"count": 1}
    assert stored[business_review.PLAN_KEY]["groups"] == plan["groups"]
