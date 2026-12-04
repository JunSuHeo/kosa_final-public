"""Implementation plan and role review results with and without the stage evidence packs
(IMPLEMENTATION_EVIDENCE_PACK, REVIEW_EVIDENCE_PACK).

Cases: the realworld plans of api_spec_cases_realworld.json and the expected files of stage_pack_cases_realworld.json,
both fixed before any model call. Base evidence comes from the product planning_context and the packs from
stage_evidence on the same analysed snapshot. Each condition gets the same base evidence and the same pack.

Implementation: cases x 2 conditions x --repeats calls of the product generate("implementation") (studio.v1 with the
source prompt). Primary metric: expected-file recall of the tasks' existing_targets. Secondary: target precision,
runs with blocking source_issues, tasks citing pack excerpts, tokens.
Role review: cases x 2 conditions x --roles calls of the product run_agent, after the implementation calls, on the plan
with the baseline repeat-0 implementation (it cites base excerpts only, so it is valid in both conditions).
Primary metric: findings with at least one valid code excerpt citation / findings. Secondary: role outputs the product
validate_evidence left untouched (valid_output_rate, the pre-registered definition) and outputs completed without an
error (completed_output_rate; validate_evidence now removes unbacked evidence instead of failing), removed and valid
evidence entries, findings citing the review pack, tokens.
--review-only runs only the baseline repeat-0 implementation call per case (the review target) and the role reviews.
Model calls cost money: their number is printed before any call; --dry-run builds the packs and stops.

Run from PRJ/backend against an isolated pgvector DB (never the service DB), as api_spec_pack_eval.py:
  uv run --frozen python ../scripts/knowledge_retrieval/stage_pack_eval.py \\
      --database-url postgresql://studio:studio@127.0.0.1:54351/studio_knowledge_eval \\
      --repos-root /abs/scratch/repos --graphify /abs/graphify-venv/bin/graphify \\
      --llm-env /abs/path/to/.env --repeats 2        # add --dry-run to stop before model calls
The --llm-env file supplies only LLM_PROVIDER, model names and the provider key; nothing from it is printed.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import api_spec_pack_eval as pack_eval  # noqa: E402  (configure, OUT)
import evaluate  # noqa: E402  (checkout, analyzed, index_options, BACKEND)

CASES = HERE / "stage_pack_cases_realworld.json"
ROLES = ("developer", "planner", "security", "ux", "qa")
CONDITIONS = ("baseline", "pack")
UNLINKED = "관련 기존 코드를 확인해야 구현 준비가 완료됩니다."  # source_issues: a task without cited code or targets


def target_files(plan):
    """Existing files an implementation plan says it changes ("path#symbol" targets reduced to paths)."""
    return {target.partition("#")[0] for task in plan["tasks"] for target in task["existing_targets"]}


def missing_expected(expected, manifest_paths):
    """Expected files that are not in the analysed snapshot: no plan could ever cite them."""
    return sorted({path for files in expected.values() for path in files} - set(manifest_paths))


def finding_scores(output, items, code_ids, pack_ids):
    """Per role output: evidence entries that match an item (product rule), findings backed by a code excerpt."""
    from app.role_reviews import strings

    def valid(entry):
        item = items.get(entry["target_id"])
        return item is not None and entry["quote"].strip() != "" and any(
            entry["quote"] in s for k, v in item.items() if k != "id" for s in strings(v))

    findings = output["findings"]
    entries = [entry for finding in findings for entry in finding["evidence"]]
    return {"findings": len(findings), "entries": len(entries), "valid_entries": sum(map(valid, entries)),
            "code_findings": sum(any(valid(e) and e["target_id"] in code_ids for e in f["evidence"]) for f in findings),
            "pack_findings": sum(any(valid(e) and e["target_id"] in pack_ids for e in f["evidence"]) for f in findings)}


def tokens(rows):
    return {k: sum((row.get("tokens") or {}).get(k, 0) or 0 for row in rows)
            for k in ("input_tokens", "output_tokens", "total_tokens")}


def ratio(part, whole):
    return round(part / whole, 4) if whole else 0.0


def summarize_implementation(runs, expected):
    summary = {}
    for condition in CONDITIONS:
        rows = [run for run in runs if run["condition"] == condition]
        done = [run for run in rows if run["error"] is None]
        hits = sum(len(set(run["targets"]) & set(expected[run["case"]])) for run in done)
        summary[condition] = {
            "runs": len(rows), "failed_runs": len(rows) - len(done),
            "expected_hits": hits, "expected_total": sum(len(expected[run["case"]]) for run in rows),
            "expected_recall": ratio(hits, sum(len(expected[run["case"]]) for run in rows)),
            "targets": sum(len(run["targets"]) for run in done),
            "target_precision": ratio(hits, sum(len(run["targets"]) for run in done)),
            "runs_with_blocking": sum(bool(run["blocking"]) for run in done),
            "blocking": sum(len(run["blocking"]) for run in done),
            "unlinked_tasks": sum(run["unlinked_tasks"] for run in done),
            "tasks_citing_pack": sum(run["tasks_citing_pack"] for run in done),
            "tokens": tokens(rows),
        }
    return summary


def summarize_review(runs):
    from app.api_spec_schema import REMOVAL_REASONS

    summary = {}
    for condition in CONDITIONS:
        rows = [run for run in runs if run["condition"] == condition]
        done = [run for run in rows if run["error"] is None]
        total = lambda key: sum(run["scores"][key] for run in done)  # noqa: E731
        removed = {reason: sum(run["removed"][reason] for run in done) for reason in REMOVAL_REASONS}
        summary[condition] = {
            "runs": len(rows), "failed_runs": len(rows) - len(done),
            "valid_outputs": sum(run["valid"] for run in done),
            "valid_output_rate": ratio(sum(run["valid"] for run in done), len(rows)),
            "completed_output_rate": ratio(len(done), len(rows)),
            "findings": total("findings"), "entries": total("entries"), "valid_entries": total("valid_entries"),
            "valid_entry_rate": ratio(total("valid_entries"), total("entries")),
            "removed_entries": removed, "removed_entry_rate": ratio(sum(removed.values()), total("entries")),
            "code_findings": total("code_findings"), "code_finding_rate": ratio(total("code_findings"), total("findings")),
            "pack_findings": total("pack_findings"),
            "tokens": tokens(rows),
        }
    return summary


def run(args):
    pack_eval.configure(args)
    from app import role_reviews, source_knowledge, stage_evidence
    from app.api_spec_schema import REMOVAL_REASONS
    from app.config import settings
    from app.db import connect, initialize
    from app.generation import generate
    from app.repositories import planning_context, planning_vector
    from app.schema import empty_snapshot
    from app.source_review import source_issues
    from app.source_api import CONSENT_SCOPE

    stage = json.loads(args.cases.read_text())
    data = json.loads((args.cases.parent / stage["cases_file"]).read_text())
    repo, expected = data["repo"], stage["expected_files"]
    cases = [case for case in data["cases"] if case["id"] in expected]
    initialize()
    with connect() as c:
        c.autocommit = True
        c.execute((evaluate.BACKEND / "optional/source_knowledge.sql").read_text())
    evaluate.checkout(repo, args.repos_root)
    source, snapshot = evaluate.analyzed(repo, hybrid=True)
    analysis = snapshot["analysis"]
    if snapshot["status"] != "ready" or analysis.get("knowledge_status") != "ready":
        raise SystemExit(f"analysis not ready: {snapshot['status']} {analysis and analysis.get('knowledge_status')}")
    missing = missing_expected(expected, [entry["path"] for entry in analysis["manifest"]])
    print(json.dumps({"expected_files": sum(map(len, expected.values())), "missing_expected": missing}))
    if missing and not args.dry_run:
        raise SystemExit("Expected files are not in the analysed snapshot; no model calls were made.")
    with connect() as c:
        index_model = evaluate.index_options(c, snapshot, args.embedding_model, source_knowledge.GRAPHIFY_VERSION)

    plans, impl_packs = {}, {}
    for case in cases:  # every embedding runs with no connection open, as in the product
        plan = dict(case["plan"])
        vector = planning_vector(snapshot["id"], case["request"])
        with connect() as c:
            plan["source_context"] = planning_context(source, snapshot, case["request"], c, vector)
        plans[case["id"]] = plan
        draft = {key: plan[key] for key in ("requirements", "features", "flow")}
        impl_packs[case["id"]] = stage_evidence.implementation_pack(connect, snapshot, draft, plan["source_context"])

    s = settings()
    pins = {"provider": s.llm_provider, "model": s.model, "ai_mode": s.ai_mode, "prompt_version": "studio.v1"}
    roles = args.roles
    impl_jobs = [(case["id"], condition, repeat) for case in cases for condition in CONDITIONS
                 for repeat in range(args.repeats)
                 if not args.review_only or (condition, repeat) == ("baseline", 0)]
    calls = {"implementation": len(impl_jobs), "review": len(cases) * len(CONDITIONS) * len(roles)}
    print(json.dumps({"model_calls": 0 if args.dry_run else calls, "provider": s.llm_provider, "model": s.model,
                      "cases": len(cases), "repeats": args.repeats, "roles": list(roles),
                      "review_only": args.review_only}, ensure_ascii=False))

    requests = {case["id"]: case["request"] for case in cases}

    def implement(job):
        case, condition, repeat = job
        plan, pack = plans[case], impl_packs[case] if condition == "pack" else None
        basis = plan["source_context"]
        # The worker's context for a direct generate job on revision 0 (empty snapshot plus the fixed basis).
        context = {"idea": requests[case], "request": requests[case],
                   "answers": {}, "snapshot": empty_snapshot(plan["prd"]["title"]), "target_id": None,
                   "conversation_brief": None, "history": [], "planning_intent": "improve", "design_profile": None,
                   "source_context": stage_evidence.merge(basis, pack),
                   "generated": {"prd": plan["prd"], "features": {"requirements": plan["requirements"],
                                                                  "features": plan["features"]},
                                 "flow": plan["flow"], "wireframes": {"screens": plan["screens"]}}}
        record = {"case": case, "condition": condition, "repeat": repeat, "error": None, "targets": [],
                  "blocking": [], "unlinked_tasks": 0, "tasks_citing_pack": 0, "tokens": None, "implementation": None}
        try:
            output, usage = generate("implementation", context, pins)
            record["tokens"] = (usage or {}).get("tokens")
            candidate = {**plan, "implementation": output, **({"implementation_evidence": pack} if pack else {})}
            pack_ids = {item["id"] for item in (pack or {"evidence": []})["evidence"]}
            issues = source_issues({"source_context": basis}, candidate)
            record.update(
                implementation=output, targets=sorted(target_files(output)),
                # Fixed server messages and IDs only, never model text or code.
                blocking=sorted({issue["message"] for issue in issues if issue["severity"] == "blocking"}),
                unlinked_tasks=sum(issue["message"] == UNLINKED for issue in issues),
                tasks_citing_pack=sum(bool(set(task["evidence_ids"]) & pack_ids) for task in output["tasks"]))
        except Exception as error:  # a failed run: type only
            record["error"] = type(error).__name__
            record["tokens"] = (getattr(error, "usage", None) or {}).get("tokens")
        return record

    impl_runs = []
    if not args.dry_run:
        with ThreadPoolExecutor(args.workers) as pool:
            impl_runs = list(pool.map(implement, impl_jobs))

    # Review target: the plan with the baseline repeat-0 implementation (none in a dry run or when that run failed).
    reviewed, review_packs = {}, {}
    for case in cases:
        first = next((run for run in impl_runs if run["case"] == case["id"] and run["condition"] == "baseline"
                      and run["repeat"] == 0 and run["error"] is None), None)
        target = dict(plans[case["id"]])
        if first:
            target["implementation"] = first["implementation"]
        reviewed[case["id"]] = target
        review_packs[case["id"]] = stage_evidence.review_pack(connect, snapshot, target, CONSENT_SCOPE)

    def review(job):
        case, condition, role = job
        target, pack = reviewed[case], review_packs[case] if condition == "pack" else None
        report = {**{k: pins[k] for k in ("provider", "model", "ai_mode")}, "snapshot": target, "evidence_pack": pack,
                  "consent_scope": CONSENT_SCOPE}
        record = {"case": case, "condition": condition, "role": role, "error": None, "valid": False,
                  "removed": None, "scores": None, "tokens": None}
        try:
            output, usage = role_reviews.run_agent(role, report)
            record["tokens"] = (usage or {}).get("tokens")
            output = role_reviews.AgentResult.model_validate(output).model_dump()
            items = role_reviews.evidence_items(target, pack, CONSENT_SCOPE)
            code_ids = {item["id"] for item in stage_evidence.merge(target["source_context"], pack)["evidence"]}
            record["scores"] = finding_scores(output, items, code_ids, {item["id"] for item in (pack or {"evidence": []})["evidence"]})
            removed = role_reviews.validate_evidence(output, items)
            record["valid"] = not removed
            record["removed"] = {reason: sum(r["reason"] == reason for r in removed) for reason in REMOVAL_REASONS}
        except Exception as error:
            record["error"] = type(error).__name__
            record["tokens"] = (getattr(error, "usage", None) or {}).get("tokens")
        return record

    review_runs = []
    if not args.dry_run:
        with ThreadPoolExecutor(args.workers) as pool:
            review_runs = list(pool.map(review, [(case["id"], condition, role) for case in cases
                                                 for condition in CONDITIONS for role in roles]))

    def pack_info(pack):
        return {"items": len(pack["evidence"]), "retrieval": pack["retrieval"],
                "bytes": sum(len(json.dumps(e, ensure_ascii=False).encode()) + 2 for e in pack["evidence"]),
                "paths": sorted({e["path"] for e in pack["evidence"]})}

    inputs = {}
    for case in cases:
        base_paths = {e["path"] for e in plans[case["id"]]["source_context"]["evidence"]}
        impl_paths = set(pack_info(impl_packs[case["id"]])["paths"])
        inputs[case["id"]] = {
            "base": len(plans[case["id"]]["source_context"]["evidence"]),
            "base_retrieval": plans[case["id"]]["source_context"]["retrieval"], "base_paths": sorted(base_paths),
            "implementation_pack": pack_info(impl_packs[case["id"]]),
            "review_pack": pack_info(review_packs[case["id"]]),
            "review_target_has_implementation": "implementation" in reviewed[case["id"]],
            # Free coverage check: expected files present in the excerpts each condition sends.
            "expected_in_base": len(set(expected[case["id"]]) & base_paths),
            "expected_in_base_and_pack": len(set(expected[case["id"]]) & (base_paths | impl_paths)),
            "expected": len(expected[case["id"]]),
        }
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "repo": {"id": repo["id"], "commit": repo["commit"], "analysis_version": snapshot["analysis_version"],
                 "files_analyzed": len(analysis["manifest"]), "index_embedding_model": index_model},
        "model": {"provider": s.llm_provider, "model": s.model, "prompt_version": pins["prompt_version"],
                  "review_prompt_version": role_reviews.SOURCE_REVIEW_PROMPT_VERSION},
        "repeats": args.repeats, "roles": list(roles), "review_only": args.review_only, "inputs": inputs,
        "implementation_runs": [{k: v for k, v in run.items() if k != "implementation"} for run in impl_runs],
        "review_runs": review_runs,
        # review-only runs no pack implementation calls, so there is no implementation comparison.
        "summary": {"implementation": None if args.review_only else summarize_implementation(impl_runs, expected),
                    "review": summarize_review(review_runs)} if impl_runs else None,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    path = args.out / f"stage-pack-{report['generated_at'].replace(':', '')}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"inputs": {case: {k: v for k, v in item.items() if k != "base_paths"}
                                 for case, item in inputs.items()}, "summary": report["summary"]},
                     ensure_ascii=False, indent=2))
    print("result:", path)


def parse_args(argv=None):
    # run() changes the working directory, so every path argument is resolved against the caller's cwd here.
    absolute = lambda p: Path(p).resolve()  # noqa: E731
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database-url", required=True)
    parser.add_argument("--repos-root", type=absolute, required=True)
    parser.add_argument("--graphify", type=lambda p: Path(p).absolute(), required=True)
    parser.add_argument("--embedding-url", default="http://127.0.0.1:11434")
    parser.add_argument("--embedding-model", default="embeddinggemma")
    parser.add_argument("--llm-env", type=absolute)
    parser.add_argument("--cases", type=absolute, default=CASES)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--roles", nargs="+", choices=ROLES, default=list(ROLES))
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--review-only", action="store_true",
                        help="implementation only for the review target (baseline repeat 0), then the role reviews")
    parser.add_argument("--dry-run", action="store_true", help="build base evidence and packs only; no model calls")
    parser.add_argument("--out", type=absolute, default=pack_eval.OUT)
    args = parser.parse_args(argv)
    if not args.dry_run and not args.llm_env:
        parser.error("--llm-env is required unless --dry-run")
    return args


def main():
    run(parse_args())


if __name__ == "__main__":
    main()
