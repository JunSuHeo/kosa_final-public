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


const plannerDiagnostics = new Map([
  ["모델 응답이 완료되지 않았습니다.", "AI가 답변을 끝까지 작성하지 못했어요. 잠시 후 다시 시도해 주세요."],
  ["모델이 구조화된 결과를 반환하지 않았습니다.", "AI가 작성한 내용을 화면에 표시하지 못했어요. 다시 시도해 주세요."],
  ["모델 결과가 지정된 응답 형식과 일치하지 않습니다.", "AI가 작성한 내용을 화면에 표시하지 못했어요. 다시 시도해 주세요."],
  ["생성 결과를 검증하지 못했습니다. 다시 시도해 주세요.", "작성한 내용을 확인하는 중 문제가 생겼어요. 다시 시도해 주세요."],
  ["검토 답과 수정 문장을 연결하지 못했습니다.", "저장한 답을 초안에 반영하지 못했어요. 내용을 확인한 뒤 다시 시도해 주세요."],
  ["실행 후 모델 설정이 바뀌었습니다. 새 실행을 시작해 주세요.", "작성에 쓰는 AI가 바뀌었어요. 현재 기획에서 작업을 다시 시작해 주세요."],
  ["모델 설정이 바뀌었습니다. 새 실행을 시작해 주세요.", "작성에 쓰는 AI가 바뀌었어요. 현재 기획에서 작업을 다시 시작해 주세요."],
  ["원본 화면을 확인할 수 없습니다. 업무 연결에서 검증된 원본 준비를 마친 뒤 해당 업무에서 대화를 시작해 주세요.", "업무 관리자에게 지금 쓰는 화면을 준비해 달라고 알려 주세요. 준비가 끝나면 해당 업무에서 대화를 시작할 수 있어요."],
  ["실행의 코드 기준을 확인할 수 없습니다.", "이 기획이 참고한 업무 자료를 확인하지 못했어요. 업무 관리자에게 알려 주세요."],
  ["고정된 MES 원본 UI 입력 기준이 다릅니다.", "이 기획이 참고한 업무 화면을 확인하지 못했어요. 업무 관리자에게 알려 주세요."],
  ["기준 화면 분석본을 확인할 수 없습니다.", "이 기획이 참고한 업무 화면을 확인하지 못했어요. 업무 관리자에게 알려 주세요."],
  ["상세 기획의 화면이 확인된 원본과 일치하지 않습니다. 상세 기획을 다시 시도해 주세요.", "상세 기획의 시안이 선택한 업무 화면과 달라요. 상세 기획을 다시 만들어 주세요."],
  ["이동 대상 와이어프레임이 없습니다.", "이 버튼을 누른 뒤 열릴 화면을 찾지 못했어요."],
  ["와이어프레임이 유효한 화면 노드에 연결되어야 합니다.", "업무의 어느 단계에서 이 시안이 열리는지 확인이 필요해요."],
  ["흐름 연결의 시작 또는 도착 노드가 없습니다.", "업무의 한 단계에서 다음 단계로 넘어가는 흐름이 빠져 있어요."],
  ["흐름에 시작과 종료 노드가 필요합니다.", "업무가 어디에서 시작하고 끝나는지 초안에 빠져 있어요."],
  ["시작점에서 도달할 수 없는 흐름 노드입니다.", "업무를 시작한 뒤 이 단계까지 오려면 어떤 일을 거쳐야 하는지 확인이 필요해요."],
  ["분기에는 조건을 표시한 두 개 이상의 경로가 필요합니다.", "조건마다 사용자가 다음에 무엇을 하는지 초안에 적어야 해요."],
  ["항목 ID가 중복되었습니다.", "초안에 중복된 항목이 있어요."],
  ["PRD에 정의되지 않은 사용자 역할입니다.", "이 일을 맡는 사람이 기획 내용에 빠져 있어요."],
  ["PRD·요구사항·기능·흐름·와이어프레임을 모두 작성해 주세요.", "기획 내용, 업무에 필요한 기능, 업무 흐름, 화면 시안 중 빠진 내용이 있어요."],
  ["원본 요소가 없거나 어댑터가 지원하지 않는 변경입니다.", "바꿀 버튼이나 입력란을 찾지 못했거나 요청한 변경을 시안에서 보여 줄 수 없어요."],
  ["원본 UI 변경 값이 유효하지 않습니다.", "바뀔 화면의 이름, 입력 방식, 선택지, 필수 여부 중 확인할 내용이 있어요."],
  ["기획 요소의 원본 UI 연결을 확인할 수 없습니다.", "시안의 버튼이나 입력란이 기존 화면의 어느 부분을 바꾸는지 확인할 수 없어요."],
  ["신규 시안은 검증된 참고 화면과 독립된 기획 블록이 필요합니다.", "새 화면 시안에 어떤 기존 화면을 참고했는지와 새 화면에 들어갈 내용을 적어야 해요."],
  ["그리드 변경 시안에는 원본 화면과 같은 시안의 표 연결이 필요합니다.", "기존 화면에서 어느 표가 바뀌는지 시안에 표시해야 해요."],
  ["실행할 수 없는 검수 항목에 남은 모의 조작을 정리해야 해요.", "시안 점검 목록에 직접 시험할 수 없는 동작이 있어요. 시안에서 확인할 수 없는 이유를 안내하도록 정리해야 해요."],
  ["미지원 검수의 가상 조작 제거", "시안에서 확인할 수 없는 동작을 시안 점검에서 뺐어요."],
  ["그리드 변경 시안과 모의 표 연결", "바뀐 표를 시안에서 확인할 수 있게 했어요."],
]);

export function plannerDiagnosticText(text: string) {
  if (/^모델 공급자 응답 오류 \(HTTP \d{3}\)\. 서버 키·모델·한도를 확인해 주세요\.$/.test(text)) {
    return "AI가 응답하지 않았어요. 잠시 후 다시 시도하고, 같은 문제가 계속되면 업무 관리자에게 알려 주세요.";
  }
  return plannerDiagnostics.get(text) ?? text;
}

export function plannerRequestErrorText(text: string) {
  const known = plannerDiagnosticText(text);
  if (known !== text) return known;
  const reason = text.trim();
  const technical = [
    /^Traceback \(most recent call last\):/,
    /^(?:\w+\.)*(?:[A-Za-z_]\w*)?(?:Error|Exception):/,
    /^HTTP(?:\/\d+(?:\.\d+)?)?\s+[45]\d{2}\b/i,
    /^(?:OpenAI|OpenRouter)(?: API)?\s+(?:error|오류)(?=\s|[:.]|$)/i,
    /^모델 공급자 응답 오류/,
  ];
  if (technical.some(pattern => pattern.test(reason))) {
    return "요청을 처리하는 중 문제가 생겼어요. 잠시 후 다시 시도하고, 같은 문제가 계속되면 업무 관리자에게 알려 주세요.";
  }
  return text;
}

export function validationText(text: string, names: Record<string, string>) {
  const known = plannerDiagnosticText(text);
  if (known !== text) return known;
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
