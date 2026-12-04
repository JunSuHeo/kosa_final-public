-- Extra evidence for one role review, stored once next to the reviewed snapshot (snapshot_hash covers the
-- snapshot only). The implementation plan's pack lives in the immutable revision snapshot (implementation_evidence).
ALTER TABLE studio_reviews ADD COLUMN IF NOT EXISTS evidence_pack jsonb;

CREATE OR REPLACE FUNCTION studio_immutable_review_pack() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF OLD.evidence_pack IS NOT NULL AND NEW.evidence_pack IS DISTINCT FROM OLD.evidence_pack THEN
    RAISE EXCEPTION 'Role review evidence packs are immutable';
  END IF;
  RETURN NEW;
END; $$;
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='studio_review_pack_immutable'
                 AND tgrelid='studio_reviews'::regclass) THEN
    CREATE TRIGGER studio_review_pack_immutable BEFORE UPDATE ON studio_reviews
    FOR EACH ROW EXECUTE FUNCTION studio_immutable_review_pack();
  END IF;
END $$;
