"""MES-only native UI preparation. No model code or target build scripts execute here."""
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException

from .config import settings
from . import production_plan_labels

MES_REPOSITORY = "https://github.com/uzini-1412/standard-single-process-mes"
from .ui_version import versions

_ADAPTER_ROOT = Path(__file__).resolve().parents[2] / "ui-runtime/adapters/mes"
if not _ADAPTER_ROOT.is_dir():
    _ADAPTER_ROOT = Path("/app/ui-runtime/adapters/mes")
ADAPTER_VERSION, VALIDATION_VERSION = versions(_ADAPTER_ROOT)
CONSENT_SCOPE = "plan+stage_packs+native_ui.v1"
ACTIVE = ("queued", "resolving", "analyzing", "building", "validating")


def applies(source):
    return bool(source.get("prepare_ui")) or is_mes(source)


def is_mes(source):
    return source.get("kind") == "github" and source.get("repository", "").lower().removesuffix("/").removesuffix(".git") == MES_REPOSITORY


def latest(c, source_id, snapshot_id=None):
    return c.execute(
        "SELECT * FROM studio_ui_preparations WHERE source_id=%s "
        + ("AND snapshot_id=%s " if snapshot_id else "")
        + "ORDER BY created_at DESC,id DESC LIMIT 1",
        (source_id, snapshot_id) if snapshot_id else (source_id,),
    ).fetchone()


def enqueue(c, source, *, retry=False, resolve_new=False):
    if source.get("prepare_ui"):
        from .ui_activation import enqueue as setup
        return setup(c, source, retry=retry, resolve_new=resolve_new)
    if not applies(source):
        return None
    old = latest(c, source["id"])
    if old and (old["status"] in ACTIVE or (not retry and not resolve_new and old["snapshot_id"] == source.get("current_snapshot_id")
            and old["adapter_version"] == ADAPTER_VERSION and old["validation_version"] == VALIDATION_VERSION)):
        return old
    return c.execute(
        "INSERT INTO studio_ui_preparations(id,source_id,owner_id,snapshot_id,adapter_version,validation_version,status) "
        "VALUES (%s,%s,%s,%s,%s,%s,'queued') RETURNING *",
        (uuid4(), source["id"], source["owner_id"], None if resolve_new else source.get("current_snapshot_id"), ADAPTER_VERSION, VALIDATION_VERSION),
    ).fetchone()


def summary(c, source, snapshot_id=None):
    if source.get("prepare_ui"):
        from .ui_activation import summary as setup_summary
        return setup_summary(c, source, snapshot_id)
    if not applies(source):
        return None
    # Status columns only: the catalog can be megabytes and the source list calls this per source.
    row = c.execute(
        "SELECT id,snapshot_id,adapter_version,validation_version,status,error,total_screens,verified_screens "
        "FROM studio_ui_preparations WHERE source_id=%s " + ("AND snapshot_id=%s " if snapshot_id else "")
        + "ORDER BY created_at DESC,id DESC LIMIT 1",
        (source["id"], snapshot_id) if snapshot_id else (source["id"],),
    ).fetchone()
    if row and (row["adapter_version"] != ADAPTER_VERSION or row["validation_version"] != VALIDATION_VERSION
                or (snapshot_id is None and row["status"] == "ready" and row["snapshot_id"] != source.get("current_snapshot_id"))):
        return {"id": row["id"], "status": "queued", "stage": "queued", "error": None, "retryable": False, "total_screens": 0, "verified_screens": 0}
    if row and row["status"] == "ready" and not artifact_exists(row):
        return {"id": row["id"], "status": "failed", "stage": "artifact_unavailable", "error": "고정된 원본 UI 번들이 없습니다. 볼륨을 복원하거나 준비를 재시도해 주세요.", "retryable": True, "total_screens": row["total_screens"], "verified_screens": row["verified_screens"]}
    return {"id": row["id"] if row else None, "status": row["status"] if row else "queued",
            "stage": row["status"] if row else "queued", "error": row["error"] if row else None,
            "retryable": bool(row and row["status"] in ("failed", "adapter_waiting")),
            "total_screens": row["total_screens"] if row else 0,
            "verified_screens": row["verified_screens"] if row else 0}


def artifact_exists(row):
    root = settings().native_ui_dir
    return bool(root and (Path(root) / str(row["id"]) / "index.html").is_file())


def runtime_available(preparation_id):
    return bool(settings().native_ui_url and artifact_exists({"id": preparation_id}))


def published_ready(c, source, snapshot_id, publication):
    """Starting from a publication never waits on a newer build, version or republish.

    Use the published bundle if this machine has it, else any other ready bundle of the same
    snapshot here, else plan without the original UI (as for an ordinary repository)."""
    # Ids first: a snapshot can have hundreds of ready rows, and reading every catalog inside the caller's
    # source lock took minutes over the pooler. Only the chosen row is read whole.
    ids = c.execute(
        "SELECT id FROM studio_ui_preparations WHERE source_id=%s AND snapshot_id=%s AND status='ready' "
        "AND catalog IS NOT NULL ORDER BY COALESCE(id=%s, false) DESC, created_at DESC, id DESC",
        (source["id"], snapshot_id, publication.get("ui_preparation_id")),
    ).fetchall()
    chosen = next((row["id"] for row in ids if artifact_exists(row)), None)
    return chosen and c.execute("SELECT * FROM studio_ui_preparations WHERE id=%s", (chosen,)).fetchone()


def require_ready(c, source, snapshot_id, publication=None):
    if publication and applies(source):
        return published_ready(c, source, snapshot_id, publication)
    if source.get("prepare_ui"):
        from .ui_activation import require_ready as setup_ready
        return setup_ready(c, source, snapshot_id, publication)
    if not applies(source):
        return None
    current = latest(c, source["id"])
    if (not current or current["status"] != "ready" or not artifact_exists(current)
            or current["adapter_version"] != ADAPTER_VERSION or current["validation_version"] != VALIDATION_VERSION):
        raise HTTPException(409, "MES 원본 UI 준비가 완료되지 않았습니다. 업무 연결 설정에서 진행 상태를 확인해 주세요.")
    if publication and current and current["id"] != publication.get("ui_preparation_id"):
        raise HTTPException(409, "MES 원본 UI의 새 준비 기준을 확인하고 업무를 다시 게시해 주세요.")
    if not publication and current["snapshot_id"] != snapshot_id:
        raise HTTPException(409, "코드 분석 기준이 변경되었습니다. 업무 연결 설정을 새로고침하고 원본 UI 준비를 기다려 주세요.")
    row = (c.execute("SELECT * FROM studio_ui_preparations WHERE id=%s AND source_id=%s AND snapshot_id=%s",
                     (publication["ui_preparation_id"], source["id"], snapshot_id)).fetchone()
           if publication and publication.get("ui_preparation_id") else latest(c, source["id"], snapshot_id))
    if publication and (not publication.get("ui_preparation_id") or publication["consent_scope"] != CONSENT_SCOPE):
        raise HTTPException(409, "MES 원본 UI 준비 후 추가 UI 근거 전송 범위를 확인하고 업무를 다시 게시해 주세요.")
    if not row or row["status"] != "ready" or not artifact_exists(row):
        raise HTTPException(409, "MES 원본 UI가 준비되지 않았습니다. 업무 연결 설정에서 진행 상태와 실패 이유를 확인해 주세요.")
    return row


def basis(row):
    return {"preparation_id": str(row["id"]), "snapshot_id": str(row["snapshot_id"]),
            "app": row["app"], "adapter_version": row["adapter_version"],
            "validation_version": row["validation_version"], "bundle_hash": row["bundle_hash"],
            "catalog_version": row["catalog"]["version"]}


def catalog_for(c, fixed, *, require_artifact=False):
    row = c.execute("SELECT * FROM studio_ui_preparations WHERE id=%s AND status='ready'", (fixed["preparation_id"],)).fetchone()
    if not row or basis(row) != fixed or (require_artifact and not runtime_available(row["id"])):
        raise ValueError("고정된 원본 UI 기준을 확인할 수 없습니다.")
    return production_plan_labels.published_catalog(row["catalog"], row["bundle_hash"])


def model_context(c, fixed, request, preferred=(), *, require_artifact=False):
    catalog = catalog_for(c, fixed, require_artifact=require_artifact)
    import re
    words = set(request.lower().split())
    fragments = {word[index:index+2] for word in re.findall(r"[가-힣]{2,}", request) for index in range(len(word)-1)}
    normalized = request.casefold()

    def exact(screen):
        return require_artifact and any(value and value.casefold() in normalized for value in
                                        (screen["title"], screen["id"], screen["path"]))

    def score(screen):
        text = screen["path"].lower() + " " + screen["title"] + " " + " ".join(e["label"] for e in screen["elements"])
        plan_page = ("생산계획" in request and screen.get("kind") == "page"
                     and screen["path"] in production_plan_labels.PLAN_PAGES)
        return (3000 * (plan_page and "비고" in request) + (1000 if screen["id"] in preferred[:1] else 100 if screen["id"] in preferred else 0)
                + 2000 * exact(screen) + sum(fragment in screen["title"] for fragment in fragments) * 2
                + sum(word in text for word in words) + (10 if "생산계획" in request and "/production/plan/" in text else 0))
    verified = [screen for screen in catalog["screens"] if not screen.get("source_only")]
    screen_limit = max(12, min(20, sum(map(exact, verified))))
    screens = sorted(verified, key=score, reverse=True)[:screen_limit]
    context = {"selection_version": "native_ui_selection.v1", "basis": fixed, "screens": screens}
    if require_artifact:
        context["reference_screens"] = [{key: screen[key] for key in ("id", "title", "path")} for screen in verified]
    return context


def issues(before, candidate):
    fixed = before.get("native_ui")
    if not fixed:
        if candidate.get("native_ui") or any(screen.get("native_changes") or screen.get("reference_screen_ids") or screen.get("grid_preview_block_id") or screen.get("preview_inputs") for screen in candidate["screens"]):
            return [{"severity": "blocking", "target": "screens", "message": "원본 UI 기준은 새 업무 시작 시에만 고정할 수 있습니다."}]
        return []
    messages = []
    if candidate.get("native_ui") != fixed:
        messages.append("고정된 원본 UI 기준은 변경하거나 삭제할 수 없습니다.")
    from .db import connect
    with connect() as c:
        catalog = catalog_for(c, fixed)
    screens = {s["id"]: s for s in catalog["screens"]}
    for screen in candidate["screens"]:
        source = screens.get(screen.get("source_screen_id"))
        references = screen.get("reference_screen_ids") or []
        grid_preview = screen.get("grid_preview_block_id")
        preview_inputs = screen.get("preview_inputs") or []
        if preview_inputs and (not source or source.get("source_only") or references or grid_preview or len(set(preview_inputs)) != len(preview_inputs)):
            messages.append("추가 입력란 시안은 확인된 기존 화면에 연결해야 하며 이름이 중복될 수 없습니다.")
        if grid_preview and (not source or source.get("source_only") or references or not any(
            block["id"] == grid_preview and block["type"] == "table" for block in screen["blocks"]
        )):
            messages.append("그리드 변경 시안에는 원본 화면과 같은 시안의 표 연결이 필요합니다.")
        if references:
            previous = next((s for s in before["screens"] if s["id"] == screen["id"]), {})
            if (previous.get("source_screen_id") or screen.get("source_screen_id") or screen.get("native_changes")
                    or not screen["blocks"] or any(ref not in screens or screens[ref].get("source_only") for ref in references)
                    or any(b.get("source_element_id") for b in screen["blocks"])):
                messages.append("신규 시안은 검증된 참고 화면과 독립된 기획 블록이 필요합니다.")
            continue
        if not source:
            messages.append("검증된 원본 화면에 연결되지 않은 시안이 있습니다.")
            continue
        elements = {e["id"]: e for e in source["elements"]}
        seen = set()
        for change in screen.get("native_changes") or []:
            element = elements.get(change["element_id"])
            key = (change["element_id"], change["operation"])
            if not element or change["operation"] not in element["operations"] or key in seen:
                messages.append("원본 요소가 없거나 어댑터가 지원하지 않는 변경입니다.")
            elif ((change["operation"] == "label" and not change.get("label"))
                  or (change["operation"] == "control" and change.get("control") not in ("text", "select"))
                  or (change["operation"] == "options" and (not change.get("options") or any(not x.strip() or len(x)>120 for x in change["options"])))
                  or (change["operation"] == "required" and change.get("required") is None)):
                messages.append("원본 UI 변경 값이 유효하지 않습니다.")
            seen.add(key)
        for block in screen["blocks"]:
            if block.get("source_element_id") and block["source_element_id"] not in elements:
                messages.append("기획 요소의 원본 UI 연결을 확인할 수 없습니다.")
    return [{"severity": "blocking", "target": "screens", "message": message} for message in sorted(set(messages))]


def mock_screens(result, context, reference_new=False):
    """Use the same declared catalog in isolated mock journeys; never call a model to build an adapter."""
    import copy
    result = copy.deepcopy(result)
    result.pop("native_ui", None)
    native = context['native_ui']
    entries = native['screens']
    request = context.get('request', '') + ' ' + context.get('idea', '')
    for screen in result.get('screens', []):
        if screen.get('reference_screen_ids'):
            continue
        existing = screen.get('source_screen_id')
        source = next((entry for entry in entries if entry['id'] == existing), None)
        if existing and not source:
            continue
        if not source:
            source = max(entries, key=lambda entry: sum(word in entry['title'] for word in screen['title'].split())
                         + (10 if '생산계획' in request and 'ProductionPlanEntryPage' in entry['path'] else 0))
        if reference_new and not existing and any(term in request for term in ('신규 화면', '새 화면', '새 대시보드', '신규 기능')):
            screen['reference_screen_ids'] = [source['id']]
            screen['native_changes'] = []
            for block in screen['blocks']:
                block['source_element_id'] = None
            continue
        screen['source_screen_id'] = source['id']
        screen['native_changes'] = screen.get('native_changes', [])
        if not existing:
            for block in screen['blocks']:
                block['source_element_id'] = None
        if '특이사항' in request:
            element = next((e for e in source['elements'] if e['label'] == '비고' and 'label' in e['operations']), None)
            if element:
                screen['native_changes'] = [change for change in screen['native_changes'] if (change['element_id'], change['operation']) != (element['id'], 'label')]
                screen['native_changes'].append({'element_id':element['id'], 'operation':'label', 'label':'특이사항'})
    return result


def export_lines(snapshot):
    """Export fixed UI references as UI grounds, separately from code quotations."""
    fixed = snapshot.get('native_ui')
    if not fixed:
        return []
    from .db import connect
    with connect() as c:
        catalog = catalog_for(c, fixed)
    screens = {screen['id']:screen for screen in catalog['screens']}
    element_paths = {element['id']:screen['path'] for screen in catalog['screens'] if screen['kind'] != 'inline_dialog'
                     for element in screen['elements'] if element['id'].startswith('mes-')}
    lines = ['', '## 원본 UI 기준', '', f"- 앱: {fixed['app']} · 준비 ID: {fixed['preparation_id']}",
             f"- 번들: {fixed['bundle_hash']}", f"- 화면 목록: {fixed['catalog_version']}",
             '- 아래 근거는 검증된 화면·요소 참조이며 코드 원문 인용과 구분합니다.', '', '## 검증된 원본 UI 변경']
    for screen in snapshot['screens']:
        source = screens.get(screen.get('source_screen_id'))
        if screen.get("reference_screen_ids"):
            lines += ['', f"### {screen['title']} · 신규 화면"] + [
                f"- 참고 화면: {screens[ref]['title']} ({ref})" for ref in screen["reference_screen_ids"] if ref in screens]
        if not source:
            continue
        elements = {element['id']:element for element in source['elements']}
        lines += ['', f"### {screen['title']}", f"- 원본 화면: {source['path']} ({source['id']})"]
        for label in screen.get("preview_inputs") or []:
            lines.append(f"- 새 입력란: {label}")
        for change in screen.get('native_changes') or []:
            element = elements.get(change['element_id'], {})
            operation = change['operation']
            value = (f"{element.get('label', '')} → {change['label']}" if operation == 'label'
                     else ', '.join(change.get('options') or []) if operation == 'options'
                     else '필수' if operation == 'required' and change.get('required') else '선택' if operation == 'required'
                     else change.get('control') or operation)
            path = element_paths.get(change['element_id'], source['path'])
            lines.append(f"- {operation}: {value} · {path} · {change['element_id']}")
    return lines
