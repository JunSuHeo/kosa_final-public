# 임베딩 모델 비교

- 담당: JS
- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료. 제품 변경 없음(JS 2026-12-07: 기록으로 남기고 정리)
- 선행 작업: [검색 설정 실험과 LLM 파일 찾기 비교](../2026-12-07-retrieval-tuning-llm-compare/README.md)

## 목표

LLM 호출 없이 임베딩 모델만 바꿔 Studio 검색을 올릴 수 있는지 잰다. 외부 전송·호출 비용·결과 변동이 없는 대안이다.

## 결정과 근거

- JS 결정(2026-12-07): LLM 투표 제품 반영은 보류하고(`feat/retrieval-llm-vote` 브랜치에 로컬 커밋 `c4a5291`, 원격 없음) 임베딩 비교를 먼저 한다.
- 후보는 로컬 Ollama에서 돌릴 수 있는 다국어 모델 3개와 현재 모델. 제품 그대로(지시문 없음) 잰다. 사전 등록을 측정 전에 썼다.

## 결과

- `embeddinggemma`가 그대로 골라졌다. `bge-m3` 0.652, `qwen3-embedding:0.6b` 0.695, 현재 0.754(MES 근거 묶음 recall). `qwen3-embedding:4b`는 MES 색인이 120초 상한을 넘어 실패했다.
- 임베딩 교체로는 LLM 혼자(-9.1%p)와 LLM 투표(-15.5%p)와의 차이를 메우지 못했다.
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-embedding-models-results-2026-12-07.md), [로그](logs/embedding-models-2026-12-07.json)

## 변경 파일

- `PRJ/docs/retrieval-embedding-models-preregistration.md`, `retrieval-embedding-models-results-2026-12-07.md`(새 파일)

## 검증

| 위치 | 명령 | 결과 | 종류 |
| --- | --- | --- | --- |
| PRJ/backend | `evaluate.py --embedding-model <모델> --strategies vector,hybrid_tests,hybrid_tests_nograph` × 3 | 종료 코드 0. `qwen3-embedding:4b` MES 399개 대체 오류, 나머지 오류 0 | 실제 실행, 격리 pgvector, 유료 호출 0 |

## 인계

- 남은 결정: LLM 투표(보류 브랜치)를 반영할지와 동의 문제(확인 전 파일 경로 외부 전송).
- 측정용 모델 3개는 Ollama에서 지웠다(`embeddinggemma`만 남음).
- 재지 않은 것: 모델별 지시문, 모델별 키워드 비중, 4b의 색인 상한 확대.
