"""Pure tests for knowledge_retrieval/evaluate.py. No DB, Graphify or embedding server; run from PRJ/backend."""
import json
import re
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
        return {"repo": repo, "needs_graph": graph, "strategies": {"s": dict.fromkeys(ev.METRICS, recall)}}

    summary = ev.summarize([case("a", True, 1.0), case("a", False, 0.0), case("b", True, 0.5)])["s"]
    assert summary["all"] == {"n": 3, **dict.fromkeys(ev.METRICS, 0.5)}
    assert summary["needs_graph"]["n"] == 2 and summary["needs_graph"]["mrr"] == 0.75
    assert summary["no_graph"]["mrr"] == 0
    assert summary["repo:b"] == {"n": 1, **dict.fromkeys(ev.METRICS, 0.5)}
    assert "| s | all | 3 | 0.500 | 0.500 | 0.500 | 0.500 | 0.500 |" in ev.markdown({"s": summary})
    assert not any(subset.startswith("version:") for subset in summary)  # one version: no split


def test_summarize_splits_golden_versions():
    def case(version, recall):
        row = {"repo": "a", "needs_graph": True, "strategies": {"s": dict.fromkeys(ev.METRICS, recall)}}
        return {**row, "version": version} if version else row  # no version means 1

    summary = ev.summarize([case(None, 1.0), case(1, 0.0), case(2, 0.5)])["s"]
    assert summary["version:1"]["n"] == 2 and summary["version:1"]["mrr"] == 0.5
    assert summary["version:2"] == {"n": 1, **dict.fromkeys(ev.METRICS, 0.5)}
    assert summary["all"]["n"] == 3


def test_bundle_recall_and_ndcg():
    ranked = [f"p{i}" for i in range(12)]  # the bundle is longer than the ranking cutoffs
    result = ev.score(ranked, ["p0", "p11", "missing"])
    assert result["recall@bundle"] == pytest.approx(2 / 3) and result["recall@10"] == pytest.approx(1 / 3)
    assert ev.score(ranked, ["p2"])["ndcg@10"] == pytest.approx(1 / 2)  # 1/log2(4) over an ideal 1
    assert ev.score(ranked, ["p11"])["ndcg@10"] == 0  # outside the top 10
    assert ev.score(["a", "b"], ["a", "b"])["ndcg@10"] == pytest.approx(1)
    assert ev.ndcg_at(["b", "a"], {"a", "b", "c"}, 10) == pytest.approx(
        (1 + 1 / 1.5849625007211562) / (1 + 1 / 1.5849625007211562 + 0.5))


def test_paired_bootstrap_is_deterministic_and_brackets_the_mean():
    first, second = [1, 1, 0.5, 1, 0.75], [0, 0.5, 0.5, 0, 0.25]
    result = ev.paired_bootstrap(first, second, resamples=500)
    assert result == ev.paired_bootstrap(first, second, resamples=500)
    assert result["n"] == 5 and result["mean"] == pytest.approx(0.6)
    assert result["lo"] <= result["mean"] <= result["hi"]
    same = ev.paired_bootstrap([0.5, 1], [0.5, 1], resamples=100)
    assert (same["mean"], same["lo"], same["hi"]) == (0, 0, 0)


def test_compare_runs_only_available_pairs_and_pools_mes():
    def case(repo, hybrid, keyword):
        return {"repo": repo, "strategies": {"hybrid_tests": {"recall@bundle": hybrid}, "keyword": {"recall@bundle": keyword}}}

    cases = [case("mes-fe", 1, 0), case("mes-backend", 1, 0.5), case("realworld", 0.5, 0.5)]
    result = ev.compare(cases)
    assert list(result) == ["hybrid_tests-keyword"]  # vector and nograph were not run
    assert set(result["hybrid_tests-keyword"]) == {"all", "repo:mes-fe", "repo:mes-backend", "repo:realworld", "mes-pooled"}
    assert result["hybrid_tests-keyword"]["mes-pooled"]["n"] == 2
    assert result["hybrid_tests-keyword"]["mes-pooled"]["mean"] == pytest.approx(0.75)
    assert "| hybrid_tests-keyword | mes-pooled | 2 | +0.750 |" in ev.comparisons_markdown(result)


def test_new_strategies_are_registered_for_the_hybrid_snapshot():
    assert {"vector", "hybrid_tests_nograph"} <= set(ev.STRATEGIES) and {"vector", "hybrid_tests_nograph"} <= ev.HYBRID


def test_validate_golden_reports_problems():
    golden = {"repos": [{"id": "r", "commit": "abc"}], "cases": [
        {"id": "c", "repo": "r", "request": "x", "expected_paths": ["p", "p"], "needs_graph": True},
        {"id": "c", "repo": "other", "request": " ", "expected_paths": [], "needs_graph": "yes", "version": 0},
    ]}
    errors = "\n".join(ev.validate_golden(golden))
    for message in ("full SHA", "duplicate id", "unknown repo", "required", "duplicate expected", "boolean", "version must"):
        assert message in errors


def test_golden_set_shape():
    golden = json.loads(ev.GOLDEN.read_text())
    assert ev.validate_golden(golden) == []
    cases = golden["cases"]
    assert golden["version"] == 2 and 20 <= len(cases) <= 60
    assert {case["repo"] for case in cases} == {repo["id"] for repo in golden["repos"]}
    base = [case for case in cases if case.get("version", 1) == 1]
    assert len(base) == 28  # the first 28 cases stay as they were; later ones carry a higher version
    assert all(case["version"] == 2 and case["review"] for case in cases if case not in base)
    assert all(repo.get("version", 1) == 1 for repo in golden["repos"] if repo["id"] in {"studio", "jpetstore"})
    for case in cases:  # every result row score() builds carries all metrics
        assert set(ev.score(case["expected_paths"], case["expected_paths"])) == {*ev.METRICS, "ranked", "bundle"}
    assert any(case["needs_graph"] for case in cases) and not all(case["needs_graph"] for case in cases)


def test_golden_v3_shape():
    golden = json.loads((ev.HERE / "golden_v3.json").read_text())
    assert ev.validate_golden(golden) == []
    cases = golden["cases"]
    counts = {repo["id"]: sum(case["repo"] == repo["id"] for case in cases) for repo in golden["repos"]}
    assert counts == {"mes-fe": 210, "mes-backend": 210, "realworld": 40, "mall-tiny": 40}
    for case in cases:  # every expected file has its one-line reason; requests carry no code identifiers
        assert set(case["rationale"]) == set(case["expected_paths"])
        assert not re.search(r"[A-Za-z_][A-Za-z0-9_]{2,}", case["request"])


def test_golden_v3_reviewed_shape():
    golden = json.loads((ev.HERE / "golden_v3.json").read_text())
    reviewed = json.loads((ev.HERE / "golden_v3_reviewed.json").read_text())
    assert ev.validate_golden(reviewed) == []
    assert reviewed["repos"] == golden["repos"]
    written = {case["id"]: case for case in golden["cases"]}
    for case in reviewed["cases"]:  # a subset of the written cases; every change keeps its original answer and reason
        review = case["review"]
        assert case["request"] == written[case["id"]]["request"]
        assert (review["verdict"], review["kind"]) in {("맞음", "ok"), ("틀림", "missing"), ("틀림", "extra")}
        if review["verdict"] == "맞음":
            assert case["expected_paths"] == written[case["id"]]["expected_paths"]
        else:
            assert review["original_expected_paths"] == written[case["id"]]["expected_paths"] and review["reason"]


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


def test_tuning_grid_names_and_default():
    assert len(ev.TUNING) == 12 and set(ev.TUNING) <= ev.HYBRID and set(ev.TUNING) <= set(ev.STRATEGIES)
    assert "tune_kw1_gw0.5_d20" in ev.TUNING and "tune_kw0.5_gw0.5_d20" in ev.TUNING  # the old and the new product default


def test_llm_vote_strategies_are_registered():
    assert set(ev.LLM_VOTE) == {"llm_vote_w0.5", "llm_vote_w1", "llm_vote_w2"} and set(ev.LLM_VOTE) <= ev.HYBRID


def test_tune_report_chooses_by_pick_split_and_breaks_ties_to_the_first_name():
    import tune_report as tr
    assert tr.is_pick_split("fe-a-01") == (__import__("hashlib").sha256(b"fe-a-01").hexdigest()[0] in "01234567")
    cases = [{"id": "x", "repo": "mes-fe", "strategies": {"llm_vote_w1": {"recall@bundle": 1.0}, "llm_vote_w2": {"recall@bundle": 1.0}}}]
    assert tr.choose(cases, ["llm_vote_w1", "llm_vote_w2"])[0] == "llm_vote_w1"


def test_llm_file_pick_parses_and_scores_on_the_studio_budget():
    import llm_file_pick as lp
    files = ["a.ts", "b.ts", "c.ts", "d.ts"]
    assert lp.parse_paths('{"paths": ["b.ts", "x.ts", "b.ts", "a.ts"]}', files) == (["b.ts", "a.ts"], 1)
    with pytest.raises(ValueError):
        lp.parse_paths('{"files": []}', files)
    golden = {"cases": [{"id": "k1", "repo": "mes-fe", "expected_paths": ["a.ts", "c.ts"]}]}
    strategies = {"hybrid_tests": {"recall@bundle": 0.5, "recall@5": 0.5, "recall@10": 0.5},
                  "hybrid_tests:no_rules": {"bundle_files": 1}}
    rows = lp.score_cases(golden, {"k1": {"paths": ["c.ts", "a.ts"]}}, [{"id": "k1", "strategies": strategies}])
    assert rows[0]["k"] == 1 and rows[0]["llm"]["recall@bundle"] == 0.5 and rows[0]["llm"]["recall@all"] == 1.0


def test_product_llm_pick_prompt_matches_the_measured_one():
    import llm_file_pick as lp
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    from app import repositories
    assert (repositories.LLM_PICK_SYSTEM, repositories.LLM_PICK_USER, repositories.LLM_PICK_MAX) == (lp.SYSTEM, lp.USER, lp.MAX_PICKS)
    assert repositories.parse_picks('{"paths": ["b", "x", "b", "a"]}', ["a", "b"]) == lp.parse_paths('{"paths": ["b", "x", "b", "a"]}', ["a", "b"])[0]


def test_llm_vote_through_the_product_path_matches_the_fuse_simulation(tmp_path, monkeypatch):
    """llm_vote_w* now passes the pick to planning_context; the result equals the earlier monkeypatched fuse."""
    ctx, picks = vote_fixture(tmp_path, monkeypatch)
    from app import repositories
    for weight in (0.5, 1, 2):
        saved = repositories.fuse
        monkeypatch.setattr(repositories, "fuse", lambda *rankings, weights=None: saved(
            *rankings, picks, weights=[*(weights or [1] * len(rankings)), weight]))
        simulated = ev.hybrid(ctx, "order")
        monkeypatch.setattr(repositories, "fuse", saved)
        assert ev.LLM_VOTE[f"llm_vote_w{weight}"](ctx, "order") == simulated
        assert repositories.LLM_PICK_WEIGHT == 2  # restored after the strategy
    assert ev.LLM_VOTE["llm_vote_w2"](ctx, "order") != ev.hybrid(ctx, "order")


def test_llm_file_pick_records_each_case_once(tmp_path):
    import llm_file_pick as lp
    record = lp.pick_one({"id": "k1", "repo": "r", "request": "q"}, ["a.ts"], tmp_path, "key",
                         lambda body, key, timeout: (200, {"choices": [{"finish_reason": "stop", "message": {"content": '{"paths": ["a.ts"]}'}}]}),
                         "m")
    assert record["status"] == "ok" and record["paths"] == ["a.ts"]
    again = lp.pick_one({"id": "k1", "repo": "r", "request": "q"}, ["a.ts"], tmp_path, "key",
                        lambda *a: (_ for _ in ()).throw(AssertionError("called twice")), "m")
    assert again["paths"] == ["a.ts"]  # an existing record is never called again


def test_llm_file_pick_lists_the_product_manifest_when_given(tmp_path, capsys):
    import argparse
    import llm_file_pick as lp
    golden = tmp_path / "golden.json"
    golden.write_text(json.dumps({"repos": [{"id": "r", "commit": "0" * 40, "analysis_paths": []}],
                                  "cases": [{"id": "k1", "repo": "r", "request": "q"}]}))
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"r": ["src/b.ts", "README.md", "src/a.ts"]}))
    args = argparse.Namespace(golden=str(golden), repos_root=str(tmp_path / "none"), manifest=str(manifest), limit=0,
                              dry_run=True, confirm_live=False, out=str(tmp_path), model="m", concurrency=1)
    assert lp.pick(args) == 0  # no git call: the clone does not exist
    out = capsys.readouterr().out
    assert "파일 목록(3개):\nREADME.md\nsrc/a.ts\nsrc/b.ts" in out


def test_score_keeps_the_whole_bundle_and_file_precision():
    result = ev.score(["r", "a", "a", "b", *[f"f{i}" for i in range(10)]], ["a", "x"])
    assert result["bundle"] == ["r", "a", "b", *[f"f{i}" for i in range(10)]] and len(result["ranked"]) == 10
    assert result["bundle_files"] == 13 and result["precision@bundle"] == pytest.approx(1 / 13)
    assert ev.score([], ["a"])["precision@bundle"] == 0.0


def vote_fixture(tmp_path, monkeypatch, analysis_paths=()):
    """Twelve keyword files m*, twelve plain files p* (m_i calls p_i), three vector hits and a stored LLM pick."""
    from contextlib import nullcontext
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    from app import source_knowledge
    from app.config import settings
    monkeypatch.chdir(Path(ev.__file__).parent)  # Settings reads ../.env: keep a local service .env out, as evaluate.py does
    settings.cache_clear()
    files = {"README.md": "order\n", **{f"src/m{i}.py": f"def order_{i}(): pass\n" * (i + 1) for i in range(12)},
             **{f"src/p{i}.py": f"def plain_{i}(): pass\n" for i in range(12)}}
    analysis = {"manifest": [{"path": p, "sha256": "0" * 64, "bytes": len(v)} for p, v in files.items()],
                "files": files, "excluded": {}, "knowledge_status": "ready"}
    nodes = {p: {"path": p, "name": p, "kind": "file", "line": 1} for p in files}
    graph = {"nodes": nodes, "edges": [[f"src/m{i}.py", f"src/p{i}.py", "calls"] for i in range(12)]}

    class Connection:
        def transaction(self):
            return nullcontext()

        def execute(self, sql, *args):
            row = {"present": True} if "to_regclass" in sql else {"graph": graph, "embedding_model": "fixture"}
            return type("Result", (), {"fetchone": lambda _: row})()

    config = settings()
    monkeypatch.setattr(config, "source_embedding_url", "http://embedding.invalid")
    monkeypatch.setattr(config, "source_hybrid_retrieval", True)
    monkeypatch.setattr(source_knowledge, "embed", lambda model, inputs, timeout=5: ["[1,0]"])
    monkeypatch.setattr(source_knowledge, "vector_paths",
                        lambda c, snapshot_id, vector, excluded=(): {f"src/p{i}.py": 0 for i in (3, 1, 4)})
    picks = ["src/p7.py", "README.md", "not/in/snapshot.py", "src/p5.py", "src/m2.py"]
    (tmp_path / "picks.json").write_text(json.dumps({"order": picks}))
    monkeypatch.setenv("KNOWLEDGE_EVAL_LLM_PICKS", str(tmp_path / "picks.json"))
    source = {"id": "s", "name": "n", "repository": "r", "ref": "HEAD", "analysis_paths": list(analysis_paths)}
    snapshot = {"id": "fusion-fixture-" + "-".join(analysis_paths), "commit_sha": "0" * 40, "analysis_version": "v",
                "analysis": analysis}
    return {"source": source, "snapshot": snapshot, "c": Connection()}, picks


def test_recording_keeps_the_last_fusion_and_fusion_defaults_to_llm_vote_w2(tmp_path, monkeypatch):
    from app import repositories
    ctx, picks = vote_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(repositories, "fuse", ev.recording(repositories.fuse))
    del ev.FUSE_CALLS[:]
    expected = ev.LLM_VOTE["llm_vote_w2"](ctx, "order")
    keyword, vector, graph, pick = ev.FUSE_CALLS[-1]  # the fusion after the graph expansion
    assert len(ev.FUSE_CALLS) == 2 and pick == picks and vector == ["src/p3.py", "src/p1.py", "src/p4.py"]
    assert "src/m3.py" in keyword and set(graph) >= {"src/m3.py", "src/m1.py"}
    assert ev.fusion()(ctx, "order") == expected
    assert repositories.LLM_PICK_WEIGHT == 2 and repositories.fuse.__name__ == "wrapper"  # restored


def test_fusion_rules_cap_keep_scope_and_neighbours(tmp_path, monkeypatch):
    from app import repositories
    ctx, picks = vote_fixture(tmp_path, monkeypatch)
    ev.fusion(cap=1)(ctx, "order")
    assert ev.FUSE_CALLS[-1][3] == picks[:1]
    ev.fusion(neighbors=0.5)(ctx, "order")
    assert len(ev.FUSE_CALLS[-1]) == 5 and set(ev.FUSE_CALLS[-1][4]) == {"src/m7.py", "src/m5.py", "src/p2.py"}
    repositories.DEMOTE_TESTS = True
    kept = [p for p in dict.fromkeys(ev.hybrid(ctx, "order")) if p != "README.md"][:3]
    top = list(dict.fromkeys(ev.fusion(keep=3)(ctx, "order")))[:10]
    assert set(kept) <= set(top) and top[:7] == list(dict.fromkeys(ev.fusion()(ctx, "order")))[:7]
    assert ev.in_scope("mes_backend/src/A.java", ["mes_backend"]) and not ev.in_scope("mes_backend2/A.java", ["mes_backend/"])
    assert ev.in_scope("any/path.py", [])
    scoped, _ = vote_fixture(tmp_path, monkeypatch, ["lib"])  # every pick is outside lib/
    assert ev.fusion(scope=1)(scoped, "order") == ev.fusion()(scoped, "order")
    assert ev.fusion(scope=0.01)(scoped, "order") != ev.fusion()(scoped, "order")


def test_tune_report_adds_precision_and_means_for_new_results():
    import tune_report as tr
    ids = ["fe-a-01", "fe-a-02", "fe-a-03", "fe-a-04", "fe-a-05", "fe-a-06"]
    def row(recall, precision):
        return {"recall@bundle": recall, "precision@bundle": precision, "bundle_files": 10}
    cases = [{"id": i, "repo": "mes-fe", "strategies": {"llm_vote_w2": row(0.5, 0.2), "fuse_a": row(1.0, 0.1)}}
             for i in ids]
    data = tr.report({"strategies": ["llm_vote_w2", "fuse_a"], "cases": cases}, "fuse_", "llm_vote_w2")
    assert data["chosen"] == "fuse_a" and data["check_precision"]["mes-pooled"]["mean"] == pytest.approx(-0.1)
    assert data["mes_means"]["fuse_a"]["check"] == {"recall@bundle": 1.0, "precision@bundle": 0.1, "bundle_files": 10}


def test_miss_report_classifies_each_missed_file_once():
    import miss_report as mr
    retrievers = {"keyword": ["k"] + [f"x{i}" for i in range(20)] + ["deep"], "vector": [], "graph": ["g"],
                  "llm_pick": ["cut"]}
    case = {"id": "be-a-01", "repo": "mes-backend", "expected_paths": ["hit", "cut", "base", "k", "deep", "none"],
            "strategies": {"vote": {"bundle": ["hit"]}, "base": {"bundle": ["base", "cut"]}},
            "retrievers": {"vote": retrievers}}
    rows = mr.misses({"cases": [case]}, "vote", "base")
    assert [(r["path"], r["class"]) for r in rows] == [("cut", "llm_cut"), ("base", "baseline_dropped"), ("k", "voted_lost"),
                                                       ("deep", "ranked_no_vote"), ("none", "no_candidate")]
    assert rows[0]["in_baseline"] and rows[0]["ranks"] == {"llm_pick": 1}
    assert mr.counts(rows)["all"] == {"files": 5, "cases": 1, **{name: 1 for name in mr.CLASSES}}


def test_content_rerank_skeleton_keeps_comment_imports_and_declarations_within_the_cap():
    import content_rerank as cr
    java = "\n".join(["/**", " * 설비 점검 이력 서비스", " */", "package com.mes.facility;",
                      *[f"import com.mes.dto.D{i};" for i in range(10)], "@Service", "public class FacilityService {",
                      "    private final FacilityRepository repository;", "    if (x) {", "    public List<Dto> list(Long id) {",
                      '    String key = "sk-proj-abcdefghijklmnopqrstuvwxyz";', "        return repository.findAll();", "}"])
    out = cr.skeleton(java).splitlines()
    assert out[0] == "* 설비 점검 이력 서비스" and out[1] == "package com.mes.facility;" and len(out) == 1 + 6 + 4
    assert "@Service" in out and "public List<Dto> list(Long id) {" in out and not any("sk-proj" in l or "if (" in l for l in out)
    ts = "const css = \x60\n  * { margin: 0; }\n\x60;\nexport function Page() {\n  const [a, b] = useState();\n  fetchList() {\n}"
    assert cr.skeleton(ts).splitlines() == ["const css = \x60", "export function Page() {", "fetchList() {"]
    assert cr.skeleton("a: 1\nb: 2\n") == "a: 1\nb: 2"  # no declaration: the first lines
    capped = cr.skeleton("\n".join(f"export const name_{i} = {i};" for i in range(200)), cap=100)
    assert len(capped) <= 102 and capped.endswith("…")


def test_content_rerank_candidates_parse_and_full_ranking():
    import content_rerank as cr
    order = ["README.md", "a.ts", "gone.ts", "b.ts", "package.json", "c.ts"]
    assert cr.candidates(order, {"README.md", "a.ts", "b.ts", "c.ts", "package.json"}, 2) == ["a.ts", "b.ts"]
    assert cr.parse_ranking('{"paths": ["c.ts", "x.ts", "c.ts", "a.ts"]}', ["a.ts", "b.ts", "c.ts"]) == (["c.ts", "a.ts"], 1)
    with pytest.raises(ValueError):
        cr.parse_ranking('{"files": []}', ["a.ts"])
    assert cr.full_ranking(["c.ts", "a.ts"], ["a.ts", "b.ts", "c.ts"]) == ["c.ts", "a.ts", "b.ts"]
    assert cr.final_order({"keyword": ["k"], "vector": ["v"], "graph": [], "llm_pick": ["p"]})[0] == "p"
    messages = cr.build_messages("요청", [("a.ts", "export function a() {")], "path")
    assert "export function" not in messages[1]["content"] and "1. a.ts" in messages[1]["content"]


def test_content_rerank_records_each_case_once_and_keeps_failures(tmp_path):
    import content_rerank as cr
    case, items = {"id": "k1", "repo": "r", "request": "q"}, [("a.ts", "s"), ("b.ts", "s")]
    reply = lambda body, key, timeout: (200, {"usage": {"prompt_tokens": 5}, "choices": [
        {"finish_reason": "stop", "message": {"content": '{"paths": ["b.ts", "a.ts"]}'}}]})
    record = cr.rerank_one(case, items, "content", tmp_path, "key", reply, "m")
    assert record["status"] == "ok" and record["paths"] == ["b.ts", "a.ts"] and record["candidates"] == ["a.ts", "b.ts"]
    again = cr.rerank_one(case, items, "content", tmp_path, "key", lambda *a: (_ for _ in ()).throw(AssertionError("called twice")), "m")
    assert again["paths"] == ["b.ts", "a.ts"]
    failed = cr.rerank_one({**case, "id": "k2"}, items, "content", tmp_path, "key", lambda *a: (500, {}), "m")
    assert failed["status"] == "failed" and failed["error"] == "HTTP 500"
    golden = {"cases": [{"id": "k1", "request": "q1"}, {"id": "k2", "request": "q2"}]}
    exported = cr.export({"content": tmp_path}, golden)["content"]
    assert exported == {
        "q1": {"candidates": ["a.ts", "b.ts"], "ranking": ["b.ts", "a.ts"], "text": '{"paths": ["b.ts", "a.ts"]}',
               "prompt_chars": record["prompt_chars"]},
        "q2": {"candidates": ["a.ts", "b.ts"], "ranking": None, "text": None, "prompt_chars": failed["prompt_chars"]}}
    assert cr.export({"second": [tmp_path, tmp_path / "none"]}, golden)["second"] == exported  # several directories
    assert cr.usage([record, failed])["failed"] == ["k2"] and cr.usage([record, failed])["usage"]["prompt_tokens"] == 5


def test_rerank_strategies_reorder_only_the_last_fusion(tmp_path, monkeypatch):
    from app import repositories
    ctx, picks = vote_fixture(tmp_path, monkeypatch)
    monkeypatch.setattr(repositories, "fuse", ev.recording(repositories.fuse))
    base = ev.LLM_VOTE["llm_vote_w2"](ctx, "order")
    order = repositories.fuse(*ev.FUSE_CALLS[-1], weights=[repositories.KEYWORD_WEIGHT, 1, repositories.GRAPH_WEIGHT, 2])
    files = ctx["snapshot"]["analysis"]["files"]
    cands = [p for p in order if p in files and p != "README.md"][:30]  # all candidates, as the product takes 30

    # rerank_fill goes through the product planning_rerank: the stored answer text replaces the call.
    prompt_chars = len(repositories.RERANK_SYSTEM) + len(repositories.rerank_prompt(
        "order", [(p, repositories.skeleton(files[p])) for p in cands]))

    def stored(ranking, candidates=cands, chars=prompt_chars, second=None, second_chars=None):
        path = tmp_path / f"reranks-{len(ev.RERANKS)}.json"
        entry = {"candidates": candidates, "ranking": ranking, "prompt_chars": chars,
                 "text": None if ranking is None else json.dumps({"paths": [*ranking, "not/a/candidate.ts"]})}
        data = {s: {"order": entry} for s in ("content", "path", "repeat", "content40")}
        data["second"] = {"order": {**entry, "ranking": second, "prompt_chars": second_chars or chars}}
        path.write_text(json.dumps(data))
        monkeypatch.setenv("KNOWLEDGE_EVAL_RERANKS", str(path))

    stored(cands)
    assert ev.RERANK["rerank_fill"](ctx, "order") == base  # identity ranking: llm_vote_w2
    stored(cands[::-1])
    filled = [p for p in dict.fromkeys(ev.RERANK["rerank_fill"](ctx, "order")) if p != "README.md"]
    assert filled[:len(cands)] == cands[::-1] and len(ev.FUSE_CALLS[-1]) == 4
    stored(cands[:0:-1])  # a candidate left out follows the model's order, as measured
    assert [p for p in dict.fromkeys(ev.RERANK["rerank_fill"](ctx, "order")) if p != "README.md"][:len(cands)] == [*cands[:0:-1], cands[0]]
    stored(cands[::-1])
    voted = ev.RERANK["rerank_vote_w4"](ctx, "order")
    assert voted != base and ev.FUSE_CALLS[-1][4] == cands[::-1]
    stored(None)
    assert ev.RERANK["rerank_path_fill"](ctx, "order") == base  # a failed call keeps the default order
    assert ev.RERANK["rerank_fill"](ctx, "order") == base  # the product fallback
    stored(cands[::-1], cands[1:] + cands[:1])
    with pytest.raises(RuntimeError, match="candidates differ"):
        ev.RERANK["rerank_fill_repeat"](ctx, "order")
    stored(cands[::-1], chars=prompt_chars + 1)
    with pytest.raises(RuntimeError, match="prompt differs"):
        ev.RERANK["rerank_fill"](ctx, "order")
    # rerank_twice_* merge the product ranking with the second stored answer; one failed answer leaves the other.
    stored(cands, second=cands[::-1])
    for rule in ("rrf", "mean", "union"):
        twice = [p for p in dict.fromkeys(ev.RERANK[f"rerank_twice_{rule}"](ctx, "order")) if p != "README.md"]
        assert twice[:len(cands)] == ev.merge_rankings(cands, cands[::-1], rule)
    stored(None, second=cands[::-1])
    assert [p for p in dict.fromkeys(ev.RERANK["rerank_twice_rrf"](ctx, "order")) if p != "README.md"][:len(cands)] == cands[::-1]
    stored(cands, second=None)
    assert ev.RERANK["rerank_twice_mean"](ctx, "order") == base
    stored(cands, second=cands, second_chars=prompt_chars + 1)
    with pytest.raises(RuntimeError, match="second rerank differs"):
        ev.RERANK["rerank_twice_union"](ctx, "order")
    # rerank_fill40 asks the product for 40 candidates; a smaller n proves the count reaches rerank_candidates.
    two = len(repositories.RERANK_SYSTEM) + len(repositories.rerank_prompt(
        "order", [(p, repositories.skeleton(files[p])) for p in cands[:2]]))
    stored(cands[1::-1], cands[:2], two)
    assert [p for p in dict.fromkeys(ev.product_rerank("content40", 2)(ctx, "order")) if p != "README.md"][:2] == cands[1::-1]
    assert repositories.RERANK_CANDIDATES == 30
    with pytest.raises(RuntimeError, match="candidates differ"):
        ev.RERANK["rerank_fill40"](ctx, "order")  # 40 candidates are not the stored two
    from app import generation
    from app.config import settings
    assert repositories.fuse.__name__ == "wrapper" and repositories.LLM_PICK_WEIGHT == 2  # restored
    assert settings().ai_mode == "mock" and generation.json_completion.__name__ == "json_completion" and not repositories.RERANKS


def test_merge_rankings_rules(monkeypatch):
    first, second = ["a", "b", "c", "d", "e"], ["e", "a", "b", "c", "d"]
    assert ev.merge_rankings(first, second, "mean") == ["a", "b", "e", "c", "d"]
    assert ev.merge_rankings(first, second, "rrf") == ["a", "b", "e", "c", "d"]
    assert ev.merge_rankings(["a", "b"], ["b", "a"], "rrf") == ["a", "b"]  # ties keep the first order
    assert ev.merge_rankings(first, second, "union") == first  # both tops are inside the first ten
    monkeypatch.setattr(ev, "TWICE_UNION_K", 1)
    assert ev.merge_rankings(first, second, "union") == ["a", "e", "b", "c", "d"]


def test_cluster_bootstrap_draws_whole_repos():
    # repo a: +1 on both cases, repo b: 0 → mean 0.5; any draw is a mix of whole repos, so 0 <= bound <= 1
    result = ev.cluster_bootstrap([1, 1, 0, 0], [0, 0, 0, 0], ["a", "a", "b", "b"], resamples=200, seed=1)
    assert result["groups"] == 2 and result["n"] == 4 and result["mean"] == 0.5
    assert 0 <= result["lo"] <= result["hi"] <= 1
    assert (result["groups_positive"], result["groups_zero"], result["groups_negative"]) == (1, 1, 0)
