"""저장된 검색 평가 결과(evaluate.py result-*.json)의 케이스별 순위로 ranx 지표와 전략 간 쌍체 유의성 검정을 낸다.

유료 호출·DB·임베딩 없음. 입력은 evaluate.py가 저장한 케이스별 `bundle`(근거 묶음 전체 순서)이다.
지표: recall@10, nDCG@10, MRR@10, recall(묶음 전체 = evaluate.py의 recall@bundle). 검정은 ranx `compare`의
Fisher randomization(기본) 또는 paired t-test이며 ranx는 다중 비교 보정을 하지 않으므로 Bonferroni 보정 p를 함께 낸다.

사용: cd PRJ/backend && uv run --frozen --with ranx python ../scripts/knowledge_retrieval/retrieval_significance.py \\
  --result RESULT.json [--result BASE.json ...] --strategies llm_vote_w2,rerank_fill --label v3 --out-dir OUT
같은 전략 이름이 여러 결과 파일에 있으면 앞의 파일을 쓴다. 케이스는 모든 전략에 공통인 id만 쓰며 빠진 id가 있으면 중단한다.
"""
import argparse
import itertools
import json
from pathlib import Path

METRICS = ("recall@10", "ndcg@10", "mrr@10", "recall")
STORED = {"recall@10": "recall@10", "ndcg@10": "ndcg@10", "mrr@10": "mrr", "recall": "recall@bundle"}  # evaluate.py 저장 지표 이름


def load_cases(paths, strategies):
    """{strategy: {case id: {"ranked": [...], "expected": [...], "stored": {...}}}}. 전략마다 처음 찾은 결과 파일을 쓴다."""
    found = {name: None for name in strategies}
    for path in paths:
        report = json.loads(Path(path).read_text())
        for name in strategies:
            rows = {c["id"]: c for c in report["cases"] if "bundle" in c["strategies"].get(name, {})}
            if found[name] is None and rows:
                found[name] = {i: {"ranked": c["strategies"][name]["bundle"], "expected": c["expected_paths"],
                                   "stored": c["strategies"][name]} for i, c in rows.items()}
    missing = [name for name, rows in found.items() if rows is None]
    if missing:
        raise SystemExit(f"결과 파일에 bundle이 있는 전략이 없다: {missing}")
    ids = [set(rows) for rows in found.values()]
    if any(i != ids[0] for i in ids):
        raise SystemExit("전략마다 케이스 id가 다르다: " + ", ".join(f"{n}={len(r)}" for n, r in found.items()))
    return found


def to_ranx(found):
    from ranx import Qrels, Run

    first = next(iter(found.values()))
    qrels = Qrels.from_dict({i: {p: 1 for p in c["expected"]} for i, c in first.items()})
    runs = []
    for name, rows in found.items():
        ranking = {i: {p: float(len(c["ranked"]) - r) for r, p in enumerate(dict.fromkeys(c["ranked"]))}
                   for i, c in rows.items()}
        runs.append(Run.from_dict(ranking, name=name))
    return qrels, runs


def bonferroni(p, tests):
    return min(1.0, p * tests)


def analyze(found, label, stat_test="fisher", n_permutations=10_000, seed=20261209, alpha=0.05):
    from ranx import compare
    import ranx

    qrels, runs = to_ranx(found)
    report = compare(qrels, runs, metrics=list(METRICS), stat_test=stat_test, n_permutations=n_permutations,
                     max_p=alpha, random_seed=seed, make_comparable=True).to_dict()
    names = [r.name for r in runs]
    n = len(qrels.qrels)
    scores = {name: report[name]["scores"] for name in names}
    stored = {name: {m: sum(c["stored"][STORED[m]] for c in found[name].values()) / n for m in METRICS} for name in names}
    pairs = list(itertools.combinations(names, 2))
    tests = len(pairs) * len(METRICS)
    rows = []
    for a, b in pairs:
        for m in METRICS:
            p = report[a]["comparisons"][b][m]
            wtl = report[a]["win_tie_loss"][b][m]
            rows.append({"a": a, "b": b, "metric": m, "mean_a": scores[a][m], "mean_b": scores[b][m],
                         "diff_a_minus_b": scores[a][m] - scores[b][m], "p": p, "p_bonferroni": bonferroni(p, tests),
                         "a_wins": wtl["W"], "ties": wtl["T"], "b_wins": wtl["L"]})
    return {"label": label, "n": n, "ranx_version": ranx_version(), "stat_test": stat_test,
            "n_permutations": n_permutations if stat_test == "fisher" else None, "seed": seed, "alpha": alpha,
            "bonferroni_tests": tests, "scores": scores, "evaluate_stored_means": stored, "pairs": rows}


def ranx_version():
    from importlib.metadata import version

    return version("ranx")


def markdown(result):
    floor = 1 / result["n_permutations"] if result["n_permutations"] else 0

    def fmt(p):
        return f"<{floor:g}" if p < floor or p == 0 else f"{p:.4f}"

    lines = [f"### {result['label']} (n={result['n']}, ranx {result['ranx_version']}, {result['stat_test']}"
             + (f" {result['n_permutations']}회, seed {result['seed']}" if result["n_permutations"] else "") + ")", "",
             "| 전략 | " + " | ".join(f"{m} (ranx / evaluate 저장값)" for m in METRICS) + " |",
             "| --- | " + " | ".join("---" for _ in METRICS) + " |"]
    for name, row in result["scores"].items():
        stored = result["evaluate_stored_means"][name]
        lines.append(f"| {name} | " + " | ".join(f"{row[m]:.4f} / {stored[m]:.4f}" for m in METRICS) + " |")
    lines += ["", f"쌍체 검정(양측, 케이스 단위). Bonferroni는 {result['bonferroni_tests']}개 검정(쌍 × 지표) 기준, "
              f"유의는 보정 p ≤ {result['alpha']}.", "",
              "| A | B | 지표 | A 평균 | B 평균 | A−B | A 우세/동률/B 우세 | p | Bonferroni p | 유의 |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in result["pairs"]:
        lines.append(f"| {r['a']} | {r['b']} | {r['metric']} | {r['mean_a']:.4f} | {r['mean_b']:.4f} | {r['diff_a_minus_b']:+.4f} "
                     f"| {r['a_wins']}/{r['ties']}/{r['b_wins']} | {fmt(r['p'])} | {fmt(r['p_bonferroni'])} "
                     f"| {'예' if r['p_bonferroni'] <= result['alpha'] else '아니오'} |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--result", action="append", type=Path, required=True, help="evaluate.py result-*.json (여러 번 가능)")
    parser.add_argument("--strategies", required=True, help="쉼표로 구분, 2개 이상")
    parser.add_argument("--label", required=True)
    parser.add_argument("--stat-test", choices=("fisher", "student"), default="fisher")
    parser.add_argument("--permutations", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=20261209)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    strategies = args.strategies.split(",")
    if len(strategies) < 2:
        raise SystemExit("전략이 2개 이상 필요하다")
    result = analyze(load_cases(args.result, strategies), args.label, args.stat_test, args.permutations, args.seed)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / f"significance-{args.label}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    text = markdown(result)
    (args.out_dir / f"significance-{args.label}.md").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
