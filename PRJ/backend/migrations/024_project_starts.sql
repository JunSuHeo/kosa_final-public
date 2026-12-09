-- A business conversation start waits here while a worker computes its code basis outside any lock.
-- The worker then creates the project, revision 0 and the first job and completes this row in one transaction.
CREATE TABLE IF NOT EXISTS studio_project_starts (
    id uuid PRIMARY KEY,
    owner_id text NOT NULL,
    payload jsonb NOT NULL CHECK (jsonb_typeof(payload) = 'object'),
    status text NOT NULL DEFAULT 'queued' CHECK (status IN ('queued','running','completed','failed')),
    error text,
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS studio_project_starts_ready ON studio_project_starts(created_at) WHERE status IN ('queued','running');
ALTER TABLE studio_project_starts ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_project_starts FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_project_starts FROM anon; END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_project_starts FROM authenticated; END IF;
END $$;
GRANT SELECT, INSERT, UPDATE ON studio_project_starts TO studio_runtime;
DROP POLICY IF EXISTS studio_server ON studio_project_starts;
CREATE POLICY studio_server ON studio_project_starts TO studio_runtime USING (true) WITH CHECK (true);
