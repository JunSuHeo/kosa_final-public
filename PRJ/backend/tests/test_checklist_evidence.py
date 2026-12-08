import pytest

from app import checklist_evidence, draft_checklist
from app.planning import validate_evidence


@pytest.mark.parametrize("upgraded", [False, True])
def test_saved_decisions_retain_distinct_prd_answers_from_the_exact_batch(client, upgraded):
    from uuid import uuid4
    from app.db import connect
    from psycopg.types.json import Jsonb
    from test_draft_checklist import example_snapshot
    from test_studio import bundle, make_project

    pid, _ = make_project(client)
    base = f"/api/projects/{pid}"
    client.post(base + "/jobs/" + bundle(client, pid)["job"]["id"] + "/cancel", json={}).raise_for_status()
    snapshot = example_snapshot()
    snapshot["prd"]["assumptions"] = ["오류 안내 방식은 미정", "실패 후 입력 보존은 미정"]
    client.post(base + "/proposals", json={"base_version": 0, "snapshot": snapshot}).raise_for_status()
    proposal = bundle(client, pid)["proposal"]
    review = base + f'/proposals/{proposal["id"]}/review'
    token = proposal["review_token"]
    expected = []
    for item, answer in zip(proposal["review_items"], ["오류를 한 번에 안내한다.", "실패해도 입력값을 유지한다."]):
        result = client.put(review + "/items/" + item["id"], json={"action": "change", "token": token, "answer": answer})
        result.raise_for_status()
        token = result.json()["token"]
        expected.append({"target": "prd", "question": item["question"], "answer": answer})
    job_id = str(uuid4())
    client.post(review + "/apply", json={"id": job_id, "token": token}).raise_for_status()
    with connect() as connection:
        job = connection.execute("SELECT * FROM studio_jobs WHERE id=%s", (job_id,)).fetchone()
        saved = connection.execute("SELECT * FROM studio_proposals WHERE id=%s", (proposal["id"],)).fetchone()
        if upgraded:
            answers = {draft_checklist.PREVIOUS_REVIEW_ANSWERS: saved["review_answers"]}
            saved = connection.execute("UPDATE studio_proposals SET review_answers=%s WHERE id=%s RETURNING *",
                                       (Jsonb(answers), proposal["id"])).fetchone()
            assert not draft_checklist.batch(draft_checklist.items(saved))
        messages = connection.execute("SELECT id,role,content FROM studio_messages WHERE project_id=%s ORDER BY id", (pid,)).fetchall()
        decisions = checklist_evidence.saved_decisions(connection, job, saved, messages)
        assert [{key: value for key, value in decision.items() if key != "evidence"} for decision in decisions] == expected
        assert all(decision["evidence"] == {"kind": "message", "id": str(job["partial"]["history_cutoff"]),
                                           "quote": decision["answer"]} for decision in decisions)
        assert checklist_evidence.saved_decisions(connection, job, saved, []) == []


def test_revalidate_uses_saved_answer_instead_of_generic_request():
    quote = "비고를 선택하지 않아도 생산계획을 등록할 수 있다."
    request = checklist_evidence.REVALIDATE_REQUEST
    messages = [{"id":1,"role":"user","content":"선택한 답 · " + quote},
                {"id":2,"role":"user","content":request}]
    policy = {"id":"optional","status":"confirmed","origin":"user","statement":quote,
              "replaces":[],"evidence":[{"kind":"message","id":"2","quote":request}]}
    evidence = {"optional":{"kind":"message","id":"1","quote":quote}}
    repaired = checklist_evidence.restore([policy],evidence,messages)
    assert repaired == {"optional"}
    assert policy["evidence"] == [evidence["optional"]]
    assert validate_evidence([policy],messages,None) == []
    assert checklist_evidence.restore([policy],evidence,messages) == set()
    assert checklist_evidence.provenance_issue({"target":"planning.policies[optional].evidence"},repaired)
    assert not checklist_evidence.provenance_issue({"target":"planning.policies[optional].statement"},repaired)
