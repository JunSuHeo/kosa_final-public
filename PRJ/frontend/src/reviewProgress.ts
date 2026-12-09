import type { ReviewProgress } from "./types";

const labels: Record<ReviewProgress["stage"], string> = {
  not_started: "검토 시작 전",
  queued: "검토 대기",
  drafting: "개발자 초안 작성 중",
  reviewing: "역할 검토 중",
  refining: "명세 보완 중",
  refinement_failed: "명세 보완 재시도 필요",
  retry_needed: "재시도 필요",
  roles_remaining: "미분석 역할 남음",
  awaiting_publication: "최종 확정 대기",
  published: "최종 확정",
};

export function reviewProgressText({ stage, completed, failed }: ReviewProgress) {
  if (stage === "retry_needed") return `${completed}/5 완료 · ${failed}개 재시도 필요`;
  if (stage === "reviewing" || stage === "roles_remaining") return `${labels[stage]} · ${completed}/5 완료`;
  return labels[stage];
}
