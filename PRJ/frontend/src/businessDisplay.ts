import type { Snapshot } from "./types";

export function businessNames(snapshot: Snapshot): Record<string, string> {
  return Object.fromEntries([
    ...[...snapshot.prd.sections, ...snapshot.requirements, ...snapshot.features,
      ...snapshot.flow.nodes, ...snapshot.screens, ...(snapshot.planning?.scenarios ?? [])]
      .map(item => [item.id, item.title]),
    ...snapshot.screens.flatMap(screen => screen.blocks.map(block => [block.id, block.label])),
    ...(snapshot.planning?.policies ?? []).map(policy => [policy.id, policy.statement]),
  ]);
}

export function businessText(text: string, names: Record<string, string>) {
  return text.replace(/[A-Za-z0-9_][A-Za-z0-9_-]*/g, token => {
    if (/[0-9_-]/.test(token) && Object.hasOwn(names, token)) return names[token] || "관련 항목";
    if (/^(?:policy|screen|feature|req(?:uirement)?|scenario|block|evidence|ev)[-_][0-9][a-z0-9_-]*$/i.test(token)) {
      if (/^policy[-_]/i.test(token)) return "관련 업무 기준";
      if (/^screen[-_]/i.test(token)) return "관련 화면";
      return "관련 항목";
    }
    if (/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(token)) return "관련 항목";
    return token;
  });
}


export function validationText(text: string, names: Record<string, string>) {
  const labels: Record<string, string> = {
    native_changes: "시안 변경 사항",
    required: "필수 입력 여부",
    policy_ids: "검수에 연결된 업무 기준",
    target_screen_id: "이동할 화면",
    feature_ids: "관련 기능",
    screen_ids: "관련 화면",
    null: "설정 없음",
  };
  return businessText(text.replace(/\b(?:native_changes|required|policy_ids|target_screen_id|feature_ids|screen_ids|null)\b/g,
    token => labels[token]), names);
}
