from uuid import uuid4
import psycopg
import pytest
from psycopg.types.json import Jsonb
from app.config import settings
from app.db import connect, initialize
from test_business_planning import setup_business, job
from test_studio import bundle
from test_source_planning import repos
from app.worker import process


@pytest.fixture
def target(monkeypatch):
    source = settings().database_url
    name = 'studio_test_transfer_' + uuid4().hex[:8]
    assert 'studio_test' in source
    with psycopg.connect(source, autocommit=True) as c:
        c.execute(psycopg.sql.SQL('CREATE DATABASE {}').format(psycopg.sql.Identifier(name)))
    info = psycopg.conninfo.conninfo_to_dict(source)
    info['dbname'] = name
    url = psycopg.conninfo.make_conninfo(**info)
    try:
        with monkeypatch.context() as m:
            m.setattr(settings(), 'database_url', url)
            initialize()
        yield source, url
    finally:
        with psycopg.connect(source, autocommit=True) as c:
            c.execute(psycopg.sql.SQL('DROP DATABASE {} WITH (FORCE)').format(psycopg.sql.Identifier(name)))


def test_transfer_dry_run_atomic_ownership_and_immutable_history(client, repos, target):
    from app.transfer import transfer
    pid, source_id, snapshot, body = setup_business(client, repos)
    process(bundle(client, pid)['job']['id'])
    initial = job(client, pid, 'generate')
    approved = client.post(f"/api/projects/{pid}/proposals/{initial['proposal']['id']}/approve", json={'expected_version': 0, 'acknowledge_warnings': True})
    assert approved.status_code == 200
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='completed',result=%s WHERE project_id=%s", (Jsonb({'spec': {}, 'verification': {}}), pid))
        c.execute("UPDATE studio_projects SET owner_id='old-user' WHERE id=%s", (pid,))
        c.execute("UPDATE studio_sources SET owner_id='old-user' WHERE id=%s", (source_id,))
        c.execute("INSERT INTO studio_source_assignments(source_id,account_id,assigned_by) VALUES (%s,'old-user','alice')", (source_id,))
    source_url, target_url = target
    tid = str(uuid4())
    dry = transfer(source_url, target_url, tid, apply=False)
    assert dry['tables']['studio_projects']['count'] == 1
    with psycopg.connect(target_url) as c:
        assert c.execute('SELECT count(*) FROM studio_projects').fetchone()[0] == 0
    result = transfer(source_url, target_url, tid, apply=True)
    assert result['verified']
    assert transfer(source_url, target_url, tid, apply=True)['already_applied']
    with psycopg.connect(target_url) as c:
        assert c.execute('SELECT owner_id FROM studio_projects').fetchone()[0] == 'demo-user'
        assert c.execute('SELECT owner_id FROM studio_sources').fetchone()[0] == 'demo-user'
        assert c.execute('SELECT count(*) FROM studio_source_assignments').fetchone()[0] == 0
        assert c.execute('SELECT current_version FROM studio_projects').fetchone()[0] == 1
        assert c.execute('SELECT count(*) FROM studio_revisions').fetchone()[0] == 2
        assert c.execute('SELECT count(*) FROM studio_api_specs').fetchone()[0] == 1
    with pytest.raises(psycopg.Error), psycopg.connect(target_url) as c:
        c.execute("UPDATE studio_revisions SET summary='changed' WHERE version=1")
    with pytest.raises(psycopg.Error), psycopg.connect(target_url) as c:
        c.execute("UPDATE studio_source_publications SET owner_id='demo-user'")


def test_transfer_blocks_nonempty_destination_and_running_work(client, target):
    from app.transfer import transfer
    source_url, target_url = target
    response = client.post('/api/projects', json={'idea': '테스트 업무'})
    assert response.status_code == 201
    with pytest.raises(ValueError, match='진행 중'):
        transfer(source_url, target_url, str(uuid4()), apply=True)
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='cancelled'")
    with psycopg.connect(target_url) as c:
        c.execute("INSERT INTO studio_projects(id,owner_id,title,idea) VALUES (%s,'other','기존','업무')", (uuid4(),))
    with pytest.raises(ValueError, match='비어'):
        transfer(source_url, target_url, str(uuid4()), apply=True)


def test_transfer_blocks_running_api_spec(client, repos, target):
    from app.transfer import transfer
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)['job']['id'])
    proposal = job(client, pid, 'generate')['proposal']
    assert client.post(f"/api/projects/{pid}/proposals/{proposal['id']}/approve", json={'expected_version': 0, 'acknowledge_warnings': True}).status_code == 200
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='completed'")
        assert c.execute("SELECT status FROM studio_api_specs").fetchone()['status'] == 'queued'
    source_url, target_url = target
    with pytest.raises(ValueError, match='진행 중'):
        transfer(source_url, target_url, str(uuid4()), apply=True)


@pytest.mark.parametrize('change,compatible', [
    ('ADD COLUMN later_note jsonb', True),
    ("ADD COLUMN later_note text NOT NULL DEFAULT 'x'", False),
    ('ADD COLUMN later_note integer GENERATED ALWAYS AS (1) STORED', False),
    ('ADD COLUMN later_note integer GENERATED ALWAYS AS IDENTITY', False),
    ('ALTER COLUMN error TYPE varchar(10)', False),
    ('ALTER COLUMN updated_at TYPE timestamptz(0)', False),
])
def test_transfer_into_a_target_with_a_later_column(client, repos, target, change, compatible):
    # As 010 data into an 011 database: the target has a column the source does not.
    from app.transfer import transfer
    pid, *_ = setup_business(client, repos)
    process(bundle(client, pid)['job']['id'])
    initial = job(client, pid, 'generate')
    approved = client.post(f"/api/projects/{pid}/proposals/{initial['proposal']['id']}/approve", json={'expected_version': 0, 'acknowledge_warnings': True})
    assert approved.status_code == 200
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='completed',result=%s WHERE project_id=%s", (Jsonb({'spec': {}, 'verification': {}}), pid))
    source_url, target_url = target
    with psycopg.connect(target_url) as c:
        c.execute(f'ALTER TABLE studio_api_specs {change}')
    if not compatible:
        with pytest.raises(ValueError, match='테이블 구조'):
            transfer(source_url, target_url, str(uuid4()), apply=False)
        return
    assert transfer(source_url, target_url, str(uuid4()), apply=True)['verified']
    with psycopg.connect(target_url) as c:
        assert c.execute('SELECT count(*), count(later_note) FROM studio_api_specs').fetchone() == (1, 0)
