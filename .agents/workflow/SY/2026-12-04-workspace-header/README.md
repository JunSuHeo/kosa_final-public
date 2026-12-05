# 산출물 상단 B안 적용

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI 에이전트·담당 범위: Codex, 산출물 상단 UI·문서·회귀 검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 사용자가 선택한 B안에 따라 상단을 탭과 상태·행동 두 줄로 정리해 기획 본문 공간을 확보한다.
- 완료 조건: 업무 안내·중복 단계/내보내기 안내·작성률을 제거하고, 탭을 소폭 축소한다. 초안/확인본/과거 버전 구분, 직접 편집, 검토 복귀, 확인 후 승인, 확인본 내보내기를 유지한다.
- 변경 범위: 프런트엔드 UI·관련 테스트·사용법 문서. 기존 미커밋 변경은 보존한다.

## 읽은 근거

- 루트 AGENTS.md, .agent-local.md, PRJ/AGENTS.md
- PRJ/rules/project.md, frontend.md, infra.md, PRJ/README.md
- PRJ/docs/spec/README.md의 확정/수정·내보내기 계약
- App.tsx, Documents.tsx, SharedProject.tsx, 스타일과 기존 화면 흐름 테스트
- 적용 스킬: caveman, web-design-guidelines, playwright. 계획 단계의 비교 시안은 visualize를 사용했다.

## 계획

1. 산출물 헤더와 PRD 도구줄을 정리하고, 조건부 경고·편집·버전·검토·내보내기 동선을 보존한다.
2. 현재 사용법을 문서에 반영하고 관련 회귀 시나리오를 갱신한다.
3. 프런트엔드 빌드와 격리 브라우저 검사로 레이아웃·주요 동작을 확인한다.

## 판단·진행 요약

- 확인한 사실: 상단 안내가 여러 줄로 반복되고, PRD 작성률은 내용이 비어 있지 않은 섹션 비율이다.
- 선택과 이유: B안 승인에 따라 일반 산출물 보기의 상시 헤더를 두 줄로 통합한다. 초안 내보내기 버튼은 숨기고 확인본을 선택하면 표시한다.
- 보존할 조건: 확인 사항 승인 절차, 편집 임시 저장 실패 알림, 과거 버전 복원, 모바일 검토 복귀, 다른 작업의 미커밋 수정.
- 구현 결과: 탭은 13px에서 12px로, 데스크톱 탭 높이는 52px에서 42px로 줄였다. 버전·직접 편집·검토 복귀를 한 줄에 통합했다. 모바일이나 조건부 안내가 길면 줄바꿈한다.
- 구현 결과: 첫 초안에서 없는 확인본 선택지와 내보내기를 숨긴다. 확인본이 있으면 전환한 뒤 해당 불변 버전만 내보낸다. PRD 작성률·항목 수는 공유 읽기 화면에서도 제거했다.
- 검증 전제: 실제 서비스 재시작·DB 변경·모델 호출은 수행하지 않았다. 테스트는 독립 Compose 프로젝트 `kosa-e2e-96hfo8vn`과 일회성 DB/Auth, mock AI 및 브라우저 API 모의 응답을 사용했다.

## 변경 파일

- `PRJ/frontend/src/App.tsx`: 상단 중복 안내·준비 점 제거, 초안 상태 표시, 버전·검토·편집 행동 통합, 확인본 내보내기 표시 조건.
- `PRJ/frontend/src/Documents.tsx`: PRD 작성률·항목 수 도구줄 제거. 이 파일의 기존 흐름도 변경은 보존했다.
- `PRJ/frontend/src/hplan.css`, `journey.css`: 탭·상태 줄 크기, 선택된 버전 구분, 모바일 복귀 버튼·터치 영역·과거 버전 표시.
- `PRJ/frontend/tests/app-journey-regressions.spec.ts`: 두 줄 배치와 본문 시작 위치, 승인 없는 검토 진입, 확인본 버전 내보내기 검사. 빈 확인본의 직접 URL 진입 회귀를 유지했다.
- `PRJ/frontend/tests/workflow-review.spec.ts`: 첫 초안에 없는 확인본 선택지가 표시되지 않는 동작 반영.
- `PRJ/rules/frontend.md`, `PRJ/README.md`: 상단 구성과 확인·내보내기 사용법.
- 이 작업 README와 SY 목록: 목표·구현·검증·인계 기록.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | 관련 소스·테스트 정적 확인 | 완료 | 실행 검증은 구현 후 진행 |
| PRJ/frontend | `npm run build` | 통과 | TypeScript·Vite 빌드 종료 코드 0. 최종 서식 정리 후 재실행도 통과 |
| PRJ | `sh scripts/e2e.sh tests/workflow-review.spec.ts tests/studio.spec.ts tests/app-journey-regressions.spec.ts tests/workspace-layout.spec.ts tests/workspace-width.spec.ts tests/shared-projects.spec.ts` | 통과 | 61 passed, 5.9m. 별도 DB/Auth·mock AI 및 page.route 모의 API 사용. 임시 브라우저 라이브러리 경로와 npm 캐시를 환경변수로 전달 |
| 저장소 루트 | Playwright CLI의 전용 브라우저 세션에서 가상 기획 응답으로 적용 화면 캡처 | 통과 | 1440×1000 데스크톱과 390×844 모바일 확인. 모바일 문서 폭 390px, 가로 넘침 없음. 캡처 가독성을 위해 브라우저에만 한글 글꼴을 적용 |
| 저장소 루트 | `git diff --check` 및 제거 문구 검색 | 통과 | 공백 오류 없음. 요청한 업무 안내·작성률·중복 다운로드 안내 문구가 서비스 소스에 남지 않음 |

## 단계별 인계

- 조사: 상단 안내 다섯 줄의 책임과 승인·확인본 내보내기 계약을 확인했다. 사용자가 두 비교 시안 중 B안을 선택했다.
- 구현: 상시 안내를 두 줄로 정리하고, 오류 알림·질문 평가·편집 보호·검토 승인 절차는 조건에 맞게 유지했다.
- 검증: 빌드, 61개 브라우저 회귀, 데스크톱·모바일 캡처를 확인했다. 실제 Supabase·실제 모델 호출이나 운영 배포 검증을 수행한 결과는 아니다.

## 결과·인계

- 완료 내용: B안 UI·문서·테스트 반영과 격리 검증 완료. 기존 다른 작업의 미커밋 변경은 보존했다.
- 미확인·남은 작업: 요청 범위의 코드 작업은 완료했다. 실행 중 서비스에 대한 배포·재기동은 수행하지 않았다.
- 캡처: [데스크톱](../../../../output/playwright/header-implemented.png), [모바일](../../../../output/playwright/header-implemented-mobile.png). 가상 기획 데이터이며 제품 데이터는 아니다.
- 다른 에이전트 기록: 해당 없음.
