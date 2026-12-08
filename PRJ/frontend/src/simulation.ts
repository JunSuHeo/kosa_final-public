/** Bounded, deterministic interpreter. It never evaluates code or calls an API. */
export type Scalar = string | number | boolean | null;
export type Condition = {
  field_id: string;
  op: "eq" | "ne" | "lt" | "lte" | "gt" | "gte" | "in" | "exists";
  value: Scalar;
  other_field_id: string | null;
  choices: Scalar[];
};
export type Conditions = { mode: "all" | "any"; conditions: Condition[] };
export type SimField = {
  id: string;
  label: string;
  type: "text" | "number" | "select" | "boolean" | "role";
  initial: Scalar;
  options: string[];
  required: boolean;
  minimum: number | null;
  maximum: number | null;
};
export type Assignment = { field_id: string; value: Scalar };
export type SimTable = {
  id: string;
  block_id: string;
  field_ids: string[];
  rows: Scalar[][];
  select_when: Conditions;
  selection_message: string;
  policy_ids: string[];
};
export type Action = {
  id: string;
  block_id: string;
  kind: "create" | "update" | "navigate" | "message";
  policy_ids: string[];
  status: "ready" | "needs_confirmation" | "unsupported";
  reason: string;
  guards: { when: Conditions; message: string }[];
  enabled_when: Conditions;
  table_id: string | null;
  key_field_id: string | null;
  assignments: Assignment[];
  target_screen_id: string | null;
  message: string;
};
export type Scenario = {
  status?: "ready" | "needs_confirmation" | "unsupported";
  reason?: string;
  id: string;
  title: string;
  policy_ids: string[];
  feature_ids: string[];
  given: string[];
  when: string[];
  then: string[];
  start_screen_id: string;
  initial: Assignment[];
  tables: { table_id: string; rows: Scalar[][] }[];
  steps: {
    kind: "set" | "click" | "select";
    target_id: string;
    value: Scalar;
    row_index: number;
  }[];
  expected_tables?: { table_id: string; rows: Scalar[][] }[];
  expected: Conditions;
  expected_screen_id: string | null;
  expected_message: string | null;
};
export type Policy = {
  id: string;
  statement: string;
  status: "confirmed" | "unresolved" | "excluded" | "superseded";
  origin: "user" | "user_document" | "existing_code" | "inference";
  evidence: { kind: "message" | "code" | "document"; id: string; quote: string }[];
  replaces: string[];
};
export type Planning = {
  version: "planning.v1" | "planning.v2";
  policies: Policy[];
  gaps: string[];
  traces: {
    policy_id: string;
    requirement_ids: string[];
    feature_ids: string[];
    screen_ids: string[];
  }[];
  scenarios: Scenario[];
  simulation: {
    fixture_controls?: {screen_id: string; id: string; type: "table" | "button"; label: string; columns: string[]}[];
    fields: SimField[];
    inputs: { block_id: string; field_id: string }[];
    tables: SimTable[];
    actions: Action[];
  };
};
export type SimState = {
  values: Record<string, Scalar>;
  tables: Record<string, Scalar[][]>;
  screen: string;
  message: string;
  interactions: number;
};

export function matches(
  group: Conditions,
  values: Record<string, Scalar>,
): boolean {
  const test = (c: Condition) => {
    if (
      !Object.hasOwn(values, c.field_id) ||
      (c.other_field_id && !Object.hasOwn(values, c.other_field_id))
    )
      return false;
    const a = values[c.field_id],
      b = c.other_field_id ? values[c.other_field_id] : c.value;
    switch (c.op) {
      case "eq":
        return a === b;
      case "ne":
        return a !== b;
      case "exists":
        return a !== null && a !== undefined && a !== "";
      case "in":
        return c.choices.includes(a);
      case "lt":
        return typeof a === "number" && typeof b === "number" && a < b;
      case "lte":
        return typeof a === "number" && typeof b === "number" && a <= b;
      case "gt":
        return typeof a === "number" && typeof b === "number" && a > b;
      case "gte":
        return typeof a === "number" && typeof b === "number" && a >= b;
      default:
        return false;
    }
  };
  return group.mode === "all"
    ? group.conditions.every(test)
    : group.mode === "any" && group.conditions.some(test);
}
export function initialState(
  p: Planning,
  screen: string,
  scenario?: Scenario,
): SimState {
  const values = Object.fromEntries(
    p.simulation.fields.map((f) => [f.id, f.initial]),
  );
  scenario?.initial.forEach((x) => {
    values[x.field_id] = x.value;
  });
  const tables = Object.fromEntries(
    p.simulation.tables.map((t) => [t.id, t.rows.map((r) => [...r])]),
  );
  scenario?.tables.forEach((t) => {
    tables[t.table_id] = t.rows.map((r) => [...r]);
  });
  return {
    values,
    tables,
    screen: scenario?.start_screen_id || screen,
    message: "",
    interactions: 0,
  };
}
export function selectRow(
  p: Planning,
  state: SimState,
  table: SimTable,
  row: Scalar[],
): SimState {
  const values = {
    ...state.values,
    ...Object.fromEntries(table.field_ids.map((id, i) => [id, row[i]])),
  };
  const confirmed = new Set(
    p.policies
      .filter((x) => x.status === "confirmed" && x.origin !== "inference")
      .map((x) => x.id),
  );
  if (
    !table.policy_ids.every((id) => confirmed.has(id)) ||
    !matches(table.select_when, values)
  )
    return {
      ...state,
      message: table.selection_message || "선택할 수 없습니다.",
      interactions: state.interactions + 1,
    };
  return {
    ...state,
    values,
    message: "행을 선택했습니다.",
    interactions: state.interactions + 1,
  };
}
export function runAction(
  p: Planning,
  state: SimState,
  action: Action,
  inputFieldIds: string[],
): SimState {
  const fail = (message: string): SimState => ({
    ...state,
    message,
    interactions: state.interactions + 1,
  });
  const confirmed = new Set(
    p.policies
      .filter((x) => x.status === "confirmed" && x.origin !== "inference")
      .map((x) => x.id),
  );
  if (
    action.status !== "ready" ||
    !action.policy_ids.length ||
    !action.policy_ids.every((id) => confirmed.has(id))
  )
    return fail(
      (action.status === "unsupported" ? "모의 실행 미지원: " : "확인 필요: ") +
        action.reason,
    );
  if (!matches(action.enabled_when, state.values))
    return fail(action.reason || "현재 조건에서는 실행할 수 없습니다.");
  if (action.kind === "create" || action.kind === "update") {
    for (const f of p.simulation.fields.filter((f) =>
      inputFieldIds.includes(f.id),
    )) {
      const v = state.values[f.id];
      if (f.required && (v === "" || v === null || v === undefined))
        return fail(`${f.label}을(를) 입력해 주세요.`);
      if (
        v !== "" &&
        v !== null &&
        f.type === "number" &&
        (typeof v !== "number" ||
          !Number.isFinite(v) ||
          (f.minimum !== null && v < f.minimum) ||
          (f.maximum !== null && v > f.maximum))
      )
        return fail(`${f.label}의 허용 범위를 확인해 주세요.`);
    }
  }
  for (const guard of action.guards)
    if (!matches(guard.when, state.values)) return fail(guard.message);
  const values = { ...state.values };
  action.assignments.forEach((x) => {
    values[x.field_id] = x.value;
  });
  const tables = { ...state.tables };
  if (action.kind === "create" || action.kind === "update") {
    const table = p.simulation.tables.find((t) => t.id === action.table_id);
    if (!table)
      return fail("연결된 가상 표가 없습니다. 시안을 재생성해 주세요.");
    const rows = tables[table.id] || [];
    const row = table.field_ids.map((id) => values[id]);
    if (action.kind === "create") tables[table.id] = [...rows, row];
    else {
      const key = table.field_ids.indexOf(action.key_field_id || "");
      const keyValue = values[action.key_field_id || ""];
      if (
        key < 0 ||
        keyValue === null ||
        keyValue === undefined ||
        keyValue === ""
      )
        return fail("변경할 행을 먼저 선택해 주세요.");
      if (rows.filter((r) => r[key] === keyValue).length > 1)
        return fail(
          "같은 식별값의 행이 여러 개입니다. 초기화하거나 행 식별 규칙을 보완해 주세요.",
        );
      const index = rows.findIndex((r) => r[key] === keyValue);
      if (index < 0) return fail("변경할 행을 먼저 선택해 주세요.");
      tables[table.id] = rows.map((r, i) => (i === index ? row : r));
    }
  }
  return {
    values,
    tables,
    screen: action.target_screen_id || state.screen,
    message: action.message,
    interactions: state.interactions + 1,
  };
}
export function expectationMatches(scenario: Scenario, state: SimState) {
  return (
    (!scenario.status || scenario.status === "ready") &&
    state.interactions > 0 &&
    matches(scenario.expected, state.values) &&
    (scenario.expected_tables || []).every(
      (t) =>
        JSON.stringify(state.tables[t.table_id]) === JSON.stringify(t.rows),
    ) &&
    (!scenario.expected_screen_id ||
      scenario.expected_screen_id === state.screen) &&
    (!scenario.expected_message || scenario.expected_message === state.message)
  );
}
