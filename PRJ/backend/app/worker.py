from . import native_ui
import copy
import json
import logging
import time
import uuid
from psycopg.types.json import Jsonb
from . import attachments
from .generation import structured_completion
from .config import settings
from .db import connect, initialize
from .api_specs import process_api_spec
from . import draft_revision, job_queue, stage_evidence
from .generation import BUSINESS_DRAFT_VERSION, QUESTION_DISCUSSION_VERSIONS, SUPPORTED_PROMPT_VERSIONS, generate
from .question_feedback import FILENAME, reference_cases
from .review import review
from . import planning_pipeline as pipeline
from .planning import digest, validate_evidence
from .repositories import process_analysis
from .repository_ui import bind_repository_ui, extract_repository_ui

log = logging.getLogger(__name__)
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
                [*args, job_id, job_queue.POLLABLE],
            ).fetchone()
            is not None
        )


def process(job_id):
    with connect() as lease:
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
            persist(job_id, status="failed", error=message[:500])
        finally:
            lease.execute(
                "SELECT pg_advisory_unlock(hashtextextended(%s,0))", (str(job_id),)
            )


def _process(job_id):
    with connect() as c:
        job = c.execute("SELECT * FROM studio_jobs WHERE id=%s", (job_id,)).fetchone()
        if not job or job["status"] not in job_queue.POLLABLE or job["prompt_version"] not in SUPPORTED_PROMPT_VERSIONS:
            return
        project = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s", (job["project_id"],)
        ).fetchone()
        explicit_revision = job["prompt_version"] in {draft_revision.PROMPT_VERSION, "revision.v2"}
        if not explicit_revision and draft_revision.state(c, project)["has_draft"]:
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
            revision = proposal["candidate"]
    s = settings()
    if (job["provider"], job["model"], job["ai_mode"]) != (
        s.llm_provider,
        s.model,
        s.ai_mode,
    ):
        raise RuntimeError("실행 후 모델 설정이 바뀌었습니다. 새 실행을 시작해 주세요.")
    if job["code_snapshot_id"] != project["code_snapshot_id"] or (
        job["code_snapshot_id"] and str(job["code_snapshot_id"]) != revision.get("source_context", {}).get("snapshot_id")
    ):
        raise RuntimeError("실행의 코드 기준을 확인할 수 없습니다.")
    if project["current_version"] != job["base_version"]:
        raise RuntimeError(
            "기준 버전이 변경되었습니다. 현재 확정본에서 다시 시작해 주세요."
        )
    running = "running_v2" if job["status"].endswith("_v2") else "running"
    if not persist(job_id, status=running):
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
            query = project["idea"] + " " + job["request"] + " " + json.dumps(context.get("conversation_brief"), ensure_ascii=False) + " " + json.dumps(context.get("documents", []), ensure_ascii=False)[:12000]
            with connect() as c:
                partial["native_ui_context"] = native_ui.model_context(c, revision["native_ui"], query, preferred)
            if not persist(job_id, partial=partial):
                return
        if partial["native_ui_context"]["basis"] != revision["native_ui"]:
            raise RuntimeError("고정된 MES 원본 UI 입력 기준이 다릅니다.")
        context["native_ui"] = partial["native_ui_context"]
    if basis and not revision.get("native_ui") and job["kind"] in {"generate", "revise", "repair"}:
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
    if enhanced and not pipeline.prepare(job, context, persist, generate):
        return
    if job["kind"] == "discuss":
        if job["prompt_version"] in QUESTION_DISCUSSION_VERSIONS and job["ai_mode"] == "live":
            with connect() as c:
                cases = reference_cases(c, s.question_feedback_dir / FILENAME, project, job)
            if cases:
                context["question_feedback_examples"] = cases
        result, tokens = generate("discuss", context, job)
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
    if job["kind"] in {"revise", "repair"}:
        if explicit_revision:
            revision_context = {key: context[key] for key in (
                "request", "snapshot", "target_id", "design_profile", "source_context", "repository_ui", "documents", "native_ui"
            ) if key in context}
            revision_context["request_message_id"] = str(partial["history_cutoff"])
            original_planning = revision.get("planning")

            def check_revision(result):
                if not original_planning or result.get("planning") in (None, original_planning):
                    return
                policies = result["planning"]["policies"]
                if not {p["id"] for p in original_planning["policies"]} <= {p["id"] for p in policies}:
                    raise RuntimeError("이전 업무 정책이 누락되었습니다.")
                removed = validate_evidence(policies, pipeline.messages_for(job), basis, original_planning["policies"], context.get("documents"))
                if removed:
                    partial.setdefault("policy_evidence_removed", {})["revise"] = removed

            candidate = copy.deepcopy(pipeline.call("revise", revision_context, job, partial, usage, persist, generate, check=check_revision))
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
            if stage == "validation" or (stage == "implementation" and not basis):
                break
            with connect() as c:
                state = c.execute(
                    "SELECT status FROM studio_jobs WHERE id=%s", (job_id,)
                ).fetchone()
            if state["status"] == "cancelled":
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
            if enhanced:
                result = pipeline.call(stage, {**stage_context, "generated": {key: partial[key] for key in STAGES if key in partial}}, job, partial, usage, persist, generate)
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
        if basis:
            candidate["implementation"] = partial["implementation"]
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
        candidate = pipeline.enrich(candidate, context, job, persist, generate)
    if context.get("documents"):
        candidate["document_sources"] = copy.deepcopy(context["documents"])
    issues, diff = review(revision, candidate)
    semantic = {"issues": [], "conflicts": []}
    answers_allowed = job["prompt_version"] != BUSINESS_DRAFT_VERSION
    if explicit_revision and not diff:
        raise RuntimeError("수정안에 변경된 내용이 없습니다. 바꿀 내용을 다시 확인해 주세요.")
    if enhanced:
        semantic = pipeline.evaluate(candidate, context, job, persist, generate, "semantic_initial")
        if semantic["conflicts"] and answers_allowed:
            pipeline.wait(job, partial, usage, semantic["conflicts"])
            return
        issues += semantic["issues"]
    dropped = []
    needs_repair = not explicit_revision and (semantic["conflicts"] or any(i["severity"] == "blocking" for i in issues))
    if needs_repair:
        repair_context = {**context, "snapshot": stage_evidence.without_pack({k: v for k, v in candidate.items() if k not in {"source_context", "design_profile", "planning"}}, pack), "issues": issues}
        if semantic["conflicts"]:
            repair_context["semantic_conflicts"] = semantic["conflicts"]
        if enhanced:
            repaired = pipeline.call("repair", repair_context, job, partial, usage, persist, generate, "repair_result")
            repaired = copy.deepcopy(repaired)
        else:
            repaired, tokens = generate("repair", repair_context, job)
            usage += [tokens]
        repaired = restore_dropped(candidate, repaired, job_id)
        dropped = dropped_ids(candidate, repaired)
    if dropped:  # an automatic repair fixes links; it may not delete planning items
        log.info("repair_discarded job=%s dropped=%s", job_id, ",".join(dropped[:20]))
    elif needs_repair:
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
        candidate = repaired
        if enhanced:
            candidate = pipeline.enrich(candidate, {**context, "issues": issues}, job, persist, generate, "experience_repaired")
        issues, diff = review(revision, candidate)
        if enhanced:
            semantic = pipeline.evaluate(candidate, context, job, persist, generate, "semantic_final")
            if semantic["conflicts"] and answers_allowed:
                pipeline.wait(job, partial, usage, semantic["conflicts"])
                return
            issues += semantic["issues"]
    if explicit_revision and proposal and revision.get("planning"):
        with connect() as c:
            previous = (pipeline.saved_semantic_issues(c, proposal) if proposal["job_id"] else
                        [i for i in proposal["issues"] if i["target"] == "planning-semantic"])
        semantic["issues"] = draft_revision.unchanged_issues(previous, revision, candidate, diff)
        issues += semantic["issues"]
    if enhanced or (explicit_revision and candidate.get("planning")):
        partial["semantic_validation"] = {"candidate_hash": digest(candidate), "issues": semantic["issues"]}
        if not persist(job_id, partial=partial, usage=usage):
            return
    blocked = any(issue["severity"] == "blocking" for issue in issues)
    summary = "기획 초안 작성" if job["kind"] == "generate" else "기획 연결 오류 정리" if job["kind"] == "repair" else job["request"][:160]
    with connect() as c:
        p = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s FOR UPDATE", (job["project_id"],)
        ).fetchone()
        current = c.execute(
            "SELECT * FROM studio_jobs WHERE id=%s FOR UPDATE", (job_id,)
        ).fetchone()
        if current["status"] != running:
            return
        if p["current_version"] != job["base_version"]:
            raise RuntimeError("생성 중 기준 버전이 변경되었습니다.")
        pending = c.execute("SELECT id FROM studio_proposals WHERE project_id=%s AND status='pending'", (p["id"],)).fetchone()
        if job["base_proposal_id"] and (not pending or pending["id"] != job["base_proposal_id"]):
            raise RuntimeError("생성 중 초안이 변경되었습니다. 현재 초안에서 다시 시작해 주세요.")
        if pending and pending["id"] != job["base_proposal_id"]:
            raise RuntimeError("새 초안이 이미 있습니다. 현재 초안에서 다시 시작해 주세요.")
        confirmed = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s", (p["id"], p["current_version"])).fetchone()["snapshot"]
        # Approval always compares against the confirmed revision, even when editing a draft.
        issues, diff = review(confirmed, candidate)
        issues += attachments.snapshot_issues(c, p["id"], candidate)
        if enhanced or explicit_revision:
            issues += semantic["issues"]
        c.execute("UPDATE studio_proposals SET status='superseded' WHERE project_id=%s AND status='pending'", (p["id"],))
        c.execute(
            "INSERT INTO studio_proposals(id,project_id,job_id,base_version,candidate,summary,issues,diff) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(job_id) DO NOTHING",
            (
                uuid.uuid4(),
                p["id"],
                job_id,
                job["base_version"],
                Jsonb(candidate),
                summary,
                Jsonb(issues),
                Jsonb(diff),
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


def code_snapshot(project):
    with connect() as c:
        return c.execute("SELECT id, analysis FROM studio_code_snapshots WHERE id=%s",
                         (project["code_snapshot_id"],)).fetchone()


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


def ready_jobs(c):
    return c.execute(
        "SELECT id FROM studio_jobs WHERE status=ANY(%s) AND prompt_version=ANY(%s) ORDER BY created_at LIMIT 20",
        (job_queue.POLLABLE, sorted(SUPPORTED_PROMPT_VERSIONS)),
    ).fetchall()


def main():
    from .role_reviews import process_review
    logging.basicConfig(level=logging.INFO)
    if settings().should_migrate:
        initialize()
    job_queue.require_schema()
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
            reviews = c.execute("SELECT id FROM studio_reviews WHERE status IN ('queued','running') ORDER BY created_at LIMIT 20").fetchall()
        for report in reviews:
            try:
                process_review(report["id"])
            except Exception:
                logging.error("Role review interrupted; will resume: %s", report["id"])
        _process_api_specs()
        time.sleep(1)


if __name__ == "__main__":
    main()
