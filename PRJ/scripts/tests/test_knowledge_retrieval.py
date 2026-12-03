"""Pure tests for knowledge_retrieval/evaluate.py. No DB, Graphify or embedding server; run from PRJ/backend."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "knowledge_retrieval"))
import evaluate as ev  # noqa: E402


def test_recall_and_reciprocal_rank():
    ranked = ["a", "x", "b", "y", "z", "c"]
    assert ev.recall_at(ranked, ["a", "b", "c"], 5) == pytest.approx(2 / 3)
    assert ev.recall_at(ranked, ["a", "b", "c"], 10) == 1
    assert ev.reciprocal_rank(ranked, ["b", "c"]) == pytest.approx(1 / 3)
    assert ev.reciprocal_rank(ranked, ["missing"]) == 0


def test_score_deduplicates_before_cutoff():
    # Evidence repeats a path per excerpt; ranks count distinct paths.
    ranked = ["r", "r", "r", "a", "a", "b", "c", "d", "e"]
    result = ev.score(ranked, ["e"])
    assert result["ranked"] == ["r", "a", "b", "c", "d", "e"]
    assert result["recall@5"] == 0 and result["recall@10"] == 1
    assert result["mrr"] == pytest.approx(1 / 6)


def test_without_rule_files_drops_only_rule_basenames():
    ranked = ["README.md", "PRJ/AGENTS.md", "src/readme_parser.py", "web/package.json", "app/x.py"]
    assert ev.without_rule_files(ranked, {"readme.md", "agents.md", "package.json"}) == [
        "src/readme_parser.py", "app/x.py"]


def test_summarize_splits_needs_graph_and_repo():
    def case(repo, graph, recall):
        return {"repo": repo, "needs_graph": graph,
                "strategies": {"s": {"recall@5": recall, "recall@10": recall, "mrr": recall}}}

    summary = ev.summarize([case("a", True, 1.0), case("a", False, 0.0), case("b", True, 0.5)])["s"]
    assert summary["all"] == {"n": 3, "recall@5": 0.5, "recall@10": 0.5, "mrr": 0.5}
    assert summary["needs_graph"]["n"] == 2 and summary["needs_graph"]["mrr"] == 0.75
    assert summary["no_graph"]["mrr"] == 0
    assert summary["repo:b"] == {"n": 1, "recall@5": 0.5, "recall@10": 0.5, "mrr": 0.5}
    assert "| s | all | 3 | 0.500 | 0.500 | 0.500 |" in ev.markdown({"s": summary})


def test_validate_golden_reports_problems():
    golden = {"repos": [{"id": "r", "commit": "abc"}], "cases": [
        {"id": "c", "repo": "r", "request": "x", "expected_paths": ["p", "p"], "needs_graph": True},
        {"id": "c", "repo": "other", "request": " ", "expected_paths": [], "needs_graph": "yes"},
    ]}
    errors = "\n".join(ev.validate_golden(golden))
    for message in ("full SHA", "duplicate id", "unknown repo", "required", "duplicate expected", "boolean"):
        assert message in errors


def test_golden_set_shape():
    golden = json.loads(ev.GOLDEN.read_text())
    assert ev.validate_golden(golden) == []
    cases = golden["cases"]
    assert 20 <= len(cases) <= 30
    assert {case["repo"] for case in cases} == {repo["id"] for repo in golden["repos"]}
    assert any(case["needs_graph"] for case in cases) and not all(case["needs_graph"] for case in cases)


def test_ai_perf_keyword_splits_identifiers_drops_zero_and_rescues_code_keywords():
    import re
    import ai_perf_keyword as ai
    assert ai.query_terms("planningContext 검색을 고쳐요") == {
        "planningcontext": 1.0, "planning": 0.5, "context": 0.5, "검색을": 1.0, "검색": 1.0, "고쳐요": 1.0}
    analysis = {"manifest": [{"path": p, "sha256": p} for p in ("README.md", "a.py", "b.py")],
                "files": {"README.md": "intro", "a.py": "var x = planning", "b.py": "nothing here"}}
    chunks, seeds = ai.score_chunks(analysis, "planning", {"readme.md"}, re.compile("secret"))
    assert set(seeds) == {"a.py"}
    assert [path for path, *_ in ai.planning_order(chunks)] == ["README.md", "a.py"]  # rule +3; b.py has no score
    chunks, seeds = ai.score_chunks(analysis, "Replace var", {"readme.md"}, re.compile("secret"))
    assert set(seeds) == {"a.py"}  # "var" is a stopword, scored only because nothing else matched


def test_check_target_resolves_like_libpq_and_refuses_overrides():
    ok = "postgresql://studio:studio@127.0.0.1:54341/studio_knowledge_eval"
    assert ev.check_target(ok) == ("127.0.0.1", 54341)
    for url in [
        "postgresql://studio@db.example.com:5432/studio_knowledge_eval",
        ok.replace("studio_knowledge_eval", "studio"),
        ok + "?host=db.example.com",  # query parameters override the URL host in libpq
        ok + "?hostaddr=10.0.0.5",
        ok + "?dbname=postgres",
        ok + "?service=prod",
        "postgresql://studio@127.0.0.1/studio_knowledge_eval",  # port would come from PGPORT
        "postgresql://studio@127.0.0.1,db.example.com:54341/studio_knowledge_eval",
    ]:
        with pytest.raises(SystemExit):
            ev.check_target(url)


def test_check_connection_compares_the_reached_server():
    from types import SimpleNamespace
    ev.check_connection(SimpleNamespace(host="127.0.0.1", port=54341, dbname="studio_knowledge_eval"), ("127.0.0.1", 54341))
    for info in [SimpleNamespace(host="10.0.0.5", port=54341, dbname="studio_knowledge_eval"),
                 SimpleNamespace(host="127.0.0.1", port=5432, dbname="studio_knowledge_eval"),
                 SimpleNamespace(host="127.0.0.1", port=54341, dbname="studio")]:
        with pytest.raises(SystemExit):
            ev.check_connection(info, ("127.0.0.1", 54341))


def test_reused_index_must_match_model_and_graph_version():
    class Connection:
        def __init__(self, row):
            self.row = row

        def execute(self, sql, params):
            return type("Result", (), {"fetchone": lambda _: self.row})()

    snapshot = {"id": "s", "analysis_version": "v"}
    row = {"embedding_model": "embeddinggemma", "graph_version": "graphify 0.9.124"}
    assert ev.index_options(Connection(row), snapshot, "embeddinggemma", "graphify 0.9.124") == "embeddinggemma"
    assert ev.index_options(Connection(None), snapshot, "embeddinggemma", "graphify 0.9.124") is None
    with pytest.raises(SystemExit):
        ev.index_options(Connection(row), snapshot, "nomic-embed-text", "graphify 0.9.124")
    with pytest.raises(SystemExit):
        ev.index_options(Connection(row), snapshot, "embeddinggemma", "graphify 0.9.125")
