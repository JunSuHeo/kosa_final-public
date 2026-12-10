"""Single native UI build lane, independent of planning/model workers."""
import hashlib
import json
import logging
from pathlib import Path
import shutil
import subprocess
import time

from psycopg.types.json import Jsonb

from . import native_ui
from .config import settings
from .db import UI_BUILDER_POOL, connect, initialize, open_pool, session
from .repositories import RepositoryError, resolve, schedule

log = logging.getLogger(__name__)
ADAPTER_ROOT = Path(__file__).resolve().parents[2] / "ui-runtime" / "adapters"
if not ADAPTER_ROOT.is_dir():
    ADAPTER_ROOT = Path("/app/ui-runtime/adapters")


def update(preparation_id, status, **values):
    with connect() as c:
        c.execute("UPDATE studio_ui_preparations SET status=%s,error=%s,updated_at=now() WHERE id=%s",
                  (status, values.get("error"), preparation_id))


def build(source, snapshot, row):
    """Target npm lifecycle/config scripts are never executed; child gets no service secrets."""
    script = ADAPTER_ROOT / "mes" / "build.sh"
    if not script.is_file():
        update(row["id"], "adapter_waiting", error="MES 관리자 웹 어댑터의 개발자 구현을 기다리고 있습니다.")
        return
    root = Path(settings().native_ui_dir)
    root.mkdir(parents=True, exist_ok=True)
    target = root / str(row["id"])
    queue_root = Path(settings().native_ui_work_dir)
    queue_root.mkdir(parents=True, exist_ok=True)
    queue_root.chmod(0o777)
    work = queue_root / str(row["id"])
    work.mkdir(mode=0o777, exist_ok=True)
    work.chmod(0o777)
    request = {"repository": source["repository"], "commit": snapshot["commit_sha"],
               "adapter_version": row["adapter_version"], "validation_version": row["validation_version"]}
    request_path = work / "request.json"
    if request_path.exists():
        if json.loads(request_path.read_text()) != request:
            raise ValueError("Fixed executor request mismatch")
    else:
        temporary = work / "request.tmp"
        temporary.write_text(json.dumps(request))
        temporary.replace(request_path)
    update(row["id"], "building")
    # The executor has its own PID/mount namespace and receives no service credentials.
    try:
        deadline = time.monotonic() + 915
        while not (work / "complete.json").is_file():
            if time.monotonic() >= deadline:
                raise subprocess.TimeoutExpired("MES UI executor", 915)
            if (work / "phase").is_file() and (work / "phase").read_text().strip() == "validating":
                update(row["id"], "validating")
            progress = work / "progress.json"
            if progress.is_file():
                try:
                    counts = json.loads(progress.read_text())
                except json.JSONDecodeError:
                    counts = None
                if counts:
                    with connect() as c:
                        c.execute("UPDATE studio_ui_preparations SET total_screens=%s,verified_screens=%s WHERE id=%s",
                                  (counts["total"], counts["verified"], row["id"]))
            time.sleep(1)
        completed = json.loads((work / "complete.json").read_text())
        if not completed.get("success"):
            if completed.get("reason") == "adapter_unsupported":
                update(row["id"], "adapter_waiting", error="MES 의존성 또는 빌드 지침이 검증된 어댑터 범위를 벗어났습니다. 개발자 구현·검증 후 재시도해 주세요.")
                return
            if completed.get("reason") == "timeout":
                raise subprocess.TimeoutExpired("MES UI executor", 900)
            raise subprocess.CalledProcessError(1, "MES native UI executor")
    except subprocess.TimeoutExpired:
        update(row["id"], "failed", error="MES 원본 UI 준비가 작업 제한 15분을 초과했습니다.")
        return
    except subprocess.CalledProcessError:
        report = work / "validation.json"
        result = json.loads(report.read_text()) if report.is_file() else {}
        with connect() as c:
            c.execute("UPDATE studio_ui_preparations SET total_screens=%s,verified_screens=%s WHERE id=%s",
                      (result.get("total", 0), result.get("verified", 0), row["id"]))
        failures = result.get("failures") or []
        message = "고정 커밋을 빌드하거나 검증하지 못했습니다. 저장소 접근·실행 환경·어댑터를 확인해 주세요."
        if failures:
            failure = failures[0]
            location = failure.get("path", "")
            if not location.startswith("mes_fe/src/") or len(location) > 300 or "\n" in location:
                location = "원본 화면 비교"
            reason = (failure.get("errors") or [""])[0]
            kind = "팝업 열림 검증 실패" if reason.startswith("declared popup") else "화면 제목 검증 실패" if reason.startswith("declared source heading") else "원본 보존 비교 실패" if failure.get("id") == "source-comparison" else "원본 화면 실행 검증 실패"
            message = f"{kind}: {location}. 실패 {len(failures)}개를 개발자 어댑터에서 확인한 후 재시도해 주세요."
        update(row["id"], "failed", error=message)
        return
    update(row["id"], "validating")
    report = json.loads((work / "validation.json").read_text())
    catalog = json.loads((work / "dist" / "catalog.json").read_text())
    if not report.get("passed") or not report["total"] or report["total"] != report["verified"]:
        raise ValueError("Incomplete native UI coverage")
    output = work / "dist"
    checksum = bundle_digest(output)
    if target.exists():
        # Only a previous interrupted, uncommitted attempt may exist at this UUID.
        shutil.rmtree(target)
    shutil.copytree(output, target)
    with connect() as c:
        c.execute("UPDATE studio_ui_preparations SET status='ready',catalog=%s,bundle_hash=%s,total_screens=%s,"
                  "verified_screens=%s,error=NULL,updated_at=now() WHERE id=%s",
                  (Jsonb(catalog), checksum, report["total"], report["verified"], row["id"]))


def bundle_digest(output):
    digest = hashlib.sha256()
    for path in sorted(output.rglob("*")):
        if path.is_symlink():
            raise ValueError("Invalid bundle symlink")
        if path.is_file():
            if path.suffix == ".map":
                raise ValueError("Invalid bundle file")
            digest.update(path.relative_to(output).as_posix().encode() + b"\0" + path.read_bytes())
    return digest.hexdigest()


def process(row):
    if row["app"] != "mes_fe" or row["adapter_version"] != native_ui.ADAPTER_VERSION or row["validation_version"] != native_ui.VALIDATION_VERSION:
        update(row["id"], "adapter_waiting", error="고정된 어댑터·검증 버전을 실행할 수 없습니다. 새 준비 작업을 요청해 주세요.")
        return
    with connect() as c:
        source = c.execute("SELECT * FROM studio_sources WHERE id=%s", (row["source_id"],)).fetchone()
    if not row["snapshot_id"]:
        update(row["id"], "resolving")
        sha, dirty = resolve(source)  # no transaction during remote work
        with connect() as c:
            c.execute("SELECT id FROM studio_sources WHERE id=%s FOR UPDATE", (source["id"],))
            snapshot = schedule(c, source, sha, dirty)
            c.execute("UPDATE studio_sources SET current_snapshot_id=%s WHERE id=%s", (snapshot["id"], source["id"]))
            c.execute("UPDATE studio_ui_preparations SET snapshot_id=%s WHERE id=%s", (snapshot["id"], row["id"]))
            row["snapshot_id"] = snapshot["id"]
    with connect() as c:
        snapshot = c.execute("SELECT * FROM studio_code_snapshots WHERE id=%s", (row["snapshot_id"],)).fetchone()
        cached = c.execute("SELECT ui.* FROM studio_ui_preparations ui JOIN studio_code_snapshots code ON code.id=ui.snapshot_id "
                           "WHERE ui.source_id=%s AND code.commit_sha=%s AND ui.status='ready' AND ui.app=%s "
                           "AND ui.adapter_version=%s AND ui.validation_version=%s ORDER BY ui.created_at DESC LIMIT 1",
                           (source["id"], snapshot["commit_sha"], row["app"], row["adapter_version"], row["validation_version"])).fetchone()
    if snapshot["status"] == "failed":
        update(row["id"], "failed", error="고정 커밋의 코드 분석에 실패했습니다. 코드 분석 재시도 후 UI 준비를 다시 요청해 주세요.")
        return
    if snapshot["status"] != "ready":
        update(row["id"], "analyzing")
        return
    if cached and native_ui.artifact_exists(cached):
        shutil.copytree(Path(settings().native_ui_dir) / str(cached["id"]),
                        Path(settings().native_ui_dir) / str(row["id"]), dirs_exist_ok=True)
        with connect() as c:
            c.execute("UPDATE studio_ui_preparations SET status='ready',catalog=%s,bundle_hash=%s,total_screens=%s,"
                      "verified_screens=%s,error=NULL,updated_at=now() WHERE id=%s",
                      (Jsonb(cached["catalog"]), cached["bundle_hash"], cached["total_screens"], cached["verified_screens"], row["id"]))
        return
    build(source, snapshot, row)


def tick():
    # A session lock spans builds, without holding a transaction during git/npm/browser work.
    with session() as lane:
        lane.autocommit = True
        if not lane.execute("SELECT pg_try_advisory_lock(247319) AS acquired").fetchone()["acquired"]:
            return
        try:
            from .ui_setup_worker import tick as setup_tick
            setup_tick()
            with connect() as c:
                sources = c.execute("SELECT * FROM studio_sources WHERE kind='github' AND repository=%s AND NOT prepare_ui ORDER BY id FOR UPDATE",
                                    (native_ui.MES_REPOSITORY,)).fetchall()
                for source in sources:
                    native_ui.enqueue(c, source)
                pending = c.execute("SELECT * FROM studio_ui_preparations WHERE status=ANY(%s) ORDER BY created_at,id LIMIT 1",
                                    (list(native_ui.ACTIVE),)).fetchone()
            if pending:
                try:
                    process(pending)
                except (RepositoryError, OSError, ValueError, KeyError):
                    update(pending["id"], "failed", error="MES 원본 UI 준비에 실패했습니다. 연결 권한과 어댑터 검증 기록을 확인해 주세요.")
                    log.error("Native UI preparation failed: %s", pending["id"])
        finally:
            lane.execute("SELECT pg_advisory_unlock(247319)")


def main():
    logging.basicConfig(level=logging.INFO)
    work_root = Path(settings().native_ui_work_dir)
    work_root.mkdir(parents=True, exist_ok=True)
    work_root.chmod(0o777)
    lane_file = work_root / ".executor.lock"
    lane_file.touch(exist_ok=True)
    lane_file.chmod(0o666)
    if settings().should_migrate:
        initialize()
    open_pool(UI_BUILDER_POOL)
    while True:
        tick()
        time.sleep(2)


if __name__ == "__main__":
    main()
