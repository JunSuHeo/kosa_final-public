"""Strict AI result format for developer API specifications and its server validation."""

from typing import Annotated, Literal
from pydantic import Field
from .route_verification.model import final_decision, normalize_path, path_variables
from .schema import StrictModel

__all__ = ["REMOVAL_REASONS", "ApiSpec", "ApiSpecError", "final_decision", "validate_api_spec"]

Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
FieldType = Literal["string", "integer", "number", "boolean", "object", "array"]
PATH = r"^/[^\s?#]*$"


class ApiSpecError(RuntimeError):
    pass


class RouteRef(StrictModel):
    method: Method
    path: str = Field(max_length=300, pattern=PATH)


class RequestField(StrictModel):
    location: Literal["path", "query", "header", "body"]
    name: str = Field(min_length=1, max_length=300)
    type: FieldType
    required: bool
    description: str = Field(max_length=3000)


class ResponseField(StrictModel):
    name: str = Field(min_length=1, max_length=300)
    type: FieldType
    required: bool
    description: str = Field(max_length=3000)


class Response(StrictModel):
    status: int = Field(ge=200, le=599)
    description: str = Field(max_length=3000)
    fields: list[ResponseField] = Field(max_length=60)


class Evidence(StrictModel):
    evidence_id: str = Field(min_length=1, max_length=80)
    quote: str = Field(min_length=1, max_length=1500)


class Endpoint(StrictModel):
    id: str = Field(max_length=80, pattern=r"^api-.+")
    action: Literal["reuse", "modify", "create"]
    method: Method
    path: str = Field(max_length=300, pattern=PATH)
    current: RouteRef | None
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(max_length=3000)
    change_summary: str = Field(max_length=3000)
    feature_ids: list[Annotated[str, Field(min_length=1, max_length=80)]] = Field(min_length=1, max_length=40)
    auth: str = Field(min_length=1, max_length=1000)
    request_fields: list[RequestField] = Field(max_length=60)
    responses: list[Response] = Field(min_length=1, max_length=12)
    evidence: list[Evidence] = Field(max_length=12)


class ApiSpec(StrictModel):
    summary: str = Field(max_length=3000)
    decision: Literal["changes", "none", "undetermined"]
    decision_reason: str = Field(max_length=3000)
    endpoints: list[Endpoint] = Field(max_length=20)
    assumptions: list[Annotated[str, Field(min_length=1, max_length=1500)]] = Field(max_length=20)
    open_questions: list[Annotated[str, Field(min_length=1, max_length=1500)]] = Field(max_length=20)


def _variable_names(path: str, label: str) -> list[str]:
    names = path_variables(path)
    if names is None or "" in names or len(names) != len(set(names)):
        raise ApiSpecError(f"{label} has empty or duplicate path variables")
    return names


REMOVAL_REASONS = ("quote_mismatch", "unknown_evidence")


def validate_api_spec(spec: dict, snapshot: dict) -> dict[str, dict[str, list[str]]]:
    """Check an AI result against the confirmed snapshot; raises ApiSpecError.

    A reuse/modify citation the fixed excerpts do not back (an evidence ID the model was never given, or a quote that is
    not in the cited excerpt) is removed from `spec` instead of failing the whole spec. Returns
    {reason: {endpoint id: removed evidence IDs}} for both REMOVAL_REASONS so the caller leaves those endpoints
    unconfirmed. Removed IDs and quotes are also masked in the spec's free text (_mask) so they are never shown."""
    features = {item["id"] for item in snapshot.get("features", [])}
    evidence = {item["id"]: item for item in (snapshot.get("source_context") or {}).get("evidence", [])}
    changed = any(item["action"] != "reuse" for item in spec["endpoints"])
    if spec["decision"] == "changes" and not changed:
        raise ApiSpecError("decision changes requires a modify or create endpoint")
    if spec["decision"] != "changes" and changed:
        raise ApiSpecError(f"decision {spec['decision']} cannot include modify or create endpoints")
    ids, routes, needles = set(), set(), set()
    removed = {reason: {} for reason in REMOVAL_REASONS}
    for item in spec["endpoints"]:
        name = item["id"]
        if name in ids:
            raise ApiSpecError(f"duplicate endpoint id {name}")
        ids.add(name)
        normalized = normalize_path(item["path"])
        if normalized is None:
            raise ApiSpecError(f"{name} path cannot be compared")
        if (item["method"], normalized) in routes:
            raise ApiSpecError(f"duplicate method and path in {name}")
        routes.add((item["method"], normalized))
        if set(item["feature_ids"]) - features:
            raise ApiSpecError(f"{name} references an unknown feature")
        declared = _variable_names(item["path"], name)
        path_fields = [field["name"] for field in item["request_fields"] if field["location"] == "path"]
        if set(declared) != set(path_fields) or len(path_fields) != len(set(path_fields)):
            raise ApiSpecError(f"{name} path variables do not match path fields")
        if (item["action"] == "modify") != (item["current"] is not None):
            raise ApiSpecError(f"{name} current is required only for modify")
        if item["current"]:
            _variable_names(item["current"]["path"], f"{name} current")
            if normalize_path(item["current"]["path"]) is None:
                raise ApiSpecError(f"{name} current path cannot be compared")
        if item["action"] == "create":
            if item["evidence"]:
                raise ApiSpecError(f"{name} create must not cite evidence")
        elif not item["evidence"]:
            raise ApiSpecError(f"{name} requires evidence")
        else:
            kept = []
            for cited in item["evidence"]:
                source = evidence.get(cited["evidence_id"])
                if source is None:
                    reason = "unknown_evidence"
                elif not cited["quote"].strip() or cited["quote"] not in source["quote"]:
                    reason = "quote_mismatch"
                else:
                    kept.append(cited)
                    continue
                removed[reason].setdefault(name, []).append(cited["evidence_id"])
                needles.add(cited["evidence_id"])
                if len(cited["quote"].strip()) >= MASK_MIN_QUOTE:
                    needles.add(cited["quote"].strip())
            item["evidence"] = kept
    _mask(spec, needles)
    return removed


MASK = "[제외된 근거]"
MASK_MIN_QUOTE = 8  # shorter removed quotes (a keyword, a brace) would mask ordinary words
STRUCTURAL = {"id", "action", "method", "path", "current", "feature_ids", "evidence", "location", "name", "type",
              "decision"}


def _mask(value, needles):
    """Replace removed evidence IDs and quotes in free text (summary, descriptions, notes), longest first."""
    if not needles:
        return value
    if isinstance(value, str):
        for needle in sorted(needles, key=len, reverse=True):
            value = value.replace(needle, MASK)
        return value
    if isinstance(value, list):
        value[:] = [_mask(item, needles) for item in value]
    elif isinstance(value, dict):
        for key in value:
            if key not in STRUCTURAL:
                value[key] = _mask(value[key], needles)
    return value
