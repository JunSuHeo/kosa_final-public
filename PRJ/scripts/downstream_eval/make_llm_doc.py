"""B군(단독 LLM) 변경 기획 문서를 한 번의 모델 호출로 만든다.

실행 위치: PRJ/ (또는 아무 곳). OpenRouter(compare_baseline.post_openrouter, openai/gpt-6-luna)를 호출한다.
실제 호출은 비용이 든다. --confirm-live, OPENROUTER_API_KEY, OR_USAGE_CAP 이 없으면 호출하지 않는다.
호출 전 OpenRouter 누적 usage 가 OR_USAGE_CAP 이상이면 호출하지 않고 budget_exhausted 로 기록한다(종료 코드 3).

  backend/.venv/bin/python scripts/downstream_eval/make_llm_doc.py --task-id petstore-06 \
      --repo /path/to/jpetstore --studio-doc .research/downstream-eval/pilot/petstore-06/studio.md \
      --out .research/downstream-eval/pilot/petstore-06/llm.md --dry-run
  ... --confirm-live      # 실제 호출 1회

길이 상한은 같은 과제 A군(Studio) 문서의 길이다. "## 코드 근거" 구간의 인용 줄(4칸 들여쓰기)을 뺀 문자 수.
B군 문서도 같은 방식으로 잰다. 고정 헤딩(OUTLINE)이 A군 문서와 다르면 호출하지 않는다.
규칙: 재시도 없음. 길이 상한을 넘으면 잘라내지 않고 실패로 기록한다. 이미 출력 파일이 있으면 호출하지 않는다.
"""

import argparse
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import or_budget  # noqa: E402

GOLDEN = HERE.parent / "knowledge_retrieval" / "golden.json"
TEMPLATE = HERE / "llm_doc_template.md"
DEFAULT_MODEL = "openai/gpt-6-luna"
MAX_TOKENS = 16_000
REASONING_EFFORT = "low"  # A군(Studio)의 단계별 추론 강도와 같다. JS 결정 2026-12-06
REPO_ID = "jpetstore"
HANDOFF_HEADING = "# 코딩 도구 인계"
EVIDENCE_HEADING = "## 코드 근거"
# Studio export(main.py markdown + source_review.py source_markdown)의 고정 헤딩. 첫 "# {PRD 제목}" 과
# 항목마다 바뀌는 "## ..." 헤딩은 내용이라 비교하지 않는다. 두 문서 모두 이 순서여야 한다.
# start_mode=generate 프로젝트에는 snapshot.planning 이 없어 "# 업무 정책"·"# 확인 필요"·"# 검수 시나리오" 가 없다.
OUTLINE = [
    "# 요구사항", "# 기능명세", "# 유저플로우", "# 와이어프레임", HANDOFF_HEADING, "## 현재 동작", "## 변경 후 동작", "## 확정 정책",
    "## 유지 조건", "## 예외", "## 추정", "## 미결정", "## 적용 목록", "## 구현 순서", "## 수용 테스트",
    EVIDENCE_HEADING,
]


class Refused(Exception):
    pass


def load_task(task_id, golden=GOLDEN):
    data = json.loads(Path(golden).read_text(encoding="utf-8"))
    repo = next(r for r in data["repos"] if r["id"] == REPO_ID)
    case = next((c for c in data["cases"] if c["id"] == task_id and c["repo"] == REPO_ID), None)
    if case is None:
        raise Refused(f"golden.json 에 {REPO_ID} 과제 {task_id} 가 없습니다.")
    return case["request"], repo["commit"]


def measured_length(text):
    """문서 길이. "# 코딩 도구 인계" 뒤 "## 코드 근거" 구간의 인용 줄(4칸 들여쓰기)만 뺀 문자 수."""
    handoff = text.find("\n" + HANDOFF_HEADING + "\n")
    start = text.find("\n" + EVIDENCE_HEADING + "\n", handoff) if handoff >= 0 else -1
    if start < 0:
        return len(text)
    tail = text[start:].split("\n")
    return start + len("\n".join(line for line in tail if not line.startswith("    ")))


def outline(text):
    """고정 헤딩 순서. 첫 줄 PRD 제목 이후 "# " 헤딩 전부와 인계 구간의 "## " 헤딩."""
    found, handoff = [], False
    for line in text.split("\n"):
        if line.startswith("# "):
            handoff = line == HANDOFF_HEADING
            found.append(line)
        elif handoff and line.startswith("## "):
            found.append(line)
    return found[1:] if found and found[0] not in OUTLINE else found


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True).stdout


def list_files(repo, commit):
    """git ls-files 전체에서 바이너리(앞 8000바이트에 NUL)를 뺀 경로. 저장소 HEAD 는 고정 커밋이어야 한다."""
    head = git(repo, "rev-parse", "HEAD").decode().strip()
    if head != commit:
        raise Refused(f"저장소 HEAD {head[:8]} 가 고정 커밋 {commit[:8]} 와 다릅니다.")
    paths = [p for p in git(repo, "ls-files", "-z").decode().split("\0") if p]
    text = []
    for path in sorted(paths):
        with open(Path(repo) / path, "rb") as handle:
            if b"\0" not in handle.read(8000):
                text.append(path)
    return text


def build_prompt(request, commit, files, max_chars, template=TEMPLATE):
    """(system, user) 문자열. 템플릿의 SYSTEM/USER 구분선 아래만 쓴다."""
    body = Path(template).read_text(encoding="utf-8")
    _, _, rest = body.partition("\n<!-- SYSTEM -->\n")  # 줄 단독 구분선만. 설명 문단의 인용은 무시한다
    system, _, user = rest.partition("\n<!-- USER -->\n")
    values = {
        "{{REQUEST}}": request,
        "{{COMMIT}}": commit,
        "{{FILE_COUNT}}": str(len(files)),
        "{{FILE_LIST}}": "\n".join(files),
        "{{MAX_CHARS}}": f"{max_chars:,}".replace(",", ""),
    }
    for key, value in values.items():
        system, user = system.replace(key, value), user.replace(key, value)
    return system.strip(), user.strip()


def default_post(body, api_key, timeout):
    sys.path.insert(0, str(HERE.parent))
    from compare_baseline import post_openrouter  # PRJ/backend 의 venv 가 필요하다

    return post_openrouter(body, api_key, timeout)


def run(args, post=None, env=None, budget_read=None):
    env = os.environ if env is None else env
    budget_read = budget_read or or_budget.usage
    request, commit = load_task(args.task_id, args.golden)
    files = list_files(args.repo, commit)
    if args.studio_doc:
        studio = Path(args.studio_doc).read_text(encoding="utf-8")
        if outline(studio) != OUTLINE:
            raise Refused(f"A군 문서의 고정 헤딩이 템플릿 목차와 다릅니다: {outline(studio)}")
        max_chars, cap_source = measured_length(studio), "studio_doc"
    else:  # A군 생성 실패 과제(사전 등록 정정 5): 고정 상한
        studio, max_chars, cap_source = None, args.fixed_max_chars, "fixed_after_studio_failure"
    system, user = build_prompt(request, commit, files, max_chars)
    if args.dry_run:
        print(f"[system]\n{system}\n\n[user]\n{user}\n\n[files] {len(files)} [prompt chars] {len(system) + len(user)}")
        return 0
    if not args.confirm_live:
        raise Refused("--confirm-live 없이는 모델을 호출하지 않습니다. --dry-run 으로 프롬프트만 확인하세요.")
    out = Path(args.out)
    record_path = out.with_suffix(".call.json")
    if out.exists() or record_path.exists():
        raise Refused(f"{out} 또는 호출 기록이 이미 있습니다. 재호출하지 않습니다.")
    try:
        usage_before = or_budget.check(env, budget_read)
    except ValueError as error:
        raise Refused(str(error))
    except or_budget.BudgetExhausted as error:
        out.parent.mkdir(parents=True, exist_ok=True)
        record_path.write_text(json.dumps({"task_id": args.task_id, "status": "budget_exhausted", "error": str(error)},
                                          ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"budget_exhausted {args.task_id} {error}")
        return 3
    api_key = env["OPENROUTER_API_KEY"]
    out.parent.mkdir(parents=True, exist_ok=True)

    body = {
        "model": args.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": MAX_TOKENS,
        "reasoning": {"effort": REASONING_EFFORT},
        "usage": {"include": True},
    }
    record = {
        "task_id": args.task_id, "model": args.model, "commit": commit, "file_count": len(files),
        "provider": "openrouter", "reasoning_effort": REASONING_EFFORT, "prompt_chars": len(system) + len(user), "max_chars": max_chars,
        "cap_source": cap_source, "studio_doc_chars": len(studio) if studio else None,
        "started_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": None,
        "length": None, "measured_length": None, "outline_match": None, "usage": {}, "cost_usd": None,
        "response_id": None, "seconds": None, "openrouter_usage_before": usage_before,
    }
    text = None
    started = time.monotonic()
    try:
        status, data = (post or default_post)(body, api_key, 600)
        if status >= 400:
            record["error"] = f"HTTP {status}"
        else:
            record["usage"] = data.get("usage", {})
            record["cost_usd"] = record["usage"].get("cost")
            record["response_id"] = data.get("id")
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
            if choice.get("finish_reason") != "stop":
                record["error"] = "incomplete: " + str(choice.get("finish_reason"))
            elif not text.strip():
                record["error"] = "empty"
    except Exception as error:  # 실패도 기록한다
        record["error"] = type(error).__name__
    record["seconds"] = round(time.monotonic() - started, 2)
    if text is not None:
        record["length"], record["measured_length"] = len(text), measured_length(text)
        record["outline_match"] = outline(text) == OUTLINE
    if record["error"] is None and record["measured_length"] > max_chars:
        record["error"] = f"over_limit: {record['measured_length']} > {max_chars}"
        out.with_suffix(".rejected.md").write_text(text, encoding="utf-8")  # 잘라내지 않고 별도 보관
    elif record["error"] is None:
        out.write_text(text, encoding="utf-8")
        record["status"] = "ok"
    record_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{record['status']} {args.task_id} length={record['length']} error={record['error']}")
    return 0 if record["status"] == "ok" else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--repo", required=True, help="고정 커밋을 체크아웃한 jpetstore 경로")
    parser.add_argument("--out", required=True, help="Markdown 출력 경로. 호출 기록은 같은 이름의 .call.json")
    cap = parser.add_mutually_exclusive_group(required=True)
    cap.add_argument("--studio-doc", help="같은 과제 A군(Studio) Markdown export. 길이 상한과 목차 기준")
    cap.add_argument("--fixed-max-chars", type=int, help="A군 생성이 실패한 과제의 고정 상한(사전 등록 정정 5: 12000)")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--golden", default=str(GOLDEN))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--confirm-live", action="store_true")
    args = parser.parse_args(argv)
    try:
        return run(args)
    except Refused as error:
        print("거부: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
