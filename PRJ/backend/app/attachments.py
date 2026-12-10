"""Private PDF uploads. Model calls run only after a message claims a file."""
import asyncio
import hashlib
import io
import logging
from pathlib import Path
from urllib.parse import quote
from uuid import UUID
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from psycopg.types.json import Jsonb
from pypdf import PdfReader
from .auth import current_user
from .config import settings
from .db import connect, session
from .document_schema import DocumentAnalysis, DocumentSource

router = APIRouter(prefix="/api/attachments", tags=["attachments"])
MAX_BYTES = 10 * 1024 * 1024
MAX_BODY = MAX_BYTES + 1024 * 1024
VERSION = "document.v1"
log = logging.getLogger(__name__)


class UploadLimit:
    """Bound actual multipart bytes even when Content-Length is absent."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["path"].rstrip("/") != "/api/attachments" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        length = dict(scope["headers"]).get(b"content-length", b"0")
        if length.isdigit() and int(length) > MAX_BODY:
            return await JSONResponse({"detail": "PDF는 파일당 10MB까지 첨부할 수 있습니다."}, status_code=413)(scope, receive, send)
        size = 0
        async def bounded_receive():
            nonlocal size
            message = await receive()
            size += len(message.get("body", b""))
            if size > MAX_BODY:
                raise HTTPException(413, "PDF는 파일당 10MB까지 첨부할 수 있습니다.")
            return message
        await self.app(scope, bounded_receive, send)


def path_for(attachment_id):
    return settings().attachments_dir / (str(UUID(str(attachment_id))) + ".pdf")


def public(row):
    return {key: row[key] for key in ("id", "filename", "size_bytes", "page_count", "status", "analysis", "error", "created_at")}


def owned(c, attachment_id, owner, lock=False):
    row = c.execute("SELECT * FROM studio_attachments WHERE id=%s AND owner_id=%s" + (" FOR UPDATE" if lock else ""),
                    (attachment_id, owner)).fetchone()
    if not row:
        raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
    return row


def cleanup():
    # API owns writes to the volume. Lock rows before removing their files so send/expiry serialize.
    with connect() as c:
        expired = c.execute("DELETE FROM studio_attachments WHERE project_id IS NULL AND created_at < now()-interval '24 hours' RETURNING id").fetchall()
        for row in expired:
            path_for(row["id"]).unlink(missing_ok=True)


async def maintenance():
    while True:
        try:
            await asyncio.to_thread(cleanup)
        except Exception:
            log.error("Temporary attachment cleanup failed")
        await asyncio.sleep(3600)


def write_access(owner):
    if settings().auth_mode == "mock":
        return
    from .accounts import require
    with connect() as c:
        try:
            require(c, owner, "plans.create")
        except HTTPException as exc:
            if exc.status_code != 403:
                raise
            require(c, owner, "plans.edit")


@router.post("", status_code=201)
async def upload(id: UUID = Form(), file: UploadFile = File(), owner: str = Depends(current_user)):
    write_access(owner)
    data = await file.read(MAX_BYTES + 1)
    await file.close()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "PDF는 파일당 10MB까지 첨부할 수 있습니다.")
    return await asyncio.to_thread(store_pdf, id, data, file.filename, owner)


def store_pdf(id, data, filename, owner):
    name = (filename or "document.pdf").replace("\\", "/").split("/")[-1][:200]
    if not name.lower().endswith(".pdf") or not data.startswith(b"%PDF-"):
        raise HTTPException(422, "PDF 파일만 첨부할 수 있습니다.")
    try:
        reader = PdfReader(io.BytesIO(data), strict=True)
        if reader.is_encrypted:
            raise HTTPException(422, "암호화된 PDF는 암호를 해제한 뒤 첨부해 주세요.")
        pages = len(reader.pages)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "손상되었거나 읽을 수 없는 PDF입니다.") from None
    if not 1 <= pages <= 30:
        raise HTTPException(422, "PDF는 파일당 1~30쪽까지 첨부할 수 있습니다.")
    sha = hashlib.sha256(data).hexdigest()
    cleanup()
    with connect() as c:
        c.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,3))", (str(id),))
        old = c.execute("SELECT * FROM studio_attachments WHERE id=%s", (id,)).fetchone()
        if old:
            if old["owner_id"] != owner:
                raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
            if (old["sha256"], old["filename"]) != (sha, name):
                raise HTTPException(409, "같은 첨부 ID가 다른 파일에 사용되었습니다.")
            return public(old)
        path = path_for(id)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Files are private and filenames never become filesystem paths.
        with path.open("wb") as stream:
            stream.write(data)
        path.chmod(0o600)
        try:
            row = c.execute("INSERT INTO studio_attachments(id,owner_id,filename,size_bytes,page_count,sha256) VALUES (%s,%s,%s,%s,%s,%s) RETURNING *",
                            (id, owner, name, len(data), pages, sha)).fetchone()
        except Exception:
            path.unlink(missing_ok=True)
            raise
    return public(row)


@router.get("/{attachment_id}")
def get(attachment_id: UUID, owner: str = Depends(current_user)):
    with connect() as c:
        return public(owned(c, attachment_id, owner))


@router.get("/{attachment_id}/content")
def content(attachment_id: UUID, owner: str = Depends(current_user)):
    with connect() as c:
        row = owned(c, attachment_id, owner)
    path = path_for(attachment_id)
    if not path.is_file():
        raise HTTPException(404, "첨부 원본을 찾을 수 없습니다.")
    return FileResponse(path, media_type="application/pdf", headers={
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(row["filename"]),
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.delete("/{attachment_id}")
def remove(attachment_id: UUID, owner: str = Depends(current_user)):
    write_access(owner)
    with connect() as c:
        row = owned(c, attachment_id, owner, True)
        if row["project_id"]:
            raise HTTPException(409, "전송한 PDF는 대화 기록으로 보존됩니다.")
        c.execute("DELETE FROM studio_attachments WHERE id=%s", (attachment_id,))
        path_for(attachment_id).unlink(missing_ok=True)
    return {"deleted": True}


def bind(c, ids, p, message_id):
    for attachment_id in sorted(ids, key=str):
        row = owned(c, attachment_id, p["owner_id"], True)
        if row["project_id"] and row["project_id"] != p["id"]:
            raise HTTPException(404, "첨부 파일을 찾을 수 없습니다.")
        if not row["project_id"]:
            c.execute("UPDATE studio_attachments SET project_id=%s,message_id=%s WHERE id=%s", (p["id"], message_id, attachment_id))


def pinned(c, project_id):
    return [str(row["id"]) for row in c.execute("SELECT id FROM studio_attachments WHERE project_id=%s ORDER BY message_id,id", (project_id,)).fetchall()]


def source(row):
    return DocumentSource.model_validate({**{key: row[key] for key in ("filename", "sha256", "provider", "model", "ai_mode", "prompt_version", "analysis")}, "id": str(row["id"])}).model_dump(mode="json")


def prepare(job, persist, completion):
    """Checkpoint each immutable file; the job advisory lock already serializes its project."""
    if job["partial"].get("document_prompt_version", VERSION) != VERSION:
        raise RuntimeError("지원되지 않는 PDF 분석 지침 버전입니다.")
    documents = []
    ids = job["partial"].get("document_ids", [])
    for index, attachment_id in enumerate(ids):
        # Session lock serializes a cancelled job still finishing its call and its replacement.
        # Autocommit keeps the model call outside a DB transaction; closing the lease releases the lock.
        with session() as lease:
            lease.autocommit = True
            lease.execute("SELECT pg_advisory_lock(hashtextextended(%s,4))", (str(attachment_id),))
            with connect() as c:
                row = c.execute("SELECT * FROM studio_attachments WHERE id=%s AND project_id=%s", (attachment_id, job["project_id"])).fetchone()
            if not row:
                raise RuntimeError("기획에 고정된 PDF를 찾을 수 없습니다.")
            if row["status"] != "ready":
                job["partial"]["document_progress"] = {"current": index + 1, "total": len(ids), "filename": row["filename"]}
                if not persist(job["id"], stage="documents", partial=job["partial"]):
                    raise RuntimeError("생성이 취소되었습니다.")
                with connect() as c:
                    c.execute("UPDATE studio_attachments SET status='analyzing',error=NULL,provider=%s,model=%s,ai_mode=%s,prompt_version=%s WHERE id=%s",
                              (job["provider"], job["model"], job["ai_mode"], VERSION, attachment_id))
                try:
                    data = path_for(attachment_id).read_bytes()
                    if hashlib.sha256(data).hexdigest() != row["sha256"]:
                        raise RuntimeError("PDF 원본이 변경되었거나 손상되었습니다.")
                    if job["ai_mode"] == "mock":
                        reader = PdfReader(io.BytesIO(data))
                        pages = [{"page": n + 1, "text": p.extract_text() or "", "requirements": [], "visuals": [],
                                  "uncertainties": [] if p.extract_text() else ["예시 모드에서는 스캔 문자를 판독하지 않습니다."]} for n, p in enumerate(reader.pages)]
                        analysis, usage = {"summary": "PDF 업무 자료: " + row["filename"], "pages": pages}, {"stage": "documents", "mode": "mock"}
                    else:
                        analysis, usage = completion("documents", {"filename": row["filename"], "page_count": row["page_count"]}, job,
                            document_prompt(), DocumentAnalysis, VERSION, max_tokens=32000, file=(row["filename"], data))
                    analysis = DocumentAnalysis.model_validate(analysis).model_dump()
                    if sorted(page["page"] for page in analysis["pages"]) != list(range(1, row["page_count"] + 1)):
                        raise RuntimeError("PDF 페이지 분석이 누락되거나 중복되었습니다. 다시 시도해 주세요.")
                    with connect() as c:
                        row = c.execute("UPDATE studio_attachments SET status='ready',analysis=%s,error=NULL,usage=%s WHERE id=%s RETURNING *",
                                        (Jsonb(analysis), Jsonb(usage), attachment_id)).fetchone()
                    job["usage"].append({**usage, "attachment_id": attachment_id})
                    if not persist(job["id"], usage=job["usage"]):
                        raise RuntimeError("생성이 취소되었습니다.")
                except Exception as exc:
                    from .generation import ModelError
                    reason = str(exc) if isinstance(exc, ModelError) else "원본과 현재 모델의 PDF 지원·연결을 확인해 주세요."
                    job["usage"].append({"stage": "documents", "attachment_id": attachment_id, "failed": True, "tokens": (getattr(exc, "usage", None) or {}).get("tokens", {})})
                    persist(job["id"], usage=job["usage"])
                    with connect() as c:
                        c.execute("UPDATE studio_attachments SET status='failed',error=%s WHERE id=%s AND status<>'ready'", ("PDF 분석에 실패했습니다. " + reason, attachment_id))
                    raise RuntimeError(f"PDF 분석 실패: {row['filename']}. {reason}") from exc
            documents.append(source(row))
    return documents


def document_prompt():
    path = Path(__file__).resolve().parents[2] / "prompts/document.v1.md"
    return (path if path.exists() else Path("/prompts/document.v1.md")).read_text()


def snapshot_issues(c, project_id, snapshot):
    documents = snapshot.get("document_sources") or []
    for doc in documents:
        row = c.execute("SELECT * FROM studio_attachments WHERE id=%s AND project_id=%s AND status='ready'", (doc["id"], project_id)).fetchone()
        if not row or source(row) != doc:
            return [{"severity": "blocking", "target": "planning", "message": "문서 근거가 보관된 PDF 분석과 일치하지 않습니다."}]
    return []
