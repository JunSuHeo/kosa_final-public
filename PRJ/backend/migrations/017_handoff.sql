CREATE TABLE studio_handoff_reviews (
    project_id uuid NOT NULL,
    version integer NOT NULL CHECK (version > 0),
    questions jsonb NOT NULL,
    specification text NOT NULL,
    PRIMARY KEY (project_id, version),
    FOREIGN KEY (project_id, version) REFERENCES studio_revisions(project_id, version) DEFERRABLE INITIALLY IMMEDIATE
);
ALTER TABLE studio_handoff_reviews ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_handoff_reviews FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN
    REVOKE ALL ON studio_handoff_reviews FROM anon;
  END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN
    REVOKE ALL ON studio_handoff_reviews FROM authenticated;
  END IF;
END $$;
GRANT SELECT, INSERT ON studio_handoff_reviews TO studio_runtime;
CREATE POLICY studio_server ON studio_handoff_reviews TO studio_runtime USING (true) WITH CHECK (true);
