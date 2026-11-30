import psycopg
import pytest
from uuid import uuid4
from app import main
from app.api_specs import API_SPEC_PROMPT_VERSION, enqueue_on_approval
from app.config import settings
from app.db import connect
from app.worker import process
from test_business_planning import job, setup_business
from test_source_planning import repos
from test_studio import approve, bundle, generated


def ready(client, repos):
    pid, source, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    return pid, source, job(client, pid, "generate")["proposal"]


def rows(pid):
    with connect() as c:
        return c.execute("SELECT * FROM studio_api_specs WHERE project_id=%s ORDER BY version", (pid,)).fetchall()


def test_owner_approval_enqueues_once_and_versions_are_separate(client, repos):
    pid, _, proposal = ready(client, repos)
    assert rows(pid) == []
    assert approve(client, pid, proposal).status_code == approve(client, pid, proposal).status_code == 200
    assert [(r["version"], r["status"]) for r in rows(pid)] == [(1, "queued")]
    assert rows(pid)[0]["prompt_version"] == API_SPEC_PROMPT_VERSION == "api_spec.v1"
    assert rows(pid)[0]["ai_mode"] == settings().ai_mode and rows(pid)[0]["attempts"] == []
    next_proposal = job(client, pid, "revise", "문구 수정")["proposal"]
    assert len(rows(pid)) == 1
    assert approve(client, pid, next_proposal, 1).status_code == 200
    assert [r["version"] for r in rows(pid)] == [1, 2]


@pytest.mark.parametrize("blocked", [None, "assignment"])
def test_rows_pin_settings_in_mock_mode(client, repos, blocked):
    pid, source, proposal = ready(client, repos)
    if blocked:
        with connect() as c:
            c.execute("UPDATE studio_sources SET owner_id='someone-else' WHERE id=%s", (source,))
    assert approve(client, pid, proposal).status_code == 200
    row = rows(pid)[0]
    s = settings()
    assert row["status"] == ("failed" if blocked else "queued")
    assert (row["provider"], row["model"], row["ai_mode"], row["prompt_version"]) == (s.llm_provider, s.model, s.ai_mode, "api_spec.v1")


@pytest.mark.parametrize("blocked", ["assignment", "consent"])
def test_blocked_generation_never_rolls_back_approval(client, repos, monkeypatch, blocked):
    pid, source, proposal = ready(client, repos)
    if blocked == "assignment":
        with connect() as c:
            c.execute("UPDATE studio_sources SET owner_id='someone-else' WHERE id=%s", (source,))
        message = "작성자의 업무 사용 권한을 확인할 수 없어 명세를 만들지 않았습니다."
    else:
        monkeypatch.setattr("app.source_api.model_consent", lambda: {"provider": "x", "model": "new"})
        message = "현재 AI 모델에 대한 코드 전송 동의가 없어 명세를 만들 수 없습니다."
    assert approve(client, pid, proposal).status_code == 200
    assert bundle(client, pid)["project"]["current_version"] == 1
    row = rows(pid)[0]
    assert row["status"] == "failed" and row["attempts"] == [] and row["error"] == message and row["result"] is None


def test_other_http_errors_propagate_and_roll_back(client, repos, monkeypatch):
    from fastapi import HTTPException
    pid, _, proposal = ready(client, repos)
    def boom(c, project):
        raise HTTPException(500, "x")
    monkeypatch.setattr("app.api_specs.require_project_source", boom)
    assert approve(client, pid, proposal).status_code == 500
    assert bundle(client, pid)["project"]["current_version"] == 0 and rows(pid) == []


def test_database_failure_rolls_back_revision_and_spec(client, repos, monkeypatch):
    pid, _, proposal = ready(client, repos)
    def fail(c, project, version):
        enqueue_on_approval(c, project, version)
        raise psycopg.OperationalError("test")
    monkeypatch.setattr(main, "enqueue_on_approval", fail)
    with pytest.raises(psycopg.OperationalError):
        approve(client, pid, proposal)
    assert bundle(client, pid)["project"]["current_version"] == 0 and rows(pid) == []


def test_sourceless_plan_has_no_spec(client):
    pid, result = generated(client)
    assert approve(client, pid, result["proposal"]).status_code == 200
    assert rows(pid) == []


def test_upgrade_from_009_keeps_data_and_secures_table():
    from pathlib import Path
    import app.db as db
    from app.accounts import seed_policy
    source = settings().database_url
    assert "studio_test" in source
    name = "studio_test_upgrade_" + uuid4().hex[:8]
    with psycopg.connect(source, autocommit=True) as c:
        c.execute(psycopg.sql.SQL("CREATE DATABASE {}").format(psycopg.sql.Identifier(name)))
    info = psycopg.conninfo.conninfo_to_dict(source)
    info["dbname"] = name
    url = psycopg.conninfo.make_conninfo(**info)
    migrations = sorted((Path(db.__file__).parent.parent / "migrations").glob("*.sql"))
    position = next(i for i, m in enumerate(migrations) if m.name == "010_api_specs.sql")
    assert migrations[position - 1].name.startswith("009")
    try:
        with psycopg.connect(url) as c:
            for migration in migrations[:position]:
                c.execute(migration.read_text())
            seed_policy(c)
            pid = uuid4()
            c.execute("INSERT INTO studio_projects(id,owner_id,title,idea) VALUES (%s,'u','제목','업무')", (pid,))
            c.execute("INSERT INTO studio_revisions(project_id,version,snapshot,summary) VALUES (%s,0,'{}','s')", (pid,))
            c.execute("INSERT INTO studio_revisions(project_id,version,snapshot,summary) VALUES (%s,1,'{}','t')", (pid,))
            c.execute("INSERT INTO studio_revisions(project_id,version,snapshot,summary) VALUES (%s,2,'{}','u')", (pid,))
            c.execute("INSERT INTO studio_accounts(id,auth_user_id,login_id,name,role,active,provisioning_status) "
                      "VALUES ('dev-1',%s,'dev.one','개발자','DEVELOPER',true,'ready')", (uuid4(),))
            default = c.execute("SELECT enabled FROM studio_role_permissions WHERE role='DEVELOPER' AND permission='plans.create'").fetchone()[0]
            c.execute("UPDATE studio_role_permissions SET enabled=%s WHERE role='DEVELOPER' AND permission='plans.create'", (not default,))
            before = {t: c.execute(f"SELECT md5(string_agg(x::text,'|' ORDER BY x::text)) FROM {t} x").fetchone()[0]
                      for t in ("studio_projects", "studio_revisions", "studio_role_permissions", "studio_accounts")}
            assert all(before.values())
            assert c.execute("SELECT count(*) FROM studio_accounts WHERE role='DEVELOPER'").fetchone()[0] == 1
        with psycopg.connect(url) as c:
            c.execute(migrations[position].read_text())
        with psycopg.connect(url) as c:
            after = {t: c.execute(f"SELECT md5(string_agg(x::text,'|' ORDER BY x::text)) FROM {t} x").fetchone()[0] for t in before}
            assert after == before
            assert c.execute("SELECT relrowsecurity FROM pg_class WHERE relname='studio_api_specs'").fetchone()[0]
            assert c.execute("SELECT roles::text FROM pg_policies WHERE tablename='studio_api_specs' AND policyname='studio_server'").fetchone()[0] == "{studio_runtime}"
            def can(role, privilege):
                return c.execute("SELECT has_table_privilege(%s,'studio_api_specs',%s)", (role, privilege)).fetchone()[0]
            assert [can("studio_runtime", p) for p in ("SELECT", "INSERT", "UPDATE", "DELETE")] == [True, True, True, False]
            roles = ["public"] + [r[0] for r in c.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')").fetchall()]
            for role in roles:
                assert not any(can(role, p) for p in ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"))
            for column in ("provider", "model", "ai_mode", "prompt_version"):
                values = {"provider": "p", "model": "m", "ai_mode": "mock", "prompt_version": "v", column: None}
                with pytest.raises(psycopg.errors.NotNullViolation), c.transaction():
                    c.execute("INSERT INTO studio_api_specs(project_id,version,status,provider,model,ai_mode,prompt_version) VALUES (%s,1,'queued',%s,%s,%s,%s)",
                              (pid, values["provider"], values["model"], values["ai_mode"], values["prompt_version"]))
            insert = "INSERT INTO studio_api_specs(project_id,version,status,provider,model,ai_mode,prompt_version) VALUES (%s,%s,%s,'p','m','mock','v')"
            c.execute(insert, (pid, 1, "queued"))
            for version, status, error in [(1, "queued", psycopg.errors.UniqueViolation),
                                           (0, "queued", psycopg.errors.CheckViolation),
                                           (2, "bogus", psycopg.errors.CheckViolation),
                                           (9, "queued", psycopg.errors.ForeignKeyViolation)]:
                with pytest.raises(error) as raised, c.transaction():
                    c.execute(insert, (pid, version, status))
                assert type(raised.value) is error
            for status, result in [("completed", None), ("queued", psycopg.types.json.Jsonb({}))]:
                with pytest.raises(psycopg.errors.CheckViolation), c.transaction():
                    c.execute("UPDATE studio_api_specs SET status=%s,result=%s WHERE version=1", (status, result))
    finally:
        with psycopg.connect(source, autocommit=True) as c:
            c.execute(psycopg.sql.SQL("DROP DATABASE {} WITH (FORCE)").format(psycopg.sql.Identifier(name)))
