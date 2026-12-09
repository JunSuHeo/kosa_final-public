"""Restore deterministic draft links and executable mock checks, without changing business policy."""
from copy import deepcopy
import re

from .planning import digest


def endpoints(flow):
    nodes, edges = flow["nodes"], flow["edges"]
    if not nodes:
        return []
    notes = []
    ids = {item["id"] for item in nodes + edges}
    for kind, endpoint, label in (("start","target","시작"), ("end","source","종료")):
        if any(n["type"] == kind for n in nodes):
            continue
        occupied = {e[endpoint] for e in edges}
        boundary = [n for n in nodes if n["id"] not in occupied]
        if not boundary or any(n["type"] == "decision" for n in boundary) or len(nodes) >= 100 or len(edges)+len(boundary)>160:
            continue
        key = "flow-" + kind + "-" + digest([n["id"] for n in boundary])[:12]
        links = [key + "-" + str(i) for i in range(len(boundary))]
        if ids.intersection([key, *links]):
            continue
        point = boundary[0]
        nodes.append(dict(id=key,type=kind,title="업무 "+label,section=point.get("section",""),
                          feature_ids=[],x=max(-10000,min(10000,point["x"] + (180 if kind=="end" else -180))),y=point["y"]))
        for edge, n in zip(links,boundary):
            source,target=(n["id"],key) if kind=="end" else (key,n["id"])
            edges.append(dict(id=edge,source=source,target=target,label=""))
        notes.append("업무 흐름 "+label+" 연결")
    return notes


def connect_screens(screens, catalog):
    notes = []
    for screen in screens:
        if screen.get("source_screen_id") or screen.get("reference_screen_ids"):
            continue
        title = screen["title"].strip()
        choices = [entry for entry in catalog.get("screens",[]) if entry["title"].strip()==title]
        if len(choices)!=1:
            continue
        elements = {e["id"]:e for e in choices[0]["elements"]}
        if any(c["operation"] not in elements.get(c["element_id"],{}).get("operations",[])
               for c in screen.get("native_changes") or []):
            continue
        if any(b.get("source_element_id") and b["source_element_id"] not in elements for b in screen["blocks"]):
            continue
        screen["source_screen_id"] = choices[0]["id"]
        notes.append(title+" 원본 화면 연결")
    return notes


def complete_case(case, screen, sim, rules):
    if not screen or not sim or not rules or case["steps"] or case["initial"] or case["tables"]:
        return False
    if case.get("expected_message") or case.get("expected_tables") or (case.get("expected") or {}).get("conditions"):
        return False
    if case.get("expected_screen_id") not in (None,screen["id"]):
        return False
    controls = {b["id"] for b in screen["blocks"]}
    controls.update(b["id"] for b in sim.get("fixture_controls",[]) if b["screen_id"]==screen["id"])
    bound = {b["field_id"] for b in sim["inputs"] if b["block_id"] in controls}
    fields = [f for f in sim["fields"] if f["id"] in bound and f["type"]=="select" and f["label"] in rules]
    if len(fields)!=1:
        return False
    field = fields[0]
    fid = field["id"]
    scenario = " ".join([case["title"],*case["given"],*case["when"],*case["then"]])
    tables = [t for t in sim["tables"] if t["block_id"] in controls and fid in t["field_ids"]]
    empty = {"mode":"all","conditions":[]}
    if ("기존" in scenario and "유지" in scenario and "기존" in rules and "유지" in rules and not re.search(r"유지하지|유지할 수 없|유지 금지",rules) and len(tables)==1):
        table = tables[0]
        if table["select_when"]["conditions"]:
            return False
        initial = {f["id"]:f["initial"] for f in sim["fields"]}
        row = [initial[k] for k in table["field_ids"]]
        value = "기존 저장값"
        if value in field["options"]:
            return False
        row[table["field_ids"].index(fid)] = value
        case.update(tables=[{"table_id":table["id"],"rows":[row]}],
                    steps=[{"kind":"select","target_id":table["id"],"row_index":0,"value":None}],
                    expected={"mode":"all","conditions":[dict(field_id=fid,op="eq",value=value,other_field_id=None,choices=[])]})
        return True
    optional = r"미선택|선택하지 않|선택하지 않아|선택하지 않더라도|비워"
    permits_empty = re.search(re.escape(field["label"]) + r"(?:란)?[을를은는이가]?\s*(?:선택하지\s*않아도|비워(?:\s*두어)?도|미선택\s*시에도|없이)[^.]{0,45}저장", rules)
    if (field["required"] or not permits_empty or re.search(r"저장[^.]{0,12}(?:불가|금지|수 없|못|않)", rules) or "저장" not in scenario
            or not re.search(optional,scenario) or not re.search("등록|생성",screen["title"])):
        return False
    if any(a["block_id"] in controls for a in sim["actions"]) or any(b["type"] == "button" for b in screen["blocks"]):
        return False
    if any(f["id"] in bound and f["required"] and f["initial"] in (None,"") for f in sim["fields"]):
        return False
    key = "sim-empty-"+digest([case["id"],fid])[:16]
    fixture = sim.setdefault("fixture_controls",[])
    if len(fixture)>78 or len(sim["tables"])>=20 or len(sim["actions"])>=80:
        return False
    ids={x["id"] for x in [*sim["fields"],*sim["tables"],*sim["actions"],*fixture,*screen["blocks"]]}
    if any(key+s in ids for s in ("-rows","-button","-table","-create")):
        return False
    for suffix,kind,label,cols in [("-rows","table","모의 저장 결과",[field["label"]]),("-button","button","모의 저장",[])]:
        fixture.append(dict(id=key+suffix,type=kind,label=label,screen_id=screen["id"],columns=cols))
    table_id=key+"-table"
    sim["tables"].append(dict(id=table_id,block_id=key+"-rows",field_ids=[fid],rows=[],
                            select_when=empty,selection_message="",policy_ids=case["policy_ids"]))
    sim["actions"].append(dict(id=key+"-create",block_id=key+"-button",kind="create",policy_ids=case["policy_ids"],
                              status="ready",reason="",guards=[],enabled_when=empty,table_id=table_id,
                              key_field_id=None,assignments=[],target_screen_id=None,message="모의 저장 완료"))
    case.update(initial=[{"field_id":fid,"value":None}],steps=[{"kind":"click","target_id":key+"-create","value":None,"row_index":0}],
                expected_message="모의 저장 완료",expected_tables=[{"table_id":table_id,"rows":[[None]]}])
    return True


def repair_display_tables(plan, screens):
    """Rebuild missing display-only bindings from the linked grid and its example rows."""
    sim = plan.get("simulation") or {}
    tables = sim.get("tables", [])
    if not tables or sim.get("fields") or sim.get("inputs") or sim.get("actions"):
        return []
    examples = {t["id"]: list(t["rows"]) for t in tables}
    for case in plan.get("scenarios", []):
        if case.get("steps") or case.get("initial") or (case.get("expected") or {}).get("conditions"):
            return []
        for seed in case.get("tables", []) + case.get("expected_tables", []):
            if seed["table_id"] not in examples:
                return []
            examples[seed["table_id"]].extend(seed["rows"])
    grids = {b["id"]: b["columns"] for s in screens for b in s["blocks"]
             if b["type"] == "table" and b["id"] == s.get("grid_preview_block_id")}
    labels = {}
    for table in tables:
        columns = grids.get(table["block_id"], [])
        ids = table["field_ids"]
        rows = examples[table["id"]]
        if (table["select_when"]["conditions"] or not rows or len(ids) != len(columns)
                or any(len(row) != len(ids) or not all(isinstance(v, str) for v in row) for row in rows)):
            return []
        for key, label in zip(ids, columns):
            if labels.setdefault(key, label) != label:
                return []
    if len(labels) > 80:
        return []
    from .planning_schema import SimField
    sim["fields"] = [SimField(id=key, label=label, type="text", initial=None, options=[],
                              required=False, minimum=None, maximum=None).model_dump() for key, label in labels.items()]
    for table in tables:
        ids = []
        for key in table["policy_ids"]:
            if any(p["id"] == key and p["status"] == "superseded" for p in plan["policies"]):
                successors = [p["id"] for p in plan["policies"] if p["status"] == "confirmed"
                              and p["origin"] != "inference" and key in p["replaces"]]
                if len(successors) == 1:
                    key = successors[0]
            if key not in ids:
                ids.append(key)
        table["policy_ids"] = ids
    return ["조회용 모의 표의 열과 업무 기준 연결을 복구했어요."]


def repair_structure(snapshot, catalog=None):
    result = deepcopy(snapshot)
    notes = endpoints(result["flow"]) + connect_screens(result["screens"], catalog or {})
    plan = result.get("planning") or {}
    notes += repair_display_tables(plan, result["screens"])
    sim = plan.get("simulation") or {}
    confirmed = {p["id"]:p["statement"] for p in plan.get("policies",[]) if p["status"]=="confirmed"}
    screens = {s["id"]:s for s in result["screens"]}
    blocks = {b["id"] for s in screens.values() for b in s["blocks"]}
    bound = {item["block_id"] for group in ("tables", "inputs", "actions") for item in sim.get(group, [])}
    controls = {b["id"] for b in sim.get("fixture_controls", [])}
    labels = {f["id"]: f["label"] for f in sim.get("fields", [])}
    for table in sim.get("tables", []):
        if table["block_id"] in blocks | controls:
            continue
        matches = [
            b for s in screens.values() if s.get("source_screen_id") == table["block_id"]
            for b in s["blocks"]
            if b["id"] == s.get("grid_preview_block_id") and b["type"] == "table"
            and b["columns"] == [labels.get(field_id) for field_id in table["field_ids"]]
        ]
        if len(matches) == 1 and matches[0]["id"] not in bound:
            table["block_id"] = matches[0]["id"]
            bound.add(table["block_id"])
            notes.append("그리드 변경 시안과 모의 표 연결")
    table_ids = {t["id"] for t in sim.get("tables", [])}
    by_block = {}
    for t in sim.get("tables", []):
        by_block.setdefault(t["block_id"], []).append(t["id"])
    relinked = False
    for case in plan.get("scenarios", []):
        for ref in [*case.get("tables", []), *case.get("expected_tables", [])]:
            if ref.get("table_id") not in table_ids and len(by_block.get(ref.get("table_id"), [])) == 1:
                ref["table_id"] = by_block[ref["table_id"]][0]
                relinked = True
    if relinked:
        notes.append("검수 시나리오의 모의 표 연결")
    for case in plan.get("scenarios",[]):
        if case.get("status","ready") != "ready":
            if case.get("reason","").strip() and any(case.get(k) for k in ("initial","tables","steps","expected_tables")):
                case.update(initial=[],tables=[],steps=[],expected_tables=[],expected={"mode":"all","conditions":[]},
                            expected_screen_id=None,expected_message=None)
                notes.append("미지원 검수의 가상 조작 제거")
            continue
        rules = " ".join(confirmed.get(pid,"") for pid in case["policy_ids"])
        if complete_case(case,screens.get(case["start_screen_id"]),plan.get("simulation"),rules):
            notes.append(case["title"]+" 모의 검수 연결")
    return (result if notes else snapshot), notes
