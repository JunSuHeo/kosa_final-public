"""Source UI runtime bundles (docs/source-ui-runtime.md).

A bundle is <UI_RUNTIME_DIR>/<code_snapshot_id>/index.html, built outside the API by
ui-runtime/build.sh and served by a separate origin at UI_RUNTIME_URL.
"""
from contextlib import nullcontext
from pathlib import Path
from uuid import UUID
from .config import settings


def ui_runtime(snapshot_id: UUID | None, native=None, c=None) -> dict | None:
    """c: the caller's open connection, if any. Reads then use it instead of a nested connect() (a second pool
    borrow, or a direct connection when the pool is busy, counts against the shared pooler's connection cap)."""
    config = settings()
    if native:
        from .db import connect
        borrow = (lambda: nullcontext(c)) if c is not None else connect
        from .native_ui import catalog_for, runtime_available
        available = runtime_available(native["preparation_id"])
        try:
            with borrow() as conn:
                catalog = catalog_for(conn, native)
        except ValueError:
            return {"url": "", "protocol": 2, "required": True, "error": "고정된 원본 UI 검증 기준을 읽을 수 없습니다."}
        from .production_plan_labels import PUBLISHED_BUNDLES
        preview_query = "?plan_labels=1" if native["bundle_hash"] in PUBLISHED_BUNDLES else ""
        prefix = ""
        if not native["adapter_version"].startswith("mes.admin.v1+"):
            from .ui_activation import runtime_cap
            with borrow() as conn:
                prefix = runtime_cap(conn, native["preparation_id"]) + "/"
        return {"url": f"{config.native_ui_url.rstrip('/')}/{prefix}{native['preparation_id']}/index.html{preview_query}" if available else "",
                "protocol": 2, "required": True,
                "catalog": [{"id": screen["id"], "title": screen["title"], "elements": screen["elements"],
                             "production_plan_grid": screen.get("path") in {
                                 "mes_fe/src/app/pages/production/plan/ProductionPlanBoardPage.tsx",
                                 "mes_fe/src/app/pages/production/plan/ProductionPlanEntryPage.tsx",
                             }} for screen in catalog["screens"]],
                "error": None if available else "고정된 원본 UI 번들을 읽을 수 없습니다. 연결 설정과 볼륨을 확인해 주세요."}
    if not (snapshot_id and config.ui_runtime_url and config.ui_runtime_dir):
        return None
    if not (Path(config.ui_runtime_dir) / str(snapshot_id) / "index.html").is_file():
        return None
    return {"url": f"{config.ui_runtime_url.rstrip('/')}/{snapshot_id}/index.html"}


def project_runtime(c, project, snapshot):
    native = snapshot.get("native_ui")
    if not native and project.get("source_id"):
        from .native_ui import applies, is_mes
        source = c.execute("SELECT kind,repository,prepare_ui FROM studio_sources WHERE id=%s", (project["source_id"],)).fetchone()
        # Historic non-MES revisions keep their pinned renderer; new projects always pin native_ui.
        if source and source.get("prepare_ui") and not is_mes(source):
            return ui_runtime(project.get("code_snapshot_id"))
        if source and applies(source):
            return {"url": "", "protocol": 2, "required": True,
                    "error": "이전 시안에는 원본 UI 연결 정보가 없습니다. 원본 준비 후 재게시한 업무에서 새 기획을 시작해 주세요. 이전 확정본과 내보내기는 유지됩니다."}
    return ui_runtime(project["code_snapshot_id"], native, c)
