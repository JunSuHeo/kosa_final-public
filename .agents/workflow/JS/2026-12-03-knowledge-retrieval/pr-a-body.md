## 요약

기획 근거 선택(`repositories.planning_context`)을 키워드 단독에서 하이브리드 검색으로 바꾸고, 그 품질을 재는 오프라인 평가 기반을 추가한다. 하이브리드는 키워드, pgvector, 가중 2-hop 그래프 순위를 RRF로 합친다. 기본값은 `SOURCE_HYBRID_RETRIEVAL=true`다.

- 평가: 골든셋 28개(PRJ 16개, 고정 SHA의 jpetstore-6 12개, 외부 저장소는 실행 시 clone). `PRJ/scripts/knowledge_retrieval/evaluate.py`가 recall@5/@10과 MRR을 케이스별·전체·needs_graph별로 낸다. 격리 pgvector compose(127.0.0.1:54341, tmpfs)만 쓴다.
- 검색(`repositories.hybrid_evidence`):
  - 규칙 파일은 순위 경쟁과 벡터 후보 상한에서 빼고, 파일마다 첫 유효 발췌 창 하나씩 최대 3개를 따로 둔다.
  - 벡터 후보는 파일별 최고 청크 기준으로 최대 40개 파일이다.
  - 요청에 테스트 언급이 없으면 테스트 파일을 뒤로 보낸다.
  - 예산(32,000 bytes, 40개, 파일당 3개)은 그대로다.
  - 인덱스가 없으면 `keyword`, 임베딩에 실패하거나 코드 벡터 후보가 없으면 `keyword_graph`로 내려간다. 어느 경로였는지 `source_context.retrieval`에 남는다.
- 그래프(`source_knowledge`):
  - 하이브리드일 때 `--no-cluster`로 추출한 간선 순서를 그대로 두고, 복사본에 `graphify cluster-only --no-label`을 실행해 노드 커뮤니티만 붙인다(LLM 없음). 분석 버전은 `knowledge-v4`다. 지식 검색 API 결과는 v3와 같다.
  - 별도 프레임워크 간선(JSP 뷰, MyBatis statement)은 넣지 않는다. JSP 뷰 간선은 순위를 낮췄고, statement 간선은 기존 매퍼 간선과 같은 파일 쌍이라 점수에 영향이 없었다.
  - `modules`(클러스터 모듈 지도, 최대 10개)를 남긴다. 플래그를 끄면 기존 v3와 기존 순위를 그대로 쓴다.
- 계약: `SourceContext`에 선택 필드 `retrieval`과 `modules`를 추가했다(`snapshot.schema.json`, `openapi.json`, `types.ts`). 기존 revision도 그대로 유효하다.
- 미리보기와 프로젝트 생성(`main.create_project`):
  - 잠금 없는 읽기로 소유권·배정·스냅샷 연결(생성은 재요청 여부도)을 먼저 확인한다. 권한이 없거나 재요청이면 임베딩하지 않는다.
  - 트랜잭션을 닫은 상태에서 질문을 임베딩하고, 근거 계산·저장 트랜잭션에서 다시 검사한다. 잠금 안에서는 임베딩 서버를 호출하지 않는다.
  - 질문 텍스트가 임베딩 서버로 전달된다는 점을 `docs/spec/README.md`에 적었다(생성 모델 호출 없음).
- 분석 재시도: 실패한 스냅샷이 다른 분석 버전(예: 기본값 변경 전 v3)이면 같은 커밋의 현재 버전 스냅샷을 예약한다.
  - live 동의 확인에서 fingerprint가 다르고 생성 근거가 `hybrid`면 `keyword_graph`로 다시 계산해 미리보기와 맞춘다.
- 문서: `.env.example`, `rules/backend.md`, `rules/infra.md`, `docs/spec/README.md`.
- 평가 스크립트: libpq가 해석한 접속 대상과 실제 연결이 루프백 평가 DB인지 확인하고, 재사용 인덱스의 임베딩 모델·Graphify 버전을 검사한다.
- 평가 전용 비교: `feat/ai-perf-retrieval`의 키워드 점수(`ai_perf_keyword.py`)를 옮겨 비교했다. 제품은 이 파일을 import하지 않는다.

## 측정 결과 (골든셋 28개, 실제 Graphify 0.9.124와 Ollama embeddinggemma, 격리 DB, 리뷰 반영 후 1회)

| 전략 | recall@10 | MRR | needs_graph recall@5 |
| --- | --- | --- | --- |
| keyword_graph (기존 기획 근거) | 0.025 | 0.060 | 0.009 |
| vector_graph (지식 검색 API, v3와 v4 같음) | 0.688 | 0.649 | 0.401 |
| **하이브리드 채택 구성** | **0.679** | **0.779** | **0.522** |
| 채택 구성의 fallback: 인덱스 없음 / 벡터 없음 | 0.311 / 0.299 | 0.361 / 0.243 | 0.185 / 0.139 |

- 병합 기준(Q26, JS 승인):
  - keyword_graph보다 recall@10과 MRR이 명확히 높다.
  - MRR이 vector_graph보다 높다.
  - recall@10이 vector_graph보다 0.03 넘게 낮지 않다(≥ 0.658). 28개 기준으로 0.03은 약 1케이스다.
  - 채택 구성은 세 기준을 모두 통과한다. 리뷰 반영 전 측정은 0.684 / 0.804였고, 벡터 후보를 파일 단위로 바꾸고 규칙 파일을 뺀 뒤 0.679 / 0.779가 됐다(가중치 조정 없음).
- 튜닝은 기록된 3회뿐이다. 변형(JSP 뷰 연결, 키워드 제외 RRF, ai-perf 키워드 점수 0.649 / 0.717)은 각각 1회 측정해 채택하지 않았다. 이전 기록의 "statement 연결로 개선"은 JSP 간선 제거 효과로 정정했다.
- 상세와 요약 JSON은 `.agents/workflow/JS/2026-12-03-knowledge-retrieval/README.md`와 `logs/`에 있다.

## 검증

| 항목 | 명령 | 결과 | 시점·범위 |
| --- | --- | --- | --- |
| 백엔드 테스트 | `PRJ`: `docker compose -p studio-knowledge-q43-test --profile test run --build --rm test` | 실행, 423 passed, 4 skipped(opt-in) | 리뷰 반영 작업 트리(d9e0b39 + 이 커밋) |
| opt-in 지식 테스트 | 격리 pgvector(127.0.0.1:54342, tmpfs `studio_test`) + 실제 Graphify, `uv run --frozen pytest -q tests/test_source_knowledge.py` | 실행, 17 passed (임베딩은 fixture) | 같음 |
| 계약 검사 | `APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py` | 실행, 4 contracts, 4 examples 통과 | 같음 |
| 평가 스크립트 단위 테스트 | `uv run --frozen pytest ../scripts/tests -q` | 실행, 20 passed | 같음 |
| 평가 측정 | `evaluate.py` (격리 DB 54341, 실제 Graphify·Ollama, 유료 호출 없음) | 실행 1회, 위 수치, 케이스 오류 0 | 같음 |
| 프런트엔드 빌드 | `npm ci && npm run build` | 실행, 통과 | 같음 |
| E2E | `sh scripts/e2e.sh` (mock AI, 격리 compose, 기본값 on) | 실행, 120 passed | 515d9b5 (`git archive` 사본) |
| 실제 LLM 호출 | - | 미실행(mock). 근거 선택만 바꾸고 프롬프트는 바꾸지 않음 | - |

## 배포·운영 영향

- API와 worker의 `SOURCE_HYBRID_RETRIEVAL` 값을 같게 맞춘다. 켜면 미리보기와 생성에서 질문 하나를 임베딩한다(제한 5초).
- 기존 v3 스냅샷은 계속 쓸 수 있지만 클러스터(모듈 지도)가 없다. 새 품질을 쓰려면 다시 분석하고 업무를 다시 게시한다.
- 미리보기가 `hybrid`였는데 생성 때 임베딩이 실패하면 409가 난다. 사용자가 다시 시도해야 한다.

## 남은 작업

- 생성·미리보기 지연(측정만, 수정하지 않음, 격리 DB의 v4 스냅샷, 골든 요청별 중앙값):
  - studio(189 파일, 그래프 JSON 655KB): 인덱스 행 읽기 9.2ms, 인접 목록 0.6ms, 2-hop 확장 0.5ms, 모듈 지도 0.7ms, 질문 임베딩 20.5ms, 벡터 조회 10.1ms, `planning_context` 전체(벡터 제공) 141.9ms 중 키워드 채점 약 118ms.
  - jpetstore(86 파일, 350KB): 인덱스 행 읽기 4.1ms, 인접 목록 0.3ms, 확장 0.3ms, 모듈 지도 0.2ms, 임베딩 33.0ms, 벡터 조회 4.2ms, 전체 38.3ms.
  - 그래프 쪽은 작고 키워드 채점이 대부분이다. 큰 저장소에서 그래프 JSON 크기와 키워드 채점 시간을 후속으로 측정한다.

- 근거 ID 환각 후속: 모델이 존재하지 않는 근거 ID를 인용하는 문제는 이 PR 범위 밖이다. 후속 작업으로 다룬다.
- E2E(`make e2e`) 실행과 결과 기록.
- 골든셋 28개는 에이전트 초안을 JS가 검수한 것이고, 실제 업무 저장소 품질은 확인하지 않았다.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
