"""Complete the bounded edit simulation using the draft's confirmed select controls."""
from copy import deepcopy
import re

from .planning import digest


DATE_CHECKS = {
    "필수": ("생산완료예정일을 비워 두고 저장을 누릅니다.", "필수 입력 안내가 표시되고 계획은 저장되지 않습니다."),
    "같은": ("생산계획일과 같은 생산완료예정일을 입력하고 저장을 누릅니다.", "날짜 범위 오류 없이 계획이 저장됩니다."),
    "이른": ("생산계획일보다 하루 이른 생산완료예정일을 입력하고 저장을 누릅니다.", "입력 오류가 표시되고 계획은 저장되지 않습니다."),
    "늦은": ("생산계획일보다 하루 늦은 생산완료예정일을 입력하고 저장을 누릅니다.", "날짜 범위 오류 없이 계획이 저장됩니다."),
}


def manual_date_cases(snapshot):
    planning = snapshot.get("planning") or {}
    policies = {p["id"] for p in planning.get("policies", []) if p["status"] == "confirmed"
                and p["origin"] in {"user", "user_document"} and p["evidence"]
                and re.fullmatch(r"생산완료예정일은 필수 입력이며,?\s*생산계획일과 같거나 이후인 날짜만 허용한다\.\s*"
                                 r"더 이른 날짜는 입력 오류로 안내한다\.?", p["statement"].strip())}
    screens = {s["id"] for s in snapshot["screens"] if "생산계획 등록" in s["title"]}
    if not policies or not screens:
        return
    for case in planning.get("scenarios", []):
        if (case.get("status", "ready") not in {"needs_confirmation", "unsupported"} or case["start_screen_id"] not in screens
                or not case["policy_ids"] or not set(case["policy_ids"]) <= policies
                or "생산완료예정일" not in case["title"]):
            continue
        checks = [check for word, check in DATE_CHECKS.items() if word in case["title"]]
        if len(checks) != 1:
            continue
        when, then = checks[0]
        yield case, {**case, "status": "unsupported", "reason": "저장 동작은 실제 업무 화면에서 확인해 주세요.",
                     "given": ["생산계획 등록 화면에서 다른 필수 입력을 모두 마쳤습니다."],
                     "when": [when], "then": [then], "initial": [], "tables": [], "steps": [], "expected_tables": [],
                     "expected": {"mode": "all", "conditions": []}, "expected_screen_id": None, "expected_message": None}


def repair_date_cases(snapshot):
    replacements = {case["id"]: repaired for case, repaired in manual_date_cases(snapshot) if case != repaired}
    if not replacements:
        return snapshot, []
    result = deepcopy(snapshot)
    result["planning"]["scenarios"] = [replacements.get(case["id"], case) for case in result["planning"]["scenarios"]]
    return result, ["생산완료예정일의 저장·오류 안내를 실제 화면에서 확인할 절차를 보완했어요."]


def edit_fields(snapshot):
    planning = snapshot.get("planning") or {}
    policies = {p["id"]: p for p in planning.get("policies", [])
                if p["status"] == "confirmed" and p["origin"] in {"user", "user_document"}}
    if not policies or not planning.get("simulation"):
        return
    sim = planning["simulation"]
    bindings = {b["block_id"]: b["field_id"] for b in sim.get("inputs", [])}
    for screen in snapshot.get("screens", []):
        if not re.search(r"수정|편집|(?:^|[-_ ])(?:edit|update)(?:$|[-_ ])", screen["title"] + " " + screen["id"], re.I):
            continue
        for block in screen["blocks"]:
            if block["type"] != "input":
                continue
            fields = [f for f in sim["fields"] if f["type"] == "select" and len(set(f["options"])) >= 2
                      and (f["id"] == bindings[block["id"]] if block["id"] in bindings else f["label"] == block["label"])]
            if len(fields) != 1:
                continue
            field = fields[0]
            traces = [t for t in planning["traces"] if t["policy_id"] in policies and t["feature_ids"]
                      and field["label"] in policies[t["policy_id"]]["statement"] and
                      (screen["id"] in t["screen_ids"] or screen["title"] in policies[t["policy_id"]]["statement"])]
            if traces:
                yield screen, block, field, traces


def repair(snapshot):
    """Return an independent draft and the edits made. Never change a confirmed revision."""
    if next(edit_fields(snapshot), None) is None:
        return snapshot, []
    result = deepcopy(snapshot)
    changes = []
    for screen, block, field, traces in edit_fields(result):
        p = result["planning"]
        sim = p["simulation"]
        sid, fid = screen["id"], field["id"]
        summary = []
        for trace in traces:
            if sid not in trace["screen_ids"] and len(trace["screen_ids"]) < 16:
                trace["screen_ids"].append(sid)
                summary.append("업무 기준 연결")
        if len(sim["inputs"]) < 80 and not any(b["block_id"] == block["id"] for b in sim["inputs"]):
            sim["inputs"].append({"block_id": block["id"], "field_id": fid})
            summary.append("입력 연결")
        if not any(b["block_id"] == block["id"] for b in sim["inputs"]):
            continue
        prefix = "sim-edit-" + digest([sid, fid])[:16]
        screen_blocks = {b["id"] for b in screen["blocks"]}
        screen_blocks.update(c["id"] for c in sim.get("fixture_controls", []) if c["screen_id"] == sid and c["id"].startswith(prefix + "-"))
        actions = [a for a in sim["actions"] if a["block_id"] in screen_blocks and a["kind"] == "update"]
        tables = {t["id"]: t for t in sim["tables"] if t["block_id"] in screen_blocks}
        writable = [(a, tables[a["table_id"]]) for a in actions if a["status"] == "ready"
                    and a["table_id"] in tables and fid in tables[a["table_id"]]["field_ids"]
                    and a["key_field_id"] != fid and a["key_field_id"] in tables[a["table_id"]]["field_ids"]]
        policies = list(dict.fromkeys(t["policy_id"] for t in traces))[:20]
        features = list(dict.fromkeys(f for t in traces for f in t["feature_ids"]))[:40]
        case_id = prefix + "-case"
        def covered(case):
            for action, table in writable:
                sequence = [(s["kind"], s["target_id"]) for s in case["steps"]]
                required = [("select", table["id"]), ("set", fid), ("click", action["id"]), ("select", table["id"])]
                it = iter(sequence)
                if (case.get("status", "ready") == "ready" and case["start_screen_id"] == sid
                        and any(x["table_id"] == table["id"] for x in case.get("expected_tables", []))
                        and all(step in it for step in required)):
                    return True
            return False
        if (len(p["scenarios"]) < 100 and not any(covered(c) for c in p["scenarios"])
                and not any(c["id"] == case_id for c in p["scenarios"])):
            # A separate fixture can exercise a write without claiming the real MES saved anything.
            # Never substitute a fake success for an existing guarded or unsupported update.
            if (not actions and len(sim["fields"]) < 80 and len(sim["tables"]) < 20
                    and len(sim["actions"]) < 80 and len(sim.get("fixture_controls", [])) <= 78):
                empty = {"mode":"all", "conditions":[]}
                key = prefix + "-key"
                table_id, action_id = prefix + "-table", prefix + "-save"
                sim["fields"].append({"id":key,"label":"모의 기록 번호","type":"text","initial":None,
                                      "options":[],"required":False,"minimum":None,"maximum":None})
                for suffix, kind, label, columns in [("-rows","table","모의 검수 기록",["기록 번호",field["label"]]),
                                                    ("-button","button","모의 저장",[])]:
                    sim.setdefault("fixture_controls", []).append({"id":prefix+suffix,"type":kind,"label":label,
                                                                  "screen_id":sid,"columns":columns})
                table = {"id":table_id,"block_id":prefix+"-rows","field_ids":[key,fid],"rows":[],
                         "select_when":empty,"selection_message":"","policy_ids":policies}
                action = {"id":action_id,"block_id":prefix+"-button","kind":"update","policy_ids":policies,
                          "status":"ready","reason":"","guards":[],"enabled_when":empty,"table_id":table_id,
                          "key_field_id":key,"assignments":[],"target_screen_id":None,"message":"모의 저장 완료"}
                sim["tables"].append(table)
                sim["actions"].append(action)
                writable = [(action, table)]
            if len(writable) == 1:
                action, table = writable[0]
                initial = {f["id"]: f["initial"] for f in sim["fields"]}
                seed = list(table["rows"][0]) if table["rows"] else [initial[k] for k in table["field_ids"]]
                key_col = table["field_ids"].index(action["key_field_id"])
                if not seed[key_col] and action["key_field_id"] == prefix + "-key":
                    seed[key_col] = "검수-1"
                old, new = field["options"][:2]
                col = table["field_ids"].index(fid)
                seed[col] = old
                expected = seed.copy()
                for assignment in action["assignments"]:
                    if assignment["field_id"] in table["field_ids"]:
                        expected[table["field_ids"].index(assignment["field_id"])] = assignment["value"]
                expected[col] = new
                label = field["label"]
                if seed[key_col] is not None and seed[key_col] != "":
                    p["scenarios"].append({"id":case_id,"title":screen["title"]+" · "+label+" 변경 후 재조회",
                        "status":"ready","reason":"","policy_ids":policies,"feature_ids":features,
                        "given":["기존 기록을 선택합니다."],"when":[label+" 값을 바꾸고 저장한 뒤 같은 기록을 다시 엽니다."],
                        "then":["다시 연 기록에 변경한 값이 표시됩니다."],"start_screen_id":sid,"initial":[],
                        "tables":[{"table_id":table["id"],"rows":[seed]}],
                        "steps":[{"kind":k,"target_id":t,"value":v,"row_index":0} for k,t,v in [
                            ("select",table["id"],None),("set",fid,new),("click",action["id"],None),("select",table["id"],None)]],
                        "expected_tables":[{"table_id":table["id"],"rows":[expected]}],
                        "expected":{"mode":"all","conditions":[{"field_id":fid,"op":"eq","value":new,
                                   "other_field_id":None,"choices":[]}]},"expected_screen_id":sid,
                        "expected_message":"행을 선택했습니다."})
                    summary.append("저장 후 다시 열어 보는 모의 검수")
        if summary:
            changes.append(screen["title"]+" · "+field["label"]+" — "+", ".join(dict.fromkeys(summary)))
    return result, changes


MANUAL_REASON = "실제 업무 화면에서 이 절차를 확인해 주세요."
DOWNGRADE_NOTE = "모의 검수에서 실행할 수 없는 절차를 실제 화면 확인으로 바꿨어요."


def _manual(case):
    return {**case, "status": "unsupported", "reason": MANUAL_REASON, "initial": [], "tables": [], "steps": [],
            "expected_tables": [], "expected": {"mode": "all", "conditions": []}, "expected_screen_id": None,
            "expected_message": None}


def _case_refs(case):
    refs = {seed["table_id"] for seed in case.get("tables", []) + case.get("expected_tables", [])}
    refs |= {step["target_id"] for step in case.get("steps", [])}
    refs |= {a["field_id"] for a in case.get("initial", [])}
    refs |= {c["field_id"] for c in (case.get("expected") or {}).get("conditions", [])}
    return refs


def downgrade_broken_simulation(snapshot, issues, check=None):
    """When every blocking issue of a draft is in its mock QA simulation (simulation items, input bindings, scenarios),
    turn the affected scenarios into real-screen checks and drop the broken simulation items nothing else uses; if that
    is not enough, empty the simulation and turn every scenario into a real-screen check. Returns (snapshot, notes):
    the original and [] unless a result has no blocking issue and no issue the original lacked (check: the issue list
    of a snapshot, schema.validate_snapshot by default)."""
    if check is None:
        from .schema import validate_snapshot as check
    planning = snapshot.get("planning") or {}
    sim = planning.get("simulation")
    blocking = {i["target"] for i in issues if i["severity"] == "blocking"}
    if not sim or not blocking:
        return snapshot, []
    scenario_ids = {c["id"] for c in planning.get("scenarios", [])}
    sim_ids = {x["id"] for key in ("fields", "tables", "actions", "fixture_controls") for x in sim.get(key, [])}
    bound = {b["block_id"] for b in sim.get("inputs", [])}
    if not blocking <= sim_ids | bound | scenario_ids | {"simulation"}:
        return snapshot, []
    known = {(i["severity"], i["target"], i["message"]) for i in issues}

    def accepted(value):
        found = check(value)
        return not any(i["severity"] == "blocking" for i in found) and all(
            (i["severity"], i["target"], i["message"]) in known for i in found)

    broken = blocking & sim_ids
    partial = deepcopy(snapshot)
    p = partial["planning"]
    p["scenarios"] = [_manual(c) if c["id"] in blocking or _case_refs(c) & broken else c for c in p["scenarios"]]
    pruned = deepcopy(partial)
    s = pruned["planning"]["simulation"]
    used = set().union(*(_case_refs(c) for c in pruned["planning"]["scenarios"]))
    s["actions"] = [a for a in s["actions"] if a["id"] not in broken or a["id"] in used]
    used |= {a["table_id"] for a in s["actions"] if a.get("table_id")}
    s["tables"] = [t for t in s["tables"] if t["id"] not in broken or t["id"] in used]
    used |= {x["block_id"] for x in s["tables"] + s["actions"]}
    s["fixture_controls"] = [c for c in s.get("fixture_controls", []) if c["id"] not in broken or c["id"] in used]
    controls = {c["id"] for c in s["fixture_controls"]}
    removed = {c["id"] for c in sim.get("fixture_controls", [])} - controls
    s["inputs"] = [b for b in s["inputs"] if b["block_id"] not in removed and b["block_id"] not in blocking]
    full = deepcopy(snapshot)
    full["planning"]["scenarios"] = [_manual(c) for c in full["planning"]["scenarios"]]
    full["planning"]["simulation"] = {"fixture_controls": [], "fields": [], "inputs": [], "tables": [], "actions": []}
    for result in (pruned, partial, full):
        if result != snapshot and accepted(result):
            return result, [DOWNGRADE_NOTE]
    return snapshot, []
