# 현업 내용 확인 화면에서 IT 전용 내용 숨기기

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료(빌드 검증까지, 화면·테스트 미실행)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·문서). 프런트엔드만.
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 현업 초안 내용 확인 화면에는 현업이 확인할 내용만 보이게 하고 IT 후속 조치(`screen_actions`)를 숨긴다. 데이터 저장과 IT 인계 검토·PDF 표시는 그대로 둔다.
- 완료 조건: 현업 화면에서 IT 조치 목록·건수 문구가 사라지고, `npm run build`(tsc + vite)가 통과한다.
- 변경 범위: `PRJ/frontend/src`, `PRJ/rules/frontend.md`. 백엔드 변경 없음.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/frontend.md
- PRJ/frontend/src/DraftChecklist.tsx, Review.tsx, App.tsx, ScreenActions.tsx, HandoffReview.tsx, types.ts

## 계획

1. DraftChecklist에서 ScreenActions·건수 문구·IT 안내 문구 제거 → 소스 확인
2. Review·App의 확정본용 ScreenActions와 `confirmedActions` prop 제거 → tsc
3. frontend.md 갱신
4. `npm run build`

## 판단·진행 요약

- 확인한 사실: `ScreenActions.tsx`는 `HandoffReview.tsx`가 쓰므로 유지한다. `confirmedActions`는 Review에서만 쓰여 prop과 import를 함께 지웠다. `ScreenOutcome`은 passed/failed/unverified 세 값이다.
- 선택과 이유: 화면 시안 확인 구역은 현업이 시안을 직접 시험하므로 유지하고 문구만 현업 용어로 바꿨다. 결과가 없으면 "확인 전"으로 표시한다.
- 실패·대안·범위 변경: 없음.

## 변경 파일

- PRJ/frontend/src/DraftChecklist.tsx: ScreenActions 렌더·import, actionCount 분기, 승인 버튼의 IT 조치 건수 문구 제거. 시안 확인 안내·요약 라벨을 현업 용어로 변경.
- PRJ/frontend/src/Review.tsx: 확정본 보기의 ScreenActions, `confirmedActions` prop, 사용하지 않게 된 import 제거.
- PRJ/frontend/src/App.tsx: `confirmedActions` prop 전달 제거.
- PRJ/rules/frontend.md: 현업 화면은 IT 조치를 표시하지 않고 IT 인계 검토·PDF에서만 보인다는 설명 추가.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend | `npm run build` | 통과(종료 코드 0, 1786 modules, built in 1.14s) | 정적 확인(tsc + vite) |
| PRJ/frontend/tests | 변경한 문구 rg 검색 | 참조 없음 | 정적 확인 |
| - | Playwright·백엔드 테스트·서비스 | 미실행 | 지시에 따라 실행하지 않음 |

## 결과·인계

- 완료 내용: 위 변경.
- 미확인·남은 작업: 실제 화면 확인과 e2e 테스트는 하지 않았다. 확정 시 `screen_actions`가 계속 저장되는지는 백엔드를 바꾸지 않았으므로 기존 동작을 따른다(실행 확인 없음).
