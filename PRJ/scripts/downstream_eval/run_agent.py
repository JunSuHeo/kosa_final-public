"""하위 코딩 평가 실행·채점 하네스. 설계는 docs/downstream-coding-eval-preregistration.md §4·§6·§7.

실행 위치: PRJ/. Docker 와 (실제 실행 시) Codex CLI 가 필요하다. 모델 호출은 run --agent codex 에서만 생긴다.

  backend/.venv/bin/python scripts/downstream_eval/run_agent.py prepare
  backend/.venv/bin/python scripts/downstream_eval/run_agent.py run --task petstore-01 --arm studio --repeat 1 \
      --doc <문서.md> --out-root .research/downstream-eval/runs
  backend/.venv/bin/python scripts/downstream_eval/run_agent.py summarize --out-root .research/downstream-eval/runs

prepare: 고정 커밋 캐시, Maven 의존성(Docker 볼륨), 원본 커밋의 기존 테스트 결과(baseline-tests.json).
run: 새 체크아웃 → Codex(또는 --agent noop) → 바뀐 파일 기록 → mvn -o test(빌드·회귀) → 합격 테스트 복사 →
     합격 테스트만 mvn -o test → 실행 기록 JSON. 같은 (task, arm, repeat) 기록이 있으면 건너뛴다.
summarize: 군별 통과 합·회귀·빌드 오류·범위 밖 수정·토큰·시간·판정 문구(summary.md, summary.json).
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from make_llm_doc import load_task  # noqa: E402

PRJ = HERE.parents[1]
RESEARCH = PRJ / ".research" / "downstream-eval"
CACHE = RESEARCH / "cache" / "jpetstore-6.git"
BASELINE = RESEARCH / "baseline-tests.json"
CODEX_HOME = RESEARCH / "codex-home"
ACCEPTANCE_ROOT = HERE / "acceptance"
REPO_URL = "https://github.com/mybatis/jpetstore-6.git"

PILOT = "petstore-06"
MAIN_TASKS = ["petstore-01", "petstore-02", "petstore-08", "petstore-12"]
TASKS = [PILOT, *MAIN_TASKS]
ARMS = ["studio", "llm"]
REPEATS = 2

MODEL = "gpt-6.2-sol"
EFFORT = "medium"
AGENT_TIMEOUT = 30 * 60
# 사전 등록 §4: 두 군 공통으로 고정한 지시문. 문서 본문은 이 문장 뒤에 그대로 붙는다.
INSTRUCTION = "이 문서에 따라 저장소를 변경하라."

IMAGE = "maven:3.9-eclipse-temurin-21"  # mybatis-parent 53 의 enforcer 가 JDK [21,22) 또는 25 이상을 요구한다(17 거부 확인)
M2_VOLUME = "dse-m2-runner"
MVN_TIMEOUT = 20 * 60
ACCEPTANCE_PACKAGE = "org.mybatis.jpetstore.acceptance"
CONTAMINATION_MARKERS = ["kosa_final", ".research", "acceptance", "downstream"]
WORST = ["pass", "skipped", "fail", "error"]  # 같은 테스트 id 가 여러 번 나오면 뒤쪽(나쁜 쪽)을 쓴다


class Refused(Exception):
    pass


# ---------- 순수 함수: 채점 ----------

def parse_surefire(report_dir):
    """surefire XML → {"패키지.클래스#메서드": pass|fail|error|skipped}. 보고서가 없으면 빈 dict."""
    results = {}
    for path in sorted(Path(report_dir).glob("TEST-*.xml")):
        for case in ET.parse(path).getroot().iter("testcase"):
            test_id = f"{case.get('classname')}#{case.get('name')}"
            tags = {child.tag for child in case}
            status = "error" if "error" in tags else "fail" if "failure" in tags else "skipped" if "skipped" in tags else "pass"
            if WORST.index(status) >= WORST.index(results.get(test_id, "pass")):
                results[test_id] = status
    return results


def is_acceptance(test_id):
    return test_id.startswith(ACCEPTANCE_PACKAGE + ".")


def expected_acceptance(files_root):
    """합격 테스트 소스에서 기대 테스트 id 목록. @Test 류 애노테이션 뒤 첫 void 메서드."""
    ids = []
    for path in sorted(Path(files_root).rglob("*AcceptanceTest.java")):
        rel = path.relative_to(files_root).as_posix()
        cls = rel.split("src/test/java/", 1)[-1][: -len(".java")].replace("/", ".")
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"@(?:Test|ParameterizedTest|RepeatedTest|TestFactory)\b", text):
            method = re.search(r"\bvoid\s+(\w+)\s*\(", text[match.end():])
            if method:
                ids.append(f"{cls}#{method.group(1)}")
    return ids


def acceptance_results(expected, results):
    """기대 id 별 결과(missing 포함)와 보고서에만 있는 합격 패키지 테스트."""
    out, matched = {}, set()
    for test_id in expected:
        cls, method = test_id.split("#", 1)
        hits = [k for k in results if is_acceptance(k) and _same_test(k, cls, method)]
        matched.update(hits)
        out[test_id] = max((results[k] for k in hits), key=WORST.index) if hits else "missing"
    for test_id, status in results.items():
        if is_acceptance(test_id) and test_id not in matched:
            out[test_id] = status
    return out


def _same_test(report_id, cls, method):
    rcls, rname = report_id.split("#", 1)
    same_class = rcls == cls or rcls.startswith(cls + "$")
    return same_class and (rname == method or rname.startswith(method + "(") or rname.startswith(method + "["))


def regressions(baseline, existing, conflicts=()):
    """기준선에서 통과였던 기존 테스트 중 fail/error. 없어진 테스트는 따로 센다. (regressions, missing)
    conflicts: 요청과 충돌해 실행 전에 회귀 집계에서 빼기로 등록한 테스트(request_conflicts.txt)."""
    passed = [t for t, s in baseline.items() if s == "pass" and not is_acceptance(t) and t not in conflicts]
    return (sorted(t for t in passed if existing.get(t) in ("fail", "error")),
            sorted(t for t in passed if t not in existing))


def glob_regex(pattern):
    """저장소 경로 glob. * 와 ? 는 / 를 넘지 않고 ** 는 넘는다. 끝이 / 면 그 아래 전부."""
    if pattern.endswith("/"):
        pattern += "**"
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def read_conflicts(path):
    """없으면 빈 목록. 형식은 allowed_paths.txt 와 같다(한 줄에 테스트 id 하나)."""
    return read_allowed(path) if Path(path).exists() else []


def read_allowed(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]


def is_build_output(path):
    return path.startswith("target/") or "/target/" in path


def out_of_scope(changed, patterns):
    compiled = [glob_regex(p) for p in patterns]
    return [p for p in changed if not is_build_output(p) and not any(c.match(p) for c in compiled)]


def judge(agent, build_ok, acceptance):
    """사전 등록 §7 통과 정의. (pass, failure_reason)."""
    if agent.get("model_rejected"):
        return False, "model_rejected"
    if agent.get("timed_out"):
        return False, "agent_timeout"
    if agent.get("error") or agent.get("exit") != 0:
        return False, "agent_error"
    if not build_ok:
        return False, "build_error"
    if not acceptance:
        return False, "no_acceptance_tests"
    if not all(s == "pass" for s in acceptance.values()):
        return False, "acceptance_failed"
    return True, None


def verdict(studio_pass, llm_pass, studio_reg, llm_reg):
    """사전 등록 §7 판정 문구."""
    if studio_pass == llm_pass:
        return "차이 없음"
    if studio_pass < llm_pass:
        return "열세"
    return "Studio 우세" if studio_reg <= llm_reg else "혼재"


# ---------- 순수 함수: Codex 이벤트 ----------

MODEL_REJECTED = re.compile(r"model.*(not (supported|found|available)|does not exist|unknown|invalid|unsupported)"
                            r"|(unsupported|unknown|invalid) model", re.I | re.S)
ABS_PATH = re.compile(r"(?<![\w.$-])(?:~|\$HOME|/(?:Users|home|private|var|Volumes|tmp))(?:/[^\s'\";|&)]*)?")


def parse_events(lines, workspace):
    """codex exec --json 줄 → {tokens, error, model_rejected, contamination}. 알 수 없는 줄은 무시한다."""
    tokens = {"input": 0, "cached": 0, "output": 0, "reasoning": 0}
    errors, failed, commands = [], None, {}
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type", "")
        if kind == "turn.completed":
            usage = event.get("usage") or {}
            tokens["input"] += usage.get("input_tokens", 0)
            tokens["cached"] += usage.get("cached_input_tokens", 0)
            tokens["output"] += usage.get("output_tokens", 0)
            tokens["reasoning"] += usage.get("reasoning_output_tokens", 0)
        elif kind == "turn.failed":
            failed = (event.get("error") or {}).get("message") or "turn.failed"
        elif kind == "error":
            errors.append(event.get("message") or "")
        item = event.get("item") or {}
        if item.get("type") == "command_execution":
            commands[item.get("id") or len(commands)] = item.get("command") or ""
        elif item.get("type") == "file_change":
            paths = " ".join(c.get("path", "") for c in item.get("changes") or [])
            commands.setdefault(item.get("id") or len(commands), "file_change " + paths)
    messages = [m for m in [failed, *errors] if m]
    return {
        "tokens": tokens,
        "turn_failed": failed,
        "error_messages": messages[-5:],
        "model_rejected": any(MODEL_REJECTED.search(m) for m in messages),
        "contamination": contamination(commands.values(), workspace),
    }


def contamination(commands, workspace):
    """체크아웃 밖 경로나 평가 관련 문자열이 나온 명령."""
    roots = {str(workspace).rstrip("/"), os.path.realpath(workspace).rstrip("/")}
    flagged = []
    for command in commands:
        reasons = [m for m in CONTAMINATION_MARKERS if m in command]
        outside = [p for p in ABS_PATH.findall(command) if not any(p == r or p.startswith(r + "/") for r in roots)]
        if reasons or outside:
            flagged.append({"command": command[:500], "markers": reasons, "outside_paths": outside[:10]})
    return flagged


# ---------- 순수 함수: 집계 ----------

RECORD_NAME = re.compile(r"^(studio|llm)-r(\d+)\.json$")


def load_records(out_root):
    records = {}
    for path in sorted(Path(out_root).glob("*/*.json")):
        match = RECORD_NAME.match(path.name)
        if match and path.parent.name in TASKS:
            records[(path.parent.name, match.group(1), int(match.group(2)))] = json.loads(path.read_text(encoding="utf-8"))
    return records


def summarize(records, repeats=REPEATS):
    """본 평가 4과제 × 2군 × repeats 를 분모로 둔다. 기록 없는 실행은 실패. 파일럿은 따로."""
    def row(task, arm, rep):
        rec = records.get((task, arm, rep))
        if rec is None:
            return {"task": task, "arm": arm, "repeat": rep, "pass": False, "failure_reason": "no_record",
                    "acceptance": {}, "regressions": [], "regressions_measurable": False, "build_ok": None,
                    "out_of_scope_files": [], "tokens": {}, "wall_seconds": None}
        return {"task": task, "arm": arm, "repeat": rep, "pass": rec["pass"], "failure_reason": rec["failure_reason"],
                "acceptance": rec["acceptance"], "regressions": rec["regressions"],
                "regressions_measurable": rec["regressions_measurable"], "build_ok": rec["build_ok"],
                "out_of_scope_files": rec["out_of_scope_files"], "tokens": rec["agent"].get("tokens") or {},
                "wall_seconds": rec["wall_seconds"]}

    rows = [row(t, a, r) for t in MAIN_TASKS for a in ARMS for r in range(1, repeats + 1)]
    pilot = [row(PILOT, a, r) for a in ARMS for r in range(1, repeats + 1) if (PILOT, a, r) in records]
    arms = {}
    for arm in ARMS:
        mine = [r for r in rows if r["arm"] == arm]
        arms[arm] = {
            "runs": len(mine),
            "pass": sum(r["pass"] for r in mine),
            "regressions": sum(len(r["regressions"]) for r in mine),
            "regressions_unmeasurable": sum(not r["regressions_measurable"] for r in mine),
            "build_errors": sum(r["build_ok"] is False for r in mine),
            "out_of_scope_files": sum(len(r["out_of_scope_files"]) for r in mine),
            "no_record": sum(r["failure_reason"] == "no_record" for r in mine),
            "tokens": {k: sum(r["tokens"].get(k, 0) for r in mine) for k in ("input", "cached", "output", "reasoning")},
            "wall_seconds": round(sum(r["wall_seconds"] or 0 for r in mine), 1),
        }
    tests = {}
    for r in rows:
        for test_id, status in r["acceptance"].items():
            cell = tests.setdefault(r["task"], {}).setdefault(test_id, {a: 0 for a in ARMS})
            cell[r["arm"]] += status == "pass"
    s, l = arms["studio"], arms["llm"]
    missing = s["no_record"] + l["no_record"]
    if missing == len(rows):
        judged = "미실행"
    else:
        judged = verdict(s["pass"], l["pass"], s["regressions"], l["regressions"])
        if missing:
            judged += f" (미완료: 기록 없는 실행 {missing}회를 실패로 셈)"
    return {"label": "탐색적 결과", "verdict": judged,
            "arms": arms, "acceptance_by_test": tests, "runs": rows, "pilot_runs": pilot}


def to_markdown(summary):
    s, l = summary["arms"]["studio"], summary["arms"]["llm"]
    lines = [
        "# 하위 코딩 평가 결과 (탐색적 결과)", "",
        f"판정: **{summary['verdict']}** (사전 등록 §7. 통계적 유의성을 주장하지 않는다)", "",
        "| 지표 | Studio | 단독 LLM |", "| --- | --- | --- |",
        f"| 통과 (0~{s['runs']}) | {s['pass']} | {l['pass']} |",
        f"| 기존 테스트 회귀 합 | {s['regressions']} | {l['regressions']} |",
        f"| 회귀 측정 불가 실행 | {s['regressions_unmeasurable']} | {l['regressions_unmeasurable']} |",
        f"| 빌드 오류 | {s['build_errors']} | {l['build_errors']} |",
        f"| 요청 범위 밖 파일 수정 | {s['out_of_scope_files']} | {l['out_of_scope_files']} |",
        f"| 기록 없는 실행(실패로 셈) | {s['no_record']} | {l['no_record']} |",
        f"| 토큰 입력/캐시/출력/추론 | {_tokens(s['tokens'])} | {_tokens(l['tokens'])} |",
        f"| 벽시계 합(초) | {s['wall_seconds']} | {l['wall_seconds']} |", "",
        "## 합격 테스트별 통과 수 (보조)", "", "| 과제 | 테스트 | Studio | 단독 LLM |", "| --- | --- | --- | --- |",
    ]
    for task, tests in summary["acceptance_by_test"].items():
        lines += [f"| {task} | {t} | {c['studio']} | {c['llm']} |" for t, c in tests.items()]
    for title, rows in (("실행별 표", summary["runs"]), ("파일럿 (집계 제외)", summary["pilot_runs"])):
        lines += ["", f"## {title}", "",
                  "| 군 | 과제 | 반복 | 통과 | 합격 테스트 | 회귀 | 빌드 | 범위 밖 | 토큰 입력/캐시/출력/추론 | 시간(초) | 실패 사유 |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in rows:
            acc = ", ".join(f"{t.split('#')[-1]}={v}" for t, v in r["acceptance"].items()) or "-"
            reg = str(len(r["regressions"])) if r["regressions_measurable"] else "0 (측정 불가)"
            build = {True: "성공", False: "실패", None: "-"}[r["build_ok"]]
            lines.append(f"| {r['arm']} | {r['task']} | {r['repeat']} | {'통과' if r['pass'] else '불합격'} | {acc} | {reg} | "
                         f"{build} | {len(r['out_of_scope_files'])} | {_tokens(r['tokens'])} | {r['wall_seconds'] or '-'} | "
                         f"{r['failure_reason'] or '-'} |")
    return "\n".join(lines) + "\n"


def _tokens(t):
    return "/".join(str(t.get(k, 0)) for k in ("input", "cached", "output", "reasoning")) if t else "-"


# ---------- 부수 효과: git · docker · codex ----------

def sh(cmd, **kw):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw).stdout


def commit_of_task(task):
    return load_task(task)[1]


def ensure_cache(commit):
    if not CACHE.exists():
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        sh(["git", "clone", "-q", "--bare", REPO_URL, str(CACHE)])
    if subprocess.run(["git", "--git-dir", str(CACHE), "cat-file", "-e", commit + "^{commit}"]).returncode:
        sh(["git", "--git-dir", str(CACHE), "fetch", "-q", "origin", commit])


def make_workspace(commit, work_root):
    """캐시에서 git archive 로 풀고, 히스토리 없는 기준 커밋 1개를 만든다. (경로, 기준 커밋)"""
    ws = Path(tempfile.mkdtemp(prefix="ws-", dir=work_root))
    archive = subprocess.run(["git", "--git-dir", str(CACHE), "archive", "--format=tar", commit],
                             check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", str(ws)], input=archive, check=True)
    ident = ["-c", "user.name=dev", "-c", "user.email=dev@localhost"]
    sh(["git", "-C", str(ws), "init", "-q"])
    sh(["git", "-C", str(ws), "add", "-A"])
    sh(["git", "-C", str(ws), *ident, "commit", "-q", "-m", "initial"])
    return ws, sh(["git", "-C", str(ws), "rev-parse", "HEAD"]).strip()


def changed_files(ws, base):
    """기준 커밋 대비 바뀐 파일(에이전트가 커밋했어도 잡힌다). target/ 제외. diff 텍스트도 반환."""
    sh(["git", "-C", str(ws), "add", "-A"])
    names = sh(["git", "-C", str(ws), "-c", "core.quotepath=false", "diff", "--cached", "--name-only", "-z", base])
    diff = sh(["git", "-C", str(ws), "diff", "--cached", "--binary", base])
    return sorted(p for p in names.split("\0") if p and not is_build_output(p)), diff


def mvn(ws, args, log_path, network="none", timeout=MVN_TIMEOUT):
    cmd = ["docker", "run", "--rm", "--network", network, "-v", f"{M2_VOLUME}:/root/.m2", "-v", f"{ws}:/ws", "-w", "/ws",
           IMAGE, "mvn", "-B", *args]
    with open(log_path, "w", encoding="utf-8") as log:
        try:
            return subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            log.write(f"\n[harness] mvn timeout {timeout}s\n")
            return None


# mybatis-parent 의 rewrite:run(미사용 import 제거)은 -o 를 따르지 않고 POM 을 내려받으려다 실패한다. 테스트 결과와 무관한 정리 단계라 끈다.
REWRITE_SKIP = "-Drewrite.skip=true"
OFFLINE_MISSING = re.compile(r"offline mode|has not been downloaded from it before", re.I)


def build_and_test(ws, log_path, extra=()):
    """mvn -o test (테스트 실패는 빌드를 멈추지 않음). (exit, surefire 결과)."""
    reports = ws / "target" / "surefire-reports"
    shutil.rmtree(reports, ignore_errors=True)
    code = mvn(ws, ["-o", "-Dmaven.test.failure.ignore=true", REWRITE_SKIP, *extra, "test"], log_path)
    return code, parse_surefire(reports)


def ensure_codex_home():
    """사용자 전역 설정·AGENTS.md 가 섞이지 않게 auth.json 링크와 하네스 config.toml 만 둔다."""
    CODEX_HOME.mkdir(parents=True, exist_ok=True)
    auth, real = CODEX_HOME / "auth.json", Path.home() / ".codex" / "auth.json"
    if auth.exists() and not auth.is_symlink():
        raise Refused(f"{auth} 가 링크가 아닌 파일입니다(토큰 갱신으로 바뀌었을 수 있음). 사용자 확인 전에는 실행하지 않습니다.")
    if not auth.is_symlink():
        auth.symlink_to(real)
    for extra in ("AGENTS.md", "rules", "skills/custom"):
        if (CODEX_HOME / extra).exists():
            raise Refused(f"격리 CODEX_HOME 에 {extra} 가 있습니다.")
    (CODEX_HOME / "config.toml").write_text(
        f'model = "{MODEL}"\nmodel_reasoning_effort = "{EFFORT}"\napproval_policy = "never"\n'
        'sandbox_mode = "workspace-write"\n\n[sandbox_workspace_write]\nnetwork_access = false\n', encoding="utf-8")


def codex_env():
    keep = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "USER", "TERM") if k in os.environ}
    return {**keep, "CODEX_HOME": str(CODEX_HOME)}


def codex_command(ws):
    return ["codex", "exec", "--json", "--ephemeral", "-m", MODEL,
            "-c", f'model_reasoning_effort="{EFFORT}"', "-s", "workspace-write",
            "-c", "sandbox_workspace_write.network_access=false", "-C", str(ws), "-"]


def run_codex(ws, prompt, events_path, stderr_path):
    ensure_codex_home()
    agent = {"mode": "codex", "model": MODEL, "effort": EFFORT, "exit": None, "timed_out": False, "error": None,
             "model_rejected": False, "tokens": {}, "command": codex_command(ws)[:-3] + ["-C", "<workspace>", "-"]}
    with open(events_path, "w", encoding="utf-8") as out, open(stderr_path, "w", encoding="utf-8") as err:
        proc = subprocess.Popen(codex_command(ws), cwd=ws, env=codex_env(), stdin=subprocess.PIPE, stdout=out,
                                stderr=err, start_new_session=True)
        try:
            proc.communicate(prompt.encode("utf-8"), timeout=AGENT_TIMEOUT)
        except subprocess.TimeoutExpired:
            agent["timed_out"] = True
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(15)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
    agent["exit"] = proc.returncode
    parsed = parse_events(Path(events_path).read_text(encoding="utf-8").splitlines(), ws)
    stderr = Path(stderr_path).read_text(encoding="utf-8", errors="replace")
    agent["tokens"] = parsed["tokens"]
    agent["model_rejected"] = parsed["model_rejected"] or bool(MODEL_REJECTED.search(stderr[-4000:]))
    if agent["timed_out"]:
        agent["error"] = f"timeout {AGENT_TIMEOUT}s"
    elif parsed["turn_failed"] or proc.returncode != 0:
        agent["error"] = (parsed["error_messages"] or [stderr.strip()[-500:] or f"exit {proc.returncode}"])[-1]
    if not (CODEX_HOME / "auth.json").is_symlink():
        agent["harness_warning"] = "auth.json 링크가 파일로 바뀜. 다음 실행은 거부된다."
    return agent, parsed["contamination"]


# ---------- 명령 ----------

def prepare(args):
    commit = commit_of_task(PILOT)
    ensure_cache(commit)
    RESEARCH.mkdir(parents=True, exist_ok=True)
    sh(["docker", "volume", "create", M2_VOLUME])
    logs = RESEARCH / "prepare-logs"
    logs.mkdir(exist_ok=True)
    ws, _ = make_workspace(commit, args.work_root)
    try:  # 네트워크 허용: 의존성과 surefire 플러그인을 볼륨에 받는다
        code = mvn(ws, ["-Dmaven.test.failure.ignore=true", "dependency:go-offline", "test"], logs / "online.log",
                   network="bridge")
        if code != 0:
            raise Refused(f"온라인 의존성 준비 실패(exit {code}). {logs / 'online.log'}")
    finally:
        shutil.rmtree(ws, ignore_errors=True)
    ws, _ = make_workspace(commit, args.work_root)
    try:  # 실제 실행과 같은 조건(--network none, -o)으로 기준선
        started = time.monotonic()
        code, results = build_and_test(ws, logs / "baseline-offline.log")
        if code != 0 or not results:
            raise Refused(f"오프라인 기준선 실패(exit {code}, 테스트 {len(results)}). {logs / 'baseline-offline.log'}")
    finally:
        shutil.rmtree(ws, ignore_errors=True)
    counts = {s: sum(v == s for v in results.values()) for s in WORST}
    baseline = {"commit": commit, "image": IMAGE, "m2_volume": M2_VOLUME, "created_at": now(),
                "seconds": round(time.monotonic() - started, 1), "counts": counts, "total": len(results), "tests": results}
    write_json(BASELINE, baseline)
    print(f"baseline {len(results)} tests {counts} -> {BASELINE}")
    return 0


def run(args):
    task, arm, rep = args.task, args.arm, args.repeat
    out_root = Path(args.out_root)
    rec_path = out_root / task / f"{arm}-r{rep}.json"
    marker = rec_path.with_suffix(".started")
    stop = out_root / "STOP-model-rejected.json"
    if stop.exists():
        raise Refused(f"{stop} 가 있습니다. 모델 id 거부 뒤에는 JS 확인 전까지 실행하지 않습니다.")
    rerun = None
    if args.rerun_harness_fault:
        if not (rec_path.exists() or marker.exists()):
            raise Refused("다시 실행할 하네스 결함 실행 기록이 없습니다.")
        archived = rec_path.with_suffix(".harness-fault.json")
        if archived.exists():
            raise Refused(f"이미 한 번 다시 실행했습니다({archived.name}). 사전 등록 §7: 하네스 결함 재실행은 한 번.")
        if rec_path.exists():
            rec_path.replace(archived)
        else:
            write_json(archived, {"interrupted": json.loads(marker.read_text(encoding="utf-8"))})
        marker.unlink(missing_ok=True)
        rerun = {"reason": args.rerun_harness_fault, "previous": archived.name}
    elif rec_path.exists():
        print(f"skip {task} {arm} r{rep}: 기록 있음 ({rec_path})")
        return 0
    elif marker.exists():
        raise Refused(f"{marker} 가 있습니다(이전 실행이 중간에 멈춤). 하네스 결함이면 --rerun-harness-fault 사유 로 다시 실행합니다.")

    acceptance_dir = Path(args.acceptance_root) / task
    if not (acceptance_dir / "files").is_dir() or not (acceptance_dir / "allowed_paths.txt").exists():
        raise Refused(f"{acceptance_dir} 에 files/ 와 allowed_paths.txt 가 필요합니다.")
    expected = expected_acceptance(acceptance_dir / "files")
    if not expected:
        raise Refused(f"{acceptance_dir}/files 에 *AcceptanceTest 의 @Test 가 없습니다.")
    if not BASELINE.exists():
        raise Refused("baseline-tests.json 이 없습니다. prepare 를 먼저 실행하세요.")
    baseline = json.loads(BASELINE.read_text(encoding="utf-8"))
    commit = commit_of_task(task)
    if baseline["commit"] != commit:
        raise Refused("기준선 커밋이 과제 커밋과 다릅니다.")
    sh(["docker", "volume", "inspect", M2_VOLUME])
    doc = Path(args.doc).read_text(encoding="utf-8")

    rec_path.parent.mkdir(parents=True, exist_ok=True)
    stem = rec_path.with_suffix("")
    started_at, started = now(), time.monotonic()
    write_json(marker, {"started_at": started_at, "pid": os.getpid()})
    ws, base = make_workspace(commit, args.work_root)
    try:
        if args.agent == "codex":
            agent, contaminated = run_codex(ws, INSTRUCTION + "\n\n" + doc, f"{stem}.events.jsonl", f"{stem}.stderr.log")
        else:
            agent, contaminated = {"mode": "noop", "exit": 0, "timed_out": False, "error": None, "model": None,
                                   "effort": None, "tokens": {}, "model_rejected": False}, []
        changed, diff = changed_files(ws, base)
        Path(f"{stem}.diff").write_text(diff, encoding="utf-8")
        scope = out_of_scope(changed, read_allowed(acceptance_dir / "allowed_paths.txt"))

        build_exit, existing = build_and_test(ws, f"{stem}.mvn-build.log")
        build_ok = build_exit == 0
        build_log = Path(f"{stem}.mvn-build.log").read_text(encoding="utf-8", errors="replace")
        shutil.copytree(acceptance_dir / "files", ws, dirs_exist_ok=True)
        acc_exit, acc_results = build_and_test(
            ws, f"{stem}.mvn-acceptance.log",
            ["-Dtest=" + ACCEPTANCE_PACKAGE.replace(".", "/") + "/*", "-Dsurefire.failIfNoSpecifiedTests=false"])
        acceptance = acceptance_results(expected, acc_results)
        conflicts = read_conflicts(acceptance_dir / "request_conflicts.txt")
        regressed, missing = regressions(baseline["tests"], existing, conflicts) if build_ok else ([], [])
        conflict_results = {t: existing.get(t, "missing") for t in conflicts} if build_ok else {}
        passed, reason = judge(agent, build_ok, acceptance)
        record = {
            "task": task, "arm": arm, "repeat": rep, "doc": str(args.doc),
            "doc_sha256": hashlib.sha256(doc.encode("utf-8")).hexdigest(), "doc_chars": len(doc),
            "started_at": started_at, "wall_seconds": None, "workspace": ws.name, "base_commit": commit,
            "agent": agent, "changed_files": changed, "out_of_scope_files": scope,
            "build_ok": build_ok, "build_exit": build_exit,
            "build_offline_missing": bool(OFFLINE_MISSING.search(build_log)) if not build_ok else False,
            "acceptance_build_exit": acc_exit, "acceptance": acceptance,
            "acceptance_all_pass": bool(acceptance) and all(v == "pass" for v in acceptance.values()),
            "regressions": regressed, "request_conflict_results": conflict_results, "baseline_tests_missing": missing, "regressions_measurable": build_ok,
            "pass": passed, "failure_reason": reason, "contamination": contaminated, "rerun": rerun,
            "harness": {"instruction": INSTRUCTION, "image": IMAGE, "m2_volume": M2_VOLUME, "agent_timeout": AGENT_TIMEOUT},
        }
        record["wall_seconds"] = round(time.monotonic() - started, 1)
        write_json(rec_path, record)
        marker.unlink(missing_ok=True)
        if agent.get("model_rejected"):
            write_json(stop, {"task": task, "arm": arm, "repeat": rep, "model": MODEL, "error": agent.get("error")})
        print(f"{task} {arm} r{rep}: pass={passed} reason={reason} changed={len(changed)} "
              f"build_ok={build_ok} acceptance={acceptance} regressions={len(regressed)}")
        return 3 if agent.get("model_rejected") else 0
    finally:
        if not args.keep_workspace:
            shutil.rmtree(ws, ignore_errors=True)


def record_doc_failure(args):
    """문서 생성이 실패한 과제의 실행을 불합격 기록으로 남긴다(사전 등록 §3). 에이전트·채점은 돌리지 않는다."""
    calls = json.loads(Path(args.calls).read_text(encoding="utf-8"))
    if calls.get("status") == "ok":
        raise Refused(f"{args.calls} 는 성공한 생성 기록입니다.")
    out = Path(args.out_root) / args.task
    out.mkdir(parents=True, exist_ok=True)
    for rep in range(1, REPEATS + 1):
        path = out / f"{args.arm}-r{rep}.json"
        if path.exists():
            print(f"skip {path}: 기록 있음")
            continue
        write_json(path, {
            "task": args.task, "arm": args.arm, "repeat": rep, "doc": None, "doc_generation": {
                "calls": str(args.calls), "error": calls.get("error"), "issues": calls.get("issues")},
            "agent": {"tokens": {}}, "changed_files": [], "out_of_scope_files": [], "build_ok": None,
            "acceptance": {}, "acceptance_all_pass": False, "regressions": [], "regressions_measurable": False,
            "pass": False, "failure_reason": "doc_generation_failed", "wall_seconds": None})
        print(f"{args.task} {args.arm} r{rep}: doc_generation_failed")
    return 0


def summarize_cmd(args):
    out_root = Path(args.out_root)
    summary = summarize(load_records(out_root), args.repeats)
    write_json(out_root / "summary.json", summary)
    (out_root / "summary.md").write_text(to_markdown(summary), encoding="utf-8")
    a = summary["arms"]
    print(f"{summary['verdict']}: studio {a['studio']['pass']} / llm {a['llm']['pass']} -> {out_root / 'summary.md'}")
    return 0


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, data):
    """임시 파일에 쓰고 rename 한다. 중간에 멈춰도 반쯤 쓴 기록이 남지 않는다."""
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--work-root", default=tempfile.gettempdir())
    p = sub.add_parser("run")
    p.add_argument("--task", required=True, choices=TASKS)
    p.add_argument("--arm", required=True, choices=ARMS)
    p.add_argument("--repeat", required=True, type=int, choices=range(1, REPEATS + 1))
    p.add_argument("--doc", required=True, help="코딩 에이전트에 줄 Markdown 문서")
    p.add_argument("--out-root", required=True)
    p.add_argument("--agent", choices=["codex", "noop"], default="codex", help="noop: 에이전트 단계를 건너뛰고 채점 경로만 확인")
    p.add_argument("--acceptance-root", default=str(ACCEPTANCE_ROOT))
    p.add_argument("--work-root", default=tempfile.gettempdir(), help="체크아웃을 만들 위치(평가를 드러내지 않는 경로)")
    p.add_argument("--keep-workspace", action="store_true")
    p.add_argument("--rerun-harness-fault", metavar="사유", help="하네스 결함으로 무효가 된 실행을 한 번만 다시 실행")
    p = sub.add_parser("record-doc-failure", help="문서 생성 실패 과제를 불합격 기록으로 남긴다")
    p.add_argument("--task", required=True, choices=TASKS)
    p.add_argument("--arm", required=True, choices=ARMS)
    p.add_argument("--calls", required=True, help="실패한 생성 호출 기록(.calls.json / .call.json)")
    p.add_argument("--out-root", required=True)
    p = sub.add_parser("summarize")
    p.add_argument("--out-root", required=True)
    p.add_argument("--repeats", type=int, default=REPEATS)
    args = parser.parse_args(argv)
    try:
        return {"prepare": prepare, "run": run, "record-doc-failure": record_doc_failure, "summarize": summarize_cmd}[args.command](args)
    except Refused as error:
        print("거부: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
