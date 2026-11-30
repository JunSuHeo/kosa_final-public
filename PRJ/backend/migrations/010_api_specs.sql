CREATE TABLE studio_api_specs (
  project_id uuid NOT NULL,
  version integer NOT NULL CHECK (version > 0),
  status text NOT NULL CHECK (status IN ('queued','running','completed','failed')),
  result jsonb,
  error text,
  provider text NOT NULL,
  model text NOT NULL,
  ai_mode text NOT NULL,
  prompt_version text NOT NULL,
  attempts jsonb NOT NULL DEFAULT '[]',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (project_id, version),
  CHECK ((status = 'completed') = (result IS NOT NULL)),
  FOREIGN KEY (project_id, version) REFERENCES studio_revisions(project_id, version) DEFERRABLE INITIALLY IMMEDIATE
);

ALTER TABLE studio_api_specs ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_api_specs FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN
    REVOKE ALL ON studio_api_specs FROM anon;
  END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN
    REVOKE ALL ON studio_api_specs FROM authenticated;
  END IF;
END $$;
GRANT SELECT, INSERT, UPDATE ON studio_api_specs TO studio_runtime;
CREATE POLICY studio_server ON studio_api_specs TO studio_runtime USING (true) WITH CHECK (true);
