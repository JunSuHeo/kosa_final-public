-- Invisible first-draft jobs (draft_prefetch.py). Workers before this migration never poll these states,
-- and user-facing job queries, progress and 409 checks do not read them. At most one per project.
ALTER TABLE studio_jobs DROP CONSTRAINT studio_jobs_status_check;
ALTER TABLE studio_jobs ADD CONSTRAINT studio_jobs_status_check CHECK (
  status IN ('queued','running','queued_v2','running_v2','queued_v3','running_v3','awaiting_answers','waiting_review','completed','failed','cancelled',
             'prefetch_queued','prefetch_running','prefetch_ready')
  AND (status NOT IN ('queued','running') OR prompt_version NOT IN ('business.v7','business.v8'))
  AND (status NOT IN ('queued','running','queued_v2','running_v2') OR partial->>'native_ui_protocol' IS DISTINCT FROM 'native.source.v2')
);
CREATE UNIQUE INDEX studio_one_prefetch ON studio_jobs(project_id)
WHERE status IN ('prefetch_queued','prefetch_running','prefetch_ready');
