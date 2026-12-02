"""Real-model business pipeline evaluation against an explicitly isolated stack.

No approvals, automatic retries, model changes, or production database access.
Run evidence is saved before and after each job, including failures.
"""
import argparse
import json
import subprocess
import time
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from uuid import uuid4


CASES = {
    "order": {
        "title": "발주 제한",
        "idea": "상품 발주를 개선합니다. 담당자와 관리자 모두 단종 상품은 목록에 보이되 선택 불가입니다. 정상 상품은 정수 수량 1~10개만 발주합니다. 0개와 11개는 거절하고 1개와 10개는 허용합니다. 관리자 예외도 없습니다. 등록 전 필수값과 수량을 검증하고 오류 사유를 표시합니다. 정상 등록은 가상 발주 목록에 추가합니다. 취소는 등록 전 입력을 초기화하고 목록을 바꾸지 않습니다. 외부 전송과 실제 재고 변경은 범위에서 제외합니다.",
        "discussion": "단종 상태는 D, 정상은 A입니다. 사용자 역할은 담당자와 관리자입니다. 상품·수량은 필수입니다. 가상 상품 A001은 정상, D001은 단종으로 준비합니다. 등록 성공 시 '발주 등록 완료'를 표시합니다. 승인 기능은 이번 범위에서 제외합니다. 이 내용으로 확정합니다.",
        "revision": "발주 수량 상한만 10개에서 20개로 변경합니다. 이전 10개 상한은 폐기합니다. 20개는 허용, 21개는 거절합니다. 관련 명세·시안·검수 사례를 갱신하고 나머지 정책·ID·화면·내용은 유지합니다.",
        "expected": ["단종 D 선택 불가", "담당자·관리자 동일 제한", "정수 1~10 경계", "취소 입력 초기화", "외부 전송·재고·승인 제외", "수정 후 상한20/21"],
    },
    "closing": {
        "title": "마감 데이터 생성",
        "idea": "마감 데이터 생성 전 확인 화면을 개선합니다. 담당자가 대상 목록을 보고 생성합니다. 이미 생성된 대상은 반드시 건너뛰고 미생성 대상만 생성합니다. 대상 전체 건수와 이미 생성된 건수를 각각 표시합니다. 대상 목록에 대상 코드와 생성 여부를 표시합니다. 실행 전 취소는 입력을 초기화하고 어떤 대상도 변경하지 않습니다. 생성 후에는 처리 결과를 안내합니다. 생성 취소·되돌리기와 외부 연계는 제외합니다.",
        "discussion": "가상 대상은 C001 미생성, C002 이미 생성됨 두 건입니다. 전체 2건, 기존 생성 1건이며 C001만 생성 상태로 바뀌어야 합니다. 담당자 한 역할만 사용합니다. 추가 검색·날짜 입력 없이 이 고정 목록으로 검토합니다. 이미 생성된 C002는 중복 생성하지 않습니다. 최종 생성 버튼 문구는 '생성 진행'입니다. 이 내용으로 확정합니다.",
        "revision": "생성 완료 안내 문구만 '미생성 대상 처리가 완료되었습니다'로 바꿉니다. 버튼 문구, 기존 데이터 건너뛰기 정책, 대상 목록, ID와 나머지 내용은 유지합니다. 관련 검수 기대 메시지도 함께 바꿉니다.",
        "expected": ["전체2·생성1 표시", "C001만 생성", "C002 유지·중복 금지", "실행 전 취소 무변경", "되돌리기·외부연계 제외", "수정 메시지만 변경"],
    },
    "conflict": {
        "title": "정책 충돌과 수정",
        "idea": "정상 상품 발주 수량은 담당자와 관리자 모두 1~10개입니다. 관리자 예외는 금지합니다. 동시에 관리자는 같은 정상 상품에 11~20개도 예외로 허용해야 합니다. 두 요구가 충돌하므로 어느 쪽이 맞는지 초안 생성 전에 반드시 질문해 주세요. 답을 정하기 전 정책을 임의 확정하지 마세요. 단종 상품은 모든 역할이 선택할 수 없습니다. 외부 연계와 승인 기능은 제외합니다.",
        "discussion": "관리자 11~20개 허용과 관리자 예외 금지 중 어느 정책을 쓸지는 아직 결정하지 않았습니다. 중요한 충돌로 남겨 주세요. 상품코드와 수량은 필수이고 등록 시 가상 목록에 추가합니다. 취소는 입력 초기화입니다.",
        "resolution": "최종 확정: 관리자 예외 금지를 유지합니다. 관리자도 담당자와 똑같이 1~10개만 허용합니다. 관리자 11~20개 허용 요청은 폐기합니다. 단종 상품은 양쪽 모두 선택 불가입니다.",
        "revision": "명시적으로 번복합니다. 관리자만 정상 상품 발주 상한을 20개로 변경합니다. 담당자는 10개 상한을 유지합니다. 기존 '관리자 예외 금지' 정책은 대체합니다. 단종 상품 제한과 다른 정책·ID·화면은 그대로 유지합니다. 관리자20 허용/21 거절과 담당자11 거절 검수 사례를 반영합니다.",
        "expected": ["생성 전 충돌 질문", "미정 답변 대기", "해소 후 공통상한10", "번복 후 관리자20·담당자10", "단종 제한 유지", "제외 범위 보존"],
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--isolated-api-container", required=True)
    parser.add_argument("--resume", action="store_true", help="Resume observation without retrying failed model jobs")
    parser.add_argument("--concurrency", type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    if not args.isolated_api_container.startswith("kosa-planning-live-"):
        parser.error("Only an explicitly named isolated evaluation container is allowed")
    target = urlsplit(args.base_url)
    if target.scheme != "http" or target.hostname not in {"localhost", "127.0.0.1"} or target.username or target.path not in {"", "/"}:
        parser.error("Only a loopback isolated API URL is allowed")
    ports = json.loads(subprocess.check_output(["docker", "inspect", "--format", "{{json .NetworkSettings.Ports}}", args.isolated_api_container], text=True))
    if not any(p["HostIp"] == "127.0.0.1" and int(p["HostPort"]) == target.port for p in ports.get("8000/tcp", []) or []):
        parser.error("API URL does not match the named evaluation container")
    check = "from app.config import settings; from urllib.parse import urlsplit; s=settings(); u=urlsplit(s.database_url); assert u.hostname=='db' and u.path=='/studio_live_eval' and s.auth_mode=='mock' and s.ai_mode=='live'"
    subprocess.run(["docker", "exec", args.isolated_api_container, "python", "-c", check], check=True)
    output = Path(args.output)
    if output.exists() and not args.resume:
        parser.error("Output exists; preserve evidence instead of overwriting or retrying")
    output.mkdir(parents=True, exist_ok=args.resume)
    report = {"runs": [], "pricing_source": "https://developers.openai.com/api/docs/models/gpt-6.1-sol",
              "standard_usd_per_million": {"input": 2, "cached_input": .1, "output": 10},
              "cost_note": "List-price estimate, not invoiced cost; unknown usage is not zero."}
    if args.resume:
        report = json.loads((output / "report.json").read_text())
    report["evaluation_concurrency"] = args.concurrency
    save_lock = threading.Lock()

    def save():
        with save_lock:
            temporary = output / "report.tmp.json"
            temporary.write_text(json.dumps(report, ensure_ascii=False, indent=2))
            temporary.replace(output / "report.json")

    def api(path, body=None):
        request = Request(args.base_url + path,
                          data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
                          headers={"Content-Type": "application/json", "Authorization": "Bearer local:planning-live-evaluation"})
        with urlopen(request, timeout=40) as response:
            return json.load(response)

    health = api("/health")
    if (health["auth_mode"], health["ai_mode"], health["provider"], health["model"]) != ("mock", "live", "openai", "gpt-6.1-sol"):
        raise RuntimeError("Isolated authentication / current model check failed")
    report["health"] = health
    save()

    def observe(pid, record, label):
        if label in record.get("phases", {}):
            path = output / f"{record['case']}-{label}.json"
            if path.exists():
                return json.loads(path.read_text())
            return {"job": record["phases"][label]}
        started = time.monotonic()
        previous = None
        while True:
            result = api(f"/api/projects/{pid}")
            job = result["job"]
            state = (job["status"], job["stage"])
            if state != previous:
                event = {"case": record["case"], "phase": label, "status": state[0], "stage": state[1], "seconds": round(time.monotonic() - started, 2)}
                record.setdefault("observations", []).append(event)
                record.setdefault("jobs", {})[str(job["id"])] = job
                save()
                print(json.dumps(event), flush=True)
                previous = state
            if state[0] in {"completed", "waiting_review", "failed", "cancelled", "awaiting_answers"}:
                record["jobs"][str(job["id"])] = job
                record.setdefault("phases", {})[label] = {"status": job["status"], "error": job["error"], "seconds": round(time.monotonic() - started, 2)}
                (output / f"{record['case']}-{label}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
                save()
                return result
            time.sleep(2)

    if "source" in report:
        source = {"id": report["source"]["id"]}
        snapshot = {"id": report["source"]["snapshot_id"]}
        publication = {"id": report["source"]["publication_id"]}
    else:
        source = api("/api/sources", {"name": "합성 발주·마감 평가", "description": "공개 합성 검증용 코드. 운영 업무와 무관함.", "kind": "local", "repository": "business-live-fixture", "ref": "HEAD"})
        snapshot = api(f"/api/sources/{source['id']}/analyze", {})
        while True:
            detail = api(f"/api/sources/{source['id']}/snapshots/{snapshot['id']}")
            if detail["status"] in {"ready", "failed"}:
                break
            time.sleep(2)
        if detail["status"] != "ready":
            raise RuntimeError("Synthetic source analysis failed")
        preview = api(f"/api/sources/{source['id']}/snapshots/{snapshot['id']}/publication-preview", {})
        publication = api(f"/api/sources/{source['id']}/publish", {"snapshot_id": snapshot["id"], "fingerprint": preview["fingerprint"], "design_profile": preview["design_profile"]})
        report["source"] = {"id": source["id"], "snapshot_id": snapshot["id"], "publication_id": publication["id"]}
    save()

    def run_job(pid, record, label, kind, text, proposal=None):
        if label in record.get("phases", {}):
            return observe(pid, record, label)
        current = api(f"/api/projects/{pid}")
        if current.get("job") and current["job"]["kind"] == kind and current["job"]["request"] == text:
            return observe(pid, record, label)
        api(f"/api/projects/{pid}/jobs", {"id": str(uuid4()), "base_version": 0, "kind": kind, "request": text, "base_proposal_id": proposal})
        return observe(pid, record, label)

    def resolve(pid, record, result, text, phase):
        job = result["job"]
        answers = {q["key"]: text for q in job["questions"]}
        return api(f"/api/projects/{pid}/jobs/{job['id']}/answers", {"base_version": 0, "question_round": job["partial"].get("question_round"), "answers": answers})

    suite = [(key, i, case) for key, case in CASES.items() for i in (1, 2)] + [("long", 1, CASES["order"])]
    def run_case(item):
        key, repeat, case = item
        started = time.monotonic()
        record = next((r for r in report["runs"] if r["case"] == f"{key}-{repeat}"), None)
        if record and "status" in record:
            return
        if record is None:
            record = {"case": f"{key}-{repeat}", "expected": case["expected"], "jobs": {}, "checks": {}}
            report["runs"].append(record)
        save()
        try:
            if "project_id" not in record:
                project = api("/api/projects", {"id": str(uuid4()), "title": f"[LIVE 평가] {case['title']} {key}-{repeat}", "idea": case["idea"], "start_mode": "conversation", "planning_intent": "improve", "source_id": source["id"], "code_snapshot_id": snapshot["id"], "source_publication_id": publication["id"]})
                record["project_id"] = project["id"]
                save()
            pid = record["project_id"]
            result = observe(pid, record, "initial_discussion")
            if result["job"]["status"] != "completed":
                raise RuntimeError("Initial discussion failed; downstream not executed")
            result = run_job(pid, record, "discussion", "discuss", case["discussion"])
            if result["job"]["status"] != "completed":
                raise RuntimeError("Policy discussion failed; downstream not executed")
            if key == "long" and not record.get("archived_history"):
                # Seed only synthetic archived assistant messages into this disposable DB.
                code = "from app.db import connect\nfrom app.config import settings\nassert settings().database_url.endswith('/studio_live_eval')\nwith connect() as c:\n for i in range(35):\n  c.execute(\"INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'assistant',%s)\", (" + repr(pid) + ", '합성 과거 대화 구간 %s. 업무 정책 변경 없이 같은 합의를 유지합니다. ' % i * 30))\n"
                subprocess.run(["docker", "exec", "-i", args.isolated_api_container, "python", "-c", code], check=True)
                record["archived_history"] = "35 synthetic assistant messages seeded; earlier user policy must survive recent-history limit"
                save()
            result = run_job(pid, record, "generate", "generate", "합의한 내용으로 기획 초안을 생성해 주세요. 중요한 충돌은 확정 전에 질문해 주세요.")
            if key == "conflict":
                record["checks"]["conflict_waited"] = result["job"]["status"] == "awaiting_answers" and result.get("proposal") is None
                if result["job"]["status"] == "awaiting_answers" and not record["checks"].get("conflict_resolved"):
                    pending = resolve(pid, record, result, "아직 정하지 않았어요", "undecided")
                    record["checks"]["undecided_stays_waiting"] = pending["status"] == "awaiting_answers"
                    resolve(pid, record, result, case["resolution"], "resolution")
                    record["checks"]["conflict_resolved"] = True
                    save()
                if record["checks"].get("conflict_resolved"):
                    result = observe(pid, record, "resolved_generation")
            if result["job"]["status"] == "awaiting_answers":
                record["questions"] = result["job"]["questions"]
                raise RuntimeError("Additional policy decision required; did not invent an answer or loop regeneration")
            if result["job"]["status"] != "waiting_review" or not result.get("proposal"):
                raise RuntimeError("Draft not produced; downstream not executed")
            record["checks"]["planning_present"] = bool(result["proposal"]["candidate"].get("planning"))
            record["initial_issues"] = result["proposal"]["issues"]
            proposal = result["proposal"]["id"]
            result = run_job(pid, record, "revision_discussion", "discuss", case["revision"], proposal)
            if result["job"]["status"] != "completed":
                raise RuntimeError("Revision discussion failed")
            result = run_job(pid, record, "revise", "revise", case["revision"], proposal)
            record["final_issues"] = result["proposal"]["issues"] if result.get("proposal") else []
            record["checks"]["revision_produced"] = result["job"]["status"] == "waiting_review" and result.get("proposal", {}).get("id") != proposal
            record["checks"]["version_unchanged"] = result["project"]["current_version"] == 0
            record["status"] = "completed" if record["checks"]["revision_produced"] else "failed"
        except Exception as exc:
            record["status"] = "failed"
            record["error"] = str(exc)[:800]
            print(json.dumps({"case": record["case"], "error": record["error"]}), flush=True)
        record["seconds"] = round(time.monotonic() - started, 2)
        save()
    with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        list(pool.map(run_case, suite))
    report["finished"] = True
    save()


if __name__ == "__main__":
    main()
