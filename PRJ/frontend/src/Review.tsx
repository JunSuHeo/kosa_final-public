import { businessNames, businessText, plannerRequestErrorText } from "./businessDisplay";
import { ScreenActions } from "./ScreenActions";
import type { ScreenAction } from "./types";
import HandoffReview from "./HandoffReview";
import PlannerHandoffQuestions from "./PlannerHandoffQuestions";
import { useEffect, useState, type ReactNode } from "react";
import DraftChecklist from "./DraftChecklist";
import { CheckCheck } from "lucide-react";
import type { Change, Proposal, Snapshot, Tab } from "./types";
import RoleReview, { type RoleReviewProps } from "./RoleReview";

const labels: Record<string, string> = {
  target_screen_id: "이동할 화면",
  planning: "업무 기준",
  policies: "업무 정책",
  statement: "업무 기준",
  gaps: "미정 기준",
  scenarios: "검수 시나리오",
  title: "이름",
  label: "표시 문구",
  content: "내용",
  description: "업무 설명",
  actor: "업무 담당자",
  preconditions: "업무 시작 조건",
  steps: "처리 순서",
  exceptions: "예외 처리",
  acceptance: "완료 조건",
  priority: "중요도",
  roles: "업무 담당자",
  platforms: "사용 환경",
  assumptions: "확인할 업무 기준",
  blocks: "화면 구성",
  columns: "표 제목",
  rows: "표 내용",
  device: "사용 화면",
  section: "업무 구분",
};
function readable(value: unknown): string {
  if (value == null) return "없음";
  if (typeof value === "string")
    return (
      (
        {
          P0: "필수",
          P1: "중요",
          P2: "추후",
          desktop: "PC",
          mobile: "모바일",
        } as Record<string, string>
      )[value] || value
    );
  if (Array.isArray(value))
    return value.map(readable).filter(Boolean).join("\n");
  if (typeof value === "object")
    return Object.entries(value as Record<string, unknown>)
      .filter(([key]) => key in labels)
      .map(([key, content]) => `${labels[key]}: ${readable(content)}`)
      .join("\n");
  return String(value);
}
function changedLines(before: unknown, after: unknown, label: string): { label: string; before: string; after: string }[] {
  if (JSON.stringify(before) === JSON.stringify(after)) return [];
  if (Array.isArray(before) && Array.isArray(after)) {
    return Array.from({ length: Math.max(before.length, after.length) }, (_, i) =>
      changedLines(before[i], after[i], label + " · " + (i + 1))).flat();
  }
  if (before && after && typeof before === "object" && typeof after === "object") {
    const old = Object.fromEntries(Object.entries(before));
    const next = Object.fromEntries(Object.entries(after));
    return Object.keys(labels).flatMap(key =>
      changedLines(old[key], next[key], label + " · " + labels[key]));
  }
  return [{label, before: readable(before) || "없음", after: readable(after) || "없음"}];
}
function businessComparison(change: Change) {
  if (change.before && change.after && typeof change.before === "object" && typeof change.after === "object" && !Array.isArray(change.before)) {
    const before = change.before as Record<string, unknown>;
    const after = change.after as Record<string, unknown>;
    return Object.keys(labels).filter((key) => JSON.stringify(before[key]) !== JSON.stringify(after[key]))
      .map((key) => ({ label: labels[key], before: readable(before[key]), after: readable(after[key]) }));
  }
  return [{ label: "업무 내용", before: readable(change.before), after: readable(change.after) }];
}
const metadata: Record<string, string> = {
  planning: "업무 기준과 시나리오",
  "prd:roles": "업무 담당자",
  "prd:platforms": "사용 환경",
  "prd:assumptions": "확인할 업무 기준",
  "prd:title": "기획 이름",
};
function changeTitle(change: Change) {
  const item = (change.after || change.before) as {
    title?: string;
    label?: string;
  } | null;
  return metadata[change.key] || item?.title || item?.label || "업무 처리 경로";
}
function documentItems(snapshot: Snapshot) {
  return [
    ...snapshot.prd.sections.map((x) => ({
      ...x,
      tab: "prd" as Tab,
      description: x.content,
    })),
    ...snapshot.requirements.map((x) => ({ ...x, tab: "features" as Tab })),
    ...snapshot.features.map((x) => ({ ...x, tab: "features" as Tab })),
    ...snapshot.flow.nodes.map((x) => ({
      ...x,
      tab: "flow" as Tab,
      description: x.section,
    })),
    ...snapshot.screens.map((x) => ({
      ...x,
      tab: "wireframes" as Tab,
      description: x.blocks
        .map((b) => b.label)
        .filter(Boolean)
        .join(" · "),
    })),
    ...snapshot.screens.flatMap((x) =>
      x.blocks.map((b) => ({
        id: b.id,
        title: b.label,
        description: "",
        tab: "wireframes" as Tab,
      })),
    ),
  ];
}
function tabForChange(change: Change): Tab {
  const prefix = change.key.split(":")[0];
  return prefix === "prd"
    ? "prd"
    : ["feature", "requirement"].includes(prefix)
      ? "features"
      : prefix === "screen"
        ? "wireframes"
        : "flow";
}

type BusinessProps = {
  projectId: string;
  applyError: string | null;
  refresh: () => Promise<void>;
  proposal: Proposal | null;
  confirmed: Snapshot;
  confirmedActions?: ScreenAction[];
  currentVersion: number;
  onView: (tab: Tab, id?: string) => void;
  onDiscuss: (id?: string) => void;
  onDecide: (decision: "approve" | "reject", ack: boolean) => void;
  canRequestRevision: boolean;
  working: boolean;
  canEdit?: boolean;
  canConfirm?: boolean;
};
function ChangeReview({
  projectId, refresh, applyError,
  proposal,
  confirmed, confirmedActions,
  currentVersion,
  onView,
  onDiscuss,
  onDecide,
  canRequestRevision,
  working,
  canEdit = true,
  canConfirm = true,
  itQuestions,
}: BusinessProps & { itQuestions?: ReactNode }) {
  const snapshot = proposal?.candidate || confirmed;
  const items = documentItems(snapshot);
  const names = {...businessNames(confirmed), ...businessNames(snapshot)};
  const changes =
    proposal?.diff.filter(
      (x) =>
        !["implementation", "design_profile", "source_context"].includes(x.key),
    ) || [];
  const guides: { tab: Tab; title: string; description: string }[] = [
    {
      tab: "prd",
      title: "기획 내용",
      description:
        "현재 업무와 바꾸려는 내용이 요청한 방향과 맞는지 살펴보세요.",
    },
    {
      tab: "features",
      title: "담당자·처리 순서·업무 규칙",
      description:
        "누가 처리하는지, 어떤 순서와 기준으로 처리하는지 확인해 주세요.",
    },
    {
      tab: "flow",
      title: "업무 흐름",
      description:
        "시작부터 완료까지의 순서와 예외 상황에서 이어지는 업무를 살펴보세요.",
    },
    {
      tab: "wireframes",
      title: "화면 시안",
      description: "업무에 필요한 정보와 입력란, 버튼이 있는지 확인해 주세요.",
    },
  ];
  return (
    <>
      <div className="panel-heading">
        <div>
          <CheckCheck size={18} />
          <strong>내용 확인</strong>
        </div>
      </div>
      {!proposal && !currentVersion ? (
        <div className="side-empty">
          <CheckCheck size={30} />
          <h3>아직 확인할 문서가 없어요</h3>
          <p>
            기획 파트너와 업무 초안을 다듬은 뒤 ‘상세 기획 만들기’를 눌러 주세요.
          </p>
          <button className="primary" onClick={() => onDiscuss()}>
            업무 대화로 이동
          </button>
        </div>
      ) : (
        <div
          className="review-content business-review"
          data-proposal-id={proposal?.id || ""}
        >
          <span className="eyebrow">
            {proposal
              ? proposal.base_version
                ? `현업 확인본 v${proposal.base_version} 이후 수정안`
                : "첫 기획 초안"
              : `현업 확인본 v${currentVersion} · 읽기 전용`}
          </span>
          <h3>
            {proposal
              ? "문서를 보며 업무 내용을 확인해 주세요"
              : "마지막으로 저장한 업무 내용이에요"}
          </h3>
          <p>
            {proposal
              ? "요청한 업무가 반영됐는지 살펴보고, 필요한 부분은 기획 파트너와 수정할 수 있어요."
              : "저장된 확인본은 그대로 보관됩니다. 변경이 필요하면 대화로 새 수정안을 만들어 주세요."}
          </p>
          {itQuestions}
          {!proposal && <ScreenActions actions={confirmedActions} />}
          {proposal && applyError && <p role="alert">{plannerRequestErrorText(applyError)} 저장한 답은 남아 있어요.</p>}
          {!!proposal?.preview_omissions?.length && (
            <section className="review-changed">
              <h4>시안에 반영되지 않은 항목</h4>
              <ul>
                {proposal.preview_omissions.map(({ item, reason }) => (
                  <li key={JSON.stringify([item, reason])}><strong>{item}</strong><p>{reason}</p></li>
                ))}
              </ul>
            </section>
          )}
          {proposal && <DraftChecklist projectId={projectId} proposal={proposal} working={working}
            canEdit={canEdit} canConfirm={canConfirm} refresh={refresh} onDecide={onDecide} onScreen={id => onView("wireframes", id)} />}
          {proposal && proposal.review_changes?.length > 0 && <section className="review-changed" id="review-results" tabIndex={-1}>
            <h4>답을 반영한 결과</h4>
            {proposal.review_changes.map(change => <details key={change.key}>
              <summary>{changeTitle(change)}</summary>
              {changedLines(change.before, change.after, changeTitle(change)).map(field => <div key={field.label}>
                <strong>{field.label}</strong>
                <p>반영 전</p><pre>{businessText(field.before || "없음", names)}</pre>
                <p>반영 후</p><pre>{businessText(field.after || "없음", names)}</pre>
              </div>)}
            </details>)}
          </section>}
          {proposal && proposal.base_version > 0 && (
            <section className="review-changed">
              <h4>마지막 확인본에서 달라진 내용</h4>
              {changes.length ? (
                changes.map((change) => (
                  <div className="review-change-row" key={change.key}>
                    <strong>{changeTitle(change)}</strong>
                    <p>
                      {change.kind === "removed"
                        ? "이번 초안에서 제외됐어요. 아래 확인 사항에서 이전 내용을 살펴보세요."
                        : change.kind === "added"
                          ? "이번 초안에 새로 담았어요."
                          : "이번 초안에서 내용이 달라졌어요."}
                    </p>
                    <div className="business-comparison">
                      {businessComparison(change).map((field) => (
                        <section key={field.label}>
                          <h5>{field.label}</h5>
                          <dl>
                            <div><dt>이전 업무</dt><dd>{businessText(field.before || "없음", names)}</dd></div>
                            <div><dt>이번 업무</dt><dd>{businessText(field.after || "없음", names)}</dd></div>
                          </dl>
                        </section>
                      ))}
                    </div>
                    {change.kind !== "removed" && (
                      <button
                        className="text-button"
                        onClick={() =>
                          onView(
                            tabForChange(change),
                            items.find(
                              (x) =>
                                x.id ===
                                change.key.slice(change.key.indexOf(":") + 1),
                            )?.id,
                          )
                        }
                      >
                        내용 보기
                      </button>
                    )}
                  </div>
                ))
              ) : (
                <p>문서의 업무 내용은 마지막 확인본과 같아요.</p>
              )}
            </section>
          )}
          <h4>
            {proposal
              ? proposal.base_version
                ? "전체 문서 살펴보기"
                : "이번에 정리한 업무"
              : "저장한 문서 살펴보기"}
          </h4>
          {guides.map((guide, index) => {
            const entries = items.filter(
              (item) =>
                item.tab === guide.tab &&
                (guide.tab !== "features" ||
                  snapshot.features.some((x) => x.id === item.id)) &&
                (guide.tab !== "wireframes" ||
                  snapshot.screens.some((x) => x.id === item.id)),
            );
            return (
              <section className="review-guide" key={guide.tab}>
                <h4>
                  <span>{index + 1}</span>
                  {guide.title}
                </h4>
                <p>{guide.description}</p>
                <button
                  className="secondary small"
                  onClick={() => onView(guide.tab, entries[0]?.id)}
                >
                  내용 보기
                </button>
                <details>
                  <summary>문서에 담긴 내용</summary>
                  {entries.length ? (
                    entries.map((item) => (
                      <div className="review-document-item" key={item.id}>
                        <strong>{item.title}</strong>
                        <p>
                          {item.description.length > 220
                            ? item.description.slice(0, 220) + "…"
                            : item.description}
                        </p>
                        <div className="review-item-actions">
                          <button
                            className="text-button"
                            onClick={() => onView(item.tab, item.id)}
                          >
                            내용 보기
                          </button>
                          <button
                            className="text-button"
                            disabled={working || !canEdit || !canRequestRevision}
                            onClick={() => onDiscuss(item.id)}
                          >
                            이 내용 수정하기
                          </button>
                        </div>
                      </div>
                    ))
                  ) : (
                    <p>아직 작성된 내용이 없어요.</p>
                  )}
                </details>
              </section>
            );
          })}
          {!proposal && (
            <button
              className="secondary"
              disabled={working || !canEdit || !canRequestRevision}
              onClick={() => onDiscuss()}
            >
              기획 파트너와 수정하기
            </button>
          )}
          {proposal && (
            <>
              <details className="review-diff">
                <summary>자세한 변경 내역</summary>
                <div className="diff-counts">
                  {(["added", "changed", "removed"] as const).map((kind) => (
                    <span key={kind} className={kind}>
                      {
                        { added: "추가", changed: "수정", removed: "삭제" }[
                          kind
                        ]
                      }{" "}
                      {changes.filter((x) => x.kind === kind).length}
                    </span>
                  ))}
                </div>
                <div className="diff-list">
                  {changes.map((change) => (
                    <details key={change.key}>
                      <summary>{changeTitle(change)}</summary>
                      <div className="diff-detail">
                        {change.before != null && (
                          <div className="before">
                            <span>이전 내용</span>
                            <pre>{businessText(readable(change.before), names)}</pre>
                          </div>
                        )}
                        {change.after != null && (
                          <div className="after">
                            <span>이번 내용</span>
                            <pre>{businessText(readable(change.after), names)}</pre>
                          </div>
                        )}
                      </div>
                    </details>
                  ))}
                </div>
              </details>
            </>
          )}
        </div>
      )}
    </>
  );
}
export default function Review(
  props: RoleReviewProps & BusinessProps & { busy: boolean; visit: number; canViewItReview: boolean; canDecide: boolean; canExport: boolean; onHandoffProposal: () => Promise<void> },
) {
  const [view, setView] = useState<"changes" | "roles">("changes");
  useEffect(() => setView("changes"), [props.visit]);
  const confirmed = !props.proposalId && props.version > 0 && !props.disabled;
  const showItReview = props.canViewItReview && confirmed && view === "roles";
  return (
    <>
      {props.canViewItReview && (
        <div className="review-mode" role="group" aria-label="확인 방식">
          <button
            className={showItReview ? "" : "active"}
            onClick={() => setView("changes")}
          >
            업무 내용 확인
          </button>
          <button
            className={showItReview ? "active" : ""}
            disabled={!confirmed}
            title={confirmed ? undefined : "기획서를 확정한 뒤 사용할 수 있습니다."}
            onClick={() => setView("roles")}
          >
            IT 상세 검토
          </button>
        </div>
      )}
      {!showItReview ? (
        <>
          <ChangeReview
            key={props.proposal?.id || "confirmed"}
            {...props}
            working={props.working || props.busy || !!props.disabled}
            itQuestions={confirmed && !props.proposal && props.canEdit !== false && props.version === props.currentVersion && (
              <PlannerHandoffQuestions key={`${props.projectId}:${props.version}`} projectId={props.projectId} version={props.version}
                names={businessNames(props.confirmed)} onProposal={props.onHandoffProposal} />
            )}
          />
        </>
      ) : (
        <div className="it-review-scroll">
          <RoleReview
            key={`${props.projectId}:${props.proposalId || props.version}`}
            {...props}
            itemNames={businessNames(props.confirmed)}
            disabled={props.disabled || props.canEdit === false}
          />
          <HandoffReview key={`${props.projectId}:${props.version}`} projectId={props.projectId} version={props.version}
            canDecide={props.canDecide} canStart={props.canEdit !== false} canExport={props.canExport}
            canAnswer={props.canEdit !== false && !props.proposal && props.version === props.currentVersion}
            onProposal={async () => { await props.onHandoffProposal(); setView("changes"); }} />
        </div>
      )}
    </>
  );
}
