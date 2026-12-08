import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { expectationMatches, initialState, runAction, selectRow } from "../src/simulation.ts";
const p = JSON.parse(readFileSync(0, "utf8")).planning;
const c = p.scenarios.find(x => x.start_screen_id === "edit" && x.id.startsWith("sim-edit-"));
assert.ok(c);
const table = p.simulation.tables.find(t => t.id === c.steps[0].target_id);
const action = p.simulation.actions.find(a => a.id === c.steps[2].target_id);
assert.ok(table && action);
function execute(mode) {
  let state = initialState(p, "edit", c);
  for (const step of c.steps) {
    if (step.kind === "select") state = selectRow(p, state, table, state.tables[table.id][step.row_index]);
    else if (step.kind === "set") {
      const value = mode === "old" ? c.tables[0].rows[0][table.field_ids.indexOf(step.target_id)] : step.value;
      state = { ...state, values: { ...state.values, [step.target_id]: value }, interactions: state.interactions + 1 };
    } else if (step.kind === "click" && mode !== "skip") state = runAction(p, state, action, ["remark"]);
  }
  return expectationMatches(c, state);
}
assert.equal(execute("normal"), true, "save and reopen");
assert.equal(execute("skip"), false, "skipped save");
assert.equal(execute("old"), false, "unchanged value");
