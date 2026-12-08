"""놓친 정답 파일 원인 분류: 한 전략의 근거 묶음이 놓친 정답 파일을 그 전략의 검색기별 전체 순위와 기준 전략의 묶음으로 나눈다.

evaluate.py 결과(케이스별 "bundle"·"retrievers"가 있는 2026-12-08 이후 결과)가 필요하다. 실행 위치: PRJ/backend.
  uv run --frozen python ../scripts/knowledge_retrieval/miss_report.py EVALUATE_RESULT.json --out MISSES.json \
      [--strategy llm_vote_w2] [--baseline hybrid_tests]

분류(앞에서부터 처음 맞는 것 하나):
  llm_cut           LLM이 골랐지만 묶음 예산에서 잘림
  baseline_dropped  LLM은 안 골랐고 기준 전략 묶음에는 있었음(LLM 투표에 밀림)
  voted_lost        위 둘이 아니고 keyword·vector·graph 중 하나의 상위 RRF_DEPTH(20) 안에 있었음(투표는 받았으나 짐)
  ranked_no_vote    검색기 순위에는 있지만 모두 상위 20 밖(투표 없음)
  no_candidate      어느 검색기 순위에도 없음
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

RRF_DEPTH = 20  # app.repositories.RRF_DEPTH
CLASSES = ("llm_cut", "baseline_dropped", "voted_lost", "ranked_no_vote", "no_candidate")


def classify(path, retrievers, baseline_bundle):
    if path in retrievers.get("llm_pick", []):
        return "llm_cut"
    if path in baseline_bundle:
        return "baseline_dropped"
    lists = [retrievers.get(name, []) for name in ("keyword", "vector", "graph")]
    if any(path in ranking[:RRF_DEPTH] for ranking in lists):
        return "voted_lost"
    if any(path in ranking for ranking in lists):
        return "ranked_no_vote"
    return "no_candidate"


def misses(result, strategy, baseline):
    rows = []
    for case in result["cases"]:
        score, retrievers = case["strategies"][strategy], case["retrievers"].get(strategy, {})
        base = set(case["strategies"][baseline]["bundle"])
        for path in case["expected_paths"]:
            if path in score["bundle"]:
                continue
            rank = {name: ranking.index(path) + 1 for name, ranking in retrievers.items() if path in ranking}
            rows.append({"id": case["id"], "repo": case["repo"], "path": path,
                         "check": hashlib.sha256(case["id"].encode()).hexdigest()[0] not in "01234567",
                         "class": classify(path, retrievers, base), "in_baseline": path in base, "ranks": rank})
    return rows


def counts(rows):
    table = {}
    for scope, keep in (("all", lambda r: True), ("check", lambda r: r["check"]),
                        *((f"repo:{repo}", (lambda repo: lambda r: r["repo"] == repo)(repo))
                          for repo in dict.fromkeys(r["repo"] for r in rows))):
        selected = [r for r in rows if keep(r)]
        table[scope] = {"files": len(selected), "cases": len({r["id"] for r in selected}),
                        **{name: sum(r["class"] == name for r in selected) for name in CLASSES}}
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("result")
    parser.add_argument("--out", required=True)
    parser.add_argument("--strategy", default="llm_vote_w2")
    parser.add_argument("--baseline", default="hybrid_tests")
    args = parser.parse_args(argv)
    rows = misses(json.loads(Path(args.result).read_text(encoding="utf-8")), args.strategy, args.baseline)
    data = {"strategy": args.strategy, "baseline": args.baseline, "counts": counts(rows), "misses": rows}
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data["counts"], ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
