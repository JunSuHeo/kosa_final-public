-- Indexes for the first-page lists: the latest job per project (GET /api/projects)
-- and the projects of one source (GET /api/shared/sources/{id}/projects).
CREATE INDEX IF NOT EXISTS studio_jobs_project_latest ON studio_jobs(project_id, created_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS studio_projects_source ON studio_projects(source_id, updated_at DESC) WHERE source_id IS NOT NULL;
