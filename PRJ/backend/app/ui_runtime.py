"""Source UI runtime bundles (docs/source-ui-runtime.md).

A bundle is <UI_RUNTIME_DIR>/<code_snapshot_id>/index.html, built outside the API by
ui-runtime/build.sh and served by a separate origin at UI_RUNTIME_URL.
"""
from pathlib import Path
from uuid import UUID
from .config import settings


def ui_runtime(snapshot_id: UUID | None) -> dict | None:
    config = settings()
    if not (snapshot_id and config.ui_runtime_url and config.ui_runtime_dir):
        return None
    if not (Path(config.ui_runtime_dir) / str(snapshot_id) / "index.html").is_file():
        return None
    return {"url": f"{config.ui_runtime_url.rstrip('/')}/{snapshot_id}/index.html"}
