-- Keep native.source.v2 jobs away from workers that only understand older native UI protocols.
ALTER TABLE studio_jobs DROP CONSTRAINT studio_jobs_status_check;
DO $$ DECLARE job_id uuid; BEGIN
  FOR job_id IN SELECT id FROM studio_jobs
    WHERE status IN ('queued','running','queued_v2','running_v2')
      AND partial->>'native_ui_protocol' = 'native.source.v2'
  LOOP
    IF NOT pg_try_advisory_xact_lock(hashtextextended(job_id::text,0)) THEN
      RAISE EXCEPTION 'A native UI planning worker still holds a job lease; drain it before migration 022';
    END IF;
  END LOOP;
END $$;
UPDATE studio_jobs SET status = CASE WHEN status IN ('running','running_v2') THEN 'running_v3' ELSE 'queued_v3' END
WHERE status IN ('queued','running','queued_v2','running_v2') AND partial->>'native_ui_protocol' = 'native.source.v2';
ALTER TABLE studio_jobs ADD CONSTRAINT studio_jobs_status_check CHECK (
  status IN ('queued','running','queued_v2','running_v2','queued_v3','running_v3','awaiting_answers','waiting_review','completed','failed','cancelled')
  AND (status NOT IN ('queued','running') OR prompt_version NOT IN ('business.v7','business.v8'))
  AND (status NOT IN ('queued','running','queued_v2','running_v2') OR partial->>'native_ui_protocol' IS DISTINCT FROM 'native.source.v2')
);
DROP INDEX studio_one_active_job;
CREATE UNIQUE INDEX studio_one_active_job ON studio_jobs(project_id)
WHERE status IN ('queued','running','queued_v2','running_v2','queued_v3','running_v3','awaiting_answers','waiting_review');
