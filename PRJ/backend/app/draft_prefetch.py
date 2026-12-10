"""Invisible first drafts (DRAFT_PREFETCH): a business.v13 conversation turn that ends with no open question and
no source blocker queues the READINESS_DRAFT_VERSION generate job the '상세 기획 만들기' button would create, in a prefetch_*
state that no user-facing query, progress state or 409 check reads. When the user presses the button with the same
inputs, a queued or running prefetch becomes the user's job (its worker keeps the model call in flight) and a ready one
gives its checkpoints to the user's job; any other new job of the project discards the prefetch."""
import logging
import uuid
from psycopg.types.json import Jsonb
from . import attachments, draft_revision, job_queue
from .config import settings
from .generation import READINESS_DISCUSSION_VERSION, READINESS_DRAFT_VERSION, READINESS_DRAFT_VERSIONS

log = logging.getLogger(__name__)


def recent_messages(c, project_id):
    return c.execute("SELECT id,role,content FROM studio_messages WHERE project_id=%s ORDER BY id DESC LIMIT 30",
                     (project_id,)).fetchall()


def base_partial(c, p, target_id, history):
    """The fixed inputs of a new job: history is the newest-first message rows, bounded to 24,000 characters."""
    size, bounded = 0, []
    for message in history:
        content = message["content"][:8000]
        if size + len(content) > 24000:
            break
        bounded.append({"role": message["role"], "content": content})
        size += len(content)
    partial = {"target_id": target_id, "conversation_brief": p["conversation_brief"],
               "history": list(reversed(bounded)), "planning_intent": p["planning_intent"]}
    native_fixed = c.execute("SELECT snapshot->'native_ui' AS basis FROM studio_revisions WHERE project_id=%s AND version=0",
                             (p["id"],)).fetchone()
    if native_fixed and native_fixed["basis"]:
        partial["native_ui_protocol"] = "native.source.v2"
    return partial


def drop(c, project_id):
    c.execute("DELETE FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)", (project_id, job_queue.PREFETCH_STATES))


def discard(job_id):
    """Remove a prefetch job (failure or silent end). False for a user job."""
    from .db import connect
    with connect() as c:
        return c.execute("DELETE FROM studio_jobs WHERE id=%s AND status=ANY(%s) RETURNING id",
                         (job_id, job_queue.PREFETCH_STATES)).fetchone() is not None


def enqueue(c, project_id, discussion):
    """In the transaction that completes a discussion job, after its brief and reply are stored (project row locked)."""
    drop(c, project_id)
    result = discussion["partial"]["discussion"]
    if (not settings().draft_prefetch or discussion["prompt_version"] != READINESS_DISCUSSION_VERSION
            or result.get("questions") or result.get("source_blocker")):
        return
    p = c.execute("SELECT * FROM studio_projects WHERE id=%s", (project_id,)).fetchone()
    if (p["start_mode"] != "conversation" or p["current_version"] != discussion["base_version"]
            or draft_revision.state(c, p)["has_draft"] or attachments.pinned(c, project_id)
            or c.execute("SELECT 1 FROM studio_proposals WHERE project_id=%s AND status='pending'", (project_id,)).fetchone()
            or c.execute("SELECT 1 FROM studio_jobs WHERE project_id=%s AND status=ANY(%s)",
                         (project_id, job_queue.IN_PROGRESS)).fetchone()):
        return
    history = recent_messages(c, project_id)
    # The button sends the latest user message, so add_job reuses it and stores no new message.
    request = next((message["content"] for message in history if message["role"] == "user"), None)
    if request is None:
        return
    partial = base_partial(c, p, None, history)
    partial.update({"pipeline_version": "planning.v1", "history_cutoff": history[0]["id"]})
    s = settings()
    c.execute(
        "INSERT INTO studio_jobs(id,project_id,base_version,kind,status,stage,request,provider,model,ai_mode,partial,code_snapshot_id,prompt_version) "
        "VALUES (%s,%s,%s,'generate','prefetch_queued','readiness',%s,%s,%s,%s,%s,%s,%s)",
        (uuid.uuid4(), project_id, p["current_version"], request, s.llm_provider, s.model, s.ai_mode,
         Jsonb({**partial, "prefetch_inputs": partial}), p["code_snapshot_id"], READINESS_DRAFT_VERSION),
    )


def adopt(c, job):
    """Called by add_job for every new job (project row locked). A prefetch made from the same inputs that is still
    queued or running becomes the user's job: the new row is removed, the prefetch row takes its user status and
    request ID, and the worker running it goes on without losing its model call (worker._process reads the status
    again before storing a draft). A ready prefetch gives the new job its checkpoints. Any other prefetch is
    discarded; one still running stops at its next checkpoint."""
    rows = c.execute("SELECT * FROM studio_jobs WHERE project_id=%s AND status=ANY(%s) FOR UPDATE",
                     (job["project_id"], job_queue.PREFETCH_STATES)).fetchall()
    if not rows:
        return job
    match = next((row for row in rows if job["kind"] == row["kind"] == "generate" and job["base_proposal_id"] is None
                  and job["prompt_version"] == row["prompt_version"] and job["prompt_version"] in READINESS_DRAFT_VERSIONS
                  and (job["base_version"], job["code_snapshot_id"], job["request"])
                  == (row["base_version"], row["code_snapshot_id"], row["request"])
                  and job["partial"] == row["partial"].get("prefetch_inputs")), None)
    if match and match["status"] in job_queue.PREFETCH:
        c.execute("DELETE FROM studio_jobs WHERE id=%s", (job["id"],))
        status = job["status"].replace("queued", "running") if match["status"] == "prefetch_running" else job["status"]
        log.info("draft_prefetch_taken_over job=%s request=%s status=%s calls=%s", match["id"], job["id"], match["status"], len(match["usage"]))
        return c.execute("UPDATE studio_jobs SET status=%s,request_id=%s,updated_at=now() WHERE id=%s RETURNING *",
                         (status, job["id"], match["id"])).fetchone()
    drop(c, job["project_id"])
    if not match:
        return job
    log.info("draft_prefetch_adopted job=%s prefetch=%s status=%s calls=%s", job["id"], match["id"], match["status"], len(match["usage"]))
    partial = {key: value for key, value in match["partial"].items() if key != "prefetch_inputs"}
    stage = job["stage"] if match["stage"] == "done" else match["stage"]
    return c.execute("UPDATE studio_jobs SET partial=%s,usage=%s,stage=%s WHERE id=%s RETURNING *",
                     (Jsonb(partial), Jsonb(match["usage"]), stage, job["id"])).fetchone()
