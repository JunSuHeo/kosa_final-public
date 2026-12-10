"""Compare requested screen changes with the data the preview can display."""

import re

from . import mes_grid_preview


def _name(text):
    return "".join(text.split())


def _mes_column_request(before, request, target_id, paths):
    # A direct request for a column on one of the two pinned production plan pages
    # can be checked even when the model omits the expectation.
    screens = [screen for screen in before["screens"]
               if paths.get(screen.get("source_screen_id")) in mes_grid_preview.PLAN_GRIDS]
    source_path = None
    text = _name(request)
    if re.search(r"추가(?:하지|안|할필요없)", text):
        return None
    entry = "생산계획등록" in text
    board = "생산계획목록" in text or "생산계획리스트" in text
    if entry and board:
        return None
    if entry:
        source_path = mes_grid_preview.PLAN_ENTRY
    elif board:
        source_path = mes_grid_preview.PLAN_BOARD
    matches = [screen for screen in screens if paths[screen["source_screen_id"]] == source_path
               or (not source_path and (screen["id"] == target_id
                                        or any(block["id"] == target_id for block in screen["blocks"])))]
    if len(matches) != 1:
        return None
    addition = r'\s*[“"\']?([^.!?\n,:"“”\']{1,80}?)[”"\']?\s*(?:컬럼|열)\s*(?:이|가|을|를)?\s*추가'
    requests = re.findall(r"(?:컬럼|열|리스트|목록|표|화면)(?:에도|에)\s*" + addition, request)
    if not requests and target_id:
        requests = re.findall("^" + addition, request)
    if len(requests) != 1:
        return None
    return {"screen_id": matches[0]["id"], "kind": "column", "label": requests[0].strip()}


def expectations(raw, before, request, answers, target_id, paths, edits=()):
    evidence = [request, *(row["answer"] for row in answers)]
    expected = [item for item in raw if item["quote"].strip()
                and any(item["quote"] in text for text in evidence)]
    mentioned = [_name(text) for text in evidence]
    candidates = [edit for edit in edits if any(_name(edit["label"]) in text for text in mentioned)]
    fallback = _mes_column_request(before, request, target_id, paths)
    if fallback:
        candidates.insert(0, fallback)
    for edit in candidates:
        if not any(item["screen_id"] == edit["screen_id"] and item["kind"] == edit["kind"]
                   and _name(item["label"]) == _name(edit["label"]) for item in expected):
            expected.append(edit)
    if fallback:
        # A named MES page in a single-page request takes precedence over an inferred page.
        expected = [item for item in expected if item["kind"] != "column"
                    or _name(item["label"]) != _name(fallback["label"]) or item["screen_id"] == fallback["screen_id"]]
    return expected


def edited_expectations(before, candidate):
    """Direct edits to blocks on an original screen may be invisible in its renderer."""
    if not before.get("native_ui"):
        return []
    old_screens = {s["id"]: s for s in before["screens"]}
    expected = []
    for screen in candidate["screens"]:
        old = old_screens.get(screen["id"])
        if not old or not screen.get("source_screen_id") or screen["source_screen_id"] != old.get("source_screen_id"):
            continue
        old_blocks = {block["id"]: block for block in old["blocks"]}
        for block in screen["blocks"]:
            prior = old_blocks.get(block["id"], {})
            target = {"screen_id": screen["id"], "element_id": block.get("source_element_id") or block["id"]}
            if block["type"] == "table":
                previous = {_name(name) for name in prior.get("columns", [])}
                expected.extend({**target, "kind": "column", "label": name} for name in block["columns"]
                                if name and _name(name) not in previous)
            elif block.get("target_screen_id") and block["target_screen_id"] != prior.get("target_screen_id"):
                expected.append({**target, "kind": "navigation", "label": block["label"],
                                 "target_screen_id": block["target_screen_id"]})
            elif block["label"] and block["label"] != prior.get("label"):
                expected.append({**target, "kind": "input" if block["type"] == "input" else "label", "label": block["label"]})
    return expected


def restore_grids(before, candidate, expected, paths, headers):
    if not headers:
        return
    previous = {screen["id"]: screen for screen in before["screens"]}
    for screen in candidate["screens"]:
        source = screen.get("source_screen_id")
        old = previous.get(screen["id"])
        if paths.get(source) not in mes_grid_preview.PLAN_GRIDS or not old or old.get("source_screen_id") != source:
            continue
        labels = [item["label"] for item in expected if item["screen_id"] == screen["id"] and item["kind"] == "column"]
        if labels:
            mes_grid_preview.restore_revision_grid(screen, old, headers, labels)


def connect_controls(before, candidate, expected, catalog):
    screens = {screen["id"]: screen for screen in candidate["screens"]}
    originals = {screen["id"]: screen for screen in before["screens"]}
    sources = {entry["id"]: entry for entry in catalog}
    for item in expected:
        screen = screens.get(item["screen_id"])
        if not screen or item["kind"] not in {"input", "navigation"}:
            continue
        blocks = [block for block in screen["blocks"] if _name(block["label"]) == _name(item["label"])
                  and (not item.get("element_id") or block["id"] == item["element_id"])]
        if len(blocks) != 1:
            continue
        block = blocks[0]
        source_id = screen.get("source_screen_id")
        if item["kind"] == "navigation" and not (source_id and before.get("native_ui")):
            if block["type"] in {"button", "navigation"} and not block.get("target_screen_id") and item.get("target_screen_id") in screens:
                block["target_screen_id"] = item["target_screen_id"]
        elif item["kind"] == "input" and block["type"] == "input" and source_id in sources:
            old = originals.get(screen["id"])
            if (not old or old.get("source_screen_id") != source_id or sources[source_id].get("source_only")
                    or screen.get("reference_screen_ids") or block.get("source_element_id")
                    or any(b["id"] == block["id"] for b in old["blocks"])):
                continue
            labels = screen.get("preview_inputs") or []
            if (len(labels) < 12 and len(block["label"]) <= 120 and block["label"].strip()
                    and not any(_name(label) == _name(item["label"]) for label in labels)):
                screen["preview_inputs"] = [*labels, block["label"].strip()]


def _omission(item, screen, screens, paths, native):
    kind, label = item["kind"], _name(item["label"])
    if kind == "unsupported":
        return "현재 시안에서는 이 동작을 보여줄 수 없어요."
    if not screen:
        return "변경 후 시안에서 이 화면을 찾을 수 없어요."
    if kind == "screen":
        return None if _name(screen["title"]) == label else "요청한 이름의 화면을 찾을 수 없어요."
    source = screen.get("source_screen_id")
    element = item.get("element_id")
    blocks = [block for block in screen["blocks"] if not element or block["id"] == element]
    if kind == "column":
        if native and source:
            table = mes_grid_preview.linked_table(screen)
            if paths.get(source) not in mes_grid_preview.PLAN_GRIDS:
                return "현재 시안에서는 이 화면의 기존 표에 열을 추가해 보여줄 수 없어요."
            if not table:
                return "새 열을 표시할 기존 표가 시안에 연결되지 않았어요."
            blocks = [table] if not element or table["id"] == element else []
        tables = [block for block in blocks if block["type"] == "table"
                  and [_name(column) for column in block["columns"]].count(label) == 1]
        return None if len(tables) == 1 else "시안의 대상 표에서 요청한 열을 확인할 수 없어요."
    if native and source:
        if kind == "input" and any(_name(value) == label for value in screen.get("preview_inputs") or []):
            return None
        if kind == "label" and any(
            change["operation"] == "label" and _name(change.get("label") or "") == label
            and (not element or change["element_id"] == element) for change in screen.get("native_changes") or []
        ):
            return None
        return "기존 화면의 입력란, 문구 또는 이동 동작에 변경이 적용되지 않았어요."
    if kind == "input" and any(block["type"] == "input" and _name(block["label"]) == label for block in blocks):
        return None
    if kind == "label" and any(label in {_name(block["label"]), _name(block["content"])} for block in blocks):
        return None
    if kind == "navigation":
        target = item.get("target_screen_id")
        if target in screens and any(_name(block["label"]) == label and block["target_screen_id"] == target for block in blocks):
            return None
        return "요청한 버튼이나 링크가 이동할 화면에 연결되지 않았어요."
    return "변경 후 시안에서 이 항목을 찾을 수 없어요."


def omissions(before, candidate, expected, paths):
    old_screens = {screen["id"]: screen for screen in before["screens"]}
    screens = {screen["id"]: screen for screen in candidate["screens"]}
    result = []
    for item in expected:
        screen = screens.get(item["screen_id"])
        reason = _omission(item, screen, screens, paths, bool(candidate.get("native_ui")))
        if reason:
            title = (screen or old_screens.get(item["screen_id"]) or {}).get("title")
            finding = {"item": f"{title} · {item['label']}" if title else item["label"], "reason": reason}
            if finding not in result:
                result.append(finding)
    return result
