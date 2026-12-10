from app import role_reviews, spec_workflow
from test_handoff import analyze
from test_studio import approve, generated


def test_design_publication_precedes_execution_and_keeps_the_published_document(client, monkeypatch):
    pid, bundle = generated(client)
    assert approve(client, pid, bundle["proposal"]).is_success
    original = role_reviews.run_agent

    def findings(role, report):
        result, usage = original(role, report)
        result["findings"][0]["verification_target"] = "runtime" if role == "qa" else "specification"
        return result, usage

    monkeypatch.setattr(role_reviews, "run_agent", findings)
    base = f"/api/projects/{pid}"
    revision = base + "/revisions/1"
    path = revision + "/handoff"
    report = analyze(client, base, 1)

    def decide(operation, **fields):
        nonlocal report
        response = client.post(path + "/decision", json={"operation": operation, "generation": report["generation"], **fields})
        assert response.is_success, response.text
        report = response.json()

    for index, item in enumerate(report["items"]):
        decide("apply", index=index, section=item["section"], sentence=item["sentence"])
        if not item["runtime"]:
            decide("verify", index=index, section=item["section"], sentence=item["sentence"], evidence="설계 문장과 검수 기준을 대조함")
    assert any(not item["verified"] for item in report["items"] if item["runtime"])
    decide("publish")
    assert report["status"] == "completed" and report["ready"]
    check, = report["runtime_checks"]
    assert check["status"] == "pending" and report["execution_generation"] == 0
    published = client.get(revision + "/export?format=spec").text
    assert "개발 전 설계 검토" in published and "개발 후 실행 검수" in published

    index = check["index"]
    assert client.post(path + "/decision", json={"operation": "answer", "generation": report["generation"], "index": index,
                                                "sentence": "발행 후 명세 변경"}).status_code == 409
    decide("verify", index=index, execution_generation=0, evidence="격리된 실행 환경에서 성공·실패 조건을 대조함")
    assert report["runtime_checks"][0]["status"] == "passed"
    assert report["execution_generation"] == 1
    assert client.post(path + "/decision", json={"operation": "fail", "generation": report["generation"], "index": index,
                                                "execution_generation": 0, "evidence": "이전 화면의 결과"}).status_code == 409
    decide("fail", index=index, execution_generation=1, evidence="재검수에서 저장 후 값 유실을 확인함")
    assert report["runtime_checks"][0]["status"] == "failed"
    assert client.get(revision + "/export?format=spec").text == published
    assert client.get(path).json()["runtime_checks"][0]["status"] == "failed"
    assert client.post(path + "/decision", json={"operation": "verify", "generation": report["generation"],
                                                "index": index, "evidence": "실행 결과"}).status_code == 409
    from app.db import connect
    from app.spec_workflow import Decision, decide as record_execution
    with connect() as connection:
        connection.execute("SET LOCAL ROLE studio_runtime")
        recorded = record_execution(connection, pid, 1, "alice", Decision(operation="verify", generation=report["generation"],
                                    execution_generation=2, index=index, evidence="재검수 통과"))
        assert recorded["runtime_checks"][0]["status"] == "passed"
        assert not connection.execute("SELECT has_table_privilege(current_user,'studio_spec_executions','DELETE') AS allowed").fetchone()["allowed"]
    assert client.get(revision + "/export?format=spec").text == published


def test_publish_sets_the_remaining_it_actions_to_their_recommendation(client, monkeypatch):
    pid, bundle = generated(client)
    assert approve(client, pid, bundle["proposal"]).is_success
    original = role_reviews.run_agent

    def findings(role, report):
        result, usage = original(role, report)
        result["findings"][0]["verification_target"] = "runtime" if role == "qa" else "specification"
        return result, usage

    monkeypatch.setattr(role_reviews, "run_agent", findings)
    base = f"/api/projects/{pid}"
    path = base + "/revisions/1/handoff"
    report = analyze(client, base, 1)

    def decide(operation, **fields):
        nonlocal report
        response = client.post(path + "/decision", json={"operation": operation, "generation": report["generation"], **fields})
        assert response.is_success, response.text
        report = response.json()

    index = next(n for n, item in enumerate(report["items"]) if not item["runtime"])
    decide("fail", index=index, evidence="설계 문장과 검수 기준이 다름")
    # A business change request still blocks the final confirmation; the remaining IT actions do not.
    decide("request_change", index=index, evidence="업무 기준 확인이 필요함")
    assert client.post(path + "/decision", json={"operation": "publish", "generation": report["generation"]}).status_code == 409
    decide("keep_policy", index=index, evidence="기존 기준 유지")
    before = report["items"]
    assert any(item["runtime"] and not item["applied"] or not item["runtime"] and not item["verified"] for item in before)
    decide("publish")
    assert report["status"] == "completed" and report["ready"]
    assert client.get(base + "/revisions/1/export?format=spec").status_code == 200
    for old, item in zip(before, report["items"]):
        assert item["applied"] and (item["sentence"], item["checks"]) == (old["sentence"], old["checks"])
        if item["runtime"]:
            assert item["verified"] == old["verified"]
        else:
            assert item["verified"]
            if not old["verified"]:
                assert item["evidence"] == spec_workflow.PUBLISH_EVIDENCE


def test_publish_closes_remaining_business_questions_with_their_recommendation(client):
    # 2026-12-11 JS: leftover handoff questions no longer block IT final confirmation; they are listed in the spec.
    pid, bundle = generated(client)
    base = f"/api/projects/{pid}"
    candidate = bundle["proposal"]["candidate"]
    feature = candidate["features"][0]
    feature["exceptions"] = []
    proposal = client.post(base + "/proposals", json={"base_version": 0, "snapshot": candidate}).json()
    assert approve(client, pid, proposal).is_success
    path = base + "/revisions/1/handoff"
    report = analyze(client, base, 1)
    key = f"exceptions:{feature['id']}"
    question = report["questions"][key]
    response = client.post(path + "/decision", json={"operation": "publish", "generation": report["generation"]})
    assert response.is_success, response.text
    report = response.json()
    assert report["status"] == "completed" and report["ready"] and report["questions"] == {}
    spec = client.get(base + "/revisions/1/export?format=spec").text
    section = spec[spec.index(spec_workflow.PUBLISH_QUESTIONS):]
    assert question in section and spec_workflow.PUBLISH_ANSWER in section
    assert client.get(path).json()["questions"] == {}
