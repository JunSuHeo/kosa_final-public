# 골든셋 검색 평가 실행 결과 (2026-12-05)

이 문서는 `PRJ/scripts/knowledge_retrieval/golden.json` 28개 케이스를 `evaluate.py`로 오프라인 실행한 결과다. 실행 원본은 `PRJ/.research/knowledge-retrieval/result-2026-12-05T130940+0000.json`에 있으며 Git에서 제외된다.

## 실행 조건

- 명령: `PRJ/backend`에서 `uv run --frozen python ../scripts/knowledge_retrieval/evaluate.py` (출처: `evaluate.py` 상단 docstring)
- DB: `scripts/knowledge_retrieval/compose.yaml`의 격리 pgvector DB(`studio_knowledge_eval`). 실행 후 `down`으로 정리했다. 서비스 DB는 사용하지 않았다.
- 임베딩: 로컬 Ollama `embeddinggemma`. 외부 LLM·유료 API 호출은 없다.
- Graphify: `graphifyy==0.9.124`를 scratch venv에 `--require-hashes`로 설치 (출처: `PRJ/backend/graphify-requirements.txt`).
- 저장소: `studio`는 커밋 `a10cad2`, `jpetstore`는 `mybatis/jpetstore-6` 커밋 `20055b5` (출처: `golden.json` `repos`). 분석 결과는 `ready`였다.
- 케이스: 28개 (studio 16, jpetstore 12). needs_graph 18개, no_graph 10개.

## 결과 (all 28 케이스)

| 전략 | recall@5 | recall@10 | MRR |
| --- | --- | --- | --- |
| keyword | 0.006 | 0.025 | 0.062 |
| keyword:no_rules | 0.164 | 0.230 | 0.204 |
| vector_graph | 0.451 | 0.688 | 0.649 |
| hybrid | 0.473 | 0.630 | 0.727 |
| **hybrid_tests** | **0.538** | 0.679 | **0.779** |
| hybrid_tests_nokw | 0.484 | **0.735** | 0.694 |
| hybrid_aiperf | 0.511 | 0.649 | 0.678 |
| hybrid_tests_fb_keyword | 0.202 | 0.311 | 0.361 |
| ai_perf_keyword | 0.071 | 0.146 | 0.094 |

needs_graph 18개 기준 recall@5는 hybrid_tests가 0.522로 가장 높았다. studio 16개 기준 hybrid_tests는 0.583, jpetstore 12개 기준 hybrid_tests는 0.478이다. 전체 전략별 수치는 원본 JSON의 `summary`에 있다.

## 해석

- 기본 keyword 전략은 규칙 파일(README, AGENTS.md, package.json 등)을 먼저 올려서 거의 맞히지 못했다. `:no_rules`를 붙이면 점수가 오르는 것으로 이 영향을 확인했다.
- 벡터+그래프 계열(`vector_graph`, `hybrid*`)이 keyword 계열보다 크게 높았다.
- `hybrid_tests`(테스트 파일을 뒤로 밀기)가 recall@5와 MRR에서 가장 높았다.
- 폴백 전략(`*_fb_keyword`)은 인덱스가 없을 때 쓰는 경로라 점수가 크게 낮다. 정상 경로가 아니라는 점을 발표에서 구분해야 한다.
- 실제 제품 기본값이 어느 전략인지는 이 실행 결과만으로 확정하지 않았다. 채택 여부는 관련 기록과 소스(`repositories.py`의 설정 기본값)에서 따로 확인해야 한다.

## 한계와 미확인

- 골든셋 28개의 검수 상태를 이 실행에서 확인하지 않았다. 기록(2026-12-04 follow-up Q53)에는 새 24개 케이스가 JS 검수 전 draft라고 되어 있다. 검수가 끝나지 않은 케이스가 포함되어 있다면 수치는 잠정값이다.
- 케이스가 28개뿐이라 전략 간 차이 일부는 표본이 작아서 우연일 수 있다.
- 실행 시간·비용 기록은 없다(오프라인, 모델 호출 0).
- jpetstore는 scratch에 clone 후 analysis_paths 제한 없이 분석됐다. studio는 `PRJ`만 분석 대상이다(출처: `golden.json` repo note).
