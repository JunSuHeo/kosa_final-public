ALTER TABLE studio_reviews
    ADD COLUMN auto_spec boolean NOT NULL DEFAULT false,
    ADD COLUMN developer_draft jsonb,
    ADD COLUMN spec_resolutions jsonb,
    ADD COLUMN spec_error text;
