# 기획 근거 검색 지연 재측정 (2026-12-05)

- 날짜: 2026-12-05 (Asia/Seoul)
- 담당 팀원: JS
- 상태: 측정 완료. 제품 코드·평가 스크립트는 변경하지 않았다.
- 관련: [후속 작업 기록](../2026-12-04-knowledge-followups/README.md), [graph-cache 측정](../2026-12-04-knowledge-followups/graph-cache.md)

## 목표

팀원 코드를 pull한 `main`(ee7e003, origin/main과 동일)에서 기획 근거 검색(`planning_context`) 지연을 다시 재고, 골든셋 품질 수치가 기록과 같은지 확인한다. 모델 호출이 없는 경로만 측정했다.

## 완료 조건

- 전략별 지연(중앙값·p90)을 같은 실행에서 측정한다.
- 기록된 `keyword`·`keyword_graph`·`vector_graph` 수치와 같은지 확인한다.
- 실행 오류 0건.

## 방법

- 평가: `scripts/knowledge_retrieval/evaluate.py`를 그대로 호출했다. 지연은 scratch 래퍼(`timing_wrapper.py`, 저장소 밖)가 전략 함수를 감싸 잰다. 채점에는 첫 호출 결과를 쓰고, 같은 호출을 두 번 더 재서 시간만 기록했다.
- 대상: 골든셋 28케이스(studio 16, jpetstore 12), 전 전략. studio는 고정 커밋 `a10cad2`, 분석 버전 `git-text.v1.knowledge-v3`, 파일 189개.
- 환경: 격리 pgvector(`studio-knowledge-eval-perf` Compose 프로젝트, 127.0.0.1:54381, tmpfs), 로컬 Ollama `embeddinggemma`, scratch venv의 Graphify 0.9.124(해시 고정 요구사항).
- 모델 호출: 없음. 임베딩은 로컬 Ollama다. 서비스 DB·서비스 `.env`·서비스 컨테이너(`planning-studio-supabase-*`, `studio-stagepack-test-*`)는 건드리지 않았다.
- 원시 결과: scratch 경로 세션 scratch의 `knowledge-perf/out/`(저장소 밖, 보존되지 않음) (`result-2026-12-05T070350+0000.json`, `latency-run1.json`).

## 결과 1: 지연 (ms, 28케이스 × 반복 2회 = 케이스당 2샘플 합산)

| 전략 | 케이스 | 중앙값 | p90 |
| --- | --- | --- | --- |
| keyword | 28 | 17.1 | 19.6 |
| keyword_graph | 28 | 26.7 | 33.5 |
| vector_graph | 28 | 30.1 | 34.4 |
| vector_graph_v4 | 28 | 31.4 | 38.6 |
| hybrid | 28 | 50.2 | 57.1 |
| hybrid_tests | 28 | 52.9 | 59.9 |
| hybrid_tests_nokw | 28 | 55.1 | 68.1 |
| hybrid_tests_fb_keyword | 28 | 20.1 | 23.2 |
| hybrid_tests_fb_keyword_graph | 28 | 21.8 | 26.2 |
| ai_perf_keyword | 28 | 112.5 | 122.5 |
| hybrid_aiperf | 28 | 149 | 162.5 |
| hybrid_aiperf_fb_keyword | 28 | 112.2 | 117.8 |
| hybrid_aiperf_fb_keyword_graph | 28 | 125 | 138.5 |

- 측정 시 케이스 간 지연은 같은 프로세스에서 이어 쟀다. 그래프 파생 캐시(`source_knowledge.derived`)는 첫 호출에서 채워지므로 이 수치는 웜 상태다. 첫 요청(콜드)은 따로 재지 않았다.
- 이전 기록(graph-cache, studio 143 → 약 38ms)은 다른 부하·다른 하네스에서 잰 값이라 이 표와 직접 비교하지 않는다.

## 결과 2: 품질 회귀 확인 (전체 28케이스, all)

| 전략 | recall@5 | recall@10 | MRR | 2026-12-03 기록 |
| --- | --- | --- | --- | --- |
| keyword | 0.006 | 0.025 | 0.062 | 0.006 / 0.025 / 0.062 (일치) |
| keyword_graph | 0.006 | 0.025 | 0.060 | 0.006 / 0.025 / 0.060 (일치) |
| vector_graph | 0.451 | 0.688 | 0.649 | 0.451 / 0.688 / 0.649 (일치) |
| hybrid | 0.473 | 0.630 | 0.727 | 기록 없음 (확인 못함) |
| hybrid_tests (제품 기본 경로로 기록됨) | 0.538 | 0.679 | 0.779 | 기록 없음 (확인 못함) |

- 오류 기록: 28케이스 × 전 전략에서 `errors`는 0건. 하이브리드 경로가 조용히 fallback한 경우도 래퍼가 막는 조건이 걸려 있어 통과했다.
- 기록된 3개 전략은 소수점 셋째 자리까지 같다. 하이브리드 계열의 28케이스 기준 수치는 확인한 기록 파일에 없어서 비교하지 못했다.

## 해석과 한계

- 키워드·그래프 파생 비용은 DB 왕복 포함 20~30ms대라 작다. 하이브리드는 약 50~55ms로, 벡터 검색과 RRF·2-hop 확장이 더해진 값이다.
- `ai_perf_keyword` 계열(112~149ms)은 키워드 점수 계산이 느리다. 현재 제품 경로가 아니다.
- 케이스 28개, 반복 2회, 단일 머신이라 p90은 참고용이다. 운영 지연과는 다르다.
- 승인 차단 건수 등 운영 로그 기반 모니터링은 이 측정에 포함되지 않았다.

## 인계

- JS: 하이브리드 28케이스 기준 기록값이 필요하면 2026-12-03 또는 후속 기록에서 찾아 대조한다. 현재 확인된 기록은 없다.
- 래퍼(`timing_wrapper.py`)는 scratch에만 있다. 반복 측정을 자주 할 계획이면 평가 스크립트에 옵션으로 넣는 것을 검토한다(범위 결정은 JS).
- 측정 DB는 정지·삭제했다(`down`, tmpfs라 데이터 없음).
