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

-- What each code-transfer confirmation covered. NULL: before API spec excerpts were in scope (planning only).
ALTER TABLE studio_projects ADD COLUMN IF NOT EXISTS code_consent_scope text;
ALTER TABLE studio_source_publications ADD COLUMN IF NOT EXISTS consent_scope text;
CREATE OR REPLACE FUNCTION studio_project_source_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF (OLD.planning_type,OLD.source_id,OLD.code_snapshot_id,OLD.forked_from,OLD.code_model_consent,OLD.source_publication_id,OLD.start_mode,OLD.planning_intent,OLD.code_consent_scope)
      IS DISTINCT FROM
     (NEW.planning_type,NEW.source_id,NEW.code_snapshot_id,NEW.forked_from,NEW.code_model_consent,NEW.source_publication_id,NEW.start_mode,NEW.planning_intent,NEW.code_consent_scope)
  THEN RAISE EXCEPTION 'Planning source is immutable'; END IF;
  RETURN NEW;
END $$;
