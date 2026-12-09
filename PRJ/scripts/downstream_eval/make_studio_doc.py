"""A군(Studio) 변경 기획 문서를 격리된 Studio API로 만든다. 사람 대신 고정 규칙으로 답하고 승인한다.

격리 스택(서비스와 다른 Compose 프로젝트, AUTH_MODE=mock, AI_MODE=live, LLM_PROVIDER=openrouter,
OPENROUTER_MODEL=openai/gpt-6-luna)의 API 주소를 받는다. 실제 모델 호출이 생긴다. --confirm-live 가 없으면 health 만 확인한다.
문서 1건을 시작하기 전에 OpenRouter 누적 usage 가 OR_USAGE_CAP 이상이면 시작하지 않고 budget_exhausted 로 기록한다(종료 코드 3).
기록에는 시작 전·끝난 뒤 누적 usage 와 그 차이(같은 키의 다른 사용 포함)를 남긴다.
--provider openai: 격리 스택이 LLM_PROVIDER=openai 이고 health 모델이 EVAL_DOC_MODEL(없으면 OPENAI_MODEL)인지 확인한다.
OpenRouter 예산 가드·usage 조회는 하지 않는다. 토큰은 job usage(.calls.json 의 job·discuss)로 남는다.
과제 id 가 be-* 면 MES 백엔드 과제다(golden_v3_reviewed.json, 소스 이름 mes-backend, analysis_paths ["mes_backend"]).

  python scripts/downstream_eval/make_studio_doc.py --api http://127.0.0.1:8031 --task-id petstore-06 \
      --repository jpetstore --flow generate --out .research/downstream-eval/pilot/petstore-06/studio.md --confirm-live

흐름(--flow):
- conversation(5d29a89 화면 흐름): 소스 등록(같은 저장소가 이미 있으면 재사용) → analyze → 스냅샷 ready(live 에서는
  ui-builder 가 만든 스냅샷을 기다림) → 원본 UI 준비(앱 선택 → 어댑터 작성·격리 검증 → 승인) → 업무 게시 →
  업무 대화 시작(start_mode=conversation, 첫 대화 job) → "상세 기획 만들기"(generate job) → 질문 처리 → 검토·승인 → export.
  live 에서는 모든 새 소스가 원본 UI 준비 대상이다. jpetstore(JSP)는 준비가 unsupported 로 끝나 이 흐름으로는 문서가 없다(2026-12-09 확인).
- generate(12-06 본 평가와 같은 직접 생성): AI_MODE=mock 스택에서 --register-only 로 prepare_ui=false 소스를 먼저 등록하고,
  같은 DB 로 AI_MODE=live 재기동 뒤 실행한다. analyze → 스냅샷 ready → preview → 프로젝트 생성(start_mode=generate) →
  질문 처리 → 검토·승인 → export. 원본 UI 준비·게시·업무 대화를 거치지 않는다.

사람 단계마다 규칙 하나(모두 제품 API 로, 같은 mock 사용자가 admin 이자 기획자다):
- 앱 선택(admin): ui-activation 이 이미 고른 app_path, 없으면 후보 목록의 첫 앱(화면 기본값). 고정된 공급자·모델 그대로 전송 동의.
- 원본 UI 승인(admin): 검증 결과 passed 이면 어댑터 코드와 비교 이미지를 읽지 않고 승인. passed 가 아니면 승인하지 않고 실패.
- 업무 게시(admin): 추출된 디자인 설정을 바꾸지 않고 publication-preview 로 확인한 값 그대로 게시.
- 업무 대화: 요청 문장을 첫 메시지로 보낸다(업무 목적 기본값 improve). 대화 job 의 되묻기에는 답하지 않고,
  대화 요약(conversation_brief)이 생기면 바로 "상세 기획 만들기"(마지막 사용자 메시지로 generate job)를 누른다.
- 질문: 일반 질문은 모든 key 에 빈 답("AI가 가정하고 바로 진행"), 중요 정책 질문은 각 질문의 첫 선택지.
- 초안 검토(PR #99·#100): 검토 준비(review/prepare)를 누르고, 자동 점검 job 이 있으면 기다린다. 검토 목록에서
  답이 필요 없는 항목은 확인(confirm), 답이 필요한 항목은 첫 선택지로 변경(change) 뒤 반영(apply, 수정 job)한다.
  선택지가 없는 답 필요 항목이 남으면 실패다.
- 승인: 경고 확인(acknowledge_warnings)과 최신 검토 token 으로 승인. 제품이 거부(409)하면 실패로 남는다.
질문·검토 회차가 MAX_ROUNDS 를 넘거나 job 실패·승인 거부면 고치지 않고 실패로 기록한다.
--stop-worker 명령이 있으면 승인 직전에 실행해 승인 후 API 명세 job 이 돌지 않게 한다.
끝나면 성공·실패와 관계없이 프로젝트 상태(GET /api/projects/{id}: 대화·job·수정안 issues)를 .project.json 에 남긴다.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import or_budget  # noqa: E402
from make_llm_doc import REPO_ID, Refused, load_task  # noqa: E402

TOKEN = "Bearer local:downstream-eval"
MAX_ROUNDS = 3
UI_ACTIVE = ("queued", "resolving", "analyzing", "drafting", "building", "validating")
# 문서 생성 모델. 기본은 사전 등록 모델, 정정 7 재실행은 EVAL_DOC_MODEL=openai/gpt-6.2-sol.
EXPECTED = {"auth_mode": "mock", "ai_mode": "live", "provider": "openrouter",
            "model": os.environ.get("EVAL_DOC_MODEL", "openai/gpt-6-luna")}
MES_SOURCE = ("mes-backend", ["mes_backend"])  # be-* 과제의 소스 이름·analysis_paths


def source_target(task_id):
    """(소스 이름, analysis_paths). be-* 는 MES 백엔드, 나머지는 jpetstore."""
    return MES_SOURCE if (task_id or "").startswith("be-") else (REPO_ID, [])


def expected_health(provider, env=os.environ):
    """격리 스택 health 기대값. openai 는 EVAL_DOC_MODEL, 없으면 OPENAI_MODEL."""
    if provider == "openrouter":
        return EXPECTED
    model = env.get("EVAL_DOC_MODEL") or env.get("OPENAI_MODEL")
    if not model:
        raise Refused("--provider openai 에는 EVAL_DOC_MODEL 또는 OPENAI_MODEL 이 필요합니다.")
    return {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": model}


def answers_for(job):
    """질문 처리 규칙. (answers, question_round)."""
    partial = job.get("partial") or {}
    if partial.get("critical_questions"):
        return {q["key"]: q["options"][0] for q in job["questions"]}, partial.get("question_round")
    return {q["key"]: "" for q in job["questions"]}, None


def request(api, method, path, body=None, raw=False):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(api + path, data=data, method=method,
                                 headers={"Authorization": TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            text = response.read().decode()
            return response.status, (text if raw else json.loads(text) if text else None)
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode()[:500]


def must(result, *ok):
    status, body = result
    if status not in (ok or (200, 201)):
        raise RuntimeError(f"HTTP {status}: {body}")
    return body


def busy(job):
    """job 이 아직 진행 중인가(queued·queued_v2·running_v3 등)."""
    return job["status"].startswith(("queued", "running"))


def health(api):
    with urllib.request.urlopen(api + "/health", timeout=10) as response:
        return json.loads(response.read())


def find_source(api, repository, prepare_ui, analysis_paths=()):
    """같은 격리 스택에 이미 등록된 같은 저장소(local, ref HEAD, 같은 분석 경로·원본 UI 준비 여부)의 소스. 없으면 None."""
    sources = must(request(api, "GET", "/api/sources"))
    return next((s for s in sources if s.get("can_manage") and s.get("kind") == "local"
                 and s.get("repository") == repository and s.get("ref") == "HEAD"
                 and bool(s.get("prepare_ui")) == prepare_ui
                 and list(s.get("analysis_paths") or []) == list(analysis_paths)), None)


def register(api, name, repository, analysis_paths=()):
    """generate 흐름용 prepare_ui=false 소스를 등록한다. 제품은 AI_MODE=mock 에서만 false 를 허용한다."""
    info = health(api)
    if info.get("auth_mode") != "mock" or info.get("ai_mode") != "mock":
        raise Refused(f"등록은 AUTH_MODE=mock, AI_MODE=mock 스택에서만 합니다: {info}")
    source = find_source(api, repository, False, analysis_paths) or must(request(api, "POST", "/api/sources", {
        "name": name, "kind": "local", "repository": repository, "ref": "HEAD",
        "analysis_paths": list(analysis_paths), "prepare_ui": False}))
    if source.get("prepare_ui"):
        raise Refused(f"prepare_ui=false 로 등록되지 않았습니다: {source['id']}")
    return source


def current_snapshot_id(api, source_id):
    """live 에서는 원본 UI 준비(ui-builder)가 스냅샷을 만들어 소스에 건다. 아직이면 None."""
    sources = must(request(api, "GET", "/api/sources"))
    return next((s.get("current_snapshot_id") for s in sources if s["id"] == source_id), None)


def wait(fn, done, timeout, interval=5):
    started = time.monotonic()
    while True:
        value = fn()
        if done(value):
            return value
        if time.monotonic() - started > timeout:
            raise RuntimeError("시간 초과")
        time.sleep(interval)


def prepare_ui(api, source_id, record, app=None):
    """원본 UI 준비를 admin 규칙(모듈 docstring)으로 끝낸다. 이미 ready 면 아무것도 바꾸지 않는다.
    app 을 주면 그 앱을 고른다(paid_metrics.py 의 MES mes_fe)."""
    path = f"/api/sources/{source_id}/ui-activation"
    info = record["ui_activation"] = {"automated_admin_steps": [], "timings": {}}
    started = time.monotonic()
    detail = wait(lambda: must(request(api, "GET", path)), lambda d: d["status"] not in UI_ACTIVE, 1800)
    info["timings"]["snapshot_to_settled_seconds"] = round(time.monotonic() - started, 1)
    if detail["status"] == "app_selection":
        app = app or detail["app_path"] or next((a["path"] for a in detail["apps"]), None)
        must(request(api, "POST", path + "/select-app", {
            "setup_id": detail["workflow_id"], "app_path": app, "provider": detail["model"]["provider"],
            "model": detail["model"]["model"], "consent": True}))
        info["automated_admin_steps"].append({"step": "select_app", "app_path": app,
                                              "apps": [a["path"] for a in detail["apps"]]})
        selected = time.monotonic()
        detail = wait(lambda: must(request(api, "GET", path)), lambda d: d["status"] not in UI_ACTIVE, 3600)
        info["timings"]["app_selection_to_review_seconds"] = round(time.monotonic() - selected, 1)
    info["validation"] = {k: (detail.get("validation") or {}).get(k) for k in ("passed", "total", "verified")}
    if detail["status"] == "review" and info["validation"]["passed"]:
        must(request(api, "POST", path + "/approve", {
            "setup_id": detail["workflow_id"], "adapter_hash": detail["adapter_hash"],
            "validation_hash": detail["validation_hash"], "confirmed_original": True}))
        info["automated_admin_steps"].append({"step": "approve", "adapter_hash": detail["adapter_hash"]})
        detail = must(request(api, "GET", path))
    info.update(final_status=detail["status"], error=detail.get("error"), setup_id=detail.get("workflow_id"))
    if detail["status"] != "ready":
        raise RuntimeError(f"원본 UI 준비 {detail['status']}: {detail.get('error')}")


def publish(api, source_id, snapshot_id, record):
    """게시 규칙: 추출된 디자인 설정을 바꾸지 않고 확인한 값 그대로 게시한다."""
    path = f"/api/sources/{source_id}/snapshots/{snapshot_id}/publication-preview"
    shown = must(request(api, "POST", path, {}))
    confirmed = must(request(api, "POST", path, {"design_profile": shown["design_profile"]}))
    publication = must(request(api, "POST", f"/api/sources/{source_id}/publish", {
        "snapshot_id": snapshot_id, "fingerprint": confirmed["fingerprint"],
        "design_profile": confirmed["design_profile"], "consent_scope": confirmed["consent_scope"],
        "model": confirmed["model"]}))
    record["publication"] = {"id": publication["id"], "consent_scope": confirmed["consent_scope"],
                             "model": confirmed["model"], "retrieval": confirmed["context"].get("retrieval"),
                             "evidence": len(confirmed["context"].get("evidence", []))}
    return publication


def analyzed_snapshot(api, source, commit, record):
    """analyze 를 눌러 ready 스냅샷을 받는다. 고정 커밋이 아니면 실패."""
    started = time.monotonic()
    snapshot = must(request(api, "POST", f"/api/sources/{source['id']}/analyze"))
    if snapshot.get("status") == "failed":
        raise RuntimeError("analyze: " + str(snapshot.get("error")))
    if not snapshot.get("id"):
        snapshot["id"] = wait(lambda: current_snapshot_id(api, source["id"]), bool, 1800)
    path = f"/api/sources/{source['id']}/snapshots/{snapshot['id']}"
    snapshot = wait(lambda: must(request(api, "GET", path)), lambda s: s["status"] in ("ready", "failed"), 1800)
    analysis = snapshot.get("analysis") or {}
    record["snapshot"] = {k: snapshot.get(k) for k in ("id", "status", "error", "commit_sha", "analysis_version")}
    record["snapshot"].update(knowledge_status=analysis.get("knowledge_status"),
                              files_analyzed=len(analysis.get("manifest", [])))
    record["ui_preparation"] = snapshot.get("ui_preparation")
    record["timings"]["analyze_to_ready_snapshot_seconds"] = round(time.monotonic() - started, 1)
    if snapshot["status"] != "ready" or snapshot["commit_sha"] != commit:
        raise RuntimeError(f"스냅샷 {snapshot['status']} {snapshot['commit_sha']}")
    return snapshot


def project_state(api, pid):
    return must(request(api, "GET", f"/api/projects/{pid}"))


def answer_questions(api, pid, record):
    """job 이 끝날 때까지 기다리며 질문 회차마다 질문 규칙으로 답한다. 끝난 프로젝트 상태를 돌려준다."""
    while True:
        state = wait(lambda: project_state(api, pid), lambda s: not busy(s["job"]), 3600)
        job = state["job"]
        if job["status"] != "awaiting_answers":
            return state
        if len(record["rounds"]) >= MAX_ROUNDS:
            raise RuntimeError("질문 회차 상한 초과")
        answers, round_id = answers_for(job)
        record["rounds"].append({"critical": bool(job["partial"].get("critical_questions")),
                                 "questions": [{k: q.get(k) for k in ("key", "title", "options")}
                                               for q in job["questions"]], "answers": answers})
        body = {"base_version": 0, "answers": answers}
        if round_id:
            body["question_round"] = round_id
        must(request(api, "POST", f"/api/projects/{pid}/jobs/{job['id']}/answers", body))
        time.sleep(2)


def generate_draft(api, source, snapshot, request_text, record):
    """generate 흐름: preview → 프로젝트 생성(start_mode=generate) → 질문 처리. 끝난 프로젝트 상태."""
    path = f"/api/sources/{source['id']}/snapshots/{snapshot['id']}"
    preview = must(request(api, "POST", path + "/preview", {"idea": request_text}))
    record["preview"] = {"retrieval": preview["context"].get("retrieval"), "model": preview["model"],
                         "consent_scope": preview["consent_scope"],
                         "evidence": len(preview["context"].get("evidence", []))}
    project = must(request(api, "POST", "/api/projects", {
        "idea": request_text, "source_id": source["id"], "code_snapshot_id": snapshot["id"],
        "code_consent": preview["fingerprint"], "consent_scope": preview["consent_scope"]}))
    record["project_id"] = project["id"]
    started = time.monotonic()
    state = answer_questions(api, project["id"], record)
    record["timings"]["generation_seconds"] = round(time.monotonic() - started, 1)
    return state


def converse(api, source, snapshot, request_text, record, app_path=None):
    """conversation 흐름: 원본 UI 준비 → 게시 → 업무 대화 → 상세 기획 만들기 → 질문 처리. 끝난 프로젝트 상태."""
    prepare_ui(api, source["id"], record, app_path)
    publication = publish(api, source["id"], snapshot["id"], record)
    project = must(request(api, "POST", "/api/projects", {
        "idea": request_text, "source_id": source["id"], "code_snapshot_id": publication["snapshot_id"],
        "source_publication_id": publication["id"], "start_mode": "conversation", "planning_intent": "improve"}))
    pid, discuss_started = project["id"], time.monotonic()
    record["project_id"] = pid
    record["turns"] = [{"kind": "message", "text": request_text}]
    state = wait(lambda: project_state(api, pid), lambda s: not busy(s["job"]), 3600)
    discuss = state["job"]
    record["discuss"] = {"status": discuss["status"], "error": discuss.get("error"), "usage": discuss.get("usage"),
                         "prompt_version": discuss.get("prompt_version"),
                         "questions": [q.get("title") for q in
                                       (discuss["partial"].get("discussion") or {}).get("questions", [])]}
    record["timings"]["discuss_seconds"] = round(time.monotonic() - discuss_started, 1)
    if discuss["status"] != "completed" or not state["project"].get("conversation_brief"):
        raise RuntimeError(f"대화 job {discuss['status']}: {discuss.get('error')}")
    users = [m["content"] for m in state["messages"] if m["role"] == "user"]
    draft_request = users[-1] if users else state["project"]["idea"]
    must(request(api, "POST", f"/api/projects/{pid}/jobs", {
        "base_version": 0, "kind": "generate", "request": draft_request, "target_id": None,
        "base_proposal_id": (state["proposal"] or {}).get("id")}))
    record["turns"].append({"kind": "generate", "request": draft_request})
    started = time.monotonic()
    state = answer_questions(api, pid, record)
    record["timings"]["generation_seconds"] = round(time.monotonic() - started, 1)
    return state


def review_and_approve(api, pid, record, stop_worker=""):
    """초안 검토 규칙(모듈 docstring)으로 검토 목록을 끝내고 승인한다. 승인된 버전."""
    review = record["review"] = {"steps": []}
    base = f"/api/projects/{pid}/proposals"
    for _ in range(2 * MAX_ROUNDS + 1):
        state = answer_questions(api, pid, record)
        job, proposal = state["job"], state["proposal"]
        if job["status"] != "waiting_review" or not proposal:
            raise RuntimeError(f"job {job['status']}: {job.get('error')}")
        if proposal["review_needs_preparation"]:
            must(request(api, "POST", f"{base}/{proposal['id']}/review/prepare"))
            review["steps"].append({"step": "prepare", "proposal_id": proposal["id"]})
            time.sleep(2)
            continue
        token, changed, confirmed = proposal["review_token"], [], 0
        for item in proposal["review_items"]:
            if item["status"] in ("confirmed", "queued"):
                continue
            if item["blocking"]:
                if not item.get("choices"):
                    raise RuntimeError("선택지 없는 답 필요 검토 항목: " + str(item.get("question"))[:300])
                body = {"action": "change", "answer": item["choices"][0], "token": token}
                changed.append({"question": item.get("question"), "answer": item["choices"][0]})
            else:
                body = {"action": "confirm", "token": token}
                confirmed += 1
            token = must(request(api, "PUT", f"{base}/{proposal['id']}/review/items/{item['id']}", body))["token"]
        if changed:
            if sum(s["step"] == "apply" for s in review["steps"]) >= MAX_ROUNDS:
                raise RuntimeError("검토 반영 회차 상한 초과")
            must(request(api, "POST", f"{base}/{proposal['id']}/review/apply", {"id": str(uuid4()), "token": token}))
            review["steps"].append({"step": "apply", "proposal_id": proposal["id"], "confirmed": confirmed,
                                    "answers": changed})
            time.sleep(2)
            continue
        review["steps"].append({"step": "confirm", "proposal_id": proposal["id"], "confirmed": confirmed})
        break
    else:
        raise RuntimeError("검토 회차 상한 초과")
    issues = proposal.get("issues") or []
    record["issues"] = {s: sum(i["severity"] == s for i in issues) for s in ("blocking", "warning")}
    review["validation"] = proposal.get("validation")
    if stop_worker:
        subprocess.run(shlex.split(stop_worker), check=True, capture_output=True)
        record["worker_stopped_before_approval"] = True
    decision = request(api, "POST", f"{base}/{proposal['id']}/approve",
                       {"expected_version": 0, "acknowledge_warnings": True, "review_token": token})
    return must(decision)["version"]


def openrouter_usage():
    try:
        return or_budget.usage(os.environ["OPENROUTER_API_KEY"])
    except Exception:  # 기록용. 실패해도 문서 결과는 그대로 둔다
        return None


def run(args, check_budget=or_budget.check, read_usage=openrouter_usage):
    api = args.api.rstrip("/")
    name, analysis_paths = source_target(args.task_id)
    provider = getattr(args, "provider", "openrouter")
    if args.register_only:
        source = register(api, name, args.repository, analysis_paths)
        print(f"registered {source['id']} prepare_ui={source.get('prepare_ui')}")
        return 0
    if not (args.task_id and args.out):
        raise Refused("--task-id 와 --out 이 필요합니다.")
    request_text, commit = load_task(args.task_id, args.golden)
    info = health(api)
    if any(info.get(k) != v for k, v in expected_health(provider).items()):
        raise Refused(f"격리 스택 설정이 다릅니다: {info}")
    if not args.confirm_live:
        print("health ok; --confirm-live 없이는 진행하지 않습니다.")
        return 0
    out = Path(args.out)
    record_path = out.with_suffix(".calls.json")
    if out.exists() or record_path.exists():
        raise Refused(f"{out} 또는 호출 기록이 이미 있습니다.")
    conversation = args.flow == "conversation"
    source = find_source(api, args.repository, conversation, analysis_paths)
    if not source and not conversation:
        raise Refused("prepare_ui=false 소스가 없습니다. AI_MODE=mock 스택에서 --register-only 로 먼저 등록하세요.")
    record = {"task_id": args.task_id, "flow": args.flow, "provider": provider, "request": request_text, "commit": commit, "health": info,
              "started_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": None,
              "rounds": [], "timings": {}}
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        if provider == "openrouter":
            record["openrouter_usage_before"] = check_budget()
    except ValueError as error:
        raise Refused(str(error))
    except or_budget.BudgetExhausted as error:
        record.update(status="budget_exhausted", error=str(error))
        record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"budget_exhausted {args.task_id} {error}")
        return 3
    started = time.monotonic()
    try:
        source = source or must(request(api, "POST", "/api/sources", {
            "name": name, "kind": "local", "repository": args.repository, "ref": "HEAD",
            "analysis_paths": analysis_paths}))
        snapshot = analyzed_snapshot(api, source, commit, record)
        draft = converse if conversation else generate_draft
        draft(api, source, snapshot, request_text, record, **({"app_path": getattr(args, "app_path", None)} if conversation else {}))
        state = project_state(api, record["project_id"])
        job = state["job"]
        record["job"] = {"status": job["status"], "stage": job.get("stage"), "error": job.get("error"),
                         "usage": job.get("usage"), "prompt_version": job.get("prompt_version"),
                         "pipeline_version": job["partial"].get("pipeline_version")}
        version = review_and_approve(api, record["project_id"], record, args.stop_worker)
        pid = record["project_id"]
        text = must(request(api, "GET", f"/api/projects/{pid}/revisions/{version}/export?format=markdown", raw=True))
        out.write_text(text, encoding="utf-8")
        record.update(status="ok", version=version, length=len(text))
    except Exception as error:  # 실패도 기록한다
        record["error"] = type(error).__name__ + ": " + str(error)[:500]
    if record.get("project_id"):
        status, bundle = request(api, "GET", f"/api/projects/{record['project_id']}")
        out.with_suffix(".project.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    record["timings"]["total_seconds"] = round(time.monotonic() - started, 1)
    if provider == "openrouter":
        record["openrouter_usage_after"] = read_usage()
    if record.get("openrouter_usage_after") is not None:
        record["openrouter_usage_delta"] = round(record["openrouter_usage_after"] - record["openrouter_usage_before"], 6)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{record['status']} {args.task_id} length={record.get('length')} error={record['error']}")
    return 0 if record["status"] == "ok" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="격리 스택 API 주소")
    parser.add_argument("--task-id")
    parser.add_argument("--repository", required=True, help="LOCAL_REPOSITORY_ROOT 아래 고정 커밋 체크아웃의 상대 경로")
    parser.add_argument("--out", help="Markdown 출력 경로. 호출 기록은 같은 이름의 .calls.json")
    parser.add_argument("--flow", choices=("conversation", "generate"), default="conversation")
    parser.add_argument("--app-path", help="원본 UI 준비에서 고를 앱 경로(없으면 후보의 첫 앱)")
    parser.add_argument("--register-only", action="store_true",
                        help="AI_MODE=mock 스택에 generate 흐름용 prepare_ui=false 소스만 등록한다")
    parser.add_argument("--stop-worker", default="", help="승인 직전에 실행할 worker 중지 명령")
    parser.add_argument("--provider", choices=("openrouter", "openai"), default="openrouter",
                        help="격리 스택의 LLM_PROVIDER. openai 면 OpenRouter 예산 가드·usage 조회를 하지 않는다")
    parser.add_argument("--golden", help="기본: 과제 id 로 고른 골든셋(be-* 는 golden_v3_reviewed.json)")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as error:
        print("거부: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
