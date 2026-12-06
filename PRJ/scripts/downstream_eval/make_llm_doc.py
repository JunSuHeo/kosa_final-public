"""B군(단독 LLM) 변경 기획 문서를 한 번의 모델 호출로 만든다.

실행 위치: PRJ/ (또는 아무 곳). 실제 호출은 비용이 든다. --confirm-live 와 OPENROUTER_API_KEY 가 없으면 호출하지 않는다.

  python scripts/downstream_eval/make_llm_doc.py --task-id petstore-06 --repo /path/to/jpetstore \
      --out .research/downstream-eval/docs/petstore-06.llm.md --dry-run
  ... --confirm-live      # 실제 호출 1회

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
GOLDEN = HERE.parent / "knowledge_retrieval" / "golden.json"
TEMPLATE = HERE / "llm_doc_template.md"
DEFAULT_MODEL = "openai/gpt-6-luna"
MAX_CHARS = 12_000
MAX_TOKENS = 16_000
REPO_ID = "jpetstore"


class Refused(Exception):
    pass


def load_task(task_id, golden=GOLDEN):
    data = json.loads(Path(golden).read_text(encoding="utf-8"))
    repo = next(r for r in data["repos"] if r["id"] == REPO_ID)
    case = next((c for c in data["cases"] if c["id"] == task_id and c["repo"] == REPO_ID), None)
    if case is None:
        raise Refused(f"golden.json 에 {REPO_ID} 과제 {task_id} 가 없습니다.")
    return case["request"], repo["commit"]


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


def build_prompt(request, commit, files, max_chars=MAX_CHARS, template=TEMPLATE):
    """(system, user) 문자열. 템플릿의 SYSTEM/USER 구분선 아래만 쓴다."""
    body = Path(template).read_text(encoding="utf-8")
    _, _, rest = body.partition("<!-- SYSTEM -->")
    system, _, user = rest.partition("<!-- USER -->")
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


def run(args, post=None, env=None):
    env = os.environ if env is None else env
    request, commit = load_task(args.task_id, args.golden)
    files = list_files(args.repo, commit)
    system, user = build_prompt(request, commit, files, args.max_chars)
    if args.dry_run:
        print(f"[system]\n{system}\n\n[user]\n{user}\n\n[files] {len(files)} [prompt chars] {len(system) + len(user)}")
        return 0
    if not args.confirm_live:
        raise Refused("--confirm-live 없이는 모델을 호출하지 않습니다. --dry-run 으로 프롬프트만 확인하세요.")
    api_key = env.get("OPENROUTER_API_KEY")
    if not api_key:
        raise Refused("OPENROUTER_API_KEY 가 없습니다.")
    out = Path(args.out)
    record_path = out.with_suffix(".call.json")
    if out.exists() or record_path.exists():
        raise Refused(f"{out} 또는 호출 기록이 이미 있습니다. 재호출하지 않습니다.")
    out.parent.mkdir(parents=True, exist_ok=True)

    body = {
        "model": args.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": MAX_TOKENS,
        "usage": {"include": True},
    }
    record = {
        "task_id": args.task_id, "model": args.model, "commit": commit, "file_count": len(files),
        "prompt_chars": len(system) + len(user), "max_chars": args.max_chars,
        "started_at": datetime.now(timezone.utc).isoformat(), "status": "failed", "error": None,
        "length": None, "usage": {}, "response_id": None, "seconds": None,
    }
    text = None
    started = time.monotonic()
    try:
        status, data = (post or default_post)(body, api_key, 600)
        if status >= 400:
            record["error"] = f"HTTP {status}"
        else:
            record["usage"] = data.get("usage", {})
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
        record["length"] = len(text)
    if record["error"] is None and len(text) > args.max_chars:
        record["error"] = f"over_limit: {len(text)} > {args.max_chars}"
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
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--max-chars", type=int, default=MAX_CHARS)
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
