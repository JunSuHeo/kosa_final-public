"""Versioned policy and bounded simulation contracts. No executable model output."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

Scalar = str | float | bool | None


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Evidence(Model):
    kind: Literal["message", "code"]
    id: str
    quote: str = Field(min_length=1, max_length=2000)


class Policy(Model):
    id: str
    statement: str = Field(min_length=1, max_length=3000)
    status: Literal["confirmed", "unresolved", "excluded", "superseded"]
    origin: Literal["user", "existing_code", "inference"]
    evidence: list[Evidence] = Field(max_length=20)
    replaces: list[str] = Field(max_length=20)


class Conflict(Model):
    key: str
    title: str
    options: list[str] = Field(min_length=2, max_length=5)
    policy_ids: list[str] = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=1, max_length=2000)


class PolicyAnalysis(Model):
    policies: list[Policy] = Field(max_length=300)
    conflicts: list[Conflict] = Field(max_length=3)
    gaps: list[str] = Field(max_length=40)


class DocumentEvidence(Evidence):
    kind: Literal["document"]


class DocumentPolicy(Policy):
    origin: Literal["user", "user_document", "existing_code", "inference"]
    evidence: list[Evidence | DocumentEvidence] = Field(max_length=20)


class PolicyAnalysisV2(PolicyAnalysis):
    policies: list[DocumentPolicy] = Field(max_length=300)


class Condition(Model):
    field_id: str
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "in", "exists"]
    value: Scalar
    other_field_id: str | None
    choices: list[Scalar] = Field(max_length=30)


class Conditions(Model):
    mode: Literal["all", "any"]
    conditions: list[Condition] = Field(max_length=20)


class SimField(Model):
    id: str
    label: str
    type: Literal["text", "number", "select", "boolean", "role"]
    initial: Scalar
    options: list[str] = Field(max_length=30)
    required: bool
    minimum: float | None
    maximum: float | None


class InputBinding(Model):
    block_id: str
    field_id: str


class SimTable(Model):
    id: str
    block_id: str
    field_ids: list[str] = Field(min_length=1, max_length=12)
    rows: list[list[Scalar]] = Field(max_length=100)
    select_when: Conditions
    selection_message: str
    policy_ids: list[str] = Field(max_length=20)


class Guard(Model):
    when: Conditions
    message: str


class Action(Model):
    id: str
    block_id: str
    kind: Literal["create", "update", "navigate", "message"]
    policy_ids: list[str] = Field(max_length=20)
    status: Literal["ready", "needs_confirmation", "unsupported"]
    reason: str
    guards: list[Guard] = Field(max_length=20)
    enabled_when: Conditions
    table_id: str | None
    key_field_id: str | None
    assignments: list["Assignment"] = Field(max_length=30)
    target_screen_id: str | None
    message: str


class Assignment(Model):
    field_id: str
    value: Scalar


class FixtureControl(Model):
    screen_id: str
    id: str = Field(min_length=1, max_length=80)
    type: Literal["table", "button"]
    label: str = Field(min_length=1, max_length=120)
    columns: list[str] = Field(max_length=12)


class Simulation(Model):
    fixture_controls: list[FixtureControl] = Field(default_factory=list, max_length=80)
    fields: list[SimField] = Field(max_length=80)
    inputs: list[InputBinding] = Field(max_length=80)
    tables: list[SimTable] = Field(max_length=20)
    actions: list[Action] = Field(max_length=80)


class Trace(Model):
    policy_id: str
    requirement_ids: list[str] = Field(max_length=20)
    feature_ids: list[str] = Field(max_length=40)
    screen_ids: list[str] = Field(max_length=16)


class ScenarioStep(Model):
    kind: Literal["set", "click", "select"]
    target_id: str
    value: Scalar
    row_index: int = Field(ge=0, le=99)


class TableSeed(Model):
    table_id: str
    rows: list[list[Scalar]] = Field(max_length=100)


class Scenario(Model):
    status: Literal["ready", "needs_confirmation", "unsupported"] = "ready"
    reason: str = ""
    id: str
    title: str
    policy_ids: list[str] = Field(min_length=1, max_length=20)
    feature_ids: list[str] = Field(min_length=1, max_length=40)
    given: list[str] = Field(min_length=1, max_length=10)
    when: list[str] = Field(min_length=1, max_length=10)
    then: list[str] = Field(min_length=1, max_length=10)
    start_screen_id: str
    initial: list[Assignment] = Field(max_length=80)
    tables: list[TableSeed] = Field(max_length=20)
    steps: list[ScenarioStep] = Field(max_length=30)
    expected_tables: list[TableSeed] = Field(default_factory=list, max_length=20)
    expected: Conditions
    expected_screen_id: str | None
    expected_message: str | None


class Experience(Model):
    traces: list[Trace] = Field(max_length=300)
    scenarios: list[Scenario] = Field(max_length=100)
    simulation: Simulation


class Planning(Experience):
    version: Literal["planning.v1"] = "planning.v1"
    policies: list[Policy] = Field(max_length=300)
    gaps: list[str] = Field(max_length=40)


class PlanningV2(Planning):
    version: Literal["planning.v2"]
    policies: list[DocumentPolicy] = Field(max_length=300)


class Finding(Model):
    severity: Literal["blocking", "warning"]
    target: str
    message: str


class SemanticReview(Model):
    issues: list[Finding] = Field(max_length=40)
    conflicts: list[Conflict] = Field(max_length=3)
