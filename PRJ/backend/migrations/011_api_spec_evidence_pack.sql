-- Extra evidence for one API spec, stored once and pinned to the code snapshot and its hash.
ALTER TABLE studio_api_specs ADD COLUMN IF NOT EXISTS evidence_pack jsonb;

CREATE OR REPLACE FUNCTION studio_immutable_api_spec_pack() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.evidence_pack IS NOT NULL AND NEW.evidence_pack IS DISTINCT FROM OLD.evidence_pack THEN
    RAISE EXCEPTION 'API spec evidence packs are immutable';
  END IF;
  RETURN NEW;
END; $$;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='studio_api_spec_pack_immutable') THEN
    CREATE TRIGGER studio_api_spec_pack_immutable BEFORE UPDATE ON studio_api_specs
    FOR EACH ROW EXECUTE FUNCTION studio_immutable_api_spec_pack();
  END IF;
END $$;
