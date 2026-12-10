import json, sys, re, itertools, collections
from pathlib import Path
out = Path(sys.argv[1])
recs = [json.loads(p.read_text()) for p in sorted(out.glob("*.json"))]
def bigrams(s):
    s = re.sub(r"\[[^\]]*\]|\s", "", s); return {s[i:i+2] for i in range(len(s)-1)}
def jac(a, b):
    a, b = bigrams(a), bigrams(b); return len(a & b) / max(1, len(a | b))
rows = {}
for arm in ("base", "p13", "all", "p12"):
    R = [r for r in recs if r["arm"] == arm and "result" in r]
    F = [(r, f) for r in R for f in r["result"]["findings"]]
    ev_total = sum(len(f["evidence"]) for r in R for f in r["raw_findings"])
    ev_removed = sum(len(r["removed"]) for r in R)
    vt = collections.Counter(f.get("verification_target") for _, f in F)
    sev = collections.Counter(f["severity"] for _, f in F)
    tag = sum(1 for _, f in F if re.match(r"\s*\[(모순|미정|추론)\]", f["rationale"]))
    tags = collections.Counter(re.match(r"\s*\[(모순|미정|추론)\]", f["rationale"]).group(1) for _, f in F if re.match(r"\s*\[(모순|미정|추론)\]", f["rationale"]))
    crit_inferred = sum(1 for _, f in F if f["severity"] == "critical" and re.match(r"\s*\[(미정|추론)\]", f["rationale"]))
    spec = [f for _, f in F if f.get("verification_target") == "specification"]
    spec_fmt = sum(1 for f in spec if any("명세서에" in a for a in f["acceptance"]))
    per_snap = {s: round(sum(len(r["result"]["findings"]) for r in R if r["snapshot"] == s) / max(1, sum(1 for r in R if r["snapshot"] == s)), 2) for s in ("example", "simulation", "thin")}
    # cross-role duplicates within same snapshot+repeat
    dup_target = dup_sim = pairs = 0
    groups = collections.defaultdict(list)
    for r in R:
        for f in r["result"]["findings"]: groups[(r["snapshot"], r["repeat"])].append((r["role"], f))
    dup_examples = []
    for g in groups.values():
        for (ra, fa), (rb, fb) in itertools.combinations(g, 2):
            if ra == rb: continue
            pairs += 1
            ta = {e["target_id"] for e in fa["evidence"]}; tb = {e["target_id"] for e in fb["evidence"]}
            if ta & tb:
                dup_target += 1
                if jac(fa["title"], fb["title"]) >= 0.2:
                    dup_sim += 1; dup_examples.append((ra, fa["title"], rb, fb["title"]))
    sec = [f for r, f in F if r["role"] == "security"]
    owasp = collections.Counter((re.match(r"\s*\[(A\d\d|기타)", f["title"]) or [None, "none"])[1] for f in sec)
    defer = sum(1 for r in R if "확인 필요" in r["result"]["summary"])
    tin = sum(r["usage"]["tokens"].get("input_tokens", 0) for r in R); tout = sum(r["usage"]["tokens"].get("output_tokens", 0) for r in R)
    behavior = sum(1 for _, f in F if any("명세서에" not in a for a in f["acceptance"]))
    rows[arm] = dict(behavior_acceptance=f"{behavior}/{len(F)}", calls=len(R), errors=sum(1 for r in recs if r["arm"] == arm and "error" in r), findings=len(F),
        findings_per_call=per_snap, verification_target=dict(vt), severity=dict(sev),
        rationale_tag=f"{tag}/{len(F)}", tags=dict(tags), critical_from_inferred_or_undecided=crit_inferred,
        spec_acceptance_format=f"{spec_fmt}/{len(spec)}", evidence_removed=f"{ev_removed}/{ev_total}",
        cross_role_pairs_same_target=dup_target, cross_role_similar_title=dup_sim, cross_role_pairs=pairs,
        security_owasp=dict(owasp), summary_defers_other_role=defer,
        cost_usd=round(sum(r["cost_usd"] for r in R), 4), avg_in=tin // max(1, len(R)), avg_out=tout // max(1, len(R)),
        dup_examples=dup_examples[:4], vt_by_role={ro: dict(collections.Counter(f.get("verification_target") for r, f in F if r["role"] == ro)) for ro in ("planner","developer","ux","qa","security")})
print(json.dumps(rows, ensure_ascii=False, indent=1))
