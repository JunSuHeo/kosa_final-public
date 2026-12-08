from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from psycopg.types.json import Jsonb

from app import generation, worker
from app.config import settings
from app.db import connect
from app.question_feedback import FILENAME, reference_cases
from test_business_planning import job, repos, setup_business
from test_studio import bundle

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")


def first_draft(client, project_id):
    worker.process(bundle(client, project_id)["job"]["id"])
    current = job(client, project_id, "generate")
    assert current["question_feedback"]["proposal_id"] == current["proposal"]["id"]
    return current


def feedback_url(project_id, proposal_id):
    return f"/api/projects/{project_id}/proposals/{proposal_id}/question-feedback"


def test_first_draft_feedback_records_prompts_cards_and_reasons(client, repos, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "question_feedback_dir", tmp_path)
    generate = worker.generate
    def with_description(stage, context, job):
        result, usage = generate(stage, context, job)
        if stage == "discuss":
            result["questions"] = [{"key": "target", "title": "변경할 업무는 무엇인가요?", "options": ["입력", "조회"]}]
        for question in result.get("questions", []):
            question["description"] = "업무 처리 순서를 확인하기 위한 설명입니다."
        return result, usage
    monkeypatch.setattr(worker, "generate", with_description)
    project_id, _, _, project_input = setup_business(client, repos)
    worker.process(bundle(client, project_id)["job"]["id"])
    reply = "발주 담당자는 반려된 요청을 수정할 수 있어요."
    discussion = job(client, project_id, "discuss", reply)
    question = discussion["job"]["partial"]["discussion"]["questions"][0]
    current = job(client, project_id, "generate", reply)
    proposal_id = current["proposal"]["id"]
    assert current["question_feedback"]["question_count"] == 2
    path = tmp_path / FILENAME
    url = feedback_url(project_id, proposal_id)
    payload = {"result": "inappropriate", "reasons": ["repeated", "other"], "other": "## 부적합 사례\n선택지가 모호했어요."}

    assert not path.exists()
    assert client.post(url, json=payload, headers={"Authorization": "Bearer local:bob"}).status_code == 404
    assert client.post(feedback_url(project_id, uuid4()), json=payload).status_code == 404
    assert client.post(url, json={**payload, "other": " "}).status_code == 422
    assert client.post(url, json={"result": "inappropriate", "reasons": ["no_question"]}).status_code == 422
    assert not path.exists()
    assert client.post(url, json=payload).json() == {"status": "saved"}
    document = path.read_text(encoding="utf-8")
    appropriate, inappropriate = document.split("\n## 부적합 사례\n")
    assert proposal_id not in appropriate
    assert inappropriate.count(reply) == 1
    assert project_input["idea"] in inappropriate
    assert question["title"] in inappropriate and question["options"][0] in inappropriate
    assert question["description"] in inappropriate
    assert "AI 추가 질문: 있음 (2개)" in inappropriate
    assert "이미 답한 내용을 다시 물었어요" in inappropriate
    assert "    ## 부적합 사례\n    선택지가 모호했어요." in inappropriate
    assert bundle(client, project_id)["messages"] == current["messages"]
    assert job(client, project_id, "revise", "제품 목표에 승인 시간 단축을 추가해 주세요.", proposal_id)["question_feedback"] is None
    assert client.post(url, json=payload).json() == {"status": "saved"}
    assert path.read_text(encoding="utf-8") == document


def test_feedback_with_no_cards_retries_and_serializes_submissions(client, repos, tmp_path, monkeypatch):
    unavailable = tmp_path / "unavailable"
    unavailable.touch()
    monkeypatch.setattr(settings(), "question_feedback_dir", unavailable)
    generate = worker.generate

    def without_questions(stage, context, job):
        result, usage = generate(stage, context, job)
        if stage == "discuss":
            result["questions"] = []
        return result, usage

    monkeypatch.setattr(worker, "generate", without_questions)
    first_id, _, _, project_input = setup_business(client, repos)
    second = client.post("/api/projects", json={**project_input, "id": str(uuid4()), "idea": "두 번째 기획 설명을 입력합니다."})
    assert second.status_code == 201, second.text
    second_id = second.json()["id"]
    first, second = [first_draft(client, project_id) for project_id in (first_id, second_id)]
    assert first["question_feedback"]["question_count"] == second["question_feedback"]["question_count"] == 0
    first_proposal, second_proposal = first["proposal"]["id"], second["proposal"]["id"]
    positive = (feedback_url(first_id, first_proposal), {"result": "appropriate"})
    negative = (feedback_url(second_id, second_proposal), {"result": "inappropriate", "reasons": ["no_question"]})
    assert client.post(positive[0], json=positive[1]).status_code == 503
    monkeypatch.setattr(settings(), "question_feedback_dir", tmp_path)
    assert client.post(negative[0], json={"result": "inappropriate", "reasons": ["too_many"]}).status_code == 422

    def submit(item):
        return client.post(item[0], json=item[1]).status_code

    with ThreadPoolExecutor() as executor:
        assert list(executor.map(submit, [positive, negative, positive])) == [200, 200, 200]
    document = (tmp_path / FILENAME).read_text(encoding="utf-8")
    appropriate, inappropriate = document.split("\n## 부적합 사례\n")
    assert appropriate.count(first_proposal) == inappropriate.count(second_proposal) == 1
    assert document.count("AI 추가 질문: 없음 (0개)") == 2
    assert "질문이 필요했는데 없었어요" in inappropriate

    with connect() as c:
        project = c.execute("SELECT * FROM studio_projects WHERE id=%s", (first_id,)).fetchone()
        cases = reference_cases(c, tmp_path / FILENAME, project, first["job"])
        assert project_input["idea"] in cases["appropriate"][0]
        assert "두 번째 기획 설명을 입력합니다." in cases["inappropriate"][0]
        assert first_proposal not in cases["appropriate"][0]
        c.execute("UPDATE studio_jobs SET model='different-model' WHERE id=%s", (second["job"]["id"],))
        assert "inappropriate" not in reference_cases(c, tmp_path / FILENAME, project, first["job"])
        c.execute("UPDATE studio_jobs SET model=%s WHERE id=%s", (first["job"]["model"], second["job"]["id"]))
        c.execute("UPDATE studio_projects SET owner_id='another-owner' WHERE id=%s", (second_id,))
        assert "inappropriate" not in reference_cases(c, tmp_path / FILENAME, project, first["job"])


def test_revised_draft_is_not_surveyed(client, repos, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "question_feedback_dir", tmp_path)
    project_id, _, _, _ = setup_business(client, repos)
    draft = first_draft(client, project_id)["proposal"]["id"]
    revised = job(client, project_id, "revise", "제품 목표를 수정해 주세요.", draft)
    assert revised["question_feedback"] is None
    assert client.post(feedback_url(project_id, revised["proposal"]["id"]), json={"result": "appropriate"}).status_code == 409
    assert not (tmp_path / FILENAME).exists()


def test_first_draft_feedback_includes_each_answered_policy_round_once(client, repos, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "question_feedback_dir", tmp_path)
    project_id, _, _, _ = setup_business(client, repos)
    current = first_draft(client, project_id)
    assert current["question_feedback"]["question_count"] == 0
    rounds = [
        [{"key": "first", "title": "승인 주체를 정해 주세요.", "options": ["팀장", "본부장"]}],
        [{"key": "second", "title": "반려 사유가 필요한가요?", "options": ["필수", "선택"]}],
    ]
    with connect() as c:
        c.execute(
            "UPDATE studio_jobs SET questions=%s,partial=partial || %s WHERE id=%s",
            (Jsonb(rounds[-1]), Jsonb({"decisions": [{"questions": questions} for questions in rounds]}), current["job"]["id"]),
        )
    assert bundle(client, project_id)["question_feedback"]["question_count"] == 2
    assert client.post(feedback_url(project_id, current["proposal"]["id"]), json={"result": "appropriate"}).status_code == 200
    document = (tmp_path / FILENAME).read_text(encoding="utf-8")
    assert all(document.count(questions[0]["title"]) == 1 for questions in rounds)


def test_live_discuss_loads_guide_and_scoped_examples_without_changing_generation(client, repos, tmp_path, monkeypatch):
    monkeypatch.setattr(settings(), "question_feedback_dir", tmp_path)
    project_id, _, _, project_input = setup_business(client, repos)
    current = first_draft(client, project_id)
    proposal_id = current["proposal"]["id"]
    assert client.post(feedback_url(project_id, proposal_id), json={"result": "appropriate"}).status_code == 200
    next_project = str(uuid4())
    queued = client.post("/api/projects", json={**project_input, "id": next_project, "idea": "새 업무 설명을 시작할게요."})
    assert queued.status_code == 201, queued.text
    queued = bundle(client, next_project)["job"]
    with connect() as c:
        c.execute("UPDATE studio_jobs SET ai_mode='live' WHERE id IN (%s,%s)", (queued["id"], current["job"]["id"]))

    live_settings = settings().model_copy(update={"ai_mode": "live"})
    monkeypatch.setattr(worker, "settings", lambda: live_settings)
    calls = {}

    def capture(stage, context, job, system, result_model, version):
        calls[stage] = (context, system)
        if stage != "discuss":
            return {}, {}
        result = generation.mock_result(stage, context)
        result["questions"].append({"key": "exception", "title": "승인 기한은 어떻게 정하나요?", "options": ["당일", "다음 영업일"]})
        return result_model.model_validate(result).model_dump(), {"stage": stage}

    monkeypatch.setattr(generation, "structured_completion", capture)
    worker.process(queued["id"])
    discussion = bundle(client, next_project)["job"]["partial"]["discussion"]
    assert len(discussion["questions"]) == 2
    context, system = calls["discuss"]
    assert queued["prompt_version"] == generation.DISCUSSION_VERSION
    assert "기획자의 말로 대화하기" in system
    assert "'미정'도 유효한 답변" in system
    assert "generate 관련 단계는" not in system
    assert project_input["idea"] in context["question_feedback_examples"]["appropriate"][0]

    generation.generate("prd", {}, {"ai_mode": "live", "prompt_version": "business.v2"})
    context, system = calls["prd"]
    assert "generate 관련 단계는" in system
    assert "요구사항 충분성 판단 및 추가 질문 생성 가이드" not in system
    assert "question_feedback_examples" not in context
