from . import handoff, native_ui, spec_workflow, checklist_evidence
from .shared_api import require_spec_access
import asyncio
from contextlib import asynccontextmanager, contextmanager, suppress
from typing import Annotated, Literal
from uuid import UUID, uuid4
import json
import logging
from fastapi import Depends, FastAPI, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from psycopg.errors import LockNotAvailable
from psycopg.types.json import Jsonb
from .auth import current_user
from .accounts import audit, router as accounts_router
from .shared_api import router as shared_router
from .config import settings
from .ui_runtime import project_runtime
from .ui_activation import router as ui_activation_router
from .github_connection import router as github_router
from .db import API_POOL, close_pool, connect, initialize, open_pool, session
from .schema import Snapshot, empty_snapshot, review_screen
from .review import review
from .business_readiness import MAX_READINESS_QUESTIONS, decided
from .generation import DISCUSSION_VERSION, READINESS_DISCUSSION_VERSION, READINESS_DISCUSSION_VERSIONS, READINESS_DRAFT_VERSION, READINESS_DRAFT_VERSIONS
from . import screen_review, business_review, draft_checklist, draft_prefetch, draft_revision, job_queue, question_feedback, stage_evidence, attachments
from .role_reviews import (
    PACK_MISMATCH, Role, ROLES, snapshot_hash, read_report, review_prompt_version,
)

from .api_specs import enqueue_on_approval
from .repositories import cached_rerank, planning_context, planning_picks, planning_vector, reranked
from .source_api import router as source_router, owned_source, ready_basis, ready_snapshot, model_consent, source_fingerprint, CONSENT_SCOPE, check_confirmed_scope, published_snapshot, require_project_source, project_source_access
from .source_review import HANDOFF, source_markdown

User = Annotated[str, Depends(current_user)]
log = logging.getLogger(__name__)
CONVERSATION_PROMPTS = {"discuss": READINESS_DISCUSSION_VERSION, "generate": READINESS_DRAFT_VERSION}


@asynccontextmanager
async def lifespan(app):
    if settings().should_migrate:
        initialize()
    job_queue.require_schema()
    open_pool(API_POOL)
    maintenance = asyncio.create_task(attachments.maintenance())
    try:
        yield
    finally:
        close_pool()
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


class GenerationModelConsent(Input):
    provider: Literal["openai", "openrouter"]
    model: str = Field(min_length=1, max_length=160)


class JobInput(Input):
    id: UUID = Field(default_factory=uuid4)
    base_version: int = Field(ge=0)
    kind: Literal["generate", "revise", "discuss", "repair"] = "revise"
    request: str = Field(default="", max_length=8000)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=3)
    target_id: str | None = None
    base_proposal_id: UUID | None = None
    confirm_generation_model: GenerationModelConsent | None = None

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
    answers: dict[str, str] = Field(max_length=MAX_READINESS_QUESTIONS)


class ManualInput(Input):
    base_version: int = Field(ge=0)
    snapshot: Snapshot
    summary: str = Field(default="문서 직접 편집", min_length=1, max_length=200)
    base_proposal_id: UUID | None = None


class DecisionInput(Input):
    expected_version: int = Field(ge=0)
    acknowledge_warnings: bool = False
    review_token: str | None = None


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


def add_job(c, p, inp, *, checklist_token=None, revalidate=False):
    if not inp.request.strip():
        inp = inp.model_copy(update={"request": "첨부 PDF의 업무를 기획해 주세요."})
    input_ids = [str(x) for x in inp.attachment_ids]
    # request_id: a request that took over a running prefetch keeps that job's ID (draft_prefetch.adopt).
    old = c.execute("SELECT * FROM studio_jobs WHERE id=%s OR request_id=%s", (inp.id, inp.id)).fetchone()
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
    after_draft = revision_state["has_draft"] or checklist_token is not None
    if after_draft:
        require_project_source(c, p)
        if inp.kind != "revise":
            raise HTTPException(409, "초안이 생성됐습니다. 바꿀 내용을 직접 적어 AI에 수정을 요청해 주세요.")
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
    s = settings()
    stage = ("prd" if p["start_mode"] == "conversation" else "questions") if inp.kind == "generate" else inp.kind
    history = [] if after_draft else draft_prefetch.recent_messages(c, p["id"])
    partial = draft_prefetch.base_partial(c, p, inp.target_id, history)
    if checklist_token:
        partial["checklist_token"] = checklist_token
    if input_ids:
        partial["input_attachment_ids"] = input_ids
    has_documents = bool(input_ids or attachments.pinned(c, p["id"]))
    if after_draft:
        prompt_version = "revision.v2" if has_documents else draft_revision.PROMPT_VERSION
    elif p["start_mode"] == "conversation" and inp.kind in CONVERSATION_PROMPTS:
        prompt_version = CONVERSATION_PROMPTS[inp.kind]
    elif inp.kind == "discuss":
        prompt_version = DISCUSSION_VERSION
    elif has_documents:
        prompt_version = "business.v6"
    elif p["start_mode"] == "conversation":
        prompt_version = "business.v3"
    else:
        prompt_version = "business.v2" if inp.kind == "repair" else "studio.v1"
    if checklist_token:
        prefix = "checklist.revalidate" if revalidate else "checklist"
        prompt_version = prefix + (".v2" if has_documents else ".v1")
    if prompt_version in READINESS_DRAFT_VERSIONS:
        stage = "readiness"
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
            job_queue.queued(prompt_version, partial),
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
    elif prompt_version in READINESS_DISCUSSION_VERSIONS:
        partial["history_cutoff"] = message["id"]
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    elif inp.kind in {"generate", "revise", "repair"} and (p["start_mode"] == "conversation" or has_documents):
        cutoff = c.execute("SELECT COALESCE(max(id),0) AS id FROM studio_messages WHERE project_id=%s", (p["id"],)).fetchone()["id"]
        partial.update({"pipeline_version": "planning.v2" if has_documents else "planning.v1", "history_cutoff": cutoff})
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    if has_documents:
        job = c.execute("UPDATE studio_jobs SET partial=%s WHERE id=%s RETURNING *", (Jsonb(partial), job["id"])).fetchone()
    job = draft_prefetch.adopt(c, job)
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
            "SELECT status FROM studio_jobs candidate WHERE project_id=p.id AND status<>'cancelled' AND status<>ALL(%s) "
            "AND (kind<>'discuss' OR (status='failed' AND NOT EXISTS ("
            "SELECT 1 FROM studio_jobs recovered WHERE recovered.project_id=p.id "
            "AND recovered.kind='discuss' AND recovered.status='completed' "
            "AND (recovered.created_at,recovered.id)>(candidate.created_at,candidate.id)"
            "))) ORDER BY created_at DESC,id DESC LIMIT 1"
            ") j ON true WHERE p.owner_id=%s "
            + ("AND p.source_id=%s " if source_id else "")
            + "ORDER BY p.updated_at DESC",
            (job_queue.POLLABLE, job_queue.PREFETCH_STATES, owner, source_id) if source_id
            else (job_queue.POLLABLE, job_queue.PREFETCH_STATES, owner),
        ).fetchall()


@contextmanager
def bounded_project_transaction(message="업무 연결 정보가 잠시 사용 중이에요. 잠시 뒤 업무 대화 시작을 다시 눌러 주세요."):
    try:
        with connect() as c:
            c.execute("SET LOCAL lock_timeout = '3s'")
            yield c
    except LockNotAvailable:
        raise HTTPException(503, message) from None


def project_text(inp):
    return (
        inp.idea.strip() or "첨부 PDF의 업무를 기획해 주세요.",
        inp.title.strip() or (inp.idea.strip() or "PDF 업무 기획").split("\n")[0][:55],
    )


def check_start(c, inp, owner):
    """Unlocked checks before the question goes to the embedding server or a model: ownership or assignment,
    the snapshot link. The locked transaction of insert_project checks everything again."""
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


def start_basis(inp, owner, idea):
    """Embedding, LLM pick and content rerank, with no transaction open; a failure falls back to keyword_graph evidence."""
    vector = planning_vector(inp.code_snapshot_id, idea)
    picks = None
    # A conversation may pick anew; a confirmed preview only reuses its own pick (the fingerprint covers it).
    if vector is not None:
        picks = planning_picks(inp.code_snapshot_id, idea, call=inp.start_mode == "conversation")
    if inp.start_mode != "conversation":
        return vector, picks, None
    # A conversation computes its whole basis here, with no lock held: the publication it pins is immutable,
    # so insert_project only checks access and the pinned snapshot again. Likewise the content rerank.
    rerank_live = settings().ai_mode == "live" and settings().source_content_rerank

    def basis(rerank):
        with connect() as c:
            source, _, snapshot = published_snapshot(c, inp.source_id, inp.source_publication_id, owner)
            return planning_context(source, snapshot, idea, c, vector, picks, rerank)

    if vector is not None and rerank_live:
        return vector, picks, reranked(basis, idea)
    return vector, picks, basis(cached_rerank(idea))


def same_project(c, old, inp, owner, idea, title):
    """A retry of an existing project ID: the stored project, or 404/409 when the owner or request differs."""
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


def insert_project(c, inp, owner, idea, title, vector, picks, context=None):
    """Project, revision 0 and the first job in the caller's transaction, after its ID lock and retry check."""
    initial = empty_snapshot(title)
    consent, scope = None, None
    if inp.source_id:
        # Lock order is project, then source. The forked_from foreign key also locks the origin.
        origin = project(c, inp.forked_from, owner, True) if inp.forked_from else None
        if inp.start_mode == "conversation":
            # No source row lock: the pinned publication cannot change, and the basis was computed outside.
            source, publication, snapshot = published_snapshot(c, inp.source_id, inp.source_publication_id, owner)
            if context is None:
                context = planning_context(source, snapshot, idea, c, vector, picks, cached_rerank(idea))
            if str(inp.code_snapshot_id) != context["snapshot_id"]:
                raise HTTPException(409, "선택한 업무 기준이 다릅니다. 업무를 다시 선택해 주세요.")
            consent, scope = model_consent(), publication["consent_scope"]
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


START_FAILED = "업무 대화를 시작하지 못했습니다. 업무 대화 시작을 다시 눌러 주세요."


def start_view(row):
    return {"id": row["id"], "status": row["status"], "project_id": row["id"] if row["status"] == "completed" else None,
            "error": row["error"] if row["status"] == "failed" else None}


def queue_start(inp, owner, idea, title, response):
    """A published-work conversation: the worker computes the code basis and creates the project (process_start)."""
    payload = inp.model_dump(mode="json")
    with connect() as c:
        # The worker takes the same ID lock before it creates the project.
        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(inp.id),))
        old = c.execute("SELECT * FROM studio_projects WHERE id=%s", (inp.id,)).fetchone()
        if old:
            return same_project(c, old, inp, owner, idea, title)
        start = c.execute("SELECT * FROM studio_project_starts WHERE id=%s", (inp.id,)).fetchone()
        if start and start["owner_id"] != owner:
            raise HTTPException(404, "프로젝트를 찾을 수 없습니다.")
        if start and start["payload"] != payload:
            raise HTTPException(409, "같은 프로젝트 ID가 다른 요청에 사용되었습니다.")
        response.status_code = 202
        if start and start["status"] != "failed":
            return start_view(start)
        check_start(c, inp, owner)
        for attachment_id in inp.attachment_ids:
            if attachments.owned(c, attachment_id, owner)["project_id"]:
                raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
        # A failed start retried with the same request queues again.
        return start_view(c.execute(
            "INSERT INTO studio_project_starts(id,owner_id,payload) VALUES (%s,%s,%s) "
            "ON CONFLICT (id) DO UPDATE SET status='queued',error=NULL,updated_at=now() RETURNING *",
            (inp.id, owner, Jsonb(payload)),
        ).fetchone())


@app.post("/api/projects", status_code=201)
def create_project(inp: ProjectInput, owner: User, response: Response):
    idea, title = project_text(inp)
    if len(idea) < 3 and not inp.attachment_ids:
        raise HTTPException(422, "아이디어를 세 글자 이상 입력해 주세요.")
    if inp.start_mode == "conversation":
        return queue_start(inp, owner, idea, title, response)
    vector = picks = None
    if inp.source_id:
        with connect() as c:
            retry = c.execute("SELECT 1 FROM studio_projects WHERE id=%s", (inp.id,)).fetchone()
            if not retry and c.execute("SELECT 1 FROM studio_project_starts WHERE id=%s", (inp.id,)).fetchone():
                raise HTTPException(409, "같은 프로젝트 ID가 다른 요청에 사용되었습니다.")
            if not retry:
                check_start(c, inp, owner)
        if not retry:
            vector, picks, _ = start_basis(inp, owner, idea)
    with bounded_project_transaction() as c:
        # Lock even an absent UUID so identical client retries serialize.
        c.execute(
            "SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(inp.id),)
        )
        old = c.execute(
            "SELECT * FROM studio_projects WHERE id=%s", (inp.id,)
        ).fetchone()
        if old:
            return same_project(c, old, inp, owner, idea, title)
        if c.execute("SELECT 1 FROM studio_project_starts WHERE id=%s", (inp.id,)).fetchone():
            raise HTTPException(409, "같은 프로젝트 ID가 다른 요청에 사용되었습니다.")
        return insert_project(c, inp, owner, idea, title, vector, picks)


@app.get("/api/projects/starts/{start_id}")
def get_project_start(start_id: UUID, owner: User):
    with connect() as c:
        row = c.execute("SELECT * FROM studio_project_starts WHERE id=%s AND owner_id=%s", (start_id, owner)).fetchone()
    if not row:
        raise HTTPException(404, "업무 대화 시작 요청을 찾을 수 없습니다.")
    return start_view(row)


def process_start(start_id):
    """Worker side of queue_start; the session lock keeps one worker per start, a restart resumes a running one."""
    with session() as lease:
        lease.autocommit = True
        if not lease.execute("SELECT pg_try_advisory_lock(hashtextextended(%s,5)) AS locked", (str(start_id),)).fetchone()["locked"]:
            return
        try:
            _process_start(start_id)
        finally:
            lease.execute("SELECT pg_advisory_unlock(hashtextextended(%s,5))", (str(start_id),))


def _process_start(start_id):
    with connect() as c:
        row = c.execute(
            "UPDATE studio_project_starts SET status='running',attempts=attempts+1,updated_at=now() "
            "WHERE id=%s AND status IN ('queued','running') RETURNING *", (start_id,),
        ).fetchone()
    if not row:
        return

    def finish(status, error=None):
        with connect() as c:
            c.execute("UPDATE studio_project_starts SET status=%s,error=%s,updated_at=now() WHERE id=%s AND status='running'",
                      (status, error, start_id))

    try:
        inp, owner = ProjectInput.model_validate(row["payload"]), row["owner_id"]
        idea, title = project_text(inp)
        # Model calls are at-least-once: a restart or a lock retry computes the basis again.
        vector, picks, context = start_basis(inp, owner, idea)
        with connect() as c:
            # Not a user wait: a busy source row sends the start back to the queue instead of failing it.
            c.execute("SET LOCAL lock_timeout = '3s'")
            c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,1))", (str(inp.id),))
            old = c.execute("SELECT * FROM studio_projects WHERE id=%s", (inp.id,)).fetchone()
            if old:
                same_project(c, old, inp, owner, idea, title)
            else:
                insert_project(c, inp, owner, idea, title, vector, picks, context)
            c.execute("UPDATE studio_project_starts SET status='completed',error=NULL,updated_at=now() WHERE id=%s", (start_id,))
    except LockNotAvailable:
        finish("queued")
    except HTTPException as error:
        finish("failed", str(error.detail)[:500])
    except Exception as error:
        # Do not log requests, model responses or provider exceptions.
        log.warning("project_start_failed start=%s type=%s", start_id, type(error).__name__)
        finish("failed", START_FAILED)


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
            "SELECT * FROM studio_jobs WHERE project_id=%s AND status<>ALL(%s) ORDER BY created_at DESC,id DESC LIMIT 1",
            (project_id, job_queue.PREFETCH_STATES),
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
            planning_pipeline.refresh_proposal_issues(c, proposal)
            proposal["screen_checks"] = screen_review.checks(proposal)
            proposal["screen_actions"] = screen_review.actions(proposal)
            proposal["simulation_repairs"] = proposal["review_answers"].get("_simulation_repairs", {}).get("notes", [])
            proposal["preview_omissions"] = proposal["review_answers"].get("_preview_omissions", {}).get("items", [])
            proposal["validation"] = draft_checklist.validation_status(proposal, job)
            proposal["review_needs_preparation"] = needs_business_review(proposal)
            proposal["review_correction_pending"] = screen_review.has_blocking_edits(proposal)
            proposal["review_items"] = [] if proposal["review_needs_preparation"] else public_review_items(proposal)
            # Only while nothing runs: the review reads the pinned UI catalog, and a running job's draft changes.
            proposal["approval_preview"] = (None if proposal["review_needs_preparation"] or proposal["validation"]["state"] == "running"
                                            or job and job["status"] in job_queue.IN_PROGRESS
                                            else approval_preview(approval_plan(c, project_id, proposal, revision["snapshot"])))
            proposal["review_token"] = draft_checklist.digest(proposal.pop("review_answers"))
            comparison = revision["snapshot"]
            if proposal["job_id"]:
                previous = c.execute("SELECT bp.candidate FROM studio_jobs j JOIN studio_proposals bp ON bp.id=j.base_proposal_id WHERE j.id=%s", (proposal["job_id"],)).fetchone()
                if previous:
                    comparison = previous["candidate"]
            old_blocks = {block["id"]: block for screen in comparison["screens"] for block in review_screen(screen)["blocks"]}
            if comparison["screens"]:
                changed_block_ids = [block["id"] for screen in proposal["candidate"]["screens"] for block in review_screen(screen)["blocks"] if old_blocks.get(block["id"]) != block]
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
        if starting:
            raise HTTPException(409, "현업이 확정한 기획서에서 IT상세검토를 시작해 주세요.")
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
        return queue_analysis(c, p, inp)


def queue_analysis(c, p, inp):
    project_id = p["id"]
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
    try:
        stage_evidence.implementation(snapshot)
    except stage_evidence.DamagedPack as exc:
        raise HTTPException(422, str(exc))
    s = settings()
    report_id = uuid4()
    previous = c.execute("SELECT auto_spec FROM studio_reviews WHERE project_id=%s AND version=%s AND proposal_id IS NULL LIMIT 1",
                         (project_id, version)).fetchone()
    auto_spec = proposal_id is None and (previous["auto_spec"] if previous else not handoff.result(c, project_id, version))
    c.execute(
        "INSERT INTO studio_reviews(id,project_id,target_key,proposal_id,version,snapshot,snapshot_hash,status,provider,model,ai_mode,prompt_version,code_snapshot_id,auto_spec) VALUES (%s,%s,%s,%s,%s,%s,%s,'queued',%s,%s,%s,%s,%s,%s)",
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
            p["code_snapshot_id"], auto_spec,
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
        return queue_retry(c, p, review_id, inp.role)


def queue_retry(c, p, review_id, role):
    project_id = p["id"]
    require_project_source(c, p)
    report = c.execute(
        "SELECT * FROM studio_reviews WHERE id=%s AND project_id=%s FOR UPDATE",
        (review_id, project_id),
    ).fetchone()
    if not report:
        raise HTTPException(404, "검토 결과를 찾을 수 없습니다.")
    if report["proposal_id"] is not None:
        raise HTTPException(409, "확정 기획서에서 검토를 시작해 주세요.")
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
                 (review_id, role, PACK_MISMATCH)).fetchone():
        # Its stored pack can never match again: keep this review under another key and review the target anew.
        roles = [a["role"] for a in c.execute(
            "SELECT role FROM studio_review_agents WHERE review_id=%s", (review_id,)
        ).fetchall()]
        c.execute("UPDATE studio_reviews SET target_key=target_key || ':replaced:' || id WHERE id=%s", (review_id,))
        return create_review(c, p, report["target_key"], report["snapshot"], report["version"], report["proposal_id"], roles)
    row = c.execute(
        "UPDATE studio_review_agents SET status='queued',error=NULL,updated_at=now() WHERE review_id=%s AND role=%s AND status='failed' RETURNING role",
        (review_id, role),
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
        readiness_round = job["prompt_version"] in READINESS_DRAFT_VERSIONS
        if partial.get("critical_questions"):
            for previous in partial.get("decisions", []):
                if previous["round"] == inp.question_round:
                    if previous["answers"] != inp.answers:
                        raise HTTPException(409, "같은 질문 회차에 다른 답변이 제출되었습니다.")
                    return job
            if inp.question_round != partial.get("question_round"):
                raise HTTPException(409, "질문이 변경되었습니다. 현재 질문에 답해 주세요.")
        keys = {q["key"] for q in job["questions"]}
        valid_keys = bool(inp.answers) and inp.answers.keys() <= keys if readiness_round else set(inp.answers) == keys
        if not valid_keys or any(len(v) > 2000 for v in inp.answers.values()):
            raise HTTPException(
                422, "현재 회차 질문에 대한 답변만 전달해 주세요." if readiness_round
                else "모든 질문에 대한 답변 key를 정확히 전달해 주세요."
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
            answered = {key: value for key, value in inp.answers.items() if decided(value)}
            if readiness_round and not answered:
                raise HTTPException(422, "정해진 항목의 답변을 한 가지 이상 입력해 주세요.")
            if not readiness_round and len(answered) < len(inp.answers):
                return job
            text = ("\n\n".join(q["title"] + "\n답변: " + answered[q["key"]] for q in job["questions"] if q["key"] in answered)
                    if readiness_round else "\n".join("답변: " + inp.answers[q["key"]] for q in job["questions"]))
            message = c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s) RETURNING id", (project_id, text)).fetchone()
            partial.setdefault("decisions", []).append({"round": inp.question_round, "answers": inp.answers, "questions": job["questions"], "content": text, "message_id": str(message["id"])})
            if readiness_round:
                partial.pop("native_ui_context", None)
            for key in list(partial):
                if key in {"prd", "features", "flow", "wireframes", "implementation", "implementation_evidence", "revise", "repair", "repair_result", "experience", "experience_repaired", "semantic_initial", "semantic_final", "semantic_validation"}:
                    partial.pop(key)
            row = c.execute("UPDATE studio_jobs SET answers=%s,partial=%s,status=%s,stage=%s,updated_at=now() WHERE id=%s RETURNING *", (Jsonb(inp.answers), Jsonb(partial), job_queue.queued(job["prompt_version"], partial), "readiness" if readiness_round else "policy_check", job_id)).fetchone()
            return job_queue.public_job(row)
        result = c.execute(
            "UPDATE studio_jobs SET answers=%s,status=%s,updated_at=now() WHERE id=%s RETURNING *",
            (Jsonb(inp.answers), job_queue.queued(job["prompt_version"], partial), job_id),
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
        # A draft shown before its post-processing ended (worker.show_draft) goes with the job, as on failure.
        c.execute("DELETE FROM studio_proposals WHERE job_id=%s AND status='pending'", (job_id,))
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
        from . import revision_preview
        edits = revision_preview.edited_expectations(basis, candidate)
        notes = {}
        if edits:
            catalog = native_ui.catalog_for(c, basis["native_ui"])
            paths = {screen["id"]: screen["path"] for screen in catalog["screens"]}
            missing = revision_preview.omissions(basis, candidate, edits, paths)
            if missing:
                notes["_preview_omissions"] = {"items": missing}
        c.execute(
            "UPDATE studio_jobs SET status='completed',updated_at=now() WHERE project_id=%s AND status='waiting_review'",
            (project_id,),
        )
        c.execute(
            "UPDATE studio_proposals SET status='superseded' WHERE project_id=%s AND status='pending'",
            (project_id,),
        )
        return c.execute(
            "INSERT INTO studio_proposals(id,project_id,base_version,candidate,summary,issues,diff,review_answers) VALUES (%s,%s,%s,%s,%s,%s,%s,%s) RETURNING *",
            (
                uuid4(),
                project_id,
                inp.base_version,
                Jsonb(candidate),
                inp.summary,
                Jsonb(issues),
                Jsonb(diff),
                Jsonb(notes),
            ),
        ).fetchone()


class ReviewSelection(Input):
    part_id: str = Field(min_length=1, max_length=50)
    option_index: int = Field(ge=0, lt=4, strict=True)
    detail: str = Field(default="", max_length=1000)


class ReviewAnswerInput(Input):
    token: str = Field(pattern=r"^[0-9a-f]{64}$")
    action: Literal["confirm", "change", "select", "defer"]
    answer: str = Field(default="", max_length=1000)
    selections: list[ReviewSelection] = Field(default_factory=list, max_length=4)


class ReviewApplyInput(Input):
    id: UUID
    token: str = Field(pattern=r"^[0-9a-f]{64}$")


from . import planning_pipeline, simulation_recovery


def needs_business_review(row):
    plan = row["review_answers"].get(business_review.PLAN_KEY, {})
    has_conflict = row.get("job_id") and any(issue["target"] == "planning-semantic" and issue["severity"] == "blocking"
                                             for issue in row["issues"])
    return ((not plan.get("simulation_reviewed") and next(simulation_recovery.edit_fields(row["candidate"]), None) is not None) or
            ("groups" not in plan and (settings().ai_mode == "live" or has_conflict)) or
            business_review.card_upgrade(row) is not None or
            ("screen_checks" not in plan and bool(screen_review.candidates(row["candidate"]))))


def public_review_items(row):
    items = []
    for item in draft_checklist.items(row):
        parts = [{**part, "options": [{key: value for key, value in option.items() if key != "answer"}
                                      for option in part["options"]]} for part in item.get("parts", [])]
        items.append({**{key: value for key, value in item.items() if key != "members"}, "parts": parts})
    return items


def review_basis(c, project_row, row):
    """What business_review.build reads besides the draft (prepare_review, and the worker that made it): the planner's
    rules, and on row the draft job's semantic findings and conflicts. Returns (rules, previous): previous is the draft
    job's partial with its base proposal's answers, or None."""
    messages = c.execute("SELECT content FROM studio_messages WHERE project_id=%s AND role='user' "
                         "ORDER BY id DESC LIMIT 30", (project_row["id"],)).fetchall()
    rules = [project_row["idea"], *(m["content"] for m in reversed(messages) if len(m["content"]) <= 4000)]
    previous = None
    if row["job_id"]:
        previous = c.execute("SELECT j.partial, bp.review_answers FROM studio_jobs j "
                             "LEFT JOIN studio_proposals bp ON bp.id=j.base_proposal_id WHERE j.id=%s",
                             (row["job_id"],)).fetchone()
        if previous and previous["partial"].get("checklist_token"):
            rules.extend(a["answer"] for a in (previous["review_answers"] or {}).values()
                         if a.get("status") == "queued" and a.get("answer"))
            partial = previous["partial"]
            if partial.get("semantic_validation", {}).get("candidate_hash") == draft_checklist.digest(row["candidate"]):
                row["review_conflicts"] = partial.get("checklist_semantic", {}).get("conflicts", [])
        if previous and previous["partial"].get("semantic_left_for_review"):
            row["semantic_left_for_review"] = True  # the worker skipped the repair for these findings
    row["semantic_findings"] = planning_pipeline.saved_semantic_issues(c, row) if row.get("job_id") else []
    return rules, previous


def build_review_plan(row, rules):
    """business_review.build without a lock held; a model or connection failure gives the plan built without it."""
    from httpx import TransportError
    from .generation import ModelError

    config = settings()
    job = {"ai_mode": config.ai_mode, "model": config.model, "provider": config.llm_provider}
    rows = draft_checklist.source_items(row)
    try:
        return business_review.build(row, rows, job, rules)
    except (ModelError, TransportError) as exc:
        logging.getLogger(__name__).warning("Business review projection fell back: proposal=%s error=%s",
                                           row.get("id") or row["job_id"], type(exc).__name__)
        return business_review.build(row, rows, job, rules, fallback=True)


def save_review_plan(c, p, row, plan, previous):
    """The locked part of prepare_review, shared with the worker: p is locked and the pending draft row is unchanged
    since the plan was built. Stores the plan in row's review_answers and starts the correction job it asks for."""
    upgrade = business_review.card_upgrade(row)
    if upgrade:
        if c.execute("SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)",
                     (p["id"], job_queue.IN_PROGRESS)).fetchone():
            raise HTTPException(409, "진행 중인 작업이 끝나면 새 검토 목록을 열 수 있어요.")
    if upgrade == "merge":
        previous_answers = row["review_answers"]
        row["review_answers"] = {key: value for key, value in previous_answers.items() if key.startswith("_")}
        row["review_answers"][draft_checklist.PREVIOUS_REVIEW_ANSWERS] = previous_answers
    if row["candidate"].get("native_ui"):
        catalog = native_ui.catalog_for(c, row["candidate"]["native_ui"])
        for edit in screen_review.optional_field_edits(row["candidate"], catalog):
            plan["text_edits"].append(edit)
            plan["fixes"].append({"target": row["candidate"]["screens"][edit["path"][1]]["id"],
                                  "question": "화면의 입력 기준", "answer": "기획에서 정한 선택 입력 기준을 적용한다."})
            plan["correct_now"] = True
    _, missing = simulation_recovery.repair(row["candidate"])
    plan["simulation_reviewed"] = True
    plan["repair_simulation"] = bool(missing)
    row["review_answers"][business_review.PLAN_KEY] = plan
    merged = [item for item in draft_checklist.items(row) if item["status"] == "queued"
              and len({(member["status"], member["answer"]) for member in item["members"]
                       if member["status"] in {"queued", "confirmed"}}) > 1]
    plan["legacy_answers"] = draft_checklist.batch(merged)
    c.execute("UPDATE studio_proposals SET review_answers=%s WHERE id=%s", (Jsonb(row["review_answers"]), row["id"]))
    # A failed correction is visible as a job error. Don't recursively start
    # another automatic revision of the revision on every visit.
    already_corrected = previous and previous["partial"].get("business_correction")
    if missing or ((plan["correct_now"] or plan["legacy_answers"]) and not already_corrected):
        try:
            with c.transaction():
                start_validation(c, p, row, uuid4())
        except LockNotAvailable:
            # Save the checklist even if the source is busy starting a correction job.
            pass


@app.post("/api/projects/{project_id}/proposals/{proposal_id}/review/prepare")
def prepare_review(project_id: UUID, proposal_id: UUID, owner: User):
    # Only the first opener pays for this projection. No source excerpts or attachment text
    # are used to decide which business questions to ask. A business draft job usually stored the plan already
    # (worker.prepared_review); then this returns without a model call.
    with connect() as c:
        p = project(c, project_id, owner)
        row = c.execute("SELECT * FROM studio_proposals WHERE id=%s AND project_id=%s AND status='pending'",
                        (proposal_id, project_id)).fetchone()
        if not row:
            raise HTTPException(409, "현재 초안을 다시 열어 주세요.")
        if row["job_id"] and c.execute("SELECT 1 FROM studio_jobs WHERE id=%s AND status=ANY(%s)",
                                       (row["job_id"], job_queue.IN_PROGRESS)).fetchone():
            raise HTTPException(409, "초안 보완이 끝나면 검토 질문을 준비할 수 있어요.")
        planning_pipeline.refresh_proposal_issues(c, row)
        if business_review.PLAN_KEY in row["review_answers"] and not needs_business_review(row):
            return {"ready": True}
        check_version(p, row["base_version"])
        require_project_source(c, p, lock=False)
        rules, previous = review_basis(c, p, row)

    plan = build_review_plan(row, rules)

    with bounded_project_transaction("초안에 다른 작업이 진행 중이에요. 잠시 뒤 다시 시도해 주세요.") as c:
        p = project(c, project_id, owner, True)
        current = c.execute("SELECT * FROM studio_proposals WHERE id=%s AND project_id=%s AND status='pending'",
                            (proposal_id, project_id)).fetchone()
        if not current:
            raise HTTPException(409, "현재 초안을 다시 열어 주세요.")
        planning_pipeline.refresh_proposal_issues(c, current)
        if business_review.PLAN_KEY in current["review_answers"] and not needs_business_review(current):
            return {"ready": True}
        check_version(p, current["base_version"])
        require_project_source(c, p, lock=False)
        if any(current[key] != row[key] for key in ("candidate", "issues", "review_answers")):
            raise HTTPException(409, "초안의 검토 내용이 변경됐어요. 다시 열어 주세요.")
        save_review_plan(c, p, row, plan, previous)
        return {"ready": True}


def current_checklist(c, project_id, proposal_id, token):
    row = c.execute("SELECT * FROM studio_proposals WHERE project_id=%s AND id=%s", (project_id, proposal_id)).fetchone()
    if not row:
        raise HTTPException(404, "초안을 찾을 수 없습니다.")
    planning_pipeline.refresh_proposal_issues(c, row)
    if needs_business_review(row):
        raise HTTPException(409, "검토 질문을 먼저 준비해 주세요.")
    if row["status"] != "pending" or draft_checklist.digest(row["review_answers"]) != token:
        raise HTTPException(409, "검토 내용이 변경됐어요. 최신 목록에서 다시 확인해 주세요.")
    if c.execute("SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)", (project_id, job_queue.IN_PROGRESS)).fetchone():
        raise HTTPException(409, "진행 중인 작업이 끝나면 답을 변경할 수 있어요.")
    return row


def start_validation(c, project_row, proposal, job_id, *, revalidate=False):
    request = JobInput.model_construct(id=job_id, kind="revise", base_version=proposal["base_version"],
                request=checklist_evidence.REVALIDATE_REQUEST, base_proposal_id=proposal["id"])
    started = add_job(c, project_row, request, checklist_token=draft_checklist.digest(proposal["review_answers"]), revalidate=revalidate)
    c.execute("UPDATE studio_jobs SET partial=partial || %s WHERE id=%s",
              (Jsonb({"business_correction": True, "revalidate": revalidate}), started["id"]))
    return started


@app.post("/api/projects/{project_id}/proposals/{proposal_id}/review/revalidate")
def revalidate_review(project_id: UUID, proposal_id: UUID, inp: ReviewApplyInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        previous = c.execute("SELECT * FROM studio_jobs WHERE id=%s", (inp.id,)).fetchone()
        if previous:
            if (previous["project_id"] != project_id or previous["base_proposal_id"] != proposal_id
                    or previous["partial"].get("checklist_token") != inp.token or not previous["partial"].get("revalidate")):
                raise HTTPException(409, "같은 실행 ID가 다른 요청에 사용되었습니다.")
            return job_queue.public_job(previous)
        row = current_checklist(c, project_id, proposal_id, inp.token)
        latest = c.execute("SELECT base_proposal_id,partial,status,error FROM studio_jobs WHERE project_id=%s "
                           "AND status<>ALL(%s) ORDER BY created_at DESC,id DESC LIMIT 1",
                           (project_id, job_queue.PREFETCH_STATES)).fetchone()
        validation = draft_checklist.validation_status(row, latest)
        if (any(item["status"] != "confirmed" for item in draft_checklist.items(row))
                or validation["state"] != "blocked" or validation.get("repair_exhausted")):
            raise HTTPException(409, "현재 검토 상태를 다시 확인해 주세요.")
        return start_validation(c, p, row, inp.id, revalidate=True)


class ScreenObservation(Input):
    token: str = Field(pattern=r"^[0-9a-f]{64}$")
    outcome: Literal["unverified", "passed", "failed"]


@app.put("/api/projects/{project_id}/proposals/{proposal_id}/review/screens/{check_id}")
def observe_screen(project_id: UUID, proposal_id: UUID, check_id: str, inp: ScreenObservation, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        row = current_checklist(c, project_id, proposal_id, inp.token)
        check_version(p, row["base_version"])
        if not any(item["id"] == check_id for item in screen_review.checks(row)):
            raise HTTPException(404, "현재 초안에 없는 화면 확인 항목입니다.")
        row["review_answers"].setdefault("_screen_results", {})[check_id] = inp.outcome
        c.execute("UPDATE studio_proposals SET review_answers=%s WHERE id=%s", (Jsonb(row["review_answers"]), proposal_id))
        return {"token": draft_checklist.digest(row["review_answers"])}


@app.put("/api/projects/{project_id}/proposals/{proposal_id}/review/items/{item_id}")
def save_review_answer(project_id: UUID, proposal_id: UUID, item_id: str, inp: ReviewAnswerInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        row = current_checklist(c, project_id, proposal_id, inp.token)
        check_version(p, row["base_version"])
        item = next((x for x in draft_checklist.items(row) if x["id"] == item_id), None)
        if not item:
            raise HTTPException(404, "검토 항목을 찾을 수 없습니다.")
        if inp.action != "select" and inp.selections:
            raise HTTPException(422, "선택한 업무 기준만 전달해 주세요.")
        if inp.action == "confirm" and (item["blocking"] or inp.answer):
            raise HTTPException(422, "수정이 필요한 항목에 답을 입력해 주세요.")
        answer = inp.answer.strip()
        if inp.action == "change" and not answer:
            raise HTTPException(422, "반영할 업무 기준을 입력해 주세요.")
        if inp.action == "defer" and (not item["blocking"] or answer):
            raise HTTPException(422, "결정이 필요한 항목만 보류할 수 있어요.")
        if inp.action == "select":
            parts = item.get("parts", [])
            selected = {choice.part_id: choice for choice in inp.selections}
            if answer or not parts or len(parts) != len(inp.selections) or selected.keys() != {part["id"] for part in parts}:
                raise HTTPException(422, "각 항목의 업무 기준을 선택해 주세요.")
            sentences = []
            for part in parts:
                choice = selected[part["id"]]
                if choice.option_index >= len(part["options"]):
                    raise HTTPException(422, "목록에 표시된 보기에서 선택해 주세요.")
                option = part["options"][choice.option_index]
                detail = choice.detail.strip()
                if bool(detail) != bool(option.get("requires_detail")):
                    raise HTTPException(422, "추가 제한을 지정할 때만 상세 기준을 입력해 주세요.")
                sentences.append(f"{option['answer']}: {detail}" if detail else option["answer"])
            answer = "\n".join(sentences)
            if len(answer) > 1000:
                raise HTTPException(422, "반영할 업무 기준은 1,000자까지 입력할 수 있어요.")
        status = {"confirm": "confirmed", "change": "queued", "select": "queued", "defer": "deferred"}[inp.action]
        for member in item.get("members", [item]):
            row["review_answers"][member["id"]] = {"status": status, "answer": answer, "fingerprint": member["fingerprint"]}
        c.execute("UPDATE studio_proposals SET review_answers=%s WHERE id=%s", (Jsonb(row["review_answers"]), proposal_id))
        return {"items": public_review_items(row), "token": draft_checklist.digest(row["review_answers"])}


@app.post("/api/projects/{project_id}/proposals/{proposal_id}/review/apply")
def apply_review_answers(project_id: UUID, proposal_id: UUID, inp: ReviewApplyInput, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        previous = c.execute("SELECT * FROM studio_jobs WHERE id=%s", (inp.id,)).fetchone()
        if previous:
            if (previous["project_id"], previous["base_proposal_id"], previous["partial"].get("checklist_token")) != (project_id, proposal_id, inp.token):
                raise HTTPException(409, "같은 실행 ID가 다른 요청에 사용되었습니다.")
            return job_queue.public_job(previous)
        row = current_checklist(c, project_id, proposal_id, inp.token)
        items = draft_checklist.items(row)
        if any(item.get("validation_question") and item["status"] not in {"queued", "confirmed"} for item in items):
            raise HTTPException(422, "초안 보완에 필요한 답을 모두 저장해 주세요.")
        answers = draft_checklist.batch(items)
        if not answers:
            raise HTTPException(422, "반영할 변경 사항이 없습니다.")
        request = checklist_evidence.APPLY_PREFIX + "\n\n".join(
            f"{answer['question']}\n선택한 답 · {answer['answer']}" for answer in answers
        )
        job = JobInput.model_construct(id=inp.id, base_version=row["base_version"], kind="revise",
                                      request=request, base_proposal_id=proposal_id)
        return add_job(c, p, job, checklist_token=inp.token)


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
            "WHERE project_id=%s AND status<>ALL(%s) ORDER BY created_at DESC,id DESC LIMIT 1",
            (project_id, job_queue.PREFETCH_STATES),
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


def approval_plan(c, project_id, proposal, before, message_id="preview"):
    """What approving the pending draft stores and what still holds it, without a model call.

    Saved checklist answers are taken as draft_checklist.approval writes them; the rest become decision_notes on the
    stored snapshot. Findings of the draft's model semantic review do not hold approval (they go to IT as check notes).
    Structural, evidence and attachment checks, rerun on the written draft, and unanswered rows still do. When the
    written answers add a blocking error, none is written and every saved answer stays a note."""
    from .planning_pipeline import SEMANTIC_REDO, saved_semantic_issues
    candidate = proposal["candidate"]
    if before.get("implementation_evidence") and "implementation_evidence" not in candidate:
        # Written without the pack (an older API or worker during a rollback): the plan keeps its pack.
        candidate = {**candidate, "implementation_evidence": before["implementation_evidence"]}
    saved = saved_semantic_issues(c, proposal)
    semantic = [issue for issue in saved if issue != SEMANTIC_REDO]
    held = [issue for issue in saved if issue == SEMANTIC_REDO]
    if not proposal.get("job_id"):
        # A manual edit's planning-semantic issues are server checks (e.g. a removed policy), not model findings.
        held += [i for i in proposal["issues"] if i["target"] == "planning-semantic"]

    def checks(snapshot):
        return review(before, snapshot)[0] + attachments.snapshot_issues(c, project_id, snapshot) + held

    issues = checks(candidate)
    drafted = {**proposal, "candidate": candidate, "issues": issues + semantic}
    semantic = screen_review.remaining(proposal, semantic)  # a finding a screen check covers goes to IT in screen_actions
    plan = draft_checklist.approval(drafted, semantic, message_id)
    if plan["written"]:
        known = {(i["target"], i["message"]) for i in issues if i["severity"] == "blocking"}
        after = checks(plan["candidate"])
        if any(i["severity"] == "blocking" and (i["target"], i["message"]) not in known for i in after):
            plan = draft_checklist.approval(drafted, semantic, message_id, write=False)
        else:
            issues = after
    blocked = (any(i["severity"] == "blocking" for i in screen_review.remaining(proposal, issues))
               or screen_review.has_blocking_edits(proposal))
    stored = {key: value for key, value in plan["candidate"].items() if key != "decision_notes"}
    if plan["notes"]:
        stored["decision_notes"] = plan["notes"]
    return {**plan, "candidate": stored, "blocked": blocked}


def approval_preview(plan):
    """The approval_plan a planner sees before confirming: no snapshot, no evidence."""
    return {"ready": not plan["blocked"] and not plan["left"], "written": plan["written"],
            "notes": [{key: note[key] for key in ("kind", "question", "answer")} for note in plan["notes"]]}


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
            if needs_business_review(proposal):
                raise HTTPException(409, "검토 질문을 먼저 준비해 주세요.")
            plan = approval_plan(c, project_id, proposal, before)
            actions = screen_review.actions(proposal)
            token_ok = inp.review_token == draft_checklist.digest(proposal["review_answers"])
            if screen_review.checks(proposal) and not token_ok:
                raise HTTPException(409, "화면 확인 내용이 변경됐어요. 최신 인계 내용을 확인해 주세요.")
            if (plan["written"] or plan["notes"]) and not token_ok:
                raise HTTPException(409, "저장한 답이 변경됐어요. 확정하면 반영될 내용을 다시 확인해 주세요.")
            if plan["blocked"]:
                raise HTTPException(409, "초안 검증이 끝난 후 확정할 수 있어요.")
            if plan["left"]:
                raise HTTPException(409, "검토 목록에서 남은 항목을 확인해 주세요.")
            if plan["rows"] and not inp.acknowledge_warnings:
                raise HTTPException(409, "경고와 가정을 확인한 후 승인해 주세요.")
            if plan["written"]:
                # The policies the answers confirm cite this message, as an apply job's policies cite its request.
                message = c.execute(
                    "INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user',%s) RETURNING id",
                    (project_id, checklist_evidence.APPROVE_PREFIX + "\n\n".join(
                        f"{row['question']}\n선택한 답 · {row['after']}" for row in plan["written"])),
                ).fetchone()
                plan = approval_plan(c, project_id, proposal, before, str(message["id"]))
            candidate = plan["candidate"]
            version = p["current_version"] + 1
            c.execute(
                "INSERT INTO studio_revisions(project_id,version,snapshot,summary,screen_actions) VALUES (%s,%s,%s,%s,%s)",
                (
                    project_id,
                    version,
                    Jsonb(candidate),
                    proposal["summary"], Jsonb(actions),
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
        draft_prefetch.drop(c, project_id)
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
    if s.get("decision_notes"):
        lines += ["", "# 현업 결정 메모 (IT 단계에서 반영)"]
        for note in s["decision_notes"]:
            lines += ([f"- IT 반영 필요 · {note['question']}", f"  - 현업 답: {note['answer']}"] if note["kind"] == "answer"
                      else [f"- IT 확인 필요 · {note['question']}"])
    return "\n".join(lines + source_markdown(s))


@app.get("/api/projects/{project_id}/revisions/{version}/export")
def export(
    project_id: UUID,
    version: int,
    owner: User,
    format: Literal["json", "markdown", "pdf", "handoff", "spec"] = "markdown",
):
    if format == "pdf":
        with connect() as c:
            p = project(c, project_id, owner)
            snapshot = handoff.revision(c, project_id, version)
            runtime = project_runtime(c, p, snapshot)
            previous = c.execute(
                "SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s",
                (project_id, version - 1),
            ).fetchone()
            actions = handoff.screen_actions(c, project_id, version)
        return handoff.pdf_document(snapshot, version, actions, previous["snapshot"] if previous else None,
                                    runtime=runtime, code_snapshot_id=p["code_snapshot_id"])
    if format in ("handoff", "spec"):
        with connect() as c:
            project(c, project_id, owner)
            return handoff.document(c, project_id, version, format, handoff.revision(c, project_id, version))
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

@app.get("/api/projects/{project_id}/revisions/{version}/handoff")
def handoff_status(project_id: UUID, version: int, owner: User):
    with connect() as c:
        project(c, project_id, owner)
        return handoff.status(c, project_id, version)


@app.post("/api/projects/{project_id}/revisions/{version}/handoff")
def start_handoff(project_id: UUID, version: int, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        require_project_source(c, p)
        return handoff.status(c, project_id, version, start=True)


@app.post("/api/projects/{project_id}/revisions/{version}/handoff/decision")
def decide_handoff(project_id: UUID, version: int, inp: spec_workflow.Decision, owner: User):
    with connect() as c:
        project(c, project_id, owner, True)
        if inp.operation != "keep_policy":
            require_spec_access(c, owner)
        return spec_workflow.decide(c, project_id, version, owner, inp)


class HandoffAnswers(Input):
    answers: dict[str, str]


@app.post("/api/projects/{project_id}/revisions/{version}/handoff/answers")
def propose_handoff_answers(project_id: UUID, version: int, inp: HandoffAnswers, owner: User):
    with connect() as c:
        p = project(c, project_id, owner, True)
        require_project_source(c, p)
        check_version(p, version)
        if c.execute("SELECT 1 FROM studio_proposals WHERE project_id=%s AND status='pending'", (project_id,)).fetchone():
            raise HTTPException(409, "진행 중인 수정안을 먼저 처리해 주세요.")
        if c.execute("SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)", (project_id, job_queue.IN_PROGRESS)).fetchone():
            raise HTTPException(409, "진행 중인 작업이 있습니다.")
        before = handoff.revision(c, project_id, version)
        row = handoff.status(c, project_id, version)
        if not row or not row["questions"] or set(inp.answers) != set(row["questions"]):
            raise HTTPException(409, "현재 확정본의 보완 질문을 모두 확인해 주세요.")
        candidate = handoff.apply_answers(c, project_id, before, row["questions"], inp.answers)
        issues, diff = review(before, candidate)
        issues += attachments.snapshot_issues(c, project_id, candidate)
        return c.execute(
            "INSERT INTO studio_proposals(id,project_id,base_version,candidate,summary,issues,diff) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
            (uuid4(), project_id, version, Jsonb(candidate), "IT상세검토 보완 답변", Jsonb(issues), Jsonb(diff)),
        ).fetchone()
