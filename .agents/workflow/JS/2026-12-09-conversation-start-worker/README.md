# 업무 대화 시작의 근거 계산을 worker로 이동

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 구현 완료, 테스트 미실행(사용자 지시: 요청 전까지 테스트하지 않음)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Opus(조사·설계·기록), dev-opus 서브에이전트(구현), 검증 위임(gpt-6.1-terra medium)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: "업무 대화 시작"이 다음 화면으로 안 넘어가거나 오래 걸리는 문제 해소. 요청 안의 임베딩·LLM 파일 선택(20초 상한)·내용 재정렬(15초 상한)과 잠금 대기(3초, 초과 시 503)를 요청 밖 worker로 옮긴다.
- 완료 조건: 게시 업무 대화 시작 POST가 외부 호출 없이 즉시 응답(202)하고, worker가 근거 계산 뒤 프로젝트·revision 0·첫 discuss job을 한 트랜잭션으로 만든다. 화면은 즉시 준비 상태로 넘어가 완료 시 프로젝트로 이동한다. 기존 근거 품질(선택·재정렬)·멱등성·권한 계약 유지. backend pytest와 관련 E2E 통과.
- 변경 범위: PRJ/backend(migration, main.py, worker), PRJ/frontend(시작 흐름), PRJ/docs/spec, PRJ/rules

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md(revision 불변·프로젝트와 revision 0 같은 트랜잭션)
- PRJ/backend/app/main.py `create_project`, `bounded_project_transaction`
- PRJ/backend/app/repositories.py `planning_vector`, `planning_picks`, `reranked`
- PRJ/backend/app/source_api.py `published_basis`(업무 행 FOR UPDATE 후 근거 계산)
- PRJ/backend/migrations/001_studio.sql `studio_revision_immutable`, main.py:878(수정안의 source_context 변경 거부)
- PRJ/frontend/src/App.tsx `create`, BusinessHome.tsx

## 판단·진행 요약

- 확인한 사실: 대화 시작 POST가 임베딩(5초)·LLM 선택(20초)·재정렬(15초, 근거 2회 계산) 뒤 업무 행 잠금 안에서 근거를 다시 계산한다. 대화 시작은 미리보기가 없어 매번 LLM을 호출한다. 프런트 요청에는 시간 제한·진행 표시가 없다. ux1209 환경 로그에 `POST /api/projects 503` 2건.
- 선택과 이유: 근거는 revision 0에 고정되고 revision은 DB 트리거로 불변이라, 프로젝트를 먼저 만든 뒤 worker에서 LLM을 부르는 방식은 근거에 반영할 수 없다. 그래서 "시작 요청" 자체를 큐에 넣고 worker가 근거 계산 후 프로젝트를 만든다(사용자 선택 A).
- 대안: B(대화 시작에서 LLM 선택·재정렬 끄기), C(시간 제한 축소) — 사용자 미선택.

## 구현 (dev-opus, 2026-12-09)

- migration `024_project_starts.sql`: `studio_project_starts`(id=만들어질 프로젝트 id, owner_id, payload jsonb, status queued/running/completed/failed, error, attempts, created_at/updated_at), RLS·`studio_runtime` 정책. `job_queue.require_schema`에 024 추가, `transfer.py`의 진행 중 작업 검사에 포함(이전 대상 테이블에는 넣지 않음).
- `main.py`: `create_project`를 `project_text`·`check_start`(잠금 없는 검사)·`start_basis`(임베딩→LLM 선택→재정렬)·`same_project`(재요청 비교)·`insert_project`(잠금 트랜잭션 부분)로 나눔. conversation은 `queue_start`로 202, 직접 생성은 기존 동기 경로(시작 행 ID는 409). `GET /api/projects/starts/{id}`, worker용 `process_start` 추가.
- `worker.py`: `_process_starts`를 루프 시작과 각 기획 작업 전에 실행.
- 프런트: `App.tsx:create`가 202면 tab draft operation에 `accepted`를 기록, `BusinessHome.tsx:Intake`가 준비 상태 표시·1.3초 폴링·완료 시 이동·실패 문구 표시. E2E helper `begin`의 URL 대기를 20초로.
- 문서: rules/backend.md(근거 절, 298행 서술 교체), rules/frontend.md, rules/infra.md, docs/spec/README.md.

## 설계 선택

- 클레임: 지시의 FOR UPDATE SKIP LOCKED 대신 기존 job과 같은 `pg_try_advisory_lock` 세션 잠금 사용. 재시작으로 `running`에 남은 행을 별도 stale 시간 없이 다시 잡을 수 있기 때문.
- 실패한 시작을 같은 payload로 다시 POST하면 잠금 없는 검사 후 queued로 되돌린다(프런트의 다시 시도 = 같은 버튼).
- worker 잠금 트랜잭션은 `lock_timeout 3s` 초과 시 queued로 되돌려 재시도(시도 횟수 상한 없음).
- LLM 선택·재정렬 캐시는 프로세스 메모리이므로 계산과 잠금 트랜잭션을 같은 worker 프로세스에서 이어 실행한다.

## 검증

- 실행: `python3 -m py_compile`(변경 backend·tests) 통과, `npx tsc -b --noEmit` 종료 0.
- 중간 실행(지시 변경 전, 격리 compose 프로젝트 kosa-test-convstart): 전체 pytest 1회 15 failed / 743 passed — 실패는 모두 테스트 호출부가 201을 기대한 것이었고 이후 수정. 수정 후 전체 재실행은 지시 변경으로 중단·미완료. `test_native_ui.py`의 2건(`test_publication_fixes_bundle_and_old_publication_needs_republish`, `test_new_check_keeps_completed_bundle_but_blocks_until_republished`)은 HEAD 별도 worktree에서도 실패하는 기존 실패. 격리 컨테이너·worktree는 정리함.
- 미실행: 수정 후 backend pytest, Playwright E2E(별도 검증 에이전트 담당).

## 인계

- 검증 에이전트: `make test` 또는 README 방식 pytest, `make e2e`(begin helper 사용 spec, pdf-planning, users, app-journey-regressions).
- 후속: [make-up-migrate](../2026-12-09-make-up-migrate/README.md)에서 대화 시작을 worker 안 별도 스레드로 옮겨 아래 첫 위험을 해소.
- 남은 위험(해소됨): live에서 모든 worker replica가 긴 기획 작업 중이면 시작 처리가 그만큼 늦어진다(루프 사이·작업 사이에서만 처리). 준비 상태 문단(`.intake-preparing`)에 전용 CSS 없음(다른 세션이 hplan.css 작업 중이라 손대지 않음).
