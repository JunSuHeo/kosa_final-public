"""Offline retrieval evaluation for Studio source knowledge (golden.json).

Calls the product retrieval code unchanged and reports recall@5/@10 and MRR per case,
overall, per repository and for the needs_graph subsets.

Strategies (add one by registering a function in STRATEGIES):
  keyword        repositories.planning_context without a DB connection (keyword ranking only)
  keyword_graph  repositories.planning_context with the knowledge graph (-2 neighbour boost)
  vector_graph   source_knowledge.search (pgvector top hits + one graph hop), the knowledge search API path
  hybrid         planning_context with SOURCE_HYBRID_RETRIEVAL (keyword + pgvector RRF + weighted two-hop graph)
  hybrid_tests   hybrid with test files after production code (DEMOTE_TESTS)
  hybrid_tests_nokw  hybrid_tests without the keyword list in the fusion (FUSE_KEYWORD=False)
Each strategy is also scored as "<name>:no_rules": the same ranking without RULE_FILES (README,
AGENTS.md, package.json...), which planning_context always ranks first regardless of the request.

Run from PRJ/backend against an isolated pgvector DB (never the service DB):
  docker compose -f ../scripts/knowledge_retrieval/compose.yaml up -d --wait
  uv run --frozen python ../scripts/knowledge_retrieval/evaluate.py \\
      --database-url postgresql://studio:studio@127.0.0.1:54341/studio_knowledge_eval \\
      --repos-root /abs/scratch/repos --graphify /abs/graphify-venv/bin/graphify \\
      --embedding-url http://127.0.0.1:11434 --embedding-model embeddinggemma
  docker compose -f ../scripts/knowledge_retrieval/compose.yaml down
"""

import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "backend"
GOLDEN = HERE / "golden.json"
OUT = HERE.parents[1] / ".research" / "knowledge-retrieval"
OWNER = "knowledge-eval"
METRICS = ("recall@5", "recall@10", "mrr")


# ---------- metrics (pure) ----------

def recall_at(ranked, expected, k):
    return len(set(ranked[:k]) & set(expected)) / len(expected)


def reciprocal_rank(ranked, expected):
    for rank, path in enumerate(ranked, 1):
        if path in expected:
            return 1 / rank
    return 0.0


def score(ranked, expected):
    ranked = list(dict.fromkeys(ranked))
    return {"recall@5": recall_at(ranked, expected, 5), "recall@10": recall_at(ranked, expected, 10),
            "mrr": reciprocal_rank(ranked, expected), "ranked": ranked[:10]}


def without_rule_files(ranked, rule_files):
    """planning_context always puts each rule file (README, AGENTS.md, package.json...) first; drop them."""
    return [path for path in ranked if path.rsplit("/", 1)[-1].casefold() not in rule_files]


def summarize(cases):
    """Mean metrics per strategy for all cases, needs_graph true/false and each repository."""
    subsets = {"all": cases, "needs_graph": [c for c in cases if c["needs_graph"]],
               "no_graph": [c for c in cases if not c["needs_graph"]]}
    for repo in dict.fromkeys(c["repo"] for c in cases):
        subsets["repo:" + repo] = [c for c in cases if c["repo"] == repo]
    strategies = list(dict.fromkeys(name for c in cases for name in c["strategies"]))
    summary = {}
    for name in strategies:
        summary[name] = {}
        for subset, rows in subsets.items():
            rows = [c["strategies"][name] for c in rows if name in c["strategies"]]
            if rows:
                summary[name][subset] = {"n": len(rows), **{m: round(sum(r[m] for r in rows) / len(rows), 4)
                                                            for m in METRICS}}
    return summary


def markdown(summary):
    lines = ["| 전략 | 범위 | n | recall@5 | recall@10 | MRR |", "| --- | --- | --- | --- | --- | --- |"]
    for name, subsets in summary.items():
        for subset, row in subsets.items():
            lines.append(f"| {name} | {subset} | {row['n']} | {row['recall@5']:.3f} | {row['recall@10']:.3f} | {row['mrr']:.3f} |")
    return "\n".join(lines)


def validate_golden(golden):
    errors = []
    repos = {repo["id"] for repo in golden["repos"]}
    for repo in golden["repos"]:
        if len(repo.get("commit", "")) != 40:
            errors.append(f"{repo['id']}: commit must be a full SHA")
    seen = set()
    for case in golden["cases"]:
        if case["id"] in seen:
            errors.append(f"{case['id']}: duplicate id")
        seen.add(case["id"])
        if case["repo"] not in repos:
            errors.append(f"{case['id']}: unknown repo")
        if not case["request"].strip() or not case["expected_paths"]:
            errors.append(f"{case['id']}: request and expected_paths are required")
        if len(set(case["expected_paths"])) != len(case["expected_paths"]):
            errors.append(f"{case['id']}: duplicate expected path")
        if not isinstance(case["needs_graph"], bool):
            errors.append(f"{case['id']}: needs_graph must be a boolean")
    return errors


# ---------- strategies (product code, unchanged) ----------

def keyword(ctx, request):
    from app.config import settings
    from app.repositories import planning_context
    settings().source_hybrid_retrieval = False
    return [item["path"] for item in planning_context(ctx["source"], ctx["snapshot"], request)["evidence"]]


def keyword_graph(ctx, request):
    from app.config import settings
    from app.repositories import planning_context
    settings().source_hybrid_retrieval = False
    return [item["path"] for item in planning_context(ctx["source"], ctx["snapshot"], request, ctx["c"])["evidence"]]


def vector_graph(ctx, request):
    from app import source_knowledge
    _, related = source_knowledge.search(ctx["c"], ctx["snapshot"]["id"], request)
    return related


def hybrid_variant(fuse_keyword, demote_tests):
    def strategy(ctx, request):
        from app import repositories
        from app.config import settings
        settings().source_hybrid_retrieval = True
        repositories.FUSE_KEYWORD, repositories.DEMOTE_TESTS = fuse_keyword, demote_tests
        return hybrid(ctx, request)
    return strategy


def hybrid(ctx, request):
    from app.repositories import planning_context
    context = planning_context(ctx["source"], ctx["snapshot"], request, ctx["c"])
    if context["retrieval"] != "hybrid":  # a silent fallback would understate the strategy
        raise RuntimeError("retrieval fell back to " + context["retrieval"])
    return [item["path"] for item in context["evidence"]]


STRATEGIES = {
    "keyword": keyword, "keyword_graph": keyword_graph, "vector_graph": vector_graph,
    # knowledge-v4 graph (clusters + MyBatis statement / JSP view links); variants of planning_context's fusion
    "hybrid": hybrid_variant(fuse_keyword=True, demote_tests=False),
    "hybrid_tests": hybrid_variant(fuse_keyword=True, demote_tests=True),
    "hybrid_tests_nokw": hybrid_variant(fuse_keyword=False, demote_tests=True),
}
# Strategies that read the clustered knowledge-v4 snapshot (analysed with SOURCE_HYBRID_RETRIEVAL on).
HYBRID = {"hybrid", "hybrid_tests", "hybrid_tests_nokw"}


# ---------- isolated setup ----------

def configure(args):
    url = urlsplit(args.database_url)
    if url.hostname not in {"127.0.0.1", "localhost"} or url.path != "/studio_knowledge_eval":
        raise SystemExit("Use the isolated loopback studio_knowledge_eval database (see compose.yaml).")
    os.environ.update(
        APP_ENV="local", AUTH_MODE="mock", AI_MODE="mock", DATABASE_URL=args.database_url,
        LOCAL_REPOSITORY_ROOT=str(args.repos_root), SOURCE_GRAPHIFY_BINARY=str(args.graphify),
        SOURCE_EMBEDDING_URL=args.embedding_url, SOURCE_EMBEDDING_MODEL=args.embedding_model,
    )
    # Settings reads ../.env relative to the working directory; keep the service .env out.
    os.chdir(HERE)
    sys.path.insert(0, str(BACKEND))


def checkout(repo, root):
    target = root / repo["id"]
    if not target.exists():
        url = repo["url"]
        if url == "self":
            url = subprocess.run(["git", "-C", str(HERE), "rev-parse", "--show-toplevel"],
                                 check=True, capture_output=True, text=True).stdout.strip()
        subprocess.run(["git", "clone", "-q", "--no-checkout", url, str(target)], check=True)
    if subprocess.run(["git", "-C", str(target), "cat-file", "-e", repo["commit"] + "^{commit}"]).returncode:
        subprocess.run(["git", "-C", str(target), "fetch", "-q", "origin", repo["commit"]], check=True)


def analyzed(repo, hybrid=False):
    """Register the repo as a local source and run the product analysis once per commit and version."""
    from app import repositories
    from app.config import settings
    from app.db import connect
    settings().source_hybrid_retrieval = hybrid
    with connect() as c:
        c.execute(
            "INSERT INTO studio_sources(id,owner_id,name,description,kind,repository,ref,analysis_paths) "
            "VALUES (gen_random_uuid(),%s,%s,'','local',%s,'HEAD',%s) "
            "ON CONFLICT (owner_id,kind,repository,ref) DO NOTHING",
            (OWNER, repo["id"], repo["id"], repo["analysis_paths"]),
        )
        source = c.execute("SELECT * FROM studio_sources WHERE owner_id=%s AND repository=%s",
                           (OWNER, repo["id"])).fetchone()
        snapshot = repositories.schedule(c, source, repo["commit"], False)
    if snapshot["status"] in {"queued", "running"}:
        repositories.process_analysis(snapshot["id"])
    with connect() as c:
        snapshot = c.execute("SELECT * FROM studio_code_snapshots WHERE id=%s", (snapshot["id"],)).fetchone()
    return source, snapshot


def run(args):
    configure(args)
    from app import source_knowledge
    from app.db import connect, initialize
    from app.repositories import RULE_FILES

    golden = json.loads(GOLDEN.read_text())
    errors = validate_golden(golden)
    if errors:
        raise SystemExit("\n".join(errors))
    names = args.strategies.split(",") if args.strategies else list(STRATEGIES)
    initialize()
    with connect() as c:
        c.autocommit = True
        c.execute((BACKEND / "optional/source_knowledge.sql").read_text())

    environment, contexts = {}, {}
    variants = sorted({name in HYBRID for name in names})
    for repo, hybrid_snapshot in ((repo, h) for repo in golden["repos"] for h in variants):
        checkout(repo, args.repos_root)
        source, snapshot = analyzed(repo, hybrid_snapshot)
        analysis = snapshot["analysis"] or {}
        key = repo["id"] + (":hybrid" if hybrid_snapshot else "")
        environment[key] = {
            "commit": repo["commit"], "status": snapshot["status"], "error": snapshot["error"],
            "analysis_version": snapshot["analysis_version"], "files_analyzed": len(analysis.get("manifest", [])),
            "excluded": analysis.get("excluded"), "knowledge_status": analysis.get("knowledge_status"),
            "knowledge_failure_stage": analysis.get("knowledge_failure_stage"),
            "knowledge_history_count": analysis.get("knowledge_history_count"),
        }
        contexts[key] = {"source": source, "snapshot": snapshot,
                                "manifest": {e["path"] for e in analysis.get("manifest", [])}}

    results = []
    with connect() as c:
        for case in golden["cases"]:
            base = contexts[case["repo"]] if case["repo"] in contexts else contexts[case["repo"] + ":hybrid"]
            row = {"id": case["id"], "repo": case["repo"], "needs_graph": case["needs_graph"],
                   "expected_paths": case["expected_paths"],
                   "unanalyzed": [p for p in case["expected_paths"] if p not in base["manifest"]],
                   "strategies": {}, "errors": {}}
            for name in names:
                ctx = {**contexts[case["repo"] + (":hybrid" if name in HYBRID else "")], "c": c}
                try:
                    ranked = STRATEGIES[name](ctx, case["request"]) if ctx["snapshot"]["status"] == "ready" else []
                except Exception as error:  # record and score as an empty ranking
                    c.rollback()
                    row["errors"][name] = type(error).__name__ + ": " + str(error)[:200]
                    ranked = []
                row["strategies"][name] = score(ranked, case["expected_paths"])
                row["strategies"][name + ":no_rules"] = score(without_rule_files(ranked, RULE_FILES),
                                                              case["expected_paths"])
            results.append(row)

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "graph_version": source_knowledge.GRAPHIFY_VERSION, "embedding_model": args.embedding_model,
        "strategies": names, "repos": environment, "cases": results, "summary": summarize(results),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"result-{report['generated_at'].replace(':', '')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(environment, ensure_ascii=False, indent=2))
    print(markdown(report["summary"]))
    print("result:", path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--repos-root", type=lambda p: Path(p).resolve(), required=True,
                        help="scratch directory for the pinned clones (not inside this repository)")
    parser.add_argument("--graphify", type=lambda p: Path(p).absolute(), required=True)
    parser.add_argument("--embedding-url", default="http://127.0.0.1:11434")
    parser.add_argument("--embedding-model", default="embeddinggemma")
    parser.add_argument("--strategies", default="", help="comma separated; default all")
    parser.add_argument("--out", type=Path, default=OUT)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
