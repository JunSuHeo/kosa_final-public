# PR-B: API 명세 단계별 근거 묶음 (PR3)

- 브랜치: `feat/knowledge-retrieval-api-spec-pack` → 대상 `feat/knowledge-retrieval-hybrid`(515d9b5, PR2 리뷰 반영). PR2 병합 뒤 main 대상으로 바꾼다.
- 작업 기록: [pr3-api-spec-pack.md](pr3-api-spec-pack.md)

## 요약

API 명세를 만들 때 확인본의 기본 근거(`source_context.evidence`, 불변)와 별도로 기능별 검색으로 추가 근거 묶음을 만들어, 모델 입력·근거 검증·경로 확인·개발자 응답이 기본 ∪ 묶음으로 동작하게 한다. 기본값 on(`API_SPEC_EVIDENCE_PACK=true`).

## 변경

- `backend/app/api_spec_evidence.py`(신규): 기능별 질의(기능 제목·설명, 연결된 흐름 노드, 요구사항) → 교체 가능한 검색기 `RETRIEVER = vector_graph`(`source_knowledge.vector_paths`의 파일별 최고 청크 상위 8개, 규칙 파일 상한 전 제외 + `related_paths` 1-hop + 기본 근거 파일의 그래프 1-hop) → RRF. 질의 임베딩은 명세 고정값 확인 뒤 DB 연결·트랜잭션을 모두 닫은 상태에서 호출한다(PR2와 같은 원칙). 최대 20개, `MAX_MODEL_BYTES` 50%(16,000 bytes), 파일당 3개, 기본 근거 ID·규칙 파일 제외. 근거 ID 형식은 기존과 같다. fallback: 인덱스 없음 → `keyword`, 임베딩·벡터 실패 또는 코드 벡터 후보 0개 → `keyword_graph`, 기능 0개 → `none`(검색 없음), 후보 0 → 빈 묶음.
- `migrations/011_api_spec_evidence_pack.sql`: `studio_api_specs.evidence_pack`(jsonb) + 한 번 쓴 묶음 변경을 거부하는 트리거.
- `api_specs.py`: 묶음을 생성 전에 한 번 저장(snapshot_id·hash 고정), 재시도는 저장된 묶음 재사용, hash 불일치는 실패. `generate_api_spec` 입력·`validate_api_spec`·`verify_routes`·`_public_result`가 기본 ∪ 묶음을 쓴다. 결과에 `retrieval` 추가. 프롬프트(`api_spec.v1`)는 바꾸지 않았다(묶음을 `source_context.evidence` 사본에 이어 붙임).
- 프론트: `ApiSpecView`에 "추가 근거 검색 경로" 한 줄, `ApiSpecResult.retrieval` 타입. 코드 위치는 서버가 찾아 준 값을 그대로 그린다.
- 설정·문서: `config.py`, `.env.example`, `rules/backend.md`·`frontend.md`·`infra.md`. `docs/spec/README.md`(`retrieval` 허용값·생략 조건, 동의 범위)와 `openapi.json`(게시·생성 요청의 `consent_scope`·`model`)을 갱신했다(`check_contracts.py` 통과).
- 평가 하네스: `scripts/knowledge_retrieval/api_spec_pack_eval.py`(사전 점검 preflight, `--cases`), `api_spec_cases_realworld.json`(측정 사례), `api_spec_cases.json`(jpetstore, 무효 측정 기록).
- 바꾸지 않음: `planning.py`·`source_review.py`(기획 단계 근거만 다룸), `source_knowledge.py`·`repositories.py`·`golden.json`·`evaluate.py`(PR2 소유, import만).

## 유료 측정 (live, JS 사전 승인, 메인 세션 실행)

realworld(gothinkster/spring-boot-realworld-example-app @ ee17e31, MIT, MyBatis, 추출 경로 19개), 5 기획 × 2 조건 × 2 반복 = 20회, `openai`/`gpt-6-luna`, `api_spec.v1`. **현재 결과는 e916013 검색기 재측정(v2)**이다([logs/pr3-live-realworld-v2-2026-12-04.json](logs/pr3-live-realworld-v2-2026-12-04.json)).

| 조건 | 통과율(주 지표) | 기대 경로 재현(보조) | create(보조) | 실패 | 토큰 |
| --- | --- | --- | --- | --- | --- |
| baseline | 8/8 = 1.000 | 8/36 = 0.222 | 13 | 2 | 133,562 |
| pack | 26/26 = 1.000 | 26/36 = 0.722 | 3 | 2 | 184,062 (+38%) |

- 실패 4건은 모두 `ApiSpecError` "cites evidence that is not in the fixed excerpts"(모델이 입력에 없는 근거 ID 인용, Q38 후속 과제): pack — article-draft 2회차 `api-update-article`, account-settings 2회차 `api-current-user`; baseline — tag-explore 1·2회차 `api-favorite-article`·`api-unfavorite-article`.
- 판정 기준: 주 지표(통과율)는 두 조건 모두 1.0 천장이라 판별할 수 없어, 측정 전에 등록한 보조 지표로 채택했다(JS 결정 Q37, 사전 기준의 사후 변경). v2에서도 같은 방향(기대 경로 재현 +0.500, create 13 → 3)이다. 표본이 작고 통계 검정은 하지 않았다.
- 이전 측정(기록): jpetstore 20회는 확인 가능한 API 경로가 없어 무효(토큰 330,967, preflight 추가). realworld v1(rebase 전 검색기)은 baseline 0.389 → pack 0.611, create 14 → 4, 토큰 137,524/181,720. Q45 dry-run에서 v1 묶음과 현재 검색기 묶음의 파일 겹침률이 0.694라 v2로 다시 측정했다.
- 토큰 합계: jpetstore 330,967 + v1 319,244 + v2 317,624 = 967,835. 금액은 단가 미확인으로 산출하지 않았다.

## 검증 (2026-12-04, 515d9b5 위 rebase·리뷰 반영 후)

| 위치 | 명령 | 결과 | 환경 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-apispec-pack-test --profile test run --build --rm test` | 469 passed, 4 skipped(opt-in) | mock, 격리 DB |
| PRJ/backend | opt-in: 격리 pgvector + Graphify, `STUDIO_TEST_GRAPHIFY=… uv run --frozen pytest -q tests/test_source_knowledge.py tests/test_api_spec_evidence.py tests/test_api_specs.py` | 143 passed(`test_transfer.py`·`test_source_planning.py`·`test_business_planning.py` 포함) | 실제 Graphify·pgvector, 임베딩 fixture |
| PRJ/backend | `uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | mock |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 24 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | - |
| PRJ/ | `sh scripts/e2e.sh`(`SOURCE_HYBRID_RETRIEVAL=true`, `API_SPEC_EVIDENCE_PACK=true`) | 120 passed(직전 리뷰 반영 때 1회차 fixture DB 초기화 deadlock 1건, 재실행 통과) | mock AI, 격리 Compose |
| 515d9b5 분리 사본(`git archive`) | `sh scripts/e2e.sh`(PR-A 단독, 기본값 on) | 120 passed | 같은 조건, 동시 실행 |

- 회귀 테스트 `test_worker_embeds_with_no_transaction_open`: worker 경로에서 임베딩 호출 시점에 `idle in transaction` 연결이 0개인지 `pg_stat_activity`로 확인한다.
- 이전 rebase 시점(271208b)의 E2E 1회차에서 로그인·세션 시나리오 1건이 실패했고, 기반 브랜치에서는 다른 세션 시나리오가 실패했으며, 재실행에서 전체 통과해 불안정 테스트로 판단했다(작업 기록). 이번 실행은 1회 전체 통과.
- 화면: `ApiSpecView`의 한 줄 문구 추가뿐이라 스크린샷은 첨부하지 않았다. 실제 브라우저 확인은 기존 `shared-api-spec.spec.ts`(E2E 통과)가 명세 화면을 다룬다. 새 줄 자체를 검사하는 E2E는 없다.
- 미실행: live AI E2E(유료), 서비스 DB 마이그레이션 적용(011은 추가 전용 컬럼·트리거).

## 리뷰 반영

- 시도 식별자 조건(lock 세션 상실 시 덮어쓰기 방지), 저장 전·재사용 시 발췌 대조(`fixed`), 데이터 이전의 대상 전용 nullable 열 처리, 하네스 경로 정규화·임베딩 분리·인덱스 검증, 공개 계약·배포 문서. 각 항목 회귀 테스트는 [작업 기록](pr3-api-spec-pack.md#pr-b-리뷰-반영-gpt-reviewer-410-2026-12-04).
- 검색 경로 결함 수정: 코드 벡터 후보 0개 → `keyword_graph`(키워드+그래프), 기능 0개 → 검색 없이 `none`·빈 묶음(공개 계약에 값 추가), 일괄 임베딩 timeout 5초+질의당 1초(최대 30초), 대체 사유 로그.

## 재리뷰 반영 (Q47·Q48)

- 코드 전송 동의 범위: 생성·게시 미리보기 문구에 "API 명세를 만들 때 같은 코드 기준에서 관련 발췌가 추가로 전송될 수 있습니다."(mock은 "…사용할 수 있습니다.")를 추가했다. 범위 버전 `plan+api_spec_pack.v1`을 fingerprint에 넣고 프로젝트·publication에 기록한다(011). 묶음은 현재 범위로 동의한 프로젝트에만 쓰고, 이전 범위면 기본 근거만 쓰며 `retrieval="consent_scope"`로 남긴다. `CodePreview`는 현재 렌더되지 않아 실제 동의 화면인 업무 게시 확인에도 같은 문장을 넣었다.
- 시도 등록을 잠금 보유 연결에서 하고, 저장·재사용·조회에 같은 발췌 대조(파일 끝을 넘는 빈 발췌 거부)를 적용했다. 기본 근거와 겹치는 벡터 후보만 있으면 `keyword_graph`로 대체한다. 데이터 이전은 공통 열 타입과 대상 전용 생성 열을 사전 검사한다. 발췌 정규화는 묶음마다 한 번 한다(합성 입력 0.281초 → 0.132초).
- 수정 후 dry-run 묶음은 v2 측정 묶음과 파일 겹침률 1.000이다.
- 동의 범위 재리뷰: 이전 범위 프로젝트는 저장된 묶음이 있어도 기본 근거만 쓴다. 게시 확인 화면은 제출할 미리보기의 모델·범위로 문구를 그리고, 게시는 `consent_scope`·`model`, live 직접 생성은 `consent_scope`를 서버가 대조한다(다르면 409, 오래된 탭 E2E 포함). 데이터 이전은 공통 열 선언 타입을 길이·정밀도까지 비교한다.

## 배포 주의

- 011 마이그레이션은 새 API·worker 시작 전에 적용한다(`evidence_pack`·동의 범위 열을 읽음).
- **업무 재게시 필요:** 011 이전에 동의한 프로젝트·publication은 범위가 비어 있어 API 명세에 기본 근거만 쓴다(저장된 묶음이 있어도). 추가 근거를 쓰려면 업무 소유자가 새 문구로 업무를 다시 게시하고, 그 뒤 시작한 기획부터 적용된다.
- **011 재생성:** 011은 하나로 유지했다. migration은 이름으로 한 번만 적용되므로, 이 브랜치의 이전 커밋으로 011을 적용한 로컬·검증 DB는 동의 범위 열이 없어 다시 만들어야 한다. 서비스 DB에는 적용된 적이 없다(브랜치 미push·미병합, `origin/main` migration은 010까지).
- 이전 화면을 연 탭에서의 게시·생성은 409로 거절되며 미리보기를 다시 받아야 한다. 롤백 시 열·트리거는 그대로 둔다(이전 코드는 무시). 순서·영향은 `PRJ/README.md` 롤아웃 절차.
- 지식 인덱스가 없는 환경에서는 묶음이 `keyword`로 만들어진다. 끄려면 API·worker 모두 `API_SPEC_EVIDENCE_PACK=false`. 이미 저장된 묶음은 끈 뒤에도 재시도에서 쓰인다.

## 후속 작업 (이번 PR 범위 밖)

- 근거 ID 환각(Q38): realworld 측정 20회 중 4회가 모델이 입력에 없는 근거 ID를 인용해 명세 전체가 실패했다(`cites evidence that is not in the fixed excerpts`). 후보: 해당 endpoint 근거를 비우고 미확인 처리, 또는 해당 endpoint 부분 재요청. 서버 근거 검증 계약과의 관계를 함께 정해야 한다.
- 묶음에는 PR2의 테스트 파일 감점을 적용하지 않았다(측정 전 설계 고정). 개선 후보.
- 측정 표본 확대(케이스·반복), 금액 산출.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
