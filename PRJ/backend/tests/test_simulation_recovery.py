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


def test_checkbox_glyphs_in_boolean_columns_become_booleans():
    from app.planning import normalize_checkboxes
    snapshot, _ = simulation_recovery.repair(draft())
    sim = snapshot["planning"]["simulation"]
    sim["fields"].append({"id":"plan-select","label":"선택","type":"boolean","options":[],"initial":"□",
                          "required":False,"minimum":None,"maximum":None})
    scenario = snapshot["planning"]["scenarios"][-1]
    table = next(t for t in sim["tables"] if t["id"] == scenario["tables"][0]["table_id"])
    table["field_ids"].append("plan-select")
    table["rows"] = [[*row, "☑"] for row in table["rows"]]
    for seed in scenario["tables"] + scenario["expected_tables"]:
        seed["rows"] = [[*row, "□"] for row in seed["rows"]]
    for control in sim["fixture_controls"]:
        if control["id"] == table["block_id"]:
            control["columns"].append("선택")
    format_issue = "가상 표의 열 또는 값 형식이 맞지 않습니다."
    assert any(i["message"] == format_issue for i in validate_snapshot(snapshot))
    before = deepcopy(snapshot)
    fixed = normalize_checkboxes(snapshot)
    assert snapshot == before
    assert not any(i["severity"] == "blocking" for i in validate_snapshot(fixed))
    fixed_sim = fixed["planning"]["simulation"]
    assert fixed_sim["fields"][-1]["initial"] is False
    assert all(row[-1] is True for t in fixed_sim["tables"] if t["id"] == table["id"] for row in t["rows"])
    assert fixed["planning"]["scenarios"][-1]["tables"][0]["rows"][0][-1] is False
    assert normalize_checkboxes(fixed) is fixed


def fixture():
    return json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())


def blocking(snapshot):
    return [i for i in validate_snapshot(snapshot) if i["severity"] == "blocking"]


def test_a_scenario_on_a_broken_table_becomes_a_real_screen_check():
    snapshot = fixture()
    p = snapshot["planning"]
    goods = p["simulation"]["tables"][0]
    goods["block_id"] = "missing-block"
    p["scenarios"][1]["tables"] = [{"table_id": goods["id"], "rows": [["A", "정상", 1]]}]
    issues = validate_snapshot(snapshot)
    assert {i["target"] for i in issues if i["severity"] == "blocking"} == {goods["id"]}
    fixed, notes = simulation_recovery.downgrade_broken_simulation(snapshot, issues)
    assert notes == [simulation_recovery.DOWNGRADE_NOTE] and not blocking(fixed)
    kept, manual = fixed["planning"]["scenarios"]
    assert kept == p["scenarios"][0]
    assert manual["status"] == "unsupported" and manual["reason"] == simulation_recovery.MANUAL_REASON
    assert manual["title"] == p["scenarios"][1]["title"] and manual["feature_ids"] == p["scenarios"][1]["feature_ids"]
    assert manual["steps"] == manual["tables"] == manual["initial"] == []
    assert goods["id"] not in {t["id"] for t in fixed["planning"]["simulation"]["tables"]}
    assert fixed["planning"]["simulation"]["actions"] == p["simulation"]["actions"]


def test_a_broken_table_an_action_still_uses_empties_the_simulation():
    snapshot = fixture()
    snapshot["planning"]["simulation"]["tables"][1]["block_id"] = "missing-block"  # orders: both actions write it
    fixed, notes = simulation_recovery.downgrade_broken_simulation(snapshot, validate_snapshot(snapshot))
    assert notes and not blocking(fixed)
    assert all(c["status"] == "unsupported" for c in fixed["planning"]["scenarios"])
    assert fixed["planning"]["simulation"] == {"fixture_controls": [], "fields": [], "inputs": [], "tables": [], "actions": []}


def test_other_blocking_issues_leave_the_draft_unchanged():
    snapshot = fixture()
    snapshot["planning"]["simulation"]["tables"][0]["block_id"] = "missing-block"
    issues = validate_snapshot(snapshot) + [
        {"severity": "blocking", "target": snapshot["features"][0]["id"], "message": "기능 설명을 확인해 주세요."}]
    assert simulation_recovery.downgrade_broken_simulation(snapshot, issues) == (snapshot, [])
    clean = fixture()
    assert simulation_recovery.downgrade_broken_simulation(clean, validate_snapshot(clean)) == (clean, [])
