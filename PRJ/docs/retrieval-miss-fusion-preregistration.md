# LLM 선택 융합 규칙 조정 사전 등록

- 작성: 2026-12-08 (Asia/Seoul), 후보 측정 전. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 골든셋: `PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json`(476개). 환경과 지표 정의는 [골든셋 v3 사전 등록](retrieval-golden-v3-preregistration.md)을 따른다.
- 기록: `.agents/workflow/JS/2026-12-08-retrieval-miss-fusion/README.md`
- 선행: [검색 설정 실험과 LLM 비교 사전 등록](retrieval-tuning-llm-compare-preregistration.md) 3절(LLM 투표), 2026-12-08 제품 반영(PR #89, `LLM_PICK_WEIGHT = 2`)

## 질문

현재 제품 기본값(`hybrid_tests` + `gpt-6-luna` 파일 선택 투표 w=2, 평가 전략 `llm_vote_w2`)은 LLM 선택 20위(2/80)가 벡터 1위(1/61)보다 높아 근거 묶음을 LLM 선택이 거의 독점한다. 융합 규칙만 바꾸면 근거 묶음 recall이 오르는가. 근거 묶음 precision은 어떻게 바뀌는가.

## 고정하는 것

- LLM 선택: 2026-12-08 제품 경로 재측정에 쓴 저장 선택(`gpt-6-luna`, 제품 manifest 목록, 476개). 새 모델 호출은 없다.
- 근거 예산(40청크/32KB, 파일당 3청크), 임베딩(`embeddinggemma`), Graphify 0.9.124, `KEYWORD_WEIGHT` 0.5, `GRAPH_WEIGHT` 0.5, `RRF_DEPTH` 20, `RRF_K` 60, 분석 파일 상한은 바꾸지 않는다.
- 제품 코드는 바꾸지 않는다. 후보는 평가 스크립트(`evaluate.py` `FUSION`)가 호출 동안만 융합 함수를 바꿔 끼워 잰다.

## 규칙 요소

| 요소 | 뜻 |
| --- | --- |
| `cap{n}` | LLM 선택 앞 n개만 투표한다 |
| `decay{d}` | r위(0부터) 선택의 투표 가중치를 2 × d^r로 줄인다 |
| `keep{k}` | LLM 투표 없는 `hybrid_tests`의 상위 k개 코드 파일이 최종 순위 상위 10개 코드 파일 안에 들도록 앞 10−k개 바로 뒤에 넣는다 |
| `scope{f}` | 원본의 분석 경로(`analysis_paths`, 예: `mes_backend`) 밖 LLM 선택의 투표 가중치를 2 × f로 줄인다. 분석 경로가 없는 대상(realworld, mall-tiny)은 영향이 없다 |
| `nb{w}` | LLM 선택 파일의 그래프 1-hop 이웃(선택 순위 1/r 가중)을 마지막 융합에 가중치 w의 순위 하나로 더한다 |

## 후보 (14개)

`fuse_cap8`, `fuse_cap12`, `fuse_decay0.9`, `fuse_decay0.8`, `fuse_keep3`, `fuse_keep5`, `fuse_scope0.25`, `fuse_nb0.5`, `fuse_nb1`, `fuse_cap12_keep3`, `fuse_decay0.9_keep3`, `fuse_cap12_scope0.25`, `fuse_cap12_keep3_scope0.25_nb0.5`, `fuse_decay0.9_keep3_scope0.25_nb0.5`

기준(현재 기본값)은 `llm_vote_w2`다.

## 나누기와 고르기

- 이전과 같다. 케이스 id의 SHA-256 16진수 첫 글자가 0~7이면 고르기용, 8~f면 확인용이다.
- 고르기용 MES 케이스에서 근거 묶음 recall 평균이 가장 높은 후보 하나를 고른다. 같으면 바꾼 요소가 적은 쪽, 그다음 이름의 정렬 순서 앞쪽을 고른다(`tune_report.py --prefix fuse_ --default llm_vote_w2`).
- 확인용에서 고른 후보와 `llm_vote_w2`를 비교한다(짝지은 부트스트랩 10,000회, 시드 20261207, 95% 구간). MES 합산, `mes-fe`, `mes-backend`, realworld, mall-tiny 순으로 적는다.
- 근거 묶음 precision(묶음 파일 중 정답 파일 비율)과 묶음 파일 수도 같은 방식으로 함께 보고한다. 판정에는 쓰지 않는다.
- 모든 후보의 고르기용·확인용 MES 평균 recall·precision을 표로 남긴다.

## 반영 조건

- 확인용 MES 합산 recall 구간의 아래 끝이 0보다 크다.
- 확인용의 어느 대상에서도 recall 구간 전체가 0 아래에 있지 않다.
- 둘 다 맞아도 이번 작업에서는 제품을 바꾸지 않는다(2026-12-08 발표 동결). 결과를 보고하고 제품 반영은 JS가 정한다.

## 한계

- LLM 선택은 476개 전체에 대해 한 번 받은 것이다. 호출 간 변동은 재지 않는다.
- 골든셋 정답은 AI가 정했고 최종 판정도 AI가 했다. 정답 작성 방식(정답 파일을 먼저 정하고 요청을 씀)이 경로만 보는 LLM에 유리할 수 있다.
- precision은 골든셋 정답만 관련 파일로 센다. 정답 밖이지만 실제로 쓸모 있는 파일도 오답으로 계산된다.
- 분석 상한(360개) 밖 파일은 측정 대상이 아니다.
