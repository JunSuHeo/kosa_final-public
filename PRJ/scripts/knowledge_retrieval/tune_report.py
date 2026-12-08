"""설정 실험 보고: 고르기용(케이스 id SHA-256 첫 글자 0~7)에서 MES 근거 묶음 recall 최고 조합을 고르고 확인용에서 제품 기본값과 비교한다.

사전 등록: docs/retrieval-tuning-llm-compare-preregistration.md. 실행 위치: PRJ/backend.
  uv run --frozen python ../scripts/knowledge_retrieval/tune_report.py EVALUATE_RESULT.json --out REPORT.json
융합 규칙 후보(docs/retrieval-miss-fusion-preregistration.md): --prefix fuse_ --default llm_vote_w2.
결과에 precision@bundle이 있으면 확인용 precision 비교(check_precision)와 후보별 MES 평균(mes_means)도 낸다.
"""

import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evaluate  # noqa: E402

DEFAULT = "tune_kw1_gw0.5_d20"
METRIC = "recall@bundle"
PRECISION = "precision@bundle"


def is_pick_split(case_id):
    return hashlib.sha256(case_id.encode()).hexdigest()[0] in "01234567"


def changes(name):
    """현재 값(kw1, gw0.5, d20)과 다른 설정 수."""
    return sum(part not in ("kw1", "gw0.5", "d20") for part in name.removeprefix("tune_").split("_"))


def choose(cases, names):
    mes = [c for c in cases if c["repo"].startswith("mes-")]
    means = {n: sum(c["strategies"][n][METRIC] for c in mes) / len(mes) for n in names}
    return max(names, key=lambda n: (round(means[n], 12), -changes(n), n == DEFAULT, -names.index(n))), means


def report(result, prefix="tune_", default=DEFAULT):
    cases = [c for c in result["cases"] if not c.get("errors")]
    names = sorted(n for n in result["strategies"] if n.startswith(prefix) and ":" not in n)
    pick = [c for c in cases if is_pick_split(c["id"])]
    check = [c for c in cases if not is_pick_split(c["id"])]
    chosen, pick_means = choose(pick, names)
    subsets = {"mes-pooled": lambda c: c["repo"].startswith("mes-")}
    subsets.update({"repo:" + r: (lambda r: lambda c: c["repo"] == r)(r) for r in dict.fromkeys(c["repo"] for c in cases)})

    def compare(rows, metric=METRIC):
        return {name: evaluate.paired_bootstrap([c["strategies"][chosen][metric] for c in rows if f(c)],
                                                [c["strategies"][default][metric] for c in rows if f(c)])
                for name, f in subsets.items() if any(f(c) for c in rows)}

    check_cmp, all_cmp = compare(check), compare(cases)
    adopt = (chosen != default and check_cmp["mes-pooled"]["lo"] > 0
             and all(row["hi"] >= 0 for row in check_cmp.values()))
    result = {"pick_n": len(pick), "check_n": len(check), "chosen": chosen, "pick_mes_means": pick_means,
              "check": check_cmp, "all": all_cmp, "adopt": adopt}
    if all(PRECISION in c["strategies"][default] for c in cases):  # results before precision@bundle lack it
        result["check_precision"] = compare(check, PRECISION)
        result["mes_means"] = {name: {split: {m: mean(rows, name, m) for m in (METRIC, PRECISION, "bundle_files")}
                                      for split, rows in (("pick", pick), ("check", check))}
                               for name in [default, *names]}
    return result


def mean(cases, name, metric):
    """MES mean of one strategy's metric."""
    rows = [c["strategies"][name][metric] for c in cases if c["repo"].startswith("mes-")]
    return round(sum(rows) / len(rows), 4)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("result")
    parser.add_argument("--out", required=True)
    parser.add_argument("--prefix", default="tune_", help="candidate strategy name prefix")
    parser.add_argument("--default", default=DEFAULT, help="strategy the chosen candidate is compared with")
    args = parser.parse_args(argv)
    data = report(json.loads(Path(args.result).read_text(encoding="utf-8")), args.prefix, args.default)
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
