CREATE TABLE studio_attachments (
  id uuid PRIMARY KEY,
  owner_id text NOT NULL,
  project_id uuid REFERENCES studio_projects(id) DEFERRABLE INITIALLY IMMEDIATE,
  message_id bigint REFERENCES studio_messages(id) DEFERRABLE INITIALLY IMMEDIATE,
  filename text NOT NULL,
  size_bytes integer NOT NULL CHECK (size_bytes > 0 AND size_bytes <= 10485760),
  page_count integer NOT NULL CHECK (page_count BETWEEN 1 AND 30),
  sha256 text NOT NULL CHECK (length(sha256) = 64),
  status text NOT NULL DEFAULT 'uploaded' CHECK (status IN ('uploaded','analyzing','ready','failed')),
  analysis jsonb,
  provider text, model text, ai_mode text, prompt_version text,
  error text,
  usage jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now(),
  CHECK ((project_id IS NULL) = (message_id IS NULL)),
  CHECK ((status = 'ready') = (analysis IS NOT NULL))
);
CREATE INDEX studio_attachments_project ON studio_attachments(project_id, message_id);
CREATE INDEX studio_attachments_staged ON studio_attachments(created_at) WHERE project_id IS NULL;
ALTER TABLE studio_attachments ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_attachments FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_attachments FROM anon; END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_attachments FROM authenticated; END IF;
END $$;
CREATE POLICY studio_server ON studio_attachments TO studio_runtime USING (true) WITH CHECK (true);
GRANT SELECT,INSERT,UPDATE,DELETE ON studio_attachments TO studio_runtime;
CREATE FUNCTION studio_attachment_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP = 'DELETE' THEN
    IF OLD.project_id IS NOT NULL THEN RAISE EXCEPTION 'Sent attachments are immutable'; END IF;
    RETURN OLD;
  END IF;
  IF (NEW.id,NEW.owner_id,NEW.filename,NEW.size_bytes,NEW.page_count,NEW.sha256,NEW.created_at)
      IS DISTINCT FROM (OLD.id,OLD.owner_id,OLD.filename,OLD.size_bytes,OLD.page_count,OLD.sha256,OLD.created_at)
     OR (OLD.project_id IS NOT NULL AND (NEW.project_id,NEW.message_id) IS DISTINCT FROM (OLD.project_id,OLD.message_id))
     OR (OLD.status = 'ready' AND NEW IS DISTINCT FROM OLD)
  THEN RAISE EXCEPTION 'Attachment identity and completed analysis are immutable'; END IF;
  IF NEW.project_id IS NOT NULL AND NOT EXISTS (
    SELECT 1 FROM studio_messages m JOIN studio_projects p ON p.id=m.project_id
    WHERE m.id=NEW.message_id AND p.id=NEW.project_id AND p.owner_id=NEW.owner_id AND m.role='user'
  ) THEN RAISE EXCEPTION 'Attachment message ownership mismatch'; END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER studio_attachment_immutable BEFORE UPDATE OR DELETE ON studio_attachments
FOR EACH ROW EXECUTE FUNCTION studio_attachment_guard();
