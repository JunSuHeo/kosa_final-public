# PR3: API 명세 근거 묶음 (evidence pack)

- 날짜: 2026-12-03 (Asia/Seoul)
- 브랜치: `feat/knowledge-retrieval-api-spec-pack` (처음 a973e16 기반, 2026-12-03 JS 승인으로 `feat/knowledge-retrieval-hybrid` 271208b 위로 rebase)
- 담당 팀원: JS
- 참여 AI 에이전트: Claude(dev-opus) — 구현·측정·기록
- 상위 기록: [README.md](README.md) (전체 PR 계획). 이 파일은 PR3 전용이며 README는 수정하지 않는다.

## 목표·완료 조건

- api_spec 생성 때 기획의 기본 근거(`source_context.evidence`, 불변)와 별도로 근거 묶음을 만들고, 근거 ID를 해석하는 모든 곳이 기본 ∪ 묶음으로 동작한다.
- 묶음은 `studio_api_specs.evidence_pack`(새 컬럼)에 한 번만 저장하고 snapshot_id·hash로 고정한다.
- 상한: 최대 20개, `MAX_MODEL_BYTES` 50%(16,000 bytes) 이하, 기본 근거와 ID 중복 제외, 파일당 3개.
- fallback: 인덱스 없음/임베딩 실패 → `keyword_graph` → `keyword`, 후보 0이면 빈 묶음. 사용한 경로를 결과 `retrieval`에 기록.
- 병합 기준: route 검증 통과율이 기준선(묶음 없음)보다 높아야 한다. 미달이면 기능 플래그 기본 off.

## 측정 설계 (모델 호출 전 사전 등록)

- 저장소: golden.json의 `jpetstore`(mybatis/jpetstore-6 @ 20055b5b, Spring MVC → `route_verification.spring_mvc` 지원). 분석은 제품 `process_analysis`(knowledge-v3, Graphify 0.9.124, Ollama embeddinggemma), 격리 pgvector(Compose 프로젝트 `studio-apispec-pack-eval`, 127.0.0.1:54351, tmpfs).
- 기획: [api_spec_cases.json](../../../../PRJ/scripts/knowledge_retrieval/api_spec_cases.json) 5개(주문 내역, 장바구니 수량, 상품 검색, 회원정보 수정, 주문 전 배송지). 한국어 요구사항·기능·흐름을 직접 작성했다(기획 생성 AI 호출 없음). 각 케이스의 `expected_routes`(재사용·수정해야 할 기존 경로, 총 13개)는 결과를 보기 전에 고정했다.
- 기본 근거: 제품 `planning_context`(기본 설정, 하이브리드 꺼짐)를 기획 요청 문장으로 호출한 결과.
- 조건: `baseline`(기본 근거만) vs `pack`(기본 + `api_spec_evidence.build` 결과). 같은 기본 근거·같은 묶음을 반복마다 재사용한다.
- 호출 수: 5 케이스 × 2 조건 × 2 반복 = **20회** (제품 `generate_api_spec`, provider·model은 서비스 .env의 설정을 읽음, prompt `api_spec.v1`, max_tokens 16000, reasoning low). 키 값은 기록하지 않는다. 동시 4개.
- 지표: (주) route 검증 통과율 = 서버 확인기 `confirmed` / reuse+modify 엔드포인트, (보조) 기대 경로 재현 = 기대 경로 중 confirmed로 나온 수 / 기대 경로 수, 형식·근거 검증 실패 수, 토큰 사용량.
- 판정: pack 통과율 > baseline 통과율이면 기본 on 후보, 아니면 `API_SPEC_EVIDENCE_PACK=false` 유지.
- 드라이런(모델 호출 없음)에서 확인한 입력: 모든 케이스 기본 근거 34개(요청이 한국어라 키워드 시드가 없어 `retrieval=keyword`, 각 파일 첫 16줄), 묶음 20개·12,837~15,784 bytes·`vector_graph`. 회원정보 수정 묶음에는 AccountController가, 배송지 묶음에는 CartController가 없다(검색 결과 그대로, 조정하지 않음).

## 측정 실행 상태: 실제 모델 호출 미실행

- 위 20회 호출 명령은 실행 환경의 권한 분류기가 거부해 **실행되지 않았다**(호출 0회, 비용 0). 유료 호출 승인은 작업 지시문 경유로만 전달돼 실행 권한으로 인정되지 않았다. 우회하지 않았다.
- 따라서 병합 기준(route 검증 통과율 baseline < pack)은 **미확인**이다. 기준에 따라 `API_SPEC_EVIDENCE_PACK` 기본값은 `false`로 둔다.
- 실행된 것은 드라이런(실제 분석·Graphify·Ollama·pgvector, 모델 호출 없음)뿐이다. 요약: [logs/pr3-pack-dryrun-2026-12-03.json](logs/pr3-pack-dryrun-2026-12-03.json)(경로·개수만).
- 사용자가 직접 승인하면 아래 명령 한 번으로 사전 등록한 설계 그대로 측정한다(PRJ/backend, 격리 DB를 먼저 올림):

```bash
KNOWLEDGE_EVAL_DB_PORT=54351 docker compose -p studio-apispec-pack-eval -f ../scripts/knowledge_retrieval/compose.yaml up -d --wait
uv run --frozen python ../scripts/knowledge_retrieval/api_spec_pack_eval.py \
  --database-url postgresql://studio:studio@127.0.0.1:54351/studio_knowledge_eval \
  --repos-root <scratch>/pack-eval-repos --graphify <graphify venv>/bin/graphify \
  --llm-env <서비스 PRJ/.env> --repeats 2 --workers 4
KNOWLEDGE_EVAL_DB_PORT=54351 docker compose -p studio-apispec-pack-eval -f ../scripts/knowledge_retrieval/compose.yaml down
```

## 구현

- `backend/app/api_spec_evidence.py`(신규): 기능별 질의(제목·설명 + 기능이 연결된 흐름 노드 제목 + 요구사항 제목·설명, 2,000자), 교체 가능한 검색기 `RETRIEVER = vector_graph`(`source_knowledge.search` 결과 경로 + 기본 근거 파일을 시작점으로 한 그래프 1-hop 이웃), 질의별 순위를 `repositories.fuse`(RRF)로 합침. 파일 안에서는 벡터 적중 청크가 덮는 16줄 창 → 키워드 점수 → 줄 순서. `repositories.evidence_item`/`take_evidence`를 그대로 써서 ID 형식(sha256(snapshot:path:start:end))과 파일당 3개 규칙이 기본 근거와 같다. 규칙 파일은 제외(기본 근거에 이미 들어감).
- fallback: 지식 인덱스 없음 → `keyword`, 임베딩 URL 없음·임베딩/벡터 조회 실패 → `keyword_graph`(키워드 상위 8개 + 기본 근거 경로의 1-hop 이웃), 후보 0 → 빈 묶음(그대로 생성 진행).
- `migrations/011_api_spec_evidence_pack.sql`: `evidence_pack jsonb` 추가, 값이 있는 묶음의 변경을 거부하는 트리거.
- `api_specs.py`: 플래그가 켜져 있고 묶음이 없을 때만 생성 전에 묶음을 만들어 저장(`evidence_pack IS NULL` 조건). 저장된 묶음은 재시도에서 그대로 쓰고 snapshot_id·hash를 확인한다. 모델 입력·`validate_api_spec`·`verify_routes`·`_public_result` 4곳 모두 기본 + 묶음 목록을 쓴다. 결과에 `retrieval`을 붙인다.
- 판단: 모델 입력은 `source_context.evidence`에 묶음을 이어 붙인 사본이라 프롬프트(`api_spec.v1`)를 바꾸지 않았다. 프롬프트 버전을 올리면 대기 중인 명세가 버전 불일치로 실패하기 때문이다. revision의 `source_context`는 바뀌지 않는다(테스트로 확인).
- `planning.py`·`source_review.py`: 기획 정책·구현 지침의 근거만 검사하고 api_spec 결과를 읽지 않아 수정하지 않았다.
- 프론트: `ApiSpecView`의 코드 위치는 서버(`_public_result`)가 찾아 준 위치를 그대로 그리므로 조회 로직 변경은 필요 없었다. `ApiSpecResult.retrieval` 타입과 "추가 근거 검색 경로" 한 줄만 추가.
- 계약: `check_contracts.py`가 변경 없이 통과. API 명세 조회 응답은 OpenAPI에 응답 모델이 없고, AI 출력 형식(`api-spec.schema.json`)은 바뀌지 않아 docs/spec 변경 없음.
- 병렬 작업 파일(`source_knowledge.py`, `repositories.py`, `golden.json`, `evaluate.py`)은 수정하지 않았다. 다만 `source_knowledge.search`/`path_links`, `repositories.fuse`/`evidence_item`/`take_evidence`/`SECRET`/`RULE_FILES`/`MAX_MODEL_BYTES`, `evaluate.checkout`/`analyzed`를 가져다 쓰므로 그쪽 이름·동작이 바뀌면 영향을 받는다.

## 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-apispec-pack-test --profile test run --build --rm test` | 426 passed, 2 skipped(opt-in) | mock, 격리 DB |
| PRJ/backend | opt-in: 격리 pgvector(`studio-apispec-pack-optin`, 127.0.0.1:54352, tmpfs) + scratch Graphify, `uv run --frozen pytest -q tests/test_source_knowledge.py tests/test_api_spec_evidence.py tests/test_api_specs.py` | 79 passed | 실제 Graphify·pgvector, 임베딩은 fixture |
| PRJ/backend | `uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 16 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/backend | `api_spec_pack_eval.py --dry-run`(격리 pgvector 54351, 실제 Graphify·Ollama) | 5 케이스 묶음 20개·12,837~15,784 bytes·`vector_graph` | 실측, 모델 호출 없음 |
| PRJ/backend | `api_spec_pack_eval.py --repeats 2` | 미실행(권한 거부) | — |

신규 테스트(`tests/test_api_spec_evidence.py`, 8개): 상한(20개·16,000 bytes·파일당 3개·기본 ID 제외)·ID 형식·revision 불변, 묶음 근거 인용이 검증·경로 확인기·개발자 응답에서 통함, 저장 묶음 재사용·트리거 불변·hash 변조 시 실패, 플래그 off 결과 동일, fallback 3경로와 빈 묶음.

## 인계·남은 질문

1. 실제 모델 측정(20회)을 사용자 직접 승인으로 실행할지. 결과가 나오기 전까지 기본값 off.
2. 드라이런에서 회원정보 수정 묶음에 AccountController, 배송지 묶음에 CartController가 빠졌다(테스트·JSP·도메인 클래스가 상위를 차지). 사전 등록 원칙에 따라 측정 전에는 조정하지 않았다. 측정 후 개선 후보: 테스트 파일 제외, 컨트롤러 우선 등.
3. 기본 근거가 한국어 요청에서 키워드 시드를 못 찾아 각 파일 첫 16줄(라이선스 머리말 등)로 채워진다. 이 경우 기준선 모델도 컨트롤러 파일의 첫 발췌를 인용해 경로 확인이 통과할 수 있다(확인기는 파일 단위 일치).
4. 마이그레이션 번호 011은 다른 브랜치와 겹칠 수 있다. 병합 순서에 따라 번호 조정이 필요할 수 있다.

## Rebase (271208b) 후 갱신

- 충돌: `config.py`, `.env.example`, `rules/infra.md`. 상위의 `SOURCE_HYBRID_RETRIEVAL=true`(기본 on)를 그대로 두고 `API_SPEC_EVIDENCE_PACK=false` 줄만 더했다. `rules/backend.md`는 자동 병합.
- 함수 경계 확인: 상위에서 바뀐 것은 `build_graph(cluster→hybrid)`, `vector_paths(c, snapshot_id, vector)`, `hybrid_evidence`/`planning_context`의 `vector` 인자, 테스트 강등(`is_test`)이다. 이 PR이 쓰는 `source_knowledge.search`/`path_links`/`KnowledgeError`, `repositories.fuse`/`evidence_item`/`take_evidence`/`SECRET`/`RULE_FILES`/`MAX_MODEL_BYTES`, `evaluate.checkout`/`analyzed`는 시그니처가 같아 코드 수정이 필요 없었다. 근거 묶음에는 상위의 테스트 강등을 적용하지 않았다(측정 전 설계 고정).
- 마이그레이션: 271208b의 마지막은 `010_api_specs.sql`이라 `011_api_spec_evidence_pack.sql` 번호를 유지했다.
- 측정 기준선 변경: 제품 기본값이 하이브리드가 되어 `api_spec_pack_eval.py`가 knowledge-v4 스냅샷(`analyzed(repo, hybrid=True)`)을 분석하고, 기본 근거를 제품 기본 `planning_context`(하이브리드)로 만든다(위 사전 등록의 "하이브리드 꺼짐" 문구를 대체). 호출 수·조건·지표·판정은 같다.
- 드라이런(v4, 모델 호출 없음, [logs/pr3-pack-dryrun-v4-2026-12-03.json](logs/pr3-pack-dryrun-v4-2026-12-03.json)): 5 케이스 모두 기본 근거 `retrieval=hybrid`, 38~40개, 분석 버전 `git-text.v1.knowledge-v4`. 묶음 20개·11,988~15,522 bytes·`vector_graph`. 이제 회원정보 수정 묶음에 AccountController가 들어간다. 배송지 묶음에는 여전히 CartController(`/cart/checkout`)가 없지만 기본 근거에 CartController가 있다.

### Rebase 후 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-apispec-pack-test --profile test run --build --rm test` | 428 passed, 3 skipped(opt-in) | mock, 격리 DB |
| PRJ/backend | opt-in(`studio-apispec-pack-optin`, 127.0.0.1:54352, tmpfs, scratch Graphify) `pytest tests/test_source_knowledge.py tests/test_api_spec_evidence.py tests/test_api_specs.py` | 82 passed | 실제 Graphify·pgvector, 임베딩 fixture |
| PRJ/backend | `check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| PRJ/backend | `pytest ../scripts/tests -q` | 16 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | `sh scripts/e2e.sh` 1회차(이 브랜치) | 실패 1: `source-planning.spec.ts` "GitHub 승인 후 업무 연결 등록에서 비공개 저장소를 선택한다"(로그인 화면으로 튕김 "계정 설정이 변경되어 로그아웃") | mock AI, 격리 Compose(실행별 프로젝트·볼륨, 자동 정리) |
| PRJ/ | `sh scripts/e2e.sh`, 기반 271208b(분리 체크아웃) | 실패 1: `app-journey-regressions.spec.ts`(로그아웃·저장 실패 계정 입력), source-planning은 통과 | 같은 조건 비교 |
| PRJ/ | `sh scripts/e2e.sh` 2회차(이 브랜치) | **전체 통과**(exit 0) | 같은 조건 |

- 판단: 실패한 두 테스트는 브랜치마다 달랐고, 같은 브랜치 재실행에서 통과했으며, 둘 다 로그인·세션 경로라 이 변경(플래그 off 기본)과 무관한 불안정 테스트로 본다. 실패 증거는 `PRJ/.research/e2e.0GlKMoRc`, `PRJ/.research/e2e.fDAy1VRg`(Git 제외)에 남겼다.
- 1회차 worker 로그 끝부분에 `api_spec_failed ... type=TypeError` 1건이 있었다(예외 문구는 기록하지 않는 설계라 원인 미확인). 플래그 off에서 이 PR이 추가한 경로는 `row["evidence_pack"]`(None)과 `merge(…, None)`뿐이라 TypeError를 낼 수 없다. 가설: E2E가 테스트마다 DB를 초기화하는 사이 worker가 이미 집은 명세의 프로젝트 행이 사라져 `_check_pins`의 `project["code_snapshot_id"]`가 None 접근이 되는 기존 경쟁(미확인).

## 유료 측정 준비 (실행하지 않음)

- 격리 DB 컨테이너 `studio-apispec-pack-eval-db-1`(Compose 프로젝트 `studio-apispec-pack-eval`, 127.0.0.1:54351, tmpfs)를 정리하지 않고 남겨 두었다. jpetstore knowledge-v4 분석·Graphify 그래프·임베딩 인덱스가 들어 있어 다시 분석하지 않는다. 컨테이너를 내리면 tmpfs라 사라지고, 같은 명령이 다시 분석한다(약 15초).
- 필요: 호스트 Ollama(127.0.0.1:11434, embeddinggemma — 기본 근거와 묶음의 질의 임베딩), scratch Graphify, 서비스 `PRJ/.env`의 공급자·모델·키(값은 출력하지 않음).
- 예상 모델 호출: 5 케이스 × 2 조건 × 2 반복 = **20회**(서비스 .env 기준 `openai`/`gpt-6-luna`, `api_spec.v1`, max_tokens 16000, reasoning low). 다른 유료 호출 없음.
- 측정 후 정리: `docker compose -p studio-apispec-pack-eval -f PRJ/scripts/knowledge_retrieval/compose.yaml down`.
