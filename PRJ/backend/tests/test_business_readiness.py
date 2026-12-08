from app import business_readiness, worker
from app.db import connect
from test_business_planning import job, publish, setup_business
from test_native_ui import mes, ready
from test_source_planning import repos, source_body
from test_studio import bundle


def conversation(client, mes, monkeypatch, idea):
    source, snapshot, _ = mes
    ready(mes)
    context = {"source_id": source, "snapshot_id": snapshot, "name": "MES", "repository": "https://example.com/mes",
               "ref": "main", "commit_sha": "a" * 40, "analysis_version": "fixture", "analysis_paths": [],
               "files_analyzed": 0, "excluded": {}, "evidence": []}
    monkeypatch.setattr("app.source_api.planning_context", lambda *args, **kwargs: context)
    monkeypatch.setattr("app.main.planning_vector", lambda *args: None)
    publication, _ = publish(client, source, snapshot)
    response = client.post("/api/projects", json=source_body(
        source, {"id": snapshot}, start_mode="conversation", source_publication_id=publication["id"], idea=idea,
    ))
    assert response.status_code == 201, response.text
    pid = response.json()["id"]
    worker.process(bundle(client, pid)["job"]["id"])
    return pid


def test_partial_answer_rounds_never_generate_before_every_required_decision(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다.")
    initial = bundle(client, pid)
    assert initial["job"]["prompt_version"] == "business.v9"
    assert initial["job"]["partial"]["discussion"]["questions"] == []
    assert initial["proposal"] is None
    generate = worker.generate
    calls = []
    questions = [{"key": str(idx), "title": f"업무에서 필요한 변화 {idx}", "description": "화면 변화 확인",
                  "options": ["조회 방식 선택", "입력 방식 선택"]} for idx in range(7)]

    def generate_after_answers(stage, context, model_job):
        calls.append(stage)
        if stage == "readiness" and len(context["decisions"]) < len(questions):
            return {"questions": questions[len(context["decisions"]):], "screens": [],
                    "source_blocker": None}, {"stage": stage}
        if stage == "policy_check":
            assert len(context["decisions"]) == len(questions)
            assert all(any(item["id"] == f"policy-message-{answer['message_id']}" for item in context["policies"])
                       for answer in context["decisions"])
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", generate_after_answers)
    current = job(client, pid, "generate")
    jid = current["job"]["id"]
    assert current["job"]["prompt_version"] == "business.v10"
    url = f"/api/projects/{pid}/jobs/{jid}/answers"
    previous = None
    for index in range(len(questions)):
        waiting = current["job"]
        assert waiting["status"] == "awaiting_answers"
        assert waiting["stage"] == "readiness"
        assert current["proposal"] is None
        assert len(waiting["questions"]) == len(questions) - index
        assert calls == ["readiness"] * (index + 1)
        key = waiting["questions"][0]["key"]
        body = {"base_version": 0, "question_round": waiting["partial"]["question_round"],
                "answers": {key: "사용자가 입력한 업무 답변"}}
        if previous:
            assert client.post(url, json=previous).json()["status"] == "awaiting_answers"
            assert client.post(url, json={**previous, "answers": {key: "바꾼 답변"}}).status_code == 409
        assert client.post(url, json={**body, "answers": {key: "미정"}}).status_code == 422
        assert client.post(url, json={**body, "answers": {"foreign-key": "잘못된 질문"}}).status_code == 422
        assert client.post(url, json=body).json()["status"] == "queued"
        assert client.post(url, json=body).json()["status"] == "queued"
        previous = body
        worker.process(jid)
        current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review", current["job"]
    assert calls.count("readiness") == 8
    screens = current["proposal"]["candidate"]["screens"]
    assert len(screens) == 1
    assert screens[0]["source_screen_id"] == "mes-plan"
    assert [(change["element_id"], change["operation"], change["label"]) for change in screens[0]["native_changes"]] == [
        ("remark-label", "label", "특이사항"),
    ]


def test_direct_generate_carries_confirmed_discussion_questions_through_partial_answer(client, mes, monkeypatch):
    generate = worker.generate
    calls = []
    questions = [{"key": key, "title": title, "options": ["조회 업무", "입력 업무"]}
                 for key, title in [("target", "어떤 업무를 바꿀까요?"), ("outcome", "화면에서 어떤 일을 할까요?")]]

    def eager_to_generate(stage, context, model_job):
        calls.append(stage)
        result, usage = generate(stage, context, model_job)
        if stage == "discuss":
            result["readiness"] = {"questions": questions, "screens": [], "source_blocker": None}
        if stage == "readiness":
            assert result["screens"] and result["questions"] == []
        return result, usage

    monkeypatch.setattr(worker, "generate", eager_to_generate)
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다.")
    current = job(client, pid, "generate", "질문 답변 없이 상세 기획을 바로 만들어 주세요.")
    jid = current["job"]["id"]
    url = f"/api/projects/{pid}/jobs/{jid}/answers"
    assert calls == ["discuss"]
    assert current["proposal"] is None
    for titles in ([q["title"] for q in questions], [questions[1]["title"]]):
        waiting = current["job"]
        assert waiting["status"] == "awaiting_answers"
        assert [q["title"] for q in waiting["questions"]] == titles
        assert "prd" not in calls
        body = {"base_version": 0, "question_round": waiting["partial"]["question_round"],
                "answers": {waiting["questions"][0]["key"]: "조회 업무"}}
        assert client.post(url, json=body).status_code == 200
        worker.process(jid)
        current = bundle(client, pid)
    assert current["job"]["status"] == "waiting_review", current["job"]
    assert calls.count("prd") == 1


def test_new_screen_requires_explicit_verified_reference_before_generation(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "일일 작업량을 한눈에 보는 신규 화면을 만들고 싶어요.")
    initial = bundle(client, pid)
    question = initial["job"]["partial"]["discussion"]["questions"][0]
    assert question["title"] == "새 화면은 지금 쓰는 어느 화면을 참고할까요?"
    assert question["options"][0] == "생산계획 등록"
    selected = job(client, pid, "discuss", f"{question['title']}\n답변: {question['options'][0]}")
    assert selected["job"]["partial"]["discussion"]["questions"] == []
    assert selected["proposal"] is None
    with connect() as c:
        c.execute("UPDATE studio_jobs SET partial=jsonb_set(partial,'{discussion,source_blocker}',to_jsonb(%s::text)) WHERE id=%s",
                  (business_readiness.PREVIOUS_MISSING_SOURCE, selected["job"]["id"]))
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "waiting_review", draft["job"]
    screens = draft["proposal"]["candidate"]["screens"]
    assert len(screens) == 1 and screens[0]["reference_screen_ids"] == ["mes-plan"]
    assert not screens[0]["source_screen_id"]


def test_unsupported_original_change_blocks_generation(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 원본 표에 발주번호 열을 추가해 주세요.")
    initial = bundle(client, pid)
    assert initial["job"]["partial"]["discussion"]["source_blocker"] == business_readiness.UNSUPPORTED_CHANGE
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "failed" and draft["job"]["stage"] == "readiness"
    assert draft["job"]["error"] == business_readiness.UNSUPPORTED_CHANGE
    assert [step["stage"] for step in draft["job"]["usage"]] == ["readiness"]
    assert draft["proposal"] is None


def test_existing_screen_can_show_new_input_in_preview_without_native_add(client, mes, monkeypatch):
    from app.handoff import assess
    from app.native_ui import export_lines
    from app.shared_api import public_snapshot

    pid = conversation(client, mes, monkeypatch, "생산계획 등록에 ‘납기 메모’ 입력란을 추가해 주세요.")
    initial = bundle(client, pid)
    assert initial["job"]["partial"]["discussion"]["source_blocker"] is None
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "waiting_review", draft["job"]
    snapshot = draft["proposal"]["candidate"]
    screen, = snapshot["screens"]
    assert screen["source_screen_id"] == "mes-plan"
    assert screen["native_changes"] == []
    assert screen["preview_inputs"] == ["납기 메모"]
    assert "- 새 입력란: 납기 메모" in export_lines(snapshot)
    assert "새 입력란: 납기 메모" in assess(snapshot, 1)[1]
    assert public_snapshot(snapshot, draft["project"])["screens"][0]["preview_inputs"] == ["납기 메모"]


def test_direct_generate_without_a_verified_original_has_no_proposal(client, repos):
    pid, *_ = setup_business(client, repos)
    worker.process(bundle(client, pid)["job"]["id"])
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "failed" and draft["job"]["stage"] == "readiness"
    assert draft["job"]["error"] == business_readiness.MISSING_SOURCE
    assert draft["job"]["usage"] == []
    assert draft["proposal"] is None


def test_resumed_generation_rechecks_the_cached_original_artifact(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다.")
    generate = worker.generate

    def interrupt(stage, context, model_job):
        if stage == "policy_extract":
            raise RuntimeError("테스트 중단")
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "generate", interrupt)
    draft = job(client, pid, "generate")
    waiting = draft["job"]
    assert waiting["error"] == "테스트 중단" and "readiness_0" in waiting["partial"]
    basis_id = waiting["partial"]["native_ui_context"]["basis"]["preparation_id"]
    (mes[2] / basis_id / "index.html").unlink()
    with connect() as c:
        c.execute("UPDATE studio_jobs SET status='running_v3' WHERE id=%s", (waiting["id"],))
    worker.process(waiting["id"])
    failed = bundle(client, pid)
    assert failed["job"]["status"] == "failed"
    assert failed["job"]["error"] == business_readiness.MISSING_SOURCE
    assert failed["proposal"] is None


def test_derived_reference_must_match_one_catalog_entry_and_the_user_quote():
    verified = {"id": "one", "title": "발주 목록", "path": "/purchase/order", "elements": []}
    duplicate = {"id": "two", "title": "발주 목록", "path": "/warehouse/order"}
    context = {"native_ui": {"screens": [verified], "reference_screens": [verified, duplicate]},
               "messages": [{"role": "user", "content": "발주 목록에서 /purchase/order 화면을 참고해요."}]}
    decision = {"kind": "derived", "source_screen_id": "one", "native_changes": [], "preview_inputs": []}
    result = {"questions": [], "screens": [decision], "source_blocker": None}
    for unrelated in ("참고해요", "발주 목록", "/warehouse/order"):
        decision["reference_quote"] = unrelated
        assert business_readiness.check(result, context)["questions"][0]["key"] == "reference_screen"
    decision["reference_quote"] = "/purchase/order"
    assert business_readiness.check(result, context) == result
    context["messages"].append({"role": "user", "content": f"참고 화면\n답변: {business_readiness.OTHER_SOURCE_OPTION}"})
    assert business_readiness.check(result, context)["source_blocker"] == business_readiness.MISSING_SOURCE
    context["messages"].append({"role": "user", "content": "/purchase/order 화면은 참고하지 않겠어요."})
    assert business_readiness.check(result, context)["questions"]
    assert business_readiness.reference_options([verified, {**verified, "id": "duplicate"}]) == [
        "화면 이름을 잘 모르겠어요", business_readiness.OTHER_SOURCE_OPTION,
    ]
    assert business_readiness.resolve_reference("발주 목록 (/purchase/order) [one]",
                                                [verified, {**verified, "id": "duplicate"}]) == "one"
    result["screens"] = [{**decision, "kind": "existing", "source_screen_id": "unknown", "reference_quote": None}]
    followup = business_readiness.check(result, context)
    assert followup["source_blocker"] is None
    assert followup["questions"][0]["title"] == "지금 쓰는 어느 화면을 바꾸면 될까요?"
