"""Exchange render-only data with the network-isolated PDF browser."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from uuid import uuid4

from fastapi import HTTPException


def _item(screen, snapshot, legacy_bundle=None):
    if screen is None:
        return None
    if screen.get("grid_preview_block_id"):
        return {"screen": screen, "bundle": None, "protocol": 2, "designProfile": snapshot.get("design_profile")}
    native = snapshot.get("native_ui") or {}
    bundle = native.get("preparation_id") if screen.get("source_screen_id") else None
    if screen.get("reference_screen_ids") and not screen.get("source_screen_id"):
        legacy_bundle = None
    return {"screen": screen, "bundle": bundle or legacy_bundle, "protocol": 1 if legacy_bundle and not bundle else 2,
            "designProfile": snapshot.get("design_profile")}


def capture(snapshot, previous, *, runtime=None, code_snapshot_id=None):
    directory = os.environ.get("PDF_CAPTURE_DIR")
    if not directory:
        return None
    if runtime and runtime.get("required") and not runtime.get("url") and snapshot["screens"]:
        raise HTTPException(503, "고정된 원본 화면을 읽을 수 없습니다.")
    legacy_bundle = str(code_snapshot_id) if runtime and not runtime.get("required") and code_snapshot_id else None
    previous = previous or {"screens": []}
    old_by_id = {screen["id"]: screen for screen in previous["screens"]}
    pairs = []
    for screen in snapshot["screens"]:
        old = old_by_id.get(screen["id"])
        before = _item(old, previous, legacy_bundle)
        after = _item(screen, snapshot, legacy_bundle)
        if screen.get("grid_preview_block_id") and not before:
            before = _item({**screen, "native_changes": [], "preview_inputs": [], "grid_preview_block_id": None}, snapshot)
        elif after["bundle"] and screen.get("source_screen_id") and not (
            old and before["bundle"] == after["bundle"] and old.get("source_screen_id") == screen["source_screen_id"]
        ):
            before = _item({**screen, "native_changes": [], "preview_inputs": []}, snapshot)
        pairs.append({"before": before, "after": after})
    if not pairs and not snapshot["flow"]["nodes"]:
        return {}
    catalog = [{key: screen.get(key) for key in ("id", "title", "source_screen_id")} for screen in snapshot["screens"]]
    queue = Path(directory)
    job = queue / uuid4().hex
    queue.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=queue, prefix=".pdf-") as staging:
        path = Path(staging)
        (path / "request.json").write_text(json.dumps({"pairs": pairs, "flow": snapshot["flow"], "catalog": catalog}))
        path.chmod(0o777)
        path.rename(job)
        try:
            deadline = monotonic() + 100
            result = job / "result.json"
            while not result.is_file() and monotonic() < deadline:
                sleep(0.15)
            if not result.is_file() or not json.loads(result.read_text()).get("ok"):
                raise HTTPException(503, "업무흐름 또는 화면시안을 렌더링하지 못했습니다. 잠시 후 다시 다운로드해 주세요.")
            expected = ["flow"] if snapshot["flow"]["nodes"] else []
            expected.extend(f"screen-{index}-{side}" for index, pair in enumerate(pairs)
                            for side in ("before", "after") if pair[side])
            images = {}
            for key in expected:
                file = job / f"{key}.png"
                if not file.is_file() or file.stat().st_size > 12_000_000:
                    raise HTTPException(503, "PDF에 필요한 화면 이미지를 읽지 못했습니다.")
                images[key] = file.read_bytes()
            return images
        finally:
            job.rename(path)
