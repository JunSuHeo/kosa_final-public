import { test } from "node:test";
import assert from "node:assert/strict";
import {
  initialState,
  runAction,
  selectRow,
  expectationMatches,
  matches,
} from "../src/simulation.ts";
import type { Planning, Conditions, Scenario } from "../src/simulation.ts";
const all: Conditions = { mode: "all", conditions: [] };
const rule = (
  id: string,
  op: "eq" | "lte",
  value: string | number,
): Conditions => ({
  mode: "all",
  conditions: [{ field_id: id, op, value, other_field_id: null, choices: [] }],
});
const p: Planning = {
  version: "planning.v1",
  policies: [
    {
      id: "policy-1",
      statement: "단종 선택 불가, 수량 10개 제한",
      status: "confirmed",
      origin: "user",
      evidence: [],
      replaces: [],
    },
  ],
  gaps: [],
  traces: [],
  scenarios: [],
  simulation: {
    fields: [
      {
        id: "item",
        label: "상품",
        type: "text",
        initial: "A",
        options: [],
        required: true,
        minimum: null,
        maximum: null,
      },
      {
        id: "status",
        label: "상태",
        type: "text",
        initial: "정상",
        options: [],
        required: true,
        minimum: null,
        maximum: null,
      },
      {
        id: "qty",
        label: "수량",
        type: "number",
        initial: 1,
        options: [],
        required: true,
        minimum: 1,
        maximum: 10,
      },
    ],
    inputs: [{ block_id: "input-qty", field_id: "qty" }],
    tables: [
      {
        id: "items",
        block_id: "table-items",
        field_ids: ["item", "status", "qty"],
        rows: [
          ["A", "정상", 1],
          ["B", "단종", 1],
        ],
        select_when: rule("status", "eq", "정상"),
        selection_message: "단종 상품은 선택 불가",
        policy_ids: ["policy-1"],
      },
    ],
    actions: [
      {
        id: "register",
        block_id: "button-register",
        kind: "create",
        policy_ids: ["policy-1"],
        status: "ready",
        reason: "",
        guards: [{ when: rule("qty", "lte", 10), message: "수량 초과" }],
        enabled_when: all,
        table_id: "items",
        key_field_id: null,
        assignments: [],
        target_screen_id: "screen-result",
        message: "등록 완료",
      },
    ],
  },
};
test("quantity limits, create, navigate and reset stay local", () => {
  const initial = initialState(p, "screen-form");
  const failed = runAction(
    p,
    { ...initial, values: { ...initial.values, qty: 11 } },
    p.simulation.actions[0],
    ["qty"],
  );
  assert.match(failed.message, /허용 범위/);
  assert.equal(failed.tables.items.length, 2);
  const done = runAction(p, initial, p.simulation.actions[0], ["qty"]);
  assert.equal(done.tables.items.length, 3);
  assert.equal(done.screen, "screen-result");
  assert.equal(initial.tables.items.length, 2);
  assert.equal(initialState(p, "screen-form").tables.items.length, 2);
});
test("discontinued selection fails and normal selection copies fields", () => {
  const initial = initialState(p, "screen-form");
  const rejected = selectRow(p, initial, p.simulation.tables[0], [
    "B",
    "단종",
    1,
  ]);
  assert.equal(rejected.values.item, "A");
  assert.match(rejected.message, /선택 불가/);
  assert.equal(
    selectRow(p, initial, p.simulation.tables[0], ["C", "정상", 2]).values.item,
    "C",
  );
});
test("update only modifies selected row, unresolved policy cannot execute", () => {
  const initial = initialState(p, "screen-form");
  const update = {
    ...p.simulation.actions[0],
    kind: "update" as const,
    key_field_id: "item",
    assignments: [{ field_id: "status", value: "승인" }],
  };
  assert.equal(runAction(p, initial, update, []).tables.items[0][1], "승인");
  const unresolved = structuredClone(p);
  unresolved.policies[0].status = "unresolved";
  assert.match(runAction(unresolved, initial, update, []).message, /확인 필요/);
  assert.equal(initial.tables.items[0][1], "정상");
});
test("expectations require interaction, missing operands fail closed", () => {
  const state = initialState(p, "screen-form");
  const scenario = {
    expected: all,
    expected_screen_id: "screen-form",
    expected_message: null,
  } as Scenario;
  assert.equal(expectationMatches(scenario, state), false);
  assert.equal(
    expectationMatches(scenario, { ...state, interactions: 1 }),
    true,
  );
  assert.equal(matches(rule("missing", "eq", ""), state.values), false);
});
test("guards and required fields reject before changing records", () => {
  const state = initialState(p, "screen-form");
  const empty = runAction(
    p,
    { ...state, values: { ...state.values, qty: null } },
    p.simulation.actions[0],
    ["qty"],
  );
  assert.match(empty.message, /입력/);
  const guarded = {
    ...p.simulation.actions[0],
    guards: [{ when: rule("status", "eq", "승인"), message: "승인 필요" }],
  };
  const failed = runAction(p, state, guarded, ["qty"]);
  assert.equal(failed.message, "승인 필요");
  assert.equal(failed.tables.items.length, 2);
  assert.equal(
    runAction(
      p,
      state,
      { ...guarded, status: "unsupported", reason: "외부 연계" },
      [],
    ).message,
    "모의 실행 미지원: 외부 연계",
  );
});
test("table expectations check the visible rows, not only field state", () => {
  const state = initialState(p, "screen-form");
  const scenario = {
    expected: all,
    expected_screen_id: null,
    expected_message: null,
    expected_tables: [{ table_id: "items", rows: [] }],
  } as unknown as Scenario;
  assert.equal(
    expectationMatches(scenario, { ...state, interactions: 1 }),
    false,
  );
  assert.equal(
    expectationMatches(scenario, {
      ...state,
      tables: { items: [] },
      interactions: 1,
    }),
    true,
  );
  assert.equal(
    expectationMatches(
      { ...scenario, status: "needs_confirmation" },
      { ...state, tables: { items: [] }, interactions: 1 },
    ),
    false,
  );
});
