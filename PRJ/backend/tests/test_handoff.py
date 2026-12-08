from io import BytesIO
from os import environ
from urllib.parse import unquote
from pypdf import PdfReader
from app.handoff import assess, business_plan
from test_studio import approve, generated


def analyze(client, base, version):
    from app.role_reviews import process_review
    report = client.post(base + "/reviews", json={"version":version}).json()
    process_review(report["id"])
    return client.get(f"{base}/revisions/{version}/handoff").json()


def publish(client, path, report):
    for index,item in enumerate(report["items"]):
        for op in ("apply", "verify"):
            result = client.post(path + "/handoff/decision", json=dict(generation=report["generation"],index=index,
                operation=op,section=item["section"],sentence=item["sentence"],evidence="격리 환경의 성공·실패 사례 대조"))
            assert result.status_code == 200, result.text
            report = result.json()
    assert client.post(path + "/handoff/decision", json=dict(generation=report["generation"],operation="publish")).json()["ready"]


def test_revision_bound_handoff_and_pdf(client):
    pid, before = generated(client)
    base = f"/api/projects/{pid}"
    assert client.post(base + "/reviews", json={"proposal_id": before["proposal"]["id"]}).status_code == 409
    assert client.post(base + "/revisions/0/handoff", json={}).status_code == 404
    assert approve(client, pid, before["proposal"]).status_code == 200
    path = base + "/revisions/1"
    pdf = client.get(path + "/export?format=pdf")
    assert pdf.status_code == 200
    assert unquote(pdf.headers["content-disposition"]).endswith("기획서.pdf")
    pages = PdfReader(BytesIO(pdf.content)).pages
    content = "".join(p.extract_text() for p in pages)
    if environ.get("PDF_CAPTURE_DIR"):
        assert "변경 후" in content
        assert sum(len(page.images) for page in pages) >= 2
    assert "기획서 v1" in content and "개발명세서" not in content
    assert 0 <= content.index("1. 기획내용") < content.index("2. 업무흐름") < content.index("3. 화면시안")
    assert "완료 기준" in content
    assert client.get(path + "/export?format=handoff").status_code == 409
    assert client.get(path + "/export?format=spec").status_code == 409
    assert client.post(path + "/handoff", json={}).json()["status"] == "not_started"
    partial = client.post(base + "/reviews", json={"version":1,"role":"developer"}).json()
    from app.role_reviews import process_review
    process_review(partial["id"])
    assert client.post(path + "/handoff", json={}).json()["status"] == "not_started"
    report = analyze(client,base,1)
    assert report["status"] == "draft" and len(report["roles"]) == 5
    assert client.post(path + "/handoff/decision",json={"operation":"publish","generation":0}).status_code == 409
    publish(client,path,report)
    exported = client.get(path + "/export?format=handoff")
    assert "기획서 v1" in exported.text and "개발명세서 v1" in exported.text
    spec = client.get(path + "/export?format=spec")
    assert spec.status_code == 200 and "개발명세서 v1" in spec.text and "기획서 v1" not in spec.text
    assert unquote(spec.headers["content-disposition"]).endswith("개발명세.md")
    assert client.get(path + "/export?format=spec", headers={"Authorization":"Bearer local:bob"}).status_code == 404
    assert client.get(path + "/export?format=handoff", headers={"Authorization":"Bearer local:bob"}).status_code == 404
    assert client.get(f"/api/shared/projects/{pid}/revisions/1/handoff/export").status_code == 404


def test_answer_becomes_new_revision_before_handoff(client):
    pid, before = generated(client)
    base = f"/api/projects/{pid}"
    candidate = before["proposal"]["candidate"]
    feature = candidate["features"][0]
    feature["exceptions"] = []
    proposal = client.post(base + "/proposals", json={"base_version":0, "snapshot":candidate}).json()
    assert approve(client, pid, proposal).status_code == 200
    path = base + "/revisions/1"
    report = analyze(client,base,1)
    key = f"exceptions:{feature['id']}"
    assert report["status"] == "blocked" and key in report["questions"]
    answer = "다른 사용자의 수정은 거부하며 기존 상태를 유지한다."
    assert client.post(path + "/handoff/answers", json={"answers":{key:"추후 협의"}}).status_code == 422
    next_proposal = client.post(path + "/handoff/answers", json={"answers":{key:answer}})
    assert next_proposal.status_code == 200, next_proposal.text
    assert client.get(path + "/export?format=handoff").status_code == 409
    assert approve(client, pid, next_proposal.json(), 1).status_code == 200
    v2 = base + "/revisions/2"
    client.post(path + "/handoff", json={})
    assert client.get(v2 + "/export?format=handoff").status_code == 409
    publish(client,v2,analyze(client,base,2))
    text = client.get(v2 + "/export?format=handoff").text
    assert answer in text and "개발명세서 v2" in text


def test_restricted_metadata_excluded(client):
    _, before = generated(client)
    s = before["proposal"]["candidate"]
    s.update(source_context={"repository":"PRIVATE_SCHEMA"}, implementation={"tasks":["PRIVATE_SCHEMA"]},
             implementation_evidence={"evidence":[{"path":"internal/model.py","quote":"PRIVATE_SCHEMA"}]})
    s["planning"] = {"policies":[{"id":"policy-1","status":"confirmed","statement":"업무 규칙","evidence":["PRIVATE_SCHEMA"]}],
                     "gaps":["재신청 허용 여부"]}
    s["features"][0]["description"] += " PRIVATE_SCHEMA internal/model.py"
    questions, spec = assess(s, 1)
    assert "PRIVATE_SCHEMA" not in business_plan(s, 1) + spec
    assert "internal/model.py" not in business_plan(s, 1) + spec
    assert "재신청 허용 여부" in questions.values()

def test_screen_retest_and_policy_decision(client, monkeypatch):
    from app import role_reviews
    from app.db import connect
    from psycopg.types.json import Jsonb
    pid,bundle = generated(client)
    assert approve(client,pid,bundle["proposal"]).is_success
    base = f"/api/projects/{pid}"
    path = base + "/revisions/2/handoff"
    action = dict(screen="생산계획 수정",summary="비고 선택 없이 저장",kind="fix",action="비고는 선택 사항이다.",
                  procedure="비고를 비우고 저장한 뒤 다시 열어 확인한다.")
    with connect() as c:
        c.execute("INSERT INTO studio_revisions(project_id,version,summary,snapshot,screen_actions) "
                  "SELECT project_id,2,summary,snapshot,%s FROM studio_revisions WHERE project_id=%s AND version=1",(Jsonb([action]),pid))
        c.execute("UPDATE studio_projects SET current_version=2 WHERE id=%s", (pid,))
    original = role_reviews.run_agent
    def controlled(role, report):
        if role == "qa":
            raise role_reviews.ReviewError("격리 QA 일시 실패")
        return original(role,report)
    monkeypatch.setattr(role_reviews,"run_agent",controlled)
    partial = analyze(client,base,2)
    assert partial["status"] == "not_started" and list(partial["roles"].values()).count("completed") == 4
    def retry(role, report):
        out,usage = original(role,report)
        finding = out["findings"][0]
        finding.update(recommendation=action["action"],acceptance=[action["procedure"]])
        return out,usage
    monkeypatch.setattr(role_reviews,"run_agent",retry)
    response = client.post(base + "/reviews/" + partial["report_id"] + "/retry", json={"role":"qa"})
    assert response.is_success
    role_reviews.process_review(partial["report_id"])
    draft = client.get(path).json()
    def decide(operation, **kw):
        nonlocal draft
        response=client.post(path+"/decision",json={"generation":draft["generation"],"operation":operation,**kw})
        assert response.is_success,response.text
        draft=response.json()
    qa = next(n for n,i in enumerate(draft["items"]) if any(s["role"]=="QA" for s in i["sources"]))
    if qa != 0:
        decide("merge",index=0,related_index=qa,evidence="동일 수정 화면에서 비고 없이 저장 후 재조회")
    assert {"현업 인계","QA"} <= {s["role"] for s in draft["items"][0]["sources"]}
    decide("request_change",evidence="비고를 필수로 바꿀까요?")
    assert "change:0" in draft["questions"]
    decide("keep_policy",evidence="현업 결정으로 선택 입력을 유지한다.")
    decide("apply",section="생산계획 수정",sentence=action["action"])
    decide("fail",evidence="빈 비고로 저장할 때 오류 발생")
    assert not draft["items"][0]["verified"]
    assert client.get(base+"/revisions/2/export?format=handoff").status_code==409
    decide("verify",section="생산계획 수정",sentence=action["action"],evidence="수정 화면에서 저장 후 재조회 확인")
    assert draft["items"][0]["verified"]

def test_new_revision_requires_five_impact_checks(client, monkeypatch):
    from app import role_reviews
    pid,bundle = generated(client)
    assert approve(client,pid,bundle["proposal"]).is_success
    base = f"/api/projects/{pid}"
    one = base + "/revisions/1"
    draft = analyze(client,base,1)
    for index in (0,1):
        item = draft["items"][index]
        for operation in ("apply","verify"):
            response = client.post(one+"/handoff/decision",json=dict(operation=operation,index=index,
                generation=draft["generation"],section=item["section"],sentence=item["sentence"],evidence="v1 검증 근거"))
            assert response.is_success
            draft=response.json()
    response=client.post(one+"/handoff/decision",json=dict(operation="request_change",index=2,
                        generation=draft["generation"],evidence="재신청 가능 여부를 정해 주세요."))
    assert response.is_success
    proposal = client.post(one+"/handoff/answers",json={"answers":{"change:2":"완료 후에도 재신청할 수 있다."}})
    assert proposal.is_success and approve(client,pid,proposal.json(),1).is_success
    two=base+"/revisions/2"
    assert client.get(two+"/export?format=handoff").status_code==409
    original=role_reviews.run_agent
    def impacts(role,report):
        result,usage=original(role,report)
        for opinion in result["impacts"]:
            if opinion["index"]==0 or role!="qa":
                opinion["assessment"]="unaffected"
        return result,usage
    monkeypatch.setattr(role_reviews,"run_agent",impacts)
    next_draft=analyze(client,base,2)
    first=next(i for i in next_draft["items"] if i["sentence"]==draft["items"][0]["sentence"])
    assert first["verified"] and first["evidence"]=="v1 검증 근거" and len(first["impacts"])==5
    second=next(i for i in next_draft["items"] if i["sentence"]==draft["items"][1]["sentence"])
    assert not second["verified"] and second["previous_evidence"]=="v1 검증 근거"
    assert client.get(two+"/export?format=handoff").status_code==409

def test_automatic_check_requires_a_direct_document_criterion(client, monkeypatch):
    from app import role_reviews
    pid,bundle=generated(client)
    assert approve(client,pid,bundle["proposal"]).is_success
    original=role_reviews.run_agent
    def findings(role,report):
        result,usage=original(role,report)
        result["findings"][0].update(verification_target="runtime" if role=="qa" else "specification",
            recommendation=role+" 명세에 반영",acceptance=['명세서에 “비고는 선택 사항이다.” 문장이 있다.'])
        return result,usage
    monkeypatch.setattr(role_reviews,"run_agent",findings)
    base=f"/api/projects/{pid}"
    draft=analyze(client,base,1)
    for index,item in enumerate(draft["items"]):
        response=client.post(base+"/revisions/1/handoff/decision",json={"operation":"apply","index":index,
            "generation":draft["generation"],"section":item["section"],"sentence":"비고는 선택 사항이다."})
        assert response.is_success
        draft=response.json()
        assert draft["items"][index]["verified"] == (not item["runtime"])
    assert client.get(base+"/revisions/1/export?format=handoff").status_code==409
