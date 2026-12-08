"""기획서 인용 recall: 골든셋 v3 보조 지표(docs/retrieval-golden-v3-citation-recall-preregistration.md).

제품(격리 Studio API, AUTH_MODE=mock, AI_MODE=live, openrouter openai/gpt-6-luna)으로 요청마다 기획 초안을 만들고,
초안 구현 지침의 기존 파일 대상(implementation.tasks[].existing_targets 의 '#' 앞 경로)에 든 정답 파일 비율을 잰다.
표본: golden_v3_reviewed.json 의 MES 케이스(mes-fe·mes-backend)를 id 순으로 정렬해 random.Random(SEED).sample 로 30개.
각 2회. 실행 순서는 1회차 30개 뒤 2회차 30개. 승인·export 는 하지 않는다(초안이 waiting_review 가 되면 읽는다).

  register  AI_MODE=mock 스택에 MES 두 대상을 prepare_ui=false 로 등록(제품은 live 에서 원본 UI 준비를 강제한다)
  run       AI_MODE=live 로 재기동한 같은 스택에서 실행. --confirm-live 필요. 기록이 있는 실행은 건너뛴다
  summarize 실행 기록으로 지표를 낸다(호출 없음)
  sample    표본 id 만 출력(호출 없음)

  cd PRJ/backend && uv run --frozen python ../scripts/knowledge_retrieval/citation_recall.py run \
      --api http://127.0.0.1:PORT --out-dir ../.research/citation-recall/main --confirm-live

실행마다 시작 전 OpenRouter 누적 usage 가 OR_USAGE_CAP 이상이면 그 실행부터 budget_exhausted 로 기록하고 멈춘다(종료 코드 3).
실패(job 실패·시간 초과·초안 없음)는 다시 돌리지 않고 recall 0 으로 분모에 남긴다.
"""

import argparse
import json
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "downstream_eval"), str(HERE.parent)]
import make_studio_doc as studio  # noqa: E402
import or_budget  # noqa: E402

GOLDEN = HERE / "golden_v3_reviewed.json"
TARGETS = ("mes-fe", "mes-backend")  # 저장소 이름도 같다: LOCAL_REPOSITORY_ROOT 아래 b6cf54b 체크아웃(골든셋 v3 측정과 같은 배치)
SEED, SAMPLE, REPEATS = 20261209, 30, 2
BOOTSTRAP_RESAMPLES, BOOTSTRAP_SEED = 10_000, 20261207


def load_golden(path=GOLDEN):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sample(golden):
    cases = sorted((c for c in golden["cases"] if c["repo"] in TARGETS), key=lambda c: c["id"])
    return random.Random(SEED).sample(cases, SAMPLE)


def cited_paths(candidate):
    """초안 구현 지침의 기존 파일 대상 경로 집합."""
    tasks = (candidate.get("implementation") or {}).get("tasks", [])
    return sorted({target.partition("#")[0].strip().removeprefix("./")
                   for task in tasks for target in task.get("existing_targets", [])} - {""})


def recall(found, expected):
    return len(set(found) & set(expected)) / len(set(expected))


def bootstrap(values, resamples=BOOTSTRAP_RESAMPLES, seed=BOOTSTRAP_SEED):
    """케이스 부트스트랩 평균의 95% 백분위 구간."""
    rng = random.Random(seed)
    means = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(resamples))
    return [means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]]


def run_path(out_dir, case_id, repeat):
    return Path(out_dir) / "runs" / f"{case_id}.r{repeat}.json"


def measure(api, source, snapshot, case, repeat, check_budget, read_usage):
    """한 번의 생성. 기록 dict 를 돌려준다. 예산 초과면 status=budget_exhausted."""
    record = {"case_id": case["id"], "repo": case["repo"], "repeat": repeat, "request": case["request"],
              "expected_paths": case["expected_paths"], "status": "failed", "error": None, "rounds": [],
              "timings": {}, "started_at": datetime.now(timezone.utc).isoformat(), "snapshot_id": snapshot["id"]}
    try:
        record["openrouter_usage_before"] = check_budget()
    except or_budget.BudgetExhausted as error:
        record.update(status="budget_exhausted", error=str(error))
        return record
    started = time.monotonic()
    try:
        state = studio.generate_draft(api, source, snapshot, case["request"], record)
        job, proposal = state["job"], state["proposal"]
        record["job"] = {"status": job["status"], "stage": job.get("stage"), "error": job.get("error"),
                         "usage": job.get("usage"), "prompt_version": job.get("prompt_version")}
        record["job_cost_usd"] = sum((u.get("tokens") or {}).get("cost") or 0 for u in job.get("usage") or [])
        if job["status"] != "waiting_review" or not proposal:
            raise RuntimeError(f"job {job['status']}: {job.get('error')}")
        candidate = proposal["candidate"]
        context = candidate.get("source_context") or {}
        record["evidence_paths"] = sorted({e["path"] for e in context.get("evidence", [])})
        record["tasks"] = [{k: t.get(k) for k in ("id", "existing_targets", "proposed_targets")}
                           for t in (candidate.get("implementation") or {}).get("tasks", [])]
        record["cited_paths"] = cited_paths(candidate)
        record["recall"] = recall(record["cited_paths"], case["expected_paths"])
        record["bundle_recall"] = recall(record["evidence_paths"], case["expected_paths"])
        record["status"] = "ok"
    except Exception as error:  # 실패도 기록한다. 다시 돌리지 않는다
        record["error"] = type(error).__name__ + ": " + str(error)[:500]
    record["timings"]["total_seconds"] = round(time.monotonic() - started, 1)
    record["openrouter_usage_after"] = read_usage()
    if record["openrouter_usage_after"] is not None:
        record["openrouter_usage_delta"] = round(record["openrouter_usage_after"] - record["openrouter_usage_before"], 6)
    return record


def summarize(out_dir, golden):
    cases = sample(golden)
    runs = {}
    for path in sorted((Path(out_dir) / "runs").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        runs.setdefault(record["case_id"], []).append(record)
    per_case, incomplete = [], []
    for case in cases:
        done = [r for r in runs.get(case["id"], []) if r["status"] in ("ok", "failed")]
        if len(done) < REPEATS:
            incomplete.append({"case_id": case["id"], "runs": len(done)})
        if not done:
            continue
        per_case.append({"case_id": case["id"], "repo": case["repo"], "runs": len(done),
                         "failed": sum(r["status"] == "failed" for r in done),
                         "recall": sum(r.get("recall", 0.0) if r["status"] == "ok" else 0.0 for r in done) / len(done),
                         "bundle_recall": [r["bundle_recall"] for r in done if r["status"] == "ok"],
                         "cited": [len(r.get("cited_paths", [])) for r in done if r["status"] == "ok"]})

    def block(rows):
        if not rows:
            return {"cases": 0}
        values = [row["recall"] for row in rows]
        ok_bundle = [v for row in rows for v in row["bundle_recall"]]
        cited = [v for row in rows for v in row["cited"]]
        return {"cases": len(rows), "citation_recall": sum(values) / len(values), "ci95": bootstrap(values),
                "failed_runs": sum(row["failed"] for row in rows),
                "bundle_recall_ok_runs": sum(ok_bundle) / len(ok_bundle) if ok_bundle else None,
                "mean_cited_paths_ok_runs": sum(cited) / len(cited) if cited else None}

    all_runs = [r for rs in runs.values() for r in rs]
    deltas = [r["openrouter_usage_delta"] for r in all_runs if r.get("openrouter_usage_delta") is not None]
    return {"seed": SEED, "sample": [c["id"] for c in cases], "repeats": REPEATS, "all": block(per_case),
            "by_target": {t: block([row for row in per_case if row["repo"] == t]) for t in TARGETS},
            "incomplete": incomplete,
            "budget_exhausted_runs": sum(r["status"] == "budget_exhausted" for r in all_runs),
            "openrouter_usage_delta_sum": round(sum(deltas), 6),
            "job_cost_usd_sum": round(sum(r.get("job_cost_usd") or 0 for r in all_runs), 6), "per_case": per_case}


def sources_for(api, golden):
    repos = {r["id"]: r for r in golden["repos"]}
    found = {}
    for target in TARGETS:
        source = studio.find_source(api, target, False, repos[target]["analysis_paths"])
        if not source:
            raise studio.Refused(f"{target} 소스가 없습니다. AI_MODE=mock 스택에서 register 를 먼저 실행하세요.")
        found[target] = source
    return found


def run(args, golden, check_budget=or_budget.check, read_usage=studio.openrouter_usage):
    api = args.api.rstrip("/")
    info = studio.health(api)
    if any(info.get(k) != v for k, v in studio.EXPECTED.items()):
        raise studio.Refused(f"격리 스택 설정이 다릅니다: {info}")
    if not args.confirm_live:
        raise studio.Refused("--confirm-live 없이는 생성하지 않습니다.")
    try:
        check_budget()
    except ValueError as error:
        raise studio.Refused(str(error))
    except or_budget.BudgetExhausted:
        pass  # 첫 실행 기록에 budget_exhausted 로 남긴다
    out_dir = Path(args.out_dir)
    (out_dir / "runs").mkdir(parents=True, exist_ok=True)
    sources = sources_for(api, golden)
    snapshots = {}
    for target, source in sources.items():
        commit = next(r["commit"] for r in golden["repos"] if r["id"] == target)
        meta = {"timings": {}}
        snapshots[target] = studio.analyzed_snapshot(api, source, commit, meta)
        (out_dir / f"snapshot-{target}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n",
                                                         encoding="utf-8")
    done = 0
    for repeat in range(1, REPEATS + 1):
        for case in sample(golden):
            path = run_path(out_dir, case["id"], repeat)
            if path.exists() and json.loads(path.read_text(encoding="utf-8"))["status"] != "budget_exhausted":
                continue
            if args.limit is not None and done >= args.limit:
                return 0
            record = measure(api, sources[case["repo"]], snapshots[case["repo"]], case, repeat, check_budget, read_usage)
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"{record['status']} {case['id']} r{repeat} recall={record.get('recall')} "
                  f"usage_delta={record.get('openrouter_usage_delta')} error={record['error']}", flush=True)
            done += 1
            if record["status"] == "budget_exhausted":
                return 3
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("register", "run", "summarize", "sample"))
    parser.add_argument("--api")
    parser.add_argument("--out-dir")
    parser.add_argument("--golden", default=str(GOLDEN))
    parser.add_argument("--limit", type=int, help="이번에 새로 할 실행 수 상한(시범용)")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args(argv)
    golden = load_golden(args.golden)
    try:
        if args.command == "sample":
            print("\n".join(f"{c['id']} {c['repo']}" for c in sample(golden)))
            return 0
        if args.command == "summarize":
            result = summarize(args.out_dir, golden)
            (Path(args.out_dir) / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n",
                                                             encoding="utf-8")
            print(json.dumps({k: result[k] for k in ("all", "by_target", "incomplete", "budget_exhausted_runs",
                                                     "openrouter_usage_delta_sum", "job_cost_usd_sum")},
                             ensure_ascii=False, indent=2))
            return 0
        if args.command == "register":
            repos = {r["id"]: r for r in golden["repos"]}
            for target in TARGETS:
                source = studio.register(args.api.rstrip("/"), target, target, repos[target]["analysis_paths"])
                print(f"registered {target} {source['id']}")
            return 0
        return run(args, golden)
    except studio.Refused as error:
        print("거부: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
