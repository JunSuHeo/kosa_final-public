"""Internal dispatch states are independent of the job status shown to users."""
from .db import connect
from .generation import BUSINESS_DRAFT_VERSION, DISCUSSION_VERSION

POLLABLE = ["queued", "running", "queued_v2", "running_v2"]
IN_PROGRESS = [*POLLABLE, "awaiting_answers"]
VERSIONED_PROMPTS = {DISCUSSION_VERSION, BUSINESS_DRAFT_VERSION}


def require_schema():
    with connect() as c:
        if not c.execute("SELECT 1 FROM studio_schema_migrations WHERE name='016_planning_queue.sql'").fetchone():
            raise RuntimeError("Apply migration 016_planning_queue.sql before starting the API and worker.")


def queued(prompt_version):
    return "queued_v2" if prompt_version in VERSIONED_PROMPTS else "queued"


def public_job(job):
    if job and job["status"] in {"queued_v2", "running_v2"}:
        return {**job, "status": job["status"].removesuffix("_v2")}
    return job
