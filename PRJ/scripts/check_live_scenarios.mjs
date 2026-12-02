// Execute model-authored scenarios using the same bounded interpreter as the UI.
// This measures internal consistency, not independent business correctness.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { initialState, runAction, selectRow, matches, expectationMatches } from '../frontend/src/simulation.ts';

const directory = process.argv[2];
if (!directory) throw new Error('Pass the isolated live evidence directory');
const results = [];
for (const file of readdirSync(directory).filter(f => /-(generate|resolved_generation|revise)\.json$/.test(f))) {
  const bundle = JSON.parse(readFileSync(join(directory, file), 'utf8'));
  const snapshot = bundle.proposal?.candidate;
  const p = snapshot?.planning;
  if (!p) { results.push({ file, status: 'unavailable' }); continue; }
  for (const scenario of p.scenarios) {
    const row = { file, scenario: scenario.id, title: scenario.title, status: scenario.status, passed: false, observations: [] };
    results.push(row);
    if (scenario.status !== 'ready') continue;
    let state = initialState(p, snapshot.screens[0]?.id || '', scenario);
    try {
      for (const step of scenario.steps) {
        if (step.kind === 'set') {
          const binding = p.simulation.inputs.find(b => b.field_id === step.target_id);
          const field = p.simulation.fields.find(f => f.id === step.target_id);
          const screen = snapshot.screens.find(s => s.id === state.screen);
          if (field?.type !== 'role' && !screen?.blocks.some(b => b.id === binding?.block_id))
            throw new Error('Scenario sets a field with no visible input on this screen');
          state = { ...state, values: { ...state.values, [step.target_id]: step.value }, interactions: state.interactions + 1, message: '' };
        } else if (step.kind === 'select') {
          const table = p.simulation.tables.find(t => t.id === step.target_id);
          const source = state.tables[table?.id]?.[step.row_index];
          const screen = snapshot.screens.find(s => s.id === state.screen);
          if (!table || !source || !screen?.blocks.some(b => b.id === table.block_id)) throw new Error('Scenario selects an unavailable row');
          const values = { ...state.values, ...Object.fromEntries(table.field_ids.map((f, i) => [f, source[i]])) };
          if (!matches(table.select_when, values)) throw new Error('Scenario attempts a disabled selection');
          state = selectRow(p, state, table, source);
        } else {
          const action = p.simulation.actions.find(a => a.id === step.target_id);
          const screen = snapshot.screens.find(s => s.id === state.screen);
          if (!action || !screen?.blocks.some(b => b.id === action.block_id)) throw new Error('Scenario clicks an action on another screen');
          if (action.status !== 'ready' || !matches(action.enabled_when, state.values)) throw new Error('Scenario clicks a disabled action');
          const fields = p.simulation.inputs.filter(b => screen.blocks.some(x => x.id === b.block_id)).map(b => b.field_id);
          state = runAction(p, state, action, fields);
        }
        row.observations.push({ screen: state.screen, message: state.message });
      }
      row.passed = expectationMatches(scenario, state);
      if (!row.passed) row.error = 'Final state does not match model-authored expectation';
    } catch (error) { row.error = error.message; }
  }
}
writeFileSync(join(directory, 'scenario-results.json'), JSON.stringify(results, null, 2));
console.log(JSON.stringify({ scenarios: results.filter(x => x.scenario).length, passed: results.filter(x => x.passed).length, failed: results.filter(x => x.status === 'ready' && !x.passed).length, needs_confirmation: results.filter(x => x.status === 'needs_confirmation').length, unsupported: results.filter(x => x.status === 'unsupported').length, unavailable_artifacts: results.filter(x => x.status === 'unavailable').length }));
