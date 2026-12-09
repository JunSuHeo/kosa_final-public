"""유료 지표 A·B·C 드라이버(2026-12-09, .agents/workflow/JS/2026-12-09-paid-metrics).

격리 Studio API(AUTH_MODE=mock, AI_MODE=live, LLM_PROVIDER=openai, OPENAI_MODEL=gpt-6-luna)에 현재 제품 흐름으로 요청한다.
실제 모델 호출이 생긴다. --confirm-live 가 없으면 health 만 확인한다.

  register AI_MODE=mock 스택에 MES 를 prepare_ui=false 로 등록(live 는 원본 UI 준비를 강제한다. 아래 setup 주석).
  setup   MES(LOCAL_REPOSITORY_ROOT 아래 고정 커밋 체크아웃 mes, ref HEAD, 분석 우선 경로 mes_fe)를 원본 UI 준비 대상으로
          연결 → 분석 → 원본 UI 준비
          (앱 mes_fe, 검증 passed 면 승인) → 업무 게시. 결과는 <out>/setup.json. 같은 스택에서 한 번만.
  flow    C. 게시된 업무로 업무 대화 → 상세 기획 만들기 → 질문 처리 → 초안(waiting_review)까지 단계별 벽시계 시간.
  revise  A. flow 와 같은 초안 뒤 그 초안에 AI 수정(kind=revise, target_id 1개) 1회. 승인 불가(blocking)·요청하지 않은 항목의
          사라짐/비워짐을 잰다. 프로젝트당 AI 수정 1회 제한이라 수정마다 새 프로젝트.
  review  B. flow 와 같은 초안에 다섯 역할 검토(POST /reviews {proposal_id}). 역할별 토큰·시간과 초안 생성 대비 비중.
  ledger  기록(ledger.jsonl)의 호출 수·토큰·추정 비용 합.
  summarize --out <루트>: a·b·c 폴더의 실행 기록으로 summary.json(호출 없음).

사람 단계 규칙은 make_studio_doc.py 와 같다(질문: 일반은 빈 답, 중요는 첫 선택지). 요청 문장은 golden_v3_reviewed.json 의 mes-fe
케이스를 random.Random(SEED).sample 로 21개 뽑아 C 0~7, A 8~17, B 18~20 을 쓴다.
비용: 실행 1건 시작 전 --ledger 의 추정 비용 합이 --cap-usd 이상이면 시작하지 않는다(종료 코드 3). 추정 비용은 응답 usage 토큰 ×
PRICE(공개 단가, 아래). 실제 청구액과 다를 수 있다.
"""

import argparse
import json
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE / "downstream_eval"), str(HERE)]
import make_studio_doc as studio  # noqa: E402

# GitHub 연결은 비인증 읽기 한도(시간당 60회)로 원본 UI 준비가 실패해(2026-12-09) 같은 저장소의 로컬 체크아웃(b6cf54b)을 쓴다.
# 로컬 연결은 MES 전용 어댑터(GitHub URL 기준) 대신 공통 어댑터 준비(ui.adapter.v2, 모델 호출)를 거친다.
MES_LOCAL = "mes"
GOLDEN = HERE / "knowledge_retrieval" / "golden_v3_reviewed.json"
EXPECTED = {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": "gpt-6-luna"}
# USD / 1M 토큰(입력, 출력, 캐시 읽기, 캐시 쓰기). OpenRouter 공개 목록 openai/gpt-6-luna 2026-12-09 조회값.
# 입력 272k 초과 호출은 두 번째 값.
PRICE = {"gpt-6-luna": ((0.10, 0.50, 0.01, 0.125), (0.20, 0.75, 0.02, 0.25))}
SEED, SAMPLE = 20261209, 21
SLICES = {"flow": slice(0, 8), "revise": slice(8, 18), "review": slice(18, 21)}
APPEND = "변경 이력은 감사 로그에 남긴다."


class BudgetExhausted(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def tokens(entry):
    t = (entry or {}).get("tokens") or {}
    return (t.get("input_tokens", t.get("prompt_tokens")) or 0, t.get("output_tokens", t.get("completion_tokens")) or 0)


def usd(entries, model="gpt-6-luna"):
    normal, large = PRICE[model]
    total = 0.0
    for entry in entries:
        i, o = tokens(entry)
        details = ((entry or {}).get("tokens") or {}).get("input_tokens_details") or {}
        read, wrote = details.get("cached_tokens") or 0, details.get("cache_write_tokens") or 0
        a, b, r, w = large if i > 272_000 else normal
        total += ((i - read - wrote) * a + read * r + wrote * w + o * b) / 1e6
    return total


def usage_list(value):
    if not value:
        return []
    return value if isinstance(value, list) else [value]


def summarize_usage(entries):
    entries = [e for e in entries if e]
    i = sum(tokens(e)[0] for e in entries)
    o = sum(tokens(e)[1] for e in entries)
    return {"calls": len(entries), "input_tokens": i, "output_tokens": o,
            "model_seconds": round(sum(e.get("elapsed_seconds") or 0 for e in entries), 1),
            "usd_estimate": round(usd(entries), 6)}


def spent(ledger):
    if not ledger.exists():
        return 0.0
    return sum(json.loads(line)["usd_estimate"] for line in ledger.read_text().splitlines() if line.strip())


def guard(ledger, cap):
    used = spent(ledger)
    if used >= cap:
        raise BudgetExhausted(f"추정 누적 US$ {used:.4f} >= 상한 {cap}")
    return used


def append_ledger(ledger, item, run, entries):
    row = {"at": now(), "item": item, "run": run, **summarize_usage(entries)}
    with ledger.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


def requests_for(kind, golden=GOLDEN):
    cases = sorted((c for c in json.loads(Path(golden).read_text(encoding="utf-8"))["cases"] if c["repo"] == "mes-fe"),
                   key=lambda c: c["id"])
    return [(c["id"], c["request"]) for c in random.Random(SEED).sample(cases, SAMPLE)[SLICES[kind]]]


# ---- 준비(원본 UI 준비·게시) ----

def setup(api, out, repository=MES_LOCAL, app="mes_fe", analysis_paths=("mes_fe",)):
    req, must = studio.request, studio.must
    record = {"started_at": now(), "timings": {}}
    started = time.monotonic()
    sources = must(req(api, "GET", "/api/sources"))
    # 로컬 MES 의 공통 어댑터 준비는 2026-12-09 unsupported 로 끝났다(기록 README). 그래서 register 로 먼저 등록한
    # prepare_ui=false 소스가 있으면 그것을 쓰고 원본 UI 준비를 건너뛴다(야간 인용 recall 과 같은 방식).
    kind = "github" if repository.startswith("https://github.com/") else "local"
    source = next((s for s in sources if s.get("kind") == kind and s.get("repository") == repository), None)
    source = source or must(req(api, "POST", "/api/sources", {
        "name": repository.rsplit("/", 1)[-1], "kind": kind, "repository": repository, "ref": "main" if kind == "github" else "HEAD",
        "analysis_paths": list(analysis_paths), "prepare_ui": True}))
    record["source"] = {k: source.get(k) for k in ("id", "kind", "repository", "ref", "analysis_paths", "prepare_ui")}
    t = time.monotonic()
    snapshot = must(req(api, "POST", f"/api/sources/{source['id']}/analyze"))
    if not snapshot.get("id"):
        snapshot["id"] = studio.wait(lambda: studio.current_snapshot_id(api, source["id"]), bool, 1800)
    path = f"/api/sources/{source['id']}/snapshots/{snapshot['id']}"
    snapshot = studio.wait(lambda: must(req(api, "GET", path)), lambda s: s["status"] in ("ready", "failed"), 1800)
    analysis = snapshot.get("analysis") or {}
    record["snapshot"] = {k: snapshot.get(k) for k in ("id", "status", "error", "commit_sha", "analysis_version")}
    record["snapshot"].update(knowledge_status=analysis.get("knowledge_status"), files_analyzed=len(analysis.get("manifest", [])))
    record["timings"]["analyze_seconds"] = round(time.monotonic() - t, 1)
    if snapshot["status"] != "ready":
        raise RuntimeError(f"스냅샷 {snapshot['status']}: {snapshot.get('error')}")
    if source.get("prepare_ui"):
        t = time.monotonic()
        studio.prepare_ui(api, source["id"], record, app=app)
        record["timings"]["ui_preparation_seconds"] = round(time.monotonic() - t, 1)
    else:
        record["ui_preparation_skipped"] = "prepare_ui=false"
    t = time.monotonic()
    publication = studio.publish(api, source["id"], snapshot["id"], record)
    record["timings"]["publish_seconds"] = round(time.monotonic() - t, 1)
    record["publication"]["snapshot_id"] = publication["snapshot_id"]
    record["source_id"] = source["id"]
    record["timings"]["total_seconds"] = round(time.monotonic() - started, 1)
    (out / "setup.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return record


# ---- 공통: 업무 대화 → 상세 기획 초안 ----

def job_summary(job):
    return {"id": job["id"], "kind": job.get("kind"), "status": job["status"], "error": job.get("error"),
            "prompt_version": job.get("prompt_version"), "usage": job.get("usage") or []}


def draft(api, setup_record, request_text, rec):
    req, must = studio.request, studio.must
    publication = setup_record["publication"]
    started = time.monotonic()
    project = must(req(api, "POST", "/api/projects", {
        "idea": request_text, "source_id": setup_record["source_id"], "code_snapshot_id": publication["snapshot_id"],
        "source_publication_id": publication["id"], "start_mode": "conversation", "planning_intent": "improve"}))
    pid = rec["project_id"] = project["id"]
    rec["timings"]["create_project_seconds"] = round(time.monotonic() - started, 1)
    t = time.monotonic()
    state = studio.wait(lambda: studio.project_state(api, pid), lambda s: not studio.busy(s["job"]), 3600, interval=2)
    rec["jobs"].append(job_summary(state["job"]))
    rec["timings"]["discuss_seconds"] = round(time.monotonic() - t, 1)
    if state["job"]["status"] != "completed" or not state["project"].get("conversation_brief"):
        raise RuntimeError(f"대화 job {state['job']['status']}: {state['job'].get('error')}")
    users = [m["content"] for m in state["messages"] if m["role"] == "user"]
    t = time.monotonic()
    must(req(api, "POST", f"/api/projects/{pid}/jobs", {
        "base_version": 0, "kind": "generate", "request": users[-1] if users else request_text, "target_id": None,
        "base_proposal_id": (state["proposal"] or {}).get("id")}))
    state = studio.answer_questions(api, pid, rec)
    rec["jobs"].append(job_summary(state["job"]))
    rec["timings"]["generate_seconds"] = round(time.monotonic() - t, 1)
    rec["timings"]["draft_total_seconds"] = round(time.monotonic() - started, 1)
    stages = {}
    for entry in state["job"].get("usage") or []:
        stages[entry.get("stage")] = round(stages.get(entry.get("stage"), 0) + (entry.get("elapsed_seconds") or 0), 1)
    rec["generate_model_seconds_by_stage"] = stages
    if state["job"]["status"] != "waiting_review" or not state["proposal"]:
        raise RuntimeError(f"초안 job {state['job']['status']}: {state['job'].get('error')}")
    proposal = state["proposal"]
    rec["draft_issues"] = {s: sum(i["severity"] == s for i in proposal.get("issues") or []) for s in ("blocking", "warning")}
    return state


def draft_generate(api, setup_record, request_text, rec):
    """직접 생성(start_mode=generate, prepare_ui=false 소스) 초안. 업무 대화·원본 UI 를 거치지 않는다(야간 정정 6 과 같은 경로)."""
    started = time.monotonic()
    source = {"id": setup_record["source_id"]}
    snapshot = {"id": setup_record["publication"]["snapshot_id"]}
    state = studio.generate_draft(api, source, snapshot, request_text, rec)
    rec["jobs"].append(job_summary(state["job"]))
    rec["timings"]["draft_total_seconds"] = round(time.monotonic() - started, 1)
    if state["job"]["status"] != "waiting_review" or not state["proposal"]:
        raise RuntimeError(f"초안 job {state['job']['status']}: {state['job'].get('error')}")
    proposal = state["proposal"]
    rec["draft_issues"] = {s: sum(i["severity"] == s for i in proposal.get("issues") or []) for s in ("blocking", "warning")}
    return state


# ---- A: 수정 보존 ----

def items_by_id(value, path="", out=None):
    out = {} if out is None else out
    if isinstance(value, dict):
        if isinstance(value.get("id"), str):
            out.setdefault(value["id"], (path, value))
        for key, child in value.items():
            items_by_id(child, f"{path}/{key}", out)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            items_by_id(child, f"{path}[{index}]", out)
    return out


def filled(value):
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict)):
        return bool(value)
    return value is not None


def emptied_keys(before, after):
    return [k for k, v in before.items() if filled(v) and not filled(after.get(k))]


def preservation(before, after, target_id):
    """요청 대상(target_id)이 아닌 기존 항목(id 가진 모든 객체)·최상위 구역이 사라지거나 비워졌는가."""
    old, new = items_by_id(before), items_by_id(after)
    lost, emptied = [], []
    for item_id, (path, obj) in old.items():
        if item_id == target_id:
            continue
        if item_id not in new:
            lost.append({"id": item_id, "path": path})
            continue
        keys = emptied_keys(obj, new[item_id][1])
        if keys:
            emptied.append({"id": item_id, "path": path, "keys": keys})
    top = emptied_keys(before, after)
    affected = {x["id"] for x in lost} | {x["id"] for x in emptied}
    checked = len(old) - (1 if target_id in old else 0)
    return {"checked_items": checked, "lost": lost, "emptied": emptied, "emptied_top_level": top,
            "affected_items": len(affected), "affected_rate": round(len(affected) / checked, 4) if checked else None,
            "any_loss": bool(lost or emptied or top)}


def pick_target(candidate, index):
    """회차마다 기능·요구사항·화면을 번갈아 대상 1개로 고른다. (id, 요청 문장)."""
    kinds = ("features", "requirements", "screens")
    for offset in range(len(kinds)):
        kind = kinds[(index + offset) % len(kinds)]
        items = [x for x in candidate.get(kind) or [] if isinstance(x, dict) and x.get("id")]
        if items:
            item = items[(index // len(kinds)) % len(items)]
            title = item.get("title") or item.get("name") or item["id"]
            if kind == "screens":
                text = f"화면 '{title}'({item['id']})의 제목을 정확히 '{title} 관리'로 바꿔줘."
            else:
                text = f"'{title}'({item['id']}) 항목의 설명 끝에 '{APPEND}' 문장을 추가해줘."
            return kind, item["id"], text + " 다른 항목의 내용, ID, 연결, 위치, 순서는 그대로 유지해줘."
    raise RuntimeError("수정 대상 항목이 없습니다.")


def revise(api, state, rec, index):
    req, must = studio.request, studio.must
    pid, proposal = rec["project_id"], state["proposal"]
    before = proposal["candidate"]
    kind, target, text = pick_target(before, index)
    rec["revision"] = {"target_kind": kind, "target_id": target, "request": text}
    t = time.monotonic()
    must(req(api, "POST", f"/api/projects/{pid}/jobs", {
        "id": str(uuid4()), "base_version": state["project"]["current_version"], "kind": "revise", "request": text,
        "attachment_ids": [], "target_id": target, "base_proposal_id": proposal["id"]}))
    after_state = studio.wait(lambda: studio.project_state(api, pid), lambda s: not studio.busy(s["job"]), 3600, interval=2)
    job = after_state["job"]
    rec["jobs"].append(job_summary(job))
    rec["timings"]["revise_seconds"] = round(time.monotonic() - t, 1)
    new = after_state["proposal"]
    r = rec["revision"]
    r.update(job_status=job["status"], job_error=job.get("error"), job_kind=job.get("kind"),
             prompt_version=job.get("prompt_version"), new_proposal=bool(new and new["id"] != proposal["id"]))
    if job["status"] != "waiting_review" or not r["new_proposal"]:
        r["outcome"] = "failed"
        return
    issues = new.get("issues") or []
    r["issues"] = {s: sum(i["severity"] == s for i in issues) for s in ("blocking", "warning")}
    r["blocking_issues"] = [{k: i.get(k) for k in ("code", "target", "message")} for i in issues if i["severity"] == "blocking"]
    r["outcome"] = "blocked" if r["issues"]["blocking"] else "approvable"
    after = new["candidate"]
    target_after = items_by_id(after).get(target)
    expected = APPEND if kind != "screens" else " 관리"
    r["requested_change_applied"] = bool(target_after and expected in json.dumps(target_after[1], ensure_ascii=False))
    r["preservation"] = preservation(before, after, target)
    (Path(rec["_out"]) / f"{rec['run']}.candidates.json").write_text(
        json.dumps({"before": before, "after": after, "diff": new.get("diff")}, ensure_ascii=False) + "\n", encoding="utf-8")


# ---- B: 역할 검토 ----

def role_review(api, state, rec):
    req, must = studio.request, studio.must
    # 역할 검토(IT상세검토)는 확정본에서만 시작한다(409). 초안 검토 규칙으로 승인한 뒤, 승인 뒤 작업이 끝나면 시작한다.
    pid = rec["project_id"]
    t = time.monotonic()
    version = studio.review_and_approve(api, pid, rec)
    after = studio.wait(lambda: studio.project_state(api, pid), lambda s: not studio.busy(s["job"]), 3600, interval=2)
    rec["approved_version"] = version
    rec["timings"]["review_and_approve_seconds"] = round(time.monotonic() - t, 1)
    t = time.monotonic()
    report = must(req(api, "POST", f"/api/projects/{pid}/reviews", {"version": version}))
    while report["status"] in ("queued", "running"):
        if time.monotonic() - t > 1800:
            raise RuntimeError("역할 검토 시간 초과")
        time.sleep(3)
        report = must(req(api, "GET", f"/api/projects/{pid}/reviews?version={version}"))
    rec["timings"]["review_seconds"] = round(time.monotonic() - t, 1)
    agents = []
    for agent in report["agents"]:
        entries = usage_list(agent.get("usage"))
        agents.append({"role": agent["role"], "status": agent["status"], "error": agent.get("error"),
                       "attempts": len(agent.get("attempts") or []), "usage": entries, **summarize_usage(entries),
                       "findings": len((agent.get("result") or {}).get("findings", []))})
    rec["review"] = {"status": report["status"], "prompt_version": report.get("prompt_version"),
                     "model": report.get("model"), "agents": agents}


# ---- 실행 ----

def run_item(args, kind):
    api, out = args.api.rstrip("/"), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    setup_record = json.loads((out / "setup.json").read_text(encoding="utf-8"))
    ledger = Path(args.ledger)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=HERE).stdout.strip()
    for index, (case_id, text) in enumerate(requests_for(kind)):
        if args.limit is not None and index >= args.limit:
            break
        run = f"{kind}-{index:02d}-{case_id}"
        path = out / f"{run}.json"
        if path.exists():
            continue
        try:
            guard(ledger, args.cap_usd)
        except BudgetExhausted as error:
            path.write_text(json.dumps({"run": run, "status": "budget_exhausted", "error": str(error)}, ensure_ascii=False) + "\n")
            print(f"budget_exhausted {run} {error}", flush=True)
            return 3
        rec = {"run": run, "item": kind, "draft_flow": args.draft_flow, "case_id": case_id, "request": text, "repo_commit": commit,
               "health": studio.health(api), "started_at": now(), "status": "failed", "error": None,
               "rounds": [], "jobs": [], "timings": {}, "_out": str(out)}
        started = time.monotonic()
        try:
            state = (draft_generate if args.draft_flow == "generate" else draft)(api, setup_record, text, rec)
            if kind == "revise":
                revise(api, state, rec, index)
            elif kind == "review":
                role_review(api, state, rec)
            rec["status"] = "ok"
        except Exception as error:  # 실패도 기록한다
            rec["error"] = type(error).__name__ + ": " + str(error)[:500]
        rec["timings"]["total_seconds"] = round(time.monotonic() - started, 1)
        entries = [e for j in rec["jobs"] for e in j["usage"]]
        entries += [e for a in (rec.get("review") or {}).get("agents", []) for e in a["usage"]]
        rec["ledger"] = append_ledger(ledger, kind, run, entries)
        rec.pop("_out")
        path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{rec['status']} {run} {rec['timings']} usd={rec['ledger']['usd_estimate']} error={rec['error']}", flush=True)
    return 0


# ---- 요약(호출 없음) ----

def pct(values, q):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(values) - 1)
    return round(values[lo] + (values[hi] - values[lo]) * (k - lo), 1)


def summarize(out_root):
    out_root = Path(out_root)
    result = {}
    for kind, folder in (("flow", "c"), ("revise", "a"), ("review", "b")):
        runs = [json.loads(p.read_text()) for p in sorted((out_root / folder).glob(f"{kind}-*.json"))
                if not p.name.endswith(".candidates.json")]
        if not runs:
            continue
        ok = [r for r in runs if r["status"] == "ok"]
        s = {"runs": len(runs), "ok": len(ok), "failed": [{"run": r["run"], "error": r["error"]} for r in runs if r["status"] != "ok"],
             "draft_flow": sorted({r.get("draft_flow") or "conversation" for r in runs})}
        if kind == "flow":
            for key in ("discuss_seconds", "generate_seconds", "draft_total_seconds"):
                values = [r["timings"][key] for r in ok if key in r["timings"]]
                s[key] = {"p50": pct(values, 0.5), "p95": pct(values, 0.95), "min": min(values, default=None),
                          "max": max(values, default=None)}
            stages = {}
            for r in ok:
                for stage, sec in (r.get("generate_model_seconds_by_stage") or {}).items():
                    stages.setdefault(stage, []).append(sec)
            s["generate_model_seconds_by_stage_p50"] = {k: pct(v, 0.5) for k, v in stages.items()}
        if kind == "revise":
            revs = [r["revision"] for r in ok if r.get("revision")]
            done = [v for v in revs if v.get("outcome") in ("blocked", "approvable")]
            s["revisions"] = len(revs)
            s["revision_failed"] = sum(v.get("outcome") == "failed" for v in revs)
            s["blocked"] = sum(v["outcome"] == "blocked" for v in done)
            s["blocked_rate_of_proposals"] = round(s["blocked"] / len(done), 3) if done else None
            s["not_approvable_rate_incl_failed"] = round((s["blocked"] + s["revision_failed"]) / len(revs), 3) if revs else None
            s["requested_change_applied"] = sum(bool(v.get("requested_change_applied")) for v in done)
            s["any_unrequested_loss"] = sum(v["preservation"]["any_loss"] for v in done)
            s["unrequested_loss_rate"] = round(s["any_unrequested_loss"] / len(done), 3) if done else None
            checked = sum(v["preservation"]["checked_items"] for v in done)
            affected = sum(v["preservation"]["affected_items"] for v in done)
            s["item_level_loss_rate"] = round(affected / checked, 4) if checked else None
            s["revise_seconds"] = {"p50": pct([r["timings"]["revise_seconds"] for r in ok if "revise_seconds" in r["timings"]], 0.5)}
            s["by_target_kind"] = {k: sum(v["target_kind"] == k for v in revs) for k in {v["target_kind"] for v in revs}}
        if kind == "review":
            roles = {}
            for r in ok:
                for a in r["review"]["agents"]:
                    b = roles.setdefault(a["role"], {"input": [], "output": [], "seconds": [], "attempts": []})
                    b["input"].append(a["input_tokens"]); b["output"].append(a["output_tokens"])
                    b["seconds"].append(a["model_seconds"]); b["attempts"].append(a["attempts"])
            s["roles"] = {k: {"input_mean": round(sum(v["input"]) / len(v["input"])), "output_mean": round(sum(v["output"]) / len(v["output"])),
                              "model_seconds_mean": round(sum(v["seconds"]) / len(v["seconds"]), 1), "attempts": sum(v["attempts"])}
                          for k, v in sorted(roles.items())}
            per_doc = []
            for r in ok:
                gen = summarize_usage([e for j in r["jobs"] for e in j["usage"]])
                rev = summarize_usage([e for a in r["review"]["agents"] for e in a["usage"]])
                gen_tokens, rev_tokens = gen["input_tokens"] + gen["output_tokens"], rev["input_tokens"] + rev["output_tokens"]
                per_doc.append({"run": r["run"], "generation": gen, "review": rev, "review_wall_seconds": r["timings"].get("review_seconds"),
                                "review_token_share": round(rev_tokens / (gen_tokens + rev_tokens), 3),
                                "review_usd_share": round(rev["usd_estimate"] / (gen["usd_estimate"] + rev["usd_estimate"]), 3)})
            s["per_doc"] = per_doc
        result[kind] = s
    (out_root / "summary.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("register", "setup", "flow", "revise", "review", "ledger", "summarize"))
    parser.add_argument("--api")
    parser.add_argument("--out")
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--cap-usd", type=float, default=10.0)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--repository", default=MES_LOCAL,
                        help="setup: LOCAL_REPOSITORY_ROOT 아래 저장소, 또는 https://github.com/... (ref main, MES 전용 어댑터 경로)")
    parser.add_argument("--app", default="mes_fe", help="setup: 원본 UI 준비에서 고를 앱 경로")
    parser.add_argument("--analysis-paths", default="mes_fe", help="setup: 분석 우선 경로(쉼표 구분)")
    parser.add_argument("--draft-flow", choices=("conversation", "generate"), default="conversation",
                        help="초안 경로. generate 는 원본 UI 없이 직접 생성(prepare_ui=false 소스)")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "ledger":
        rows = [json.loads(x) for x in Path(args.ledger).read_text().splitlines() if x.strip()]
        by = {}
        for row in rows:
            b = by.setdefault(row["item"], {"runs": 0, "calls": 0, "input_tokens": 0, "output_tokens": 0, "usd_estimate": 0.0})
            b["runs"] += 1
            for k in ("calls", "input_tokens", "output_tokens", "usd_estimate"):
                b[k] += row[k]
        print(json.dumps(by, ensure_ascii=False, indent=2))
        return 0
    if args.command == "summarize":
        print(json.dumps(summarize(args.out), ensure_ascii=False, indent=2))
        return 0
    if args.command == "register":
        source = studio.register(args.api.rstrip("/"), "StandardMES", MES_LOCAL, ["mes_fe"])
        print(f"registered {source['id']} prepare_ui={source.get('prepare_ui')}")
        return 0
    info = studio.health(args.api.rstrip("/"))
    if any(info.get(k) != v for k, v in EXPECTED.items()):
        print(f"거부: 격리 스택 설정이 다릅니다: {info}", file=sys.stderr)
        return 2
    if not args.confirm_live:
        print("health ok; --confirm-live 없이는 진행하지 않습니다.")
        return 0
    if args.command == "setup":
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        record = setup(args.api.rstrip("/"), out, args.repository, args.app,
                       tuple(p for p in args.analysis_paths.split(",") if p))
        print(json.dumps(record["timings"], ensure_ascii=False))
        return 0
    return run_item(args, args.command)


if __name__ == "__main__":
    sys.exit(main())
