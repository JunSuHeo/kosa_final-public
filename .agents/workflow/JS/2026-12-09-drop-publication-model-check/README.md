# 게시 업무 대화 시작의 게시 모델 일치 검사 제거

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(커밋·PR 전)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·검증)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 게시본에 고정된 공급자/모델과 현재 서버 AI 설정이 달라도 게시 업무를 홈에서 선택해 대화를 시작할 수 있게 한다.
- 완료 조건: 관련 backend pytest, 프런트 타입체크·빌드, Playwright spec 통과 여부를 구분해 보고한다.
- 변경 범위: `PRJ/backend/app/source_api.py`, `PRJ/backend/app/main.py`, `PRJ/frontend/src/BusinessHome.tsx`, 테스트, 문서.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·frontend.md, docs/spec/README.md 업무 게시 절.

## 결정 근거

- 사용자가 로컬에서 `LLM_PROVIDER`를 openai에서 openrouter로 바꾼 뒤 게시한 업무(greating)가 "연결 준비 필요"로 막혔다.
- 사용자가 결정: 게시 모델과 현재 모델의 일치 검사를 제거한다.
- 트레이드오프: 게시 때 동의한 공급자와 다른 공급자로 코드 발췌가 전송될 수 있다. 사용자가 알고 선택했다.
- 유지한 것: 게시 `consent_scope`, 원본 UI 준비 검사, 기존 프로젝트·job이 생성 시 모델에 고정되어 다른 설정으로 재개하지 않는 규칙(`require_code_consent`).
- 대안: 게시 시 모델 일치 대신 재게시 안내만 표시. 사용자가 제거를 택했다.

## 변경

- `source_api.published_snapshot`: 게시본 모델과 `model_consent()` 비교(409) 제거.
- `main.create_project`(conversation): `code_model_consent`를 현재 `model_consent()`(mock이면 없음)로, 동의 범위는 publication 값으로 고정. 게시본 모델로 고정하면 이후 `require_code_consent`가 409를 내기 때문이다.
- `BusinessHome.sourceAvailable`: health·published_model 비교 제거, 인자 `health` 삭제(호출부 3곳).
- 테스트: `test_model_scope_must_be_republished_and_safe_design_contract`를 `test_publication_model_change_still_starts_conversation_with_current_model`(모델이 바뀐 뒤에도 시작되고 `code_model_consent`가 현재 모델로 기록, 기존 프로젝트는 409 유지)과 `test_safe_design_contract`로 분리. 프런트 spec에는 불일치를 기대하는 항목이 없어 변경 없음.
- 문서: `PRJ/docs/spec/README.md`, `PRJ/README.md`, `PRJ/rules/backend.md`, `PRJ/rules/frontend.md`.

## 검증

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `cd PRJ && docker compose -p kosa-dropmodel-test --profile test run --build --rm test uv run --frozen pytest -q <관련 8개 파일>` | 153 passed | 격리 PostgreSQL, mock |
| `cd PRJ && docker compose -p kosa-dropmodel-test --profile test run --rm test`(전체) | 748 passed, 5 skipped | 격리 PostgreSQL, mock |
| `cd PRJ/frontend && npm run build`(tsc -b + vite) | 통과 | 정적 |
| `npx playwright test tests/role-review-polling.spec.ts tests/app-journey-regressions.spec.ts`(vite preview 5199, 경로 mock) | 49 passed, 2 failed | 부분. 실패 2건은 변경 전(git stash)에도 같은 2건이 실패: role-review-polling.spec.ts 349·373행(검토 근거 위치 표시), 이 변경과 무관 |
| `scripts/e2e.sh` 전체 E2E | 미실행 | - |

서비스(planning-studio-supabase)·서비스 DB는 사용하지 않았다. 테스트 Compose 프로젝트는 `down -v`로 정리했다.

## 인계

- 남은 것: role-review-polling 2건의 기존 실패 원인 미조사. 커밋·push·PR은 하지 않았다.
- 모델을 바꾸면 이미 만든 프로젝트는 계속 409이며 새 대화를 시작해야 한다.
