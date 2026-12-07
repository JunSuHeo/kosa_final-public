"""Mock-only tests for downstream_eval/make_llm_doc.py. 네트워크·DB 없음."""
import argparse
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
        if path.endswith("/preview"):
            return 409, '{"detail":"원본 UI 준비와 admin(IT) 검토·승인을 완료한 뒤 업무를 게시해 주세요."}'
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
    assert record["error"].startswith("RuntimeError: HTTP 409")
