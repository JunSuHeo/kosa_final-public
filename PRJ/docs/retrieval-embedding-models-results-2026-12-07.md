# 임베딩 모델 비교 결과 (2026-12-07)

사전 등록: [retrieval-embedding-models-preregistration.md](retrieval-embedding-models-preregistration.md). 골든셋: `golden_v3_reviewed.json` 476개. 제품 기본값(`hybrid_tests`, `KEYWORD_WEIGHT` 0.5).

## 결론

- **현재 모델 `embeddinggemma`가 가장 좋았다.** 고르기용 MES에서 다른 모델이 모두 낮아 `embeddinggemma`가 그대로 골라졌고, 반영할 것이 없다.
- 다국어 모델 `bge-m3`(MES 0.652)와 `qwen3-embedding:0.6b`(0.695)는 현재 모델(0.754)보다 낮았다.
- `qwen3-embedding:4b`는 MES 두 대상에서 색인에 실패했다. 제품의 색인 시간 상한(`source_knowledge.save`, 120초)을 넘었다. 작은 저장소 두 곳에서는 현재 모델보다 조금 높았다(realworld 0.873, mall-tiny 0.795).
- 임베딩만 바꿔서는 LLM 혼자(같은 예산)에도 못 미친다. 확인용 MES에서 현재 기본값 − LLM 혼자 = -9.1%p(-14.5%p ~ -3.6%p), 현재 기본값 − LLM 투표 = -15.5%p(-19.8%p ~ -11.4%p).

## 실행

- 모델마다 격리 pgvector(127.0.0.1:54391, tmpfs)를 새로 올리고 4개 대상을 다시 분석·색인했다. 로컬 Ollama, 지시문 없음, 유료 호출 0.
- 실행 시간(분석·색인·측정 전체): `bge-m3` 337초, `qwen3-embedding:0.6b` 345초, `qwen3-embedding:4b` 480초. `embeddinggemma` 값은 같은 조건의 앞선 측정(키워드 비중 변경 뒤 재측정)을 썼다.
- 케이스 오류: `qwen3-embedding:4b`의 MES 399개(색인 실패로 `keyword` 대체, 평가 스크립트가 대체를 오류로 처리). 나머지 0.

## 근거 묶음 recall: `hybrid_tests` (476개 전체)

| 모델 | MES | mes-fe | mes-backend | realworld | mall-tiny |
| --- | --- | --- | --- | --- | --- |
| `embeddinggemma` | 0.754 | 0.774 | 0.735 | 0.846 | 0.771 |
| `bge-m3` | 0.652 | 0.673 | 0.630 | 0.700 | 0.644 |
| `qwen3-embedding:0.6b` | 0.695 | 0.725 | 0.664 | 0.858 | 0.859 |
| `qwen3-embedding:4b` | 실패 | 실패 | 실패 | 0.873 | 0.795 |

## 부록: `vector`(임베딩만)

| 모델 | MES | mes-fe | mes-backend | realworld | mall-tiny |
| --- | --- | --- | --- | --- | --- |
| `embeddinggemma` | 0.720 | 0.739 | 0.701 | 0.852 | 0.791 |
| `bge-m3` | 0.589 | 0.638 | 0.541 | 0.693 | 0.659 |
| `qwen3-embedding:0.6b` | 0.656 | 0.697 | 0.616 | 0.865 | 0.859 |
| `qwen3-embedding:4b` | 실패 | 실패 | 실패 | 0.860 | 0.770 |

## 확인용 비교 (현재 기본값 = `embeddinggemma`)

고르기용 MES 평균: `embeddinggemma` 0.746, `bge-m3` 0.641, `qwen3-embedding:0.6b` 0.678, `qwen3-embedding:4b` 실패.

현재 기본값 − LLM 혼자(같은 예산):

| 범위 | n | 평균 차이 | 95% 구간 |
| --- | --- | --- | --- |
| MES 합산 | 196 | -9.1%p | [-14.5%p, -3.6%p] |
| mes-fe | 97 | -8.3%p | [-15.5%p, -1.2%p] |
| mes-backend | 99 | -9.9%p | [-17.9%p, -1.6%p] |
| realworld | 21 | -2.5%p | [-13.2%p, +7.9%p] |
| mall-tiny | 19 | -12.1%p | [-27.2%p, +1.3%p] |

현재 기본값 − LLM 투표 시뮬레이션(`llm_vote_w2`):

| 범위 | n | 평균 차이 | 95% 구간 |
| --- | --- | --- | --- |
| MES 합산 | 196 | -15.5%p | [-19.8%p, -11.4%p] |
| mes-fe | 97 | -16.1%p | [-21.7%p, -11.0%p] |
| mes-backend | 99 | -14.9%p | [-21.5%p, -8.3%p] |
| realworld | 21 | -5.7%p | [-15.1%p, +1.6%p] |
| mall-tiny | 19 | -9.6%p | [-20.2%p, -0.9%p] |

## 해석

- 더 큰 다국어 모델이 이 골든셋에서는 낮았다. 가능한 이유(검증하지 않음):
  - `KEYWORD_WEIGHT` 0.5를 `embeddinggemma`로 골랐다.
  - `qwen3-embedding`은 질의 앞에 지시문을 붙이는 쓰임을 전제로 하는데 제품은 붙이지 않는다.
  - `bge-m3`는 코드보다 자연어 문서 검색에 맞춰진 모델이다.
- 남은 차이는 임베딩 품질보다 "비슷한 코드가 반복되는 저장소에서 기능 단위로 범위를 좁히는 판단"의 문제로 보인다. 임베딩 교체로는 메워지지 않았다.

## 한계

- 모델별 지시문, 모델별 키워드 비중은 재지 않았다.
- `qwen3-embedding:4b`는 색인 시간 상한 때문에 MES 값을 얻지 못했다. 상한을 늘리면 잴 수 있지만 제품의 색인 시간도 그만큼 늘어난다.
- 측정용으로 받은 모델 3개는 측정 뒤 로컬 Ollama에서 지웠다. 서비스 설정은 바꾸지 않았다.
