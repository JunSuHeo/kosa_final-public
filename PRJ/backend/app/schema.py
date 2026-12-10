from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from .planning_schema import Planning, PlanningV2
from .document_schema import DocumentSource


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Section(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    group: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=120)
    content: str = Field(max_length=12000)


class Prd(StrictModel):
    title: str = Field(min_length=1, max_length=200)
    sections: list[Section] = Field(max_length=30)
    roles: list[str] = Field(max_length=10)
    platforms: list[str] = Field(max_length=6)
    assumptions: list[str] = Field(max_length=20)


class Requirement(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=6000)
    priority: Literal["P0", "P1", "P2"]
    acceptance: list[str] = Field(max_length=12)


class Feature(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    requirement_id: str
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=6000)
    actor: str
    preconditions: list[str] = Field(max_length=10)
    steps: list[str] = Field(max_length=15)
    exceptions: list[str] = Field(max_length=10)
    acceptance: list[str] = Field(max_length=12)


class Features(StrictModel):
    requirements: list[Requirement] = Field(max_length=20)
    features: list[Feature] = Field(max_length=40)


class Node(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    type: Literal["start", "screen", "decision", "action", "end"]
    title: str = Field(min_length=1, max_length=160)
    section: str
    feature_ids: list[str] = Field(max_length=10)
    x: float = Field(ge=-10000, le=10000)
    y: float = Field(ge=-10000, le=10000)


class Edge(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    source: str
    target: str
    label: str = Field(max_length=160)


class Flow(StrictModel):
    nodes: list[Node] = Field(max_length=100)
    edges: list[Edge] = Field(max_length=160)


class SourceStyle(StrictModel):
    primary: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    surface: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    text: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    border: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    sidebar_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    sidebar_text: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    header_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    header_text: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    table_header_background: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    font: Literal["system", "sans", "serif", "mono"] | None = None
    spacing: int | None = Field(default=None, ge=0, le=32)
    radius: int | None = Field(default=None, ge=0, le=24)
    font_size: int | None = Field(default=None, ge=10, le=24)
    control_height: int | None = Field(default=None, ge=20, le=64)
    row_height: int | None = Field(default=None, ge=20, le=64)
    sidebar_width: int | None = Field(default=None, ge=80, le=360)
    header_height: int | None = Field(default=None, ge=24, le=100)
    tab_height: int | None = Field(default=None, ge=24, le=64)


class ScreenPresentation(StrictModel):
    coverage: Literal["matched_source", "common_layout_only"]
    shell: Literal["header", "sidebar", "plain"] | None = None
    tabs: bool | None = None
    panels: Literal["horizontal", "vertical"] | None = None
    filter_columns: int | None = Field(default=None, ge=1, le=6)
    style: SourceStyle = Field(default_factory=SourceStyle)


class BlockPresentation(StrictModel):
    control: Literal["text", "number", "date", "select", "checkbox", "textarea"] | None = None
    width: int | None = Field(default=None, ge=40, le=800)
    emphasis: Literal["primary", "secondary", "danger"] | None = None
    options: list[str] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def option_lengths(self):
        if any(len(option) > 120 for option in self.options):
            raise ValueError("선택 항목이 너무 깁니다.")
        return self


class Block(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    type: Literal[
        "heading", "text", "input", "button", "card", "list", "stat", "navigation", "table"
    ]
    label: str = Field(max_length=500)
    content: str = Field(max_length=3000)
    target_screen_id: str | None
    region: Literal["content", "header", "navigation", "filters", "actions", "detail"] = "content"
    columns: list[str] = Field(default_factory=list, max_length=40)
    column_widths: list[int] = Field(default_factory=list, max_length=40)
    rows: list[list[str]] = Field(default_factory=list, max_length=30)
    source_element_id: str | None = Field(default=None, min_length=1, max_length=160)
    presentation: BlockPresentation | None = None

    @model_validator(mode="after")
    def table_shape(self):
        if self.column_widths and (len(self.column_widths) != len(self.columns) or any(w < 40 or w > 800 for w in self.column_widths)):
            raise ValueError("표 열 너비는 열 수와 일치하는 40~800px 값이어야 합니다.")
        if self.type == "table" and (not self.columns or any(len(row) != len(self.columns) for row in self.rows)):
            raise ValueError("표에는 열 제목과 열 수가 일치하는 행이 필요합니다.")
        if any(len(cell) > 500 for row in self.rows for cell in row) or any(len(c) > 120 for c in self.columns):
            raise ValueError("표 내용이 너무 깁니다.")
        return self


class Screen(StrictModel):
    id: str = Field(min_length=1, max_length=80)
    node_id: str
    title: str = Field(min_length=1, max_length=160)
    device: Literal["mobile", "desktop"]
    blocks: list[Block] = Field(max_length=24)
    layout: Literal["form", "list", "detail", "dashboard", "workspace", "master_detail"] = "form"
    source_screen_id: str | None = Field(default=None, min_length=1, max_length=160)
    presentation: ScreenPresentation | None = None


class NativeChange(StrictModel):
    element_id: str = Field(min_length=1, max_length=160)
    operation: Literal["label", "control", "options", "required", "add", "remove"]
    label: str | None = Field(default=None, max_length=160)
    control: Literal["text", "select"] | None = None
    options: list[str] = Field(default_factory=list, max_length=30)
    required: bool | None = None


class NativeScreen(Screen):
    native_changes: list[NativeChange] = Field(default_factory=list, max_length=50)


PreviewInputLabel = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ReferencedNativeScreen(NativeScreen):
    reference_screen_ids: list[str] = Field(default_factory=list, max_length=4)
    grid_preview_block_id: str | None = Field(default=None, min_length=1, max_length=80)
    preview_inputs: list[PreviewInputLabel] = Field(default_factory=list, max_length=12)


class NativeBasis(StrictModel):
    preparation_id: str
    snapshot_id: str
    app: str = Field(min_length=1, max_length=300)
    adapter_version: str
    validation_version: str
    bundle_hash: str
    catalog_version: str


class DesignProfile(StrictModel):
    primary: str = Field(default="#2563eb", pattern=r"^#[0-9a-fA-F]{6}$")
    background: str = Field(default="#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    surface: str = Field(default="#f8fafc", pattern=r"^#[0-9a-fA-F]{6}$")
    text: str = Field(default="#172033", pattern=r"^#[0-9a-fA-F]{6}$")
    font: Literal["system", "sans", "serif", "mono"] = "system"
    spacing: int = Field(default=16, ge=8, le=32)
    radius: int = Field(default=6, ge=0, le=24)
    shell: Literal["header", "sidebar", "plain"] = "header"
    evidence: list[str] = Field(default_factory=list, max_length=12)


class Wireframes(StrictModel):
    screens: list[Screen] = Field(max_length=16)


class CodeEvidence(StrictModel):
    id: str
    path: str
    sha256: str
    start_line: int
    end_line: int
    quote: str


class SourceModule(StrictModel):
    name: str = Field(max_length=300)
    path: str
    paths: list[str] = Field(max_length=5)
    files: int


class SourceContext(StrictModel):
    source_id: str
    snapshot_id: str
    name: str
    repository: str
    ref: str
    commit_sha: str
    analysis_version: str
    analysis_paths: list[str]
    files_analyzed: int
    excluded: dict[str, int]
    evidence: list[CodeEvidence] = Field(max_length=40)
    # Older revisions have neither field; they record how evidence was selected and the module map.
    retrieval: Literal["hybrid", "keyword_graph", "keyword"] | None = None
    modules: list[SourceModule] | None = Field(default=None, max_length=10)


class EvidencePack(StrictModel):
    """Extra fixed excerpts stored once next to the base evidence (stage_evidence)."""
    version: str
    snapshot_id: str
    retrieval: Literal["vector_graph", "keyword_graph", "keyword", "none"]
    evidence: list[CodeEvidence] = Field(max_length=20)
    hash: str


class AcceptanceCase(StrictModel):
    id: str
    scenario: str = Field(min_length=1, max_length=1500)


class ChangeTask(StrictModel):
    id: str
    requirement_ids: list[str] = Field(min_length=1, max_length=12)
    evidence_ids: list[str] = Field(max_length=12)
    acceptance_ids: list[str] = Field(min_length=1, max_length=12)
    existing_targets: list[str] = Field(max_length=12)
    proposed_targets: list[str] = Field(max_length=12)
    reuse: str = Field(max_length=1500)
    implementation: str = Field(min_length=1, max_length=3000)


class ScopeItem(StrictModel):
    area: str = Field(min_length=1, max_length=300)
    disposition: Literal["apply", "exclude", "unverified"]
    reason: str = Field(min_length=1, max_length=1500)
    evidence_ids: list[str] = Field(max_length=12)


class ImplementationPlan(StrictModel):
    current_behavior: str = Field(min_length=1, max_length=3000)
    proposed_behavior: str = Field(min_length=1, max_length=3000)
    confirmed_policy: list[str] = Field(max_length=16)
    preserve: list[str] = Field(max_length=16)
    exceptions: list[str] = Field(max_length=16)
    assumptions: list[str] = Field(max_length=16)
    unresolved: list[str] = Field(max_length=16)
    scope: list[ScopeItem] = Field(min_length=1, max_length=40)
    tasks: list[ChangeTask] = Field(min_length=1, max_length=25)
    acceptance: list[AcceptanceCase] = Field(min_length=1, max_length=30)


class DraftSnapshot(StrictModel):
    prd: Prd
    requirements: list[Requirement] = Field(max_length=20)
    features: list[Feature] = Field(max_length=40)
    flow: Flow
    screens: list[Screen] = Field(max_length=16)


class SourceDraft(DraftSnapshot):
    implementation: ImplementationPlan


class PreviewExpectation(StrictModel):
    screen_id: str = Field(min_length=1, max_length=80)
    element_id: str | None = Field(default=None, max_length=160)
    kind: Literal["column", "input", "label", "navigation", "screen", "unsupported"]
    label: str = Field(min_length=1, max_length=120)
    target_screen_id: str | None = Field(default=None, max_length=80)
    quote: str = Field(min_length=1, max_length=500)


class RevisionDraft(DraftSnapshot):
    planning: Planning | None = None


class SourceRevisionDraft(RevisionDraft):
    implementation: ImplementationPlan


class DocumentRevisionDraft(RevisionDraft):
    planning: Planning | PlanningV2 | None = None


class SourceDocumentRevisionDraft(DocumentRevisionDraft):
    implementation: ImplementationPlan


class NativeDraft(SourceDocumentRevisionDraft):
    screens: list[NativeScreen] = Field(max_length=16)


class NativeWireframes(StrictModel):
    screens: list[NativeScreen] = Field(max_length=16)


class NativeDraftV2(NativeDraft):
    screens: list[ReferencedNativeScreen] = Field(max_length=16)


class NativeWireframesV2(NativeWireframes):
    screens: list[ReferencedNativeScreen] = Field(max_length=16)


class DecisionNote(StrictModel):
    """Written at approval: a business answer the draft did not take (answer), or a semantic finding left for IT (check)."""
    kind: Literal["answer", "check"]
    question: str = Field(min_length=1, max_length=3000)
    answer: str = Field(max_length=1000)


class Snapshot(DraftSnapshot):
    screens: list[Screen | NativeScreen | ReferencedNativeScreen] = Field(max_length=16)
    native_ui: NativeBasis | None = None
    planning: Planning | PlanningV2 | None = None
    document_sources: list[DocumentSource] | None = None
    source_context: SourceContext | None = None
    implementation: ImplementationPlan | None = None
    implementation_evidence: EvidencePack | None = None
    design_profile: DesignProfile | None = None
    decision_notes: list[DecisionNote] | None = Field(default=None, max_length=100)


class Question(StrictModel):
    key: str
    title: str
    description: str | None = None
    options: list[str] = Field(min_length=2, max_length=5)


class Questions(StrictModel):
    questions: list[Question] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique_keys(self):
        if len({q.key for q in self.questions}) != len(self.questions):
            raise ValueError("질문 key가 중복되었습니다.")
        return self


class ConversationBrief(StrictModel):
    current_work: str = Field(max_length=4000)
    problem: str = Field(max_length=4000)
    desired_change: str = Field(max_length=4000)
    actors: list[str] = Field(max_length=10)
    rules: list[str] = Field(max_length=20)
    exceptions: list[str] = Field(max_length=15)
    confirmed_facts: list[str] = Field(max_length=20)
    user_statements: list[str] = Field(max_length=20)
    open_questions: list[str] = Field(max_length=10)


class DiscussionV1(StrictModel):
    reply: str = Field(min_length=1, max_length=6000)
    brief: ConversationBrief
    suggestions: list[str] = Field(max_length=3)


class Discussion(DiscussionV1):
    questions: list[Question] = Field(max_length=2)

    @model_validator(mode="after")
    def unique_keys(self):
        if len({question.key for question in self.questions}) != len(self.questions):
            raise ValueError("질문 key가 중복되었습니다.")
        return self


class Issue(StrictModel):
    severity: Literal["blocking", "warning"]
    target: str
    message: str


def empty_snapshot(title: str) -> dict:
    return Snapshot(
        prd=Prd(title=title, sections=[], roles=[], platforms=[], assumptions=[]),
        requirements=[],
        features=[],
        flow=Flow(nodes=[], edges=[]),
        screens=[],
    ).model_dump(exclude_unset=True)


def validate_snapshot(snapshot: dict) -> list[dict]:
    s = Snapshot.model_validate(snapshot)
    issues = []

    def issue(target, message, severity="blocking"):
        issues.append(
            Issue(severity=severity, target=target, message=message).model_dump()
        )

    collections = [
        s.prd.sections,
        s.requirements,
        s.features,
        s.flow.nodes,
        s.flow.edges,
        s.screens,
    ]
    ids = [x.id for items in collections for x in items] + [
        b.id for x in s.screens for b in x.blocks
    ]
    if len(ids) != len(set(ids)):
        issue("snapshot", "항목 ID가 중복되었습니다.")
    reqs = {r.id for r in s.requirements}
    features = {f.id for f in s.features}
    nodes = {n.id: n for n in s.flow.nodes}
    screens = {w.id for w in s.screens}
    for f in s.features:
        if f.requirement_id not in reqs:
            issue(f.id, "연결된 요구사항을 찾을 수 없습니다.")
        actors = [role.strip() for role in f.actor.split(",")]
        if f.actor not in s.prd.roles and (not all(actors) or not all(role in s.prd.roles for role in actors)):
            issue(f.id, "PRD에 정의되지 않은 사용자 역할입니다.")
        if not f.exceptions:
            issue(f.id, "예외 동작을 보강해 주세요.", "warning")
        if not f.acceptance:
            issue(f.id, "검수 조건이 비어 있습니다.", "warning")
    for n in s.flow.nodes:
        if set(n.feature_ids) - features:
            issue(n.id, "연결된 기능을 찾을 수 없습니다.")
    for e in s.flow.edges:
        if e.source not in nodes or e.target not in nodes:
            issue(e.id, "흐름 연결의 시작 또는 도착 노드가 없습니다.")
    if s.flow.nodes:
        starts = {n.id for n in s.flow.nodes if n.type == "start"}
        if not starts or not any(n.type == "end" for n in s.flow.nodes):
            issue("flow", "흐름에 시작과 종료 노드가 필요합니다.")
        reached = set(starts)
        for _ in range(len(nodes)):
            expanded = reached | {
                e.target
                for e in s.flow.edges
                if e.source in reached and e.target in nodes
            }
            if expanded == reached:
                break
            reached = expanded
        for n in s.flow.nodes:
            if starts and n.id not in reached:
                issue(n.id, "시작점에서 도달할 수 없는 흐름 노드입니다.")
            if n.type == "decision":
                outgoing = [e for e in s.flow.edges if e.source == n.id]
                if len(outgoing) < 2 or any(not e.label.strip() for e in outgoing):
                    issue(
                        n.id, "분기에는 조건을 표시한 두 개 이상의 경로가 필요합니다."
                    )
    for w in s.screens:
        if w.node_id not in nodes or nodes[w.node_id].type != "screen":
            issue(w.id, "와이어프레임이 유효한 화면 노드에 연결되어야 합니다.")
        for b in w.blocks:
            if b.target_screen_id and b.target_screen_id not in screens:
                issue(b.id, "이동 대상 와이어프레임이 없습니다.")
    if (
        not s.prd.sections
        or not s.requirements
        or not s.features
        or not s.flow.nodes
        or not s.screens
    ):
        issue("snapshot", "PRD·요구사항·기능·흐름·와이어프레임을 모두 작성해 주세요.")
    if s.prd.assumptions:
        issue("prd", "확인이 필요한 가정이 포함되어 있습니다.", "warning")
    from .planning import planning_issues
    issues.extend(planning_issues(snapshot))
    return issues


def review_screen(screen):
    return ReferencedNativeScreen.model_validate(screen).model_dump(exclude_defaults=True)


def changes(before: dict, after: dict) -> list[dict]:
    def flatten(s):
        out = {
            "prd:roles": s["prd"]["roles"],
            "prd:platforms": s["prd"]["platforms"],
            "prd:assumptions": s["prd"]["assumptions"],
            "prd:title": s["prd"]["title"],
        }
        for prefix, items in [
            ("prd", s["prd"]["sections"]),
            ("requirement", s["requirements"]),
            ("feature", s["features"]),
            ("node", s["flow"]["nodes"]),
            ("edge", s["flow"]["edges"]),
            ("screen", s["screens"]),
        ]:
            for item in items:
                out[prefix + ":" + item["id"]] = review_screen(item) if prefix == "screen" else item
        if s.get("planning"):
            out["planning"] = s["planning"]
        if s.get("implementation"):
            out["implementation"] = s["implementation"]
        if s.get("design_profile"):
            out["design_profile"] = s["design_profile"]
        return out

    a, b = flatten(before), flatten(after)
    return [
        {
            "key": k,
            "kind": "added" if k not in a else "removed" if k not in b else "changed",
            "before": a.get(k),
            "after": b.get(k),
        }
        for k in sorted(a.keys() | b.keys())
        if a.get(k) != b.get(k)
    ]
