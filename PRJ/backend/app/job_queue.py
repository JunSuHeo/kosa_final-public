"""Internal dispatch states are independent of the job status shown to users."""
from .db import connect
from .draft_revision import CHECKLIST_VERSIONS
from .generation import ASSUMPTION_DRAFT_VERSIONS, DISCUSSION_VERSION, READINESS_DISCUSSION_VERSIONS

POLLABLE = ["queued", "running", "queued_v2", "running_v2", "queued_v3", "running_v3"]
IN_PROGRESS = [*POLLABLE, "awaiting_answers"]
# Invisible first-draft jobs (draft_prefetch.py): never in IN_PROGRESS, progress or job responses.
PREFETCH = ["prefetch_queued", "prefetch_running"]
PREFETCH_STATES = [*PREFETCH, "prefetch_ready"]
VERSIONED_PROMPTS = {DISCUSSION_VERSION, *READINESS_DISCUSSION_VERSIONS, *ASSUMPTION_DRAFT_VERSIONS, *CHECKLIST_VERSIONS}


def require_schema():
    with connect() as c:
        for name in ("021_developer_draft.sql", "022_native_ui_queue.sql", "024_project_starts.sql", "026_draft_prefetch.sql", "027_job_request_id.sql"):
            if not c.execute("SELECT 1 FROM studio_schema_migrations WHERE name=%s", (name,)).fetchone():
                raise RuntimeError(f"Apply migration {name} before starting the API and worker.")


def queued(prompt_version, partial=None):
    if (partial or {}).get("native_ui_protocol") == "native.source.v2":
        return "queued_v3"
    return "queued_v2" if prompt_version in VERSIONED_PROMPTS else "queued"


def public_job(job):
    if job and job["status"] in {"queued_v2", "running_v2", "queued_v3", "running_v3"}:
        return {**job, "status": job["status"].rsplit("_", 1)[0]}
    return job
