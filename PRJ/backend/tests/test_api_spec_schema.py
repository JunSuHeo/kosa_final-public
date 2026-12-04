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
    spec("changes", endpoint("create", evidence=endpoint()["evidence"])),
    spec("changes", endpoint("create", evidence=[{"evidence_id": "missing", "quote": "@app"}])),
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
    assert checks["api-1"]["reason"] == "not_found"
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


UNKNOWN = {"evidence_id": "missing", "quote": "@app"}
MISMATCH = {"evidence_id": "code-1", "quote": "invented"}
NONE = {"quote_mismatch": {}, "unknown_evidence": {}}

@pytest.mark.parametrize("action", ["reuse", "modify"])
@pytest.mark.parametrize("keep", [True, False])
@pytest.mark.parametrize("bad,reason,cited", [(UNKNOWN, "unknown_evidence", "missing"), (MISMATCH, "quote_mismatch", "code-1"),
                                              ({"evidence_id": "code-1", "quote": " "}, "quote_mismatch", "code-1")])
def test_unbacked_citation_is_removed_and_returned(action, keep, bad, reason, cited):
    known = endpoint()["evidence"]
    value = ApiSpec.model_validate(spec("none" if action == "reuse" else "changes",
                                        endpoint(action, evidence=(known if keep else []) + [bad]))).model_dump()
    assert validate_api_spec(value, SNAPSHOT) == {**NONE, reason: {"api-1": [cited]}}
    assert value["endpoints"][0]["evidence"] == (known if keep else [])

def test_both_reasons_on_one_endpoint():
    value = ApiSpec.model_validate(spec("none", endpoint(evidence=[MISMATCH, UNKNOWN]))).model_dump()
    assert validate_api_spec(value, SNAPSHOT) == {"quote_mismatch": {"api-1": ["code-1"]}, "unknown_evidence": {"api-1": ["missing"]}}
    assert value["endpoints"][0]["evidence"] == []

def test_valid_spec_removes_nothing():
    value = ApiSpec.model_validate(spec("none", endpoint())).model_dump()
    original = copy.deepcopy(value)
    assert validate_api_spec(value, SNAPSHOT) == NONE and value == original

def test_removed_endpoint_is_unconfirmed_even_when_route_matches():
    from app.api_specs import REMOVED_EVIDENCE_REASON, _verified
    files = {"api.py": "from fastapi import FastAPI\napp = FastAPI()\n@app.get('/items/{id}')\ndef item(id): pass\n"
                      "@app.get('/other')\ndef other(): pass\n"}
    context = {"evidence": [{**SNAPSHOT["source_context"]["evidence"][0], "path": "api.py"}]}
    other = endpoint(id="api-2", path="/other", request_fields=[])
    value = spec("none", endpoint(), other)
    plain = _verified(copy.deepcopy(value), context, files)["verification"]
    assert [plain["endpoints"][k]["status"] for k in ("api-1", "api-2")] == ["confirmed", "confirmed"]
    assert plain["decision"] == "none"
    # One of two existing APIs lost a citation: only it is unconfirmed; the existing "none" rule makes it undetermined.
    result = _verified(copy.deepcopy(value), context, files, {**NONE, "quote_mismatch": {"api-1": ["code-1"]}})
    assert result["verification"]["endpoints"]["api-1"] == {
        "status": "unconfirmed", "reason": "quote_mismatch", "declarations": [], "any_method": False,
        "config_prefix_excluded": False}
    assert result["verification"]["endpoints"]["api-2"]["status"] == "confirmed"
    assert result["verification"]["decision"] == "undetermined"
    assert result["verification"]["reason"] != REMOVED_EVIDENCE_REASON
    assert result["quote_mismatch"] == [{"endpoint_id": "api-1", "evidence_ids": ["code-1"]}] and "unknown_evidence" not in result
    # Every endpoint lost citations (either reason): undetermined for that reason, whatever the AI decided.
    modify = spec("changes", endpoint("modify"), {**endpoint("modify"), "id": "api-2", "path": "/items/{id}/x"})
    result = _verified(modify, context, files, {"unknown_evidence": {"api-1": ["missing"]}, "quote_mismatch": {"api-2": ["code-1"]}})
    assert result["spec"]["decision"] == "changes"
    assert (result["verification"]["decision"], result["verification"]["reason"]) == ("undetermined", REMOVED_EVIDENCE_REASON)
    # Both reasons on one endpoint: unknown_evidence is reported.
    both = _verified(copy.deepcopy(value), context, files, {"unknown_evidence": {"api-1": ["missing"]}, "quote_mismatch": {"api-1": ["code-1"]}})
    assert both["verification"]["endpoints"]["api-1"]["reason"] == "unknown_evidence"
    # A create endpoint still needs a change, so the AI decision stands.
    mixed = spec("changes", endpoint("modify"), endpoint("create", id="api-2", path="/new", request_fields=[]))
    result = _verified(mixed, context, files, {**NONE, "unknown_evidence": {"api-1": ["missing"]}})
    assert result["verification"]["decision"] == "changes"
    assert result["verification"]["endpoints"]["api-1"]["reason"] == "unknown_evidence"
    assert not {"unknown_evidence", "quote_mismatch"} & set(_verified(copy.deepcopy(value), context, files, NONE))


def test_removed_ids_and_quotes_are_masked_in_free_text():
    long_quote = {"evidence_id": "code-1", "quote": "invented code text"}
    value = spec("none", endpoint(evidence=endpoint()["evidence"] + [long_quote, UNKNOWN],
                                  description="missing 근거와 invented code text 참고, @app 유지"))
    value["summary"] = "missing / invented code text"
    value["assumptions"] = ["invented code text"]
    value = ApiSpec.model_validate(value).model_dump()
    validate_api_spec(value, SNAPSHOT)
    item = value["endpoints"][0]
    # IDs are masked; long removed quotes are masked; a short one ("@app", also part of the kept quote) is not.
    assert item["description"] == "[제외된 근거] 근거와 [제외된 근거] 참고, @app 유지"
    assert value["summary"] == "[제외된 근거] / [제외된 근거]" and value["assumptions"] == ["[제외된 근거]"]
    assert item["id"] == "api-1" and item["evidence"] == endpoint()["evidence"]
