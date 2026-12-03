# PR3: API 명세 근거 묶음 (evidence pack)

- 날짜: 2026-12-03 (Asia/Seoul)
- 브랜치: `feat/knowledge-retrieval-api-spec-pack` (기반 `feat/knowledge-retrieval-hybrid` a973e16)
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
