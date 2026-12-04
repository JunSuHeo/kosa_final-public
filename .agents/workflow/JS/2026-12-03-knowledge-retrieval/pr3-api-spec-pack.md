# PR3: API 명세 근거 묶음 (evidence pack)

> 로그 형식: `logs/pr3-*.json`은 요약 JSON(조건별 요약, 케이스별 입력 개수, 실행별 개수·토큰)이다. 근거 경로·엔드포인트 경로를 포함한 원본은 Git 제외 경로 `PRJ/.research/knowledge-retrieval/raw/`에 같은 파일명으로 둔다(코드 원문 없음). 아래 본문의 "원본"/"결과" 링크는 이 요약을 가리킨다.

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

## 유료 측정 결과 (메인 세션 실행, 2026-12-03) 와 진단

- 실행: 메인 세션에서 위 명령 1회. 결과 [logs/pr3-live-2026-12-03.json](logs/pr3-live-2026-12-03.json)(경로·판단·토큰만, 코드 원문 없음). 호출 20회(5 케이스 × 2 조건 × 2 반복), `openai`/`gpt-6-luna`, `api_spec.v1`.
- 토큰: baseline 141,990(입력 127,384 / 출력 14,606), pack 188,977(입력 173,134 / 출력 15,843), 합계 330,967. 금액은 단가표를 확인하지 않아 산출하지 않았다.

| 조건 | 실행 | 실패 | reuse+modify | confirmed | 통과율 | 기대 경로 | create |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 10 | 0 | 12 | 0 | 0.0 | 0/26 | 7 |
| pack | 10 | 1 | 13 | 0 | 0.0 | 0/26 | 3 |

미확인 이유는 전부 `not_found`(baseline 12, pack 13).

### 진단 (유료 호출 없음, 격리 DB의 같은 스냅샷)

1. **경로 확인기 버그 아님, 측정 저장소 선택 결함.** `spring_mvc` 추출기는 jpetstore를 정상 인식한다: web.xml의 `dispatcher`(`/`), `spring-mvc.xml`의 `mvc:annotation-driven`, component-scan `org.mybatis.jpetstore.web.controllers`, 컨트롤러 5개 등록, 클래스 접두사·배열 값(`{"", "/"}`) 포함 매핑 25개를 모두 읽는다. 그러나 모든 핸들러가 JSP 화면 이름(String)을 반환해 응답 종류가 `unknown`이고, `routes.v1`은 설계상 응답 본문(`@ResponseBody`/`@RestController`)이나 안전한 `jsonView`만 API 경로로 등록한다(rules/backend.md "API 경로 확인", `test_spring_mvc_routes.py`). 그래서 추출 경로 0개 → 모든 reuse/modify가 `not_found` → 두 조건 모두 구조적으로 0이다. 인용 파일 일치(`uncited_file`) 단계까지 가지 않았다.
2. 정규화·매칭: 모델이 낸 reuse/modify 경로 25개는 전부 실제 선언된 핸들러(메서드 + 정규화 경로)와 일치했다. 확인기를 바꾸면 화면 핸들러를 API로 확인하게 되어 제품 의미가 바뀌므로 수정하지 않았다.
3. 기대 경로 13개(× 2 반복 = 26): 13개 모두 고정 커밋에 선언돼 있고, 매칭은 `(method, path)` 일치(`modify`는 `current`)로 맞다. 다만 같은 이유로 확인기 기준으로는 하나도 확인될 수 없다.
4. pack 실패 1건(cart-quantity, 반복 1): `ApiSpecError`(형식·근거 서버 검증 실패). 하네스가 예외 종류만 저장해 세부 원인(인용 원문 불일치, 경로 변수 등)은 확인할 수 없다. 재호출 없이 알 수 없다.
5. studio 저장소(FastAPI)도 대안이 아니다: `main.py`(42,255 bytes)가 분석 상한으로 빠져 추출 경로가 0개다.
6. 이 결함은 유료 호출 전에 드라이런에서 확인기 추출 수를 봤다면 막을 수 있었다(내 누락).

### 재채점 (저장된 출력만, 유료 호출 없음)

- 제품 지표(route 검증 통과율)는 같은 확인기로 재채점해도 baseline 0/12, pack 0/13으로 같다. **병합 기준은 이 측정으로 판정할 수 없다.**
- 참고 지표(병합 기준 아님, 응답 종류·인용 파일 조건을 뺀 "선언된 핸들러와 일치"):

| 조건 | reuse+modify | 선언 핸들러 일치 | 기대 경로 일치 | create | create인데 이미 선언된 경로 | 묶음 근거를 인용한 reuse/modify |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 12 | 12 | 12/26 | 7 | 1 | 0 |
| pack | 13 | 13 | 13/26 | 3 | 1 | 10 |

  묶음이 있으면 기존 경로를 새로 만드는(create) 제안이 7 → 3으로 줄고 reuse/modify의 10/13이 묶음 근거를 인용했다. 표본이 작고 인용 파일을 저장하지 않아 `uncited_file` 조건은 계산할 수 없다.

### 하네스 수정

- `api_spec_pack_eval.py`: 모델 호출 전 사전 점검(`unverifiable`) — 제품 추출기(`EXTRACTORS`)로 경로를 뽑아 기대 경로 중 확인 불가가 있으면 호출 없이 중단. jpetstore 드라이런에서 13개 모두 확인 불가로 보고됨. 엔드포인트별 `cited_paths`와 `ApiSpecError`의 고정 서버 문구(`error_detail`)를 기록해 다음 측정은 재호출 없이 재채점할 수 있다.
- 회귀 테스트: `scripts/tests/test_api_spec_pack_eval.py`(경로 변수·메서드 무제한·빈 추출 결과). `uv run --frozen pytest ../scripts/tests -q` 17 passed.

### 판정·다음 단계

- 판정: 병합 기준 **미확인**(측정 장치 결함). `API_SPEC_EVIDENCE_PACK` 기본값 false 유지.
- 재측정 필요: 확인기가 추출할 수 있는 JSON API가 있는 고정 저장소(예: `@RestController` 기반 Spring Boot 샘플, 또는 router 구성이 분석 상한 안에 있는 FastAPI 저장소)를 골라 기획·기대 경로를 새로 사전 등록하고, 드라이런 사전 점검이 통과한 뒤 같은 20회 설계로 다시 측정한다. 저장소 선정은 JS 결정 필요.

## 재측정 저장소 선정 (Q34, JS 승인, 유료 호출 없음)

조건: Spring Boot + `@RestController`(가능하면 MyBatis), 라이선스 명확, 핵심 파일이 분석 상한 안, 제품 route 추출기로 기대 경로 13개 이상 확인. 후보를 고정 커밋으로 실제 분석(제품 `process_analysis`, Graphify 0.9.124, Ollama embeddinggemma, 격리 pgvector `studio-apispec-pack-eval` 127.0.0.1:54351, knowledge-v4)하고 `EXTRACTORS`로 경로를 셌다.

| 저장소 | 라이선스 | 커밋 | 분석 파일 | 추출 route | MyBatis | 크기·민감 제외 | 판정 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| gothinkster/spring-boot-realworld-example-app | MIT | ee17e31aafe733d98c4853c8b9a74d7f2f6c924a | 109 | **19** (spring_boot) | 예(XML 매퍼 11) | 크기 제외 0. 민감 내용 14개는 모두 `src/test`(테스트 픽스처 이메일) | **1순위** |
| macrozheng/mall-tiny | Apache-2.0 | a81ec4740a0c7c99a06ebffb43a14168beadffc3 | 95 | **40** (spring_boot) | 예(MyBatis, XML 9) | `sql/mall_tiny.sql`(민감) | 2순위(관리자 권한 관리 도메인) |
| spring-petclinic/spring-petclinic-rest | Apache-2.0 | 476026ae8bc519b197bc70d55f936b3c6449972d | 122 | 1 | 아니오(JPA/JDBC) | `openapi.yml` 67,354 bytes·postman 컬렉션(크기), `SwaggerConfig.java`·readme(민감) | 제외: 컨트롤러가 OpenAPI로 생성되는 인터페이스를 구현해 매핑이 저장소에 없음 |
| newbee-ltd/newbee-mall-api | GPL-3.0 | 0879d5a1fac0c2a42c99eaf70d8b2f6e92aa05a4 | 113 | 0 | 예 | `@SpringBootApplication` 클래스와 관리자 API 7개 등 22개(민감, 저자 이메일 머리말), 스키마 SQL(크기) | 제외 |
| (참고) mybatis/jpetstore-6 | Apache-2.0 | 20055b5b15e353bd8c91551589266136069993c3 | 86 | 0 | 예 | - | 제외: 화면 이름 반환 컨트롤러 |

선택: realworld. 경로 수가 기준을 넘고, 순수 MyBatis XML 매퍼라 그래프의 MyBatis 연결이 쓰이며, 블로그 서비스 기능이 한국어 현업 기획으로 쓰기 쉽다. mall-tiny는 경로가 더 많지만 관리자 권한 관리 한 영역이라 기획 다양성이 낮아 2순위로 둔다.

### 사전 등록 기획 (realworld, [api_spec_cases_realworld.json](../../../../PRJ/scripts/knowledge_retrieval/api_spec_cases_realworld.json))

재사용·수정·신규가 섞이도록 썼다. `expected_routes` 18개(× 2 반복 = 36)는 추출기가 확인하는 19개 중 기획이 재사용·수정해야 할 기존 경로이고, `expected_new`는 새로 필요한 기능(채점하지 않음)이다. 결과를 본 뒤 바꾸지 않는다.

| 케이스 | 요청 | 기대 기존 경로 | 신규 예상 |
| --- | --- | --- | --- |
| article-draft | 글을 쓰다가 임시 저장해 두고, 내 임시 글 목록에서 다시 열어 고친 뒤 발행할 수 있게 하고 싶어요. | `POST /articles`, `GET /articles/{slug}`, `PUT /articles/{slug}` | 임시 글 목록 조회 |
| comment-moderation | 게시글 댓글에 욕설이 있으면 등록을 막고, 글쓴이가 자기 글의 댓글을 지울 수 있고, 다른 사람은 댓글을 신고할 수 있게 하고 싶어요. | `GET /articles/{slug}/comments`, `POST /articles/{slug}/comments`, `DELETE /articles/{slug}/comments/{id}` | 댓글 신고 접수 |
| follow-feed | 작가 프로필에서 팔로우하고, 내 피드에서 팔로우한 작가의 글만 태그별로 걸러 볼 수 있게 하고 싶어요. | `GET /profiles/{username}`, `POST /profiles/{username}/follow`, `DELETE /profiles/{username}/follow`, `GET /articles/feed` | - |
| tag-explore | 인기 태그를 보여 주고 태그를 누르면 그 태그의 글 목록이 나오게 하고, 목록에서 바로 좋아요를 누르거나 취소할 수 있게 하고 싶어요. | `GET /tags`, `GET /articles`, `POST /articles/{slug}/favorite`, `DELETE /articles/{slug}/favorite` | - |
| account-settings | 회원가입 때 약관 동의를 받고, 설정 화면에서 비밀번호를 바꿀 때 현재 비밀번호를 한 번 더 확인하게 하고 싶어요. | `POST /users`, `POST /users/login`, `GET /user`, `PUT /user` | - |

### 드라이런 (모델 호출 없음, [logs/pr3-pack-dryrun-realworld-2026-12-03.json](logs/pr3-pack-dryrun-realworld-2026-12-03.json))

- preflight: 추출 route 19개, 확인 불가 기대 경로 0개 → 통과.
- 기본 근거: 5 케이스 모두 `retrieval=hybrid`, 40개, `git-text.v1.knowledge-v4`.
- 묶음: 5 케이스 모두 20개, `vector_graph`, 13,642~15,973 bytes.
- 경로를 선언한 API 파일 포함 여부(기본 / 묶음): article-draft ArticleApi / ArticleApi·ArticlesApi, comment-moderation CommentsApi / +ArticleApi·CurrentUserApi·UsersApi, follow-feed ArticlesApi·ProfileApi·TagsApi / ArticleApi·ProfileApi, tag-explore ArticleFavoriteApi·ArticlesApi·TagsApi / ArticleApi·ArticleFavoriteApi, account-settings CurrentUserApi·UsersApi / +ArticleFavoriteApi·CommentsApi. 하이브리드 기본 근거가 이미 핵심 API 파일을 상당수 포함하므로 묶음 효과는 jpetstore 예상보다 작을 수 있다(사전 기록).
- 하네스: `--cases` 옵션 추가(기본 realworld). 사례 파일이 저장소·커밋을 직접 고정한다. golden.json은 바꾸지 않았다.

### 실행 대기 (JS 승인 후 메인 세션)

- 예상 호출: 5 케이스 × 2 조건 × 2 반복 = **20회**. 다른 유료 호출 없음.
- 격리 DB 컨테이너 `studio-apispec-pack-eval-db-1`(127.0.0.1:54351, tmpfs)에 realworld 분석·인덱스가 있어 다시 분석하지 않는다. 내려가 있으면 같은 명령이 다시 분석한다(Compose up 필요).

## realworld 유료 측정 결과 (메인 세션 실행, 2026-12-03)

- 결과: [logs/pr3-live-realworld-2026-12-03.json](logs/pr3-live-realworld-2026-12-03.json). 호출 20회(5 × 2 × 2), `openai`/`gpt-6-luna`, `api_spec.v1`. 첫 시도는 `--cases` 상대 경로가 스크립트의 작업 디렉터리 변경 뒤 해석돼 모델 호출 전에 FileNotFound로 끝났고(호출 0), 절대 경로로 다시 실행했다.

| 조건 | 실행 | 실패 | reuse+modify | confirmed | **통과율(주)** | 기대 경로(보조) | create(보조) | 입력 토큰 | 출력 토큰 | 합계 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 10 | 2 | 14 | 14 | 1.000 | 14/36 = 0.389 | 14 | 117,920 | 19,604 | 137,524 |
| pack | 10 | 2 | 22 | 22 | 1.000 | 22/36 = 0.611 | 4 | 161,050 | 20,670 | 181,720 |

- 토큰 합계 baseline 137,524 → pack 181,720(+32%). 두 측정 합계(jpetstore 330,967 + realworld 319,244) 650,211 토큰. 금액은 단가를 확인하지 않아 산출하지 않았다.
- 실패 4건(조건별 2건)은 모두 `ApiSpecError` "<endpoint> cites evidence that is not in the fixed excerpts" — 모델이 입력에 없는 근거 ID를 인용(follow-feed 3건, account-settings 1건).
- **판정 (JS 결정 Q37): 주 지표(route 검증 통과율)는 두 조건 모두 1.0으로 천장이라 판별할 수 없다. 측정 전에 등록한 보조 지표(기대 경로 재현 0.389 → 0.611, 기존 경로를 새로 만드는 create 14 → 4)로 PR3을 채택한다. 이는 사전 병합 기준("통과율 상승")에서 사후에 판정 기준을 바꾼 것이다.** 표본(5 케이스 × 2 반복)이 작고 통계 검정은 하지 않았다.
- 조치: `API_SPEC_EVIDENCE_PACK` 기본값 true(`config.py`, `.env.example`, `rules/infra.md`, `rules/backend.md`). 묶음이 켜진 기본 상태에서 개발자 응답 결과에 `retrieval`이 붙으므로 `test_api_specs.py`의 공개 결과 키 검사를 갱신했고, 기본값 테스트와 플래그 off 테스트(monkeypatch)를 분리했다.
- 하네스 수정: `parse_args`가 `--cases`·`--llm-env`·`--out`을 호출 위치 기준 절대 경로로 바꾼다(회귀 테스트 `test_relative_paths_resolve_against_the_callers_directory`).

### 후속 작업 (JS 결정 Q38, 이번 PR 범위 밖, 기록만)

- 근거 ID 환각으로 명세 전체가 실패한다(측정 20회 중 4회). 후보: (1) 없는 근거를 인용한 endpoint의 근거를 비우고 경로 미확인으로 처리, (2) 해당 endpoint만 부분 재요청. 서버 검증 완화 여부와 AGENTS.md의 "근거 ID/원문 일치 서버 검증" 계약과의 관계를 함께 정해야 한다.

### 최종 검증 (기본값 true)

| 실행 위치 | 명령 | 결과 |
| --- | --- | --- |
| PRJ/ | `docker compose -p studio-apispec-pack-test --profile test run --build --rm test` | 429 passed, 3 skipped(opt-in) |
| PRJ/backend | opt-in(`studio-apispec-pack-optin`, 127.0.0.1:54352) `pytest tests/test_source_knowledge.py tests/test_api_spec_evidence.py tests/test_api_specs.py` | 83 passed |
| PRJ/backend | `check_contracts.py` | 4 contracts, 4 examples 통과 |
| PRJ/backend | `pytest ../scripts/tests -q` | 18 passed |
| PRJ/frontend | `npm run build` | 통과 |

- 측정 DB(`studio-apispec-pack-eval`)와 테스트 Compose 프로젝트를 정리했다.

## d9e0b39 rebase·PR-B 준비 (Q41, Q42)

- `feat/knowledge-retrieval-hybrid` d9e0b39 위로 rebase. 충돌 없음. d9e0b39 대비 diff에는 PR3 파일만 남는 것을 확인했다(README·golden·evaluate·source_knowledge·repositories 변경 없음).
- upstream 로그 형식에 맞춰 `logs/pr3-*.json` 5개를 요약 JSON으로 줄이고 원본을 `PRJ/.research/knowledge-retrieval/raw/`(Git 제외)로 옮겼다.
- 재검증: 표준 429 passed·3 skipped, opt-in 83 passed, check_contracts 통과, scripts 19 passed, 프론트 build 통과, E2E(`sh scripts/e2e.sh`, PR2·PR3 기본값 on, mock AI) **120 passed**(1회, 실패 없어 기반 비교 불필요).
- PR 본문 초안: [pr-b-body.md](pr-b-body.md). 저장소에 `.github/PULL_REQUEST_TEMPLATE.md`가 없어 studio-pr-check의 "PR에 남길 내용"(명령·결과·mock/live 구분·미실행 사유·화면)을 따랐다.

## 515d9b5 rebase·트랜잭션 밖 임베딩 (Q44, 2026-12-04)

- PR-A 리뷰 반영(515d9b5) 위로 rebase. 충돌은 `rules/backend.md` 평가 절뿐(PR-A 문구 유지 + 묶음 하네스 줄 추가).
- 확인한 PR-A 변경: `search`·`related_paths` 시그니처 동일. `vector_paths(c, snapshot_id, vector, excluded_names=())`가 파일별 최고 청크·규칙 파일 상한 전 제외로 바뀌었고 `mybatis_statement` 간선이 사라졌다. `search`는 여전히 `vector_query` 트랜잭션 안에서 임베딩한다.
- 문제: 묶음 생성이 `source_knowledge.search`를 써서, worker 경로에서 트랜잭션(및 `_stored_pack`의 암묵 트랜잭션)이 열린 채 임베딩 서버를 불렀다. 행 잠금(`FOR UPDATE`) 트랜잭션은 이미 닫힌 뒤였고, 명세별 advisory lock(별도 autocommit 연결, 모델 호출 동안에도 유지되는 작업 잠금)만 남아 있었다.
- 수정: `build(connect, snapshot, plan)`이 (1) 연결 하나로 인덱스(graph·embedding_model)를 읽고 닫은 뒤 (2) 연결 없이 질의 전부를 한 번에 임베딩하고 (3) 새 연결에서 `vector_paths(..., RULE_FILES)`로 조회한다. `vector_graph`는 이제 파일별 최고 청크 상위 8개(`MAX_HITS`) + `related_paths` + 기본 근거 이웃이며, 적중 창은 청크 문자 오프셋으로 계산한다. 임베딩 실패·벡터 조회 실패는 모두 `keyword_graph`. 고정값 확인(`_check_pins`) 뒤에만 호출된다.
- 결과적으로 검색 후보가 PR-A의 파일 단위·규칙 파일 제외 동작을 따른다. 커밋 문서(`kind='commit'`)의 경로는 더 이상 후보가 아니다. realworld 유료 측정은 이전 검색기 기준이며 재측정하지 않았다.
- 회귀 테스트: `test_worker_embeds_with_no_transaction_open`(임베딩 시점 `idle in transaction` 연결 0), fallback 테스트에 임베딩 실패·벡터 조회 실패 분리, `vector_paths`에 `RULE_FILES` 전달 확인.

| 실행 위치 | 명령 | 결과 |
| --- | --- | --- |
| PRJ/ | 표준 Compose 테스트 | 434 passed, 4 skipped(opt-in) |
| PRJ/backend | opt-in(127.0.0.1:54352) 3개 파일 | 89 passed |
| PRJ/backend | `check_contracts.py` | 4 contracts, 4 examples 통과 |
| PRJ/backend | `pytest ../scripts/tests -q` | 22 passed |
| PRJ/frontend | `npm run build` | 통과 |
| PRJ/ | `sh scripts/e2e.sh`(PR-B HEAD, 기본값 on, mock AI) | 120 passed |
| 515d9b5 `git archive` 사본 | `sh scripts/e2e.sh`(PR-A 단독, 기본값 on, mock AI) | 120 passed |

## 현재 검색기 근거 묶음 겹침률 (Q45, 2026-12-04, 유료 호출 없음)

- 2bfa781 검색기로 realworld 기획 5개를 `--dry-run`(격리 DB `studio-apispec-pack-eval`, 127.0.0.1:54351, Ollama embeddinggemma)으로 만들고, 유료 측정 당시 묶음(raw `pr3-live-realworld`의 케이스별 `pack_paths`)과 파일 단위로 비교했다. 겹침률 = |교집합|/|측정 당시 파일 수|. 요약: [logs/q45-pack-overlap-2026-12-04.json](logs/q45-pack-overlap-2026-12-04.json).
- 기본 근거 검색은 모두 `hybrid`, 묶음 검색은 모두 `vector_graph`로 만들어졌고 묶음은 케이스마다 20개였다.

| 케이스 | 묶음 파일 수(측정 → 현재) | 교집합 | 묶음 겹침률 | 묶음 Jaccard | 기본 근거 겹침률 / Jaccard |
| --- | --- | --- | --- | --- | --- |
| article-draft | 10 → 8 | 6 | 0.6 | 0.5 | 0.9 / 0.818 |
| comment-moderation | 9 → 9 | 6 | 0.667 | 0.5 | 0.944 / 0.895 |
| follow-feed | 10 → 9 | 8 | 0.8 | 0.727 | 1 / 1 |
| tag-explore | 10 → 9 | 8 | 0.8 | 0.727 | 1 / 1 |
| account-settings | 10 → 9 | 6 | 0.6 | 0.462 | 0.952 / 0.909 |
| 전체 | 49 → 44 | 34 | **0.694** | 0.576 | 0.958 / 0.92 |

- 판정: 묶음 전체 겹침률 0.694 < 0.9라서 기존 유료 측정 결과를 현재 검색기 결과로 유지하지 않는다. 기본 근거도 PR-A 변경으로 조금 달라졌다(0.958).
- 제안한 유료 재측정(메인 세션 실행, 5 기획 × 2 조건 × 2 반복 = 20회): `PRJ/backend`에서 `api_spec_pack_eval.py --database-url postgresql://studio:studio@127.0.0.1:54351/studio_knowledge_eval --repos-root <scratch>/pack-eval-repos --graphify <scratch>/graphify/venv/bin/graphify --cases <worktree>/PRJ/scripts/knowledge_retrieval/api_spec_cases_realworld.json --llm-env <서비스 PRJ/.env> --repeats 2 --workers 4`. 격리 DB는 재측정을 위해 정리하지 않고 유지했다(tmpfs라 컨테이너를 내리면 사라짐).

## PR-B 리뷰 반영 (gpt-reviewer #4–#10, 2026-12-04)

| 번호 | 수정 | 회귀 테스트 |
| --- | --- | --- |
| #4 | 묶음·결과 저장 조건에 `status='running'` + 이 worker의 시도(시도 수, 마지막 `started_at`; 기존 `attempts` 열)를 추가. lock 세션을 잃은 이전 worker는 새 시도를 덮지 못한다 | `test_worker_that_lost_its_attempt_never_overwrites_a_newer_one[pack/result]` |
| #5 | `transfer.py`: 대상 전용 열은 nullable·기본값 없음일 때만 허용하고 비교에서 NULL 확인 후 제외. 원본 열 누락·필수/기본값 열은 dry-run에서 중단 | `test_transfer_into_a_target_with_a_later_column[compatible/incompatible]` |
| #6 | 하네스 기대 경로·모델 경로를 제품 `normalize_path`로 비교 | `test_routes_compare_with_path_variables_normalized` |
| #7 | `api_spec_evidence.fixed`: 저장 전·재사용 시 발췌의 경로·파일 해시·줄 범위·원문·ID를 고정 스냅샷 분석에서 다시 만들어 대조. 불일치는 실패(코드 기준) | `test_stored_pack_must_match_the_code_snapshot_when_reused`(5개 필드), `test_pack_is_checked_before_it_is_stored` |
| #8 | 하네스 `prepare`: 기획 근거·묶음 모두 연결 없이 임베딩 후 조회. `evaluate.index_options`로 인덱스 모델·Graphify 버전 검증, 보고서 `repo.index_embedding_model` | `test_prepare_embeds_with_no_connection_open`, 격리 DB dry-run(유료 호출 없음)에서 `index_embedding_model: embeddinggemma` 확인 |
| #9 | `docs/spec/README.md`(`result.retrieval` 값·생략 조건, 묶음 질의의 임베딩 전송), `PRJ/README.md`(011 적용 순서·롤백 영향), `docs/supabase-transition.md`(이전 구조 검사), `rules/backend.md` | 문서 |
| #10 | 010 완료 행을 011 적용 뒤 조회, 저장 묶음이 있는 실패 행을 실제 생성 API로 재시도 | `test_completed_row_from_010_reads_after_011`, `test_failed_spec_with_a_stored_pack_is_retried_through_the_api` |

- 리뷰 #1–#3은 회수하지 못했다. `api_spec_evidence.py:149`(build의 검색 경로 결정) 주변을 점검해 아래 두 사례를 재현했고, 추정 수정은 하지 않았다(scratch 스크립트, DB·모델 없음).
  1. 벡터 조회가 코드 후보 0개를 돌려주면(인덱스에 규칙 파일만 있거나 조회 결과 없음) `retrieval="vector_graph"`로 기록되고 키워드 후보가 있어도 빈 묶음이 된다. 재현: `vector_paths` → `{}`, 키워드로 찾히는 파일이 있는 기획 → `vector_graph []`. PR-A는 같은 상황을 `keyword_graph`로 기록하도록 고쳤다(515d9b5).
  2. 기능이 없는 기획은 `embed([])`가 실패해 검색을 하지 않았는데도 `keyword_graph`로 기록된다(묶음은 빈 값).
  - 추가 의심(미재현): 질의 전부를 한 번에 임베딩하며 `embed` 기본 timeout 5초를 쓴다. 기능이 많거나 임베딩 서버가 느리면 조용히 `keyword_graph`로 떨어질 수 있다.
- 검증: 표준 446 passed·4 skipped, opt-in(+transfer) 104 passed, check_contracts 통과, scripts 24 passed, 프론트 build 통과. E2E(mock) 1회차 119 passed·1 failed: `shared-projects.spec.ts` 시작 fixture의 DB 초기화(TRUNCATE)가 다른 세션과 `DeadlockDetected`로 500(테스트 초기화 경쟁, 제품 요청 아님). 2회차 **120 passed**. 증거는 `PRJ/.research/e2e.f9yUtaUl`(Git 제외).

## 검색 경로 의심 결함 수정 (2026-12-04)

| 결함 | 수정 | 회귀 테스트 |
| --- | --- | --- |
| 코드 벡터 후보 0개인데 `vector_graph`·빈 묶음 | 벡터 결과 중 발췌할 수 있는 코드 파일이 하나도 없으면(빈 결과, 분석 파일에 없는 경로) `keyword_graph`로 기록하고 키워드+그래프 후보로 묶음을 만든다. 기획 `hybrid_evidence`(515d9b5)와 같은 기준 | `test_retrieval_falls_back_and_records_its_path[no_candidates/unknown_file]` |
| 기능 0개인데 `keyword_graph` 기록 | 인덱스 조회·임베딩 없이 `retrieval="none"`과 빈 묶음 | `test_plan_without_features_is_not_searched` |
| 일괄 임베딩 timeout 5초 고정 | 5초 + 질의당 1초, 최대 30초. 대체 시 `api_spec_pack_fallback reason=embedding|vector_query|no_code_candidates`와 예외 종류·질의 수만 로그(질의 원문 없음) | `test_batch_embedding_timeout_grows_with_the_queries_within_a_ceiling`, fallback 테스트의 로그 사유 확인 |

- `none` 선택 근거: 기존 값은 모두 "검색을 했고 그 경로로 찾았다"는 뜻이라 기능이 없어 검색하지 않은 상태와 맞는 값이 없다. `keyword`는 인덱스가 없는 환경의 키워드 검색과 구분되지 않는다. 그래서 새 값 `none`을 공개 계약(`docs/spec/README.md`), 프론트 타입·문구("검색 안 함(기능 없음)"), `rules/backend.md`에 반영했다.
- 검증: 표준 452 passed·4 skipped, opt-in(+transfer) 110 passed, check_contracts 통과, scripts 24 passed, 프론트 build 통과, E2E(mock) 120 passed. 유료 호출 없음.

## realworld 재측정 v2 (e916013, 메인 세션, 2026-12-04)

- 결과 원본: `PRJ/.research/knowledge-retrieval/raw/pr3-live-realworld-v2-2026-12-04.json`(Git 제외), 요약: [logs/pr3-live-realworld-v2-2026-12-04.json](logs/pr3-live-realworld-v2-2026-12-04.json). 기본 근거 `hybrid`, 묶음 `vector_graph`(케이스마다 20개, 8~9개 파일), 인덱스 모델 embeddinggemma.

| 조건 | 실행 | 실패 | reuse·modify | 통과율 | 기대 경로 재현 | create | 입력/출력/합계 토큰 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| baseline | 10 | 2 | 8 | 1.000 | 8/36 = 0.222 | 13 | 117,558 / 16,004 / 133,562 |
| pack | 10 | 2 | 26 | 1.000 | 26/36 = 0.722 | 3 | 161,906 / 22,156 / 184,062 |

- 실패 4건(`error_detail`): 모두 `ApiSpecError` "<endpoint> cites evidence that is not in the fixed excerpts" — 근거 ID 환각(Q38).
  - pack: article-draft 2회차 `api-update-article`, account-settings 2회차 `api-current-user`
  - baseline: tag-explore 1회차 `api-favorite-article`, 2회차 `api-unfavorite-article`
- v1 대비: 통과율은 여전히 두 조건 모두 1.0 천장. 보조 지표 차이는 커졌다(기대 경로 재현 차 +0.222 → +0.500, create 14→4 → 13→3). baseline의 reuse·modify가 14 → 8로 줄어 baseline 자체의 변동도 크다(모델 표본 변동, 기본 근거가 PR-A 변경으로 약간 달라짐).

## 재리뷰 반영 (Q47·Q48, 2026-12-04)

### Q47 코드 전송 동의 범위

- 동의 범위 버전 `source_api.CONSENT_SCOPE = "plan+api_spec_pack.v1"`. 생성 미리보기(`preview`)와 게시 미리보기(`publication-preview`) 응답에 `consent_scope`를 추가하고 fingerprint 입력에 넣었다. 011에 `studio_projects.code_consent_scope`, `studio_source_publications.consent_scope`(nullable, 기존 행 NULL = 이전 범위)와 프로젝트 불변 트리거 갱신을 포함했다.
- 프로젝트 기록: 직접 생성(generate)은 fingerprint로 확인한 현재 범위, 게시로 시작한 기획(conversation)은 publication의 범위를 그대로 고정한다.
- worker: 범위가 현재 값일 때만 묶음을 만들고, 이전 범위면 기본 근거만 쓰고 결과에 `retrieval="consent_scope"`를 남긴다.
- mock 모드: 외부 전송이 없지만 같은 범위를 기록하고 묶음을 쓴다. 동의 화면의 mock 문구에도 "API 명세를 만들 때 같은 코드 기준에서 관련 발췌를 추가로 사용할 수 있습니다."를 넣었다.
- 판단: 지시는 `Sources.tsx:246`(`CodePreview`)였지만, 현재 화면에서 `CodePreview`는 어디에서도 렌더하지 않는다(정의만 있음). 실제 사용자가 보는 동의 화면은 업무 게시 확인(`SourceSettings.tsx` "코드 사용 범위 확인")이고, 기획 대부분이 게시로 시작한다. 그래서 두 곳 모두에 문장을 넣고 게시에도 범위를 기록했다. 게시만 빼면 게시로 시작한 기획은 영구히 묶음을 쓰지 못한다.
- 테스트: `test_consent_scope_is_recorded_and_part_of_the_fingerprint`, `test_project_from_an_older_publication_keeps_the_older_scope`, `test_older_consent_scope_uses_base_evidence_only`, `test_project_scope_is_immutable`. E2E `source-planning.spec.ts`가 게시 화면의 새 문구(mock)를 확인한다.

### Q48

| 번호 | 수정 | 회귀 테스트 |
| --- | --- | --- |
| #2 | 시도 등록을 advisory lock 보유 연결에서 짧은 트랜잭션으로 한다(`_process(project_id, version, lock)`) | `test_lost_lock_session_cannot_register_an_attempt`(잠금 세션 강제 종료 → 등록 실패·행 그대로), `test_attempt_is_registered_on_the_lock_connection` |
| #3 | `fixed`를 저장 전·재사용·개발자 조회에 공통 적용하고, 파일 끝을 넘거나 공백뿐인 발췌를 거부 | `test_excerpt_past_the_end_of_the_file_is_rejected`, `test_public_view_drops_pack_locations_that_no_longer_match_the_code` |
| #4 | 벡터 후보 파일이 모두 기본 근거와 겹치면(새 발췌 없음) `keyword_graph` 대체 | `test_vector_candidates_already_in_the_base_fall_back_to_keyword_graph` |
| #5 | `transfer.py`: 공통 열 타입·길이(data_type, udt_name, 문자 길이, 숫자 정밀도·스케일) 비교, 대상 전용 생성·identity 열 거부(dry-run 포함) | `test_transfer_into_a_target_with_a_later_column` 5개 경우 |
| #6 | 발췌 경로·원문 casefold를 묶음마다 한 번(`folded`) 만들어 모든 질의에 재사용 | `test_excerpts_are_normalized_once_per_pack`. 합성 입력(파일 400개·발췌 4,000개·질의 12개, `keyword_scores` 5회 중 최소): 전 0.281초 → 후 0.132초 |

### 검증

- realworld dry-run(유료 호출 없음, 격리 DB 유지)과 v2 측정 묶음 비교: 묶음 파일 겹침률 **1.000**(44/44, Jaccard 1.000), 기본 근거 1.000. 요약 [logs/q48-pack-overlap-2026-12-04.json](logs/q48-pack-overlap-2026-12-04.json). 하네스는 `build`를 직접 불러 동의 범위 분기는 이 비교에 포함되지 않는다.
- 표준 465 passed·4 skipped, opt-in(+transfer) 123 passed, check_contracts 통과, scripts 24 passed, 프론트 build 통과, E2E(mock) 120 passed.

## 동의 범위 재리뷰 반영 (2026-12-04)

| 번호 | 수정 | 회귀 테스트 |
| --- | --- | --- |
| P1-1 | 이전 동의 범위(NULL) 프로젝트는 저장된 묶음이 있어도(플래그 off 포함) 기본 근거만 쓰고 `retrieval="consent_scope"`. 개발자 조회도 그 묶음 위치를 쓰지 않는다 | `test_stored_pack_is_not_used_for_an_older_consent_scope[True/False]` |
| P1-2 | 게시 확인 화면의 공급자·모델·범위 문구를 제출할 미리보기(`confirmed ?? preview`)의 응답 값으로 표시한다(분석 파일·발췌 예시도 같은 미리보기). 문장은 응답의 `consent_scope`가 알려진 값일 때만 보인다(`scopeSentence`). 게시 요청은 `consent_scope`·`model`을, live 직접 생성은 `consent_scope`를 보내야 하며 현재 서버 값과 다르면(없음 포함) 409(`check_confirmed_scope`). 직접 생성의 모델은 fingerprint로 묶인다 | 백엔드 `test_publish_requires_the_confirmed_scope_and_model`(범위 없음·구 범위·구 모델·모델 없음 → 409, 일치 → 200), `test_live_code_consent_binds_preview_snapshot_and_model` 보강. E2E `source-planning.spec.ts`: 첫 게시 미리보기를 구 모델·범위 없는 응답으로 바꿔(오래된 탭) 구 문구가 보이고 API 명세 문장이 없음을 확인한 뒤, "준비" 후에는 구 문구가 사라지고 새 문장이 보이는지 확인 |
| P2-3 | 011은 하나로 유지. migration은 이름으로 한 번만 적용되므로 이 브랜치의 이전 커밋으로 011을 적용한 로컬·검증 DB는 재생성 필요(`PRJ/README.md` 롤아웃 절차, PR 본문). 서비스 DB 적용 없음: 이 브랜치는 원격에 push된 적이 없고(`git branch -r --contains f63bf78` 결과 없음), `origin/main`의 migration은 010까지다. 서비스 DB에는 접속하지 않았다. 이 작업에서 011을 적용한 DB는 격리 테스트·opt-in(tmpfs, 매번 삭제)과 측정 DB `studio-apispec-pack-eval`뿐이며, 측정 DB는 재생성했다(동의 범위 열 2개 확인) | 재생성 DB에서 dry-run: v2 측정 묶음과 파일 겹침률 1.000(44/44), 기본 근거 96/96 |
| P2-4 | 공통 열을 `format_type(atttypid, atttypmod)`로 비교(길이·정밀도·스케일 포함) | `test_transfer_into_a_target_with_a_later_column`에 `timestamptz(0)` 경우 추가(총 6개) |

- 공개 계약: `docs/spec/openapi.json`에 `PublishInput.consent_scope`·`model`(`ConsentModel`), `ProjectInput.consent_scope`를 추가(기존 서식 유지, 해당 부분만), `docs/spec/README.md` 갱신.
- 검증: 표준 469 passed·4 skipped, opt-in(+transfer·source_planning·business_planning) 143 passed, check_contracts 통과, scripts 24 passed, 프론트 build 통과, E2E(mock) 120 passed. 유료 호출 없음.
