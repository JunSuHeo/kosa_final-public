import RoleReview from "./RoleReview";
import { businessNames } from "./businessDisplay";
import HandoffReview from "./HandoffReview";
import { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ClipboardCheck,
  Braces,
  FileText,
  GitBranch,
  LayoutDashboard,
  LayoutTemplate,
  LoaderCircle,
} from "lucide-react";
import { can, type Identity } from "./accounts";
import ApiSpecView from "./ApiSpecView";
import { Canvas, FeaturesView, Inspector, PrdDocument } from "./Documents";
import type { SharedDetail, SharedRevision, Snapshot, Tab } from "./types";
import { isDenied, isUnauthorized, useSharedResource } from "./useSharedResource";
import Wireframes from "./Wireframes";

type SharedTab = Tab | "api-spec" | "it-review";
const tabs: { id: Tab; label: string; icon: typeof FileText }[] = [
  { id: "prd", label: "기획 내용", icon: FileText },
  { id: "features", label: "기능 상세", icon: LayoutDashboard },
  { id: "flow", label: "업무 흐름", icon: GitBranch },
  { id: "wireframes", label: "화면 시안", icon: LayoutTemplate },
];
const reviewTab = { id: "it-review" as const, label: "IT 상세 검토", icon: ClipboardCheck };
const specTab = { id: "api-spec" as const, label: "API 명세", icon: Braces };
const noop = () => {};
const routeFromURL = () => {
  const query = new URLSearchParams(window.location.search);
  const version = query.get("version") ?? "";
  return {
    version: /^[1-9]\d{0,8}$/.test(version)
      ? Number(version)
      : version === "draft"
        ? version
        : null,
    tab: ([...tabs, specTab, reviewTab].find(({ id }) => id === query.get("tab"))?.id ?? "prd") as SharedTab,
  };
};
function isEmpty(snapshot: Snapshot, tab: Tab) {
  if (tab === "features") return !snapshot.requirements.length && !snapshot.features.length;
  if (tab === "flow") return !snapshot.flow.nodes.length;
  if (tab === "wireframes") return !snapshot.screens.length;
  return !snapshot.prd.sections.length;
}

export default function SharedProject({
  projectId,
  identity,
  onHome,
  onError,
}: {
  projectId: string;
  identity: Identity;
  onHome: () => void;
  onError: (e: unknown) => void;
}) {
  const scope = `${identity.account.id}:${projectId}`;
  const [deniedScope, setDeniedScope] = useState<string | null>(null);
  useEffect(() => {
    const reset = () => setDeniedScope(null);
    window.addEventListener("popstate", reset);
    return () => window.removeEventListener("popstate", reset);
  }, []);
  // Unmounting the content discards both responses, so neither can reappear after a denial.
  return !projectId || deniedScope === scope ? (
    <main className="boot-screen">
      <p role="alert">이 기획을 더 이상 볼 수 없습니다.</p>
      <button className="secondary" onClick={onHome}>
        <ArrowLeft size={15} /> 프로젝트 기획
      </button>
    </main>
  ) : (
    <SharedContent
      key={scope}
      projectId={projectId}
      canReadSpec={can(identity, "specs.read")}
      onHome={onHome}
      onError={onError}
      onDenied={() => setDeniedScope(scope)}
    />
  );
}

function SharedContent({
  projectId,
  canReadSpec,
  onHome,
  onError,
  onDenied,
}: {
  projectId: string;
  canReadSpec: boolean;
  onHome: () => void;
  onError: (e: unknown) => void;
  onDenied: () => void;
}) {
  const [route, setRoute] = useState(routeFromURL);
  const [selected, setSelected] = useState<string | null>(null);
  useEffect(() => {
    const back = () => {
      setRoute(routeFromURL());
      setSelected(null);
    };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, []);
  const go = (key: "version" | "tab", value: string) => {
    const url = new URL(window.location.href);
    url.searchParams.set(key, value);
    if (url.href !== window.location.href) window.history.pushState({}, "", url);
    setRoute(routeFromURL());
    setSelected(null);
  };

  const path = `/api/shared/projects/${encodeURIComponent(projectId)}`;
  const detail = useSharedResource<SharedDetail>(path);
  const plan = detail.data;
  let version: number | "draft" | null = null;
  if (plan) {
    if (typeof route.version === "number") version = route.version;
    else if (plan.draft && (route.version === "draft" || !plan.confirmed)) version = "draft";
    else if (plan.confirmed) version = plan.current_version;
  }
  const isLatest = !!plan?.confirmed && version === plan.current_version;
  const revision = useSharedResource<SharedRevision>(
    typeof version === "number" && !isLatest ? `${path}/revisions/${encodeURIComponent(version)}` : null,
  );
  const published =
    (version === "draft" ? plan?.draft : isLatest ? plan?.confirmed : revision.data?.snapshot) ?? null;
  const snapshot = useMemo<Snapshot | null>(
    () => published && { ...published, design_profile: published.design_profile ?? undefined },
    [published],
  );

  const denied = isDenied(detail.error) || isDenied(revision.error);
  const unauthorized = [detail.error, revision.error].find(isUnauthorized);
  useEffect(() => {
    if (unauthorized) onError(unauthorized);
    if (denied) onDenied();
  }, [denied, unauthorized]);
  if (denied) return null;

  const error = detail.error ?? revision.error;
  const errorNotice = error && (
    <div className="export-guide" role="status">
      <span>{error.message}</span>
      <button
        className="text-button"
        onClick={() => {
          detail.refresh();
          revision.refresh();
        }}
      >
        다시 시도
      </button>
    </div>
  );
  if (!plan)
    return (
      <main className="boot-screen">
        {errorNotice || <LoaderCircle className="spin" size={22} />}
        <button className="secondary" onClick={onHome}>
          <ArrowLeft size={15} /> 프로젝트 기획
        </button>
      </main>
    );
  const specVersion = canReadSpec && plan.assigned && typeof version === "number" ? version : null;
  const reviewVersion = canReadSpec && typeof version === "number" ? version : null;
  const showReview = route.tab === "it-review" && reviewVersion !== null;
  const tab: Tab = route.tab === "it-review" || route.tab === "api-spec" ? "prd" : route.tab;
  const showSpec = route.tab === "api-spec" && specVersion !== null;
  const activeTab = showReview ? "it-review" : showSpec ? "api-spec" : tab;
  return (
    <main className="shared-project">
      <header className="shared-project-header">
        <button className="text-button" onClick={onHome}>
          <ArrowLeft size={15} /> 프로젝트 기획
        </button>
        <h1>{plan.title}</h1>
        <span>{plan.author_name}</span>
        <span className="version-tag">{reviewVersion !== null ? "개발자 검토" : "읽기 전용"}</span>
      </header>
      {version !== null && (
        <div className="shared-project-version">
          <label htmlFor="shared-version">보기</label>
          <select
            id="shared-version"
            value={version}
            onChange={(e) => go("version", e.target.value)}
          >
            {plan.revisions.map((item) => (
              <option key={item.version} value={item.version}>
                확인본 v{item.version}
              </option>
            ))}
            {plan.draft && <option value="draft">작성 중</option>}
          </select>

        </div>
      )}
      {errorNotice}
      <div className="workspace-tabs" role="tablist" aria-label="기획 산출물">
        {[...tabs, ...(reviewVersion !== null ? [reviewTab] : []), ...(specVersion !== null ? [specTab] : [])].map(({ id, label, icon: Icon }) => (
          <button
            role="tab"
            aria-selected={activeTab === id}
            key={id}
            className={activeTab === id ? "active" : ""}
            onClick={() => go("tab", id)}
          >
            <Icon size={15} />
            {label}
          </button>
        ))}
      </div>
      {showReview && snapshot ? (
        <div className="document-scroll it-review-scroll">
          <div className="document-page it-review-page">
          <div className="document-cover">
            <div className="eyebrow">IT 상세 검토</div>
            <h1>{snapshot.prd.title}</h1>
            <p>확정본 v{reviewVersion} · 다섯 역할 검토와 개발 인계</p>
          </div>
          <section className="prd-group it-review-card">
          <RoleReview key={`${projectId}:${reviewVersion}`} shared projectId={projectId} proposalId={null} version={reviewVersion}
            disabled={!isLatest} itemNames={businessNames(snapshot)}
            onLocate={id => {
              const next = snapshot.screens.some(s => s.id === id || s.blocks.some(b => b.id === id)) ? "wireframes"
                : snapshot.flow.nodes.some(n => n.id === id) ? "flow"
                : [...snapshot.features, ...snapshot.requirements].some(i => i.id === id) ? "features" : "prd";
              go("tab", next);
              setSelected(id);
            }} />
          </section>
          <section className="prd-group it-review-card">
          <HandoffReview key={`handoff-${reviewVersion}`} projectId={projectId} version={reviewVersion} shared
            canDecide={isLatest} canStart={isLatest} canExport canAnswer={false} />
          </section>
          </div>
        </div>
      ) : showSpec ? (
        <ApiSpecView
          key={`${projectId}:${specVersion}`}
          projectId={projectId}
          version={specVersion}
          title={snapshot?.prd.title ?? ""}
          features={snapshot?.features ?? []}
          onDenied={(e) => {
            if (isUnauthorized(e)) onError(e);
            onDenied();
          }}
        />
      ) : !snapshot ? (
        <div className="workspace-empty">
          {version === null ? (
            <p>초안 준비 중이에요.</p>
          ) : (
            !error && <LoaderCircle className="spin" size={22} />
          )}
        </div>
      ) : isEmpty(snapshot, tab) ? (
        <div className="workspace-empty">
          <p>이 탭에 표시할 산출물이 없어요.</p>
        </div>
      ) : (
        <div className="workspace-body">
          <div className="artifact-view">
            {tab === "prd" ? (
              <PrdDocument
                snapshot={snapshot}
                editing={false}
                update={noop}
                selected={selected}
                onSelect={noop}
                readOnly
              />
            ) : tab === "features" ? (
              <FeaturesView
                snapshot={snapshot}
                selected={selected}
                onSelect={setSelected}
                editing={false}
                update={noop}
              />
            ) : tab === "flow" ? (
              // Canvas copies the flow into state after rendering, so another flow needs a new canvas.
              <Canvas
                key={`${version}:${JSON.stringify(snapshot.flow)}`}
                snapshot={snapshot}
                mode="flow"
                selected={selected}
                onSelect={setSelected}
                editing={false}
                update={noop}
              />
            ) : (
              <Wireframes
                key={`${projectId}:${version}:${JSON.stringify(snapshot.planning)}`}
                snapshot={snapshot}
                editing={false}
                update={noop}
                focusId={selected}
                onSelectItem={noop}
                onFlow={() => go("tab", "flow")}
                uiRuntime={plan?.ui_runtime}
                readOnly
              />
            )}
          </div>
          {selected && ["features", "flow"].includes(tab) && (
            <Inspector
              snapshot={snapshot}
              selected={selected}
              tab={tab}
              editing={false}
              update={noop}
              onClose={() => setSelected(null)}
              onAsk={noop}
              onTab={(next) => go("tab", next)}
              readOnly
            />
          )}
        </div>
      )}
    </main>
  );
}
