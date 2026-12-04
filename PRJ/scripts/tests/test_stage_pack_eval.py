import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "knowledge_retrieval"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
import stage_pack_eval  # noqa: E402

FILES = "stage_pack_cases_realworld.json"


def test_targets_are_reduced_to_file_paths():
    plan = {"tasks": [{"existing_targets": ["a/A.java#save", "a/A.java"]}, {"existing_targets": ["b/B.java"]}]}
    assert stage_pack_eval.target_files(plan) == {"a/A.java", "b/B.java"}


def test_preflight_lists_expected_files_missing_from_the_snapshot():
    expected = {"one": ["a/A.java", "b/B.java"], "two": ["a/A.java", "c/C.java"]}
    assert stage_pack_eval.missing_expected(expected, ["a/A.java", "b/B.java"]) == ["c/C.java"]
    assert stage_pack_eval.missing_expected(expected, ["a/A.java", "b/B.java", "c/C.java"]) == []


def test_finding_scores_count_valid_code_and_pack_citations():
    items = {"f1": {"title": "글 작성"}, "code-1": {"quote": "class ArticleApi {"}, "pack-1": {"quote": "updateArticle"}}
    output = {"findings": [
        {"evidence": [{"target_id": "f1", "quote": "글 작성"}, {"target_id": "code-1", "quote": "ArticleApi"}]},
        {"evidence": [{"target_id": "pack-1", "quote": "updateArticle"}]},
        {"evidence": [{"target_id": "code-1", "quote": "made up"}, {"target_id": "missing", "quote": "x"}]},
    ]}
    assert stage_pack_eval.finding_scores(output, items, {"code-1", "pack-1"}, {"pack-1"}) == {
        "findings": 3, "entries": 5, "valid_entries": 3, "code_findings": 2, "pack_findings": 1}


def test_summaries_use_every_run_as_the_denominator():
    expected = {"c": ["a", "b"]}
    runs = [{"case": "c", "condition": "baseline", "error": None, "targets": ["a", "x"], "blocking": [],
             "unlinked_tasks": 0, "tasks_citing_pack": 0, "tokens": {"total_tokens": 5}},
            {"case": "c", "condition": "pack", "error": "ModelError", "targets": [], "blocking": [],
             "unlinked_tasks": 0, "tasks_citing_pack": 0, "tokens": None},
            {"case": "c", "condition": "pack", "error": None, "targets": ["a", "b"], "blocking": ["x"],
             "unlinked_tasks": 1, "tasks_citing_pack": 2, "tokens": {"total_tokens": 7}}]
    summary = stage_pack_eval.summarize_implementation(runs, expected)
    assert summary["baseline"]["expected_recall"] == 0.5 and summary["baseline"]["target_precision"] == 0.5
    assert summary["pack"]["expected_recall"] == 0.5 and summary["pack"]["failed_runs"] == 1
    assert summary["pack"]["runs_with_blocking"] == 1 and summary["pack"]["tokens"]["total_tokens"] == 7
    assert summary["pack"]["unlinked_tasks"] == 1


def test_expected_files_are_registered_for_every_realworld_case():
    import json
    stage = json.loads((Path(stage_pack_eval.HERE) / FILES).read_text())
    cases = json.loads((Path(stage_pack_eval.HERE) / stage["cases_file"]).read_text())["cases"]
    assert set(stage["expected_files"]) == {case["id"] for case in cases}
    assert all(files and len(files) == len(set(files)) for files in stage["expected_files"].values())


def test_unlinked_message_is_the_product_warning():
    import inspect
    from app import source_review
    assert f'"{stage_pack_eval.UNLINKED}"' in inspect.getsource(source_review)


def test_relative_paths_resolve_against_the_callers_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    args = stage_pack_eval.parse_args(["--database-url", "x", "--repos-root", "repos", "--graphify", "g",
                                       "--llm-env", "../.env", "--roles", "qa", "developer"])
    assert args.llm_env == tmp_path.resolve().parent / ".env" and args.roles == ["qa", "developer"]
