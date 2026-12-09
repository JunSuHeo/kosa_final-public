# 현업 작성자 화면에 IT 질문 답변 카드 추가

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 진행 중
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(조사·지시·검토), dev-sonnet(프론트엔드 구현·검증)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: IT 상세 검토(개발 인계)에서 현업 판단 대기로 남은 질문에 현업 작성자(USER1·USER2)가 답할 화면이 없다. 작성자 화면의 "업무 내용 확인"에 질문 카드를 보여 주고 답변으로 수정안을 만들거나 기존 기준 유지를 기록하게 한다.
- 완료 조건: 최신 확정본을 보는 현업 작성자에게 handoff 질문 카드가 보이고, 답변 → 수정안 생성, change_request 조치의 기존 기준 유지가 동작한다. 질문이 없거나 편집 권한이 없거나 과거 버전이면 카드가 없다. 기존 IT 상세 검토·공유 화면 동작은 그대로다. 타입 검사·관련 테스트 통과.
- 변경 범위: PRJ/frontend (Review.tsx 주변), 필요 시 테스트와 PRJ/rules/frontend.md

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/frontend.md:225, docs/spec/README.md:234
- 화면: frontend/src/App.tsx:1141(canViewItReview = ADMINISTRATOR·DEVELOPER), Review.tsx:441-470, HandoffReview.tsx:75-77·141-144, SharedProject.tsx:242(canAnswer=false)
- API: backend/app/main.py:1430(GET handoff, 작성자), 1445(decision: keep_policy는 작성자 허용), 1458(answers, 작성자)

## 판단·진행 요약

- 확인한 사실: 백엔드는 작성자의 질문 조회·답변·기존 기준 유지를 이미 허용한다. 화면에서 IT 상세 검토 탭이 개발자·관리자에게만 보여 USER 작성자는 진입 경로가 없다(문서 계약과 불일치).
- 결정: 사용자 선택 1안. 현업 "업무 내용 확인"에 질문 카드를 추가한다. 개발자용 IT 상세 검토와 권한 설계는 바꾸지 않는다. 백엔드 변경 없음.
- 대안: IT 상세 검토 탭을 현업에게 공개(기술 내용 노출), 개발자 대리 결정(권한 설계 변경) — 채택하지 않음.

## 변경·검증·인계

- 변경: PRJ/frontend/src/PlannerHandoffQuestions.tsx 신설(질문 답변 → POST answers 후 수정안 이동, 미검증 change_request 조치의 기존 기준 유지 = decision keep_policy, 이유 입력 필수), Review.tsx의 업무 내용 확인 아래에 조건부 렌더(확정본·proposal 없음·최신 버전·canEdit !== false), tests/planner-handoff-questions.spec.ts 추가, PRJ/rules/frontend.md 한 문장 갱신. 백엔드·HandoffReview 변경 없음.
- 검증(실행): npx tsc -b 통과, npm run build 통과, 별도 vite 포트(5199)에서 mock API Playwright planner-handoff-questions.spec.ts 3건·role-review-polling.spec.ts 13건 통과. 서비스·DB·Compose 미사용.
- 미실행: 실제 스택 격리 E2E(scripts/e2e.sh), 실제 백엔드 연동 확인.
- 인계: 기존 기준 유지는 백엔드가 근거 문장을 필수로 요구해 이유 입력란을 둠. 개발자·관리자 작성자는 IT 상세 검토와 같은 질문이 함께 보인다.

## 후속: 같은 문장 중복 제거

- 문제: 백엔드가 questions["change:{n}"] = items[n].change_request 로 보내 같은 문장이 질문과 "기존 기준 유지" 블록에 두 번 보였다.
- 변경: PlannerHandoffQuestions.tsx에서 키가 change:{n}이고 items[n]이 미검증 change_request면 한 블록(조치 제목, 질문+답 입력란, 이유 입력란, 기존 기준 유지 버튼)으로 합쳤다. "보완 답변으로 수정안 만들기"는 카드 하단 하나, 모든 질문 답 필요 조건 유지. API·조건·권한 변경 없음. 짝 없는 질문·조치는 기존 표시 그대로.
- 검증(실행): npx tsc -b, npm run build 통과. 별도 vite 포트 5199에서 planner-handoff-questions.spec.ts 4건(신규 1건: 같은 문장 1회 표시) 통과. 서비스·DB·Compose 미사용.
