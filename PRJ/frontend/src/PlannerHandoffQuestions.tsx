import { useState } from "react";
import { api } from "./api";
import { businessText } from "./businessDisplay";
import { useSharedResource } from "./useSharedResource";

type Report = { item_names?: Record<string, string>; generation: number; execution_generation?: number;
  items?: { title: string; change_request: string; verified: boolean }[]; questions: Record<string, string> };

const ASSUMPTION = "초안 가정:";
const POLICY = "다음 업무 규칙을 확정해 주세요.";
const OPEN = /확인되지 않았|정해지지 않았|미정/;

// 백엔드 질문 문장의 머리말을 떼어 질문 종류와 답하는 방법을 함께 보여 준다.
function questionKind(key: string, question: string) {
  const policy = question.startsWith(POLICY) ? question.slice(POLICY.length).trim() : "";
  if (policy && OPEN.test(policy)) return { tag: "정해야 할 기준", text: policy,
    hint: "아직 정해지지 않은 내용이에요. 실제 업무에서 어떻게 하는지 적어 주세요.",
    placeholder: "예: 로그인한 사용자 이름을 그대로 보여 줘요." };
  if (policy) return { tag: "업무 규칙 확정", text: policy,
    hint: "이 규칙이 실제 업무와 맞는지 알려 주세요. 다르면 실제 기준을 적어 주세요.",
    placeholder: "예: 맞아요. / 아니요, 실제로는 ○○일 때 △△로 처리해요." };
  if (question.startsWith(ASSUMPTION)) return { tag: "확인이 필요한 가정", text: question.slice(ASSUMPTION.length).trim(),
    hint: "초안을 만들 때 임시로 정한 내용이에요. 실제 업무에서도 이렇게 하는지 알려 주세요.",
    placeholder: "예: 맞아요. / 실제로는 ○○ 기준으로 처리해요." };
  if (key.startsWith("change:")) return { tag: "기준 변경 요청", text: question,
    hint: "기준을 바꾼다면 어떻게 바꿀지 적어 주세요. 바꾸지 않으려면 아래에 유지하는 이유를 적어 주세요.",
    placeholder: "예: ○○일 때는 △△로 바꿔 주세요." };
  return { tag: "질문", text: question, hint: "실제 업무에서 어떻게 처리하는지 한두 문장으로 적어 주세요.",
    placeholder: "예: ○○ 담당자가 △△ 화면에서 처리해요." };
}

// 현업 작성자가 IT에서 넘어온 질문에 답하거나 기존 기준 유지를 기록한다.
export default function PlannerHandoffQuestions({ projectId, version, names, onProposal }:
  { projectId: string; version: number; names: Record<string, string>; onProposal: () => Promise<void> }) {
  const path = `/api/projects/${projectId}/revisions/${version}/handoff`;
  const { data, refresh } = useSharedResource<Report>(path, 15_000);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const display = (text: string) => businessText(text, { ...names, ...data?.item_names });
  const questions = Object.entries(data?.questions ?? {});
  const pending = (data?.items ?? []).flatMap((item, index) => item.change_request && !item.verified ? [{ item, index }] : []);
  if (!data || (!questions.length && !pending.length)) return null;
  // 백엔드는 미검증 change_request 조치를 change:{n} 질문으로 보내므로 조치 블록에 합쳐 보여 준다.
  const pairedKey = (key: string) => { const m = /^change:(\d+)$/.exec(key); return !!m && pending.some(p => p.index === Number(m[1])); };
  const answered = questions.filter(([key]) => answers[key]?.trim()).length;
  const fieldId = (key: string) => `it-question-${key.replace(/[^\w-]/g, "-")}`;
  const questionField = (key: string, question: string) => {
    const kind = questionKind(key, question);
    return <div className="it-question-field">
      <label htmlFor={fieldId(key)}>{display(kind.text)}</label>
      <small>{kind.hint}</small>
      <textarea id={fieldId(key)} rows={3} maxLength={2000} placeholder={kind.placeholder} value={answers[key] ?? ""}
        onChange={e => setAnswers({ ...answers, [key]: e.target.value })}/>
    </div>;
  };
  async function run(action: () => Promise<unknown>) {
    setBusy(true); setNotice("");
    try { await action(); } catch (e) { setNotice(e instanceof Error ? e.message : "요청을 처리하지 못했습니다."); }
    finally { refresh(); setBusy(false); }
  }
  let n = 0;
  return <section className="it-questions" aria-label="IT에서 온 질문">
    <header>
      <h4>IT에서 온 질문 · {questions.filter(([key]) => !pairedKey(key)).length + pending.length}건</h4>
      <p>개발을 준비하다 업무 기준을 더 확인해야 하는 내용이 생겼어요. 실제 업무 기준대로 답해 주시면 그 답으로 수정안을 만들어요.</p>
    </header>
    <ol>
      {questions.filter(([key]) => !pairedKey(key)).map(([key, question]) => <li key={key}>
        <span className="it-question-tag">{++n}. {questionKind(key, question).tag}</span>
        {questionField(key, question)}
      </li>)}
      {pending.map(({ item, index }) => { const key = `change:${index}`; const paired = data.questions[key] !== undefined;
        const reasonId = `it-keep-${index}`;
        return <li key={`change-${index}`}>
          <span className="it-question-tag">{++n}. 기준 변경 요청 · {display(item.title)}</span>
          {paired ? questionField(key, data.questions[key]) : <p className="it-question-text">{display(item.change_request)}</p>}
          <div className="it-question-field">
            <label htmlFor={reasonId}>기존 기준을 유지하는 이유</label>
            <textarea id={reasonId} rows={2} maxLength={2000} placeholder="예: 현재 기준으로도 업무에 문제가 없어요."
              value={reasons[index] ?? ""} onChange={e => setReasons({ ...reasons, [index]: e.target.value })}/>
          </div>
          <button className="secondary small" disabled={busy || !reasons[index]?.trim()} onClick={() => run(() => api(path + "/decision", {
            operation: "keep_policy", generation: data.generation, execution_generation: data.execution_generation,
            index, evidence: reasons[index] }))}>기존 기준 유지</button>
        </li>; })}
    </ol>
    {questions.length > 0 && <footer>
      <span>{answered}/{questions.length}건 답변</span>
      <button className="primary" disabled={busy || questions.some(([key]) => !answers[key]?.trim())}
        onClick={() => run(async () => { await api(path + "/answers", { answers }); await onProposal(); })}>보완 답변으로 수정안 만들기</button>
    </footer>}
    {notice && <p role="alert">{notice}</p>}
  </section>;
}
