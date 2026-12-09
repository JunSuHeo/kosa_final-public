# 기획서 인용 recall 사전 등록 보충 (골든셋 v3 보조 지표)

- 작성: 2026-12-09 (Asia/Seoul), 본 측정 전. 시범 1회(아래)만 실행했다. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 원 등록: [retrieval-golden-v3-preregistration.md](retrieval-golden-v3-preregistration.md) 13행 "보조 · 기획서 인용 recall · 무작위 30개 × 2회, 유료". 이 문서는 그 한 줄의 표본·정의·실패 처리를 정한다.
- 스크립트: [`scripts/knowledge_retrieval/citation_recall.py`](../scripts/knowledge_retrieval/citation_recall.py), 테스트 `scripts/tests/test_citation_recall.py`(mock).

## 표본

- 모집단: `golden_v3_reviewed.json`의 MES 케이스 399개(`mes-fe` 200, `mes-backend` 199). 원 등록의 주 수치 범위와 같다. realworld·mall-tiny는 넣지 않는다.
- 추출: id 순으로 정렬한 목록에 `random.Random(20261209).sample(cases, 30)`. 표본 id는 `citation_recall.py sample`로 다시 낼 수 있다.
- 반복: 케이스마다 2회. 1회차 30개를 모두 돈 뒤 2회차 30개를 돈다(예산이 끊겨도 케이스마다 1회는 먼저 채운다).

## 생성 경로

- 제품: 동결본 `5d29a89`, 격리 Compose 스택(`AUTH_MODE=mock`, `AI_MODE=live`, OpenRouter `openai/gpt-6-luna`, 저장소 지식 설정은 서비스와 같음).
- 소스: 골든셋 v3 측정과 같은 고정 커밋 `b6cf54b` 체크아웃 두 개(`mes-fe` 분석 경로 `mes_fe`, `mes-backend` 분석 경로 `mes_backend`), local 소스.
- 원본 UI 준비 생략: live 제품은 새 소스마다 원본 UI 준비를 강제한다. 이 지표는 근거 선택과 초안 구현 지침을 보므로, 소스를 `AI_MODE=mock` 스택에서 `prepare_ui=false`로 등록한 뒤 같은 DB로 live 재기동해 `start_mode=generate`(직접 생성)로 만든다. 화면 흐름(업무 대화)의 결과와 다를 수 있다.
- 한 번의 생성: `preview`(idea = 케이스 요청 문장) → 프로젝트 생성 → 질문 규칙(일반 질문 빈 답, 중요 질문 첫 선택지, 3회 초과 실패) → job이 `waiting_review`가 되면 첫 초안을 읽는다. 승인·검토·export는 하지 않는다.

## 정의

- 기존 파일 대상: 초안 `candidate.implementation.tasks[].existing_targets`의 각 항목에서 `#` 앞 경로(앞의 `./` 제거)를 모은 집합. 제품 export의 "구현 순서 · 기존 대상"과 같다(`source_review.py`). `proposed_targets`(신규 제안)는 넣지 않는다.
- 실행 recall: 기존 파일 대상 ∩ 정답 파일 수 / 정답 파일 수.
- 케이스 값: 그 케이스 실행 recall의 평균(2회).
- 지표: 케이스 값의 평균. 95% 구간은 케이스 부트스트랩 10,000회, 시드 20261207, 백분위.
- 함께 적는 값(판정에 쓰지 않음): 대상별(`mes-fe`·`mes-backend`) 값, 같은 실행의 근거 묶음 recall(초안 `source_context.evidence` 경로), 성공 실행의 기존 파일 대상 수 평균, 실패 수, OpenRouter 사용액 차이 합.

## 실패 처리

- job 실패, 질문 회차 초과, 시간 초과, 초안 없음은 다시 돌리지 않고 실행 recall 0으로 분모에 남긴다. 실패 수를 따로 적는다.
- 초안은 나왔는데 기존 파일 대상이 비면 실패가 아니라 recall 0이다.
- 예산: 실행마다 시작 전 OpenRouter 누적 사용액이 `OR_USAGE_CAP` 이상이면 그 실행부터 `budget_exhausted`로 기록하고 멈춘다. 측정되지 않은 실행은 분모에 넣지 않고 미완료 케이스 목록으로 보고한다.
- 예상 비용(시범 1회 × 60)이 US$8을 넘으면 케이스 수를 줄이지 않고 본 측정 전에 멈춘다.
