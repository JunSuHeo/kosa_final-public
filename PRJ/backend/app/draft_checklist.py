"""Planner-facing checklist derived from the current proposal's validated issues."""
import copy
import re

from .business_review import CARD_VERSION, LATE_FINDING, PLAN_KEY, VALIDATE_RULE, late_group, screen_spec
from .decision_cards import existing_date_gap
from .planning import digest, MISSING_SCENARIO
from .schema import review_screen


PREVIOUS_REVIEW_ANSWERS = "_previous_review_answers"
APPLY_ROUNDS = "_apply_rounds"  # {"count": review/apply jobs in this draft line}, written by worker
PREVIEW_SCOPE_NOTE = re.compile(
    r"(?:(?:신규|새|추가)\s*입력란(?:은|을)\s+시안에\s+반영하되,?\s*)?"
    r"실제\s+저장(?:이나|과|·|/|\s+및)\s*연동(?:이|은)\s+이미\s+"
    r"구현(?:됐|되었)다고\s+(?:단정하지 않는다|쓰지 않는다|표시하지 않는다)"
)


def missing_scenario_targets(proposal):
    return {issue["target"] for issue in proposal["issues"] if issue["message"] == MISSING_SCENARIO}


def scenario_repair_issue(target, message, targets):
    return target in targets and (message == MISSING_SCENARIO or "연결된 검수 시나리오가 없" in message)


def preview_scope_note(question):
    text = question.removeprefix("초안 가정:").strip().removesuffix(" (확인 필요)").rstrip(".").strip()
    return bool(PREVIEW_SCOPE_NOTE.fullmatch(text))


def source_items(proposal):
    snapshot = proposal["candidate"]
    planning = snapshot.get("planning") or {}
    groups = [snapshot["prd"]["sections"], snapshot["requirements"], snapshot["features"],
              snapshot["screens"], snapshot["flow"]["nodes"], snapshot["flow"]["edges"],
              planning.get("policies", []), planning.get("scenarios", [])]
    objects = {item["id"]: item for group in groups for item in group}
    objects.update({b["id"]: b for screen in snapshot["screens"] for b in screen["blocks"]})
    result = {}
    missing_scenarios = missing_scenario_targets(proposal)
    canonical = {}
    for screen in snapshot["screens"]:
        normalized = review_screen(screen)
        canonical[screen["id"]] = normalized
        canonical.update({block["id"]: block for block in normalized["blocks"]})
    for issue in proposal["issues"]:
        target, message = issue["target"], issue["message"]
        if scenario_repair_issue(target, message, missing_scenarios):
            continue
        subject = objects.get(target)
        texts = [message]
        if target == "prd" and message == "확인이 필요한 가정이 포함되어 있습니다.":
            texts = snapshot["prd"]["assumptions"]
        elif target == "planning" and message.startswith("확인 필요: "):
            texts = planning.get("gaps") or texts
        elif target == "snapshot":
            subject = [d for d in proposal["diff"] if d["kind"] == "removed"] or proposal["diff"]
        elif target == "implementation":
            subject = snapshot.get("implementation")
        elif target == "planning":
            subject = planning
        elif target == "flow":
            subject = snapshot["flow"]
        choices = []
        if message == "이동 대상 와이어프레임이 없습니다.":
            choices = ["이동 연결 해제"] + [s["title"] + " (" + s["id"] + ")" for s in snapshot["screens"]]
        for question in texts:
            blocking = issue["severity"] == "blocking"
            if not blocking and preview_scope_note(question):
                continue
            key = digest([target, question, blocking])
            date_gap = existing_date_gap(target, question)
            basis = question if date_gap else subject
            if isinstance(subject, dict) and message in {"예외 동작을 보강해 주세요.", "검수 조건이 비어 있습니다."}:
                field = "exceptions" if message.startswith("예외") else "acceptance"
                basis = [subject.get("title"), subject.get(field)]
            fingerprint = digest([key, canonical.get(target, basis)])
            answer = proposal.get("review_answers", {}).get(key, {})
            matches = (answer.get("fingerprint") in (fingerprint, digest([key, basis]))
                       or date_gap and answer.get("fingerprint") == digest([key, subject]))
            prompt = {
                "이동 대상 와이어프레임이 없습니다.": "이 버튼을 누르면 어느 화면으로 이동해야 하나요?",
                "예외 동작을 보강해 주세요.": "이 업무에서 예외가 생기면 어떻게 처리하나요?",
                "검수 조건이 비어 있습니다.": "이 업무가 끝났다고 판단할 기준이 있나요?",
            }.get(message)
            if not prompt:
                prompt = ("어떻게 수정할까요?" if blocking else "이 내용이 실제 업무와 맞나요?")
            result[key] = {"prompt": prompt, "choices": choices, "id": key, "fingerprint": fingerprint, "question": question,
                           "title": (subject.get("title") or subject.get("label") or "") if isinstance(subject, dict) else "",
                           "target": target, "blocking": blocking,
                           "status": answer["status"] if matches else "recheck" if answer else "open",
                           "answer": answer.get("answer", "") if matches else ""}
    return list(result.values())


def items(proposal):
    raw = source_items(proposal)
    plan = proposal.get("review_answers", {}).get(PLAN_KEY)
    if plan is None:
        from .business_review import build
        plan = build(proposal, raw, {"ai_mode": "mock"}, [])
    indexed = {row["id"]: row for row in raw}
    result = []
    for group in plan["groups"]:
        members = [indexed[k] for k in group["members"] if k in indexed]
        if not members:
            continue
        # Old conflicting answers have no timestamp. Pin the same choice on every read.
        chosen = next((r for r in members if r["status"] == "queued"), None)
        chosen = chosen or next((r for r in members if r["status"] in {"deferred", "confirmed"}), members[0])
        blocking = any(r["blocking"] for r in members) or bool(group["options"]) or bool(group.get("requires_answer"))
        status = "recheck" if blocking and chosen["status"] == "confirmed" and not chosen["answer"] else chosen["status"]
        result.append({**members[0], "question": group["question"], "prompt": group["question"] if group["question"] != members[0]["question"] else members[0]["prompt"],
                       "choices": members[0]["choices"] or group["options"], "title": "", "status": status,
                       "validation_question": any(r["blocking"] and r["target"] == "planning-semantic" for r in members),
                       "blocking": blocking, "answer": chosen["answer"],
                       "assumption": group.get("assumption", ""), "parts": group.get("parts", []),
                       "members": members})
    return result


def batch(rows):
    return [{"target": member["target"], "question": member["question"], "answer": row["answer"]}
            for row in rows if row["status"] == "queued" for member in row.get("members", [row])]


def current_fixes(proposal):
    plan = proposal.get("review_answers", {}).get(PLAN_KEY, {})
    current = {(issue["target"], issue["message"]) for issue in proposal["issues"]}
    return [fix for fix in plan.get("fixes", []) if fix["answer"] != VALIDATE_RULE
            or (fix["target"], fix["question"]) in current]


def revision_answers(proposal):
    return current_fixes(proposal) + batch(items(proposal))


def _writable(row, candidate):
    """Whether a queued answer can be written in place: only its card's own option sentences (no detail, no free text),
    each of its questions an unresolved policy or a PRD assumption still in the draft, or a planning gap still in the
    draft when the row also has one of those (which carries the answer). Other members of such a row (a semantic
    finding asking the same thing) are settled by the same answer and need no write."""
    options = {option["answer"] for part in row["parts"] for option in part["options"]
               if not option.get("requires_detail")}
    planning = candidate.get("planning") or {}
    policies = {p["id"]: p for p in planning.get("policies", [])}
    assumptions = candidate["prd"]["assumptions"]

    def carries(member):
        return (policies.get(member["target"], {}).get("status") == "unresolved"
                or member["target"] == "prd" and member["question"] in assumptions)

    def gap(member):
        return member["target"] == "planning" and member["question"] in planning.get("gaps", [])

    return (set(row["answer"].split("\n")) <= options and any(carries(member) for member in row["members"])
            and all(carries(member) or gap(member) or member["target"] not in policies.keys() | {"prd", "planning"}
                    for member in row["members"]))


def _write(candidate, row, message_id):
    """Writes a _writable row in place: a policy is confirmed with the answer as statement and the message as evidence
    (as the revision path records it), an assumption replaced, a gap removed. Returns the sentences it replaced."""
    policies = {p["id"]: p for p in (candidate.get("planning") or {}).get("policies", [])}
    assumptions = candidate["prd"]["assumptions"]
    replaced = []
    for member in row["members"]:
        policy = policies.get(member["target"])
        if policy:
            replaced.append(policy["statement"])
            policy.update(statement=row["answer"], status="confirmed", origin="user",
                          evidence=[{"kind": "message", "id": message_id, "quote": row["answer"]}])
        elif member["target"] == "planning":
            replaced.append(member["question"])
            candidate["planning"]["gaps"].remove(member["question"])
        elif member["question"] in assumptions:
            replaced.append(member["question"])
            assumptions[assumptions.index(member["question"])] = row["answer"]
    for member in row["members"]:
        if member["target"] in policies:
            _link(candidate, member["target"], {m["target"] for m in row["members"]})
    return list(dict.fromkeys(replaced))


TRACE_LIMITS = {"requirement_ids": 20, "feature_ids": 40, "screen_ids": 16}


def _link(candidate, policy_id, row_targets):
    """A policy confirmed by _write without a trace to a requirement or feature (planning_issues blocks that) borrows
    the existing links of: the row's other policies, else the confirmed user policies, else the first linked trace.
    Only ids that exist are used; with none the policy is left as it is."""
    planning = candidate["planning"]
    traces = planning.setdefault("traces", [])
    own = next((t for t in traces if t["policy_id"] == policy_id), None)
    if own and (own["requirement_ids"] or own["feature_ids"]):
        return
    valid = {"requirement_ids": {x["id"] for x in candidate["requirements"]},
             "feature_ids": {x["id"] for x in candidate["features"]}, "screen_ids": {x["id"] for x in candidate["screens"]}}
    users = {p["id"] for p in planning["policies"] if p["status"] == "confirmed" and p["origin"] == "user"}
    linked = [t for t in traces if t["policy_id"] != policy_id
              and set(t["requirement_ids"]) & valid["requirement_ids"] | set(t["feature_ids"]) & valid["feature_ids"]]
    groups = [[t for t in linked if t["policy_id"] in row_targets], [t for t in linked if t["policy_id"] in users]]
    group = next((g for g in groups if g), linked[:1])
    if not group or (not own and len(traces) >= 300):
        return
    if own is None:
        own = {"policy_id": policy_id, "requirement_ids": [], "feature_ids": [], "screen_ids": []}
        traces.append(own)
    for key, limit in TRACE_LIMITS.items():
        own[key] = list(dict.fromkeys(own[key] + [i for t in group for i in t[key] if i in valid[key]]))[:limit]


def direct_answers(proposal, message_id):
    """The draft with the queued answers written in place without the revision model, or None.

    Only when every queued answer is _writable. Validation fixes, gap-only rows and anything else need the model."""
    if current_fixes(proposal):
        return None
    candidate = copy.deepcopy(proposal["candidate"])
    rows = [row for row in items(proposal) if row["status"] == "queued"]
    for row in rows:
        if not _writable(row, candidate):
            return None
        _write(candidate, row, message_id)
    return candidate if rows else None


def approval(proposal, semantic, message_id, *, write=True):
    """What approving the checklist draft stores, without a model call.

    A queued answer that is _writable (in order, against the draft as written so far) goes in place like
    direct_answers; written lists its question with the sentences before and after. Any other queued answer (free
    text, detail, a gap, a structural question) stays verbatim as a business decision note for IT (kind answer). A row
    made only of `semantic` findings (issue dicts) never holds approval: unless answered, or confirmed and not a late
    finding, it goes to IT as a check note, as does a blocking or late finding no row asks. left counts the other rows
    not confirmed, which still hold approval.
    write=False keeps every queued answer as a note."""
    candidate = copy.deepcopy(proposal["candidate"])
    findings = {(issue["target"], issue["message"]) for issue in semantic}
    rows = items(proposal)
    written, notes, left, asked = [], [], 0, set()
    for row in rows:
        asked.update((member["target"], member["question"]) for member in row["members"])
        if row["status"] == "queued":
            if write and _writable(row, candidate):
                before = _write(candidate, row, message_id)
                written.append({"question": row["question"], "before": "\n".join(before), "after": row["answer"]})
            else:
                notes.append({"kind": "answer", "question": row["question"], "answer": row["answer"]})
        elif all((member["target"], member["question"]) in findings for member in row["members"]):
            if row["status"] != "confirmed" or row["question"].startswith(LATE_FINDING):
                notes.append({"kind": "check", "question": row["question"].removeprefix(LATE_FINDING), "answer": ""})
        elif row["status"] != "confirmed":
            left += 1
    for issue in semantic:
        note = {"kind": "check", "question": issue["message"].removeprefix(LATE_FINDING), "answer": ""}
        if ((issue["target"], issue["message"]) not in asked and note not in notes
                and (issue["severity"] == "blocking" or issue["message"].startswith(LATE_FINDING))):
            notes.append(note)
    return {"candidate": candidate, "written": written, "notes": notes, "left": left, "rows": len(rows)}


def carry_plan(previous, proposal):
    """The previous review plan for a revision of a checklist draft, or None (review/prepare builds a new one).

    Carried only when the revision answered questions and raised none: each question row is an unchanged row of the
    previous draft (same fingerprint, not an answer that failed to apply), the selected answer now standing in its
    question's place, or a deferred late finding; no validation fix waits and the simulation needs no repair. Then
    review/prepare's model call and its correction job are skipped. Unchanged screen pairs keep their checks; a new or
    changed pair gets the standard check."""
    plan = previous["review_answers"].get(PLAN_KEY)
    if not plan or plan.get("card_version") != CARD_VERSION:
        return None
    old = {row["id"]: row for row in source_items(previous)}
    answered = {(row["target"], row["answer"]) for row in old.values() if row["status"] == "queued"}
    late = []
    for row in source_items(proposal):
        prior = old.get(row["id"])
        if prior and prior["fingerprint"] == row["fingerprint"] and prior["status"] != "queued":
            continue
        if not prior and (row["target"], row["question"]) in answered:
            continue
        if not prior and not row["blocking"] and row["question"].startswith(LATE_FINDING):
            late.append(row)
            continue
        return None
    current = {(issue["target"], issue["message"]) for issue in proposal["issues"]}
    if any(fix["answer"] == VALIDATE_RULE and (fix["target"], fix["question"]) in current for fix in plan.get("fixes", [])):
        return None
    from .simulation_recovery import repair
    if repair(proposal["candidate"])[1]:
        return None
    from .screen_review import candidates, materialize
    pairs, old_pairs = candidates(proposal["candidate"]), candidates(previous["candidate"])
    kept = [check for check in plan.get("screen_checks", [])
            if check["id"] in pairs and pairs[check["id"]] == old_pairs.get(check["id"])]
    added = materialize({**proposal, "semantic_findings": []}, [], [],
                        [screen_spec(pair) for key, pair in pairs.items() if old_pairs.get(key) != pair])
    return {**plan, "groups": plan["groups"] + [late_group(row) for row in late], "screen_checks": kept + added,
            "fixes": [], "text_edits": [], "correct_now": False, "legacy_answers": [], "repair_simulation": False}


def carry_answers(previous, candidate, issues, diff, *, preserve_queued=False):
    old = {row["id"]: row for row in source_items(previous)}
    answered_targets = {row["target"] for row in old.values() if row["status"] in {"confirmed", "queued", "recheck", "deferred"}}
    result = {}
    for row in source_items({"candidate": candidate, "issues": issues, "diff": diff}):
        prior = old.get(row["id"])
        if (prior and (prior["status"] in {"confirmed", "deferred"} or preserve_queued and prior["status"] == "queued")
                and prior["fingerprint"] == row["fingerprint"]):
            result[row["id"]] = {**previous["review_answers"][row["id"]], "fingerprint": row["fingerprint"]}
        elif (prior and prior["status"] != "open") or (not prior and row["target"] in answered_targets):
            result[row["id"]] = {"fingerprint": row["fingerprint"], "status": "recheck"}
    from .screen_review import candidates
    pairs = candidates(candidate)
    old_pairs = candidates(previous["candidate"])
    screens = {s["id"]: s for s in candidate["screens"]}
    prior_screens = {s["id"]: s for s in previous["candidate"]["screens"]}
    def cases(snapshot, sid):
        return [case for case in (snapshot.get("planning") or {}).get("scenarios", [])
                if case["start_screen_id"] == sid]

    saved = previous.get("review_answers", {}).get("_screen_results", {})
    retained = {key: outcome for key, outcome in saved.items()
                if key in pairs and pairs[key] == old_pairs.get(key)
                and screens[pairs[key]["screen_id"]] == prior_screens.get(pairs[key]["screen_id"])
                and cases(candidate, pairs[key]["screen_id"]) == cases(previous["candidate"], pairs[key]["screen_id"])}
    if retained:
        result["_screen_results"] = retained
    return result

def validation_status(proposal, job):
    plan = proposal["review_answers"].get(PLAN_KEY, {})
    from .screen_review import has_blocking_edits, remaining
    blockers = [issue for issue in remaining(proposal, proposal["issues"]) if issue["severity"] == "blocking"]
    related = job and job["base_proposal_id"] == proposal["id"] and job["partial"].get("business_correction")
    # Its own job still running: a first draft shown before post-processing ended (worker.show_draft).
    if job and (job.get("id") and job["id"] == proposal.get("job_id") or job["base_proposal_id"] == proposal["id"] and job["partial"].get("checklist_token")) and job["status"] in {"running", "running_v2", "queued", "queued_v2", "running_v3", "queued_v3"}:
        return {"state": "running", "reasons": []}
    reasons = []
    if related and job["status"] == "failed" and (blockers or has_blocking_edits(proposal) or not plan.get("screen_checks")):
        reasons.append("초안의 자동 점검을 마치지 못했어요.")
    implementation = proposal["candidate"].get("implementation") or {}
    tasks = {task["id"] for task in implementation.get("tasks", [])}
    missing_scenarios = missing_scenario_targets(proposal)
    for issue in blockers:
        target = issue["target"]
        if scenario_repair_issue(target, issue["message"], missing_scenarios):
            reason = "정해진 업무 기준대로 동작하는지 확인할 절차가 빠져 있어요."
        elif target.startswith("planning.policies[") and target.endswith("].evidence"):
            reason = "저장한 답변과 확정 업무 기준을 다시 연결해야 해요."
        elif target == "flow" and "시작과 종료" in issue["message"]:
            reason = "다시 검증하면 업무 흐름의 시작과 끝을 연결해요."
        elif "source_screen_id" in issue["message"] or "검증된 원본 화면에 연결되지 않은" in issue["message"]:
            reason = "시안에 해당하는 기존 화면을 찾아 연결해야 해요."
        elif "미지원 사례는 사유만" in issue["message"]:
            reason = "실행할 수 없는 검수 항목에 남은 모의 조작을 정리해야 해요."
        elif target.startswith(("scenario-", "candidate.planning.scenarios", "planning.scenarios")):
            reason = "어떤 입력을 하고 어떤 결과를 확인할지 절차를 보완해야 해요. 시안에서 확인하기 어려운 동작은 실제 업무 화면의 확인 항목으로 남겨요."
        elif target in tasks or target == "implementation":
            reason = "개발 담당자에게 전달할 변경 내용에서 기존 시스템의 근거를 다시 확인해야 해요."
        elif target in {"planning", "planning-semantic"}:
            reason = "업무 기준과 초안의 동작이 일치하는지 확인이 필요해요."
        else:
            reason = issue["message"]
        if reason not in reasons:
            reasons.append(reason)
    if has_blocking_edits(proposal):
        reasons.append("이미 정한 업무 기준과 다른 문장이 초안에 남아 있어요.")
    attempted = (job or {}).get("partial", {}).get("checklist_scenario_features", [])
    exhausted = bool(job and job["status"] == "waiting_review" and missing_scenarios
                     and missing_scenarios <= set(attempted))
    return {"state": "blocked" if reasons else "ready", "reasons": reasons,
            **({"repair_exhausted": True} if exhausted else {})}
