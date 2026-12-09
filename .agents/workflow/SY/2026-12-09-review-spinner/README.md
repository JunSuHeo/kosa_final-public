# 내용 확인 스피너

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI 에이전트·담당 범위: Codex, 구현·검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 내용 확인의 진행 막대를 원형 스피너로 교체한다.
- 완료 조건: 검토 목록 준비와 초안 재검증 시 안내 문구 옆에 스피너가 표시되고 작업이 끝나면 사라진다.
- 변경 범위: 초안 검토 목록의 로딩 표시와 프런트엔드 안내.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/frontend.md
- PRJ/docs/spec/README.md의 내용 확인, DraftChecklist.tsx, workflow-review.spec.ts

## 계획

1. 기존 스피너를 사용해 두 진행 막대를 교체한다.
2. 프런트엔드 빌드와 브라우저의 로딩 전환을 확인한다.

## 판단·진행 요약

- 준비 중과 재검증 중의 진행 막대 두 개를 기존 `LoaderCircle`과 `spin` 스타일로 교체했다. 상태 문구는 기존 `role="status"`에서 전달한다.
- 기본 Node 12 대신 설치된 Node 22로 빌드했다. Linux Chromium은 기존 공유 라이브러리 경로를 지정한 뒤 실행했다.

## 변경 파일

- `PRJ/frontend/src/DraftChecklist.tsx`, `PRJ/frontend/src/styles.css`: 안내 문구 옆에 스피너를 배치했다.
- `PRJ/rules/frontend.md`: 로딩 표시 설명을 갱신했다.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend/ | Node 22에서 `npm run build` | 통과 | 종료 코드 0 |
| /tmp | Playwright CLI, 격리 Vite 및 mock API | 통과 | 검토 질문 준비와 초안 재검증 중 스피너 표시·회전, 완료 후 제거 확인 |
| 저장소 루트 | `git diff --check` | 통과 | 종료 코드 0 |

## 결과·인계

- 두 상태에서 진행 막대 대신 원형 스피너를 표시한다. 실제 서비스 및 Compose 통합 테스트는 실행하지 않았다.
