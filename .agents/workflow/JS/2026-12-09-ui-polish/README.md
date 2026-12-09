# 채팅·내용 확인·자료·기록 패널 디자인 정리

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(Opus) — 화면 확인, TSX·CSS 수정
- 요청·목표: 채팅·내용 확인·자료 패널에서 테마와 맞지 않거나 뜬금없는 요소를 지우고 맞춘다.
- 완료 조건: 예전 보라/녹색 테마 흔적과 기본 브라우저 모양이 사라지고, 중복·단독 요소가 정리된다.

## 판단·진행 요약

- 확인한 사실: 사이드 패널 일부 class(`.checklist-progress`, `.nav-dot`, `.version-line`, `.versions-list > button > span`)는 `styles.css`의 예전 색만 적용돼 있었고 `hplan.css`에서 덮어쓰지 않았다.
- 결정과 근거:
  - 내용 확인의 「업무 내용 확인 / IT 상세 검토」 토글은 IT 상세 검토 권한이 없으면 버튼 하나만 남아 뜬금없다. 이 경우 토글 전체를 숨긴다.
  - 자료 패널의 「IT 전달자료」「업무 연결 설정」은 다른 항목과 다른 정렬로 떠 있었다. 같은 행 형태(아이콘·화살표)로 맞추고, 업무 연결 설정은 `sources.manage` 권한이 있을 때만 보인다.
  - 상세 기획 차단 안내가 채팅 아래와 작업 화면에 같은 문구로 두 번 보였다. 채팅 패널이 열려 있으면 작업 화면 쪽 문구를 숨기고, 채팅 쪽 문구는 주황 경고 대신 중립 안내 박스로 바꾼다.
  - 화면 시안 확인의 결과 버튼에는 `secondary small`을 적용하고, 선택된 값은 파란 강조로 표시한다. details 기본 ▶ 표시는 꺾쇠로, 후속 조치 목록 글머리표는 연한 색으로 바꾼다.

## 변경 파일

- `PRJ/frontend/src/Review.tsx`, `App.tsx`, `Chat.tsx`, `DraftChecklist.tsx`, `hplan.css`
- `PRJ/frontend/tests/role-review-polling.spec.ts`, `planner-handoff-questions.spec.ts`: 숨긴 토글 버튼 대신 패널 제목으로 확인하도록 수정

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| worktree | `npx tsc --noEmit -p .` | 통과 | |
| 격리 ux1209 API + vite dev | 채팅·내용 확인·자료·기록 패널을 조회만 하며 Playwright 캡처 | 확인 | 전송·생성 없음 |
| scratch | 화면 시안 확인 체크리스트를 같은 class 마크업으로 렌더해 캡처 | 확인 | 해당 상태의 실제 데이터 없음 |
| — | Playwright E2E | 미실행 | 오늘은 테스트를 돌리지 않기로 함(시작했다가 중단, 격리 컨테이너 정리) |

## 인계

- 수정한 두 spec은 아직 실행하지 않았다. 다음 E2E 실행 때 확인이 필요하다.
