# 임베딩 모델 비교 사전 등록

- 작성: 2026-12-07 (Asia/Seoul), 측정 전. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 질문: 임베딩 모델을 바꾸면 제품 기본값(`hybrid_tests`, `KEYWORD_WEIGHT` 0.5)의 근거 묶음 recall이 오르는가. LLM 호출 없이 어디까지 가는가.
- 골든셋: `PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json`(476개). 지표·환경은 [골든셋 v3 사전 등록](retrieval-golden-v3-preregistration.md)과 같다.
- 기록: `.agents/workflow/JS/2026-12-07-retrieval-embedding-models/README.md`

## 후보

| 모델 | 크기 | 차원 | 비고 |
| --- | --- | --- | --- |
| `embeddinggemma` | 3.1억 | 768 | 현재 모델, 기준선 |
| `bge-m3` | 5.7억 | 1024 | 다국어 검색 |
| `qwen3-embedding:0.6b` | 6억 | 1024 | 다국어 |
| `qwen3-embedding:4b` | 40억 | 2560 | 다국어, 가장 느림 |

- 모두 로컬 Ollama(서비스와 같은 서버)에서 돌린다. 외부 전송과 유료 호출은 없다.
- 제품이 하는 그대로 쓴다. 질의·문서에 모델별 지시문(prefix)을 붙이지 않는다. 지시문을 쓰면 더 나을 수 있는 모델(qwen3-embedding 등)이 있으나 이번에는 재지 않는다.
- 모델마다 격리 DB를 새로 올려 4개 대상을 다시 분석·색인한다. 다른 설정은 바꾸지 않는다. `KEYWORD_WEIGHT` 0.5는 `embeddinggemma`로 고른 값이다.

## 지표와 고르기

- 전략: `hybrid_tests`(주), `vector`, `hybrid_tests_nograph`(부록).
- 나누기: 케이스 id SHA-256 첫 글자 0~7은 고르기용, 나머지는 확인용(앞 실험과 같다).
- 고르기: 고르기용 MES에서 `hybrid_tests` 근거 묶음 recall이 가장 높은 모델. 같으면 작은 모델.
- 확인: 확인용에서 고른 모델 − `embeddinggemma`(짝지은 부트스트랩 10,000회, 시드 20261207, 95% 구간). MES 합산, `mes-fe`, `mes-backend`, realworld, mall-tiny.
- 참고 비교(확인용): 고른 모델 − LLM 혼자(같은 예산), 고른 모델 − LLM 투표 시뮬레이션(`llm_vote_w2`, `embeddinggemma` 기준).
- 함께 적는 값: 대상별 색인 시간, 모델 크기.

## 반영 조건

- 확인용 MES 합산 구간 아래 끝 > 0, 그리고 구간 전체가 0 아래인 대상이 없다.
- 맞으면 문서·`.env.example`의 권장 모델을 바꾼다. 실제 서비스의 `SOURCE_EMBEDDING_MODEL` 변경과 저장소 재분석은 JS가 따로 정한다(서비스 설정은 이 작업에서 바꾸지 않는다).

## 한계

- MES 한 저장소가 주 수치를 정한다. 정답은 AI가 정했다.
- 모델별 지시문을 쓰지 않아 일부 모델의 성능을 낮게 잴 수 있다.
