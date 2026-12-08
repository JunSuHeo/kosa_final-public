"""Planner-facing checklist derived from the current proposal's validated issues."""
from .business_review import PLAN_KEY, VALIDATE_RULE
from .decision_cards import existing_date_gap
from .planning import digest
from .schema import review_screen


PREVIOUS_REVIEW_ANSWERS = "_previous_review_answers"


def source_items(proposal):
    snapshot = proposal["candidate"]
    planning = snapshot.get("planning") or {}
    groups = [snapshot["prd"]["sections"], snapshot["requirements"], snapshot["features"],
              snapshot["screens"], snapshot["flow"]["nodes"], snapshot["flow"]["edges"],
              planning.get("policies", []), planning.get("scenarios", [])]
    objects = {item["id"]: item for group in groups for item in group}
    objects.update({b["id"]: b for screen in snapshot["screens"] for b in screen["blocks"]})
    result = {}
    canonical = {}
    for screen in snapshot["screens"]:
        normalized = review_screen(screen)
        canonical[screen["id"]] = normalized
        canonical.update({block["id"]: block for block in normalized["blocks"]})
    for issue in proposal["issues"]:
        target, message = issue["target"], issue["message"]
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
    if related and job["status"] in {"running", "running_v2", "queued", "queued_v2", "running_v3", "queued_v3"}:
        return {"state": "running", "reasons": []}
    reasons = []
    if related and job["status"] == "failed" and (blockers or has_blocking_edits(proposal) or not plan.get("screen_checks")):
        reasons.append("초안의 자동 점검을 마치지 못했어요.")
    implementation = proposal["candidate"].get("implementation") or {}
    tasks = {task["id"] for task in implementation.get("tasks", [])}
    for issue in blockers:
        target = issue["target"]
        if target.startswith("planning.policies[") and target.endswith("].evidence"):
            reason = "저장한 답변과 확정 업무 기준을 다시 연결해야 해요."
        elif target == "flow" and "시작과 종료" in issue["message"]:
            reason = "다시 검증하면 업무 흐름의 시작과 끝을 연결해요."
        elif "source_screen_id" in issue["message"] or "검증된 원본 화면에 연결되지 않은" in issue["message"]:
            reason = "시안에 해당하는 기존 화면을 찾아 연결해야 해요."
        elif "미지원 사례는 사유만" in issue["message"]:
            reason = "실행할 수 없는 검수 항목에 남은 모의 조작을 정리해야 해요."
        elif target.startswith("scenario-"):
            reason = "일부 업무 시나리오에서 예상한 결과를 확인할 수 없어요."
        elif target in tasks or target == "implementation":
            reason = "초안에 적힌 변경 사항과 기존 시스템의 근거가 일치하지 않아요."
        elif target in {"planning", "planning-semantic"}:
            reason = "업무 기준과 초안의 동작이 일치하는지 확인이 필요해요."
        else:
            reason = issue["message"]
        if reason not in reasons:
            reasons.append(reason)
    if has_blocking_edits(proposal):
        reasons.append("이미 정한 업무 기준과 다른 문장이 초안에 남아 있어요.")
    return {"state": "blocked" if reasons else "ready", "reasons": reasons}
