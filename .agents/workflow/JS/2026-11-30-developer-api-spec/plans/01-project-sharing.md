# 역할·배정·기획 공유 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** ADMIN이 배정한 USER/DEVELOPER가 같은 프로젝트의 모든 기획을 대화 노출 없이 읽게 한다.

**Architecture:** 기존 배정 테이블을 재사용하고, 별도 `/api/shared` 라우터에서 허용한 필드만 응답한다. 화면도 작성 화면과 분리하고 기존 문서 컴포넌트를 읽기 모드로 재사용한다.

**Tech Stack:** Python 3.12, FastAPI, psycopg, PostgreSQL 17, React 19, TypeScript, Playwright

**Spec:** [design.md](../design.md). 계획과 설계를 함께 읽는다. [실행 순서와 공통 명령](README.md)도 적용한다.

## Global Constraints

- 기존 `/api/projects`는 작성자 전용으로 유지한다. `Snapshot`과 기존 작성자 API 응답은 바꾸지 않는다.
- 인증 실패 401, 권한 부족 403, 없거나 배정되지 않은 리소스는 동일한 404, 상태 충돌 409.
- mock 인증은 역할·권한 검사를 생략하고 배정만 검사한다. 역할 검사는 `auth_server` fixture로 테스트한다.
- 서비스 DB·live 모델·실제 배포를 사용하지 않는다. 비밀값과 비공개 코드를 fixture에 넣지 않는다.
- 공유 산출물은 `prd, requirements, features, flow, screens, design_profile`뿐이며 `design_profile.evidence`는 `[]`다.
- 공유 API는 `idea`, `conversation_brief`, 메시지, job, proposal/revision의 `summary`를 응답하지 않는다.
- DEVELOPER의 기본 권한은 `plans.read`뿐이다. ADMINISTRATOR는 배정돼 있어도 공유 조회가 403이다.


## Review Focus

1. 제목 앞뒤에 공백이 있거나 설명이 여러 줄인 경우: 자동 제목을 구분하고 노출하지 않는다 (Task 3).
2. 작성자 계정이 없는 경우: 목록은 실패하지 않고 "알 수 없음"을 표시한다 (Task 3).
3. DEVELOPER로 역할이 바뀐 기존 작성자: 본인 기획을 공유 목록에서 읽을 수 있다 (Task 3).
4. 확인본을 보는 중 배정이 해제된 경우: 다른 탭에 저장한 내용까지 화면에서 지운다 (Task 4).
5. 다른 기획으로 이동한 뒤 이전 응답이 도착한 경우: 새 화면을 덮어쓰지 않는다 (Task 4).


---

## File Structure

- `backend/migrations/009_developer_role.sql`, `accounts.py`, `manage.py`: 역할과 기본 권한
- `source_api.py`: 프로젝트 배정 권한과 배정 가능 목록
- `shared_api.py`(신규): 공유 접근 검사, 공개 필드 변환, 읽기 API
- `SharedProjects.tsx`, `SharedProject.tsx`, `useSharedResource.ts`(신규): 목록, 읽기 화면, 접근 재확인

경로는 별도 표시가 없으면 `PRJ/` 기준이다.

### Task 1: DEVELOPER 역할

**Files:**
- Create: `PRJ/backend/migrations/009_developer_role.sql`
- Modify: `PRJ/backend/app/accounts.py`, `PRJ/backend/app/manage.py`, `PRJ/frontend/src/accounts/types.ts`, `PRJ/frontend/src/UserManagement.tsx`, `PRJ/frontend/tests/app-drafts.spec.ts`, `PRJ/frontend/tests/supabase-accounts.spec.ts`, `PRJ/README.md`, `PRJ/docs/spec/README.md`, `PRJ/docs/spec/openapi.json`
- Test: `PRJ/backend/tests/test_accounts.py`, `PRJ/backend/tests/test_seed_accounts.py`

**Interfaces:**
- Produces: `Role`에 `DEVELOPER`; `default_permission(role: str, permission: str) -> bool`; 테스트 계정 `developer1`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_developer_defaults`, 기존 seed 테스트의 기대값 변경

```python
# test_accounts.py
def test_developer_defaults(auth_server):
    client, login, _, _ = auth_server
    login()
    assert create(client, "dev", "DEVELOPER").status_code == 201
    policy = client.get("/api/roles").json()["DEVELOPER"]
    assert [name for name, enabled in policy.items() if enabled] == ["plans.read"]
    login("dev", "new-password!")
    assert client.get("/api/projects").status_code == 200
    assert client.post("/api/projects", json={"idea": "새 업무"}).status_code == 403

# test_seed_accounts.py: 첫 seed의 기대값
assert [(a["loginId"], a["role"]) for a in first] == [
    ("admin", "ADMINISTRATOR"), ("user1", "USER1"),
    ("user2", "USER2"), ("developer1", "DEVELOPER"),
]
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_accounts.py tests/test_seed_accounts.py`
Expected: FAIL — `DEVELOPER`가 허용된 역할이 아니어서 계정 생성이 422

- [ ] **Step 3: 구현한다**

- 009에서 `studio_accounts_role_check`와 `studio_role_permissions_role_check`를 네 역할로 교체한다. 기존 행은 수정하지 않는다.
- `default_permission`: ADMINISTRATOR는 모두 `True`, DEVELOPER는 `plans.read`만 `True`, USER1/USER2는 기존처럼 `plans.*`만 `True`. `seed_policy`에서 쓴다. 기존 정책 행은 덮어쓰지 않는다.
- `seed_test_accounts`의 조회 목록과 `expected`에 `developer1`을 추가한다.
- 화면의 역할 순서는 `USER1, USER2, DEVELOPER, ADMINISTRATOR`다. 설명은 "배정된 프로젝트의 기획과 API 명세를 조회합니다."다. 위 두 spec fixture에도 DEVELOPER 정책을 추가한다. `OPENAPI`를 실행하고 테스트 계정 문서를 갱신한다.
- 빈 DB와 008까지 적용한 DB에 각각 009를 적용해 본다. 후자에서는 기존 계정 역할과 변경된 정책 값이 그대로인지 `test_009_preserves_accounts_and_policies`로 확인한다. 별도 임시 DB는 `test_transfer.py`의 `target` fixture처럼 만들고 삭제한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_accounts.py tests/test_seed_accounts.py`
Expected: 모든 테스트 PASS. 이어서 `CONTRACT`와 `BUILD`도 종료 코드 0

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/frontend/src PRJ/frontend/tests PRJ/README.md PRJ/docs/spec
git commit -m "feat: add developer role" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2: ADMIN 프로젝트 배정

**Files:**
- Modify: `PRJ/backend/app/accounts.py`, `PRJ/backend/app/source_api.py`, `PRJ/frontend/src/types.ts`, `PRJ/frontend/src/AssignmentSettings.tsx`, `PRJ/frontend/src/UserManagement.tsx`, `PRJ/docs/spec/README.md`, `PRJ/docs/spec/openapi.json`, `PRJ/rules/frontend.md`
- Test: `PRJ/backend/tests/test_assignments.py`, `PRJ/frontend/tests/users.spec.ts`

**Interfaces:**
- Consumes: Task 1의 역할
- Produces: `is_administrator(c, account_id: str) -> bool`; `assignable_source(c, source_id: UUID, actor: str, *, lock: bool = False) -> dict`; `GET /api/sources/assignable -> [{id, name, description, published_at}]`; TS `AssignableSource`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_admin_assigns_any_published_source_without_repository_access`

```python
from test_accounts import auth_server, create

def test_admin_assigns_any_published_source_without_repository_access(client, repos, request):
    _, source, snapshot, _ = setup_business(client, repos)
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    worker = create(server).json()
    path = f"/api/sources/{source}"
    rows = server.get("/api/sources/assignable").json()
    assert [(row["id"], set(row)) for row in rows] == [
        (source, {"id", "name", "description", "published_at"})]
    assert server.put(f"{path}/assignments/{worker['id']}").status_code == 200
    assert [r["account_id"] for r in server.get(f"{path}/assignments").json()] == [worker["id"]]
    assert server.get(f"{path}/snapshots/{snapshot['id']}").status_code == 404
    assert server.put("/api/roles/USER1/sources.assign", json={"enabled": True}).status_code == 200
    login("worker", "new-password!")
    assert server.get("/api/sources/assignable").json() == []
    assert server.put(f"{path}/assignments/{worker['id']}").status_code == 404
    login()
    with connect() as c:
        c.execute("UPDATE studio_sources SET publication_id=NULL WHERE id=%s", (source,))
    assert server.get("/api/sources/assignable").json() == []
    assert server.get(f"{path}/assignments").status_code == 404
    server.put("/api/roles/USER1/sources.assign", json={"enabled": False})
    login("worker", "new-password!")
    assert server.get("/api/sources/assignable").status_code == 403
```

`connect`도 import한다. `users.spec.ts`에는 `소유자의 실제 배정 상태를 표시하고 변경한다`를 추가한다. admin의 계정 상세에서 자기 업무가 처음에는 **체크되지 않고 활성화**돼 있어야 한다. 체크한 뒤 새로고침해도 유지되고, 해제할 수 있어야 한다.

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_assignments.py`
Expected: FAIL — `/api/sources/assignable`이 404

- [ ] **Step 3: 구현한다**

- `assignable_source`는 본인 업무면 기존 동작(미게시 업무의 조회·해제 포함)을 유지한다. 본인 업무가 아니면 Supabase 모드의 ADMINISTRATOR이고 게시된 업무일 때만 반환하고, 아니면 404다. 배정 GET/PUT/DELETE 세 곳만 이 함수를 쓴다.
- `GET /api/sources/assignable`은 ADMIN에게 게시된 모든 업무를, 나머지에게는 본인의 게시 업무만 반환한다. `request_permission`에서 이 경로는 `sources.assign`을 요구한다.
- AssignmentSettings와 UserManagement는 새 API를 쓴다. UserManagement의 체크 상태는 `!!assignments[s.id]`, 비활성 조건은 `busy`만 쓴다. `can_manage` 필터도 제거한다. "본인이 게시한 업무" 안내를 "배정할 수 있는 게시된 업무"로 바꾼다. SourceSettings의 배정 화면은 바꾸지 않는다. `OPENAPI`를 실행한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_assignments.py`
Expected: PASS. 이어서 `E2E tests/users.spec.ts tests/source-assignments.spec.ts`와 `CONTRACT` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/frontend PRJ/docs/spec PRJ/rules/frontend.md
git commit -m "feat: let administrators assign published projects" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 3: 대화를 제외한 공유 조회 API

**Files:**
- Create: `PRJ/backend/app/shared_api.py`, `PRJ/backend/tests/test_shared_projects.py`
- Modify: `PRJ/backend/app/main.py`, `PRJ/backend/app/accounts.py`, `PRJ/AGENTS.md`, `PRJ/docs/spec/README.md`, `PRJ/docs/spec/openapi.json`, `PRJ/docs/contract-decisions.md`, `PRJ/rules/backend.md`

**Interfaces:**
- Consumes: 기존 배정 테이블, `is_administrator`
- Produces:
  - `shared_source(c, source_id: UUID, viewer: str, *, lock: bool = False) -> dict`
  - `shared_project(c, project_id: UUID, viewer: str, *, lock: bool = False) -> dict`. 잠금 순서는 기획 → 업무
  - `public_snapshot(snapshot: dict) -> dict`; `public_title(project: dict, snapshot: dict | None) -> str`
  - `GET /api/shared/sources -> [{id, name}]`: 배정된 게시 업무만. 화면의 프로젝트 선택에 필요해 계획에서 추가한 API
  - 설계에 있는 공유 GET API 3개

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_shared_projects.py`

```python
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
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_shared_projects.py`
Expected: FAIL — `app.shared_api`가 없음

- [ ] **Step 3: 구현한다**

- `shared_source`는 Supabase 모드에서 ADMINISTRATOR를 403으로 막은 뒤, 게시 여부와 실제 배정 행을 검사한다. `shared_project`는 ADMIN 403을 먼저 확인하고, 없는 기획·업무 없는 기획·미배정은 같은 404 문구로 응답한다.
- 공개 응답은 허용된 필드로 직접 만든다. `SELECT *` 행을 응답하지 않는다. `public_title`은 양쪽에 `strip()`을 적용한 뒤 `idea.split("\n")[0][:55]`와 비교한다. 기준 산출물은 pending 초안, 없으면 최신 확인본(버전 1 이상)이다.
- 상세 조회는 첫 쿼리 전에 `REPEATABLE READ READ ONLY`를 설정한다. 목록은 `updated_at DESC` 순이다.
- `request_permission`은 `/api/shared`와 그 하위 모든 메서드에 `plans.read`를 요구한다. 라우터를 `main.py`에 등록하고 `OPENAPI`를 실행한다.
- `PRJ/AGENTS.md`와 계약 문서에 "배정된 USER/DEVELOPER는 공유 API로만 읽는다. 쓰기와 작성자 API는 소유자 전용이다"를 추가한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_shared_projects.py`
Expected: 모든 테스트 PASS. 이어서 `PYTEST tests/test_assignments.py tests/test_accounts.py`와 `CONTRACT` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/AGENTS.md PRJ/docs PRJ/rules/backend.md
git commit -m "feat: share assigned plans without conversations" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4: 공유 목록과 읽기 전용 화면

**Files:**
- Create: `PRJ/frontend/src/useSharedResource.ts`, `SharedProjects.tsx`, `SharedProject.tsx`(모두 `PRJ/frontend/src/`), `PRJ/frontend/tests/shared-projects.spec.ts`
- Modify: `PRJ/frontend/src/App.tsx`, `BusinessHome.tsx`, `Documents.tsx`, `Wireframes.tsx`, `UserManagement.tsx`, `types.ts`, `hplan.css`(모두 `PRJ/frontend/src/`), `PRJ/scripts/e2e.sh`, `PRJ/rules/project.md`, `PRJ/rules/frontend.md`, `PRJ/README.md`

**Interfaces:**
- Consumes: Task 3의 API 4개
- Produces: `useSharedResource<T>(path: string | null, intervalMs?: number): { data: T | null; error: ApiError | Error | null; refresh: () => void }`; `SharedProject({ projectId, identity, onHome, onError })`; TS `SharedSummary`, `SharedDetail`, `SharedRevision`, `PublicSnapshot`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `shared-projects.spec.ts`

```ts
import { expect, test, headers, loginHeaders } from "./server-fixture";
import { begin, confirm, draft, login } from "./business-helpers";
import type { Browser, Page } from "@playwright/test";

async function shared(page: Page, browser: Browser) {
  await login(page);
  const id = await begin(page);
  await draft(page);
  await confirm(page);
  const source = (await (await page.request.get(`/api/projects/${id}`, { headers })).json()).project.source_id;
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const dev = accounts.find((a: { loginId: string }) => a.loginId === "developer1").id;
  const assignment = `/api/sources/${source}/assignments/${dev}`;
  expect((await page.request.put(assignment, { headers })).ok()).toBe(true);
  const reader = await (await browser.newContext()).newPage();
  await login(reader, "/", "developer1");
  return { id, source, assignment, reader };
}

test("개발자는 확인본을 읽고 배정 해제 후 내용을 볼 수 없다", async ({ page, browser }) => {
  const { id, assignment, reader } = await shared(page, browser);
  const authorCalls: string[] = [];
  reader.on("request", (r) => { if (r.url().includes(`/api/projects/${id}`)) authorCalls.push(r.url()); });
  await expect(reader.getByRole("region", { name: "업무 선택" })).toHaveCount(0);
  await reader.getByRole("region", { name: "프로젝트 기획" }).getByRole("button", { name: /확인본 v1/ }).click();
  await expect(reader).toHaveURL(new RegExp(`shared=${id}`));
  await expect(reader.getByText("읽기 전용", { exact: true })).toBeVisible();
  for (const tab of ["기획 내용", "기능 상세", "업무 흐름", "화면 시안"]) {
    await reader.getByRole("tab", { name: tab }).click();
    await expect(reader.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true");
    await expect(reader.getByRole("button", { name: /수정|편집|내보내기|확인본 저장|업무 대화/ })).toHaveCount(0);
  }
  await reader.reload();
  await expect(reader.getByRole("tab", { name: "화면 시안" })).toHaveAttribute("aria-selected", "true");
  expect(authorCalls).toEqual([]);
  expect((await page.request.delete(assignment, { headers })).ok()).toBe(true);
  await reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(reader.getByText("이 기획을 더 이상 볼 수 없습니다.")).toBeVisible();
  await expect(reader.getByRole("tab")).toHaveCount(0);
});

test("기획을 바꾼 뒤 늦게 온 응답은 표시하지 않는다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await (await reader.request.get(`/api/shared/projects/${id}`, { headers: await loginHeaders(reader.request, "developer1") })).json();
  const other = "00000000-0000-4000-8000-000000000001";
  let release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  await reader.route(`**/api/shared/projects/${id}`, async (route) => {
    await wait;
    await route.fulfill({ json: { ...body, title: "이전 기획" } }).catch(() => {});
  });
  await reader.route(`**/api/shared/projects/${other}`, (route) => route.fulfill({ json: { ...body, id: other, title: "현재 기획" } }));
  await reader.goto(`/?shared=${id}`);
  await reader.evaluate((next) => { history.pushState({}, "", `/?shared=${next}`); dispatchEvent(new PopStateEvent("popstate")); }, other);
  await expect(reader.getByRole("heading", { name: "현재 기획" })).toBeVisible();
  release();
  await reader.waitForTimeout(300);
  await expect(reader.getByText("이전 기획")).toHaveCount(0);
});

test("USER는 본인 기획은 작성 화면에서, 동료의 초안은 읽기 화면에서 연다", async ({ page, browser }) => {
  const { id, source } = await shared(page, browser);
  const base = { title: "동료 기획", author_name: "동료", current_version: 0, updated_at: new Date().toISOString() };
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const user = accounts.find((a: { loginId: string }) => a.loginId === "user1").id;
  await page.request.put(`/api/sources/${source}/assignments/${user}`, { headers });
  const userPage = await (await browser.newContext()).newPage();
  await userPage.route("**/api/shared/sources/*/projects", (route) => route.fulfill({ json: [
    { ...base, id, mine: false, status: "draft" },
    { ...base, id: crypto.randomUUID(), title: "제목 미정", mine: false, status: "preparing" },
    { ...base, id: "00000000-0000-4000-8000-000000000002", title: "내 기획", mine: true, status: "confirmed", current_version: 1 },
  ] }));
  await login(userPage, "/", "user1");
  const list = userPage.getByRole("region", { name: "프로젝트 기획" });
  await expect(userPage.getByRole("region", { name: "업무 선택" })).toBeVisible();
  await expect(list.getByRole("button", { name: /제목 미정.*초안 준비 중/ })).toBeDisabled();
  await list.getByRole("button", { name: /동료 기획.*작성 중/ }).click();
  await expect(userPage).toHaveURL(new RegExp(`shared=${id}`));
  await userPage.goBack();
  await list.getByRole("button", { name: /내 기획.*확인본 v1/ }).click();
  await expect(userPage).toHaveURL(/project=00000000-0000-4000-8000-000000000002/);
});
```

파일에는 `초안과 확인본을 바꿔 본다`도 추가한다. 상세 응답을 `draft`와 `confirmed`의 `prd.title`이 다르게 바꾼다. 처음에는 확인본 제목이 보이고, "보기"에서 "작성 중"을 고르면 초안 제목과 `version=draft`가 표시돼야 한다. `confirmed: null`이면 초안이 바로 열려야 한다.

- [ ] **Step 2: 실패를 확인한다**

Run: `E2E tests/shared-projects.spec.ts`
Expected: FAIL — `프로젝트 기획` 영역이 없음

- [ ] **Step 3: 구현한다**

- URL은 `/?shared=<id>&version=<n|draft>&tab=<prd|features|flow|wireframes>`다. App에 `sharedId` 상태를 추가하고 새로고침, `popstate`, `plans.read` 검사에 연결한다. `shared`가 있으면 `project`를 읽지 않는다.
- `useSharedResource`는 기본 30초마다, 그리고 창이 활성화될 때 다시 조회한다. 경로가 바뀌면 이전 요청을 취소하고 데이터를 바로 비운다. 401/403/404면 데이터를 비운다. 다른 오류에는 현재 경로의 데이터만 유지한다. 401은 `onError`에도 전달한다.
- SharedProject는 과거 버전을 보는 중에도 상세 API로 접근을 확인한다. 상세나 버전 API 중 하나라도 거부되면 내용을 모두 지우고 "이 기획을 더 이상 볼 수 없습니다."를 표시한다. 브라우저 저장소에는 산출물을 저장하지 않는다.
- 목록은 배정된 업무만 선택지로 쓰고 ADMINISTRATOR에게는 표시하지 않는다. 상태 표시는 `confirmed` → `확인본 v{n}`, `draft` → `작성 중`, `preparing` → `초안 준비 중`(비활성)이다. USER의 `mine`만 작성 화면으로 연다.
- DEVELOPER이고 `plans.create`가 없으면 업무 선택 영역을 숨긴다. "내 기획"은 유지한다. 권한 화면의 "다른 사용자의 기획을 조회하는 권한은 제공하지 않습니다"는 배정 기반 공유에 맞게 바꾼다.
- Documents와 Wireframes에 `readOnly?: boolean`을 추가한다. 기본값은 `false`다. `true`면 수정 요청·편집 동작을 숨기고, 흐름 이동과 시안 확대·화면 이동은 유지한다. 시안에는 `screenPreviews`와 `previousSnapshot`을 전달하지 않는다.
- `shared-projects.spec.ts`를 `e2e.sh` 기본 목록에 추가한다. 배포 안내에는 기존에 배정된 USER도 동료의 기획과 초안을 보게 된다고 적는다.

- [ ] **Step 4: 통과를 확인한다**

Run: `E2E tests/shared-projects.spec.ts`
Expected: 모든 테스트 PASS. 이어서 `BUILD`와 `E2E tests/business-journey.spec.ts tests/visual-fit.spec.ts` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/frontend PRJ/scripts/e2e.sh PRJ/rules PRJ/README.md
git commit -m "feat: add read-only project plans" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

마지막으로 [단계별 완료 확인](README.md#단계별-완료-확인)을 실행한다.
