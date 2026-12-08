import { businessNames, validationText } from "./businessDisplay";
import { useEffect, useRef, useState } from "react";
import { ScreenActions } from "./ScreenActions";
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

function ReviewQuestion({ item, disabled, save }: {
  item: ReviewItem;
  disabled: boolean;
  save: (action: "confirm" | "change", answer: string) => Promise<boolean>;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(item.answer);
  const labels = { confirmed: "확인 완료", queued: "반영 대기", recheck: "다시 확인", open: "" };
  return <article className="checklist-item">
    <div className="checklist-labels"><span>{item.blocking ? "결정 필요" : "확인 필요"}</span>
      {labels[item.status] && <strong>{labels[item.status]}</strong>}</div>
    {item.title && <small>{item.title}</small>}
    <h5>{item.prompt}</h5>
    {item.question !== item.prompt && <p>{item.question === "이동 대상 와이어프레임이 없습니다." ? "현재 연결된 화면을 찾을 수 없어요." : item.question}</p>}
    {item.choices.map(choice => <button key={choice} className="secondary small" disabled={disabled}
      onClick={() => void save("change", choice)}>{choice}</button>)}
    {item.answer && <p>선택한 답 · {item.answer}</p>}
    {editing ? <form onSubmit={async event => {
      event.preventDefault();
      if (await save("change", text.trim())) setEditing(false);
    }}>
      <label>반영할 업무 기준<textarea value={text} maxLength={1000} disabled={disabled}
        onChange={e => setText(e.target.value)} autoFocus /></label>
      <button className="primary small" disabled={disabled || !text.trim()}>답 저장</button>
      <button type="button" className="text-button" disabled={disabled} onClick={() => setEditing(false)}>취소</button>
    </form> : <div className="review-item-actions">
      {!item.blocking && item.status !== "confirmed" && <button className="secondary small" disabled={disabled}
        onClick={() => void save("confirm", "")}>네, 맞아요</button>}
      <button className="secondary small" disabled={disabled} onClick={() => { setText(item.answer); setEditing(true); }}>
        {item.blocking ? "해결 방법 입력" : "기준 수정하기"}</button>
    </div>}
  </article>;
}

export default function DraftChecklist({ projectId, proposal, working, canEdit, canConfirm, refresh, onDecide, onScreen }: Props) {
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const retry = useRef<{ token: string; id: string } | null>(null);
  const names = businessNames(proposal.candidate);
  const reasons = [...new Set((proposal.validation?.reasons ?? []).map(reason => validationText(reason, names)))];
  const rows = proposal.review_items ?? [];
  const confirmed = rows.filter(item => item.status === "confirmed").length;
  const queued = rows.filter(item => item.status === "queued").length;
  const validationRetry = useRef<{ token: string; id: string } | null>(null);
  const [startingValidation, setStartingValidation] = useState(false);
  const validating = startingValidation || proposal.validation?.state === "running";
  const blocked = confirmed === rows.length && proposal.validation?.state === "blocked";
  const repairStructure = blocked && proposal.issues.some(issue => issue.severity === "blocking" &&
    (issue.target === "flow" || issue.target === "screens" || issue.message.includes("가상 조작을 정의하지")));
  const complete = !validating && !blocked && confirmed === rows.length && !proposal.review_correction_pending && (proposal.validation ? proposal.validation.state === "ready" : !proposal.issues.some(issue => issue.severity === "blocking")) &&
    (!!proposal.review_items || !proposal.issues.length);
  const actionCount = proposal.screen_actions?.length ?? 0;
  const readyHeading = actionCount ? "업무 기준을 확정할 수 있어요" : rows.length ? "모든 항목의 검토를 마쳤어요" : "추가로 검토할 항목이 없어요";
  const readyMessage = actionCount
    ? `아래에서 IT에 전달할 화면 조치 ${actionCount}건을 확인해 주세요. 현업 확인본을 확정하면 함께 기록돼요.`
    : "반영된 내용을 확인한 뒤 현업 확인본으로 확정해 주세요.";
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
    {error ? <><p>{error}</p><button onClick={() => setAttempt(value => value + 1)}>다시 시도</button></>
      : <><p>{working ? "초안을 정리하고 있어요." : canEdit ? "업무에서 결정할 질문을 모으고 있어요." : "편집 담당자가 검토 목록을 준비하면 확인할 수 있어요."}</p>
        {(working || canEdit) && <progress aria-label="검토 목록 준비 중" style={{width: "100%"}} />}</>}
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
      <h4>{validating ? "초안을 다시 검증하고 있어요" : working ? "초안 처리 중" : complete ? readyHeading : repairStructure ? "초안에 보완할 부분이 있어요" : confirmed === rows.length ? "초안 검증을 마치지 못했어요" : `검토할 항목 · ${confirmed}/${rows.length} 완료`}</h4>
      <p>{validating ? "확인한 답을 유지하며 초안을 점검하고 있어요. 끝나면 결과가 여기에 표시돼요." : working ? "작업이 끝나면 결과를 확인할 수 있어요." : complete ? readyMessage : repairStructure ? "업무 질문은 모두 확인했어요. 확인한 답을 유지하고 화면 연결과 검수 절차를 보완한 뒤 다시 점검할 수 있어요." : confirmed === rows.length ? "업무 질문은 모두 확인했어요. 다시 검증하면 시스템이 아래 내용을 점검해요." : "원하는 항목부터 확인해 주세요. 저장한 답은 다시 열어도 남아 있어요."}</p>
      {validating && <progress aria-label="초안 검증 진행 중" style={{width: "100%"}} />}
      {blocked && !working && !validating && <>
        <p>{repairStructure ? "화면 연결과 검수 절차를 보완해 주세요." : "아래에 표시된 화면, 업무 기준 또는 검수 절차를 확인해 주세요."}</p>
        <ul>{reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
        {canEdit && <button className="primary small" disabled={disabled} onClick={() => {
          if (validationRetry.current?.token !== proposal.review_token)
            validationRetry.current = {token: proposal.review_token, id: crypto.randomUUID()};
          const request = validationRetry.current;
          setStartingValidation(true);
          void run(() => api(path + "/revalidate", request))
            .then(ok => { if (ok) validationRetry.current = null; })
            .finally(() => setStartingValidation(false));
        }}>{repairStructure ? "초안 보완하고 다시 검증하기" : "다시 검증하기"}</button>}
      </>}
      {!!proposal.review_changes?.length && <button className="text-button" onClick={() => {
        const result = document.getElementById("review-results");
        result?.focus();
        result?.scrollIntoView({block: "start"});
      }}>반영된 내용 보기</button>}
    </div>
    {!!proposal.simulation_repairs?.length && <section aria-label="자동으로 보완한 내용">
      <h4>자동으로 보완했어요</h4>
      <ul>{proposal.simulation_repairs.map(note => <li key={note}>{note}</li>)}</ul>
    </section>}
    {!!proposal.screen_checks?.length && <section>
      <h4>화면 시안 확인</h4>
      <p>직접 시험한 화면은 결과를 기록해 주세요. 확인하기 어려운 화면은 IT에 남겨도 됩니다.</p>
      {proposal.screen_checks.map(check => <details key={check.id} className="checklist-item">
        <summary>{check.screen} · {check.outcome === "passed" ? "동작 확인 완료" : check.outcome === "failed" ? "IT 수정 필요" : "IT 확인 필요"}</summary>
        <p>{check.rule}</p><p>{check.procedure}</p>
        <button className="secondary small" onClick={() => onScreen(check.screen_id)}>시안 열기</button>
        {([["passed", "기준대로 동작함"], ["failed", "기준과 다르게 동작함"], ["unverified", "확인하지 못함"]] as const).map(([value, label]) =>
          <button key={value} aria-pressed={check.outcome === value} disabled={disabled || !canEdit || check.outcome === value}
            onClick={() => void run(() => api(path + "/screens/" + check.id, {token: proposal.review_token, outcome: value}, "PUT"))}>
            {label}</button>)}
      </details>)}
    </section>}
    <ScreenActions actions={proposal.screen_actions} />
    {rows.map(item => <ReviewQuestion key={item.id} item={item} disabled={disabled || !canEdit}
      save={(action, answer) => run(() => api(`${path}/items/${item.id}`, {token: proposal.review_token, action, answer}, "PUT"))} />)}
    {!!queued && <button className="primary" disabled={disabled || !canEdit} onClick={() => {
      if (retry.current?.token !== proposal.review_token) retry.current = {token: proposal.review_token, id: crypto.randomUUID()};
      const request = retry.current;
      void run(() => api(`${path}/apply`, request)).then(ok => { if (ok) retry.current = null; });
    }}>변경 {queued}건 반영하기</button>}
    {error && <p role="alert">{error}</p>}
    <div className="review-item-actions">
      <button className="secondary small" disabled={disabled || !canEdit} onClick={() => onDecide("reject", false)}>이 초안 사용 안 함</button>
      <button className="primary" disabled={disabled || !canConfirm || !complete}
        onClick={() => onDecide("approve", true)}>{proposal.screen_actions?.length ? `IT 조치 ${proposal.screen_actions.length}건을 남기고 현업 확인본 확정` : "현업 확인본으로 확정"}</button>
    </div>
  </section>;
}
