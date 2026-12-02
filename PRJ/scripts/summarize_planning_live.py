"""Summarize saved live evidence without making additional model calls."""
import argparse
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path


def cost(usage):
    tokens = usage.get("tokens") or {}
    if "input_tokens" not in tokens or "output_tokens" not in tokens:
        return None
    details = tokens.get("input_tokens_details") or {}
    cached = details.get("cached_tokens", 0)
    writes = details.get("cache_write_tokens", 0)
    ttls = details.get("cache_write_tokens_details") or {}
    write12 = ttls.get("ttl_12h_tokens", 0)
    write30 = ttls.get("ttl_30m_tokens", 0)
    if write12 + write30 != writes:
        return None  # Unknown cache-write tier must not be priced as zero.
    uncached = tokens["input_tokens"] - cached - writes
    if uncached < 0:
        return None
    return (uncached * 2 + cached * .1 + write30 * 2.5 + write12 * 5 + tokens["output_tokens"] * 10) / 1_000_000


def summarize(report):
    result = {"runs": [], "stages": {}, "pricing_source": report["pricing_source"],
              "evaluation_concurrency": report.get("evaluation_concurrency", 1),
              "estimate_note": "Standard list-price estimate includes reported 30m/12h cache writes; not an invoice. Unknown calls excluded, not zero."}
    stages = defaultdict(lambda: {"calls": 0, "failed": 0, "seconds": 0, "input_tokens": 0, "output_tokens": 0, "cached_input_tokens": 0, "cache_write_tokens": 0, "estimated_usd_known_usage": 0, "unknown_usage_calls": 0})
    for run in report["runs"]:
        jobs = list(run["jobs"].values())
        duration = ((max(datetime.fromisoformat(j["updated_at"]) for j in jobs)
                     - min(datetime.fromisoformat(j["created_at"]) for j in jobs)).total_seconds()) if jobs else None
        row = {"case": run["case"], "status": run.get("status", "running"), "seconds": round(duration, 3) if duration is not None else None,
               "checks": run["checks"], "error": run.get("error"), "calls": 0, "unknown_usage_calls": 0, "estimated_usd_known_usage": 0}
        for job in run["jobs"].values():
            # Legacy discussion failures may not persist usage. Do not hide those attempts.
            calls = job.get("usage", [])
            if job["status"] == "failed" and not calls:
                calls = [{"stage": job["stage"], "failed": True}]
            for call in calls:
                stage = stages[call["stage"]]
                stage["calls"] += 1
                stage["failed"] += bool(call.get("failed"))
                stage["seconds"] += call.get("elapsed_seconds", 0)
                tokens = call.get("tokens") or {}
                stage["input_tokens"] += tokens.get("input_tokens", 0)
                stage["output_tokens"] += tokens.get("output_tokens", 0)
                stage["cached_input_tokens"] += tokens.get("input_tokens_details", {}).get("cached_tokens", 0)
                stage["cache_write_tokens"] += tokens.get("input_tokens_details", {}).get("cache_write_tokens", 0)
                estimate = cost(call)
                row["calls"] += 1
                if estimate is None:
                    stage["unknown_usage_calls"] += 1
                    row["unknown_usage_calls"] += 1
                else:
                    stage["estimated_usd_known_usage"] += estimate
                    row["estimated_usd_known_usage"] += estimate
        row["estimated_usd_known_usage"] = round(row["estimated_usd_known_usage"], 6)
        result["runs"].append(row)
    for stage in stages.values():
        stage["seconds"] = round(stage["seconds"], 3)
        stage["estimated_usd_known_usage"] = round(stage["estimated_usd_known_usage"], 6)
    result["stages"] = dict(stages)
    result["estimated_usd_known_usage"] = round(sum(r["estimated_usd_known_usage"] for r in result["runs"]), 6)
    result["calls"] = sum(r["calls"] for r in result["runs"])
    result["unknown_usage_calls"] = sum(r["unknown_usage_calls"] for r in result["runs"])
    reported = [c["tokens"]["cost"] for r in report["runs"] for j in r["jobs"].values()
                for c in j.get("usage", []) if isinstance((c.get("tokens") or {}).get("cost"), (int, float))]
    result["provider_reported_cost_usd"] = round(sum(reported), 6) if reported else None
    result["provider_cost_reported_calls"] = len(reported)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    args = parser.parse_args()
    path = Path(args.report)
    result = summarize(json.loads(path.read_text()))
    path.with_name("summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False, indent=2))
