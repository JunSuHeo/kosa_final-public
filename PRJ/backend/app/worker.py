from . import business_readiness, native_ui, simulation_recovery, draft_structure, checklist_evidence, revision_preview
import copy
import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from psycopg.types.json import Jsonb
from . import attachments
from .generation import ModelError, structured_completion, use_current_model
from .config import settings
from .db import WORKER_POOL, connect, initialize, open_pool, session
from .api_specs import process_api_spec
from . import business_review, draft_checklist, draft_prefetch, draft_revision, job_queue, stage_evidence
from .generation import ASSUMPTION_DRAFT_VERSIONS, PARALLEL_DRAFT_VERSIONS, QUESTION_DISCUSSION_VERSIONS, READINESS_DISCUSSION_VERSIONS, READINESS_DRAFT_VERSION, READINESS_DRAFT_VERSIONS, SUPPORTED_PROMPT_VERSIONS, generate
from .question_feedback import FILENAME, reference_cases
from .review import review
from .source_review import prune_unknown_evidence
from . import planning_pipeline as pipeline
from .planning import MISSING_SCENARIO, digest, normalize_checkboxes, validate_evidence
from .repositories import cached_analysis, keep_analysis, process_analysis
from .repository_ui import bind_repository_ui, extract_repository_ui

log = logging.getLogger(__name__)
# A prefetch's post-processing call waits on this thread so a takeover shows the draft during it (post_generate).
_SHOW_WAIT = ThreadPoolExecutor(max_workers=1, thread_name_prefix="draft-call")
SHOW_POLL_SECONDS = 1
STAGES = ["prd", "features", "flow", "wireframes", "implementation", "validation"]


def dropped_ids(original, candidate):
    """Planning item IDs of original that candidate no longer has. Flow edges are left out: a repair may drop a broken edge."""
    def ids(snapshot):
        plan = snapshot.get("implementation") or {}
        return {f"{kind}:{item['id']}" for kind, items in (
            ("prd", snapshot["prd"]["sections"]), ("requirement", snapshot["requirements"]),
            ("feature", snapshot["features"]), ("node", snapshot["flow"]["nodes"]), ("screen", snapshot["screens"]),
            ("task", plan.get("tasks", [])), ("acceptance", plan.get("acceptance", [])),
        ) for item in items}
    return sorted(ids(original) - ids(candidate))


def missing_draft_parts(before, after):
    parts = [("prd", lambda x: x["prd"]["sections"]), ("requirements", lambda x: x["requirements"]),
             ("features", lambda x: x["features"]), ("flow", lambda x: x["flow"]["nodes"]),
             ("screens", lambda x: x["screens"])]
    missing = [key for key, contents in parts if contents(before) and not contents(after)]
    if missing:
        return missing
    references = set()

    def collect(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"source", "target"} or key.endswith(("_id", "_ids")):
                    references.update(x for x in (item if isinstance(item, list) else [item]) if isinstance(x, str))
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)

    collect({**after, "planning": after.get("planning") or before.get("planning")})
    missing.extend(key for key in dropped_ids(before, after) if key.split(":", 1)[1] in references)
    return missing


def restore_dropped(original, candidate, job_id):
    """A repair returns the whole snapshot; a part the model left empty keeps the original instead of being wiped."""
    restored = []
    for key, part in (("prd", lambda s: s["prd"]["sections"]), ("requirements", lambda s: s["requirements"]),
                      ("features", lambda s: s["features"]), ("flow", lambda s: s["flow"]["nodes"]),
                      ("screens", lambda s: s["screens"]), ("implementation", lambda s: s.get("implementation"))):
        if part(original) and not part(candidate):
            candidate[key] = copy.deepcopy(original[key])
            restored.append(key)
    if restored:
        log.info("repair_restored job=%s parts=%s", job_id, ",".join(restored))
    return candidate


def persist(job_id, **values):
    allowed = {"status", "stage", "questions", "partial", "usage", "error"}
    assert values.keys() <= allowed
    args = [
        Jsonb(v) if k in {"questions", "partial", "usage"} else v
        for k, v in values.items()
    ]
    with connect() as c:
        return (
            c.execute(
                "UPDATE studio_jobs SET "
                + ",".join(k + "=%s" for k in values)
                + ",updated_at=now() WHERE id=%s AND status=ANY(%s) RETURNING id",
                [*args, job_id, [*job_queue.POLLABLE, *job_queue.PREFETCH]],
            ).fetchone()
            is not None
        )


def fail(job_id, message):
    """A failed job also loses the draft its deferred post-processing showed (show_draft): unchecked, it must not
    stay approvable. The project is then as after any failed first draft: no proposal, generate allowed again."""
    with connect() as c:
        if c.execute("UPDATE studio_jobs SET status='failed',error=%s,updated_at=now() WHERE id=%s AND status=ANY(%s) RETURNING id",
                     (message, job_id, [*job_queue.POLLABLE, *job_queue.PREFETCH])).fetchone():
            c.execute("DELETE FROM studio_proposals WHERE job_id=%s AND status='pending'", (job_id,))


def process(job_id):
    with session() as lease:
        lease.autocommit = True
        locked = lease.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS locked",
            (str(job_id),),
        ).fetchone()["locked"]
        if not locked:
            return
        try:
            _process(job_id)
        except Exception as exc:
            # Do not log prompts, responses, connection URLs or provider exceptions containing credentials.
            log.warning("generation_failed job=%s type=%s", job_id, type(exc).__name__)
            message = (
                str(exc)
                if isinstance(exc, RuntimeError)
                else "생성 결과를 검증하지 못했습니다. 다시 시도해 주세요."
            )
            if not draft_prefetch.discard(job_id):
                fail(job_id, message[:500])
        finally:
            lease.execute(
                "SELECT pg_advisory_unlock(hashtextextended(%s,0))", (str(job_id),)
            )


def _process(job_id):
    with connect() as c:
        job = c.execute("SELECT * FROM studio_jobs WHERE id=%s", (job_id,)).fetchone()
        if not job or job["status"] not in [*job_queue.POLLABLE, *job_queue.PREFETCH] or job["prompt_version"] not in SUPPORTED_PROMPT_VERSIONS:
            return
        use_current_model(job)
        project = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s", (job["project_id"],)
        ).fetchone()
        explicit_revision = job["prompt_version"] in {draft_revision.PROMPT_VERSION, "revision.v2", *draft_revision.CHECKLIST_VERSIONS}
        if not explicit_revision and draft_revision.state(c, project)["has_draft"] and not c.execute(
                "SELECT 1 FROM studio_proposals WHERE job_id=%s AND status='pending'", (job_id,)).fetchone():
            raise RuntimeError("초안이 이미 생성됐습니다. 바꿀 내용을 직접 적어 AI에 수정을 요청해 주세요.")
        revision = c.execute(
            "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s",
            (job["project_id"], job["base_version"]),
        ).fetchone()["snapshot"]
        proposal = None
        if job["base_proposal_id"]:
            proposal = c.execute("SELECT * FROM studio_proposals WHERE id=%s AND project_id=%s AND status='pending'",
                                 (job["base_proposal_id"], job["project_id"])).fetchone()
            if not proposal or proposal["base_version"] != job["base_version"]:
                raise RuntimeError("초안 기준이 변경되었습니다. 현재 초안에서 다시 시작해 주세요.")
            pipeline.refresh_proposal_issues(c, proposal)
            revision = proposal["candidate"]
    s = settings()
    if job["code_snapshot_id"] != project["code_snapshot_id"] or (
        job["code_snapshot_id"] and str(job["code_snapshot_id"]) != revision.get("source_context", {}).get("snapshot_id")
    ):
        raise RuntimeError("실행의 코드 기준을 확인할 수 없습니다.")
    if project["current_version"] != job["base_version"]:
        raise RuntimeError(
            "기준 버전이 변경되었습니다. 현재 확정본에서 다시 시작해 주세요."
        )
    prefetch = job["status"] in job_queue.PREFETCH
    running = ("prefetch_running" if prefetch else "running_v3" if job["status"].endswith("_v3")
               else "running_v2" if job["status"].endswith("_v2") else "running")
    # A prefetch the user's request took over (draft_prefetch.adopt) goes on as the user's job in this status.
    user_running = job_queue.queued(job["prompt_version"], job["partial"]).replace("queued", "running") if prefetch else running
    with connect() as c:  # only from the status read above: a prefetch taken over meanwhile is claimed next round
        if not c.execute("UPDATE studio_jobs SET status=%s,updated_at=now() WHERE id=%s AND status=%s RETURNING id",
                         (running, job_id, job["status"])).fetchone():
            return
    log.info("planning_job_claimed job=%s prompt_version=%s", job_id, job["prompt_version"])
    context = {
        "idea": project["idea"],
        "request": job["request"],
        "answers": job["answers"],
        "snapshot": revision,
        "target_id": job["partial"].get("target_id"),
        "conversation_brief": job["partial"].get("conversation_brief"),
        "history": job["partial"].get("history", []),
        "planning_intent": job["partial"].get("planning_intent", "improve"),
        "design_profile": revision.get("design_profile"),
    }
    basis = revision.get("source_context")
    partial, usage = job["partial"], job["usage"]
    strict_draft = job["prompt_version"] in READINESS_DRAFT_VERSIONS
    strict_discuss = job["prompt_version"] in READINESS_DISCUSSION_VERSIONS
    if strict_draft or strict_discuss:
        context["messages"] = pipeline.messages_for(job) + [
            {"id": decision["message_id"], "role": "user", "content": decision["content"]}
            for decision in partial.get("decisions", [])
        ]
        context["decisions"] = partial.get("decisions", [])
    if partial.get("document_ids"):
        if job["stage"] == "documents":
            job["stage"] = partial["document_initial_stage"]
        context["documents"] = attachments.prepare(job, persist, structured_completion)
        if job["kind"] == "discuss" and not persist(job_id, stage="discuss"):
            return
    # The implementation pack of the base snapshot, or one this job already stored; never rebuilt or changed.
    pack = stage_evidence.implementation(revision) or partial.get("implementation_evidence")
    if explicit_revision and pack:
        stage_evidence.implementation(revision, code_snapshot(project))
    if basis:
        context["snapshot"] = stage_evidence.without_pack(
            {k: v for k, v in revision.items() if k not in {"source_context", "design_profile"}}, pack)
        # Base evidence only: the consent covers the implementation pack for the implementation stage alone.
        context["source_context"] = basis
    if revision.get("native_ui"):
        if "native_ui_context" not in partial:
            target = next((screen for screen in revision.get("screens", []) if screen["id"] == context["target_id"]
                           or any(block["id"] == context["target_id"] for block in screen["blocks"])), None)
            preferred = ([target.get("source_screen_id")] if target else []) + [screen.get("source_screen_id") for screen in revision.get("screens", [])]
            if target and target.get("reference_screen_ids"):
                preferred = target["reference_screen_ids"] + preferred
            preferred.extend(ref for s in revision.get("screens", []) for ref in s.get("reference_screen_ids", []))
            query = project["idea"] + " " + job["request"] + " " + json.dumps(context.get("conversation_brief"), ensure_ascii=False) + " " + json.dumps(context.get("documents", []), ensure_ascii=False)[:12000]
            if strict_draft or strict_discuss:
                query += " " + " ".join(message["content"] for message in context["messages"] if message["role"] == "user")
            with connect() as c:
                try:
                    partial["native_ui_context"] = native_ui.model_context(c, revision["native_ui"], query, preferred,
                                                                           require_artifact=strict_draft or strict_discuss)
                except ValueError:
                    if not (strict_draft or strict_discuss):
                        raise
                    partial["native_ui_context"] = {"basis": revision["native_ui"], "screens": []}
            if not persist(job_id, partial=partial):
                return
        if partial["native_ui_context"]["basis"] != revision["native_ui"]:
            raise RuntimeError("고정된 MES 원본 UI 입력 기준이 다릅니다.")
        context["native_ui"] = partial["native_ui_context"]
    if basis and not strict_draft and not revision.get("native_ui") and job["kind"] in {"generate", "revise", "repair"}:
        if "repository_ui" not in partial:
            with connect() as c:
                code = c.execute("SELECT analysis FROM studio_code_snapshots WHERE id=%s AND status='ready'",
                                 (job["code_snapshot_id"],)).fetchone()
            if not code:
                raise RuntimeError("기준 화면 분석본을 확인할 수 없습니다.")
            target = next((screen for screen in revision.get("screens", [])
                           if screen["id"] == context["target_id"] or any(block["id"] == context["target_id"] for block in screen["blocks"])), None)
            ui_request = " ".join([project["idea"], job["request"],
                                   json.dumps(context["conversation_brief"], ensure_ascii=False),
                                   json.dumps(context["answers"], ensure_ascii=False),
                                   (target.get("source_screen_id") or target["title"]) if target else ""])
            partial["repository_ui"] = extract_repository_ui(code["analysis"], ui_request)
            if not persist(job_id, partial=partial):
                return
        context["repository_ui"] = partial["repository_ui"]
    if job["kind"] == "repair":
        # The issues the user saw on the draft (semantic ones included). Policy check must see them, or it asks
        # which errors to fix on every answer round.
        context["issues"] = proposal["issues"]
    enhanced = not explicit_revision and partial.get("pipeline_version") in {"planning.v1", "planning.v2"}
    original_grids = {}
    # PARALLEL_DRAFT_VERSIONS: policy_extract runs during readiness, policy_check during prd..wireframes (which draft
    # from the extracted policies); the checked policies join before implementation. Calls on other threads only see
    # private copies (pipeline.in_background); their checkpoints are stored when this thread merges them.
    parallel = enhanced and strict_draft and job["kind"] == "generate" and job["prompt_version"] in PARALLEL_DRAFT_VERSIONS
    extraction = checking = implementing = None
    if strict_draft:
        if revision.get("native_ui"):
            with connect() as c:
                try:
                    native_ui.catalog_for(c, revision["native_ui"], require_artifact=True)
                except ValueError:
                    raise RuntimeError(business_readiness.MISSING_SOURCE) from None
        if not (context.get("native_ui") or {}).get("screens"):
            raise RuntimeError(business_readiness.MISSING_SOURCE)
        if not context["decisions"]:
            with connect() as c:
                outstanding, source_blocker = business_readiness.discussion_readiness(c, job, READINESS_DISCUSSION_VERSIONS)
            if source_blocker:
                raise RuntimeError(source_blocker)
            if outstanding:
                pipeline.wait_questions(job, partial, usage, outstanding, "readiness",
                                        "상세 기획에 필요한 업무 결정을 확인해 주세요.")
                return
        if parallel:
            policy_messages, answer_messages = pipeline.policy_messages(job)
            model, extract_context = generate, {key: context[key] for key in ("snapshot", "source_context", "documents") if key in context}
            extraction = pipeline.in_background(partial, usage, lambda private, calls: pipeline.extract_policies(
                job, extract_context, private, calls, lambda *args, **values: True, model, policy_messages))
        key = f"readiness_{len(context['decisions'])}"
        readiness = pipeline.call_readiness(context, job, partial, usage, persist, generate, key)
        readiness = business_readiness.check(readiness, context)
        if readiness["source_blocker"]:
            raise RuntimeError(readiness["source_blocker"])
        questions = readiness["questions"]
        if context["decisions"]:
            questions = business_readiness.remaining_questions(context["decisions"][-1], questions)
        if questions:
            pipeline.wait_questions(job, partial, usage, questions, "readiness",
                                    "상세 기획에 필요한 업무 결정을 확인해 주세요.")
            return
        context["screen_decisions"] = readiness["screens"]
        selected_ids = {screen["source_screen_id"] for screen in readiness["screens"]}
        native_context = context["native_ui"]
        if job["prompt_version"] in READINESS_DRAFT_VERSIONS:
            from . import mes_grid_preview
            plan_entries = {screen["id"] for screen in native_context["screens"]
                            if screen["path"] in mes_grid_preview.PLAN_GRIDS}
            for decision in readiness["screens"]:
                screen_id = decision["source_screen_id"]
                if screen_id not in plan_entries or not decision["grid_preview_columns"]:
                    continue
                code = code_snapshot(project)
                headers = mes_grid_preview.original_headers((code["analysis"] or {}).get("files", {})) if code else None
                if not headers:
                    raise RuntimeError("생산계획 품목 표의 기존 열을 확인하지 못했어요.")
                added = decision["grid_preview_columns"]
                if any(name in headers for name in added) or len(headers) + len(added) > 40:
                    raise RuntimeError("생산계획 품목 표에 추가할 열 이름을 다시 확인해 주세요.")
                original_grids[screen_id] = (headers, added)
            if original_grids and job["prompt_version"] in {"business.v12", "business.v14", READINESS_DRAFT_VERSION}:
                context["original_grid_columns"] = {screen_id: headers for screen_id, (headers, _) in original_grids.items()}
        context["native_ui"] = {
            "basis": native_context["basis"],
            "selection_version": native_context["selection_version"],
            "screens": [screen for screen in native_context["screens"] if screen["id"] in selected_ids],
        }
    if parallel:
        policies = extraction()  # readiness asked or failed above: the extraction is abandoned, nothing stored
        if not persist(job_id, partial=partial, usage=usage):
            return
        context["decisions"] = partial.get("decisions", [])
        model, check_context = generate, copy.deepcopy(context)
        checking = pipeline.in_background(partial, usage, lambda private, calls: pipeline.check_policies(
            job, check_context, private, calls, lambda *args, **values: True, model, policy_messages, answer_messages, policies))
        context["planning_policies"] = policies

    checked_policies = None

    def take_check():
        """Stores a finished policy_check; its policies replace the extracted ones only from implementation on, so
        every draft stage reads the same policies."""
        nonlocal checking, checked_policies
        checked_policies, checking = checking(), None
        return persist(job_id, partial=partial, usage=usage)

    if enhanced and not parallel and not pipeline.prepare(job, context, persist, generate):
        return
    if job["kind"] == "discuss":
        if job["prompt_version"] in QUESTION_DISCUSSION_VERSIONS and job["ai_mode"] == "live":
            with connect() as c:
                cases = reference_cases(c, s.question_feedback_dir / FILENAME, project, job)
            if cases:
                context["question_feedback_examples"] = cases
        if usage and usage[-1].get("discussion_format_issues"):
            context["discussion_format_issues"] = usage[-1]["discussion_format_issues"]
        while True:
            try:
                result, tokens = generate("discuss", context, job)
                break
            except ModelError as exc:
                issues = (exc.usage or {}).get("discussion_format_issues")
                if not issues:
                    raise
                usage = [*usage, exc.usage]
                if "discussion_format_issues" in context:
                    persist(job_id, status="failed", error=str(exc), usage=usage)
                    return
                if not persist(job_id, usage=usage):
                    return
                context["discussion_format_issues"] = issues
        if strict_discuss:
            readiness = business_readiness.check(result.pop("readiness"), context)
            result["questions"] = readiness["questions"]
            result["source_blocker"] = readiness["source_blocker"]
        with connect() as c:
            p = c.execute("SELECT * FROM studio_projects WHERE id=%s FOR UPDATE", (job["project_id"],)).fetchone()
            current = c.execute("SELECT * FROM studio_jobs WHERE id=%s FOR UPDATE", (job_id,)).fetchone()
            if current["status"] != running:
                return
            if p["current_version"] != job["base_version"]:
                raise RuntimeError("대화 중 확인본이 변경되었습니다. 다시 말씀해 주세요.")
            c.execute("UPDATE studio_projects SET conversation_brief=%s,updated_at=now() WHERE id=%s",
                      (Jsonb(result["brief"]), p["id"]))
            c.execute("UPDATE studio_jobs SET status='completed',stage='done',partial=%s,usage=%s,updated_at=now() WHERE id=%s",
                      (Jsonb({**partial, "discussion": result}), Jsonb(usage + [tokens]), job_id))
            # Preserve the question and choices in history for the next dialogue turn.
            content = result["reply"]
            for question in result.get("questions", []):
                content += "\n\n" + question["title"]
                if question.get("description"):
                    content += "\n" + question["description"]
                content += "\n" + " / ".join(question["options"])
            c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)", (p["id"], content))
            draft_prefetch.enqueue(c, p["id"], {**job, "partial": {**partial, "discussion": result}})
        return
    if job["stage"] == "questions":
        result, tokens = generate("questions", context, job)
        with connect() as c:
            updated = c.execute(
                "UPDATE studio_jobs SET status='awaiting_answers',stage='prd',questions=%s,usage=%s,updated_at=now() "
                "WHERE id=%s AND status=%s RETURNING id",
                (Jsonb(result["questions"]), Jsonb(usage + [tokens]), job_id, running),
            ).fetchone()
            if updated:
                c.execute(
                    "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)",
                    (
                        job["project_id"],
                        "제품의 방향을 맞추기 위해 몇 가지만 확인할게요.",
                    ),
                )
        return
    def structural_repair(value):
        catalog = None
        if value.get("native_ui"):
            with connect() as c:
                catalog = native_ui.catalog_for(c, value["native_ui"])
        value, notes = draft_structure.repair_structure(normalize_checkboxes(value),catalog)
        if partial.get("checklist_token"):
            value, date_notes = simulation_recovery.repair_date_cases(value)
            notes += date_notes
        return value, notes

    draft_state = {"shown": False}

    def show_draft():
        """Deferred post-processing: a business draft job stores its proposal as soon as prd..wireframes exist and stays
        running; implementation, experience, semantic review and repair then replace the candidate in the same row
        (final transaction below). Approval, edits and review stay blocked by the running job until then. Called again
        before each post-processing call (post_generate), so a prefetch taken over after wireframes shows its draft at
        the next checkpoint; a no-op once shown or while the job is still a prefetch."""
        if draft_state["shown"]:
            return
        with connect() as c:
            if (c.execute("SELECT status FROM studio_jobs WHERE id=%s", (job_id,)).fetchone() or {}).get("status") != user_running:
                return
        candidate = copy.deepcopy({"prd": partial["prd"], **partial["features"], "flow": partial["flow"], **partial["wireframes"]})
        if original_grids:
            mes_grid_preview.preserve_headers(candidate["screens"], original_grids)
        business_readiness.verify_screens(candidate["screens"], context["screen_decisions"])
        if basis:
            candidate["source_context"] = basis
            if revision.get("native_ui"):
                candidate["native_ui"] = revision["native_ui"]
        if revision.get("design_profile"):
            candidate["design_profile"] = revision["design_profile"]
        if context.get("documents"):
            candidate["document_sources"] = copy.deepcopy(context["documents"])
        candidate, _ = structural_repair(candidate)
        with connect() as c:
            p = c.execute("SELECT * FROM studio_projects WHERE id=%s FOR UPDATE", (job["project_id"],)).fetchone()
            current = c.execute("SELECT status FROM studio_jobs WHERE id=%s FOR UPDATE", (job_id,)).fetchone()
            # A prefetch (no proposal) or a cancelled job shows nothing; a draft already shown or another pending
            # proposal is left to the final transaction.
            if not current or current["status"] != user_running or p["current_version"] != job["base_version"]:
                return
            draft_state["shown"] = True
            if c.execute("SELECT 1 FROM studio_proposals WHERE project_id=%s AND status='pending'", (p["id"],)).fetchone():
                return
            confirmed = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s",
                                  (p["id"], p["current_version"])).fetchone()["snapshot"]
            issues, diff = review(confirmed, candidate)
            issues += attachments.snapshot_issues(c, p["id"], candidate)
            c.execute("INSERT INTO studio_proposals(id,project_id,job_id,base_version,candidate,summary,issues,diff) "
                      "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(job_id) DO NOTHING",
                      (uuid.uuid4(), p["id"], job_id, job["base_version"], Jsonb(candidate), "기획 초안 작성",
                       Jsonb(issues), Jsonb(diff)))
        log.info("draft_shown job=%s project=%s calls=%s", job_id, job["project_id"], len(usage))

    deferred = job["kind"] == "generate" and strict_draft and enhanced

    def post_generate(stage, stage_context, model_job):
        if not (deferred and "wireframes" in partial and stage in {"implementation", "experience", "semantic_review", "repair"}):
            return generate(stage, stage_context, model_job)
        show_draft()
        if draft_state["shown"]:
            return generate(stage, stage_context, model_job)
        # Still a prefetch: the user may take it over during this call (repair alone takes ~30 s). The call runs on
        # another thread (it only reads its arguments) while this thread shows the draft once that happens.
        call = _SHOW_WAIT.submit(generate, stage, stage_context, model_job)
        while True:
            try:
                return call.result(timeout=SHOW_POLL_SECONDS)
            except FutureTimeout:
                show_draft()
    structural_notes = []
    if job["kind"] in {"revise", "repair"}:
        if explicit_revision:
            revision_context = {key: context[key] for key in (
                "idea", "conversation_brief", "request", "snapshot", "target_id", "design_profile", "source_context", "repository_ui", "documents", "native_ui"
            ) if key in context}
            revision_context["request_message_id"] = str(partial["history_cutoff"])
            # applied: the user's review/apply round; rounds: such rounds in this draft line, this one included.
            applied = job["request"].startswith(checklist_evidence.APPLY_PREFIX)
            rounds = ((proposal["review_answers"].get(draft_checklist.APPLY_ROUNDS) or {}).get("count", 0) + applied
                      if partial.get("checklist_token") else 0)
            if partial.get("checklist_token"):
                plan = proposal["review_answers"].get(draft_checklist.PLAN_KEY, {})
                revision_context["review_answers"] = (draft_checklist.current_fixes(proposal) + plan.get("legacy_answers", [])
                    if partial.get("business_correction") else draft_checklist.revision_answers(proposal))
                has_saved_answers = any(a["answer"] != draft_checklist.VALIDATE_RULE for a in revision_context["review_answers"])
                if partial.get("revalidate"):
                    revision_context["user_requests"] = [
                        message["content"] for message in context["history"] if message["role"] == "user"
                    ]
                    revision_context["validation_findings"] = [
                        i for i in proposal["issues"] if i["severity"] == "blocking"
                    ]
                    answers = list(revision_context["review_answers"])
                    seen = {(a["target"], a["question"]) for a in answers}
                    missing_scenarios = draft_checklist.missing_scenario_targets(proposal)
                    for issue in proposal["issues"]:
                        if (issue["severity"] == "blocking" and (issue["target"], issue["message"]) not in seen
                                and not draft_checklist.scenario_repair_issue(issue["target"], issue["message"], missing_scenarios)):
                            answers.append({"target": issue["target"], "question": issue["message"],
                                "answer": "기존에 정한 업무 기준에 맞춰 검증한다. 결정이 필요한 사항은 질문으로 남긴다."})
                    revision_context["review_answers"] = answers
            original_planning = revision.get("planning")
            repaired_policy_evidence = set()
            recovered_evidence = {}
            if original_planning and partial.get("checklist_token"):
                policy_messages = pipeline.messages_for(job)
                with connect() as c:
                    recovered_evidence = checklist_evidence.saved_answers(c, job, proposal, policy_messages)
                    revision_context["saved_review_answers"] = checklist_evidence.saved_decisions(c, job, proposal, policy_messages)
                if recovered_evidence and partial.get("revalidate") and not has_saved_answers:
                    fixed, structural_notes = structural_repair(revision)
                    fixed = copy.deepcopy(fixed)
                    repaired_policy_evidence = checklist_evidence.restore(fixed["planning"]["policies"],
                                                                         recovered_evidence,policy_messages)
                    if repaired_policy_evidence:
                        structural_notes.append("저장한 답변을 확정 업무 기준에 다시 연결")



            def check_revision(result):
                missing = missing_draft_parts(revision, result)
                if missing:
                    raise pipeline.MissingDraftPartsError(missing)
                if not original_planning or result.get("planning") in (None, original_planning):
                    return
                policies = result["planning"]["policies"]
                missing = {p["id"] for p in original_planning["policies"]} - {p["id"] for p in policies}
                if missing:
                    raise pipeline.MissingPoliciesError(sorted(missing))
                if recovered_evidence:
                    repaired_policy_evidence.update(checklist_evidence.restore(policies, recovered_evidence, policy_messages,
                                                                               current_message=revision_context["request_message_id"]))
                removed = validate_evidence(policies, pipeline.messages_for(job), basis, original_planning["policies"], context.get("documents"))
                if removed:
                    partial.setdefault("policy_evidence_removed", {})["revise"] = removed

            if partial.get("revalidate") and not has_saved_answers and not structural_notes:
                fixed, structural_notes = structural_repair(revision)
            direct = None
            if (partial.get("checklist_token") and not partial.get("business_correction") and not partial.get("revalidate")
                    and not partial.get("direct_rejected")):
                direct = draft_checklist.direct_answers(proposal, revision_context["request_message_id"])
            if direct is not None:
                # An answer that leaves a new blocking error (e.g. a confirmed policy without a trace) needs the model;
                # a missing acceptance scenario is added below (repair_missing_scenarios) as on the model path.
                known = {(i["target"], i["message"]) for i in review(revision, revision)[0] if i["severity"] == "blocking"}
                if any(i["severity"] == "blocking" and (i["target"], i["message"]) not in known
                       and i["message"] != MISSING_SCENARIO for i in review(revision, direct)[0]):
                    direct = None
            if structural_notes and (not partial.get("revalidate") or not any(
                issue["severity"] == "blocking" for issue in review(revision, fixed)[0]
            )):
                candidate = fixed
            elif (partial.get("business_correction") and plan.get("repair_simulation")
                    and not revision_context["review_answers"]):
                candidate = copy.deepcopy(revision)
            elif partial.get("revalidate") and not revision_context["review_answers"]:
                candidate = copy.deepcopy(revision)
            elif (partial.get("business_correction") and plan.get("text_edits")
                    and len(plan["text_edits"]) == len(revision_context["review_answers"])):
                from .business_review import apply_text_edits
                candidate = apply_text_edits(revision, plan["text_edits"])
            elif direct is not None:
                check_revision(direct)
                candidate = direct
                log.info("checklist_direct_apply job=%s answers=%s", job_id, len(revision_context["review_answers"]))
            else:
                candidate = copy.deepcopy(pipeline.call_revision(revision_context, job, partial, usage, persist, generate, check_revision))
            if pack and candidate.get("implementation") == revision_context["snapshot"].get("implementation"):
                candidate["implementation"] = revision["implementation"]
            if not original_planning:
                candidate.pop("planning", None)
            elif candidate.get("planning") is None:
                candidate["planning"] = original_planning
        elif enhanced:
            candidate = pipeline.call(job["kind"], context, job, partial, usage, persist, generate)
            candidate = copy.deepcopy(candidate)
        else:
            candidate, tokens = generate(job["kind"], context, job)
            usage += [tokens]
        if job["kind"] == "repair":
            candidate = restore_dropped(revision, candidate, job_id)
    else:
        for stage in (STAGES if enhanced else STAGES[STAGES.index(job["stage"]) :]):
            if stage == "implementation" and deferred:
                show_draft()
            if checking and (stage == "implementation" or checking.done()) and not take_check():
                return
            if stage == "implementation" and checked_policies and not pipeline.apply_check(job, context, checked_policies):
                return
            if stage == "validation" or (stage == "implementation" and not basis):
                break
            with connect() as c:
                state = c.execute(
                    "SELECT status FROM studio_jobs WHERE id=%s", (job_id,)
                ).fetchone()
            if not state or state["status"] == "cancelled":
                return
            stage_context = context
            if stage == "implementation":
                # Decided before the stage's model call: a checkpointed result the model wrote without a pack never
                # gains one.
                if pack is None and "implementation_evidence" not in partial and stage not in partial:
                    # Stored either way (None: no pack) before the first implementation call, so a restart with
                    # another flag value cannot change what this stage's model sees.
                    if stage_evidence.enabled(project["code_consent_scope"]):
                        pack = implementation_pack(project, partial, basis)
                    else:
                        partial["implementation_evidence"] = None
                    if not persist(job_id, partial=partial):
                        return
                if pack and stage_evidence.allowed(project["code_consent_scope"]):
                    # Checked against the pinned code right before it reaches the model (DamagedPack otherwise).
                    stage_evidence.implementation({"source_context": basis, "implementation_evidence": pack},
                                                  code_snapshot(project))
                    stage_context = {**context, "source_context": stage_evidence.merge(basis, pack)}
            if parallel and stage == "implementation":
                # The IT-only plan (the business review hides it; experience does not read it) runs beside experience
                # and joins the candidate before the checks and semantic review (implementing() below).
                model_context = copy.deepcopy({**stage_context, "generated": {key: partial[key] for key in STAGES if key in partial}})
                implementing = pipeline.in_background(partial, usage, lambda private, calls: pipeline.call(
                    "implementation", model_context, job, private, calls, lambda *args, **values: True, generate), ("implementation",))
            elif enhanced:
                result = pipeline.call(stage, {**stage_context, "generated": {key: partial[key] for key in STAGES if key in partial}}, job, partial, usage, persist, post_generate)
            else:
                generated = {k: v for k, v in partial.items() if k != "implementation_evidence"}
                result, tokens = generate(stage, {**stage_context, "generated": generated}, job)
                partial[stage] = result
                usage += [tokens]
            if not persist(
                job_id,
                stage=STAGES[STAGES.index(stage) + 1],
                partial=partial,
                usage=usage,
            ):
                return
        candidate = {
            "prd": partial["prd"],
            **partial["features"],
            "flow": partial["flow"],
            **partial["wireframes"],
        }
        if basis and not implementing:
            candidate["implementation"] = partial["implementation"]
    preview_expected, preview_paths = [], {}
    if explicit_revision:
        preview_paths = {screen["id"]: screen["path"] for screen in context.get("native_ui", {}).get("screens", [])}
        preview_expected = revision_preview.expectations(
            candidate.pop("preview_expectations", []), revision, job["request"],
            revision_context.get("review_answers", []), context["target_id"], preview_paths,
            revision_preview.edited_expectations(revision, candidate),
        )
        revision_preview.connect_controls(revision, candidate, preview_expected, context.get("native_ui", {}).get("screens", []))
    if not strict_draft and revision.get("native_ui"):
        preview_paths = align_grid_headers(project, revision, candidate, preview_expected)
    if strict_draft:
        if original_grids:
            mes_grid_preview.preserve_headers(candidate["screens"], original_grids)
        business_readiness.verify_screens(candidate["screens"], context["screen_decisions"])
    if basis:
        candidate["source_context"] = basis
        if pack:
            candidate["implementation_evidence"] = pack
        if revision.get("native_ui"):
            candidate["native_ui"] = revision["native_ui"]
        else:
            candidate = bind_repository_ui(candidate, context.get("repository_ui", {}), revision)
    if revision.get("design_profile"):
        candidate["design_profile"] = revision["design_profile"]
    if enhanced:
        candidate = pipeline.enrich(candidate, context, job, persist, post_generate)
    if implementing:
        candidate["implementation"] = implementing()
        if not persist(job_id, partial=partial, usage=usage):
            return
    if context.get("documents"):
        candidate["document_sources"] = copy.deepcopy(context["documents"])
    def align_native_inputs(value):
        if strict_draft or not value.get("native_ui"):
            return value
        from . import screen_review
        with connect() as c:
            catalog = native_ui.catalog_for(c, value["native_ui"])
        edits = screen_review.optional_field_edits(value, catalog)
        return business_review.apply_text_edits(value, edits) if edits else value

    def prune_evidence(value):
        """Model-made evidence ids the code snapshot does not have leave the implementation plan (source_review)."""
        if not basis or not value.get("implementation"):
            return value
        plan = prune_unknown_evidence(value["implementation"], stage_evidence.merge(basis, pack)["evidence"])
        return value if plan == value["implementation"] else {**value, "implementation": plan}

    def downgrade_simulation(value, found):
        """A parallel draft whose blocking checks are all in its mock QA simulation: affected scenarios become real-screen
        checks (simulation_recovery.downgrade_broken_simulation) instead of a model repair that often leaves them."""
        if not parallel or not any(i["severity"] == "blocking" for i in found):
            return value, found, []
        result, notes = simulation_recovery.downgrade_broken_simulation(value, found, lambda x: review(revision, x)[0])
        if not notes:
            return value, found, []
        log.info("draft_simulation_downgraded job=%s scenarios=%s", job_id, sum(
            a != b for a, b in zip(value["planning"]["scenarios"], result["planning"]["scenarios"])))
        return result, review(revision, result)[0], notes

    if explicit_revision and proposal and partial.get("checklist_token") and candidate.get("planning"):
        candidate = pipeline.repair_missing_scenarios(candidate, job, persist, generate)
    candidate = prune_evidence(candidate)
    candidate, notes = structural_repair(candidate)
    candidate, simulation_notes = simulation_recovery.repair(align_native_inputs(candidate))
    simulation_notes = structural_notes + notes + simulation_notes
    preview_omissions = revision_preview.omissions(revision, candidate, preview_expected, preview_paths)
    issues, diff = review(revision, candidate)
    semantic = {"issues": [], "conflicts": []}
    answers_allowed = job["prompt_version"] not in ASSUMPTION_DRAFT_VERSIONS
    if explicit_revision and not diff and not preview_omissions and not partial.get("revalidate"):
        if partial.get("business_correction"):
            # The automatic correction of review preparation (main.start_validation) found nothing to change: not an
            # error for the planner. The draft, its answers and stored review plan stay as they are (prepare_review then
            # returns ready without a new plan or correction); the job ends as a finished correction does (waiting_review).
            with connect() as c:
                c.execute("UPDATE studio_jobs SET status='waiting_review',stage='done',usage=%s,updated_at=now() "
                          "WHERE id=%s AND status=ANY(%s)", (Jsonb(usage), job_id, [running, user_running]))
            log.info("business_correction_unchanged job=%s calls=%s", job_id, len(usage))
            return
        raise RuntimeError("수정안에 변경된 내용이 없습니다. 바꿀 내용을 다시 확인해 주세요.")
    candidate, issues, notes = downgrade_simulation(candidate, issues)
    simulation_notes += notes
    checks_block = any(i["severity"] == "blocking" for i in issues)
    if enhanced:
        semantic = pipeline.evaluate(candidate, context, job, persist, post_generate, "semantic_initial")
        if semantic["conflicts"] and answers_allowed:
            pipeline.wait(job, partial, usage, semantic["conflicts"])
            return
        issues += semantic["issues"]
    dropped = []
    needs_repair = not explicit_revision and (semantic["conflicts"] or any(i["severity"] == "blocking" for i in issues))
    if needs_repair and parallel and not semantic["conflicts"] and not checks_block:
        # Only the semantic review's findings: no repair, experience rerun or second review. The findings stay in
        # issues for the business review (question cards, or IT check notes at approval; business_review.build).
        needs_repair = False
        partial["semantic_left_for_review"] = True
        log.info("draft_repair_skipped job=%s findings=%s", job_id, len(semantic["issues"]))
    if needs_repair:
        repair_context = {**context, "snapshot": stage_evidence.without_pack({k: v for k, v in candidate.items() if k not in {"source_context", "design_profile", "planning"}}, pack), "issues": issues}
        if semantic["conflicts"]:
            repair_context["semantic_conflicts"] = semantic["conflicts"]
        if enhanced:
            repaired = pipeline.call("repair", repair_context, job, partial, usage, persist, post_generate, "repair_result")
            repaired = copy.deepcopy(repaired)
        else:
            repaired, tokens = generate("repair", repair_context, job)
            usage += [tokens]
        repaired = restore_dropped(candidate, repaired, job_id)
        dropped = dropped_ids(candidate, repaired)
    if dropped:  # an automatic repair fixes links; it may not delete planning items
        log.info("repair_discarded job=%s dropped=%s", job_id, ",".join(dropped[:20]))
    elif needs_repair:
        previous_experience = {key: copy.deepcopy(candidate["planning"][key]) for key in ("traces", "scenarios", "simulation") if key in candidate.get("planning", {})}
        if basis:
            repaired["source_context"] = basis
            if pack:
                repaired["implementation_evidence"] = pack
            if revision.get("native_ui"):
                repaired["native_ui"] = revision["native_ui"]
            else:
                repaired = bind_repository_ui(repaired, context.get("repository_ui", {}), revision)
        if revision.get("design_profile"):
            repaired["design_profile"] = revision["design_profile"]
        candidate = prune_evidence(repaired)
        if enhanced:
            candidate = pipeline.enrich(candidate, {**context, "issues": issues, "previous_experience": previous_experience}, job, persist, post_generate, "experience_repaired")
        candidate, notes = structural_repair(candidate)
        candidate, simulation_notes = simulation_recovery.repair(align_native_inputs(candidate))
        simulation_notes = notes + simulation_notes
        issues, diff = review(revision, candidate)
        candidate, issues, notes = downgrade_simulation(candidate, issues)
        simulation_notes += notes
        if enhanced:
            semantic = pipeline.evaluate(candidate, context, job, persist, post_generate, "semantic_final")
            if semantic["conflicts"] and answers_allowed:
                pipeline.wait(job, partial, usage, semantic["conflicts"])
                return
            issues += semantic["issues"]
    if explicit_revision and proposal and revision.get("planning"):
        with connect() as c:
            previous = (pipeline.saved_semantic_issues(c, proposal) if proposal["job_id"] else
                        [i for i in proposal["issues"] if i["target"] == "planning-semantic"])
        if partial.get("checklist_token"):
            answers = revision_context["review_answers"]
            context_for_review = {**context, "planning_policies": candidate["planning"]["policies"],
                                  "previous_findings": previous, "review_answers": answers,
                                  "saved_review_answers": revision_context.get("saved_review_answers", [])}
            remaining = [i for i in previous if not checklist_evidence.provenance_issue(i, repaired_policy_evidence)]
            date_repaired, date_notes = simulation_recovery.repair_date_cases(revision)
            date_remaining = pipeline.semantic_issues(candidate, remaining)
            if (partial.get("revalidate") and date_notes and candidate == date_repaired
                    and date_remaining != remaining and not any(i["severity"] == "blocking" for i in date_remaining)):
                semantic["issues"] = date_remaining
            elif partial.get("revalidate") and repaired_policy_evidence and not has_saved_answers and not any(
                    i["severity"] == "blocking" for i in remaining):
                semantic["issues"] = remaining
            else:
                if recovered_evidence:
                    context_for_review["saved_policy_answers"] = recovered_evidence
                scope = pipeline.review_scope(revision, candidate) if applied else None
                if applied and scope is None and all(a["target"] == "prd" for a in answers):
                    # Only PRD text took the answers: no policy or feature to review again, the previous findings stand.
                    semantic["issues"] = draft_revision.unchanged_issues(remaining, revision, candidate, diff)
                else:
                    if scope:
                        context_for_review["review_scope"] = scope
                    result = pipeline.evaluate(candidate, context_for_review, job, persist, generate, "checklist_semantic")
                    known = {(i["target"], i["message"]) for i in previous}
                    if direct is not None and any(i["severity"] == "blocking" and (i["target"], i["message"]) not in known
                                                  for i in pipeline.checklist_findings(result)):
                        # The draft around a directly written answer needs the model's rewrite: redo this job on the
                        # revision path, without the checkpoints made for the direct candidate.
                        for key in ("checklist_semantic", "checklist_scenarios", "checklist_scenario_features"):
                            partial.pop(key, None)
                        partial["direct_rejected"] = True
                        log.info("checklist_direct_rejected job=%s", job_id)
                        if persist(job_id, partial=partial, usage=usage):
                            _process(job_id)
                        return
                    if rounds > pipeline.REPEAT_APPLY_LIMIT:
                        result = pipeline.defer_new_findings(result, previous, candidate)
                        partial["checklist_semantic"] = pipeline.defer_new_findings(partial["checklist_semantic"], previous, candidate)
                    semantic["issues"] = [i for i in pipeline.checklist_findings(result)
                                          if not checklist_evidence.provenance_issue(i, repaired_policy_evidence)]
        else:
            semantic["issues"] = draft_revision.unchanged_issues(previous, revision, candidate, diff)
        issues += semantic["issues"]
    if enhanced and not answers_allowed:
        for conflict in semantic["conflicts"]:
            finding = {"severity": "blocking", "target": "planning-semantic",
                       "message": conflict["title"] + " · " + conflict["reason"]}
            if finding not in semantic["issues"]:
                semantic["issues"].append(finding)
                issues.append(finding)
    if strict_draft:
        if original_grids:
            mes_grid_preview.preserve_headers(candidate["screens"], original_grids)
        business_readiness.verify_screens(candidate["screens"], context["screen_decisions"])
    if enhanced or (explicit_revision and candidate.get("planning")):
        partial["semantic_validation"] = {"candidate_hash": digest(candidate), "issues": semantic["issues"]}
        if not persist(job_id, partial=partial, usage=usage):
            return
    review_draft = review_plan = None
    if parallel:
        draft_answers = {}
        if simulation_notes:
            draft_answers["_simulation_repairs"] = {"notes": simulation_notes}
        if preview_omissions:
            draft_answers["_preview_omissions"] = {"items": preview_omissions}
        review_draft, review_plan = prepared_review(job, user_running, project, revision, candidate, semantic["issues"], draft_answers)
    blocked = any(issue["severity"] == "blocking" for issue in issues)
    summary = "기획 초안 작성" if job["kind"] == "generate" else "기획 연결 오류 정리" if job["kind"] == "repair" else job["request"][:160]
    if partial.get("checklist_token"):
        summary = "검토 답변 일괄 반영"
    with connect() as c:
        p = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s FOR UPDATE", (job["project_id"],)
        ).fetchone()
        current = c.execute(
            "SELECT * FROM studio_jobs WHERE id=%s FOR UPDATE", (job_id,)
        ).fetchone()
        if not current or current["status"] not in {running, user_running}:
            return
        if p["current_version"] != job["base_version"]:
            raise RuntimeError("생성 중 기준 버전이 변경되었습니다.")
        pending = c.execute("SELECT id,job_id FROM studio_proposals WHERE project_id=%s AND status='pending'", (p["id"],)).fetchone()
        shown = pending if pending and str(pending["job_id"]) == str(job_id) else None  # show_draft stored it
        if job["base_proposal_id"] and (not pending or pending["id"] != job["base_proposal_id"]):
            raise RuntimeError("생성 중 초안이 변경되었습니다. 현재 초안에서 다시 시작해 주세요.")
        if pending and not shown and pending["id"] != job["base_proposal_id"]:
            raise RuntimeError("새 초안이 이미 있습니다. 현재 초안에서 다시 시작해 주세요.")
        if current["status"] == "prefetch_running":
            # Every model result is in partial: the user's job that adopts it finishes without a model call.
            c.execute("UPDATE studio_jobs SET status='prefetch_ready',stage='done',partial=%s,usage=%s,updated_at=now() WHERE id=%s",
                      (Jsonb(partial), Jsonb(usage), job_id))
            log.info("draft_prefetch_ready job=%s project=%s calls=%s", job_id, p["id"], len(usage))
            return
        confirmed = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s", (p["id"], p["current_version"])).fetchone()["snapshot"]
        # Approval always compares against the confirmed revision, even when editing a draft.
        issues, diff = review(confirmed, candidate)
        issues += attachments.snapshot_issues(c, p["id"], candidate)
        if enhanced or explicit_revision:
            issues += semantic["issues"]
        if not shown:
            c.execute("UPDATE studio_proposals SET status='superseded' WHERE project_id=%s AND status='pending'", (p["id"],))
        answers, review_changes = {}, []
        if partial.get("checklist_token"):
            answers = draft_checklist.carry_answers(proposal, candidate, issues, diff,
                                                 preserve_queued=bool(partial.get("business_correction")))
            answers[draft_checklist.APPLY_ROUNDS] = {"count": rounds}
            # Plan carried only if this revision answered questions and raised none (draft_checklist.carry_plan).
            carried = draft_checklist.carry_plan(proposal, {"candidate": candidate, "issues": issues, "diff": diff,
                                                            "review_answers": answers})
            if carried:
                answers[draft_checklist.PLAN_KEY] = carried
            _, review_changes = review(revision, candidate)
        if simulation_notes:
            answers["_simulation_repairs"] = {"notes": simulation_notes}
        if preview_omissions:
            answers["_preview_omissions"] = {"items": preview_omissions}
        if shown:  # the shown draft becomes the checked one; nothing could change the row while the job ran
            c.execute("UPDATE studio_proposals SET candidate=%s,summary=%s,issues=%s,diff=%s,review_answers=%s,review_changes=%s WHERE id=%s",
                      (Jsonb(candidate), summary, Jsonb(issues), Jsonb(diff), Jsonb(answers), Jsonb(review_changes), shown["id"]))
        else:
            c.execute(
                "INSERT INTO studio_proposals(id,project_id,job_id,base_version,candidate,summary,issues,diff,review_answers,review_changes) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(job_id) DO NOTHING",
                (
                    uuid.uuid4(),
                    p["id"],
                    job_id,
                    job["base_version"],
                    Jsonb(candidate),
                    summary,
                    Jsonb(issues),
                    Jsonb(diff), Jsonb(answers), Jsonb(review_changes),
                ),
            )
        c.execute(
            "UPDATE studio_jobs SET status='waiting_review',stage='done',usage=%s,updated_at=now() WHERE id=%s",
            (Jsonb(usage), job_id),
        )
        c.execute(
            "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)",
            (
                p["id"],
                "요청한 수정안을 준비했어요. 내용 확인에서 변경 사항을 확인해 주세요."
                if explicit_revision
                else "초안을 준비했어요. 내용 확인에서 정리가 필요한 항목과 해결 방법을 확인해 주세요."
                if blocked
                else "기획 내용·기능 상세·업무 흐름·화면 시안을 준비했어요. 내용 확인에서 초안을 확인해 주세요.",
            ),
        )
        if review_plan:
            store_review_plan(c, p, job_id, review_draft, review_plan)
    log.info("planning_job_finished job=%s project=%s kind=%s calls=%s deferred=%s", job_id, job["project_id"], job["kind"], len(usage), bool(shown))


def prepared_review(job, status, project, revision, candidate, semantic_issues, answers):
    """The business review plan of a business draft (main.prepare_review's model part), built while the job still holds
    the draft so prepare_review is not needed when it opens. Returns (the proposal row the final transaction is expected
    to store, the plan), or (None, None) for a prefetch, a draft that needs no preparation, or a failure other than the
    model's (main.build_review_plan falls back on those): the planner's prepare call then works as before."""
    from .main import build_review_plan, needs_business_review, review_basis
    try:
        with connect() as c:
            if (c.execute("SELECT status FROM studio_jobs WHERE id=%s", (job["id"],)).fetchone() or {}).get("status") != status:
                return None, None
            issues, diff = review(revision, candidate)
            issues += attachments.snapshot_issues(c, project["id"], candidate) + semantic_issues
            row = {"job_id": job["id"], "base_version": job["base_version"], "candidate": candidate, "issues": issues,
                   "diff": diff, "review_answers": copy.deepcopy(answers)}
            pipeline.refresh_proposal_issues(c, row)
            if not needs_business_review(row):
                return None, None
            rules, _ = review_basis(c, project, row)
        return row, build_review_plan(row, rules)
    except Exception as exc:
        log.warning("review_plan_skipped job=%s type=%s", job["id"], type(exc).__name__)
        return None, None


def store_review_plan(c, p, job_id, row, plan):
    """In the final transaction, after the job left IN_PROGRESS: saves prepared_review's plan as prepare_review does
    (main.save_review_plan) if the stored draft is the one it read and has no plan yet. Any failure saves nothing."""
    from .main import save_review_plan
    try:
        with c.transaction():
            current = c.execute("SELECT * FROM studio_proposals WHERE job_id=%s AND status='pending'", (job_id,)).fetchone()
            if not current:
                return
            pipeline.refresh_proposal_issues(c, current)
            if business_review.PLAN_KEY in current["review_answers"] or any(
                    digest(current[key]) != digest(row[key]) for key in ("candidate", "issues", "review_answers")):
                log.info("review_plan_stale job=%s", job_id)
                return
            save_review_plan(c, p, {**row, "id": current["id"]}, plan, None)
        log.info("review_plan_stored job=%s", job_id)
    except Exception as exc:
        log.warning("review_plan_not_stored job=%s type=%s", job_id, type(exc).__name__)


def align_grid_headers(project, before, candidate, expected):
    """Connect and align production plan grids against the pinned catalog and source."""
    from . import mes_grid_preview
    with connect() as c:
        try:
            catalog = native_ui.catalog_for(c, before["native_ui"])
        except ValueError:
            return {}
    paths = {screen["id"]: screen["path"] for screen in catalog["screens"]}
    requested = {item["screen_id"] for item in expected if item["kind"] == "column"}
    targets = [screen for screen in candidate["screens"]
               if paths.get(screen.get("source_screen_id")) in mes_grid_preview.PLAN_GRIDS
               and (screen.get("grid_preview_block_id") or screen["id"] in requested)]
    code = code_snapshot(project) if targets else None
    headers = mes_grid_preview.original_headers((code["analysis"] or {}).get("files", {})) if code else None
    if headers:
        revision_preview.restore_grids(before, candidate, expected, paths, headers)
        mes_grid_preview.align_headers(targets, {screen["source_screen_id"]: headers for screen in targets})
    return paths


def code_snapshot(project):
    """A project's pinned snapshot is ready, so after the first read its analysis comes from the process cache."""
    analysis = cached_analysis(project["code_snapshot_id"])
    if analysis is not None:
        return {"id": project["code_snapshot_id"], "analysis": analysis}
    with connect() as c:
        row = c.execute("SELECT id, status, analysis FROM studio_code_snapshots WHERE id=%s",
                        (project["code_snapshot_id"],)).fetchone()
    if not row:
        return None
    keep_analysis(row)
    return {"id": row["id"], "analysis": row["analysis"]}


def implementation_pack(project, partial, basis):
    """Build the implementation plan's pack from this job's features and flow and checkpoint it in partial."""
    code = code_snapshot(project)
    draft = {"requirements": partial["features"]["requirements"], "features": partial["features"]["features"],
             "flow": partial["flow"]}
    partial["implementation_evidence"] = stage_evidence.implementation_pack(connect, code, draft, basis)
    return partial["implementation_evidence"]


def _process_api_specs():
    with connect() as c:
        specs = c.execute(
            "SELECT project_id,version FROM studio_api_specs WHERE status IN ('queued','running') ORDER BY created_at LIMIT 20"
        ).fetchall()
    for spec in specs:
        try:
            process_api_spec(spec["project_id"], spec["version"])
        except Exception as exc:
            log.error("API spec interrupted; will resume: %s/%s type=%s", spec["project_id"], spec["version"], type(exc).__name__)


def _process_starts():
    from .main import process_start
    with connect() as c:
        starts = c.execute(
            "SELECT id FROM studio_project_starts WHERE status IN ('queued','running') ORDER BY created_at LIMIT 20"
        ).fetchall()
    for start in starts:
        try:
            process_start(start["id"])
        except Exception as exc:
            log.error("Project start interrupted; will resume: %s type=%s", start["id"], type(exc).__name__)


# An empty round is one indexed SELECT on a pooled connection; a waiting user gains up to a second per start.
START_POLL_SECONDS = 0.25


def _start_loop():
    """Conversation starts in their own thread, so a waiting user never queues behind a long planning job."""
    while True:
        try:
            _process_starts()
        except Exception as exc:  # keep the thread alive; the next round retries
            log.error("Project start loop error type=%s", type(exc).__name__)
        time.sleep(START_POLL_SECONDS)


def ready_jobs(c):
    """User jobs first; prefetch drafts (draft_prefetch.py) only after them and only while DRAFT_PREFETCH is on."""
    prefetch = job_queue.PREFETCH if settings().draft_prefetch else []
    return c.execute(
        "SELECT id FROM studio_jobs WHERE status=ANY(%s) AND prompt_version=ANY(%s) "
        "ORDER BY status=ANY(%s),created_at LIMIT 20",
        ([*job_queue.POLLABLE, *prefetch], sorted(SUPPORTED_PROMPT_VERSIONS), prefetch),
    ).fetchall()


def main():
    from .role_reviews import process_review, ready_reviews
    logging.basicConfig(level=logging.INFO)
    if settings().should_migrate:
        initialize()
    job_queue.require_schema()
    open_pool(WORKER_POOL)
    threading.Thread(target=_start_loop, name="project-starts", daemon=True).start()
    while True:
        with connect() as c:
            analyses = c.execute(
                "SELECT id FROM studio_code_snapshots WHERE status IN ('queued','running') ORDER BY created_at LIMIT 5"
            ).fetchall()
        for analysis in analyses:
            try:
                process_analysis(analysis["id"])
            except Exception:
                log.error("Source analysis interrupted; will resume: %s", analysis["id"])
        with connect() as c:
            jobs = ready_jobs(c)
        for job in jobs:
            process(job["id"])
        with connect() as c:
            reviews = ready_reviews(c)
        for report in reviews:
            try:
                process_review(report["id"])
            except Exception:
                logging.error("Role review interrupted; will resume: %s", report["id"])
        _process_api_specs()
        time.sleep(1)


if __name__ == "__main__":
    main()
