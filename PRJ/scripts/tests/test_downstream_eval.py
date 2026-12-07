"""Mock-only tests for downstream_eval/make_llm_doc.py. 네트워크·DB 없음."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
import make_llm_doc as m  # noqa: E402


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    (root / "A.java").write_text("class A {}\n")
    (root / "img.bin").write_bytes(b"\x00\x01\x02")
    run = lambda *a: subprocess.run(["git", "-C", str(root), *a], check=True, capture_output=True)
    run("init", "-q")
    run("add", ".")
    run("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x")
    sha = run("rev-parse", "HEAD").stdout.decode().strip()
    return root, sha


def golden(tmp_path, sha):
    path = tmp_path / "golden.json"
    path.write_text(
        '{"repos":[{"id":"jpetstore","commit":"%s"}],"cases":[{"id":"t-1","repo":"jpetstore","request":"요청 문장"}]}' % sha,
        encoding="utf-8",
    )
    return str(path)


QUOTE = "\n    String quoted = code();\n    return quoted;\n"
STUDIO = "기획 확정본 v1\n\n# 제품 제목\n" + "\n".join(m.OUTLINE) + "\n\n### E-1\nA.java:1–2 · SHA-256 x\n" + QUOTE


def studio_doc(tmp_path, text=STUDIO, name="studio.md"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def doc(extra=""):
    return "# B 제목\n" + "\n".join(m.OUTLINE) + "\n" + extra


def args(tmp_path, repo_root, sha, **kw):
    base = dict(task_id="t-1", repo=str(repo_root), out=str(tmp_path / "out" / "t-1.llm.md"), model="m",
                studio_doc=studio_doc(tmp_path), golden=golden(tmp_path, sha), dry_run=False, confirm_live=False,
                fixed_max_chars=None)
    base.update(kw)
    return argparse.Namespace(**base)


def fake_post(content, finish="stop"):
    calls = []

    def post(body, key, timeout):
        calls.append(body)
        return 200, {"id": "resp-1", "usage": {"prompt_tokens": 5, "completion_tokens": 7, "cost": 0.01},
                     "choices": [{"message": {"content": content}, "finish_reason": finish}]}

    post.calls = calls
    return post


def test_dry_run_prints_prompt_without_calling(tmp_path, repo, capsys):
    root, sha = repo
    post = fake_post("x")
    assert m.run(args(tmp_path, root, sha, dry_run=True), post=post, env={}) == 0
    out = capsys.readouterr().out
    cap = len(STUDIO) - len(QUOTE) + 1  # 인용 줄 두 개와 그 줄바꿈만 빠진다
    assert m.measured_length(STUDIO) == cap
    assert "요청 문장" in out and "A.java" in out and "img.bin" not in out and f"{cap}자 이하" in out
    assert not post.calls and not (tmp_path / "out").exists()


def test_refuses_without_confirm_live_or_key(tmp_path, repo):
    root, sha = repo
    post = fake_post("x")
    with pytest.raises(m.Refused):
        m.run(args(tmp_path, root, sha), post=post, env={"OPENAI_API_KEY": "k"})
    with pytest.raises(m.Refused):
        m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env={})
    assert not post.calls


def test_wrong_head_refused(tmp_path, repo):
    root, _ = repo
    with pytest.raises(m.Refused):
        m.run(args(tmp_path, root, "0" * 40, dry_run=True), env={})


def test_success_saves_doc_and_record(tmp_path, repo):
    root, sha = repo
    post = fake_post(doc())
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env={"OPENAI_API_KEY": "k"}) == 0
    assert (tmp_path / "out" / "t-1.llm.md").read_text(encoding="utf-8") == doc()
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert (record["status"], record["response_id"], record["usage"]["completion_tokens"], record["model"]) == ("ok", "resp-1", 7, "m")
    assert record["outline_match"] is True and record["max_chars"] == m.measured_length(STUDIO)
    assert len(post.calls) == 1 and "usage" not in post.calls[0]
    assert post.calls[0]["reasoning"] == {"effort": "low"} and record["reasoning_effort"] == "low"
    with pytest.raises(m.Refused):  # 재호출 거부
        m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env={"OPENAI_API_KEY": "k"})


def test_over_limit_is_failure_not_truncated(tmp_path, repo):
    root, sha = repo
    cap = m.measured_length(STUDIO)
    text = doc("가" * (cap - len(doc()) + 1))
    post = fake_post(text)
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env={"OPENAI_API_KEY": "k"}) == 1
    out = tmp_path / "out"
    assert not (out / "t-1.llm.md").exists()
    assert (out / "t-1.llm.rejected.md").read_text(encoding="utf-8") == text
    record = __import__("json").loads((out / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed" and record["error"].startswith("over_limit") and record["length"] == cap + 1


def test_fixed_cap_when_studio_doc_failed(tmp_path, repo):
    root, sha = repo
    a = args(tmp_path, root, sha, confirm_live=True, studio_doc=None, fixed_max_chars=len(doc()) + 3)
    assert m.run(a, post=fake_post(doc("가" * 4)), env={"OPENAI_API_KEY": "k"}) == 1
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert (record["cap_source"], record["max_chars"], record["studio_doc_chars"]) == ("fixed_after_studio_failure", len(doc()) + 3, None)
    assert record["error"].startswith("over_limit")


def test_at_limit_is_accepted(tmp_path, repo):
    root, sha = repo
    text = doc("가" * (m.measured_length(STUDIO) - len(doc())))
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post(text), env={"OPENAI_API_KEY": "k"}) == 0


def test_studio_outline_mismatch_refused(tmp_path, repo):
    root, sha = repo
    post = fake_post(doc())
    broken = STUDIO.replace("\n# 와이어프레임\n", "\n")
    with pytest.raises(m.Refused):
        m.run(args(tmp_path, root, sha, confirm_live=True, studio_doc=studio_doc(tmp_path, broken, "broken.md")), post=post,
              env={"OPENAI_API_KEY": "k"})
    assert not post.calls


def test_outline_mismatch_in_output_is_recorded(tmp_path, repo):
    root, sha = repo
    text = doc().replace("## 미결정\n", "")
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post(text), env={"OPENAI_API_KEY": "k"}) == 0
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert record["outline_match"] is False


def test_incomplete_response_is_failure(tmp_path, repo):
    root, sha = repo
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post("짧음", "length"),
                 env={"OPENAI_API_KEY": "k"}) == 1
    assert not (tmp_path / "out" / "t-1.llm.md").exists()


def test_studio_question_rule():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    questions = [{"key": "a", "title": "A", "options": ["첫째", "둘째"]}, {"key": "b", "title": "B", "options": ["x"]}]
    assert s.answers_for({"questions": questions, "partial": {}}) == ({"a": "", "b": ""}, None)
    assert s.answers_for({"questions": questions, "partial": {"critical_questions": True, "question_round": "r1"}}) == (
        {"a": "첫째", "b": "x"}, "r1")


def test_real_template_splits_on_marker_lines():
    system, user = m.build_prompt("요청 문장", "c" * 40, ["A.java"], 123)
    assert system.startswith("당신은") and "<!--" not in system and "<!--" not in user
    assert user.startswith("## 변경 요청") and "123자 이하" in user and "{{" not in system + user


def test_studio_reuses_existing_source(monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    listed = [
        {"id": "other", "kind": "local", "repository": "elsewhere", "ref": "HEAD", "can_manage": True},
        {"id": "assigned", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": False},
        {"id": "mine", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": True},
    ]
    monkeypatch.setattr(s, "request", lambda api, method, path, body=None, raw=False: (200, listed))
    assert s.find_source("http://x", "jpetstore")["id"] == "mine"
    assert s.find_source("http://x", "missing") is None


def test_studio_waits_for_snapshot_made_by_ui_preparation(tmp_path, monkeypatch):
    """live: analyze 가 스냅샷 id 없이 queued 를 돌려주면 소스의 current_snapshot_id 를 기다린다."""
    import io
    import json
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    golden(tmp_path, "c0ffee")
    listings = iter([None, None, "snap-1"])
    calls = []

    def fake(api, method, path, body=None, raw=False):
        calls.append((method, path))
        if (method, path) == ("GET", "/api/sources"):
            current = next(listings, "snap-1")
            return 200, [{"id": "src", "kind": "local", "repository": "elsewhere", "ref": "HEAD", "can_manage": True,
                          "current_snapshot_id": current}]
        if (method, path) == ("POST", "/api/sources"):
            return 201, {"id": "src"}
        if path == "/api/sources/src/analyze":
            return 200, {"id": None, "status": "queued", "ui_preparation": {"status": "queued"}}
        if path == "/api/sources/src/snapshots/snap-1":
            return 200, {"id": "snap-1", "status": "ready", "commit_sha": "c0ffee", "analysis_version": "v",
                         "error": None, "analysis": {"manifest": []},
                         "ui_preparation": {"status": "unsupported", "error": "앱 없음"}}
        if path == "/api/sources/src/ui-activation":
            return 200, {"status": "unsupported", "error": "앱 없음", "workflow_id": "w"}
        raise AssertionError(path)

    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": "gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.time, "sleep", lambda seconds: None)
    out = tmp_path / "r1" / "studio.md"
    args = argparse.Namespace(api="http://x", task_id="t-1", repository="jpetstore", out=str(out), stop_worker="",
                              golden=str(tmp_path / "golden.json"), confirm_live=True)

    assert s.run(args) == 1
    record = json.loads(out.with_suffix(".calls.json").read_text())
    assert ("GET", "/api/sources/src/snapshots/snap-1") in calls
    assert not any("None" in path for _, path in calls)
    assert record["snapshot"]["status"] == "ready"
    assert record["ui_preparation"] == {"status": "unsupported", "error": "앱 없음"}
    assert "analyze_to_ready_snapshot_seconds" in record["timings"]
    assert record["error"] == "RuntimeError: 원본 UI 준비 unsupported: 앱 없음"


class FakeStudio:
    """74fd60e 의 실제 흐름을 흉내 내는 API. 받은 요청을 calls 에 남긴다."""

    def __init__(self, passed=True):
        self.calls, self.passed = [], passed
        self.ui = iter(["app_selection", "drafting", "review", "ready"])
        self.ui_status = next(self.ui)
        self.jobs = iter([{"id": "j1", "kind": "discuss", "status": "completed", "partial": {
            "discussion": {"questions": [{"title": "되묻기"}]}}, "usage": [{"stage": "discuss"}]},
            {"id": "j2", "status": "awaiting_answers", "partial": {"critical_questions": True, "question_round": "r1"},
             "questions": [{"key": "k", "title": "정책", "options": ["첫째", "둘째"]}]},
            {"id": "j2", "status": "waiting_review", "partial": {"pipeline_version": "planning.v1"}, "usage": []}])
        self.job = next(self.jobs)

    def __call__(self, api, method, path, body=None, raw=False):
        self.calls.append((method, path, body))
        ui = "/api/sources/src/ui-activation"
        if (method, path) == ("GET", "/api/sources"):
            return 200, [{"id": "src", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": True,
                          "current_snapshot_id": "snap-1"}]
        if path == "/api/sources/src/analyze":
            return 200, {"id": "snap-1", "status": "queued"}
        if path == "/api/sources/src/snapshots/snap-1":
            return 200, {"id": "snap-1", "status": "ready", "commit_sha": "c0ffee", "analysis": {"manifest": []}}
        if path == ui:
            if self.ui_status == "drafting":
                self.ui_status = next(self.ui)
            return 200, {"status": self.ui_status, "workflow_id": "w", "app_path": None,
                         "apps": [{"path": "web"}, {"path": "admin"}], "model": {"provider": "openai", "model": "m"},
                         "validation": {"passed": self.passed, "total": 2, "verified": 2 if self.passed else 1},
                         "adapter_hash": "ah", "validation_hash": "vh"}
        if path in (ui + "/select-app", ui + "/approve"):
            self.ui_status = next(self.ui)
            return 200, {}
        if path.endswith("/publication-preview"):
            return 200, {"design_profile": {"d": 1}, "fingerprint": "f" * 64, "consent_scope": "scope",
                         "model": {"provider": "openai", "model": "m"}, "context": {"retrieval": "hybrid", "evidence": [1]}}
        if path == "/api/sources/src/publish":
            return 200, {"id": "pub", "snapshot_id": "snap-1"}
        if (method, path) == ("POST", "/api/projects"):
            return 201, {"id": "p"}
        if path == "/api/projects/p":
            proposal = {"id": "prop", "issues": [{"severity": "warning"}]} if self.job["status"] == "waiting_review" else None
            return 200, {"project": {"idea": "요청 문장", "conversation_brief": {"problem": "x"}}, "job": self.job,
                         "proposal": proposal, "messages": [{"role": "user", "content": "요청 문장"},
                                                            {"role": "assistant", "content": "되묻기"}]}
        if path in ("/api/projects/p/jobs", "/api/projects/p/jobs/j2/answers"):
            self.job = next(self.jobs)
            return 201, self.job
        if path.endswith("/approve"):
            return 200, {"version": 1}
        if "/export" in path:
            return 200, "# 기획"
        raise AssertionError(path)


def run_fake(tmp_path, monkeypatch, fake):
    import io
    import json
    import make_studio_doc as s

    golden(tmp_path, "c0ffee")
    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": "gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.time, "sleep", lambda seconds: None)
    out = tmp_path / "c1" / "studio.md"
    args = argparse.Namespace(api="http://x", task_id="t-1", repository="jpetstore", out=str(out), stop_worker="",
                              golden=str(tmp_path / "golden.json"), confirm_live=True)
    code = s.run(args)
    sent = {path: body for method, path, body in fake.calls if method == "POST"}
    return code, out, json.loads(out.with_suffix(".calls.json").read_text()), sent


def test_studio_plays_admin_and_planner_through_conversation_flow(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    code, out, record, sent = run_fake(tmp_path, monkeypatch, FakeStudio())
    assert code == 0 and out.read_text(encoding="utf-8") == "# 기획"
    ui = "/api/sources/src/ui-activation"
    assert sent[ui + "/select-app"] == {"setup_id": "w", "app_path": "web", "provider": "openai", "model": "m", "consent": True}
    assert sent[ui + "/approve"] == {"setup_id": "w", "adapter_hash": "ah", "validation_hash": "vh", "confirmed_original": True}
    assert sent["/api/sources/src/publish"]["fingerprint"] == "f" * 64
    assert sent["/api/projects"]["start_mode"] == "conversation" and sent["/api/projects"]["source_publication_id"] == "pub"
    assert sent["/api/projects/p/jobs"] == {"base_version": 0, "kind": "generate", "request": "요청 문장",
                                            "target_id": None, "base_proposal_id": None}
    assert sent["/api/projects/p/jobs/j2/answers"] == {"base_version": 0, "answers": {"k": "첫째"}, "question_round": "r1"}
    assert [s["step"] for s in record["ui_activation"]["automated_admin_steps"]] == ["select_app", "approve"]
    assert record["discuss"]["questions"] == ["되묻기"] and record["issues"] == {"blocking": 0, "warning": 1}
    assert json.loads(out.with_suffix(".project.json").read_text())["messages"][0]["content"] == "요청 문장"


def test_studio_does_not_approve_unverified_adapter(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    code, out, record, sent = run_fake(tmp_path, monkeypatch, FakeStudio(passed=False))
    assert code == 1 and not out.exists()
    assert "/api/sources/src/ui-activation/approve" not in sent and "/api/projects" not in sent
    assert record["ui_activation"]["validation"] == {"passed": False, "total": 2, "verified": 1}
    assert record["error"].startswith("RuntimeError: 원본 UI 준비 review")
