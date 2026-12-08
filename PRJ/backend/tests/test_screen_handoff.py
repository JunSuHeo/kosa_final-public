import json
from pathlib import Path
from uuid import uuid4
import pytest
from psycopg.types.json import Jsonb
from app.db import connect
from app.schema import validate_snapshot
from app.screen_review import optional_field_edits
from test_studio import bundle, make_project


def fixture():
    return json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())


def test_optional_field_on_each_supported_screen():
    s = fixture()
    s["planning"]["policies"][0]["statement"] = "비고를 선택하지 않아도 생산계획을 저장할 수 있다."
    second = {**s["screens"][0], "id": "update"}
    s["screens"].append(second)
    s["planning"]["traces"][0]["screen_ids"].append("update")
    for screen in s["screens"]:
        screen["source_screen_id"] = "form"
    catalog = {"screens": [{"id": "form", "elements": [{"id": "remark", "label": "비고", "operations": ["required"]}]}]}
    edits = optional_field_edits(s, catalog)
    assert [e["path"] for e in edits] == [["screens", 0, "native_changes"], ["screens", 1, "native_changes"]]
    assert all(e["text"][0]["required"] is False for e in edits)
    s["planning"]["policies"][0]["statement"] = "비고 없이 저장할 수 없다."
    assert not optional_field_edits(s, catalog)
    s["planning"]["policies"][0]["statement"] = "비고 공란 저장 가능"
    assert len(optional_field_edits(s, catalog)) == 2
    catalog["screens"][0]["elements"][0]["operations"] = []
    assert not optional_field_edits(s, catalog)


@pytest.mark.parametrize("outcome,kind", [("passed", None), ("failed", "fix"), ("unverified", "check")])
def test_screen_outcome_approval_and_readback(client, outcome, kind):
    pid, _ = make_project(client)
    path = f"/api/projects/{pid}"
    job = bundle(client, pid)["job"]
    client.post(path + f"/jobs/{job['id']}/cancel", json={}).raise_for_status()
    s = fixture()
    case = s["planning"]["scenarios"][0]
    case.update(expected={"mode":"all","conditions":[]}, expected_message=None,
                expected_screen_id=None, expected_tables=[])
    issues = validate_snapshot(s)
    proposal_id = uuid4()
    with connect() as c:
        c.execute("INSERT INTO studio_proposals(id,project_id,base_version,candidate,summary,issues,diff) "
                  "VALUES (%s,%s,0,%s,'fixture',%s,'[]')", (proposal_id,pid,Jsonb(s),Jsonb(issues)))
    url = path + "/proposals/" + str(proposal_id)
    client.post(url + "/review/prepare", json={}).raise_for_status()
    prop = bundle(client, pid)["proposal"]
    token = prop["review_token"]
    for item in prop["review_items"]:
        saved = client.put(url + "/review/items/" + item["id"], json={"action":"confirm","token":token})
        saved.raise_for_status()
        token = saved.json()["token"]
    check, = prop["screen_checks"]
    response = client.put(url + "/review/screens/" + check["id"], json={"outcome":outcome,"token":token})
    response.raise_for_status()
    accept = {"expected_version":0, "acknowledge_warnings":True, "review_token":response.json()["token"]}
    assert client.post(url + "/approve", json={**accept,"review_token":"old"}).status_code == 409
    for _ in range(2):
        result = client.post(url + "/approve", json=accept)
        assert result.status_code == 200, result.text
        assert result.json()["version"] == 1
    actions = bundle(client,pid)["revision"]["screen_actions"]
    assert [a["kind"] for a in actions] == ([] if kind is None else [kind])
    assert client.get(path + "/revisions/1/handoff").json()["screen_actions"] == actions
    assert client.get(path + "/revisions/1").json()["screen_actions"] == actions
    # Make a different, valid draft of v1; closing v2 cannot rewrite v1's handoff.
    case["expected_message"] = "발주 등록 완료"
    s["prd"]["title"] += " 수정"
    created = client.post(path + "/proposals", json={"base_version":1, "snapshot":s})
    created.raise_for_status()
    next_prop = bundle(client, pid)["proposal"]
    next_url = path + "/proposals/" + next_prop["id"]
    client.post(next_url + "/review/prepare", json={}).raise_for_status()
    next_prop = bundle(client, pid)["proposal"]
    next_token = next_prop["review_token"]
    for item in next_prop["review_items"]:
        saved = client.put(next_url + "/review/items/" + item["id"], json={"action":"confirm","token":next_token})
        saved.raise_for_status()
        next_token = saved.json()["token"]
    for item in next_prop["screen_checks"]:
        next_token = client.put(next_url + "/review/screens/" + item["id"],
                                json={"token":next_token,"outcome":"passed"}).json()["token"]
    client.post(next_url + "/approve", json={"expected_version":1,"acknowledge_warnings":True,
                                              "review_token":next_token}).raise_for_status()
    assert client.get(path + "/revisions/1/handoff").json()["screen_actions"] == actions
    assert client.get(path + "/revisions/2/handoff").json()["screen_actions"] == []

def test_legacy_ui_finding_does_not_release_unrelated_blocker():
    from app import screen_review
    from app.business_review import PLAN_KEY
    from app.draft_checklist import source_items
    snapshot = fixture()
    pair = next(iter(screen_review.candidates(snapshot).values()))
    ui_issue = {"target": "planning-semantic", "severity": "blocking",
                "message": pair["policy_id"] + "의 업무 기준이 화면 시안에서 확인되지 않습니다."}
    business_issue = {**ui_issue, "message": "업무 정책이 제거되었습니다."}
    proposal = {"candidate": snapshot, "issues": [ui_issue, business_issue], "diff": [], "review_answers": {}}
    spec = {key: "화면에서 저장을 확인해 주세요." for key in
            ("unverified_summary", "failed_summary", "check_action", "fix_action", "procedure")}
    checks = screen_review.materialize(proposal, source_items(proposal), [],
                                       [{**spec, "id": pair["id"], "findings": [0, 1]}])
    plan = {"screen_checks": checks, "text_edits": [{"path": ["screens", 0, "native_changes"], "text": []}]}
    proposal["review_answers"][PLAN_KEY] = plan
    assert screen_review.remaining(proposal, proposal["issues"]) == [business_issue]
    assert not screen_review.has_blocking_edits(proposal)
    plan["text_edits"].append({"path": ["prd", "assumptions", 0], "text": "수정할 업무 기준"})
    assert screen_review.has_blocking_edits(proposal)
