# PR: planning_context 지연 줄이기 (비밀 스캔·그래프 파생 캐시)

기반 브랜치: `feat/knowledge-retrieval-api-spec-pack` (#49 위). 담당 JS. 기록: [graph-cache.md](graph-cache.md)

## 변경

- 키워드 채점: 요청과 무관한 비밀 정규식 결과(걸린 발췌 위치)를 스냅샷별 프로세스 캐시(키: 스냅샷 id + 파일별 path·sha256·길이, 최대 64). 발췌·경로 `casefold`는 요청당 1회.
- 하이브리드 그래프: 경로 인접 목록·모듈 지도를 스냅샷 id별 프로세스 캐시(최대 16). 캐시 미스일 때만 `graph, embedding_model`을 한 쿼리로 읽고, 히트면 `embedding_model`만 읽는다. 저장 스키마·optional SQL 변경 없음(저장된 그래프는 INSERT 전용).
- 두 캐시의 조회·저장·축출은 `threading.Lock`으로 보호하고 축출은 `pop(key, None)`을 쓴다(동시 요청에서 KeyError 방지). 값은 손에 든 것을 반환한다.
- 순위·근거 결과는 바뀌지 않는다. keyword_graph·지식 검색 API·api_spec 묶음은 변경 없음.

## 검증 (studio-pr-check 기준)

| 항목 | 명령·범위 | 결과 | 구분 |
| --- | --- | --- | --- |
| 백엔드 표준 | `docker compose -p studio-graph-cache-test --profile test run --build --rm test` (PRJ/) | 474 passed, 4 skipped(opt-in) | mock, 격리 DB, 2026-12-04 |
| opt-in | 격리 pgvector 127.0.0.1:54361 + scratch Graphify, `pytest tests/test_source_knowledge.py test_api_spec_evidence.py test_api_specs.py test_source_planning.py` | 128 passed | 실제 Graphify·pgvector, 임베딩은 fixture |
| 결과 동일성(골든셋) | `evaluate.py` 전 전략, 로컬 Ollama embeddinggemma, 격리 DB | 전후 summary·cases·repos JSON 완전 일치 | 실측 |
| 출력 동일성 | planning_context 전체 출력(하이브리드 on/off, v3·v4, 28 요청 x 2회, 약 9MB) 원본 대비 | 바이트 단위 동일 | 실측 |
| 계약 | `APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py` | 4 contracts·4 examples 통과 | 정적 |
| scripts 테스트 | `uv run --frozen pytest ../scripts/tests` | 24 passed | 단위 |
| 프론트 build·E2E | 미실행 | 프론트·UI·API 계약 변경 없음 | — |
| 유료 모델 호출 | 없음 | — | 미실행 |

회귀 테스트: 비밀 스캔 재사용·필터 유지·내용 변경 재스캔·digest만 변경 시 재스캔, 그래프 파생 스냅샷당 1회 읽기, 상한 초과 동시 축출(스레드 8개), 인덱스 행 없음일 때 `retrieval=keyword`·`modules` 없음.

## 지연 (중앙값, ms, 원본·신규 같은 부하에서 교차 5회, 로컬 Ollama, 격리 DB)

| 저장소 | 벡터 전달 전 → 후 | 질문 임베딩 포함 전 → 후 |
| --- | --- | --- |
| studio (189파일) | 202.6 → 40.8 | 231.2 → 63.7 |
| jpetstore (86파일) | 42.3 → 13.8 | 69.2 → 38.0 |

프로세스마다 첫 요청은 기존 비용 그대로다(캐시 워밍).

## 남은 위험·질문

- 프로세스별 캐시라 API·worker마다 첫 요청이 느리다. 분석 시점 저장은 운영 지연을 본 뒤 판단.
- 다른 브랜치와 `planning_context` 부근에서 충돌할 수 있다.
