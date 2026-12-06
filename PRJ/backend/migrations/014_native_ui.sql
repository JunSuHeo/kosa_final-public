CREATE TABLE studio_ui_preparations (
  id uuid PRIMARY KEY,
  source_id uuid NOT NULL REFERENCES studio_sources(id),
  owner_id text NOT NULL,
  snapshot_id uuid REFERENCES studio_code_snapshots(id),
  app text NOT NULL DEFAULT 'mes_fe',
  adapter_version text NOT NULL,
  validation_version text NOT NULL,
  status text NOT NULL CHECK (status IN ('queued','resolving','analyzing','adapter_waiting','building','validating','ready','failed')),
  error text,
  catalog jsonb,
  bundle_hash text CHECK (bundle_hash IS NULL OR bundle_hash ~ '^[0-9a-f]{64}$'),
  total_screens integer NOT NULL DEFAULT 0 CHECK (total_screens>=0),
  verified_screens integer NOT NULL DEFAULT 0 CHECK (verified_screens BETWEEN 0 AND total_screens),
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now(),
  CHECK (status <> 'ready' OR (snapshot_id IS NOT NULL AND catalog IS NOT NULL AND bundle_hash IS NOT NULL
    AND total_screens>0 AND verified_screens=total_screens AND COALESCE(jsonb_typeof(catalog->'screens')='array',false) AND COALESCE(jsonb_typeof(catalog->'version')='string',false) AND jsonb_array_length(catalog->'screens')=total_screens))
);
CREATE INDEX studio_ui_source ON studio_ui_preparations(source_id,created_at DESC,id DESC);
CREATE INDEX studio_ui_queue ON studio_ui_preparations(created_at) WHERE status IN ('queued','resolving','analyzing','building','validating');
CREATE UNIQUE INDEX studio_ui_active ON studio_ui_preparations(source_id)
  WHERE status IN ('queued','resolving','analyzing','building','validating');
ALTER TABLE studio_source_publications ADD COLUMN ui_preparation_id uuid REFERENCES studio_ui_preparations(id);
ALTER TABLE studio_ui_preparations ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON studio_ui_preparations FROM PUBLIC;
DO $$ BEGIN
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='anon') THEN REVOKE ALL ON studio_ui_preparations FROM anon; END IF;
  IF EXISTS (SELECT FROM pg_roles WHERE rolname='authenticated') THEN REVOKE ALL ON studio_ui_preparations FROM authenticated; END IF;
END $$;
CREATE POLICY studio_server ON studio_ui_preparations TO studio_runtime USING (true) WITH CHECK (true);
GRANT SELECT,INSERT,UPDATE ON studio_ui_preparations TO studio_runtime;
CREATE FUNCTION studio_ui_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF TG_OP='DELETE' THEN RAISE EXCEPTION 'Verified native UI bundles are immutable'; END IF;
  IF TG_OP='UPDATE' THEN
    IF OLD.status='ready' AND NEW IS DISTINCT FROM OLD THEN
      RAISE EXCEPTION 'Verified native UI bundles are immutable';
    END IF;
    IF (NEW.id,NEW.source_id,NEW.owner_id,NEW.app,NEW.adapter_version,NEW.validation_version,NEW.created_at)
      IS DISTINCT FROM (OLD.id,OLD.source_id,OLD.owner_id,OLD.app,OLD.adapter_version,OLD.validation_version,OLD.created_at)
      OR (OLD.snapshot_id IS NOT NULL AND NEW.snapshot_id IS DISTINCT FROM OLD.snapshot_id) THEN
      RAISE EXCEPTION 'Native UI identity is immutable';
    END IF;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM studio_sources s WHERE s.id=NEW.source_id AND s.owner_id=NEW.owner_id)
    OR (NEW.snapshot_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM studio_code_snapshots cs WHERE cs.id=NEW.snapshot_id AND cs.source_id=NEW.source_id)) THEN
    RAISE EXCEPTION 'Native UI ownership mismatch';
  END IF;
  RETURN NEW;
END $$;
CREATE TRIGGER studio_ui_immutable BEFORE INSERT OR UPDATE OR DELETE ON studio_ui_preparations FOR EACH ROW EXECUTE FUNCTION studio_ui_guard();
