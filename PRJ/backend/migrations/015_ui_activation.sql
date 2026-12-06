-- New clients enroll every repository; old immutable projects retain their basis.
ALTER TABLE studio_sources ADD COLUMN prepare_ui boolean NOT NULL DEFAULT false;
CREATE SEQUENCE studio_ui_executor_uid MINVALUE 20000 MAXVALUE 2000000000;
CREATE TABLE studio_ui_setups (
 id uuid PRIMARY KEY,
 source_id uuid NOT NULL REFERENCES studio_sources(id), owner_id text NOT NULL,
 snapshot_id uuid REFERENCES studio_code_snapshots(id), app_path text,
 status text NOT NULL CHECK(status IN ('queued','resolving','analyzing','app_selection','drafting','building','validating','review','ready','failed','unsupported','rejected')),
 apps jsonb, inventory jsonb, adapter jsonb, adapter_hash text, validation jsonb,
 validation_hash text, error text, feedback text NOT NULL DEFAULT '',
 provider text NOT NULL, model text NOT NULL, ai_mode text NOT NULL CHECK(ai_mode IN ('mock','live')),
 prompt_version text NOT NULL DEFAULT 'ui.adapter.v1', usage jsonb,
 executor_uid integer NOT NULL DEFAULT nextval('studio_ui_executor_uid') UNIQUE,
 preparation_id uuid REFERENCES studio_ui_preparations(id),
 reviewed_by text, reviewed_at timestamptz,
 created_at timestamptz NOT NULL DEFAULT now(), updated_at timestamptz NOT NULL DEFAULT now(),
 CHECK(status NOT IN ('review','ready') OR (adapter IS NOT NULL AND adapter_hash IS NOT NULL AND validation IS NOT NULL AND validation_hash IS NOT NULL)),
 CHECK(status <> 'ready' OR (preparation_id IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL))
);
CREATE INDEX studio_ui_setups_source ON studio_ui_setups(source_id,created_at DESC,id DESC);
CREATE UNIQUE INDEX studio_ui_setups_active ON studio_ui_setups(source_id) WHERE status IN ('queued','resolving','analyzing','drafting','building','validating');
CREATE INDEX studio_ui_setups_queue ON studio_ui_setups(created_at) WHERE status IN ('queued','resolving','analyzing','drafting','building','validating');
ALTER TABLE studio_ui_setups ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_ui_setups FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_ui_setups FROM anon; END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_ui_setups FROM authenticated; END IF;
END $$;
CREATE POLICY studio_server ON studio_ui_setups TO studio_runtime USING(true) WITH CHECK(true);
GRANT SELECT,INSERT,UPDATE ON studio_ui_setups TO studio_runtime;
GRANT USAGE ON SEQUENCE studio_ui_executor_uid TO studio_runtime;
CREATE FUNCTION studio_ui_setup_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='UPDATE' THEN
  IF OLD.status IN ('ready','rejected') AND NEW IS DISTINCT FROM OLD THEN RAISE EXCEPTION 'UI review is immutable'; END IF;
  IF (NEW.id,NEW.source_id,NEW.owner_id,NEW.provider,NEW.model,NEW.ai_mode,NEW.prompt_version,NEW.executor_uid,NEW.created_at)
     IS DISTINCT FROM (OLD.id,OLD.source_id,OLD.owner_id,OLD.provider,OLD.model,OLD.ai_mode,OLD.prompt_version,OLD.executor_uid,OLD.created_at)
     OR (OLD.snapshot_id IS NOT NULL AND NEW.snapshot_id IS DISTINCT FROM OLD.snapshot_id)
     OR (OLD.adapter_hash IS NOT NULL AND (NEW.adapter,NEW.adapter_hash) IS DISTINCT FROM (OLD.adapter,OLD.adapter_hash))
     OR (OLD.validation_hash IS NOT NULL AND (NEW.validation,NEW.validation_hash) IS DISTINCT FROM (OLD.validation,OLD.validation_hash))
   THEN RAISE EXCEPTION 'UI preparation basis is immutable'; END IF;
 END IF;
 IF NOT EXISTS(SELECT 1 FROM studio_sources s WHERE s.id=NEW.source_id AND s.owner_id=NEW.owner_id)
  OR (NEW.snapshot_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM studio_code_snapshots cs WHERE cs.id=NEW.snapshot_id AND cs.source_id=NEW.source_id))
  OR (NEW.preparation_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM studio_ui_preparations p WHERE p.id=NEW.preparation_id AND p.source_id=NEW.source_id AND p.snapshot_id=NEW.snapshot_id AND p.owner_id=NEW.owner_id AND p.status='ready'))
  THEN RAISE EXCEPTION 'UI preparation ownership mismatch'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER studio_ui_setup_basis BEFORE INSERT OR UPDATE ON studio_ui_setups FOR EACH ROW EXECUTE FUNCTION studio_ui_setup_guard();
CREATE TABLE studio_ui_runtime_key (id boolean PRIMARY KEY DEFAULT true CHECK(id), secret text NOT NULL);
INSERT INTO studio_ui_runtime_key(id,secret) VALUES(true,replace(gen_random_uuid()::text,'-','')||replace(gen_random_uuid()::text,'-',''));
ALTER TABLE studio_ui_runtime_key ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_ui_runtime_key FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_ui_runtime_key FROM anon; END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_ui_runtime_key FROM authenticated; END IF;
END $$;
CREATE POLICY studio_server ON studio_ui_runtime_key TO studio_runtime USING(true);
GRANT SELECT ON studio_ui_runtime_key TO studio_runtime;
-- Existing MES built-ins stay pinned; other existing connections enter the common flow.
UPDATE studio_sources SET prepare_ui=true WHERE NOT(kind='github' AND lower(repository)='https://github.com/uzini-1412/standard-single-process-mes');
ALTER SEQUENCE studio_ui_executor_uid OWNED BY studio_ui_setups.executor_uid;
