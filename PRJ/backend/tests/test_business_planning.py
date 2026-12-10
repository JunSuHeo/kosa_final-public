import copy
from uuid import uuid4

import psycopg
import pytest

from app import main, source_api, worker
from app.config import settings
from app.db import connect
from app.generation import ModelError
from app.repositories import process_analysis
from app.schema import Block, DesignProfile, Question
from app.worker import process
from test_source_planning import repos, register, queue, source_body, git
from test_studio import bundle, approve

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


def publish(client, source, snapshot):
    preview = client.post(f"/api/sources/{source}/snapshots/{snapshot}/publication-preview", json={})
    assert preview.status_code == 200, preview.text
    preview = preview.json()
    body = {"snapshot_id": snapshot, "fingerprint": preview["fingerprint"], "design_profile": preview["design_profile"],
            "consent_scope": preview["consent_scope"], "model": preview["model"]}
    result = client.post(f"/api/sources/{source}/publish", json=body)
    assert result.status_code == 200, result.text
    return result.json(), body


def setup_business(client, repos):
    theme = repos / "alpha" / "theme.css"
    theme.write_text(":root { --brand-primary: #0c7a6b; --background: #ffffff; --surface: #f5faf8; --text: #172033; }\n.sidebar { border-radius: 4px; gap: 12px; font-family: Arial, sans-serif; }")
    git(repos / "alpha", "add", "theme.css")
    git(repos / "alpha", "commit", "-qm", "design fixture")
    source = register(client, "alpha")
    snapshot = queue(client, source)
    process_analysis(snapshot["id"])
    publication, _ = publish(client, source, snapshot["id"])
    body = source_body(source, snapshot, start_mode="conversation", source_publication_id=publication["id"],
                       idea="발주 담당자가 주문을 확인한 뒤 승인하도록 업무를 개선하고 싶어요.")
    pid = start(client, body)
    return pid, source, snapshot, body


def start(client, body, headers=None):
    """A business conversation start: 202 at once, then the worker creates the project. Returns its ID."""
    queued = client.post("/api/projects", json=body, headers=headers)
    assert queued.status_code == 202, queued.text
    assert queued.json() == {"id": body["id"], "status": "queued", "project_id": None, "error": None}
    main.process_start(body["id"])
    status = client.get(f"/api/projects/starts/{body['id']}", headers=headers).json()
    assert status["status"] == "completed", status
    return status["project_id"]


def job(client, pid, kind, request="정리한 업무로 기획해 주세요", proposal=None, **fields):
    body = {"id": str(uuid4()), "base_version": bundle(client, pid)["project"]["current_version"],
            "kind": kind, "request": request, "base_proposal_id": proposal, **fields}
    result = client.post(f"/api/projects/{pid}/jobs", json=body)
    assert result.status_code == 201, result.text
    process(result.json()["id"])
    return bundle(client, pid)


def test_legacy_worker_cannot_pick_up_new_planning_jobs(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    legacy_project = client.post("/api/projects", json={"idea": "예전 생성 흐름"}).json()["id"]
    legacy_id = bundle(client, legacy_project)["job"]["id"]
    discussion = bundle(client, pid)["job"]
    url = f"/api/projects/{pid}/jobs"

    def assert_dispatch(current):
        assert current["status"] == "queued"
        with connect() as c:
            old = c.execute("SELECT id FROM studio_jobs WHERE status IN ('queued','running') ORDER BY created_at LIMIT 20").fetchall()
            assert [str(row["id"]) for row in old] == [legacy_id]
            assert {str(row["id"]) for row in worker.ready_jobs(c)} == {legacy_id, current["id"]}
        with pytest.raises(psycopg.errors.CheckViolation), connect() as c:
            c.execute("UPDATE studio_jobs SET status='queued' WHERE id=%s", (current["id"],))

    assert_dispatch(discussion)
    process(discussion["id"])
    assert bundle(client, pid)["job"]["status"] == "completed"
    body = {"id": str(uuid4()), "kind": "generate", "base_version": 0, "request": "상세 기획을 만들어 주세요"}
    draft = client.post(url, json=body).json()
    assert_dispatch(draft)
    assert client.post(url, json=body).json()["status"] == "queued"
    assert client.post(url, json={**body, "id": str(uuid4())}).status_code == 409
    assert next(p for p in client.get("/api/projects").json() if p["id"] == pid)["progress_status"] == "generating"
    process(draft["id"])
    result = bundle(client, pid)
    assert result["job"]["status"] == "waiting_review", result["job"]
    assert result["job"]["questions"] == []
    assert result["proposal"]["job_id"] == draft["id"]


def test_worker_leaves_unknown_prompt_for_a_compatible_worker(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    jid = bundle(client, pid)["job"]["id"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET prompt_version='business.future' WHERE id=%s", (jid,))
        assert worker.ready_jobs(c) == []
    process(jid)
    assert bundle(client, pid)["job"]["status"] == "queued"
    response = client.post(f"/api/projects/{pid}/jobs/{jid}/cancel")
    assert response.json()["status"] == "cancelled"


def test_publication_scope_design_idempotency_and_owner(client, repos):
    pid, source, snapshot, body = setup_business(client, repos)
    publication, pub_body = publish(client, source, snapshot["id"])
    assert publication["id"] == body["source_publication_id"]
    result = client.get("/api/sources").json()[0]
    assert result["design_profile"]["primary"] == "#0c7a6b"
    assert result["design_profile"]["shell"] == "sidebar"
    assert result["design_profile"]["spacing"] == 12
    assert result["design_profile"]["font"] == "sans"
    changed = copy.deepcopy(pub_body)
    changed["design_profile"]["primary"] = "#112233"
    assert client.post(f"/api/sources/{source}/publish", json=changed).status_code == 409
    for endpoint in [f"/api/sources/{source}/publish", f"/api/sources/{source}/snapshots/{snapshot['id']}/publication-preview"]:
        assert client.post(endpoint, json=pub_body if endpoint.endswith("publish") else {}, headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert client.get(f"/api/projects/{pid}", headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert client.post("/api/projects", json=body).json()["id"] == pid
    with pytest.raises(psycopg.Error), connect() as c:
        c.execute("UPDATE studio_source_publications SET design_profile='{}' WHERE id=%s", (publication["id"],))


@pytest.mark.parametrize("description", [None, "승인 권한을 확인해야 다음 처리 순서를 정할 수 있어요."])
def test_discussion_explicit_generation_and_draft_targeted_revision(client, repos, monkeypatch, description):
    original = worker.generate
    def generate_with_description(stage, context, job):
        result, usage = original(stage, context, job)
        if stage == "discuss":
            result["questions"] = [{"key": "target", "title": "어떤 업무를 바꾸나요?", "description": description,
                                    "options": ["입력 업무", "조회 업무"]}]
        return result, usage
    monkeypatch.setattr(worker, "generate", generate_with_description)
    pid, _, _, _ = setup_business(client, repos)
    initial = bundle(client, pid)
    assert initial["job"]["kind"] == "discuss" and initial["job"]["prompt_version"] == "business.v7"
    process(initial["job"]["id"])
    result = bundle(client, pid)
    assert result["proposal"] is None and result["project"]["current_version"] == 0
    assert result["project"]["conversation_brief"]["user_statements"]
    question = result["job"]["partial"]["discussion"]["questions"][0]
    assert len(question["options"]) >= 2
    assert question["title"] in result["messages"][-1]["content"]
    if description:
        assert question["description"] == description
        assert question["title"] + "\n" + description in result["messages"][-1]["content"]
    restored = bundle(client, pid)
    assert restored["job"]["partial"]["discussion"]["questions"] == [question]
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]
    proposal = result["proposal"]
    assert proposal["candidate"]["design_profile"]["primary"] == "#0c7a6b"
    assert result["project"]["current_version"] == 0
    for kind in ("discuss", "generate", "repair"):
        response = client.post(f"/api/projects/{pid}/jobs", json={"kind": kind, "request": "버튼 문구 변경", "base_version": 0, "base_proposal_id": proposal["id"]})
        assert response.status_code == 409
    assert bundle(client, pid)["ai_revision"] == {"has_draft": True, "used": False}
    target = proposal["candidate"]["screens"][0]["blocks"][-1]["id"]
    result = job(client, pid, "revise", "발주 승인 요청", proposal["id"], target_id=target)
    assert result["job"]["status"] == "waiting_review", result["job"]
    candidate = result["proposal"]["candidate"]
    expected = copy.deepcopy(proposal["candidate"])
    next(b for s in expected["screens"] for b in s["blocks"] if b["id"] == target)["label"] = "발주 승인 요청"
    assert candidate == expected
    assert [entry["stage"] for entry in result["job"]["usage"]] == ["revise"]
    assert result["job"]["questions"] == []
    assert result["ai_revision"] == {"has_draft": True, "used": True}
    assert result["changed_block_ids"] == [target]
    assert client.post(f"/api/projects/{pid}/jobs", json={"kind": "revise", "request": "오래된 초안 수정", "base_version": 0, "base_proposal_id": proposal["id"]}).status_code == 409
    assert approve(client, pid, result["proposal"]).status_code == 200
    confirmed = bundle(client, pid)
    assert confirmed["project"]["current_version"] == 1
    assert client.get(f"/api/projects/{pid}/revisions/1/export?format=json").status_code == 200
    assert client.post(f"/api/projects/{pid}/jobs", json={"kind": "revise", "request": "승인 후 추가 수정", "base_version": 1}).status_code == 201


def test_first_draft_rejection_does_not_reopen_ai_discussion(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    assert client.post(f"/api/projects/{pid}/proposals/{proposal['id']}/reject", json={"expected_version": 0}).status_code == 200
    for kind in ("discuss", "generate"):
        assert client.post(f"/api/projects/{pid}/jobs", json={"kind": kind, "request": "예외 처리 다시 정리", "base_version": 0}).status_code == 409
    result = bundle(client, pid)
    assert result["proposal"] is None and result["ai_revision"] == {"has_draft": True, "used": False}


def test_failed_and_cancelled_revisions_keep_previous_draft(client, repos, monkeypatch):
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    original = worker.generate
    def fail(*args, **kwargs):
        raise ModelError("검증용 모델 실패")
    monkeypatch.setattr(worker, "generate", fail)
    result = job(client, pid, "revise", "일부 수정", proposal["id"])
    assert result["job"]["status"] == "failed" and result["proposal"] == proposal
    monkeypatch.setattr(worker, "generate", original)
    body = {"kind": "revise", "request": "취소할 수정", "base_version": 0, "base_proposal_id": proposal["id"]}
    queued = client.post(f"/api/projects/{pid}/jobs", json=body).json()
    client.post(f"/api/projects/{pid}/jobs/{queued['id']}/cancel", json={})
    process(queued["id"])
    assert bundle(client, pid)["proposal"] == proposal
    assert not bundle(client, pid)["ai_revision"]["used"]
    assert job(client, pid, "revise", "바꿀 문구를 다시 지정", proposal["id"])["ai_revision"]["used"]


def test_explicit_revision_does_not_bypass_validation(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    candidate = copy.deepcopy(proposal["candidate"])
    candidate["screens"][0]["blocks"][-1]["target_screen_id"] = "screen-missing"
    response = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "base_proposal_id": proposal["id"], "snapshot": candidate})
    assert response.status_code == 201, response.text
    broken = response.json()
    assert approve(client, pid, broken).status_code == 409
    result = job(client, pid, "revise", "제품 목표에 처리 시간 단축을 추가", broken["id"])
    assert any(issue["severity"] == "blocking" for issue in result["proposal"]["issues"])
    assert approve(client, pid, result["proposal"]).status_code == 409
    assert result["project"]["current_version"] == 0
    assert client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "base_proposal_id": broken["id"], "snapshot": candidate}).status_code == 409


def test_background_check_throttles_and_keeps_project_basis(client, repos, monkeypatch):
    pid, source, snapshot, _ = setup_business(client, repos)
    original = source_api.resolve
    calls = []
    def resolve(source):
        calls.append(source["id"])
        return original(source)
    monkeypatch.setattr(source_api, "resolve", resolve)
    assert client.post(f"/api/sources/{source}/check", json={}).json() == {"scheduled": True}
    assert client.post(f"/api/sources/{source}/check", json={}).json() == {"scheduled": False}
    assert len(calls) == 1
    assert bundle(client, pid)["project"]["code_snapshot_id"] == snapshot["id"]
    with connect() as c:
        c.execute("UPDATE studio_sources SET last_checked_at=now()-interval '6 minutes' WHERE id=%s", (source,))
    assert client.post(f"/api/sources/{source}/check", json={}).json()["scheduled"]
    assert len(calls) == 2


def test_publication_model_change_still_starts_conversation_with_current_model(client, repos, monkeypatch):
    pid, source, snapshot, body = setup_business(client, repos)
    with connect() as c:
        assert c.execute("SELECT consent FROM studio_source_publications WHERE source_id=%s", (source,)).fetchone()["consent"] is None
    monkeypatch.setattr(settings(), "ai_mode", "live")
    monkeypatch.setattr(settings(), "llm_provider", "openrouter")
    current = {"provider": "openrouter", "model": settings().model}
    new_id = str(uuid4())
    start(client, {**body, "id": new_id})
    with connect() as c:
        row = c.execute("SELECT code_model_consent, code_consent_scope FROM studio_projects WHERE id=%s", (new_id,)).fetchone()
    assert row["code_model_consent"] == current and row["code_consent_scope"] == source_api.CONSENT_SCOPE


def test_safe_design_contract():
    with pytest.raises(ValueError):
        DesignProfile(primary="url(https://invalid.example)")
    with pytest.raises(ValueError):
        Block(id="b", type="table", label="표", content="", target_screen_id=None, columns=["하나"], rows=[["둘", "셋"]])
    assert Block(id="b", type="text", label="구형 시안", content="내용", target_screen_id=None).region == "content"


def test_table_content_and_design_survive_markdown_export(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    candidate = copy.deepcopy(proposal["candidate"])
    candidate["screens"][0]["blocks"].append({"id": "block-order-table", "type": "table", "label": "발주 내역", "content": "", "target_screen_id": None,
                                             "columns": ["발주번호", "처리 상태"], "rows": [["PO-001", "반려 | 수정 필요"]]})
    response = client.post(f"/api/projects/{pid}/proposals", json={"base_version": 0, "base_proposal_id": proposal["id"], "snapshot": candidate})
    assert response.status_code == 201, response.text
    assert approve(client, pid, response.json()).status_code == 200
    result = client.get(f"/api/projects/{pid}/revisions/1/export?format=markdown")
    assert "| 발주번호 | 처리 상태 |" in result.text
    assert "반려 \\| 수정 필요" in result.text
    assert "#0c7a6b" in result.text


def test_legacy_project_can_resume_with_business_discussion(client):
    response = client.post("/api/projects", json={"idea": "기존 프로젝트의 업무 개선"})
    pid = response.json()["id"]
    initial = bundle(client, pid)["job"]
    assert initial["prompt_version"] == "studio.v1"
    client.post(f"/api/projects/{pid}/jobs/{initial['id']}/cancel", json={})
    result = job(client, pid, "discuss", "기존 기획의 예외 처리부터 설명할게요")
    assert result["job"]["prompt_version"] == "business.v7"
    assert result["job"]["status"] == "completed"
    assert result["proposal"] is None and result["project"]["current_version"] == 0


def test_pinned_v1_discussion_keeps_previous_contract():
    from app.generation import generate
    context = {"request": "발주 승인 업무를 정리해 주세요"}
    old, _ = generate("discuss", context, {"ai_mode": "mock", "prompt_version": "business.v1"})
    new, _ = generate("discuss", context, {"ai_mode": "mock", "prompt_version": "business.v2"})
    assert "questions" not in old
    assert new["questions"][0]["options"]


def test_clear_request_returns_one_short_draft_without_generating_artifacts(client, repos, monkeypatch):
    pid, _, _, body = setup_business(client, repos)
    request = "생산계획 등록 화면의 비고를 목록에서 선택하고, 항목을 등록·수정·삭제하고 싶어요."
    pid = start(client, {**body, "id": str(uuid4()), "idea": request})
    original = worker.generate
    calls = []
    def capture(stage, context, job):
        calls.append(stage)
        return original(stage, context, job)
    monkeypatch.setattr(worker, "generate", capture)
    process(bundle(client, pid)["job"]["id"])
    current = bundle(client, pid)
    discussion = current["job"]["partial"]["discussion"]
    assert calls == ["discuss"]
    assert discussion["questions"] == []
    assert "업무 초안" in discussion["reply"] and request in discussion["reply"]
    assert "추천안(미확정)" in discussion["reply"]
    assert not discussion["brief"]["rules"]
    assert current["proposal"] is None and current["project"]["current_version"] == 0
    assert current["messages"][-1]["content"] == discussion["reply"]
    revised = job(client, pid, "discuss", "비고 선택은 아직 미정이에요.")
    assert revised["job"]["partial"]["discussion"]["questions"] == []
    restored = bundle(client, pid)
    assert restored["messages"] == revised["messages"]
    assert restored["project"]["conversation_brief"] == revised["project"]["conversation_brief"]
    assert request in restored["project"]["conversation_brief"]["user_statements"]
    assert "비고 선택은 아직 미정이에요." in restored["project"]["conversation_brief"]["user_statements"]


def test_pinned_v2_job_keeps_question_dialogue_after_new_discussion_version(client, repos):
    pid, _, _, _ = setup_business(client, repos)
    initial = bundle(client, pid)["job"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET prompt_version='business.v2' WHERE id=%s", (initial["id"],))
    process(initial["id"])
    old = bundle(client, pid)["job"]
    assert old["prompt_version"] == "business.v2"
    assert old["partial"]["discussion"]["questions"]
    new = job(client, pid, "discuss", "비고 항목을 수정할 수 있게 해 주세요.")["job"]
    assert new["prompt_version"] == "business.v7"
    assert new["partial"]["discussion"]["questions"] == []


def test_bundle_is_consistent_when_worker_finishes_between_reads(client, repos, monkeypatch):
    from contextlib import contextmanager
    from app import main

    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    response = client.post(f"/api/projects/{pid}/jobs", json={
        "kind": "generate", "request": "대화한 내용으로 초안을 만들어 주세요", "base_version": 0,
    })
    assert response.status_code == 201
    job_id = response.json()["id"]
    finished = False

    class InterleavedRead:
        def __init__(self, connection):
            self.connection = connection

        def execute(self, query, params=None):
            nonlocal finished
            if "SELECT * FROM studio_jobs WHERE project_id=%s AND status<>ALL(%s) ORDER BY" in query and not finished:
                # The proposal has already been read; commit the worker now.
                finished = True
                process(job_id)
            return self.connection.execute(query, params)

    @contextmanager
    def interleaved_connection():
        with connect() as connection:
            yield InterleavedRead(connection)

    monkeypatch.setattr(main, "connect", interleaved_connection)
    during = bundle(client, pid)
    assert finished
    assert during["proposal"] is None
    assert during["job"]["status"] == "queued"
    after = bundle(client, pid)
    assert after["job"]["status"] == "waiting_review"
    assert after["proposal"] is not None
    assert len(after["messages"]) == len(during["messages"]) + 1


@pytest.mark.parametrize("extra", [{}, {"description": None}, {"description": ""}, {"description": "분류 기준을 확인해야 조회 결과를 정할 수 있습니다."}])
def test_question_description_compatible(extra):
    payload = {"key": "classification", "title": "사용품목·미사용품목 분류 기준", "options": ["상태 기준", "사용 이력 기준"], **extra}
    question = Question.model_validate(payload)
    assert question.title == payload["title"]
    assert question.description == extra.get("description")
    assert question.options == payload["options"]


def test_start_conversation_requeues_after_source_lock(client, repos):
    _, source, _, body = setup_business(client, repos)
    body = {**body, "id": str(uuid4())}
    with connect() as blocker:
        blocker.execute("SELECT id FROM studio_sources WHERE id=%s FOR UPDATE", (source,))
        assert client.post("/api/projects", json=body).status_code == 202  # unlocked checks only
        main.process_start(body["id"])
        with connect() as c:
            row = c.execute("SELECT status,attempts FROM studio_project_starts WHERE id=%s", (body["id"],)).fetchone()
            assert (row["status"], row["attempts"]) == ("queued", 1)
            assert not c.execute("SELECT 1 FROM studio_projects WHERE id=%s", (body["id"],)).fetchone()
    main.process_start(body["id"])
    assert client.get(f"/api/projects/starts/{body['id']}").json()["status"] == "completed"
    retry = client.post("/api/projects", json=body)
    assert retry.status_code == 201 and retry.json()["id"] == body["id"]
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM studio_jobs WHERE project_id=%s", (body["id"],)).fetchone()["n"] == 1


def test_conversation_start_queues_without_model_calls_and_is_idempotent(client, repos, monkeypatch):
    _, source, _, body = setup_business(client, repos)
    body = {**body, "id": str(uuid4())}
    calls = []
    for name in ("planning_vector", "planning_picks", "reranked"):
        monkeypatch.setattr(main, name, lambda *args, name=name, **kwargs: calls.append(name))
    bob = {"Authorization": "Bearer local:bob"}
    queued = client.post("/api/projects", json=body)
    assert queued.status_code == 202 and queued.json()["status"] == "queued", queued.text
    assert calls == []
    with connect() as c:
        assert not c.execute("SELECT 1 FROM studio_projects WHERE id=%s", (body["id"],)).fetchone()
    # The same request returns the same start; another request or another user with the ID is refused.
    assert client.post("/api/projects", json=body).json() == queued.json()
    assert client.post("/api/projects", json={**body, "idea": "다른 업무 요청입니다."}).status_code == 409
    assert client.post("/api/projects", json=body, headers=bob).status_code == 404
    assert client.get(f"/api/projects/starts/{body['id']}", headers=bob).status_code == 404
    assert client.get(f"/api/projects/starts/{uuid4()}").status_code == 404
    # A direct generation cannot reuse a start's ID.
    direct = {key: value for key, value in body.items() if key not in {"start_mode", "source_publication_id"}}
    assert client.post("/api/projects", json=direct).status_code == 409
    main.process_start(body["id"])
    assert calls == ["planning_vector"]  # the worker computes the basis (no vector: no pick or rerank)
    status = client.get(f"/api/projects/starts/{body['id']}").json()
    assert status == {"id": body["id"], "status": "completed", "project_id": body["id"], "error": None}
    retry = client.post("/api/projects", json=body)
    assert retry.status_code == 201 and retry.json()["id"] == body["id"]
    assert client.post("/api/projects", json=body, headers=bob).status_code == 404
    assert bundle(client, body["id"])["job"]["kind"] == "discuss"
    with connect() as c:
        assert c.execute("SELECT count(*) AS n FROM studio_jobs WHERE project_id=%s", (body["id"],)).fetchone()["n"] == 1


def test_worker_start_applies_llm_pick_and_rerank(client, repos, monkeypatch):
    from app import generation, repositories
    _, source, snapshot, body = setup_business(client, repos)
    body = {**body, "id": str(uuid4())}
    config = settings()
    for name, value in (("ai_mode", "live"), ("llm_provider", "openrouter"), ("source_hybrid_retrieval", True),
                        ("source_llm_pick", True), ("source_content_rerank", True)):
        monkeypatch.setattr(config, name, value)
    monkeypatch.setattr(main, "planning_vector", lambda snapshot_id, request: "[1,0]")
    real, seen = repositories.planning_context, []

    def context(source, snapshot, idea, c=None, vector=repositories.EMBED, picks=None, rerank=None):
        candidates = sorted(snapshot["analysis"]["files"])[:2]
        seen.append((picks, candidates, rerank(snapshot, candidates) if rerank else None))
        return real(source, snapshot, idea)

    monkeypatch.setattr(main, "planning_context", context)
    monkeypatch.setattr(source_api, "planning_context", context)
    prompts = []

    def completion(system, user, max_tokens, timeout):
        prompts.append(system)
        if system == repositories.LLM_PICK_SYSTEM:
            files = sorted(snapshot_files)
            return '{"paths": ["%s"]}' % files[0]
        listed = [line.split(". ", 1)[1] for line in user.split("\n") if line.startswith("### ")]
        return '{"paths": %s}' % str(listed[::-1]).replace("'", '"')

    with connect() as c:
        snapshot_files = [entry["path"] for entry in c.execute(
            "SELECT analysis->'manifest' AS m FROM studio_code_snapshots WHERE id=%s", (snapshot["id"],)).fetchone()["m"]]
    monkeypatch.setattr(generation, "json_completion", completion)
    assert client.post("/api/projects", json=body).status_code == 202
    assert prompts == []  # the request never calls a model
    main.process_start(body["id"])
    assert prompts == [repositories.LLM_PICK_SYSTEM, repositories.RERANK_SYSTEM]
    assert client.get(f"/api/projects/starts/{body['id']}").json()["status"] == "completed"
    picks, candidates, ranking = seen[-1]  # the locked transaction reuses the worker's pick and rerank
    assert picks == [sorted(snapshot_files)[0]] and len(candidates) == 2 and ranking == candidates[::-1]


def test_failed_start_reports_message_and_can_retry(client, repos, monkeypatch):
    _, source, _, body = setup_business(client, repos)
    body = {**body, "id": str(uuid4())}
    assert client.post("/api/projects", json=body).status_code == 202
    with connect() as c:
        publication = c.execute("SELECT publication_id FROM studio_sources WHERE id=%s", (source,)).fetchone()["publication_id"]
        c.execute("UPDATE studio_sources SET publication_id=NULL WHERE id=%s", (source,))
    main.process_start(body["id"])
    status = client.get(f"/api/projects/starts/{body['id']}").json()
    assert status["status"] == "failed" and status["project_id"] is None
    assert status["error"] == "업무 기준이 변경되었습니다. 업무를 다시 선택해 주세요."
    with connect() as c:
        c.execute("UPDATE studio_sources SET publication_id=%s WHERE id=%s", (publication, source))
    # The same request after a failure queues again; the worker then creates the project.
    assert client.post("/api/projects", json=body).json()["status"] == "queued"
    main.process_start(body["id"])
    assert client.get(f"/api/projects/starts/{body['id']}").json()["status"] == "completed"


def test_unexpected_start_failure_hides_details(client, repos, monkeypatch, caplog):
    _, _, _, body = setup_business(client, repos)
    body = {**body, "id": str(uuid4())}
    assert client.post("/api/projects", json=body).status_code == 202

    def broken(*args):
        raise RuntimeError("secret provider detail")

    monkeypatch.setattr(main, "start_basis", broken)
    main.process_start(body["id"])
    status = client.get(f"/api/projects/starts/{body['id']}").json()
    assert status["status"] == "failed" and status["error"] == main.START_FAILED
    assert "secret provider detail" not in caplog.text and "type=RuntimeError" in caplog.text


def test_missing_preview_is_advisory_and_can_be_approved(client, repos, monkeypatch):
    pid, _, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    draft = job(client, pid, "generate")["proposal"]
    assert draft["preview_omissions"] == []
    request = "검수일 입력란을 추가해 주세요."
    generate = worker.generate

    def missing_input(stage, context, model_job):
        result, usage = generate(stage, context, model_job)
        if stage == "revise":
            result["preview_expectations"] = [{"kind": "input", "screen_id": result["screens"][0]["id"],
                                                "label": "검수일", "quote": request}]
        return result, usage

    monkeypatch.setattr(worker, "generate", missing_input)
    proposal = job(client, pid, "revise", request, draft["id"])["proposal"]
    assert len(proposal["preview_omissions"]) == 1
    assert proposal["preview_omissions"][0]["item"].endswith(" · 검수일")
    assert "preview_expectations" not in proposal["candidate"]
    assert approve(client, pid, proposal).status_code == 200
