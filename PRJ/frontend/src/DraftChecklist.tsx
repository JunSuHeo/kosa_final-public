import { businessNames, businessText, plannerDiagnosticText, plannerRequestErrorText, validationText } from "./businessDisplay";
import { useEffect, useId, useRef, useState } from "react";
import { LoaderCircle } from "lucide-react";
import { api } from "./api";
import type { Proposal, ReviewItem } from "./types";

type Props = {
  projectId: string;
  proposal: Proposal;
  working: boolean;
  canEdit: boolean;
  canConfirm: boolean;
  refresh: () => Promise<void>;
  onScreen: (id: string) => void;
  onDecide: (decision: "approve" | "reject", ack: boolean) => void;
};

type ReviewSelection = { part_id: string; option_index: number; detail?: string };
type ReviewAnswer =
  | { action: "confirm" | "defer"; answer: "" }
  | { action: "change"; answer: string }
  | { action: "select"; answer: ""; selections: ReviewSelection[] };

function ReviewQuestion({ item, disabled, save, screenChoices }: {
  item: ReviewItem;
  disabled: boolean;
  save: (answer: ReviewAnswer) => Promise<boolean>;
  screenChoices: Map<string, string>;
}) {
  const fieldId = useId();
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState("");
  const [draftSelections, setDraftSelections] = useState(() => new Map<string, ReviewSelection>());
  const parts = item.parts ?? [];
  const selections = parts.flatMap(part => {
    const selection = draftSelections.get(part.id);
    if (!selection) return [];
    if (!part.options[selection.option_index].requires_detail) return [selection];
    const detail = selection.detail?.trim();
    return detail ? [{...selection, detail}] : [];
  });
  const labels = { confirmed: "확인 완료", queued: "반영 대기", recheck: "다시 확인", deferred: "결정 보류", open: "" };
  const prompt = plannerDiagnosticText(item.prompt);
  const detail = plannerDiagnosticText(item.question);
  return <article className="checklist-item">
    <div className="checklist-labels"><span>{item.blocking ? "결정 필요" : "확인 필요"}</span>
      {labels[item.status] && <strong>{labels[item.status]}</strong>}</div>
    {item.title && <small>{item.title}</small>}
    <h5>{prompt}</h5>
    {item.assumption && <p><strong>현재 초안 기준</strong> · {item.assumption}</p>}
    {detail !== prompt && <p>{detail}</p>}
    {parts.length ? !editing && <form id={fieldId} onSubmit={async event => {
      event.preventDefault();
      if (selections.length === parts.length && await save({action: "select", answer: "", selections})) {
        setDraftSelections(new Map());
      }
    }}>
      {parts.map(part => {
        const selection = draftSelections.get(part.id);
        return <fieldset key={part.id} disabled={disabled} style={{minInlineSize: 0, margin: ".5rem 0"}}>
          <legend>{part.prompt}</legend>
          {part.options.map((option, index) => <div key={index}>
            <label><input type="radio" name={`${fieldId}-${part.id}`} checked={selection?.option_index === index}
              onChange={() => setDraftSelections(previous => new Map(previous).set(part.id, {part_id: part.id, option_index: index}))} /> {option.label}</label>
            {selection?.option_index === index && option.requires_detail && <label>상세 기준 입력
              <textarea value={selection.detail ?? ""} maxLength={1000} onChange={event => {
                const detail = event.target.value;
                setDraftSelections(previous => new Map(previous).set(part.id, {...selection, detail}));
              }} />
            </label>}
          </div>)}
        </fieldset>;
      })}
    </form> : item.choices.map(choice => <button key={choice} className="secondary small" disabled={disabled}
      onClick={() => void save({action: "change", answer: choice})}>{item.choices[0] === "이동 연결 해제" ? screenChoices.get(choice) ?? choice : choice}</button>)}
    {item.answer && <p>선택한 답 · {item.answer}</p>}
    {editing ? <form onSubmit={async event => {
      event.preventDefault();
      if (await save({action: "change", answer: text.trim()})) setEditing(false);
    }}>
      <label>반영할 업무 기준<textarea value={text} maxLength={1000} disabled={disabled}
        onChange={e => setText(e.target.value)} autoFocus /></label>
      <button className="primary small" disabled={disabled || !text.trim()}>답 저장</button>
      <button type="button" className="text-button" disabled={disabled} onClick={() => setEditing(false)}>취소</button>
    </form> : <div className="review-item-actions">
      {!!parts.length && <button type="submit" form={fieldId} className="primary small"
        disabled={disabled || selections.length !== parts.length}>답 저장</button>}
      {!parts.length && !item.blocking && item.status !== "confirmed" && <button className="secondary small" disabled={disabled}
        onClick={() => void save({action: "confirm", answer: ""})}>네, 맞아요</button>}
      <button className="secondary small" disabled={disabled} onClick={() => { setText(parts.length ? "" : item.answer); setEditing(true); }}>
        {parts.length ? "직접 입력" : item.blocking ? "해결 방법 입력" : "기준 수정하기"}</button>
      {item.blocking && item.status !== "confirmed" && item.status !== "deferred" && <button className="text-button" disabled={disabled}
        onClick={() => void save({action: "defer", answer: ""})}>나중에 결정</button>}
    </div>}
  </article>;
}

export default function DraftChecklist({ projectId, proposal, working, canEdit, canConfirm, refresh, onDecide, onScreen }: Props) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const retry = useRef<{ token: string; id: string } | null>(null);
  const screens = proposal.candidate.screens;
  const screenChoices = new Map(screens.map((screen, index) => {
    const sameName = screens.filter(candidate => candidate.title === screen.title);
    return [`${screen.title} (${screen.id})`, sameName.length > 1 ? `${screen.title} (${index + 1}번째 시안)` : screen.title];
  }));
  const names = businessNames(proposal.candidate);
  const reasons = [...new Set((proposal.validation?.reasons ?? []).map(reason => validationText(reason, names)))];
  const removedActionNote = "미지원 검수의 가상 조작 제거";
  const repairNotes = proposal.simulation_repairs ?? [];
  const removedActions = repairNotes.filter(note => note === removedActionNote).length;
  const rows = proposal.review_items ?? [];
  const confirmed = rows.filter(item => item.status === "confirmed").length;
  const queued = rows.filter(item => item.status === "queued").length;
  const validationRetry = useRef<{ token: string; id: string } | null>(null);
  const [startingValidation, setStartingValidation] = useState(false);
  const validating = startingValidation || proposal.validation?.state === "running";
  const blocked = !proposal.approval_preview?.ready && confirmed === rows.length && proposal.validation?.state === "blocked";
  const followUp = rows.filter(item => item.validation_question && item.status !== "confirmed");
  const needsAnswers = followUp.some(item => item.status !== "queued");
  const repairExhausted = !!proposal.validation?.repair_exhausted;
  // The server's approval rules: saved answers no longer need an apply job, semantic findings go to IT.
  const preview = proposal.approval_preview;
  const complete = !validating && !working && !!preview?.ready;
  const previewing = complete && !!preview && (preview.written.length > 0 || preview.notes.length > 0);
  const readyHeading = rows.length ? "모든 업무 질문에 답했어요" : "추가로 검토할 항목이 없어요";
  const readyMessage = previewing ? "확정하면 아래처럼 반영돼요. 내용을 확인한 뒤 현업 확인본으로 확정해 주세요." : "반영된 내용을 확인한 뒤 현업 확인본으로 확정해 주세요.";
  const disabled = working || saving || validating;
  const path = `/api/projects/${projectId}/proposals/${proposal.id}/review`;
  const [attempt, setAttempt] = useState(0);
  const prepare = !!proposal.review_needs_preparation && !working && canEdit;
  const refreshRef = useRef(refresh);
  useEffect(() => { refreshRef.current = refresh; }, [refresh]);
  useEffect(() => {
    if (!prepare) return;
    let active = true;
    setError("");
    api(path + "/prepare", {}).then(() => {
      if (active) return refreshRef.current();
    }).catch(err => {
      if (active) setError(err instanceof Error ? err.message : "검토 질문을 준비하지 못했어요.");
    });
    return () => { active = false; };
  }, [path, prepare, attempt]);
  if (proposal.review_needs_preparation) return <section className="draft-checklist" role="status">
    {error ? <><p>{plannerRequestErrorText(error)}</p><button onClick={() => setAttempt(value => value + 1)}>다시 시도</button></>
      : <p>
        {(working || canEdit) && <LoaderCircle className="spin" size={16} aria-hidden="true" />}
        {working ? "초안을 정리하고 있어요." : canEdit ? "업무에서 결정할 질문을 모으고 있어요." : "편집 담당자가 검토 목록을 준비하면 확인할 수 있어요."}
      </p>}
  </section>;
  async function run(action: () => Promise<unknown>) {
    setSaving(true);
    setError("");
    try {
      await action();
      await refresh();
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "처리하지 못했어요. 다시 시도해 주세요.");
      await refresh().catch(() => {});
      return false;
    } finally {
      setSaving(false);
    }
  }
  return <section className="draft-checklist" aria-label="초안 검토 목록">
    <div className="checklist-progress" role="status">
      <h4>
        {validating && <LoaderCircle className="spin" size={16} aria-hidden="true" />}
        {validating ? "초안을 다시 검증하고 있어요" : working ? "초안 처리 중" : complete ? readyHeading : followUp.length ? "초안 보완에 필요한 질문이에요" : blocked ? "초안에 보완할 부분이 있어요" : `검토할 항목 · ${confirmed}/${rows.length} 완료`}
      </h4>
      <p>{validating ? "초안을 보완한 뒤 다시 확인하고 있어요." : working ? "작업이 끝나면 여기에 결과가 표시돼요." : complete ? readyMessage : followUp.length ? "필요한 답을 모두 저장한 뒤 답변을 반영해 주세요." : blocked ? repairExhausted ? "시스템이 확인 절차를 보완하지 못했어요. 업무 관리자에게 알려 주세요." : "이미 정한 업무 기준을 사용해 시스템이 초안을 보완하고 다시 검증해요." : canEdit ? "원하는 항목부터 답을 저장해 주세요. 답을 바꾸면 목록 아래에서 변경 내용을 한꺼번에 반영할 수 있어요." : "편집 담당자가 답을 저장하면 이 목록에서 확인할 수 있어요."}</p>
      {blocked && !working && !validating && <>
        <ul>{reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
        {canEdit && !repairExhausted && <button className="primary small" disabled={disabled} onClick={() => {
          if (validationRetry.current?.token !== proposal.review_token)
            validationRetry.current = {token: proposal.review_token, id: crypto.randomUUID()};
          const request = validationRetry.current;
          setStartingValidation(true);
          void run(() => api(path + "/revalidate", request))
            .then(ok => { if (ok) validationRetry.current = null; })
            .finally(() => setStartingValidation(false));
        }}>초안 보완하고 다시 검증</button>}
      </>}
      {!!proposal.review_changes?.length && <button className="text-button" onClick={() => {
        const result = document.getElementById("review-results");
        result?.focus();
        result?.scrollIntoView({block: "start"});
      }}>반영된 내용 보기</button>}
    </div>
    {!!proposal.simulation_repairs?.length && <section aria-label="자동으로 보완한 내용">
      <h4>자동으로 보완했어요</h4>
      <ul>
        {removedActions > 0 && <li>시안에서 확인할 수 없는 동작을 {removedActions}개 뺐어요.</li>}
        {repairNotes.filter(note => note !== removedActionNote).map((note, index) =>
          <li key={`${index}:${note}`}>{plannerDiagnosticText(note)}</li>)}
      </ul>
    </section>}
    {!!proposal.screen_checks?.length && <section>
      <h4>화면 시안 확인</h4>
      <p>시안 열기를 눌러 안내대로 해 본 뒤 결과를 선택해 주세요. 직접 확인하기 어려우면 '확인하지 못함'을 선택해 주세요.</p>
      {proposal.screen_checks.map(check => <details key={check.id} className="checklist-item">
        <summary>{check.screen} · {check.outcome === "passed" ? "동작 확인 완료" : check.outcome === "failed" ? "기준과 다르게 동작함" : check.outcome === "unverified" ? "확인하지 못함" : "확인 전"}</summary>
        <p>{check.rule}</p><p>{check.procedure}</p>
        <button className="secondary small" onClick={() => onScreen(check.screen_id)}>시안 열기</button>
        {([["passed", "기준대로 동작함"], ["failed", "기준과 다르게 동작함"], ["unverified", "확인하지 못함"]] as const).map(([value, label]) =>
          <button key={value} className="secondary small" aria-pressed={check.outcome === value} disabled={disabled || !canEdit || check.outcome === value}
            onClick={() => void run(() => api(path + "/screens/" + check.id, {token: proposal.review_token, outcome: value}, "PUT"))}>
            {label}</button>)}
      </details>)}
    </section>}
    {rows.map(item => <ReviewQuestion key={`${proposal.id}:${JSON.stringify(item)}`} item={item} screenChoices={screenChoices} disabled={disabled || !canEdit}
      save={answer => run(() => api(`${path}/items/${item.id}`, {token: proposal.review_token, ...answer}, "PUT"))} />)}
    {(queued > 0 || followUp.length > 0) && <button className={complete ? "secondary" : "primary"} disabled={disabled || !canEdit || needsAnswers || !queued} onClick={() => {
      if (retry.current?.token !== proposal.review_token) retry.current = {token: proposal.review_token, id: crypto.randomUUID()};
      const request = retry.current;
      void run(() => api(`${path}/apply`, request)).then(ok => { if (ok) retry.current = null; });
    }}>{followUp.length ? "답변 반영하고 다시 검증" : `변경 ${queued}건 반영하기`}</button>}
    {previewing && <section className="review-changed" aria-label="확정하면 반영되는 내용">
      <h4>확정하면 이렇게 반영돼요</h4>
      {preview.written.map((row, index) => <details key={`written:${index}`} open>
        <summary>{plannerDiagnosticText(row.question)}</summary>
        <p>반영 전</p><pre>{businessText(row.before || "없음", names)}</pre>
        <p>반영 후</p><pre>{businessText(row.after, names)}</pre>
      </details>)}
      {preview.notes.length > 0 && <>
        <p>아래 내용은 문서 본문을 바꾸지 않고 현업 결정 메모로 IT에 전달돼요.</p>
        <ul>{preview.notes.map((note, index) => <li key={`note:${index}`}>
          <strong>{note.kind === "answer" ? "현업 결정 메모" : "IT 확인 필요"}</strong>
          <p>{plannerDiagnosticText(note.question)}</p>
          {note.kind === "answer" && <p>현업 답 · {note.answer}</p>}
        </li>)}</ul>
      </>}
    </section>}
    {error && <p role="alert">{plannerRequestErrorText(error)}</p>}
    <div className="review-item-actions">
      <button className="secondary small" disabled={disabled || !canEdit} onClick={() => onDecide("reject", false)}>이 초안 사용 안 함</button>
      <button className="primary" disabled={disabled || !canConfirm || !complete}
        onClick={() => onDecide("approve", true)}>현업 확인본으로 확정</button>
    </div>
  </section>;
}
