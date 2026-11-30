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
