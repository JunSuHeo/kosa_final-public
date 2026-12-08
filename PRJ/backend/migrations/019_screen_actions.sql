ALTER TABLE studio_revisions
    ADD COLUMN screen_actions jsonb
    CHECK (jsonb_typeof(screen_actions) = 'array');
