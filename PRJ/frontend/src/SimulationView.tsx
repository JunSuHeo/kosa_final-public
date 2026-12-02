import { useState } from "react";
import type { Snapshot } from "./types";
import {
  expectationMatches,
  initialState,
  matches,
  runAction,
  selectRow,
} from "./simulation";
import type { Planning, Scalar } from "./simulation";

export default function SimulationView({
  snapshot,
  onClose,
  onRequest,
}: {
  snapshot: Snapshot;
  onClose: () => void;
  onRequest?: (text: string, screenId: string) => Promise<boolean>;
}) {
  const p = snapshot.planning;
  if (!p) return <p>이 시안에는 모의 실행 정의가 없습니다.</p>;
  const blocks = new Map(
    snapshot.screens.flatMap((s) => s.blocks.map((b) => [b.id, b] as const)),
  );
  const fields = new Set(p.simulation.fields.map((f) => f.id));
  const valid =
    p.simulation.inputs.every(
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
  if (!valid)
    return (
      <div className="simulation-view">
        <button onClick={onClose}>미리보기로 돌아가기</button>
        <p role="alert">
          시안 연결이 변경되었습니다. 관련 시안을 재생성한 뒤 모의 테스트를
          진행해 주세요.
        </p>
      </div>
    );
  return (
    <Experience
      snapshot={snapshot}
      planning={p}
      onClose={onClose}
      onRequest={onRequest}
    />
  );
}
function Experience({
  snapshot,
  planning: p,
  onClose,
  onRequest,
}: {
  snapshot: Snapshot;
  planning: Planning;
  onClose: () => void;
  onRequest?: (text: string, screenId: string) => Promise<boolean>;
}) {
  const [state, setState] = useState(() =>
    initialState(p, snapshot.screens[0]?.id || ""),
  );
  const [caseId, setCaseId] = useState("");
  const [feedback, setFeedback] = useState("");
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const scenario = p.scenarios.find((c) => c.id === caseId);
  const screen = snapshot.screens.find((s) => s.id === state.screen);
  const setValue = (id: string, value: Scalar) =>
    setState((s) => ({
      ...s,
      values: { ...s.values, [id]: value },
      interactions: s.interactions + 1,
      message: "",
    }));
  const reset = (id = caseId) => {
    setCaseId(id);
    setState(
      initialState(
        p,
        snapshot.screens[0]?.id || "",
        p.scenarios.find((c) => c.id === id),
      ),
    );
    setSent(false);
  };
  return (
    <div className="simulation-view">
      <div className="simulation-toolbar">
        <button className="secondary small" onClick={onClose}>
          미리보기
        </button>
        <strong>모의 테스트</strong>
        <button className="secondary small" onClick={() => reset()}>
          초기화
        </button>
      </div>
      <p className="simulation-notice">
        가상 데이터로 업무 동작을 체험합니다. 실제 시스템의 실행·검증 결과가
        아닙니다.
      </p>
      <div className="simulation-controls">
        <label>
          추천 시나리오
          <select value={caseId} onChange={(e) => reset(e.target.value)}>
            <option value="">자유 체험</option>
            {p.scenarios.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </select>
        </label>
        <label>
          화면
          <select
            value={state.screen}
            onChange={(e) =>
              setState((s) => ({
                ...s,
                screen: e.target.value,
                message: "",
                interactions: s.interactions + 1,
              }))
            }
          >
            {snapshot.screens.map((s) => (
              <option key={s.id} value={s.id}>
                {s.title}
              </option>
            ))}
          </select>
        </label>
        {p.simulation.fields
          .filter((f) => f.type === "role")
          .map((f) => (
            <label key={f.id}>
              가상 역할 ({f.label})
              <select
                value={String(state.values[f.id] ?? "")}
                onChange={(e) => setValue(f.id, e.target.value)}
              >
                {f.options.map((v) => (
                  <option key={v}>{v}</option>
                ))}
              </select>
            </label>
          ))}
      </div>
      {scenario && (
        <details open className="simulation-case">
          <summary>{scenario.title}</summary>
          {(
            [
              ["given", "전제"],
              ["when", "행동"],
              ["then", "기대 결과"],
            ] as const
          ).map(([key, label]) => (
            <div key={key}>
              <strong>{label}</strong>
              <ul>
                {scenario[key].map((s, i) => (
                  <li key={i}>{s}</li>
                ))}
              </ul>
            </div>
          ))}
          {scenario.steps.length > 0 && (
            <ol aria-label="권장 조작 순서">
              {scenario.steps.map((step, i) => (
                <li key={i}>
                  {step.kind === "set"
                    ? `${p.simulation.fields.find((f) => f.id === step.target_id)?.label || step.target_id}: ${String(step.value ?? "")}`
                    : step.kind === "click"
                      ? `버튼: ${snapshot.screens.flatMap((s) => s.blocks).find((b) => b.id === p.simulation.actions.find((a) => a.id === step.target_id)?.block_id)?.label || "연결된 동작"}`
                      : `표의 ${step.row_index + 1}번째 행 선택`}
                </li>
              ))}
            </ol>
          )}
          <p role="status">
            {scenario.status && scenario.status !== "ready"
              ? `${scenario.status === "unsupported" ? "모의 실행 미지원" : "확인 필요"}: ${scenario.reason}`
              : !state.interactions
                ? "시안에서 직접 조작해 확인해 주세요."
                : expectationMatches(scenario, state)
                  ? "정의된 기대 결과와 일치"
                  : "정의된 기대 결과와 아직 일치하지 않습니다."}
          </p>
        </details>
      )}
      <div className="simulation-page" aria-label="모의 테스트 화면">
        <h2>{screen?.title}</h2>
        {screen?.blocks.map((block) => {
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
                ) : (
                  <input
                    type={field.type === "number" ? "number" : "text"}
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
                        <th key={i}>{v}</th>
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
                                setState((s) => selectRow(p, s, table, row))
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
                  onClick={() =>
                    setState((s) =>
                      runAction(
                        p,
                        s,
                        action,
                        p.simulation.inputs
                          .filter((b) =>
                            screen.blocks.some((x) => x.id === b.block_id),
                          )
                          .map((b) => b.field_id),
                      ),
                    )
                  }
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
          if (block.type === "heading")
            return <h3 key={block.id}>{block.label}</h3>;
          if (["input", "button", "navigation", "table"].includes(block.type))
            return (
              <div key={block.id}>
                <strong>{block.label}</strong>
                <p>모의 실행 미지원 — 이 요소의 동작 정의가 없습니다.</p>
              </div>
            );
          return (
            <div key={block.id}>
              <strong>{block.label}</strong>
              <p>{block.content}</p>
            </div>
          );
        })}
      </div>
      <p className="simulation-result" role="status" aria-live="polite">
        {state.message || "입력하거나 버튼을 눌러 동작을 확인하세요."}
      </p>
      {p.policies.some((x) => x.status === "unresolved") && (
        <details>
          <summary>확인 필요한 정책</summary>
          <ul>
            {p.policies
              .filter((x) => x.status === "unresolved")
              .map((x) => (
                <li key={x.id}>{x.statement}</li>
              ))}
          </ul>
        </details>
      )}
      {onRequest && (
        <form
          className="simulation-feedback"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!feedback.trim() || !screen) return;
            setSending(true);
            try {
              const ok = await onRequest(
                `[시안 수정 요청]\n화면: ${screen.title} (${screen.id})\n시나리오: ${scenario ? `${scenario.title} (${scenario.id})` : "자유 체험"}\n정책: ${scenario?.policy_ids.join(", ") || "화면 관련 정책"}\n관찰한 안내: ${state.message || "없음"}\n요청: ${feedback}`,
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
      )}
    </div>
  );
}
