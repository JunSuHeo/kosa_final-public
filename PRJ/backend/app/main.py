from . import native_ui
import asyncio
from contextlib import asynccontextmanager, suppress
from typing import Annotated, Literal
from uuid import UUID, uuid4
import json
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from psycopg.types.json import Jsonb
from .auth import current_user
from .accounts import router as accounts_router
from .shared_api import router as shared_router
from .config import settings
from .ui_runtime import project_runtime
from .ui_activation import router as ui_activation_router
from .github_connection import router as github_router
from .db import connect, initialize
from .schema import Snapshot, empty_snapshot
from .review import review
from .generation import BUSINESS_DRAFT_VERSION, DISCUSSION_VERSION
from . import draft_revision, job_queue, question_feedback, stage_evidence, attachments
from .role_reviews import (
    PACK_MISMATCH, Role, ROLES, snapshot_hash, read_report, review_prompt_version,
)

from .api_specs import enqueue_on_approval
from .repositories import cached_rerank, planning_context, planning_picks, planning_vector, reranked
from .source_api import router as source_router, owned_source, ready_basis, ready_snapshot, model_consent, require_code_consent, source_fingerprint, CONSENT_SCOPE, check_confirmed_scope, published_basis, published_snapshot, require_project_source, project_source_access
from .source_review import HANDOFF, source_markdown

User = Annotated[str, Depends(current_user)]


@asynccontextmanager
async def lifespan(app):
    if settings().should_migrate:
        initialize()
    job_queue.require_schema()
    maintenance = asyncio.create_task(attachments.maintenance())
    try:
        yield
    finally:
        maintenance.cancel()
        with suppress(asyncio.CancelledError):
            await maintenance


app = FastAPI(title="H-PlanIT API", version="2.1.0", lifespan=lifespan)


app.include_router(github_router)
app.include_router(source_router)
app.include_router(ui_activation_router)
app.include_router(accounts_router)
app.include_router(shared_router)
app.include_router(attachments.router)
app.add_middleware(attachments.UploadLimit)


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProjectInput(Input):
    id: UUID = Field(default_factory=uuid4)
    idea: str = Field(default="", max_length=8000)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=3)
    title: str = Field(default="", max_length=200)
    source_id: UUID | None = None
    code_snapshot_id: UUID | None = None
    forked_from: UUID | None = None
    code_consent: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    consent_scope: str | None = None  # the scope of the preview behind code_consent
    start_mode: Literal["generate", "conversation"] = "generate"
    planning_intent: Literal["new_feature", "improve", "process"] = "improve"
    source_publication_id: UUID | None = None

    @model_validator(mode="after")
    def check_source_pair(self):
        if len(set(self.attachment_ids)) != len(self.attachment_ids):
            raise ValueError("첨부 파일이 중복되었습니다.")
        if len(self.idea.strip()) < 3 and not self.attachment_ids:
            raise ValueError("업무 설명을 세 글자 이상 입력하거나 PDF를 첨부해 주세요.")
        if (self.source_id is None) != (self.code_snapshot_id is None):
            raise ValueError("기준 프로젝트와 코드 스냅샷을 함께 지정해 주세요.")
        if not self.source_id and (self.forked_from or self.code_consent):
            raise ValueError("기준 프로젝트를 지정해 주세요.")
        if self.start_mode == "conversation" and (not self.source_id or not self.source_publication_id):
            raise ValueError("게시된 업무를 선택해 주세요.")
        if self.start_mode != "conversation" and self.source_publication_id:
            raise ValueError("업무 대화 시작 모드가 필요합니다.")
        return self


class TitleInput(Input):
    title: str = Field(min_length=1, max_length=200)


class JobInput(Input):
    id: UUID = Field(default_factory=uuid4)
    base_version: int = Field(ge=0)
    kind: Literal["generate", "revise", "discuss", "repair"] = "revise"
    request: str = Field(default="", max_length=8000)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=3)
    target_id: str | None = None
    base_proposal_id: UUID | None = None

    @model_validator(mode="after")
    def check_message(self):
        if len(set(self.attachment_ids)) != len(self.attachment_ids):
            raise ValueError("첨부 파일이 중복되었습니다.")
        if not self.request.strip() and not self.attachment_ids:
            raise ValueError("업무 설명 또는 PDF를 전달해 주세요.")
        return self


class AnswerInput(Input):
    question_round: str | None = None
    base_version: int = Field(ge=0)
    answers: dict[str, str] = Field(max_length=3)


class ManualInput(Input):
    base_version: int = Field(ge=0)
    snapshot: Snapshot
    summary: str = Field(default="문서 직접 편집", min_length=1, max_length=200)
    base_proposal_id: UUID | None = None


class DecisionInput(Input):
    expected_version: int = Field(ge=0)
    acknowledge_warnings: bool = False


def project(c, project_id, owner, lock=False):
    row = c.execute(
        "SELECT * FROM studio_projects WHERE id=%s AND owner_id=%s"
        + (" FOR UPDATE" if lock else ""),
        (project_id, owner),
    ).fetchone()
    if not row:
        raise HTTPException(404, "프로젝트를 찾을 수 없습니다.")
    return row


def check_version(p, version):
    if p["current_version"] != version:
        raise HTTPException(
            409, "확정 버전이 변경되었습니다. 현재 버전을 불러온 후 다시 시도해 주세요."
        )


def add_job(c, p, inp):
    if not inp.request.strip():
        inp = inp.model_copy(update={"request": "첨부 PDF의 업무를 기획해 주세요."})
    input_ids = [str(x) for x in inp.attachment_ids]
    old = c.execute("SELECT * FROM studio_jobs WHERE id=%s", (inp.id,)).fetchone()
    if old:
        if (
            old["project_id"],
            old["base_version"],
            old["request"],
            old["kind"],
            old["partial"].get("target_id"),
            old["base_proposal_id"],
        ) != (p["id"], inp.base_version, inp.request, inp.kind, inp.target_id, inp.base_proposal_id):
            raise HTTPException(409, "같은 실행 ID가 다른 요청에 사용되었습니다.")
        if old["partial"].get("input_attachment_ids", []) != input_ids:
            raise HTTPException(409, "같은 실행 ID가 다른 첨부에 사용되었습니다.")
        return job_queue.public_job(old)
    check_version(p, inp.base_version)
    revision_state = draft_revision.state(c, p)
    after_draft = revision_state["has_draft"]
    if after_draft:
        require_project_source(c, p)
        if inp.kind != "revise":
            raise HTTPException(409, "초안이 생성됐습니다. 바꿀 내용을 직접 적어 AI에 수정을 요청해 주세요.")
        if revision_state["used"]:
            raise HTTPException(409, "이 기획의 AI 수정안 1회를 이미 사용했습니다. 직접 편집해 주세요.")
        if not inp.request.strip():
            raise HTTPException(422, "바꿀 내용을 입력해 주세요.")
    if c.execute(
        "SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)",
        (p["id"], job_queue.IN_PROGRESS),
    ).fetchone():
        raise HTTPException(409, "진행 중인 실행 또는 검토할 수정안이 있습니다.")
    pending = c.execute(
        "SELECT * FROM studio_proposals WHERE project_id=%s AND status='pending'",
        (p["id"],),
    ).fetchone()
    if inp.base_proposal_id and (not pending or pending["id"] != inp.base_proposal_id):
        raise HTTPException(409, "초안이 변경되었습니다. 현재 초안을 불러온 후 다시 시도해 주세요.")
    if pending and inp.kind != "discuss" and not inp.base_proposal_id:
        raise HTTPException(409, "수정할 초안을 지정해 주세요.")
    if inp.kind in {"revise", "repair"} and not (p["current_version"] or inp.base_proposal_id):
        raise HTTPException(409, "먼저 기획 초안을 생성하고 확정해 주세요.")
    if inp.kind == "repair" and not inp.base_proposal_id:
        raise HTTPException(422, "정리할 초안을 지정해 주세요.")
    if not after_draft:
        require_project_source(c, p)
    require_code_consent(p)
    s = settings()
    stage = ("prd" if p["start_mode"] == "conversation" else "questions") if inp.kind == "generate" else inp.kind
    history = [] if after_draft else c.execute(
        "SELECT role,content FROM studio_messages WHERE project_id=%s ORDER BY id DESC LIMIT 30", (p["id"],)
    ).fetchall()
    history_size = 0
    bounded_history = []
    for message in history:
        content = message["content"][:8000]
        if history_size + len(content) > 24000:
            break
        bounded_history.append({"role": message["role"], "content": content})
        history_size += len(content)
    partial = {"target_id": inp.target_id, "conversation_brief": p["conversation_brief"],
               "history": list(reversed(bounded_history)), "planning_intent": p["planning_intent"]}
    native_fixed = c.execute("SELECT snapshot->'native_ui' AS basis FROM studio_revisions WHERE project_id=%s AND version=0", (p["id"],)).fetchone()
    if native_fixed and native_fixed["basis"]:
        partial["native_ui_protocol"] = "mes.native.v1" if native_fixed["basis"]["adapter_version"].startswith("mes.admin.v1+") else "native.source.v1"
    if input_ids:
        partial["input_attachment_ids"] = input_ids
    has_documents = bool(input_ids or attachments.pinned(c, p["id"]))
    if after_draft:
        prompt_version = "revision.v2" if has_documents else draft_revision.PROMPT_VERSION
    elif inp.kind == "discuss":
        prompt_version = DISCUSSION_VERSION
    elif inp.kind == "generate" and p["start_mode"] == "conversation":
        prompt_version = BUSINESS_DRAFT_VERSION
    elif has_documents:
        prompt_version = "business.v6"
    elif p["start_mode"] == "conversation":
        prompt_version = "business.v3"
    else:
        prompt_version = "business.v2" if inp.kind == "repair" else "studio.v1"
    if inp.target_id:
        snapshot = pending["candidate"] if pending else c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s", (p["id"], p["current_version"])).fetchone()["snapshot"]
        ids = {item["id"] for items in [snapshot["prd"]["sections"], snapshot["requirements"], snapshot["features"], snapshot["flow"]["nodes"], snapshot["screens"], [block for screen in snapshot["screens"] for block in screen["blocks"]]] for item in items}
        if inp.target_id not in ids:
            raise HTTPException(422, "선택한 업무 항목이 현재 초안에 없습니다.")
    c.execute("UPDATE studio_jobs SET status='completed',updated_at=now() WHERE project_id=%s AND status='waiting_review'", (p["id"],))
    job = c.execute(
        "INSERT INTO studio_jobs(id,project_id,base_version,kind,status,stage,request,provider,model,ai_mode,partial,code_snapshot_id,base_proposal_id,prompt_version) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
        (
            inp.id,
            p["id"],
            inp.base_version,
            inp.kind,
            job_queue.queued(prompt_version),
            stage,
            inp.request,
            s.llm_provider,
            s.model,
            s.ai_mode,
            Jsonb(partial),
            p["code_snapshot_id"],
            inp.base_proposal_id,
            prompt_version,
        ),
    ).fetchone()
    latest_user_message = next((message["content"] for message in history if message["role"] == "user"), None)
    reuses_message = (
        p["start_mode"] == "conversation"
        and inp.kind in {"generate", "revise"}
        and not input_ids
        and inp.request == latest_user_message
    )
    if after_draft or not reuses_message:
        message = c.execute(
            "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s) RETURNING id",
            (p["id"], inp.request),
        ).fetchone()
        attachments.bind(c, inp.attachment_ids, p, message["id"])
    if has_documents:
        partial["document_ids"] = attachments.pinned(c, p["id"])
        partial["document_prompt_version"] = "document.v1"
        partial["document_initial_stage"] = stage
    if after_draft:
        partial["history_cutoff"] = message["id"]
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    elif inp.kind in {"generate", "revise", "repair"} and (p["start_mode"] == "conversation" or has_documents):
        cutoff = c.execute("SELECT COALESCE(max(id),0) AS id FROM studio_messages WHERE project_id=%s", (p["id"],)).fetchone()["id"]
        partial.update({"pipeline_version": "planning.v2" if has_documents else "planning.v1", "history_cutoff": cutoff})
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    if has_documents:
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    return job_queue.public_job(job)


@app.get("/health")
def health():
    with connect() as c:
        c.execute("SELECT 1")
    s = settings()
    return {
        "status": "ok",
        "database": "ready",
        "auth_mode": s.auth_mode,
        "ai_mode": s.ai_mode,
        "provider": s.llm_provider,
        "model": s.model,
        "version": "2.1.0",
    }


@app.get("/api/projects")
def projects(owner: User, source_id: UUID | None = None):
    with connect() as c:
        if source_id:
            owned_source(c, source_id, owner)
        return c.execute(
            "SELECT p.*, CASE "
            "WHEN j.status='awaiting_answers' THEN 'awaiting_answers' "
            "WHEN j.status=ANY(%s) THEN 'generating' "
            "WHEN j.status='failed' THEN 'failed' "
            "WHEN EXISTS(SELECT 1 FROM studio_proposals q WHERE q.project_id=p.id AND q.status='pending') THEN 'review_ready' "
            "WHEN p.current_version>0 THEN 'confirmed' ELSE 'conversation' END AS progress_status "
            "FROM studio_projects p LEFT JOIN LATERAL ("
            "SELECT status FROM studio_jobs candidate WHERE project_id=p.id AND status<>'cancelled' "
            "AND (kind<>'discuss' OR (status='failed' AND NOT EXISTS ("
            "SELECT 1 FROM studio_jobs recovered WHERE recovered.project_id=p.id "
            "AND recovered.kind='discuss' AND recovered.status='completed' "
            "AND (recovered.created_at,recovered.id)>(candidate.created_at,candidate.id)"
            "))) ORDER BY created_at DESC,id DESC LIMIT 1"
            ") j ON true WHERE p.owner_id=%s "
            + ("AND p.source_id=%s " if source_id else "")
            + "ORDER BY p.updated_at DESC",
            (job_queue.POLLABLE, owner, source_id) if source_id else (job_queue.POLLABLE, owner),
        ).fetchall()


@app.post("/api/projects", status_code=201)
def create_project(inp: ProjectInput, owner: User):
    idea, title = (
        inp.idea.strip() or "첨부 PDF의 업무를 기획해 주세요.",
        inp.title.strip() or (inp.idea.strip() or "PDF 업무 기획").split("\n")[0][:55],
    )
    if len(idea) < 3 and not inp.attachment_ids:
        raise HTTPException(422, "아이디어를 세 글자 이상 입력해 주세요.")
    vector = picks = None
    if inp.source_id:
        # Unlocked checks before the question goes to the embedding server: retries, ownership or assignment,
        # the snapshot link. The locked transaction below checks everything again.
        with connect() as c:
            retry = c.execute("SELECT 1 FROM studio_projects WHERE id=%s", (inp.id,)).fetchone()
            if not retry:
                origin = project(c, inp.forked_from, owner) if inp.forked_from else None
                if inp.start_mode == "conversation":
                    *_, snapshot = published_snapshot(c, inp.source_id, inp.source_publication_id, owner)
                    if inp.code_snapshot_id != snapshot["id"]:
                        raise HTTPException(409, "선택한 업무 기준이 다릅니다. 업무를 다시 선택해 주세요.")
                else:
                    source, _ = ready_snapshot(c, inp.source_id, inp.code_snapshot_id, owner)
                    if native_ui.applies(source):
                        raise HTTPException(409, "연결된 업무는 원본 UI 근거 전송 범위를 확인한 게시 업무에서 대화를 시작해 주세요.")
                if origin and (origin["source_id"] != inp.source_id or origin["code_snapshot_id"] == inp.code_snapshot_id):
                    raise HTTPException(409, "같은 저장소의 새 코드 스냅샷으로만 분기할 수 있습니다.")
        # Embed with no transaction open; a failure falls back to keyword_graph evidence.
        if not retry:
            vector = planning_vector(inp.code_snapshot_id, idea)
            # A conversation may pick anew; a confirmed preview only reuses its own pick (the fingerprint covers it).
            if vector is not None:
                picks = planning_picks(inp.code_snapshot_id, idea, call=inp.start_mode == "conversation")
            # Likewise the content rerank: a conversation may rank anew here, outside the lock below.
            rerank_live = settings().ai_mode == "live" and settings().source_content_rerank
            if vector is not None and inp.start_mode == "conversation" and rerank_live:
                def basis(rerank):
                    with connect() as c:
                        source, _, snapshot = published_snapshot(c, inp.source_id, inp.source_publication_id, owner)
                        return planning_context(source, snapshot, idea, c, vector, picks, rerank)

                reranked(basis, idea)
    with connect() as c:
        # Lock even an absent UUID so identical client retries serialize.
        c.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(inp.id),)
        )
        old = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s", (inp.id,)
        ).fetchone()
        if old:
            if old["owner_id"] != owner:
                raise HTTPException(404, "프로젝트를 찾을 수 없습니다.")
            if (old["idea"], old["title"], old["source_id"], old["code_snapshot_id"], old["forked_from"], old["start_mode"], old["planning_intent"], old["source_publication_id"]) != (
                idea, title, inp.source_id, inp.code_snapshot_id, inp.forked_from, inp.start_mode, inp.planning_intent, inp.source_publication_id
            ):
                raise HTTPException(
                    409, "같은 프로젝트 ID가 다른 요청에 사용되었습니다."
                )
            first = c.execute("SELECT partial FROM studio_jobs WHERE project_id=%s ORDER BY created_at,id LIMIT 1", (old["id"],)).fetchone()
            if first["partial"].get("input_attachment_ids", []) != [str(x) for x in inp.attachment_ids]:
                raise HTTPException(409, "같은 프로젝트 ID가 다른 첨부에 사용되었습니다.")
            return old
        initial = empty_snapshot(title)
        consent, scope = None, None
        if inp.source_id:
            # Lock order is project, then source. The forked_from foreign key also locks the origin.
            origin = project(c, inp.forked_from, owner, True) if inp.forked_from else None
            if inp.start_mode == "conversation":
                context, publication = published_basis(c, inp.source_id, inp.source_publication_id, owner, idea, vector, picks, cached_rerank(idea))
                if str(inp.code_snapshot_id) != context["snapshot_id"]:
                    raise HTTPException(409, "선택한 업무 기준이 다릅니다. 업무를 다시 선택해 주세요.")
                consent, scope = publication["consent"], publication["consent_scope"]
                initial["design_profile"] = publication["design_profile"]
            else:
                source, _ = ready_snapshot(c, inp.source_id, inp.code_snapshot_id, owner)
                if native_ui.applies(source):
                    raise HTTPException(409, "연결된 업무는 게시 업무에서 새 대화를 시작해 주세요.")
                context = ready_basis(c, inp.source_id, inp.code_snapshot_id, owner, idea, vector, picks, cached_rerank(idea))
                consent = model_consent()
                if consent:  # the model is bound by the fingerprint; the scope must also be echoed explicitly
                    check_confirmed_scope(inp.consent_scope)
                if consent and inp.code_consent != source_fingerprint(context, consent, idea) and context["retrieval"] == "hybrid":
                    # The preview may have used the keyword_graph fallback; accept the same evidence it showed.
                    context = ready_basis(c, inp.source_id, inp.code_snapshot_id, owner, idea, None)
                if consent and inp.code_consent != source_fingerprint(context, consent, idea):
                    raise HTTPException(409, "모델에 전달할 코드 범위를 확인해 주세요.")
                # Live: confirmed through the fingerprint above. Mock: nothing leaves the server; same scope.
                scope = CONSENT_SCOPE
            if origin and (origin["source_id"] != inp.source_id or origin["code_snapshot_id"] == inp.code_snapshot_id):
                raise HTTPException(409, "같은 저장소의 새 코드 스냅샷으로만 분기할 수 있습니다.")
            initial["source_context"] = context
            source = c.execute("SELECT * FROM studio_sources WHERE id=%s", (inp.source_id,)).fetchone()
            native = native_ui.require_ready(c, source, inp.code_snapshot_id, publication if inp.start_mode == "conversation" else None)
            if native:
                initial["native_ui"] = native_ui.basis(native)
        p = c.execute(
            "INSERT INTO studio_projects(id,owner_id,title,idea,planning_type,source_id,code_snapshot_id,forked_from,code_model_consent,start_mode,planning_intent,source_publication_id,code_consent_scope) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (inp.id, owner, title, idea, "existing" if inp.source_id else "new", inp.source_id,
             inp.code_snapshot_id, inp.forked_from, Jsonb(consent) if consent else None, inp.start_mode, inp.planning_intent, inp.source_publication_id, scope),
        ).fetchone()
        c.execute(
            "INSERT INTO studio_revisions(project_id,version,snapshot,summary) VALUES (%s,0,%s,'프로젝트 시작')",
            (p["id"], Jsonb(initial)),
        )
        add_job(c, p, JobInput(base_version=0, kind="discuss" if inp.start_mode == "conversation" else "generate", request=idea, attachment_ids=inp.attachment_ids))
        return p


@app.patch("/api/projects/{project_id}")
def rename(project_id: UUID, inp: TitleInput, owner: User):
    if not inp.title.strip():
        raise HTTPException(422, "제목을 입력해 주세요.")
    with connect() as c:
        project(c, project_id, owner, True)
        return c.execute(
            "UPDATE studio_projects SET title=%s,updated_at=now() WHERE id=%s RETURNING *",
            (inp.title.strip(), project_id),
        ).fetchone()


@app.get("/api/projects/{project_id}")
def get_project(project_id: UUID, owner: User):
    with connect() as c:
        # A worker may commit between reads. Keep the draft, job and messages
        # at one snapshot so a completed job cannot hide its newly saved draft.
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        p = project(c, project_id, owner)
        revision = c.execute(
            "SELECT * FROM studio_revisions WHERE project_id=%s AND version=%s",
            (project_id, p["current_version"]),
        ).fetchone()
        proposal = c.execute(
            "SELECT * FROM studio_proposals WHERE project_id=%s AND status='pending'",
            (project_id,),
        ).fetchone()
        job = c.execute(
            "SELECT * FROM studio_jobs WHERE project_id=%s ORDER BY created_at DESC,id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        messages = c.execute(
            "SELECT * FROM studio_messages WHERE project_id=%s ORDER BY id",
            (project_id,),
        ).fetchall()
        files = c.execute("SELECT * FROM studio_attachments WHERE project_id=%s ORDER BY message_id,id", (project_id,)).fetchall()
        for message in messages:
            message["attachments"] = [attachments.public(row) for row in files if row["message_id"] == message["id"]]
        revisions = c.execute(
            "SELECT version,summary,created_at FROM studio_revisions WHERE project_id=%s ORDER BY version DESC",
            (project_id,),
        ).fetchall()
        changed_block_ids = []
        if proposal:
            comparison = revision["snapshot"]
            if proposal["job_id"]:
                previous = c.execute("SELECT bp.candidate FROM studio_jobs j JOIN studio_proposals bp ON bp.id=j.base_proposal_id WHERE j.id=%s", (proposal["job_id"],)).fetchone()
                if previous:
                    comparison = previous["candidate"]
            old_blocks = {block["id"]: block for screen in comparison["screens"] for block in screen["blocks"]}
            if comparison["screens"]:
                changed_block_ids = [block["id"] for screen in proposal["candidate"]["screens"] for block in screen["blocks"] if old_blocks.get(block["id"]) != block]
        feedback = None
        if question_feedback.is_first_draft(c, proposal, job):
            feedback = {"proposal_id": proposal["id"], "question_count": len(question_feedback.question_cards(c, job))}
        return {
            "project": p,
            "source_access": project_source_access(c, p),
            "revision": revision,
            "proposal": proposal,
            "job": job_queue.public_job(job),
            "messages": messages,
            "revisions": revisions,
            "screen_previews": settings().local_screen_previews.get(str(project_id), {}) if p["code_snapshot_id"] else {},
            "ui_runtime": project_runtime(c, p, revision["snapshot"]),
            "changed_block_ids": changed_block_ids,
            "question_feedback": feedback,
            "ai_revision": draft_revision.state(c, p),
        }


class ReviewInput(Input):
    proposal_id: UUID | None = None
    version: int | None = Field(default=None, ge=1)
    role: Role | None = None


class RetryReviewInput(Input):
    role: Role


def review_target(c, p, proposal_id, version, starting=False):
    if (proposal_id is None) == (version is None):
        raise HTTPException(422, "수정안 ID 또는 확정 버전 중 하나를 지정해 주세요.")
    if proposal_id is not None:
        target = c.execute(
            "SELECT * FROM studio_proposals WHERE project_id=%s AND id=%s",
            (p["id"], proposal_id),
        ).fetchone()
        if not target:
            raise HTTPException(404, "수정안을 찾을 수 없습니다.")
        if starting and target["status"] != "pending":
            raise HTTPException(409, "현재 검토 중인 수정안을 선택해 주세요.")
        return f"proposal:{proposal_id}", target["candidate"], target["base_version"]
    target = c.execute(
        "SELECT * FROM studio_revisions WHERE project_id=%s AND version=%s AND version>0",
        (p["id"], version),
    ).fetchone()
    if not target:
        raise HTTPException(404, "확정 버전을 찾을 수 없습니다.")
    return f"revision:{version}", target["snapshot"], version


@app.get("/api/projects/{project_id}/reviews")
def get_role_review(
    project_id: UUID,
    owner: User,
    proposal_id: UUID | None = None,
    version: int | None = None,
):
    with connect() as c:
        p = project(c, project_id, owner)
        key, _, _ = review_target(c, p, proposal_id, version)
        row = c.execute(
            "SELECT id FROM studio_reviews WHERE project_id=%s AND target_key=%s",
            (project_id, key),
        ).fetchone()
        return read_report(c, row["id"]) if row else None


@app.post("/api/projects/{project_id}/reviews", status_code=201)
def start_role_review(project_id: UUID, inp: ReviewInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        key, snapshot, version = review_target(
            c, p, inp.proposal_id, inp.version, starting=True
        )
        old = c.execute(
            "SELECT id,status FROM studio_reviews WHERE project_id=%s AND target_key=%s FOR UPDATE",
            (project_id, key),
        ).fetchone()
        roles = [inp.role] if inp.role is not None else list(ROLES)
        if old:
            existing = {a["role"] for a in c.execute(
                "SELECT role FROM studio_review_agents WHERE review_id=%s", (old["id"],)
            ).fetchall()}
            missing = [role for role in roles if role not in existing]
            if missing:
                if old["status"] in ("queued", "running"):
                    raise HTTPException(409, "진행 중인 역할 검토가 끝나면 다른 역할을 분석할 수 있습니다.")
                require_project_source(c, p)
                require_code_consent(p)
                for role in missing:
                    c.execute(
                        "INSERT INTO studio_review_agents(review_id,role,status) VALUES (%s,%s,'queued')",
                        (old["id"], role),
                    )
                c.execute("UPDATE studio_reviews SET status='queued',updated_at=now() WHERE id=%s", (old["id"],))
            return read_report(c, old["id"])
        return create_review(c, p, key, snapshot, version, inp.proposal_id, roles)


def create_review(c, p, key, snapshot, version, proposal_id, roles=None):
    """A new queued review of one target (proposal or revision) with its requested roles waiting."""
    project_id = p["id"]
    require_project_source(c, p)
    require_code_consent(p)
    try:
        stage_evidence.implementation(snapshot)
    except stage_evidence.DamagedPack as exc:
        raise HTTPException(422, str(exc))
    s = settings()
    report_id = uuid4()
    c.execute(
        "INSERT INTO studio_reviews(id,project_id,target_key,proposal_id,version,snapshot,snapshot_hash,status,provider,model,ai_mode,prompt_version,code_snapshot_id) VALUES (%s,%s,%s,%s,%s,%s,%s,'queued',%s,%s,%s,%s,%s)",
        (
            report_id,
            project_id,
            key,
            proposal_id,
            version,
            Jsonb(snapshot),
            snapshot_hash(snapshot),
            s.llm_provider,
            s.model,
            s.ai_mode,
            review_prompt_version(snapshot),
            p["code_snapshot_id"],
        ),
    )
    for role in ROLES if roles is None else roles:
        c.execute(
            "INSERT INTO studio_review_agents(review_id,role,status) VALUES (%s,%s,'queued')",
            (report_id, role),
        )
    return read_report(c, report_id)


@app.post("/api/projects/{project_id}/reviews/{review_id}/retry")
def retry_role_review(
    project_id: UUID, review_id: UUID, inp: RetryReviewInput, owner: User
):
    with connect() as c:
        p = project(c, project_id, owner, True)
        require_project_source(c, p)
        report = c.execute(
            "SELECT * FROM studio_reviews WHERE id=%s AND project_id=%s FOR UPDATE",
            (review_id, project_id),
        ).fetchone()
        if not report:
            raise HTTPException(404, "검토 결과를 찾을 수 없습니다.")
        if ":replaced:" in report["target_key"]:
            # Already replaced (a repeated or concurrent retry): the target's current review, nothing new.
            current = c.execute("SELECT id FROM studio_reviews WHERE project_id=%s AND target_key=%s",
                                (project_id, report["target_key"].split(":replaced:")[0])).fetchone()
            if not current:
                raise HTTPException(404, "검토 결과를 찾을 수 없습니다.")
            return read_report(c, current["id"])
        if report["status"] in ("queued", "running"):
            raise HTTPException(409, "진행 중인 역할 검토가 있습니다.")
        if c.execute("SELECT 1 FROM studio_review_agents WHERE review_id=%s AND role=%s AND status='failed' AND error=%s",
                     (review_id, inp.role, PACK_MISMATCH)).fetchone():
            # Its stored pack can never match again: keep this review under another key and review the target anew.
            roles = [a["role"] for a in c.execute(
                "SELECT role FROM studio_review_agents WHERE review_id=%s", (review_id,)
            ).fetchall()]
            c.execute("UPDATE studio_reviews SET target_key=target_key || ':replaced:' || id WHERE id=%s", (review_id,))
            return create_review(c, p, report["target_key"], report["snapshot"], report["version"], report["proposal_id"], roles)
        row = c.execute(
            "UPDATE studio_review_agents SET status='queued',error=NULL,updated_at=now() WHERE review_id=%s AND role=%s AND status='failed' RETURNING role",
            (review_id, inp.role),
        ).fetchone()
        if not row:
            raise HTTPException(409, "실패한 역할만 재시도할 수 있습니다.")
        c.execute(
            "UPDATE studio_reviews SET status='queued',updated_at=now() WHERE id=%s",
            (review_id,),
        )
        return read_report(c, review_id)


@app.get("/api/projects/{project_id}/revisions/{version}")
def get_revision(project_id: UUID, version: int, owner: User):
    with connect() as c:
        project(c, project_id, owner)
        rev = c.execute(
            "SELECT * FROM studio_revisions WHERE project_id=%s AND version=%s",
            (project_id, version),
        ).fetchone()
        if not rev:
            raise HTTPException(404, "버전을 찾을 수 없습니다.")
        return rev


@app.post("/api/projects/{project_id}/jobs", status_code=201)
def create_job(project_id: UUID, inp: JobInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        return add_job(c, p, inp)


@app.post("/api/projects/{project_id}/jobs/{job_id}/answers")
def answer(project_id: UUID, job_id: UUID, inp: AnswerInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        job = c.execute(
            "SELECT * FROM studio_jobs WHERE id=%s AND project_id=%s FOR UPDATE",
            (job_id, project_id),
        ).fetchone()
        if not job:
            raise HTTPException(404, "실행을 찾을 수 없습니다.")
        job = job_queue.public_job(job)
        check_version(p, inp.base_version)
        if job["base_version"] != inp.base_version:
            raise HTTPException(409, "질문의 기준 버전이 다릅니다.")
        if job["status"] == "awaiting_answers" and draft_revision.state(c, p)["has_draft"]:
            raise HTTPException(409, "초안이 생성돼 추가 답변을 받지 않습니다. 기존 작업을 취소해 주세요.")
        partial = job["partial"]
        if partial.get("critical_questions"):
            for previous in partial.get("decisions", []):
                if previous["round"] == inp.question_round:
                    if previous["answers"] != inp.answers:
                        raise HTTPException(409, "같은 질문 회차에 다른 답변이 제출되었습니다.")
                    return job
            if inp.question_round != partial.get("question_round"):
                raise HTTPException(409, "질문이 변경되었습니다. 현재 질문에 답해 주세요.")
        keys = {q["key"] for q in job["questions"]}
        if set(inp.answers) != keys or any(len(v) > 2000 for v in inp.answers.values()):
            raise HTTPException(
                422, "모든 질문에 대한 답변 key를 정확히 전달해 주세요."
            )
        if job["status"] != "awaiting_answers":
            if job["answers"] == inp.answers and job["status"] in {
                "queued",
                "running",
                "waiting_review",
                "completed",
            }:
                return job
            raise HTTPException(409, "답변을 기다리는 실행이 아닙니다.")
        require_project_source(c, p)
        if partial.get("critical_questions"):
            undecided = {"", "미정", "미정이에요", "아직미정이에요", "아직정하지않았어요", "아직정하지못했어요", "아직결정하지못했어요", "결정하지못했어요", "모르겠어요", "아직모르겠어요"}
            if any("".join(value.split()).rstrip(".!?") in undecided for value in inp.answers.values()):
                return job
            text = "\n".join("답변: " + inp.answers[q["key"]] for q in job["questions"])
            message = c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s) RETURNING id", (project_id, text)).fetchone()
            partial.setdefault("decisions", []).append({"round": inp.question_round, "answers": inp.answers, "questions": job["questions"], "content": text, "message_id": str(message["id"])})
            for key in list(partial):
                if key in {"prd", "features", "flow", "wireframes", "implementation", "implementation_evidence", "revise", "repair", "repair_result", "experience", "experience_repaired", "semantic_initial", "semantic_final", "semantic_validation"}:
                    partial.pop(key)
            row = c.execute("UPDATE studio_jobs SET answers=%s,partial=%s,status=%s,stage='policy_check',updated_at=now() WHERE id=%s RETURNING *", (Jsonb(inp.answers), Jsonb(partial), job_queue.queued(job["prompt_version"]), job_id)).fetchone()
            return job_queue.public_job(row)
        result = c.execute(
            "UPDATE studio_jobs SET answers=%s,status=%s,updated_at=now() WHERE id=%s RETURNING *",
            (Jsonb(inp.answers), job_queue.queued(job["prompt_version"]), job_id),
        ).fetchone()
        text = "\n".join(
            q["title"] + "\n→ " + (inp.answers[q["key"]] or "AI가 가정하고 진행")
            for q in job["questions"]
        )
        c.execute(
            "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s)",
            (project_id, text),
        )
        return job_queue.public_job(result)


@app.post("/api/projects/{project_id}/jobs/{job_id}/cancel")
def cancel(project_id: UUID, job_id: UUID, owner: User):
    with connect() as c:
        project(c, project_id, owner, True)
        job = c.execute(
            "SELECT * FROM studio_jobs WHERE id=%s AND project_id=%s FOR UPDATE",
            (job_id, project_id),
        ).fetchone()
        if not job:
            raise HTTPException(404, "실행을 찾을 수 없습니다.")
        if job["status"] == "cancelled":
            return job
        if job["status"] not in job_queue.IN_PROGRESS:
            raise HTTPException(409, "취소할 수 없는 실행입니다.")
        return c.execute(
            "UPDATE studio_jobs SET status='cancelled',updated_at=now() WHERE id=%s RETURNING *",
            (job_id,),
        ).fetchone()


@app.post("/api/projects/{project_id}/proposals", status_code=201)
def manual_edit(project_id: UUID, inp: ManualInput, owner: User):
    candidate = inp.snapshot.model_dump(exclude_unset=True)
    with connect() as c:
        p = project(c, project_id, owner, True)
        check_version(p, inp.base_version)
        pending = c.execute("SELECT * FROM studio_proposals WHERE project_id=%s AND status='pending'", (project_id,)).fetchone()
        if (inp.base_proposal_id or p["start_mode"] == "conversation") and (pending["id"] if pending else None) != inp.base_proposal_id:
            raise HTTPException(409, "초안이 변경되었습니다. 현재 초안을 불러온 후 편집해 주세요.")
        if c.execute(
            "SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)",
            (project_id, job_queue.IN_PROGRESS),
        ).fetchone():
            raise HTTPException(409, "AI 실행이 끝난 후 직접 편집해 주세요.")
        before = c.execute(
            "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s",
            (project_id, inp.base_version),
        ).fetchone()["snapshot"]
        basis = pending["candidate"] if pending else before
        if basis.get("implementation_evidence") and "implementation_evidence" not in candidate:
            # A snapshot from before the pack (e.g. restoring revision 0) keeps the plan's pack.
            candidate["implementation_evidence"] = basis["implementation_evidence"]
        from .repository_ui import valid_presentation_edit
        if not valid_presentation_edit(candidate, basis):
            raise HTTPException(422, "원본 화면 참조와 표시 설정은 시안 재생성으로 변경해 주세요.")
        issues, diff = review(before, candidate)
        issues += attachments.snapshot_issues(c, project_id, candidate)
        if candidate.get("planning") and not basis.get("planning"):
            raise HTTPException(422, "정책·모의 실행 정의는 초안 생성으로 준비해 주세요.")
        if basis.get("planning"):
            if candidate.get("planning") and basis["planning"]["policies"] != candidate["planning"]["policies"]:
                raise HTTPException(422, "업무 정책은 대화로 변경한 뒤 시안을 재생성해 주세요.")
            if not candidate.get("planning"):
                issues.append({"severity": "blocking", "target": "planning-semantic", "message": "업무 정책이 제거되었습니다. 시안을 재생성해 주세요."})
            if pending:
                from .planning_pipeline import saved_semantic_issues
                carried = saved_semantic_issues(c, pending) if pending.get("job_id") else [i for i in pending["issues"] if i["target"] == "planning-semantic"]
                issues += [{**i, "target": "planning-semantic"} for i in carried]
        if before.get("source_context") != candidate.get("source_context"):
            raise HTTPException(422, "기획에 고정된 코드 기준과 근거를 변경할 수 없습니다.")
        if basis.get("implementation_evidence") != candidate.get("implementation_evidence"):
            raise HTTPException(422, "구현 계획의 추가 코드 근거는 변경할 수 없습니다.")
        if before.get("design_profile") != candidate.get("design_profile"):
            raise HTTPException(422, "업무에 고정된 디자인 설정을 변경할 수 없습니다.")
        if not diff:
            raise HTTPException(422, "변경된 내용이 없습니다.")
        c.execute(
            "UPDATE studio_jobs SET status='completed',updated_at=now() WHERE project_id=%s AND status='waiting_review'",
            (project_id,),
        )
        c.execute(
            "UPDATE studio_proposals SET status='superseded' WHERE project_id=%s AND status='pending'",
            (project_id,),
        )
        return c.execute(
            "INSERT INTO studio_proposals(id,project_id,base_version,candidate,summary,issues,diff) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (
                uuid4(),
                project_id,
                inp.base_version,
                Jsonb(candidate),
                inp.summary,
                Jsonb(issues),
                Jsonb(diff),
            ),
        ).fetchone()


@app.post("/api/projects/{project_id}/proposals/{proposal_id}/question-feedback")
def submit_question_feedback(project_id: UUID, proposal_id: UUID, inp: question_feedback.QuestionFeedbackInput, owner: User):
    with connect() as c:
        project(c, project_id, owner, True)
        proposal = c.execute(
            "SELECT id,project_id,job_id,status,candidate FROM studio_proposals WHERE id=%s AND project_id=%s",
            (proposal_id, project_id),
        ).fetchone()
        if not proposal:
            raise HTTPException(404, "수정안을 찾을 수 없습니다.")
        job = c.execute(
            "SELECT id,project_id,kind,base_version,status,questions,partial FROM studio_jobs "
            "WHERE project_id=%s ORDER BY created_at DESC,id DESC LIMIT 1",
            (project_id,),
        ).fetchone()
        # One Markdown destination is shared by all projects in this deployment.
        c.execute("SELECT pg_advisory_xact_lock(247318)")
        path = settings().question_feedback_dir / question_feedback.FILENAME
        try:
            document = question_feedback.read_feedback(path)
            if question_feedback.case_heading(proposal_id) in document.splitlines():
                return {"status": "saved"}
            if not question_feedback.is_first_draft(c, proposal, job):
                raise HTTPException(409, "첫 기획 초안에 대한 평가만 제출할 수 있습니다.")
            questions = question_feedback.question_cards(c, job)
            if (questions and "no_question" in inp.reasons) or (
                not questions and set(inp.reasons) - {"no_question", "other"}
            ):
                raise HTTPException(422, "실제로 표시된 추가 질문에 맞는 사유를 선택해 주세요.")
            prompts = c.execute(
                "SELECT content FROM studio_messages WHERE project_id=%s AND role='user' ORDER BY id",
                (project_id,),
            ).fetchall()
            question_feedback.write_feedback(path, document, proposal_id, inp, [row["content"] for row in prompts], questions)
        except (OSError, UnicodeError) as exc:
            raise HTTPException(503, "평가를 저장하지 못했습니다. 다시 시도해 주세요.") from exc
    return {"status": "saved"}


@app.post("/api/projects/{project_id}/proposals/{proposal_id}/{decision}")
def decide(
    project_id: UUID,
    proposal_id: UUID,
    decision: Literal["approve", "reject"],
    inp: DecisionInput,
    owner: User,
):
    with connect() as c:
        p = project(c, project_id, owner, True)
        proposal = c.execute(
            "SELECT * FROM studio_proposals WHERE id=%s AND project_id=%s FOR UPDATE",
            (proposal_id, project_id),
        ).fetchone()
        if not proposal:
            raise HTTPException(404, "수정안을 찾을 수 없습니다.")
        wanted = "approved" if decision == "approve" else "rejected"
        if proposal["status"] == wanted:
            return {"status": wanted, "version": proposal["approved_version"]}
        if proposal["status"] != "pending":
            raise HTTPException(409, "이미 처리된 수정안입니다.")
        if c.execute("SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)", (project_id, job_queue.IN_PROGRESS)).fetchone():
            raise HTTPException(409, "대화와 초안 처리가 끝난 후 내용을 확인해 주세요.")
        version = None
        if decision == "approve":
            check_version(p, inp.expected_version)
            if proposal["base_version"] != inp.expected_version:
                raise HTTPException(409, "수정안의 기준 버전이 다릅니다.")
            before = c.execute(
                "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s",
                (project_id, p["current_version"]),
            ).fetchone()["snapshot"]
            candidate = proposal["candidate"]
            if before.get("implementation_evidence") and "implementation_evidence" not in candidate:
                # Written without the pack (an older API or worker during a rollback): the plan keeps its pack.
                candidate = {**candidate, "implementation_evidence": before["implementation_evidence"]}
            issues, _ = review(before, candidate)
            issues += attachments.snapshot_issues(c, project_id, candidate)
            from .planning_pipeline import saved_semantic_issues
            issues += saved_semantic_issues(c, proposal)
            if not proposal.get("job_id"):
                issues += [i for i in proposal["issues"] if i["target"] == "planning-semantic"]
            if any(i["severity"] == "blocking" for i in issues):
                raise HTTPException(409, "차단 오류를 먼저 해결해 주세요.")
            if issues and not inp.acknowledge_warnings:
                raise HTTPException(409, "경고와 가정을 확인한 후 승인해 주세요.")
            version = p["current_version"] + 1
            c.execute(
                "INSERT INTO studio_revisions(project_id,version,snapshot,summary) VALUES (%s,%s,%s,%s)",
                (
                    project_id,
                    version,
                    Jsonb(candidate),
                    proposal["summary"],
                ),
            )
            enqueue_on_approval(c, p, version)
            c.execute(
                "UPDATE studio_projects SET current_version=%s,updated_at=now() WHERE id=%s",
                (version, project_id),
            )
        c.execute(
            "UPDATE studio_proposals SET status=%s,approved_version=%s WHERE id=%s",
            (wanted, version, proposal_id),
        )
        if proposal["job_id"]:
            c.execute(
                "UPDATE studio_jobs SET status='completed',updated_at=now() WHERE id=%s",
                (proposal["job_id"],),
            )
        c.execute(
            "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)",
            (
                project_id,
                f"현업 확인본 v{version}으로 저장했어요. 이 내용을 기준으로 다음 작업을 이어갈 수 있어요."
                if version
                else "이 초안은 사용하지 않기로 했어요. 대화를 이어서 새 초안을 만들 수 있어요.",
            ),
        )
        return {"status": wanted, "version": version}


def markdown(s):
    lines = ["# " + s["prd"]["title"], ""]
    for section in s["prd"]["sections"]:
        lines += [f"## {section['title']} ({section['id']})", section["content"], ""]
    lines += [
        "## 사용자 역할",
        ", ".join(s["prd"]["roles"]),
        "## 플랫폼",
        ", ".join(s["prd"]["platforms"]),
        "## 가정",
    ]
    lines += ["- " + a for a in s["prd"]["assumptions"]]
    lines += ["", "# 요구사항"]
    for r in s["requirements"]:
        lines += [f"## [{r['priority']}] {r['id']} {r['title']}", r["description"]] + [
            "- " + a for a in r["acceptance"]
        ]
    lines += ["", "# 기능명세"]
    for f in s["features"]:
        lines += [
            f"## {f['id']} {f['title']}",
            f"요구사항: {f['requirement_id']} · 사용자: {f['actor']}",
            f["description"],
        ]
        for key, label in [
            ("preconditions", "사전 조건"),
            ("steps", "정상 동작"),
            ("exceptions", "예외"),
            ("acceptance", "검수 조건"),
        ]:
            lines += ["### " + label] + ["- " + a for a in f[key]]
    lines += ["", "# 유저플로우"]
    for n in s["flow"]["nodes"]:
        lines += [
            f"- {n['id']} [{n['type']}] {n['title']} · 기능: {', '.join(n['feature_ids'])}"
        ]
    for e in s["flow"]["edges"]:
        lines += [f"- {e['id']}: {e['source']} → {e['target']} {e['label']}"]
    lines += ["", "# 와이어프레임"]
    if s.get("design_profile"):
        profile = s["design_profile"]
        lines += ["## 디자인 기준", f"주요 색상 {profile['primary']} · 배경 {profile['background']} · 글자 {profile['text']}",
                  f"글꼴 {profile['font']} · 간격 {profile['spacing']}px · 모서리 {profile['radius']}px · 공통 배치 {profile['shell']}"]
    for w in s["screens"]:
        lines += [
            f"## {w['id']} {w['title']}",
            f"화면 노드: {w['node_id']} · {w['device']}",
            f"화면 배치: {w.get('layout', 'form')}",
        ]
        for b in w["blocks"]:
            lines += [
                f"- {b['id']} [{b['type']}] {b['label']}: {b['content']}"
                + (" → " + b["target_screen_id"] if b["target_screen_id"] else "")
            ]
            if b["type"] == "table":
                def cell(value):
                    return value.replace("|", "\\|").replace("\n", " ")
                lines += ["| " + " | ".join(map(cell, b["columns"])) + " |",
                          "| " + " | ".join("---" for _ in b["columns"]) + " |"]
                lines += ["| " + " | ".join(map(cell, row)) + " |" for row in b["rows"]]
    if s.get("planning"):
        lines += ["", "# 업무 정책"]
        documents = {d["id"]: d["filename"] for d in s.get("document_sources") or []}
        for policy in s["planning"]["policies"]:
            lines += [f"- [{policy['status']}] {policy['id']}: {policy['statement']}"]
            for evidence in policy["evidence"]:
                if evidence["kind"] == "document":
                    file_id, _, page = evidence["id"].rpartition(":")
                    lines += [f"  - 문서 근거: {documents.get(file_id, file_id)} {page}쪽 — {evidence['quote']}"]
        lines += ["", "# 확인 필요"] + ["- " + gap for gap in s["planning"]["gaps"]]
        lines += ["", "# 검수 시나리오 (모의 검토용)"]
        for case in s["planning"]["scenarios"]:
            lines += ["## " + case["title"]]
            for key, label in [("given", "전제"), ("when", "행동"), ("then", "기대 결과")]:
                lines += ["### " + label] + ["- " + item for item in case[key]]
    return "\n".join(lines + source_markdown(s))


@app.get("/api/projects/{project_id}/revisions/{version}/export")
def export(
    project_id: UUID,
    version: int,
    owner: User,
    format: Literal["json", "markdown"] = "markdown",
):
    rev = get_revision(project_id, version, owner)
    if not version:
        raise HTTPException(409, "아직 확정된 기획이 없습니다.")
    envelope = {
        "project_id": str(project_id),
        "version": version,
        "created_at": rev["created_at"].isoformat(),
        "snapshot": rev["snapshot"],
    }
    if rev["snapshot"].get("source_context"):
        envelope["handoff"] = HANDOFF
    content = (
        json.dumps(envelope, ensure_ascii=False, indent=2)
        if format == "json"
        else f"기획 확정본 v{version}\n\n" + markdown(rev["snapshot"])
    )
    ext, media = (
        ("json", "application/json") if format == "json" else ("md", "text/markdown")
    )
    return Response(
        content,
        media_type=media,
        headers={
            "Content-Disposition": f'attachment; filename="studio-v{version}.{ext}"'
        },
    )
