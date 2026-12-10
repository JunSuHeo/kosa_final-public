import json
from types import SimpleNamespace

import httpx
import pytest
from app import business_readiness, worker
from uuid import uuid4
from app.db import connect
from test_business_planning import job, publish, setup_business, start
from test_native_ui import mes, ready
from test_source_planning import repos, source_body
from test_studio import bundle


def conversation(client, mes, monkeypatch, idea, **preparation):
    source, snapshot, _ = mes
    ready(mes, **preparation)
    context = {"source_id": source, "snapshot_id": snapshot, "name": "MES", "repository": "https://example.com/mes",
               "ref": "main", "commit_sha": "a" * 40, "analysis_version": "fixture", "analysis_paths": [],
               "files_analyzed": 0, "excluded": {}, "evidence": []}
    monkeypatch.setattr("app.source_api.planning_context", lambda *args, **kwargs: context)
    monkeypatch.setattr("app.main.planning_vector", lambda *args: None)
    publication, _ = publish(client, source, snapshot)
    pid = start(client, source_body(
        source, {"id": snapshot}, start_mode="conversation", source_publication_id=publication["id"], idea=idea,
    ))
    worker.process(bundle(client, pid)["job"]["id"])
    return pid


def test_partial_answer_rounds_never_generate_before_every_required_decision(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다.")
    initial = bundle(client, pid)
    assert initial["job"]["prompt_version"] == "business.v13"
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
    assert current["job"]["prompt_version"] == "business.v15"
    url = f"/api/projects/{pid}/jobs/{jid}/answers"
    previous = None
    for index in range(len(questions)):
        waiting = current["job"]
        assert waiting["status"] == "awaiting_answers"
        assert waiting["stage"] == "readiness"
        assert current["proposal"] is None
        assert len(waiting["questions"]) == len(questions) - index
        # business.v15 extracts policies during readiness; a round that asks drops that call unstored.
        assert [stage for stage in calls if stage != "policy_extract"] == ["readiness"] * (index + 1)
        assert not any(key.startswith("policy_") for key in waiting["partial"])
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
        c.execute("UPDATE studio_jobs SET created_at=now()-interval '1 second', "
                  "partial=jsonb_set(partial,'{discussion,source_blocker}',to_jsonb(%s::text)) WHERE id=%s",
                  (business_readiness.PREVIOUS_MISSING_SOURCE, selected["job"]["id"]))
        c.execute("UPDATE studio_jobs SET created_at=now()-interval '2 seconds' WHERE id=%s",
                  (initial["job"]["id"],))
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "waiting_review", draft["job"]
    screens = draft["proposal"]["candidate"]["screens"]
    assert len(screens) == 1 and screens[0]["reference_screen_ids"] == ["mes-plan"]
    assert not screens[0]["source_screen_id"]


def test_unsupported_original_change_blocks_generation(client, mes, monkeypatch):
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 원본 표의 발주번호 열을 삭제해 주세요.")
    initial = bundle(client, pid)
    assert initial["job"]["partial"]["discussion"]["source_blocker"] == business_readiness.UNSUPPORTED_CHANGE
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "failed" and draft["job"]["stage"] == "readiness"
    assert draft["job"]["error"] == business_readiness.UNSUPPORTED_CHANGE
    assert [step["stage"] for step in draft["job"]["usage"]] == ["readiness"]
    assert draft["proposal"] is None


def test_existing_table_column_request_recovers_in_same_conversation(client, mes, monkeypatch):
    from app.mes_grid_preview import PRODUCTION_COLUMNS, UNIT_LABELS

    code_snapshot = worker.code_snapshot

    def original_snapshot(project):
        snapshot = code_snapshot(project)
        snapshot["analysis"]["files"].update({
            PRODUCTION_COLUMNS: 'export const productionPlanColumns = [col("item", "품목")];',
            UNIT_LABELS: 'export const UNITS = {} as const;',
        })
        return snapshot

    monkeypatch.setattr(worker, "code_snapshot", original_snapshot)
    request = "생산계획 등록 화면에 생산완료 예정일 컬럼을 추가하고 싶어요."
    pid = conversation(client, mes, monkeypatch, request)
    initial = bundle(client, pid)
    assert initial["job"]["partial"]["discussion"]["source_blocker"] is None
    with connect() as c:
        c.execute("UPDATE studio_jobs SET created_at=now()-interval '2 seconds', "
                  "partial=jsonb_set(partial,'{discussion,source_blocker}',to_jsonb(%s::text)) WHERE id=%s",
                  ("표 컬럼 변경을 업무 관리자에게 요청해 주세요.", initial["job"]["id"]))
    continued = job(client, pid, "discuss", request)
    assert continued["job"]["partial"]["discussion"]["source_blocker"] is None
    with connect() as c:
        c.execute("UPDATE studio_jobs SET created_at=now()-interval '1 second' WHERE id=%s",
                  (continued["job"]["id"],))
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "waiting_review", draft["job"]["error"]
    screen, = draft["proposal"]["candidate"]["screens"]
    assert screen["source_screen_id"] == "mes-plan"
    assert screen["native_changes"] == []
    table = next(block for block in screen["blocks"] if block["id"] == screen["grid_preview_block_id"])
    assert table["type"] == "table"
    assert table["columns"] == ["", "품목", "생산완료 예정일"]

    generate = worker.generate
    def unlinked_revision(stage, context, model_job):
        result, usage = generate(stage, context, model_job)
        if stage == "revise":
            from copy import deepcopy
            entry = deepcopy(screen)
            entry["grid_preview_block_id"] = None
            entry["preview_inputs"] = ["등록일"]
            entry["blocks"] = [{**table, "columns": ["등록일"], "column_widths": [], "rows": []}]
            result["screens"] = [entry]
        return result, usage

    monkeypatch.setattr(worker, "generate", unlinked_revision)
    revised = job(client, pid, "revise", "생산계획 등록 화면 하단 표에 등록일 열을 추가", draft["proposal"]["id"])
    assert revised["job"]["status"] == "waiting_review", revised["job"]["error"]
    proposal = revised["proposal"]
    entry, = proposal["candidate"]["screens"]
    assert entry["grid_preview_block_id"] == table["id"]
    assert entry["preview_inputs"] == ["등록일"]
    assert entry["blocks"][0]["columns"] == ["", "품목", "생산완료 예정일", "등록일"]
    assert proposal["preview_omissions"] == []
    assert not any(issue["target"] == "screens" and issue["severity"] == "blocking" for issue in proposal["issues"])


def test_mapped_mes_headers_keep_original_order_and_unit():
    from app.mes_grid_preview import PRODUCTION_COLUMNS, UNIT_LABELS, original_headers, preserve_headers

    headers = original_headers({
        PRODUCTION_COLUMNS: """
            const COL = { speed: col("speed", withUnit("생산속도", UNITS.productionSpeed)) } as const;
            export const productionPlanColumns: TableColumn[] = [
              col("item", "품목"), COL.speed, col("remark", "비고"),
            ];
        """,
        UNIT_LABELS: 'export const UNITS = {productionSpeed: "m/m"} as const;',
    })
    assert headers == ["", "품목", "생산속도(m/m)", "비고"]
    table = {"id": "items", "type": "table", "label": "생산계획 품목",
             "columns": ["비고", "생산속도(m/min)", "품목", "생산완료 예정일"],
             "column_widths": [100, 100, 100, 100], "rows": [["", "10", "예시", "2026-12-20"]]}
    screen = {"source_screen_id": "plan", "blocks": [table]}
    preserve_headers([screen], {"plan": (headers, ["생산완료 예정일"])})
    assert screen["grid_preview_block_id"] == "items"
    assert table["columns"] == ["", "품목", "생산속도(m/m)", "비고", "생산완료 예정일"]
    assert table["rows"] == [["", "예시", "", "", "2026-12-20"]]


def test_grid_columns_without_unit_take_the_original_header():
    from app.mes_grid_preview import align_headers

    headers = ["", "No.", "재고량(m)", "계획량(m)", "생산속도(m/m)", "예상소요시간(분)", "비고"]
    table = {"id": "grid", "type": "table", "columns": ["No.", "재고량", "계획량 (m)", "생산속도", "예상소요시간(분)",
                                                        "비고", "등록자", "등록자 이메일"], "rows": []}
    screen = {"source_screen_id": "plan", "grid_preview_block_id": "grid", "blocks": [table]}
    align_headers([screen], {"plan": headers})
    assert table["columns"] == ["No.", "재고량(m)", "계획량(m)", "생산속도(m/m)", "예상소요시간(분)",
                                "비고", "등록자", "등록자 이메일"]


def test_model_change_does_not_block_the_new_draft(client, mes, monkeypatch):
    request = "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다."
    pid = conversation(client, mes, monkeypatch, request)
    model = {"provider": "openrouter", "model": "openai/test-model"}
    monkeypatch.setattr("app.main.model_consent", lambda: model)
    initial = bundle(client, pid)["project"]["code_model_consent"]
    url = f"/api/projects/{pid}/jobs"
    body = {"id": str(uuid4()), "base_version": 0, "kind": "generate", "request": request}
    response = client.post(url, json=body)
    assert response.status_code == 201, response.text
    assert bundle(client, pid)["project"]["code_model_consent"] == initial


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
    decision = {"kind": "derived", "source_screen_id": "one", "native_changes": [], "preview_inputs": [],
                "grid_preview_columns": []}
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


@pytest.mark.parametrize("bad_responses", [1, 2])
def test_discussion_format_repair_preserves_draft(client, mes, monkeypatch, bad_responses):
    from app import generation

    request = "생산계획 등록 화면의 비고 라벨을 특이사항으로 바꿉니다."
    baseline_id = conversation(client, mes, monkeypatch, request)
    baseline = bundle(client, baseline_id)
    expected = job(client, baseline_id, "generate")["proposal"]["candidate"]
    source, snapshot, _ = mes
    body = source_body(source, {"id": snapshot}, start_mode="conversation", idea=request,
                       source_publication_id=baseline["project"]["source_publication_id"])
    pid = start(client, body)
    queued = bundle(client, pid)
    calls = []
    live = generation.settings().model_copy(update={"ai_mode": "live", "llm_provider": "openrouter"})

    def respond(req):
        payload = json.loads(req.content)
        system, user = payload["messages"]
        context = json.loads(user["content"])
        if calls:
            assert system["content"].startswith(calls[0][0])
            issues = context.pop("discussion_format_issues")
            assert issues == ["readiness: extra_forbidden"]
            assert context == calls[0][1]
        calls.append((system["content"], context))
        result = generation.mock_result("discuss", context, "business.v11")
        if len(calls) <= bad_responses:
            result["readiness"]["private unexpected key"] = "private response"
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": json.dumps(result)}}], "usage": {}})

    with monkeypatch.context() as patch:
        patch.setattr(generation, "settings", lambda: live)
        patch.setattr(generation, "httpx", SimpleNamespace(Client=lambda **kw: httpx.Client(transport=httpx.MockTransport(respond))))
        patch.setattr(worker, "generate", lambda stage, context, pinned: generation.generate(
            stage, context, {**pinned, "ai_mode": "live", "provider": live.llm_provider, "model": live.model}))
        worker.process(queued["job"]["id"])

    current = bundle(client, pid)
    assert len(calls) == len(current["job"]["usage"]) == 2
    if bad_responses == 2:
        assert current["job"]["status"] == "failed"
        assert current["project"]["conversation_brief"] == queued["project"]["conversation_brief"]
        assert current["messages"] == queued["messages"]
        assert current["proposal"] is None
        return
    assert current["job"]["status"] == "completed"
    assert current["job"]["partial"]["discussion"] == baseline["job"]["partial"]["discussion"]
    assert current["project"]["conversation_brief"] == baseline["project"]["conversation_brief"]
    draft = job(client, pid, "generate")["proposal"]["candidate"]
    for key in ("prd", "requirements", "features", "flow", "screens"):
        assert draft[key] == expected[key]

def test_retry_all_production_plan_remark_labels(client, mes, monkeypatch):
    from app import production_plan_labels as labels

    screens = []
    for index, (path, title) in enumerate(zip(labels.PLAN_PAGES, ["생산계획", "생산계획 등록", "생산계획 상세", "생산계획 수정"], strict=True)):
        elements = [{"id": f"text-{index}", "label": "비고", "operations": ["label"]},
                    {"id": "production-plan.remark", "label": "비고", "operations": ["control"]}] if index in (1, 3) else []
        screens.append({"id": f"plan-{index}", "path": path, "title": title, "kind": "page", "elements": elements})
    screens.append({**screens[1], "id": "item-dialog", "kind": "inline_dialog"})
    raw = {"version": "fixture", "app": "mes_fe", "screens": screens}
    request = "생산계획에 관련된 모든 비고를 생산특이사항으로 바꿔 주세요."
    pid = conversation(client, mes, monkeypatch, request, catalog=raw, bundle_hash=sorted(labels.PUBLISHED_BUNDLES)[0])
    initial = bundle(client, pid)
    assert initial["job"]["partial"]["discussion"]["source_blocker"] is None
    with connect() as c:
        c.execute("UPDATE studio_jobs SET created_at=now()-interval '2 seconds', "
                  "partial=jsonb_set(partial,'{discussion,source_blocker}',to_jsonb(%s::text)) WHERE id=%s",
                  ("생산계획 목록의 비고 열 제목은 아직 이름 변경을 준비해야 합니다.", initial["job"]["id"]))
    retry = job(client, pid, "discuss", request)
    assert retry["job"]["partial"]["discussion"]["source_blocker"] is None
    result = job(client, pid, "generate")
    assert result["job"]["status"] == "waiting_review", result["job"]["error"]
    changes = {s["source_screen_id"]: [(c["element_id"], c["operation"], c["label"]) for c in s["native_changes"]]
               for s in result["proposal"]["candidate"]["screens"]}
    expected = [["production-plan.board.remark-header"], ["text-1", "production-plan.entry.remark-header"],
                ["production-plan.view.remark-caption"], ["text-3"]]
    assert changes == {f"plan-{i}": [(element, "label", "생산특이사항") for element in items] for i, items in enumerate(expected)}
    assert labels.rename_decisions(screens, "생산특이사항") == []



def plan_decision(source, inputs=(), columns=(), changes=()):
    return {"kind": "existing", "source_screen_id": source, "reference_quote": None, "native_changes": list(changes),
            "preview_inputs": list(inputs), "grid_preview_columns": list(columns)}


PLAN_CONTEXT = {"native_ui": {"screens": [
    {"id": "entry", "title": "생산계획 등록", "path": "/production/plan/entry", "elements": []},
    {"id": "board", "title": "생산계획", "path": "/production/plan", "elements": []},
]}, "messages": [{"role": "user", "content": "생산계획등록 화면에 생산완료예정일 입력기능을 추가하고, "
                  "생산계획등록 화면의 품목리스트가 나오는 표와 생산계획화면의 리스트에 컬럼을 추가해줘."}]}


def test_one_screen_decision_can_add_an_input_and_a_grid_column():
    from pydantic import ValidationError

    # The shape of the failed business.v11 jobs (2026-12-09~10): input and column on the entry screen, column on the board.
    readiness = {"questions": [], "source_blocker": None, "screens": [
        plan_decision("entry", ["생산완료예정일"], ["생산완료예정일"]), plan_decision("board", columns=["생산완료예정일"]),
    ]}
    business_readiness.Readiness.model_validate(readiness)
    assert business_readiness.check(readiness, PLAN_CONTEXT)["screens"] == readiness["screens"]
    for duplicate in (plan_decision("entry", ["메모", "메모"]), plan_decision("entry", columns=["메모", "메모"])):
        with pytest.raises(ValidationError):
            business_readiness.Readiness.model_validate({"screens": [duplicate]})


def test_split_decisions_for_one_existing_screen_are_merged():
    from pydantic import ValidationError

    derived = {**plan_decision("board"), "kind": "derived", "reference_quote": "생산계획"}
    readiness = {"questions": [], "source_blocker": None, "screens": [
        plan_decision("entry", ["생산완료예정일"]), plan_decision("board", columns=["생산완료예정일"]),
        plan_decision("entry", columns=["생산완료예정일"]), derived, derived,
    ]}
    context = {**PLAN_CONTEXT, "messages": [*PLAN_CONTEXT["messages"], {"role": "user", "content": "생산계획 화면을 참고해요."}]}
    assert business_readiness.check(readiness, context)["screens"] == [
        plan_decision("entry", ["생산완료예정일"], ["생산완료예정일"]), plan_decision("board", columns=["생산완료예정일"]),
        derived, derived,
    ]
    readiness["screens"] = [plan_decision("entry", ["생산완료예정일"]), plan_decision("entry", ["생산완료예정일"])]
    with pytest.raises(ValidationError):
        business_readiness.check(readiness, PLAN_CONTEXT)


def test_detail_screen_with_inputs_and_grid_columns_passes_verification(mes):
    from app import native_ui

    decisions = [plan_decision("mes-plan", ["생산완료예정일"], ["생산완료예정일"])]
    table = {"id": "items", "type": "table", "label": "생산계획 품목", "columns": ["", "품목", "생산완료예정일"], "rows": []}
    screen = {"id": "entry", "node_id": "node", "title": "생산계획 등록", "device": "desktop", "blocks": [table],
              "source_screen_id": "mes-plan", "native_changes": [], "preview_inputs": ["생산완료예정일"],
              "grid_preview_block_id": "items"}
    business_readiness.verify_screens([screen], decisions)
    for broken in ({"preview_inputs": []}, {"grid_preview_block_id": None}):
        with pytest.raises(RuntimeError):
            business_readiness.verify_screens([{**screen, **broken}], decisions)
    before = {"native_ui": native_ui.basis(ready(mes)), "screens": []}
    assert native_ui.issues(before, {**before, "screens": [screen]}) == []
    assert native_ui.issues(before, {**before, "screens": [{**screen, "preview_inputs": ["메모", "메모"]}]})


def test_input_and_grid_column_on_one_screen_reach_the_draft(client, mes, monkeypatch):
    from app.mes_grid_preview import PRODUCTION_COLUMNS, UNIT_LABELS

    code_snapshot = worker.code_snapshot

    def original_snapshot(project):
        snapshot = code_snapshot(project)
        snapshot["analysis"]["files"].update({
            PRODUCTION_COLUMNS: 'export const productionPlanColumns = [col("item", "품목")];',
            UNIT_LABELS: 'export const UNITS = {} as const;',
        })
        return snapshot

    generate = worker.generate

    def combined(stage, context, model_job):
        if stage == "readiness":
            return {"questions": [], "source_blocker": None, "screens": [
                plan_decision("mes-plan", ["생산완료예정일"]), plan_decision("mes-plan", columns=["생산완료예정일"]),
            ]}, {"stage": stage}
        return generate(stage, context, model_job)

    monkeypatch.setattr(worker, "code_snapshot", original_snapshot)
    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면에 생산완료예정일 입력란과 표 열을 추가해 주세요.")
    monkeypatch.setattr(worker, "generate", combined)
    draft = job(client, pid, "generate")
    assert draft["job"]["status"] == "waiting_review", draft["job"]["error"]
    screen, = draft["proposal"]["candidate"]["screens"]
    assert screen["source_screen_id"] == "mes-plan" and screen["preview_inputs"] == ["생산완료예정일"]
    table = next(block for block in screen["blocks"] if block["id"] == screen["grid_preview_block_id"])
    assert table["columns"] == ["", "품목", "생산완료예정일"]
    assert not [issue for issue in draft["proposal"]["issues"] if issue["target"] == "screens"]



def test_pdf_before_of_a_grid_and_input_screen_hides_both_additions(tmp_path, monkeypatch):
    import threading
    from app import pdf_capture

    monkeypatch.setenv("PDF_CAPTURE_DIR", str(tmp_path))
    screen = {"id": "entry", "source_screen_id": "mes-plan", "native_changes": [], "preview_inputs": ["생산완료예정일"],
              "grid_preview_block_id": "items", "blocks": []}
    snapshot = {"native_ui": {"preparation_id": "prep"}, "screens": [screen], "flow": {"nodes": []}}
    requests = []

    def renderer():
        while not (jobs := [path for path in tmp_path.iterdir() if not path.name.startswith(".")]):
            threading.Event().wait(0.01)
        requests.append(json.loads((jobs[0] / "request.json").read_text()))
        for side in ("before", "after"):
            (jobs[0] / f"screen-0-{side}.png").write_bytes(b"png")
        (jobs[0] / "result.json").write_text('{"ok": true}')

    thread = threading.Thread(target=renderer)
    thread.start()
    assert set(pdf_capture.capture(snapshot, None)) == {"screen-0-before", "screen-0-after"}
    thread.join()
    pair, = requests[0]["pairs"]
    assert pair["before"]["bundle"] == "prep"
    assert pair["before"]["screen"]["preview_inputs"] == [] and not pair["before"]["screen"]["grid_preview_block_id"]
    assert pair["after"]["screen"]["preview_inputs"] == ["생산완료예정일"]
    assert pair["after"]["screen"]["grid_preview_block_id"] == "items"


def test_revised_entry_grid_recovers_from_one_unlinked_column():
    from app import revision_preview
    from app.mes_grid_preview import PLAN_ENTRY, PLAN_BOARD
    from copy import deepcopy

    before = {"native_ui": {"app": "mes"}, "screens": [
        {"id": "entry", "title": "생산계획 등록", "source_screen_id": "original-entry", "blocks": []},
        {"id": "board", "title": "생산계획", "source_screen_id": "original-board", "blocks": []},
    ]}
    after = deepcopy(before)
    table = {"id": "items", "type": "table", "label": "등록 품목", "columns": ["생산완료예정일"], "rows": [["12월 12일"]]}
    after["screens"][0]["blocks"].append(table)
    paths = {"original-entry": PLAN_ENTRY, "original-board": PLAN_BOARD}
    request = "생산 계획 등록 화면의 아래 생산계획 품목 리스트 컬럼에도 생산완료 예정일 컬럼이 추가됐으면 좋겠어"
    expected = revision_preview.expectations([], before, request, [], None, paths)
    assert len(revision_preview.omissions(before, after, expected, paths)) == 1
    for _ in range(2):
        revision_preview.restore_grids(before, after, expected, paths, ["", "품번", "비고"])
        assert after["screens"][0]["grid_preview_block_id"] == "items"
        assert table["columns"] == ["", "품번", "비고", "생산완료예정일"]
        assert table["rows"] == [["", "", "", "12월 12일"]]
        assert after["screens"][1] == before["screens"][1]
        assert revision_preview.omissions(before, after, expected, paths) == []


def test_revision_checks_input_and_navigation_in_target_screen():
    from app import revision_preview
    screen = {"id": "start", "title": "신청", "blocks": [
        {"id": "date", "type": "input", "label": "검수일", "target_screen_id": None},
        {"id": "next", "type": "button", "label": "계속", "target_screen_id": "end"},
    ]}
    snapshot = {"screens": [screen, {"id": "end", "blocks": []}]}
    expected = [{"kind": "input", "screen_id": "start", "label": "검수일"},
                {"kind": "navigation", "screen_id": "start", "label": "계속", "target_screen_id": "end"}]
    assert revision_preview.omissions(snapshot, snapshot, expected, {}) == []
    screen["blocks"][1]["target_screen_id"] = None
    assert revision_preview.omissions(snapshot, snapshot, expected, {})[0]["item"] == "신청 · 계속"


def test_revision_connects_new_input_and_unique_navigation_target():
    from app import revision_preview
    from copy import deepcopy

    before = {"native_ui": {"app": "mes"}, "screens": [
        {"id": "entry", "source_screen_id": "native", "blocks": []},
        {"id": "next", "blocks": []},
    ]}
    candidate = deepcopy(before)
    candidate["screens"][0]["blocks"].append({"id": "date", "type": "input", "label": "검수일"})
    candidate["screens"][1]["blocks"].append({"id": "back", "type": "button", "label": "돌아가기", "target_screen_id": None})
    items = [{"kind": "input", "screen_id": "entry", "label": "검수일"},
             {"kind": "navigation", "screen_id": "next", "label": "돌아가기", "target_screen_id": "entry"}]
    assert revision_preview.edited_expectations(before, candidate)[0]["label"] == "검수일"
    for _ in range(2):
        revision_preview.connect_controls(before, candidate, items, [{"id": "native"}])
        assert candidate["screens"][0]["preview_inputs"] == ["검수일"]
        assert candidate["screens"][1]["blocks"][0]["target_screen_id"] == "entry"
        assert revision_preview.omissions(before, candidate, items, {}) == []


@pytest.mark.parametrize("bad_responses", [1, 2])
def test_readiness_retries_only_format_errors(client, mes, monkeypatch, bad_responses):
    from app import generation

    pid = conversation(client, mes, monkeypatch, "생산계획 등록 화면에 '검수일' 입력란을 추가해 주세요.")
    default_generate = worker.generate
    live = generation.settings().model_copy(update={"ai_mode": "live", "llm_provider": "openai"})
    calls = []

    def respond(request):
        payload = json.loads(request.content)
        context = json.loads(payload["input"])
        result = generation.mock_result("readiness", context)
        assert result["screens"], result
        if calls:
            assert context.pop("readiness_format_issues") == [
                "response: Value error, 필수 질문, 준비된 화면, 원본 준비 사유 중 하나가 필요합니다."
            ]
            assert context == calls[0]
        calls.append(context)
        if len(calls) <= bad_responses:
            result["source_blocker"] = "시안 준비가 필요합니다."
        return httpx.Response(200, json={"status": "completed", "output": [{"content": [
            {"type": "output_text", "text": json.dumps(result)}
        ]}]})

    def generate(stage, context, model_job):
        if stage != "readiness":
            return default_generate(stage, context, model_job)
        with monkeypatch.context() as patch:
            patch.setattr(generation, "settings", lambda: live)
            patch.setattr(generation, "httpx", SimpleNamespace(
                Client=lambda **kw: httpx.Client(transport=httpx.MockTransport(respond))))
            return generation.generate(stage, context, {**model_job, "ai_mode": "live"})

    monkeypatch.setattr(worker, "generate", generate)
    result = job(client, pid, "generate")
    status = result["job"]["status"]
    assert len(calls) == 2
    assert result["job"]["prompt_version"] == "business.v15"
    assert result["job"]["usage"][0]["readiness_checkpoint"] == "readiness_0"
    assert result["job"]["usage"][0]["readiness_format_issues"]
    if bad_responses == 2:
        assert status == "failed" and result["proposal"] is None
        assert result["job"]["usage"][1]["readiness_checkpoint"] == "readiness_0_format_retry"
    else:
        assert status == "waiting_review", result["job"]["error"]
        assert result["proposal"]["candidate"]["screens"][0]["preview_inputs"] == ["검수일"]
