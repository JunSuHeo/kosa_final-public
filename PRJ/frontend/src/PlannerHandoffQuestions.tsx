import { useState } from "react";
import { api } from "./api";
import { businessText } from "./businessDisplay";
import { useSharedResource } from "./useSharedResource";

type Report = { item_names?: Record<string, string>; generation: number; execution_generation?: number;
  items?: { title: string; change_request: string; verified: boolean }[]; questions: Record<string, string> };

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
  const questionField = (key: string, question: string) => <label key={key}>{display(question)}
    <textarea maxLength={2000} value={answers[key] ?? ""} onChange={e => setAnswers({ ...answers, [key]: e.target.value })}/></label>;
  async function run(action: () => Promise<unknown>) {
    setBusy(true); setNotice("");
    try { await action(); } catch (e) { setNotice(e instanceof Error ? e.message : "요청을 처리하지 못했습니다."); }
    finally { refresh(); setBusy(false); }
  }
  return <section className="review-technical" aria-label="IT에서 온 질문">
    <h3>IT에서 온 질문</h3>
    <p>개발 준비 중 업무 기준을 더 확인해야 하는 내용이 있어요. 답해 주세요.</p>
    {questions.filter(([key]) => !pairedKey(key)).map(([key, question]) => questionField(key, question))}
    {pending.map(({ item, index }) => { const key = `change:${index}`; const paired = data.questions[key] !== undefined;
      return <div key={index}>
      {paired ? <><p>{display(item.title)}</p>{questionField(key, data.questions[key])}</> : <p>{display(item.title)} · {display(item.change_request)}</p>}
      <label>기존 기준을 유지하는 이유<textarea maxLength={2000} value={reasons[index] ?? ""}
        onChange={e => setReasons({ ...reasons, [index]: e.target.value })}/></label>
      <button disabled={busy || !reasons[index]?.trim()} onClick={() => run(() => api(path + "/decision", {
        operation: "keep_policy", generation: data.generation, execution_generation: data.execution_generation,
        index, evidence: reasons[index] }))}>기존 기준 유지</button>
    </div>; })}
    {questions.length > 0 && <button className="primary" disabled={busy || questions.some(([key]) => !answers[key]?.trim())}
      onClick={() => run(async () => { await api(path + "/answers", { answers }); await onProposal(); })}>보완 답변으로 수정안 만들기</button>}
    {notice && <p role="alert">{notice}</p>}
  </section>;
}
