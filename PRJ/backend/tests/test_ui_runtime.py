import pytest
from app.config import Settings, settings
from test_assignments import auth
from test_business_planning import setup_business
from test_source_planning import repos  # noqa: F401  (fixture)
from test_studio import bundle

BASE = "http://127.0.0.1:5190"


@pytest.fixture
def runtime(monkeypatch, tmp_path):
    monkeypatch.setattr(settings(), "ui_runtime_url", BASE + "/")
    monkeypatch.setattr(settings(), "ui_runtime_dir", str(tmp_path))
    return tmp_path


def built(root, snapshot_id):
    (root / snapshot_id).mkdir(exist_ok=True)
    (root / snapshot_id / "index.html").write_text("<!doctype html>")


def test_owner_detail_reports_a_built_bundle_by_snapshot_id_only(client, repos, runtime):
    pid, _, snapshot, _ = setup_business(client, repos)
    assert bundle(client, pid)["ui_runtime"] is None
    (runtime / snapshot["id"]).mkdir()
    assert bundle(client, pid)["ui_runtime"] is None, "a directory without index.html is not a bundle"
    built(runtime, snapshot["id"])
    assert bundle(client, pid)["ui_runtime"] == {"url": f"{BASE}/{snapshot['id']}/index.html"}


def test_unconfigured_runtime_and_projects_without_source_report_null(client, repos, runtime, monkeypatch):
    pid, _, snapshot, _ = setup_business(client, repos)
    built(runtime, snapshot["id"])
    monkeypatch.setattr(settings(), "ui_runtime_url", "")
    assert bundle(client, pid)["ui_runtime"] is None
    created = client.post("/api/projects", json={"id": "22222222-2222-4222-8222-222222222222", "idea": "작은 팀의 일정 관리"})
    assert created.status_code == 201, created.text
    assert bundle(client, created.json()["id"])["ui_runtime"] is None


def test_shared_detail_reports_bundle_only_to_assigned_viewers(client, repos, runtime):
    pid, source, snapshot, _ = setup_business(client, repos)
    built(runtime, snapshot["id"])
    assert client.get(f"/api/shared/projects/{pid}", headers=auth("user1")).status_code == 404
    client.put(f"/api/sources/{source}/assignments/user1")
    shared = client.get(f"/api/shared/projects/{pid}", headers=auth("user1"))
    assert shared.status_code == 200, shared.text
    assert shared.json()["ui_runtime"] == {"url": f"{BASE}/{snapshot['id']}/index.html"}


@pytest.mark.parametrize("url,directory", [
    ("http://127.0.0.1:5190", ""),
    ("", "/srv/ui-runtime"),
    ("ftp://127.0.0.1/", "/srv/ui-runtime"),
    ("http://user:secret@127.0.0.1:5190", "/srv/ui-runtime"),
    ("http://127.0.0.1:5190?x=1", "/srv/ui-runtime"),
    ("http://127.0.0.1:5190", "relative/dir"),
])
def test_runtime_settings_require_a_plain_url_and_absolute_directory(url, directory):
    with pytest.raises(ValueError):
        Settings(_env_file=None, ui_runtime_url=url, ui_runtime_dir=directory)
