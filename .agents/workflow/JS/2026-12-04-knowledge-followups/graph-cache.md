# 그래프·키워드 계산 비용 줄이기

- 날짜: 2026-12-04 (Asia/Seoul) / 담당 팀원: JS / 브랜치: `feat/knowledge-followup-graph-cache` (`feat/knowledge-retrieval-api-spec-pack` 위)
- 참여 에이전트: Claude(dev-sonnet). 유료 모델 호출 없음.

## 목표·완료 조건

- planning_context 지연을 줄이되 결과(순위·근거)는 바뀌면 안 된다. 골든셋 수치와 전체 출력이 최적화 전후 동일해야 한다.

## 프로파일 (cProfile, studio 16 케이스)

- 총 2.74초/16회. 비밀 정규식 `SECRET.search` 47,142회 1.37초(요청당 약 85ms)가 최대 병목, `casefold` 38.9만 회 0.24초(발췌 한 개를 단어 수만큼 반복 변환), DB 대기 0.34초.
- 그래프 파생(path_links 0.6ms, expand 0.5ms, module_map 0.7ms)은 작고, 실제 비용은 그래프 JSONB 읽기(studio 약 7~10ms, jpetstore 약 3ms)였다.

## 결정

1. 키워드 채점: (a) SECRET 검사 결과는 요청과 무관하므로 스냅샷별 "걸린 발췌 위치"만 프로세스 캐시(키: 스냅샷 id + 파일별 path/sha256/길이, 최대 64개, 메모리는 위치 집합뿐). 처음 한 번은 기존처럼 전체 스캔. (b) 발췌·경로를 요청당 한 번만 casefold. 판정식은 그대로다.
2. 그래프: 분석 시점에 저장하는 방식은 택하지 않았다. 스키마 변경(optional SQL 재실행, 기존 v4 행 backfill·지연 계산 fallback 이중 경로)이 필요하고 읽기 비용만 없애면 같은 효과가 나기 때문이다. 대신 `source_knowledge.derived`가 path_links·module_map을 스냅샷 id별로 프로세스 캐시한다(최대 16개). 하이브리드 경로는 `embedding_model`만 읽고 그래프 JSONB는 캐시 미스일 때만 읽는다. 그래프는 INSERT 전용(런타임 UPDATE 권한 없음)이라 무효화가 필요 없다. 비하이브리드(keyword_graph)·지식 검색 API·api_spec 묶음은 변경하지 않았다.
3. 대안: 분석 시점 저장 — 프로세스가 여러 개여도 첫 요청 비용이 없다는 장점이 있으나 위 이유로 보류. 필요해지면 `derived`만 DB 읽기로 바꾸면 된다.

## 측정 (로컬 Ollama, 격리 pgvector 127.0.0.1:54361, 같은 부하에서 원본/신규 교차 5회, 중앙값의 중앙값, ms)

| 대상 | 구간 | 전 | 후 |
| --- | --- | --- | --- |
| studio (189파일) | planning_context(벡터 전달) | 188.1 | 39.2 |
| studio | planning_context(질문 임베딩 포함) | 214.8 | 63.5 |
| jpetstore (86파일) | planning_context(벡터 전달) | 41.0 | 14.3 |
| jpetstore | planning_context(질문 임베딩 포함) | 65.1 | 38.7 |

- 부하가 낮았던 첫 측정(3회 중앙값): studio 143→약 38, 키워드 수정만 적용한 상태 38 안팎에서 그래프 캐시로 추가 약 5~9ms(별도 A/B에서 캐시 off 49~56 vs on 42~47, off는 그래프를 두 번 읽어 실제 이득보다 약간 과대).
- 캐시 첫 요청(프로세스당 1회)은 기존과 같은 비용이다.

## 결과 동일성

- 골든셋 `evaluate.py`(전 전략, 실제 Graphify·Ollama·pgvector): 전·후 `summary`·`cases`·`repos` JSON 완전 일치.
- `planning_context` 전체 출력(하이브리드 on/off, v3·v4 스냅샷, 28개 골든 요청 x 2회, 약 9MB JSON): 원본 코드와 바이트 단위 동일.

## 검증

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `docker compose -p studio-graph-cache-test --profile test run --build --rm test` (PRJ/) | 471 passed, 4 skipped(opt-in) | mock, 격리 DB |
| opt-in: 격리 pgvector 54361 + scratch Graphify, `pytest tests/test_source_knowledge.py test_api_spec_evidence.py test_api_specs.py test_source_planning.py` | 125 passed | 실제 Graphify·pgvector |
| `pytest ../scripts/tests` / `check_contracts.py` | 24 passed / 4 contracts·4 examples 통과 | 단위·정적 |
| 프론트 build·E2E | 미실행(프론트·API 계약 변경 없음) | — |

신규 회귀 테스트(`tests/test_source_knowledge.py`): SECRET 스캔 1회 재사용·필터 유지·내용 변경 시 재스캔, 그래프 파생 스냅샷당 1회 읽기·결과 동일. `tests/conftest.py`의 autouse 픽스처가 두 캐시를 비운다.

## 변경 파일

- `PRJ/backend/app/repositories.py`, `PRJ/backend/app/source_knowledge.py`, `PRJ/backend/tests/conftest.py`, `PRJ/backend/tests/test_source_knowledge.py`, `PRJ/rules/backend.md`(캐시 한 문장)

## 인계·남은 질문

- 프로세스별 캐시라 worker/API 프로세스마다 첫 요청은 느리다. 분석 시점 저장이 필요한지는 운영 지연을 본 뒤 판단.
- 서비스 재시작·DB 변경 없음. 다른 PR과 `repositories.py` planning_context 부근에서 충돌할 수 있다.

## 리뷰 반영 (gpt-reviewer)

- 동시성: 두 캐시의 조회·저장·축출을 lock으로 보호, 축출은 `pop(key, None)`, 저장한 값을 그대로 반환. `derived(c, id)`는 `cached_derived`/`derive`로 나눴다.
- 캐시 미스 때 graph·embedding_model을 한 쿼리로 읽는다(히트면 embedding_model만).
- 테스트 추가: digest만 바뀐 재스캔, 동시 축출(스레드), 인덱스 없음 경로.
- 재검증: 표준 474 passed/4 skipped, opt-in 128 passed, 골든셋·전체 출력 동일, 지연은 [pr-graph-cache-body.md](pr-graph-cache-body.md) 표.
