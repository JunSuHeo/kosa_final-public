import { useState, type FormEvent } from "react";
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
  const [result, setResult] = useState<"appropriate" | "inappropriate" | null>(null);
  const [reasons, setReasons] = useState<string[]>([]);
  const [other, setOther] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const reasonOptions = questionCount ? reasonsWithQuestions : [["no_question", "질문이 필요했는데 없었어요"]];
  const needsOther = result === "inappropriate" && reasons.includes("other");
  const canSubmit = result === "appropriate" || (result === "inappropriate" && reasons.length > 0 && (!needsOther || !!other.trim()));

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

  return (
    <form className="question-feedback" aria-labelledby="question-feedback-title" onSubmit={submit}>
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
      <div className="question-feedback-actions">
        <button type="button" className="secondary small" disabled={saving} onClick={onClose}>건너뛰기</button>
        <button type="submit" className="primary small" disabled={saving || !canSubmit}>{saving ? "저장 중…" : "평가 보내기"}</button>
      </div>
    </form>
  );
}
