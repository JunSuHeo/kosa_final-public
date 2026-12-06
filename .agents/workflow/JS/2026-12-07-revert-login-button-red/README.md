# 로그인 버튼 빨간색 변경 원복

## 목표·완료 조건
- PR #59(로그인 제출 버튼 배경 빨간색)를 원복해 main에 병합한다.
- 완료 조건: CSS·명세 문구·테스트 단언이 #59 이전 상태로 돌아가고 프론트엔드 빌드가 통과한다.

## 변경
- `git revert -m 1 b9d670f`(PR #59 병합 커밋) — 충돌 없음.
  - `PRJ/frontend/src/hplan.css`: `.login-submit:enabled` 빨간 배경·hover 규칙 제거
  - `PRJ/docs/spec/README.md`: 빨간 버튼 명세 문장 제거
  - `PRJ/frontend/tests/login.spec.ts`: 버튼 색·포커스·로딩 상태 단언을 #59 이전으로 복원

## 검증
- 실행: `npm ci && npm run build`(PRJ/frontend) 통과.
- 미실행: Playwright e2e(`login.spec.ts`) — 백엔드 실행이 필요해 이번에는 돌리지 않음.

## 인계
- 남은 작업 없음.
