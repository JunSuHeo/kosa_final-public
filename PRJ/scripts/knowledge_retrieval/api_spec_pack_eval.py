"""Route verification with and without the API spec evidence pack (api_spec_cases.json).

For each pinned plan the base evidence comes from the product planning_context and the pack from
api_spec_evidence.build on the same analysed snapshot. Each condition calls the product generate_api_spec
with the live model, then the product format/evidence checks and route verifier. Live model calls cost money:
the number of calls is cases x conditions x --repeats and is printed before any call.

Run from PRJ/backend against an isolated pgvector DB (never the service DB):
  KNOWLEDGE_EVAL_DB_PORT=54351 docker compose -p studio-apispec-pack-eval \\
      -f ../scripts/knowledge_retrieval/compose.yaml up -d --wait
  uv run --frozen python ../scripts/knowledge_retrieval/api_spec_pack_eval.py \\
      --database-url postgresql://studio:studio@127.0.0.1:54351/studio_knowledge_eval \\
      --repos-root /abs/scratch/repos --graphify /abs/graphify-venv/bin/graphify \\
      --llm-env /abs/path/to/.env --repeats 2        # add --dry-run to stop before model calls
The --llm-env file supplies only LLM_PROVIDER, model names and the provider key; nothing from it is printed.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import evaluate  # noqa: E402  (checkout, analyzed, BACKEND)

CASES = HERE / "api_spec_cases_realworld.json"  # api_spec_cases.json is the jpetstore set (no confirmable routes)
OUT = HERE.parents[1] / ".research" / "knowledge-retrieval"
LLM_KEYS = ("LLM_PROVIDER", "LLM_MODEL", "OPENROUTER_MODEL", "OPENAI_MODEL",
            "OPENROUTER_API_KEY", "OPENAI_API_KEY", "LLM_API_KEY")


def configure(args):
    url = urlsplit(args.database_url)
    if url.hostname not in {"127.0.0.1", "localhost"} or url.path != "/studio_knowledge_eval":
        raise SystemExit("Use the isolated loopback studio_knowledge_eval database (see compose.yaml).")
    llm = {}
    if not args.dry_run:
        for line in args.llm_env.read_text().splitlines():
            key, sep, value = line.partition("=")
            if sep and key.strip() in LLM_KEYS and value.strip():
                llm[key.strip()] = value.strip()
    os.environ.update(
        APP_ENV="local", AUTH_MODE="mock", AI_MODE="mock" if args.dry_run else "live",
        DATABASE_URL=args.database_url, LOCAL_REPOSITORY_ROOT=str(args.repos_root),
        SOURCE_GRAPHIFY_BINARY=str(args.graphify), SOURCE_EMBEDDING_URL=args.embedding_url,
        SOURCE_EMBEDDING_MODEL=args.embedding_model, **llm,
    )
    os.chdir(HERE)  # Settings reads ../.env relative to the working directory; keep the service .env out.
    sys.path.insert(0, str(evaluate.BACKEND))


def unverifiable(cases, routes):
    """Expected routes the product route verifier cannot confirm in this snapshot (method, path)."""
    from app.route_verification import normalize_path
    declared = {(method, normalize_path(route.path)) for route in routes for method in (route.methods or [None])}
    return sorted({(method, path) for case in cases for method, path in case["expected_routes"]
                   if (method, normalize_path(path)) not in declared and (None, normalize_path(path)) not in declared})


def route_key(method, path):
    """Compare routes as the product verifier does: path variables match whatever their names ({id}, {slug})."""
    from app.route_verification import normalize_path
    return method, normalize_path(path)


def prepare(cases, source, snapshot):
    """Base evidence and pack per case as in the product: each embedding runs with no connection open."""
    from app import api_spec_evidence
    from app.db import connect
    from app.repositories import planning_context, planning_vector
    plans, packs = {}, {}
    for case in cases:
        plan = dict(case["plan"], implementation=None)
        vector = planning_vector(snapshot["id"], case["request"])
        with connect() as c:
            plan["source_context"] = planning_context(source, snapshot, case["request"], c, vector)
        plans[case["id"]] = plan
        packs[case["id"]] = api_spec_evidence.build(connect, snapshot, plan)
    return plans, packs


def summarize(runs, cases):
    """Route pass rate = confirmed / reuse+modify endpoints; expected recall = expected routes confirmed."""
    expected = {case["id"]: {route_key(*route) for route in case["expected_routes"]} for case in cases}
    summary = {}
    for condition in dict.fromkeys(run["condition"] for run in runs):
        rows = [run for run in runs if run["condition"] == condition]
        checked = [e for run in rows for e in run["endpoints"] if e["action"] != "create"]
        found = sum(len(expected[run["case"]] & {route_key(*e["route"]) for e in run["endpoints"]
                                                 if e["action"] != "create" and e["status"] == "confirmed"})
                    for run in rows)
        total = sum(len(expected[run["case"]]) for run in rows)
        summary[condition] = {
            "runs": len(rows), "failed_runs": sum(run["error"] is not None for run in rows),
            "reuse_modify": len(checked), "confirmed": sum(e["status"] == "confirmed" for e in checked),
            "pass_rate": round(sum(e["status"] == "confirmed" for e in checked) / len(checked), 4) if checked else 0.0,
            "expected_found": found, "expected_total": total, "expected_recall": round(found / total, 4),
            "create": sum(e["action"] == "create" for run in rows for e in run["endpoints"]),
            "reasons": {r: sum(e["reason"] == r for e in checked) for r in sorted({e["reason"] for e in checked} - {None})},
            "decisions": {d: sum(run["decision"] == d for run in rows) for d in ("changes", "none", "undetermined", None)},
            "tokens": {k: sum((run["usage"] or {}).get("tokens", {}).get(k, 0) or 0 for run in rows)
                       for k in ("input_tokens", "output_tokens", "total_tokens")},
        }
    return summary


def run(args):
    configure(args)
    from app import api_spec_evidence, api_specs
    from app.api_spec_schema import ApiSpec, ApiSpecError, validate_api_spec
    from app.config import settings
    from app.db import connect, initialize
    from app import source_knowledge
    from app.route_verification import EXTRACTORS

    data = json.loads(args.cases.read_text())
    if isinstance(data["repo"], dict):  # pinned repository described in the cases file
        repo = data["repo"]
    else:
        repo = next(item for item in json.loads(evaluate.GOLDEN.read_text())["repos"] if item["id"] == data["repo"])
    initialize()
    with connect() as c:
        c.autocommit = True
        c.execute((evaluate.BACKEND / "optional/source_knowledge.sql").read_text())
    evaluate.checkout(repo, args.repos_root)
    # Product default: hybrid planning evidence on a knowledge-v4 snapshot.
    source, snapshot = evaluate.analyzed(repo, hybrid=True)
    analysis = snapshot["analysis"]
    if snapshot["status"] != "ready" or analysis.get("knowledge_status") != "ready":
        raise SystemExit(f"analysis not ready: {snapshot['status']} {analysis and analysis.get('knowledge_status')}")

    # Preflight: a route the verifier can never confirm makes the pass rate 0 in every condition.
    routes = [route for extract in EXTRACTORS for route in extract(analysis["files"])]
    missing = unverifiable(data["cases"], routes)
    print(json.dumps({"verifiable_routes": len(routes), "unverifiable_expected": missing}, ensure_ascii=False))
    if missing and not args.dry_run:
        raise SystemExit("Expected routes are not confirmable by route_verification; no model calls were made.")

    with connect() as c:  # a reused index must match this run's embedding model and Graphify version
        index_model = evaluate.index_options(c, snapshot, args.embedding_model, source_knowledge.GRAPHIFY_VERSION)
    plans, packs = prepare(data["cases"], source, snapshot)
    conditions = {"baseline": lambda case: plans[case],
                  "pack": lambda case: {**plans[case], "source_context": api_spec_evidence.merge(
                      plans[case]["source_context"], packs[case])}}
    jobs = [(case["id"], name, repeat) for case in data["cases"] for name in conditions for repeat in range(args.repeats)]
    s = settings()
    pins = {"provider": s.llm_provider, "model": s.model, "ai_mode": s.ai_mode,
            "prompt_version": api_specs.API_SPEC_PROMPT_VERSION}
    print(json.dumps({"model_calls": 0 if args.dry_run else len(jobs), "provider": s.llm_provider, "model": s.model,
                      "cases": len(data["cases"]), "repeats": args.repeats}, ensure_ascii=False))

    def one(job):
        case, name, repeat = job
        basis = conditions[name](case)
        record = {"case": case, "condition": name, "repeat": repeat, "error": None, "decision": None,
                  "endpoints": [], "usage": None}
        cited = {item["id"]: item["path"] for item in basis["source_context"]["evidence"]}
        try:
            output, record["usage"] = api_specs.generate_api_spec(pins, basis)
            spec = ApiSpec.model_validate(output).model_dump()
            record["decision"] = spec["decision"]
            removed = validate_api_spec(spec, basis)
            checks = api_specs._verified(spec, basis["source_context"], analysis["files"], removed)["verification"]["endpoints"]
            record["removed_evidence"] = {reason: {name: len(ids) for name, ids in names.items()}  # counts only, as in the API
                                          for reason, names in removed.items() if names}
            record["endpoints"] = [{
                "action": e["action"], "route": [e["method"], e["path"]] if e["action"] != "modify"
                else [e["current"]["method"], e["current"]["path"]],
                "status": checks.get(e["id"], {}).get("status"), "reason": checks.get(e["id"], {}).get("reason"),
                "cited_pack": sum(item["evidence_id"] in {x["id"] for x in packs[case]["evidence"]} for item in e["evidence"]),
                "cited_paths": sorted({cited[item["evidence_id"]] for item in e["evidence"] if item["evidence_id"] in cited}),
            } for e in spec["endpoints"]]
        except Exception as error:  # recorded as a failed run: type only, never model text or code
            record["error"] = type(error).__name__
            if isinstance(error, ApiSpecError):  # fixed server messages naming the endpoint id, never code
                record["error_detail"] = str(error)[:200]
            usage = getattr(error, "usage", None)
            record["usage"] = usage if usage is not None else record["usage"]
        return record

    runs = []
    if not args.dry_run:
        with ThreadPoolExecutor(args.workers) as pool:
            runs = list(pool.map(one, jobs))
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": {"id": repo["id"], "commit": repo["commit"], "analysis_version": snapshot["analysis_version"],
                 "files_analyzed": len(analysis["manifest"]), "index_embedding_model": index_model},
        "model": {"provider": s.llm_provider, "model": s.model, "prompt_version": pins["prompt_version"]},
        "repeats": args.repeats,
        "inputs": {case: {"base": len(plans[case]["source_context"]["evidence"]),
                          "analysis_version": snapshot["analysis_version"], "verifiable_routes": len(routes),
                          "base_paths": sorted({e["path"] for e in plans[case]["source_context"]["evidence"]}),
                          "base_retrieval": plans[case]["source_context"]["retrieval"],
                          "pack": len(packs[case]["evidence"]), "pack_retrieval": packs[case]["retrieval"],
                          "pack_bytes": sum(len(json.dumps(e, ensure_ascii=False).encode()) + 2
                                            for e in packs[case]["evidence"]),
                          "pack_paths": sorted({e["path"] for e in packs[case]["evidence"]})} for case in plans},
        "runs": [{k: v for k, v in run.items() if k != "usage"} | {"tokens": (run["usage"] or {}).get("tokens")}
                 for run in runs],
        "summary": summarize(runs, data["cases"]) if runs else None,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"api-spec-pack-{report['generated_at'].replace(':', '')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"inputs": report["inputs"], "summary": report["summary"]}, ensure_ascii=False, indent=2))
    print("result:", path)


def parse_args(argv=None):
    # run() changes the working directory, so every path argument is resolved against the caller's cwd here.
    absolute = lambda p: Path(p).resolve()  # noqa: E731
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--repos-root", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--graphify", type=lambda p: Path(p).absolute(), required=True)
    parser.add_argument("--embedding-url", default="http://127.0.0.1:11434")
    parser.add_argument("--embedding-model", default="embeddinggemma")
    parser.add_argument("--llm-env", type=absolute)
    parser.add_argument("--cases", type=absolute, default=CASES)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--dry-run", action="store_true", help="build base evidence and packs only; no model calls")
    parser.add_argument("--out", type=absolute, default=OUT)
    args = parser.parse_args(argv)
    if not args.dry_run and not args.llm_env:
        parser.error("--llm-env is required unless --dry-run")
    return args


def main():
    run(parse_args())


if __name__ == "__main__":
    main()
