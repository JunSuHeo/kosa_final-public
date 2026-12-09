# 화면 질문 반복 줄이기(서버 화면 확정·같은 질문 1회 재질문)

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료(커밋·push·PR 안 함)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(Opus) — 원인 판정, 구현, 재현 테스트, 격리 테스트 실행
- 관련 기록: [페르소나 사용성 테스트 2차](../2026-12-09-persona-usability-test-run2/report.md)
- 브랜치/worktree: `js/dedupe-screen-questions-2026-12-10`(origin/main `091b1f7` 기준)
- 요청·목표: 2차 테스트에서 "지금 쓰는 어느 화면을 바꾸면 될까요?"(P1 4번, P4 2번, P3 1번)와 "새 화면은 지금 쓰는 어느 화면을 참고할까요?"(P6)가 같은 답 뒤에도 반복된 문제를 개선안 1(서버가 화면 답을 직접 확정)과 2(같은 질문 최대 1회 재질문)로 줄인다. 보기 정리·프롬프트 새 버전은 범위 밖이다.
- 완료 조건: 실제 기록을 고정 입력으로 한 재현 테스트에서 변경 전 코드가 기록된 질문을 그대로 재현하고 변경 후 반복이 줄어든다. 격리 test DB에서 백엔드 테스트가 기존과 같은 결과다.
- 변경 범위: `PRJ/backend/app/business_readiness.py`, 새 테스트·fixture, `PRJ/rules/backend.md`, `PRJ/docs/spec/README.md`. 프롬프트·worker·migration은 바꾸지 않았다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md, PRJ/docs/spec/README.md(첫 상세 생성 readiness 절)
- `app/business_readiness.py`(check·discussion_readiness), `app/worker.py`(discuss와 readiness 단계), `app/main.py`(답변 API가 `제목\n답변: …` 메시지와 `partial.decisions`를 저장), `app/planning_pipeline.py`(wait_questions), `frontend/src/Chat.tsx`(대화 질문 답도 `제목\n답변: …` 메시지로 전송)
- 격리 스택 `ux1209` DB(읽기 전용, `default_transaction_read_only=on`): P1=mes11 둘째 기획, P3=mes13 둘째, P4=mes14 둘째, P6=mes16의 메시지와 discuss/generate job partial

## 계획

1. 격리 DB 기록으로 반복 경로(A 서버 재질문 / B AI 자체 재질문) 판정 → 메시지·partial 대조
2. 실제 메시지·AI 출력을 fixture로 추출, 변경 전 코드가 기록을 재현하는지 확인 → 재현 스크립트
3. 개선안 1·2 구현 → 같은 fixture로 변경 후 횟수 비교
4. 격리 test DB에서 백엔드 테스트 → `docker compose --profile test`(별도 Compose 프로젝트)

## 판단·진행 요약

### 원인 판정: A(서버 재질문)

- 반복된 질문은 모두 서버 고정 문구(`check()`가 만드는 key `target_screen`/`reference_screen`, 고정 설명, `reference_options`의 보기)였다. 기록된 보기가 그 job의 원본 후보로 계산한 `reference_options`와 같다.
- generate job은 AI 원출력(`partial.readiness_N`)이 남아 있어 직접 확인했다. 모든 회차에서 AI는 질문 없이 화면 결정만 냈고 서버 검증이 실패했다.
  - P6: 참고 화면 ID는 세 회차 모두 맞았다(`작업지시 등록`). 인용이 `"답변: 작업지시 등록"`, `"아까 작업지시 등록 화면이라고 했는데요. 그 화면 그대로 참고하세요."`여서 `resolve_reference` 정확 일치에 실패해 두 번 다시 물었다. 세 번째 `"작업지시 등록"`에서 통과했다.
  - P1: AI가 원본 후보에 없는 ID(`WorkOrderEntryPage detail`, `WorkOrderEntryPage`)를 두 번 골라 `not source`로 다시 물었다. 사용자는 매번 후보에 있는 `작업지시 등록`을 답했다. 세 번째에 AI가 그 ID를 골라 통과했다.
- discuss job은 worker가 `readiness`를 pop한 뒤 저장해 원출력이 없다. 기록된 질문이 서버 고정 문구·보기여서 같은 A 경로로 판정했다(P1 2회, P4 2회, P3 1회, P6 1회).
- B(AI가 같은 질문을 스스로 다시 냄)는 기록에서 찾지 못했다. AI의 자체 화면 질문(P1 "‘특이사항’ 입력란을 어느 화면에…", P4 "‘비고’ 칸을 추가할 화면은…", P6 "새 승인 목록 화면은 어떤 화면 구성을…")은 각 1번이었다.
- 기록 기준 서버 고정 화면 질문 수: P1 4, P3 1, P4 2, P6 3. P6은 AI 자체 참고 화면 질문 1번을 더하면 4번이다(보고서의 "5번"은 에이전트 기록의 체감 횟수다).

### 선택과 이유

- 화면 답은 메시지의 `제목\n답변: 답` 형식에서 읽는다. 대화 단계(Chat.tsx)와 상세 생성 답변(`main.py`, `partial.decisions[].content`)이 같은 형식이라 저장 형태를 바꾸지 않았다. 상세 생성 회차에서는 `decisions[].questions`의 key가 `target_screen`/`reference_screen`인 AI 질문의 답도 포함한다.
- 해석(`resolve_screen`): 기존 정확 일치(제목·경로·ID) 뒤 공백·따옴표·문장부호·"답변:"·"화면"·끝의 종결어미(이에요/예요/이요/입니다/에요/요/임)를 뺀 답에 들어 있는 가장 긴 제목이 화면 하나일 때만 확정한다. 카탈로그(`reference_screens`) 전체에서 유일해야 하고 확정 화면은 그 job의 원본 후보에 있어야 한다. AI의 참고 화면 인용 검사도 같은 해석을 쓴다(인용이 사용자 메시지에 있고 거부 표현이 아닌 기존 조건은 유지).
- 확정값 우선 범위: 브리프의 기본안(AI 결정이 확정값과 다르면 확정값 우선)을 **AI 결정이 검증에 실패한 경우로만** 적용했다. 유효한 AI 결정까지 확정값으로 바꾸면 사용자가 뒤에 자유 입력으로 화면을 바꾼 경우를 서버가 구분하지 못해 조용히 되돌리고, 원본 요소 변경(`native_changes`)은 AI가 고른 화면의 요소 ID에 묶여 있어 다른 화면으로 옮기면 맞지 않는다. 같은 종류 결정이 여러 개면 어느 것을 바꿀지 알 수 없어 바꾸지 않고 기존대로 묻는다. 바꾼 결정에 다른 화면의 요소 변경이 있으면 기존 `UNSUPPORTED_CHANGE` 사유로 멈춘다(질문 반복은 아님).
- 같은 질문 1회 재질문: AI 질문은 같은 key(상세 생성 결정 기록) 또는 공백·문장부호를 뺀 같은 제목(메시지)으로 **두 번** 결정 답을 받았으면 거른다(처음 질문 + 1회 재질문 허용). 화면이 확정되면 AI의 `target_screen`/`reference_screen` 질문도 거른다. 남은 질문이 없으면 새 사유 `REPEATED_ANSWER`로 멈춘다.
- 화면 질문: 답 0~1개 → 기존 고정 질문(처음 + 1회 재질문), 해석 안 된 답 2개 → 답의 낱말이 제목에 든 원본 후보(카탈로그에서 제목 유일, 최대 4개)로 좁힌 질문 1번("말씀하신 화면이 다음 중 어느 것인가요?"/"참고할 화면이 다음 중 어느 것인가요?", key는 그대로), 좁힌 질문에도 해석 실패 또는 후보 없음 → `REPEATED_ANSWER`. 새 문구는 이 사유 하나와 좁힌 질문 제목·설명뿐이다.
- `discussion_readiness()`도 이전 상세 생성 결정의 답한 key에 더해 정규화한 제목이 같은 질문을 거른다.

### 실패·대안·범위 변경

- discuss의 AI 원출력이 없어 fixture에서 서버 고정 질문이 나온 discuss 호출은 "원본 후보 밖 화면을 고른 결정"으로 재구성했다(`ai_reconstructed: true`). 기존 화면(`target_screen`)은 실패 조건이 `not source` 하나라 원출력 ID와 무관하게 결과가 같다. 다만 원출력에 요소 변경이 있었다면 변경 후 결과가 질문이 아니라 `UNSUPPORTED_CHANGE`일 수 있다. P6 대화 단계의 참고 화면 실패는 원출력 인용을 몰라 변경 후에도 질문이 나오도록 보수적으로 재구성했다.
- generate 회차는 원본 후보(`native_ui_context`)가 회차마다 다시 만들어지지만 마지막 것만 남아 모든 회차에 같은 후보를 썼다. 변경 전 코드 재생 결과가 기록된 질문과 모두 일치해 이 근사가 판정에 영향을 주지 않음을 확인했다.
- discuss 원출력 보존(예: `partial`에 readiness 원본 저장)은 이번 범위 밖이다. 원인 재판정이 다시 필요하면 검토한다.

## 변경 파일

- `PRJ/backend/app/business_readiness.py`: `REPEATED_ANSWER`, `SCREEN_QUESTIONS`, `question_title`·`screen_text`·`resolve_screen`·`screen_answers`·`unrepeated`·`screen_question` 추가. `check()`에서 화면 답 확정·실패 결정 대체·AI 질문 거르기·좁힌 질문/사유. `discussion_readiness()` 제목 기준 거르기.
- `PRJ/backend/tests/test_screen_question_replay.py`(새): 기록 재현(P1·P3·P4·P6), 확정값 대체, 재질문→좁힌 질문→사유, AI 질문 두 번 답 후 거르기, 답 정규화.
- `PRJ/backend/tests/fixtures/ux1209_screen_questions.json`(새): 위 네 기획의 사용자 메시지, 호출별 원본 후보 ID, AI 원출력(또는 재구성 표시), 실제로 나간 질문 제목, 고정 원본 카탈로그(id·title·path). 계정·토큰·DB 식별자·응답 ID는 넣지 않았다.
- `PRJ/rules/backend.md`, `PRJ/docs/spec/README.md`: 화면 답 확정과 같은 질문 1회 재질문 규칙.

## 재현 결과(실제 모델 호출 없음)

같은 fixture를 변경 전 `origin/main`의 `business_readiness.check`와 변경 후 코드에 흘렸다. 변경 후에 더는 묻지 않게 된 질문에 대한 답 호출(사용자가 보내지 않았을 메시지)은 건너뛰고 그 메시지도 이후 입력에서 뺐다.

| 페르소나 | 기록(실제) | 변경 전 코드 재생 | 변경 후 | 변경 후 남은 질문 |
| --- | --- | --- | --- | --- |
| P1 바꿀 화면 | 4 | 4(기록과 호출별 일치) | 1 | 대화 단계 첫 질문. 답 "작업지시 등록"이 확정돼 이후 대화·상세 생성 회차가 통과 |
| P3 바꿀 화면 | 1 | 1(일치) | 1 | 답 "방금 말한 생산 분석 화면이요…"는 원본 후보에 생산분석 화면이 없어 확정 불가(기존과 같음) |
| P4 바꿀 화면 | 2 | 2(일치) | 1 | 첫 질문 뒤 답 "발주등록" 확정으로 두 번째 질문 없음 |
| P6 참고 화면 | 3(+AI 자체 1) | 3(일치) | 1(+AI 자체 1) | 대화 단계 질문(보수적 재구성). 상세 생성 첫 회차가 확정 화면으로 통과 |

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 격리 DB `ux1209-db-1` | `docker exec … psql`(`PGOPTIONS=-c default_transaction_read_only=on`) SELECT만 | 실행 | 스택 재시작·재빌드·수정 없음. 서비스 DB·공용 Supabase 미접속 |
| `PRJ/backend` | 변경 전 모듈(`git show origin/main:…`, 세션 임시 폴더)과 변경 후 모듈로 fixture 재생 스크립트 | 실행, 위 표 | 변경 전 재생이 네 기획의 호출별 질문·사유 기록과 모두 일치 |
| `PRJ/` | `STUDIO_COMPOSE_PROJECT=dedupe1210-test docker compose --profile test run --build --rm test uv run --frozen pytest -q tests/test_screen_question_replay.py tests/test_business_readiness.py tests/test_business_planning.py tests/test_planning_pipeline.py tests/test_native_ui.py tests/test_question_feedback.py` | 89 통과, 3 실패 | 실패 3건은 `test_native_ui.py` 게시·재게시 테스트로 origin/main에서도 같은 3건 실패(아래) |
| `PRJ/` | 같은 방식으로 전체 `pytest -q` | 762 통과, 5 skip, 4 실패 | 실패 4건(`test_attachments` 1, `test_native_ui` 3)은 origin/main 사본(`git archive`, 프로젝트 `dedupe1210-base`)에서도 같은 4건 실패(754 통과). 변경 후 증가 8건은 새 테스트 |
| `PRJ/backend` | `uv run --frozen python -m pytest -q --noconftest tests/test_screen_question_replay.py`(DB 없는 순수 함수 테스트) | 8 통과 | 종결어미 정규식의 중복 항목 정리 뒤 재실행 |
| `PRJ/` | 정규식 정리 뒤 격리 test DB에서 `test_screen_question_replay`·`test_business_readiness`·`test_business_planning`·`test_planning_pipeline`·`test_question_feedback` | 77 통과 | 최종 코드 기준 |
| - | 실제 모델 호출·라이브 대화 재검증 | 미실행 | 사용자 확인 필요 |

테스트 뒤 두 Compose 프로젝트(`dedupe1210-test`, `dedupe1210-base`)는 `down -v`로 정리했다. 빌드 이미지는 남아 있다.

## 결과·인계

- 완료 내용: 서버가 화면 질문 답을 확정해 같은 화면을 다시 묻지 않고, 같은 질문은 한 번만 다시 묻는다. 기록 재생에서 P1 4→1, P4 2→1, P6 3→1, P3 1→1.
- 남은 위험·라이브 재검증 지점:
  - 확정값이 검증 실패한 AI 결정을 대체한다. P4처럼 사용자가 뒤에 AI 질문으로 다른 화면(발주 입력 화면)을 고르고 그 화면이 원본 후보에 없으면, 앞서 답한 `발주등록`으로 시안을 만든다(기존에는 같은 질문을 다시 물었고 사용자는 같은 답을 했다). 라이브에서 시안 화면 이름이 사용자의 기대와 맞는지 확인 필요.
  - 원본 후보 선택 자체의 한계는 그대로다. P1은 실제로 원한 작업지시 입력 화면(`WorkOrderEntryPage`)이 후보에 없었고, P3은 생산분석 화면이 후보에 없었다. 보기 품질(`lotModalVisible`, 같은 제목 "등록" 다수)도 범위 밖이다.
  - discuss의 AI 원출력이 저장되지 않아 대화 단계 재생은 재구성 입력이다. 라이브 재검증으로 P1·P4·P6 시나리오를 다시 돌려 질문 수를 확인하는 것이 필요하다(유료 호출, 사용자 승인 필요).
  - 일반 AI 질문을 두 번 답한 뒤 모두 걸러지면 `REPEATED_ANSWER`로 멈춘다. 대화 단계에서 이 사유가 나면 상세 생성은 바로 같은 사유로 실패한다(`discussion_readiness`의 재시도 대상 아님).
