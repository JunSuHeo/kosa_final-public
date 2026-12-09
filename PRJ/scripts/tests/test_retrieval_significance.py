"""Mock-only tests for knowledge_retrieval/retrieval_significance.py. 네트워크·DB 없음. ranx가 필요한 테스트는 `--with ranx`로 돌린다."""
import json
import sys
from math import log2
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "knowledge_retrieval")]
import retrieval_significance as r  # noqa: E402


def case(case_id, expected, **bundles):
    return {"id": case_id, "expected_paths": expected,
            "strategies": {n: {"bundle": b, "recall@10": 0, "ndcg@10": 0, "mrr": 0, "recall@bundle": 0} for n, b in bundles.items()}}


def write(tmp_path, name, cases):
    path = tmp_path / name
    path.write_text(json.dumps({"cases": cases}))
    return path


def test_load_cases_takes_first_file_and_requires_same_ids(tmp_path):
    first = write(tmp_path, "a.json", [case("c1", ["x"], A=["x"]), case("c2", ["y"], A=["z"])])
    second = write(tmp_path, "b.json", [case("c1", ["x"], A=["z"], B=["z", "x"]), case("c2", ["y"], B=["y"])])
    found = r.load_cases([first, second], ["A", "B"])
    assert found["A"]["c1"]["ranked"] == ["x"] and found["B"]["c1"]["ranked"] == ["z", "x"]
    short = write(tmp_path, "c.json", [case("c1", ["x"], B=["x"])])
    with pytest.raises(SystemExit):
        r.load_cases([first, short], ["A", "B"])
    with pytest.raises(SystemExit):
        r.load_cases([first], ["A", "NOPE"])


def test_bonferroni_caps_at_one():
    assert r.bonferroni(0.01, 4) == pytest.approx(0.04) and r.bonferroni(0.6, 4) == 1.0


def test_metrics_match_hand_computation_and_ranking_uses_full_bundle(tmp_path):
    pytest.importorskip("ranx")
    # 정답 2개: A는 1위·3위, B는 2위만(@10 밖 정답은 recall@10에 안 잡히고 전체 recall에는 잡힌다)
    fill = [f"f{i}" for i in range(12)]
    cases = [case("c1", ["x", "y"], A=["x", "m", "y"], B=["m", "x"]),
             case("c2", ["x", "y"], A=["x", "y"], B=fill[:10] + ["x"])]
    found = r.load_cases([write(tmp_path, "a.json", cases)], ["A", "B"])
    result = r.analyze(found, "t", n_permutations=200)
    assert result["n"] == 2
    ideal = 1 + 1 / log2(3)
    a_ndcg = ((1 + 1 / log2(4)) / ideal + 1.0) / 2
    assert result["scores"]["A"]["ndcg@10"] == pytest.approx(a_ndcg)
    assert result["scores"]["A"]["recall@10"] == 1.0
    assert result["scores"]["B"]["recall@10"] == pytest.approx(0.25)  # c1 1/2, c2 0
    assert result["scores"]["B"]["recall"] == pytest.approx(0.5)  # c2의 x는 11위라 @10엔 없고 묶음 전체엔 있다(c1 1/2, c2 1/2)
    assert result["scores"]["A"]["mrr@10"] == 1.0 and result["scores"]["B"]["mrr@10"] == pytest.approx(0.25)
    assert len(result["pairs"]) == len(r.METRICS) and result["bonferroni_tests"] == len(r.METRICS)
    pair = next(p for p in result["pairs"] if p["metric"] == "recall@10")
    assert (pair["a_wins"], pair["ties"], pair["b_wins"]) == (2, 0, 0)
    assert pair["p_bonferroni"] >= pair["p"]
    assert "| A | B | recall@10 |" in r.markdown(result)
