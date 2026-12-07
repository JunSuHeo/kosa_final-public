import io
import json
import tarfile
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb

from app import native_ui, ui_bundles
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


def exported():
    out = io.BytesIO()
    manifest = ui_bundles.export_bundles(out)
    return manifest, out.getvalue()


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
    manifest, data = exported()
    assert manifest == [{'preparation_id': pid, 'source_name': 'MES', 'bundle_hash': checksum}]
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
