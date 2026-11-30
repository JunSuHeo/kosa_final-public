# 구현·검토 기록

- 날짜: 2026-11-30 (Asia/Seoul)
- 대표 기록: [작업 README](../README.md)
- 방식: 작업마다 새 에이전트가 구현하고 다른 에이전트가 검토했다. 단계가 끝나면 별도 에이전트가 전체를 검토했다. push·PR·배포·live 모델 호출은 하지 않았다.

## 1단계: 역할·배정·기획 공유

| 작업 | 커밋 | 검토 결과 |
| --- | --- | --- |
| DEVELOPER 역할 | `ccd735a` | 통과 |
| ADMIN 배정 | `b8ae162` | 통과. 시작 전부터 실패하던 `users.spec.ts` 테스트의 원인(계정을 바꿀 때 이전 계정의 배정이 잠깐 보임)을 재현하고 수정 |
| 공유 조회 API | `f8d81be`, `678643b` | v0 복원으로 첫 설명이 제목에 노출되는 문제 수정 후 통과 |
| 읽기 전용 화면 | `c6c25c1`, `5707c3d` | 이전 버전 흐름도가 잠깐 보이는 문제, 부족한 테스트, ID 경로 처리 수정 후 통과 |
| 단계 전체 | `afcef67` | 배포·복구 순서 안내와 다른 프로젝트 접근 차단 테스트를 보완한 뒤 통과 |

### 최종 검사 (`afcef67`)

| 검사 | 결과 |
| --- | --- |
| 격리 PostgreSQL backend 전체 | 127개 통과. 기존 StarletteDeprecationWarning 1개 |
| API 계약 검사 | 통과. 계약 3개와 예시 2개 |
| `npm ci`, web 빌드 | 통과 |
| 격리 DB/Auth·mock AI 전체 E2E | 93개 통과 |
| `git diff --check` | 통과 |

### 실행하지 않았거나 나중에 확인할 항목

- 실제 30초 타이머는 테스트하지 않았다. 같은 함수를 호출하는 화면 포커스 이벤트로 확인했다.
- 실제 Supabase, live 모델, 배포·롤백 절차는 실행하지 않았다.
- 배정된 사용자는 공유된 `updated_at`으로 작성자의 AI 대화가 끝난 시각을 짐작할 수 있다. 대화 내용은 공개되지 않는다. 이 값을 계속 공유할지는 사용자에게 확인한다.
- 목록 쿼리 최적화, 읽을 수 없는 저장 산출물의 개별 처리, 일부 추가 테스트는 나중으로 미뤘다. 최종 검토에서 현재 병합을 막는 문제는 없다고 판단했다.

### 실행 중 내린 결정

원래 결정, 이유, 틀렸을 때의 영향을 기록에서 그대로 옮겼다.

- Ruling: work in place on feat/developer-api-spec — user approved a feature branch, not a separate worktree — another session editing this checkout could overlap; agents must inspect status and preserve unrelated edits.
- Ruling: stage explicit task files, not the plan's broad directories — another session has edited this checkout — costs only longer git add commands.
- Ruling: Task 1 also runs users.spec.ts and supabase-accounts.spec.ts — developer1 and role fixtures affect them — costs extra E2E time.
- Ruling: run full E2E once at each plan's end, focused E2E per task — plan completion gate already requires full E2E — unrelated UI regressions may surface later.
- Ruling: keep each implementer model in its commit trailer — it identifies the model that wrote the commit — only commit metadata differs from the plan example.
- Task 3: Ruling: restoring v0 can put the generated first-idea title into a pending/confirmed prd.title — the spec forbids sharing conversation copies, so mask any prd.title equal to the normalized generated title as "제목 미정" in the list, detail (draft/confirmed) and revision responses, using one helper. Author snapshots and restore behavior stay unchanged. — an author or AI title that exactly matches the first idea line also shows as "제목 미정" until the plan is renamed, and the artifact title stays masked.
- Task 3: Ruling: list_sources must build explicit fields — the dispatch and spec require it — negligible cost.
- Task 4: Ruling: the raw shared ID and stale plans.read label enter fix round 1 — raw IDs can route shared requests to author APIs, and the label now misstates what the permission grants — small UI/test change only.
- Ruling: include accurate stage 1 role descriptions and the users.spec.ts cleanup in the final fix wave — both are small, and the descriptions would mislead administrators — stage 2 must restore the DEVELOPER API-spec wording.
- Ruling: defer unreadable-snapshot handling — no current write path causes it and responses fail closed — one unreadable artifact would make the whole plan detail fail with 500.
- Ruling: keep updated_at as the approved design specifies, and ask the user whether its timing may be shared — assigned viewers can infer when conversations finish, although no text is exposed.
- Ruling: defer the remaining final-review triage items — the reviewer found no current defect needing a fix before merge — later regressions or larger lists could be harder to diagnose or slower.

## 2단계와 3단계

2단계 Task 1~3은 1단계처럼 작업마다 에이전트가 구현하고 다른 에이전트가 검토했다. 토큰 사용량 때문에 사용자가 방식을 바꿔, 나머지는 에이전트 없이 한 세션에서 구현하고 직접 검토했다. 2단계 Task 4의 backend는 중단된 에이전트의 미완성 변경을 검토한 뒤 이어서 완성했다. **2단계 Task 4 이후 작업은 별도 에이전트가 검토하지 않았다.**

| 작업 | 커밋 |
| --- | --- |
| 명세 형식 | `02e0e13`, `8dd0ec1` |
| 작업 저장 | `6eef1c6`, `0a38b05` |
| AI 생성 worker | `908a53a`, `58659a4`, `03c784e`, `d47e152`, `4d462c1` |
| 개발자 전용 API | `18b0538` |
| 명세 화면 | `7cdd249` |
| 공통 경로 비교 | `4eca893` |
| Spring MVC XML | `abeaa52` |
| Spring Boot | `510bdf3` |
| FastAPI와 안내 | `0786166` |
| 최종 직접 검토 수정 | `eea2f7c` |

### 최종 검사

- `0786166`: backend 전체 313개, 계약 4개와 예시 3개, web 빌드, 전체 E2E 101개, `git diff --check`가 통과했다.
- 직접 검토에서 반복되는 상수, router 연결, XML import 때문에 분석이 제한 시간 안에 끝나지 않는 문제를 찾았다. 네 사례 모두 수정 전에는 10초를 넘겼고, 상한을 추가한 뒤에는 통과했다. 새 명세 위에 이전 요청 오류가 남을 수 있는 화면도 고쳤다.
- 수정 후: backend 전체(317개), web 빌드, API 명세 E2E 8개가 통과했다. 계약과 전체 E2E는 다시 실행하지 않았다. API 계약은 바뀌지 않았다.
- live 모델, 실제 Supabase, 실제 업무 저장소, 배포·롤백은 검증하지 않았다. 테스트는 격리 환경과 mock AI를 사용했다.

### 추가 결정과 남은 항목

- 전자정부프레임워크에서 자주 쓰는 Service·Repository 애노테이션 필터도 계산한다. 설계는 Controller·RestController 필터만 언급했지만, 그대로 두면 정상 컨트롤러도 모두 미확인이 된다. 두 애노테이션을 함께 쓰는 컨트롤러는 미확인이다. 필터 해석이 틀리면 확인 표시도 틀릴 수 있다.
- `mount`된 FastAPI 앱과 `import *`를 쓰는 파일은 확인하지 않는다. 실제 API도 미확인이 될 수 있다.
- 분석 상한을 넘으면 실제 API도 미확인이 될 수 있다.
- 저장소 갱신이 업무를 잠그고 있으면 승인이 기다릴 수 있다. fork와 승인이 겹치면 교착 상태가 생길 수 있지만 재현하지 않았다. 교착 상태가 되면 PostgreSQL이 한 트랜잭션을 롤백하고, 해당 요청은 실패할 수 있다. 기존 잠금 구조에도 있는 문제라 이번에는 바꾸지 않았다.
- 공유 `updated_at`으로 작성자의 AI 대화가 끝난 시각을 짐작할 수 있다. 계속 공유할지 사용자에게 확인한다.
- 분석에서 제외된 파일의 경로는 저장되지 않는다. 빠진 파일이 라우팅 동작을 바꾸는지까지는 알 수 없다.

### 2단계 실행 중 내린 결정

- Ruling: Task 2 also tests upgrading an existing DB from 009 to 010, runtime-role grants/RLS and revision preservation — the design requires upgrade checks and the new table bypasses migration 007's one-time grants — adds one focused migration test.
- Ruling: Task 4 restores "배정된 프로젝트의 기획과 API 명세를 조회합니다." — stage 1 intentionally removed it until this API exists — role text would otherwise omit the new permission.
- Ruling: Task 2 extends the rollout/rollback guidance to migration 010 — approval writes the new table, so new code needs it before starting — operators could otherwise start the API without the table.
- Ruling: use explicit file staging, in-place branch, per-model commit trailers and one full E2E run at the plan's end, as in plan 1 — same checkout and execution conditions — overlap and late regression risks remain as recorded there.
- Task 1: Ruling: cap feature IDs at 1..80 and assumption/open-question items at 1..1500 characters — the design leaves exact string limits to implementation and requires them to follow existing schema sizes — overlong AI results fail instead of being stored.
- Task 1: Ruling: worker must store a fixed Korean message for ApiSpecError (carried to Task 3) — validation messages are English and include AI-provided IDs — detailed validation causes stay out of developer-facing errors.
- Task 2: Ruling: store provider and model in every AI mode, like existing jobs/reviews, with NOT NULL columns — plan Task 4 expects the current model in mock mode, and Task 3 compares all pinned settings — no new configuration is needed.
- Task 2: Ruling: Task 3 first commits focused fixes to the account-preservation and DB constraint tests and removes ON CONFLICT DO NOTHING from approval enqueue — the required preservation check currently compares None with None, and silently keeping an old row would hide a broken invariant — unexpected conflicts now fail and roll back approval.
- Task 3: Ruling: include the queue exception type and a real conflict rollback test in fix round 1 — the brief requires the type, and the test protects the approval invariant — small test/log scope.
