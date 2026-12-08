import { AttachmentCards, AttachmentPicker } from "./Attachments";
import type { Attachment } from "./types";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  Check,
  ChevronLeft,
  ChevronRight,
  LoaderCircle,
  Sparkles,
  Square,
  X,
} from "lucide-react";
import type { Bundle, Health, Job, Question } from "./types";
import { DRAFT_SAVE_FAILED, readTabDraft, removeTabDraft, tabDraftKey, useTabDraft } from "./drafts";

export const busyStatuses = ["queued", "running", "awaiting_answers"];
const stages = [
  ["questions", "방향 확인"],
  ["policy_extract", "대화 합의 정리"],
  ["policy_check", "정책과 예외 확인"],
  ["prd", "기획 내용 정리"],
  ["features", "기능 상세 작성"],
  ["flow", "업무 흐름 연결"],
  ["wireframes", "화면 시안 작성"],
  ["implementation", "전달 자료 정리"],
  ["experience", "체험 시안·검수 사례 작성"],
  ["semantic_review", "합의 반영 확인"],
  ["validation", "내용 연결 확인"],
];
export function Progress({ job }: { job: Job }) {
  const phases =
    ["planning.v1", "planning.v2"].includes(job.partial.pipeline_version as string)
      ? [...stages.slice(1, 3), ...(job.kind === "generate" ? stages.slice(3) : [[job.kind, "수정 내용 반영"], ...stages.slice(-3)])]
      : job.kind === "discuss"
      ? [["discuss", "업무 초안 작성 중"]]
      : job.kind === "revise" || job.kind === "repair"
        ? [
            [
              job.kind,
              job.kind === "repair"
                ? "시안과 업무 연결 오류 정리"
                : "요청한 항목 수정",
            ],
            ["validation", "연결과 변경 검증"],
          ]
        : stages;
  if (job.stage === "documents") {
    const progress = job.partial.document_progress as { current: number; total: number; filename: string } | undefined;
    return <div className="generation-progress" role="status"><LoaderCircle size={14} className="spin" /> PDF 분석 중 {progress ? `${progress.current}/${progress.total} · ${progress.filename}` : ""}</div>;
  }
  const current = phases.findIndex(([key]) => key === job.stage);
  return (
    <div className="generation-progress">
      <div className="eyebrow">
        <LoaderCircle size={13} className="spin" />{" "}
        {job.kind === "discuss"
          ? "말씀하신 내용을 정리하는 중"
          : job.kind === "repair"
            ? "기획 연결을 정리하는 중"
            : job.kind === "revise"
              ? "수정 요청을 반영하는 중"
              : "연결된 기획을 만드는 중"}
      </div>
      {phases.map(([key, label], i) => (
        <div key={key} className={i === current ? "current" : ""}>
          {i < current || job.stage === "validation" ? (
            <Check size={13} />
          ) : i === current ? (
            <LoaderCircle size={13} className="spin" />
          ) : (
            <span className="step-dot" />
          )}
          <span>{label}</span>
        </div>
      ))}
    </div>
  );
}

function Questions({
  job,
  onAnswer,
  working,
  draftScope,
  onSaveFailed,
}: {
  draftScope: string;
  onSaveFailed: (failed: boolean) => void;
  job: Job;
  onAnswer: (answers: Record<string, string>) => Promise<boolean>;
  working: boolean;
}) {
  const [draft, setDraft, clearDraft, saveFailed] = useTabDraft(
    tabDraftKey(draftScope, "questions", `${job.id}:${job.partial.question_round || "legacy"}`),
    { step: 0, answers: {} as Record<string, string> },
  );
  const { step, answers } = draft;
  // The composer shows the single alert; this card only reports its state.
  useEffect(() => {
    onSaveFailed(saveFailed);
    return () => onSaveFailed(false);
  }, [saveFailed, onSaveFailed]);
  const setStep = (step: number) => setDraft({ ...draft, step });
  const setAnswers = (answers: Record<string, string>) => setDraft({ ...draft, answers });
  const submit = async (answers: Record<string, string>) => {
    if (await onAnswer(answers)) clearDraft();
  };
  const q = job.questions[step];
  if (!q) return null;
  return (
    <div className="question-card">
      <div className="eyebrow">
        방향 맞추기{" "}
        <span>
          {step + 1} / {job.questions.length}
        </span>
      </div>
      <h3 className={!q.description?.trim() ? "question-legacy-title" : undefined}>{q.title}</h3>
      {q.description?.trim() && <p className="question-description">{q.description}</p>}
      {!!job.partial.critical_questions && <p>중요한 정책을 확인하고 있습니다. 아직 결정하지 못한 경우 초안 생성은 대기하며, 취소할 수 있습니다.</p>}
      <div className="question-options">
        {q.options.map((option) => (
          <button
            key={option}
            className={answers[q.key] === option ? "chosen" : ""}
            onClick={() => setAnswers({ ...answers, [q.key]: option })}
          >
            {option}
            {answers[q.key] === option && <Check size={15} />}
          </button>
        ))}
      </div>
      <input
        aria-label="질문 직접 답변"
        placeholder="직접 입력해도 좋아요"
        value={q.options.includes(answers[q.key]) ? "" : answers[q.key] || ""}
        onChange={(e) => setAnswers({ ...answers, [q.key]: e.target.value })}
      />
      <div className="question-footer">
        <button
          className="icon-button"
          aria-label="이전 질문"
          disabled={!step || working}
          onClick={() => setStep(step - 1)}
        >
          <ChevronLeft size={17} />
        </button>
        <span>
          {answers[q.key]
            ? "선택한 답변으로 진행"
            : job.partial.critical_questions ? "정책을 확인한 뒤 생성을 이어갑니다" : "모르면 건너뛰어도 괜찮아요"}
        </span>
        {saveFailed && <span>{DRAFT_SAVE_FAILED}</span>}
        <button
          className="primary small"
          disabled={working || (!!job.partial.critical_questions && (step < job.questions.length - 1 ? !answers[q.key]?.trim() : job.questions.some(q => !answers[q.key]?.trim())))}
          onClick={() =>
            step < job.questions.length - 1
              ? setStep(step + 1)
              : submit(
                  Object.fromEntries(
                    job.questions.map((x) => [x.key, answers[x.key] || ""]),
                  ),
                )
          }
        >
          {step < job.questions.length - 1 ? (
            <ChevronRight size={17} />
          ) : (
            "기획 시작"
          )}
        </button>
      </div>
      {!job.partial.critical_questions && <button
        className="text-button skip"
        disabled={working}
        onClick={() =>
          submit(Object.fromEntries(job.questions.map((x) => [x.key, ""])))
        }
      >
        AI가 가정하고 바로 진행
      </button>}
    </div>
  );
}

type DialogueQuestion = Question;
type DialogueDraftState = { pending: boolean; failed: boolean; answer: string };
function DialogueQuestionCard({
  question,
  onSend,
  working,
  draftKey,
  onDraftChange,
  grouped,
}: {
  draftKey: string;
  onDraftChange: (key: string, state: DialogueDraftState) => void;
  question: DialogueQuestion;
  onSend: (text: string) => Promise<boolean>;
  working: boolean;
  grouped: boolean;
}) {
  const [draft, setDraft, clearDraft, saveFailed] = useTabDraft(
    draftKey, { choice: null as string | null, custom: "", sent: false },
  );
  const { choice, custom, sent } = draft;
  const setChoice = (choice: string) => setDraft({ ...draft, choice });
  const setCustom = (custom: string) => setDraft({ ...draft, custom });
  const answer = choice === "custom" ? custom.trim() : choice === "undecided" ? "아직 미정이에요"
    : choice === null ? "" : question.options[Number(choice)] || "";
  useEffect(() => {
    const pending = !sent && !!(choice || custom.trim());
    onDraftChange(draftKey, { pending, failed: pending && saveFailed, answer: sent ? "" : answer });
  }, [draftKey, choice, custom, sent, saveFailed, answer, onDraftChange]);
  const [sending, setSending] = useState(false);
  if (sent) return null;
  return (
    <div
      className="question-card dialogue-question"
      aria-label="업무 확인 질문"
    >
      <div className="eyebrow">함께 정할 내용</div>
      <h3 className={!question.description?.trim() ? "question-legacy-title" : undefined}>{question.title}</h3>
      {question.description?.trim() && <p className="question-description">{question.description}</p>}
      <div className="question-options">
        {question.options.map((option, index) => (
          <button
            key={index}
            className={choice === String(index) ? "chosen" : ""}
            aria-pressed={choice === String(index)}
            disabled={working || sending}
            onClick={() => setChoice(String(index))}
          >
            {option}
            {choice === String(index) && <Check size={15} />}
          </button>
        ))}
        <button
          className={choice === "undecided" ? "chosen" : ""}
          aria-pressed={choice === "undecided"}
          disabled={working || sending}
          onClick={() => setChoice("undecided")}
        >
          아직 미정이에요
        </button>
        <button
          className={choice === "custom" ? "chosen" : ""}
          aria-pressed={choice === "custom"}
          disabled={working || sending}
          onClick={() => setChoice("custom")}
        >
          직접 입력{choice === "custom" && <Check size={15} />}
        </button>
      </div>
      {choice === "custom" && (
        <textarea
          aria-label="질문 직접 답변"
          maxLength={4000}
          placeholder="우리 업무에 맞는 답변을 적어 주세요"
          value={custom}
          disabled={working || sending}
          onChange={(e) => setCustom(e.target.value)}
        />
      )}
      <div className="question-footer">
        {saveFailed && <span>{DRAFT_SAVE_FAILED}</span>}
        {!grouped && (
          <>
            <span>자유롭게 대화를 이어가도 좋아요</span>
            <button
              className="primary small"
              disabled={!answer || working || sending}
              onClick={async () => {
                if (!answer || sending) return;
                setSending(true);
                try {
                  if (await onSend(`${question.title}\n답변: ${answer}`)) {
                    clearDraft();
                    setDraft({ choice: null, custom: "", sent: true });
                    onDraftChange(draftKey, { pending: false, failed: false, answer: "" });
                  }
                } finally {
                  setSending(false);
                }
              }}
            >
              답변 보내기
            </button>
          </>
        )}
      </div>
    </div>
  );
}

export default function Chat({
  bundle,
  health,
  selected,
  onClear,
  onSend,
  onAnswer,
  onCancel,
  onReview,
  onRetry,
  onGenerate,
  afterDraft,
  canRequestRevision,
  disabled = false,
  working,
  draftScope,
  onUnsentChange,
}: {
  draftScope: string;
  onUnsentChange?: (pending: boolean, saveFailed: boolean) => void;
  bundle: Bundle;
  health: Health;
  selected: { id: string; title: string } | null;
  onClear: () => void;
  onSend: (text: string, onAccepted?: () => void, attachmentIds?: string[]) => Promise<boolean>;
  onAnswer: (a: Record<string, string>) => Promise<boolean>;
  onCancel: () => void;
  onReview: () => void;
  onRetry: () => void;
  onGenerate: () => void;
  afterDraft: boolean;
  canRequestRevision: boolean;
  disabled?: boolean;
  working: boolean;
}) {
  const [text, setText, , textSaveFailed] = useTabDraft(tabDraftKey(draftScope, "chat", "input"), "");
  const [files, setFiles, clearFiles, filesSaveFailed] = useTabDraft<Attachment[]>(tabDraftKey(draftScope, "chat-files", "input"), []);
  const [uploading, setUploading] = useState(false);
  const [pendingQuestions, setPendingQuestions] = useState<Record<string, DialogueDraftState>>({});
  const composing = useRef(false);
  const questionDraftChanged = useRef((key: string, draft: DialogueDraftState) => {
    setPendingQuestions((current) => current[key]?.pending === draft.pending && current[key]?.failed === draft.failed
      && current[key]?.answer === draft.answer ? current : { ...current, [key]: draft });
  }).current;
  const [stepsSaveFailed, setStepsSaveFailed] = useState(false);
  const bottom = useRef<HTMLDivElement>(null);
  const job = bundle.job;
  const busy = !!job && busyStatuses.includes(job.status);
  const canCompose = !afterDraft || canRequestRevision;
  const locked = busy || disabled || !canCompose;
  const brief = bundle.project.conversation_brief;
  const discussion = job?.partial.discussion as
    | { reply?: string; suggestions?: string[]; questions?: DialogueQuestion[] }
    | undefined;
  const currentQuestions = !afterDraft && !locked && job?.kind === "discuss" && job.status === "completed"
    ? discussion?.questions || [] : [];
  const dialogueKey = (question: DialogueQuestion) => tabDraftKey(draftScope, "dialogue", `${job?.id}:${question.key}`);
  const questionState = (question: DialogueQuestion) => pendingQuestions[dialogueKey(question)];
  const grouped = currentQuestions.length > 1;
  const combinedReply = grouped && currentQuestions.every((question) => questionState(question)?.answer)
    ? currentQuestions.map((question) => `${question.title}\n답변: ${questionState(question).answer}`).join("\n\n") : "";
  const unsent = canCompose && (!!text.trim() || !!files.length || uploading || currentQuestions.some((question) => questionState(question)?.pending));
  const unsentSaveFailed = (filesSaveFailed && !!files.length) || (textSaveFailed && !!text.trim()) || currentQuestions.some((question) => questionState(question)?.failed);
  useEffect(() => { onUnsentChange?.(unsent, unsentSaveFailed); }, [unsent, unsentSaveFailed, onUnsentChange]);
  const questionSuffix = currentQuestions.map((question) =>
    `\n\n${question.title}${question.description ? `\n${question.description}` : ""}\n${question.options.join(" / ")}`,
  ).join("");
  const latestAssistant = bundle.messages.map((message) => message.role).lastIndexOf("assistant");
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "end" });
  }, [bundle.messages.length, job?.status]);
  const send = async () => {
    if ((text.trim() || files.length) && !uploading && !working && !locked) {
      const sent = text;
      const sentKey = tabDraftKey(draftScope, "chat", "input");
      // This send starts a new job, which replaces the questions shown now.
      const replacedKeys = currentQuestions.map(dialogueKey);
      // Clear them once the server accepts the send, even if the following refresh stalls.
      if (await onSend(sent.trim(), () => { replacedKeys.forEach(removeTabDraft); clearFiles(); }, files.map((file) => file.id))) {
        const saved = readTabDraft<string | null>(sentKey, null);
        if (saved === sent) removeTabDraft(sentKey);
        if (saved === sent || saved === null)
          setText((current) => (current === sent ? "" : current));
      }
    }
  };
  return (
    <>
      <div className="panel-heading">
        <div>
          <Sparkles size={17} />
          <strong>기획 파트너</strong>
        </div>
        <span className="subtle">AI</span>
      </div>
      <div className="chat-history">
        <div className="chat-intro">
          <span className="assistant-avatar">
            <Sparkles size={17} />
          </span>
          <h3>{afterDraft ? "완성된 기획을 확인해 주세요." : "업무 초안을 함께 다듬어요."}</h3>
          {afterDraft ? <p>AI 수정은 사용자가 바꿀 내용을 입력해 요청할 때 한 번 진행돼요.</p> : <p>
            현재 업무와 바꾸고 싶은 점을 이야기해 주세요.
            <br />
            짧은 업무 초안을 먼저 보고, 상세 기획은 별도로 만들 수 있어요.
          </p>}
        </div>
        {bundle.messages.map((message, index) => (
          <div key={message.id} className={`message ${message.role}`}>
            {message.role === "assistant" && (
              <div className="message-name">
                <Sparkles size={12} /> 기획 파트너
              </div>
            )}
            <div>{index === latestAssistant && questionSuffix && message.content.endsWith(questionSuffix)
              ? message.content.slice(0, -questionSuffix.length)
              : message.content}</div>
            <AttachmentCards files={message.attachments || []} />
          </div>
        ))}
        {job?.status === "awaiting_answers" && (afterDraft ? (
          <p className="composer-unsent">이전 질문은 더 이상 답변을 받지 않아요. 실행을 취소해 주세요.</p>
        ) : (
          <Questions
            key={`${job.id}:${job.partial.question_round || "legacy"}`}
            draftScope={draftScope}
            job={job}
            onAnswer={onAnswer}
            onSaveFailed={setStepsSaveFailed}
            working={working}
          />
        ))}{" "}
        {job && ["queued", "running"].includes(job.status) && (
          <Progress job={job} />
        )}{" "}
        {currentQuestions.map((question) => (
          <DialogueQuestionCard
            key={`${job?.id}:${question.key}`}
            draftKey={dialogueKey(question)}
            onDraftChange={questionDraftChanged}
            question={question}
            onSend={onSend}
            working={working}
            grouped={grouped}
          />
        ))}
        {grouped && (
          <div className="question-footer">
            <span>{combinedReply.length > 8000 ? "답변을 합쳐 8,000자 이내로 줄여 주세요." : "두 질문에 답하거나 자유롭게 대화를 이어갈 수 있어요."}</span>
            <button className="primary small" disabled={!combinedReply || combinedReply.length > 8000 || working}
              onClick={() => {
                const answeredKeys = currentQuestions.map(dialogueKey);
                void onSend(combinedReply, () => answeredKeys.forEach(removeTabDraft));
              }}>
              답변 보내기
            </button>
          </div>
        )}
        {bundle.proposal && (
          <button
            className="review-chat-card"
            data-proposal-id={bundle.proposal.id}
            onClick={onReview}
          >
            <span>
              <Check size={17} /> {bundle.ai_revision?.used ? "수정안이 준비됐어요" : "초안이 준비됐어요"}
            </span>
            <small>검토 목록 열기{!bundle.proposal.review_needs_preparation && ` · ${bundle.proposal.review_items?.length ?? bundle.proposal.issues.length}개 항목`}</small>
            <ChevronRight size={18} />
          </button>
        )}
        {job && ["failed", "cancelled"].includes(job.status) && (
          <div className="job-error">
            <strong>
              {job.status === "failed"
                ? "이번 작업을 완료하지 못했어요"
                : "실행이 취소됐어요"}
            </strong>
            <p>
              {job.error || "이전 초안과 현업 확인본은 그대로 남아 있어요."}
            </p>
            {(!afterDraft || (canRequestRevision && job.kind === "revise" && ["revision.v1", "revision.v2"].includes(job.prompt_version || ""))) && <button
              className="secondary small"
              onClick={onRetry}
              disabled={working || disabled || unsent}
            >
              다시 시도
            </button>}
          </div>
        )}
        <div ref={bottom} />
      </div>
      <div className="composer-area">
        {!afterDraft && !busy &&
        !discussion?.questions?.length &&
        discussion?.suggestions?.length ? (
          <div className="chat-suggestions">
            {discussion.suggestions.map((suggestion) => (
              <button
                className="secondary small"
                key={suggestion}
                onClick={() => setText(suggestion)}
              >
                {suggestion}
              </button>
            ))}
          </div>
        ) : null}
        {selected && canCompose && (
          <div className="mention">
            <span>선택한 항목 수정하기 · {selected.title}</span>
            <button aria-label="항목 선택 해제" onClick={onClear}>
              <X size={12} />
            </button>
          </div>
        )}
        <AttachmentPicker files={files} onChange={setFiles} onBusy={setUploading} disabled={locked || working} />
        <div className={`composer ${locked ? "is-locked" : ""}`}>
          <textarea
            rows={2}
            aria-label={afterDraft ? "AI 수정 요청 입력" : "업무 대화 입력"}
            value={text}
            onChange={(e) => setText(e.target.value)}
            onCompositionStart={() => { composing.current = true; }}
            onCompositionEnd={() => { composing.current = false; }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !composing.current && !e.nativeEvent.isComposing && e.nativeEvent.keyCode !== 229) {
                e.preventDefault();
                send();
              }
            }}
            maxLength={8000}
            disabled={disabled || !canCompose}
            placeholder={
              !canCompose
                ? bundle.ai_revision?.used ? "AI 수정안 1회를 사용했어요. 직접 편집할 수 있어요." : "수정할 초안이나 현업 확인본이 없어요."
                : disabled
                ? "편집을 마치거나 현재 기획으로 돌아온 뒤 대화해 주세요"
                : busy
                  ? "답변을 확인하고 기획을 만드는 중이에요"
                  : afterDraft ? "바꿀 내용을 구체적으로 적어 주세요" : "업무 설명이나 바꾸고 싶은 점을 적어 주세요"
            }
          />
          <div className="composer-bottom">
            <span className="model-label">
              <span className="status-dot" />
              <span>{health.ai_mode === "mock" ? "로컬 데모" : "업무 기획 AI"}
                {" - "}
                {health.ai_mode === "mock"
                  ? "데모 모드 · 예시 결과로 동작합니다"
                  : "AI가 작성한 내용은 검토 후 확정해 주세요"}</span>
            </span>
            {busy ? (
              <button
                className="icon-button stop"
                aria-label="AI 실행 취소"
                onClick={onCancel}
                disabled={working}
              >
                <Square size={13} />
              </button>
            ) : afterDraft && canRequestRevision ? (
              <button className="primary small" disabled={locked || (!text.trim() && !files.length) || uploading || working} onClick={send}>
                AI 수정 요청
              </button>
            ) : !afterDraft ? (
              <button
                className="send-button"
                aria-label="업무 대화 보내기"
                disabled={locked || (!text.trim() && !files.length) || working || uploading}
                onClick={send}
              >
                <ArrowUp size={18} />
              </button>
            ) : null}
          </div>
        </div>
        {!afterDraft && <button
          className="primary draft-action"
          disabled={locked || working || !brief || unsent}
          onClick={onGenerate}
        >
          <Sparkles size={16} />
          상세 기획 만들기
        </button>}
        {canCompose && (unsentSaveFailed || (!afterDraft && stepsSaveFailed)) && <p className="composer-unsent" role="alert">{DRAFT_SAVE_FAILED}</p>}
        {!afterDraft && unsent && <p className="composer-unsent" role="status">입력한 내용을 먼저 보내면 초안에 반영할 수 있어요.</p>}
      </div>
    </>
  );
}
