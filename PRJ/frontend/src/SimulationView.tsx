import { useState } from "react";
import type { Block, Screen, Snapshot } from "./types";
import { initialState, matches, runAction, selectRow } from "./simulation";
import type { Planning, Scalar } from "./simulation";

function bindingsMatch(snapshot: Snapshot, p: Planning): boolean {
  const screens = snapshot.screens.map(screen => ({
    ...screen,
    blocks: [...screen.blocks, ...(p.simulation.fixture_controls ?? []).filter(c => c.screen_id === screen.id)
      .map(c => ({...c, content: "", target_screen_id: null, rows: []}))],
  }));
  const blocks = new Map(
    screens.flatMap((s) => s.blocks.map((b) => [b.id, b] as const)),
  );
  const fields = new Set(p.simulation.fields.map((f) => f.id));
  return p.simulation.inputs.every(
      (b) => blocks.get(b.block_id)?.type === "input" && fields.has(b.field_id),
    ) &&
    p.simulation.tables.every(
      (t) =>
        blocks.get(t.block_id)?.type === "table" &&
        blocks.get(t.block_id)?.columns?.length === t.field_ids.length &&
        t.field_ids.every((f) => fields.has(f)) &&
        t.rows.every((r) => r.length === t.field_ids.length),
    ) &&
    p.simulation.actions.every(
      (a) =>
        ["button", "navigation"].includes(blocks.get(a.block_id)?.type || "") &&
        (!a.target_screen_id ||
          snapshot.screens.some((s) => s.id === a.target_screen_id)),
    );
}

export function useWireInteraction(snapshot: Snapshot, screen: Screen | undefined, onNavigate: (id: string) => void) {
  const p = snapshot.planning;
  const [state, setState] = useState(() => p && initialState(p, ""));
  const setValue = (id: string, value: Scalar) =>
    setState((s) => s && ({
      ...s,
      values: { ...s.values, [id]: value },
      interactions: s.interactions + 1,
      message: "",
    }));
  const valid = !!p && bindingsMatch(snapshot, p);
  const renderBlock = (block: Block) => {
    if (!valid || !state || !screen) return null;
    const binding = p.simulation.inputs.find(
      (b) => b.block_id === block.id,
    );
    const field =
      binding &&
      p.simulation.fields.find((f) => f.id === binding.field_id);
    const action = p.simulation.actions.find(
      (a) => a.block_id === block.id,
    );
    const table = p.simulation.tables.find(
      (t) => t.block_id === block.id,
    );
    if (field)
      return (
        <label key={block.id} className="simulation-field">
          {block.label}
          {field.required && " *"}
          {field.type === "select" || field.type === "role" ? (
            <select
              value={String(state.values[field.id] ?? "")}
              onChange={(e) => setValue(field.id, e.target.value)}
            >
              <option value="">선택해 주세요</option>
              {field.type === "select" && typeof state.values[field.id] === "string" &&
                state.values[field.id] !== "" && !field.options.includes(String(state.values[field.id])) &&
                <option disabled value={String(state.values[field.id])}>{String(state.values[field.id])} (기존 값)</option>}
              {field.options.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          ) : field.type === "boolean" ? (
            <input
              type="checkbox"
              checked={state.values[field.id] === true}
              onChange={(e) => setValue(field.id, e.target.checked)}
            />
          ) : block.presentation?.control === "textarea" ? (
            <textarea value={String(state.values[field.id] ?? "")} onChange={(e) => setValue(field.id, e.target.value)} />
          ) : (
            <input
              type={field.type === "number" ? "number" : block.presentation?.control === "date" ? "date" : "text"}
              value={String(state.values[field.id] ?? "")}
              min={field.minimum ?? undefined}
              max={field.maximum ?? undefined}
              onChange={(e) =>
                setValue(
                  field.id,
                  field.type === "number"
                    ? e.target.value === ""
                      ? null
                      : Number(e.target.value)
                    : e.target.value,
                )
              }
            />
          )}
        </label>
      );
    if (table)
      return (
        <div key={block.id} className="wire-table-scroll">
          <h3>{block.label}</h3>
          <table>
            <thead>
              <tr>
                {block.columns?.map((v, i) => (
                  <th key={i} style={block.column_widths?.[i] ? { minWidth: block.column_widths[i], width: block.column_widths[i] } : undefined}>{v}</th>
                ))}
                <th>선택</th>
              </tr>
            </thead>
            <tbody>
              {state.tables[table.id]?.map((row, i) => {
                const values = {
                  ...state.values,
                  ...Object.fromEntries(
                    table.field_ids.map((id, j) => [id, row[j]]),
                  ),
                };
                const enabled = matches(table.select_when, values);
                return (
                  <tr key={i}>
                    {row.map((v, j) => (
                      <td key={j}>{String(v ?? "")}</td>
                    ))}
                    <td>
                      <button
                        disabled={!enabled}
                        onClick={() =>
                          setState((s) => s && selectRow(p, s, table, row))
                        }
                      >
                        {enabled ? "선택" : "선택 불가"}
                      </button>
                      {!enabled && (
                        <small>{table.selection_message}</small>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      );
    if (action) {
      const enabled =
        action.status === "ready" &&
        matches(action.enabled_when, state.values);
      return (
        <div key={block.id} className="simulation-action">
          <button
            className="primary"
            disabled={!enabled}
            onClick={() => {
              const fields = p.simulation.inputs
                .filter(binding => screen.blocks.some(item => item.id === binding.block_id))
                .map(binding => binding.field_id);
              const next = runAction(p, { ...state, screen: screen.id }, action, fields);
              setState(next);
              if (next.screen !== screen.id) onNavigate(next.screen);
            }}
          >
            {block.label}
          </button>
          {!enabled && (
            <small>
              {action.status === "unsupported"
                ? "모의 실행 미지원: "
                : action.status === "needs_confirmation"
                  ? "확인 필요: "
                  : "실행 조건: "}
              {action.reason || "현재 조건에서 사용할 수 없습니다."}
            </small>
          )}
        </div>
      );
    }
    return null;
  };
  return { renderBlock, message: valid ? state?.message : "시안 연결이 변경되어 일부 동작을 확인할 수 없습니다." };
}

export function WireFeedback({ screen, message, onRequest }: {
  screen: Screen;
  message?: string;
  onRequest: (text: string, screenId: string) => Promise<boolean>;
}) {
  const [feedback, setFeedback] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <form
      className="simulation-feedback"
      onSubmit={async (e) => {
        e.preventDefault();
        if (!feedback.trim()) return;
        setSending(true);
        try {
          const ok = await onRequest(
            `[시안 수정 요청]\n화면: ${screen.title}\n관찰한 안내: ${message || "없음"}\n요청: ${feedback}`,
            screen.id,
          );
          if (ok) {
            setFeedback("");
            setSent(true);
          }
        } finally {
          setSending(false);
        }
      }}
    >
      <label>
        바꾸고 싶은 동작
        <textarea
          value={feedback}
          maxLength={4000}
          onChange={(e) => {
            setFeedback(e.target.value);
            setSent(false);
          }}
        />
      </label>
      <button className="secondary" disabled={sending || !feedback.trim()}>
        이 동작 수정 요청
      </button>
      {sent && <p role="status">수정 요청을 대화에 전달했습니다.</p>}
    </form>
  );
}
