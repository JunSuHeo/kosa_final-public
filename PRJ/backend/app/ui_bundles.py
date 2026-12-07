"""Move verified native UI bundles between machines that share one Studio DB."""
import io
import json
import shutil
import tarfile
import tempfile
from pathlib import Path, PurePosixPath
from uuid import UUID

from .config import settings
from .db import connect
from .ui_build_worker import bundle_digest

# Every publication, not only the current one: projects stay pinned to the publication they started from.
PUBLISHED = ("SELECT p.id,s.name,p.bundle_hash,bool_or(s.publication_id IS NOT DISTINCT FROM pub.id) AS current "
             "FROM studio_source_publications pub JOIN studio_sources s ON s.id=pub.source_id "
             "JOIN studio_ui_preparations p ON p.id=pub.ui_preparation_id "
             "WHERE p.status='ready' GROUP BY p.id,s.name,p.bundle_hash ORDER BY s.name,current DESC,p.id")


class ArchiveError(ValueError):
    pass


def export_bundles(out):
    """Writes manifest.json and each ready bundle of any publication whose files match bundle_hash as a tar.gz stream.

    Returns every selected preparation with current (used by the source's current publication) and
    outcome exported, missing (no local bundle) or invalid (digest differs)."""
    root = Path(settings().native_ui_dir)
    with connect() as c:
        rows = c.execute(PUBLISHED).fetchall()
    entries = []
    for r in rows:
        path = root / str(r["id"])
        found = digest(path)
        outcome = "missing" if not (path / "index.html").is_file() else "exported" if found == r["bundle_hash"] else "invalid"
        entries.append({"preparation_id": str(r["id"]), "source_name": r["name"], "bundle_hash": r["bundle_hash"],
                        "current": r["current"], "outcome": outcome})
    manifest = [{k: e[k] for k in ("preparation_id", "source_name", "bundle_hash")} for e in entries if e["outcome"] == "exported"]
    data = json.dumps(manifest, ensure_ascii=False, indent=1).encode()
    with tarfile.open(fileobj=out, mode="w|gz") as tar:
        info = tarfile.TarInfo("manifest.json")
        info.size, info.mode = len(data), 0o644
        tar.addfile(info, io.BytesIO(data))
        for entry in manifest:
            tar.add(root / entry["preparation_id"], arcname=entry["preparation_id"])
    return entries


def import_bundles(stream):
    """Installs each manifest bundle whose DB row is ready with the same hash. Never overwrites."""
    root = Path(settings().native_ui_dir)
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".import-") as staging:
        staging = Path(staging)
        archive = staging / "archive"
        with archive.open("wb") as file:
            shutil.copyfileobj(stream, file)
        try:
            tar = tarfile.open(archive)
        except tarfile.TarError:
            raise ArchiveError("tar 형식이 아닙니다.") from None
        with tar:
            manifest = read_manifest(tar)
            return [(entry, install(tar, entry, root, staging / "files")) for entry in manifest]


def read_manifest(tar):
    members = tar.getmembers()
    found = [m for m in members if m.name == "manifest.json"]
    if len(found) != 1 or not found[0].isfile():
        raise ArchiveError("manifest.json이 없거나 중복되었습니다.")
    try:
        manifest = json.load(tar.extractfile(found[0]))
        ids = {entry["preparation_id"] for entry in manifest}
        if any(str(UUID(pid)) != pid for pid in ids) or not all(isinstance(e["bundle_hash"], str) for e in manifest):
            raise ValueError
    except (KeyError, TypeError, ValueError):
        raise ArchiveError("manifest.json 형식이 올바르지 않습니다.") from None
    for member in members:
        if member is found[0]:
            continue
        path = PurePosixPath(member.name)
        if path.is_absolute() or ".." in path.parts or path.parts[:1] not in {(pid,) for pid in ids} \
                or not (member.isfile() or member.isdir()):
            raise ArchiveError(f"허용하지 않는 항목입니다: {member.name}")
    return manifest


def digest(path):
    try:
        return bundle_digest(path) if (path / "index.html").is_file() else None
    except ValueError:
        return None


def install(tar, entry, root, staging):
    pid, expected = entry["preparation_id"], entry["bundle_hash"]
    with connect() as c:
        row = c.execute("SELECT status,bundle_hash FROM studio_ui_preparations WHERE id=%s", (pid,)).fetchone()
    if not row or row["status"] != "ready" or row["bundle_hash"] != expected:
        return "skipped: DB에 같은 해시의 준비 완료 행이 없습니다"
    target = root / pid
    if target.exists():
        return "unchanged" if digest(target) == expected else "refused: 다른 번들이 이미 있어 덮어쓰지 않습니다"
    tar.extractall(staging, members=[m for m in tar.getmembers() if PurePosixPath(m.name).parts[:1] == (pid,)], filter="data")
    candidate = staging / pid
    if digest(candidate) != expected:
        return "rejected: 번들 해시가 다릅니다"
    for path in candidate.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)
    candidate.chmod(0o755)
    candidate.rename(target)
    return "imported"
