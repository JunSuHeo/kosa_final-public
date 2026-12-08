# 재정렬 후보 40개 사전 등록

- 작성: 2026-12-08 (Asia/Seoul), 모델 호출·측정 전. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 골든셋: `PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json`(476개). 환경과 지표 정의는 [골든셋 v3 사전 등록](retrieval-golden-v3-preregistration.md)을 따른다.
- 기록: `.agents/workflow/JS/2026-12-08-retrieval-rerank-top40/README.md`
- 선행: [파일 내용 재정렬 결과](retrieval-content-rerank-results-2026-12-08.md)(제품 반영됨), [놓친 정답 분석](retrieval-content-rerank-misses-2026-12-08.md). 놓친 정답 53개 중 43개가 후보 30개 밖이었고, 후보 40개의 상한은 확인용 MES 0.985(후보 30개 0.976)다.

## 질문

현재 제품 기본값(내용 재정렬 후보 30개, 평가 전략 `rerank_fill`)에서 재정렬 후보만 40개로 늘리면(`rerank_fill40`) 같은 근거 예산에서 근거 묶음 recall·precision이 오르는가.

## 고정하는 것

- 후보 수만 30 → 40으로 바꾼다. 골격 규칙·글자 상한(줄 160자, 파일 1,200자, import 6줄), 프롬프트(`RERANK_SYSTEM`·`RERANK_USER`), 파싱(목록 밖 경로 버림, 빠뜨린 후보는 원래 순서로 뒤), 묶음 채우기(재정렬 순서 뒤에 나머지 융합 순서), 모델 `gpt-6-luna`, 추론 강도 low, 출력 상한 8,000토큰, JSON 객체 응답은 제품과 같다.
- 후보: 저장된 `llm_vote_w2` 실행(`.research/retrieval-gv3/out/missfusion-base/`)의 마지막 융합 입력을 제품 `fuse`로 다시 합친 순위에서 분석 manifest에 있고 규칙 파일이 아닌 앞 **N = 40**개(제품 `rerank_candidates`). 호출 전 확인: 476개 모두 40개 후보의 앞부분이 저장된 30개 후보와 같다. 후보가 40개보다 적은 케이스는 있는 만큼(평균 38.7개, 40개인 케이스 394개).
- 제품 코드는 동작을 바꾸지 않는다. `hybrid_evidence`가 `rerank_candidates`에 모듈 상수 `RERANK_CANDIDATES`(기본 30)를 명시적으로 넘기게 하고, 평가(`evaluate.py` `rerank_fill40`)는 호출 동안만 이 값을 40으로 바꾼다. 저장 응답이 제품 `planning_rerank`를 거치며, 실행 중 후보가 저장 후보와 다르거나 프롬프트 길이가 다르면 그 케이스를 오류로 기록한다.
- 근거 예산(40청크/32KB, 파일당 3청크), 테스트 파일 뒤로 보내기, 규칙 파일 별도 몫, 임베딩(`embeddinggemma`), Graphify 0.9.124, 융합 상수, LLM 파일 선택(저장 선택 `gptm-picks-by-request.json`)은 바꾸지 않는다.
- 비교 기준 `rerank_fill`은 저장된 30개 응답(`out/rr-content/`)을 재사용한다(새 호출 없음).

## 재정렬 호출

- `content_rerank.py rerank --n 40 --confirm-live`, 476개 모두 케이스당 1회. 호출 방식·키 읽기(`OPENAI_API_KEY` 환경변수)·재시도 없음은 이전 측정과 같다. 실패(깨진 JSON·HTTP 오류·잘린 응답)는 기록하고 그 케이스는 `llm_vote_w2` 순서로 평가한다(제품 대체 경로).
- 호출 결과는 케이스별 파일(`.research/retrieval-gv3/out/rr40-content/`)로 저장하고 다시 실행하면 저장 결과를 쓴다.
- 프롬프트(호출 전 계산): 평균 약 32,400자, 최대 약 49,300자(후보 30개는 평균 약 25,000자).
- 대상 저장소는 공개 저장소(MES, realworld, mall-tiny)지만 파일 골격이 OpenAI로 전송된다.

## 비교

- 확인용(케이스 id SHA-256 16진수 첫 글자 8~f)에서 `rerank_fill40` − `rerank_fill` 근거 묶음 recall 차이, 짝지은 부트스트랩 10,000회, 시드 20261207, 95% 구간. MES 합산, `mes-fe`, `mes-backend`, realworld, mall-tiny(`tune_report.py --prefix rerank_fill4 --default rerank_fill`).
- 고르기용(첫 글자 0~7)은 후보가 하나라 고르기를 하지 않고 참고로 함께 표시한다.
- 함께 보고(판정에 쓰지 않음): precision 차이, 묶음 파일 수, 476개 전체 차이, 기본값(`llm_vote_w2`) 대비, 되살림/잃음 정답 파일 수, 묶음 코드 파일 Jaccard(`content_rerank.py compare`), 호출 수, 입력·출력·추론 토큰, 지연(평균·중앙값·90번째·최대), 제품 시간 제한 15초를 넘은 호출 수, 실패·목록 밖 경로·빠뜨린 후보 수. 30개 대비 입력 토큰·지연 증가.

## 반영 조건

- 확인용 MES 합산 recall 구간의 아래 끝이 0보다 크다.
- 확인용의 어느 대상에서도 recall 구간 전체가 0 아래에 있지 않다.
- 해석 시 30개 응답의 실행 간 변동(이전 반복 측정: 확인용 MES recall 1회차 − 2회차 −0.04%p, −0.9%p ~ +0.8%p, recall이 달라진 케이스 4/196)을 함께 적는다. 40개 응답은 1회만 받으므로 차이에는 후보 수 효과와 호출 간 변동이 섞인다.
- 둘 다 맞아도 이번 작업에서는 제품 기본값(30)을 바꾸지 않는다. 반영은 JS가 정한다.

## 한계

- 재정렬은 케이스당 한 번 받은 것이다. LLM 파일 선택도 한 번 받은 것이다.
- 골든셋 정답은 AI가 정했고 판정도 AI가 했다. precision은 골든셋 정답만 관련 파일로 센다.
- 놓친 정답 분석의 상한 추정(확인용 MES 0.980, +0.9%p)은 재정렬이 완벽할 때의 값이 아니라 근사다. 후보 40개 밖과 분석 상한(360개) 밖 파일은 회수할 수 없다.
- 시간 제한(15초)은 평가에서 적용하지 않는다(응답을 모두 사용). 넘은 호출 수만 보고한다.
