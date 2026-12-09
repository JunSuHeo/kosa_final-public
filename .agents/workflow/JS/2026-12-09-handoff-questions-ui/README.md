# 현업 내용 확인의 IT 질문 카드 개선

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 구현 완료(미커밋)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(Opus) — 화면 구성·CSS 수정, mock API 캡처 확인
- 요청·목표: 현업이 IT 질문에 답하는 화면(`PRJ/docs/내용확인.png`)에서 입력칸이 문장 사이에 끼어 있고 무엇을 적어야 할지 알 수 없는 문제를 개선한다.
- 완료 조건: 질문마다 종류·질문·답하는 방법·입력칸이 차례로 보이고, 카드가 내용 확인 스크롤 안에서 함께 스크롤된다.

## 판단·진행 요약

- 확인한 사실:
  - `PlannerHandoffQuestions`는 label 안에 질문 문장과 textarea를 inline으로 넣어 문장 중간에 입력칸이 끼었다.
  - 백엔드 질문 문장(`handoff.py`)은 `초안 가정:`, `다음 업무 규칙을 확정해 주세요.` 같은 머리말을 그대로 붙여 보낸다.
  - 카드는 스크롤 영역(`.review-content`) 밖에 있어 패널 아래쪽을 차지했다.
- 결정:
  - API는 바꾸지 않는다. 화면에서 머리말을 떼어 질문 종류 태그(확인이 필요한 가정 / 업무 규칙 확정 / 정해야 할 기준 / 기준 변경 요청 / 질문)로 바꾸고, 종류별 안내 문구와 예시 placeholder를 붙인다.
  - 카드를 `ChangeReview`의 스크롤 영역 안, 안내 문단 바로 아래로 옮긴다.
  - 번호, 답변 수(`n/m건 답변`)를 보여 준다. 기존 버튼 이름·API 요청 본문은 그대로 둔다.

## 변경 파일

- `PRJ/frontend/src/PlannerHandoffQuestions.tsx`, `Review.tsx`, `hplan.css`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| worktree | `npx tsc --noEmit -p .` | 통과 | |
| vite dev + Playwright 스크립트 | 기존 spec과 같은 mock API로 질문 4건을 넣고 캡처 | 확인 | 실제 서비스 데이터 아님 |
| — | `tests/planner-handoff-questions.spec.ts` | 미실행 | 오늘은 테스트를 돌리지 않기로 함. label 연결·버튼 이름은 유지해 기존 선택자와 맞춤 |
