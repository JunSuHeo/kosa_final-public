-- Older workers only poll and accept queued/running. Keep jobs that need the
-- newer planning contract outside that queue, including after a worker restart.
ALTER TABLE studio_jobs DROP CONSTRAINT studio_jobs_status_check;
DO $$ DECLARE job_id uuid; BEGIN
  FOR job_id IN
    SELECT id FROM studio_jobs
    WHERE status IN ('queued','running') AND prompt_version IN ('business.v7','business.v8')
  LOOP
    -- The table lock blocks new reads; abort if a worker already read this job
    -- under the same lease and can still write its result after the migration.
    IF NOT pg_try_advisory_xact_lock(hashtextextended(job_id::text,0)) THEN
      RAISE EXCEPTION 'A planning worker still holds a job lease; drain it before migration 016';
    END IF;
  END LOOP;
END $$;
UPDATE studio_jobs SET status = status || '_v2'
WHERE status IN ('queued','running') AND prompt_version IN ('business.v7','business.v8');
ALTER TABLE studio_jobs ADD CONSTRAINT studio_jobs_status_check CHECK (
  status IN ('queued','running','queued_v2','running_v2','awaiting_answers','waiting_review','completed','failed','cancelled')
  AND (status NOT IN ('queued','running') OR prompt_version NOT IN ('business.v7','business.v8'))
);
DROP INDEX studio_one_active_job;
CREATE UNIQUE INDEX studio_one_active_job ON studio_jobs(project_id)
WHERE status IN ('queued','running','queued_v2','running_v2','awaiting_answers','waiting_review');
