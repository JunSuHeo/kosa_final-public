import { businessText } from "./businessDisplay";
import { Fragment, useState } from "react";
import { api, download } from "./api";
import { useSharedResource } from "./useSharedResource";
import { ScreenActions } from "./ScreenActions";
import type { ScreenAction } from "./types";

type Item = { answer?: string; basis?: string[]; impacts?: Record<string,string>; previous_version?: number; title: string; section: string; sentence: string; checks: string[]; sources: {role: string; title: string; rationale?: string; linked_text?: string}[];
  applied: boolean; verified: boolean; evidence: string; change_request: string; runtime: boolean; previous_evidence?: string; planner_decision?: string };
type Report = { item_names?: Record<string,string>; auto_spec?: boolean; plan?: string; spec_error?: string; draft_changes?: {sentence:string; checks:string[]; basis:string[]}[]; report_id?: string; roles: Record<string,string>; items?: Item[]; generation: number; specification?: string;
  execution_generation?: number; runtime_checks?: {index:number; title:string; checks:string[]; status:string; evidence:string; recorded_at?:string}[];
  screen_actions: ScreenAction[]; status: string; questions: Record<string,string> };
type Props = { projectId: string; version: number; shared?: boolean; canStart: boolean; canAnswer: boolean;
  canExport: boolean; canDecide: boolean; onProposal?: () => Promise<void> };

export default function HandoffReview({ projectId, version, shared, canStart, canAnswer, canExport, canDecide, onProposal }: Props) {
  const base = `/api/${shared ? "shared/" : ""}projects/${projectId}/revisions/${version}`;
  const path = base + "/handoff";
  const { data, error, refresh } = useSharedResource<Report>(path, 4000);
  const [answers, setAnswers] = useState<Record<string,string>>({});
  const [busy,setBusy] = useState(false);
  const [notice,setNotice] = useState("");
  const [selected,select] = useState<number | null>(null);
  async function run(action: () => Promise<unknown>) {
    setBusy(true); setNotice("");
    try { await action(); } catch (e) { setNotice(e instanceof Error ? e.message : "요청을 처리하지 못했습니다."); }
    finally { refresh(); setBusy(false); }
  }
  const decide = (operation: string, fields = {}) => run(() => api(path + "/decision", {
    operation, generation: data?.generation, execution_generation:data?.execution_generation, index: selected ?? 0, ...fields
  }));
  const items = data?.items ?? [];
  const names = data?.item_names ?? {};
  const display = (text: string) => businessText(text, names);
  const displayLine = (line: string) => display(line.replace(/^(#{2,3} )([A-Za-z0-9_-]+) · /,
    (prefix, heading, id) => Object.hasOwn(names, id) ? heading : prefix));
  const remaining = items.filter(item => item.runtime ? !item.applied : !item.verified).length;
  const item = selected === null ? undefined : items[selected];
  const completed = data?.status === "completed";
  const count = Object.values(data?.roles ?? {}).filter(status => status === "completed").length;
  const analyzing = Object.values(data?.roles ?? {}).some(status => ["queued","running"].includes(status));
  const modern = data?.auto_spec === true;
  const questionCount = Object.keys(data?.questions ?? {}).length;
  const changeCount = Object.keys(data?.questions ?? {}).filter(key => key.startsWith("change:")).length;
  const readyToRead = remaining === 0 && questionCount === 0;
  const publishRequirements = [
    !canDecide && (shared ? "현재 확정본에서 최종 확정할 수 있습니다." : "IT 개발자 계정에서 최종 확정할 수 있습니다."),
    !data?.items && "개발명세서 초안이 준비되면 최종 확정할 수 있습니다.",
    changeCount > 0 && `현업 판단을 기다리는 업무 기준 변경 요청이 ${changeCount}건 남았습니다.`,
  ].filter(Boolean);
  const changed = new Set([...(data?.draft_changes ?? []), ...items.filter(i => i.applied)].flatMap(entry =>
    [entry.sentence, ...entry.checks.map(check => "- 검증 기준: " + check)]));
  const detail = data && item && <article key={selected + "-" + data.generation}>
        <h4>{display(item.title)}</h4>
        {item.sources.map((source,i) => <p key={i}>{source.role} · {display(source.title)} {display(source.rationale ?? "")}{source.linked_text && <q>{display(source.linked_text)}</q>}</p>)}
        <form onSubmit={e => e.preventDefault()}>
          <label>명세서에 넣을 위치<input name="section" defaultValue={display(item.section)} disabled={modern || !canDecide || completed}/></label>
          <label>{modern ? "개발자 답변" : "연결할 명세 문장"}<textarea name="sentence" defaultValue={modern ? item.answer ?? item.sentence : item.sentence} disabled={!canDecide || completed}/></label>
          {modern && item.applied && <p><strong>반영된 명세 문장</strong><br/>{display(item.sentence)}</p>}
          <ul>{item.checks.map((check,i) => <li key={i}>{display(check)}</li>)}</ul>
          {item.previous_version && <p>v{item.previous_version} 변경 영향 검토 · 영향 없음 {Object.values(item.impacts ?? {}).filter(v => v === "unaffected").length}/5</p>}
          {item.previous_evidence && <p>이전 버전 검증 근거 · {item.previous_evidence}</p>}
          {item.planner_decision && <p>현업 결정 · {item.planner_decision}</p>}
          {item.runtime && <p>해당 화면에서 위 절차를 실행하고 실제 결과를 기록해 주세요.</p>}
          <label>검증 결과 또는 업무 기준 변경 사유<textarea name="evidence" defaultValue={item.evidence} disabled={completed} /></label>
          {canDecide && !completed && !item.change_request && items.length > 1 && <details><summary>같은 조치로 해결되는 지적 묶기</summary>
            <label>함께 해결할 지적<select name="related">{items.map((v,n) => n !== selected && !v.change_request &&
              <option key={n} value={n}>{v.title}</option>)}</select></label>
            <p>두 지적을 같은 조치와 검증으로 해결할 수 있는 이유를 위에 적어 주세요.</p>
            <button type="button" disabled={busy} onClick={e => {
              const form=e.currentTarget.form;
              if (form) {const values=new FormData(form); void decide("merge",{related_index:Number(values.get("related")),evidence:values.get("evidence")}).then(() => select(null));}
            }}>출처와 검증 기준을 함께 묶기</button></details>}
          {item.change_request && <p>현업 판단 대기 · {item.change_request}</p>}
          {!completed && (item.change_request ? (canAnswer ? [["keep_policy","기존 기준 유지"]] : []) :
            canDecide ? [[modern ? "answer" : "apply",modern ? "답변 저장" : "명세에 반영"], ...(item.applied && !item.verified ? [["verify","검증 완료 기록"],["fail","검증 실패 기록"]] : []),
              ["request_change","현업에 기준 변경 요청"]] : []).map(([op,label]) =>
              <button key={op} type="button" disabled={busy} onClick={e => {
                const form = e.currentTarget.form;
                if (form) {
                  const fields = Object.fromEntries(new FormData(form));
                  if (!modern && op === "verify" && fields.section === display(item.section)) {
                    fields.section = item.section;
                  }
                  if (modern && op === "verify") {
                    if (fields.sentence !== (item.answer ?? item.sentence)) {
                      setNotice("수정한 답변을 먼저 저장해 주세요.");
                      return;
                    }
                    Object.assign(fields, {sentence:item.sentence,section:item.section});
                  }
                  void decide(op, fields);
                }
              }}>{label}</button>)}
        </form>
      </article>;
  return <section className="review-technical spec-handoff">
    <h3>개발 인계 · 확정 기획서 v{version}</h3>
    {data && !completed && publishRequirements.length > 0 && (
      <div role="status">
        <strong>개발명세서 최종 확정 대기</strong>
        <p>{publishRequirements.join(" ")}</p>
      </div>
    )}
    {!data && !error && <p>검토 상태를 확인하고 있습니다.</p>}
    {data?.status === "not_started" && <>
      <p>역할 분석 {count}/5 완료 · {modern ? "개발자 초안을 작성한 뒤 다섯 역할이 함께 검토합니다." : "다섯 역할의 검토가 끝나면 개발명세서 초안이 열립니다."}</p>
      {data.spec_error && <button disabled={busy || !canStart || analyzing} onClick={() => run(() => api(path, {}))}>
        명세 자동 보완 다시 시도
      </button>}
      {data.spec_error && <p role="alert">{data.spec_error}</p>}
      <ScreenActions actions={data.screen_actions} detailed collapsible />
    </>}
    {modern && <details><summary>확정 기획서 v{version} 보기</summary><pre style={{whiteSpace:"pre-wrap"}}>{display(data?.plan ?? "")}</pre></details>}
    {modern && data?.items && <>
      <h4>{remaining ? `개발자 설계 확인 ${remaining}건` : "개발 전 설계 검토가 끝났습니다"}</h4>
      {items.map((entry,index) => !completed && ((entry.runtime ? !entry.applied : !entry.verified) || selected === index) && <Fragment key={index}>
        <button className="secondary" aria-expanded={selected === index} onClick={() => select(selected === index ? null : index)}>
          {entry.verified ? "반영 결과" : entry.applied && entry.runtime ? "동작 검증" : "명세 보완"} · {display(entry.title)}
        </button>
        {index === selected && detail}
      </Fragment>)}
      <details key={readyToRead ? "ready" : "working"} open={readyToRead}>
        <summary>개발명세서 {completed ? "최종본" : "전문"} 보기</summary>
        <pre style={{whiteSpace:"pre-wrap"}}>{data.specification?.split("\n").map((line,n) =>
          <Fragment key={n}>{changed.has(line) ? <mark>{displayLine(line)}</mark> : displayLine(line)}{"\n"}</Fragment>)}</pre>
        <details><summary>반영 근거와 답변 보기</summary>
          {data.draft_changes?.map((entry,n) => <p key={n}>{display(entry.sentence)} · {entry.basis.map(display).join(", ")}</p>)}
          {items.map((entry,index) => entry.applied && <p key={index}>{display(entry.sentence)} · {entry.basis?.map(display).join(", ") || entry.evidence}
            {!completed && canDecide && <button onClick={() => select(index)}>답변 열기</button>}</p>)}
        </details>
      </details>
    </>}
    {data?.items && !modern && <>
      <h4>{completed ? "최종 확정한 개발명세서" : `검증이 남은 조치 ${remaining}건`}</h4>
      {[...items.keys()].sort((a,b) => Number(items[a].verified) - Number(items[b].verified)).map(index =>
        <button key={index} className="secondary" aria-pressed={selected === index} onClick={() => select(index)}>
          {items[index].verified ? "검증 완료" : items[index].applied ? "검증 대기" : "명세 보완"} · {display(items[index].title)}
        </button>)}
      {detail}
      <details><summary>개발명세서 {completed ? "최종본" : "초안"} 보기</summary>
        <pre style={{whiteSpace:"pre-wrap"}}>{data.specification?.split("\n").map(displayLine).join("\n")}</pre>
      </details>
    </>}
    {data?.items && <>
      {Object.entries(data.questions).map(([key,q]) => <label key={key}>{display(q)}{canAnswer && <textarea maxLength={2000}
        value={answers[key] ?? ""} onChange={e => setAnswers({...answers,[key]:e.target.value})}/>}</label>)}
      {!!Object.keys(data.questions).length && canAnswer && <button disabled={busy || Object.keys(data.questions).some(k => !answers[k]?.trim())}
        onClick={() => run(async () => { await api(path + "/answers",{answers}); await onProposal?.(); })}>보완 답변으로 수정안 만들기</button>}
      {completed && canExport && <button disabled={busy} onClick={() => run(() => download(shared ? path + "/export" : base + "/export?format=handoff"))}>
        기획서와 개발명세서 다운로드</button>}
    </>}
    {!!data?.runtime_checks?.length && <section aria-label="개발 후 실행 검수">
      <h4>개발 후 실행 검수 · {data.runtime_checks.filter(check => check.status !== "passed").length}건 남음</h4>
      <p>개발명세 발행은 실제 동작 검수의 통과를 뜻하지 않습니다. 발행한 명세는 유지하고 실행 결과만 별도로 기록합니다.</p>
      {completed ? data.runtime_checks.map(check => <details key={check.index}>
        <summary>{check.status === "passed" ? "통과" : check.status === "failed" ? "실패" : "대기"} · {display(check.title)}</summary>
        <ul>{check.checks.map((text,index) => <li key={index}>{display(text)}</li>)}</ul>
        {check.evidence && <p>저장된 실행 결과 · {check.evidence}</p>}
        {canDecide && <>
          <label>실행 검수 결과<textarea value={answers[`runtime:${check.index}`] ?? check.evidence}
            maxLength={2000} onChange={e => setAnswers({...answers,[`runtime:${check.index}`]:e.target.value})}/></label>
          {[["verify","실행 검수 통과 기록"],["fail","실행 검수 실패 기록"]].map(([operation,label]) =>
            <button key={operation} disabled={busy || !(answers[`runtime:${check.index}`] ?? check.evidence).trim()}
              onClick={() => decide(operation,{index:check.index,evidence:answers[`runtime:${check.index}`] ?? check.evidence})}>{label}</button>)}
        </>}
      </details>) : <p>설계 검토 후 명세를 발행하면 실행 결과를 기록할 수 있습니다.</p>}
    </section>}
    {data && !completed && publishRequirements.length === 0 && remaining + questionCount > 0 &&
      <p>{[remaining > 0 && `남은 조치 ${remaining}건`, questionCount > 0 && `현업 질문 ${questionCount}건`].filter(Boolean).join("과 ")}은 추천안으로 반영하고 확정합니다.</p>}
    {data && !completed && <button disabled={busy || publishRequirements.length > 0}
      onClick={() => decide("publish")}>개발명세서 최종 확정</button>}
    {(notice || error) && <p role="alert">{notice || error?.message}</p>}
  </section>;
}
