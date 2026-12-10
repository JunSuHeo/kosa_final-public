"""Checkpointed preparation and semantic validation for business draft jobs."""
import copy
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from psycopg.types.json import Jsonb
from .db import connect
from .generation import ASSUMPTION_DRAFT_VERSIONS, READINESS_DRAFT_VERSIONS, ModelError
from .planning import MISSING_SCENARIO, digest, planning_issues, validate_evidence
from . import stage_evidence


class MissingPoliciesError(RuntimeError):
    def __init__(self, missing):
        super().__init__("이전 업무 정책이 누락되었습니다.")
        self.missing = missing


class MissingDraftPartsError(RuntimeError):
    def __init__(self, missing):
        super().__init__("기존 기획 내용이 누락되었습니다.")
        self.missing = missing


def call_revision(context, job, partial, usage, persist, generate, check):
    # A resumed retry must not repeat the first, rejected provider call.
    if "revise_policy_retry" in partial:
        return call("revise", context, job, partial, usage, persist, generate, "revise_policy_retry", check)
    try:
        return call("revise", context, job, partial, usage, persist, generate, check=check)
    except (MissingPoliciesError, MissingDraftPartsError) as error:
        key = "missing_policy_ids" if isinstance(error, MissingPoliciesError) else "missing_draft_parts"
        return call("revise", {**context, key: error.missing}, job, partial, usage,
                    persist, generate, "revise_policy_retry", check)


def call_readiness(context, job, partial, usage, persist, generate, key):
    retry = f"{key}_format_retry"
    if retry in partial:
        return partial[retry]
    issues = next((item["readiness_format_issues"] for item in reversed(usage)
                   if item.get("readiness_checkpoint") == key), None)
    if issues is None:
        try:
            return call("readiness", context, job, partial, usage, persist, generate, key)
        except ModelError as exc:
            issues = (exc.usage or {}).get("readiness_format_issues")
            if not issues:
                raise
    return call("readiness", {**context, "readiness_format_issues": issues},
                job, partial, usage, persist, generate, retry)


def messages_for(job):
    with connect() as c:
        return c.execute(
            "SELECT id,role,content FROM studio_messages WHERE project_id=%s AND id<=%s ORDER BY id",
            (job["project_id"], job["partial"]["history_cutoff"]),
        ).fetchall()


def call(stage, context, job, partial, usage, persist, generate, key=None, check=None):
    """check(result) validates and cleans a new result before it is stored, so a checkpoint never holds what the
    check removes (removal records are stored with it)."""
    key = key or stage
    if key in partial:
        if check:  # no-op for a cleaned checkpoint; cleans one stored before checks ran at store time
            check(partial[key])
        return partial[key]
    if not persist(job["id"], stage=stage):
        raise RuntimeError("생성이 취소되었습니다.")
    started = time.monotonic()
    try:
        result, tokens = generate(stage, context, job)
    except Exception as exc:
        details = getattr(exc, "usage", None) or {}
        usage.append({"stage": stage, "provider": job["provider"], "model": job["model"], "mode": job["ai_mode"],
                      "prompt_version": job["prompt_version"], "elapsed_seconds": round(time.monotonic() - started, 3),
                      "failed": True, "tokens": details.get("tokens", {})})
        if stage == "readiness" and details.get("readiness_format_issues"):
            usage[-1].update(readiness_checkpoint=key, readiness_format_issues=details["readiness_format_issues"])
        persist(job["id"], usage=usage, partial=partial)
        raise
    tokens["elapsed_seconds"] = round(time.monotonic() - started, 3)
    usage.append(tokens)
    if check:
        try:
            check(result)
        except Exception:
            persist(job["id"], usage=usage, partial=partial)
            raise
    partial[key] = result
    if not persist(job["id"], partial=partial, usage=usage):
        raise RuntimeError("생성이 취소되었습니다.")
    return result


def wait(job, partial, usage, conflicts):
    if len({c["key"] for c in conflicts}) != len(conflicts):
        raise RuntimeError("충돌 질문 key가 중복되었습니다.")
    questions = [{"key": c["key"], "title": c["title"], "description": c["reason"], "options": c["options"]} for c in conflicts]
    partial["conflicts"] = conflicts
    wait_questions(job, partial, usage, questions, "policy_check", "초안 생성 전에 중요한 정책을 확인해 주세요.")


def wait_questions(job, partial, usage, questions, stage, intro):
    round_id = str(uuid.uuid4())
    questions = [{**question, "key": round_id + ":" + question["key"]} for question in questions]
    partial["question_round"] = round_id
    partial["critical_questions"] = True
    with connect() as c:
        c.execute("SELECT id FROM studio_projects WHERE id=%s FOR UPDATE", (job["project_id"],))
        current = c.execute("SELECT status FROM studio_jobs WHERE id=%s FOR UPDATE", (job["id"],)).fetchone()
        if current and current["status"] == "prefetch_running":
            # An invisible prefetch draft never asks: it ends silently and the user's own job asks instead.
            c.execute("DELETE FROM studio_jobs WHERE id=%s", (job["id"],))
            return
        if not current or current["status"] not in {"running", "running_v2", "running_v3"}:
            return
        c.execute("UPDATE studio_jobs SET status='awaiting_answers',stage=%s,questions=%s,partial=%s,usage=%s,updated_at=now() WHERE id=%s",
                  (stage, Jsonb(questions), Jsonb(partial), Jsonb(usage), job["id"]))
        text = intro + "\n" + "\n\n".join("\n".join(filter(None, (q["title"], q.get("description"), " / ".join(q["options"])))) for q in questions)
        c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)", (job["project_id"], text))


def checked(partial, key, messages, source, previous, documents=None):
    """Check for call: clean policy evidence and keep the removals with the checkpoint."""
    def check(result):
        removed = validate_evidence(result["policies"], messages, source, previous, documents)
        if removed:
            partial.setdefault("policy_evidence_removed", {})[key] = removed
    return check


def policy_messages(job):
    """The messages policy extraction and check read: (messages, answers kept apart for the check)."""
    messages = messages_for(job)
    answer_messages = [{"id": x["message_id"], "role": "user", "content": x["content"]} for x in job["partial"].get("decisions", [])]
    if job["prompt_version"] in READINESS_DRAFT_VERSIONS:
        messages += answer_messages
        answer_messages = []
    return messages, answer_messages


def extract_policies(job, context, partial, usage, persist, generate, messages):
    """policy_extract per message chunk. Reads only the messages, the base snapshot's policies, source and documents."""
    source = context.get("source_context")
    documents = context.get("documents", [])
    policies = (context["snapshot"].get("planning") or {}).get("policies", [])
    # Split large messages as well as long histories; preserve original message IDs.
    chunks, current, size = [], [], 0
    for message in messages:
        for offset in range(0, len(message["content"]), 12000):
            fragment = {**message, "id": str(message["id"]), "content": message["content"][offset:offset + 12000]}
            if size + len(fragment["content"]) > 18000 and current:
                chunks.append(current)
                current, size = [], 0
            current.append(fragment)
            size += len(fragment["content"])
    if current:
        chunks.append(current)
    for index, chunk in enumerate(chunks):
        key = f"policy_chunk_{index}"
        result = call("policy_extract", {"policies": policies, "messages": chunk, "source_context": source, **({"documents": documents} if documents else {})}, job,
                      partial, usage, persist, generate, key, checked(partial, key, messages, source, policies, documents))
        if not {p["id"] for p in policies} <= {p["id"] for p in result["policies"]}:
            raise RuntimeError("이전 업무 정책이 누락되었습니다.")
        policies = result["policies"]
    return policies


def check_policies(job, context, partial, usage, persist, generate, messages, answer_messages, policies):
    """policy_check of the extracted policies; context is the job context with "decisions" set."""
    decisions = context["decisions"]
    # Each answer round has a separate checkpoint so restart never repeats completed work.
    key = f"policy_check_{len(decisions)}"
    result = call("policy_check", {**context, "policies": policies, "decisions": decisions}, job, partial, usage,
                  persist, generate, key, checked(partial, key, messages + answer_messages, context.get("source_context"),
                                                  policies, context.get("documents", [])))
    if not {p["id"] for p in policies} <= {p["id"] for p in result["policies"]}:
        raise RuntimeError("이전 업무 정책이 누락되었습니다.")
    ids = {p["id"] for p in result["policies"]}
    if any(not set(c["policy_ids"]) <= ids for c in result["conflicts"]):
        raise RuntimeError("충돌 질문의 정책 연결을 확인할 수 없습니다.")
    return result


def apply_check(job, context, result):
    """Puts a policy_check result into context and partial; False when the job now waits for conflict answers."""
    partial = job["partial"]
    if result["conflicts"]:
        if job["prompt_version"] not in ASSUMPTION_DRAFT_VERSIONS:
            wait(job, partial, job["usage"], result["conflicts"])
            return False
        context["policy_conflicts"] = result["conflicts"]
    if job["prompt_version"] in ASSUMPTION_DRAFT_VERSIONS:
        context["policy_gaps"] = result["gaps"]
    context["planning_policies"] = result["policies"]
    partial["policy_basis"] = result
    # Legacy model stages resume at prd/revise; checkpoints below prevent repeated work.
    return True


def prepare(job, context, persist, generate):
    partial, usage = job["partial"], job["usage"]
    messages, answer_messages = policy_messages(job)
    policies = extract_policies(job, context, partial, usage, persist, generate, messages)
    # history is pinned before these answers. Every later stage needs all rounds and their evidence, not only
    # job.answers (the last round), or it can ask again for a policy the user already settled.
    context["decisions"] = partial.get("decisions", [])
    result = check_policies(job, context, partial, usage, persist, generate, messages, answer_messages, policies)
    return apply_check(job, context, result)


POLICY_KEYS = ("policy_chunk_", "policy_check_", "policy_evidence_removed")
_BACKGROUND = ThreadPoolExecutor(max_workers=4, thread_name_prefix="planning-call")


def in_background(partial, usage, fn, keys=POLICY_KEYS):
    """Runs fn(private_partial, private_usage) in another thread (PARALLEL_DRAFT_VERSIONS). The thread sees a copy of
    the job's checkpoints whose keys start with keys (default: the policy ones) and must not use the DB, persist or
    shared state: only the job's thread calls the
    returned merge(), which waits, copies the new checkpoints and usage into partial/usage (the caller persists them)
    and returns fn's result or raises its error. Not calling merge() abandons the call: nothing of it is stored."""
    private = {key: copy.deepcopy(value) for key, value in partial.items() if key.startswith(keys)}
    calls = []
    future = _BACKGROUND.submit(fn, private, calls)

    def merge():
        try:
            return future.result()
        finally:
            for key, value in private.items():
                if key == "policy_evidence_removed":
                    partial.setdefault(key, {}).update(value)
                else:
                    partial[key] = value
            usage.extend(calls)

    merge.done = future.done
    return merge


def model_candidate(candidate):
    """The candidate as model input: the stored one keeps its implementation pack, which only the implementation stage
    may send (consent scope); excerpts of it copied into the plan's free text are masked too."""
    return stage_evidence.without_pack(candidate)


def enrich(candidate, context, job, persist, generate, key="experience"):
    partial, usage = job["partial"], job["usage"]
    experience = call("experience", {**context, "candidate": model_candidate(candidate)}, job, partial, usage, persist,
                      generate, key)
    candidate["planning"] = {"version": job["partial"].get("pipeline_version", "planning.v1"), "policies": copy.deepcopy(context["planning_policies"]),
                             "gaps": partial["policy_basis"]["gaps"], **experience}
    if context.get("documents"):
        candidate["document_sources"] = copy.deepcopy(context["documents"])
    return candidate


def evaluate(candidate, context, job, persist, generate, key):
    result = call("semantic_review", {**context, "candidate": model_candidate(candidate)}, job, job["partial"], job["usage"],
                  persist, generate, key)
    ids = {p["id"] for p in context["planning_policies"]}
    if any(not set(c["policy_ids"]) <= ids for c in result["conflicts"]):
        raise RuntimeError("의미 검토의 정책 연결을 확인할 수 없습니다.")
    return {**result, "issues": semantic_issues(candidate, result["issues"])}


def repair_missing_scenarios(candidate, job, persist, generate):
    existing_issues = planning_issues(candidate)
    targets = {issue["target"] for issue in existing_issues if issue["message"] == MISSING_SCENARIO}
    if not targets:
        return candidate
    planning = candidate["planning"]
    policies = [policy for policy in planning["policies"] if policy["status"] == "confirmed"]
    if not policies:
        return candidate
    job["partial"]["checklist_scenario_features"] = sorted(targets)
    result = call("experience", {"candidate": model_candidate(candidate), "planning_policies": policies,
                  "missing_scenario_features": sorted(targets)}, job, job["partial"], job["usage"],
                  persist, generate, "checklist_scenarios")
    repaired = copy.deepcopy(candidate)
    scenarios = repaired["planning"]["scenarios"]
    known_ids = {case["id"] for case in scenarios}
    policy_ids = {policy["id"] for policy in policies}
    for case in result["scenarios"]:
        if (case["id"] in known_ids or not set(case["feature_ids"]) <= targets
                or not set(case["policy_ids"]) <= policy_ids or len(scenarios) == 100
                or case["status"] == "needs_confirmation"):
            continue
        # This repair adds the acceptance procedure without asserting that the current simulator can run it.
        scenarios.append({**case, "status": "unsupported", "reason": "실제 업무 화면에서 이 절차를 확인해 주세요.",
                          "initial": [], "tables": [], "steps": [], "expected_tables": [],
                          "expected": {"mode": "all", "conditions": []}, "expected_screen_id": None,
                          "expected_message": None})
        known_ids.add(case["id"])
    if any(issue["severity"] == "blocking" and issue not in existing_issues
           for issue in planning_issues(repaired)):
        return candidate
    return repaired


def semantic_issues(candidate, findings):
    from .simulation_recovery import manual_date_cases
    manual_dates = {case["id"] for case, expected in manual_date_cases(candidate) if case == expected}
    sim = (candidate.get("planning") or {}).get("simulation") or {}
    date_blocks = {b["id"]: b["label"] for screen in candidate["screens"] for b in screen["blocks"]
                   if b["type"] == "input" and (b.get("presentation") or {}).get("control") == "date"}
    fields = {f["id"] for f in sim.get("fields", []) if f["type"] == "text"}
    dates = {b["field_id"]: date_blocks[b["block_id"]] for b in sim.get("inputs", [])
             if b["block_id"] in date_blocks and b["field_id"] in fields}

    def representation_only(finding):
        target = re.fullmatch(r"(?:planning\.)?simulation\.fields\[([^\]]+)\]", finding["target"])
        if not target or target[1] not in dates:
            return False
        # Older reviews described a supported date control backed by a string as a type mismatch.
        # Match only that diagnosis and its repair advice, not date-rule or persistence findings.
        label = re.escape(dates[target[1]])
        return bool(re.fullmatch(
            rf"(?:{label} 입력 블록은 날짜 입력으로 (?:정의|표현)되어 있지만 모의 필드(?:의)? "
            r"type은 (?:여전히 )?text입니다\.(?: 저장된 검토 답변에 따라 모의 필드도 날짜 타입과 일치시켜야 합니다\."
            r"| 날짜 입력 요구와 시안·모의 검수 정의가 일치하도록 지원되는 필드 유형을 확인해 맞춰 주세요\."
            r"(?: 실제 저장·재조회는 unsupported로 둔 현재 검수 범위를 유지해야 합니다\.)?)?"
            r"|연결된 화면 블록은 날짜 입력\(`control: date`\)인데 모의 필드 유형은 `text`입니다\."
            r" 모의 입력의 유형을 날짜 입력과 일치시켜 주세요\.)", finding["message"]))

    def missing_mock_steps_only(finding):
        # Only retire known legacy findings about absent simulator steps on the exact repaired cases.
        target = re.fullmatch(r"(?:candidate\.)?planning\.scenarios / (scenario-[\w-]+(?:, scenario-[\w-]+)*)",
                              finding["target"])
        if not target or not set(target[1].split(", ")) <= manual_dates:
            return False
        return finding["message"] in {
            "필수 입력 시나리오가 여전히 검수 가능한 형태가 아닙니다. steps와 expected.conditions가 비어 있어 모의 검수에서 어떤 입력 상태를 확인하는지 판정할 수 없습니다. "
            "모의 동작만으로 실제 오류 안내나 저장 차단을 확인했다고 주장하지 않으면서도 확정 기준을 판정할 수 있도록 입력 단계와 기대 조건을 연결해야 합니다.",
            "같음·이전·이후 날짜 시나리오의 steps와 expected.conditions가 비어 있습니다. 설명만으로는 날짜 문자열이 설정됐는지조차 모의 검수에서 판정할 수 없습니다. "
            "날짜 필드를 text로 유지하면서 입력값 표시 여부를 검수하고, 실제 날짜 순서 검증은 별도 확인 대상으로 구분해야 합니다.",
            "필수 입력 검수 시나리오가 여전히 판정 가능한 형태가 아닙니다. steps가 비어 있고 expected 조건은 값이 비어 있는지만 비교합니다. "
            "이 조건만으로는 필수 입력 오류 안내나 저장 차단을 검수할 수 없습니다. 모의 입력으로 실제 검증 구현을 확인했다고 표현하지 않으면서도, "
            "확정된 기준을 검수할 수 있는 시나리오 단계와 기대 조건이 필요합니다.",
        }

    def pack_reference_only(finding):
        # source_review.source_issues verifies these against base + implementation pack evidence, which this review cannot see.
        return bool(candidate.get("implementation") and re.search(r"task|implementation|scope", finding["target"], re.I)
                    and re.search(r"evidence_ids|existing_targets|source_context\.evidence|근거\s*ID|발췌|심볼", finding["message"]))

    return [finding for finding in findings
            if not (representation_only(finding) or missing_mock_steps_only(finding) or pack_reference_only(finding))]


def checklist_findings(result):
    return [*result["issues"], *(
        {"severity": "blocking", "target": "planning-semantic",
         "message": conflict["title"] + " · " + conflict["reason"]}
        for conflict in result["conflicts"]
    )]


# Checklist applies of one draft line after which a newly found semantic blocker no longer blocks (defer_new_findings).
REPEAT_APPLY_LIMIT = 2


def review_scope(before, after):
    """Policies and features a checklist revision changed, widened through traces (a changed requirement, feature,
    screen or scenario brings in its policies; a changed policy its features). None when none of them changed."""
    def by_id(snapshot, key):
        planning = snapshot.get("planning") or {}
        return {item["id"]: item for item in (planning.get(key, []) if key in {"policies", "scenarios"} else snapshot[key])}

    changed = {}
    for key in ("policies", "requirements", "features", "screens", "scenarios"):
        old, new = by_id(before, key), by_id(after, key)
        changed[key] = {item_id for item_id in old.keys() | new.keys() if old.get(item_id) != new.get(item_id)}
    policies, features = set(changed["policies"]), set(changed["features"])
    planning = after.get("planning") or {}
    for case in planning.get("scenarios", []):
        if case["id"] in changed["scenarios"]:
            policies.update(case["policy_ids"])
            features.update(case["feature_ids"])
    for trace in planning.get("traces", []):
        if (changed["requirements"] & set(trace["requirement_ids"]) or changed["features"] & set(trace["feature_ids"])
                or changed["screens"] & set(trace["screen_ids"])):
            policies.add(trace["policy_id"])
    for trace in planning.get("traces", []):
        if trace["policy_id"] in policies:
            features.update(trace["feature_ids"])
    return {"policy_ids": sorted(policies), "feature_ids": sorted(features)} if policies or features else None


def defer_new_findings(result, previous, candidate):
    """A checklist semantic result whose blockers the previous review did not raise become warnings marked
    LATE_FINDING; their conflicts leave the questions too. Used once a draft line passed REPEAT_APPLY_LIMIT applies, so
    each apply cannot keep adding blocking questions. Known findings (same target and message, or a blocker on the same
    specific target) still block. Idempotent: a stored, already deferred result stays as it is."""
    from .business_review import LATE_FINDING
    pairs = {(i["target"], i["message"]) for i in previous}
    targets = {i["target"] for i in previous if i["severity"] == "blocking"} - {"planning", "planning-semantic"}

    def late(finding):
        return {**finding, "severity": "warning", "message": LATE_FINDING + finding["message"]}

    def new(finding):
        return (finding["severity"] == "blocking" and (finding["target"], finding["message"]) not in pairs
                and finding["target"] not in targets)

    issues = [late(i) if new(i) else i for i in semantic_issues(candidate, result["issues"])]
    conflicts = []
    for conflict in result["conflicts"]:
        finding, = checklist_findings({"issues": [], "conflicts": [conflict]})
        if new(finding):
            issues.append(late(finding))
        else:
            conflicts.append(conflict)
    return {**result, "issues": issues, "conflicts": conflicts}


# Not a finding: the saved semantic review is not of this candidate. It holds approval like a structural error.
SEMANTIC_REDO = {"severity": "blocking", "target": "planning", "message": "초안의 의미 검토를 다시 수행해 주세요."}


def semantic_results(c, proposal):
    """Return the archived and current assessments, each bound to this exact candidate."""
    if not proposal.get("job_id") or not proposal["candidate"].get("planning"):
        return [], []
    row = c.execute("SELECT partial FROM studio_jobs WHERE id=%s", (proposal["job_id"],)).fetchone()
    partial = (row or {}).get("partial", {})
    validation = partial.get("semantic_validation")
    if not validation or validation["candidate_hash"] != digest(proposal["candidate"]):
        return [], [SEMANTIC_REDO]
    archived = validation["issues"]
    latest = partial.get("checklist_semantic")
    if partial.get("checklist_token") and latest is not None:
        return archived, semantic_issues(proposal["candidate"], checklist_findings(latest))
    return archived, semantic_issues(proposal["candidate"], archived)


def saved_semantic_issues(c, proposal):
    return semantic_results(c, proposal)[1]


def refresh_proposal_issues(c, proposal):
    archived, current = semantic_results(c, proposal)
    if archived == current:
        return
    # The stored list ends with the job's semantic findings. Remove only those copies,
    # retaining independent schema, attachment, and repository checks.
    issues = list(reversed(proposal["issues"]))
    for finding in archived:
        if finding in issues:
            issues.remove(finding)
    proposal["issues"] = list(reversed(issues)) + [i for i in current if i not in issues]
