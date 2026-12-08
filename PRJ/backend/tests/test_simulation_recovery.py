from copy import deepcopy
import json
from pathlib import Path

import pytest

from app import simulation_recovery
from app.schema import validate_snapshot

def draft():
    s = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    s["screens"].append({**s["screens"][0], "id":"edit","title":"생산계획 수정",
                         "blocks":[{"id":"edit-remark","type":"input","label":"비고","content":"","target_screen_id":None}]})
    p = s["planning"]
    p["policies"][0]["statement"] = "생산계획 등록과 생산계획 수정 화면에 같은 비고 목록을 적용한다."
    p["simulation"]["fields"].append({"id":"remark","label":"비고","type":"select","options":["기본","긴급"],
                                       "initial":None,"required":False,"minimum":None,"maximum":None})
    return s


@pytest.mark.parametrize("binding_missing,case_missing", [(True,False),(False,True),(True,True)])
def test_recovers_only_missing_binding_and_case(binding_missing, case_missing):
    complete, _ = simulation_recovery.repair(draft())
    partial = deepcopy(complete)
    p = partial["planning"]
    if binding_missing:
        p["simulation"]["inputs"] = [i for i in p["simulation"]["inputs"] if i["block_id"] != "edit-remark"]
    if case_missing:
        p["scenarios"].pop()
    recovered, notes = simulation_recovery.repair(partial)
    assert notes and recovered == complete
    assert not any(i["severity"] == "blocking" for i in validate_snapshot(recovered))
    assert simulation_recovery.repair(recovered) == (complete, [])
    assert recovered["screens"][0] == partial["screens"][0]


def test_legacy_select_value_can_be_loaded_but_not_newly_entered():
    snapshot, _ = simulation_recovery.repair(draft())
    scenario = snapshot["planning"]["scenarios"][-1]
    scenario["tables"][0]["rows"][0][1] = "예전 비고"
    assert not any(i["severity"] == "blocking" for i in validate_snapshot(snapshot))
    scenario["steps"][1]["value"] = "예전 비고"
    assert any(i["message"] == "시나리오 입력값 형식이 맞지 않습니다." for i in validate_snapshot(snapshot))


def test_multiple_existing_roles_are_valid_but_unknown_role_is_blocked():
    snapshot = draft()
    snapshot["prd"]["roles"] = ["작업자", "반장"]
    feature = snapshot["features"][0]
    feature["actor"] = "작업자, 반장"
    role_issue = "PRD에 정의되지 않은 사용자 역할입니다."
    assert not any(i["target"] == feature["id"] and i["message"] == role_issue for i in validate_snapshot(snapshot))
    feature["actor"] = "작업자, 미등록"
    assert any(i["target"] == feature["id"] and i["message"] == role_issue for i in validate_snapshot(snapshot))
