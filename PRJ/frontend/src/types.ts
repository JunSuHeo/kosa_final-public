import type { Planning } from "./simulation";
export type Section = {
  id: string;
  group: string;
  title: string;
  content: string;
};
export type Requirement = {
  id: string;
  title: string;
  description: string;
  priority: "P0" | "P1" | "P2";
  acceptance: string[];
};
export type Feature = {
  id: string;
  requirement_id: string;
  title: string;
  description: string;
  actor: string;
  preconditions: string[];
  steps: string[];
  exceptions: string[];
  acceptance: string[];
};
export type FlowNode = {
  id: string;
  type: "start" | "screen" | "decision" | "action" | "end";
  title: string;
  section: string;
  feature_ids: string[];
  x: number;
  y: number;
};
export type FlowEdge = {
  id: string;
  source: string;
  target: string;
  label: string;
};
export type BlockType =
  | "heading"
  | "text"
  | "input"
  | "button"
  | "card"
  | "list"
  | "stat"
  | "navigation"
  | "table";
export type SourceStyle = Partial<Record<
  "primary" | "background" | "surface" | "text" | "border" | "sidebar_background" | "sidebar_text" | "header_background" | "header_text" | "table_header_background", string | null
>> & Partial<Record<
  "spacing" | "radius" | "font_size" | "control_height" | "row_height" | "sidebar_width" | "header_height" | "tab_height", number | null
>> & { font?: "system" | "sans" | "serif" | "mono" | null };
export type ScreenPresentation = {
  coverage: "matched_source" | "common_layout_only";
  shell?: "header" | "sidebar" | "plain" | null;
  tabs?: boolean | null;
  panels?: "horizontal" | "vertical" | null;
  filter_columns?: number | null;
  style: SourceStyle;
};
export type BlockPresentation = {
  control?: "text" | "number" | "date" | "select" | "checkbox" | "textarea" | null;
  width?: number | null;
  emphasis?: "primary" | "secondary" | "danger" | null;
  options: string[];
};
export type Block = {
  id: string;
  type: BlockType;
  label: string;
  content: string;
  target_screen_id: string | null;
  region?: "content" | "header" | "navigation" | "filters" | "actions" | "detail";
  columns?: string[];
  column_widths?: number[];
  rows?: string[][];
  source_element_id?: string | null;
  presentation?: BlockPresentation | null;
};
export type NativeChange = { element_id: string; operation: "label" | "control" | "options" | "required" | "add" | "remove"; label?: string | null; control?: "text" | "select" | null; options?: string[]; required?: boolean | null };
export type UiApp = { path: string; name: string; framework: string; files: number; lockfile: string | null };
export type UiPreparation = { id: string | null; workflow_id?: string | null; status: string; stage: string; error: string | null; retryable: boolean; total_screens: number; verified_screens: number; app_path?: string | null; apps?: UiApp[]; requires_review?: boolean; adapter_hash?: string | null; validation_hash?: string | null };
export type UiActivation = UiPreparation & {
  adapter?: { build_commands?: string[][]; install?: string; kind?: string; summary: string; files: {path: string; content: string}[]; original_entrypoints: string[]; fixture_summary: string; limitations: string[]; screens: {id: string; title: string; path: string}[] } | null;
  validation?: {passed: boolean; total: number; verified: number; comparisons: {id:string; source_path:string; original_image:string; native_image:string}[]; failures: {id:string; path?:string; errors:string[]}[]} | null;
  model?: {provider:string; model:string; ai_mode:string}; snapshot_id?: string; files?: string[]; prompt_version?: string;
};
export type Screen = {
  grid_preview_block_id?: string | null;
  preview_inputs?: string[];
  reference_screen_ids?: string[];
  native_changes?: NativeChange[];
  id: string;
  node_id: string;
  title: string;
  device: "mobile" | "desktop";
  blocks: Block[];
  layout?: "form" | "list" | "detail" | "dashboard" | "workspace" | "master_detail";
  source_screen_id?: string | null;
  presentation?: ScreenPresentation | null;
};
export type DesignProfile = {
  primary: string;
  background: string;
  surface: string;
  text: string;
  font: "system" | "sans" | "serif" | "mono";
  spacing: number;
  radius: number;
  shell: "header" | "sidebar" | "plain";
  evidence: string[];
};
export type ConversationBrief = {
  current_work: string;
  problem: string;
  desired_change: string;
  actors: string[];
  rules: string[];
  exceptions: string[];
  confirmed_facts: string[];
  user_statements: string[];
  open_questions: string[];
};
export type PlanningIntent = "new_feature" | "improve" | "process";
export type Snapshot = {
  native_ui?: { preparation_id: string; snapshot_id: string; app: string; adapter_version: string; validation_version: string; bundle_hash: string; catalog_version: string } | null;
  planning?: Planning | null;
  prd: {
    title: string;
    sections: Section[];
    roles: string[];
    platforms: string[];
    assumptions: string[];
  };
  requirements: Requirement[];
  features: Feature[];
  flow: { nodes: FlowNode[]; edges: FlowEdge[] };
  screens: Screen[];
  source_context?: SourceContext;
  implementation?: Implementation;
  implementation_evidence?: EvidencePack | null;
  design_profile?: DesignProfile;
  /** Written at approval: business answers kept out of the text, and semantic findings left for IT. */
  decision_notes?: DecisionNote[] | null;
};
export type DecisionNote = { kind: "answer" | "check"; question: string; answer: string };
/** Extra fixed excerpts for the implementation plan, stored once next to source_context.evidence. */
export type EvidencePack = {
  version: string;
  snapshot_id: string;
  retrieval: "vector_graph" | "keyword_graph" | "keyword" | "none";
  evidence: CodeEvidence[];
  hash: string;
};
export type Project = {
  id: string;
  source_id: string | null;
  code_snapshot_id: string | null;
  forked_from: string | null;
  title: string;
  idea: string;
  current_version: number;
  progress_status?: "conversation" | "awaiting_answers" | "generating" | "review_ready" | "failed" | "confirmed";
  created_at: string;
  updated_at: string;
  start_mode?: "generate" | "conversation";
  planning_intent?: PlanningIntent;
  conversation_brief?: ConversationBrief | null;
  source_publication_id?: string | null;
};
// Business conversation start (POST /api/projects 202); the worker creates the project.
export type ProjectStart = { id: string; status: "queued" | "running" | "completed" | "failed"; project_id: string | null; error: string | null };
export type Question = { key: string; title: string; description?: string | null; options: string[] };
export type Job = {
  id: string;
  code_snapshot_id?: string | null;
  status: string;
  stage: string;
  kind: "generate" | "revise" | "discuss" | "repair";
  base_version: number;
  request: string;
  error: string | null;
  questions: Question[];
  answers: Record<string, string>;
  partial: Record<string, unknown>;
  usage: unknown[];
  base_proposal_id?: string | null;
  prompt_version?: string;
};
export type Issue = {
  severity: "blocking" | "warning";
  target: string;
  message: string;
};
export type Change = {
  key: string;
  kind: "added" | "removed" | "changed";
  before: unknown;
  after: unknown;
};
export type ReviewItem = {
  prompt: string;
  choices: string[];
  assumption?: string;
  validation_question?: boolean;
  parts?: { id: string; prompt: string; options: { label: string; requires_detail?: boolean }[] }[];
  id: string;
  title: string;
  question: string;
  answer: string;
  blocking: boolean;
  status: "open" | "recheck" | "queued" | "confirmed" | "deferred";
};
export type ScreenOutcome = "passed" | "failed" | "unverified";
export type ScreenAction = {id: string; screen: string; screen_id: string; rule: string; kind: "fix" | "check";
  summary: string; action: string; procedure: string};
export type ScreenCheck = {id: string; screen: string; screen_id: string; rule: string;
  procedure: string; outcome: ScreenOutcome};
export type Proposal = {
  screen_checks?: ScreenCheck[];
  screen_actions?: ScreenAction[];
  review_needs_preparation?: boolean;
  review_correction_pending?: boolean;
  validation?: { state: "running" | "blocked" | "ready"; reasons: string[]; repair_exhausted?: boolean };
  review_items: ReviewItem[];
  review_token: string;
  /** What confirming stores, from the server's deterministic approval; null while preparing or running. */
  approval_preview?: { ready: boolean; written: { question: string; before: string; after: string }[]; notes: DecisionNote[] } | null;
  review_changes: Change[];
  simulation_repairs?: string[];
  preview_omissions?: { item: string; reason: string }[];
  id: string;
  job_id?: string | null;
  base_version: number;
  candidate: Snapshot;
  summary: string;
  issues: Issue[];
  diff: Change[];
};
export type Revision = {
  screen_actions?: ScreenAction[];
  version: number;
  summary: string;
  created_at: string;
  snapshot: Snapshot;
};
export type Bundle = {
  source_access?: { can_use: boolean; can_manage: boolean };
  project: Project;
  revision: Revision;
  proposal: Proposal | null;
  job: Job | null;
  messages: { attachments?: Attachment[]; id: number; role: "user" | "assistant"; content: string }[];
  revisions: Omit<Revision, "snapshot">[];
  screen_previews?: Record<string, string>;
  ui_runtime?: UiRuntime | null;
  changed_block_ids?: string[];
  question_feedback?: { proposal_id: string; question_count: number } | null;
  ai_revision?: { has_draft: boolean; used: boolean };
};
export type PublicSnapshot = Pick<
  Snapshot,
  "prd" | "requirements" | "features" | "flow" | "screens" | "decision_notes"
> & { design_profile: DesignProfile | null };
export type SharedSource = { id: string; name: string };
export type ReviewProgress = {
  stage: "not_started" | "queued" | "drafting" | "reviewing" | "refining" | "refinement_failed"
    | "retry_needed" | "roles_remaining" | "awaiting_publication" | "published";
  completed: number;
  failed: number;
};
export type SharedSummary = {
  review_progress?: ReviewProgress;
  id: string;
  title: string;
  author_name: string;
  mine: boolean;
  status: "draft" | "confirmed" | "preparing";
  current_version: number;
  updated_at: string;
};
export type SharedDetail = SharedSummary & {
  source_id: string | null;
  assigned: boolean;
  revisions: { version: number; created_at: string }[];
  draft: PublicSnapshot | null;
  confirmed: PublicSnapshot | null;
  ui_runtime?: UiRuntime | null;
};
export type SharedRevision = {
  version: number;
  created_at: string;
  snapshot: PublicSnapshot;
};
export type RouteCheck = {
  status: "confirmed" | "unconfirmed";
  reason: string | null;
  declarations: { path: string; start_line: number; end_line: number }[];
  any_method: boolean;
  config_prefix_excluded: boolean;
};
type ApiField = { name: string; type: string; required: boolean; description: string };
export type ApiEndpoint = {
  id: string;
  action: "reuse" | "modify" | "create";
  method: string;
  path: string;
  current: { method: string; path: string } | null;
  title: string;
  description: string;
  change_summary: string;
  feature_ids: string[];
  auth: string;
  request_fields: (ApiField & { location: string })[];
  responses: { status: number; description: string; fields: ApiField[] }[];
  evidence: { evidence_id: string; path: string; start_line: number; end_line: number }[];
};
type ApiDecision = "changes" | "none" | "undetermined";
export type ApiSpecResult = {
  spec: {
    summary: string;
    decision: ApiDecision;
    decision_reason: string;
    endpoints: ApiEndpoint[];
    assumptions: string[];
    open_questions: string[];
  };
  verification: {
    version: string;
    decision: ApiDecision;
    reason: string;
    endpoints: Record<string, RouteCheck>;
  };
  // Present only when the spec used an evidence pack beside the plan's evidence.
  retrieval?: "vector_graph" | "keyword_graph" | "keyword" | "none" | "consent_scope";
  // Present only when the server removed citations the fixed excerpts do not back (unknown ID / quote not in it).
  unknown_evidence?: { endpoint_id: string; count: number }[];
  quote_mismatch?: { endpoint_id: string; count: number }[];
};
export type ApiSpecResponse = {
  version: number;
  status: "missing" | "queued" | "running" | "completed" | "failed";
  result: ApiSpecResult | null;
  error: string | null;
  updated_at: string | null;
  can_generate: boolean;
  blocked_reason: string | null;
};
export type Health = {
  status: string;
  auth_mode: string;
  ai_mode: string;
  provider: string;
  model: string;
  version: string;
};
export type Tab = "prd" | "features" | "flow" | "wireframes" | "implementation";
export type Panel = "chat" | "review" | "documents" | "versions";
export type ReviewRole = "developer" | "planner" | "security" | "ux" | "qa";
export type ReviewFinding = {
  severity: "critical" | "warning" | "suggestion";
  title: string;
  /** Review pack citations come as a location (path and lines) or only the ID, never a quote. */
  evidence: { target_id: string; quote?: string; path?: string; start_line?: number; end_line?: number }[];
  rationale: string;
  recommendation: string;
  acceptance: string[];
};
export type RoleReport = {
  review_progress?: ReviewProgress;
  id: string;
  proposal_id: string | null;
  version: number;
  snapshot_hash: string;
  commit_sha?: string;
  status: string;
  ai_mode: string;
  model: string;
  evidence_locations?: { evidence_id: string; path: string; start_line: number; end_line: number }[];
  agents: {
    role: ReviewRole;
    status: string;
    attempts: { status: string; usage: unknown; error: string | null }[];
    result: {
      summary: string;
      reviewed_checks: string[];
      findings: ReviewFinding[];
      /** Evidence the server removed (finding index, ID, reason; never quotes). */
      evidence_removed?: { finding: number; target_id: string | null; reason: "unknown_evidence" | "quote_mismatch" }[];
    } | null;
    error: string | null;
  }[];
};

export type CodeEvidence = {
  id: string;
  path: string;
  sha256: string;
  start_line: number;
  end_line: number;
  quote: string;
};
export type SourceContext = {
  source_id: string;
  snapshot_id: string;
  name: string;
  repository: string;
  ref: string;
  commit_sha: string;
  analysis_version: string;
  files_analyzed: number;
  analysis_paths: string[];
  excluded: Record<string, number>;
  evidence: CodeEvidence[];
  retrieval?: "hybrid" | "keyword_graph" | "keyword" | null;
  modules?: SourceModule[] | null;
};
export type SourceModule = { name: string; path: string; paths: string[]; files: number };
export type Source = {
  prepare_ui?: boolean;
  ui_preparation?: UiPreparation | null;
  ui_republish_required?: boolean;
  knowledge_status?: "ready" | "failed" | null;
  can_manage?: boolean;
  published_at?: string;
  id: string;
  name: string;
  description: string;
  kind: "local" | "github";
  repository: string;
  ref: string;
  current_snapshot_id: string | null;
  commit_sha: string | null;
  working_tree_dirty: boolean;
  status: "queued" | "running" | "ready" | "failed" | null;
  error: string | null;
  last_error: string | null;
  publication_id?: string | null;
  published_snapshot_id?: string | null;
  published_model?: { provider: string; model: string } | null;
  design_profile?: DesignProfile;
};
export type CodeGraphFile = { path: string; symbols: number; community: number | null; degree: number };
export type CodeGraphLink = { source: string; target: string; relation: string; count: number };
export type CodeGraph = {
  graph_version: string;
  commit_sha: string;
  totals: { nodes: number; edges: number; files: number };
  files: CodeGraphFile[];
  links: CodeGraphLink[];
  truncated: boolean;
};
export type BusinessSource = Pick<
  Source,
  | "id"
  | "name"
  | "description"
  | "can_manage"
  | "publication_id"
  | "published_snapshot_id"
  | "published_model"
  | "published_at"
  | "ui_preparation"
  | "ui_republish_required"
>;
export type AssignableSource = {
  id: string;
  name: string;
  description: string;
  published_at: string;
};
export type SourcePreview = {
  context: SourceContext;
  model: { provider: string; model: string } | null;
  fingerprint: string;
  consent_scope: string;
};
export type SourceSelection = {
  source_id: string;
  code_snapshot_id: string;
  forked_from?: string;
  code_consent?: string;
  source_publication_id?: string;
};
export type PublicationPreview = SourcePreview & {
  ui_runtime?: UiRuntime | null;
  ui_screen?: Screen | null;
  ui_scope?: {id: string; path: string; title: string; labels: string[]}[];
  scope: { path: string; sha256: string }[];
  design_profile: DesignProfile;
};
export type Implementation = {
  current_behavior: string;
  proposed_behavior: string;
  confirmed_policy: string[];
  preserve: string[];
  exceptions: string[];
  assumptions: string[];
  unresolved: string[];
  scope: {
    area: string;
    disposition: string;
    reason: string;
    evidence_ids: string[];
  }[];
  tasks: {
    id: string;
    requirement_ids: string[];
    evidence_ids: string[];
    acceptance_ids: string[];
    existing_targets: string[];
    proposed_targets: string[];
    reuse: string;
    implementation: string;
  }[];
  acceptance: { id: string; scenario: string }[];
};
// Source UI runtime (docs/source-ui-runtime.md): a separately built bundle of the source's real UI.
export type UiRuntime = { url: string; protocol?: 2; required?: boolean; error?: string | null;
  catalog?: {id: string; title: string; production_plan_grid?: boolean; elements: {id: string; label: string; operations: string[]}[]}[] };
// Studio screen protocol v1. Studio -> frame:
export type StudioScreenMessage = {
  type: "studio-screen";
  version: 1 | 2;
  variant: "full" | "content";
  screen: Screen;
  screens: { id: string; title: string; source_screen_id?: string | null }[];
};
// Frame -> Studio:
export type SourceUiMessage =
  | { type: "studio-ready"; inlinePreviewInputs?: Record<string, string[]> }
  | { type: "studio-rendered"; screenId: string }
  | { type: "studio-navigate"; screenId: string }
  | { type: "studio-error"; message: string };

export type Attachment = {
  id: string; filename: string; size_bytes: number; page_count: number;
  status: "uploaded" | "analyzing" | "ready" | "failed"; error: string | null;
  analysis: { summary: string; pages: { page: number; text: string; requirements: string[]; visuals: string[]; uncertainties: string[] }[] } | null;
  created_at: string;
};
