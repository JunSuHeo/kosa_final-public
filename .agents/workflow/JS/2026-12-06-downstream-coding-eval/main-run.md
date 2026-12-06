# 본 평가 실행 (2026-12-06)

- 담당 팀원: JS. 참여 AI: Claude Code(메인 세션) — 정정 4·5 등록, 문서 생성, 16회 실행, 집계, 결과 문서
- 목표: 사전 등록 본 평가 16회를 실행해 판정한다. 결과: [결과 문서](../../../../PRJ/docs/downstream-coding-eval-results-2026-12-06.md). 판정 **열세(4 / 7)**.

## 진행

1. 정정 4(요청 충돌 테스트 2개 회귀 제외) 커밋 dfca4dc, push 후 문서 생성.
2. 문서 생성: 과제마다 새 격리 스택. petstore-01·02 두 군 성공. petstore-08·12 Studio는 blocking 1개로 승인 409 → 생성 실패 기록(재생성 안 함).
3. JS 결정(petstore-01 Studio r1 결과만 본 시점): 정정 5 — 실패 과제의 B군은 고정 상한 12,000자로 생성·실행. 커밋 ec8293e, push.
4. 실행: petstore-01·02 8회(첫 시도는 REPL 루프가 1회만 돌고 멈춰 셸 루프로 다시 실행, 기록 있는 실행은 하네스가 건너뜀), 이어서 petstore-08·12 LLM 4회. 모델 거부 없음.
5. `record-doc-failure` 하위 명령을 추가해 Studio 생성 실패 4회를 `doc_generation_failed` 기록으로 남기고 집계했다.

## 확인한 것

- petstore-12 LLM r1의 합격 테스트 4개 `error` 원인: 에이전트가 추가한 테스트 전용 `@Configuration`이 `applicationContext.xml` component-scan에 섞여 DataSource 빈 충돌. 결과 문서에 "합격 테스트 결함 의심"으로 적었다. 판정에는 영향 없음.
- 오염: 각 실행의 contamination 목록에서 평가 관련 문자열은 없었다.

## 남은 일

- Studio blocking 원인 재현(같은 조건, 평가 집계와 별개). 제품 결함이면 동결 전 수정 후보.
- 합격 테스트 SY 검토, 하네스 SW 검토. component-scan 간섭을 막는 합격 테스트 설정 보강은 다음 평가부터 적용(이번 결과는 바꾸지 않는다).
- 동결 후 `main`으로 다시 돌릴지 JS 결정.

## 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `make_studio_doc.py` ×4, `make_llm_doc.py` ×4 | Studio 2 성공·2 실패(409), LLM 4 성공 | 실제 호출 |
| PRJ/ | `run_agent.py run` ×12 | 통과 11, 불합격 1 | 실제 Codex 호출 |
| PRJ/ | `run_agent.py record-doc-failure` ×2, `summarize` | 열세 4 / 7 | 정적 집계 |
| PRJ/ | `pytest -q scripts/tests/test_downstream_runner.py scripts/tests/test_downstream_eval.py` | 39 passed | 단위 |

- 비용: OpenAI 문서 생성은 비용 미보고(토큰은 각 호출 기록). Codex는 ChatGPT 로그인이라 금액 미보고. 토큰 합은 결과 문서 표에 있다.
