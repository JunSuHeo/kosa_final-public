import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  ArrowRight,
  Check,
  ChevronDown,
  ChevronRight,
  FileText,
  FolderOpen,
  GitBranch,
  GitCompareArrows,
  History,
  Home as HomeIcon,
  Settings2,
  LayoutDashboard,
  LayoutTemplate,
  LoaderCircle,
  MessageSquare,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Pencil,
  Plus,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import { api, ApiError, download } from "./api";
import { plannerRequestErrorText } from "./businessDisplay";
import type {
  Bundle,
  Job,
  Health,
  Panel,
  Project,
  ProjectStart,
  Revision,
  Snapshot,
  BusinessSource as Source,
  PlanningIntent,
  Tab,
} from "./types";
import Chat, { busyStatuses, discussionBlocker } from "./Chat";
import Review from "./Review";
import QuestionFeedback from "./QuestionFeedback";
import Login from "./Login";
import AccountMenu from "./AccountMenu";
import { useWorkspaceWidth } from "./WorkspaceDivider";
import AdminNavigation from "./AdminNavigation";
import UserManagement from "./UserManagement";
import AssignmentSettings from "./AssignmentSettings";
import { useAuth } from "./accounts/useAuth";
import { Canvas, FeaturesView, Inspector, PrdDocument } from "./Documents";
import Wireframes from "./Wireframes";
import { ImplementationDocument } from "./Sources";
import BusinessHome, { Brand, Intake } from "./BusinessHome";
import SharedProject from "./SharedProject";
import SourceSettings from "./SourceSettings";
import CodeGraphView from "./CodeGraph";
import { clearTabDrafts, DRAFT_SAVE_FAILED, readTabDraft, removeTabDraft, tabDraftKey, tabDraftSaveFailed, writeTabDraft } from "./drafts";
import "./journey.css";

type EditorDraft = {
  baseVersion: number;
  proposalId: string | null;
  candidate: boolean;
  snapshot: Snapshot;
};

function rememberFeedbackJob(accountId: string, projectId: string, job: Job) {
  if (job.kind === "generate" && job.base_version === 0) {
    writeTabDraft(tabDraftKey(accountId, "question-feedback", projectId), job.id);
  }
}

const tabs: { id: Tab; label: string; icon: typeof FileText }[] = [
  { id: "prd", label: "기획 내용", icon: FileText },
  { id: "features", label: "기능 상세", icon: LayoutDashboard },
  { id: "flow", label: "업무 흐름", icon: GitBranch },
  { id: "wireframes", label: "화면 시안", icon: LayoutTemplate },
];
function hasArtifact(snapshot: Snapshot, tab: Tab) {
  const content = {
    prd: snapshot.prd.sections.length,
    features: snapshot.requirements.length || snapshot.features.length,
    flow: snapshot.flow.nodes.length,
    wireframes: snapshot.screens.length,
    implementation: snapshot.implementation,
  };
  return Boolean(content[tab]);
}
const panels: { id: Panel; label: string; icon: typeof FileText }[] = [
  { id: "chat", label: "업무 대화", icon: MessageSquare },
  { id: "review", label: "내용 확인", icon: GitCompareArrows },
  { id: "documents", label: "자료", icon: FolderOpen },
  { id: "versions", label: "기록", icon: History },
];
const uuidPattern = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
// null means there is no shared route. An invalid ID becomes "", which opens the denial screen.
const sharedFromURL = () => {
  const id = new URLSearchParams(window.location.search).get("shared");
  return id === null || uuidPattern.test(id) ? id : "";
};
const projectFromURL = () =>
  sharedFromURL() !== null
    ? null
    : new URLSearchParams(window.location.search).get("project");
const projectRoute = () => {
  const query = new URLSearchParams(window.location.search);
  const requestedTab = query.get("tab");
  const tab = requestedTab === "implementation"
    ? requestedTab
    : tabs.find(({ id }) => id === requestedTab)?.id;
  return { tab, review: query.get("review") === "1", confirmed: query.get("confirmed") === "1" };
};
const pageFromURL = () =>
  (sharedFromURL() === null && new URLSearchParams(window.location.search).get("view")) || "home";
function Logo({ compact = false }: { compact?: boolean }) {
  return compact ? <HomeIcon size={23} /> : <Brand />;
}

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const {
    identity,
    authed,
    ready: authReady,
    notice: authNotice,
    login,
    logout,
    allowed,
    recovering,
    unavailable,
    retry,
  } = useAuth(health?.auth_mode);
  const accountRef = useRef(identity?.account.id);
  accountRef.current = identity?.account.id;
  const [adminNavOpen, setAdminNavOpen] = useState(false);
  const [projects, setProjects] = useState<Project[]>([]);
  const [page, setPage] = useState(pageFromURL);
  const [mobileView, setMobileView] = useState<"chat" | "artifacts">(() => projectRoute().tab ? "artifacts" : "chat");
  const [projectId, setProjectId] = useState<string | null>(projectFromURL);
  const [sharedId, setSharedId] = useState<string | null>(sharedFromURL);
  const viewingShared = sharedId !== null;
  const idRef = useRef(projectId);
  idRef.current = projectId;
  const [bundle, setBundle] = useState<Bundle | null>(null);
  const [tab, setTab] = useState<Tab>(() => projectRoute().tab ?? "prd");
  const [panel, setPanel] = useState<Panel>(() => projectRoute().review ? "review" : "chat");
  const [reviewVisit, setReviewVisit] = useState(0);
  const [sideOpen, setSideOpen] = useState(true);
  const [candidate, setCandidate] = useState(true);
  const [historical, setHistorical] = useState<Revision | null>(null);
  const historyRequest = useRef(0);
  const [edit, setEdit] = useState<Snapshot | null>(null);
  const editBasis = useRef<Omit<EditorDraft, "snapshot"> | null>(null);
  const restoredProject = useRef<string | null>(null);
  const enteredProject = useRef<string | null>(null);
  const [staleEdit, setStaleEdit] = useState(false);
  const [hasUnsent, setHasUnsent] = useState(false);
  const [unsentSaveFailed, setUnsentSaveFailed] = useState(false);
  const onUnsentChange = useCallback((pending: boolean, failed: boolean) => {
    setHasUnsent(pending);
    setUnsentSaveFailed(failed);
  }, []);
  // Set by the edit draft writers; read after the edit state update re-renders.
  const editSaveFailed = useRef(false);
  const [selected, setSelected] = useState<string | null>(null);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [exportMenu, setExportMenu] = useState(false);
  const [title, setTitle] = useState("");
  const [feedbackDraft, setFeedbackDraft] = useState<{ projectId: string; proposalId: string; jobId: string } | null>(null);
  const proposalRef = useRef<string | null>(null);
  const generationRequest = useRef(0);
  const logoutRef = useRef(logout);
  logoutRef.current = logout;
  const handleError = useCallback((e: unknown) => {
    if (e instanceof DOMException && e.name === "AbortError") return;
    if (e instanceof ApiError && e.status === 401) {
      void logoutRef.current({ explicit: false });
      setProjects([]);
      setBundle(null);
    }
    setError(e instanceof Error ? e.message : "작업을 완료하지 못했습니다.");
  }, []);
  const run = async (fn: () => Promise<void>) => {
    if (working) return;
    setWorking(true);
    setError("");
    try {
      await fn();
      return true;
    } catch (e) {
      handleError(e);
      return false;
    } finally {
      setWorking(false);
    }
  };
  useEffect(() => {
    const controller = new AbortController();
    api<Health>("/health", undefined, undefined, controller.signal)
      .then((h) => {
        setHealth(h);
      })
      .catch(handleError);
    return () => controller.abort();
  }, [handleError]);
  const refreshProjects = useCallback(async () => {
    const request = generationRequest.current;
    const data = await api<Project[]>("/api/projects");
    if (request === generationRequest.current) setProjects(data);
  }, []);
  const refresh = useCallback(async (signal?: AbortSignal) => {
    const id = idRef.current;
    if (!id) return;
    const request = ++generationRequest.current;
    const result = await api<Bundle>(`/api/projects/${id}`, undefined, undefined, signal);
    if (signal?.aborted || idRef.current !== id || request !== generationRequest.current) return;
    setBundle(result);
    setTitle(result.project.title);
    if (result.proposal?.id && result.proposal.id !== proposalRef.current) {
      setCandidate(!projectRoute().confirmed || proposalRef.current !== null);
      setHistorical(null);
      proposalRef.current = result.proposal.id;
    }
  }, []);
  useEffect(() => {
    if (authed && !viewingShared && allowed("plans.read")) refreshProjects().catch(handleError);
    if (!authed) {
      generationRequest.current++;
      historyRequest.current++;
      setProjects([]);
      setBundle(null);
      setEdit(null);
      setHistorical(null);
      setSelected(null);
      setAdminNavOpen(false);
    }
  }, [
    authed,
    viewingShared,
    identity?.account.id,
    identity?.policy,
    refreshProjects,
    handleError,
  ]);
  useEffect(() => {
    setBundle(null);
    setFeedbackDraft(null);
    setHistorical(null);
    setEdit(null);
    setSelected(null);
    setCandidate(!projectRoute().confirmed);
    restoredProject.current = null;
    enteredProject.current = null;
    editSaveFailed.current = false;
    setStaleEdit(false);
    setHasUnsent(false);
    setUnsentSaveFailed(false);
    proposalRef.current = null;
    historyRequest.current++;
    if (projectId && authed && allowed("plans.read"))
      refresh().catch(handleError);
  }, [projectId, authed, identity?.account.id, refresh, handleError]);
  const editorKey = identity && projectId
    ? tabDraftKey(identity.account.id, "edit", projectId) : null;
  useEffect(() => {
    if (!bundle || bundle.project.id !== projectId || !editorKey || restoredProject.current === editorKey) return;
    restoredProject.current = editorKey;
    const saved = readTabDraft<EditorDraft | null>(editorKey, null);
    if (!saved?.snapshot?.prd || !Array.isArray(saved.snapshot.prd.sections)) return;
    if (saved.baseVersion !== bundle.project.current_version ||
        saved.proposalId !== (bundle.proposal?.id || null)) {
      setStaleEdit(true);
      return;
    }
    editBasis.current = saved;
    editSaveFailed.current = tabDraftSaveFailed(editorKey);
    setCandidate(saved.candidate);
    setEdit(saved.snapshot);
  }, [bundle, editorKey, projectId]);
  useEffect(() => {
    if (!bundle || bundle.project.id !== projectId || !editorKey || enteredProject.current === editorKey) return;
    enteredProject.current = editorKey;
    const active = bundle.job && busyStatuses.includes(bundle.job.status);
    if (!projectRoute().confirmed && bundle.proposal && !active && bundle.job?.status !== "failed" && !readTabDraft(editorKey, null)) {
      setPanel("review");
      setSideOpen(true);
      setCandidate(true);
    }
  }, [bundle, editorKey, projectId]);
  useEffect(() => {
    if (!authed || !projectId || !allowed("plans.read")) return;
    void refresh().catch(handleError);
  }, [authed, projectId, identity?.policy, refresh, handleError]);
  const busy = !!bundle?.job && busyStatuses.includes(bundle.job.status);
  useEffect(() => {
    if (
      !projectId ||
      !authed ||
      !busy ||
      bundle?.job?.status === "awaiting_answers"
    )
      return;
    const controller = new AbortController();
    // Starting another refresh before this one settles would discard its response.
    async function poll() {
      try {
        await refresh(controller.signal);
      } catch (error) {
        if (!controller.signal.aborted) handleError(error);
      }
      if (!controller.signal.aborted) timer = window.setTimeout(poll, 1300);
    }
    let timer = window.setTimeout(poll, 1300);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [projectId, authed, identity?.account.id, busy, bundle?.job?.id, bundle?.job?.status, refresh, handleError]);
  useEffect(() => {
    const back = () => {
      idRef.current = projectFromURL();
      setProjectId(projectFromURL());
      setSharedId(sharedFromURL());
      setPage(pageFromURL());
      const route = projectRoute();
      setTab(route.tab ?? "prd");
      setPanel(route.review ? "review" : "chat");
      setMobileView(route.tab ? "artifacts" : "chat");
      if (!edit) {
        setCandidate(!route.confirmed);
        setHistorical(null);
      }
      setSelected(null);
      setExportMenu(false);
      setSideOpen(true);
    };
    window.addEventListener("popstate", back);
    return () => window.removeEventListener("popstate", back);
  }, [edit]);
  const navigate = (id: string | null, origin?: Project, confirmed = false, replace = false) => {
    const source = origin?.source_id;
    window.history[replace ? "replaceState" : "pushState"](
      {},
      "",
      id
        ? `/?project=${id}${confirmed ? "&confirmed=1&tab=prd" : ""}`
        : source
          ? `/?source=${source}&from=${origin.id}`
          : "/",
    );
    idRef.current = id;
    setProjectId(id);
    setSharedId(null);
    setPage("home");
    setMobileView(confirmed ? "artifacts" : "chat");
    setTab("prd");
    setPanel("chat");
    setSideOpen(true);
    setError("");
    if (!id) refreshProjects().catch(handleError);
  };
  const openPage = (next: string, source?: Source, intent?: PlanningIntent) => {
    window.history.pushState(
      {},
      "",
      next === "home"
        ? "/"
        : `/?view=${next}${source ? `&source=${source.id}&intent=${intent || "improve"}` : ""}`,
    );
    idRef.current = null;
    setProjectId(null);
    setSharedId(null);
    setPage(next);
    setError("");
    if (next === "home") refreshProjects().catch(handleError);
  };
  const openShared = (id: string, itReview: boolean) => {
    window.history.pushState({}, "", `/?shared=${id}${itReview ? "&tab=it-review" : ""}`);
    idRef.current = null;
    setProjectId(null);
    setSharedId(id);
    setPage("home");
    setError("");
  };
  useEffect(() => {
    if (!authed || !health) return;
    const needed =
      page === "accounts"
        ? "accounts.manage"
        : page === "permissions"
          ? "roles.manage"
          : page === "audit"
            ? "audit.read"
            : page === "assignments"
              ? "sources.assign"
              : page === "settings" || page === "graph"
                ? "sources.manage"
                : page === "intake"
                  ? "plans.create"
                  : projectId || viewingShared
                    ? "plans.read"
                    : null;
    if (needed && !allowed(needed)) {
      window.history.replaceState({}, "", "/");
      idRef.current = null;
      setProjectId(null);
      setSharedId(null);
      setPage("home");
      setBundle(null);
      setEdit(null);
      setError("이 화면을 사용할 권한이 없어 업무 홈으로 이동했습니다.");
    }
  }, [authed, health, page, projectId, viewingShared, identity]);
  const create = async (idea: string, source: Source, intent: PlanningIntent, attachmentIds: string[] = []) => {
    let started = false;
    const ok = await run(async () => {
      const owner = identity!.account.id;
      const key = tabDraftKey(owner, "intake", source.id);
      const payload = {
        idea,
        attachment_ids: attachmentIds,
        source_id: source.id,
        code_snapshot_id: source.published_snapshot_id,
        source_publication_id: source.publication_id,
        start_mode: "conversation",
        planning_intent: intent,
      };
      const draft = readTabDraft<{ text: string; intent: PlanningIntent; operation?: { id: string; payload: typeof payload } }>(key, { text: idea, intent });
      const operation = draft.operation && JSON.stringify(draft.operation.payload) === JSON.stringify(payload)
        ? draft.operation : { id: crypto.randomUUID(), payload };
      writeTabDraft(key, { ...draft, operation });
      const p = await api<Project | ProjectStart>("/api/projects", { id: operation.id, ...operation.payload });
      if ("status" in p) {
        // 202: the worker finds the related code and creates the project; Intake polls this accepted operation.
        writeTabDraft(key, { ...draft, operation: { ...operation, accepted: true } });
        started = true;
        return;
      }
      // POST success is authoritative; list refresh must not turn it into a retry.
      openStarted(owner, source.id, p.id);
    });
    return ok ? (started ? "started" : "done") : false;
  };
  const openStarted = (owner: string, sourceId: string, id: string) => {
    if (accountRef.current !== owner) return;
    const current = new URLSearchParams(location.search);
    if (!idRef.current && current.get("view") === "intake" && current.get("source") === sourceId)
      navigate(id, undefined, false, true);
    void refreshProjects().catch(handleError);
  };
  const update = (fn: (s: Snapshot) => void) =>
    setEdit((previous) => {
      if (!previous) return previous;
      const next = structuredClone(previous);
      fn(next);
      if (editorKey && editBasis.current)
        editSaveFailed.current = !writeTabDraft(editorKey, { ...editBasis.current, snapshot: next });
      return next;
    });
  const setArtifactRoute = (next: Tab | null, review: boolean, confirmed = false, replace = false) => {
    if (!projectId) return;
    const url = new URL(window.location.href);
    if (next) url.searchParams.set("tab", next);
    else url.searchParams.delete("tab");
    if (review) url.searchParams.set("review", "1");
    else url.searchParams.delete("review");
    if (confirmed) url.searchParams.set("confirmed", "1");
    else url.searchParams.delete("confirmed");
    if (url.href !== window.location.href) {
      window.history[replace ? "replaceState" : "pushState"]({}, "", url);
    }
  };
  const changeTab = (next: Tab, confirmed = !candidate) => {
    setArtifactRoute(next, panel === "review", confirmed);
    setTab(next);
    setSelected(null);
    setExportMenu(false);
  };
  const snapshot =
    edit ||
    historical?.snapshot ||
    (candidate && bundle?.proposal
      ? bundle.proposal.candidate
      : bundle?.revision.snapshot);
  const basis = snapshot?.source_context;
  const visibleTabs = tabs;
  const isPast =
    !!historical && historical.version !== bundle?.project.current_version;
  const visibleVersion =
    historical?.version ?? bundle?.project.current_version ?? 0;
  const viewIsCandidate = !!bundle?.proposal && candidate && !historical;
  // A first draft shown while its job still checks and repairs it (worker show_draft): view only until it ends.
  const draftFinishing = !!bundle?.proposal && !!bundle.job && bundle.proposal.job_id === bundle.job.id &&
    ["queued", "running"].includes(bundle.job.status);
  const hasDraftBasis = !!bundle?.proposal || (bundle?.project.current_version ?? 0) > 0;
  const afterDraft = bundle?.ai_revision?.has_draft ?? hasDraftBasis;
  const draftBlocker = discussionBlocker(bundle?.job);
  const canRequestRevision = afterDraft && hasDraftBasis;
  const canGiveFeedback = allowed("plans.edit");
  const feedbackTarget = bundle?.question_feedback;
  useEffect(() => {
    if (!identity || !projectId || bundle?.project.id !== projectId || !bundle.job || !canGiveFeedback) return;
    const job = bundle.job;
    if (!feedbackTarget || !viewIsCandidate || job.status !== "waiting_review") return;
    const key = tabDraftKey(identity.account.id, "question-feedback", projectId);
    if (readTabDraft(key, "") !== job.id) return;
    removeTabDraft(key);
    setFeedbackDraft({ projectId, proposalId: feedbackTarget.proposal_id, jobId: job.id });
  }, [identity, projectId, bundle, canGiveFeedback, feedbackTarget, viewIsCandidate]);
  const hasAnyArtifact =
    snapshot && visibleTabs.some(({ id }) => hasArtifact(snapshot, id));
  const persistedArtifact = [bundle?.proposal?.candidate, bundle?.revision.snapshot]
    .some((value) => value && visibleTabs.some(({ id }) => hasArtifact(value, id)));
  const conversationStage = !persistedArtifact && !edit;
  const workspaceWidth = useWorkspaceWidth(conversationStage ? "conversation" : "documents");
  const confirmedWithPending = !!bundle?.proposal && !viewIsCandidate;
  const availablePanels = conversationStage ? panels.filter(item => item.id === "chat") : panels;
  const startEditing = () => {
    if (!snapshot || !bundle || !editorKey || confirmedWithPending) return;
    editBasis.current = {
      baseVersion: bundle.project.current_version,
      proposalId: bundle.proposal?.id || null,
      candidate: viewIsCandidate,
    };
    const draft = structuredClone(snapshot);
    editSaveFailed.current = !writeTabDraft(editorKey, { ...editBasis.current, snapshot: draft });
    setStaleEdit(false);
    setEdit(draft);
  };
  const discardEdit = () => {
    if (editorKey) removeTabDraft(editorKey);
    editBasis.current = null;
    editSaveFailed.current = false;
    setEdit(null);
    setStaleEdit(false);
  };
  const showReviewGuide = () => {
    setReviewVisit((value) => value + 1);
    setPanel("review");
    setSideOpen(true);
    setMobileView("chat");
  };
  const openReview = () => {
    if (edit) return;
    historyRequest.current++;
    setHistorical(null);
    setCandidate(!!bundle?.proposal);
    setSelected(null);
    setArtifactRoute(null, true, false, panel !== "review");
    setTab("prd");
    showReviewGuide();
  };
  const openDraft = () => {
    const draft = bundle?.proposal?.candidate;
    if (!draft || edit) return;
    historyRequest.current++;
    setHistorical(null);
    setCandidate(true);
    const firstAvailable = visibleTabs.find(({ id }) => hasArtifact(draft, id));
    if (!hasArtifact(draft, tab) && firstAvailable)
      changeTab(firstAvailable.id, false);
    else if (projectRoute().tab) setArtifactRoute(tab, panel === "review");
    if (!firstAvailable) openReview();
  };
  const shownDraft = useRef<string | null>(null);
  useEffect(() => {
    // Open the shown draft once instead of leaving the progress view up until post-processing ends.
    const id = draftFinishing ? bundle?.proposal?.id : null;
    if (!id || shownDraft.current === id || edit || historical) return;
    shownDraft.current = id;
    if (!candidate) openDraft();
  });
  const viewReviewDocument = (next: Tab, id?: string) => {
    if (edit) return;
    historyRequest.current++;
    setHistorical(null);
    setCandidate(!!bundle?.proposal);
    setArtifactRoute(next, true);
    setTab(next);
    setSelected(id || null);
    setMobileView("artifacts");
  };
  const discussReviewItem = (id?: string) => {
    if (edit || busy || working) return;
    historyRequest.current++;
    setHistorical(null);
    setCandidate(!!bundle?.proposal);
    setSelected(id || null);
    setPanel("chat");
    setSideOpen(true);
    setMobileView("chat");
  };
  const select = (id: string) => {
    setSelected(id || null);
  };
  useEffect(() => {
    if (
      basis?.source_id &&
      bundle?.source_access?.can_manage &&
      allowed("sources.manage")
    )
      void api(`/api/sources/${basis.source_id}/check`, {}).catch(handleError);
  }, [
    basis?.source_id,
    bundle?.source_access?.can_manage,
    identity?.policy,
    handleError,
  ]);
  useEffect(() => {
    if (
      panel === "review" &&
      ["prd", "features", "implementation"].includes(tab) &&
      selected
    ) {
      document
        .getElementById(selected)
        ?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, [panel, tab, selected, snapshot, mobileView]);
  const selectedItem =
    selected && snapshot
      ? [
          ...snapshot.prd.sections,
          ...snapshot.requirements,
          ...snapshot.features,
          ...snapshot.flow.nodes,
          ...snapshot.screens,
          ...snapshot.screens.flatMap((s) =>
            s.blocks.map((b) => ({ id: b.id, title: b.label })),
          ),
        ].find((x) => x.id === selected)
      : null;
  const submitAnswers = async (answers: Record<string, string>) =>
    !!(await run(async () => {
      if (!bundle?.job || !projectId || !identity) return;
      const owner = identity!.account.id;
      const id = projectId;
      const accepted = await api<Job>(`/api/projects/${projectId}/jobs/${bundle.job.id}/answers`, {
        base_version: bundle.job.base_version,
        answers,
        question_round: bundle.job.partial.question_round || null,
      });
      if (accountRef.current === owner && idRef.current === id) {
        rememberFeedbackJob(owner, id, accepted);
        setBundle((previous) => previous && previous.project.id === id ? { ...previous, job: accepted } : previous);
        await refresh().catch(handleError);
      }
    }));
  const send = async (request: string, onAccepted?: () => void, targetId = selectedItem?.id || null, attachmentIds: string[] = []) =>
    !!(await run(async () => {
      if (!bundle || !projectId || !identity || (afterDraft && !canRequestRevision)) return;
      const owner = identity.account.id;
      const id = projectId;
      const kind = afterDraft ? "revise" : "discuss";
      const key = tabDraftKey(`${owner}:${id}`, "request", kind);
      const payload = {
        base_version: bundle.project.current_version,
        kind,
        request,
        attachment_ids: attachmentIds,
        target_id: targetId,
        base_proposal_id: bundle.proposal?.id || null,
      };
      const previous = readTabDraft<{ id: string; payload: typeof payload } | null>(key, null);
      const operation = previous && JSON.stringify(previous.payload) === JSON.stringify(payload)
        ? previous : { id: crypto.randomUUID(), payload };
      writeTabDraft(key, operation);
      const accepted = await api<Job>(`/api/projects/${id}/jobs`, { id: operation.id, ...operation.payload });
      removeTabDraft(key);
      onAccepted?.();
      if (accountRef.current === owner && idRef.current === id) {
        setBundle((previous) => previous && previous.project.id === id ? { ...previous, job: accepted } : previous);
        await refresh().catch(handleError);
      }
    }));
  const blockUnsentInput = () => {
    const pending = identity && projectId && readTabDraft(
      tabDraftKey(`${identity.account.id}:${projectId}`, "chat", "input"), "",
    ).trim();
    const questions = bundle?.job?.partial.discussion as { questions?: { key: string }[] } | undefined;
    const pendingQuestion = identity && projectId && questions?.questions?.some((question) => {
      const saved = readTabDraft<{ choice: string | null; custom: string; sent: boolean } | null>(
        tabDraftKey(`${identity.account.id}:${projectId}`, "dialogue", `${bundle!.job!.id}:${question.key}`), null,
      );
      return saved && !saved.sent && !!(saved.choice || saved.custom.trim());
    });
    if (hasUnsent || pending || pendingQuestion) {
      setError("입력한 내용을 먼저 보내 주세요.");
      setPanel("chat");
      setSideOpen(true);
      setMobileView("chat");
      return true;
    }
    return false;
  };
  const writeDraft = () => {
    if (afterDraft) return Promise.resolve(false);
    if (blockUnsentInput()) return Promise.resolve(false);
    return run(async () => {
      if (!bundle || !identity || !projectId) return;
      const owner = identity.account.id;
      const id = projectId;
      const key = tabDraftKey(`${owner}:${id}`, "request", "generate");
      const request = bundle.messages.filter((message) => message.role === "user").at(-1)
        ?.content || bundle.project.idea;
      const payload = {
        base_version: bundle.project.current_version,
        kind: "generate",
        request,
        target_id: selectedItem?.id || null,
        base_proposal_id: bundle.proposal?.id || null,
      };
      const previous = readTabDraft<{ id: string; payload: typeof payload } | null>(key, null);
      const operation = previous && JSON.stringify(previous.payload) === JSON.stringify(payload)
        ? previous : { id: crypto.randomUUID(), payload };
      writeTabDraft(key, operation);
      const path = `/api/projects/${id}/jobs`;
      const body = { id: operation.id, ...operation.payload };
      let accepted: Job;
      try {
        accepted = await api<Job>(path, body);
      } catch (error) {
        if (!(error instanceof ApiError) || error.code !== "generation_model_consent_required") throw error;
        const model = await api<Health>("/health");
        if (!window.confirm(
          `이번 상세 기획에 ${model.provider}의 ${model.model}을 사용합니다. 기존 대화와 기획에 필요한 연결 업무의 자료를 이 AI에 보내도 될까요?`,
        )) return;
        accepted = await api<Job>(path, { ...body, confirm_generation_model: { provider: model.provider, model: model.model } });
      }
      removeTabDraft(key);
      if (accountRef.current !== owner || idRef.current !== id) return;
      rememberFeedbackJob(owner, id, accepted);
      setBundle((previous) => previous && previous.project.id === id ? { ...previous, job: accepted } : previous);
      setPanel("chat");
      setSideOpen(true);
      await refresh().catch(handleError);
    });
  };
  const retryJob = () => {
    if (blockUnsentInput()) return Promise.resolve(false);
    return run(async () => {
      if (!bundle?.job || !identity || !projectId) return;
      const owner = identity.account.id;
      const id = projectId;
      const job = bundle.job;
      const key = tabDraftKey(`${owner}:${id}`, "request", `retry:${job.id}`);
      const payload = {
        base_version: bundle.project.current_version,
        kind: job.kind,
        base_proposal_id: job.base_proposal_id || null,
        target_id: (job.partial.target_id as string | null) || null,
        request: job.request || bundle.project.idea,
      };
      const previous = readTabDraft<{ id: string; payload: typeof payload } | null>(key, null);
      const operation = previous && JSON.stringify(previous.payload) === JSON.stringify(payload)
        ? previous : { id: crypto.randomUUID(), payload };
      writeTabDraft(key, operation);
      const accepted = await api<Job>(`/api/projects/${id}/jobs`, { id: operation.id, ...operation.payload });
      removeTabDraft(key);
      if (accountRef.current !== owner || idRef.current !== id) return;
      rememberFeedbackJob(owner, id, accepted);
      setBundle((previous) => previous && previous.project.id === id ? { ...previous, job: accepted } : previous);
      await refresh().catch(handleError);
    });
  };
  const decide = (decision: "approve" | "reject", ack: boolean) =>
    run(async () => {
      if (!bundle?.proposal || !identity) return;
      const owner = identity.account.id;
      const id = projectId;
      await api(
        `/api/projects/${projectId}/proposals/${bundle.proposal.id}/${decision}`,
        {
          expected_version: bundle.project.current_version,
          acknowledge_warnings: ack,
          review_token: bundle.proposal.review_token,
        },
      );
      if (accountRef.current !== owner || idRef.current !== id) return;
      setCandidate(false);
      setHistorical(null);
      setEdit(null);
      setSelected(null);
      await refresh();
      await refreshProjects();
    });
  const save = () =>
    run(async () => {
      if (!edit || !bundle || !editorKey || !identity) return;
      const owner = identity.account.id;
      const id = projectId;
      const savedEditorKey = editorKey;
      if (editBasis.current?.baseVersion !== bundle.project.current_version ||
          editBasis.current?.proposalId !== (bundle.proposal?.id || null)) {
        setStaleEdit(true);
        setEdit(null);
        return;
      }
      await api(`/api/projects/${projectId}/proposals`, {
        base_version: editBasis.current.baseVersion,
        snapshot: edit,
        base_proposal_id: editBasis.current?.proposalId || null,
        summary: "문서와 화면 직접 편집",
      });
      removeTabDraft(savedEditorKey);
      if (accountRef.current !== owner || idRef.current !== id) return;
      editBasis.current = null;
      setEdit(null);
      setStaleEdit(false);
      setSelected(null);
      setTab("prd");
      showReviewGuide();
      await refresh();
    });
  const past = (version: number) =>
    run(async () => {
      const request = ++historyRequest.current;
      const id = projectId;
      const rev = await api<Revision>(
        `/api/projects/${id}/revisions/${version}`,
      );
      if (request !== historyRequest.current || id !== idRef.current) return;
      setHistorical(rev);
      setCandidate(false);
      setEdit(null);
      setSelected(null);
    });
  const exportFile = (format: "pdf" | "spec") =>
    run(async () => {
      await download(
        `/api/projects/${projectId}/revisions/${visibleVersion}/export?format=${format}`,
      );
      setExportMenu(false);
    });
  if (!health || !authReady)
    return (
      <div className="boot-screen">
        <Logo />
        <LoaderCircle className="spin" size={22} />
        {error && (
          <div role="alert">
            {error}
            <button
              className="secondary"
              onClick={() => window.location.reload()}
            >
              다시 연결
            </button>
          </div>
        )}
      </div>
    );
  if (!authed)
    if (unavailable)
      return (
        <main className="boot-screen" aria-busy={recovering}>
          <Logo />
          <p role="alert">{authNotice || "로그인 상태를 확인하지 못했습니다. 다시 연결해 주세요."}</p>
          <button className="primary" disabled={recovering} onClick={() => void retry()}>
            {recovering ? "연결 확인 중…" : "다시 연결"}
          </button>
        </main>
      );
  if (!authed)
    return (
      <Login
        notice={error || authNotice}
        onLogin={async (identifier, password) => {
          setError("");
          await login(identifier, password);
        }}
      />
    );
  const accountMenu = (
    <AccountMenu
      name={identity?.account.loginId || "내 계정"}
      displayName={identity?.account.name}
      role={identity?.account.role}
      onLogout={() => {
        clearTabDrafts();
        void logout().then(() => window.location.replace("/"));
      }}
    />
  );
  const navigation =
    allowed("accounts.manage") ? (
      <button
        className="admin-navigation-toggle"
        aria-label="관리자 메뉴 열기"
        aria-expanded={adminNavOpen}
        onClick={() => setAdminNavOpen(true)}
      >
        <Menu size={22} />
      </button>
    ) : null;
  const editable =
    allowed("plans.edit") && bundle?.source_access?.can_use !== false;
  return (
    <>
      {authed && unavailable && (
        <div className="connection-notice" role="status">
          <span>{authNotice || "연결을 확인하고 있습니다. 작성 중인 내용은 유지됩니다."}</span>
          <button disabled={recovering} onClick={() => void retry()}>
            {recovering ? "연결 확인 중…" : "다시 연결"}
          </button>
        </div>
      )}
      {adminNavOpen && navigation && (
        <AdminNavigation
          page={page}
          onClose={() => setAdminNavOpen(false)}
          onNavigate={(next) => {
            setAdminNavOpen(false);
            openPage(next);
          }}
        />
      )}
      {error && (
        <div className="error-toast" role="alert">
          <span>{bundle && (panel === "chat" || panel === "review") ? plannerRequestErrorText(error) : error}</span>
          <button aria-label="오류 알림 닫기" onClick={() => setError("")}>
            <X size={15} />
          </button>
        </div>
      )}
      {sharedId !== null && identity && allowed("plans.read") ? (
        <SharedProject
          projectId={sharedId}
          identity={identity}
          onHome={() => openPage("home")}
          onError={handleError}
        />
      ) : !projectId ? (
        ["accounts", "permissions", "audit"].includes(page) &&
        identity &&
        allowed("accounts.manage") ? (
          <UserManagement
            page={page}
            identity={identity}
            navigation={navigation}
            accountMenu={accountMenu}
            onHome={() => openPage("home")}
            onError={handleError}
          />
        ) : page === "assignments" && allowed("sources.assign") ? (
          <AssignmentSettings
            navigation={navigation}
            accountMenu={accountMenu}
            onHome={() => openPage("home")}
            onError={handleError}
          />
        ) : page === "settings" && allowed("sources.manage") ? (
          <SourceSettings
            currentAccountId={identity!.account.id}
            onAssignments={
              allowed("sources.assign")
                ? () => openPage("assignments")
                : undefined
            }
            onCodeGraph={() => openPage("graph")}
            navigation={navigation}
            accountMenu={accountMenu}
            onHome={() => openPage("home")}
            onError={handleError}
          />
        ) : page === "graph" && allowed("sources.manage") ? (
          <CodeGraphView
            navigation={navigation}
            accountMenu={accountMenu}
            onHome={() => openPage("home")}
            onSettings={() => openPage("settings")}
            onError={handleError}
          />
        ) : page === "intake" && allowed("plans.create") ? (
          <Intake
            key={`${identity!.account.id}:${new URLSearchParams(location.search).get("source") || "none"}`}
            draftOwner={identity!.account.id}
            navigation={navigation}
            accountMenu={accountMenu}
            health={health}
            onHome={() => openPage("home")}
            onCreate={create}
            onStarted={(sourceId, id) => openStarted(identity!.account.id, sourceId, id)}
            onError={handleError}
            working={working}
          />
        ) : (
          <BusinessHome
            identity={identity!}
            navigation={navigation}
            accountMenu={accountMenu}
            canCreate={allowed("plans.create")}
            canManage={allowed("sources.manage")}
            canAssign={allowed("sources.assign")}
            canRead={allowed("plans.read")}
            projects={projects}
            health={health}
            onOpen={(id, confirmed) => navigate(id, undefined, confirmed)}
            onOpenShared={openShared}
            onStart={(source, intent) => openPage("intake", source, intent)}
            onSettings={() =>
              openPage(allowed("sources.manage") ? "settings" : "assignments")
            }
            onError={handleError}
          />
        )
      ) : !bundle || !snapshot ? (
        <div className="boot-screen">
          <Logo />
          <LoaderCircle className="spin" />
          <button className="secondary" onClick={() => navigate(null)}>
            프로젝트 목록
          </button>
        </div>
      ) : (
        <div
          className="studio"
          data-stage={conversationStage ? "conversation" : "documents"}
          data-mobile-view={mobileView}
          data-wire-review={panel === "review" && tab === "wireframes" && !edit && !isPast}
          data-resizing={workspaceWidth.resizing}
          style={workspaceWidth.style}
        >
          <div className="mobile-switch">
            {navigation}
            <button aria-label="업무 선택" onClick={() => navigate(null)}>
              <HomeIcon size={20} />
            </button>
            <strong>{title}</strong>
            <button
              className={mobileView === "chat" ? "active" : ""}
              onClick={() => {
                setMobileView("chat");
                setSideOpen(true);
              }}
            >
              대화
            </button>
            <button
              className={mobileView === "artifacts" ? "active" : ""}
              onClick={() => setMobileView("artifacts")}
            >
              산출물
            </button>
            <select
              aria-label="기획 도구"
              value={panel}
              onChange={(e) => {
                if (e.target.value === "review") openReview();
                else {
                  setPanel(e.target.value as Panel);
                  setSideOpen(true);
                  setMobileView("chat");
                }
              }}
            >
              {availablePanels.map((item) => (
                <option value={item.id} key={item.id}>
                  {item.label}
                </option>
              ))}
            </select>
            {accountMenu}
          </div>
          <nav className="rail" aria-label="작업 도구">
            {navigation}
            <button
              className="rail-logo"
              aria-label="프로젝트 목록"
              onClick={() => navigate(null)}
            >
              <Logo compact />
            </button>
            <div className="rail-items">
              {availablePanels.map(({ id, label, icon: Icon }) => (
                <button
                  className={panel === id && sideOpen ? "active" : ""}
                  key={id}
                  onClick={() => {
                    if (id === "review") openReview();
                    else {
                      setPanel(id);
                      setSideOpen(panel !== id || !sideOpen);
                    }
                  }}
                  title={label}
                  aria-label={label}
                >
                  <Icon size={21} />
                  <span>{label}</span>
                  {id === "review" && bundle.proposal && (
                    <i className="notification-dot" />
                  )}
                </button>
              ))}
            </div>
            <div className="rail-bottom">
              <button
                aria-label="새 프로젝트"
                onClick={() => navigate(null)}
                title="새 프로젝트"
              >
                <Plus size={21} />
                <span>새 기획</span>
              </button>
              <div
                className="avatar"
                title="로그인됨"
              >
                나
              </div>
            </div>
          </nav>
          {sideOpen && (
            <aside className="side-panel">
              {bundle.source_access?.can_use === false && (
                <p className="access-notice">
                  업무 배정이 해제되어 새 대화와 생성을 진행할 수 없습니다. 기존
                  문서 조회와 확인본 내보내기는 가능합니다.
                </p>
              )}
              {!allowed("plans.edit") && (
                <p className="access-notice">
                  기획 수정 권한이 없습니다. 관리자에게 문의해 주세요.
                </p>
              )}
              {panel === "chat" ? (
                <Chat
                  key={bundle.project.id}
                  bundle={bundle}
                  onGenerate={() => void writeDraft()}
                  afterDraft={afterDraft}
                  canRequestRevision={canRequestRevision}
                  disabled={!!edit || isPast || !editable}
                  health={health}
                  selected={selectedItem || null}
                  onClear={() => setSelected(null)}
                  onSend={(text, onAccepted, ids) => send(text, onAccepted, selectedItem?.id || null, ids)}
                  onAnswer={submitAnswers}
                  onCancel={() =>
                    run(async () => {
                      await api(
                        `/api/projects/${projectId}/jobs/${bundle.job!.id}/cancel`,
                        {},
                      );
                      await refresh();
                    })
                  }
                  onReview={openReview}
                  onRetry={() => void retryJob()}
                  working={working}
                  draftScope={`${identity!.account.id}:${bundle.project.id}`}
                  onUnsentChange={onUnsentChange}
                />
              ) : panel === "review" ? (
                <Review
                  refresh={refresh}
                  applyError={!bundle.proposal?.screen_checks?.length && bundle.job?.status === "failed" && bundle.job.prompt_version?.startsWith("checklist.")
                    && bundle.job.base_proposal_id === bundle.proposal?.id ? bundle.job.error : null}
                  visit={reviewVisit}
                  canViewItReview={identity?.account.role === "ADMINISTRATOR" || identity?.account.role === "DEVELOPER"}
                  canDecide={allowed("specs.read")} canExport={allowed("plans.export")}
                  onHandoffProposal={async () => {
                    const id = bundle.project.id;
                    if (idRef.current !== id) return;
                    await refresh();
                    if (idRef.current === id) setCandidate(true);
                  }}
                  proposal={viewIsCandidate ? bundle.proposal : null}
                  confirmed={(historical ?? bundle.revision).snapshot}
                  confirmedActions={(historical ?? bundle.revision).screen_actions}
                  currentVersion={historical?.version ?? bundle.project.current_version}
                  onView={viewReviewDocument}
                  onDiscuss={discussReviewItem}
                  canRequestRevision={canRequestRevision}
                  busy={busy}
                  projectId={bundle.project.id}
                  proposalId={viewIsCandidate ? bundle.proposal!.id : null}
                  version={
                    viewIsCandidate
                      ? bundle.proposal!.base_version
                      : visibleVersion
                  }
                  disabled={!!edit}
                  canEdit={editable}
                  canConfirm={allowed("plans.confirm")}
                  onLocate={(id) => {
                    const current =
                      bundle.proposal?.candidate || bundle.revision.snapshot;
                    const next: Tab = current.prd.sections.some(
                      (x) => x.id === id,
                    )
                      ? "prd"
                      : [...current.features, ...current.requirements].some(
                            (x) => x.id === id,
                          )
                        ? "features"
                        : current.screens.some(
                              (x) =>
                                x.id === id ||
                                x.blocks.some((b) => b.id === id),
                            )
                          ? "wireframes"
                          : id === "source-implementation" ||
                              current.source_context?.evidence.some(
                                (x) => x.id === id,
                              ) ||
                              current.implementation_evidence?.evidence.some(
                                (x) => x.id === id,
                              ) ||
                              current.implementation?.tasks.some(
                                (x) => x.id === id,
                              ) ||
                              current.implementation?.acceptance.some(
                                (x) => x.id === id,
                              )
                            ? "implementation"
                            : "flow";
                    viewReviewDocument(next, id);
                  }}
                  onDecide={decide}
                  working={working}
                />
              ) : panel === "versions" ? (
                <>
                  <div className="panel-heading">
                    <div>
                      <History size={17} />
                      <strong>확인본 기록</strong>
                    </div>
                    <span className="count-pill">
                      {bundle.revisions.length}
                    </span>
                  </div>
                  <div className="versions-list">
                    <p>내용을 확인해 저장한 기획은 버전마다 보관됩니다.</p>

                    {bundle.revisions.map((rev) => (
                      <button
                        key={rev.version}
                        className={
                          visibleVersion === rev.version && !viewIsCandidate
                            ? "selected"
                            : ""
                        }
                        disabled={working || !!edit}
                        onClick={() => past(rev.version)}
                      >
                        <div className="version-line">
                          <strong>v{rev.version}</strong>
                          {rev.version === bundle.project.current_version && (
                            <span className="version-tag">현재 확인본</span>
                          )}
                        </div>
                        <span>{rev.summary}</span>
                        <small>
                          {new Date(rev.created_at).toLocaleString("ko-KR")}
                        </small>
                      </button>
                    ))}
                  </div>
                </>
              ) : (
                <>
                  <div className="panel-heading">
                    <div>
                      <FolderOpen size={17} />
                      <strong>기획 자료</strong>
                    </div>
                  </div>
                  <div className="document-nav">
                    {visibleTabs.map(({ id, label, icon: Icon }) => (
                      <button
                        className={tab === id ? "active" : ""}
                        key={id}
                        onClick={() => changeTab(id)}
                      >
                        <Icon size={16} />
                        {label}
                        <ChevronRight size={14} />
                      </button>
                    ))}
                    {basis && (
                      <button className={tab === "implementation" ? "active" : ""} onClick={() => changeTab("implementation")}>
                        <FileText size={16} />
                        IT 전달자료
                        <ChevronRight size={14} />
                      </button>
                    )}
                    {allowed("sources.manage") && (
                      <button onClick={() => openPage("settings")}>
                        <Settings2 size={16} />
                        업무 연결 설정
                        <ChevronRight size={14} />
                      </button>
                    )}
                    <div className="eyebrow">기획 내용</div>
                    {snapshot.prd.sections.map((s) => (
                      <button
                        key={s.id}
                        onClick={() => {
                          setTab("prd");
                          setSelected(s.id);
                          setTimeout(
                            () =>
                              document.getElementById(s.id)?.scrollIntoView({
                                behavior: "smooth",
                                block: "center",
                              }),
                            60,
                          );
                        }}
                      >
                        <span className="nav-dot" />
                        {s.title}
                      </button>
                    ))}
                  </div>
                </>
              )}
            </aside>
          )}
          {sideOpen && workspaceWidth.divider}
          <main className="workspace">
            <header className="workspace-header">
              <button
                className="icon-button panel-toggle"
                aria-label="패널 접기 펼치기"
                onClick={() => setSideOpen(!sideOpen)}
              >
                {sideOpen ? (
                  <PanelLeftClose size={18} />
                ) : (
                  <PanelLeftOpen size={18} />
                )}
              </button>
              <input
                className="project-title"
                aria-label="프로젝트 제목"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                maxLength={200}
                onBlur={() => {
                  if (title.trim() && title !== bundle.project.title)
                    run(async () => {
                      await api(
                        `/api/projects/${projectId}`,
                        { title: title.trim() },
                        "PATCH",
                      );
                      await refresh();
                    });
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                }}
              />
              <div className="header-status">
                <span className="status-dot" />
                {edit ? (editSaveFailed.current ? `직접 편집 미저장 · ${DRAFT_SAVE_FAILED}` : "직접 편집 미저장")
                  : hasUnsent ? (unsentSaveFailed ? `미전송 입력 · ${DRAFT_SAVE_FAILED}` : "미전송 입력 임시 보관") :
                  bundle.job?.status === "awaiting_answers" ? "답변 대기" :
                  busy ? "기획 정리 중" : working ? "저장 중…" : "전송한 대화 저장됨"}
              </div>
              {accountMenu}
            </header>
            {staleEdit && (
              <div className="draft-conflict" role="alert">
                <p>다른 기준 버전에서 작성한 임시 편집이 있습니다. 현재 문서에는 자동 적용하지 않았습니다.</p>
                <button className="secondary" onClick={discardEdit}>임시 편집 버리기</button>
              </div>
            )}
            {edit && editSaveFailed.current && (
              <div className="draft-conflict" role="alert">
                <p>직접 편집 미저장 · {DRAFT_SAVE_FAILED}</p>
              </div>
            )}
            {conversationStage && (
              <div className="journey-stage" role="status">
                1 업무 초안 · 대화로 다듬은 뒤 상세 기획을 만듭니다
              </div>
            )}
            {canGiveFeedback && viewIsCandidate && !edit && feedbackDraft && feedbackTarget &&
              feedbackDraft.projectId === bundle.project.id && feedbackDraft.proposalId === feedbackTarget.proposal_id &&
              feedbackDraft.jobId === bundle.job?.id && bundle.job.status === "waiting_review" && (
                <QuestionFeedback
                  key={feedbackDraft.proposalId}
                  projectId={feedbackDraft.projectId}
                  proposalId={feedbackDraft.proposalId}
                  questionCount={feedbackTarget.question_count}
                  onClose={() => setFeedbackDraft((current) => current?.proposalId === feedbackTarget.proposal_id ? null : current)}
                />
              )}
            <div
              className="workspace-tabs"
              role="tablist"
              aria-label="기획 산출물"
            >
              {visibleTabs.map(({ id, label, icon: Icon }) => (
                <button
                  role="tab"
                  aria-selected={tab === id}
                  key={id}
                  className={tab === id ? "active" : ""}
                  onClick={() => changeTab(id)}
                >
                  <Icon size={15} />
                  {label}
                </button>
              ))}
              <div className="tab-spacer" />
              {!viewIsCandidate && !!visibleVersion && !edit && (
                <div className="export-wrap">
                  <button
                    className="secondary small"
                    disabled={working || !allowed("plans.export")}
                    onClick={() => setExportMenu(!exportMenu)}
                    aria-label="다운로드"
                    aria-expanded={exportMenu}
                    title="선택한 확인본 다운로드"
                  >
                    <ArrowDownToLine size={14} />
                    <span>다운로드</span>
                    <ChevronDown size={12} />
                  </button>
                  {exportMenu && (
                    <div className="dropdown">
                      {basis && (
                        <small className="export-basis">
                          {basis.name} · 현업 확인본 v{visibleVersion}
                        </small>
                      )}
                      <button disabled={working} onClick={() => exportFile("pdf")}>
                        <FileText size={15} /> 기획서.pdf
                      </button>
                      <button disabled={working} onClick={() => exportFile("spec")} title="IT 최종 확정 후 다운로드할 수 있습니다.">
                        <FileText size={15} /> 개발명세.md
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
            <div className="version-bar">
              <div className="snapshot-switch">
                {(!!bundle.project.current_version || !viewIsCandidate) && (
                  <button
                    disabled={!!edit}
                    className={!viewIsCandidate && !isPast ? "active" : ""}
                    aria-pressed={!viewIsCandidate && !isPast}
                    onClick={() => {
                      historyRequest.current++;
                      setHistorical(null);
                      setCandidate(false);
                      setExportMenu(false);
                      if (projectRoute().tab) setArtifactRoute(tab, panel === "review", true);
                    }}
                  >
                    {bundle.project.current_version
                      ? `현업 확인본 v${bundle.project.current_version}`
                      : "아직 확인본이 없어요"}
                  </button>
                )}
                {bundle.proposal && (
                  <button
                    disabled={!!edit}
                    aria-label="작성 중인 초안"
                    aria-pressed={viewIsCandidate}
                    className={viewIsCandidate ? "active candidate" : ""}
                    onClick={() => {
                      setExportMenu(false);
                      openDraft();
                    }}
                  >
                    초안 · 미확정
                  </button>
                )}
                {draftFinishing && (
                  <span className="history-badge" role="status">
                    보완 중 · 끝나면 확정할 수 있어요
                  </span>
                )}
                {isPast && (
                  <span className="history-badge">
                    과거 버전 v{historical.version} · 읽기 전용
                  </span>
                )}
              </div>
              {confirmedWithPending && !edit && (
                <span className="context-hint">작성 중인 초안을 선택한 뒤 편집해 주세요.</span>
              )}
              <div className="version-actions">
                {edit ? (
                  <>
                    <span className="editing-state">
                      <span />
                      직접 편집 중
                    </span>
                    <button
                      className="text-button"
                      disabled={working}
                      onClick={discardEdit}
                    >
                      취소
                    </button>
                    <button
                      className="primary small"
                      disabled={working}
                      onClick={save}
                    >
                      <Check size={14} />
                      수정 내용 확인
                    </button>
                  </>
                ) : isPast ? (
                  <button
                    className="secondary small"
                    disabled={working || busy || !!bundle.proposal || !editable}
                    onClick={() =>
                      run(async () => {
                        await api(`/api/projects/${projectId}/proposals`, {
                          base_version: bundle.project.current_version,
                          snapshot: historical!.snapshot,
                          summary: `v${historical!.version} 복원 제안`,
                        });
                        openReview();
                        await refresh();
                      })
                    }
                  >
                    이 버전으로 복원 제안
                  </button>
                ) : (
                  <>
                    {panel === "review" && selectedItem && (
                      <button
                        className="text-button"
                        disabled={busy || working || !editable}
                        onClick={() => discussReviewItem(selectedItem.id)}
                      >
                        이 내용 수정하기
                      </button>
                    )}
                    <button
                      className="text-button"
                      disabled={working || busy || !hasAnyArtifact || !editable || staleEdit || confirmedWithPending}
                      onClick={startEditing}
                    >
                      <Pencil size={13} />
                      직접 편집
                    </button>
                  </>
                )}
                {!edit && (viewIsCandidate || panel === "review") && (
                  <button
                    className="primary small review-return"
                    aria-label={panel === "review" ? undefined : "초안 내용 확인"}
                    onClick={openReview}
                  >
                    {panel === "review" ? (
                      <>
                        <span className="review-return-desktop">확인 안내로 돌아가기</span>
                        <span className="review-return-mobile">검토로 돌아가기</span>
                      </>
                    ) : "내용 확인"}
                  </button>
                )}
              </div>
            </div>
            {!hasArtifact(snapshot, tab) ? (
              <div className="workspace-empty">
                <div className="empty-orbit">
                  <FileText size={32} />
                  <span>
                    <Sparkles size={15} />
                  </span>
                </div>
                {hasAnyArtifact || viewIsCandidate ? (
                  <>
                    <h1>이 탭에 표시할 산출물이 없어요.</h1>
                    <p>
                      {hasAnyArtifact
                        ? "다른 탭에서 생성된 내용을 확인해 주세요."
                        : "검토 패널에서 생성 결과와 해결할 항목을 확인해 주세요."}
                    </p>
                  </>
                ) : afterDraft ? (
                  <h1>수정할 초안이나 현업 확인본이 없어요.</h1>
                ) : (
                  <>
                    <span className="eyebrow">업무 초안</span>
                    <h1>업무 초안을 보며 구체화해 보세요.</h1>
                    <p>
                      대화에서 짧은 업무 초안을 확인하고 다듬은 뒤<br />
                      ‘상세 기획 만들기’로 문서와 화면 시안을 만들어 보세요.
                    </p>
                    {bundle.project.conversation_brief && (
                      <div className="brief-summary">
                        <h3>지금까지 정리한 내용</h3>
                        <dl>
                          <dt>현재 업무</dt>
                          <dd>
                            {bundle.project.conversation_brief.current_work ||
                              "확인 중"}
                          </dd>
                          <dt>불편한 점</dt>
                          <dd>
                            {bundle.project.conversation_brief.problem ||
                              "확인 중"}
                          </dd>
                          <dt>원하는 변화</dt>
                          <dd>
                            {bundle.project.conversation_brief.desired_change ||
                              "확인 중"}
                          </dd>
                          {bundle.project.conversation_brief.rules.length > 0 && <>
                            <dt>결정한 업무 규칙</dt>
                            <dd>{bundle.project.conversation_brief.rules.join("\n")}</dd>
                          </>}
                          {bundle.project.conversation_brief.open_questions.length > 0 && <>
                            <dt>확인사항 · 미정</dt>
                            <dd>{bundle.project.conversation_brief.open_questions.join("\n")}</dd>
                          </>}
                        </dl>
                      </div>
                    )}
                    {bundle.project.conversation_brief && (
                      <button
                        className="primary"
                        disabled={busy || working || hasUnsent || !!draftBlocker}
                        onClick={() => void writeDraft()}
                      >
                        상세 기획 만들기 <ArrowRight size={16} />
                      </button>
                    )}
                    {draftBlocker && !(sideOpen && panel === "chat") && <p role="status">{draftBlocker}</p>}
                  </>
                )}
                <div className="output-path">
                  {visibleTabs.map(({ id, label, icon: Icon }, i) => (
                    <div key={id}>
                      <span>
                        <Icon size={18} />
                        {label}
                      </span>
                      {i < visibleTabs.length - 1 && <ChevronRight size={14} />}
                    </div>
                  ))}
                </div>
                {bundle.job &&
                  ["queued", "running"].includes(bundle.job.status) && (
                    <span className="subtle">
                      <LoaderCircle size={14} className="spin" /> 기획 파트너가
                      준비하고 있어요.
                    </span>
                  )}
                {bundle.proposal && (
                  <button
                    className="primary"
                    disabled={!!edit}
                    onClick={() => openDraft()}
                  >
                    생성된 초안 보기
                    <ArrowRight size={16} />
                  </button>
                )}
              </div>
            ) : (
              <div className="workspace-body">
                <div className="artifact-view">
                  {tab === "prd" ? (
                    <PrdDocument
                      snapshot={snapshot}
                      selected={selected}
                      editing={!!edit}
                      update={update}
                      onSelect={(id) => {
                        select(id);
                        setPanel("chat");
                        setSideOpen(true);
                      }}
                    />
                  ) : tab === "features" ? (
                    <FeaturesView
                      snapshot={snapshot}
                      selected={selected}
                      onSelect={select}
                      editing={!!edit}
                      update={update}
                    />
                  ) : tab === "flow" ? (
                    <>
                      <div className="view-toolbar">
                        <span className="flow-toolbar-title">
                          <GitBranch size={16} />
                          업무 처리 순서를 한눈에
                        </span>
                        <span className="toolbar-count">
                          업무 단계 {snapshot.flow.nodes.length} · 흐름{" "}
                          {snapshot.flow.edges.length}
                        </span>
                      </div>
                      <Canvas
                        key="flow"
                        snapshot={snapshot}
                        mode="flow"
                        selected={selected}
                        onSelect={select}
                        editing={!!edit}
                        update={update}
                      />
                    </>
                  ) : tab === "implementation" ? (
                    <div className="document-scroll">
                      <ImplementationDocument
                        snapshot={snapshot}
                        selected={selected}
                        update={edit ? update : undefined}
                      />
                    </div>
                  ) : (
                    <Wireframes
                      key={`${identity?.account.id}:${bundle.project.id}:${viewIsCandidate ? bundle.proposal?.id : "revision"}:${visibleVersion}`}
                      snapshot={snapshot}
                      onSimulationRequest={canRequestRevision && editable && !isPast && !busy ? async (text, screenId) => {
                        const sent = await send(text, undefined, screenId);
                        if (sent) { select(screenId); setPanel("chat"); setSideOpen(true); }
                        return sent;
                      } : undefined}
                      screenPreviews={bundle.screen_previews}
                      uiRuntime={bundle.ui_runtime}
                      editing={!!edit}
                      update={update}
                      onSelectItem={(id) => {
                        select(id);
                        setPanel("chat");
                        setSideOpen(true);
                      }}
                      previousSnapshot={bundle.revision.snapshot}
                      changedBlockIds={bundle.changed_block_ids}
                      focusId={selected}
                      onFlow={() => changeTab("flow")}
                    />
                  )}
                </div>
                {selected &&
                  panel !== "review" &&
                  ["features", "flow"].includes(tab) && (
                    <Inspector
                      snapshot={snapshot}
                      selected={selected}
                      tab={tab}
                      editing={!!edit}
                      update={update}
                      onClose={() => setSelected(null)}
                      onAsk={() => {
                        setPanel("chat");
                        setSideOpen(true);
                      }}
                      onTab={changeTab}
                    />
                  )}
              </div>
            )}
            <footer className="workspace-footer">
              {health.ai_mode === "mock" && <span>AI 데모 모드</span>}
              <span>
                <ShieldCheck size={12} />{" "}
                {edit
                  ? "수정 내용을 확인한 뒤 확인본으로 저장해 주세요"
                  : viewIsCandidate
                    ? "작성 중인 초안 · 아직 확인본으로 저장하지 않았어요"
                    : visibleVersion
                      ? `현업 확인본 v${visibleVersion}`
                      : "업무를 정리하고 있어요"}
              </span>
            </footer>
          </main>
        </div>
      )}
    </>
  );
}
