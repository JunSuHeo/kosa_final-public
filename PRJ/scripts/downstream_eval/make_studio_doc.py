"""A군(Studio) 변경 기획 문서를 격리된 Studio API로 만든다. 사람이 끼어들지 않는다.

격리 스택(서비스와 다른 Compose 프로젝트, AUTH_MODE=mock, AI_MODE=live)의 API 주소를 받는다.
실제 모델 호출이 생긴다. --confirm-live 가 없으면 health 만 확인한다.

  python scripts/downstream_eval/make_studio_doc.py --api http://127.0.0.1:8031 --task-id petstore-06 \
      --repository jpetstore --out .research/downstream-eval/pilot/petstore-06/studio.md --confirm-live

순서: 소스 등록(같은 저장소가 이미 있으면 재사용) → analyze → 스냅샷 ready(live 에서는 ui-builder 가 만든 스냅샷을 기다림) → preview → 프로젝트 생성 → 질문 처리 → 수정안 승인 → export.
질문 규칙: 일반 질문은 모든 key 에 빈 답("AI가 가정하고 바로 진행"), 중요 정책 질문은 각 질문의 첫 선택지.
질문 회차가 MAX_ROUNDS 를 넘거나 job 실패·blocking 이면 고치지 않고 실패로 기록한다.
승인 전에 --stop-worker 명령(예: docker compose ... stop worker)을 실행해 승인 후 API 명세 job 이 돌지 않게 한다.
"""

import argparse
import json
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_llm_doc import GOLDEN, REPO_ID, Refused, load_task  # noqa: E402

TOKEN = "Bearer local:downstream-eval"
MAX_ROUNDS = 3
EXPECTED = {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": "gpt-6-luna"}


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


def find_source(api, repository):
    """같은 격리 스택에 이미 등록된 같은 저장소(local, ref HEAD)의 소스. 없으면 None."""
    sources = must(request(api, "GET", "/api/sources"))
    return next((s for s in sources if s.get("can_manage") and s.get("kind") == "local"
                 and s.get("repository") == repository and s.get("ref") == "HEAD"), None)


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


def run(args):
    request_text, commit = load_task(args.task_id, args.golden)
    api = args.api.rstrip("/")
    with urllib.request.urlopen(api + "/health", timeout=10) as response:
        health = json.loads(response.read())
    if any(health.get(k) != v for k, v in EXPECTED.items()):
        raise Refused(f"격리 스택 설정이 다릅니다: {health}")
    if not args.confirm_live:
        print("health ok; --confirm-live 없이는 진행하지 않습니다.")
        return 0
    out = Path(args.out)
    record_path = out.with_suffix(".calls.json")
    if out.exists() or record_path.exists():
        raise Refused(f"{out} 또는 호출 기록이 이미 있습니다.")
    out.parent.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    record = {"task_id": args.task_id, "request": request_text, "commit": commit, "health": health,
              "started_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": None,
              "rounds": [], "timings": {}}
    try:
        source = find_source(api, args.repository) or must(request(api, "POST", "/api/sources", {
            "name": REPO_ID, "kind": "local", "repository": args.repository, "ref": "HEAD"}))
        analyze_started = time.monotonic()
        snapshot = must(request(api, "POST", f"/api/sources/{source['id']}/analyze"))
        if snapshot.get("status") == "failed":
            raise RuntimeError("analyze: " + str(snapshot.get("error")))
        if not snapshot.get("id"):
            snapshot["id"] = wait(lambda: current_snapshot_id(api, source["id"]), bool, 1800)
        path = f"/api/sources/{source['id']}/snapshots/{snapshot['id']}"
        snapshot = wait(lambda: must(request(api, "GET", path)), lambda s: s["status"] in ("ready", "failed"), 1800)
        analysis = snapshot.get("analysis") or {}
        record["snapshot"] = {k: snapshot.get(k) for k in ("status", "error", "commit_sha", "analysis_version")}
        record["snapshot"].update(knowledge_status=analysis.get("knowledge_status"),
                                  files_analyzed=len(analysis.get("manifest", [])))
        record["ui_preparation"] = snapshot.get("ui_preparation")
        record["timings"]["analysis_seconds"] = round(time.monotonic() - started, 1)
        record["timings"]["analyze_to_ready_snapshot_seconds"] = round(time.monotonic() - analyze_started, 1)
        if snapshot["status"] != "ready" or snapshot["commit_sha"] != commit:
            raise RuntimeError(f"스냅샷 {snapshot['status']} {snapshot['commit_sha']}")
        preview = must(request(api, "POST", path + "/preview", {"idea": request_text}))
        record["preview"] = {"retrieval": preview["context"].get("retrieval"), "model": preview["model"],
                             "consent_scope": preview["consent_scope"],
                             "evidence": len(preview["context"].get("evidence", []))}
        project = must(request(api, "POST", "/api/projects", {
            "idea": request_text, "source_id": source["id"], "code_snapshot_id": snapshot["id"],
            "code_consent": preview["fingerprint"], "consent_scope": preview["consent_scope"]}))
        pid, generation_started = project["id"], time.monotonic()
        record["project_id"] = pid
        while True:
            state = wait(lambda: must(request(api, "GET", f"/api/projects/{pid}")),
                         lambda s: s["job"]["status"] not in ("queued", "running"), 3600)
            job = state["job"]
            if job["status"] == "awaiting_answers":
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
                continue
            break
        record["job"] = {"status": job["status"], "stage": job.get("stage"), "error": job.get("error"),
                         "usage": job.get("usage")}
        record["timings"]["generation_seconds"] = round(time.monotonic() - generation_started, 1)
        proposal = state["proposal"]
        if job["status"] != "waiting_review" or not proposal:
            raise RuntimeError(f"job {job['status']}: {job.get('error')}")
        issues = proposal.get("issues") or []
        record["issues"] = {s: sum(i["severity"] == s for i in issues) for s in ("blocking", "warning")}
        if args.stop_worker:
            subprocess.run(shlex.split(args.stop_worker), check=True, capture_output=True)
            record["worker_stopped_before_approval"] = True
        reviewed = proposal
        if reviewed:
            token = reviewed["review_token"]
            for item in reviewed["review_items"]:
                if item["blocking"] or item["status"] == "confirmed":
                    continue
                item_path = f"/api/projects/{pid}" + f"/proposals/{reviewed['id']}/review/items/{item['id']}"
                body = {"action": "confirm", "token": token}
                token = must(request(api, "PUT", item_path, body))["token"]
        decision = request(api, "POST", f"/api/projects/{pid}/proposals/{proposal['id']}/approve",
                           {"expected_version": 0, "acknowledge_warnings": True})
        version = must(decision)["version"]
        text = must(request(api, "GET", f"/api/projects/{pid}/revisions/{version}/export?format=markdown", raw=True))
        out.write_text(text, encoding="utf-8")
        record.update(status="ok", version=version, length=len(text))
    except Exception as error:  # 실패도 기록한다
        record["error"] = type(error).__name__ + ": " + str(error)[:500]
    record["timings"]["total_seconds"] = round(time.monotonic() - started, 1)
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{record['status']} {args.task_id} length={record.get('length')} error={record['error']}")
    return 0 if record["status"] == "ok" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="격리 스택 API 주소")
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--repository", required=True, help="LOCAL_REPOSITORY_ROOT 아래 고정 커밋 체크아웃의 상대 경로")
    parser.add_argument("--out", required=True, help="Markdown 출력 경로. 호출 기록은 같은 이름의 .calls.json")
    parser.add_argument("--stop-worker", default="", help="승인 직전에 실행할 worker 중지 명령")
    parser.add_argument("--golden", default=str(GOLDEN))
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as error:
        print("거부: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
