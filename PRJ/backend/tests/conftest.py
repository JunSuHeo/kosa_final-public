import pytest
from fastapi.testclient import TestClient
from app import repositories, source_knowledge
from app.config import settings
from app.db import connect, initialize
from app.main import app


@pytest.fixture(autouse=True)
def isolated_database():
    assert "studio_test" in settings().database_url, (
        "Tests require the isolated studio_test PostgreSQL database"
    )
    assert settings().ai_mode == settings().auth_mode == "mock"
    initialize()
    repositories.SECRET_EXCERPTS.clear()
    source_knowledge.DERIVED.clear()
    repositories.LLM_PICKS.clear()
    repositories.RERANKS.clear()
    with connect() as c:
        c.execute(
            "TRUNCATE studio_project_starts,studio_github_authorizations,studio_github_connections,studio_messages,studio_proposals,studio_jobs,studio_revisions,studio_projects,studio_sources,studio_code_snapshots RESTART IDENTITY CASCADE"
        )


@pytest.fixture
def client():
    with TestClient(app, headers={"Authorization": "Bearer local:alice"}) as c:
        yield c


@pytest.fixture
def legacy_business_prompts(monkeypatch):
    from app.main import CONVERSATION_PROMPTS

    monkeypatch.setitem(CONVERSATION_PROMPTS, "discuss", "business.v7")
    monkeypatch.setitem(CONVERSATION_PROMPTS, "generate", "business.v8")
