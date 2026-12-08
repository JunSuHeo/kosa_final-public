"""UI hints and verified presentation from a pinned analysis. Never run source code."""
import copy
import re
from pathlib import PurePosixPath

from .repository_ui_ast import Repository, color, pixels, text, style_hints, walk
from .schema import BlockPresentation, Screen, ScreenPresentation

COMMON = ("MainLayout", "AppSidebar", "AppTabs", "MainContentTemplate", "ScreenToolbar", "DataGrid", "StandardModal")
CONTROLS = {"TextInput": "text", "input": "text", "NumberInput": "number", "DateInput": "date", "DatePickerInput": "date",
            "Select": "select", "NativeSelect": "select", "select": "select", "Checkbox": "checkbox", "checkbox": "checkbox",
            "Textarea": "textarea", "textarea": "textarea"}


def canonical(source, name):
    imported = source.imports.get(name)
    return (PurePosixPath(imported[0]).stem if imported[1] == "default" else imported[1]) if imported else name


def region(node):
    current = node.parent
    while current:
        if current.type == "jsx_attribute":
            name = text(current.named_children[0])
            if name in {"searchArea", "filters", "filterArea"}:
                return "filters"
            if name in {"detailArea", "detail", "rightSection"}:
                return "detail"
            if name in {"toolbar", "actions", "actionArea"}:
                return "actions"
        current = current.parent
    return "content"


def child_label(node):
    parent = node.parent if node.type == "jsx_opening_element" else node
    return " ".join(text(n).strip() for n in parent.named_children if n.type == "jsx_text").strip()[:120]


def table_hint(value):
    if not isinstance(value, list) or not value:
        return None
    columns, widths = [], []
    for item in value[:40]:
        if not isinstance(item, dict):
            return None
        label = item.get("header", item.get("headerName"))
        if not isinstance(label, str) or not label.strip():
            return None
        columns.append(label.strip()[:120])
        width = pixels(item.get("width", item.get("size")))
        widths.append(width if width is not None and 40 <= width <= 800 else None)
    return {"columns": columns, "column_widths": widths if all(w is not None for w in widths) else []}


def inspect_screen(source):
    elements = list(source.elements())
    template = next(((n, a) for n, name, a, _ in elements if canonical(source, name) == "MainContentTemplate"), None)
    if not template and not any(canonical(source, name) in {"form", "table", "DataGrid"} for _, name, _, _ in elements):
        return None
    title = template[1].get("title") if template else None
    if not isinstance(title, str):
        title = next((child_label(n) for n, name, _, _ in elements if name == "h1" and child_label(n)), PurePosixPath(source.path).stem)
    if template:
        root = template[0].parent if template[0].type == "jsx_opening_element" else template[0]
        elements = [entry for entry in elements if root.start_byte <= entry[0].start_byte < root.end_byte]
    groups, items, unresolved = [], [], 0
    for node, name, attrs, expressions in elements:
        name = canonical(source, name)
        element_id = f"{name}:{node.start_point.row + 1}:{node.start_point.column + 1}"
        area = region(node)
        if name == "DataGrid" or name == "table":
            hint = table_hint(attrs.get("columns"))
            if hint:
                expression = expressions.get("columns")
                group_name = text(expression).strip("{} ")[:120] if expression else element_id
                group = {"name": group_name, "element_id": element_id, "region": area, **hint}
                groups.append(group)
                items.append({"element_id": element_id, "type": "table", "label": group_name, "region": area, **hint})
            else:
                unresolved += 1
        elif name in CONTROLS or name in {"Button", "button"}:
            kind = "button" if name in {"Button", "button"} else "input"
            label = attrs.get("label", attrs.get("placeholder")) if kind == "input" else child_label(node)
            if not isinstance(label, str) or not label.strip():
                unresolved += 1
                continue
            presentation = {}
            if kind == "input":
                control = CONTROLS[name]
                if attrs.get("type") in {"text", "number", "date", "checkbox"}:
                    control = attrs["type"]
                presentation["control"] = control
                options = attrs.get("data", attrs.get("options"))
                if control == "select" and isinstance(options, list):
                    presentation["options"] = [(v if isinstance(v, str) else v.get("label"))[:120] for v in options if isinstance(v, str) or isinstance(v, dict) and isinstance(v.get("label"), str)][:30]
            else:
                presentation["emphasis"] = "danger" if attrs.get("color") == "red" else "secondary" if attrs.get("variant") in {"outline", "default", "subtle", "light"} else "primary"
                if area == "content":
                    area = "actions"
            width = pixels(attrs.get("w", attrs.get("width", (attrs.get("style") or {}).get("width") if isinstance(attrs.get("style"), dict) else None)))
            if width and 40 <= width <= 800:
                presentation["width"] = width
            items.append({"element_id": element_id, "type": kind, "label": label.strip()[:120], "region": area,
                          "presentation": BlockPresentation.model_validate(presentation).model_dump(exclude_none=True)})
        elif name == "ScreenToolbar":
            imported = source.imports.get("ScreenToolbar")
            toolbar = source.repository.file(imported[0]) if imported else None
            if toolbar:
                for child, tag, props, bindings in toolbar.elements():
                    callback = text(bindings.get("onClick")).strip("{} ")
                    if tag != "Button" or callback not in expressions:
                        continue
                    label = child_label(child)
                    if not label:
                        unresolved += 1
                        continue
                    emphasis = "danger" if props.get("color") == "red" else "secondary" if props.get("variant") in {"outline", "default", "light", "subtle"} else "primary"
                    items.append({"element_id": f"ScreenToolbar:{node.start_point.row + 1}:Button:{child.start_point.row + 1}",
                                  "type": "button", "label": label, "region": "actions",
                                  "presentation": {"emphasis": emphasis, "options": []}})
    single = groups[0] if len(groups) == 1 else {"columns": [], "column_widths": []}
    panels, filter_columns = None, None
    grids = [n for n, name, _, _ in elements if canonical(source, name) == "DataGrid"]
    for node, name, attrs, _ in elements:
        style = attrs.get("style")
        direction = attrs.get("direction") or (style.get("flexDirection") if isinstance(style, dict) else None)
        container = node.parent if node.type == "jsx_opening_element" else node
        if direction in {"row", "column"} and len(grids) > 1 and all(container.start_byte <= grid.start_byte < container.end_byte for grid in grids):
            panels = "horizontal" if direction == "row" else "vertical"
        if region(node) == "filters" and canonical(source, name) in {"SimpleGrid", "Grid"} and isinstance(attrs.get("cols"), int) and 1 <= attrs["cols"] <= 6:
            filter_columns = attrs["cols"]
    return {"screen_id": PurePosixPath(source.path).stem, "title": title[:160], "path": source.path,
            "input_labels": list(dict.fromkeys(i["label"] for i in items if i["type"] == "input"))[:32],
            "columns": single["columns"], "column_widths": single["column_widths"], "table_groups": groups,
            "grid_count": sum(canonical(source, name) == "DataGrid" for _, name, _, _ in elements),
            "elements": items[:80], "unresolved_elements": unresolved, "layout": "workspace",
            "panels": panels, "filter_columns": filter_columns}


def extract_repository_ui(analysis, request):
    files = analysis.get("files", {})
    repository = Repository(files)
    common_paths = [p for p in sorted(files) if PurePosixPath(p).stem in COMMON and p.endswith((".tsx", ".jsx"))]
    common = list(dict.fromkeys(PurePosixPath(p).stem for p in common_paths))
    words = {w.casefold() for w in re.findall(r"[\w]+", request) if len(w) >= 2}
    compact_request = re.sub(r"\s+", "", request.casefold())

    def rank(path, title=""):
        stem = PurePosixPath(path).stem.casefold()
        identity = re.sub(r"\s+", "", (path + " " + title).casefold())
        return (1000 if stem in words else 0) + (100 if title and re.sub(r"\s+", "", title.casefold()) in compact_request else 0) + sum(w in identity for w in words)

    candidates = [p for p in files if p.endswith((".tsx", ".jsx")) and "/components/" not in p and p not in common_paths]
    # Rank before applying the parsing budget; an explicitly named screen must not be lost after file 80.
    candidates.sort(key=lambda p: (-rank(p, " ".join(re.findall(r'(?:title|label)\s*=\s*["\']([^"\']+)', files[p])[:10])), p))
    ranked = []
    for path in candidates[:80]:
        source = repository.file(path)
        screen = inspect_screen(source) if source else None
        if screen and (score := rank(path, screen["title"])):
            ranked.append((-score, path, screen))
    screens = [screen for _, _, screen in sorted(ranked)[:6]]
    theme_paths = [p for p in sorted(files) if re.search(r"(?:theme|tokens|global|index|app)\.(?:css|scss|ts|tsx)$", p, re.I)][:12]
    common_related = repository.related(common_paths + theme_paths)
    common_style = style_hints(repository, common_related)
    shell = "sidebar" if "AppSidebar" in common else "header" if "MainLayout" in common else None
    common_presentation = {"coverage": "common_layout_only", "shell": shell, "tabs": "AppTabs" in common if common else None,
                           "style": common_style}
    for screen in screens:
        styles = style_hints(repository, repository.related([screen["path"], *common_related]))
        screen["presentation"] = ScreenPresentation.model_validate({**common_presentation, "coverage": "matched_source",
            "panels": screen["panels"], "filter_columns": screen["filter_columns"], "style": styles}).model_dump(exclude_none=True)
    return {"version": "repository-ui.v2", "common_components": common, "shell": shell or "header", "tabs": "AppTabs" in common,
            "presentation": ScreenPresentation.model_validate(common_presentation).model_dump(exclude_none=True), "screens": screens,
            "coverage": "matched_source" if screens else "common_layout_only" if common or common_style else "unavailable",
            "limitations": ["정적 분석본의 리터럴과 참조만 반영. 팔레트 입력색은 기본 강조색이며 동적 메뉴·권한·운영 색상은 미확인.",
                            "해석되지 않는 표현식은 추측하지 않으며 기존 기능을 새 요구사항으로 추가하지 않음."]}


def bind_repository_ui(candidate, hints, before=None):
    """Replace model-authored presentation with verified pinned source values."""
    if hints.get("version") != "repository-ui.v2":
        return candidate  # Old in-flight jobs keep their frozen v1 semantics.
    result = copy.deepcopy(candidate)
    previous = {s["id"]: s for s in (before or {}).get("screens", [])}
    for screen in result.get("screens", []):
        old = previous.get(screen["id"])
        if old and Screen.model_validate(screen) == Screen.model_validate(old):
            screen.clear()
            screen.update(copy.deepcopy(old))
            continue
        reference = screen.get("source_screen_id")
        matches = [s for s in hints["screens"] if s["screen_id"] == reference] if reference else []
        if reference and len(matches) != 1:
            raise RuntimeError("원본 화면 참조를 기준 분석본에서 확인할 수 없습니다. 화면 시안을 다시 생성해 주세요.")
        source = matches[0] if matches else None
        screen["presentation"] = copy.deepcopy(source["presentation"] if source else hints["presentation"]) if hints["coverage"] != "unavailable" else None
        if source and screen["device"] == "desktop":
            screen["layout"] = "master_detail" if source["panels"] == "horizontal" else "workspace"
        elements = {e["element_id"]: e for e in source["elements"]} if source else {}
        for block in screen["blocks"]:
            ref = block.get("source_element_id")
            element = elements.get(ref)
            if ref and (not element or element["type"] != block["type"]):
                raise RuntimeError("원본 요소 참조를 해당 화면에서 확인할 수 없습니다. 화면 시안을 다시 생성해 주세요.")
            block["presentation"] = copy.deepcopy(element.get("presentation")) if element else None
            if element:
                block["region"] = element["region"]
                if block["type"] == "table" and block.get("columns") == element["columns"]:
                    block["column_widths"] = element["column_widths"]
    return result


def valid_presentation_edit(candidate, basis):
    """Direct editing preserves server-verified provenance and presentation."""
    def presentation(value, model):
        return model.model_validate(value).model_dump() if value is not None else None

    originals = {s["id"]: s for s in basis.get("screens", [])}
    for screen in candidate.get("screens", []):
        old = originals.get(screen["id"], {})
        if (screen.get("reference_screen_ids") or []) != (old.get("reference_screen_ids") or []):
            return False
        if screen.get("source_screen_id") != old.get("source_screen_id") or presentation(screen.get("presentation"), ScreenPresentation) != presentation(old.get("presentation"), ScreenPresentation):
            return False
        blocks = {b["id"]: b for b in old.get("blocks", [])}
        for block in screen["blocks"]:
            previous = blocks.get(block["id"], {})
            if previous and block["type"] != previous["type"]:
                if block.get("source_element_id") or block.get("presentation"):
                    return False
                continue  # A custom element type no longer claims the original control.
            if block.get("source_element_id") != previous.get("source_element_id") or presentation(block.get("presentation"), BlockPresentation) != presentation(previous.get("presentation"), BlockPresentation):
                return False
    return True
