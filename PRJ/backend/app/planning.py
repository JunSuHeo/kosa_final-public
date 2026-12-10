"""Policy provenance, reference checks, and generation checkpoints."""
import copy
import hashlib
import json
from .db import connect
from .planning_schema import Planning, PlanningV2
from .document_schema import evidence_pages, page_text

MISSING_SCENARIO = "기능에 연결된 검수 시나리오가 없습니다."


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate_evidence(policies, messages, source, previous=None, documents=None):
    """Check policy provenance in place; raises RuntimeError for a structurally wrong policy.

    Provenance rules (a confirmed policy needs evidence of the kind its origin names) are checked on the model output
    as given. Then evidence that is not a given user message or code excerpt, or whose quote is blank or not in it, is
    removed instead of failing the job; a confirmed policy left with no evidence becomes unresolved/inference
    (inference can never be confirmed). Such a policy cannot replace others: its replaces is cleared and each replaced
    policy keeps its status from `previous` (the policies the model was given). A superseded policy no longer applies, so
    a replaces link from it to a policy still in force (a model writing the link both ways) is cancelled. Returns the
    removals: IDs and reasons, never quotes."""
    messages = {str(m["id"]): m["content"] for m in messages if m.get("role", "user") == "user"}
    code = {e["id"]: e["quote"] for e in (source or {}).get("evidence", [])}
    pages = evidence_pages(documents or [])
    ids = {p["id"] for p in policies}
    if len(ids) != len(policies):
        raise RuntimeError("업무 정책 ID가 중복되었습니다.")
    for policy in policies:
        if not set(policy["replaces"]) <= ids or policy["id"] in policy["replaces"]:
            raise RuntimeError("업무 정책의 변경 근거를 확인할 수 없습니다.")
        if policy["status"] == "confirmed" and (policy["origin"] == "inference" or not policy["evidence"]):
            raise RuntimeError("확정 정책에 확인 가능한 근거가 필요합니다.")
        for evidence in policy["evidence"]:
            if policy["status"] == "confirmed" and ((policy["origin"] == "user" and evidence["kind"] != "message") or (policy["origin"] == "existing_code" and evidence["kind"] != "code") or (policy["origin"] == "user_document" and evidence["kind"] != "document")):
                raise RuntimeError("확정 정책의 출처 종류가 일치하지 않습니다.")
    removed, before = [], {p["id"]: p["status"] for p in previous or []}
    by_id = {p["id"]: p for p in policies}
    for policy in policies:
        kept, dropped = [], []
        for evidence in policy["evidence"]:
            page = pages.get(evidence["id"]) if evidence["kind"] == "document" else None
            original = (page_text(page) if page else None) if evidence["kind"] == "document" else (messages if evidence["kind"] == "message" else code).get(evidence["id"])
            reason = ("unknown_evidence" if not original else
                      "uncertain_document" if page and page["uncertainties"] and policy["status"] == "confirmed" else
                      None if evidence["quote"].strip() and evidence["quote"] in original else "quote_mismatch")
            if reason:
                dropped.append({"kind": evidence["kind"], "id": evidence["id"], "reason": reason})
            else:
                kept.append(evidence)
        if not dropped:
            continue
        record = {"policy_id": policy["id"], "evidence": dropped, "downgraded": policy["status"] == "confirmed" and not kept}
        policy["evidence"] = kept
        if record["downgraded"]:
            policy.update(status="unresolved", origin="inference")
            restored = [name for name in policy["replaces"] if name in before]
            for name in restored:
                by_id[name]["status"] = before[name]
            if policy["replaces"]:
                record["cancelled_replaces"] = policy["replaces"]
                record["restored"] = restored
                policy["replaces"] = []
        removed.append(record)
    for policy in policies:
        live = [name for name in policy["replaces"] if policy["status"] == "superseded" and by_id[name]["status"] != "superseded"]
        if live:
            policy["replaces"] = [name for name in policy["replaces"] if name not in live]
            removed.append({"policy_id": policy["id"], "evidence": [], "downgraded": False, "cancelled_replaces": live})
    return removed


CHECKBOX_VALUES = {**dict.fromkeys(["□", "☐", "false", "False", "FALSE", "N", "n", "미선택", ""], False),
                   **dict.fromkeys(["■", "☑", "✓", "✔", "☒", "v", "V", "true", "True", "TRUE", "Y", "y", "선택"], True)}


def normalize_checkboxes(snapshot):
    """Model output sometimes writes a boolean simulation value as a checkbox glyph or word ("□", "Y"). Return the
    snapshot with those strings as booleans in boolean fields' initial values, table rows, assignments, steps and
    conditions (a copy when anything changes). Other values stay as they are for planning_issues to flag."""
    sim = ((snapshot.get("planning") or {}).get("simulation") or {})
    flags = {f.get("id") for f in sim.get("fields", []) if f.get("type") == "boolean"}
    if not flags:
        return snapshot
    result = copy.deepcopy(snapshot)
    p = result["planning"]
    sim = p["simulation"]
    fix = lambda v: CHECKBOX_VALUES[v] if isinstance(v, str) and v in CHECKBOX_VALUES else v
    columns = {t.get("id"): t.get("field_ids", []) for t in sim.get("tables", [])}

    def rows(table_id, values):
        for row in values or []:
            for n, field_id in enumerate(columns.get(table_id, [])[:len(row)]):
                if field_id in flags:
                    row[n] = fix(row[n])

    def assignments(values):
        for a in values or []:
            if a.get("field_id") in flags:
                a["value"] = fix(a.get("value"))

    def conditions(group):
        for c in (group or {}).get("conditions", []):
            if c.get("field_id") in flags:
                c["value"] = fix(c.get("value"))
                c["choices"] = [fix(v) for v in c.get("choices", [])]

    for f in sim.get("fields", []):
        if f.get("id") in flags:
            f["initial"] = fix(f.get("initial"))
    for t in sim.get("tables", []):
        rows(t.get("id"), t.get("rows"))
        conditions(t.get("select_when"))
    for a in sim.get("actions", []):
        assignments(a.get("assignments"))
        conditions(a.get("enabled_when"))
        for guard in a.get("guards", []):
            conditions(guard.get("when"))
    for case in p.get("scenarios", []):
        assignments(case.get("initial"))
        conditions(case.get("expected"))
        for seed in (case.get("tables") or []) + (case.get("expected_tables") or []):
            rows(seed.get("table_id"), seed.get("rows"))
        for step in case.get("steps", []):
            if step.get("kind") == "set" and step.get("target_id") in flags:
                step["value"] = fix(step.get("value"))
    return snapshot if result == snapshot else result


def planning_issues(snapshot):
    raw = snapshot.get("planning")
    if not raw:
        return []
    p = (PlanningV2 if raw.get("version") == "planning.v2" else Planning).model_validate(raw)
    issues = []

    def issue(target, message, severity="blocking"):
        issues.append({"severity": severity, "target": target, "message": message})

    def unique(items, label):
        ids = [item.id for item in items]
        if len(set(ids)) != len(ids):
            issue("planning", label + " ID가 중복되었습니다.")
        return set(ids)

    policies = unique(p.policies, "정책")
    confirmed = {x.id for x in p.policies if x.status == "confirmed" and x.origin != "inference"}
    reqs = {x["id"] for x in snapshot["requirements"]}
    feats = {x["id"] for x in snapshot["features"]}
    screens = {x["id"] for x in snapshot["screens"]}
    blocks = {b["id"]: (s["id"], b) for s in snapshot["screens"] for b in s["blocks"]}
    sim = p.simulation
    for control in sim.fixture_controls:
        if control.screen_id not in screens or control.id in blocks:
            issue("simulation", "모의 검수 도구의 화면 연결을 확인해 주세요.")
        else:
            blocks[control.id] = (control.screen_id, control.model_dump())
    fields = unique(sim.fields, "가상 필드")
    field_map = {f.id: f for f in sim.fields}
    tables = unique(sim.tables, "가상 표")
    table_map = {t.id: t for t in sim.tables}
    actions = unique(sim.actions, "동작")
    scenarios = unique(p.scenarios, "시나리오")
    artifact_ids = {x["id"] for group in [snapshot["prd"]["sections"], snapshot["requirements"], snapshot["features"], snapshot["flow"]["nodes"], snapshot["flow"]["edges"], snapshot["screens"]] for x in group} | set(blocks)
    source = snapshot.get("source_context") or {}
    implementation = snapshot.get("implementation") or {}
    extra = (snapshot.get("implementation_evidence") or {}).get("evidence", [])
    artifact_ids |= {x["id"] for x in source.get("evidence", []) + extra + implementation.get("tasks", []) + implementation.get("acceptance", [])} | {"source-implementation"}
    if policies & scenarios or (policies | scenarios) & artifact_ids:
        issue("planning", "정책·시나리오 ID는 다른 산출물 ID와 중복될 수 없습니다.")

    def refs(target, values, valid):
        if not set(values) <= valid:
            issue(target, "연결된 정책·기능·화면·가상 데이터가 없습니다. 관련 시안을 재생성해 주세요.")

    def value_ok(field, value, *, stored=False):
        if value is None:
            return True
        if field.type == "number":
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        if field.type == "boolean":
            return isinstance(value, bool)
        return isinstance(value, str) and (not field.options or value in field.options or stored and field.type == "select")

    def assignments(target, values):
        refs(target, [v.field_id for v in values], fields)
        for v in values:
            if v.field_id in field_map and not value_ok(field_map[v.field_id], v.value):
                issue(target, "가상 필드 값의 형식이 맞지 않습니다.")

    def conditions(target, group):
        for c in group.conditions:
            refs(target, [c.field_id] + ([c.other_field_id] if c.other_field_id else []), fields)
            if c.op in {"lt", "lte", "gt", "gte"}:
                operands = [field_map[x] for x in [c.field_id, c.other_field_id] if x in field_map]
                if any(f.type != "number" for f in operands) or (not c.other_field_id and (not isinstance(c.value, (int, float)) or isinstance(c.value, bool))):
                    issue(target, "숫자 비교에는 숫자 필드와 값이 필요합니다.")

    def rows(target, table, values):
        for row in values:
            if len(row) != len(table.field_ids) or any(f in field_map and not value_ok(field_map[f], v, stored=True) for f, v in zip(table.field_ids, row)):
                issue(target, "가상 표의 열 또는 값 형식이 맞지 않습니다.")

    pages = evidence_pages(snapshot.get("document_sources") or [])
    for policy in p.policies:
        if p.version == "planning.v2" and policy.status == "confirmed":
            expected = {"user": "message", "user_document": "document", "existing_code": "code"}.get(policy.origin)
            if any(e.kind != expected for e in policy.evidence):
                issue(policy.id, "확정 정책의 출처 종류가 일치하지 않습니다.")
        for e in policy.evidence:
            if e.kind == "document":
                page = pages.get(e.id)
                if not page or not e.quote.strip() or e.quote not in page_text(page) or (policy.status == "confirmed" and page["uncertainties"]):
                    issue(policy.id, "문서의 쪽수·인용·판독 상태를 확인해 주세요.")
        for replaced in policy.replaces:
            if any(x.id == replaced and x.status != "superseded" for x in p.policies):
                issue(policy.id, "대체된 이전 정책은 적용 중 상태로 남길 수 없습니다.")
        refs(policy.id, policy.replaces, policies)
        if policy.status == "confirmed" and (policy.origin == "inference" or not policy.evidence):
            issue(policy.id, "확정 정책의 근거를 확인해 주세요.")
        if policy.status == "unresolved":
            issue(policy.id, policy.statement + " (확인 필요)", "warning")
    if p.gaps:
        issue("planning", "확인 필요: " + "; ".join(p.gaps), "warning")
    traced = set()
    for trace in p.traces:
        refs(trace.policy_id, [trace.policy_id], policies)
        refs(trace.policy_id, trace.requirement_ids, reqs)
        refs(trace.policy_id, trace.feature_ids, feats)
        refs(trace.policy_id, trace.screen_ids, screens)
        if trace.requirement_ids or trace.feature_ids:
            traced.add(trace.policy_id)
    for missing in confirmed - traced:
        issue(missing, "확정 정책이 요구사항·기능에 연결되지 않았습니다.")
    for f in sim.fields:
        if not value_ok(f, f.initial) or (f.minimum is not None and f.maximum is not None and f.minimum > f.maximum):
            issue(f.id, "가상 필드의 초기값·범위를 확인해 주세요.")
        if f.type == "role" and not set(f.options) <= set(snapshot["prd"]["roles"]):
            issue(f.id, "가상 역할은 기획에 정의된 담당자여야 합니다.")
        if f.type in {"select", "role"} and not f.options:
            issue(f.id, "선택 필드에 선택지가 필요합니다.")
    bound = [b.block_id for b in sim.inputs] + [t.block_id for t in sim.tables] + [a.block_id for a in sim.actions]
    if len(bound) != len(set(bound)):
        issue("simulation", "한 화면 요소에 여러 모의 동작이 연결되었습니다.")
    for binding in sim.inputs:
        refs(binding.block_id, [binding.block_id], set(blocks))
        refs(binding.block_id, [binding.field_id], fields)
        if binding.block_id in blocks and blocks[binding.block_id][1]["type"] != "input":
            issue(binding.block_id, "입력 연결에는 입력 요소가 필요합니다.")
    for table in sim.tables:
        refs(table.id, [table.block_id], set(blocks))
        refs(table.id, table.field_ids, fields)
        refs(table.id, table.policy_ids, confirmed)
        if table.select_when.conditions and not table.policy_ids:
            issue(table.id, "행 선택 제한에 확정 정책 연결이 필요합니다.")
        conditions(table.id, table.select_when)
        rows(table.id, table, table.rows)
        if table.block_id in blocks:
            b = blocks[table.block_id][1]
            if b["type"] != "table" or len(b.get("columns", [])) != len(table.field_ids):
                issue(table.id, "가상 표와 화면 표의 열이 일치하지 않습니다.")
    for a in sim.actions:
        refs(a.id, [a.block_id], set(blocks))
        refs(a.id, a.policy_ids, confirmed if a.status == "ready" else policies)
        if a.status != "ready" and not a.reason.strip():
            issue(a.id, "확인 필요·미지원 동작에 사유가 필요합니다.")
        if a.status == "ready" and not a.policy_ids:
            issue(a.id, "실행 동작에 확정 정책 연결이 필요합니다.")
        if a.block_id in blocks and blocks[a.block_id][1]["type"] not in {"button", "navigation"}:
            issue(a.id, "동작은 버튼·탐색 요소에 연결해 주세요.")
        conditions(a.id, a.enabled_when)
        for guard in a.guards:
            conditions(a.id, guard.when)
        assignments(a.id, a.assignments)
        if a.target_screen_id:
            refs(a.id, [a.target_screen_id], screens)
        if a.kind in {"create", "update"}:
            refs(a.id, [a.table_id], tables)
        if a.kind == "update" and (not a.key_field_id or a.table_id in table_map and a.key_field_id not in table_map[a.table_id].field_ids):
            issue(a.id, "상태 변경에 행 식별 필드가 필요합니다.")
    covered = set()
    for case in p.scenarios:
        refs(case.id, case.policy_ids, confirmed if case.status == "ready" else policies)
        if case.status != "ready" and (not case.reason.strip() or case.steps or case.initial or case.tables):
            issue(case.id, "확인 필요·미지원 사례는 사유만 안내하고 가상 조작을 정의하지 않아야 합니다.")
        refs(case.id, case.feature_ids, feats)
        covered.update(case.feature_ids)
        # A case that is not ready never runs, so it may name no start screen (e.g. a screen the plan does not have).
        start = [case.start_screen_id] if case.status == "ready" or case.start_screen_id else []
        refs(case.id, start + ([case.expected_screen_id] if case.expected_screen_id else []), screens)
        assignments(case.id, case.initial)
        conditions(case.id, case.expected)
        if case.status == "ready" and not case.expected.conditions and not case.expected_screen_id and not case.expected_message and not case.expected_tables:
            issue(case.id, "검수 시나리오에 관찰 가능한 기대 결과가 필요합니다.")
        for seed in case.tables + case.expected_tables:
            refs(case.id, [seed.table_id], tables)
            if seed.table_id in table_map:
                rows(case.id, table_map[seed.table_id], seed.rows)
        for step in case.steps:
            refs(case.id, [step.target_id], fields if step.kind == "set" else actions if step.kind == "click" else tables)
            if step.kind == "set" and step.target_id in field_map and not value_ok(field_map[step.target_id], step.value):
                issue(case.id, "시나리오 입력값 형식이 맞지 않습니다.")
    for missing in feats - covered:
        issue(missing, MISSING_SCENARIO)
    return issues


def public_planning(raw):
    """Share only authored specification and synthetic fixtures, never provenance."""
    result = copy.deepcopy(raw)
    for policy in result["policies"]:
        policy["evidence"] = []
    return result
