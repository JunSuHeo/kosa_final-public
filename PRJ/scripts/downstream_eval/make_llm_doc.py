"""B군(단독 LLM) 변경 기획 문서를 한 번의 모델 호출로 만든다.

실행 위치: PRJ/ (또는 아무 곳). 기본은 OpenRouter(compare_baseline.post_openrouter, openai/gpt-6-luna)를 호출한다.
실제 호출은 비용이 든다. --confirm-live, OPENROUTER_API_KEY, OR_USAGE_CAP 이 없으면 호출하지 않는다.
호출 전 OpenRouter 누적 usage 가 OR_USAGE_CAP 이상이면 호출하지 않고 budget_exhausted 로 기록한다(종료 코드 3).
--provider openai: OpenAI 직접 호출(compare_baseline.post_openai). 키 OPENAI_API_KEY, 모델 기본 OPENAI_MODEL 환경값.
OpenRouter 예산 가드는 쓰지 않는다(MES 사전 등록 §3).
과제 id 가 be-* 면 golden_v3_reviewed.json 의 mes-backend 과제다(--repo 는 MES 고정 커밋 체크아웃).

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
GOLDEN_MES = HERE.parent / "knowledge_retrieval" / "golden_v3_reviewed.json"
MES_REPO_ID = "mes-backend"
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
# snapshot.planning 이 있는 export(업무 대화 흐름, make_studio_doc.py --flow conversation)는 와이어프레임 뒤에 세 구간이 더 있다.
PLANNING_HEADINGS = ["# 업무 정책", "# 확인 필요", "# 검수 시나리오 (모의 검토용)"]
OUTLINE_PLANNING = OUTLINE[:4] + PLANNING_HEADINGS + OUTLINE[4:]
# OUTLINE_PLANNING 일 때 템플릿 목차의 "# 코딩 도구 인계" 앞에 넣는 구간(79e8141 템플릿 문구).
PLANNING_TEMPLATE = """# 업무 정책
- (이 변경에 적용할 업무 규칙)

# 확인 필요
- (업무 담당자에게 확인할 내용)

# 검수 시나리오 (모의 검토용)
## (시나리오 제목)
### 전제
- (항목)
### 행동
- (항목)
### 기대 결과
- (항목)

"""


class Refused(Exception):
    pass


def task_source(task_id):
    """과제 id 로 (골든셋, 저장소 id). be-* 는 MES 백엔드, 나머지는 jpetstore."""
    return (GOLDEN_MES, MES_REPO_ID) if task_id.startswith("be-") else (GOLDEN, REPO_ID)


def load_task(task_id, golden=None):
    default, repo_id = task_source(task_id)
    data = json.loads(Path(golden or default).read_text(encoding="utf-8"))
    repo = next(r for r in data["repos"] if r["id"] == repo_id)
    case = next((c for c in data["cases"] if c["id"] == task_id and c["repo"] == repo_id), None)
    if case is None:
        raise Refused(f"{Path(golden or default).name} 에 {repo_id} 과제 {task_id} 가 없습니다.")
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


def build_prompt(request, commit, files, max_chars, template=TEMPLATE, planning=False):
    """(system, user) 문자열. 템플릿의 SYSTEM/USER 구분선 아래만 쓴다. planning: 목차에 업무 정책 등 세 구간을 넣는다."""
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
    if planning:
        user = user.replace("\n" + HANDOFF_HEADING + "\n", "\n" + PLANNING_TEMPLATE + HANDOFF_HEADING + "\n", 1)
    for key, value in values.items():
        system, user = system.replace(key, value), user.replace(key, value)
    return system.strip(), user.strip()


def default_post(body, api_key, timeout, provider="openrouter"):
    sys.path.insert(0, str(HERE.parent))
    from compare_baseline import post_openai, post_openrouter  # PRJ/backend 의 venv 가 필요하다

    return (post_openai if provider == "openai" else post_openrouter)(body, api_key, timeout)


def token_counts(usage):
    """chat completions usage → {input, cached, output, reasoning}. OpenAI·OpenRouter 공통 필드."""
    return {"input": usage.get("prompt_tokens"),
            "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "output": usage.get("completion_tokens"),
            "reasoning": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens")}


def run(args, post=None, env=None, budget_read=None):
    env = os.environ if env is None else env
    budget_read = budget_read or or_budget.usage
    request, commit = load_task(args.task_id, args.golden)
    files = list_files(args.repo, commit)
    provider = getattr(args, "provider", "openrouter")
    model = args.model or (env.get("OPENAI_MODEL") if provider == "openai" else DEFAULT_MODEL)
    if not model:
        raise Refused("--provider openai 에는 --model 또는 OPENAI_MODEL 이 필요합니다.")
    expected = OUTLINE
    if args.studio_doc:
        studio = Path(args.studio_doc).read_text(encoding="utf-8")
        if outline(studio) not in (OUTLINE, OUTLINE_PLANNING):
            raise Refused(f"A군 문서의 고정 헤딩이 템플릿 목차와 다릅니다: {outline(studio)}")
        expected = outline(studio)
        max_chars, cap_source = measured_length(studio), "studio_doc"
    else:  # A군 생성 실패 과제(사전 등록 정정 5): 고정 상한
        studio, max_chars, cap_source = None, args.fixed_max_chars, "fixed_after_studio_failure"
    system, user = build_prompt(request, commit, files, max_chars, planning=expected == OUTLINE_PLANNING)
    if args.dry_run:
        print(f"[system]\n{system}\n\n[user]\n{user}\n\n[files] {len(files)} [prompt chars] {len(system) + len(user)}")
        return 0
    if not args.confirm_live:
        raise Refused("--confirm-live 없이는 모델을 호출하지 않습니다. --dry-run 으로 프롬프트만 확인하세요.")
    out = Path(args.out)
    record_path = out.with_suffix(".call.json")
    if out.exists() or record_path.exists():
        raise Refused(f"{out} 또는 호출 기록이 이미 있습니다. 재호출하지 않습니다.")
    usage_before = None
    if provider == "openai":
        if not env.get("OPENAI_API_KEY"):
            raise Refused("OPENAI_API_KEY 가 없습니다.")
        api_key = env["OPENAI_API_KEY"]
    else:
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
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": MAX_TOKENS,
        "reasoning": {"effort": REASONING_EFFORT},
        "usage": {"include": True},
    }
    record = {
        "task_id": args.task_id, "model": model, "commit": commit, "file_count": len(files),
        "provider": provider, "reasoning_effort": REASONING_EFFORT, "prompt_chars": len(system) + len(user), "max_chars": max_chars,
        "cap_source": cap_source, "studio_doc_chars": len(studio) if studio else None,
        "started_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": None,
        "length": None, "measured_length": None, "outline_match": None, "usage": {}, "tokens": {}, "cost_usd": None,
        "response_id": None, "response_model": None, "seconds": None, "openrouter_usage_before": usage_before,
    }
    text = None
    started = time.monotonic()
    try:
        status, data = post(body, api_key, 600) if post else default_post(body, api_key, 600, provider)
        if status >= 400:
            record["error"] = f"HTTP {status}"
        else:
            record["usage"] = data.get("usage", {})
            record["tokens"] = token_counts(record["usage"])
            record["cost_usd"] = record["usage"].get("cost")
            record["response_id"], record["response_model"] = data.get("id"), data.get("model")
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
        record["outline_match"] = outline(text) == expected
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
    parser.add_argument("--repo", required=True, help="고정 커밋을 체크아웃한 저장소 경로(jpetstore 또는 MES)")
    parser.add_argument("--out", required=True, help="Markdown 출력 경로. 호출 기록은 같은 이름의 .call.json")
    cap = parser.add_mutually_exclusive_group(required=True)
    cap.add_argument("--studio-doc", help="같은 과제 A군(Studio) Markdown export. 길이 상한과 목차 기준")
    cap.add_argument("--fixed-max-chars", type=int, help="A군 생성이 실패한 과제의 고정 상한(사전 등록 정정 5: 12000)")
    parser.add_argument("--provider", choices=("openrouter", "openai"), default="openrouter")
    parser.add_argument("--model", help=f"기본: openrouter {DEFAULT_MODEL}, openai 는 OPENAI_MODEL 환경값")
    parser.add_argument("--golden", help="기본: 과제 id 로 고른 골든셋(be-* 는 golden_v3_reviewed.json)")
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
