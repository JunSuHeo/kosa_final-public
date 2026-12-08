from uuid import UUID
import pytest
from app import developer_spec, role_reviews
from app.db import connect
from test_studio import approve, generated


def test_legacy_analysis_precedes_rollout(client, monkeypatch):
    pid, bundle = generated(client)
    assert approve(client, pid, bundle["proposal"]).is_success
    path = f"/api/projects/{pid}"
    review = client.post(path + "/reviews", json={"version":1, "role":"qa"}).json()
    with connect() as c:
        c.execute("UPDATE studio_reviews SET auto_spec=false WHERE id=%s", (review["id"],))
    def unexpected(*args):
        pytest.fail("Existing revision must keep the original review process")
    monkeypatch.setattr(developer_spec, "amendments", unexpected)
    role_reviews.process_review(review["id"])
    client.post(path + "/reviews", json={"version":1}).raise_for_status()
    role_reviews.process_review(review["id"])
    status = client.get(path + "/revisions/1/handoff").json()
    assert not status["auto_spec"] and status["status"] == "draft"


def test_reconcile_retry_keeps_draft_and_five_results(client, monkeypatch):
    pid, bundle = generated(client)
    assert approve(client, pid, bundle["proposal"]).is_success
    path = f"/api/projects/{pid}"
    handoff = path + "/revisions/1/handoff"
    report = client.post(path + "/reviews", json={"version":1}).json()
    original = developer_spec.amendments
    calls = []
    def transient(review, findings=None):
        stage = "draft" if findings is None else "resolve"
        calls.append(stage)
        if calls == ["draft","resolve"]:
            raise RuntimeError("isolated failure")
        return original(review, findings)
    monkeypatch.setattr(developer_spec, "amendments", transient)
    role_reviews.process_review(report["id"])
    failed = client.get(handoff).json()
    assert failed["spec_error"] and list(failed["roles"].values()).count("completed") == 5
    assert client.get(path + "/revisions/1/export?format=handoff").status_code == 409
    client.post(handoff, json={}).raise_for_status()
    role_reviews.process_review(report["id"])
    recovered = client.get(handoff).json()
    assert recovered["status"] == "draft" and recovered["spec_error"] is None
    assert calls == ["draft","resolve","resolve"]
    with connect() as c:
        agents = c.execute("SELECT attempts FROM studio_review_agents WHERE review_id=%s", (UUID(report["id"]),)).fetchall()
    assert all(len(agent["attempts"]) == 1 for agent in agents)


def test_grounded_amendment_and_zero_remaining(client, monkeypatch):
    pid, bundle = generated(client)
    assert approve(client, pid, bundle["proposal"]).is_success
    path = f"/api/projects/{pid}/revisions/1"
    stages = []
    original = role_reviews.run_agent
    def completion(stage, context, report, system, schema, version, **kwargs):
        stages.append(stage)
        target, item = next(iter(context["evidence_items"].items()))
        quote = next(v for k,v in item.items() if k != "id" and isinstance(v,str) and v)
        keys = list(context["findings"]) if "findings" in context else ["draft"]
        return {"amendments":[dict(key=k,section="구현 기준",sentence="기준 반영 " + k,
                checks=["확정 기준과 대조"], evidence=[dict(target_id=target,quote=quote)]) for k in keys] +
                [dict(key="draft",section="가짜",sentence="미확인 근거",checks=["검수"],evidence=[dict(target_id=target,quote="존재하지 않는 인용문")])]}, {}
    monkeypatch.setattr(developer_spec,"structured_completion",completion)
    actual=developer_spec.amendments
    monkeypatch.setattr(developer_spec,"amendments",lambda r,findings=None:actual(dict(r,ai_mode="live"),findings))
    def inspect(role,report):
        assert [a["sentence"] for a in report["developer_draft"]] == ["기준 반영 draft"]
        result,usage=original(role,report)
        result["findings"][0]["verification_target"]="specification"
        return result,usage
    monkeypatch.setattr(role_reviews,"run_agent",inspect)
    r=client.post(f"/api/projects/{pid}/reviews",json={"version":1}).json()
    role_reviews.process_review(r["id"])
    assert stages==["developer_draft","developer_resolution"]
    draft=client.get(path+"/handoff").json()
    assert draft["items"] and all(i["verified"] for i in draft["items"])
    assert "미확인 근거" not in draft["specification"] and not draft["questions"]
    assert client.get(path+"/export?format=handoff").status_code==409
    client.post(path+"/handoff/decision",json={"operation":"publish","generation":draft["generation"]}).raise_for_status()
    assert "기준 반영 developer/0" in client.get(path+"/export?format=handoff").text


def test_developer_answer_changing_policy_waits_for_planner(client, monkeypatch):
    pid,bundle = generated(client)
    assert approve(client,pid,bundle["proposal"]).is_success
    base = f"/api/projects/{pid}"
    review = client.post(base+"/reviews",json={"version":1}).json()
    role_reviews.process_review(review["id"])
    path = base+"/revisions/1/handoff"
    before = client.get(path).json()
    def policy_change(report, item, answer, plan):
        assert "기획서 v1" in plan
        return developer_spec.Answer(sentence=answer,checks=["현업 결정 확인"],business_question="기존 허용 범위를 바꿀까요?")
    monkeypatch.setattr(developer_spec,"apply_answer",policy_change)
    response=client.post(path+"/decision",json=dict(operation="answer",index=0,
                         generation=before["generation"],sentence="업무 기준을 변경한다."))
    response.raise_for_status()
    after=response.json()
    assert after["items"][0]["sentence"]==before["items"][0]["sentence"]
    assert after["questions"]["change:0"]=="기존 허용 범위를 바꿀까요?"
    assert not after["ready"] and not after["items"][0]["verified"]
