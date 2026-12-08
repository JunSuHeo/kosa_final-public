ALTER TABLE studio_proposals
    ADD COLUMN review_answers jsonb NOT NULL DEFAULT '{}',
    ADD COLUMN review_changes jsonb NOT NULL DEFAULT '[]';
