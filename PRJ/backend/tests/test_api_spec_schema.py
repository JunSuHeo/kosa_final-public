import copy
import pytest
from pydantic import ValidationError
from app.api_spec_schema import ApiSpec, ApiSpecError, final_decision, validate_api_spec
from app.route_verification import verify_routes
from app.route_verification.model import normalize_path

SNAPSHOT = {"features": [{"id": "feat-1"}], "source_context": {"evidence": [
    {"id": "code-1", "path": "api.py", "start_line": 1, "end_line": 2, "quote": "@app.get('/items/{id}')\ndef item(id): pass"}]}}

def endpoint(action="reuse", **changes):
    value = {"id": "api-1", "action": action, "method": "GET", "path": "/items/{id}", "current": None,
        "title": "조회", "description": "항목 조회", "change_summary": "", "feature_ids": ["feat-1"], "auth": "미확인",
        "request_fields": [{"location": "path", "name": "id", "type": "string", "required": True, "description": "ID"}],
        "responses": [{"status": 200, "description": "성공", "fields": []}],
        "evidence": [] if action == "create" else [{"evidence_id": "code-1", "quote": "@app.get('/items/{id}')"}]}
    if action == "modify":
        value["current"] = {"method": "GET", "path": "/items/{id}"}
    return {**value, **changes}

def spec(decision, *endpoints):
    return {"summary": "요약", "decision": decision, "decision_reason": "근거", "endpoints": list(endpoints), "assumptions": [], "open_questions": []}

@pytest.mark.parametrize("value", [
    spec("none"), spec("undetermined"), spec("none", endpoint()),
    spec("changes", endpoint("modify")), spec("changes", endpoint("create")),
])
def test_valid_specs(value):
    validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)

@pytest.mark.parametrize("value", [
    spec("changes"), spec("changes", endpoint()), spec("none", endpoint("create")), spec("undetermined", endpoint("modify")),
    spec("none", endpoint(feature_ids=["missing"])),
    spec("none", endpoint(request_fields=[])),
    spec("none", endpoint(), endpoint(id="api-2", path="/items/{item_id}", request_fields=[{**endpoint()["request_fields"][0], "name": "item_id"}])),
    spec("none", endpoint(), endpoint(path="/other", request_fields=[])),
    spec("none", endpoint(evidence=[])),
    spec("none", endpoint(evidence=[{"evidence_id": "code-1", "quote": "invented"}])),
    spec("none", endpoint(evidence=[{"evidence_id": "missing", "quote": "@app"}])),
    spec("changes", endpoint("create", evidence=endpoint()["evidence"])),
    spec("changes", endpoint("modify", current=None)),
    spec("none", endpoint(current={"method": "GET", "path": "/items/{id}"})),
])
def test_semantic_errors(value):
    with pytest.raises(ApiSpecError):
        validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)

@pytest.mark.parametrize("change", [{"responses": []}, {"feature_ids": []}, {"path": "items"}, {"method": "TRACE"}, {"id": "route-1"},
                                    {"evidence": [{"evidence_id": "code-1", "quote": ""}]}])
def test_malformed_endpoint(change):
    with pytest.raises(ValidationError):
        ApiSpec.model_validate(spec("none", endpoint(**change)))

def test_unconfirmed_reuse_changes_none_without_mutating_ai_result():
    value = spec("none", endpoint())
    original = copy.deepcopy(value)
    checks = verify_routes(value, SNAPSHOT["source_context"], {})
    assert checks["api-1"]["reason"] == "unsupported_framework"
    assert final_decision(value, checks)["decision"] == "undetermined"
    assert final_decision(value, {"api-1": {**checks["api-1"], "status": "confirmed"}})["decision"] == "none"
    assert value == original

@pytest.mark.parametrize("path,expected", [("/a/{id}", "/a/{}"), ("/a/{id:[0-9]{2}}", "/a/{}"), ("/a/", "/a/"), ("/a/*", None), ("/a/{id", None)])
def test_normalize_path(path, expected):
    assert normalize_path(path) == expected

def idfield(name):
    return {"location": "path", "name": name, "type": "string", "required": True, "description": "ID"}

@pytest.mark.parametrize("value", [
    spec("none", endpoint(path="/a/{id}/{id}", request_fields=[idfield("id")])),
    spec("none", endpoint(path="/a/{id}/{id}", request_fields=[idfield("id"), idfield("id")])),
    spec("none", endpoint(path="/a/{}", request_fields=[])),
    spec("none", endpoint(path="/a/{:x}", request_fields=[])),
    spec("changes", endpoint("modify", current={"method": "GET", "path": "/a/{id}/{id}"})),
    spec("changes", endpoint("modify", current={"method": "GET", "path": "/a/{}"})),
])
def test_duplicate_or_empty_path_variables(value):
    with pytest.raises(ApiSpecError):
        validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)

def test_modify_uses_changed_path_variables():
    value = spec("changes", endpoint("modify", path="/items/{item_id}", request_fields=[idfield("item_id")]))
    validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)
    stale = spec("changes", endpoint("modify", path="/items/{item_id}"))
    with pytest.raises(ApiSpecError):
        validate_api_spec(ApiSpec.model_validate(stale).model_dump(), SNAPSHOT)

@pytest.mark.parametrize("change,ok", [
    ({"feature_ids": ["f" * 80]}, True), ({"feature_ids": ["f" * 81]}, False), ({"feature_ids": [""]}, False),
])
def test_feature_id_limits(change, ok):
    build = lambda: ApiSpec.model_validate(spec("none", endpoint(**change)))
    if ok:
        build()
    else:
        with pytest.raises(ValidationError):
            build()

@pytest.mark.parametrize("key", ["assumptions", "open_questions"])
@pytest.mark.parametrize("item,ok", [("a" * 1500, True), ("a" * 1501, False), ("", False)])
def test_note_item_limits(key, item, ok):
    build = lambda: ApiSpec.model_validate({**spec("none"), key: [item]})
    if ok:
        build()
    else:
        with pytest.raises(ValidationError):
            build()
