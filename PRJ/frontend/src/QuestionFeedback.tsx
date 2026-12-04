import { useEffect, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { api, ApiError } from "./api";

const reasonsWithQuestions = [
  ["too_many", "질문이 너무 많았어요"],
  ["irrelevant", "질문이 기획과 맞지 않았어요"],
  ["repeated", "이미 답한 내용을 다시 물었어요"],
  ["unclear", "질문이나 선택지가 이해하기 어려웠어요"],
  ["missing", "꼭 필요한 질문이 빠졌어요"],
];

export default function QuestionFeedback({ projectId, proposalId, questionCount, onClose }: {
  projectId: string;
  proposalId: string;
  questionCount: number;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [result, setResult] = useState<"appropriate" | "inappropriate" | null>(null);
  const [reasons, setReasons] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const reasonOptions = questionCount ? reasonsWithQuestions : [["no_question", "질문이 필요했는데 없었어요"]];
  const needsOther = result === "inappropriate" && reasons.includes("other");
  const canSubmit = result === "appropriate" || (result === "inappropriate" && reasons.length > 0 && (!needsOther || !!other.trim()));

  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const element = dialog.current!;
    const overflow = document.body.style.overflow;
    element.showModal();
    closeButton.current?.focus();
    document.body.style.overflow = "hidden";
    return () => {
      element.close();
      document.body.style.overflow = overflow;
      const target = previous?.isConnected && previous !== document.body && previous.getClientRects().length > 0 && !previous.matches(":disabled")
        ? previous
        : Array.from(document.querySelectorAll<HTMLButtonElement>('[aria-label="초안 내용 확인"], .review-chat-card'))
          .find((button) => button.getClientRects().length > 0 && !button.disabled);
      target?.focus();
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || !canSubmit) return;
    setSaving(true);
    setError("");
    try {
      await api(`/api/projects/${projectId}/proposals/${proposalId}/question-feedback`, {
        result,
        reasons: result === "inappropriate" ? reasons : [],
        other: needsOther ? other.trim() : "",
      });
      onClose();
    } catch (error) {
      setError(error instanceof ApiError ? error.message : "평가를 저장하지 못했습니다. 다시 시도해 주세요.");
    } finally {
      setSaving(false);
    }
  }

  return createPortal(
    <dialog ref={dialog} className="question-feedback-modal" aria-labelledby="question-feedback-heading"
      aria-describedby="question-feedback-description"
      onCancel={(event) => {
        event.preventDefault();
        if (!saving) onClose();
      }}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        const controls = event.currentTarget.querySelectorAll<HTMLElement>("button:not(:disabled), input:not(:disabled), textarea:not(:disabled)");
        const first = controls[0];
        const last = controls[controls.length - 1];
        if (!first || (event.shiftKey ? document.activeElement === first : document.activeElement === last)) {
          event.preventDefault();
          (event.shiftKey ? last : first)?.focus();
        }
      }}>
      <form className="question-feedback" aria-labelledby="question-feedback-title" onSubmit={submit}>
        <div className="question-feedback-header">
          <h2 id="question-feedback-heading">기획 질문 평가</h2>
          <button ref={closeButton} type="button" className="question-feedback-close" aria-label="질문 평가 닫기"
            disabled={saving} onClick={onClose}><X size={20} /></button>
        </div>
        <div className="question-feedback-body">
          <p id="question-feedback-description">초안이 준비됐어요. 평가는 선택사항이며 건너뛰어도 초안을 확인하고 저장할 수 있어요.</p>
          <fieldset className="question-feedback-rating" disabled={saving}>
            <legend id="question-feedback-title">
              {questionCount ? "추가 질문의 개수와 내용이 적절했나요?" : "추가 질문 없이 초안을 만든 것이 적절했나요?"}
            </legend>
            <label><input type="radio" name="question-feedback-rating" checked={result === "appropriate"} onChange={() => setResult("appropriate")} /> 적절했어요</label>
            <label><input type="radio" name="question-feedback-rating" checked={result === "inappropriate"} onChange={() => setResult("inappropriate")} /> 개선이 필요해요</label>
          </fieldset>
          {result === "inappropriate" && (
            <fieldset className="question-feedback-reasons" disabled={saving}>
              <legend>개선이 필요한 이유를 골라 주세요 (여러 개 선택 가능)</legend>
              {[...reasonOptions, ["other", "기타"]].map(([key, label]) => (
                <label key={key}>
                  <input type="checkbox" checked={reasons.includes(key)} onChange={(event) => {
                    const checked = event.target.checked;
                    setReasons((previous) => checked ? [...previous, key] : previous.filter((reason) => reason !== key));
                  }} /> {label}
                </label>
              ))}
              {needsOther && (
                <label className="question-feedback-other">
                  기타 사유
                  <textarea value={other} onChange={(event) => setOther(event.target.value)} maxLength={2000} required />
                </label>
              )}
            </fieldset>
          )}
          {error && <p role="alert">{error}</p>}
        </div>
        <div className="question-feedback-actions">
          <button type="button" className="secondary small" disabled={saving} onClick={onClose}>건너뛰기</button>
          <button type="submit" className="primary small" disabled={saving || !canSubmit}>{saving ? "저장 중…" : "평가 보내기"}</button>
        </div>
      </form>
    </dialog>,
    document.body,
  );
}
