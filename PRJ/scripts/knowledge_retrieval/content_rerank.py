"""파일 내용 재정렬: 현재 기본값(llm_vote_w2)의 최종 융합 상위 N개 후보를 경로와 파일 골격으로 보여 주고 LLM이 listwise로 다시 순위를 매긴다.

사전 등록: docs/retrieval-content-rerank-preregistration.md. 실행 위치: PRJ/backend (httpx 가 있는 venv).
실제 호출은 비용이 든다. --confirm-live 와 OPENAI_API_KEY 가 없으면 호출하지 않는다. 호출 방식·파싱·재시도 없음은 llm_file_pick.py 와 같다.

  uv run --frozen python ../scripts/knowledge_retrieval/content_rerank.py ceiling --result BASE.json --manifest MANIFEST.json
  ... rerank --result BASE.json --manifest MANIFEST.json --golden GOLDEN --repos-root ROOT --out DIR [--mode path] [--split check] --dry-run
  ... rerank ... --confirm-live   # 케이스마다 1회. 기록 파일이 이미 있으면 다시 부르지 않는다
  ... export --content DIR [--path DIR] [--repeat DIR] --out RERANKS.json   # evaluate.py rerank_* 의 KNOWLEDGE_EVAL_RERANKS
  ... usage DIR [DIR...]
  ... compare RESULT.json --left rerank_fill --right rerank_fill_repeat   # 확인용 짝 비교와 묶음 Jaccard

BASE.json: evaluate.py 결과(케이스별 retrievers 가 있는 2026-12-08 이후). 후보는 그 결과의 llm_vote_w2 마지막 융합 입력을
제품 fuse 와 가중치로 다시 합친 순위에서 MANIFEST(대상별 제품 분석 manifest 경로)에 있고 규칙 파일이 아닌 경로 앞 N개다.
파일 골격은 --repos-root 의 고정 커밋에서 읽는다(git show). 대상 저장소는 공개 저장소지만 골격이 OpenAI 로 전송된다.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1] / "backend")]  # app: fuse, RULE_FILES, SECRET only (no settings)
import evaluate  # noqa: E402
import llm_file_pick  # noqa: E402  (MODEL, REASONING_EFFORT, MAX_TOKENS, default_post, Refused)

N = 30
SKELETON_CHARS = 1200  # 파일당 골격 글자 수 상한
LINE_CHARS = 160
IMPORT_LINES = 6
STRATEGY = "llm_vote_w2"
SYSTEM = {
    "content": ("너는 이 저장소를 맡은 개발자다. 기획 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일이 앞에 오도록 "
                "후보 파일의 순위를 다시 매긴다. 각 후보는 경로와 파일 골격(주석 첫 줄, import 일부, 클래스·함수·필드 선언 등 일부 줄)만 보인다."),
    "path": ("너는 이 저장소를 맡은 개발자다. 기획 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 기존 파일이 앞에 오도록 "
             "후보 파일의 순위를 다시 매긴다. 파일 내용은 볼 수 없으니 경로로 판단한다."),
}
USER = """기획 요청:
{request}

후보 파일 {count}개(현재 검색 순위 순서):

{candidates}

후보 전체를 이 요청을 구현할 때 고치거나 반드시 열어 봐야 하는 순서로 다시 정렬하라.
후보 경로를 그대로 한 번씩 모두 쓰고, 다음 JSON 한 개로만 답하라: {{"paths": ["경로", ...]}}"""

IMPORT = re.compile(r"^(import\b|from\s+\S+\s+import\b|package\b|using\b|#include\b|(const|let|var)\s+.*=\s*require\()")
DECLARATION = re.compile(
    r"^(export\b|(abstract\s+|final\s+|static\s+)*(public|protected|private)\b|(abstract\s+|final\s+)?(class|interface|enum|record)\s+\w"
    r"|(async\s+)?(function|def)\s+\w|type\s+\w+\s*=|@(RestController|Controller|Service|Repository|Entity|Component|Mapper|Configuration)\b"
    r"|@\w+\(|<\w+[^>]*\b(id|namespace)=\")")
METHOD = re.compile(r"^(async\s+)?(?!(if|for|while|switch|catch|return|else|do|try|new|await)\b)[A-Za-z_$][\w$]*\s*(<[^>]*>)?\([^;]*\)\s*(:\s*[^={;]+)?\{\s*$")
TOP_BINDING = re.compile(r"^(const|let|var)\s+[A-Za-z_$][\w$]*")
COMMENT = re.compile(r"^(/\*\*?|\*|//+|#+|<!--|\"\"\"|''')\s*")


def is_rule(path):
    from app.repositories import RULE_FILES
    return path.rsplit("/", 1)[-1].casefold() in RULE_FILES


def final_order(retrievers):
    """llm_vote_w2 마지막 융합을 저장된 검색기 순위로 다시 계산한다(제품 fuse·가중치)."""
    from app import repositories as r
    lists, weights = [retrievers["keyword"], retrievers["vector"], retrievers["graph"]], [r.KEYWORD_WEIGHT, 1, r.GRAPH_WEIGHT]
    if retrievers.get("llm_pick"):
        lists.append(retrievers["llm_pick"])
        weights.append(r.LLM_PICK_WEIGHT)
    return r.fuse(*lists, weights=weights)


def candidates(order, files, n=N):
    """융합 순위에서 분석 파일이고 규칙 파일이 아닌 경로 앞 n개(근거 묶음에 들어갈 수 있는 후보)."""
    return [path for path in order if path in files and not is_rule(path)][:n]


def skeleton(text, cap=SKELETON_CHARS):
    """언어 무관 줄 골라내기: 주석 첫 줄, import 앞 IMPORT_LINES 줄, 선언처럼 보이는 줄(파일 순서). 비밀 패턴 줄은 뺀다."""
    from app.repositories import SECRET
    comment, imports, declarations = None, [], []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or SECRET.search(line):
            continue
        line = line[:LINE_CHARS]
        if comment is None and COMMENT.match(line):
            body = COMMENT.sub("", line).strip(" */-")
            if len(re.findall(r"\w", body)) >= 3 and not re.search(r"[{};]", body):
                comment = line
                continue
        if IMPORT.match(line):
            imports.append(line)
        elif DECLARATION.match(line) or METHOD.match(line) or (raw[:1] not in (" ", "\t") and TOP_BINDING.match(line)):
            declarations.append(line)
    lines = ([comment] if comment else []) + imports[:IMPORT_LINES] + declarations
    if not declarations:  # 설정·스타일 파일 등: 비어 있지 않은 앞줄
        lines = [l.strip()[:LINE_CHARS] for l in text.splitlines() if l.strip() and not SECRET.search(l)][:20]
    out, size = [], 0
    for line in lines:
        if size + len(line) + 1 > cap:
            out.append("…")
            break
        out.append(line)
        size += len(line) + 1
    return "\n".join(out)


def build_messages(request, items, mode):
    """items: [(path, skeleton)]. mode content 는 골격을, path 는 경로만 보인다."""
    if mode == "content":
        blocks = "\n\n".join(f"### {i}. {path}\n~~~\n{body}\n~~~" for i, (path, body) in enumerate(items, 1))
    else:
        blocks = "\n".join(f"{i}. {path}" for i, (path, _) in enumerate(items, 1))
    user = USER.format(request=request, count=len(items), candidates=blocks)
    return [{"role": "system", "content": SYSTEM[mode]}, {"role": "user", "content": user}]


def parse_ranking(text, cands):
    """(후보 안 경로 순서, 후보 밖 경로 수). 깨진 JSON 은 ValueError. 중복은 첫 위치만."""
    data = json.loads(text)
    paths = data.get("paths") if isinstance(data, dict) else None
    if not isinstance(paths, list):
        raise ValueError("no paths list")
    allowed = set(cands)
    kept = [p for p in dict.fromkeys(p for p in paths if isinstance(p, str)) if p in allowed]
    return kept, sum(1 for p in paths if p not in allowed)


def full_ranking(ranking, cands):
    """LLM 순서 뒤에 LLM이 빠뜨린 후보를 원래 순서로 붙인다."""
    return [*ranking, *(p for p in cands if p not in ranking)]


def rerank_one(case, items, mode, out_dir, api_key, post, model):
    record_path = out_dir / f"{case['id']}.json"
    if record_path.exists():
        return json.loads(record_path.read_text(encoding="utf-8"))
    cands = [path for path, _ in items]
    messages = build_messages(case["request"], items, mode)
    body = {"model": model, "messages": messages, "max_tokens": llm_file_pick.MAX_TOKENS,
            "reasoning": {"effort": llm_file_pick.REASONING_EFFORT}, "response_format": {"type": "json_object"}}
    record = {"id": case["id"], "repo": case["repo"], "model": model, "mode": mode,
              "reasoning_effort": llm_file_pick.REASONING_EFFORT, "candidates": cands,
              "prompt_chars": sum(len(m["content"]) for m in messages), "status": "failed", "error": None,
              "paths": [], "invalid": 0, "usage": {}, "response_id": None, "text": None, "seconds": None}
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
                record["paths"], record["invalid"] = parse_ranking(record["text"], cands)
                record["status"] = "ok"
    except Exception as error:  # 실패도 기록하고 다시 부르지 않는다(기본값 순서로 진행)
        record["error"] = f"{type(error).__name__}: {str(error)[:200]}"
    record["seconds"] = round(time.monotonic() - started, 2)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return record


def is_check(case_id):
    return hashlib.sha256(case_id.encode()).hexdigest()[0] not in "01234567"


def load_candidates(result, manifest, n):
    """id -> 후보 목록."""
    return {c["id"]: candidates(final_order(c["retrievers"][STRATEGY]), set(manifest[c["repo"]]), n) for c in result["cases"]}


def show(clone, commit, path):
    out = subprocess.run(["git", "-C", str(clone), "show", f"{commit}:{path}"], capture_output=True)
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else ""


def rerank(args, post=llm_file_pick.default_post, env=None):
    env = os.environ if env is None else env
    golden = json.loads(Path(args.golden).read_text(encoding="utf-8"))
    result = json.loads(Path(args.result).read_text(encoding="utf-8"))
    cands = load_candidates(result, json.loads(Path(args.manifest).read_text(encoding="utf-8")), args.n)
    commits = {repo["id"]: repo["commit"] for repo in golden["repos"]}
    cases = [c for c in golden["cases"] if args.split == "all" or is_check(c["id"])]
    cases = cases[: args.limit] if args.limit else cases
    cache = {}

    def items(case):
        out = []
        for path in cands[case["id"]]:
            key = (case["repo"], path)
            if key not in cache:
                cache[key] = skeleton(show(Path(args.repos_root) / case["repo"], commits[case["repo"]], path))
            out.append((path, cache[key]))
        return out

    if args.dry_run:
        messages = build_messages(cases[0]["request"], items(cases[0]), args.mode)
        sizes = [sum(len(m["content"]) for m in build_messages(c["request"], items(c), args.mode)) for c in cases]
        print(messages[1]["content"][:3000], "...")
        print(json.dumps({"cases": len(cases), "mode": args.mode, "n": args.n, "prompt_chars_mean": sum(sizes) / len(sizes),
                          "prompt_chars_max": max(sizes)}, ensure_ascii=False))
        return 0
    if not args.confirm_live:
        raise llm_file_pick.Refused("--confirm-live 없이는 모델을 호출하지 않습니다. --dry-run 으로 프롬프트만 확인하세요.")
    api_key = env.get("OPENAI_API_KEY")
    if not api_key:
        raise llm_file_pick.Refused("OPENAI_API_KEY 가 없습니다.")
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    prepared = [(c, items(c)) for c in cases]
    with ThreadPoolExecutor(args.concurrency) as pool:
        records = list(pool.map(lambda ci: rerank_one(ci[0], ci[1], args.mode, out_dir, api_key, post, args.model), prepared))
    print(json.dumps(usage(records), ensure_ascii=False))
    return 0


def usage(records):
    seconds = sorted(r["seconds"] for r in records if r["seconds"] is not None)
    tokens = {key: sum(r["usage"].get(key, 0) for r in records) for key in ("prompt_tokens", "completion_tokens", "total_tokens")}
    tokens["reasoning_tokens"] = sum(r["usage"].get("completion_tokens_details", {}).get("reasoning_tokens", 0) for r in records)
    tokens["cached_tokens"] = sum(r["usage"].get("prompt_tokens_details", {}).get("cached_tokens", 0) for r in records)
    ok = [r for r in records if r["status"] == "ok"]
    return {"calls": len(records), "failed": sorted(r["id"] for r in records if r["status"] != "ok"),
            "errors": sorted({r["error"] for r in records if r["error"]}), "invalid_paths": sum(r["invalid"] for r in records),
            "incomplete_rankings": sum(len(r["paths"]) < len(r["candidates"]) for r in ok),
            "mean_returned": sum(len(r["paths"]) for r in ok) / len(ok) if ok else 0, "usage": tokens,
            "seconds": {"mean": statistics.mean(seconds), "median": statistics.median(seconds),
                        "p90": seconds[int(len(seconds) * 0.9) - 1] if len(seconds) >= 10 else seconds[-1]} if seconds else {}}


def export(dirs, golden):
    """{원천: {요청: {"candidates": [...], "ranking": 전체 순서 또는 실패 시 null}}}."""
    requests = {c["id"]: c["request"] for c in golden["cases"]}
    out = {}
    for name, directory in dirs.items():
        out[name] = {}
        for path in sorted(Path(directory).glob("*.json")):
            r = json.loads(path.read_text(encoding="utf-8"))
            out[name][requests[r["id"]]] = {"candidates": r["candidates"],
                                            "ranking": full_ranking(r["paths"], r["candidates"]) if r["status"] == "ok" else None}
    return out


def jaccard(a, b):
    a, b = set(a), set(b)
    return len(a & b) / len(a | b) if a | b else 1.0


def compare(result, left, right, metric="recall@bundle"):
    """확인용(이미 확인용만 돌린 결과면 전체) 케이스에서 left - right 짝 비교, 같은 묶음 비율, 묶음 파일 Jaccard."""
    cases = [c for c in result["cases"] if not c.get("errors") and is_check(c["id"])]
    subsets = {"mes-pooled": [c for c in cases if c["repo"].startswith("mes-")]}
    subsets.update({"repo:" + r: [c for c in cases if c["repo"] == r] for r in dict.fromkeys(c["repo"] for c in cases)})
    out = {}
    for name, rows in subsets.items():
        if not rows:
            continue
        lb = [c["strategies"][left + ":no_rules"]["bundle"] for c in rows]
        rb = [c["strategies"][right + ":no_rules"]["bundle"] for c in rows]
        out[name] = {m: evaluate.paired_bootstrap([c["strategies"][left][m] for c in rows], [c["strategies"][right][m] for c in rows])
                     for m in (metric, "precision@bundle")}
        out[name]["same_bundle"] = sum(a == b for a, b in zip(lb, rb)) / len(rows)
        out[name]["bundle_jaccard"] = sum(jaccard(a, b) for a, b in zip(lb, rb)) / len(rows)
        out[name]["recall_changed"] = sum(c["strategies"][left][metric] != c["strategies"][right][metric] for c in rows)
        out[name]["mean_abs_recall_diff"] = sum(abs(c["strategies"][left][metric] - c["strategies"][right][metric]) for c in rows) / len(rows)
    return out


def ceiling(result, manifest, ns=(15, 20, 30, 40)):
    """재정렬 상한: 후보 앞 n개 안에 든 정답 비율(케이스 평균)과 현재 근거 묶음 recall. 범위별."""
    rows = []
    for c in result["cases"]:
        cands = candidates(final_order(c["retrievers"][STRATEGY]), set(manifest[c["repo"]]), max(ns))
        expected = c["expected_paths"]
        rows.append({"repo": c["repo"], "check": is_check(c["id"]), "bundle": c["strategies"][STRATEGY]["recall@bundle"],
                     "bundle_files": c["strategies"][STRATEGY + ":no_rules"]["bundle_files"], "short": len(cands) < N,
                     **{f"top{n}": evaluate.recall_at(cands, expected, n) for n in ns}})
    scopes = {"all": rows, "mes": [r for r in rows if r["repo"].startswith("mes-")],
              "pick-mes": [r for r in rows if not r["check"] and r["repo"].startswith("mes-")],
              "check-mes": [r for r in rows if r["check"] and r["repo"].startswith("mes-")]}
    scopes.update({"repo:" + repo: [r for r in rows if r["repo"] == repo] for repo in dict.fromkeys(r["repo"] for r in rows)})
    keys = ["bundle", "bundle_files", *(f"top{n}" for n in ns)]
    return {name: {"n": len(part), "fewer_than_n": sum(r["short"] for r in part),
                   **{k: round(sum(r[k] for r in part) / len(part), 4) for k in keys}} for name, part in scopes.items() if part}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    c = sub.add_parser("ceiling")
    c.add_argument("--result", required=True)
    c.add_argument("--manifest", required=True)
    r = sub.add_parser("rerank")
    r.add_argument("--result", required=True)
    r.add_argument("--manifest", required=True)
    r.add_argument("--golden", required=True)
    r.add_argument("--repos-root", required=True)
    r.add_argument("--out", required=True, help="케이스별 호출 기록 디렉토리")
    r.add_argument("--mode", choices=("content", "path"), default="content")
    r.add_argument("--split", choices=("all", "check"), default="all")
    r.add_argument("--n", type=int, default=N)
    r.add_argument("--model", default=llm_file_pick.MODEL)
    r.add_argument("--concurrency", type=int, default=8)
    r.add_argument("--limit", type=int, default=0)
    r.add_argument("--dry-run", action="store_true")
    r.add_argument("--confirm-live", action="store_true")
    e = sub.add_parser("export")
    e.add_argument("--golden", required=True)
    e.add_argument("--content", required=True)
    e.add_argument("--path")
    e.add_argument("--repeat")
    e.add_argument("--out", required=True)
    u = sub.add_parser("usage")
    u.add_argument("dirs", nargs="+")
    m = sub.add_parser("compare")
    m.add_argument("result")
    m.add_argument("--left", required=True)
    m.add_argument("--right", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "ceiling":
            data = ceiling(json.loads(Path(args.result).read_text(encoding="utf-8")),
                           json.loads(Path(args.manifest).read_text(encoding="utf-8")))
        elif args.command == "rerank":
            return rerank(args)
        elif args.command == "export":
            dirs = {k: v for k, v in (("content", args.content), ("path", args.path), ("repeat", args.repeat)) if v}
            data = export(dirs, json.loads(Path(args.golden).read_text(encoding="utf-8")))
            Path(args.out).write_text(json.dumps(data, ensure_ascii=False) + "\n", encoding="utf-8")
            data = {k: len(v) for k, v in data.items()}
        elif args.command == "usage":
            data = {d: usage([json.loads(p.read_text(encoding="utf-8")) for p in sorted(Path(d).glob("*.json"))]) for d in args.dirs}
        else:
            data = compare(json.loads(Path(args.result).read_text(encoding="utf-8")), args.left, args.right)
    except llm_file_pick.Refused as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
