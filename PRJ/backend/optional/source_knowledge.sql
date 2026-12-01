-- Run as the migration owner after the standard Studio migrations.
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
SET LOCAL search_path = public, extensions;

CREATE TABLE IF NOT EXISTS studio_source_knowledge (
    snapshot_id uuid PRIMARY KEY REFERENCES studio_code_snapshots(id) ON DELETE CASCADE,
    graph jsonb NOT NULL,
    graph_version text NOT NULL,
    embedding_model text NOT NULL
);

DO $$ BEGIN
    IF EXISTS (SELECT FROM information_schema.columns WHERE table_schema = 'public'
               AND table_name = 'studio_source_knowledge' AND column_name = 'gortex_version') THEN
        ALTER TABLE studio_source_knowledge RENAME COLUMN gortex_version TO graph_version;
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS studio_source_knowledge_documents (
    snapshot_id uuid NOT NULL REFERENCES studio_source_knowledge(snapshot_id) ON DELETE CASCADE,
    ordinal integer NOT NULL,
    kind text NOT NULL CHECK (kind IN ('source', 'commit')),
    source_ref text NOT NULL,
    paths text[] NOT NULL,
    body text NOT NULL,
    embedding vector NOT NULL,
    PRIMARY KEY (snapshot_id, ordinal)
);

ALTER TABLE studio_source_knowledge ENABLE ROW LEVEL SECURITY;
ALTER TABLE studio_source_knowledge_documents ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_source_knowledge, studio_source_knowledge_documents FROM PUBLIC;
GRANT SELECT, INSERT ON studio_source_knowledge, studio_source_knowledge_documents TO studio_runtime;
DO $$
DECLARE role_name text;
BEGIN
    IF EXISTS (SELECT FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace
               WHERE e.extname = 'vector' AND n.nspname = 'extensions') THEN
        GRANT USAGE ON SCHEMA extensions TO studio_runtime;
    END IF;
    FOR role_name IN SELECT rolname FROM pg_roles WHERE rolname IN ('anon', 'authenticated') LOOP
        EXECUTE format('REVOKE ALL ON studio_source_knowledge, studio_source_knowledge_documents FROM %I', role_name);
    END LOOP;
END $$;
DROP POLICY IF EXISTS studio_server ON studio_source_knowledge;
DROP POLICY IF EXISTS studio_server ON studio_source_knowledge_documents;
CREATE POLICY studio_server ON studio_source_knowledge TO studio_runtime USING (true) WITH CHECK (true);
CREATE POLICY studio_server ON studio_source_knowledge_documents TO studio_runtime USING (true) WITH CHECK (true);
COMMIT;
