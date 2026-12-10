"""Shared plans for assigned accounts and confirmed-plan access for developers. Responses are built from allowed fields only."""
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from typing import Annotated
from .accounts import is_administrator, require
from .api_specs import NOT_FOUND, read_api_spec, request_api_spec
from .auth import current_user
from . import handoff, spec_workflow, stage_evidence
from .role_reviews import ROLES, Role, read_report
from .config import settings
from .db import connect
from .schema import DecisionNote, DesignProfile, DraftSnapshot, NativeChange
from .ui_runtime import project_runtime

router = APIRouter(prefix="/api/shared")
User = Annotated[str, Depends(current_user)]


def deny_administrator(c, viewer: str):
    if settings().auth_mode == "supabase" and is_administrator(c, viewer):
        raise HTTPException(403, "이 기능을 사용할 권한이 없습니다. 관리자에게 문의해 주세요.")


def require_spec_access(c, viewer: str):
    """specs.read is DEVELOPER-only. Checked before any resource lookup so other roles learn nothing."""
    if settings().auth_mode == "supabase":
        require(c, viewer, "specs.read")
        require(c, viewer, "plans.read")


def shared_source(c, source_id: UUID, viewer: str, *, lock: bool = False) -> dict:
    deny_administrator(c, viewer)
    source = c.execute(
        "SELECT * FROM studio_sources WHERE id=%s AND publication_id IS NOT NULL" + (" FOR UPDATE" if lock else ""),
        (source_id,),
    ).fetchone()
    if not source or not c.execute(
        "SELECT 1 FROM studio_source_assignments WHERE source_id=%s AND account_id=%s", (source_id, viewer)
    ).fetchone():
        raise HTTPException(404, NOT_FOUND)
    return source


def shared_project(c, project_id: UUID, viewer: str, *, lock: bool = False) -> dict:
    deny_administrator(c, viewer)
    project = c.execute(
        "SELECT * FROM studio_projects WHERE id=%s AND source_id IS NOT NULL" + (" FOR UPDATE" if lock else ""),
        (project_id,),
    ).fetchone()
    if not project:
        raise HTTPException(404, NOT_FOUND)
    shared_source(c, project["source_id"], viewer, lock=lock)
    return project


def is_developer_reader(c, viewer: str) -> bool:
    # Mock bearer IDs do not authenticate an account role.
    return settings().auth_mode == "supabase" and require(c, viewer, "plans.read")["role"] == "DEVELOPER"


def readable_plan(c, project_id: UUID, viewer: str, *, lock=False):
    deny_administrator(c, viewer)
    project = c.execute(
        "SELECT p.*, EXISTS (SELECT 1 FROM studio_source_assignments a "
        "JOIN studio_sources s ON s.id=a.source_id WHERE a.source_id=p.source_id "
        "AND a.account_id=%s AND s.publication_id IS NOT NULL) AS assigned "
        "FROM studio_projects p WHERE p.id=%s" + (" FOR UPDATE OF p" if lock else ""), (viewer, project_id),
    ).fetchone()
    if project and project["assigned"]:
        return project
    if project and project["current_version"] > 0 and is_developer_reader(c, viewer):
        return project
    raise HTTPException(404, NOT_FOUND)


def masked_title(project: dict, title: str | None) -> str:
    generated = project["idea"].strip().split("\n")[0][:55].strip()
    return title if title and title.strip() != generated else "제목 미정"


def public_snapshot(snapshot: dict, project: dict) -> dict:
    value = {k: snapshot[k] for k in DraftSnapshot.model_fields}
    value["screens"] = [{k: v for k, v in screen.items() if k not in {"native_changes", "reference_screen_ids", "grid_preview_block_id", "preview_inputs"}} for screen in snapshot["screens"]]
    result = DraftSnapshot.model_validate(value).model_dump()
    for screen, original in zip(result["screens"], snapshot["screens"]):
        if snapshot.get("native_ui"):
            if original.get("reference_screen_ids"):
                screen["reference_screen_ids"] = list(original["reference_screen_ids"])
            if original.get("grid_preview_block_id"):
                screen["grid_preview_block_id"] = original["grid_preview_block_id"]
            if original.get("preview_inputs"):
                screen["preview_inputs"] = list(original["preview_inputs"])
            screen["native_changes"] = [NativeChange.model_validate(change).model_dump() for change in original.get("native_changes", [])]
        else:
            screen.pop("source_screen_id", None)
        for block in screen["blocks"]:
            block.pop("source_element_id", None)
    result["prd"]["title"] = masked_title(project, result["prd"]["title"])
    profile = snapshot.get("design_profile")
    result["design_profile"] = {**DesignProfile.model_validate(profile).model_dump(), "evidence": []} if profile else None
    if snapshot.get("planning"):
        from .planning import public_planning
        result["planning"] = public_planning(snapshot["planning"])
    if snapshot.get("decision_notes"):
        result["decision_notes"] = [DecisionNote.model_validate(note).model_dump() for note in snapshot["decision_notes"]]
    return result


def public_title(project: dict, snapshot: dict | None) -> str:
    if masked_title(project, project["title"]) != "제목 미정":
        return project["title"]
    return masked_title(project, ((snapshot or {}).get("prd") or {}).get("title"))


def author_name(row: dict) -> str:
    if settings().auth_mode == "mock":
        return row["owner_id"]
    return row["account_name"] or "알 수 없음"


def summary(row: dict, viewer: str, snapshot: dict | None, draft: bool) -> dict:
    return {
        "id": row["id"],
        "title": public_title(row, snapshot),
        "author_name": author_name(row),
        "mine": row["owner_id"] == viewer,
        "status": "draft" if draft else "confirmed" if row["current_version"] > 0 else "preparing",
        "current_version": row["current_version"],
        "updated_at": row["updated_at"],
    }


PROJECT_COLUMNS = (
    "SELECT p.id,p.title,p.idea,p.owner_id,p.source_id,p.current_version,p.updated_at,a.name AS account_name "
    "FROM studio_projects p LEFT JOIN studio_accounts a ON a.id=p.owner_id "
)


def draft_candidate(c, project_id):
    row = c.execute("SELECT candidate FROM studio_proposals WHERE project_id=%s AND status='pending'", (project_id,)).fetchone()
    return row["candidate"] if row else None


def confirmed_revision(c, project):
    return c.execute(
        "SELECT version,created_at,snapshot FROM studio_revisions WHERE project_id=%s AND version=%s AND version>=1",
        (project["id"], project["current_version"]),
    ).fetchone()


@router.get("/sources")
def list_sources(viewer: User):
    with connect() as c:
        deny_administrator(c, viewer)
        rows = c.execute(
            "SELECT s.id, s.name FROM studio_sources s WHERE s.publication_id IS NOT NULL AND EXISTS "
            "(SELECT 1 FROM studio_source_assignments a WHERE a.source_id=s.id AND a.account_id=%s) "
            "ORDER BY s.created_at DESC", (viewer,)).fetchall()
        return [{"id": row["id"], "name": row["name"]} for row in rows]


@router.get("/sources/{source_id}/projects")
def list_projects(source_id: UUID, viewer: User):
    with connect() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        shared_source(c, source_id, viewer)
        # One query, titles only: the draft and confirmed snapshots are large and the list needs just their titles.
        rows = c.execute(
            "SELECT p.id,p.title,p.idea,p.owner_id,p.source_id,p.current_version,p.updated_at,a.name AS account_name, "
            "q.project_id IS NOT NULL AS draft, q.candidate->'prd'->>'title' AS draft_title, "
            "r.version IS NOT NULL AS confirmed, r.snapshot->'prd'->>'title' AS revision_title "
            "FROM studio_projects p LEFT JOIN studio_accounts a ON a.id=p.owner_id "
            "LEFT JOIN studio_proposals q ON q.project_id=p.id AND q.status='pending' "
            "LEFT JOIN studio_revisions r ON r.project_id=p.id AND r.version=p.current_version AND r.version>=1 "
            "WHERE p.source_id=%s ORDER BY p.updated_at DESC", (source_id,)).fetchall()
        return [summary(row, viewer,
                        {"prd": {"title": row["draft_title"] if row["draft"] else row["revision_title"]}}
                        if row["draft"] or row["confirmed"] else None, row["draft"]) for row in rows]


# Both reads join the exact confirmed revision, excluding replaced reports for the same version.
PROGRESS_COLUMNS = """
    rv.id AS review_id, rv.status AS review_status,
    rv.auto_spec AND rv.developer_draft IS NULL AS needs_draft,
    rv.spec_error IS NOT NULL AS spec_failed, w.published_at IS NOT NULL AS published,
    counts.completed, counts.failed
"""
PROGRESS_JOINS = """
    LEFT JOIN studio_reviews rv ON rv.project_id = r.project_id AND rv.version = r.version
        AND rv.target_key = 'revision:' || r.version AND rv.proposal_id IS NULL
    LEFT JOIN studio_spec_workflows w ON w.project_id = r.project_id AND w.version = r.version
    CROSS JOIN LATERAL (
        SELECT count(*) FILTER (WHERE status = 'completed') AS completed,
               count(*) FILTER (WHERE status = 'failed') AS failed
        FROM studio_review_agents WHERE review_id = rv.id
    ) counts
"""


def review_progress(row):
    status, completed, failed = row["review_status"], row["completed"], row["failed"]
    if row["published"]:
        stage = "published"
    elif status is None:
        stage = "not_started"
    elif status == "queued":
        stage = "queued"
    elif status == "running":
        if row["needs_draft"]:
            stage = "drafting"
        elif completed == len(ROLES):
            stage = "refining"
        else:
            stage = "reviewing"
    elif row["spec_failed"]:
        stage = "refinement_failed"
    elif failed:
        stage = "retry_needed"
    elif completed < len(ROLES):
        stage = "roles_remaining"
    else:
        stage = "awaiting_publication"
    return {"stage": stage, "completed": completed, "failed": failed}


@router.get("/projects")
def list_confirmed_projects(viewer: User):
    with connect() as c:
        if not is_developer_reader(c, viewer):
            raise HTTPException(403, "개발자만 전체 현업 확정본을 조회할 수 있습니다.")
        rows = c.execute(
            "SELECT p.id,p.title,p.idea,p.owner_id,p.current_version,p.updated_at,a.name AS account_name, "
            f"r.snapshot->'prd'->>'title' AS revision_title, {PROGRESS_COLUMNS} FROM studio_projects p "
            "JOIN studio_revisions r ON r.project_id=p.id AND r.version=p.current_version "
            f"{PROGRESS_JOINS} LEFT JOIN studio_accounts a ON a.id=p.owner_id WHERE p.current_version>0 "
            "ORDER BY p.updated_at DESC, p.id"
        ).fetchall()
        return [{**summary(row, viewer, {"prd": {"title": row["revision_title"]}}, False),
                 "review_progress": review_progress(row)} for row in rows]


@router.get("/projects/{project_id}")
def get_project(project_id: UUID, viewer: User):
    with connect() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        project = readable_plan(c, project_id, viewer)
        row = c.execute(PROJECT_COLUMNS + "WHERE p.id=%s", (project_id,)).fetchone()
        candidate = draft_candidate(c, project_id) if project["assigned"] else None
        revision = confirmed_revision(c, row)
        revisions = c.execute(
            "SELECT version,created_at FROM studio_revisions WHERE project_id=%s AND version>=1 ORDER BY version DESC",
            (project_id,)).fetchall()
        return {
            **summary(row, viewer, candidate or (revision and revision["snapshot"]), candidate is not None),
            "source_id": row["source_id"],
            "assigned": project["assigned"],
            "revisions": [{"version": r["version"], "created_at": r["created_at"]} for r in revisions],
            "draft": public_snapshot(candidate, row) if candidate else None,
            "confirmed": public_snapshot(revision["snapshot"], row) if revision else None,
            "ui_runtime": project_runtime(c, project, candidate or (revision and revision["snapshot"]) or {}),
        }


@router.get("/projects/{project_id}/revisions/{version}")
def get_revision(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        project = readable_plan(c, project_id, viewer)
        revision = c.execute(
            "SELECT version,created_at,snapshot FROM studio_revisions WHERE project_id=%s AND version=%s AND version>=1",
            (project_id, version)).fetchone()
        if not revision:
            raise HTTPException(404, NOT_FOUND)
        return {"version": revision["version"], "created_at": revision["created_at"], "snapshot": public_snapshot(revision["snapshot"], project)}


@router.get("/projects/{project_id}/revisions/{version}/api-spec")
def get_api_spec(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        require_spec_access(c, viewer)
        return read_api_spec(c, shared_project(c, project_id, viewer), version)


@router.post("/projects/{project_id}/revisions/{version}/api-spec/generate")
def generate_api_spec(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        require_spec_access(c, viewer)
        return request_api_spec(c, shared_project(c, project_id, viewer, lock=True), version)


@router.get("/projects/{project_id}/revisions/{version}/handoff/export")
def download_handoff(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        require_spec_access(c, viewer)
        project = readable_plan(c, project_id, viewer)
        snapshot = handoff.revision(c, project_id, version)
        snapshot["prd"]["title"] = masked_title(project, snapshot["prd"]["title"])
        return handoff.document(c, project_id, version, "handoff", snapshot)


@router.get("/projects/{project_id}/revisions/{version}/role-review")
def shared_role_review(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        c.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        require_spec_access(c, viewer)
        readable_plan(c, project_id, viewer)
        snapshot = handoff.revision(c, project_id, version)
        row = c.execute(
            f"SELECT {PROGRESS_COLUMNS} FROM studio_revisions r {PROGRESS_JOINS} "
            "WHERE r.project_id=%s AND r.version=%s", (project_id, version),
        ).fetchone()
        if row["review_id"] is None:
            return None
        report = read_report(c, row["review_id"])
        plan_items = handoff.item_names(snapshot)
        code = [item for field in ("source_context", "implementation_evidence")
                for item in (snapshot.get(field) or {}).get("evidence", [])]
        agents = []
        for agent in report["agents"]:
            result = agent["result"]
            if result:
                for finding in result["findings"]:
                    finding["evidence"] = [e for e in finding["evidence"] if e.get("quote") and e["target_id"] in plan_items]
                stage_evidence.mask(result, stage_evidence.excerpt_texts(code), (*stage_evidence.REVIEW_TEXT, "quote"))
            error = "역할 분석에 실패했습니다." if agent["error"] else None
            agents.append({"role": agent["role"], "status": agent["status"], "result": result,
                           "error": error})
        return {"id": report["id"], "status": report["status"], "ai_mode": report["ai_mode"],
                "review_progress": review_progress(row), "agents": agents}


@router.get("/projects/{project_id}/revisions/{version}/handoff")
def shared_handoff_status(project_id: UUID, version: int, viewer: User):
    with connect() as c:
        require_spec_access(c, viewer)
        readable_plan(c, project_id, viewer)
        return handoff.status(c, project_id, version)


def reviewable_current_plan(c, project_id, version, viewer):
    project = readable_plan(c, project_id, viewer, lock=True)
    if version < 1 or version > project["current_version"]:
        raise HTTPException(404, NOT_FOUND)
    if version != project["current_version"]:
        raise HTTPException(409, "새로 확정된 기획서에서 검토해 주세요.")
    return project


@router.post("/projects/{project_id}/revisions/{version}/handoff")
def analyze_handoff(project_id: UUID, version: int, viewer: User, role: Role | None = None):
    from .main import ReviewInput, queue_analysis, queue_retry
    with connect() as c:
        require_spec_access(c, viewer)
        project = reviewable_current_plan(c, project_id, version, viewer)
        report = queue_analysis(c, project, ReviewInput(version=version, role=role))
        if report["status"] in ("partial", "failed"):
            failed = next((a for a in report["agents"] if a["status"] == "failed" and (role is None or a["role"] == role)), None)
            if failed:
                queue_retry(c, project, report["id"], failed["role"])
        return handoff.status(c, project_id, version, start=True)


@router.post("/projects/{project_id}/revisions/{version}/handoff/decision")
def decide_handoff(project_id: UUID, version: int, inp: spec_workflow.Decision, viewer: User):
    with connect() as c:
        require_spec_access(c, viewer)
        reviewable_current_plan(c, project_id, version, viewer)
        if inp.operation == "keep_policy":
            raise HTTPException(403, "업무 기준은 현업 기획자가 결정합니다.")
        return spec_workflow.decide(c, project_id, version, viewer, inp)
