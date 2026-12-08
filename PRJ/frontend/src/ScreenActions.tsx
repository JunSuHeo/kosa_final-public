import type { ScreenAction } from "./types";

export function ScreenActions({ actions, detailed = false, collapsible = false }: { actions?: ScreenAction[]; detailed?: boolean; collapsible?: boolean }) {
  if (!actions?.length) return null;
  const title = `화면 시안 후속 조치 · ${actions.length}건`;
  const list = <ul>{actions.map(item => <li key={item.id}>
      <strong>{item.screen} · {item.kind === "fix" ? "IT 수정 필요" : "IT 확인 필요"}</strong>
      <p>{item.rule}</p><p>{item.summary}</p>
      {detailed && <><p>조치 · {item.action}</p><p>확인 방법 · {item.procedure}</p></>}
    </li>)}</ul>;
  if (collapsible) return <details className="review-changed"><summary>{title}</summary>{list}</details>;
  return <section className="review-changed"><h4>{title}</h4>{list}</section>;
}
