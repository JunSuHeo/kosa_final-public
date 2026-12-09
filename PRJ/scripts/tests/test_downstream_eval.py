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
                fixed_max_chars=None, provider="openrouter")
    base.update(kw)
    return argparse.Namespace(**base)


ENV = {"OPENROUTER_API_KEY": "k", "OR_USAGE_CAP": "10.5"}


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
        m.run(args(tmp_path, root, sha), post=post, env=ENV, budget_read=lambda key: 1.0)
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
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env=ENV, budget_read=lambda key: 1.0) == 0
    assert (tmp_path / "out" / "t-1.llm.md").read_text(encoding="utf-8") == doc()
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert (record["status"], record["response_id"], record["usage"]["completion_tokens"], record["model"]) == ("ok", "resp-1", 7, "m")
    assert record["outline_match"] is True and record["max_chars"] == m.measured_length(STUDIO)
    assert len(post.calls) == 1 and post.calls[0]["usage"] == {"include": True}
    assert post.calls[0]["reasoning"] == {"effort": "low"} and record["reasoning_effort"] == "low"
    with pytest.raises(m.Refused):  # 재호출 거부
        m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env=ENV, budget_read=lambda key: 1.0)


def test_over_limit_is_failure_not_truncated(tmp_path, repo):
    root, sha = repo
    cap = m.measured_length(STUDIO)
    text = doc("가" * (cap - len(doc()) + 1))
    post = fake_post(text)
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env=ENV, budget_read=lambda key: 1.0) == 1
    out = tmp_path / "out"
    assert not (out / "t-1.llm.md").exists()
    assert (out / "t-1.llm.rejected.md").read_text(encoding="utf-8") == text
    record = __import__("json").loads((out / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert record["status"] == "failed" and record["error"].startswith("over_limit") and record["length"] == cap + 1


def test_fixed_cap_when_studio_doc_failed(tmp_path, repo):
    root, sha = repo
    a = args(tmp_path, root, sha, confirm_live=True, studio_doc=None, fixed_max_chars=len(doc()) + 3)
    assert m.run(a, post=fake_post(doc("가" * 4)), env=ENV, budget_read=lambda key: 1.0) == 1
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert (record["cap_source"], record["max_chars"], record["studio_doc_chars"]) == ("fixed_after_studio_failure", len(doc()) + 3, None)
    assert record["error"].startswith("over_limit")


def test_at_limit_is_accepted(tmp_path, repo):
    root, sha = repo
    text = doc("가" * (m.measured_length(STUDIO) - len(doc())))
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post(text), env=ENV, budget_read=lambda key: 1.0) == 0


def test_studio_outline_mismatch_refused(tmp_path, repo):
    root, sha = repo
    post = fake_post(doc())
    broken = STUDIO.replace("\n# 와이어프레임\n", "\n")
    with pytest.raises(m.Refused):
        m.run(args(tmp_path, root, sha, confirm_live=True, studio_doc=studio_doc(tmp_path, broken, "broken.md")), post=post,
              env=ENV, budget_read=lambda key: 1.0)
    assert not post.calls


def test_outline_mismatch_in_output_is_recorded(tmp_path, repo):
    root, sha = repo
    text = doc().replace("## 미결정\n", "")
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post(text), env=ENV, budget_read=lambda key: 1.0) == 0
    record = __import__("json").loads((tmp_path / "out" / "t-1.llm.call.json").read_text(encoding="utf-8"))
    assert record["outline_match"] is False


def test_incomplete_response_is_failure(tmp_path, repo):
    root, sha = repo
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=fake_post("짧음", "length"),
                 env=ENV, budget_read=lambda key: 1.0) == 1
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
        {"id": "mine", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": True, "prepare_ui": True},
        {"id": "direct", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": True,
         "prepare_ui": False, "analysis_paths": []},
        {"id": "fe", "kind": "local", "repository": "mes-fe", "ref": "HEAD", "can_manage": True,
         "prepare_ui": False, "analysis_paths": ["mes_fe"]},
    ]
    monkeypatch.setattr(s, "request", lambda api, method, path, body=None, raw=False: (200, listed))
    assert s.find_source("http://x", "jpetstore", True)["id"] == "mine"
    assert s.find_source("http://x", "jpetstore", False)["id"] == "direct"
    assert s.find_source("http://x", "mes-fe", False) is None
    assert s.find_source("http://x", "mes-fe", False, ["mes_fe"])["id"] == "fe"
    assert s.find_source("http://x", "missing", True) is None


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

    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openrouter", "model": "openai/gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.time, "sleep", lambda seconds: None)
    out = tmp_path / "r1" / "studio.md"
    args = argparse.Namespace(api="http://x", task_id="t-1", repository="jpetstore", out=str(out), stop_worker="",
                              golden=str(tmp_path / "golden.json"), confirm_live=True, flow="conversation",
                              register_only=False)

    assert s.run(args, check_budget=lambda: 1.0, read_usage=lambda: 1.5) == 1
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
                          "prepare_ui": True, "analysis_paths": [], "current_snapshot_id": "snap-1"}]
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
            proposal = {"id": "prop", "issues": [{"severity": "warning"}], "review_needs_preparation": False,
                        "review_items": [], "review_token": "t" * 64} if self.job["status"] == "waiting_review" else None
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


def run_fake(tmp_path, monkeypatch, fake, flow="conversation"):
    import io
    import json
    import make_studio_doc as s

    golden(tmp_path, "c0ffee")
    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openrouter", "model": "openai/gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.time, "sleep", lambda seconds: None)
    out = tmp_path / "c1" / "studio.md"
    args = argparse.Namespace(api="http://x", task_id="t-1", repository="jpetstore", out=str(out), stop_worker="",
                              golden=str(tmp_path / "golden.json"), confirm_live=True, flow=flow, register_only=False)
    code = s.run(args, check_budget=lambda: 1.0, read_usage=lambda: 1.25)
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


class FakeDirect:
    """generate 흐름과 PR #99·#100 검토 단계를 흉내 내는 API."""

    def __init__(self, choices=("A안", "B안")):
        self.calls, self.phase, self.choices, self.polls = [], "generating", list(choices), 0

    def proposal(self):
        if self.phase == "prepare":
            return {"id": "prop1", "issues": [], "review_needs_preparation": True, "review_items": [], "review_token": "a" * 64}
        if self.phase == "items":
            return {"id": "prop1", "issues": [{"severity": "warning"}], "review_needs_preparation": False,
                    "review_token": "b" * 64, "review_items": [
                        {"id": "i1", "blocking": False, "status": "open", "choices": []},
                        {"id": "i2", "blocking": True, "status": "open", "choices": self.choices, "question": "q"}]}
        return {"id": "prop2", "issues": [{"severity": "warning"}], "review_needs_preparation": False,
                "review_token": "d" * 64, "review_items": [{"id": "i1", "blocking": False, "status": "confirmed"}],
                "validation": {"state": "ready"}}

    def __call__(self, api, method, path, body=None, raw=False):
        self.calls.append((method, path, body))
        if (method, path) == ("GET", "/api/sources"):
            return 200, [{"id": "src", "kind": "local", "repository": "jpetstore", "ref": "HEAD", "can_manage": True,
                          "prepare_ui": False, "analysis_paths": [], "current_snapshot_id": "snap-1"}]
        if path == "/api/sources/src/analyze":
            return 200, {"id": "snap-1", "status": "queued"}
        if path == "/api/sources/src/snapshots/snap-1":
            return 200, {"id": "snap-1", "status": "ready", "commit_sha": "c0ffee", "analysis": {"manifest": []}}
        if path == "/api/sources/src/snapshots/snap-1/preview":
            return 200, {"context": {"retrieval": "hybrid", "evidence": [1, 2]}, "fingerprint": "f" * 64,
                         "consent_scope": "plan+stage_packs.v2", "model": {"provider": "openrouter", "model": "m"}}
        if (method, path) == ("POST", "/api/projects"):
            return 201, {"id": "p"}
        if path == "/api/projects/p":
            self.polls += 1
            if self.phase in ("generating", "revising") and self.polls % 2:
                return 200, {"job": {"id": "j", "status": "running_v2"}, "proposal": None}
            if self.phase == "generating":
                self.phase = "prepare"
            if self.phase == "revising":
                self.phase = "done"
            return 200, {"job": {"id": "j", "status": "waiting_review", "partial": {}}, "proposal": self.proposal(),
                         "project": {}, "messages": []}
        if path == "/api/projects/p/proposals/prop1/review/prepare":
            self.phase = "items"
            return 200, {"ready": True}
        if path.startswith("/api/projects/p/proposals/prop1/review/items/"):
            return 200, {"token": ("c" if path.endswith("i1") else "e") * 64}
        if path == "/api/projects/p/proposals/prop1/review/apply":
            self.phase = "revising"
            return 201, {"id": body["id"]}
        if path == "/api/projects/p/proposals/prop2/approve":
            return 200, {"version": 1}
        if "/export" in path:
            return 200, "# 기획"
        raise AssertionError((method, path))


def test_studio_generate_flow_follows_review_rules(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    fake = FakeDirect()
    code, out, record, sent = run_fake(tmp_path, monkeypatch, fake, flow="generate")
    assert code == 0 and out.read_text(encoding="utf-8") == "# 기획"
    assert "/api/sources" not in sent and "start_mode" not in sent["/api/projects"]
    assert sent["/api/projects"]["code_consent"] == "f" * 64
    puts = [(path.rsplit("/", 1)[1], body) for method, path, body in fake.calls if method == "PUT"]
    assert puts == [("i1", {"action": "confirm", "token": "b" * 64}),
                    ("i2", {"action": "change", "answer": "A안", "token": "c" * 64})]
    assert sent["/api/projects/p/proposals/prop1/review/apply"]["token"] == "e" * 64
    assert sent["/api/projects/p/proposals/prop2/approve"] == {"expected_version": 0, "acknowledge_warnings": True,
                                                              "review_token": "d" * 64}
    assert [s["step"] for s in record["review"]["steps"]] == ["prepare", "apply", "confirm"]
    assert record["openrouter_usage_before"] == 1.0 and record["openrouter_usage_delta"] == 0.25


def test_studio_review_item_without_choices_is_failure(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    fake = FakeDirect(choices=())
    code, out, record, sent = run_fake(tmp_path, monkeypatch, fake, flow="generate")
    assert code == 1 and not out.exists() and not any(path.endswith("/approve") for path in sent)
    assert record["error"].startswith("RuntimeError: 선택지 없는 답 필요 검토 항목")


def test_studio_generate_flow_needs_direct_source(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    fake = FakeStudio()  # prepare_ui=true 소스만 있다
    with pytest.raises(m.Refused):
        run_fake(tmp_path, monkeypatch, fake, flow="generate")
    assert not any(method == "POST" for method, _, _ in fake.calls)


def test_studio_budget_exhausted_stops_before_any_call(tmp_path, monkeypatch):
    import io
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    fake = FakeDirect()
    golden(tmp_path, "c0ffee")
    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openrouter", "model": "openai/gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s, "request", fake)
    out = tmp_path / "b" / "studio.md"
    args = argparse.Namespace(api="http://x", task_id="t-1", repository="jpetstore", out=str(out), stop_worker="",
                              golden=str(tmp_path / "golden.json"), confirm_live=True, flow="generate", register_only=False)

    def exhausted():
        raise s.or_budget.BudgetExhausted("usage 10.6 >= 10.5")

    assert s.run(args, check_budget=exhausted) == 3
    assert json.loads(out.with_suffix(".calls.json").read_text())["status"] == "budget_exhausted"
    assert not any(method == "POST" for method, _, _ in fake.calls)


def test_studio_register_only_in_mock(monkeypatch):
    import io
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    posted = []

    def fake(api, method, path, body=None, raw=False):
        if method == "GET":
            return 200, []
        posted.append(body)
        return 201, {"id": "new", **body}

    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'{"auth_mode":"mock","ai_mode":"live"}'))
    with pytest.raises(m.Refused):
        s.register("http://x", "mes-fe", "mes-fe", ["mes_fe"])
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'{"auth_mode":"mock","ai_mode":"mock"}'))
    assert s.register("http://x", "mes-fe", "mes-fe", ["mes_fe"])["id"] == "new"
    assert posted == [{"name": "mes-fe", "kind": "local", "repository": "mes-fe", "ref": "HEAD",
                       "analysis_paths": ["mes_fe"], "prepare_ui": False}]


def test_llm_doc_uses_openrouter_and_records_cost(tmp_path, repo):
    root, sha = repo
    post = fake_post(doc())
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env=ENV, budget_read=lambda key: 2.0) == 0
    record = json.loads((tmp_path / "out" / "t-1.llm.call.json").read_text())
    assert record["provider"] == "openrouter" and record["cost_usd"] == 0.01 and record["openrouter_usage_before"] == 2.0
    assert post.calls[0]["usage"] == {"include": True} and post.calls[0]["reasoning"] == {"effort": "low"}
    assert m.DEFAULT_MODEL == "openai/gpt-6-luna"


def test_llm_doc_budget_exhausted_does_not_call(tmp_path, repo):
    root, sha = repo
    post = fake_post(doc())
    assert m.run(args(tmp_path, root, sha, confirm_live=True), post=post, env=ENV, budget_read=lambda key: 10.5) == 3
    assert post.calls == []
    assert json.loads((tmp_path / "out" / "t-1.llm.call.json").read_text())["status"] == "budget_exhausted"
    with pytest.raises(m.Refused):  # 상한이 없으면 호출하지 않는다
        m.run(args(tmp_path, root, sha, confirm_live=True, out=str(tmp_path / "x.md")), post=post,
              env={"OPENROUTER_API_KEY": "k"}, budget_read=lambda key: 0.0)


def test_mes_task_reads_golden_v3():
    request, commit = m.load_task("be-d-13")
    assert request.startswith("작업별 원료 투입 기록") and commit == "b6cf54b23959601d0f2523c141bbaeb02aefa1bc"


def openai_post(content):
    calls = []

    def post(body, key, timeout):
        calls.append((body, key))
        return 200, {"id": "resp-o", "model": "gpt-6-luna-2026", "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
                     "usage": {"prompt_tokens": 50, "completion_tokens": 20, "prompt_tokens_details": {"cached_tokens": 4},
                               "completion_tokens_details": {"reasoning_tokens": 9}}}

    post.calls = calls
    return post


def test_llm_doc_openai_provider_skips_openrouter_budget(tmp_path, repo):
    root, sha = repo
    post = openai_post(doc())
    a = args(tmp_path, root, sha, confirm_live=True, provider="openai", model=None)
    budget = lambda key: pytest.fail("OpenAI 경로는 OpenRouter usage 를 조회하지 않는다")
    assert m.run(a, post=post, env={"OPENAI_API_KEY": "ok", "OPENAI_MODEL": "gpt-6-luna"}, budget_read=budget) == 0
    record = json.loads((tmp_path / "out" / "t-1.llm.call.json").read_text())
    assert (record["provider"], record["model"], record["response_model"]) == ("openai", "gpt-6-luna", "gpt-6-luna-2026")
    assert record["tokens"] == {"input": 50, "cached": 4, "output": 20, "reasoning": 9}
    assert record["openrouter_usage_before"] is None and post.calls[0][1] == "ok" and post.calls[0][0]["model"] == "gpt-6-luna"
    with pytest.raises(m.Refused):  # 키가 없으면 호출하지 않는다
        m.run(args(tmp_path, root, sha, confirm_live=True, provider="openai", model="x", out=str(tmp_path / "y.md")),
              post=post, env={})
    with pytest.raises(m.Refused):  # 모델이 없으면 호출하지 않는다
        m.run(args(tmp_path, root, sha, confirm_live=True, provider="openai", model=None, out=str(tmp_path / "z.md")),
              post=post, env={"OPENAI_API_KEY": "ok"})
    assert len(post.calls) == 1


def test_planning_outline_from_conversation_flow_is_followed(tmp_path, repo, capsys):
    root, sha = repo
    planning = STUDIO.replace("\n# 코딩 도구 인계\n", "\n" + "\n".join(m.PLANNING_HEADINGS) + "\n# 코딩 도구 인계\n")
    assert m.outline(planning) == m.OUTLINE_PLANNING
    a = args(tmp_path, root, sha, dry_run=True, studio_doc=studio_doc(tmp_path, planning, "planning.md"))
    assert m.run(a, env={}) == 0
    out = capsys.readouterr().out
    assert out.index("# 와이어프레임") < out.index("# 업무 정책") < out.index("# 검수 시나리오 (모의 검토용)") < out.index("# 코딩 도구 인계")
    text = "# B 제목\n" + "\n".join(m.OUTLINE_PLANNING) + "\n"
    a = args(tmp_path, root, sha, confirm_live=True, studio_doc=studio_doc(tmp_path, planning, "planning.md"))
    assert m.run(a, post=fake_post(text), env=ENV, budget_read=lambda key: 1.0) == 0
    assert json.loads((tmp_path / "out" / "t-1.llm.call.json").read_text())["outline_match"] is True
    _, user = m.build_prompt("요청", "c" * 40, ["A.java"], 10)
    assert "# 업무 정책" not in user  # generate 흐름 목차는 그대로


def test_studio_mes_task_with_openai_stack_uses_mes_source_and_no_openrouter(tmp_path, monkeypatch):
    import io
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    golden_path = tmp_path / "g.json"
    golden_path.write_text(json.dumps({"repos": [{"id": "mes-backend", "commit": "c0ffee"}],
                                       "cases": [{"id": "be-x-1", "repo": "mes-backend", "request": "요청 문장"}]}))
    fake = FakeDirect()
    listing = [{"id": "src", "kind": "local", "repository": "mes", "ref": "HEAD", "can_manage": True,
                "prepare_ui": False, "analysis_paths": ["mes_backend"], "current_snapshot_id": "snap-1"}]
    original = fake.__call__
    monkeypatch.setattr(s, "request", lambda api, method, path, body=None, raw=False:
                        (fake.calls.append((method, path, body)) or (200, listing)) if (method, path) == ("GET", "/api/sources")
                        else original(api, method, path, body, raw))
    health = {"auth_mode": "mock", "ai_mode": "live", "provider": "openai", "model": "gpt-6-luna"}
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(json.dumps(health).encode()))
    monkeypatch.setattr(s.time, "sleep", lambda seconds: None)
    monkeypatch.delenv("EVAL_DOC_MODEL", raising=False)
    monkeypatch.setenv("OPENAI_MODEL", "gpt-6-luna")
    out = tmp_path / "m" / "studio.md"
    a = argparse.Namespace(api="http://x", task_id="be-x-1", repository="mes", out=str(out), stop_worker="",
                           golden=str(golden_path), confirm_live=True, flow="generate", register_only=False, provider="openai")
    no_openrouter = lambda: pytest.fail("openai 스택에서는 OpenRouter 를 조회하지 않는다")
    assert s.run(a, check_budget=no_openrouter, read_usage=no_openrouter) == 0
    record = json.loads(out.with_suffix(".calls.json").read_text())
    assert record["provider"] == "openai" and "openrouter_usage_before" not in record and record["status"] == "ok"
    monkeypatch.setenv("OPENAI_MODEL", "other")
    with pytest.raises(m.Refused, match="격리 스택 설정"):
        s.run(argparse.Namespace(**{**vars(a), "out": str(tmp_path / "n.md")}), check_budget=no_openrouter)
    assert s.source_target("be-d-13") == ("mes-backend", ["mes_backend"]) and s.source_target("petstore-01") == ("jpetstore", [])


def test_studio_registers_mes_source_with_analysis_paths(monkeypatch):
    import io
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "downstream_eval"))
    import make_studio_doc as s

    posted = []

    def fake(api, method, path, body=None, raw=False):
        if method == "GET":
            return 200, []
        posted.append(body)
        return 201, {"id": "new", **body}

    monkeypatch.setattr(s, "request", fake)
    monkeypatch.setattr(s.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b'{"auth_mode":"mock","ai_mode":"mock"}'))
    a = argparse.Namespace(api="http://x", task_id="be-d-13", repository="mes", register_only=True)
    assert s.run(a) == 0
    assert posted == [{"name": "mes-backend", "kind": "local", "repository": "mes", "ref": "HEAD",
                       "analysis_paths": ["mes_backend"], "prepare_ui": False}]
