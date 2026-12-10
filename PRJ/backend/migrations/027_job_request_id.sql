-- The client request ID of a user job that took over a running prefetch (draft_prefetch.adopt): the job keeps the
-- prefetch row's ID so its worker goes on, and add_job finds a retried request by this column.
ALTER TABLE studio_jobs ADD COLUMN IF NOT EXISTS request_id uuid;
CREATE UNIQUE INDEX IF NOT EXISTS studio_jobs_request_id ON studio_jobs(request_id) WHERE request_id IS NOT NULL;
