import json
from uuid import uuid4
import pytest
from psycopg.types.json import Jsonb
from app.db import connect
from app.shared_api import public_title
from app.worker import process
from test_accounts import auth_server, create
from test_assignments import auth
from test_business_planning import job, setup_business
from test_source_planning import queue, register, repos, source_body
from test_business_planning import process_analysis, publish
from test_studio import approve, bundle, generated, make_project

pytestmark = pytest.mark.usefixtures("legacy_business_prompts")

def confirmed(client, repos):
    pid, source, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    with connect() as c:
        c.execute("UPDATE studio_proposals SET summary='LEAK-REVISION' WHERE id=%s", (proposal["id"],))
    assert approve(client, pid, proposal).status_code == 200
    return pid, source

def test_shared_responses_never_include_conversation(client, repos):
    pid, source = confirmed(client, repos)
    draft = job(client, pid, "revise", "문구 수정")["proposal"]
    with connect() as c:
        c.execute("UPDATE studio_projects SET idea='LEAK-IDEA',title='LEAK-IDEA',conversation_brief=%s WHERE id=%s", (Jsonb({"x": "LEAK-BRIEF"}), pid))
        c.execute("UPDATE studio_proposals SET summary='LEAK-PROPOSAL' WHERE id=%s", (draft["id"],))
        c.execute("UPDATE studio_jobs SET request='LEAK-REQUEST',answers=%s,partial=%s,questions=%s,error='LEAK-ERROR' WHERE project_id=%s", (Jsonb({"x": "LEAK-ANSWER"}), Jsonb({"x": "LEAK-PARTIAL"}), Jsonb([{"title": "LEAK-QUESTION"}]), pid))
        c.execute("INSERT INTO studio_messages(project_id,role,content) VALUES (%s,'user','LEAK-MESSAGE')", (pid,))
    client.put(f"/api/sources/{source}/assignments/user1")
    viewer = auth("user1")
    assert [row["id"] for row in client.get("/api/shared/sources", headers=viewer).json()] == [source]
    responses = [client.get(path, headers=viewer) for path in (
        f"/api/shared/sources/{source}/projects", f"/api/shared/projects/{pid}",
        f"/api/shared/projects/{pid}/revisions/1")]
    assert all(r.status_code == 200 for r in responses)
    assert "LEAK-" not in json.dumps([r.json() for r in responses], ensure_ascii=False)
    listed, detail, revision = [r.json() for r in responses]
    fields = {"id", "title", "author_name", "mine", "status", "current_version", "updated_at"}
    assert set(listed[0]) == fields and listed[0]["status"] == "draft"
    assert set(detail) == fields | {"source_id", "assigned", "revisions", "draft", "confirmed", "ui_runtime"}
    assert [set(r) for r in detail["revisions"]] == [{"version", "created_at"}]
    assert set(revision) == {"version", "created_at", "snapshot"}
    for snapshot in (detail["draft"], detail["confirmed"], revision["snapshot"]):
        assert set(snapshot) == {"prd", "requirements", "features", "flow", "screens", "design_profile", "planning"}
        assert all(not policy["evidence"] for policy in snapshot["planning"]["policies"])
        assert snapshot["design_profile"]["evidence"] == []
    assert client.get(f"/api/shared/projects/{pid}/revisions/0", headers=viewer).status_code == 404
    author = bundle(client, pid)
    assert author["project"]["idea"] == "LEAK-IDEA" and author["messages"][-1]["content"] == "LEAK-MESSAGE"
    for method, suffix, body in [
        ("GET", "", None), ("PATCH", "", {"title": "변경"}),
        ("POST", f"/proposals/{draft['id']}/approve", {"expected_version": 1}),
        ("GET", "/revisions/1/export", None), ("POST", "/reviews", {"version": 1}),
    ]:
        assert client.request(method, f"/api/projects/{pid}{suffix}", json=body, headers=viewer).status_code == 404

@pytest.mark.parametrize("project,snapshot,expected", [
    ({"title": "첫 설명", "idea": "  첫 설명\n상세"}, None, "제목 미정"),
    ({"title": "첫 설명", "idea": "첫 설명\n상세"}, {"prd": {"title": "기획 제목"}}, "기획 제목"),
    ({"title": " 첫 설명 ", "idea": "첫 설명"}, None, "제목 미정"),
    ({"title": "직접 바꾼 제목", "idea": "첫 설명"}, None, "직접 바꾼 제목"),
])
def test_public_title(project, snapshot, expected):
    assert public_title(project, snapshot) == expected

def test_assignment_controls_access(client, repos):
    pid, source, _, _ = setup_business(client, repos)
    paths = [f"/api/shared/sources/{source}/projects", f"/api/shared/projects/{pid}"]
    assert [client.get(path).status_code for path in paths] == [404, 404]  # owner is not implicitly assigned
    client.put(f"/api/sources/{source}/assignments/user1")
    row = client.get(paths[0], headers=auth("user1")).json()[0]
    assert (row["title"], row["status"]) == ("제목 미정", "preparing")
    with connect() as c:
        c.execute("UPDATE studio_sources SET publication_id=NULL WHERE id=%s", (source,))
    assert [client.get(path, headers=auth("user1")).status_code for path in paths] == [404, 404]
    sourceless = client.post("/api/projects", json={"idea": "업무 없는 기획"}).json()["id"]
    assert client.get(f"/api/shared/projects/{sourceless}").status_code == 404

def test_assignment_is_per_source_and_missing_resources_share_one_404(client, repos):
    pid_a, source_a = confirmed(client, repos)
    source_b = register(client, "beta")
    snapshot = queue(client, source_b)
    process_analysis(snapshot["id"])
    publication, _ = publish(client, source_b, snapshot["id"])
    pid_b = client.post("/api/projects", json=source_body(
        source_b, snapshot, start_mode="conversation", source_publication_id=publication["id"],
        idea="다른 업무의 기획입니다.")).json()["id"]
    process(bundle(client, pid_b)["job"]["id"])
    assert approve(client, pid_b, job(client, pid_b, "generate")["proposal"]).status_code == 200
    sourceless = client.post("/api/projects", json={"idea": "업무 없는 기획"}).json()["id"]
    client.put(f"/api/sources/{source_a}/assignments/user1")
    viewer = auth("user1")
    assert [row["id"] for row in client.get("/api/shared/sources", headers=viewer).json()] == [source_a]
    assert client.get(f"/api/shared/projects/{pid_a}/revisions/1", headers=viewer).status_code == 200
    missing = client.get(f"/api/shared/projects/{uuid4()}", headers=viewer)
    assert missing.status_code == 404
    for path in (
        f"/api/shared/sources/{source_b}/projects", f"/api/shared/projects/{pid_b}",
        f"/api/shared/projects/{pid_b}/revisions/1", f"/api/shared/projects/{sourceless}",
    ):
        response = client.get(path, headers=viewer)
        assert (response.status_code, response.json()) == (404, missing.json()), path

def test_roles_author_fallback_and_revocation(client, repos, request):
    pid, source = confirmed(client, repos)
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    people = [create(server, name, role).json() for name, role in (("worker", "USER1"), ("second", "USER2"), ("dev", "DEVELOPER"))]
    for account_id in ["demo-user", *(p["id"] for p in people)]:
        assert server.put(f"/api/sources/{source}/assignments/{account_id}").status_code == 200
    path = f"/api/shared/projects/{pid}"
    assert server.get(path).status_code == 403
    for name in ("worker", "second", "dev"):
        login(name, "new-password!")
        assert server.get(path).json()["author_name"] == "알 수 없음"
    with connect() as c:
        c.execute("UPDATE studio_projects SET owner_id=%s WHERE id=%s", (people[2]["id"], pid))
    own = server.get(path).json()
    assert own["mine"] and own["author_name"] == "업무 담당자"
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": False})
    login("dev", "new-password!")
    assert server.get(path).status_code == 403
    assert server.get("/api/shared/unknown").status_code == 404
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": True})
    server.delete(f"/api/sources/{source}/assignments/{people[2]['id']}")
    login("dev", "new-password!")
    assert server.get(path).json()["assigned"] is False
    assert server.get(f"/api/projects/{pid}").status_code == 200

GENERATED = "ZQXGEN 주문 승인 개선"

def generated_project(client, repos):
    pid, source, _, body = setup_business(client, repos)
    pid = client.post("/api/projects", json={**body, "id": str(uuid4()), "idea": GENERATED + "\n상세 설명"}).json()["id"]
    process(bundle(client, pid)["job"]["id"])
    proposal = job(client, pid, "generate")["proposal"]
    assert approve(client, pid, proposal).status_code == 200
    client.put(f"/api/sources/{source}/assignments/user1")
    return pid

def titles(client, pid, source_id, version):
    viewer = auth("user1")
    listed = client.get(f"/api/shared/sources/{source_id}/projects", headers=viewer).json()
    detail = client.get(f"/api/shared/projects/{pid}", headers=viewer).json()
    revision = client.get(f"/api/shared/projects/{pid}/revisions/{version}", headers=viewer).json()
    return [r["title"] for r in listed if r["id"] == pid][0], detail, revision

def propose(client, pid, snapshot, base):
    result = client.post(f"/api/projects/{pid}/proposals", json={"base_version": base, "snapshot": snapshot, "summary": "복원"})
    assert result.status_code == 201, result.text
    return result.json()

def test_generated_title_is_masked_in_every_snapshot(client, repos):
    pid = generated_project(client, repos)
    source = bundle(client, pid)["project"]["source_id"]
    zero = client.get(f"/api/projects/{pid}/revisions/0").json()["snapshot"]
    assert zero["prd"]["title"] == GENERATED
    propose(client, pid, zero, 1)  # restore revision 0 as a pending draft
    title, detail, revision = titles(client, pid, source, 1)
    assert detail["draft"]["prd"]["title"] == "제목 미정" and detail["title"] == title == "제목 미정"
    assert revision["snapshot"]["prd"]["title"] != GENERATED
    for body in (title, detail["title"], detail["draft"]["prd"]["title"], detail["confirmed"]["prd"]["title"], revision["snapshot"]["prd"]["title"]):
        assert GENERATED not in body

def test_stored_revision_title_masked_and_author_unchanged(client, repos):
    pid = generated_project(client, repos)
    source = bundle(client, pid)["project"]["source_id"]
    assert client.get(f"/api/projects/{pid}/revisions/1").json()["snapshot"]["prd"]["title"] == GENERATED
    title, detail, revision = titles(client, pid, source, 1)
    assert detail["confirmed"]["prd"]["title"] == revision["snapshot"]["prd"]["title"] == title == "제목 미정"
    assert client.get(f"/api/projects/{pid}/revisions/1").json()["snapshot"]["prd"]["title"] == GENERATED
    # a renamed project keeps its own title while the matching snapshot title stays masked
    assert client.patch(f"/api/projects/{pid}", json={"title": "직접 바꾼 제목"}).status_code == 200
    title, detail, revision = titles(client, pid, source, 1)
    assert title == detail["title"] == "직접 바꾼 제목"
    assert detail["confirmed"]["prd"]["title"] == revision["snapshot"]["prd"]["title"] == "제목 미정"

def test_list_sources_exposes_only_id_and_name(client, repos):
    _, source, _, _ = setup_business(client, repos)
    client.put(f"/api/sources/{source}/assignments/user1")
    assert [set(r) for r in client.get("/api/shared/sources", headers=auth("user1")).json()] == [{"id", "name"}]


def test_unassigned_developer_reviews_and_publishes_confirmed_plan(client, repos, request):
    pid, source = confirmed(client, repos)
    actions = client.get(f"/api/projects/{pid}/revisions/1").json()["screen_actions"]
    path = f"/api/shared/projects/{pid}/revisions/1/handoff"
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    create(server, "handoffdev", "DEVELOPER").raise_for_status()
    planner = create(server, "handoffplanner", "USER1").json()
    assert server.put(f"/api/sources/{source}/assignments/{planner['id']}").status_code == 200
    roles_path = path.replace("/handoff", "/role-review")
    login("handoffplanner", "new-password!")
    assert server.get(path + "/export").status_code == 403
    assert server.get(roles_path).status_code == server.post(path, json={}).status_code == 403
    login("handoffdev", "new-password!")
    assert not server.get(path).json()["ready"] and server.get(path).json()["screen_actions"] == actions
    assert server.get(path + "/export").status_code == 409
    # Isolate assignment and permission checks from the separately tested review generator.
    with connect() as c:
        c.execute("INSERT INTO studio_handoff_reviews(project_id,version,questions,specification) "
                  "VALUES (%s,1,'{}',%s)", (pid, "# 개발명세서 v1"))
    assert not server.get(path).json()["ready"]
    assert server.get(path + "/export").status_code == 409
    from app.role_reviews import process_review
    assert server.get(roles_path).json() is None
    assert server.post(path.replace("/1/", "/0/"), json={}).status_code == 404
    single = server.post(path + "?role=qa", json={})
    single.raise_for_status()
    process_review(single.json()["report_id"])
    report = server.get(roles_path).json()
    assert report["review_progress"] == {"stage": "roles_remaining", "completed": 1, "failed": 0}
    assert [agent["role"] for agent in report["agents"]] == ["qa"]
    assert report["agents"][0]["result"]
    assert set(report["agents"][0]) == {"role", "status", "error", "result"}
    begin = server.post(path, json={})
    assert begin.status_code == 200, begin.text
    process_review(begin.json()["report_id"])
    draft = server.get(path).json()
    assert draft["status"] == "draft"
    for index,item in enumerate(draft["items"]):
        for operation in ("apply","verify"):
            response = server.post(path + "/decision", json={"operation":operation, "index":index,
                "generation":draft["generation"],"section":item["section"],"sentence":item["sentence"],"evidence":"대상별 확인 결과"})
            assert response.status_code == 200, response.text
            draft = response.json()
    assert server.post(path + "/decision",json={"operation":"publish","generation":draft["generation"]}).json()["ready"]
    assert server.get(roles_path).json()["review_progress"]["stage"] == "published"
    assert "# 개발명세서 v1" in server.get(path + "/export").text
    assert server.post(path + "/decision", json={"operation": "keep_policy", "generation": 0}).status_code == 403

def test_developer_can_read_all_confirmed_plans_without_assignment(client, repos, request):
    pid, source = confirmed(client, repos)
    job(client, pid, "revise", "미확정 변경")
    legacy, result = generated(client)
    assert approve(client, legacy, result["proposal"]).status_code == 200
    pending, _ = make_project(client)

    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    create(server, "readerdev", "DEVELOPER")
    create(server, "planner", "USER1")
    listing = "/api/shared/projects"
    assert server.get(listing).status_code == 403
    login("planner", "new-password!")
    assert server.get(listing).status_code == 403
    assert server.get(f"{listing}/{pid}").status_code == 404

    login("readerdev", "new-password!")
    rows = server.get(listing).json()
    assert {r["id"] for r in rows} == {pid, legacy}
    assert all(r["status"] == "confirmed" for r in rows)
    for project in (pid, legacy):
        detail = server.get(f"{listing}/{project}").json()
        assert detail["confirmed"] and detail["draft"] is None and not detail["assigned"]
        assert server.get(f"{listing}/{project}/revisions/1").json()["snapshot"] == detail["confirmed"]
        assert server.get(f"{listing}/{project}/revisions/0").status_code == 404
    assert server.get(f"{listing}/{pending}").status_code == 404
    assert server.get(f"/api/projects/{pid}").status_code == 404
    assert server.get(f"/api/shared/sources/{source}/projects").status_code == 404
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": False}).raise_for_status()
    login("readerdev", "new-password!")
    assert server.get(listing).status_code == server.get(f"{listing}/{pid}").status_code == 403


def test_shared_review_progress_and_retry_preserve_completed_roles(client, repos, request, monkeypatch):
    from app import developer_spec, role_reviews
    from app.generation import ModelError

    pid, _ = confirmed(client, repos)
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    create(server, "progressdev", "DEVELOPER").raise_for_status()
    login("progressdev", "new-password!")
    base = f"/api/shared/projects/{pid}/revisions/1"

    def listing():
        rows = server.get("/api/shared/projects").json()
        return next(row["review_progress"] for row in rows if row["id"] == pid)

    def progress(stage, completed, failed):
        expected = {"stage": stage, "completed": completed, "failed": failed}
        assert listing() == expected
        report = server.get(base + "/role-review").json()
        assert report["review_progress"] == expected
        return report

    assert listing() == {"stage": "not_started", "completed": 0, "failed": 0}
    report_id = server.post(base + "/handoff", json={}).json()["report_id"]
    progress("queued", 0, 0)
    amendments = developer_spec.amendments
    stages = []

    def observe_amendments(report, findings=None):
        stages.append(listing())
        return amendments(report, findings)

    monkeypatch.setattr(developer_spec, "amendments", observe_amendments)
    original = role_reviews.run_agent

    def fail_two(role, report):
        if role in {"ux", "qa"}:
            raise ModelError(role_reviews.MODEL_MISMATCH)
        return original(role, report)

    with monkeypatch.context() as patch:
        patch.setattr(role_reviews, "run_agent", fail_two)
        role_reviews.process_review(report_id)
    partial = progress("retry_needed", 3, 2)
    assert all(a["error"] == "검토를 맡은 워커의 AI 설정이 달라 시작하지 못했습니다."
               for a in partial["agents"] if a["role"] in {"ux", "qa"})
    with connect() as c:
        saved = role_reviews.read_report(c, report_id)["agents"]
    for role in ("ux", "qa"):
        server.post(base + "/handoff?role=" + role, json={}).raise_for_status()
        role_reviews.process_review(report_id)
    progress("awaiting_publication", 5, 0)
    assert stages == [
        {"stage": "drafting", "completed": 0, "failed": 0},
        {"stage": "refining", "completed": 5, "failed": 0},
    ]
    with connect() as c:
        final = role_reviews.read_report(c, report_id)["agents"]
    assert [a for a in saved if a["status"] == "completed"] == [
        a for a in final if a["role"] not in {"ux", "qa"}]
    assert all(len(a["attempts"]) == 2 for a in final if a["role"] in {"ux", "qa"})
