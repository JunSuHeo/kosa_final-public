from copy import deepcopy
from app import draft_structure


def test_recover_structural_blockers_without_changing_policy():
    snapshot = {"flow":{"nodes":[{"id":"start","type":"start","x":0,"y":0},{"id":"form","type":"screen","x":100,"y":0}],
                        "edges":[{"id":"a","source":"start","target":"form","label":""}]},
                "screens":[{"id":"form","title":"주문 등록","blocks":[],"source_screen_id":None}],
                "planning":{"policies":[],"scenarios":[{"id":"pending","status":"needs_confirmation","reason":"서버 결과 확인 필요",
                  "steps":[{"kind":"click"}],"initial":[],"tables":[]}],"simulation":{}}}
    catalog={"screens":[{"id":"entry","title":"주문 등록","elements":[]}]}
    original=deepcopy(snapshot)
    fixed,notes=draft_structure.repair_structure(snapshot,catalog)
    assert snapshot==original and notes
    assert fixed["screens"][0]["source_screen_id"]=="entry"
    end=next(n for n in fixed["flow"]["nodes"] if n["type"]=="end")
    assert any(e["source"]=="form" and e["target"]==end["id"] for e in fixed["flow"]["edges"])
    assert fixed["planning"]["scenarios"][0]["status"]=="needs_confirmation"
    assert not fixed["planning"]["scenarios"][0]["steps"]
    assert draft_structure.repair_structure(fixed,catalog)==(fixed,[])
    catalog["screens"].append(dict(catalog["screens"][0],id="another"))
    assert draft_structure.repair_structure(snapshot,catalog)[0]["screens"][0]["source_screen_id"] is None


def test_optional_save_needs_an_affirmative_rule_and_real_empty_row_expectation():
    screen = {"id":"form","title":"주문 등록","blocks":[{"id":"note","type":"input"}]}
    case = dict(id="case",title="비고 미선택 저장",given=[],when=["저장한다"],then=[],
                steps=[],tables=[],initial=[],policy_ids=["optional"])
    sim = dict(fields=[dict(id="note-value",type="select",label="비고",options=["A","B"],required=False,initial=None)],
               inputs=[dict(block_id="note",field_id="note-value")],tables=[],actions=[])
    assert not draft_structure.complete_case(case,screen,sim,"비고를 선택하지 않아도 저장할 수 없다.")
    assert draft_structure.complete_case(case,screen,sim,"비고를 선택하지 않아도 주문을 저장할 수 있다.")
    assert case["steps"][0]["target_id"] == sim["actions"][0]["id"]
    assert case["expected_tables"] == [dict(table_id=sim["tables"][0]["id"],rows=[[None]])]
    assert not draft_structure.complete_case(case,screen,sim,"비고를 선택하지 않아도 주문을 저장할 수 있다.")


def test_grid_preview_repairs_only_an_unambiguous_table_reference():
    import json
    from pathlib import Path
    from app.planning import planning_issues

    snapshot = json.loads((Path(__file__).resolve().parents[2] / "frontend/tests/simulation-fixture.json").read_text())
    sim = snapshot["planning"]["simulation"]
    table = sim["tables"][0]
    screen = next(s for s in snapshot["screens"] if any(b["id"] == table["block_id"] for b in s["blocks"]))
    block = next(b for b in screen["blocks"] if b["id"] == table["block_id"])
    labels = {f["id"]: f["label"] for f in sim["fields"]}
    block["columns"] = [labels[field_id] for field_id in table["field_ids"]]
    screen.update(source_screen_id="original-grid", grid_preview_block_id=block["id"])
    table["block_id"] = "original-grid"
    assert any(i["target"] == table["id"] and "가상 데이터가 없습니다" in i["message"] for i in planning_issues(snapshot))

    fixed, notes = draft_structure.repair_structure(snapshot)
    assert notes
    assert fixed["planning"]["simulation"]["tables"][0]["block_id"] == block["id"]
    assert not any(i["target"] == table["id"] and i["severity"] == "blocking" for i in planning_issues(fixed))
    assert table["block_id"] == "original-grid"
    assert draft_structure.repair_structure(fixed) == (fixed, [])

    block["columns"][-1] = "다른 항목"
    assert draft_structure.repair_structure(snapshot) == (snapshot, [])


def test_retry_repairs_pending_draft_with_validation_only_answers(client):
    from uuid import uuid4
    from psycopg.types.json import Jsonb
    from app import draft_checklist
    from app.db import connect
    from app.worker import process
    from test_draft_checklist import example_snapshot
    from test_studio import bundle, make_project

    pid,_ = make_project(client)
    path = f"/api/projects/{pid}"
    client.post(path+"/jobs/"+bundle(client,pid)["job"]["id"]+"/cancel",json={}).raise_for_status()
    s = example_snapshot()
    s["prd"]["assumptions"] = []
    client.post(path+"/proposals",json={"snapshot":s,"base_version":0}).raise_for_status()
    before = bundle(client,pid)["proposal"]
    terminal = next(n for n in s["flow"]["nodes"] if n["type"]=="end")
    terminal["type"] = "action"
    issue = dict(target="flow",severity="blocking",message="흐름에 시작과 종료 노드가 필요합니다.")
    plan = {"groups":[], "text_edits":[], "fixes":[dict(target="flow",question=issue["message"],answer=draft_checklist.VALIDATE_RULE)]}
    with connect() as c:
        c.execute("UPDATE studio_proposals SET candidate=%s,issues=%s,review_answers=%s WHERE id=%s",
                  (Jsonb(s),Jsonb([issue]),Jsonb({draft_checklist.PLAN_KEY:plan}),before["id"]))
    before = bundle(client,pid)["proposal"]
    assert before["validation"]["state"]=="blocked"
    job=client.post(path+"/proposals/"+before["id"]+"/review/revalidate",
                    json={"id":str(uuid4()),"token":before["review_token"]})
    job.raise_for_status()
    process(job.json()["id"])
    after=bundle(client,pid)["proposal"]
    assert after["id"]!=before["id"]
    assert any(n["type"]=="end" for n in after["candidate"]["flow"]["nodes"])
    assert after["validation"]["state"]=="ready"


def test_display_grid_recovers_missing_text_fields_and_explicit_policy_successor():
    plan = {"simulation": {"fields": [], "actions": [], "inputs": [], "tables": [
        {"id": "demo", "block_id": "grid", "field_ids": ["pick", "date"], "rows": [["", "2026-12-09"]],
         "select_when": {"conditions": []}, "policy_ids": ["old"]}]},
        "policies": [{"id": "old", "status": "superseded", "replaces": []},
                     {"id": "new", "status": "confirmed", "origin": "user", "replaces": ["old"]}],
        "scenarios": [{"expected_tables": [{"table_id": "demo", "rows": [["", "2026-12-10"]]}]}]}
    screens = [{"grid_preview_block_id": "grid", "blocks": [{"id": "grid", "type": "table", "columns": ["", "예정일"]}]}]
    ambiguous = deepcopy(plan)
    ambiguous["scenarios"][0]["expected_tables"][0]["rows"][0][1] = 42
    assert not draft_structure.repair_display_tables(ambiguous, screens)
    assert ambiguous["simulation"]["fields"] == []
    assert draft_structure.repair_display_tables(plan, screens)
    sim = plan["simulation"]
    assert [(f["id"], f["label"], f["type"]) for f in sim["fields"]] == [("pick", "", "text"), ("date", "예정일", "text")]
    assert sim["tables"][0]["policy_ids"] == ["new"]
    assert not draft_structure.repair_display_tables(plan, screens)


def test_scenario_table_reference_by_block_id_is_relinked_only_when_unique():
    sim = dict(tables=[dict(id="sim-plan-list-table", block_id="table-plan-list-fixture", field_ids=[], rows=[], select_when={"mode": "all", "conditions": []})])
    case = dict(id="case", status="unsupported", reason="", tables=[dict(table_id="table-plan-list-fixture", rows=[])],
                expected_tables=[dict(table_id="table-plan-list-fixture", rows=[]), dict(table_id="sim-plan-list-table", rows=[])])
    snapshot = {"flow": {"nodes": [{"id": "s", "type": "start", "x": 0, "y": 0}, {"id": "e", "type": "end", "x": 1, "y": 0}],
                         "edges": [{"id": "a", "source": "s", "target": "e", "label": ""}]}, "screens": [],
                "planning": {"policies": [], "scenarios": [case], "simulation": sim}}
    fixed, notes = draft_structure.repair_structure(snapshot)
    assert notes == ["검수 시나리오의 모의 표 연결"]
    fixed_case = fixed["planning"]["scenarios"][0]
    assert fixed_case["tables"][0]["table_id"] == "sim-plan-list-table"
    assert [t["table_id"] for t in fixed_case["expected_tables"]] == ["sim-plan-list-table"] * 2
    assert case["tables"][0]["table_id"] == "table-plan-list-fixture"
    assert draft_structure.repair_structure(fixed) == (fixed, [])
    sim["tables"].append(dict(id="other", block_id="table-plan-list-fixture", field_ids=[], rows=[], select_when={"mode": "all", "conditions": []}))
    assert draft_structure.repair_structure(snapshot) == (snapshot, [])
