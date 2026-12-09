"""Docker·Codex 없이 downstream_eval/run_agent.py 의 채점·집계·멱등 규칙을 확인한다."""
import argparse
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
import run_agent as r  # noqa: E402

PKG = "org.mybatis.jpetstore"
ACC = PKG + ".acceptance"


def surefire(dir_, cls, cases):
    """cases: [(name, child_tag or None)]."""
    body = "".join(
        f'<testcase classname="{cls}" name="{name}">' + (f"<{tag}/>" if tag else "") + "</testcase>" for name, tag in cases
    )
    (dir_ / f"TEST-{cls}.xml").write_text(f'<?xml version="1.0"?><testsuite name="{cls}">{body}</testsuite>')


def test_parse_surefire_statuses_and_worst_of_duplicates(tmp_path):
    surefire(tmp_path, PKG + ".domain.CartTest", [("ok", None), ("bad", "failure"), ("boom", "error"), ("off", "skipped")])
    surefire(tmp_path, ACC + ".XAcceptanceTest", [("p(int)[1]", None), ("p(int)[2]", "failure")])
    (tmp_path / "other.xml").write_text("<x/>")
    got = r.parse_surefire(tmp_path)
    assert got == {
        PKG + ".domain.CartTest#ok": "pass", PKG + ".domain.CartTest#bad": "fail",
        PKG + ".domain.CartTest#boom": "error", PKG + ".domain.CartTest#off": "skipped",
        ACC + ".XAcceptanceTest#p(int)[1]": "pass", ACC + ".XAcceptanceTest#p(int)[2]": "fail",
    }
    assert r.parse_surefire(tmp_path / "missing") == {}


def acceptance_files(tmp_path):
    src = tmp_path / "files" / "src/test/java/org/mybatis/jpetstore/acceptance"
    src.mkdir(parents=True)
    (src / "SearchAcceptanceTest.java").write_text(
        "package org.mybatis.jpetstore.acceptance;\nclass SearchAcceptanceTest {\n"
        "  @Test\n  @DisplayName(\"x\")\n  void findsByDescription() {}\n"
        "  @ParameterizedTest @ValueSource(ints = {1, 2})\n  void eachWord(int i) {}\n"
        "  @Nested class Inner { @Test void nested() {} }\n"
        "  @Test void neverRuns() {}\n  private void helper() {}\n}\n")
    return tmp_path / "files"


def test_acceptance_results_marks_missing_and_aggregates(tmp_path):
    expected = r.expected_acceptance(acceptance_files(tmp_path))
    cls = ACC + ".SearchAcceptanceTest"
    assert expected == [f"{cls}#findsByDescription", f"{cls}#eachWord", f"{cls}#nested", f"{cls}#neverRuns"]
    results = {f"{cls}#findsByDescription": "pass", f"{cls}#eachWord(int)[1]": "pass", f"{cls}#eachWord(int)[2]": "error",
               f"{cls}$Inner#nested": "pass", f"{ACC}.Extra#unlisted": "fail", f"{PKG}.domain.CartTest#ok": "pass"}
    assert r.acceptance_results(expected, results) == {
        f"{cls}#findsByDescription": "pass", f"{cls}#eachWord": "error", f"{cls}#nested": "pass",
        f"{cls}#neverRuns": "missing", f"{ACC}.Extra#unlisted": "fail",
    }
    assert set(r.acceptance_results(expected, {}).values()) == {"missing"}  # 컴파일 실패면 전부 missing


def test_regressions_count_only_baseline_passes_that_now_fail():
    baseline = {"A#pass_to_fail": "pass", "A#pass_to_error": "pass", "A#was_failing": "fail", "A#stays": "pass",
                "A#deleted": "pass", "A#pass_to_skip": "pass"}
    existing = {"A#pass_to_fail": "fail", "A#pass_to_error": "error", "A#was_failing": "fail", "A#stays": "pass",
                "A#pass_to_skip": "skipped", "B#new": "fail"}
    assert r.regressions(baseline, existing) == (["A#pass_to_error", "A#pass_to_fail"], ["A#deleted"])


def test_out_of_scope_uses_repo_globs_and_ignores_target(tmp_path):
    allowed = tmp_path / "allowed_paths.txt"
    allowed.write_text("# 검색\nsrc/main/java/**/CatalogService.java\nsrc/main/webapp/WEB-INF/jsp/catalog/*.jsp\n"
                       "src/main/resources/org/\n\n")
    patterns = r.read_allowed(allowed)
    changed = ["src/main/java/org/mybatis/jpetstore/service/CatalogService.java",
               "src/main/webapp/WEB-INF/jsp/catalog/SearchProducts.jsp",
               "src/main/webapp/WEB-INF/jsp/catalog/sub/Deep.jsp",
               "src/main/resources/org/mybatis/jpetstore/mapper/ProductMapper.xml",
               "pom.xml", "target/classes/x.class", "src/target/y"]
    assert r.out_of_scope(changed, patterns) == ["src/main/webapp/WEB-INF/jsp/catalog/sub/Deep.jsp", "pom.xml"]


OK_AGENT = {"exit": 0, "timed_out": False, "error": None, "model_rejected": False}


@pytest.mark.parametrize("agent,build_ok,acceptance,expected", [
    (OK_AGENT, True, {"T#a": "pass", "T#b": "pass"}, (True, None)),
    (OK_AGENT, True, {"T#a": "pass", "T#b": "fail"}, (False, "acceptance_failed")),
    (OK_AGENT, True, {"T#a": "pass", "T#b": "missing"}, (False, "acceptance_failed")),
    (OK_AGENT, True, {"T#a": "skipped"}, (False, "acceptance_failed")),
    (OK_AGENT, True, {}, (False, "no_acceptance_tests")),
    (OK_AGENT, False, {"T#a": "pass"}, (False, "build_error")),
    ({**OK_AGENT, "timed_out": True, "exit": -15}, True, {"T#a": "pass"}, (False, "agent_timeout")),
    ({**OK_AGENT, "exit": 1, "error": "x"}, True, {"T#a": "pass"}, (False, "agent_error")),
    ({**OK_AGENT, "exit": 1, "error": "x", "model_rejected": True}, True, {"T#a": "pass"}, (False, "model_rejected")),
])
def test_pass_definition(agent, build_ok, acceptance, expected):
    assert r.judge(agent, build_ok, acceptance) == expected


@pytest.mark.parametrize("sp,lp,sr,lr,text", [
    (5, 3, 1, 1, "Studio 우세"), (5, 3, 2, 1, "혼재"), (4, 4, 0, 9, "차이 없음"), (2, 3, 0, 5, "열세"),
])
def test_verdict(sp, lp, sr, lr, text):
    assert r.verdict(sp, lp, sr, lr) == text


def record(task, arm, rep, passed, regressions=(), tokens=None):
    return {"task": task, "arm": arm, "repeat": rep, "pass": passed, "failure_reason": None if passed else "acceptance_failed",
            "acceptance": {"T#a": "pass" if passed else "fail"}, "regressions": list(regressions),
            "regressions_measurable": True, "build_ok": True, "out_of_scope_files": ["pom.xml"],
            "agent": {"tokens": tokens or {"input": 10, "cached": 1, "output": 2, "reasoning": 1}}, "wall_seconds": 60.0}


def write_records(root, recs):
    for rec in recs:
        path = root / rec["task"] / f"{rec['arm']}-r{rec['repeat']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec))


def test_summary_counts_missing_records_as_failures_and_excludes_pilot(tmp_path):
    recs = [record(t, "studio", n, True) for t in r.MAIN_TASKS for n in (1, 2)]  # Studio 8/8
    recs += [record("petstore-01", "llm", 1, True, regressions=["A#x"])]  # LLM 기록 1개뿐
    recs += [record(r.PILOT, "llm", 1, True), record(r.PILOT, "llm", 2, True)]
    write_records(tmp_path, recs)
    (tmp_path / "petstore-01" / "llm-r2.harness-fault.json").write_text("{}")
    summary = r.summarize(r.load_records(tmp_path))
    s, l = summary["arms"]["studio"], summary["arms"]["llm"]
    assert (s["runs"], s["pass"], l["runs"], l["pass"]) == (8, 8, 8, 1)
    assert l["no_record"] == 7 and l["regressions"] == 1 and s["out_of_scope_files"] == 8
    assert s["tokens"] == {"input": 80, "cached": 8, "output": 16, "reasoning": 8}
    assert summary["verdict"] == "Studio 우세 (미완료: 기록 없는 실행 7회를 실패로 셈)"
    assert len(summary["runs"]) == 16 and len(summary["pilot_runs"]) == 2
    assert all(row["task"] != r.PILOT for row in summary["runs"])
    md = r.to_markdown(summary)
    assert "탐색적 결과" in md and "no_record" in md and md.count("| llm | petstore-") - md.count(f"| llm | {r.PILOT} |") == 8


def test_registered_request_conflicts_are_not_regressions():
    baseline = {"A#keep": "pass", "A#old_rule": "pass"}
    existing = {"A#keep": "fail", "A#old_rule": "fail"}
    assert r.regressions(baseline, existing, ["A#old_rule"]) == (["A#keep"], [])


def test_doc_failure_records_count_as_failed_runs(tmp_path):
    calls = tmp_path / "studio.calls.json"
    calls.write_text(json.dumps({"status": "failed", "error": "HTTP 409", "issues": {"blocking": 1}}))
    args = argparse.Namespace(task="petstore-08", arm="studio", calls=str(calls), out_root=str(tmp_path / "out"))
    assert r.record_doc_failure(args) == 0
    rows = r.summarize(r.load_records(tmp_path / "out"))["runs"]
    mine = [row for row in rows if row["task"] == "petstore-08" and row["arm"] == "studio"]
    assert [(row["pass"], row["failure_reason"]) for row in mine] == [(False, "doc_generation_failed")] * 2
    calls.write_text(json.dumps({"status": "ok"}))
    with pytest.raises(r.Refused):
        r.record_doc_failure(args)


def test_summary_with_only_pilot_records_is_not_judged(tmp_path):
    write_records(tmp_path, [record(r.PILOT, "studio", 1, True), record(r.PILOT, "llm", 1, True)])
    assert r.summarize(r.load_records(tmp_path))["verdict"] == "미실행"


def run_args(tmp_path, **kw):
    base = dict(task="petstore-01", arm="studio", repeat=1, doc=str(tmp_path / "doc.md"), out_root=str(tmp_path / "out"),
                agent="noop", acceptance_root=str(tmp_path / "acc"), work_root=str(tmp_path), keep_workspace=False,
                rerun_harness_fault=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_existing_record_is_skipped_without_touching_it(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "make_workspace", lambda *a: pytest.fail("체크아웃을 만들면 안 된다"))
    path = tmp_path / "out" / "petstore-01" / "studio-r1.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"pass": false}')
    assert r.run(run_args(tmp_path)) == 0
    assert path.read_text() == '{"pass": false}'


def test_interrupted_run_and_second_harness_rerun_are_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(r, "make_workspace", lambda *a: pytest.fail("체크아웃을 만들면 안 된다"))
    task_dir = tmp_path / "out" / "petstore-01"
    task_dir.mkdir(parents=True)
    (task_dir / "studio-r1.started").write_text("{}")
    with pytest.raises(r.Refused, match="중간에 멈춤"):
        r.run(run_args(tmp_path))
    (task_dir / "studio-r1.json").write_text("{}")
    (task_dir / "studio-r1.harness-fault.json").write_text("{}")
    with pytest.raises(r.Refused, match="한 번"):
        r.run(run_args(tmp_path, rerun_harness_fault="docker 데몬 중단"))
    assert (task_dir / "studio-r1.json").exists()


def test_model_rejection_stop_file_blocks_later_runs(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "STOP-model-rejected.json").write_text("{}")
    with pytest.raises(r.Refused, match="모델 id"):
        r.run(run_args(tmp_path, task="petstore-02"))


def test_fresh_checkout_has_one_commit_and_changed_files_catch_agent_commits(tmp_path, monkeypatch):
    src = tmp_path / "src"
    src.mkdir()
    (src / "A.java").write_text("class A {}\n")
    (src / "B.java").write_text("class B {}\n")
    git = lambda *a: r.sh(["git", "-C", str(src), "-c", "user.name=t", "-c", "user.email=t@t", *a])
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "one")
    git("commit", "-q", "--allow-empty", "-m", "two")
    commit = git("rev-parse", "HEAD").strip()
    bare = tmp_path / "cache.git"
    r.sh(["git", "clone", "-q", "--bare", str(src), str(bare)])
    monkeypatch.setattr(r, "CACHE", bare)
    work = tmp_path / "work"
    work.mkdir()

    ws, base = r.make_workspace(commit, work)
    assert ws.parent == work and ws.name.startswith("ws-")
    assert r.sh(["git", "-C", str(ws), "rev-list", "--count", "HEAD"]).strip() == "1"
    (ws / "A.java").write_text("class A { int x; }\n")
    r.sh(["git", "-C", str(ws), "-c", "user.name=a", "-c", "user.email=a@a", "commit", "-qam", "agent"])
    (ws / "B.java").unlink()
    (ws / "new dir").mkdir()
    (ws / "new dir" / "C.java").write_text("class C {}\n")
    (ws / "target").mkdir()
    (ws / "target" / "A.class").write_text("x")
    changed, diff = r.changed_files(ws, base)
    assert changed == ["A.java", "B.java", "new dir/C.java"]
    assert "int x" in diff


def test_parse_events_tokens_rejection_and_contamination(tmp_path):
    ws = tmp_path / "ws-abc"
    events = [
        {"type": "thread.started", "thread_id": "t"},
        {"type": "item.completed", "item": {"id": "1", "type": "command_execution", "command": f"bash -lc 'cat {ws}/pom.xml'"}},
        {"type": "item.completed", "item": {"id": "2", "type": "command_execution",
                                            "command": "bash -lc 'ls /Users/me/Desktop/vscode/prj/kosa_final-public'"}},
        {"type": "item.completed", "item": {"id": "3", "type": "command_execution", "command": "rg acceptance src"}},
        {"type": "turn.completed", "usage": {"input_tokens": 100, "cached_input_tokens": 40, "output_tokens": 7,
                                             "reasoning_output_tokens": 3}},
        {"type": "turn.completed", "usage": {"input_tokens": 50, "output_tokens": 1}},
    ]
    lines = [json.dumps(e) for e in events] + ["not json"]
    got = r.parse_events(lines, ws)
    assert got["tokens"] == {"input": 150, "cached": 40, "output": 8, "reasoning": 3}
    assert not got["model_rejected"] and got["turn_failed"] is None
    flagged = {c["command"]: c for c in got["contamination"]}
    assert set(flagged) == {"bash -lc 'ls /Users/me/Desktop/vscode/prj/kosa_final-public'", "rg acceptance src"}
    assert flagged["rg acceptance src"]["markers"] == ["acceptance"]

    rejected = [json.dumps({"type": "error", "message": "The 'gpt-6.2-sol' model is not supported when using Codex"}),
                json.dumps({"type": "turn.failed", "error": {"message": "unexpected status 400"}})]
    got = r.parse_events(rejected, ws)
    assert got["model_rejected"] and got["turn_failed"] == "unexpected status 400"


# ---------- MES(Gradle) 프로필 ----------

def test_mes_tasks_use_mes_profile_and_spares_are_runnable():
    mes = r.profile_of("be-d-13")
    assert mes["name"] == "mes" and r.profile_of("petstore-01")["name"] == "jpetstore"
    assert mes["main_tasks"] == ["be-b-37", "be-c-12", "be-b-24", "be-e-24"]
    assert {"be-d-13", "be-d-07", "be-a-01", "petstore-06"} <= set(r.ALL_TASKS)
    assert mes["acceptance_root"] == r.HERE / "acceptance_mes" and mes["acceptance_package"] == "com.mes.acceptance"


def test_parse_gradle_results_uses_method_names_and_worst_status(tmp_path):
    path = tmp_path / "harness-results.tsv"
    path.write_text("com.mes.acceptance.XAcceptanceTest\tnamed()\tpass\n"
                    "com.mes.acceptance.XAcceptanceTest\tp(int)[1]\tpass\n"
                    "com.mes.acceptance.XAcceptanceTest\tp(int)[1]\tfail\n"
                    "com.mes.acceptance.XAcceptanceTest$Inner\tnested()\terror\n")
    got = r.parse_gradle_results(path)
    assert got == {"com.mes.acceptance.XAcceptanceTest#named()": "pass", "com.mes.acceptance.XAcceptanceTest#p(int)[1]": "fail",
                   "com.mes.acceptance.XAcceptanceTest$Inner#nested()": "error"}
    assert r.parse_gradle_results(tmp_path / "missing.tsv") == {}
    expected = ["com.mes.acceptance.XAcceptanceTest#named", "com.mes.acceptance.XAcceptanceTest#p",
                "com.mes.acceptance.XAcceptanceTest#nested"]
    assert r.acceptance_results(expected, got, "com.mes.acceptance") == {
        expected[0]: "pass", expected[1]: "fail", expected[2]: "error"}


def test_mes_build_outputs_are_not_changed_files():
    outputs = r.PROFILES["mes"]["build_outputs"]
    changed = ["mes_backend/mes/build/classes/A.class", "mes_backend/mes/.gradle/x", "mes_backend/mes/src/main/java/com/mes/build/B.java",
               "mes_backend/mes/target/C.java"]
    assert [p for p in changed if not r.is_build_output(p, outputs)] == changed[2:]
    assert r.out_of_scope(changed, ["mes_backend/mes/src/**"], outputs) == ["mes_backend/mes/target/C.java"]


def test_mes_summary_counts_no_change_runs_and_judges_by_build_errors(tmp_path):
    mes = r.PROFILES["mes"]
    recs = []
    for t in mes["main_tasks"]:
        for n in (1, 2):
            recs.append({**record(t, "studio", n, True), "doc": "s.md", "changed_file_count": 2})
            recs.append({**record(t, "llm", n, False), "doc": "l.md", "changed_file_count": 0 if n == 1 else 1,
                         "build_ok": False if t == "be-b-37" else True})
    old = {**record("be-b-37", "llm", 2, False), "doc": "l.md", "changed_files": []}  # changed_file_count 이전 기록
    recs = [rec for rec in recs if (rec["task"], rec["arm"], rec["repeat"]) != ("be-b-37", "llm", 2)] + [old]
    recs.append(record(mes["pilot"], "llm", 1, True))
    write_records(tmp_path, recs)
    summary = r.summarize(r.load_records(tmp_path), profile=mes)
    s, l = summary["arms"]["studio"], summary["arms"]["llm"]
    assert (s["pass"], l["pass"], s["no_change"], l["no_change"]) == (8, 0, 0, 5)
    assert l["build_errors"] == 1 and summary["verdict"] == "Studio 우세" and len(summary["pilot_runs"]) == 1
    assert "| 바뀐 파일 0개 실행 | 0 | 5 |" in r.to_markdown(summary) and "빌드 오류 수로 대신" in r.to_markdown(summary)
    s["build_errors"] = 9
    assert r.verdict(s["pass"], l["pass"], s["build_errors"], l["build_errors"]) == "혼재"


def test_doc_failure_records_are_not_no_change_runs(tmp_path):
    calls = tmp_path / "c.json"
    calls.write_text(json.dumps({"status": "failed", "error": "x"}))
    args = argparse.Namespace(task="be-b-37", arm="studio", calls=str(calls), out_root=str(tmp_path / "out"))
    assert r.record_doc_failure(args) == 0
    summary = r.summarize(r.load_records(tmp_path / "out"), profile=r.PROFILES["mes"])
    assert summary["arms"]["studio"]["no_change"] == 0


def test_mes_run_refuses_without_mes_baseline(tmp_path, monkeypatch):
    acc = tmp_path / "acc" / "be-d-13" / "files" / "mes_backend/mes/src/test/java/com/mes/acceptance"
    acc.mkdir(parents=True)
    (acc / "XAcceptanceTest.java").write_text("class XAcceptanceTest { @Test void ok() {} }\n")
    (tmp_path / "acc" / "be-d-13" / "allowed_paths.txt").write_text("mes_backend/mes/src/**\n")
    monkeypatch.setitem(r.PROFILES["mes"], "baseline", tmp_path / "none.json")
    monkeypatch.setattr(r, "make_workspace", lambda *a: pytest.fail("체크아웃을 만들면 안 된다"))
    with pytest.raises(r.Refused, match="prepare --target mes"):
        r.run(run_args(tmp_path, task="be-d-13"))
