"""Screen checks are tied to a confirmed policy, screen and immutable proposal."""
import re
from .planning import digest


def candidates(snapshot):
    planning = snapshot.get("planning") or {}
    policies = {p["id"]: p for p in planning.get("policies", [])
                if p["status"] == "confirmed" and p["origin"] in {"user", "user_document"}}
    screens = {s["id"]: s for s in snapshot["screens"]}
    pairs = {}
    for trace in planning.get("traces", []):
        policy = policies.get(trace["policy_id"])
        if not policy:
            continue
        for sid in trace["screen_ids"]:
            if sid in screens:
                key = digest([policy["id"], sid])
                pairs[key] = {"id": key, "screen_id": sid, "screen": screens[sid]["title"],
                              "policy_id": policy["id"], "rule": policy["statement"]}
    return pairs


def checks(proposal):
    from .business_review import PLAN_KEY
    answers = proposal["review_answers"]
    plan = answers.get(PLAN_KEY, {})
    observed = answers.get("_screen_results", {})
    return [{**check, "outcome": observed.get(check["id"], "unverified")}
            for check in plan.get("screen_checks", [])]


def actions(proposal):
    result = []
    for check in checks(proposal):
        if check["outcome"] == "passed":
            continue
        failed = check["outcome"] == "failed"
        result.append({key: check[key] for key in ("id", "screen", "screen_id", "rule", "procedure")} |
                      {"kind": "fix" if failed else "check",
                       "summary": check["failed_summary"] if failed else check["unverified_summary"],
                       "action": check["fix_action"] if failed else check["check_action"]})
    return result


def has_blocking_edits(proposal):
    from .business_review import PLAN_KEY
    plan = proposal["review_answers"].get(PLAN_KEY, {})
    covered = {check["screen_id"] for check in plan.get("screen_checks", [])}
    for edit in plan.get("text_edits", []):
        path = edit["path"]
        if (len(path) != 3 or path[0] != "screens" or path[2] != "native_changes"
                or proposal["candidate"]["screens"][path[1]]["id"] not in covered):
            return True
    return False


def remaining(proposal, issues):
    covered = {key for check in checks(proposal) for key in check["findings"]}
    return [issue for issue in issues if digest([issue["target"], issue["message"], issue["severity"]]) not in covered]


def materialize(proposal, rows, decisions, specs):
    """Only findings about preview behavior may be deferred. Keep schema and consent checks intact."""
    from .generation import ModelError
    pairs = candidates(proposal["candidate"])
    planning = proposal["candidate"].get("planning") or {}
    scenarios = {s["id"]: s for s in planning.get("scenarios", [])}
    questions = {rid for group in decisions for rid in group["members"]}
    semantic = {(r["target"], r["message"]) for r in proposal.get("semantic_findings", [])}
    found = {}
    for spec in specs:
        check = pairs.get(spec["id"])
        if not check or spec["id"] in found:
            raise ModelError("화면과 업무 기준의 연결을 확인하지 못했습니다.")
        findings = []
        for idx in spec["findings"]:
            if not 0 <= idx < len(rows):
                raise ModelError("화면 확인 항목의 근거가 변경되었습니다.")
            row = rows[idx]
            scenario = scenarios.get(row["target"], {})
            scenario_gap = (row["question"] == "검수 시나리오에 관찰 가능한 기대 결과가 필요합니다."
                            and scenario.get("start_screen_id") == check["screen_id"]
                            and check["policy_id"] in scenario.get("policy_ids", []))
            screen_finding = (row["target"], row["question"]) in semantic and (
                row["target"] in {check["screen_id"], check["policy_id"]} or scenario.get("start_screen_id") == check["screen_id"])
            # Older manual drafts collapsed semantic findings to a single target.
            # Only recover an explicitly screen-related finding tied to a named policy or screen.
            if row["target"] in {"planning", "planning-semantic"}:
                message = row["question"]
                screen_finding = (check["policy_id"] in message or check["screen"] in message) and bool(
                    re.search(r"시안|화면 동작|native_changes|UI 변경", message))
            if row["id"] not in questions and (scenario_gap or screen_finding):
                findings.append(digest([row["target"], row["question"], "blocking" if row["blocking"] else "warning"]))
        found[spec["id"]] = {**check, **spec, "findings": findings}
    from .handoff import redact_code
    for check in found.values():
        for key in ("screen", "rule", "procedure", "check_action", "fix_action", "failed_summary", "unverified_summary"):
            check[key] = redact_code(check[key], proposal["candidate"])
    return list(found.values())


def optional_field_edits(snapshot, catalog):
    """Apply an explicit optional-input rule only to a named field in the pinned catalog."""
    sources = {s["id"]: s for s in catalog["screens"]}
    by_screen = {}
    for check in candidates(snapshot).values():
        by_screen.setdefault(check["screen_id"], []).append(check["rule"])
    edits = []
    for index, screen in enumerate(snapshot["screens"]):
        source = sources.get(screen.get("source_screen_id"))
        if not source:
            continue
        changes = list(screen.get("native_changes", []))
        for field in source["elements"]:
            label = field.get("label", "").strip()
            if not label or "required" not in field["operations"]:
                continue
            optional = re.compile(re.escape(label) + r"(?:란)?(?:을|를|는|은|가|이)?\s*(?:선택\s*입력|(?:선택|입력)하지\s*않아도|비워(?:\s*두어)?도|없이\s*저장|공란(?:으로)?\s*저장)")
            rules = [rule for rule in by_screen.get(screen["id"], []) if label in rule]
            if (not any(optional.search(rule) for rule in rules)
                    or any(re.search(r"불가|금지|저장할 수 없|저장할 수가 없|저장되지 않|저장하지 못|경우에만", rule)
                           or ("필수" in rule and not optional.search(rule)) for rule in rules)):
                continue
            change = next((c for c in changes if c["element_id"] == field["id"] and c["operation"] == "required"), None)
            if change is None:
                changes.append({"element_id": field["id"], "operation": "required", "required": False})
            elif change["required"] is not False:
                changes[changes.index(change)] = {**change, "required": False}
        if changes != screen.get("native_changes", []):
            edits.append({"path": ["screens", index, "native_changes"], "text": changes})
    return edits
