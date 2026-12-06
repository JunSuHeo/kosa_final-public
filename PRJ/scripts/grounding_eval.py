"""Repo-grounding comparison: can the answer name the files a change must touch?

Arms on golden.json (28 cases):
  plain   standalone LLM (openai:gpt-6-luna, live): request + repo description only
  tree    same LLM, plus the repo's tracked file paths
  studio  recorded hybrid_tests ranking from the knowledge retrieval evaluation (no new calls)

Usage: python grounding_eval.py <jpetstore_clone_dir> [--repeats 3]
Live calls read OPENAI_API_KEY from the environment. Output: PRJ/.research/grounding-eval/.
"""
import argparse
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
PRJ = HERE.parent
sys.path[:0] = [str(HERE), str(PRJ / "backend")]
from compare_baseline import call_model, post_openai  # noqa: E402

GOLDEN = HERE / "knowledge_retrieval" / "golden.json"
RESULTS = PRJ / ".research" / "knowledge-retrieval"
OUT = PRJ / ".research" / "grounding-eval"
MODEL = "gpt-6-luna"
REPO_DESC = {
    "studio": "기획실 Studio 웹 서비스 (PRJ/ 아래 FastAPI 백엔드와 React 프론트엔드)",
    "jpetstore": "MyBatis JPetStore 6 (Spring MVC + MyBatis Java 웹 앱)",
}
SYSTEM = ("You are a senior developer. Given a feature request and a repository, list the files that must be "
          "modified or created to implement it, most important first. Output only JSON: "
          '{"files": ["repo-relative/path", ...]} with at most 10 paths.')


def tracked(repo, jp_dir):
    root = PRJ.parent if repo == "studio" else jp_dir
    args = ["git", "-C", str(root), "ls-files"] + (["PRJ"] if repo == "studio" else [])
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout.split()


def messages(case, paths):
    user = f"Repository: {REPO_DESC[case['repo']]}\nRequest: {case['request']}"
    if paths is not None:
        user += "\n\nRepository files:\n" + "\n".join(paths)
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def ranked_from(output):
    files = output.get("files") if isinstance(output, dict) else None
    if not isinstance(files, list):
        return []
    return [f for f in dict.fromkeys(str(x) for x in files)][:10]


def metrics(ranked, expected):
    recall = lambda k: len(set(ranked[:k]) & set(expected)) / len(expected)
    rr = next((1 / i for i, p in enumerate(ranked, 1) if p in expected), 0.0)
    return {"recall@5": recall(5), "recall@10": recall(10), "mrr": rr}


def live_run(task, api_key):
    arm, case, paths, rep = task
    call = call_model(MODEL, messages(case, paths), api_key, post_openai)
    ranked = ranked_from(call["output"]) if call["ok"] else []
    return {"arm": arm, "id": case["id"], "repo": case["repo"], "needs_graph": case["needs_graph"],
            "repeat": rep, "ok": call["ok"], "error": call["error"], "ranked": ranked,
            **metrics(ranked, case["expected_paths"])}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("jpetstore_dir", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise SystemExit("OPENAI_API_KEY is required for the live arms")
    golden = json.loads(GOLDEN.read_text())["cases"]
    files = {repo: tracked(repo, args.jpetstore_dir) for repo in REPO_DESC}
    tasks = []
    for case in golden:
        for rep in range(1, args.repeats + 1):
            tasks.append(("plain", case, None, rep))
            tasks.append(("tree", case, files[case["repo"]], rep))
    with ThreadPoolExecutor(max_workers=8) as pool:
        rows = list(pool.map(lambda t: live_run(t, api_key), tasks))
    studio_path = sorted(RESULTS.glob("result-*.json"))[-1]
    studio = json.loads(studio_path.read_text())
    for case in studio["cases"]:
        ranked = case["strategies"]["hybrid_tests"]["ranked"]
        rows.append({"arm": "studio", "id": case["id"], "repo": case["repo"], "needs_graph": case["needs_graph"],
                     "repeat": 1, "ok": True, "error": None, "ranked": ranked,
                     **metrics(ranked, case["expected_paths"])})
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%S")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"result-{stamp}.json").write_text(json.dumps({"model": MODEL, "repeats": args.repeats,
        "studio_source": studio_path.name, "rows": rows}, ensure_ascii=False, indent=2))
    print(json.dumps({"rows": len(rows), "failed_calls": sum(not r["ok"] for r in rows)}))
    for arm in ("plain", "tree", "studio"):
        for scope, pick in (("all", lambda r: True), ("needs_graph", lambda r: r["needs_graph"])):
            sel = [r for r in rows if r["arm"] == arm and pick(r)]
            n = len(sel) or 1
            print(f"{arm:7s} {scope:12s} n={len(sel):3d} r5={sum(r['recall@5'] for r in sel)/n:.3f} "
                  f"r10={sum(r['recall@10'] for r in sel)/n:.3f} mrr={sum(r['mrr'] for r in sel)/n:.3f}")


if __name__ == "__main__":
    main()
