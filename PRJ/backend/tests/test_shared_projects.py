import json
import pytest
from psycopg.types.json import Jsonb
from app.db import connect
from app.shared_api import public_title
from app.worker import process
from test_accounts import auth_server, create
from test_assignments import auth
from test_business_planning import job, setup_business
from test_source_planning import repos
from test_studio import approve, bundle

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
    assert set(detail) == fields | {"source_id", "revisions", "draft", "confirmed"}
    assert [set(r) for r in detail["revisions"]] == [{"version", "created_at"}]
    assert set(revision) == {"version", "created_at", "snapshot"}
    for snapshot in (detail["draft"], detail["confirmed"], revision["snapshot"]):
        assert set(snapshot) == {"prd", "requirements", "features", "flow", "screens", "design_profile"}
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
    assert server.get(path).status_code == 404
    assert server.get(f"/api/projects/{pid}").status_code == 200
