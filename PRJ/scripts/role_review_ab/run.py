"""A/B/C live replay of role-review prompts. Eval only: no DB, no service. Usage: run.py OUT_DIR [--dry]"""
import copy, json, sys, threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from app.role_reviews import AgentResult, ROLES, evidence_items, validate_evidence
from app.generation import structured_completion, ModelError

HERE = Path(__file__).resolve().parent
PRJ = HERE.parents[1]
P = PRJ / "prompts"
CAP_USD = 2.0
REPEATS = 2
ARMS = next((a.split("=",1)[1].split(",") for a in sys.argv if a.startswith("--arms=")), ["base", "p13", "all"])

def role_file(arm, role):
    if arm == "all" and role == "security":
        return HERE / "variants/all/review.security.md"
    return P / ("review.security.v2.md" if role == "security" else f"review.{role}.v1.md")

def common(arm):
    return P / "review.v2.md" if arm == "base" else HERE / f"variants/{arm}/review.common.md"

def system(arm, role):
    return "\n\n".join(p.read_text(encoding="utf-8") for p in (common(arm), role_file(arm, role)))

def snapshots():
    snaps = {
        "example": json.loads((PRJ / "docs/spec/example-snapshot.json").read_text()),
        "simulation": json.loads((PRJ / "frontend/tests/simulation-fixture.json").read_text()),
    }
    thin = json.loads((PRJ / "scripts/knowledge_retrieval/api_spec_cases_realworld.json").read_text())["cases"][0]["plan"]
    thin.setdefault("screens", [])
    snaps["thin"] = thin
    return snaps

def main():
    out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
    snaps = snapshots()
    items = {k: evidence_items(v) for k, v in snaps.items()}
    if "--dry" in sys.argv:
        for k in snaps: print(k, len(items[k]), "items")
        for arm in ("base", "p13", "all"): print(arm, len(system(arm, "security")))
        return
    jobs = [(arm, s, role, r) for r in range(REPEATS) for s in snaps for role in ROLES for arm in ARMS]
    lock = threading.Lock(); spent = [0.0]; stop = [False]
    def one(job):
        arm, s, role, r = job
        path = out / f"{arm}__{s}__{role}__{r}.json"
        if path.exists(): return
        with lock:
            if stop[0]: return
        rec = {"arm": arm, "snapshot": s, "role": role, "repeat": r}
        try:
            result, usage = structured_completion("review_" + role, {"snapshot": snaps[s], "evidence_items": items[s]}, {}, system(arm, role), AgentResult, f"ab.{arm}", max_tokens=7000)
            rec["raw_findings"] = copy.deepcopy(result["findings"])
            rec["removed"] = validate_evidence(result, items[s])
            rec["result"] = result
        except ModelError as e:
            usage = getattr(e, "usage", None) or {}
            rec["error"] = str(e)
        t = usage.get("tokens", {}) if usage else {}
        cost = t.get("input_tokens", 0) / 1e6 * 0.10 + t.get("output_tokens", 0) / 1e6 * 0.50
        rec["usage"] = usage; rec["cost_usd"] = cost
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        with lock:
            spent[0] += cost
            if spent[0] > CAP_USD: stop[0] = True
            print(f"{arm} {s} {role} r{r} {'ERR' if 'error' in rec else 'ok'} total=${spent[0]:.4f}", flush=True)
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, jobs))
    print("DONE spent", round(spent[0], 4), "stopped" if stop[0] else "")

main()
