import io
import json
import tarfile
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb

from app import manage, native_ui, ui_bundles
from app.config import settings
from app.db import connect
from app.ui_build_worker import bundle_digest
from test_business_planning import publish
from test_native_ui import mes  # noqa: F401


CATALOG = {'version': 'catalog-test', 'app': 'mes_fe', 'screens': [{
    'id': 'mes-plan', 'path': 'mes_fe/src/app/pages/production/plan/ProductionPlanEntryPage.tsx', 'title': '생산계획 등록', 'kind': 'page',
    'elements': [{'id': 'remark-label', 'label': '비고', 'operations': ['label']}]}]}


@pytest.fixture
def published(client, mes, monkeypatch):  # noqa: F811
    source, snapshot, root = mes
    with connect() as c:
        row = native_ui.latest(c, source)
    bundle = root / str(row['id'])
    (bundle / 'assets').mkdir(parents=True)
    (bundle / 'index.html').write_text('<!doctype html>')
    (bundle / 'assets' / 'app.js').write_text('console.log(1)')
    checksum = bundle_digest(bundle)
    with connect() as c:
        c.execute("UPDATE studio_ui_preparations SET status='ready',catalog=%s,bundle_hash=%s,total_screens=1,verified_screens=1 WHERE id=%s",
                  (Jsonb(CATALOG), checksum, row['id']))
    monkeypatch.setattr('app.source_api.planning_context', lambda *a, **kw: {'snapshot_id': snapshot})
    publish(client, source, snapshot)
    return str(row['id']), checksum, root


def copy_row(c, table, row, **changes):
    row = {**row, 'id': uuid4(), **changes}
    row = {k: Jsonb(v) if isinstance(v, (dict, list)) else v for k, v in row.items()}
    c.execute(f"INSERT INTO {table}({','.join(row)}) VALUES ({','.join(['%s'] * len(row))})", list(row.values()))
    return row['id']


@pytest.fixture
def past(published):
    """A second ready preparation behind an older publication that the source no longer points at."""
    pid, checksum, root = published
    with connect() as c:
        prep = c.execute('SELECT * FROM studio_ui_preparations WHERE id=%s', (pid,)).fetchone()
        old = str(copy_row(c, 'studio_ui_preparations', prep))
        pub = c.execute('SELECT pub.* FROM studio_source_publications pub JOIN studio_sources s ON s.publication_id=pub.id').fetchone()
        copy_row(c, 'studio_source_publications', pub, ui_preparation_id=old, fingerprint='past-' + pub['fingerprint'])
    (root / old / 'assets').mkdir(parents=True)
    (root / old / 'index.html').write_text('<!doctype html>')
    (root / old / 'assets' / 'app.js').write_text('console.log(1)')
    return old


def run_export(monkeypatch):
    monkeypatch.setattr('sys.argv', ['manage', 'export-ui-bundles'])
    try:
        manage.main()
        return 0
    except SystemExit as exit_info:
        return exit_info.code


def exported():
    out = io.BytesIO()
    entries = ui_bundles.export_bundles(out)
    return entries, out.getvalue()


def archived_names(data):
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        manifest = json.load(tar.extractfile('manifest.json'))
        return manifest, {name.split('/')[0] for name in tar.getnames()} - {'manifest.json'}


def archive(manifest, files=(), links=()):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as tar:
        for name, data in [('manifest.json', json.dumps(manifest).encode()), *files]:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        for name, target in links:
            info = tarfile.TarInfo(name)
            info.type, info.linkname = tarfile.SYMTYPE, target
            tar.addfile(info)
    return out.getvalue()


def use_dir(monkeypatch, path):
    path.mkdir()
    monkeypatch.setattr(settings(), 'native_ui_dir', str(path))
    return path


def test_round_trip_into_empty_dir_and_rerun_is_noop(published, tmp_path, monkeypatch):
    pid, checksum, _ = published
    entries, data = exported()
    assert entries == [{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum, 'current': True, 'outcome': 'exported'}]
    assert archived_names(data) == ([{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum}], {pid})
    target = use_dir(monkeypatch, tmp_path / 'other-machine')
    assert [o for _, o in ui_bundles.import_bundles(io.BytesIO(data))] == ['imported']
    assert bundle_digest(target / pid) == checksum
    assert (target / pid).stat().st_mode & 0o777 == 0o755
    assert (target / pid / 'assets').stat().st_mode & 0o777 == 0o755
    assert (target / pid / 'index.html').stat().st_mode & 0o777 == 0o644
    assert [o for _, o in ui_bundles.import_bundles(io.BytesIO(data))] == ['unchanged']
    assert [p.name for p in target.iterdir()] == [pid]
    assert bundle_digest(target / pid) == checksum


def test_hash_mismatch_missing_row_and_existing_bundle(published, tmp_path, monkeypatch):
    pid, checksum, _ = published
    _, data = exported()
    target = use_dir(monkeypatch, tmp_path / 'other-machine')
    tampered = archive([{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum}],
                       [(pid + '/index.html', b'<!doctype html>'), (pid + '/assets/app.js', b'evil()')])
    assert [o for _, o in ui_bundles.import_bundles(io.BytesIO(tampered))] == ['rejected: 번들 해시가 다릅니다']
    unknown = str(uuid4())
    stray = archive([{'preparation_id': unknown, 'source_name': 'X', 'bundle_hash': checksum}], [(unknown + '/index.html', b'x')])
    assert ui_bundles.import_bundles(io.BytesIO(stray))[0][1].startswith('skipped')
    assert list(target.iterdir()) == []
    (target / pid).mkdir()
    (target / pid / 'index.html').write_text('different')
    assert [o for _, o in ui_bundles.import_bundles(io.BytesIO(data))][0].startswith('refused')
    assert (target / pid / 'index.html').read_text() == 'different'


def test_export_reports_missing_bundle_and_leaves_it_out(published):
    pid, _, root = published
    for path in sorted((root / pid).rglob('*'), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    entries, data = exported()
    assert [e['outcome'] for e in entries] == ['missing']
    assert archived_names(data) == ([], set())


def test_export_reports_bundle_with_wrong_digest_and_leaves_it_out(published):
    pid, _, root = published
    (root / pid / 'assets' / 'app.js').write_text('changed()')
    entries, data = exported()
    assert [e['outcome'] for e in entries] == ['invalid']
    assert archived_names(data) == ([], set())


def test_export_includes_past_publication_bundles(published, past):
    pid, checksum, _ = published
    entries, data = exported()
    assert sorted((e['preparation_id'], e['current'], e['outcome']) for e in entries) == sorted([(pid, True, 'exported'), (past, False, 'exported')])
    assert archived_names(data)[1] == {pid, past}


def test_export_command_passes_with_missing_past_bundle_but_fails_on_invalid_one(published, past, monkeypatch, capsysbinary):
    pid, _, root = published
    (root / past / 'assets' / 'app.js').write_text('changed()')
    assert run_export(monkeypatch) == 1
    assert ('invalid (past) ' + past).encode() in capsysbinary.readouterr().err
    for path in sorted((root / past).rglob('*'), reverse=True):
        path.rmdir() if path.is_dir() else path.unlink()
    (root / past).rmdir()
    assert run_export(monkeypatch) == 0
    err = capsysbinary.readouterr().err
    assert ('missing (past) ' + past).encode() in err and ('exported ' + pid).encode() in err


def test_export_command_exits_1_when_any_bundle_is_missing(published, monkeypatch, capsysbinary):
    pid, _, root = published
    (root / pid / 'index.html').unlink()
    monkeypatch.setattr('sys.argv', ['manage', 'export-ui-bundles'])
    with pytest.raises(SystemExit) as exit_info:
        manage.main()
    assert exit_info.value.code == 1
    assert ('missing ' + pid).encode() in capsysbinary.readouterr().err


@pytest.mark.parametrize('name', ['../evil', '/abs/evil', '{pid}/../../evil', 'other/evil'])
def test_path_outside_manifest_rejects_whole_archive(published, tmp_path, monkeypatch, name):
    pid, checksum, _ = published
    target = use_dir(monkeypatch, tmp_path / 'other-machine')
    bad = archive([{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum}],
                  [(pid + '/index.html', b'<!doctype html>'), (name.format(pid=pid), b'x')])
    with pytest.raises(ui_bundles.ArchiveError):
        ui_bundles.import_bundles(io.BytesIO(bad))
    assert list(target.iterdir()) == []
    assert not (tmp_path / 'evil').exists()


def test_symlink_rejects_whole_archive(published, tmp_path, monkeypatch):
    pid, checksum, _ = published
    target = use_dir(monkeypatch, tmp_path / 'other-machine')
    bad = archive([{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum}],
                  [(pid + '/index.html', b'<!doctype html>')], [(pid + '/secret', '/etc/passwd')])
    with pytest.raises(ui_bundles.ArchiveError):
        ui_bundles.import_bundles(io.BytesIO(bad))
    assert list(target.iterdir()) == []
