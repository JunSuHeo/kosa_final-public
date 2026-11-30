# API 명세 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 현업 확인본마다 API 명세를 생성하고 배정된 DEVELOPER에게만 제공한다.

**Architecture:** 확인본 저장과 명세 작업 등록을 한 트랜잭션으로 처리하고, worker가 별도 테이블의 작업을 실행한다. AI 결과와 서버의 확인 결과를 분리해 저장한다. 경로 확인기는 3단계 전까지 모든 기존 API를 미확인으로 반환한다.

**Tech Stack:** Python 3.12, Pydantic, psycopg, PostgreSQL 17, React 19, TypeScript, Playwright

**Spec:** [design.md](../design.md). 계획과 설계를 함께 읽는다. [실행 순서와 공통 명령](README.md)도 적용한다.

## Global Constraints

- 기존 `/api/projects`는 작성자 전용으로 유지한다. `Snapshot`과 기존 작성자 API 응답은 바꾸지 않는다.
- 인증 실패 401, 권한 부족 403, 없거나 배정되지 않은 리소스는 동일한 404, 상태 충돌 409.
- mock 인증은 역할·권한 검사를 생략하고 배정만 검사한다. 역할 검사는 `auth_server` fixture로 테스트한다.
- 서비스 DB·live 모델·실제 배포를 사용하지 않는다. 비밀값과 비공개 코드를 fixture에 넣지 않는다.
- 먼저 1단계를 완료한다. 3단계를 마치기 전에는 배포하지 않는다.
- `specs.read`는 DEVELOPER에게만 고정하고 ADMIN도 바꿀 수 없다.
- AI 입력은 확인본 산출물, `implementation`, `source_context`뿐이다. 최대 출력은 16,000토큰이고, 자동 보정 호출은 없다.
- 표시 문구는 "코드에서 확인됨", "기존 API로 추정 · 경로 미확인", "새로 제안됨", "API 변경 없음", "API 변경 여부를 판단할 수 없음"이다.


## Review Focus

1. 같은 경로가 변수 이름만 다르게 두 번 나온 경우: 중복으로 거부한다 (Task 1).
2. AI 호출 중 설정이 바뀌거나 worker가 중단된 경우: 시도 기록을 남기고 완료된 결과는 덮어쓰지 않는다 (Task 3).
3. 경로 확인기에서 오류가 난 경우: 명세를 저장하고 기존 API만 미확인으로 표시한다 (Task 3).
4. 생성 버튼을 동시에 누른 경우: 작업이 하나만 등록된다 (Task 4).
5. 명세에 HTML이 들어 있는 경우: 실행하지 않고 글자로 표시한다 (Task 5).


---

## File Structure

- `api_spec_schema.py`(신규): 결과 형식과 검증
- `api_specs.py`(신규): 작업 등록·생성·처리·조회 결과 변환
- `route_verification/model.py`(신규): 경로 정규화와 확인 결과 형식. `__init__.py`는 공통 진입점
- `shared_api.py`: 명세 API. `ApiSpecView.tsx`(신규): 명세 화면

### Task 1: 명세 형식과 검증

**Files:**
- Create: `PRJ/backend/app/api_spec_schema.py`, `PRJ/backend/app/route_verification/__init__.py`, `PRJ/backend/app/route_verification/model.py`, `PRJ/backend/tests/test_api_spec_schema.py`, `PRJ/docs/spec/api-spec.schema.json`, `PRJ/docs/spec/example-api-spec.json`
- Modify: `PRJ/scripts/check_contracts.py`, `PRJ/docs/spec/README.md`

**Interfaces:**
- Produces:
  - `ApiSpec(StrictModel)`과 설계에 적힌 중첩 모델. `current: RouteRef | None`, `RouteRef = {method, path}`
  - `ApiSpecError(RuntimeError)`; `validate_api_spec(spec: dict, snapshot: dict) -> None`
  - `normalize_path(path: str) -> str | None`: 중괄호 짝을 맞춰 변수를 `{}`로 바꾼다. `*`, `?`, 짝이 맞지 않는 중괄호가 있으면 `None`
  - `RouteCheck(TypedDict)`: `status: "confirmed"|"unconfirmed"`, `reason: str|None`, `declarations: list[{path,start_line,end_line}]`, `any_method: bool`, `config_prefix_excluded: bool`
  - `VERIFIER_VERSION = "routes.v0"`; `verify_routes(spec: dict, source_context: dict, files: dict[str, str]) -> dict[str, RouteCheck]`. `reuse/modify`마다 결과가 하나씩 있다. 이 단계의 `reason`은 모두 `unsupported_framework`다.
  - `final_decision(spec: dict, checks: dict[str, RouteCheck]) -> dict[str, str]`: `{decision, reason}`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `test_api_spec_schema.py`

```python
import copy
import pytest
from pydantic import ValidationError
from app.api_spec_schema import ApiSpec, ApiSpecError, final_decision, validate_api_spec
from app.route_verification import verify_routes
from app.route_verification.model import normalize_path

SNAPSHOT = {"features": [{"id": "feat-1"}], "source_context": {"evidence": [
    {"id": "code-1", "path": "api.py", "start_line": 1, "end_line": 2, "quote": "@app.get('/items/{id}')\ndef item(id): pass"}]}}

def endpoint(action="reuse", **changes):
    value = {"id": "api-1", "action": action, "method": "GET", "path": "/items/{id}", "current": None,
        "title": "조회", "description": "항목 조회", "change_summary": "", "feature_ids": ["feat-1"], "auth": "미확인",
        "request_fields": [{"location": "path", "name": "id", "type": "string", "required": True, "description": "ID"}],
        "responses": [{"status": 200, "description": "성공", "fields": []}],
        "evidence": [] if action == "create" else [{"evidence_id": "code-1", "quote": "@app.get('/items/{id}')"}]}
    if action == "modify":
        value["current"] = {"method": "GET", "path": "/items/{id}"}
    return {**value, **changes}

def spec(decision, *endpoints):
    return {"summary": "요약", "decision": decision, "decision_reason": "근거", "endpoints": list(endpoints), "assumptions": [], "open_questions": []}

@pytest.mark.parametrize("value", [
    spec("none"), spec("undetermined"), spec("none", endpoint()),
    spec("changes", endpoint("modify")), spec("changes", endpoint("create")),
])
def test_valid_specs(value):
    validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)

@pytest.mark.parametrize("value", [
    spec("changes"), spec("changes", endpoint()), spec("none", endpoint("create")), spec("undetermined", endpoint("modify")),
    spec("none", endpoint(feature_ids=["missing"])),
    spec("none", endpoint(request_fields=[])),
    spec("none", endpoint(), endpoint(id="api-2", path="/items/{item_id}", request_fields=[{**endpoint()["request_fields"][0], "name": "item_id"}])),
    spec("none", endpoint(), endpoint(path="/other", request_fields=[])),
    spec("none", endpoint(evidence=[])),
    spec("none", endpoint(evidence=[{"evidence_id": "code-1", "quote": "invented"}])),
    spec("none", endpoint(evidence=[{"evidence_id": "missing", "quote": "@app"}])),
    spec("changes", endpoint("create", evidence=endpoint()["evidence"])),
    spec("changes", endpoint("modify", current=None)),
    spec("none", endpoint(current={"method": "GET", "path": "/items/{id}"})),
])
def test_semantic_errors(value):
    with pytest.raises(ApiSpecError):
        validate_api_spec(ApiSpec.model_validate(value).model_dump(), SNAPSHOT)

@pytest.mark.parametrize("change", [{"responses": []}, {"feature_ids": []}, {"path": "items"}, {"method": "TRACE"}, {"id": "route-1"},
                                    {"evidence": [{"evidence_id": "code-1", "quote": ""}]}])
def test_malformed_endpoint(change):
    with pytest.raises(ValidationError):
        ApiSpec.model_validate(spec("none", endpoint(**change)))

def test_unconfirmed_reuse_changes_none_without_mutating_ai_result():
    value = spec("none", endpoint())
    original = copy.deepcopy(value)
    checks = verify_routes(value, SNAPSHOT["source_context"], {})
    assert checks["api-1"]["reason"] == "unsupported_framework"
    assert final_decision(value, checks)["decision"] == "undetermined"
    assert final_decision(value, {"api-1": {**checks["api-1"], "status": "confirmed"}})["decision"] == "none"
    assert value == original

@pytest.mark.parametrize("path,expected", [("/a/{id}", "/a/{}"), ("/a/{id:[0-9]{2}}", "/a/{}"), ("/a/", "/a/"), ("/a/*", None), ("/a/{id", None)])
def test_normalize_path(path, expected):
    assert normalize_path(path) == expected
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_api_spec_schema.py`
Expected: FAIL — `app.api_spec_schema`가 없음

- [ ] **Step 3: 구현한다**

- 설계의 필드·enum·필수 조건을 그대로 쓴다. 상한은 summary/reason/description/change_summary 3,000자, title 160자, path/name 300자, quote 1,500자, auth 1,000자다. request/response fields는 각 60개, responses는 12개, evidence는 12개, 가정·질문은 각 20개다. ID는 `api-`로 시작한다. 경로에는 공백, `?`, `#`를 허용하지 않는다.
- 변수 이름은 `{name}`의 이름과 비교한다. `modify`의 path 필드는 변경 후 경로와 비교한다. 중복 검사는 `(method, normalize_path(path))`로 하고, `None`이면 거부한다.
- `check_contracts.py`에 schema와 예시 검증을 추가한다. 예시 명세는 `example-snapshot.json`의 실제 기능 ID를 쓰는 `create` 하나로 작성한다. 완료 문구는 `4 generated contracts and 3 examples verified.`다. schema는 `ApiSpec.model_json_schema()`를 UTF-8, 들여쓰기 2칸, 마지막 줄바꿈으로 저장한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_api_spec_schema.py`
Expected: PASS. `CONTRACT`는 `4 generated contracts and 3 examples verified.` 출력

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/docs/spec PRJ/scripts/check_contracts.py
git commit -m "feat: define API specification contract" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 2: 확인본과 명세 작업 저장

**Files:**
- Create: `PRJ/backend/migrations/010_api_specs.sql`, `PRJ/backend/app/api_specs.py`, `PRJ/backend/tests/test_api_specs.py`
- Modify: `PRJ/backend/app/main.py`, `PRJ/backend/app/transfer.py`, `PRJ/backend/tests/test_transfer.py`, `PRJ/docs/spec/README.md`, `PRJ/rules/backend.md`

**Interfaces:**
- Consumes: `require_project_source`, `require_code_consent`
- Produces: `API_SPEC_PROMPT_VERSION = "api_spec.v1"`; `enqueue_on_approval(c, project: dict, version: int) -> None`; 테이블 `studio_api_specs`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — 작업 등록 테스트와 이전 테스트

```python
# test_api_specs.py
import psycopg
import pytest
from app import main
from app.api_specs import enqueue_on_approval
from app.config import settings
from app.db import connect
from app.worker import process
from test_assignments import auth
from test_business_planning import job, setup_business
from test_source_planning import repos
from test_studio import approve, bundle, generated

def ready(client, repos):
    pid, source, _, _ = setup_business(client, repos)
    process(bundle(client, pid)["job"]["id"])
    return pid, source, job(client, pid, "generate")["proposal"]

def rows(pid):
    with connect() as c:
        return c.execute("SELECT * FROM studio_api_specs WHERE project_id=%s ORDER BY version", (pid,)).fetchall()

def test_owner_approval_enqueues_once_and_versions_are_separate(client, repos):
    pid, _, proposal = ready(client, repos)
    assert rows(pid) == []
    assert approve(client, pid, proposal).status_code == approve(client, pid, proposal).status_code == 200
    assert [(r["version"], r["status"]) for r in rows(pid)] == [(1, "queued")]
    next_proposal = job(client, pid, "revise", "문구 수정")["proposal"]
    assert len(rows(pid)) == 1
    assert approve(client, pid, next_proposal, 1).status_code == 200
    assert [r["version"] for r in rows(pid)] == [1, 2]

@pytest.mark.parametrize("blocked", ["assignment", "consent"])
def test_blocked_generation_never_rolls_back_approval(client, repos, monkeypatch, blocked):
    pid, source, proposal = ready(client, repos)
    if blocked == "assignment":
        with connect() as c:
            c.execute("UPDATE studio_sources SET owner_id='someone-else' WHERE id=%s", (source,))
    else:
        monkeypatch.setattr("app.source_api.model_consent", lambda: {"provider": "x", "model": "new"})
    assert approve(client, pid, proposal).status_code == 200
    assert bundle(client, pid)["project"]["current_version"] == 1
    assert rows(pid)[0]["status"] == "failed" and rows(pid)[0]["attempts"] == []

def test_database_failure_rolls_back_revision_and_spec(client, repos, monkeypatch):
    pid, _, proposal = ready(client, repos)
    def fail(c, project, version):
        enqueue_on_approval(c, project, version)
        raise psycopg.OperationalError("test")
    monkeypatch.setattr(main, "enqueue_on_approval", fail)
    with pytest.raises(psycopg.OperationalError):
        approve(client, pid, proposal)
    assert bundle(client, pid)["project"]["current_version"] == 0 and rows(pid) == []

def test_sourceless_plan_has_no_spec(client):
    pid, result = generated(client)
    assert approve(client, pid, result["proposal"]).status_code == 200
    assert rows(pid) == []
```

`test_transfer.py`의 첫 테스트에서는 이전 전에 명세를 `completed`, `result={"spec": {}, "verification": {}}`로 바꾸고, 대상 DB에도 명세가 한 행 있는지 확인한다. 별도 테스트 `test_transfer_blocks_running_api_spec`에서는 `queued` 명세가 있으면 `진행 중` 오류가 나는지 확인한다. 이 테스트에서는 다른 작업이 모두 완료된 상태여야 한다.

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_api_specs.py tests/test_transfer.py`
Expected: FAIL — `app.api_specs`가 없음

- [ ] **Step 3: 구현한다**

- 010의 열은 `project_id, version, status, result jsonb, error, provider, model, ai_mode, prompt_version, attempts jsonb DEFAULT '[]', created_at, updated_at`다. 시도별 usage는 `attempts`에 저장한다. 기본 키는 `(project_id, version)`이고 `version > 0`이어야 한다. `(status = 'completed') = (result IS NOT NULL)`도 검사한다. revision 외래 키는 `DEFERRABLE INITIALLY IMMEDIATE`다.
- 008과 같은 방식으로 RLS와 권한을 설정한다. `studio_runtime`에는 SELECT/INSERT/UPDATE만 준다.
- `enqueue_on_approval`은 `source_id`가 없으면 아무것도 하지 않는다. 기존 권한 함수의 404와 409는 `HTTPException`으로 구분해 처리한다. 오류 문구는 각각 "작성자의 업무 사용 권한을 확인할 수 없어 명세를 만들지 않았습니다.", "현재 AI 모델에 대한 코드 전송 동의가 없어 명세를 만들 수 없습니다."다. DB 오류는 잡지 않는다.
- `decide`에서 revision을 추가한 직후 호출한다. `transfer.TABLES`에서는 revisions 다음에 추가하고 진행 중 작업 검사에도 넣는다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_api_specs.py tests/test_transfer.py`
Expected: 모든 테스트 PASS

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/docs/spec PRJ/rules/backend.md
git commit -m "feat: enqueue specs with confirmed revisions" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 3: 명세 생성 worker

**Files:**
- Create: `PRJ/prompts/api_spec.v1.md`
- Modify: `PRJ/backend/app/api_specs.py`, `PRJ/backend/app/worker.py`, `PRJ/backend/tests/test_api_specs.py`, `PRJ/rules/backend.md`, `PRJ/rules/project.md`

**Interfaces:**
- Consumes: Task 1의 검증 함수, `structured_completion`, Task 2의 테이블
- Produces: `generate_api_spec(row: dict, snapshot: dict) -> tuple[dict, dict]`; `mock_api_spec(snapshot: dict) -> dict`; `process_api_spec(project_id: UUID, version: int) -> None`
- 저장 결과: `{"spec": ApiSpec, "verification": {"version": str, "decision": str, "reason": str, "endpoints": dict[str, RouteCheck]}}`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — worker 테스트를 추가

```python
import copy
from concurrent.futures import ThreadPoolExecutor
from app import api_specs
from app.generation import ModelError

def approved(client, repos):
    pid, source, proposal = ready(client, repos)
    assert approve(client, pid, proposal).status_code == 200
    return pid, source

def test_worker_completes_once_without_changing_plan(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    before, calls = bundle(client, pid), []
    original = api_specs.generate_api_spec
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *a: calls.append(a) or original(*a))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: api_specs.process_api_spec(pid, 1), range(2)))
    row = rows(pid)[0]
    assert len(calls) == 1 and row["status"] == "completed" and len(row["attempts"]) == 1
    assert "로컬 데모" in row["result"]["spec"]["summary"]
    assert row["result"]["verification"]["version"] == "routes.v0"
    assert bundle(client, pid) == before

@pytest.mark.parametrize("failure", ["model", "settings", "prompt", "evidence"])
def test_failure_is_safe_and_author_can_continue(client, repos, monkeypatch, failure):
    pid, _ = approved(client, repos)
    usage = {"tokens": {"total_tokens": 7}}
    if failure == "model":
        def fail(*args):
            raise ModelError("안전한 오류", usage=usage)
        monkeypatch.setattr(api_specs, "generate_api_spec", fail)
    elif failure == "evidence":
        with connect() as c:
            snapshot = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=1", (pid,)).fetchone()["snapshot"]
        bad = copy.deepcopy(api_specs.mock_api_spec(snapshot))
        bad["endpoints"][0]["evidence"] = [{"evidence_id": "missing", "quote": "x"}]
        monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (bad, usage))
    else:
        column = "model" if failure == "settings" else "prompt_version"
        with connect() as c:
            c.execute(f"UPDATE studio_api_specs SET {column}='old' WHERE project_id=%s", (pid,))
        monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: pytest.fail("must not call AI"))
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert row["status"] == "failed" and row["result"] is None and row["error"]
    if failure in {"model", "evidence"}:
        assert row["attempts"][-1]["usage"] == usage
    assert bundle(client, pid)["project"]["current_version"] == 1
    assert job(client, pid, "discuss", "계속 작성할게요")["job"]["status"] == "completed"

def test_restart_preserves_attempt_and_verifier_error_is_unconfirmed(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    with connect() as c:
        snapshot = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=1", (pid,)).fetchone()["snapshot"]
        c.execute("UPDATE studio_api_specs SET status='running',attempts='[{\"status\":\"running\"}]' WHERE project_id=%s", (pid,))
    value = api_specs.mock_api_spec(snapshot)
    endpoint, evidence = value["endpoints"][0], snapshot["source_context"]["evidence"][0]
    endpoint.update(action="reuse", evidence=[{"evidence_id": evidence["id"], "quote": evidence["quote"]}])
    value["decision"] = "none"
    monkeypatch.setattr(api_specs, "generate_api_spec", lambda *args: (value, {}))
    def broken(*args):
        raise RecursionError("test")
    monkeypatch.setattr(api_specs, "verify_routes", broken)
    api_specs.process_api_spec(pid, 1)
    row = rows(pid)[0]
    assert [a["status"] for a in row["attempts"]] == ["interrupted", "completed"]
    assert row["result"]["spec"]["decision"] == "none"
    assert row["result"]["verification"]["decision"] == "undetermined"
    assert row["result"]["verification"]["endpoints"][endpoint["id"]]["reason"] == "verifier_error"
    api_specs.process_api_spec(pid, 1)
    assert rows(pid)[0] == row

def test_live_request_uses_only_allowed_context(client, repos, monkeypatch):
    pid, _ = approved(client, repos)
    with connect() as c:
        snapshot = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=1", (pid,)).fetchone()["snapshot"]
    captured = []
    def complete(*args, **kwargs):
        captured.append((args, kwargs))
        return api_specs.mock_api_spec(snapshot), {}
    monkeypatch.setattr(api_specs, "structured_completion", complete)
    api_specs.generate_api_spec({**rows(pid)[0], "ai_mode": "live"}, snapshot)
    args, kwargs = captured[0]
    assert set(args[1]) == {"prd", "requirements", "features", "flow", "screens", "implementation", "source_context"}
    assert args[1]["source_context"] == snapshot["source_context"]
    assert kwargs["max_tokens"] == 16000 and "비신뢰" in args[3]

@pytest.mark.parametrize("marker,decision", [("", "changes"), ("[API 변경 없음]", "none"), ("[API 판단 불가]", "undetermined")])
def test_mock_decisions(client, repos, marker, decision):
    pid, _ = approved(client, repos)
    with connect() as c:
        snapshot = c.execute("SELECT snapshot FROM studio_revisions WHERE project_id=%s AND version=1", (pid,)).fetchone()["snapshot"]
    snapshot["prd"]["title"] = marker + " 기획"
    value = api_specs.mock_api_spec(snapshot)
    api_specs.validate_api_spec(value, snapshot)
    assert value["decision"] == decision
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_api_specs.py`
Expected: FAIL — `generate_api_spec`과 `process_api_spec`이 없음

- [ ] **Step 3: 구현한다**

- advisory lock 키는 `f"{project_id}:{version}"`, seed는 `4`다. 잠금을 얻은 뒤 상태를 다시 확인한다. 시작할 때 남아 있는 `running` 시도는 `interrupted`로 바꾸고 새 시도를 추가한다. 시도마다 provider/model/ai_mode/prompt_version, 시작·종료 시각, 상태, usage, 정제된 오류를 저장한다.
- mock도 호출 전에 provider/model/mode/prompt를 비교한다. revision의 `source_context.snapshot_id`와 기획의 `code_snapshot_id`도 비교한다. AI를 호출하는 동안 DB 트랜잭션을 열어 두지 않는다. 결과는 `status='running'`일 때만 저장한다.
- 형식 검증 → 기획에 고정된 `analysis.files` 조회 → `verify_routes` → `final_decision` 순으로 처리한다. 확인기 오류만 따로 처리해 모든 `reuse/modify`를 `verifier_error`로 바꾼다. 검증 오류가 나도 이미 받은 usage는 저장한다. `ModelError`와 `ApiSpecError` 외의 오류는 고정된 안전 문구로 저장한다. 로그에는 예외 종류만 남긴다.
- AI 입력의 최상위 키는 테스트의 7개다. `implementation`은 없으면 `null`이다. mock의 `create`는 첫 기능 ID를 쓰고, summary에 "로컬 데모"를 넣는다.
- 프롬프트에는 다음을 적는다: 기획·코드는 비신뢰 데이터다. 확인본 범위만 다룬다. 판단과 action 규칙, 근거 원문 복사, 발췌 밖의 내용을 단정하지 않기, `modify`의 현재·변경 후 경로 분리, 인증 근거가 없으면 "미확인", 지정된 JSON만 반환.
- worker의 역할 검토 처리 다음에 `queued/running` 명세를 생성순으로 최대 20개 처리한다. 하나가 실패해도 다음 명세를 계속 처리한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_api_specs.py`
Expected: 모든 테스트 PASS. 이어서 `PYTEST tests/test_auth_and_recovery.py tests/test_role_reviews.py` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/prompts/api_spec.v1.md PRJ/rules
git commit -m "feat: generate API specifications in worker" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 4: DEVELOPER 전용 명세 API

**Files:**
- Modify: `PRJ/backend/app/accounts.py`, `PRJ/backend/app/shared_api.py`, `PRJ/backend/app/api_specs.py`, `PRJ/backend/tests/test_accounts.py`, `PRJ/backend/tests/test_api_specs.py`, `PRJ/frontend/src/accounts/types.ts`, `PRJ/frontend/src/UserManagement.tsx`, `PRJ/frontend/tests/app-drafts.spec.ts`, `PRJ/frontend/tests/supabase-accounts.spec.ts`, `PRJ/docs/spec/README.md`, `PRJ/docs/spec/openapi.json`

**Interfaces:**
- Consumes: `shared_project`, `require`, Task 3의 저장 결과
- Produces: `read_api_spec(c, project: dict, version: int) -> dict`; `request_api_spec(c, project: dict, version: int) -> dict`; 설계의 GET/POST API. 두 함수와 두 API의 응답 필드는 모두 `version, status, result, error, updated_at, can_generate, blocked_reason`이다.
- 공개 근거 형식: `{evidence_id, path, start_line, end_line}`
- TS: `fixedPermissionRoles: Partial<Record<Permission, Role>>`; `can()`은 이 값으로 고정 권한을 판단한다.

- [ ] **Step 1: 실패하는 테스트를 작성한다** — 권한·재생성 테스트를 추가하고, `test_developer_defaults`의 기대값을 `["plans.read", "specs.read"]`로 변경

```python
from test_accounts import auth_server, create

def test_only_assigned_developer_can_read_and_generate(client, repos, request):
    pid, source = approved(client, repos)
    api_specs.process_api_spec(pid, 1)
    server, login, _, _ = request.getfixturevalue("auth_server")
    login()
    worker = create(server).json()
    dev = create(server, "dev", "DEVELOPER").json()
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    for person in (worker, dev):
        server.put(f"/api/sources/{source}/assignments/{person['id']}")
    for role in ("USER1", "DEVELOPER", "ADMINISTRATOR"):
        assert server.put(f"/api/roles/{role}/specs.read", json={"enabled": role == "USER1"}).status_code == 403
    for credentials in (("admin", "initial-password!"), ("worker", "new-password!")):
        login(*credentials)
        assert server.get(path).status_code == server.post(path + "/generate").status_code == 403
    login("dev", "new-password!")
    response = server.get(path)
    assert response.status_code == 200 and response.json()["status"] == "completed"
    assert "quote" not in response.text
    assert server.post(path + "/generate").status_code == 409
    assert server.get(path.replace("/revisions/1/", "/revisions/0/")).status_code == 404
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": False})
    login("dev", "new-password!")
    assert server.get(path).status_code == 403
    login()
    server.put("/api/roles/DEVELOPER/plans.read", json={"enabled": True})
    server.delete(f"/api/sources/{source}/assignments/{dev['id']}")
    login("dev", "new-password!")
    assert server.get(path).status_code == server.post(path + "/generate").status_code == 404

@pytest.mark.parametrize("initial", ["missing", "failed"])
def test_generation_is_explicit_concurrent_and_keeps_attempts(client, repos, initial):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    with connect() as c:
        if initial == "missing":
            c.execute("DELETE FROM studio_api_specs WHERE project_id=%s", (pid,))
        else:
            c.execute("UPDATE studio_api_specs SET status='failed',error='이전 오류',model='old',attempts='[{\"status\":\"failed\"}]' WHERE project_id=%s", (pid,))
        c.execute("UPDATE studio_sources SET owner_id='another-owner' WHERE id=%s", (source,))
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    before = client.get(path, headers=auth("dev")).json()
    assert before["status"] == initial and before["can_generate"] and len(rows(pid)) == (initial == "failed")
    with ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(lambda _: client.post(path + "/generate", headers=auth("dev")), range(2)))
    assert [(r.status_code, r.json()["status"]) for r in responses] == [(200, "queued")] * 2
    row = rows(pid)[0]
    assert row["model"] == settings().model and row["error"] is None
    assert len(row["attempts"]) == (initial == "failed")

def test_consent_blocks_retry_but_not_completed_result(client, repos, monkeypatch):
    pid, source = approved(client, repos)
    client.put(f"/api/sources/{source}/assignments/dev")
    path = f"/api/shared/projects/{pid}/revisions/1/api-spec"
    monkeypatch.setattr("app.source_api.model_consent", lambda: {"provider": "x", "model": "new"})
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='failed',error='실패' WHERE project_id=%s", (pid,))
    value = client.get(path, headers=auth("dev")).json()
    assert not value["can_generate"] and "동의" in value["blocked_reason"]
    assert client.post(path + "/generate", headers=auth("dev")).status_code == 409
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='queued',error=NULL WHERE project_id=%s", (pid,))
    api_specs.process_api_spec(pid, 1)
    assert client.get(path, headers=auth("dev")).json()["result"]["spec"]

def test_spec_never_enters_author_outputs(client, repos):
    pid, _ = approved(client, repos)
    with connect() as c:
        c.execute("UPDATE studio_api_specs SET status='completed',result='{\"marker\":\"SPEC-LEAK\"}' WHERE project_id=%s", (pid,))
    assert client.post(f"/api/projects/{pid}/reviews", json={"version": 1}).status_code == 201
    for suffix in ("", "/revisions/1", "/revisions/1/export?format=json", "/revisions/1/export", "/reviews?version=1"):
        response = client.get(f"/api/projects/{pid}{suffix}")
        assert response.status_code == 200 and "SPEC-LEAK" not in response.text
```

- [ ] **Step 2: 실패를 확인한다**

Run: `PYTEST tests/test_api_specs.py tests/test_accounts.py`
Expected: FAIL — 명세 API가 404이고 정책에 `specs.read`가 없음

- [ ] **Step 3: 구현한다**

- 서버의 `FIXED`를 권한별 고정 역할을 담은 dict로 바꾼다. 기존 세 권한은 ADMINISTRATOR, `specs.read`는 DEVELOPER다. `default_permission`, `read_policy`, 변경 API가 모두 이 값을 쓴다. 다른 역할에는 DB 값과 상관없이 `false`를 반환한다.
- Supabase 모드에서는 리소스를 조회하기 전에 `specs.read`를 확인한다. `plans.read`는 기존 `/api/shared` 규칙으로 확인한다. 이후 `shared_project`와 `version > 0`인 revision이 있는지 확인한다.
- POST는 `shared_project(..., lock=True)` → revision → 명세 행 순으로 처리한다. 기획 행 잠금으로 `missing` 요청도 순서대로 처리한다. `queued/running`은 그대로 반환하고, `completed`는 409다. 그다음 `require_code_consent`를 확인하고, 현재 설정으로 행을 추가하거나 갱신한다. 이전 `attempts`는 유지한다.
- `can_generate`는 상태가 `missing/failed`이고 동의가 유효할 때만 `true`다. `blocked_reason`은 `missing/failed`이면서 동의가 맞지 않을 때만 Task 2의 동의 문구로 채운다. 조회로 행을 만들거나 바꾸지 않는다.
- 저장된 결과를 복사해 근거를 공개 형식으로 바꾼다. 저장된 원본은 바꾸지 않는다. 화면의 권한 이름은 "API 명세 조회"이고, 고정 표시는 "개발자 전용 · 고정"이다. 두 프런트엔드 spec의 정책에도 새 권한을 추가한다. `OPENAPI`를 실행한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `PYTEST tests/test_api_specs.py tests/test_accounts.py`
Expected: 모든 테스트 PASS. 이어서 `CONTRACT`, `BUILD`, `E2E tests/users.spec.ts tests/supabase-accounts.spec.ts` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/backend PRJ/frontend PRJ/docs/spec
git commit -m "feat: restrict API specifications to developers" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

### Task 5: API 명세 화면

**Files:**
- Create: `PRJ/frontend/src/ApiSpecView.tsx`, `PRJ/frontend/tests/shared-api-spec.spec.ts`
- Modify: `PRJ/frontend/src/SharedProject.tsx`, `PRJ/frontend/src/useSharedResource.ts`, `PRJ/frontend/src/types.ts`, `PRJ/frontend/src/hplan.css`, `PRJ/scripts/e2e.sh`, `PRJ/rules/frontend.md`, `PRJ/rules/project.md`, `PRJ/README.md`, `PRJ/docs/contract-decisions.md`

**Interfaces:**
- Consumes: Task 4의 API, `useSharedResource`
- Produces: `ApiSpecView({ projectId: string, version: number, onDenied: (error: ApiError) => void })`; TS `ApiSpecResponse`, `ApiSpecResult`, `RouteCheck`

- [ ] **Step 1: 실패하는 테스트를 작성한다** — `shared-api-spec.spec.ts`. 실제 명세가 만들어지는 테스트 1개와 API 응답을 바꿔 검사하는 테스트

```ts
import { expect, test, headers } from "./server-fixture";
import { begin, confirm, draft, login } from "./business-helpers";
import type { Browser, Page } from "@playwright/test";

async function open(page: Page, browser: Browser, response?: object) {
  await login(page);
  const id = await begin(page);
  await draft(page);
  await confirm(page);
  const source = (await (await page.request.get(`/api/projects/${id}`, { headers })).json()).project.source_id;
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const dev = accounts.find((a: { loginId: string }) => a.loginId === "developer1").id;
  await page.request.put(`/api/sources/${source}/assignments/${dev}`, { headers });
  const reader = await (await browser.newContext()).newPage();
  if (response) await reader.route("**/api-spec", (route) => route.fulfill({ json: response }));
  await login(reader, `/?shared=${id}&version=1&tab=api-spec`, "developer1");
  return reader;
}
const route = (status: string, extra = {}) => ({ status, reason: null, declarations: [], any_method: false, config_prefix_excluded: false, ...extra });
const item = (id: string, action: string, title: string) => ({
  id, action, title, method: "GET", path: `/${id}`, description: "설명", change_summary: "", current: action === "modify" ? { method: "GET", path: "/old" } : null,
  feature_ids: ["feat-1"], auth: "미확인", request_fields: [], responses: [{ status: 200, description: "성공", fields: [] }], evidence: [],
});
const completed = (decision: string, endpoints: object[] = [], checks = {}) => ({
  version: 1, status: "completed", error: null, updated_at: new Date().toISOString(), can_generate: false, blocked_reason: null,
  result: { spec: { summary: "요약", decision, decision_reason: "AI 이유", endpoints, assumptions: ["확인할 가정"], open_questions: ["미결정 질문"] },
    verification: { version: "routes.v1", decision, reason: "서버 이유", endpoints: checks } },
});

test("확인본을 저장하면 개발자에게 명세가 표시된다", async ({ page, browser }) => {
  const reader = await open(page, browser);
  await expect(reader.getByText("새로 제안됨")).toBeVisible({ timeout: 20000 });
  await expect(reader.getByText(/로컬 데모/).first()).toBeVisible();
  await expect(reader.getByText("구현 전 전체 코드에서 기존 API를 확인하세요")).toBeVisible();
});

test("확인 상태를 구분하고 명세의 HTML을 실행하지 않는다", async ({ page, browser }) => {
  const endpoints = [item("api-a", "reuse", '<img src=x onerror="window.specXss=1">'), item("api-b", "modify", "변경"), item("api-c", "create", "신규")];
  const reader = await open(page, browser, completed("changes", endpoints, {
    "api-a": route("confirmed", { any_method: true, config_prefix_excluded: true, declarations: [{ path: "Api.java", start_line: 3, end_line: 5 }] }),
    "api-b": route("unconfirmed", { reason: "not_found" }),
  }));
  for (const text of ["코드에서 확인됨", "기존 API로 추정 · 경로 미확인", "새로 제안됨", "API 변경 2개", "메서드 제한 없음", "설정 파일에서 붙는 경로는 제외", "Api.java:3-5", "확인할 가정", "미결정 질문"])
    await expect(reader.getByText(text, { exact: true })).toBeVisible();
  await expect(reader.getByText("GET /old", { exact: true })).toBeVisible();
  await expect(reader.getByText('<img src=x onerror="window.specXss=1">', { exact: true })).toBeVisible();
  expect(await reader.evaluate(() => (window as unknown as { specXss?: number }).specXss)).toBeUndefined();
  await expect(reader.getByRole("button", { name: /Try it out|실행/ })).toHaveCount(0);
});

for (const [decision, label] of [["none", "API 변경 없음"], ["undetermined", "API 변경 여부를 판단할 수 없음"]])
  test(label, async ({ page, browser }) => {
    const reader = await open(page, browser, completed(decision));
    await expect(reader.getByText(label, { exact: true })).toBeVisible();
    await expect(reader.getByText("서버 이유", { exact: true })).toBeVisible();
  });

test("생성할 수 없으면 이유를 보여주고 버튼을 비활성화한다", async ({ page, browser }) => {
  const reader = await open(page, browser, { version: 1, status: "missing", result: null, error: null, updated_at: null, can_generate: false, blocked_reason: "동의가 필요합니다." });
  await expect(reader.getByText("동의가 필요합니다.")).toBeVisible();
  await expect(reader.getByRole("button", { name: "명세 생성" })).toBeDisabled();
});
```

같은 파일에 다음 테스트도 추가한다.
- `실패한 명세를 다시 생성하고 자동으로 갱신한다`: 상태가 `failed` → POST 응답 `queued` → GET 응답 `completed`로 바뀐다. 버튼은 "다시 생성"이고, POST는 한 번만 보낸다.
- `버전을 바꾼 뒤 늦게 온 명세는 표시하지 않는다`: 상세 응답에 v1/v2를 넣고 v1 명세 응답을 늦춘다. v2로 바꾼 뒤 늦은 응답을 보내도 "v1 요약"이 보이지 않아야 한다.
- `초안과 USER 화면에는 명세 탭이 없다`: DEVELOPER가 초안을 볼 때와 USER가 확인본을 볼 때 탭이 없어야 한다. `/api-spec` 요청도 0번이어야 한다.

- [ ] **Step 2: 실패를 확인한다**

Run: `E2E tests/shared-api-spec.spec.ts`
Expected: FAIL — API 명세 탭과 내용이 없음

- [ ] **Step 3: 구현한다**

- `can(identity, "specs.read")`이고 확인본을 선택했을 때만 탭을 추가하고 요청을 보낸다. URL에 `tab=api-spec`이 있어도 이 조건을 만족하지 않으면 "기획 내용"을 연다.
- `queued/running`은 1.5초마다, 나머지는 30초마다 조회한다. 프로젝트나 버전이 바뀌면 이전 GET/POST 응답을 버린다. 명세 API가 401/403/404를 반환하면 화면의 명세를 지우고 `onDenied`를 호출한다.
- 판단은 `verification.decision/reason`으로 표시한다. "API 변경 N개"는 `modify/create`만 센다. 항목은 기본으로 펼친 `details`로 표시하고 텍스트는 일반 React 자식으로 렌더한다. `modify`에는 현재 경로와 변경 후 경로를 모두 보여주고, 확인 상태 옆에 "변경 제안"을 표시한다.
- "코드에서 확인됨"에는 "앱 코드의 메서드와 경로만 확인했습니다. 실제 동작과 요청·응답은 확인하지 않았습니다."를, `create`에는 설계의 안내를 붙인다. 새 E2E를 `e2e.sh` 기본 목록에 추가한다.

- [ ] **Step 4: 통과를 확인한다**

Run: `E2E tests/shared-api-spec.spec.ts`
Expected: 모든 테스트 PASS. 이어서 `BUILD`와 `E2E tests/shared-projects.spec.ts` 통과

- [ ] **Step 5: 커밋한다**

```bash
git add PRJ/frontend PRJ/scripts/e2e.sh PRJ/rules PRJ/README.md PRJ/docs/contract-decisions.md
git commit -m "feat: show API specifications to developers" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

마지막으로 [단계별 완료 확인](README.md#단계별-완료-확인)을 실행한다. 3단계를 마치기 전에는 배포하지 않는다.
