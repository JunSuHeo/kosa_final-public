import json
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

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
    process(request["id"])
    final = bundle(client, pid)["proposal"]
    assert final["candidate"]["prd"]["sections"][0]["content"] == "비고는 선택 입력"
    assert final["validation"]["state"] == "ready" and not final["review_items"]
    assert client.post(path + "/proposals/" + final["id"] + "/approve", json=approve).json()["version"] == 1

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
    assert client.post(url,json=accept).status_code == 409
    fresh["conflicts"] = []
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s",
                  (Jsonb({"checklist_semantic":fresh}),job_id))
    current = bundle(client,pid)["proposal"]
    assert current["issues"] == [warning]
    assert current["validation"]["state"] == "ready"
    assert client.post(url,json=accept).status_code == 200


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
