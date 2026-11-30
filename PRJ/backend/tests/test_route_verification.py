import pytest
from app import route_verification
from app.route_verification.model import Route, match_route

def found(**changes):
    return Route(**{"framework": "spring_boot", "app": "a", "methods": frozenset({"GET"}), "path": "/items/{itemId}", "file": "Api.java", "start_line": 3, "end_line": 5, **changes})

@pytest.mark.parametrize("method,path,cited,routes,reason", [
    ("GET", "/items/{id}", {"Api.java"}, [found()], None),
    ("POST", "/items/{id}", {"Api.java"}, [found(methods=None)], None),
    ("POST", "/items/{id}", {"Api.java"}, [found()], "not_found"),
    ("GET", "/items/{id}/", {"Api.java"}, [found()], "not_found"),
    ("GET", "/items/{id}", {"Other.java"}, [found()], "uncited_file"),
    ("GET", "/items/{id}", {"Api.java"}, [found(), found(app="b")], "ambiguous_app"),
    ("GET", "/items/{id}", {"Api.java"}, [found(), found(app="b", file="Other.java")], None),
])
def test_match(method, path, cited, routes, reason):
    result = match_route(method, path, cited, routes)
    assert (result["status"], result["reason"]) == ("unconfirmed" if reason else "confirmed", reason)
    if not reason:
        assert result["declarations"] == [{"path": "Api.java", "start_line": 3, "end_line": 5}]
        assert result["any_method"] is (routes[0].methods is None)
        assert result["config_prefix_excluded"] is True

def test_modify_uses_current_and_other_extractors_survive(monkeypatch):
    def broken(files):
        raise RecursionError("test")
    monkeypatch.setattr(route_verification, "EXTRACTORS", (broken, lambda files: [found()]))
    endpoint = {"id": "api-1", "action": "modify", "method": "POST", "path": "/new", "current": {"method": "GET", "path": "/items/{id}"},
                "evidence": [{"evidence_id": "code-1", "quote": "x"}]}
    context = {"evidence": [{"id": "code-1", "path": "Api.java"}]}
    value = {"endpoints": [endpoint, {**endpoint, "id": "api-2", "action": "create", "current": None, "evidence": []}]}
    result = route_verification.verify_routes(value, context, {})
    assert set(result) == {"api-1"} and result["api-1"]["status"] == "confirmed"
