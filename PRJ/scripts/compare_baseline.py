"""Studio pipeline vs standalone-LLM baseline comparison harness.

Subcommands (run from PRJ/backend so app.schema imports):
  plan         print call/cost estimate; no network
  baseline     LIVE: call OpenRouter once per case/repeat for generation + one edit call (costs money)
  score        score Studio records (evaluate_luna.py output) and baseline records with app.schema
  blind-sheet  shuffle outputs into A/B/C human-rating sheet (--sheet-dir); mapping and Studio review sheet go to a separate --private-dir

Rules: failures stay in the denominator, failed calls are never retried, and a cumulative
cost cap stops new calls. Model IDs are never hardcoded; pass --model label=id.
"""

import argparse
import copy
import json
import os
import random
import re
import sys
import time
from pathlib import Path

from pydantic import ValidationError

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "backend")]

from app.schema import DraftSnapshot, Snapshot, changes, validate_snapshot  # noqa: E402
from evaluate_luna import CASES, usage as studio_usage  # noqa: E402

OUT = HERE.parent / "docs" / "comparison-evaluation"
STUDIO_DIR = HERE.parent / "docs" / "luna-evaluation"
UNKNOWN_COST_RESERVE_USD = 0.25  # same budget reservation as evaluate_luna.py; not a real charge
CALLS_PER_RUN = 2  # generation + one edit
MAX_TOKENS = 16000
URL = "https://openrouter.ai/api/v1/chat/completions"
EXCLUDED = {
    "reading": ["커뮤니티", "결제"],
    "rooms": ["결제", "외부 캘린더"],
    "events": ["결제", "채팅", "외부 공유"],
}
EXCLUSION_MARKERS = ("제외", "범위 밖", "범위 외", "포함하지", "하지 않", "않는", "않음", "없음", "미지원", "미포함", "out of scope")


class BudgetReached(RuntimeError):
    pass


# ---------- baseline (live) ----------

def generation_messages(idea):
    schema = json.dumps(DraftSnapshot.model_json_schema(), ensure_ascii=False)
    system = (
        "당신은 한국어 제품 기획자입니다. 사용자의 아이디어를 바탕으로 PRD, 요구사항·기능명세, 유저플로우, 와이어프레임을 "
        "하나의 JSON 객체로 작성하세요. JSON만 출력하고 코드 펜스를 쓰지 마세요. 아래 JSON Schema 형식을 따르세요.\n" + schema
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": idea}]


def edit_messages(snapshot, target, label):
    request = f"버튼 {target}의 label만 정확히 '{label}'로 변경해줘. 그 외 모든 필드, ID, 순서와 연결은 유지해줘."
    system = "주어진 기획 JSON을 요청대로 수정해 전체 JSON 객체만 출력하세요. 코드 펜스를 쓰지 마세요."
    user = json.dumps(snapshot, ensure_ascii=False) + "\n\n" + request
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def parse_json(text):
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    return json.loads(text)


def post_openrouter(body, api_key, timeout):
    import httpx

    with httpx.Client(timeout=timeout) as client:
        response = client.post(URL, headers={"Authorization": "Bearer " + api_key}, json=body)
    return response.status_code, response.json() if response.status_code < 400 else {}


OPENAI_URL = "https://api.openai.com/v1/chat/completions"


def post_openai(body, api_key, timeout):
    """Direct OpenAI chat completions: no OpenRouter-only fields; max_completion_tokens; reasoning_effort."""
    import httpx

    body = dict(body)
    body.pop("usage", None)
    body["max_completion_tokens"] = body.pop("max_tokens")
    if "reasoning" in body:
        body["reasoning_effort"] = body.pop("reasoning")["effort"]
    with httpx.Client(timeout=timeout) as client:
        response = client.post(OPENAI_URL, headers={"Authorization": "Bearer " + api_key}, json=body)
    return response.status_code, response.json() if response.status_code < 400 else {}


def call_model(model, messages, api_key, post, timeout=240, reasoning=None):
    """One call, no retry. Returns a call record; output is parsed JSON or None."""
    body = {"model": model, "messages": messages, "max_tokens": MAX_TOKENS, "usage": {"include": True}}
    if reasoning:
        body["reasoning"] = {"effort": reasoning}
    started = time.monotonic()
    call = {"ok": False, "error": None, "output": None, "raw": None, "usage": {}, "seconds": None}
    try:
        status, data = post(body, api_key, timeout)
        if status >= 400:
            call["error"] = f"HTTP {status}"
        else:
            call["usage"] = data.get("usage", {})
            choice = data["choices"][0]
            call["raw"] = choice["message"].get("content")
            if choice.get("finish_reason") != "stop":
                call["error"] = "incomplete: " + str(choice.get("finish_reason"))
            else:
                call["output"] = parse_json(call["raw"])
                call["ok"] = True
    except Exception as error:  # failure is data; keep it in the denominator
        call["error"] = type(error).__name__ + (": " + str(error)[:200] if isinstance(error, ValueError) else "")
    call["seconds"] = round(time.monotonic() - started, 2)
    return call


def call_cost(call):
    cost = (call.get("usage") or {}).get("cost")
    return cost


def spent(directory):
    """Known cost + reserve per call without reported cost, across all baseline records."""
    total, unknown = 0.0, 0
    for path in Path(directory).glob("baseline-*/*.json"):
        for call in json.loads(path.read_text()).get("calls", []):
            cost = call_cost(call)
            total += cost or 0
            unknown += cost is None
    return total + unknown * UNKNOWN_COST_RESERVE_USD


def guard(directory, cap):
    if spent(directory) >= cap:
        raise BudgetReached(f"US${cap} comparison budget reached")


def first_button(snapshot):
    try:
        s = Snapshot.model_validate(snapshot)
    except Exception:
        return None
    return next((b for w in s.screens for b in w.blocks if b.type == "button"), None)


def run_baseline(directory, label, model, cases, repeats, cap, api_key, post, reasoning=None):
    folder = Path(directory) / f"baseline-{label}"
    folder.mkdir(parents=True, exist_ok=True)
    for key, idea in cases.items():
        for repeat in range(1, repeats + 1):
            path = folder / f"{key}-{repeat}.json"
            if path.exists():
                continue  # finished runs (including failures) are never redone
            record = {"label": label, "model": model, "case": key, "repeat": repeat, "idea": idea, "calls": [], "edit": None, "finished": False}
            started = time.monotonic()
            guard(directory, cap)
            gen = call_model(model, generation_messages(idea), api_key, post, reasoning=reasoning)
            record["calls"].append({"stage": "generation", **{k: gen[k] for k in ("ok", "error", "usage", "seconds")}})
            record["generation"] = {"ok": gen["ok"], "output": gen["output"], "raw": gen["raw"]}
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2))
            button = first_button(gen["output"]) if gen["ok"] else None
            if button:
                guard(directory, cap)
                edit = {"target": button.id, "label": button.label + " · 확인"}
                rev = call_model(model, edit_messages(gen["output"], edit["target"], edit["label"]), api_key, post, reasoning=reasoning)
                record["edit"] = edit
                record["calls"].append({"stage": "revision", **{k: rev[k] for k in ("ok", "error", "usage", "seconds")}})
                record["revision"] = {"ok": rev["ok"], "output": rev["output"], "raw": rev["raw"]}
            record.update(finished=True, elapsed_seconds=round(time.monotonic() - started, 2))
            path.write_text(json.dumps(record, ensure_ascii=False, indent=2))


# ---------- scoring ----------

def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def scope_violations(case, snapshot):
    """Excluded-scope keywords in text that is not itself an exclusion statement. Candidates for human check."""
    hits = []
    keywords = EXCLUDED.get(case.split("-")[0], [])
    for text in strings(snapshot):
        if any(m in text for m in EXCLUSION_MARKERS):
            continue
        hits += [{"keyword": k, "text": text[:80]} for k in keywords if k in text]
    return hits


def validate(snapshot):
    """Same validation as the product. Returns (schema_errors, blocking, warnings)."""
    if not isinstance(snapshot, dict):
        return 1, 0, 0
    try:
        issues = validate_snapshot(snapshot)
    except ValidationError as error:
        return len(error.errors()), 0, 0  # anything else (e.g. missing DB driver) is an environment error, not a schema error
    return 0, sum(i["severity"] == "blocking" for i in issues), sum(i["severity"] == "warning" for i in issues)


def edit_check(before, after, edit):
    """exact_edit True/False/None(no edit possible). unexpected = changed keys beyond the requested button."""
    if not edit or not before:
        return None, []
    expected = copy.deepcopy(before)
    try:
        block = next(b for w in expected["screens"] for b in w["blocks"] if b["id"] == edit["target"])
        block["label"] = edit["label"]
        if not after:
            return False, []
        diff = [c["key"] for c in changes(expected, after)]
    except Exception:
        return False, []
    return expected == after, diff


def score_run(case, before, after, edit, calls, seconds):
    """generation_* checks the first generated snapshot; revision_* checks the edit candidate (the artifact the user would approve)."""
    errors, blocking, warnings = validate(before) if before else (None, None, None)
    revision_missing = bool(edit) and not isinstance(after, dict)  # no/unparsable revision is a failure, never "0 changes"
    rev_errors, rev_blocking, rev_warnings = validate(after) if isinstance(after, dict) else (None, None, None)
    exact, unexpected = edit_check(before, after, edit) if before else (None, [])
    scope = scope_violations(case, before) if before else []
    costs = [call_cost(c) for c in calls]
    return {
        "case": case,
        "generated": before is not None,
        "generation_schema_errors": errors,
        "generation_blocking_issues": blocking,
        "generation_warnings": warnings,
        "revision_missing": revision_missing,
        "revision_schema_errors": rev_errors,
        "revision_blocking_issues": rev_blocking,
        "revision_warnings": rev_warnings,
        "scope_violations": len(scope),
        "scope_hits": scope[:5],
        "exact_edit": exact,
        "unexpected_changes": unexpected,
        "calls": len(calls),
        "tokens": sum((c.get("usage") or {}).get("total_tokens", 0) or 0 for c in calls),
        "cost_usd": round(sum(c or 0 for c in costs), 8),
        "unreported_cost_calls": sum(c is None for c in costs),
        "seconds": seconds,
        "structural_pass": bool(before) and errors == 0 and blocking == 0 and not scope and exact is True
        and rev_errors == 0 and rev_blocking == 0,
    }


def score_baseline_record(record):
    before = (record.get("generation") or {}).get("output")
    after = (record.get("revision") or {}).get("output")
    calls = record["calls"]
    return score_run(record["case"], before, after, record.get("edit"), calls, record.get("elapsed_seconds"))


def score_studio_record(record):
    before = (((record.get("generation") or {}).get("proposal")) or {}).get("candidate")
    after = (((record.get("revision") or {}).get("proposal")) or {}).get("candidate")
    calls = studio_usage(record)
    agents = (record.get("review") or {}).get("agents", [])
    # failed calls without stored usage are real but unreported; count them as unreported-cost calls
    missing = sum(a["status"] == "failed" and not a.get("usage") for a in agents)
    missing += sum((record.get(s) or {}).get("job", {}).get("status") == "failed" for s in ("generation", "revision"))
    result = score_run(record["case"], before, after, record.get("edit"), [{"usage": {"cost": c.get("tokens", {}).get("cost"), "total_tokens": c.get("tokens", {}).get("total_tokens", 0)}} for c in calls], record.get("elapsed_seconds"))
    result["unreported_cost_calls"] += missing
    result["calls"] += missing
    return result


def aggregate(group, runs, expected):
    return {
        "group": group,
        "expected_runs": expected,
        "recorded_runs": len(runs),
        "missing_or_unfinished_runs": expected - len(runs),
        "generated": sum(r["generated"] for r in runs),
        "structural_pass": sum(r["structural_pass"] for r in runs),
        "generation_schema_errors": sum(r["generation_schema_errors"] or 0 for r in runs),
        "generation_blocking_issues": sum(r["generation_blocking_issues"] or 0 for r in runs),
        "revised": sum(r["revision_schema_errors"] is not None for r in runs),
        "revision_missing": sum(r["revision_missing"] for r in runs),
        "revision_schema_errors": sum(r["revision_schema_errors"] or 0 for r in runs),
        "revision_blocking_issues": sum(r["revision_blocking_issues"] or 0 for r in runs),
        "scope_violations": sum(r["scope_violations"] for r in runs),
        "exact_edit": sum(r["exact_edit"] is True for r in runs),
        "unexpected_changed_keys": sum(len(r["unexpected_changes"]) for r in runs),
        "calls": sum(r["calls"] for r in runs),
        "tokens": sum(r["tokens"] for r in runs),
        "cost_usd_lower_bound": round(sum(r["cost_usd"] for r in runs), 8),
        "unreported_cost_calls": sum(r["unreported_cost_calls"] for r in runs),
        "seconds": round(sum(r["seconds"] or 0 for r in runs), 2),
        "runs": runs,
    }


def build_summary(out, studio_dir, repeats=2):
    expected = len(CASES) * repeats
    groups = []
    studio = [score_studio_record(json.loads(p.read_text())) | {"run": p.stem} for p in sorted(Path(studio_dir).glob("*.json"))]
    groups.append(aggregate("studio", studio, expected))
    for folder in sorted(Path(out).glob("baseline-*")):
        runs = [score_baseline_record(json.loads(p.read_text())) | {"run": p.stem} for p in sorted(folder.glob("*.json"))]
        groups.append(aggregate(folder.name, runs, expected))
    return {"groups": groups, "note": "small sample; do not generalize"}


def report_markdown(summary):
    lines = ["# Studio vs 단독 LLM 비교 결과 (자동 지표)", "", "소표본이다. 일반 성능으로 확대 해석하지 않는다. 사람 평가와 별개이며 비용은 공급자 보고 하한이다.", "",
             "| 군 | 기록/예상 | 생성됨 | 구조 통과 | 생성본 스키마 오류 | 생성본 blocking | 수정 결과 있음 | 수정 결과 없음 | 수정 후보 스키마 오류 | 수정 후보 blocking | 제외범위 위반 | 요청대로만 수정 | 요청 외 변경 키 | 호출 | 토큰 | 비용 USD 하한 | 비용 미확인 호출 | 시간(초) |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for g in summary["groups"]:
        lines.append(f"| {g['group']} | {g['recorded_runs']}/{g['expected_runs']} | {g['generated']} | {g['structural_pass']} | {g['generation_schema_errors']} | {g['generation_blocking_issues']} | {g['revised']} | {g['revision_missing']} | {g['revision_schema_errors']} | {g['revision_blocking_issues']} | {g['scope_violations']} | {g['exact_edit']} | {g['unexpected_changed_keys']} | {g['calls']} | {g['tokens']} | {g['cost_usd_lower_bound']:.6f} | {g['unreported_cost_calls']} | {g['seconds']} |")
    lines += ["", "제외범위 위반은 키워드 후보이며 사람이 확인한다. 기록이 없는 실행은 실패로 간주하며 분모에서 빼지 않는다. 생성본은 첫 생성 결과, 수정 후보는 수정 요청 뒤 산출물이다. 수정 결과 없음(실패·파싱 실패)은 요청 외 변경 0으로 세지 않으며, 요청 외 변경 키는 수정 결과가 있는 실행만 센다."]
    return "\n".join(lines) + "\n"


# ---------- blind sheet ----------

def render(snapshot):
    """Identical, source-neutral condensed view of a snapshot."""
    if not isinstance(snapshot, dict):
        return "(산출물 없음)"
    g = lambda d, k: d.get(k) if isinstance(d, dict) else None
    # PRD title is left out: Studio fills it from the evaluation project name ("Luna 평가 · ..."), which reveals the source.
    out = ["PRD"]
    out += ["- 섹션: " + str(s.get("title")) for s in (g(g(snapshot, "prd"), "sections") or []) if isinstance(s, dict)]
    joined = lambda items: "; ".join(str(i) for i in items or [])
    requirements = [r for r in snapshot.get("requirements") or [] if isinstance(r, dict)]
    out += ["요구사항: " + joined(r.get("title") for r in requirements)]
    out += [f"- 요구사항 {r.get('title')} 검수 조건: " + joined(r.get("acceptance")) for r in requirements]
    features = [f for f in snapshot.get("features") or [] if isinstance(f, dict)]
    out += ["기능: " + joined(f.get("title") for f in features)]
    for f in features:
        out += [f"- 기능 {f.get('title')} 예외: " + joined(f.get("exceptions")), f"- 기능 {f.get('title')} 검수 조건: " + joined(f.get("acceptance"))]
    flow = snapshot.get("flow") or {}
    nodes = [n for n in flow.get("nodes") or [] if isinstance(n, dict)]
    titles = {n.get("id"): n.get("title") for n in nodes}
    out += ["유저플로우 노드: " + "; ".join(f"{n.get('type')}:{n.get('title')}" for n in nodes)]
    out += ["흐름 연결: " + joined(f"{titles.get(e.get('source'))} → {titles.get(e.get('target'))}" + (f" ({e.get('label')})" if e.get("label") else "") for e in flow.get("edges") or [] if isinstance(e, dict))]
    for w in snapshot.get("screens") or []:
        if isinstance(w, dict):
            out.append(f"화면 {w.get('title')} ({w.get('device')}): " + ", ".join(f"[{b.get('type')}] {b.get('label')}" for b in w.get("blocks") or [] if isinstance(b, dict)))
    return "\n".join(out)


def candidates(out, studio_dir):
    """(case-run, source) -> (before, after, edit). Source names stay out of the blind sheet."""
    found = {}
    for p in Path(studio_dir).glob("*.json"):
        r = json.loads(p.read_text())
        found.setdefault(r["case"], {})["studio"] = (r)
    for folder in Path(out).glob("baseline-*"):
        for p in folder.glob("*.json"):
            r = json.loads(p.read_text())
            found.setdefault(f"{r['case']}-{r['repeat']}", {})[folder.name] = r
    return found


def view(source, record):
    if source == "studio":
        before = (((record.get("generation") or {}).get("proposal")) or {}).get("candidate")
        after = (((record.get("revision") or {}).get("proposal")) or {}).get("candidate")
    else:
        before = (record.get("generation") or {}).get("output")
        after = (record.get("revision") or {}).get("output")
    edit = record.get("edit")
    return before, after, edit


def blind_sheet(out, studio_dir, seed):
    rng = random.Random(seed)
    mapping, sheet = {}, [
        "# 블라인드 평가 시트", "",
        "실행마다 원 아이디어, 후보별 수정 요청, 수정 전(생성 결과)과 수정 후 산출물을 보고 아래 5개 항목을 각각 1~5점으로 채점한다(2·4점은 사이 값). 항목을 합산하지 않는다. 라벨 A/B/C는 실행마다 무작위이며 어떤 시스템인지 모른 채 평가한다. 생성·수정 결과 없음은 실패 결과다.", "",
        "| 항목 | 보는 것 | 1점 | 3점 | 5점 |", "| --- | --- | --- | --- | --- |",
        "| 요청 반영 | 아이디어의 핵심 요구와 수정 요청이 반영되었는지 | 핵심 요구나 수정 요청이 대부분 빠짐 | 핵심은 있으나 누락·오해가 일부 있음 | 모든 핵심 요구와 수정 요청이 정확히 반영됨 |",
        "| 요청 외 변경 없음 | 수정 전과 후를 비교해 수정 요청과 무관한 항목이 바뀌지 않았는지 | 무관한 요구·화면·흐름이 여럿 바뀌거나 사라짐 | 사소한 무관 변경 1~2개 | 요청한 항목만 바뀜 |",
        "| 일관성 | 요구·기능·흐름·화면이 서로 모순되지 않는지 | 서로 모순되는 요구나 기능이 있음 | 사소한 불일치가 있음 | 모든 항목이 서로 맞음 |",
        "| 사용 가능성 | 개발자가 그대로 또는 약간만 고쳐 쓸 수 있는지 | 처음부터 다시 작성해야 함 | 일부 수정 후 사용 가능 | 수정 없이 바로 사용 가능 |",
        "| 구체성 | 예외 동작, 검수 조건, 화면 요소가 구현할 수 있을 만큼 구체적인지 | 추상적 문장 위주, 예외·검수 조건 없음 | 일부 항목만 구체적 | 입력·출력·예외·검수 조건이 명시됨 |",
        "", "수정 결과가 없으면 요청 외 변경 없음은 1점으로 적는다.", "",
    ]
    found = candidates(out, studio_dir)
    for run in sorted(found):
        sources = sorted(found[run])
        rng.shuffle(sources)
        mapping[run] = {}
        idea = next((found[run][s].get("idea") for s in sources if found[run][s].get("idea")), None)
        sheet += [f"## {run}", "", "원 아이디어: " + str(idea), ""]
        for letter, source in zip("ABCDEFGH", sources):
            record = found[run][source]
            before, after, edit = view(source, record)
            mapping[run][letter] = source
            if edit:
                target = next((b.get("label") for w in (before.get("screens") if isinstance(before, dict) else None) or [] if isinstance(w, dict)
                               for b in w.get("blocks") or [] if isinstance(b, dict) and b.get("id") == edit["target"]), None)
                request = f"버튼 '{target}'의 label만 '{edit['label']}'로 변경. 그 외 모든 항목은 유지."
            else:
                request = "(수정 요청 없음: 생성 결과에서 수정할 버튼을 찾지 못해 수정 단계를 진행하지 않음)"
            sheet += [f"### 후보 {letter}", "", "수정 요청: " + request, "", "수정 전 (생성 결과)", "```",
                      render(before) if isinstance(before, dict) else "(생성 결과 없음: 실패)", "```", "", "수정 후", "```",
                      render(after) if isinstance(after, dict) else "(수정 결과 없음: 실패)", "```", ""]
        sheet += ["| 후보 | 요청 반영 1~5 | 요청 외 변경 없음 1~5 | 일관성 1~5 | 사용 가능성 1~5 | 구체성 1~5 | 근거와 사유 |", "| --- | --- | --- | --- | --- | --- | --- |"]
        sheet += [f"| {letter} | | | | | | |" for letter in mapping[run]] + [""]
    review = ["# Studio 검토 근거 타당성 시트 (Studio 전용)", "", "블라인드 점수를 모두 기록한 뒤 작성한다. 각 지적이 인용 근거로 뒷받침되고 수정 가치가 있는지 1~5점. 기준선에는 해당 항목이 없다.", "", "| 실행 | 검토 타당성 1~5 | 근거와 사유 |", "| --- | --- | --- |"]
    review += [f"| {run} | | |" for run, m in mapping.items() if "studio" in m.values()]
    return mapping, "\n".join(sheet) + "\n", "\n".join(review) + "\n"


# ---------- cli ----------

def parse_models(values, env):
    raw = list(values or []) or [x for x in (env or "").split(",") if x]
    models = {}
    for item in raw:
        label, _, model = item.partition("=")
        if not re.fullmatch(r"[a-z0-9-]+", label) or not model:
            raise SystemExit("--model must be label=model_id (label: a-z0-9-)")
        models[label] = model
    return models


def estimate(models, repeats, cap):
    runs = len(CASES) * repeats
    per_model = runs * CALLS_PER_RUN
    return {"models": models, "runs_per_model": runs, "max_calls_per_model": per_model, "max_calls_total": per_model * models,
            "worst_case_reserve_usd": round(per_model * models * UNKNOWN_COST_RESERVE_USD, 2), "cost_cap_usd": cap,
            "note": "worst case reserve assumes no cost is reported; real cost = provider-reported usage.cost"}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "baseline"):
        s = sub.add_parser(name)
        s.add_argument("--model", action="append", help="label=openrouter_model_id (repeatable) or env COMPARE_BASELINE_MODELS")
        s.add_argument("--repeats", type=int, default=2)
        s.add_argument("--max-cost-usd", type=float, required=True)
        if name == "baseline":
            s.add_argument("--reasoning-effort")
            s.add_argument("--confirm-live", action="store_true", help="required: acknowledge real, billed calls")
    sub.add_parser("score")
    b = sub.add_parser("blind-sheet")
    b.add_argument("--seed", type=int, required=True)
    b.add_argument("--sheet-dir", type=Path, help="evaluator-facing blind-sheet.md only (default: OUT/blind-sheet)")
    b.add_argument("--private-dir", type=Path, required=True, help="blind-mapping.json and studio-review-sheet.md; must not overlap --sheet-dir")
    args = p.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if args.cmd in ("plan", "baseline"):
        models = parse_models(args.model, os.environ.get("COMPARE_BASELINE_MODELS"))
        if not models:
            raise SystemExit("no models: pass --model label=id or set COMPARE_BASELINE_MODELS")
        if args.cmd == "plan":
            print(json.dumps(estimate(len(models), args.repeats, args.max_cost_usd), ensure_ascii=False, indent=2))
            return
        for label, model in models.items():
            # "openai:<id>" calls the OpenAI API directly; anything else goes through OpenRouter.
            if model.startswith("openai:"):
                key_name, post, model_id = "OPENAI_API_KEY", post_openai, model[len("openai:"):]
            else:
                key_name, post, model_id = "OPENROUTER_API_KEY", post_openrouter, model
            key = os.environ.get(key_name)
            if not args.confirm_live or not key:
                raise SystemExit(f"live run needs --confirm-live and {key_name}")
            run_baseline(OUT, label, model_id, CASES, args.repeats, args.max_cost_usd, key, post, args.reasoning_effort)
    elif args.cmd == "score":
        summary = build_summary(OUT, STUDIO_DIR)
        (OUT / "comparison-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
        (OUT / "comparison-report.md").write_text(report_markdown(summary))
    else:
        sheet_dir, private_dir = (args.sheet_dir or OUT / "blind-sheet").resolve(), args.private_dir.resolve()
        if sheet_dir == private_dir or sheet_dir in private_dir.parents or private_dir in sheet_dir.parents:
            raise SystemExit("--private-dir and --sheet-dir must not be the same or nested")
        mapping, sheet, review = blind_sheet(OUT, STUDIO_DIR, args.seed)
        sheet_dir.mkdir(parents=True, exist_ok=True)
        private_dir.mkdir(parents=True, exist_ok=True)
        (sheet_dir / "blind-sheet.md").write_text(sheet)
        (private_dir / "blind-mapping.json").write_text(json.dumps({"seed": args.seed, "mapping": mapping}, ensure_ascii=False, indent=2))
        (private_dir / "studio-review-sheet.md").write_text(review)


if __name__ == "__main__":
    main()
