"""LLM 파일 찾기 비교: 요청과 파일 목록만 받은 상용 LLM이 고른 파일을 Studio 근거 묶음과 같은 예산으로 비교한다.

사전 등록: docs/retrieval-tuning-llm-compare-preregistration.md. 실행 위치: PRJ/backend (httpx 가 있는 venv).
실제 호출은 비용이 든다. --confirm-live 와 OPENAI_API_KEY 가 없으면 호출하지 않는다.

  uv run --frozen python ../scripts/knowledge_retrieval/llm_file_pick.py pick --golden GOLDEN --repos-root ROOT --out DIR --dry-run
  ... pick ... --confirm-live      # 케이스마다 1회. 기록 파일이 이미 있으면 다시 부르지 않는다(재시도 없음)
  ... pick ... --manifest MANIFEST.json   # 파일 목록을 제품 분석 manifest(정렬)로 준다(제품 planning_picks 와 같음)
  ... score --golden GOLDEN --picks DIR --studio EVALUATE_RESULT.json

ROOT 는 evaluate.py 의 --repos-root 와 같다(대상 id 별 clone). 파일 목록은 고정 커밋 트리에서 분석 경로 아래 텍스트 파일이다.
점수: 케이스마다 K = Studio 근거 묶음의 코드 파일 수(hybrid_tests:no_rules 의 bundle_files). LLM 목록 앞 K개 recall 과
Studio 근거 묶음 recall 을 짝지은 부트스트랩으로 비교한다.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import evaluate  # noqa: E402  (pure helpers only: recall_at, paired_bootstrap)

MODEL = "gpt-6-luna"  # 서비스 OPENAI_MODEL 과 같다
REASONING_EFFORT = "low"
MAX_TOKENS = 8_000
MAX_PICKS = 20
STUDIO = "hybrid_tests"
SYSTEM = ("너는 이 저장소를 맡은 개발자다. 기획 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일을 파일 목록에서 고른다. "
          "파일 내용은 볼 수 없으니 경로로 판단한다.")
USER = """기획 요청:
{request}

저장소 파일 목록({count}개):
{files}

이 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일을 중요한 순서로 최대 {max_picks}개 골라라.
목록에 있는 경로를 그대로 쓰고, 다음 JSON 한 개로만 답하라: {{"paths": ["경로", ...]}}"""


class Refused(Exception):
    pass


def list_files(clone, commit, analysis_paths):
    """고정 커밋 트리에서 분석 경로 아래 텍스트 파일(git grep -I 가 읽는 파일)을 정렬해 돌려준다."""
    args = ["git", "-C", str(clone), "grep", "-I", "-l", "-e", "", commit, "--", *analysis_paths]
    out = subprocess.run(args, check=True, capture_output=True, text=True).stdout
    return sorted(line.split(":", 1)[1] for line in out.splitlines() if line)


def build_messages(request, files):
    user = USER.format(request=request, count=len(files), files="\n".join(files), max_picks=MAX_PICKS)
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def parse_paths(text, files):
    """(목록 안 경로, 목록 밖 경로 수). 깨진 JSON 은 ValueError. 중복은 첫 위치만 남기고 MAX_PICKS 개까지."""
    data = json.loads(text)
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, list):
        raise ValueError("no paths list")
    allowed = set(files)
    kept = [p for p in dict.fromkeys(p for p in paths if isinstance(p, str)) if p in allowed]
    return kept[:MAX_PICKS], sum(1 for p in paths if p not in allowed)


def pick_one(case, files, out_dir, api_key, post, model):
    record_path = out_dir / f"{case['id']}.json"
    if record_path.exists():
        return json.loads(record_path.read_text(encoding="utf-8"))
    body = {"model": model, "messages": build_messages(case["request"], files), "max_tokens": MAX_TOKENS,
            "reasoning": {"effort": REASONING_EFFORT}, "response_format": {"type": "json_object"}}
    record = {"id": case["id"], "repo": case["repo"], "model": model, "reasoning_effort": REASONING_EFFORT,
              "file_count": len(files), "status": "failed", "error": None, "paths": [], "invalid": 0,
              "usage": {}, "response_id": None, "text": None, "seconds": None}
    started = time.monotonic()
    try:
        status, data = post(body, api_key, 240)
        if status >= 400:
            record["error"] = f"HTTP {status}"
        else:
            record["usage"], record["response_id"] = data.get("usage", {}), data.get("id")
            choice = data["choices"][0]
            record["text"] = choice["message"].get("content") or ""
            if choice.get("finish_reason") != "stop":
                record["error"] = "incomplete: " + str(choice.get("finish_reason"))
            else:
                record["paths"], record["invalid"] = parse_paths(record["text"], files)
                record["status"] = "ok"
    except Exception as error:  # 실패도 기록하고 다시 부르지 않는다
        record["error"] = f"{type(error).__name__}: {str(error)[:200]}"
    record["seconds"] = round(time.monotonic() - started, 2)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def default_post(body, api_key, timeout):
    from compare_baseline import post_openai
    return post_openai(body, api_key, timeout)


def pick(args, post=default_post, env=None):
    env = os.environ if env is None else env
    golden = json.loads(Path(args.golden).read_text(encoding="utf-8"))
    if args.manifest:  # 제품 planning_picks 와 같은 목록: 대상별 분석 manifest 경로(정렬)
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        files = {repo["id"]: sorted(manifest[repo["id"]]) for repo in golden["repos"]}
    else:
        files = {repo["id"]: list_files(Path(args.repos_root) / repo["id"], repo["commit"], repo["analysis_paths"])
                 for repo in golden["repos"]}
    cases = golden["cases"][: args.limit] if args.limit else golden["cases"]
    if args.dry_run:
        messages = build_messages(cases[0]["request"], files[cases[0]["repo"]])
        chars = {repo: len("\n".join(paths)) for repo, paths in files.items()}
        print(messages[1]["content"][:600], "...")
        print(json.dumps({"cases": len(cases), "files": {r: len(p) for r, p in files.items()}, "list_chars": chars}, ensure_ascii=False))
        return 0
    if not args.confirm_live:
        raise Refused("--confirm-live 없이는 모델을 호출하지 않습니다. --dry-run 으로 프롬프트만 확인하세요.")
    api_key = env.get("OPENAI_API_KEY")
    if not api_key:
        raise Refused("OPENAI_API_KEY 가 없습니다.")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(args.concurrency) as pool:
        records = list(pool.map(lambda c: pick_one(c, files[c["repo"]], out_dir, api_key, post, args.model), cases))
    usage = {key: sum(r["usage"].get(key, 0) for r in records) for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    failed = [r["id"] for r in records if r["status"] != "ok"]
    print(json.dumps({"calls": len(records), "failed": failed, "usage": usage}, ensure_ascii=False))
    return 0


def score_cases(golden, picks, studio, strategy=STUDIO):
    """케이스별 Studio·LLM 값. picks: id -> 기록, studio: evaluate 결과의 cases."""
    by_id = {c["id"]: c for c in studio}
    rows = []
    for case in golden["cases"]:
        s = by_id[case["id"]]["strategies"]
        k = s[strategy + ":no_rules"]["bundle_files"]
        llm = picks.get(case["id"], {}).get("paths", [])
        expected = case["expected_paths"]
        rows.append({"id": case["id"], "repo": case["repo"], "k": k, "llm_files": len(llm),
                     "studio": {m: s[strategy][m] for m in ("recall@bundle", "recall@5", "recall@10")},
                     "llm": {"recall@bundle": evaluate.recall_at(llm, expected, k),
                             "recall@5": evaluate.recall_at(llm, expected, 5),
                             "recall@10": evaluate.recall_at(llm, expected, 10),
                             "recall@all": evaluate.recall_at(llm, expected, len(llm)) if llm else 0.0}})
    return rows


def subsets(rows):
    named = {"all": rows, "mes-pooled": [r for r in rows if r["repo"].startswith("mes-")]}
    named.update({"repo:" + repo: [r for r in rows if r["repo"] == repo] for repo in dict.fromkeys(r["repo"] for r in rows)})
    return {name: part for name, part in named.items() if part}


def score(args):
    golden = json.loads(Path(args.golden).read_text(encoding="utf-8"))
    picks = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in Path(args.picks).glob("*.json")}
    studio = json.loads(Path(args.studio).read_text(encoding="utf-8"))["cases"]
    rows = score_cases(golden, picks, studio, args.strategy)
    report = {"model": MODEL, "strategy": args.strategy, "cases": len(rows), "picked": sum(1 for r in rows if r["id"] in picks),
              "failed": sorted(r["id"] for r in rows if picks.get(r["id"], {}).get("status") != "ok"),
              "invalid_paths": sum(picks.get(r["id"], {}).get("invalid", 0) for r in rows), "subsets": {}}
    report["cluster"] = {m: evaluate.cluster_bootstrap([r["studio"][m] for r in rows], [r["llm"][m] for r in rows],
                                                      [r["repo"] for r in rows]) for m in ("recall@bundle", "recall@5", "recall@10")}
    for name, part in subsets(rows).items():
        mean = lambda side, m: sum(r[side][m] for r in part) / len(part)
        report["subsets"][name] = {
            "n": len(part), "mean_k": sum(r["k"] for r in part) / len(part),
            "mean_llm_files": sum(r["llm_files"] for r in part) / len(part),
            "studio": {m: mean("studio", m) for m in ("recall@bundle", "recall@5", "recall@10")},
            "llm": {m: mean("llm", m) for m in ("recall@bundle", "recall@5", "recall@10", "recall@all")},
            "studio-llm": {m: evaluate.paired_bootstrap([r["studio"][m] for r in part], [r["llm"][m] for r in part])
                           for m in ("recall@bundle", "recall@5", "recall@10")},
        }
    out = Path(args.out)
    out.write_text(json.dumps({"report": report, "rows": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("pick")
    p.add_argument("--golden", required=True)
    p.add_argument("--repos-root", required=True)
    p.add_argument("--manifest", help="대상 id -> 제품 분석 manifest 경로 목록 JSON. 주면 git 트리 대신 이 목록을 쓴다")
    p.add_argument("--out", required=True, help="케이스별 호출 기록 디렉토리")
    p.add_argument("--model", default=MODEL)
    p.add_argument("--concurrency", type=int, default=8)
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--confirm-live", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("--golden", required=True)
    s.add_argument("--picks", required=True)
    s.add_argument("--studio", required=True, help="evaluate.py 결과 JSON(hybrid_tests 포함)")
    s.add_argument("--strategy", default=STUDIO, help="Studio strategy in the result to compare")
    s.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    try:
        return pick(args) if args.command == "pick" else score(args)
    except Refused as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
