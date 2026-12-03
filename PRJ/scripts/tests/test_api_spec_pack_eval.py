import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "knowledge_retrieval"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
import api_spec_pack_eval as pack_eval  # noqa: E402
from app.route_verification.model import Route  # noqa: E402


def route(methods, path):
    return Route("spring_mvc", "mvc::d", frozenset(methods) if methods else None, path, "A.java", 1, 2)


def test_preflight_lists_expected_routes_the_verifier_cannot_confirm():
    cases = [{"expected_routes": [["GET", "/order/view"], ["POST", "/order/new"], ["GET", "/items/{id}"]]}]
    routes = [route({"GET"}, "/order/view"), route(None, "/order/new"), route({"GET"}, "/items/{itemId}")]
    assert pack_eval.unverifiable(cases, routes) == []
    # jpetstore: view-returning handlers are not API routes, so nothing is extracted.
    assert pack_eval.unverifiable(cases, []) == [("GET", "/items/{id}"), ("GET", "/order/view"), ("POST", "/order/new")]
    assert pack_eval.unverifiable(cases, [route({"POST"}, "/order/view")]) == [
        ("GET", "/items/{id}"), ("GET", "/order/view"), ("POST", "/order/new")]


def test_relative_paths_resolve_against_the_callers_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    args = pack_eval.parse_args(["--database-url", "x", "--repos-root", "repos", "--graphify", "g",
                                 "--cases", "cases.json", "--llm-env", "../.env", "--out", "out"])
    assert args.cases == tmp_path.resolve() / "cases.json"
    assert args.llm_env == tmp_path.resolve().parent / ".env"
    assert args.out == tmp_path.resolve() / "out"
    assert pack_eval.parse_args(["--database-url", "x", "--repos-root", "r", "--graphify", "g", "--dry-run"]).cases == pack_eval.CASES
