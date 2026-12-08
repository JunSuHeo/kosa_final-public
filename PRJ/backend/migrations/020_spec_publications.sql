CREATE TABLE studio_spec_workflows (
    project_id uuid NOT NULL,
    version integer NOT NULL,
    items jsonb NOT NULL,
    generation integer NOT NULL DEFAULT 0,
    final_specification text,
    published_by text,
    published_at timestamptz,
    PRIMARY KEY (project_id, version),
    FOREIGN KEY (project_id, version) REFERENCES studio_revisions(project_id, version),
    CHECK ((published_by IS NULL) = (published_at IS NULL)),
    CHECK ((final_specification IS NULL) = (published_at IS NULL))
);
ALTER TABLE studio_spec_workflows ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_spec_workflows FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_spec_workflows FROM anon; END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_spec_workflows FROM authenticated; END IF;
END $$;
GRANT SELECT, INSERT, UPDATE ON studio_spec_workflows TO studio_runtime;
CREATE POLICY workflow_read ON studio_spec_workflows FOR SELECT TO studio_runtime USING (true);
CREATE POLICY workflow_create ON studio_spec_workflows FOR INSERT TO studio_runtime WITH CHECK (published_at IS NULL);
CREATE POLICY workflow_edit ON studio_spec_workflows FOR UPDATE TO studio_runtime USING (published_at IS NULL) WITH CHECK (true);
