import copy
import time
import psycopg
import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4
from app import api_specs, main, worker
from app.api_spec_schema import ApiSpec
from app.generation import ModelError, strict_schema
from app.api_specs import API_SPEC_PROMPT_VERSION, enqueue_on_approval
from app.config import settings
from app.db import connect
from app.repositories import process_analysis
from app.worker import process
from test_accounts import auth_server, create
from test_assignments import auth
from test_business_planning import job, publish, setup_business
from test_source_planning import git, queue, repos, source_body
from test_studio import approve, bundle, confirm_items, generated

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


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


@pytest.mark.parametrize("mode", ["conversation", "direct"])
def test_approval_and_fork_do_not_deadlock(client, repos, monkeypatch, mode):
    pid, source, proposal = ready(client, repos)
    (repos / "alpha" / "later.py").write_text("value = 1\n")
    git(repos / "alpha", "add", "later.py")
    git(repos / "alpha", "commit", "-qm", "later")
    snapshot = queue(client, source)
    process_analysis(snapshot["id"])
    fork = source_body(source, snapshot, forked_from=pid)
    if mode == "conversation":
        publication, _ = publish(client, source, snapshot["id"])
        fork.update(start_mode="conversation", source_publication_id=publication["id"])
    project_locked, fork_waiting = Event(), Event()

    def enqueue(*args):
        project_locked.set()
        assert fork_waiting.wait(10)
        return enqueue_on_approval(*args)

    monkeypatch.setattr(main, "enqueue_on_approval", enqueue)
    with ThreadPoolExecutor(2) as pool:
        approval = pool.submit(approve, client, pid, proposal)
        assert project_locked.wait(10)
        creation = pool.submit(client.post, "/api/projects", json=fork)
        # Approval holds the project row; continue only once the fork is really waiting for it.
        deadline = time.monotonic() + 8
        waiting = False
        while not waiting and time.monotonic() < deadline:
            with connect() as c:
                waiting = c.execute("SELECT EXISTS (SELECT FROM pg_locks WHERE NOT granted) AS w").fetchone()["w"]
            time.sleep(0.02)
        fork_waiting.set()
        assert waiting
        assert approval.result(timeout=15).status_code == 200
        assert creation.result(timeout=15).status_code == 201
    assert [r["version"] for r in rows(pid)] == [1]


@pytest.mark.parametrize("blocked", [None, "assignment"])
def test_rows_pin_settings_in_mock_mode(client, repos, blocked):
    pid, source, proposal = ready(client, repos)
    confirm_items(client, pid, proposal)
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
    confirm_items(client, pid, proposal)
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


def test_enqueue_conflict_rolls_back_whole_approval(client, repos, monkeypatch):
    pid, _, proposal = ready(client, repos)
    def twice(c, project, version):
        enqueue_on_approval(c, project, version)
        enqueue_on_approval(c, project, version)
    def state():
        with connect() as c:
            return [c.execute(q, (pid,)).fetchall() for q in (
                "SELECT version FROM studio_revisions WHERE project_id=%s ORDER BY version",
                "SELECT current_version FROM studio_projects WHERE id=%s",
                "SELECT id,status,approved_version FROM studio_proposals WHERE project_id=%s ORDER BY id",
                "SELECT j.id,j.status FROM studio_jobs j JOIN studio_proposals p ON p.job_id=j.id WHERE p.project_id=%s",
                "SELECT id FROM studio_messages WHERE project_id=%s ORDER BY id",
                "SELECT version FROM studio_api_specs WHERE project_id=%s")]
    before = state()
    monkeypatch.setattr(main, "enqueue_on_approval", twice)
    with pytest.raises(psycopg.errors.UniqueViolation):
        approve(client, pid, proposal)
    assert state() == before
    assert before[2][0]["status"] == "pending" and before[3][0]["status"] == "waiting_review" and before[5] == []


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


def approved(client, repos):
    pid, source, proposal = ready(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    return pid, source


def confirmed(pid, version=1):
    with connect() as c:
        return c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=%s", (pid, version)).fetchone()["snapshot"]


def test_worker_completes_once_without_changing_plan(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    before, calls = bundle(client, pid), []
    original = api_specs.generate_api_spec
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *a: calls.append(a) or original(*a))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: api_specs.process_api_spec(pid, 1), range(2)))
    row = rows(pid)[0]
    assert len(calls) == 1 and row["status"] == "completed" and len(row["attempts"]) == 1
    assert "로컬 데모" in row["result"]["spec"]["summary"]
    assert row["result"]["verification"]["version"] == "routes.v1"
    attempt = row["attempts"][0]
    s = settings()
    assert (attempt["provider"], attempt["model"], attempt["ai_mode"], attempt["prompt_version"]) == (s.llm_provider, s.model, s.ai_mode, "api_spec.v1")
    assert attempt["status"] == "completed" and attempt["started_at"] and attempt["finished_at"]
    assert bundle(client, pid) == before


@pytest.mark.parametrize("failure", ["model", "format", "unexpected", "evidence", "provider", "settings", "mode", "prompt", "code"])
def test_failure_is_safe_and_author_can_continue(client, repos, monkeypatch, failure):
    pid, _ = approved(client, repos)
    usage = {"tokens": {"total_tokens": 7}}
    if failure == "model":
        def fail(*args):
            raise ModelError("안전한 오류", usage=usage)
        monkeypatch.setattr(api_specs, "generate_api_spec", fail)
    elif failure == "unexpected":
        def fail(*args):
            raise KeyError("secret-prompt-text")
        monkeypatch.setattr(api_specs, "generate_api_spec", fail)
    elif failure in {"format", "evidence"}:
        bad = copy.deepcopy(api_specs.mock_api_spec(confirmed(pid)))
        if failure == "evidence":
            bad["endpoints"][0]["evidence"] = [{"evidence_id": "missing-id", "quote": "x"}]
        else:
            bad["endpoints"][0]["feature_ids"] = ["ai-made-up-id"]
        monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (bad, usage))
    else:
        if failure == "code":
            with connect() as c:
                c.execute("SET session_replication_role=replica")
                c.execute("UPDATE studio_revisions SET snapshot=jsonb_set(snapshot,'{source_context,snapshot_id}','\"other\"') WHERE project_id=%s AND version=1", (pid,))
        else:
            column = {"provider": "provider", "settings": "model", "mode": "ai_mode", "prompt": "prompt_version"}[failure]
            with connect() as c:
                c.execute(f"UPDATE studio_api_specs SET {column}='old' WHERE project_id=%s", (pid,))
        monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: pytest.fail("must not call AI"))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "failed" and row["result"] is None and row["error"]
    assert row["attempts"][-1]["status"] == "failed" and row["attempts"][-1]["error"] == row["error"]
    if failure in {"model", "format", "evidence"}:
        assert row["attempts"][-1]["usage"] == usage
    if failure in {"format", "evidence"}:
        assert row["error"] == "생성된 명세를 검증하지 못했습니다. 다시 생성해 주세요."
        assert "missing-id" not in str(row) and "ai-made-up-id" not in str(row)
    if failure == "model":
        assert row["error"] == "안전한 오류"
    if failure == "unexpected":
        assert row["error"] == api_specs.UNEXPECTED_ERROR and "secret" not in str(row)
    assert bundle(client, pid)["project"]["current_version"] == 1
    if failure != "code":  # the code case corrupts the revision itself, which the author's own jobs also check
        assert job(client, pid, "revise", "제품 목표에 승인 시간 단축을 추가해 주세요")["job"]["status"] == "waiting_review"


def test_model_error_message_is_limited(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    def fail(*args):
        raise ModelError("가" * 900)
    monkeypatch.setattr(api_specs, "generate_api_spec", fail)
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0]["error"] == "가" * 500


def test_restart_preserves_attempt_and_verifier_error_is_unconfirmed(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    snapshot = confirmed(pid)
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='running',attempts='[{\"status\":\"running\"}]' WHERE project_id=%s", (pid,))
    value = api_specs.mock_api_spec(snapshot)
    endpoint, evidence = value["endpoints"][0], snapshot["source_context"]["evidence"][0]
    endpoint.update(action="reuse", evidence=[{"evidence_id": evidence["id"], "quote": evidence["quote"]}])
    value["decision"] = "none"
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (value, {}))
    def broken(*args):
        raise RecursionError("test")
    monkeypatch.setattr(api_specs, "verify_routes", broken)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert [a["status"] for a in row["attempts"]] == ["interrupted", "completed"]
    assert row["result"]["spec"]["decision"] == "none"
    assert row["result"]["verification"]["decision"] == "undetermined"
    assert row["result"]["verification"]["endpoints"][endpoint["id"]]["reason"] == "verifier_error"
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0] == row


def test_live_request_uses_only_allowed_context(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    snapshot = confirmed(pid)
    captured = []
    def complete(*args, **kwargs):
        captured.append((args, kwargs))
        return api_specs.mock_api_spec(snapshot), {}
    monkeypatch.setattr(api_specs, "structured_completion", complete)
    api_specs.generate_api_spec({**rows(pid)[0], "ai_mode": "live"}, snapshot)
    args, kwargs = captured[0]
    assert set(args[1]) == {"prd", "requirements", "features", "flow", "screens", "implementation", "source_context"}
    assert args[1]["source_context"] == snapshot["source_context"]
    assert kwargs["max_tokens"] == 16000 and "비신뢰" in args[3]


@pytest.mark.parametrize("marker,decision", [("", "changes"), ("[API 변경 없음]", "none"), ("[API 판단 불가]", "undetermined")])
def test_mock_decisions(client, repos, marker, decision):
    pid, _ = approved(client, repos)
    snapshot = confirmed(pid)
    snapshot["prd"]["title"] = marker + " 기획"
    value = api_specs.mock_api_spec(snapshot)
    api_specs.validate_api_spec(value, snapshot)
    assert value["decision"] == decision


def test_strict_schema_fits_api_spec_format():
    schema = strict_schema(ApiSpec)
    objects = []
    def walk(value):
        if isinstance(value, dict):
            assert "default" not in value
            if value.get("type") == "object":
                objects.append(value)
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk(schema)
    assert len(objects) > 5
    assert all(o["additionalProperties"] is False and o["required"] == list(o["properties"]) for o in objects)
    endpoint = schema["$defs"]["Endpoint"]["properties"]
    assert endpoint["id"]["pattern"] == "^api-.+" and endpoint["path"]["maxLength"] == 300


def test_queue_loop_continues_after_one_spec_raises(client, repos, monkeypatch, caplog):
    pid, _ = approved(client, repos)
    assert approve(client, pid, job(client, pid, "revise", "문구 수정")["proposal"], 1).status_code == 200
    calls = []
    def flaky(project_id, version):
        calls.append(version)
        if version == 1:
            raise RuntimeError("secret-text")
    monkeypatch.setattr(worker, "process_api_spec", flaky)
    with caplog.at_level("ERROR", logger="app.worker"):
        worker._process_api_specs()
    assert calls == [1, 2]
    assert f"{pid}/1" in caplog.text and "RuntimeError" in caplog.text and "secret-text" not in caplog.text


USAGE = {"tokens": {"total_tokens": 7}}


def twice_once(pid, monkeypatch, value, usage=USAGE, error=None):
    calls = []
    def generate(*args):
        calls.append(args)
        if error:
            raise error
        return value, usage
    monkeypatch.setattr(api_specs, "generate_api_spec", generate)
    api_specs.process_api_spec(pid, 1)
    api_specs.process_api_spec(pid, 1)
    return calls, rows(pid)[0]


def test_nul_in_ai_output_fails_once_with_usage(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    value = api_specs.mock_api_spec(confirmed(pid))
    value["endpoints"][0]["responses"][0]["description"] = "a\x00b"
    calls, row = twice_once(pid, monkeypatch, value)
    assert len(calls) == 1 and row["status"] == "failed" and row["result"] is None
    assert row["error"] == api_specs.FORMAT_ERROR and len(row["attempts"]) == 1
    assert row["attempts"][0]["usage"] == USAGE and row["attempts"][0]["error"] == api_specs.FORMAT_ERROR


def test_nul_in_ai_output_key_is_rejected(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    value = api_specs.mock_api_spec(confirmed(pid))
    value["extra\x00"] = 1
    calls, row = twice_once(pid, monkeypatch, value)
    assert len(calls) == 1 and row["status"] == "failed" and row["error"] == api_specs.FORMAT_ERROR


def test_result_save_data_error_fails_once(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    value = api_specs.mock_api_spec(confirmed(pid))
    check = {"status": "unconfirmed", "reason": "a\x00b", "declarations": [], "any_method": False, "config_prefix_excluded": False}
    monkeypatch.setattr(api_specs, "verify_routes", lambda *args: {"api-demo-1": check})
    calls, row = twice_once(pid, monkeypatch, value)
    assert len(calls) == 1 and row["status"] == "failed" and row["result"] is None
    assert row["error"] == api_specs.SAVE_ERROR and len(row["attempts"]) == 1
    assert row["attempts"][0]["status"] == "failed" and row["attempts"][0]["error"] == api_specs.SAVE_ERROR
    assert row["attempts"][0]["usage"] == USAGE


@pytest.mark.parametrize("failing", [False, True])
def test_nul_in_usage_keeps_minimal_record(client, repos, monkeypatch, failing):
    pid, _ = approved(client, repos)
    usage = {"provider": "x\x00", "tokens": {"total_tokens": 7, "prompt_tokens": 3, "details": {"a\x00": 1}, "note": "n\x00"}}
    value = api_specs.mock_api_spec(confirmed(pid))
    error = ModelError("a\x00b", usage=usage) if failing else None
    calls, row = twice_once(pid, monkeypatch, value, usage, error)
    assert len(calls) == 1 and row["status"] == ("failed" if failing else "completed")
    assert row["attempts"][0]["usage"] == {"tokens": {"total_tokens": 7, "prompt_tokens": 3}}
    if failing:
        assert row["error"] == api_specs.UNEXPECTED_ERROR


FULL_USAGE = {
    "stage": "api_spec", "provider": "openrouter", "model": "m", "prompt_version": "api_spec.v1", "response_id": "gen-1",
    "tokens": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": 0.0012,
               "prompt_tokens_details": {"cached_tokens": 0}, "completion_tokens_details": {"reasoning_tokens": 3}},
}
LONE = chr(0xD800)


def fail_save_once(monkeypatch):
    real, calls = api_specs._save, []
    def save(*args):
        calls.append(args)
        if len(calls) == 1:
            raise psycopg.errors.UntranslatableCharacter("test")
        return real(*args)
    monkeypatch.setattr(api_specs, "_save", save)


def test_full_usage_is_stored_unchanged(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    _, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)), FULL_USAGE)
    assert row["status"] == "completed" and row["attempts"][0]["usage"] == FULL_USAGE


def test_full_usage_is_stored_unchanged_on_validation_failure(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    value = api_specs.mock_api_spec(confirmed(pid))
    value["endpoints"][0]["feature_ids"] = ["made-up"]
    calls, row = twice_once(pid, monkeypatch, value, FULL_USAGE)
    assert len(calls) == 1 and row["status"] == "failed" and row["attempts"][0]["usage"] == FULL_USAGE


BAD_USAGE = [
    {"tokens": {"total_tokens": 7, "prompt_tokens": float("nan"), "completion_tokens": float("inf")}},
    {"tokens": {"total_tokens": 7}, "extra": {"a": [float("-inf")]}},
    {"tokens": {"total_tokens": 7, LONE: 1}, "response_id": "x" + LONE},
    {"tokens": {"total_tokens": 7, "big": 10 ** 5000}, "obj": object()},
]


@pytest.mark.parametrize("usage", BAD_USAGE)
def test_unstorable_usage_never_blocks_saving(client, repos, monkeypatch, usage):
    pid, _ = approved(client, repos)
    calls, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)), usage)
    assert len(calls) == 1 and row["status"] == "completed"
    assert row["attempts"][0]["usage"] == {"tokens": {"total_tokens": 7}}


@pytest.mark.parametrize("usage", BAD_USAGE)
def test_unstorable_usage_with_result_save_failure_fails_once(client, repos, monkeypatch, usage):
    pid, _ = approved(client, repos)
    fail_save_once(monkeypatch)
    calls, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)), usage)
    assert len(calls) == 1 and row["status"] == "failed" and row["result"] is None and row["error"] == api_specs.SAVE_ERROR
    assert row["attempts"][0]["usage"] == {"tokens": {"total_tokens": 7}} and row["attempts"][0]["status"] == "failed"


def test_fallback_keeps_earlier_attempts_and_minimal_usage(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='running',attempts='[{\"status\":\"completed\",\"note\":\"keep\"},{\"status\":\"running\"}]' WHERE project_id=%s", (pid,))
    fail_save_once(monkeypatch)
    calls, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)), FULL_USAGE)
    assert len(calls) == 1 and [a["status"] for a in row["attempts"]] == ["completed", "interrupted", "failed"]
    assert row["attempts"][0]["note"] == "keep"
    assert row["attempts"][2]["usage"] == {"tokens": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": 0.0012}}
    assert row["error"] == api_specs.SAVE_ERROR and row["attempts"][2]["error"] == api_specs.SAVE_ERROR


def test_lone_surrogate_in_output_is_rejected(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    value = api_specs.mock_api_spec(confirmed(pid))
    value["assumptions"] = ["x" + LONE]
    calls, row = twice_once(pid, monkeypatch, value)
    assert len(calls) == 1 and row["status"] == "failed" and row["error"] == api_specs.FORMAT_ERROR and row["attempts"][0]["usage"] == USAGE


def test_unserializable_result_fails_once(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    monkeypatch.setattr(api_specs, "verify_routes", lambda *args: {"api-demo-1": object()})
    calls, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)))
    assert len(calls) == 1 and row["status"] == "failed" and row["error"] == api_specs.SAVE_ERROR and row["attempts"][0]["usage"] == USAGE


def test_storable_usage_never_raises():
    cyclic = {"tokens": {"total_tokens": 7}}
    cyclic["self"] = cyclic
    deep = {"tokens": {"total_tokens": 7}}
    node = deep
    for _ in range(5000):
        node["n"] = {}
        node = node["n"]
    for usage in (cyclic, deep, {"tokens": {"total_tokens": 10 ** 5000}}, {"tokens": "x"}, [1], "x", 5):
        result = api_specs._storable_usage(usage)
        assert api_specs._jsonb_safe(result)
    assert api_specs._storable_usage(cyclic) == {"tokens": {"total_tokens": 7}}
    assert api_specs._storable_usage(deep) == {"tokens": {"total_tokens": 7}}
    assert api_specs._storable_usage(FULL_USAGE) == FULL_USAGE


@pytest.mark.parametrize("rejects,expected", [
    (lambda usage: bool(usage) and "response_id" in usage, {"tokens": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": 0.0012}}),
    (lambda usage: bool(usage), None),
])
def test_fallback_never_reuses_usage_that_just_failed(client, repos, monkeypatch, rejects, expected):
    pid, _ = approved(client, repos)
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='running',attempts='[{\"status\":\"completed\",\"note\":\"keep\"},{\"status\":\"running\"}]' WHERE project_id=%s", (pid,))
    real = api_specs._save
    def save(project_id, version, attempt, status, result, error, attempts):
        if rejects(attempts[-1].get("usage")):
            raise psycopg.errors.UntranslatableCharacter("test")
        return real(project_id, version, attempt, status, result, error, attempts)
    monkeypatch.setattr(api_specs, "_save", save)
    calls, row = twice_once(pid, monkeypatch, api_specs.mock_api_spec(confirmed(pid)), FULL_USAGE)
    assert len(calls) == 1 and row["status"] == "failed" and row["result"] is None and row["error"] == api_specs.SAVE_ERROR
    assert [a["status"] for a in row["attempts"]] == ["completed", "interrupted", "failed"] and row["attempts"][0]["note"] == "keep"
    last = row["attempts"][2]
    assert last["usage"] == expected and last["error"] == api_specs.SAVE_ERROR and "response_id" not in str(last)
    assert (last["provider"], last["model"], last["ai_mode"], last["prompt_version"]) == (row["provider"], row["model"], row["ai_mode"], row["prompt_version"])


def test_only_assigned_developer_can_read_and_generate(client, repos, request):
    pid, source = approved(client, repos)
    api_specs.process_api_spec(pid, 1)
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    worker = create(server).json()
    dev = create(server, "dev", "DEVELOPER").json()
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    for person in (worker, dev):
        server.put(f"/api/sources/{source}/assignments/{person['id']}")
    for role in ("USER1", "DEVELOPER", "ADMINISTRATOR"):
        assert server.put(f"/api/roles/{role}/specs.read", json={"enabled": role == "USER1"}).status_code == 403
    for credentials in (("admin", "initial-password!"), ("worker", "new-password!")):
        login(*credentials)
        assert server.get(path).status_code == server.post(path + "/generate").status_code == 403
    login("dev", "new-password!")
    response = server.get(path)
    assert response.status_code == 200 and response.json()["status"] == "completed"
    assert "quote" not in response.text
    assert server.post(path + "/generate").status_code == 409
    assert server.get(path.replace("/revisions/1/", "/revisions/0/")).status_code == 404
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": False})
    login("dev", "new-password!")
    assert server.get(path).status_code == 403
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": True})
    server.delete(f"/api/sources/{source}/assignments/{dev['id']}")
    login("dev", "new-password!")
    assert server.get(path).status_code == server.post(path + "/generate").status_code == 404


def test_administrator_gets_403_before_any_lookup(client, repos, request):
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    missing = f"/api/shared/projects/{uuid4()}/revisions/7/api-spec"
    assert server.get(missing).status_code == server.post(missing + "/generate").status_code == 403
    pid, _ = approved(client, repos)
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    assert server.get(path).status_code == server.post(path + "/generate").status_code == 403


@pytest.mark.parametrize("method", ["get", "post"])
def test_missing_revision_missing_project_and_unassigned_project_share_one_404(client, repos, method):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    suffix = "" if method == "get" else "/generate"
    send = getattr(client, method)
    paths = [f"/api/shared/projects/{uuid4()}/revisions/1/api-spec", f"/api/shared/projects/{pid}/revisions/9/api-spec",
             f"/api/shared/projects/{pid}/revisions/0/api-spec"]
    missing = [send(p + suffix, headers=auth("dev")) for p in paths]
    unassigned = send(paths[1].replace("/revisions/9/", "/revisions/1/") + suffix, headers=auth("nobody"))
    assert {r.status_code for r in [*missing, unassigned]} == {404}
    assert len({r.text for r in [*missing, unassigned]}) == 1


def test_public_result_removes_quotes_and_provider_details_without_changing_storage(client, repos):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    api_specs.process_api_spec(pid, 1)
    evidence = confirmed(pid)["source_context"]["evidence"][0]
    with connect() as c:
        stored = c.execute("SELECT result FROM studio_api_specs WHERE project_id=%s", (pid,)).fetchone()["result"]
        stored["spec"]["endpoints"][0]["evidence"] = [
            {"evidence_id": evidence["id"], "quote": "SECRET-QUOTE"}, {"evidence_id": "unknown", "quote": "OTHER-QUOTE"}]
        c.execute("UPDATE studio_api_specs SET result=%s WHERE project_id=%s", (psycopg.types.json.Jsonb(stored), pid))
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    response = client.get(path, headers=auth("dev"))
    value = response.json()
    assert set(value) == {"version", "status", "result", "error", "updated_at", "can_generate", "blocked_reason"}
    # The evidence pack is on by default; without a knowledge index it falls back to keyword retrieval.
    assert set(value["result"]) == {"spec", "verification", "retrieval"} and value["result"]["retrieval"] == "keyword"
    assert "endpoints" in value["result"]["verification"]
    assert value["result"]["spec"]["endpoints"][0]["evidence"] == [
        {k: evidence[k] for k in ("path", "start_line", "end_line")} | {"evidence_id": evidence["id"]}]
    assert "QUOTE" not in response.text and "attempts" not in response.text and "usage" not in response.text
    assert (value["can_generate"], value["blocked_reason"], value["error"]) == (False, None, None)
    assert rows(pid)[0]["result"] == stored


@pytest.mark.parametrize("initial", ["missing", "failed"])
def test_generation_is_explicit_concurrent_and_keeps_attempts(client, repos, initial):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    with connect() as c:
        if initial == "missing":
            c.execute("DELETE FROM studio_api_specs WHERE project_id=%s", (pid,))
        else:
            c.execute("UPDATE studio_api_specs SET status='failed',error='이전 오류',model='old',attempts='[{\"status\":\"failed\"}]' WHERE project_id=%s", (pid,))
        c.execute("UPDATE studio_sources SET owner_id='another-owner' WHERE id=%s", (source,))
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    before = client.get(path, headers=auth("dev")).json()
    assert before["status"] == initial and before["can_generate"] and len(rows(pid)) == (initial == "failed")
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: client.post(path + "/generate", headers=auth("dev")), range(2)))
    assert [(r.status_code, r.json()["status"]) for r in responses] == [(200, "queued")] * 2
    assert all(not r.json()["can_generate"] and r.json()["blocked_reason"] is None and r.json()["error"] is None for r in responses)
    row = rows(pid)[0]
    assert row["model"] == settings().model and row["error"] is None and row["result"] is None
    assert len(row["attempts"]) == (initial == "failed")


def test_consent_blocks_retry_but_not_completed_result(client, repos, monkeypatch):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    monkeypatch.setattr("app.source_api.model_consent", lambda: {"provider": "x", "model": "new"})
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='failed',error='실패' WHERE project_id=%s", (pid,))
    value = client.get(path, headers=auth("dev")).json()
    assert not value["can_generate"] and "동의" in value["blocked_reason"]
    assert client.post(path + "/generate", headers=auth("dev")).status_code == 409
    assert rows(pid)[0]["status"] == "failed"
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='queued',error=NULL WHERE project_id=%s", (pid,))
    queued = client.post(path + "/generate", headers=auth("dev"))
    assert queued.status_code == 200 and queued.json()["status"] == "queued"
    assert queued.json()["blocked_reason"] is None and not queued.json()["can_generate"]
    api_specs.process_api_spec(pid, 1)
    done = client.get(path, headers=auth("dev")).json()
    assert done["result"]["spec"] and done["blocked_reason"] is None and not done["can_generate"]


def test_spec_never_enters_author_outputs(client, repos):
    pid, _ = approved(client, repos)
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='completed',result='{\"marker\":\"SPEC-LEAK\"}' WHERE project_id=%s", (pid,))
    assert client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).status_code == 201
    for suffix in ("", "/revisions/1", "/revisions/1/export?format=json", "/revisions/1/export", "/reviews?version=1"):
        response = client.get(f"/api/projects/{pid}{suffix}")
        assert response.status_code == 200 and "SPEC-LEAK" not in response.text


def test_generation_waits_for_source_lock_then_404s_after_assignment_removal(client, repos):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    with connect() as c:
        c.execute("DELETE FROM studio_api_specs WHERE project_id=%s", (pid,))
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec/generate"
    with ThreadPoolExecutor(1) as pool:
        with connect() as removal:
            removal.execute("SELECT 1 FROM studio_sources WHERE id=%s FOR UPDATE", (source,))
            removal.execute("DELETE FROM studio_source_assignments WHERE source_id=%s AND account_id='dev'", (source,))
            future = pool.submit(lambda: client.post(path, headers=auth("dev")))
            with connect() as watcher:
                for _ in range(200):
                    # The generation request holds the project lock and waits on the source row lock.
                    if watcher.execute(
                        "SELECT 1 FROM pg_stat_activity WHERE wait_event_type='Lock' AND pid<>pg_backend_pid() "
                        "AND query LIKE '%studio_sources%FOR UPDATE%'"
                    ).fetchone():
                        break
                    watcher.rollback()
                    time.sleep(0.05)
                else:
                    pytest.fail("generation never waited for the source lock")
            assert not future.done()
        response = future.result(timeout=10)
    assert response.status_code == 404 and rows(pid) == []


def test_unbacked_evidence_completes_with_unconfirmed_endpoint(client, repos, monkeypatch, caplog):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    snapshot = confirmed(pid)
    value = api_specs.mock_api_spec(snapshot)
    endpoint, evidence = value["endpoints"][0], snapshot["source_context"]["evidence"][0]
    endpoint.update(action="reuse", evidence=[{"evidence_id": evidence["id"], "quote": evidence["quote"]},
                                              {"evidence_id": evidence["id"], "quote": "MISQUOTED-TEXT"},
                                              {"evidence_id": "made-up-id", "quote": "MADE-UP-QUOTE"}])
    endpoint["description"] = "made-up-id 와 MISQUOTED-TEXT 를 근거로 함"
    value["summary"] = "MADE-UP-QUOTE 참고"
    value["decision"] = "none"
    usage = {"tokens": {"total_tokens": 7}}
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (copy.deepcopy(value), usage))
    with caplog.at_level("WARNING", logger="app.api_specs"):
        api_specs.process_api_spec(pid, 1)
    assert f"api_spec_evidence_removed project={pid} version=1 quote_mismatch=1 unknown_evidence=1" in caplog.text
    assert "made-up-id" not in caplog.text
    row = rows(pid)[0]
    assert row["status"] == "completed" and row["error"] is None and row["attempts"][-1]["usage"] == usage
    result = row["result"]
    assert result["spec"]["endpoints"][0]["evidence"] == value["endpoints"][0]["evidence"][:1]
    assert result["unknown_evidence"] == [{"endpoint_id": endpoint["id"], "evidence_ids": ["made-up-id"]}]
    assert result["quote_mismatch"] == [{"endpoint_id": endpoint["id"], "evidence_ids": [evidence["id"]]}]
    assert result["verification"]["endpoints"][endpoint["id"]]["reason"] == "unknown_evidence"
    assert (result["verification"]["decision"], result["verification"]["reason"]) == (
        "undetermined", api_specs.REMOVED_EVIDENCE_REASON)
    assert "MADE-UP-QUOTE" not in str(row) and "MISQUOTED-TEXT" not in str(row)
    response = client.get(f"/api/shared/projects/{pid}/revisions/1/api-spec", headers=auth("dev"))
    public = response.json()["result"]
    assert public["unknown_evidence"] == public["quote_mismatch"] == [{"endpoint_id": endpoint["id"], "count": 1}]
    assert "made-up-id" not in response.text and rows(pid)[0]["result"] == result
