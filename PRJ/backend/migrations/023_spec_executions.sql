-- Execution evidence is recorded after design publication without editing the published specification.
CREATE TABLE studio_spec_executions (
    project_id uuid NOT NULL,
    version integer NOT NULL,
    generation integer NOT NULL DEFAULT 0 CHECK (generation >= 0),
    results jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(results) = 'object'),
    PRIMARY KEY (project_id, version),
    FOREIGN KEY (project_id, version) REFERENCES studio_spec_workflows(project_id, version)
);
ALTER TABLE studio_spec_executions ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_spec_executions FROM PUBLIC;
GRANT SELECT, INSERT, UPDATE ON studio_spec_executions TO studio_runtime;
CREATE POLICY execution_read ON studio_spec_executions FOR SELECT TO studio_runtime USING (true);
CREATE POLICY execution_create ON studio_spec_executions FOR INSERT TO studio_runtime WITH CHECK (true);
CREATE POLICY execution_edit ON studio_spec_executions FOR UPDATE TO studio_runtime USING (true) WITH CHECK (true);
