"""Mock-only tests for knowledge_retrieval/citation_recall.py and or_budget.py. 네트워크·DB 없음."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "knowledge_retrieval"), str(ROOT)]
import citation_recall as c  # noqa: E402
import or_budget  # noqa: E402


def test_budget_check():
    with pytest.raises(ValueError):
        or_budget.check({"OPENROUTER_API_KEY": "k"}, lambda key: 0.0)
    assert or_budget.check({"OPENROUTER_API_KEY": "k", "OR_USAGE_CAP": "10.5"}, lambda key: 8.47) == 8.47
    with pytest.raises(or_budget.BudgetExhausted):
        or_budget.check({"OPENROUTER_API_KEY": "k", "OR_USAGE_CAP": "10.5"}, lambda key: 10.5)


def test_sample_is_fixed_mes_only():
    golden = c.load_golden()
    first, second = c.sample(golden), c.sample(golden)
    assert [x["id"] for x in first] == [x["id"] for x in second] and len(first) == 30
    assert {x["repo"] for x in first} <= {"mes-fe", "mes-backend"} and len({x["id"] for x in first}) == 30


def test_cited_paths_are_existing_targets_only():
    candidate = {"implementation": {"tasks": [
        {"existing_targets": ["mes_fe/a.tsx#Label", "./mes_fe/b.ts"], "proposed_targets": ["mes_fe/new.ts"]},
        {"existing_targets": ["mes_fe/a.tsx"]}]}}
    assert c.cited_paths(candidate) == ["mes_fe/a.tsx", "mes_fe/b.ts"]
    assert c.cited_paths({}) == []
    assert c.recall(["a", "x"], ["a", "b"]) == 0.5


def write_run(out, case_id, repeat, status, value=None):
    record = {"case_id": case_id, "repeat": repeat, "status": status, "openrouter_usage_delta": 0.1}
    if status == "ok":
        record.update(recall=value, bundle_recall=1.0, cited_paths=["p"])
    path = c.run_path(out, case_id, repeat)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record))


def test_summary_counts_failures_as_zero_and_reports_incomplete(tmp_path):
    golden = c.load_golden()
    ids = [x["id"] for x in c.sample(golden)]
    write_run(tmp_path, ids[0], 1, "ok", 1.0)
    write_run(tmp_path, ids[0], 2, "failed")
    write_run(tmp_path, ids[1], 1, "ok", 0.5)
    write_run(tmp_path, ids[1], 2, "ok", 1.0)
    write_run(tmp_path, ids[2], 1, "budget_exhausted")
    result = c.summarize(tmp_path, golden)
    assert result["all"]["cases"] == 2 and result["all"]["citation_recall"] == pytest.approx((0.5 + 0.75) / 2)
    assert result["all"]["failed_runs"] == 1 and result["budget_exhausted_runs"] == 1
    assert len(result["incomplete"]) == 28 and result["openrouter_usage_delta_sum"] == pytest.approx(0.5)
    low, high = result["all"]["ci95"]
    assert 0.5 <= low <= high <= 0.75


def test_measure_stops_on_budget(monkeypatch):
    def exhausted():
        raise or_budget.BudgetExhausted("over")

    monkeypatch.setattr(c.studio, "generate_draft", lambda *a: pytest.fail("생성하면 안 된다"))
    record = c.measure("http://x", {}, {"id": "s"}, {"id": "fe-1", "repo": "mes-fe", "request": "r",
                                                     "expected_paths": ["a"]}, 1, exhausted, lambda: None)
    assert record["status"] == "budget_exhausted"


def test_measure_reads_draft_without_approval(monkeypatch):
    def draft(api, source, snapshot, request, record):
        return {"job": {"status": "waiting_review", "usage": [{"tokens": {"cost": 0.25}}, {"tokens": {}}]}, "proposal": {"candidate": {
            "source_context": {"evidence": [{"path": "a"}, {"path": "b"}]},
            "implementation": {"tasks": [{"id": "t", "existing_targets": ["a#X"], "proposed_targets": []}]}}}}

    monkeypatch.setattr(c.studio, "generate_draft", draft)
    record = c.measure("http://x", {}, {"id": "s"}, {"id": "fe-1", "repo": "mes-fe", "request": "r",
                                                     "expected_paths": ["a", "b"]}, 1, lambda: 1.0, lambda: 1.2)
    assert record["status"] == "ok" and record["recall"] == 0.5 and record["bundle_recall"] == 1.0
    assert record["openrouter_usage_delta"] == pytest.approx(0.2) and record["job_cost_usd"] == 0.25
