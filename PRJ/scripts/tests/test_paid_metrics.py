"""paid_metrics.py 의 호출 없는 부분(보존 판정·비용 추정·요청 표본)."""

import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import paid_metrics as pm  # noqa: E402


def candidate():
    return {"prd": {"sections": [{"id": "s1", "title": "목표", "body": "본문"}]},
            "features": [{"id": "f1", "title": "A", "description": "설명"}, {"id": "f2", "title": "B", "description": "설명"}],
            "screens": [{"id": "w1", "title": "화면", "blocks": [{"id": "b1", "label": "저장"}]}]}


def test_preservation_ignores_target_and_flags_lost_or_emptied():
    before = candidate()
    after = candidate()
    after["features"][0]["description"] = "설명 변경"  # target
    assert pm.preservation(before, after, "f1")["any_loss"] is False
    after["features"][1]["description"] = ""
    del after["screens"][0]["blocks"][0]
    result = pm.preservation(before, after, "f1")
    assert result["any_loss"] is True
    assert [x["id"] for x in result["lost"]] == ["b1"]
    assert {x["id"] for x in result["emptied"]} == {"f2", "w1"}  # w1: blocks became empty
    assert result["checked_items"] == 4  # s1, f2, w1, b1 (target f1 excluded)


def test_preservation_flags_top_level_emptied():
    before, after = candidate(), candidate()
    after["features"] = []
    assert "features" in pm.preservation(before, after, "x")["emptied_top_level"]


def test_pick_target_cycles_kinds():
    kinds = [pm.pick_target(candidate(), i)[0] for i in range(3)]
    assert kinds == ["features", "screens", "screens"]  # no requirements: falls through to the next kind
    kind, target, text = pm.pick_target(candidate(), 0)
    assert target == "f1" and pm.APPEND in text


def test_usd_counts_cache_and_large_prompts():
    entry = {"tokens": {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
                        "input_tokens_details": {"cached_tokens": 0, "cache_write_tokens": 0}}}
    assert round(pm.usd([entry]), 4) == round(0.20 + 0.75, 4)  # over 272k input: large-prompt price
    small = {"tokens": {"input_tokens": 100_000, "output_tokens": 0,
                        "input_tokens_details": {"cached_tokens": 50_000, "cache_write_tokens": 50_000}}}
    assert round(pm.usd([small]), 6) == round((50_000 * 0.01 + 50_000 * 0.125) / 1e6, 6)


def test_guard_stops_at_cap(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    pm.append_ledger(ledger, "x", "r", [{"tokens": {"input_tokens": 10_000_000, "output_tokens": 0}}])
    try:
        pm.guard(ledger, 1.0)
    except pm.BudgetExhausted:
        return
    raise AssertionError("cap not enforced")


def test_requests_are_disjoint_per_item():
    ids = [set(i for i, _ in pm.requests_for(k)) for k in ("flow", "revise", "review")]
    assert [len(x) for x in ids] == [8, 10, 3]
    assert not (ids[0] & ids[1] or ids[0] & ids[2] or ids[1] & ids[2])
