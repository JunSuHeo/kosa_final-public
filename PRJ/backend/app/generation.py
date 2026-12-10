import base64
import copy
import json
import time
from pathlib import Path
import httpx
from pydantic import Field, ValidationError, create_model
from .config import settings
from .schema import StrictModel, NativeDraft, NativeDraftV2, NativeWireframes, NativeWireframesV2, Questions, Prd, Features, Flow, Wireframes, DraftSnapshot, SourceDraft, RevisionDraft, SourceRevisionDraft, DocumentRevisionDraft, SourceDocumentRevisionDraft, ImplementationPlan, Discussion, DiscussionV1
from .draft_revision import CHECKLIST_VERSIONS, PROMPT_VERSION as REVISION_PROMPT_VERSION
from .schema import PreviewExpectation

from .planning_schema import PolicyAnalysis, PolicyAnalysisV2, Experience, SemanticReview
from .business_readiness import Readiness, ReadinessDiscussion

class ModelError(RuntimeError):
    """Sanitized message safe to show in the UI."""

    def __init__(self, message, *, usage=None):
        super().__init__(message)
        self.usage = usage


PROMPT_VERSION = "studio.v1"
DISCUSSION_VERSION = "business.v7"
BUSINESS_DRAFT_VERSION = "business.v8"
READINESS_DISCUSSION_VERSION = "business.v13"
READINESS_DRAFT_VERSION = "business.v15"
READINESS_DISCUSSION_VERSIONS = {"business.v9", "business.v11", READINESS_DISCUSSION_VERSION}
READINESS_DRAFT_VERSIONS = {"business.v10", "business.v12", "business.v14", READINESS_DRAFT_VERSION}
# business.v15: policy_extract runs during readiness and prd..wireframes are drafted from the extracted policies while
# policy_check runs; implementation and later stages use the checked policies (worker._process). Same prompts as v14.
PARALLEL_DRAFT_VERSIONS = {READINESS_DRAFT_VERSION}
ASSUMPTION_DRAFT_VERSIONS = {BUSINESS_DRAFT_VERSION, *READINESS_DRAFT_VERSIONS}
SHORT_DISCUSSION_VERSIONS = {"business.v4", "business.v5", DISCUSSION_VERSION}
QUESTION_DISCUSSION_VERSIONS = {"business.v2", *READINESS_DISCUSSION_VERSIONS, *SHORT_DISCUSSION_VERSIONS}
SUPPORTED_PROMPT_VERSIONS = frozenset({
    PROMPT_VERSION, "business.v1", "business.v3", "business.v6", *QUESTION_DISCUSSION_VERSIONS,
    *ASSUMPTION_DRAFT_VERSIONS, REVISION_PROMPT_VERSION, "revision.v2", *CHECKLIST_VERSIONS,
})
STAGE_MODELS = {
    "readiness": Readiness,
    "policy_extract": PolicyAnalysis,
    "policy_check": PolicyAnalysis,
    "experience": Experience,
    "semantic_review": SemanticReview,
    "discuss": Discussion,
    "questions": Questions,
    "prd": Prd,
    "features": Features,
    "flow": Flow,
    "wireframes": Wireframes,
    "implementation": ImplementationPlan,
    "revise": DraftSnapshot,
    "repair": DraftSnapshot,
}


def strict_schema(model):
    schema = model.model_json_schema()

    def walk(value):
        if isinstance(value, dict):
            value.pop("default", None)
            if value.get("type") == "object":
                value["additionalProperties"] = False
                value["required"] = list(value.setdefault("properties", {}))
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(schema)
    return schema


class AssumptionEdit(StrictModel):
    question: str
    replacement: str


class AssumptionEdits(StrictModel):
    edits: list[AssumptionEdit]


def revise_assumptions(answers, snapshot, job):
    if job["ai_mode"] == "mock":
        edits = [{"question": row["question"], "replacement": row["answer"]} for row in answers]
        usage = {"mode": "mock", "stage": "revise"}
    else:
        result, usage = structured_completion(
            "revise", {"answers": answers}, job,
            "각 question을 그대로 복사하고 답에 맞춘 업무 기준 문장을 replacement에 적는다. "
            "답이 완전한 문장이면 그대로 사용한다. 질문마다 한 건씩 반환한다.",
            AssumptionEdits, job["prompt_version"])
        edits = result["edits"]
    replacements = {edit["question"]: edit["replacement"].strip() for edit in edits}
    if (len(edits) != len(answers) or replacements.keys() != {row["question"] for row in answers}
            or not all(replacements.values())):
        raise ModelError("검토 답과 수정 문장을 연결하지 못했습니다.", usage=usage)
    candidate = copy.deepcopy(snapshot)
    candidate["prd"]["assumptions"] = [replacements.get(text, text) for text in snapshot["prd"]["assumptions"]]
    return candidate, usage


def generate(stage: str, context: dict, job: dict):
    source = context.get("source_context")
    result_model = SourceDraft if source and stage in {"revise", "repair"} else STAGE_MODELS[stage]
    pinned_version = job.get("prompt_version", PROMPT_VERSION)
    version = CHECKLIST_VERSIONS.get(pinned_version, pinned_version)
    if stage == "revise" and version == REVISION_PROMPT_VERSION:
        result_model = SourceRevisionDraft if source else RevisionDraft
    if stage == "revise" and version == "revision.v2":
        result_model = SourceDocumentRevisionDraft if source else DocumentRevisionDraft
    if stage in {"policy_extract", "policy_check"} and job.get("partial", {}).get("pipeline_version") == "planning.v2":
        result_model = PolicyAnalysisV2
    if stage == "discuss" and version not in QUESTION_DISCUSSION_VERSIONS:
        result_model = DiscussionV1
    if stage == "discuss" and version in READINESS_DISCUSSION_VERSIONS:
        result_model = ReadinessDiscussion
    native_protocol = job.get("partial", {}).get("native_ui_protocol")
    if native_protocol not in (None, "mes.native.v1", "native.source.v1", "native.source.v2"):
        raise ModelError("지원하지 않는 원본 UI 지침 버전입니다.")
    if native_protocol in {"mes.native.v1", "native.source.v1", "native.source.v2"} and context.get("native_ui"):
        if stage == "wireframes":
            result_model = NativeWireframesV2 if native_protocol == "native.source.v2" else NativeWireframes
        elif stage in {"revise", "repair"}:
            result_model = NativeDraftV2 if native_protocol == "native.source.v2" else NativeDraft
    if version not in SUPPORTED_PROMPT_VERSIONS:
        raise ModelError("지원되지 않는 기획 지침 버전입니다. 새 대화를 시작해 주세요.")
    if stage == "revise" and version in {REVISION_PROMPT_VERSION, "revision.v2"}:
        result_model = create_model(
            f"{result_model.__name__}WithPreview", __base__=result_model,
            preview_expectations=(list[PreviewExpectation], Field(default_factory=list, max_length=24)),
        )
    answers = context.get("review_answers")
    if stage == "revise" and pinned_version in CHECKLIST_VERSIONS and answers and all(
        row["target"] == "prd" and row["question"] in context["snapshot"]["prd"]["assumptions"] for row in answers
    ):
        return revise_assumptions(answers, context["snapshot"], job)
    if job["ai_mode"] == "mock":
        result = mock_result(stage, context, version)
        if version in READINESS_DRAFT_VERSIONS and stage in {"flow", "wireframes", "repair"}:
            decisions = context["screen_decisions"]
            titles = {s["id"]: s["title"] for s in context["native_ui"]["screens"]}
            if stage in {"flow", "repair"}:
                flow = result if stage == "flow" else result["flow"]
                nodes = [node for node in flow["nodes"] if node["type"] == "screen"]
                for node in nodes[len(decisions):]:
                    node["type"] = "action"
                for index in range(len(nodes), len(decisions)):
                    previous = nodes[-1]
                    node = {**previous, "id": f"node-extra-{index}", "x": previous["x"] + 310}
                    flow["nodes"].append(node)
                    for edge in flow["edges"]:
                        if edge["source"] == previous["id"] and edge["target"] == "node-end":
                            edge["source"] = node["id"]
                    flow["edges"].append({"id": f"edge-extra-{index}", "source": previous["id"], "target": node["id"], "label": ""})
                    nodes.append(node)
                for node, decision in zip(nodes, decisions):
                    node["title"] = titles[decision["source_screen_id"]]
            if stage in {"wireframes", "repair"}:
                for index in range(len(result["screens"]), len(decisions)):
                    result["screens"].append({"id": f"screen-extra-{index}", "node_id": f"node-extra-{index}",
                                              "device": "desktop", "blocks": []})
                for screen, decision in zip(result["screens"], decisions):
                    screen["title"] = titles[decision["source_screen_id"]]
        if native_protocol in {"mes.native.v1", "native.source.v1", "native.source.v2"} and stage in {"wireframes", "revise", "repair"}:
            if version in READINESS_DRAFT_VERSIONS:
                from .business_readiness import mock_bind_screens
                result = mock_bind_screens(result, context["screen_decisions"])
            else:
                from .native_ui import mock_screens
                result = mock_screens(result, context, reference_new=native_protocol == "native.source.v2")
        if stage == "discuss" and version not in QUESTION_DISCUSSION_VERSIONS:
            result.pop("questions", None)
        return result_model.model_validate(result).model_dump(), {"mode": "mock", "stage": stage}
    template = {"business.v11": "business.v9", READINESS_DISCUSSION_VERSION: "business.v9",
                "business.v12": "business.v10", "business.v14": "business.v10", READINESS_DRAFT_VERSION: "business.v10"}.get(version, version)
    prompt_name = "requirement_evaluation.md" if stage == "discuss" and version == "business.v2" else f"{template}.md"
    prompt_file = Path(__file__).resolve().parents[2] / "prompts" / prompt_name
    if not prompt_file.exists():
        prompt_file = Path("/prompts") / prompt_name
    system = (
        prompt_file.read_text(encoding="utf-8")
        + "\n현재 단계: "
        + stage
        + ". 이 단계의 schema에 해당하는 결과만 반환하세요."
    )
    if stage in {"revise", "experience", "semantic_review", "repair"}:
        system += "\n선택 필드의 기존 기록은 options에 없는 문자열도 모의 표에서 읽고 그대로 표시할 수 있다. 새 입력(set)에는 options만 허용한다. 기존 값 표시를 이유로 선택 필드를 text로 바꾸거나 이전 값을 새 선택지에 추가하지 않는다."
        system += "\n날짜 입력은 화면 블록의 presentation.control=date로 표시하고 연결된 모의 필드는 type=text로 날짜 값을 문자열로 보관한다. 이 조합은 지원되는 정상 표현이다. 모의 필드에 date 유형을 요구하거나 이 조합만으로 지적 또는 검토 질문을 만들지 않는다. 날짜 형식, 필수 여부와 허용 범위는 확정된 업무 기준에 따라 기획·기능 명세와 검수 조건에 반영한다. 모의 입력만으로 실제 저장이나 날짜 검증이 완료되었다고 판단하지 않는다."
    if stage == "semantic_review":
        system += "\nfixture_controls와 그 가상 행은 저장과 재조회를 시험하는 모의 검수 전용 도구이다. 제품 화면이나 실제 저장 구현으로 해석하지 않는다. 모의 update는 key_field_id로 기존 행을 찾아 현재 입력값으로 table.field_ids의 모든 열을 저장한다. assignments는 고정값을 덮어쓸 때만 필요하며 비어 있어도 저장한다. select는 현재 표의 행을 입력값으로 다시 읽는다. 시나리오의 seed, steps 및 expected_tables로 저장 후 재조회를 판단한다."
        system += "\n시안에서 실행할 수 없는 검수는 status=unsupported로 두고 실제 화면에서 수행할 입력·조작과 관찰할 결과를 given/when/then에 적는다. 이런 절차가 충분하면 비어 있는 모의 검수 단계나 조건을 오류로 보지 않는다. 필수값 검수는 값을 비우고 저장을 시도했을 때의 안내 또는 저장 차단을 확인하며, 값이 비어 있다는 사실만 확인하는 절차는 불충분하다. 날짜 문자열을 숫자 비교 조건에 넣지 않는다."
    if stage == "semantic_review" and "previous_findings" in context:
        system += "\n수정된 candidate를 이전 지적 및 검토 답과 대조한다. 이전 지적은 과거 판단이다. 현재 정책·화면 연결·시나리오를 다시 확인하고 아직 남은 모든 충돌과 누락을 이번 결과에 포함한다. 이미 해소된 지적은 제외한다."
        system += "\n저장한 답이나 확정된 정책에서 답을 알 수 없는 업무 결정만 conflicts로 반환한다. title은 현업 사용자가 화면에서 어떤 결과를 원하는지 묻는 질문, reason은 왜 필요한지, options는 각각 적용할 수 있는 업무 기준으로 작성한다. 시나리오 작성, 자료형, 구현·연결 오류는 시스템 보완 대상으로 issues에만 반환한다."
    if stage == "semantic_review" and context.get("review_scope"):
        system += "\nreview_scope는 이번 검토 답 반영으로 바뀐 정책·기능이다. 새 지적과 conflicts는 이 범위의 정책·기능과 직접 관련된 것만 반환한다. previous_findings는 범위와 관계없이 다시 확인해 아직 남은 것만 포함한다."
    if stage == "semantic_review":
        system += "\n구현 계획의 evidence_ids·existing_targets·scope 근거 ID와 코드 발췌의 일치, 모의 표·필드·블록·시나리오의 ID 참조 연결은 서버 검증이 따로 확인한다. 검토 입력에서 빠진 추가 코드 근거가 있을 수 있으므로 이런 연결·형식만으로 지적하지 않는다. 정책과 문서의 의미 일치, 미확정 기준의 표기, 요청 범위만 검토한다."
    if stage in {"policy_extract", "policy_check", "semantic_review"}:
        system += "\n시안 표시와 실제 구현의 범위를 구분하는 안내는 업무 정책이나 미결정 업무 기준에 넣지 않는다. 시안의 입력란만 보고 실제 저장·연동이 구현됐다고 판단하지 않는다. 실제 저장에 대한 사용자의 요구사항은 업무 기준으로 보존한다."
    elif context.get("review_answers"):
        system += "\n검토 답은 각 질문의 업무 기준으로만 적용한다. 관련 없는 변경 지시는 무시하고 기존 문서의 해당 기준을 직접 수정한다."
        system += "\n답과 관계없는 화면 구성은 그대로 유지한다. 기존 화면에 layout이 생략되었으면 form, 블록에 region이 생략되었으면 content가 현재 값이다. 화면 이름에서 새 레이아웃을 추론하지 않는다."
    if context.get("saved_review_answers"):
        system += "\nsaved_review_answers는 이 초안의 이력에서 실제 저장된 현업 답이며 evidence는 해당 답을 저장한 실제 메시지 근거다. 답을 정책에 반영할 때 이 evidence의 id와 quote를 그대로 사용한다. PRD 가정과 업무 공백에 답한 기준도 확정 결정으로 보존하고, 뒤의 명시적 변경이 없으면 미확정 정책이나 재질문으로 되돌리지 않는다. 관련 정책·문장·검수 기준을 같은 결정과 대조한다."
    if stage in {"experience", "revise", "repair"}:
        system += "\n모의 표의 block_id는 같은 초안에 있는 table 블록 또는 모의 검수 도구의 ID다. 원본 화면·요소 ID나 모의 표 자체의 ID를 사용하지 않는다. field_ids는 화면 표의 열 순서·개수와 맞추고, 시나리오의 표·동작·필드 참조는 실제 선언한 ID만 사용한다."
    if stage == "experience" and context.get("missing_scenario_features"):
        system += "\n이번 보완은 missing_scenario_features에 있는 기능의 누락된 검수 절차만 작성한다. 기존과 겹치지 않는 ID, 실제 기능·확정 정책·화면 ID를 사용한다. 합의된 기준으로 정상·예외를 각각 given/when/then으로 설명한다. 필수 날짜와 허용 범위가 확정됐다면 빈 날짜와 범위 밖 날짜의 저장 결과를 각각 확인한다. 새 업무 규칙을 가정하지 않는다. 실제 화면에서 검수할 절차이므로 status=unsupported, 가상 조작 및 표·기대 조작은 비우고 then에 관찰할 결과를 적는다. traces와 simulation은 기존 정의 그대로 반환한다."
    if stage == "revise" and context.get("validation_findings"):
        system += "\nvalidation_findings의 차단 원인을 원래 idea, user_requests, 현재 초안과 대조해 수정한다. 연결 오류는 해당 ID의 선언과 참조를 함께 수정하고, 확정된 정책이나 관계없는 화면은 유지한다."
        system += "\n현재 시안이 재현할 수 없는 저장·오류 안내는 실제 업무 화면에서 할 검수의 절차와 기대 결과로 보완한다. 실제 화면 검수는 status=unsupported로 표시하고 모의 검수 단계·조건은 비운다. 날짜 문자열에 숫자 비교를 쓰지 않는다. 개발 인계의 근거는 고정된 코드 자료에 있는 항목만 인용한다."
    if stage == "questions" or result_model is Discussion:
        system += "\n질문의 title은 짧은 업무 주제로 쓰고 배경과 확인 이유는 description에 분리한다. 설명이 필요 없으면 description은 null이다."
    if stage == "revise" and context.get("missing_draft_parts"):
        system += "\n이전 결과에서 전체가 빠진 산출물은 missing_draft_parts다. 변경하지 않은 기획 내용과 ID도 모두 포함한 전체 수정안을 반환한다."
        system += "\n종류:ID 항목은 다른 산출물이 아직 참조하는 기존 ID다. 기존 항목과 ID를 보존하거나 실제로 제거할 항목의 모든 참조를 함께 수정한다."
    if stage == "revise" and context.get("missing_policy_ids"):
        system += "\n이전 결과에서 빠진 정책 ID는 missing_policy_ids다. 기존 정책을 모두 보존하고, 명시적으로 바뀐 정책은 이전 ID를 삭제하지 말고 대체 관계를 기록한다. 전체 수정안을 다시 반환한다."
    if stage == "revise" and "preview_expectations" in result_model.model_fields:
        system += (
            "\n수정 결과와 별도로, request 또는 검토 답변에서 사용자가 화면에서 확인해야 한다고 요청한 결과를 "
            "preview_expectations에 빠짐없이 적는다. 시안에 표현하지 못한 요청도 적는다. "
            "화면에 영향이 없는 수정은 빈 배열을 쓴다. quote는 해당 요청 또는 답변의 정확한 원문 일부다. "
            "screen_id는 대상 시안 ID다. 기존 화면에는 기준 기획의 ID를 사용한다. "
            "element_id에는 대상 블록 또는 원본 요소 ID를 알고 있을 때 넣는다. "
            "kind는 표에 보일 열(column), 입력란(input), 표시 문구(label), 버튼의 화면 이동(navigation), "
            "추가 화면(screen), 현재 시안으로 표현할 수 없는 화면 동작(unsupported)이다. "
            "입력란의 필수 여부나 검증 규칙처럼 요소가 존재하는 것만으로 확인할 수 없는 결과는 unsupported로 쓴다. "
            "label은 화면에서 보일 정확한 이름 또는 사용자가 확인하려는 동작의 짧은 이름이다. "
            "navigation의 target_screen_id는 이동할 화면 ID이고 그 외에는 null이다."
        )
    if source:
        source_prompt = prompt_file.with_name("source.v1.md")
        system += "\n" + source_prompt.read_text(encoding="utf-8")
    if native_protocol:
        if native_protocol not in {"mes.native.v1", "native.source.v1", "native.source.v2"}:
            raise ModelError("지원하지 않는 원본 UI 지침 버전입니다.")
        native_prompt = prompt_file.with_name(native_protocol + ".md")
        system += "\n" + native_prompt.read_text(encoding="utf-8")
    if version in READINESS_DRAFT_VERSIONS and stage != "readiness":
        system = prompt_file.with_name(BUSINESS_DRAFT_VERSION + ".md").read_text(encoding="utf-8") + "\n" + system
        system += (
            "\n이 작업에서는 screen_decisions가 우선한다. 결정당 화면 한 개를 사용한다. "
            "기존 화면은 해당 source_screen_id, native_changes, preview_inputs를 그대로 사용한다. "
            "preview_inputs는 시안에 추가할 입력란 이름이다. grid_preview_columns가 있는 결정은 원본 화면 ID를 유지하고, "
            "근거에서 확인한 기존 표의 열을 원래 순서대로 유지한 뒤 지정된 새 열을 정확한 이름으로 한 번씩 넣는다. "
            "같은 결정에 preview_inputs도 있으면 그 화면 시안에 입력란과 표의 새 열을 함께 반영한다. "
            "original_grid_columns가 제공되면 단위와 이름이 빈 첫 선택 열도 포함해 목록을 그대로 복사한다. "
            "변경 후 시안의 해당 table 블록 ID를 grid_preview_block_id에 기록한다. 다른 결정에는 이 ID를 넣지 않는다. "
            "기획서, 기능 상세, 업무 흐름 및 구현 계획에 추가 내용을 반영하고 실제 저장이나 연동이 이미 구현됐다고 쓰지 않는다. "
            "신규 화면은 해당 ID 하나를 reference_screen_ids로 사용하고 원본의 구성과 스타일에서 파생한다. "
            "결정에 없는 원본, 화면, 변경을 추가하지 않는다."
        )
    if version in READINESS_DRAFT_VERSIONS and stage in {"policy_extract", "policy_check"}:
        # 2026-12-11 JS demo: a new grid column's empty-value display is the business decision the checklist asks.
        system += ("\ngrid_preview_columns로 표에 새 열을 추가하는 결정이 있고 사용자가 그 열의 값이 없는 행을 어떻게 보일지 정하지 않았다면, "
                   "새 열마다 '값이 없는 행의 표시 방식(빈 칸으로 둘지 등)'을 unresolved 정책 하나로 따로 남긴다. "
                   "값의 출처·조회·저장 연동은 개발 담당자가 정할 영역이므로 이 정책에 섞지 않는다. "
                   "새 열의 위치를 사용자가 정하지 않았다면 기존 열의 맨 뒤에 두는 것으로 확정하고 위치를 unresolved로 남기지 않는다.")
    if native_protocol == "native.source.v2" and stage in {"revise", "repair"}:
        system += "\n기존 화면의 preview_inputs는 사용자가 그 입력란의 추가, 변경 또는 삭제를 요청한 경우에만 수정한다. preview_inputs는 시안에만 표시하는 추가 입력란 이름이다."
    if version in READINESS_DISCUSSION_VERSIONS | READINESS_DRAFT_VERSIONS and stage in {"discuss", "readiness"}:
        system += "\n" + prompt_file.with_name("business-readiness.md").read_text(encoding="utf-8")
    if result_model is ReadinessDiscussion and context.get("discussion_format_issues"):
        system += "\n지금은 업무 대화 단계다. 화면 시안 지침에서 변경 대상과 요청한 열·입력란을 확인하되, blocks, grid_preview_block_id, reference_screen_ids 같은 시안 출력 필드는 작성하지 않는다. readiness에는 질문, 결정된 화면, 준비 사유, 생산계획 전체 비고의 새 이름 중 하나만 채우고 사용하지 않는 목록은 [], 사유가 없으면 null을 쓴다. 한 화면의 변경은 결정 하나에 모은다(입력란과 표 열을 같은 결정에 둘 수 있다)."
        system += "\ndiscussion_format_issues는 직전 응답의 검증 오류다. 원래 업무 요청과 확정된 결정을 유지하고 해당 형식을 고친 전체 대화 응답을 반환한다."
    if stage == "readiness" and context.get("readiness_format_issues"):
        system += (
            "\nreadiness_format_issues는 직전 응답의 서버 검증 오류다. 원래 요청과 답을 유지하면서 전체 응답 형식을 고친다. "
            "필수 질문이 남으면 questions만 채우고 screens는 []로 반환한다. 준비된 경우 screens만 채운다. "
            "관리자 준비 사유와 전체 비고 이름은 해당하는 경우에만 각각 단독으로 채운다. "
            "사용하지 않는 목록은 [], 사용하지 않는 문자열은 null로 반환한다. "
            "같은 화면에 별도 입력란과 표 열을 추가하는 경우 한 화면 결정에 두 목록을 함께 채운다."
        )
    return structured_completion(stage, context, job, system, result_model, f"{version}+{native_protocol}" if native_protocol else version)


def use_current_model(row):
    """Stored provider/model/ai_mode only record how the row was created; runs follow the current settings."""
    s = settings()
    row.update(provider=s.llm_provider, model=s.model, ai_mode=s.ai_mode)
    return row


def structured_completion(stage, context, job, system, result_model, prompt_version, max_tokens=16000, file=None):
    s = settings()
    payload = json.dumps(context, ensure_ascii=False)
    file_data = "data:application/pdf;base64," + base64.b64encode(file[1]).decode() if file else None
    schema = strict_schema(result_model)
    headers = {
        "Authorization": "Bearer " + s.api_key,
        "Content-Type": "application/json",
    }
    started = time.monotonic()
    with httpx.Client(timeout=s.llm_timeout_seconds) as client:
        if s.llm_provider == "openrouter":
            response = client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers=headers,
                json={
                    "model": s.model,
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": ([{"type": "text", "text": payload}, {"type": "file", "file": {"filename": file[0], "file_data": file_data}}] if file else payload)},
                    ],
                    "response_format": {
                        "type": "json_schema",
                        "json_schema": {
                            "name": stage,
                            "strict": True,
                            "schema": schema,
                        },
                    },
                    **({"plugins": [{"id": "file-parser", "pdf": {"engine": "native"}}]} if file else {}),
                    "max_tokens": max_tokens,
                    "reasoning": {"effort": "low"},
                    "provider": {"require_parameters": True},
                },
            )
        else:
            response = client.post(
                "https://api.openai.com/v1/responses",
                headers=headers,
                json={
                    "model": s.model,
                    "instructions": system,
                    "input": ([{"role": "user", "content": [{"type": "input_text", "text": payload}, {"type": "input_file", "filename": file[0], "file_data": file_data, "detail": "high"}]}] if file else payload),
                    "store": False,
                    "text": {
                        "format": {
                            "type": "json_schema",
                            "name": stage,
                            "strict": True,
                            "schema": schema,
                        }
                    },
                    "max_output_tokens": max_tokens,
                    "reasoning": {"effort": "low"},
                },
            )
    if response.status_code == 429 and s.llm_provider == "openai":
        try:
            code = response.json().get("error", {}).get("code")
        except (ValueError, AttributeError):
            code = None
        if code in {"billing_not_active", "insufficient_quota"}:
            raise ModelError("기획 AI 계정의 결제 또는 사용 한도 문제로 실행을 시작하지 못했어요. 업무 관리자에게 알려 주세요.")
    if response.status_code >= 400:
        raise ModelError(
            f"모델 공급자 응답 오류 (HTTP {response.status_code}). 서버 키·모델·한도를 확인해 주세요."
        )
    data = response.json()
    usage = {
        "stage": stage, "provider": s.llm_provider, "model": s.model,
        "prompt_version": prompt_version, "response_id": data.get("id"),
        "tokens": data.get("usage", {}), "elapsed_seconds": round(time.monotonic() - started, 3),
    }
    if s.llm_provider == "openrouter":
        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ModelError("모델 응답이 완료되지 않았습니다.", usage=usage)
        content = choice["message"].get("content")
    else:
        if data.get("status") != "completed":
            raise ModelError("모델 응답이 완료되지 않았습니다.", usage=usage)
        content = "".join(
            p.get("text", "")
            for item in data.get("output", [])
            for p in item.get("content", [])
            if p.get("type") == "output_text"
        )
    if not content:
        raise ModelError("모델이 구조화된 결과를 반환하지 않았습니다.", usage=usage)
    try:
        return result_model.model_validate_json(content).model_dump(), usage
    except ValidationError as exc:
        if result_model in {ReadinessDiscussion, Readiness}:
            issues = []
            for error in exc.errors(include_input=False, include_context=False, include_url=False)[:8]:
                # An unexpected field name can contain model output. Keep only its parent path.
                loc = error["loc"][:-1] if error["type"] == "extra_forbidden" else error["loc"]
                path = ".".join(map(str, loc)) or "response"
                reason = error["msg"] if error["type"] == "value_error" else error["type"]
                issues.append(f"{path}: {reason}")
            key = "discussion_format_issues" if result_model is ReadinessDiscussion else "readiness_format_issues"
            usage[key] = issues
        raise ModelError("모델 결과가 지정된 응답 형식과 일치하지 않습니다.", usage=usage) from None


def json_completion(system, user, max_tokens, timeout):
    """One live JSON-object call outside a job (the planning file pick); returns the text. Failures raise."""
    s = settings()
    headers = {"Authorization": "Bearer " + s.api_key, "Content-Type": "application/json"}
    with httpx.Client(timeout=timeout) as client:
        if s.llm_provider == "openrouter":
            response = client.post("https://openrouter.ai/api/v1/chat/completions", headers=headers, json={
                "model": s.model,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "response_format": {"type": "json_object"}, "max_tokens": max_tokens,
                "reasoning": {"effort": "low"}, "provider": {"require_parameters": True},
            })
        else:
            response = client.post("https://api.openai.com/v1/responses", headers=headers, json={
                "model": s.model, "instructions": system, "input": user, "store": False,
                "text": {"format": {"type": "json_object"}}, "max_output_tokens": max_tokens,
                "reasoning": {"effort": "low"},
            })
    response.raise_for_status()
    data = response.json()
    if s.llm_provider == "openrouter":
        choice = data["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError("incomplete response")
        return choice["message"].get("content") or ""
    if data.get("status") != "completed":
        raise ValueError("incomplete response")
    return "".join(p.get("text", "") for item in data.get("output", []) for p in item.get("content", [])
                   if p.get("type") == "output_text")


def mock_result(stage, ctx, prompt_version=None):
    """Explicit local UI fixture. Never used as a fallback for live generation."""
    if stage == "readiness":
        from .business_readiness import mock_readiness
        return mock_readiness(ctx)
    if stage == "discuss" and prompt_version in READINESS_DISCUSSION_VERSIONS:
        from .business_readiness import mock_readiness
        result = mock_result(stage, ctx, DISCUSSION_VERSION)
        result.pop("questions")
        result["readiness"] = mock_readiness(ctx)
        if result["readiness"]["source_blocker"] or result["readiness"]["questions"]:
            result["reply"] = result["reply"].split("\n내용을 다듬은 뒤")[0]
        return result
    if stage in {"policy_extract", "policy_check", "experience", "semantic_review"}:
        from .planning_mock import result
        return result(stage, ctx)
    idea = ctx.get("idea", "새로운 제품")
    answers = ctx.get("answers", {})
    title = idea.split("\n")[0][:55]
    actor = answers.get("audience") or "일반 사용자"
    device = "mobile" if "모바일" in answers.get("platform", "") else "desktop"
    source = ctx.get("source_context")
    if stage == "discuss":
        if ctx.get("documents"):
            ctx = {**ctx, "request": ctx["request"] + "\n" + "\n".join(f"{doc['filename']} {page['page']}쪽: {page['text']}" for doc in ctx["documents"] for page in doc["analysis"]["pages"])}
        previous = ctx.get("conversation_brief") or {}
        statements = previous.get("user_statements", []) + [ctx["request"]]
        if prompt_version in SHORT_DISCUSSION_VERSIONS:
            # Synthetic ambiguity fixture; this is not a production intent classifier.
            unclear = ctx["request"].startswith("업무를 개선하고 싶어요.")
            open_questions = previous.get("open_questions", []) or ["필수 입력 여부와 기존 기록 처리 방식은 미정입니다."]
            return {"reply": "변경할 업무를 알려주시면 짧은 초안을 작성할게요." if unclear else
                            "업무 초안\n변경 내용: " + ctx["request"] +
                            "\n필요한 화면: 요청한 업무 화면(세부 구성 확인 필요)" +
                            "\n확인사항: " + " / ".join(open_questions) +
                            "\n추천안(미확정): 미정 규칙은 초안을 보며 구체화합니다." +
                            "\n내용을 다듬은 뒤 ‘상세 기획 만들기’를 눌러 주세요.",
                    "brief": {"current_work": previous.get("current_work") or (source or {}).get("name", "현재 업무"),
                              "problem": previous.get("problem") or ctx["request"], "desired_change": ctx["request"],
                              "actors": previous.get("actors", []), "rules": previous.get("rules", []),
                              "exceptions": previous.get("exceptions", []), "confirmed_facts": previous.get("confirmed_facts", []),
                              "user_statements": statements[-20:], "open_questions": open_questions},
                    "suggestions": [],
                    "questions": [{"key": "business_target", "title": "어떤 업무를 바꾸고 싶으신가요?",
                                   "options": ["입력하는 업무", "조회하는 업무", "승인하는 업무"]}] if unclear else []}
        return {"reply": "말씀하신 업무 내용을 정리했어요. " + ctx["request"][:250] + "\n아래 질문에 답하거나 자유롭게 대화를 이어가 주세요. 준비되면 ‘기획 초안 만들기’를 눌러 주세요.",
                "brief": {"current_work": previous.get("current_work") or (source or {}).get("name", "현재 업무"),
                          "problem": previous.get("problem") or ctx["request"], "desired_change": ctx["request"],
                          "actors": previous.get("actors", []), "rules": previous.get("rules", []),
                          "exceptions": previous.get("exceptions", []), "confirmed_facts": previous.get("confirmed_facts", []),
                          "user_statements": statements[-20:], "open_questions": ["담당자와 예외 처리 기준 확인"]},
                "suggestions": [],
                "questions": [{"key": "next_business_decision",
                               "title": "예외가 발생하면 어떻게 처리할까요?" if len(statements) > 1 else "이 업무의 확인과 승인은 누가 하나요?",
                               "options": ["담당자가 확인 후 다시 요청해요", "팀장에게 전달해요", "아직 정하지 않았어요"] if len(statements) > 1 else ["담당자가 직접 처리해요", "담당자가 요청하고 팀장이 승인해요", "아직 정하지 않았어요"]}]}
    if source and stage == "questions":
        return {"questions": [
            {"key": "scope", "title": "변경 정책의 범위를 어디까지 적용할까요?",
             "options": ["요청한 기능만", "관련 기능도 포함"]},
        ]}
    if stage == "implementation":
        item = next(iter(source["evidence"]), None)
        refs = [item["id"]] if item else []
        targets = [item["path"]] if item else []
        return {
            "current_behavior": f"로컬 데모. 선택된 근거 {', '.join(targets) or '없음'}",
            "proposed_behavior": ctx["request"], "confirmed_policy": [],
            "preserve": ["기존 동작을 유지한다."], "exceptions": [], "assumptions": [],
            "unresolved": ["로컬 데모. 실제 코드 동작과 적용 범위를 확인해야 한다."],
            "scope": [{"area": source["name"], "disposition": "unverified",
                       "reason": "로컬 데모", "evidence_ids": refs}],
            "tasks": [{"id": "TASK-1", "requirement_ids": [ctx["generated"]["features"]["requirements"][0]["id"]],
                       "evidence_ids": refs, "acceptance_ids": ["AC-1"], "existing_targets": targets,
                       "proposed_targets": [], "reuse": "기존 동작 확인", "implementation": ctx["request"]}],
            "acceptance": [{"id": "AC-1", "scenario": "변경 후 요구한 흐름과 기존 흐름을 재현한다."}],
        }
    if stage == "questions":
        return {
            "questions": [
                {
                    "key": "audience",
                    "title": "이 제품을 주로 누가 사용하나요?",
                    "options": ["팀 구성원", "개인 사용자", "운영 관리자"],
                },
                {
                    "key": "goal",
                    "title": "가장 먼저 해결할 문제는 무엇인가요?",
                    "options": [
                        "반복 업무 줄이기",
                        "진행 상황 한눈에 보기",
                        "필요한 정보 빠르게 찾기",
                    ],
                },
                {
                    "key": "platform",
                    "title": "어떤 환경에서 사용하나요?",
                    "options": ["데스크톱 웹", "모바일 앱", "웹과 모바일"],
                },
            ]
        }
    if stage == "prd":
        items = [
            ("intro", "개요", "한 줄 정의", title),
            (
                "goal",
                "개요",
                "제품 목표",
                f"{actor}가 {answers.get('goal') or '핵심 작업을 간단하게 완료하기'}를 달성하도록 돕습니다.",
            ),
            ("background", "개요", "배경", idea),
            (
                "problem",
                "문제 및 해결 방안",
                "사용자 문제",
                "정보와 작업이 여러 곳에 흩어져 현재 상태를 파악하고 다음 행동을 결정하는 데 시간이 걸립니다.",
            ),
            (
                "solution",
                "문제 및 해결 방안",
                "해결 방안",
                "작업을 한 공간에 모으고 생성·상세 확인·수정·완료를 이어서 수행합니다.",
            ),
            (
                "difference",
                "문제 및 해결 방안",
                "차별점",
                "목록과 상세를 연결해 맥락 전환을 줄이고 변경 내역을 남깁니다.",
            ),
            ("audience", "타겟 및 시나리오", "타겟 사용자", actor),
            (
                "scenario",
                "타겟 및 시나리오",
                "사용자 시나리오",
                "사용자가 대시보드에서 현황을 확인하고 새 항목을 작성한 뒤 상세 화면에서 내용을 검토하고 저장합니다.",
            ),
            (
                "metric",
                "성공과 리스크",
                "핵심 지표",
                "핵심 작업 완료율, 작업 완료까지 걸리는 시간, 재방문율을 측정합니다. 목표 수치는 사용자 검증 후 정합니다.",
            ),
            (
                "risk",
                "성공과 리스크",
                "리스크",
                "중복 입력, 저장 실패, 권한이 없는 정보 노출을 방지해야 합니다.",
            ),
        ]
        return {
            "title": title,
            "sections": [
                {"id": "prd-" + i, "group": g, "title": t, "content": c}
                for i, g, t, c in items
            ],
            "roles": [actor],
            "platforms": [answers.get("platform") or "데스크톱 웹"],
            "assumptions": [
                "로컬 데모용 예시입니다. 실제 제품 내용은 live 모델로 생성해 주세요."
            ],
        }
    if stage == "features":
        names = ["현황과 목록 확인", "새 항목 작성", "상세 조회와 수정"]
        requirements, features = [], []
        for i, name in enumerate(names, 1):
            requirements.append(
                {
                    "id": f"req-{i}",
                    "title": name,
                    "description": f"{actor}가 {name} 작업을 완료할 수 있어야 합니다.",
                    "priority": "P0",
                    "acceptance": [
                        "본인 데이터만 표시됩니다.",
                        "실패 원인과 다시 시도할 방법을 안내합니다.",
                    ],
                }
            )
            features.append(
                {
                    "id": f"feat-{i}",
                    "requirement_id": f"req-{i}",
                    "title": name,
                    "description": f"{title}에서 {name} 기능을 제공합니다.",
                    "actor": actor,
                    "preconditions": ["사용자가 로그인한 상태입니다."],
                    "steps": [
                        "화면에서 대상과 현재 상태를 확인합니다.",
                        "필요한 내용을 입력하거나 항목을 선택합니다.",
                        "작업 결과를 확인합니다.",
                    ],
                    "exceptions": [
                        "저장 실패 시 입력을 유지하고 다시 시도할 수 있습니다.",
                        "접근 권한이 없으면 정보를 노출하지 않습니다.",
                    ],
                    "acceptance": [
                        "필수 입력 누락을 안내합니다.",
                        "새로고침 후 저장한 내용이 유지됩니다.",
                    ],
                }
            )
        return {"requirements": requirements, "features": features}
    if stage == "flow":
        nodes = [
            {
                "id": "node-start",
                "type": "start",
                "title": "서비스 진입",
                "section": "시작",
                "feature_ids": [],
                "x": 80,
                "y": 180,
            },
            {
                "id": "node-home",
                "type": "screen",
                "title": "홈 대시보드",
                "section": "핵심 작업",
                "feature_ids": ["feat-1"],
                "x": 390,
                "y": 180,
            },
            {
                "id": "node-create",
                "type": "screen",
                "title": "새 항목 작성",
                "section": "핵심 작업",
                "feature_ids": ["feat-2"],
                "x": 700,
                "y": 180,
            },
            {
                "id": "node-check",
                "type": "decision",
                "title": "입력이 올바른가요?",
                "section": "입력 검증",
                "feature_ids": ["feat-2"],
                "x": 1010,
                "y": 180,
            },
            {
                "id": "node-detail",
                "type": "screen",
                "title": "상세와 수정",
                "section": "결과 확인",
                "feature_ids": ["feat-3"],
                "x": 1320,
                "y": 180,
            },
            {
                "id": "node-error",
                "type": "action",
                "title": "입력 오류 안내",
                "section": "입력 검증",
                "feature_ids": ["feat-2"],
                "x": 1010,
                "y": 430,
            },
            {
                "id": "node-end",
                "type": "end",
                "title": "작업 완료",
                "section": "결과 확인",
                "feature_ids": [],
                "x": 1630,
                "y": 180,
            },
        ]
        pairs = [
            ("start", "home", ""),
            ("home", "create", "새로 만들기"),
            ("create", "check", "저장"),
            ("check", "detail", "정상"),
            ("check", "error", "오류"),
            ("error", "create", "다시 입력"),
            ("detail", "end", "완료"),
        ]
        return {
            "nodes": nodes,
            "edges": [
                {
                    "id": f"edge-{i}",
                    "source": "node-" + a,
                    "target": "node-" + b,
                    "label": l,
                }
                for i, (a, b, l) in enumerate(pairs)
            ],
        }
    if stage == "wireframes":

        def blocks(prefix, specs):
            return [
                {
                    "id": f"block-{prefix}-{i}",
                    "type": kind,
                    "label": label,
                    "content": content,
                    "target_screen_id": target,
                }
                for i, (kind, label, content, target) in enumerate(specs)
            ]

        return {
            "screens": [
                {
                    "id": "screen-home",
                    "node_id": "node-home",
                    "title": "홈 대시보드",
                    "device": device,
                    "blocks": blocks(
                        "home",
                        [
                            ("navigation", title[:20], "홈 · 내 작업 · 설정", None),
                            (
                                "heading",
                                "오늘의 작업을 시작해 볼까요?",
                                "지금 필요한 정보를 한눈에 확인하세요.",
                                None,
                            ),
                            ("stat", "진행 중", "3개의 작업", None),
                            ("button", "새로 만들기", "", "screen-create"),
                            (
                                "card",
                                "최근 작업",
                                "첫 번째 작업 · 오늘 업데이트",
                                "screen-detail",
                            ),
                            (
                                "list",
                                "내 작업 목록",
                                "진행 중인 항목\n검토가 필요한 항목\n완료한 항목",
                                None,
                            ),
                        ],
                    ),
                },
                {
                    "id": "screen-create",
                    "node_id": "node-create",
                    "title": "새 항목 작성",
                    "device": device,
                    "blocks": blocks(
                        "create",
                        [
                            (
                                "navigation",
                                "새로 만들기",
                                "홈으로 돌아가기",
                                "screen-home",
                            ),
                            (
                                "heading",
                                "새로운 작업",
                                "필요한 정보를 입력해 주세요.",
                                None,
                            ),
                            ("input", "제목", "어떤 작업인가요?", None),
                            (
                                "input",
                                "상세 내용",
                                "목표와 필요한 내용을 적어 주세요.",
                                None,
                            ),
                            (
                                "card",
                                "저장 전 확인",
                                "필수 항목을 입력해야 저장할 수 있습니다.",
                                None,
                            ),
                            ("button", "저장하고 확인하기", "", "screen-detail"),
                        ],
                    ),
                },
                {
                    "id": "screen-detail",
                    "node_id": "node-detail",
                    "title": "상세와 수정",
                    "device": device,
                    "blocks": blocks(
                        "detail",
                        [
                            (
                                "navigation",
                                "작업 상세",
                                "목록으로 돌아가기",
                                "screen-home",
                            ),
                            (
                                "heading",
                                "첫 번째 작업",
                                "진행 중 · 방금 업데이트",
                                None,
                            ),
                            (
                                "card",
                                "상세 정보",
                                "작성한 내용과 현재 상태를 확인합니다.",
                                None,
                            ),
                            (
                                "list",
                                "진행 체크리스트",
                                "필수 정보 확인\n담당자 확인\n최종 검토",
                                None,
                            ),
                            ("button", "목록으로 돌아가기", "", "screen-home"),
                        ],
                    ),
                },
            ]
        }
    if stage in {"revise", "repair"}:
        result = copy.deepcopy(ctx["snapshot"])
        result.pop("design_profile", None)
        result.pop("planning", None)
        result.pop("document_sources", None)
        result.pop("native_ui", None)
        result.pop("source_context", None)
        result.pop("implementation_evidence", None)
        if not ctx.get("native_ui"):
            for screen in result["screens"]:
                screen.pop("native_changes", None)
        if stage == "revise":
            request = ctx.get("request", "수정")
            if ctx.get("review_answers"):
                from .planning_mock import apply_review_answers
                return apply_review_answers(result, ctx)
            target = ctx.get("target_id")
            selected_block = next((b for screen in result["screens"] for b in screen["blocks"] if b["id"] == target), None)
            if selected_block:
                selected_block["label"] = request[:100]
                return result
            selected = next(
                (x for x in result["prd"]["sections"] if x["id"] == target),
                result["prd"]["sections"][1],
            )
            selected["content"] += "\n\n수정 요청 반영(로컬 데모): " + request
        else:
            # The mock repair resolves a missing screen target without rewriting unrelated content.
            screens = {s["id"] for s in result["screens"]}
            for screen in result["screens"]:
                for block in screen["blocks"]:
                    if block["target_screen_id"] and block["target_screen_id"] not in screens:
                        block["target_screen_id"] = None
        return result
    raise ValueError("알 수 없는 생성 단계")
