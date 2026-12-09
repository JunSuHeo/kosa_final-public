import { businessText } from "./businessDisplay";
import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  LoaderCircle,
  Play,
  RotateCcw,
} from "lucide-react";
import { api } from "./api";
import { isDenied } from "./useSharedResource";
import { reviewProgressText } from "./reviewProgress";
import type { RoleReport, ReviewRole } from "./types";

const roles: { id: ReviewRole; name: string; checks: string[] }[] = [
  {
    id: "developer",
    name: "개발자",
    checks: [
      "데이터·상태 전이",
      "API·동시성",
      "실패·복구",
      "산출물 구현 일관성",
    ],
  },
  {
    id: "planner",
    name: "기획자",
    checks: ["문제·목표", "범위·우선순위", "정책·비즈니스 규칙", "성공 지표"],
  },
  {
    id: "security",
    name: "보안",
    checks: [
      "인증·소유권",
      "개인정보 생명주기",
      "입력·악용",
      "권한별 정보 노출",
    ],
  },
  {
    id: "ux",
    name: "UI/UX",
    checks: [
      "정보 구조·탐색",
      "행동·화면 연결",
      "빈 화면·로딩·오류",
      "접근성·모바일",
    ],
  },
  {
    id: "qa",
    name: "QA",
    checks: [
      "수용 기준",
      "정상·예외·경계",
      "상태·역할별 테스트",
      "회귀·정합성",
    ],
  },
];
function openCodeEvidence(id: string) {
  const details = document.getElementById("role-code-evidence");
  if (details instanceof HTMLDetailsElement) details.open = true;
  document.getElementById(`review-evidence-${id}`)?.focus();
}

const statuses: Record<string, string> = {
  queued: "대기",
  running: "검토 중",
  completed: "완료",
  failed: "실패",
};

// 상태 조회 1회의 제한 시간(최초 조회·폴링 공통, 인증 갱신 대기 포함). 평소 응답은 짧은 GET이라
// 10초면 충분하고, 최대 백오프(12.8초)와 비슷한 규모여서 멈춘 요청 하나로 화면이 오래 정지하지 않는다.
const POLL_TIMEOUT_MS = 10000;
const TIMEOUT_MESSAGE = "검토 상태 확인이 지연되고 있어요.";
class PollTimeout extends Error {}
// 인증 갱신 대기를 포함한 전체 시간을 Promise.race로 제한한다. 시간이 지나면 요청을 abort하고
// PollTimeout으로 거절한다(api()의 갱신 대기도 이 signal로 함께 끝난다). 바깥 signal이 abort되면 요청도 중단한다.
function getReport(url: string, outer: AbortSignal) {
  const request = new AbortController();
  const abortRequest = () => request.abort();
  outer.addEventListener("abort", abortRequest);
  let limit: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    limit = setTimeout(() => {
      request.abort();
      reject(new PollTimeout());
    }, POLL_TIMEOUT_MS);
  });
  return Promise.race([
    api<RoleReport | null>(url, undefined, undefined, request.signal),
    timeout,
  ]).finally(() => {
    clearTimeout(limit);
    outer.removeEventListener("abort", abortRequest);
  });
}

// 서버가 기획·코드 발췌와 맞지 않는 인용을 제외한 지적에 한 줄로 안내한다(ApiSpecView의 제외 안내와 같은 방식).
function removedNotice(kept: number, removed: number) {
  if (!removed) return null;
  return (
    <p className="subtle">
      {kept
        ? `AI가 인용한 근거 ${removed}개가 기획·코드 발췌와 맞지 않아 제외했습니다.`
        : "근거 없음: AI가 인용한 근거가 기획·코드 발췌와 맞지 않아 모두 제외했습니다."}
    </p>
  );
}

export type RoleReviewProps = {
  projectId: string;
  proposalId: string | null;
  version: number;
  disabled: boolean;
  onLocate: (id: string) => void;
  itemNames?: Record<string, string>;
  shared?: boolean;
};

export default function RoleReview({
  projectId,
  proposalId,
  version,
  disabled,
  onLocate,
  itemNames = {},
  shared = false,
}: RoleReviewProps) {
  const [report, setReport] = useState<RoleReport | null>(null);
  const [role, setRole] = useState<ReviewRole>("developer");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const alive = useRef(true);
  const path = `/api/projects/${projectId}/reviews`;
  const target = { version };
  const sharedBase = `/api/shared/projects/${projectId}/revisions/${version}`;
  const reportUrl = shared ? `${sharedBase}/role-review` : `${path}?version=${version}`;
  const available = !proposalId && version > 0;
  const currentKey = useRef(reportUrl);
  currentKey.current = reportUrl;
  useEffect(() => {
    alive.current = true;
    const controller = new AbortController();
    if (!available) {
      setLoading(false);
      return () => {
        alive.current = false;
      };
    }
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    const load = () => {
      getReport(reportUrl, controller.signal)
        .then((r) => {
          if (controller.signal.aborted) return;
          setError("");
          setReport(r);
          setLoading(false);
        })
        .catch((e) => {
          if (controller.signal.aborted) return;
          if (e instanceof PollTimeout) {
            // 응답이 없으면 안내하고 백오프 뒤 다시 조회한다(조회 중 상태 유지).
            setError(TIMEOUT_MESSAGE);
            timer = setTimeout(load, Math.min(1600 * 2 ** failures, 12800));
            failures += 1;
            return;
          }
          setError(e.message);
          setLoading(false);
        });
    };
    load();
    return () => {
      alive.current = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [reportUrl, available]);
  const active = report?.status === "queued" || report?.status === "running";
  const watchShared = shared && available && !loading && !working && report?.review_progress?.stage !== "published";
  useEffect(() => {
    if (!active && !watchShared) return;
    const interval = active ? 1600 : 4000;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;
    const poll = () => {
      getReport(reportUrl, controller.signal)
        .then((r) => {
          if (controller.signal.aborted) return;
          failures = 0;
          setReport(r);
          setError("");
        })
        .catch((e) => {
          if (controller.signal.aborted) return;
          failures += 1;
          if (shared && isDenied(e)) setReport(null);
          setError(e instanceof PollTimeout ? TIMEOUT_MESSAGE : e.message);
        })
        .finally(() => {
          if (controller.signal.aborted) return;
          timer = setTimeout(
            poll,
            Math.min(interval * 2 ** failures, 12800),
          );
        });
    };
    timer = setTimeout(poll, interval);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [active, reportUrl, shared, watchShared]);
  const submit = async (selectedRole?: ReviewRole, retry = false) => {
    if (working || active) return;
    const key = currentKey.current;
    setWorking(true);
    setError("");
    try {
      if (shared) {
        await api(`${sharedBase}/handoff${selectedRole ? "?role=" + selectedRole : ""}`, {});
        const latest = await api<RoleReport | null>(reportUrl);
        if (alive.current && currentKey.current === key) setReport(latest);
        return;
      }
      const r = await api<RoleReport>(
        retry ? `${path}/${report!.id}/retry` : path,
        retry ? { role: selectedRole } : { ...target, ...(selectedRole ? { role: selectedRole } : {}) },
      );
      if (alive.current && currentKey.current === key) setReport(r);
    } catch (e) {
      if (alive.current && currentKey.current === key)
        setError(
          e instanceof Error ? e.message : "검토를 시작하지 못했습니다.",
        );
    } finally {
      if (alive.current) setWorking(false);
    }
  };
  const agent = report?.agents.find((a) => a.role === role);
  const definition = roles.find((r) => r.id === role)!;
  const done =
    report?.agents.filter((a) => a.status === "completed").length || 0;
  const remaining = roles.filter((r) => !report?.agents.some((a) => a.role === r.id)).length;
  return (
    <div className="role-review-content">
      <div className="eyebrow">
        {proposalId ? `수정안 · 확정본 v${version} 기준` : `확정본 v${version}`}
      </div>
      <h3>{shared ? "IT 상세 검토" : "다섯 관점으로 더 단단한 기획"}</h3>
      {shared && !loading && !error && (!report || report.review_progress) && <p role="status">
        {report?.review_progress ? reviewProgressText(report.review_progress) : "검토 시작 전"}
      </p>}
      <p className="role-intro">
        역할마다 독립적으로 읽고, 근거와 수정 방향을 제안합니다.
      </p>
      <div className="role-selector" role="group" aria-label="검토 역할">
        {roles.map((r) => {
          const a = report?.agents.find((x) => x.role === r.id);
          return (
            <button
              key={r.id}
              className={role === r.id ? "active" : ""}
              onClick={() => setRole(r.id)}
              aria-pressed={role === r.id}
            >
              <span>{r.name}</span>
              {a ? (
                <small className={`agent-status ${a.status}`}>
                  {a.status === "running" && (
                    <LoaderCircle size={10} className="spin" />
                  )}
                  {statuses[a.status]}
                </small>
              ) : (
                <small>미분석</small>
              )}
            </button>
          );
        })}
      </div>
      <div className="role-checklist">
        <strong>{definition.name}가 살펴보는 것</strong>
        <ul>
          {(agent?.result?.reviewed_checks || definition.checks).map((c) => (
            <li key={c}>
              <Check size={12} />
              {c}
            </li>
          ))}
        </ul>
      </div>
      <div className="role-review-actions">
        <button
          className="primary start-role-review"
          disabled={working || loading || disabled || !available || active || remaining === 0}
          onClick={() => submit()}
        >
          <Play size={14} />
          전체 역할 분석
        </button>
        <button
          className="secondary start-role-review"
          disabled={working || loading || disabled || !available || active || !!agent}
          onClick={() => submit(role)}
        >
          <Play size={14} />
          선택한 역할 분석
        </button>
      </div>
      {available && !agent && !loading && (
        <p className="subtle">{definition.name} 역할을 선택했습니다. 선택 분석은 이 역할만 실행합니다.</p>
      )}
      {report && remaining > 0 && (
        <p className="subtle">미분석 {remaining}개 역할은 전체 분석으로 함께 실행하거나 역할별로 분석할 수 있습니다.</p>
      )}
      {!available && (
        <p className="subtle">현업이 기획서를 확정하면 검토할 수 있어요.</p>
      )}
      {disabled && (
        <p className="subtle">{shared ? "이 확정본의 역할 분석 결과를 조회할 수 있습니다." : "직접 편집 중에는 수정안을 먼저 저장해 주세요."}</p>
      )}
      {loading && <p className="subtle">검토 결과를 불러오고 있어요.</p>}
      {error && (
        <p className="role-error" role="alert">
          {error}
        </p>
      )}
      {report && (
        <div className="role-progress" aria-live="polite">
          <span>
            {active && <LoaderCircle size={12} className="spin" />}
            {done}/5 역할 완료
          </span>
          <span>{report.ai_mode === "mock" ? "로컬 데모" : "AI 검토"}</span>
        </div>
      )}
      {!!agent?.attempts?.length && <p className="subtle">검토 시도 {agent.attempts.length}회</p>}
      {agent?.status === "failed" && (
        <div className="role-failure">
          <AlertTriangle size={18} />
          <p>{agent.error}</p>
          <button
            className="secondary"
            disabled={working || active || disabled}
            onClick={() => submit(role, true)}
          >
            <RotateCcw size={13} />이 역할만 재시도
          </button>
        </div>
      )}
      {agent && ["queued", "running"].includes(agent.status) && (
        <p className="role-waiting">
          {definition.name}가 기획 문서와 화면을{" "}
          {agent.status === "queued"
            ? "검토할 차례를 기다리고 있어요."
            : "검토하고 있어요."}
        </p>
      )}
      {agent?.result && agent.status === "completed" && (
        <>
          <p className="role-summary">{agent.result.summary}</p>
          <div className="role-findings">
            {agent.result.findings.length === 0 && (
              <div className="valid-check">
                <Check size={15} />이 관점에서 추가 지적이 없어요.
              </div>
            )}
            {agent.result.findings.map((f, i) => (
              <article className={`role-finding ${f.severity}`} key={i}>
                <span className="finding-severity">
                  {
                    {
                      critical: "중요",
                      warning: "확인 필요",
                      suggestion: "개선 제안",
                    }[f.severity]
                  }
                </span>
                <h4>{f.title}</h4>
                <p>{businessText(f.rationale, itemNames)}</p>
                {removedNotice(f.evidence.length, agent.result!.evidence_removed?.filter((r) => r.finding === i).length || 0)}
                {f.evidence.map((e, j) => (
                  <button
                    className="finding-evidence"
                    key={j}
                    onClick={() => e.quote === undefined
                      ? openCodeEvidence(e.target_id)
                      : onLocate(e.target_id)}
                    title={e.quote === undefined ? "검토 추가 근거 위치 보기" : "관련 항목 보기"}
                  >
                    {e.quote !== undefined ? <q>{businessText(e.quote, itemNames)}</q>
                      : null}
                    <span>
                      {e.quote === undefined ? "코드 근거 상세 보기" : itemNames[e.target_id] || "관련 항목 보기"}
                      <ArrowUpRight size={12} />
                    </span>
                  </button>
                ))}
                <strong className="finding-label">수정 제안</strong>
                <p>{businessText(f.recommendation, itemNames)}</p>
                <strong className="finding-label">수정 후 확인</strong>
                <ul>
                  {f.acceptance.map((a, j) => (
                    <li key={j}>{businessText(a, itemNames)}</li>
                  ))}
                </ul>
              </article>
            ))}
          </div>
        </>
      )}
      {(!!report?.evidence_locations?.length || report?.commit_sha) && (
        <details id="role-code-evidence" className="review-evidence-locations">
          <summary>코드 근거 상세</summary>
          {report?.commit_sha && <p>검토 기준 커밋 <code>{report.commit_sha}</code></p>}
          <ul>
            {report?.evidence_locations?.map((item) => (
              <li key={item.evidence_id} id={`review-evidence-${item.evidence_id}`} tabIndex={-1}>
                <code>{item.path}:{item.start_line}–{item.end_line}</code>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="role-note">
        AI 검토는 기획에 대한 제안입니다. 문서 연결 검사와 승인 조건은 별도로
        적용되며, 검토만으로 기획이 바뀌지 않습니다.
      </p>
    </div>
  );
}
