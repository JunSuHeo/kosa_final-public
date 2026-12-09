# 검토 근거 Playwright 테스트 2건 기대값 갱신

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(커밋 전)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Codex(gpt-6.1-terra, medium, 원인 분석·읽기 전용), Claude(테스트 수정·검증)
- 요청·목표: `PRJ/frontend/tests/role-review-polling.spec.ts`의 실패 2건(349·374행) 원인을 찾고 고친다.
- 완료 조건: 두 spec 파일이 격리 vite preview + route mock에서 모두 통과.

## 확인한 사실

- 제품 회귀가 아니라 테스트 기대값이 오래됨. `fecc62b`에서 `RoleReview.tsx`가 코드 근거 버튼을 "코드 근거 상세 보기"로, 인용 근거 버튼을 항목 이름(`itemNames`, 예: "제품 목표")으로 표시하고, 위치 목록을 `<details id="role-code-evidence">` 안으로 옮겼다.
- 테스트는 경로 버튼(`src/order/OrderService.java:17–32`), "기존 업무 goal", region "검토 추가 근거 위치"를 찾다가 첫 `toBeVisible`에서 실패했다.

## 변경

- 349행: "코드 근거 상세 보기" 클릭 → details가 열리고 `#review-evidence-code-pack-1`이 포커스되며 경로·줄 범위를 포함하는지 확인. 인용 버튼 이름은 "기존 업무 제품 목표".
- 374행: 인용 버튼 이름만 "기존 업무 제품 목표"로 변경.
- 제품 코드 변경 없음.

## 검증

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `cd PRJ/frontend && npm run build && npx vite preview --port 5199 --strictPort` 후 `E2E_BASE_URL=http://localhost:5199 npx playwright test tests/role-review-polling.spec.ts tests/app-journey-regressions.spec.ts` | 51 passed | 실행, route mock |
| 전체 E2E(`scripts/e2e.sh`) | 미실행 | - |

## 인계

- 남은 작업 없음.
