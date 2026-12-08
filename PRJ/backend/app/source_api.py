from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from psycopg import Error as DatabaseError
from pydantic import Field
from psycopg.types.json import Jsonb

from . import source_knowledge, native_ui
from .auth import current_user
from .config import settings
from .db import connect
from .repositories import EMBED, RepositoryError, analysis_version, github_url, local_path, planning_context, planning_picks, planning_vector, reranked, resolve, schedule
from .role_reviews import snapshot_hash
from .schema import StrictModel, DesignProfile
from .design import extract_design
from .accounts import audit, is_administrator

router = APIRouter(prefix="/api/sources")
User = Annotated[str, Depends(current_user)]


class SourceInput(StrictModel):
    prepare_ui: bool = Field(default=False, description="live에서는 항상 원본 준비를 적용합니다. mock의 v1 검증 호출만 false를 사용할 수 있습니다.")
    name: str = Field(min_length=1, max_length=150)
    description: str = Field(default="", max_length=1000)
    kind: Literal["local", "github"]
    repository: str = Field(min_length=1, max_length=300)
    ref: str = Field(min_length=1, max_length=250)
    analysis_paths: list[str] = Field(default_factory=list, max_length=12)


class PreviewInput(StrictModel):
    idea: str = Field(min_length=3, max_length=8000)


class PublicationPreviewInput(StrictModel):
    design_profile: DesignProfile | None = None


class ConsentModel(StrictModel):
    provider: str
    model: str


class PublishInput(StrictModel):
    snapshot_id: UUID
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")
    design_profile: DesignProfile
    # What the confirmation screen showed: the previewed model and consent scope, checked against the server's.
    consent_scope: str | None = None
    model: ConsentModel | None = None


def owned_source(c, source_id, owner, *, lock=False):
    source = c.execute(
        "SELECT * FROM studio_sources WHERE id=%s AND owner_id=%s" + (" FOR UPDATE" if lock else ""),
        (source_id, owner),
    ).fetchone()
    if not source:
        raise HTTPException(404, "기준 프로젝트를 찾을 수 없습니다.")
    return source


def assignable_source(c, source_id: UUID, actor: str, *, lock: bool = False) -> dict:
    source = c.execute("SELECT * FROM studio_sources WHERE id=%s" + (" FOR UPDATE" if lock else ""), (source_id,)).fetchone()
    if not source or (source["owner_id"] != actor and not (
            source["publication_id"] and settings().auth_mode == "supabase" and is_administrator(c, actor))):
        raise HTTPException(404, "기준 프로젝트를 찾을 수 없습니다.")
    return source


def code_snapshot(c, source_id, snapshot_id):
    result = c.execute(
        "SELECT * FROM studio_code_snapshots WHERE id=%s AND source_id=%s",
        (snapshot_id, source_id),
    ).fetchone()
    if not result:
        raise HTTPException(404, "코드 스냅샷을 찾을 수 없습니다.")
    return result


def ready_snapshot(c, source_id, snapshot_id, owner):
    source = owned_source(c, source_id, owner)
    snapshot = code_snapshot(c, source_id, snapshot_id)
    if snapshot["status"] != "ready":
        raise HTTPException(409, "코드 분석이 준비된 후 기획을 시작해 주세요.")
    native_ui.require_ready(c, source, snapshot_id)
    return source, snapshot


def ready_basis(c, source_id, snapshot_id, owner, idea, vector=EMBED, picks=None, rerank=None):
    source, snapshot = ready_snapshot(c, source_id, snapshot_id, owner)
    return planning_context(source, snapshot, idea, c, vector, picks, rerank)


# What a code-transfer confirmation covers. Recorded on each project (and publication); "plan+api_spec_pack.v1"
# adds the extra API spec excerpts from the same snapshot, "plan+stage_packs.v2" also those of the implementation
# plan and role reviews. Older rows (NULL) covered planning evidence only.
CONSENT_SCOPE = "plan+stage_packs.v2"
API_SPEC_SCOPES = ("plan+api_spec_pack.v1", CONSENT_SCOPE, native_ui.CONSENT_SCOPE)


def source_fingerprint(context, consent, idea):
    return snapshot_hash([context, consent, idea, CONSENT_SCOPE])


SCOPE_CHANGED = "코드 전송 범위 안내가 바뀌었습니다. 미리보기를 다시 확인해 주세요."


def check_confirmed_scope(scope, model=None, *, check_model=False):
    """The client must echo the consent scope (and, when asked, the model) of the preview it showed."""
    if scope != CONSENT_SCOPE or (check_model and model != model_consent()):
        raise HTTPException(409, SCOPE_CHANGED)


def model_consent():
    s = settings()
    return {"provider": s.llm_provider, "model": s.model} if s.ai_mode == "live" else None


def require_code_consent(project):
    consent = model_consent()
    if consent and project["code_snapshot_id"] and project["code_model_consent"] != consent:
        raise HTTPException(409, "현재 AI 설정에서 코드 전송을 확인한 새 기획 작업을 시작해 주세요.")


def accessible_source(c, source_id, owner, *, lock=False):
    # Lock the same source row for grants, revocations and new AI requests.
    source = c.execute("SELECT * FROM studio_sources WHERE id=%s" + (" FOR UPDATE" if lock else ""), (source_id,)).fetchone()
    if not source or (source["owner_id"] != owner and not (
        source["publication_id"] and c.execute(
            "SELECT 1 FROM studio_source_assignments WHERE source_id=%s AND account_id=%s", (source_id, owner)
        ).fetchone()
    )):
        raise HTTPException(404, "배정된 업무를 찾을 수 없습니다. 업무 담당자에게 배정을 요청해 주세요.")
    return source


def project_source_access(c, p):
    if not p["source_id"]:
        return {"can_use": True, "can_manage": False}
    source = c.execute("SELECT owner_id,publication_id FROM studio_sources WHERE id=%s", (p["source_id"],)).fetchone()
    manages = bool(source and source["owner_id"] == p["owner_id"])
    assigned = bool(source and source["publication_id"] and c.execute(
        "SELECT 1 FROM studio_source_assignments WHERE source_id=%s AND account_id=%s", (p["source_id"], p["owner_id"])
    ).fetchone())
    return {"can_use": manages or assigned, "can_manage": manages}


def require_project_source(c, p, *, lock=True):
    if p["source_id"]:
        accessible_source(c, p["source_id"], p["owner_id"], lock=lock)


def source_view(row):
    return {k: v for k, v in row.items() if k != "owner_id"}


def publication_preview(c, source, snapshot_id, profile=None):
    snapshot = code_snapshot(c, source["id"], snapshot_id)
    if snapshot["status"] != "ready":
        raise HTTPException(409, "업무 분석이 준비된 후 게시해 주세요.")
    native = native_ui.require_ready(c, source, snapshot_id)
    consent_scope = native_ui.CONSENT_SCOPE if native else CONSENT_SCOPE
    analysis = snapshot["analysis"]
    profile = profile.model_dump() if profile else extract_design(analysis)
    paths = {entry["path"] for entry in analysis["manifest"]}
    if not set(profile["evidence"]) <= paths:
        raise HTTPException(422, "디자인 근거는 분석된 파일에서만 선택할 수 있습니다.")
    scope = sorted(analysis["manifest"], key=lambda item: item["path"])
    consent = model_consent()
    context = planning_context(source, snapshot, source["name"] + " " + source["description"])
    fingerprint_parts = [str(source["id"]), str(snapshot_id), scope, consent, profile, consent_scope]
    if native:
        fingerprint_parts.append(native_ui.basis(native))
    fingerprint = snapshot_hash(fingerprint_parts)
    from .ui_runtime import ui_runtime
    native_screen = next((screen for screen in native["catalog"]["screens"] if "ProductionPlanEntryPage" in screen["path"]), native["catalog"]["screens"][0]) if native else None
    return {"context": context, "model": consent, "fingerprint": fingerprint,
            "ui_runtime": ui_runtime(snapshot_id, native_ui.basis(native)) if native else None,
            "ui_screen": {"id": "sample", "node_id": "sample", "title": native_screen["title"], "device": "desktop", "blocks": [], "source_screen_id": native_screen["id"], "native_changes": []} if native_screen else None,
            "scope": scope, "design_profile": profile, "consent_scope": consent_scope,
            "ui_basis": native_ui.basis(native) if native else None,
            "ui_scope": [{"id": screen["id"], "path": screen["path"], "title": screen["title"], "labels": [element["label"] for element in screen["elements"]]} for screen in native["catalog"]["screens"] if not screen.get("source_only")] if native else []}


def published_snapshot(c, source_id, publication_id, owner, *, lock=False):
    source = accessible_source(c, source_id, owner, lock=lock)
    publication = c.execute(
        "SELECT * FROM studio_source_publications WHERE id=%s AND source_id=%s",
        (publication_id, source_id),
    ).fetchone()
    if not publication:
        raise HTTPException(404, "게시된 업무를 찾을 수 없습니다.")
    if source["publication_id"] != publication["id"]:
        raise HTTPException(409, "업무 기준이 변경되었습니다. 업무를 다시 선택해 주세요.")
    if publication["consent"] != model_consent():
        raise HTTPException(409, "AI 연결 설정이 변경되었습니다. 업무 연결 설정에서 다시 게시해 주세요.")
    native_ui.require_ready(c, source, publication["snapshot_id"], publication)
    return source, publication, code_snapshot(c, source_id, publication["snapshot_id"])


def published_basis(c, source_id, publication_id, owner, idea, vector=EMBED, picks=None, rerank=None):
    source, publication, snapshot = published_snapshot(c, source_id, publication_id, owner, lock=True)
    return planning_context(source, snapshot, idea, c, vector, picks, rerank), publication


@router.get("")
def list_sources(owner: User):
    with connect() as c:
        rows = c.execute(
                "SELECT s.*, cs.commit_sha, cs.analysis_version, cs.status, cs.error, "
                "cs.analysis->>'knowledge_status' AS knowledge_status, "
                "pub.ui_preparation_id AS published_ui_id, pub.snapshot_id AS published_snapshot_id, pub.design_profile, pub.consent AS published_model, pub.created_at AS published_at "
                "FROM studio_sources s LEFT JOIN studio_code_snapshots cs ON cs.id=s.current_snapshot_id "
                "LEFT JOIN studio_source_publications pub ON pub.id=s.publication_id "
                "WHERE s.owner_id=%s OR (s.publication_id IS NOT NULL AND EXISTS "
                "(SELECT 1 FROM studio_source_assignments a WHERE a.source_id=s.id AND a.account_id=%s)) "
                "ORDER BY s.created_at DESC", (owner, owner),
            ).fetchall()
        result = []
        for row in rows:
            manages = row["owner_id"] == owner
            # Assignees get publication metadata, never repository paths, errors,
            # analysis or draft settings. Generation reads the approved basis internally.
            view = source_view(row) if manages else {key: row[key] for key in (
                "id", "name", "description", "publication_id", "published_snapshot_id", "published_model", "published_at"
            )}
            preparation = native_ui.summary(c, row)
            if preparation and not manages:
                preparation = {key: preparation.get(key) for key in ("id", "status", "stage", "error", "retryable", "total_screens", "verified_screens")}
            if preparation and not manages and preparation.get("error"):
                preparation["error"] = "원본 UI 준비에 실패했습니다. 업무 담당자에게 연결 준비 확인을 요청해 주세요."
            result.append({**view, "can_manage": manages, "ui_preparation": preparation,
                           "ui_republish_required": bool(preparation and row["published_ui_id"] != preparation["id"])})
        return result


@router.get("/assignable")
def list_assignable_sources(owner: User):
    with connect() as c:
        everyone = settings().auth_mode == "supabase" and is_administrator(c, owner)
        return c.execute(
            "SELECT s.id, s.name, s.description, pub.created_at AS published_at FROM studio_sources s "
            "JOIN studio_source_publications pub ON pub.id=s.publication_id "
            "WHERE (%s OR s.owner_id=%s) ORDER BY s.created_at DESC", (everyone, owner)).fetchall()


@router.get("/{source_id}/assignments")
def list_assignments(source_id: UUID, owner: User):
    with connect() as c:
        assignable_source(c, source_id, owner)
        return c.execute("SELECT account_id,created_at FROM studio_source_assignments WHERE source_id=%s ORDER BY created_at", (source_id,)).fetchall()


@router.put("/{source_id}/assignments/{account_id}")
def assign_source(source_id: UUID, account_id: str, owner: User):
    if not 1 <= len(account_id) <= 100 or account_id.strip() != account_id:
        raise HTTPException(422, "계정 식별자를 확인해 주세요.")
    with connect() as c:
        source = assignable_source(c, source_id, owner, lock=True)
        if not source["publication_id"]:
            raise HTTPException(409, "게시된 업무만 배정할 수 있습니다.")
        if settings().auth_mode == 'supabase' and not c.execute(
            "SELECT 1 FROM studio_accounts WHERE id=%s AND active AND provisioning_status='ready'", (account_id,)
        ).fetchone():
            raise HTTPException(404, '사용 가능한 계정을 찾을 수 없습니다.')
        changed = c.execute("INSERT INTO studio_source_assignments(source_id,account_id,assigned_by) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING RETURNING account_id", (source_id, account_id, owner)).fetchone()
        if changed and settings().auth_mode == 'supabase':
            audit(c, owner, '업무 배정', account_id, source['name'])
        return {"account_id": account_id, "assigned": True}


@router.delete("/{source_id}/assignments/{account_id}")
def unassign_source(source_id: UUID, account_id: str, owner: User):
    with connect() as c:
        source = assignable_source(c, source_id, owner, lock=True)
        changed = c.execute("DELETE FROM studio_source_assignments WHERE source_id=%s AND account_id=%s RETURNING account_id", (source_id, account_id)).fetchone()
        if changed and settings().auth_mode == 'supabase':
            audit(c, owner, '업무 배정 해제', account_id, source['name'])
        return {"account_id": account_id, "assigned": False}


@router.post("", status_code=201)
def register_source(inp: SourceInput, owner: User):
    prepare_ui = inp.prepare_ui or settings().ai_mode == "live"
    try:
        repository = (github_url(inp.repository.strip()) if inp.kind == "github"
                      else local_path(inp.repository.strip()).relative_to(
                          settings().local_repository_root_resolved
                      ).as_posix())
    except RepositoryError as error:
        raise HTTPException(422, str(error)) from None
    paths = []
    for value in inp.analysis_paths:
        value = value.strip()
        parts = PurePosixPath(value).parts
        if (not parts or value.startswith("/") or ".." in parts or len(value) > 200
                or any(ch in value for ch in ("\\", "\0", "\n", "\r"))):
            raise HTTPException(422, "분석 우선 경로는 저장소 내부의 상대 경로여야 합니다.")
        paths.append(PurePosixPath(value).as_posix())
    name, ref = inp.name.strip(), inp.ref.strip()
    if not name or not ref:
        raise HTTPException(422, "이름과 브랜치를 입력해 주세요.")
    with connect() as c:
        result = c.execute(
            "INSERT INTO studio_sources(id,owner_id,name,description,kind,repository,ref,analysis_paths,prepare_ui) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (owner_id,kind,repository,ref) DO NOTHING RETURNING *",
            (uuid4(), owner, name, inp.description.strip(), inp.kind, repository, ref, paths, prepare_ui),
        ).fetchone()
        if not result:
            raise HTTPException(409, "이미 같은 저장소와 브랜치가 등록되었습니다.")
        if prepare_ui and settings().auth_mode == "supabase" and not is_administrator(c, owner):
            raise HTTPException(403, "원본 UI 업무 연결은 admin(IT)만 수행할 수 있습니다.")
        native_ui.enqueue(c, result)
        return {**source_view(result), "ui_preparation": native_ui.summary(c, result)}


@router.post("/{source_id}/analyze")
def refresh_source(source_id: UUID, owner: User):
    with connect() as c:
        source = owned_source(c, source_id, owner)
    message = None
    try:
        sha, dirty = resolve(source)
    except (RepositoryError, OSError) as error:
        message = str(error) if isinstance(error, RepositoryError) else "저장소에 접근할 수 없습니다."
    with connect() as c:
        current_source = owned_source(c, source_id, owner, lock=True)
        if any(source.get(key) != current_source.get(key)
               for key in ("kind", "repository", "ref", "current_snapshot_id")):
            return {"status": "stale"}
        source = current_source
        if message is not None:
            c.execute("UPDATE studio_sources SET last_error=%s WHERE id=%s", (message, source_id))
            return {"status": "failed", "error": message}
        if native_ui.applies(source):
            current = source["current_snapshot_id"] and c.execute(
                "SELECT commit_sha,analysis_version FROM studio_code_snapshots WHERE id=%s", (source["current_snapshot_id"],)).fetchone()
            changed = (dirty or not current or current["commit_sha"] != sha
                       or current["analysis_version"].split(".retry-", 1)[0] != analysis_version(source))
            c.execute("UPDATE studio_sources SET last_error=NULL,working_tree_dirty=%s WHERE id=%s", (dirty, source_id))
            row = native_ui.enqueue(c, source, resolve_new=changed)
            return {"id": row["snapshot_id"], "status": "queued", "ui_preparation": native_ui.summary(c, source)}
        snapshot = schedule(c, source, sha, dirty)
        c.execute(
            "UPDATE studio_sources SET current_snapshot_id=%s,last_error=NULL,working_tree_dirty=%s WHERE id=%s",
            (snapshot["id"], dirty, source_id),
        )
        source["current_snapshot_id"] = snapshot["id"]
        native_ui.enqueue(c, source)
        return snapshot


@router.post("/{source_id}/ui-preparation/retry")
def retry_ui_preparation(source_id: UUID, owner: User):
    with connect() as c:
        source = owned_source(c, source_id, owner, lock=True)
        if not native_ui.applies(source):
            raise HTTPException(409, "이 저장소는 MES 원본 UI 준비 대상이 아닙니다.")
        old = native_ui.latest(c, source_id)
        if old and old["status"] not in ("failed", "adapter_waiting") and not (old["status"] == "ready" and not native_ui.artifact_exists(old)):
            raise HTTPException(409, "실패하거나 개발자 구현 대기 중인 준비 작업만 재시도할 수 있습니다.")
        native_ui.enqueue(c, source, retry=True)
        return native_ui.summary(c, source)


@router.post("/{source_id}/check")
def check_source(source_id: UUID, tasks: BackgroundTasks, owner: User):
    with connect() as c:
        source = accessible_source(c, source_id, owner)
        if source["owner_id"] != owner:
            return {"scheduled": False}
        updated = c.execute(
            "UPDATE studio_sources SET last_checked_at=now() WHERE id=%s "
            "AND (last_checked_at IS NULL OR last_checked_at < now()-interval '5 minutes') RETURNING id",
            (source_id,),
        ).fetchone()
    if updated:
        tasks.add_task(refresh_source, source_id, owner)
    return {"scheduled": bool(updated)}


@router.post("/{source_id}/snapshots/{snapshot_id}/publication-preview")
def preview_publication(source_id: UUID, snapshot_id: UUID, inp: PublicationPreviewInput, owner: User):
    with connect() as c:
        source = owned_source(c, source_id, owner)
        return publication_preview(c, source, snapshot_id, inp.design_profile)


@router.post("/{source_id}/publish")
def publish_source(source_id: UUID, inp: PublishInput, owner: User):
    with connect() as c:
        source = owned_source(c, source_id, owner, lock=True)
        if native_ui.applies(source):
            if inp.consent_scope != native_ui.CONSENT_SCOPE or (inp.model.model_dump() if inp.model else None) != model_consent():
                raise HTTPException(409, SCOPE_CHANGED)
        else:
            check_confirmed_scope(inp.consent_scope, inp.model.model_dump() if inp.model else None, check_model=True)
        preview = publication_preview(c, source, inp.snapshot_id, inp.design_profile)
        if preview["fingerprint"] != inp.fingerprint:
            raise HTTPException(409, "코드 범위와 디자인 설정을 다시 확인한 후 게시해 주세요.")
        publication = c.execute(
            "INSERT INTO studio_source_publications(id,source_id,snapshot_id,owner_id,consent,scope,design_profile,fingerprint,consent_scope,ui_preparation_id) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT(source_id,fingerprint) DO NOTHING RETURNING *",
            (uuid4(), source_id, inp.snapshot_id, owner, Jsonb(preview["model"]), Jsonb(preview["scope"]),
             Jsonb(preview["design_profile"]), inp.fingerprint, preview["consent_scope"], (preview["ui_basis"] or {}).get("preparation_id")),
        ).fetchone()
        if not publication:
            publication = c.execute("SELECT * FROM studio_source_publications WHERE source_id=%s AND fingerprint=%s", (source_id, inp.fingerprint)).fetchone()
        c.execute("UPDATE studio_sources SET publication_id=%s WHERE id=%s", (publication["id"], source_id))
        return {"id": publication["id"], "snapshot_id": publication["snapshot_id"]}


@router.get("/{source_id}/snapshots/{snapshot_id}")
def snapshot_detail(source_id: UUID, snapshot_id: UUID, owner: User):
    with connect() as c:
        owned_source(c, source_id, owner)
        snapshot = code_snapshot(c, source_id, snapshot_id)
        analysis = snapshot.pop("analysis")
        if analysis:
            snapshot["analysis"] = {k: v for k, v in analysis.items() if k != "files"}
        snapshot["ui_preparation"] = native_ui.summary(c, owned_source(c, source_id, owner), snapshot_id)
        return snapshot


@router.post("/{source_id}/snapshots/{snapshot_id}/preview")
def preview(source_id: UUID, snapshot_id: UUID, inp: PreviewInput, owner: User):
    idea = inp.idea.strip()
    # Check access, then embed the question with no transaction open; evidence is selected after re-checking.
    with connect() as c:
        ready_snapshot(c, source_id, snapshot_id, owner)
    vector = planning_vector(snapshot_id, idea)
    picks = planning_picks(snapshot_id, idea) if vector is not None else None  # creation reuses this pick

    def basis(rerank):  # the content rerank is called between two of these, with no transaction open
        with connect() as c:
            return ready_basis(c, source_id, snapshot_id, owner, idea, vector, picks, rerank)

    context = reranked(basis, idea)  # creation reuses this rerank
    consent = model_consent()
    return {"context": context, "model": consent, "fingerprint": source_fingerprint(context, consent, idea),
            "consent_scope": CONSENT_SCOPE}


@router.post("/{source_id}/snapshots/{snapshot_id}/knowledge/search")
def search_knowledge(source_id: UUID, snapshot_id: UUID, inp: PreviewInput, owner: User):
    with connect() as c:
        owned_source(c, source_id, owner)
        snapshot = code_snapshot(c, source_id, snapshot_id)
        if not (snapshot["analysis"] or {}).get("knowledge_status") == "ready":
            raise HTTPException(409, "저장소 지식 인덱스가 준비되지 않았습니다.")
        if not settings().source_embedding_url:
            raise HTTPException(503, "저장소 지식 검색이 비활성화되어 있습니다.")
        try:
            hits, paths = source_knowledge.search(c, snapshot_id, inp.idea.strip())
        except (source_knowledge.KnowledgeError, DatabaseError, httpx.HTTPError, KeyError, TypeError, ValueError):
            raise HTTPException(503, "저장소 지식 검색을 완료할 수 없습니다.") from None
    return {"snapshot_id": snapshot_id, "commit_sha": snapshot["commit_sha"], "hits": hits, "related_paths": paths}


@router.get("/{source_id}/snapshots/{snapshot_id}/knowledge/graph")
def knowledge_graph(source_id: UUID, snapshot_id: UUID, owner: User):
    with connect() as c:
        owned_source(c, source_id, owner)
        snapshot = code_snapshot(c, source_id, snapshot_id)
        index = c.execute(
            "SELECT graph, graph_version FROM studio_source_knowledge WHERE snapshot_id=%s", (snapshot_id,)
        ).fetchone() if c.execute(
            "SELECT to_regclass('public.studio_source_knowledge') IS NOT NULL AS present").fetchone()["present"] else None
    if not index:
        raise HTTPException(404, "코드 그래프를 찾을 수 없습니다.")
    return {"graph_version": index["graph_version"], "commit_sha": snapshot["commit_sha"],
            **source_knowledge.file_graph(index["graph"])}


@router.post("/{source_id}/snapshots/{snapshot_id}/retry")
def retry_analysis(source_id: UUID, snapshot_id: UUID, owner: User):
    with connect() as c:
        source = owned_source(c, source_id, owner, lock=True)
        snapshot = code_snapshot(c, source_id, snapshot_id)
        if (source["current_snapshot_id"] == snapshot_id and snapshot["status"] == "ready"
                and (snapshot["analysis"] or {}).get("knowledge_status") == "failed"
                and settings().source_graphify_binary):
            result = c.execute(
                "INSERT INTO studio_code_snapshots(id,source_id,commit_sha,analysis_version,dirty,status) "
                "VALUES (%s,%s,%s,%s,%s,'queued') RETURNING id,status",
                (uuid4(), source_id, snapshot["commit_sha"], f"{analysis_version(source)}.retry-{uuid4().hex}",
                 snapshot["dirty"]),
            ).fetchone()
            c.execute("UPDATE studio_sources SET current_snapshot_id=%s,last_error=NULL WHERE id=%s",
                      (result["id"], source_id))
            return result
        if snapshot["status"] == "failed" and snapshot["analysis_version"].split(".retry-", 1)[0] != analysis_version(source):
            # An analysis queued under another version (e.g. v3 before hybrid retrieval) can never run again;
            # schedule the current version for the same commit instead.
            result = schedule(c, source, snapshot["commit_sha"], snapshot["dirty"])
            if source["current_snapshot_id"] == snapshot_id:
                c.execute("UPDATE studio_sources SET current_snapshot_id=%s,last_error=NULL WHERE id=%s",
                          (result["id"], source_id))
            return {"id": result["id"], "status": result["status"]}
        result = c.execute(
            "UPDATE studio_code_snapshots SET status='queued',error=NULL WHERE id=%s AND status='failed' RETURNING id,status",
            (snapshot_id,),
        ).fetchone()
        if not result:
            raise HTTPException(409, "실패한 분석만 재시도할 수 있습니다.")
        return result
