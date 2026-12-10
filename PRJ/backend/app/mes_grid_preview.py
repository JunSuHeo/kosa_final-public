"""Read the pinned MES production plan table without executing repository code."""

import re

from .repository_ui_ast import Repository, text


PLAN_ENTRY = "mes_fe/src/app/pages/production/plan/ProductionPlanEntryPage.tsx"
PLAN_BOARD = "mes_fe/src/app/pages/production/plan/ProductionPlanBoardPage.tsx"
# Both pages render productionPlanColumns behind a selection checkbox.
PLAN_GRIDS = (PLAN_ENTRY, PLAN_BOARD)
PRODUCTION_COLUMNS = "mes_fe/src/app/constants/production.ts"
UNIT_LABELS = "mes_fe/src/app/utils/unitConvert.ts"
TABLE_LABEL = "생산계획 품목"


def original_headers(files):
    repository = Repository(files)
    if not all(path in files for path in (PRODUCTION_COLUMNS, UNIT_LABELS)):
        return None
    columns = repository.file(PRODUCTION_COLUMNS)
    units = repository.file(UNIT_LABELS)
    array = columns.constants.get("productionPlanColumns")
    atoms = columns.constants.get("COL")
    if array is None or array.type != "array":
        return None
    if atoms is not None and atoms.type == "as_expression":
        atoms = atoms.named_children[0]
    pairs = atoms.named_children if atoms is not None and atoms.type == "object" else []
    definitions = {text(node.child_by_field_name("key")): node.child_by_field_name("value")
                   for node in pairs if node.type == "pair"}

    def arguments(node, name):
        if node is not None and node.type == "call_expression" and text(node.child_by_field_name("function")) == name:
            return node.child_by_field_name("arguments").named_children
        return []

    def header(node):
        if node.type == "member_expression" and text(node.child_by_field_name("object")) == "COL":
            node = definitions.get(text(node.child_by_field_name("property")))
        args = arguments(node, "col")
        if len(args) != 2:
            return None
        unit_args = arguments(args[1], "withUnit")
        if not unit_args:
            return columns.value(args[1])
        if len(unit_args) != 2 or (match := text(unit_args[1]).partition("."))[0] != "UNITS":
            return None
        label = columns.value(unit_args[0])
        unit_map = units.value(units.constants.get("UNITS"))
        unit = unit_map.get(match[2]) if isinstance(unit_map, dict) else None
        return f"{label}({unit})" if isinstance(label, str) and isinstance(unit, str) else None

    headers = [header(node) for node in array.named_children if node.type != "comment"]
    # The selection checkbox occupies an unlabeled first column in this screen.
    return ["", *headers] if headers and all(isinstance(label, str) and label for label in headers) else None


def preserve_headers(screens, originals):
    for screen in screens:
        expected = originals.get(screen.get("source_screen_id"))
        if not expected:
            continue
        headers, added = expected
        table = next((block for block in screen["blocks"]
                      if block["type"] == "table" and block["id"] == screen.get("grid_preview_block_id")), None)
        if table is None:
            tables = [block for block in screen["blocks"] if block["type"] == "table" and block["label"] == TABLE_LABEL]
            if len(tables) != 1:
                continue
            table = tables[0]
            screen["grid_preview_block_id"] = table["id"]
        ordered = [*headers, *added]
        if table["columns"] != ordered:
            indexes = {name: index for index, name in enumerate(table["columns"])}
            table["rows"] = [[row[indexes[name]] if name in indexes else "" for name in ordered] for row in table["rows"]]
            table["columns"] = ordered
            table["column_widths"] = []


def _base(label):
    return re.sub(r"\([^()]*\)$", "", re.sub(r"\s", "", label))


def linked_table(screen):
    return next((block for block in screen["blocks"]
                 if block["type"] == "table" and block["id"] == screen.get("grid_preview_block_id")), None)


def restore_revision_grid(screen, previous, headers, labels):
    table = linked_table(screen)
    expected = {_base(label) for label in labels}
    if table is None and not screen.get("grid_preview_block_id"):
        matches = [block for block in screen["blocks"] if block["type"] == "table"
                   and expected <= {_base(column) for column in block["columns"]}]
        if len(matches) == 1:
            table = matches[0]
    if table is None or not expected <= {_base(column) for column in table["columns"]}:
        return
    fixed = {_base(label) for label in headers}
    additions = {}
    old_table = linked_table(previous)
    for column in [*(old_table["columns"] if old_table else []), *table["columns"]]:
        key = _base(column)
        if key and key not in fixed:
            additions.setdefault(key, column)
    if len(headers) + len(additions) > 40:
        return
    screen["grid_preview_block_id"] = table["id"]
    original = {screen["source_screen_id"]: headers}
    align_headers([screen], original)
    preserve_headers([screen], {screen["source_screen_id"]: (headers, list(additions.values()))})


def align_headers(screens, originals):
    """Rename grid columns the model wrote without their unit ("재고량") to the original header ("재고량(m)")."""
    for screen in screens:
        headers = originals.get(screen.get("source_screen_id"))
        table = linked_table(screen)
        if not headers or table is None:
            continue
        matches = {}
        for header in headers:
            if header:
                matches.setdefault(_base(header), []).append(header)

        def original(column):
            found = matches.get(_base(column), [])
            return found[0] if column not in headers and len(found) == 1 else column

        table["columns"] = [original(column) for column in table["columns"]]
