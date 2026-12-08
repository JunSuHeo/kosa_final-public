# 재정렬 2회 합치기 사전 등록

- 작성: 2026-12-08 (Asia/Seoul), 새 모델 호출·측정 전. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 골든셋: `PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json`(476개). 환경과 지표 정의는 [골든셋 v3 사전 등록](retrieval-golden-v3-preregistration.md)을 따른다.
- 기록: `.agents/workflow/JS/2026-12-08-retrieval-rerank-twice/README.md`
- 선행: [파일 내용 재정렬 결과](retrieval-content-rerank-results-2026-12-08.md)(제품 반영됨), [놓친 정답 분석](retrieval-content-rerank-misses-2026-12-08.md)(저장된 반복 응답으로 본 2회 RRF 추정 확인용 MES +0.43%p, 0.0 ~ +1.11, 사전 등록 아닌 탐색), [후보 40개 결과](retrieval-rerank-top40-results-2026-12-08.md)(반영 조건 미충족).

## 질문

현재 제품 기본값(내용 재정렬 후보 30개 1회, 평가 전략 `rerank_fill`)과 같은 후보 30개·같은 프롬프트로 재정렬 응답을 한 번 더 받아 두 순서를 합치면 같은 근거 예산에서 근거 묶음 recall·precision이 오르는가.

## 고정하는 것

- 첫 응답: `rerank_fill`이 쓰는 저장 응답(`.research/retrieval-gv3/out/rr-content/`, 476개)을 그대로 제품 `planning_rerank`에 넣는다.
- 두 번째 응답:
  - 확인용 236개: 이전 반복 호출 응답(`out/rr-repeat/`)을 재사용한다. 호출 전 확인: 236개 모두 후보 목록·프롬프트 길이·모델(`gpt-6-luna`)·추론 강도·모드가 첫 응답과 같고 상태가 모두 성공이다. 이 응답들은 첫 응답 직후 같은 프롬프트로 받아 입력 대부분이 공급자 캐시로 처리됐다(지연 해석에 영향).
  - 고르기용 240개: 새로 1회씩 호출한다(`content_rerank.py rerank --split pick --confirm-live`, 결과 `out/rr2-pick/`). 후보는 이전과 같은 기준 결과(`out/missfusion-base/`)에서 제품 `rerank_candidates`로 다시 계산하며, 호출 전 240개 모두 저장된 첫 응답 후보와 같음을 확인했다. 모델·추론 강도 low·출력 상한 8,000토큰·JSON 객체 응답·재시도 없음은 이전 측정과 같다. 프롬프트 평균 약 24,800자, 최대 약 36,700자(호출 전 계산).
  - 평가 때 두 번째 응답의 후보·프롬프트 길이가 첫 응답과 다르면 그 케이스를 오류로 기록한다.
- 합치기 규칙 후보 3개(두 응답 모두 후보 30개 전체 순서, 빠뜨린 후보는 원래 융합 순서로 뒤에 붙인 `full_ranking` 기준):
  - `rerank_twice_rrf`: 두 순서의 RRF(제품 `RRF_K` = 60, 순위 1부터), 같은 점수는 첫 응답 순서.
  - `rerank_twice_mean`: 두 순위의 평균(합)이 작은 순서, 같으면 첫 응답 순서.
  - `rerank_twice_union`: 첫 응답 앞 10개, 그다음 두 번째 응답 앞 10개 중 아직 없는 것(두 번째 응답 순서), 그다음 나머지를 첫 응답 순서로. 10은 현재 묶음 코드 파일 수(평균 약 12개)보다 조금 작게 잡았다.
- 합친 순서 뒤에 나머지 융합 순서를 붙여 근거를 채우는 것(`hybrid_evidence`), 근거 예산(40청크/32KB, 파일당 3청크), 테스트 파일 뒤로 보내기, 규칙 파일 별도 몫, 임베딩(`embeddinggemma`), Graphify 0.9.124, 융합 상수, LLM 파일 선택(저장 선택 `gptm-picks-by-request.json`)은 바꾸지 않는다.
- 한쪽 응답이 실패(저장 텍스트 없음)하면 다른 쪽 순서만 쓰고, 둘 다 실패하면 `llm_vote_w2` 순서다.
- 제품 코드는 바꾸지 않는다. 평가(`evaluate.py` `rerank_twice_*`)는 `rerank_fill`과 같은 제품 경로에서 첫 응답의 `planning_rerank` 결과를 받은 뒤 평가 쪽에서 두 번째 응답과 합친다.

## 고르기와 비교

- 고르기용(케이스 id SHA-256 16진수 첫 글자 0~7, 240개)에서 MES 근거 묶음 recall 평균이 가장 높은 규칙 하나를 고른다(`tune_report.py --prefix rerank_twice_ --default rerank_fill`). 같으면 이름 순서 앞(mean, rrf, union 순)이다.
- 확인용(첫 글자 8~f, 236개)에서 고른 규칙 − `rerank_fill` 근거 묶음 recall 차이, 짝지은 부트스트랩 10,000회, 시드 20261207, 95% 구간. MES 합산, `mes-fe`, `mes-backend`, realworld, mall-tiny.
- 함께 보고(판정에 쓰지 않음): 세 규칙 모두의 고르기용·확인용 recall·precision, precision 차이, 묶음 파일 수, 476개 전체 차이, 되살림/잃음 정답 파일 수, 묶음 코드 파일 Jaccard(`content_rerank.py compare`), 새 호출 수, 입력·출력·추론·캐시 토큰, 지연(평균·중앙값·90번째·최대, 15초 초과 수). 2회 호출의 지연은 케이스마다 두 호출을 병렬로 보낼 때(두 지연 중 큰 값)와 순차로 보낼 때(합)를 모두 계산한다. 1회 대비 토큰·지연 증가.

## 반영 조건

- 확인용 MES 합산 recall 구간의 아래 끝이 0보다 크다.
- 확인용의 어느 대상에서도 recall 구간 전체가 0 아래에 있지 않다.
- 해석 시 실행 간 변동(확인용 MES recall 1회차 − 2회차 −0.04%p, −0.9%p ~ +0.8%p, recall이 달라진 케이스 4/196)을 함께 적는다.
- 둘 다 맞아도 이번 작업에서는 제품을 바꾸지 않는다. 반영은 JS가 정한다.

## 한계

- 확인용 두 번째 응답은 놓친 정답 분석에서 이미 2회 RRF 추정(+0.43%p)에 쓴 응답이다. 확인용 결과는 그 탐색을 본 뒤의 측정이라 완전히 새 자료가 아니다. 고르기용 두 번째 응답만 새로 받는다.
- 확인용 두 번째 응답은 첫 응답 직후 캐시를 탄 호출이고, 고르기용은 몇 시간 뒤의 새 호출이다. 호출 간 상관이 두 분할에서 다를 수 있다.
- 첫 응답·두 번째 응답·LLM 파일 선택은 모두 케이스당 한 번씩 받은 것이다. 골든셋 정답은 AI가 정했고, precision은 골든셋 정답만 관련 파일로 센다.
- 시간 제한(15초)은 평가에서 적용하지 않는다(응답을 모두 사용). 넘은 호출 수만 보고한다.
- 대상 저장소는 공개 저장소(MES, realworld, mall-tiny)지만 파일 골격이 OpenAI로 전송된다.
