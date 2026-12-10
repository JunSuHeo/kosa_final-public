# 백엔드 개발 안내

정책 기반 초안의 실제 모델 평가·비용 집계·생성 시나리오 검사는 [초안 생성과 모의 테스트의 실제 모델 평가](../docs/planning-simulation.md#실제-모델-평가)를 따른다. 기존 서비스와 분리된 DB·포트·합성 저장소를 사용한다.

기준일: 2026-11-17, 현재 소스의 정적 확인 기준. 먼저 [project.md](project.md)를 읽는다. 경로는 `PRJ/` 기준이다.

## 구성과 책임

이 버전에는 `accounts.py`의 서버 계정·역할·세션·감사 API와 `manage.py`의 명시적 운영 명령, `transfer.py`의 오프라인 이전 도구가 추가되어 있다. Supabase 인증 모드의 앱 시작은 기본적으로 DDL을 실행하지 않는다. 실제 운영 전환 상태와 미완료 사항은 [전환 인계](../docs/supabase-transition.md)를 확인한다.

Python 3.12 이상, FastAPI, Pydantic, psycopg, PostgreSQL을 사용한다. API와 worker는 별도 프로세스이며 DB에 저장한 작업을 주고받는다. 별도 메시지 브로커는 사용하지 않는다.

| 소스 | 책임 |
| --- | --- |
| `backend/app/main.py` | 프로젝트·job·질문·proposal·승인·revision·export·역할 검토 API |
| `backend/app/source_api.py` | `/api/sources`, 등록·분석·발췌 preview·코드 전송 확인 |
| `backend/app/config.py` | 환경변수·모드 검증·키/모델 선택, 캐시된 `settings()` |
| `backend/app/auth.py` | mock Bearer / Supabase JWT 검증과 사용자 식별 |
| `backend/app/db.py` | psycopg 연결, 정렬된 SQL migration 실행과 초기화 잠금. `connect()`는 트랜잭션 하나(성공 commit·예외 rollback)이며 프로세스에 연결 풀(`psycopg_pool`, 빌릴 때 연결 확인, 유휴 60초 뒤 반납)이 열려 있으면 풀에서 빌리고, 없으면 직접 연결한다. 풀은 API(`API_POOL` 최소 1·최대 4), 일반 worker(`WORKER_POOL` 최소 0·최대 3), ui-builder(`UI_BUILDER_POOL` 최소 0·최대 1)가 시작 시 연다. 같은 스레드의 중첩 `connect()`는 풀을 기다리지 않고 남은 연결이 없으면 직접 연결하며, 바깥 대여는 10초(`POOL_WAIT`) 기다린 뒤 직접 연결로 넘어간다. autocommit·세션 설정·세션 advisory lock(`pg_try_advisory_lock` 등)은 다음 대여자에게 남으므로 항상 새 직접 연결인 `session()`을 쓴다(`tests/test_db_pool.py`가 정적으로 검사). `SET LOCAL`·`set_config(..., true)`·`pg_advisory_xact_lock`은 `connect()`에서 쓸 수 있다. migration(`initialize`)·manage·transfer는 직접 연결이다 |
| `backend/app/schema.py` | 엄격한 snapshot·출력 타입, 연결 검증, diff |
| `backend/app/review.py` | AI/수동 proposal과 승인에 공유하는 검증·diff |
| `backend/app/worker.py` | 저장소 분석 → 생성 job → 역할 검토 → API 명세(최대 20개) 큐 조회, 단계별 저장·재개. 명세 하나가 실패해도 다음 명세를 계속 처리 |
| `backend/app/generation.py` | 단계별 출력 schema, OpenAI/OpenRouter 호출, mock 결과 |
| `backend/app/role_reviews.py` | 독립 검토, snapshot hash·근거 ID·원문 검증, 실패 역할 재시도. 근거 검증(`validate_evidence`)은 `planning.validate_evidence`·API 명세와 같이 없는 ID(`unknown_evidence`)·원문 불일치·공백 인용(`quote_mismatch`)만 제거하고 역할을 계속한다. 제거는 결과 `evidence_removed`(`finding`·`target_id`·`reason`, 인용문 없음)와 로그 `role_review_evidence_removed`(이유별 개수)에 남기고, 제거한 인용문은 `stage_evidence.mask`로 가린다. 근거가 모두 빠진 지적은 심각도를 유지하고 `evidence: []`로 남는다(출력 형식 오류는 기존처럼 실패). 근거 항목은 기획 항목 + 기본 근거 ∪ 구현 묶음 ∪ 검토 묶음. 검토 묶음은 역할 실행 전 트랜잭션 없이 만들어 `evidence_pack` 열에 저장하고(snapshot·`snapshot_hash`는 그대로), 재시도는 저장된 묶음을 다시 대조(`usable`)해 쓴다. 동의 범위가 `plan+stage_packs.v2`가 아니면 저장된 묶음도 쓰지 않는다. 저장된 묶음이 대조에 실패하면 대기 중인 역할을 고정 문구(`PACK_MISMATCH`)로 `failed` 처리한다(무한 재시도 없음). 조회(`read_report`)는 검토 묶음 인용을 인용문 없이 `{target_id, path, start_line, end_line}`로 바꾸고 `evidence_locations`를 붙인다(API 명세 `_public_result`와 같이 묶음이 아직 맞을 때만 위치, 아니면 ID만). 같은 처리(`conceal`: 기획 항목·기본 근거 밖 ID의 인용문 제거. 그 인용문과 검증된 검토 묶음 발췌 전체·줄의 자유 텍스트 복사본은 `stage_evidence.mask`로 공백 무시 `[제외된 근거]`, 8자 미만 유지, 자유 텍스트 필드 `REVIEW_TEXT`에만)를 저장 전에도 해 결과에 묶음 원문이 남지 않는다. 묶음 저장 여부는 SQL `evidence_pack IS NOT NULL`로 본다(JSON `null`은 손상으로 `PACK_MISMATCH`). 검토 묶음 ID는 같은 ID의 기획 항목보다 우선하고, 새 묶음은 기획 항목 ID와 겹치는 발췌를 뺀다(`review_pack(..., taken)`). 묶음 사용 여부는 첫 역할 실행 전에 정한다(시도가 있는 검토에는 새로 만들지 않음). 모델 설정을 먼저 확인한 뒤 묶음을 만든다. 저장된 묶음은 형식·버전(`well_formed`)부터 확인한다. `PACK_MISMATCH` 역할을 재시도하면 기존 검토의 `target_key`를 `…:replaced:<id>`로 바꿔 보존하고 새 검토를 만든다(`main.create_review`). 교체된 검토 ID로 다시 보내면 현재 검토를 돌려준다. 구현 묶음은 동의 범위가 `plan+stage_packs.v2`일 때만 근거 항목에 넣는다 |
| `backend/app/repositories.py` | 고정 커밋의 읽기 전용 로컬 Git / GitHub 분석·상한·제외 규칙 |
| `backend/app/source_review.py` | 코드 근거·구현 지침 검증과 Markdown 인계. 근거 ID는 기본 근거 ∪ `implementation_evidence`. 이전 확정본·초안에 있던 묶음을 바꾸거나 지우면, 또는 새 묶음의 버전·snapshot_id·hash가 맞지 않으면 blocking(`implementation_evidence`). 인계 Markdown의 코드 근거에도 묶음 발췌를 포함. worker는 검증 직전(초안·수정안·자동 보정 결과) 구현 계획에서 코드 스냅샷에 없는 근거 ID를 `prune_unknown_evidence`로 빼고(남은 근거와 맞지 않는 기존 대상 제거, 근거가 모두 빠진 적용 목록은 `unverified` 경고), 직접 제출한 수정안은 그대로 차단한다 |
| `backend/app/stage_evidence.py` | 구현 계획·역할 검토 근거 묶음(구현 계획 `IMPLEMENTATION_EVIDENCE_PACK` 기본 true, 역할 검토 `REVIEW_EVIDENCE_PACK` 기본 true. [측정](../../.agents/workflow/JS/2026-12-04-knowledge-followups/stage-packs.md), [검토 재측정](../../.agents/workflow/JS/2026-12-04-knowledge-followups/review-evidence-removal.md)). `api_spec_evidence.build`(검색기·상한·fallback)를 질의와 버전만 바꿔 쓰고 저장 전 `fixed`로 대조한다. 구현 계획: 같은 job이 만든 요구사항·기능·흐름으로 기능별 질의, 묶음 `implementation_pack.v1`을 job `partial.implementation_evidence`에 checkpoint한 뒤 초안·확정본 snapshot의 `implementation_evidence`로 저장(한 번 쓰면 이후 job·직접 편집은 그대로 유지). 역할 검토: 기능 질의 + 구현 작업별 질의(작업 설명·기존·신규 대상), 기본 근거 ∪ 구현 묶음과 ID가 겹치지 않는 `review_pack.v1`을 `studio_reviews.evidence_pack`에 한 번 저장. 두 묶음 모두 프로젝트 `code_consent_scope`가 `plan+stage_packs.v2`일 때만 만들고, 사용 직전에도 `allowed(scope)`로 다시 확인한다(`base`·`with_implementation`은 범위를 받는다). worker는 구현 묶음을 `implementation` 단계 모델 호출에만 붙이고(그 밖의 호출은 기본 근거, 경험 보강·의미 검토에 넘기는 후보에서도 `planning_pipeline.model_candidate`로 뺀다), 묶음 사용 여부(미사용이면 `partial.implementation_evidence=null`)를 첫 구현 호출 전에 job에 저장한다. 저장된 구현 묶음은 병합 전에 형식·버전·snapshot_id·hash를, 모델 전송 직전(worker 구현 단계·API 명세·검토 처리)에는 고정 코드 대조(`fixed`)까지 확인한다(`implementation(snapshot, code)`, falsy 값 포함 손상이면 `DamagedPack` 고정 문구: 검토 시작 422, job·API 명세·검토 역할 실패). 동의 밖 호출의 기획 입력은 `without_pack`(묶음 제거 + 구현 계획 자유 텍스트의 묶음 발췌 가림)을 쓴다. 승인할 수정안에 `implementation_evidence` 키가 없으면 현재 확정본의 묶음을 붙인다(`main` 승인) |
| `backend/migrations/001_studio.sql` | 프로젝트·불변 revision·job·proposal·message |
| `backend/migrations/002_role_reviews.sql` | review·review_agent |
| `backend/migrations/003_source_planning.sql` | 기준 저장소·코드 snapshot·프로젝트 기준 고정 |
| `backend/migrations/004_studio_row_security.sql` | 앱 테이블의 RLS 활성화, 서버 연결 역할은 테이블 소유권으로 접근 |
| `backend/migrations/006_accounts.sql` | 서버 계정·권한·세션·감사 테이블 |
| `backend/migrations/007_runtime_security.sql` | 전용 런타임 역할, RLS 및 데이터 이전 제약 |
| `backend/migrations/010_api_specs.sql` | 확인본별 API 명세 작업(provider·model·ai_mode·prompt_version은 항상 NOT NULL로 고정) `studio_api_specs`(RLS, `studio_runtime`은 SELECT/INSERT/UPDATE만) |
| `backend/migrations/012_stage_evidence_packs.sql` | `studio_reviews.evidence_pack`(jsonb, nullable). 한 번 저장한 값을 바꾸면 트리거가 거부. 구현 계획 묶음은 불변 revision snapshot 안에 있어 열을 추가하지 않음 |
| `backend/migrations/025_list_indexes.sql` | 목록 조회 인덱스: 프로젝트별 최신 job(`studio_jobs(project_id, created_at DESC, id DESC)`, `GET /api/projects`), 업무별 프로젝트(`studio_projects(source_id, updated_at DESC)`, `GET /api/shared/sources/{id}/projects`) |
| `backend/migrations/026_draft_prefetch.sql` | 미리 생성 초안 상태(`prefetch_queued`·`prefetch_running`·`prefetch_ready`)를 `studio_jobs` 상태 제약에 추가하고 프로젝트당 하나만 두는 부분 유일 인덱스 `studio_one_prefetch`. API·worker 시작 시 `job_queue.require_schema`가 확인 |
| `backend/migrations/027_job_request_id.sql` | `studio_jobs.request_id`(uuid, nullable, 부분 유일 인덱스). 실행 중 미리 생성을 넘겨받은 사용자 job의 요청 ID. `add_job`의 멱등 조회가 `id` 또는 이 열로 찾음. `job_queue.require_schema`가 확인 |
| `backend/app/draft_prefetch.py` | 업무대화 뒤 보이지 않는 첫 상세 기획 미리 생성(`DRAFT_PREFETCH`, 기본 true): 생성 조건·새 job 기본 입력(`base_partial`, `add_job`과 공유)·이어받기(`adopt`: queued/running은 사용자 job으로 전환, ready는 checkpoint 복사)·폐기(`drop`·`discard`) |
| `backend/migrations/011_api_spec_evidence_pack.sql` | `studio_api_specs.evidence_pack`(jsonb, nullable). 한 번 저장한 값을 바꾸면 트리거가 거부. `studio_projects.code_consent_scope`·`studio_source_publications.consent_scope`(text, nullable, NULL은 이전 동의 범위). 프로젝트 불변 트리거에 `code_consent_scope` 포함 |
| `backend/app/api_spec_evidence.py` | API 명세 근거 묶음. 기능마다 질의(기능 제목·설명, 관련 흐름 노드, 요구사항)를 만들고 교체 가능한 검색기 `RETRIEVER`(기본 `vector_graph` = `source_knowledge.vector_paths`의 파일별 최고 청크 상위 8개(규칙 파일은 상한 전 제외) + `related_paths` 1-hop + 기본 근거 파일의 그래프 1-hop 이웃)로 경로를 찾아 RRF로 합친다. 질의 임베딩은 명세 고정값 확인 뒤, 인덱스를 읽은 연결을 닫고 DB 연결·트랜잭션 없이 한 번에 호출한다. 발췌는 기획 근거와 같은 16줄 창·ID 형식이며 최대 20개, `MAX_MODEL_BYTES`의 50%, 파일당 3개, 기본 근거 ID·규칙 파일 제외. 인덱스 없음 → `keyword`, 임베딩·벡터 조회 실패 또는 코드 벡터 후보 0개(기본 근거와 겹치는 발췌만 있는 파일 포함) → `keyword_graph`(키워드+그래프 후보, 기획 `hybrid_evidence`와 같은 기준), 기능 0개 → 검색·임베딩 없이 `none`과 빈 묶음, 후보 0이면 빈 묶음. 질의 일괄 임베딩 timeout은 5초 + 질의당 1초(최대 30초)이며 대체 시 사유(`api_spec_pack_fallback reason=embedding/vector_query/no_code_candidates`, 예외 종류만)를 로그에 남긴다 |
| `backend/app/api_specs.py` | 업무에 연결된 기획을 승인할 때 같은 트랜잭션에서 명세 행을 저장(AI 호출 없음). 작성자 권한이 없으면 `failed`로 저장하고 승인은 유지(저장된 코드 전송 동의 모델은 비교하지 않음). worker는 `process_api_spec`(명세별 advisory lock 시드 4)으로 prompt_version·코드 기준을 확인하고 저장된 provider·model·ai_mode와 무관하게 현재 설정으로 생성하고, 형식·근거 검증 → 경로 확인기 → 서버 최종 판단 순으로 `{spec, verification}`을 저장한다. 기존 API(reuse/modify)가 입력에 없는 근거 ID나 발췌에 없는 인용문을 인용하면 `validate_api_spec`이 그 인용만 제거해 이유별로 반환하고 `_verified`가 해당 항목을 `unknown_evidence`/`quote_mismatch`로 미확인 처리하며 `result.unknown_evidence`·`result.quote_mismatch`에 원래 ID를 남기고 로그 `api_spec_evidence_removed`에 이유별 개수만 남기며, 제거한 ID·8자 이상 인용문은 명세 자유 텍스트에서 `[제외된 근거]`로 가린다(모든 항목이 해당하면 최종 `undetermined`, 개발자 응답은 항목별 개수만. [계약](../docs/spec/README.md#api-경로-확인-결과)). 형식 오류와 jsonb에 저장할 수 없는 AI 출력(NUL, 짝 없는 surrogate, 비유한 수, 지원하지 않는 값; 키 포함)은 고정 문구로 실패 처리하고 usage는 보존한다. 결과 저장 중 `psycopg.DataError`가 나면 새 트랜잭션에서 고정 문구의 `failed`로 저장해 같은 출력을 무한 재생성하지 않으며(정상·검증 실패 저장에서는 저장할 수 있는 usage를 전부 보존하고, 저장할 수 없을 때만 안전한 키의 유한한 숫자 토큰 수로 줄임. `DataError` 뒤의 `failed` 저장은 방금 실패한 usage를 재사용하지 않고 고정 메타데이터(고정된 공급자·모델·모드·프롬프트, 시각, 고정 오류 문구)와 최소 토큰 수만 쓰며, 그것도 `DataError`면 usage를 null로 저장한다. 직렬화할 수 없는 결과도 같은 `failed` 처리이며 이전 시도 기록은 그대로 보존), 연결 오류 같은 운영 오류는 재시작 후 다시 처리한다. 시도 기록은 보존하며 AI·검증 중에는 DB 트랜잭션을 열지 않는다. 프롬프트는 `prompts/api_spec.v1.md`. `API_SPEC_EVIDENCE_PACK`(기본 true, [측정](../../.agents/workflow/JS/2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md))이 켜져 있으면 생성 전에 근거 묶음을 만들어 `evidence_pack`에 `{version, snapshot_id, retrieval, evidence, hash}`로 한 번 저장하고, 재시도는 저장된 묶음을 그대로 쓴다(플래그를 끈 뒤에도). snapshot_id·hash가 기획의 코드 기준과 맞지 않거나, 저장 전·재사용 시 각 발췌의 경로·파일 해시·줄 범위·원문·ID가 고정 스냅샷 분석에서 다시 만든 값과 다르면(`api_spec_evidence.fixed`) 실패 처리한다. 묶음·결과 저장은 `status='running'`과 이 worker가 기록한 시도(시도 수·마지막 `started_at`)가 그대로일 때만 반영되어, advisory lock 세션을 잃은 이전 worker가 새 시도를 덮지 않는다. 모델 입력·형식·근거 검증(`validate_api_spec`)·경로 확인기(`verify_routes`)·개발자 응답의 근거 위치(`_public_result`)는 모두 기본 근거 뒤에 묶음을 붙인 목록을 쓰며, revision의 `source_context`는 바뀌지 않는다. 묶음은 프로젝트의 `code_consent_scope`가 현재 `source_api.API_SPEC_SCOPES`(`plan+api_spec_pack.v1` 또는 현재 `CONSENT_SCOPE` `plan+stage_packs.v2`; 생성 미리보기·게시 미리보기 fingerprint에 포함, 게시로 시작한 기획은 publication의 `consent_scope`를 따름)일 때만 만들고, 이전 범위(NULL)면 저장된 묶음이 있어도(플래그 off 포함) 기본 근거만 쓰며 결과에 `retrieval="consent_scope"`를 남기고, 개발자 조회도 그 묶음 위치를 쓰지 않는다. 게시는 요청의 `consent_scope`·`model`, live 직접 생성은 `consent_scope`를 현재 서버 값과 대조해 다르면 409(`source_api.check_confirmed_scope`). mock 모드도 같은 범위를 기록한다(외부 전송 없음). 묶음을 쓴 결과에는 `retrieval`(`vector_graph`/`keyword_graph`/`keyword`/`none`)이 붙는다. 시도 등록은 advisory lock을 잡은 연결에서 짧은 트랜잭션으로 해, 잠금 세션이 끊긴 worker는 시도를 등록하지 못한다. 개발자 조회도 저장된 묶음을 `fixed`로 다시 대조해, 맞지 않는 묶음의 근거 위치는 내보내지 않는다. revision에 구현 계획 묶음(`implementation_evidence`)이 있으면 그 발췌를 기본 근거 뒤에 붙인 목록을 기본 근거로 쓴다(`stage_evidence.with_implementation`: API 명세 묶음 검색의 중복 제외, 모델 입력, 근거·경로 확인, 개발자 응답) |

`manage.py seed-test-accounts`는 local Supabase 환경에서만 admin/user1/user2/developer1을 명시적으로 구성한다. 비밀번호는 대화형 입력 또는 `--password-file`로 받고 일반 재실행은 기존 계정·정책을 유지한다. `--reset-passwords`만 기존 비밀번호를 바꾸고 세션을 해제한다. 역할·활성 상태가 다르면 자동 변경하지 않는다. `test_seed_accounts.py`가 생성·재실행·정책/소유 데이터 보존·세션 해제·모드/역할 충돌을 검증한다.

`manage.py export-ui-bundles`/`import-ui-bundles`(`app/ui_bundles.py`)는 현재·지난 게시본(`studio_source_publications` 전체)의 준비 완료 원본 UI 번들을 tar.gz(stdout/stdin)로 옮긴다. 가져오기는 DB 행 상태·`bundle_hash`와 압축 해제 결과의 `bundle_digest`가 모두 같을 때만 임시 디렉터리에서 rename하고, 기존 디렉터리는 덮어쓰지 않는다. 절대 경로·`..`·링크·manifest 밖 항목이 있으면 전체를 거부한다. 내보내기는 로컬에 없거나 digest가 `bundle_hash`와 다른 대상을 missing/invalid로 보고하고 archive에서 빼며, 명령은 현재 게시본의 missing/invalid와 지난 게시본의 invalid에 exit 1이다. 지난 게시본의 missing은 `missing (past)`로만 보고한다. `test_ui_bundles.py`가 왕복·지난 게시본 포함·내보내기 missing/invalid·해시 불일치·재실행·경로 거부를 검증한다.

## 역할별 실행 범위

`ReviewInput.role`은 선택적 역할 하나이며 생략/null이면 다섯 역할을 요청한다. `create_review`는 요청한 역할만 `studio_review_agents`에 저장한다. 미분석 역할은 행이 없으므로 새 DB 상태·migration은 없다. 같은 대상에 추가할 때는 프로젝트·검토 행을 잠그고 현재 역할 집합과 대조해 없는 역할만 저장한다. queued/running 중 새 역할 추가는 409로 막아 worker의 완료 상태 갱신과 경합하지 않게 한다. 이미 있는 역할의 중복 요청은 기존 보고서를 반환한다.

추가 실행도 저장소 접근을 다시 확인한다. 프롬프트·snapshot·근거 묶음은 기존 검토의 고정값을 사용하고 공급자·모델·모드는 현재 설정을 쓴다. worker의 completed는 요청된 역할 행이 모두 완료인 경우다. 전체 요청이 실패 역할을 자동 재시도하지 않으며 기존 retry API를 쓴다. `PACK_MISMATCH` 교체 시 기존 요청 역할 집합을 새 검토에 전달한다. `test_role_reviews.py`는 선택 호출·순차 추가·전체 전환·중복·권한·진행 중 추가·실패 재시도·교체 범위를 검증한다.

## 역할 검토 프롬프트

새 검토의 시스템 지침은 공통 [review.v3.md](../prompts/review.v3.md)와 담당 역할의 `review.{developer,planner,ux,qa}.v1.md`와 보안 `review.security.v2.md`를 이 순서로 합친다. 공통 파일은 근거·심각도·응답 규칙, 역할 파일은 검토 순서·판단 조건·지적 예시·한계를 소유한다. 다른 역할의 지침이나 결과는 입력에 포함하지 않는다. Python `ROLES`의 짧은 기준은 mock 결과와 이전 버전 호출에 사용한다.

`prompt_version`은 `review.v2+roles.v3`(코드 기반은 `review.source.v2+roles.v3`)이다. 역할 묶음 v3은 공통 규칙으로 `review.v3.md`(v2 + `verification_target` 선택 기준: 사업 결정은 judgment, 문서 문장으로 해결되면 specification, 실행 확인이 남으면 runtime, 모든 지적에 동작 기준 acceptance 1개 이상)를 쓰고, 보안은 `review.security.v2.md`(OWASP 유형 표기·개인정보 마스킹 점검), 나머지 역할은 v1 파일을 쓴다. `+roles.v2`로 저장된 검토는 공통 `review.v2.md`로 재개·재시도한다. `+roles.v1`로 저장된 검토는 공통 `review.v2.md`와 모든 역할 v1 파일을 쓴다(`LEGACY_ROLES_VERSIONS`). 기존 `review.v1` / `review.source.v1` 검토는 기존 `review.v1.md`와 `ROLES` 기준으로 재개·재시도하며 기록의 버전을 유지한다. 지원하지 않는 버전은 실패한다. 모델 호출 어댑터에 저장된 버전을 그대로 전달한다. 버전 파일은 덮어쓰지 않고 공통·역할 지침 변경 때 새 파일과 조합 버전을 함께 추가한다. 파일은 저장소 `prompts/`, 컨테이너 `/prompts/`에서 UTF-8로 읽으며 누락되면 해당 역할을 실패 처리한다. 테스트는 `test_role_reviews.py`의 역할별 파일 분리·`roles.v1`/`roles.v2` 재개·일반/코드 기반 버전·이전 버전 재개·파일 누락 사례를 포함한다.

## 생성·승인 흐름

질문은 기존 key/title/options에 선택적 nullable description을 추가한다. 새 질문의 title은 짧은 주제, description은 배경·확인 이유다. 정책 충돌 질문은 conflict.title과 conflict.reason을 각각 title/description으로 전달하고 대화 기록에도 둘 다 보존한다. 기존 JSONB 질문은 재작성하지 않으며 DB migration은 없다.

첫 AI 초안 평가에서 `main.py`는 프로젝트 소유권과 첫 생성 proposal·최신 job을 검사한다. `question_feedback.py`는 완료된 대화의 질문 카드와 사용자 입력을 평가에 연결하고, PostgreSQL 트랜잭션 advisory lock으로 단일 Markdown에 대한 중복 검사와 원자적 파일 교체를 직렬화한다. 평가는 대화와 revision 밖에 보관한다. `worker.py`는 질문 스키마를 지원하는 실제 대화에서 동일 작성자·업무·모델 설정의 최근 사례를 골라 입력으로 전달한다.

업무대화는 상세 기획에 필요한 질문을 묶어 반환한다. 첫 상세 생성은 `business_readiness.py`에서 업무 결정과 원본 화면 기준을 확인한다. `readiness` 질문 대기에서는 현재 회차 키의 일부를 답할 수 있다. 전체 회차 답은 `partial.decisions`를 거쳐 같은 job의 생성과 보정에 전달한다. 고정 원본과 원본 요소 변경을 검증한다. 화면 질문(`target_screen`·`reference_screen`)의 답은 대화 메시지의 `제목\n답변: …` 형식에서 읽어 서버가 화면 ID로 해석한다(`resolve_screen`: 정확 일치, 그다음 공백·따옴표·"화면"·종결어미를 뺀 답에 든 가장 긴 제목이 하나일 때). 해석된 화면을 가리키는 AI 결정은 인용 정확 일치 없이 통과하고, 같은 종류 결정이 하나뿐인데 검증에 실패하면 해석된 화면으로 바꾼다. 유효한 AI 결정은 바꾸지 않는다. 같은 화면 질문은 한 번만 다시 묻고, 그래도 해석되지 않으면 답과 비슷한 후보로 좁힌 질문을 한 번 낸 뒤 `REPEATED_ANSWER` 준비 사유로 멈춘다. AI 질문은 같은 key나 정규화한 제목으로 두 번 답했으면 거르며, 남은 질문이 없으면 같은 사유로 멈춘다. 재현 테스트는 `tests/test_screen_question_replay.py`(2026-12-09 ux1209 기록 fixture). 이전 버전의 질문과 승인 검증은 기존 계약을 따른다.

새 업무대화와 상세 기획 생성은 각각 `business.v13`과 `business.v15`로 저장한다(`business.v14` 작업도 그대로 처리한다). 이전 준비 작업도 읽으며, 이전 worker는 새 버전을 처리하지 않는다. 상세 기획 준비의 모델 응답 형식 오류는 경로와 오류 종류만 기록하고 같은 회차에서 한 번 보정한다. 기존 화면의 표에 열을 추가하는 업무대화는 `grid_preview_columns`로 준비한다. 생산계획 등록·생산계획 목록의 변경 후 시안은 고정된 원본의 열 정의를 읽어 빈 선택 열, 이름, 단위, 순서를 보존한 뒤 새 열을 붙인다. AI 수정안처럼 이 보존을 거치지 않는 경로에서는 단위 없이 적은 기존 열 이름(`재고량`)을 원본 열 이름(`재고량(m)`)으로 바꾼다(`mes_grid_preview.align_headers`). 상세 기획 검증에서 지정된 새 열이 연결된 표에 한 번씩 들어갔는지 확인한다. 한 기존 화면 결정은 `preview_inputs`(및 `native_changes`)와 `grid_preview_columns`를 함께 가질 수 있다. 각 목록 안의 이름 중복만 금지하며 입력란과 열의 이름은 같아도 된다. 모델이 같은 기존 화면(`kind=existing`, 같은 `source_screen_id`)의 결정을 나눠 보내면 `business_readiness.check`가 목록을 이어붙여 하나로 합친다. 합친 목록에 중복이 생기면 검증 오류로 실패한다. 신규 화면(`derived`) 결정은 합치지 않는다. 기획서 PDF의 변경 전 이미지는 입력란과 새 열을 모두 뺀 원본 화면이다.

첫 상세 기획 미리 생성(`draft_prefetch.py`, `DRAFT_PREFETCH` 기본 true): worker가 `business.v13` 대화 job을 완료하는 트랜잭션에서 질문·`source_blocker`가 없고, 대화 시작 프로젝트이며 초안·pending 수정안·진행 중 job·고정 PDF가 없으면 '상세 기획 만들기'가 만들 generate job(`READINESS_DRAFT_VERSION`, 현재 `business.v15`)과 같은 입력(마지막 사용자 메시지를 request로, `base_partial`의 history·요약·의도·원본 UI 지침, `planning.v1`, 현재 메시지 max id를 history_cutoff로)을 `prefetch_queued` 상태로 넣는다. 입력은 `partial.prefetch_inputs`에 따로 둔다. 이 상태는 `IN_PROGRESS`·`POLLABLE`·진행 중 409·`GET /api/projects`의 progress_status·`GET /api/projects/{id}`의 job·검토 경로의 최신 job 조회에 잡히지 않는다. worker는 사용자 job 뒤에 처리하고(`ready_jobs` 정렬, 플래그 off면 조회하지 않음), 같은 `_process` 경로로 모든 모델 호출을 `partial`에 checkpoint한 뒤 proposal·메시지 대신 `prefetch_ready`로 끝난다. 질문이 필요해지면(`wait_questions`) 메시지 없이 행을 지우고, 실패하면 `failed` 대신 행을 지운다. `add_job`은 새 job마다 `adopt`를 호출해 프로젝트의 미리 생성 행을 잠근다. 새 job이 generate·같은 prompt_version(`READINESS_DRAFT_VERSIONS`)·base_proposal 없음이고 기준 버전·코드 snapshot·prompt_version·request와 partial 전체가 `prefetch_inputs`와 같을 때, 미리 생성이 `prefetch_queued`·`prefetch_running`이면 새 행을 지우고 미리 생성 행을 사용자 job으로 바꾼다(상태는 새 job의 queued 상태, 실행 중이면 같은 접미사의 running, `request_id`=요청 ID). 실행 중이던 worker는 진행 중 호출을 잃지 않고 이어 가며, 저장 시점마다 DB 상태를 다시 읽어(`worker.show_draft`·최종 트랜잭션, 대기 상태 claim은 읽은 상태에서만 전환) 사용자 job으로 proposal·메시지를 저장한다. 응답 job ID는 미리 생성 행의 ID이고, 같은 요청 ID 재요청은 `request_id`로 같은 job을 반환한다(migration 027). `prefetch_ready`이면 행을 지우고 그 partial·usage·stage를 새 job에 복사한다(모델 호출 0회). 일치하지 않으면 지우며, 실행 중이던 미리 생성은 다음 checkpoint 저장에서 행이 없어 멈춘다. 새 사용자 메시지가 저장되면 history_cutoff가 달라져 이어받지 않는다. 테스트는 `tests/test_draft_prefetch.py`.

상세 기획 생성의 정책 호출 병렬화(`business.v15`, `generation.PARALLEL_DRAFT_VERSIONS`, 프롬프트는 v14와 같음): `policy_extract`는 메시지·기준 snapshot 정책·코드 근거·문서만 읽으므로 readiness와 동시에 실행한다. `policy_check`는 readiness 결과가 반영된 같은 문맥(serial과 같은 입력)으로 prd 시작과 동시에 실행하고, prd·features·flow·wireframes는 추출된 정책(`planning_policies`=추출 결과, `policy_gaps`·`policy_conflicts` 없음)으로 작성한다. 점검 결과는 implementation 직전에 `planning_pipeline.apply_check`로 문맥·`policy_basis`에 반영하므로 구현 계획·경험·의미 검토·보정은 이전처럼 점검된 정책을 쓴다. 다른 스레드의 호출은 `planning_pipeline.in_background`가 정책 checkpoint의 사본으로 실행하고 DB·persist·공유 partial을 쓰지 않는다(그래서 `WORKER_POOL` 연결을 더 쓰지 않는다). job 스레드가 stage 경계에서 결과를 `partial`·`usage`에 합치고 저장한다(추출은 readiness 뒤, 점검은 끝난 뒤 다음 stage 경계 또는 implementation 직전). readiness가 질문하거나 실패하면 추출 호출은 저장하지 않고 버린다(질문 회차마다 추출 호출 1회 비용, 답 뒤에는 답을 포함해 다시 추출). 재시작 때는 저장된 checkpoint를 사본에 넣어 끝난 호출을 다시 하지 않는다. 점검이 끝났지만 아직 합치기 전에 worker가 죽으면 점검 호출만 다시 한다. usage 순서는 호출 완료 순서와 다를 수 있다. `business.v14` 이하 작업은 기존 순서(`prepare`)로 처리한다. 테스트는 `tests/test_parallel_draft.py`.
시연 보강(2026-12-11): readiness 프롬프트(`prompts/business-readiness.md`)는 불편·목표만 있고 해결 방식이 없으면 첫 답에서 방식(예: 목록 표에 열 추가 / 조회 조건 추가)을 선택지로 묻는다. `policy_extract`·`policy_check`(v15)는 `grid_preview_columns`로 추가한 새 열마다 값이 없는 행의 표시 방식을 unresolved 정책 하나로 남기고, 열 위치는 사용자가 정하지 않았으면 맨 뒤로 확정한다. 내용 확인 검토 계획 프롬프트(`business_review.py`)는 이 표시 방식을 한 질문으로 묻고 값의 출처·연동과 열 위치는 묻지 않는다.

첫 초안 보완 지연(`worker.show_draft`): `READINESS_DRAFT_VERSIONS`(`business.v14`·`business.v15` 등) generate job은 stage 루프가 implementation에 들어가기 직전(prd·features·flow·wireframes checkpoint 뒤) 그 결과로 candidate를 만들어(`preserve_headers`·`verify_screens`·source_context·native_ui·design_profile·구조 보정, planning·implementation 없음) 프로젝트·job 행을 잠근 트랜잭션에서 job이 아직 사용자 running 상태이고 pending proposal이 없을 때만 proposal을 저장한다(로그 `draft_shown`). 멱등이며 후처리 모델 호출(implementation·experience·semantic_review·repair) 직전마다 다시 불린다(`post_generate`). 그래서 wireframes 뒤에 넘겨받은 미리 생성도 초안을 보인다. 아직 미리 생성 상태로 후처리 호출을 시작하면 그 호출은 별도 스레드(`worker._SHOW_WAIT`)에서 실행하고 job 스레드는 `SHOW_POLL_SECONDS`(1초)마다 `show_draft`를 불러, 호출 도중(예: repair 약 30초) 넘겨받아도 그 호출이 끝나기를 기다리지 않고 초안을 보인다(2026-12-11). job은 running으로 남아 구현 계획·경험·의미 검토·보정을 이어 하고, 최종 트랜잭션은 같은 job의 pending proposal이 있으면 새 행 대신 그 행의 candidate·summary·issues·diff·review_answers·review_changes를 바꾼 뒤 job을 `waiting_review`로 바꾸고 메시지를 남긴다(로그 `planning_job_finished … deferred=True`). 그 사이 `IN_PROGRESS` 409가 승인·거절(`decide`)·직접 편집·AI 수정(`add_job`)·검토 답변·반영·재검증(`current_checklist`)을 막고, `review/prepare`는 proposal의 job이 진행 중이면 409, 첫 초안 평가는 job이 `waiting_review`가 아니라 409다. `draft_checklist.validation_status`는 proposal의 job이 queued/running이면 `running`이다. 미리 표시한 candidate에는 planning이 없어 의미 검토 결과가 없다는 차단(`semantic_results`)도 생기지 않으므로, 후처리 실패(`worker.fail`)와 job 취소(`cancel`)는 같은 트랜잭션에서 그 proposal을 삭제한다. 이후 `has_draft`가 false라 생성을 다시 요청할 수 있다. 재시작 때 `_process`의 초안 존재 검사는 자기 job의 pending proposal을 제외한다. revise·repair·검토 반영과 이전 버전은 기존처럼 끝난 뒤 한 번에 저장한다. 테스트는 `tests/test_draft_prefetch.py`.

현업 검토 가능 시점 앞당기기(2026-12-10, `business.v15` generate만, `parallel` 조건): ① 구현 계획(`implementation`)은 구현 근거 묶음 준비·저장 뒤 `planning_pipeline.in_background`(checkpoint 키 `implementation`)로 경험 설계와 동시에 실행하고, 경험 설계 직후 합쳐 저장한다(`implementing()`). 경험 설계 입력 후보에는 구현 계획이 없고, 구조·근거 검사·의미 검토·보정·최종 저장은 이전처럼 구현 계획이 들어간 후보를 쓴다. 문맥은 실행 전에 깊은 복사한다. ② 첫 검사에서 `review()`의 차단(구조·근거·planning_issues)과 의미 검토 conflicts가 없고 의미 검토 issues만 차단이면 repair·경험 재실행·두 번째 의미 검토를 하지 않는다(로그 `draft_repair_skipped`, `partial.semantic_left_for_review`). 그 지적은 issues에 남아 현업 검토 질문 카드나 확정 때 `현업 결정 메모(IT 확인 필요)`로 간다. 그 전에(보정 뒤 재검사에도) `review()`의 차단이 모두 모의 검수(simulation 항목·입력 연결·시나리오)에만 있으면 `simulation_recovery.downgrade_broken_simulation`이 관련 시나리오를 실제 화면 확인(`unsupported`)으로 바꾸고 아무도 쓰지 않는 깨진 모의 항목을 지우며, 그래도 남으면 시뮬레이션을 비우고 모든 시나리오를 실제 화면 확인으로 바꾼다. 결과에 차단이나 새 지적이 없을 때만 적용하고(로그 `draft_simulation_downgraded`, `_simulation_repairs` 메모), 그러면 위 생략 경로를 탄다. live `business_review.build`는 이 표시가 있는 초안에서 답하지 않은 의미 검토 지적을 자동 보정(`VALIDATE_RULE` fixes)에 넣지 않는다. ③ 최종 트랜잭션 전에 job이 아직 사용자 running이면 `worker.prepared_review`가 `main.review_basis`·`main.build_review_plan`(prepare_review와 같은 함수, ModelError·TransportError는 fallback)로 검토 계획을 만들고, 최종 트랜잭션이 job을 `waiting_review`로 바꾼 뒤 저장된 proposal의 candidate·issues·review_answers가 계획을 만든 행과 같고 계획이 없을 때만 savepoint 안에서 `main.save_review_plan`(계획 저장·필요 시 보정 job 시작)을 실행한다(로그 `review_plan_stored`/`review_plan_stale`/`review_plan_not_stored`). 그 밖의 실패는 저장하지 않고 넘어가며 화면의 `review/prepare`가 기존대로 처리한다. job이 진행 중인 동안 `review/prepare`는 409이고 저장 뒤에는 계획이 있어 모델 호출 없이 끝나므로, 두 경로가 함께 저장하지 않는다. 미리 생성(prefetch) 상태에서는 만들지 않는다. 테스트는 `tests/test_parallel_draft.py`.

연결된 기존 대화의 공급자·모델이 바뀌어도 `POST /api/projects/{project_id}/jobs`는 `generation_model_consent_required`를 반환하지 않고 현재 설정으로 작업을 만든다(`confirm_generation_model`은 받아도 쓰지 않음). 프로젝트의 `code_model_consent`와 이전 작업의 공급자는 생성 당시 기록으로만 보존한다.

`job_queue.py`는 버전별 내부 대기 상태를 구버전 worker의 조회에서 분리하며 API에는 `queued`·`running`을 반환한다. `worker.py`는 `generation.py`의 지원 버전으로 조회하고 실행 직전에도 확인한다. 지원하지 않는 작업에 실패를 기록하지 않는다. 신규 업무 대화와 상세 생성 지침을 보호된 대기열과 지원 목록에 등록한다. [배포 순서](infra.md#기획-작업-대기열-배포).

이전 질문형 작업에서 `planning_pipeline.prepare`는 `partial.decisions`의 전체 회차(질문·답변·message_id)를 공통 모델 context에 넣는다. 고정 history 이후에 받은 답변도 PRD·기능·흐름·시안·구현·검수·보정·의미 검토에 전달한다. 마지막 `job.answers`만 근거로 앞선 결정을 다시 묻지 않도록 한다. 회차·근거 검증과 체크포인트 정책은 유지한다.

1. `POST /api/projects`는 프로젝트·초기 revision 0·generate job을 한 트랜잭션으로 만든다.
2. worker는 `questions` 결과를 저장하고 `awaiting_answers`로 반환한다. 답변 대기 중 worker를 점유하지 않는다.
3. 답변 뒤 `prd → features → flow → wireframes → implementation → validation`으로 진행한다. 저장소 기준이 없으면 implementation은 건너뛴다. 결과에 blocking이 있으면 repair를 한 번 호출한다. repair 결과에서 비어 있는 산출물 단위(PRD 전체, 요구사항, 기능, 흐름 전체, 화면, 구현 계획)는 원래 후보의 값을 쓰고(`worker.restore_dropped`, 로그 `repair_restored job=… parts=…`) 병합본 전체를 다시 검증한다. 병합 뒤에도 원래 후보의 기획 항목 ID(PRD 섹션·요구사항·기능·흐름 노드·화면·구현 작업·수용 기준)가 빠지면 repair 결과를 쓰지 않는다(`worker.dropped_ids`, 로그 `repair_discarded job=… dropped=…`). 흐름 연결선은 끊긴 연결을 지우는 수정이 있을 수 있어 검사하지 않는다. 수정 요청 경로의 repair job도 `restore_dropped`를 쓴다.
4. 단계별 결과·usage를 저장하고 proposal 생성 후 job은 `waiting_review`가 된다.
5. approve는 기준 버전·blocking·경고 확인을 재검증한다. 프로젝트 row lock 아래 새 revision과 관련 상태를 원자 처리한다.

세션 advisory lock과 job별 유일 proposal로 동시 처리·중복 결과를 막는다. 저장 직전에 중단된 모델 호출은 재호출될 수 있다. job에 저장한 공급자·모델·모드는 생성 당시 기록이며, 설정이 바뀌어도 이전 job을 현재 설정으로 이어 실행한다.

## 실제 API 사용 예시

아래는 **별도로 준비한 격리 mock 인스턴스**가 `http://localhost:8011`에 있다는 전제다. 문서 작성 중 실행한 명령은 아니다.

```sh
curl -fsS http://localhost:8011/health
curl -fsS http://localhost:8011/api/projects \
  -H 'Authorization: Bearer local:harness-example' \
  -H 'Content-Type: application/json' \
  --data '{"idea":"작은 팀의 일정 관리 서비스"}'
```

응답의 `id`를 사용해 `GET /api/projects/{project_id}`를 같은 인증 헤더로 조회한다. 상세 응답은 `project`, `revision`, `proposal`, `job`, `messages`, `revisions`, `screen_previews`, `ui_runtime`을 포함한다. `ui_runtime`은 `UI_RUNTIME_URL`·`UI_RUNTIME_DIR`이 설정되고 `<UI_RUNTIME_DIR>/<code_snapshot_id>/index.html`이 있을 때만 `{url}`이고 아니면 null이다(`ui_runtime.py`, 공유 상세도 같다). [원본 UI 런타임](../docs/source-ui-runtime.md).

`job.status=awaiting_answers`일 때 `POST /api/projects/{project_id}/jobs/{job_id}/answers`에 다음 형식을 전송한다. `실제_question_key`는 응답의 질문 key로 바꾸고 질문 수만큼 채운다. 기준 버전도 응답 값을 사용한다.

```json
{
  "base_version": 0,
  "answers": {"실제_question_key": "소규모 팀"}
}
```

AI 가정으로 진행하려면 전체 key를 유지하고 값을 빈 문자열로 보낸다. proposal이 준비되면 diff·경고를 검토한다. 승인 경로는 `POST /api/projects/{project_id}/proposals/{proposal_id}/approve`, body는 `expected_version`과 `acknowledge_warnings`다. 경고를 확인했을 때만 후자를 true로 보낸다.

승인 후 `GET /api/projects/{project_id}/revisions/{version}/export?format=json`으로 해당 확정본을 받는다. 버전 0과 pending proposal은 export 대상이 아니다.

실제 테스트 예시는 [test_studio.py](../backend/tests/test_studio.py)의 `make_project`, `generated`, `approve`다. `generated`는 질문·생성 시 `worker.process(job_id)`를 직접 호출해 상태를 검사한다.

## 변경 시 지킬 계약

- 사용자 ID는 body가 아닌 `current_user`로 결정하고 모든 소유권을 서버에서 확인한다. 인증 실패 401, 없는/타인 리소스 동일 404, 버전·멱등성 충돌 409다.
- 확정 revision을 수정·삭제하지 않는다. DB trigger도 검사한다. 복원·AI·직접 편집은 새 proposal이다.
- `schema.py` / `review.py` 검증을 우회하지 않는다. malformed 출력과 연결 오류를 구분하고 live 실패를 mock으로 대체하지 않는다.
- 다섯 역할은 같은 snapshot을 검토하며 모두 동시에 실행한다. 결과는 proposal/revision/current_version을 변경하지 않는다.
- 저장소 분석은 코드·설치 스크립트를 실행하지 않는다. 고정 커밋·상한·제외 사유, 코드 전송 확인 fingerprint와 공급자·모델 연결을 유지한다.
- migration은 새 번호의 SQL로 추가한다. `db.initialize()`는 mock 시작 시 또는 Supabase의 명시적 관리 명령에서 실행된다.
- API·schema 변경은 UI 타입·프롬프트·`docs/spec/` 계약·예시·관련 테스트와 함께 검토한다.

## 실행과 검증

DB·환경변수는 [infra.md](infra.md)를 따른다. 직접 실행은 `PRJ/backend/`에서 한다. API와 worker는 각각 별도 터미널을 사용한다.

```sh
uv sync --frozen
uv run uvicorn app.main:app --host 127.0.0.1 --port 8010
uv run python -m app.worker
```

설정 파일은 실행 디렉토리 기준 `../.env`다. API·worker 환경을 동일하게 맞춘다. 검증에는 별도 DB를 지정한다. Supabase 구성에서는 API·worker의 시작 시 migration을 비활성화한다.

PostgreSQL 테스트는 `PRJ/`에서 다음을 실행한다.

```sh
docker compose --profile test run --build --rm test
```

`tests/conftest.py`는 `studio_test`와 mock 모드를 확인한 뒤 테스트마다 테이블을 TRUNCATE한다. 서비스 DB를 연결하거나 SQLite로 대체하지 않는다.

| 테스트 | 영역 |
| --- | --- |
| `test_studio.py` | 생성·답변·편집·승인·export·멱등성 |
| `test_auth_and_recovery.py` | 인증·소유권·중단/재개 |
| `test_role_reviews.py` | 대상 고정·근거·독립 검토·재시도 |
| `test_stage_evidence.py` | 구현 계획·역할 검토 근거 묶음: 상한·불변·인용·직접 편집 422·묶음 이전 revision 복원 시 유지·동의 범위·플래그·검토 묶음 재사용·변조 거부·트랜잭션 밖 임베딩, API 명세의 구현 묶음 기본 근거 처리 |
| `test_source_planning.py` | 분석·제외·기준 고정·전송 확인·인계 |

live smoke는 호출 비용과 데이터를 발생시킨다. 실행 환경과 사용자 요청 범위를 확인하고 mock 결과와 구분해 기록한다.

## 인증 안정화와 진행 상태 (2026-11-23)

비밀번호 reset은 계정 active/ready와 별도로 operation 상태를 관리한다. 매 실제 재시도 전에 세션을 폐기하고 Auth 성공 후 다시 세션 폐기·완료·감사를 한 트랜잭션으로 저장한다. 실패해도 기존 ready 계정은 재로그인할 수 있다. 같은 operation ID의 완료 재요청은 부작용 없이 반환하며 더 최근 reset이 생긴 오래된 미완료 작업은409다. 원격 쓰기 반영 여부가 불명인 오류는503 `detail={code:"auth_write_uncertain",message:...}`로 구분한다. 암호는 operation/감사 테이블에 저장하지 않는다.

로그인 자격증명 실패는 계정별15분30회, 전체 요청 폭주는 IP별15분600회로 분리한다. 성공 및 Auth 장애는 계정 실패에 넣지 않는다. 원본 IP는 신뢰된 전용 nginx 네트워크에서만 반영한다. Auth429는429로 유지하고 JWKS 연결 오류는503, 잘못된 토큰/claim은401이다.

`GET /api/audit?before=<id>&limit=200`의 `next`는 문자열 또는 null이다. `GET /api/projects`는 소유 프로젝트의 최신 작업·pending proposal·확인본에서 `progress_status`(conversation/awaiting_answers/generating/review_ready/failed/confirmed)를 계산한다. 별도 상태 저장이나 승인 정책 변경은 없다. 테스트는 test_accounts/test_auth_errors/test_project_progress/test_proxy가 격리 PostgreSQL과 외부 Auth 대체 경계에서 검증한다.

성공한 새 대화는 과거 대화 실패 표시를 해제한다. 취소된 재시도는 실패를 해제하지 않으며 문서 생성 실패는 대화 성공만으로 해제하지 않는다. 기존 초안·확인본은 상태 표시 변경으로 바뀌지 않는다.

비밀번호 입력은 브라우저 저장소에 남기지 않는다. 같은 페이지 생명주기에서 동일 입력의 재인증 재시도는 기존 operation ID를 사용한다. 입력이 달라졌거나 탭을 새로고침해 이전 입력 동일성을 확인할 수 없으면 새 작업 ID를 사용한다. superseded409는 기존 ID를 정리하고 다음 명시적인 재시도를 허용하며 자동으로 쓰기를 재전송하지 않는다.

등록이 중단된 pending 계정은 관리자 명시 재시도에서 새 operation ID여도 동일 loginId/이름/역할이면 기존 계정·Auth UID로 완료할 수 있다. ready 계정의 중복 등록과 pending 계정의 메타데이터 변경은409다. 새 등록 작업이 만들어진 뒤 오래된 미완료 작업은 superseded409로 차단한다.

## GitHub 저장소 연결

`github_connection.py`에서 GitHub App 사용자 승인과 저장소 목록을 처리한다. state는 등록을 시작한 H‑PlanIT 계정에 묶이고 PKCE로 코드를 교환한다. 토큰은 `008_github_connections.sql` 테이블에 암호화하며, API와 worker는 저장소 소유자 기준으로 토큰을 조회하고 갱신한다. GitHub 분석 버전 `git-text.v2`는 전체 60초 제한 없이 commit, tree, blob을 읽고 분석 파일 수·크기 상한과 GitHub 요청별 타임아웃을 적용한다. `repositories.github_get`의 메타데이터·트리·이력·원문 응답에는 다운로드 바이트 상한을 두지 않으며, 응답 전체를 메모리에 누적한다. 인증/읽기 한도·명시적 deadline·blob 해시·분석/모델 입력량과 원본 UI archive의 별도 상한은 유지한다. 다운로드 변경만으로 분석 버전을 바꾸지 않으며 실패한 분석은 기존 재시도 API를 사용한다. 같은 커밋의 기존 분석 버전은 보존한다.

현업 대화 프로젝트에서 초안 또는 수정안 생성 요청이 최근 사용자 메시지와 같으면 그 메시지를 다시 저장하지 않는다. 생성 작업은 기존 요청과 대화 이력을 읽어 실행한다.

## 공유 조회 API

역할 검토 워커는 검토에 저장된 공급자·모델·AI 모드와 무관하게 조회·처리하며 현재 설정으로 실행한다. 기존 검토의 재시도와 이어 실행도 설정이 달라도 진행된다.

개발자의 전체 현업 확정본 목록은 `GET /api/shared/projects`로 조회한다. 미배정 기획의 상세와 과거 버전은 승인된 revision만 제공한다. 개발자의 IT 상세 검토와 개발 인계는 업무 배정 없이 허용한다. 역할 분석과 명세 반영·발행 요청은 현재 확정 버전을 잠그고 확인한다. 별도 API 명세 탭은 게시 업무의 배정을 확인한다.

- `app/shared_api.py`: `/api/shared` 라우터, `shared_source`/`shared_project`(`lock=True`는 기획 → 업무 순서로 잠금), `public_snapshot`, `public_title`. 테스트는 `tests/test_shared_projects.py`.
- 기획과 업무를 함께 잠글 때는 항상 기획 → 업무 순서다. 분기 생성도 외래 키가 원본 기획을 잠그므로 업무보다 원본 기획을 먼저 잠근다. 동시 승인 검증은 `tests/test_api_specs.py`에 있다.
- `accounts.request_permission`이 `/api/shared` 하위 모든 메서드에 `plans.read`를 요구한다. `assignable_source`는 배정 관리용이며 공유 조회에 쓰지 않는다.
- 배정된 USER/DEVELOPER는 공유 API(`/api/shared`)로만 읽는다. 기획 원문 편집과 작성자 API(`/api/projects`)는 소유자 전용이다.

## API 경로 확인

`route_verification/`은 기획에 고정된 `analysis.files`만 읽는다. 대상 코드를 실행·빌드·import하지 않고 네트워크나 AI도 호출하지 않는다. 메서드와 전체 경로가 같고 선언 파일이 AI가 인용한 파일일 때만 확인한다. 분석 결과를 확신할 수 없으면 미확인이며 명세는 실패하지 않는다. 추출기 하나가 실패해도 다른 결과는 유지한다.

| 대상 | 지원 범위 |
| --- | --- |
| Spring MVC | `src/main/webapp/WEB-INF/web.xml`과 연결된 Spring XML, 같은 모듈의 `src/main/java` 컨트롤러, 안전하게 확인되는 표준 `jsonView`. component-scan의 Controller·RestController·Service·Repository 애노테이션 필터를 계산한다. Java 설정, 예전 Eclipse 폴더 구조, 다른 모듈의 컨트롤러는 미확인이다. |
| Spring Boot | 같은 모듈의 `@SpringBootApplication` 하나와 기본 또는 리터럴 패키지 스캔. 경로나 스캔을 바꾸는 코드가 있으면 모듈 전체가 미확인이다. WebFlux와 Kotlin은 지원하지 않는다. |
| FastAPI | 모듈 최상위의 앱·router·정적 import·중첩 접두사. 앱을 만드는 함수, 조건부 등록, `mount`된 앱, `import *`를 쓰는 파일, router를 연결한 뒤 추가한 경로는 미확인이다. `mount` 처리와 한계는 아래를 따른다. |

FastAPI의 `mount`는 앱별로 판단한다.

- 대상이 파일 전체에서 한 번만 정의된 이름으로 확인되면 그 앱만 제외한다. 같은 방식으로 확인되는 `StaticFiles(...)`와 리터럴 `http(s)://` 주소를 쓰는 `requests`의 `mount`는 무시한다.
- 대상을 알 수 없는 `mount`가 하나라도 있으면 다른 코드로 전달될 수 있는 앱을 미확인으로 둔다. 같은 파일에서 값으로 쓰이거나, 다른 파일에서 같은 이름을 import·속성·문자열로 쓰는 앱이다. `app.get(...)` 같은 등록 메서드 호출에만 쓰인 앱은 유지한다. 같은 파일의 데코레이터 없는 모듈 최상위 함수에 넘긴 앱도, 함수가 그 매개변수를 등록 메서드나 결과를 쓰지 않는 `getattr(target, name)(...)`의 호출 대상으로만 쓰면 유지한다. 그래서 알 수 없는 `mount`와 `uvicorn.run(app)`이 함께 있으면 `app`은 미확인이다.
- 문자열 `mount`는 `getattr`, `attrgetter`, `methodcaller`, `__getattribute__`, `vars()[...]`, `__dict__[...]`에서 속성 이름으로 쓰일 때만 본다. `getattr` 등의 이름은 문자열 상수의 결합도 계산한다. 파일에서 한 번만 정의된 이름만 상수로 쓴다. 이름을 계산할 수 없으면 (1) 대상이 `FastAPI` 클래스나 확인된 앱·router일 때, (2) `getattr`·`__getattribute__` 결과를 `mount`와 맞는 인자로 바로 호출할 때, (3) 저장소에 값이 정확히 `mount`나 `Mount`인 문자열도 있을 때 알 수 없는 `mount`로 본다.
- 해석하지 못한 파일은 단어만 비교한다. 탐색 상한을 넘으면 FastAPI 전체가 미확인이다. 테스트 파일은 보지 않는다.
- 정적으로 알 수 없어 잘못 확인될 수 있는 경우: 매개변수 같은 대상에서 계산할 수 없는 이름으로 꺼낸 메서드를 변수에 담아 나중에 mount하고 저장소에 `mount` 문자열도 없을 때, `getattr` 자체에 다른 이름을 붙일 때, `globals()`를 순회하며 mount할 때, 다른 파일에서 모듈 속성을 바꿀 때, 외부 패키지나 분석에서 빠진 파일이 mount할 때.

컨트롤러에 Service나 Repository 애노테이션도 있으면 미확인이다. Boot의 context/servlet path와 FastAPI의 `root_path` 같은 설정 접두사는 비교하지 않는다. 분석은 UTF-8 파일만 읽으며 파일 상한에 걸린 코드는 확인할 수 없다. 저장소 분석의 제외 파일 목록에는 경로가 없어서, 분석에서 빠진 파일이 라우팅 동작을 바꾸는지까지는 알 수 없다. `.properties`는 읽지 않는다.

저장소 코드는 신뢰하지 않는다. 문자열 길이, 경로 수, router 연결, XML import에 상한을 두고 상수 계산 결과를 재사용한다. 상한을 넘으면 미확인이다. `test_route_limits.py`가 분석이 제한 시간 안에 끝나는지 검사한다.

## 저장소 지식 검색

선택 기능을 켜면 `repositories.py:process_analysis`가 필터를 통과한 고정 커밋 파일로 Graphify 코드 그래프를 만든다. Graphify는 XML을 분석하지 않으므로 `add_mybatis_links`가 MyBatis 매퍼의 `namespace`와 전체 이름이 같은 Java 파일을 연결한다. 일치하는 파일이 하나일 때만 연결하며, 엔티티를 선언하거나 구문이 잘못된 XML은 연결하지 않는다. 그 밖의 XML과 `--code-only`에서 제외하는 문서는 텍스트로만 색인한다. 로컬은 기준 커밋까지 최대 20개, GitHub는 최대 10개의 커밋 메시지와 현재 분석 범위에 해당하는 변경 경로를 수집한다. 민감 내용 탐지 규칙을 통과한 메시지만 사용한다. GitHub PR·이슈 본문은 현재 색인 범위에 포함되지 않는다.

`source_knowledge.py`는 그래프와 검색 자료를 스냅샷별로 저장한다. 자료와 질문을 같은 임베딩 모델로 변환하고, pgvector가 해당 스냅샷 안에서 유사도가 높은 자료를 찾는다. 관련 경로는 그래프 간선을 한 단계 따라 넓힌다. 업무 소유자의 지식 검색 API는 코드와 커밋을 벡터로 검색한다. 일반 기획과 미리보기의 근거 선택(`planning_context`)은 기본값(`SOURCE_HYBRID_RETRIEVAL=true`)에서 키워드·pgvector·간선 종류 가중 2-hop 그래프 순위를 RRF로 합치고 질문 하나를 임베딩한다. 벡터 후보가 있으면 키워드 투표 비중은 `KEYWORD_WEIGHT`(0.5), 그래프는 `GRAPH_WEIGHT`(0.5)이고, `keyword_graph` 대체 경로는 키워드를 1로 둔다([설정 실험](../docs/retrieval-tuning-llm-compare-results-2026-12-07.md)). live 모드에서 `SOURCE_LLM_PICK`(기본 true)이면 벡터 후보가 있는 하이브리드 경로에만 LLM 파일 선택을 순위 하나로 더한다. 두 RRF(그래프 시드용·최종) 모두 마지막 순위로 `LLM_PICK_WEIGHT`(2)를 준다(같은 문서 3절 시뮬레이션). `planning_picks`가 요청과 스냅샷 분석 manifest 경로(정렬)를 `generation.json_completion`(설정한 공급자·모델, reasoning low, JSON 객체 응답, 20초)으로 보내 최대 20개 경로를 받고, 목록 밖 경로와 중복을 버린다. 프롬프트와 파싱은 평가의 `llm_file_pick.py`와 같다(`scripts/tests`가 대조). 평가는 고정 커밋의 분석 경로 아래 git 텍스트 파일 전체를 목록으로 줬으므로, 분석 상한(파일 360개·크기 등)에 걸리는 저장소에서는 제품 목록이 더 짧다. mock 모드에서는 호출하지 않고, `keyword`·`keyword_graph`는 선택을 쓰지 않는다. 실패(HTTP 오류·시간 초과·깨진 JSON)는 선택 없이 기존과 같은 근거로 진행하며 예외 종류만 로그에 남긴다. 사용 여부는 `source_context` 계약(strict `SourceContext`)을 바꾸지 않도록 로그(`planning_hybrid_retrieval llm_pick=`)에만 남긴다. 선택은 호출마다 다를 수 있어 스냅샷·요청 해시·공급자·모델을 키로 `repositories.LLM_PICKS`(256개 상한 프로세스 메모리 캐시)에 두며, 미리보기는 캐시가 있으면 다시 호출하지 않는다. 직접 생성은 캐시만 읽어 미리보기의 선택을 그대로 쓰고 모델을 부르지 않는다. 캐시가 없으면(다른 프로세스·재시작·제거) 선택 없이 계산하고, 미리보기와 근거가 다르면 아래 409 경로로 다시 확인을 요청한다. 게시 업무의 대화 시작은 fingerprint 확인이 없어 캐시가 없으면 새로 고른다. 선택 호출도 임베딩처럼 잠금 트랜잭션 밖에서 한다. live 모드에서 `SOURCE_CONTENT_RERANK`(기본 true)이면 같은 하이브리드 경로(벡터 후보 있음)의 최종 RRF 순위에서 분석 파일이고 규칙 파일이 아닌 앞 30개(`rerank_candidates`)를 `planning_rerank`가 경로와 파일 골격(`skeleton`: 주석 첫 줄, import 앞 6줄, 선언처럼 보이는 줄, 줄당 160자·파일당 1,200자, `SECRET` 줄 제외)으로 `generation.json_completion`(reasoning low, 15초)에 보내 다시 정렬하고, 그 순서 뒤에 나머지 융합 순서를 붙여 근거를 채운다(목록 밖 경로는 버리고 빠뜨린 후보는 원래 순서로 뒤에 붙인다). 후보·골격·프롬프트·파싱·채우기는 측정한 `scripts/knowledge_retrieval/content_rerank.py`가 제품 함수를 그대로 가져다 쓴다([결과](../docs/retrieval-content-rerank-results-2026-12-08.md)). 결과는 스냅샷·요청 해시·공급자·모델을 키로 후보 목록과 함께 `repositories.RERANKS`(256개 상한)에 두며, 후보가 다르면 재사용하지 않는다. 미리보기는 `reranked`로 연결을 닫은 뒤 모델을 부르고, 1회차 계산에서 넘겨받은 `hybrid_evidence`의 마무리 함수(`finish`)로 재정렬 순서만 반영해 근거를 메모리에서 다시 채운다(스냅샷 조회·청크 분할·지식 인덱스 조회·벡터 검색을 반복하지 않으며, 같은 후보·순위면 2회 계산과 같은 결과). 마무리 함수를 넘기지 않는 대체 compute는 예전처럼 한 번 더 계산한다. 직접 생성은 잠금 안에서 `cached_rerank`로 캐시만 읽고, 없으면 재정렬 없이 계산해 근거가 다르면 409다. 게시 업무 대화 시작은 요청에서 모델을 부르지 않고, worker(`main.process_start`)가 잠금 전에 `reranked`로 캐시를 채운 뒤 같은 프로세스의 잠금 트랜잭션에서 `cached_rerank`로 읽는다. 실패·시간 초과는 기존 순서로 진행하고 예외 종류만 로그(`planning_content_rerank_failed`)에 남기며, 적용 여부도 로그(`planning_content_rerank applied=`)에만 남긴다. 시간 제한 15초는 측정 지연(평균 4.8초, 90번째 5.6초, 최대 8.0초)의 약 2배다. 규칙 파일(README·AGENTS.md 등)은 순위 경쟁에서 빠져 파일마다 첫 유효 발췌 창 하나씩 최대 3개를 별도 몫으로 근거 끝에 붙고, 근거 예산(`MAX_MODEL_BYTES`, 40개, 파일당 3개)은 같다. 벡터 후보(`source_knowledge.vector_paths`)는 규칙 파일을 상한 전에 빼고 파일별 최고 청크 기준으로 최대 40개 파일을 고른다. 테스트 파일(`test/tests/__tests__/spec/specs/e2e` 디렉터리, `test_*.py`·`*_test.py`·`*.spec.ts`·`*Test.java`·`*IT.java` 등)은 운영 코드 뒤로 보내며, 요청에 "테스트"·test·spec이 있으면 감점하지 않는다. 인덱스가 없으면 `keyword`, 임베딩·벡터 조회가 실패하거나 코드 벡터 후보가 없으면 `keyword_graph`로 진행하며 사용한 경로를 `source_context.retrieval`에, Graphify 클러스터의 대표 노드 지도(최대 10개)를 `source_context.modules`에 남긴다. 분석 버전은 `knowledge-v4`다. 그래프 간선은 `knowledge-v3`와 같은 `--no-cluster` 추출 순서를 유지하고(지식 검색 API의 관련 경로 16개가 이 순서로 잘린다), 복사본에 `graphify cluster-only --no-label`을 실행해 노드 커뮤니티만 더한다. 경로 단위 확장에서 효과가 없던 MyBatis statement 간선과 순위를 낮춘 JSP 뷰 간선은 넣지 않는다. `false`로 두면 기존처럼 키워드 후보를 그래프로 넓히고 임베딩 서버를 호출하지 않으며 분석 버전은 `knowledge-v3`다. 값을 바꾸면 API·worker를 함께 바꾸고 저장소를 다시 분석한다. 미리보기와 직접 생성(`main.py:create_project`), 게시 업무 대화 시작의 worker 처리(`main.py:process_start`)는 잠금 없는 읽기로 소유권·배정·스냅샷 연결(생성은 재요청 여부도)을 먼저 확인하고, 트랜잭션을 닫은 상태에서 `planning_vector`로 질문을 임베딩하고 `planning_picks`로 LLM 선택을 구한다. 권한이 없거나 재요청이면 임베딩하지 않는다. 근거 계산과 저장 트랜잭션은 같은 조건을 다시 검사하며, 잠금 안에서는 임베딩 서버를 호출하지 않는다. 대기 중이던 다른 분석 버전(예: 기본값 변경 전 v3) 스냅샷이 실패해 재시도하면 같은 커밋으로 현재 버전 스냅샷을 예약한다. 미리보기가 `keyword_graph`로 대체됐는데 생성에서 `hybrid`가 되어 코드 전송 확인 fingerprint가 다르면 대체 경로 근거로 다시 계산해 미리보기와 같은 근거를 쓴다. 반대로 미리보기는 `hybrid`였는데 생성 때 임베딩이 실패하면 확인한 근거를 재현할 수 없어 409로 다시 확인을 요청한다([평가 기록](../../.agents/workflow/JS/2026-12-03-knowledge-retrieval/README.md)). 발췌와 해시는 기존 스냅샷 파일에서 가져온다. ready 스냅샷의 `analysis`(큰 jsonb)는 스냅샷 id를 키로 `repositories.ANALYSES`(프로세스당 최근 8개, 스레드 안전)에 두고, `source_api.code_snapshot`은 캐시가 있으면 `analysis`를 뺀 열만 조회해 붙이며 `worker.code_snapshot`은 조회하지 않는다. ready 행은 `studio_code_snapshot_guard` 트리거가 UPDATE·DELETE를 거부하고 `analysis`는 ready 전환과 함께만 쓰이므로 무효화 경로가 없고, ready가 아닌 행은 캐시하지 않는다. 호출자마다 깊은 복사본을 받는다. 요청과 무관한 계산은 프로세스 안에서 한 번만 한다. 비밀 정규식에 걸리는 발췌 위치는 스냅샷 id·파일 digest·크기를 키로 `repositories.SECRET_EXCERPTS`에, 하이브리드의 경로 인접 목록·모듈 지도는 스냅샷 id를 키로 `source_knowledge.DERIVED`에 캐시한다(저장된 그래프는 INSERT 전용이라 바뀌지 않으며, 둘 다 작은 상한의 메모리 캐시이고 저장 스키마는 바꾸지 않는다). 그래프 관계는 정적 분석 결과다.

코드 그래프 화면은 `GET .../knowledge/graph`(`source_api.knowledge_graph`)로 저장된 그래프를 읽고 `source_knowledge.file_graph`로 파일 단위 집계(연결 많은 파일 200개)를 만든다. 모델·임베딩을 호출하지 않고 저장 스키마도 바꾸지 않는다. 테스트는 `test_source_knowledge.py`의 집계 단위 테스트와 소유자 404 테스트(지식 테이블이 없으면 테스트 안에서만 만들고 지운다).

지식 인덱스는 코드 분석에 추가되는 결과다. 인덱스 생성에 실패해도 기존 분석과 키워드 기획을 사용할 수 있다. 이력 수집이 실패하면 코드 자료만 색인하며 분석 상세가 이력 누락을 표시한다. 같은 분석 버전의 최근 스냅샷을 재사용한다. 지식 인덱스만 실패한 최신 스냅샷을 재시도하면 같은 커밋에 새 분석 스냅샷을 만든다. 이 인덱스는 DB 데이터 이전 프로그램의 전송 대상에 포함되지 않는다.

## Studio vs 단독 LLM 비교 평가 하네스

- `scripts/compare_baseline.py`: `plan`(호출·예약비 추정, 네트워크 없음), `baseline`(OpenRouter 단독 LLM 기준선, 실제 호출·비용 발생), `score`(Studio 저장 결과와 기준선을 `app/schema.py`의 `validate_snapshot`/`changes`로 동일 채점), `blind-sheet`(A/B/C 섞은 사람 평가 시트; 원 아이디어·수정 전·수정 후·edge·예외·검수 조건 표시, 2026-12-08 수정됨. `--sheet-dir`에는 `blind-sheet.md`만, 매핑·Studio 검토 시트는 필수 `--private-dir`에 쓰며 두 디렉토리가 겹치면 거부). 모델 ID는 `--model label=id`로만 받고 `--max-cost-usd`, `--confirm-live`, `OPENROUTER_API_KEY`가 없으면 호출하지 않는다.
- 조건·지표·합격 기준·한계는 [comparison-evaluation-plan.md](../docs/comparison-evaluation-plan.md). 산출물은 `docs/comparison-evaluation/`(Git 제외).
- 유료 호출 스크립트(`make_llm_doc.py`·`make_studio_doc.py`·`citation_recall.py`)는 호출 또는 문서 1건 전에 `scripts/or_budget.py`로 OpenRouter 누적 usage(`GET /api/v1/key`)를 읽어 `OR_USAGE_CAP` 이상이면 `budget_exhausted`로 기록하고 멈춘다.
- 테스트는 mock만 사용하며 DB가 필요 없다. `PRJ/backend/`에서 `uv run pytest ../scripts/tests -q`. 실제 호출 결과로 이 하네스를 검증했다고 쓰지 않는다.

## 저장소 지식 검색 평가

- `scripts/knowledge_retrieval/`: `golden.json`(고정 커밋 저장소 4개: studio·jpetstore는 version 1 28케이스, realworld·mall-tiny는 version 2 24케이스(AI 초안, JS 검수 필요), 한국어 요청과 정답 파일, `needs_graph` 표시. 요약은 `version:N`으로도 나뉜다), `evaluate.py`(`--golden PATH`로 다른 골든 파일 지정, 지표에 근거 묶음 전체 `recall@bundle`·`ndcg@10` 추가, 전략 `vector`(임베딩만)·`hybrid_tests_nograph`(제품 기본값에서 그래프 확장만 제거)·설정 실험 `tune_kw*_gw*_d*`(`TUNING`), 짝지은 부트스트랩 `comparisons` 보고), `tune_report.py`(설정 실험 고르기·확인 보고), `llm_file_pick.py`(파일 목록만 받은 LLM의 파일 선택과 같은 예산 비교, 유료 호출은 `--confirm-live`), `golden_v3.json`(500케이스: MES `mes-fe`·`mes-backend` 각 210, realworld·mall-tiny 각 40)과 전수 판정으로 정답을 고친 `golden_v3_reviewed.json`(476케이스, 케이스마다 `review`). 규칙은 `docs/retrieval-golden-v3-preregistration.md`, 결과는 `docs/retrieval-golden-v3-results-2026-12-07.md`·`docs/retrieval-tuning-llm-compare-results-2026-12-07.md`, 평가 전용 pgvector `compose.yaml`(프로젝트 `studio-knowledge-eval`, 127.0.0.1:54341, tmpfs). `citation_recall.py`는 보조 지표(기획서 인용 recall: 초안 `implementation.tasks[].existing_targets`에 든 정답 비율, MES 무작위 30개 × 2회, 유료)를 격리 Studio API로 잰다([사전 등록 보충](../docs/retrieval-golden-v3-citation-recall-preregistration.md)).
- 2026-12-08: `evaluate.py`는 근거 묶음 precision(`precision@bundle`, 파일 기준)과 묶음 파일 수 평균을 요약에 더하고, 점수마다 묶음 전체 파일 순서(`bundle`), 케이스마다 전략별 마지막 융합의 검색기 순위 전체(`retrievers`: keyword·vector·graph·llm_pick·llm_pick_neighbors)를 저장한다(16개 전략 결과 약 220MB). 융합 규칙 후보 `fuse_*`(`FUSION`: LLM 선택 상한·순위 감쇠·`hybrid_tests` 자리 보장·분석 경로 밖 감점·선택 1-hop 이웃)는 호출 동안만 융합 함수를 바꿔 끼우며 제품 코드는 그대로다. `tune_report.py`는 precision 비교(`check_precision`)와 후보별 MES 평균(`mes_means`)을, `miss_report.py`는 놓친 정답 파일의 원인 분류를 낸다. 규칙은 `docs/retrieval-miss-fusion-preregistration.md`, 결과는 `docs/retrieval-miss-fusion-results-2026-12-08.md`.
- 2026-12-08: `content_rerank.py`는 `llm_vote_w2` 마지막 융합 상위 30개 후보의 파일 골격(주석 첫 줄·import 일부·선언 줄, 파일당 1,200자)을 `gpt-6-luna`에 보여 listwise 재정렬을 받아 케이스별로 저장한다(유료, `--confirm-live`, 재시도 없음, 저장 결과 재사용). `evaluate.py` `rerank_*`(`RERANK`, `KNOWLEDGE_EVAL_RERANKS`)는 그 순서로 마지막 융합을 바꿔 끼운다. 제품 반영 뒤 후보·골격·프롬프트·파싱은 `repositories`의 제품 함수이고, `rerank_fill`·`rerank_fill_repeat`는 저장 응답(`export`의 `text`·`prompt_chars`)을 제품 `planning_rerank`에 넣어 재현한다(프롬프트 길이·후보가 다르면 오류). 규칙은 `docs/retrieval-content-rerank-preregistration.md`, 결과는 `docs/retrieval-content-rerank-results-2026-12-08.md`.
- 2026-12-08: `evaluate.py` `rerank_fill40`은 `rerank_fill`과 같은 제품 경로에서 호출 동안만 `repositories.RERANK_CANDIDATES`를 40으로 바꾼다(`content_rerank.py rerank --n 40`, `export --content40`). 확인용 MES +0.42%p(−0.74 ~ +1.65)로 반영 조건 미충족, 제품 기본값은 30이다. 규칙은 `docs/retrieval-rerank-top40-preregistration.md`, 결과는 `docs/retrieval-rerank-top40-results-2026-12-08.md`.
- 2026-12-08: `evaluate.py` `rerank_twice_*`(`rrf`·`mean`·`union`)는 `rerank_fill`의 제품 경로 순서를 같은 후보·프롬프트의 두 번째 저장 응답(`content_rerank.py rerank --split pick`, `export --second DIR...`)과 `merge_rankings`로 합친다. 제품 코드는 그대로다. 확인용 MES +0.43%p(0.0 ~ +1.11), 고르기용 변화 0으로 반영 조건 미충족. 규칙은 `docs/retrieval-rerank-twice-preregistration.md`, 결과는 `docs/retrieval-rerank-twice-results-2026-12-08.md`.
- `evaluate.py`는 `repositories.process_analysis`로 실제 분석·Graphify·임베딩을 거친 뒤 `planning_context`(`keyword`, `keyword_graph`, 하이브리드를 켠 `hybrid_tests`와 그 fallback은 knowledge-v4 스냅샷)와 `source_knowledge.search`(`vector_graph`, v4 스냅샷은 `vector_graph_v4`)를 그대로 호출해 recall@5/@10·MRR을 케이스별·전체·needs_graph·저장소별로 출력한다. 규칙 파일을 뺀 순위(`:no_rules`)도 함께 계산한다. 전략은 `STRATEGIES`에 함수를 등록해 추가한다.
- libpq가 해석한 접속 대상(쿼리의 host/hostaddr/service 재정의 포함)과 실제 연결의 host·port·DB가 루프백 `studio_knowledge_eval`이 아니면 중단하고, `PGHOST` 등 대상 환경변수를 지우며 서비스 `.env`를 읽지 않는다. 재사용한 인덱스의 임베딩 모델·Graphify 버전이 실행 옵션과 다르면 중단하고, 보고서 `repos`에 인덱스 저장 모델을 남긴다. 대상 저장소는 `--repos-root`의 scratch에 클론한다. Graphify 실행 파일(`graphify-requirements.txt`로 만든 별도 환경)과 Ollama `embeddinggemma`가 필요하다. 사용법은 `evaluate.py` 상단, 기준선은 [작업 기록](../../.agents/workflow/JS/2026-12-03-knowledge-retrieval/README.md).
- `api_spec_pack_eval.py`는 `--cases`의 고정 기획(기본 `api_spec_cases_realworld.json`, 저장소·커밋을 파일에 고정. `api_spec_cases.json`은 확인 가능한 경로가 없는 jpetstore 기록)으로 근거 묶음 없음/있음 두 조건의 API 명세를 실제 모델로 만들고 제품 형식·근거 검증과 경로 확인기를 거쳐 route 검증 통과율과 기대 경로 재현을 비교한다. 유료 호출이며 호출 수(케이스 × 2 × `--repeats`)를 먼저 출력한다. 모델을 부르기 전에 제품 경로 확인기로 스냅샷의 경로를 추출해, 기대 경로 중 확인할 수 없는 것이 있으면 중단한다(화면 이름을 반환하는 컨트롤러는 API 경로로 추출되지 않는다). `--dry-run`은 기본 근거와 묶음만 만들고 모델을 호출하지 않는다. 기대 경로와 모델 경로는 제품 `normalize_path`로 비교한다(경로 변수 이름 무시). 기본 근거·묶음 모두 제품처럼 DB 연결 없이 임베딩한 뒤 조회하고, 재사용한 인덱스는 `evaluate.index_options`로 임베딩 모델·Graphify 버전을 확인해 보고서 `repo.index_embedding_model`에 남긴다. `--llm-env`에서는 공급자·모델·키 항목만 읽고 출력하지 않는다. 기록은 [PR3 기록](../../.agents/workflow/JS/2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md).
- `retrieval_significance.py`: 저장된 `evaluate.py` 결과(`--result`, 케이스별 `bundle`)로 ranx recall@10·nDCG@10·MRR@10·묶음 전체 recall과 전략 간 쌍체 Fisher randomization 검정(Bonferroni 보정 p 병기)을 낸다. 모델·DB·네트워크 없음. `uv run --frozen --with ranx python ../scripts/knowledge_retrieval/retrieval_significance.py --result RESULT.json --strategies A,B --label v3 --out-dir OUT`(의존성 파일은 바꾸지 않는다).
- 지표 테스트는 DB 없이 `PRJ/backend`에서 `uv run pytest ../scripts/tests -q`.
- `scripts/downstream_eval/make_llm_doc.py`: 하위 코딩 평가의 단독 LLM 문서(B군)를 `llm_doc_template.md`로 만들어 OpenRouter(`compare_baseline.post_openrouter`, `openai/gpt-6-luna`)를 한 번 호출하고 응답 usage의 cost를 기록한다. 과제 id·고정 커밋 저장소·같은 과제의 A군 문서(`--studio-doc`)·출력 경로를 받는다. 길이 상한은 A군 문서 길이(코드 근거 인용 줄 제외)이고 고정 헤딩이 A군과 다르면 호출하지 않는다. `--dry-run`은 프롬프트만 출력하며 `--confirm-live`·`OPENROUTER_API_KEY`·`OR_USAGE_CAP`이 없으면 호출하지 않는다. 길이 상한을 넘으면 잘라내지 않고 실패로 기록한다.
- `scripts/downstream_eval/make_studio_doc.py`: A군 문서를 격리 Studio API(`AUTH_MODE=mock`, `AI_MODE=live`, OpenRouter `openai/gpt-6-luna`)로 만든다. `--flow conversation`은 원본 UI 준비·게시·업무 대화·상세 기획 흐름, `--flow generate`는 `AI_MODE=mock` 스택에서 `--register-only`로 등록한 `prepare_ui=false` 소스의 직접 생성이다. 질문 자동 처리(일반 질문은 빈 답, 중요 질문은 첫 선택지)·초안 검토(확인, 답 필요 항목은 첫 선택지로 반영)·승인·Markdown export 순서이며 `--confirm-live`가 없으면 health만 확인한다. 설계·판정은 [사전 등록](../docs/downstream-coding-eval-preregistration.md), 테스트는 `scripts/tests/test_downstream_eval.py`(mock).
- `scripts/paid_metrics.py`(2026-12-09): 유료 지표 A·B·C 드라이버. 격리 Studio API(`AUTH_MODE=mock`, `AI_MODE=live`, OpenAI `gpt-6-luna`)에 `register`(mock 스택에 MES `prepare_ui=false` 등록)·`setup`(분석·원본 UI 준비·게시)·`flow`(C, 업무 대화 → 상세 기획 초안 단계별 시간)·`revise`(A, 초안에 AI 수정 한 건, blocking·요청 밖 항목 손실)·`review`(B, 승인본 다섯 역할 검토 토큰·시간)·`summarize`·`ledger`. `--draft-flow generate`는 원본 UI 없이 직접 생성 초안. 실행 1건 전 `--ledger`의 추정 비용 합이 `--cap-usd` 이상이면 멈춘다(usage 토큰 × 공개 단가, 실제 청구액 아님). 상세 기획(`business.v10`)은 원본 UI 화면이 없으면 `MISSING_SOURCE`로 실패하므로 `flow`는 원본 UI 준비가 끝난 소스가 필요하다. 테스트는 `scripts/tests/test_paid_metrics.py`(mock). 기록: `.agents/workflow/JS/2026-12-09-paid-metrics/`.
- `scripts/live_revision_smoke.py`: `--base-url`(기본 `http://localhost:8010`)을 받고, 승인 전 검토 준비 → 답 필요 없는 항목 확인 → 검토 token으로 승인한 뒤 수정한다.
- `scripts/downstream_eval/run_agent.py`: 코딩 에이전트 실행·채점 하네스. `prepare`(고정 커밋 캐시, Docker 볼륨 `dse-m2-runner`에 Maven 의존성, `--network none`·`mvn -o`로 원본 기존 테스트 결과 `.research/downstream-eval/baseline-tests.json`), `run --task --arm --repeat --doc --out-root`(무작위 이름의 새 체크아웃, 격리 `CODEX_HOME`의 `codex exec` `gpt-6.2-sol`·medium·workspace-write 30분, 바뀐 파일·범위 밖 수정, 빌드·회귀, `acceptance/<task>/files` 복사 뒤 합격 테스트, 실행 기록 JSON. 기록이 있으면 건너뛰고 하네스 결함 재실행은 `--rerun-harness-fault` 1회, `--agent noop`은 채점 경로만 확인), `summarize`(군별 통과 합·판정 문구, 기록 없는 실행은 실패). 이미지 `maven:3.9-eclipse-temurin-21`(mybatis-parent enforcer가 JDK 21 이상 요구), 오프라인 실행에서 `rewrite:run`은 끈다. 테스트는 `scripts/tests/test_downstream_runner.py`(Docker·Codex 없음).
- MES 하위 코딩 평가([MES 사전 등록](../docs/downstream-coding-eval-mes-preregistration.md)): 과제 id `be-*`는 `golden_v3_reviewed.json`의 `mes-backend` 과제다. `run_agent.py`는 과제 id로 프로필을 고른다(`petstore-*` jpetstore/Maven, `be-*` StandardMES `mes_backend/mes`/Gradle). `prepare --target mes`는 임시 테스트로 온라인 `test`를 돌려 테스트 의존성까지 Docker 볼륨 `dse-gradle-mes`에 받고, `--network none`·`--offline` 재실행을 확인한 뒤 원본 기준선(테스트 없음, `.research/downstream-eval-mes/baseline-tests.json`)을 남긴다. 실행은 `eclipse-temurin:21-jdk`에서 `bash gradlew --no-daemon --offline test`(합격 테스트만은 `--tests 'com.mes.acceptance.*'`)이고, 체크아웃 밖에서 마운트한 init script가 테스트 실패를 빌드 실패로 만들지 않게 하고 테스트별 결과(`build/test-results/test/harness-results.tsv`, Gradle JUnit XML은 표시 이름을 써서 쓰지 않음)를 남긴다. 합격 테스트는 `acceptance_mes/<과제>/files`(저장소 루트 기준 경로), 회귀는 0이고 컴파일 실패가 `build_error`다. 판정의 회귀 조건은 빌드 오류 수다. 실행 기록의 `changed_file_count`(빌드 산출물 제외)와 `summarize --target mes`의 "바뀐 파일 0개 실행"으로 멈춤을 센다. 문서 생성은 `make_llm_doc.py --provider openai`(키 `OPENAI_API_KEY`, 모델 기본 `OPENAI_MODEL`, OpenRouter 예산 가드 없음, 호출 기록에 provider·model·tokens), `make_studio_doc.py --provider openai`(격리 스택 `LLM_PROVIDER=openai`, health 모델은 `EVAL_DOC_MODEL` 또는 `OPENAI_MODEL`, OpenRouter usage 조회 없음, 소스 이름 `mes-backend`·`analysis_paths` `["mes_backend"]`)다. A군이 업무 대화 흐름이면 export에 `# 업무 정책`·`# 확인 필요`·`# 검수 시나리오 (모의 검토용)`이 있어 B군 목차도 같은 세 구간을 넣는다(`OUTLINE_PLANNING`).

## 정책 기반 생성

초안 저장 이후에는 `draft_revision.py`에서 생성 이력을 읽고 `main.py`의 프로젝트 행 잠금 안에서 새 AI 요청을 검증한다. `kind=revise`만 가능하며 횟수 제한은 없다(`ai_revision.used`는 수정안 저장 이력 표시용). 진행 중 작업·기준 버전/초안 오래됨은 계속 409다. worker는 `revision.v1`(PDF가 있으면 `revision.v2`)의 수정 단계만 호출하고 구조·근거를 서버에서 검사한다.

`planning_schema.py`는 선택적 Snapshot.planning 계약, `planning.py`는 근거·연결 검사, `planning_pipeline.py`는 구간별 대화 정리·질문 대기·단계별 재개·의미 검토를 담당한다. 정책 근거 검사(`planning.validate_evidence`)는 출처 규칙을 먼저 검사한 뒤 제공되지 않은 근거 ID·원문에 없거나 공백뿐인 인용을 제거하고, 근거가 모두 빠진 확정 정책을 `unresolved`/`inference`로 낮추며 그 정책의 대체를 무효로 한다(대체된 정책은 이전 상태 유지). `call(..., check=)`로 체크포인트 저장 전에 정리해 제거한 인용문을 저장하지 않고, 제거·강등을 `partial.policy_evidence_removed`에 남긴다(job은 계속 진행). 새 업무대화의 첫 상세 생성은 `business.v10`을 고정한다. 기존 JSONB partial/snapshot을 사용하며 신규 테이블은 없다. 승인 때 구조·의미 차단을 다시 확인한다. 의미 검토는 구현 근거 묶음을 받지 않으므로 구현 계획의 근거 ID·기존 대상 심볼과 모의 ID 참조 연결은 판단하지 않도록 지시하고, 구현 계획 대상(`task`·`implementation`·`scope`)의 근거 연결 지적은 `semantic_issues`에서 뺀다(같은 항목은 `source_review.source_issues`가 기본 근거 ∪ 구현 묶음으로, 모의 참조는 `planning.planning_issues`가 검사). 시나리오의 표 참조가 모의 표 ID 대신 한 표의 `block_id`를 가리키면 `draft_structure.repair_structure`가 그 표 ID로 바꾼다. 그 직전 `worker.structural_repair`가 `planning.normalize_checkboxes`로 boolean 모의 필드의 체크 표시 문자열(`□`·`☐`·`N`·`false`·`미선택`·빈 값 → false, `■`·`☑`·`✓`·`✔`·`☒`·`V`·`Y`·`true`·`선택` → true)을 초기값·표 행·시나리오 표/기대 표·할당·`set` 단계·조건 값에서 bool로 바꾼다(첫 경험 설계·보정 재실행·수정안 모두, 2026-12-11). 그 밖의 값은 그대로 두어 `planning_issues`가 계속 지적한다. 테스트는 `tests/test_simulation_recovery.py`. [계약·검증 안내](../docs/planning-simulation.md).

## 저장소 UI 생성 컨텍스트

worker가 기획의 고정 code_snapshot_id 분석본에서 repository_ui.py로 리터럴 화면 힌트를 추출해 job.partial에 고정한다. 생성·수정·보정 컨텍스트에 전달하며 추가 모델 호출이나 신규 DB 테이블은 없다. 대상 코드는 실행하지 않고 공유 응답에 내부 힌트를 노출하지 않는다. [저장소 업무 UI 시안 계약·검증](../docs/repository-ui-wireframes.md).

저장소 UI v2는 TSX 구문과 고정 분석본 내부의 참조를 읽고 화면·요소 ID를 모델에 전달한다. worker가 선택 참조를 검증한 뒤 안전한 presentation을 화면 JSON에 고정한다. 화면 대응에는 대화 요약·답변·선택 화면도 사용한다. v1 partial은 다시 추출하지 않는다. 직접 편집은 원본 참조·표시 설정을 유지하고 공유는 참조를 제거한다. 새 DB 테이블/마이그레이션은 없다. 추출 상한·지원 값·동적 표현의 한계는 [저장소 UI 안내](../docs/repository-ui-wireframes.md#원본-구성스타일-반영-v2)를 따른다.

## PDF 첨부

`attachments.py`는 인증된 임시 업로드·메시지 연결·분석 체크포인트를 담당한다. 원본은 ATTACHMENTS_DIR, 분석은 migration 013의 studio_attachments에 둔다. 새 업무대화와 첫 상세 생성은 각각 `business.v9`과 `business.v10`을 사용한다. 상세 생성의 `planning.v2`는 문서 페이지 근거를 전달하며 이전 작업 버전을 보존한다. API 작성·승인 때 보관된 분석과 비교한다. [계약·검증](../docs/pdf-planning.md).

## MES 원본 UI 준비

`native_ui.py`는 MES 대상 판정·예약·불변 기준·카탈로그/변경 검증, `ui_build_worker.py`는 모델 worker와 독립된 단일 빌드 큐를 담당한다. migration 014가 준비 작업과 publication의 UI 기준을 저장한다. 게시·새 대화 gate(`published_snapshot`)는 게시본 모델과 현재 AI 설정을 비교하지 않으며, 대화 시작은 `code_model_consent`를 현재 `model_consent()`로, 동의 범위는 publication 값으로 고정한다. 게시·새 대화 gate와 재시도 API는 `source_api.py`, 새 작업 지침 고정은 main.py의 partial.native_ui_protocol이다. [원본 UI 계약](../docs/spec/native-ui.md)을 확인한다. 기존 고정 지침과 AI 수정 단일 호출을 유지한다.


## 저장소 공통 원본 UI 활성화

ui_activation.py는 소유자 IT API·준비/검토 상태·승인·capability를, ui_sources.py는 전체 고정 트리 수집·앱/참조 검증을, ui_setup_worker.py는 고정 모델 어댑터 초안·캐시·격리 실행 체크포인트를 담당한다. migration 015의 공통 준비는 기존 014 불변 번들과 연결한다. native.source.v1과 review.native.source.v1은 MES와 별도 버전이다. [공통 원본 UI 계약](../docs/spec/repository-native-ui.md).

신규 공통 준비의 어댑터 지침은 `ui.adapter.v2`를 enqueue에서 명시하며 DB 기본값과 기존 행의 고정 버전은 유지한다. 바닐라 앱은 소유한 가상 브라우저로 일회 초기화·원본 popstate 라우팅을 사용한다. 실행 도구 내용 해시에는 browser helper가 포함돼 이전 성공 캐시와 구분된다. 기존 v1 재개·MES 전용 경로는 변경하지 않는다.

원본 UI 준비 worker는 어댑터 작성·빌드·검증 재개 시 작업 볼륨의 `source.tar`가 없으면 같은 고정 커밋에서 원본을 다시 수집한다. 파일 목록(경로·크기·SHA-256)과 앱 목록이 저장된 체크포인트와 모두 일치해야 복구본을 사용한다.

같은 커밋·앱의 검토 대기 초안도 원본 파일 목록·앱 목록과 고정 모델·프롬프트·검사기 및 결과 해시가 일치하면 초안 코드만 이어받는다. 새 작업에서 번들을 다시 빌드하고 전체 화면을 재검증한 뒤 IT 검토를 받는다. 거절된 초안과 수정 피드백이 있는 재시도에는 이 경로를 사용하지 않는다.

준비 worker는 초안 저장 직후 동일한 준비 큐 잠금과 작업 볼륨에서 그 작업의 빌드·검증을 이어간다. 재시작은 저장된 building 체크포인트를 사용한다. 실패 로그에는 작업 ID·단계·예외 종류·OS 오류 번호만 기록한다.

신규 화면 시안은 고정 원본 카탈로그의 화면을 `reference_screen_ids`로 인용하고 독립된 블록으로 표시한다. 기존 화면 개선은 `source_screen_id`와 원본 요소 변경을 사용한다.


## 초안 검토 목록

018_draft_checklist.sql은 proposal별 답과 직전 초안 대비 변경을 저장한다. review/apply는 검토 항목에 저장한 답만 revision 파이프라인에 전달한다. checklist.v1/v2 작업은 자유형 수정 한도 집계에서 제외하며, 정책 초안은 의미 검토 후 새 후보 해시에 결과를 연결한다.

수동으로 저장한 첫 초안도 검토 답 일괄 반영 시 해당 요청 메시지를 기준으로 수정한다. 선택한 항목이 모두 PRD 가정이면 모델은 각 질문의 수정 문장만 반환한다. 서버는 질문을 대조해 원래 위치의 가정만 교체한다. 같은 카드에 미정 정책이나 PRD 가정이 함께 있으면 그 카드의 계획 확인 필요(gap) 항목도 선택한 답으로 해소된 것으로 보고 planning.gaps에서 지운다. gap만 묶인 카드는 결정 메모로 남는다. 화면·블록의 변경 내역과 확인 상태 비교에는 스키마 기본값을 적용한다.

내용 확인을 열 때 live 초안은 review/prepare에서 기획담당자가 답할 업무 결정을 정리한다(`business.v15` 첫 초안은 worker가 job 안에서 미리 정리한다. 위 '현업 검토 가능 시점 앞당기기'). 같은 결정의 원래 항목 ID들을 보존해 답 한 개를 모든 위치에 적용한다. 명시된 기준과의 충돌과 시스템 검증 오류는 기존 수정 작업을 통해 처리하며 승인 시 원본 검증을 다시 실행한다.

review/revalidate는 모든 업무 답이 확인된 차단 초안에 대해 기존 답을 유지하는 수정·검증 작업을 등록한다. 같은 실행 ID는 같은 작업을 반환하고, 진행 중에는 승인할 수 없다.

내용 확인의 화면 점검은 확정된 현업 정책과 화면 연결을 기준으로 한다. 화면별 결과는 현재 초안의 검토 토큰을 검증한 뒤 기록한다. 승인 시 같은 토큰의 IT 조치만 revision의 screen_actions에 함께 저장한다. 식별된 시안 동작의 확인 외에 업무 결정·데이터 무결성 오류는 계속 확정을 차단한다.

검토 준비 시 이미 저장된 초안도 수정 화면의 선택 입력과 저장·재조회 시나리오를 검사한다. 보완은 기존 초안을 바탕으로 새 proposal을 생성하며 확정 revision과 원본 MES 데이터를 변경하지 않는다.

검토 답 반영·재검증에서 같은 초안을 다시 의미 검토한 경우 현재 결과의 지적과 업무 충돌을 사용한다. 과거 검증 결과가 섞여 저장된 초안도 후보 내용의 해시가 일치할 때 조회·확정에 동일한 최신 결과를 사용한다. 구조·첨부·원본 연결 검사는 별도로 유지한다.

검토 답 일괄 반영(review/apply) 속도(2026-12-10): ① 반영 대기 답이 모두 카드 보기 문장 그대로(상세 입력 없는 `select`)이고 각 질문이 미결정 정책 또는 PRD 가정이면 worker가 수정 모델 호출 없이 직접 반영한다(`draft_checklist.direct_answers`: 정책은 답을 statement로 `confirmed`/`user`, 근거는 이번 반영 메시지 인용. PRD 가정은 그 자리 교체). 자유 입력·상세 기준·업무 공백·검증 보정(fixes)이 섞이거나, 직접 반영안에 새 차단 검증(누락 검수 시나리오 제외)이 생기거나, 이어지는 의미 검토가 새 차단 지적을 내면 같은 job을 기존 수정 경로로 다시 처리한다(`partial.direct_rejected`). 근거 검사·구조/모의 보정·누락 시나리오 보완은 두 경로가 같다. ② 반영 결과가 질문 항목을 새로 만들지 않으면(남은 행은 이전과 같은 지문, 새 행은 답 문장이 들어간 PRD 가정 또는 ③의 늦은 지적뿐, 대기 중인 검증 보정·모의 보정 없음) 새 초안에 검토 계획(`_business_review_v1`)을 이어 붙여 review/prepare의 모델 호출과 자동 보정 job을 건너뛴다(`draft_checklist.carry_plan`). 바뀐 화면·정책 쌍에는 표준 화면 확인 항목을 붙인다. ③ 반영 job의 `checklist_semantic`은 바뀐 정책·기능(trace로 연결된 요구사항·기능·화면·시나리오 포함)만 `review_scope`로 다시 보고(이전 지적은 계속 재확인), 바뀐 정책·기능이 없고 답이 모두 PRD 가정이면 호출하지 않고 이전 지적을 유지한다. 같은 초안 계열의 반영 횟수(`review_answers._apply_rounds`)가 2회를 넘으면(3회째부터, `planning_pipeline.REPEAT_APPLY_LIMIT`) 이전에 없던 차단 지적·업무 충돌은 `확정 후 IT 확인: ` 접두 경고로 낮춘다(같은 대상의 기존 차단 지적은 유지). 이 경고는 보기 없는 확인 카드로만 표시되어 다시 반영할 필요가 없다. 구조·근거 검사의 차단은 낮추지 않는다. 테스트는 `tests/test_draft_checklist.py`.

반영 없이 확정(2026-12-10): 승인(`main.py:decide`)은 저장한 답을 반영 job 없이 받는다. `main.approval_plan`이 `draft_checklist.approval`(worker의 `direct_answers`와 같은 `_writable`/`_write` 순수 함수)로 보기 선택 답을 본문에 바로 쓰고, 그대로 쓸 수 없는 답(자유 입력·상세 입력·업무 공백·구조 질문)은 본문을 바꾸지 않고 snapshot `decision_notes`(`{kind: "answer", question, answer}`)로 붙인다. 정책 근거는 승인 때 남기는 사용자 메시지(`checklist_evidence.APPROVE_PREFIX`)다. 쓴 답이 새 차단 검증을 만들면 아무 답도 쓰지 않고 모두 메모로 남긴다. `_write`가 확정한 정책에 요구사항·기능 trace가 없으면 같은 카드의 다른 정책, 없으면 확정된 사용자 정책, 없으면 첫 연결 trace의 존재하는 요구사항·기능·화면 ID를 빌려 trace를 만들어(`_link`, 2026-12-11) 이 차단이 생기지 않게 한다. 초안 job의 의미 검토 지적(`saved_semantic_issues`, `SEMANTIC_REDO` 제외)은 확정을 막지 않으며, 답하지 않았거나 늦은 지적이면 `{kind: "check"}` 메모로 IT에 넘긴다. 구조·근거·첨부 검사(쓴 본문으로 다시 실행), 직접 편집 초안의 `planning-semantic`, 화면 보정 대기, 답하지 않은 다른 항목(보류 포함)은 계속 확정을 막는다. 쓰거나 메모로 남길 답이 있으면 `review_token`이 일치해야 한다. 프로젝트 상세의 `proposal.approval_preview`(`ready`, `written`, `notes`)는 같은 계산이다(검토 준비·job 진행 중에는 null). 메모는 확정본 Markdown(`main.markdown`)·JSON, `handoff.business_plan`(PDF·개발 인계 Markdown)의 `현업 결정 메모`, 공유 snapshot, `spec_workflow.prepare`의 `현업 결정 메모` IT 조치 항목으로 전달된다.

spec_workflow는 같은 revision의 다섯 역할이 완료되면 명세 초안과 조치를 저장한다. generation으로 동시 변경을 검사하고, 발행한 버전만 handoff.document에서 내보낸다.
명세 발행은 개발 전 설계 검토를 기준으로 한다. runtime 조치는 명세 반영까지 완료하면 실행 검수를 개발 후로 넘긴다. 발행(`spec_workflow.decide`의 publish)은 업무 기준 변경 요청(`change_request`)이 남으면 409다. 남은 현업 질문(`handoff.result`의 questions)은 막지 않고, 최종 명세에 `PUBLISH_QUESTIONS` 절로 각 질문과 추천안 `PUBLISH_ANSWER`(초안 기준 유지, 개발 중 IT 확인)를 남긴다. 발행 뒤 상태의 questions는 비운다(2026-12-11 JS 결정). 반영·검증이 남은 IT 조치는 막지 않고, 발행 트랜잭션에서 현재 문장·검수 기준을 그대로 두고 `applied=True`, `verified=not runtime`, 근거 `PUBLISH_EVIDENCE`(runtime은 빈 값)로 바꿔 items를 저장한 뒤 최종 명세를 만든다(모델 호출 없음, 2026-12-11 JS 결정). 공유 API와 작성자 API가 같은 함수를 쓴다. 테스트는 `tests/test_spec_execution.py`. 발행 후 실행 결과는 `studio_spec_executions`에 별도 저장하며 `execution_generation`으로 동시 변경을 검사한다. 발행 문서와 원래 조치는 수정하지 않는다.

신규 IT 검토는 migration 021의 auto_spec을 보고 worker가 개발자 초안을 한 번 생성한다. 다섯 역할에 같은 초안을 전달하고 다섯 결과를 근거와 대조한 후 명세 반영·개발자 확인·실행 검증을 구분한다.

초안 생성·재검증에서 draft_structure가 고정된 카탈로그와 제목·요소가 일치하는 원본 화면을 연결한다. 모의 검수는 확정 규칙과 연결된 입력을 기준으로 구성하고 미지원 시나리오는 사유를 유지한다.
수정 응답이 기존 항목의 ID를 없애고 그 ID의 참조를 남기면 전체 산출물 누락과 같이 한 번 보정을 요청한다. 반복 실패 시 원래 초안을 보존하며, 참조까지 함께 정리한 항목 삭제는 허용한다.

게시 업무 대화 시작(`start_mode=conversation`)은 `POST /api/projects`에서 잠금 없는 검사(소유권·배정·게시 스냅샷 일치·분기·첨부 소유)만 하고 `studio_project_starts`(migration 024)에 요청을 넣어 202 `{id,status,project_id,error}`를 반환한다. 임베딩·LLM 선택·재정렬은 하지 않는다. 같은 ID의 프로젝트가 있으면 기존 비교 규칙대로 201 또는 409, 같은 ID의 시작 행이 있으면 payload가 같을 때 그 상태(실패 행은 다시 queued), 다르면 409, 다른 사용자면 404다. 직접 생성은 시작 행이 있는 ID를 409로 거부한다. `GET /api/projects/starts/{id}`는 소유자에게만 상태를 반환한다(그 외 404). worker 프로세스마다 띄우는 별도 스레드(`worker.py:_start_loop`가 `START_POLL_SECONDS`(0.25초)마다 `_process_starts` 실행, 기획 작업 루프와 독립)는 `queued`·`running` 행을 `pg_try_advisory_lock(hashtextextended(id,5))` 세션 잠금으로 하나씩 잡아(재시작으로 `running`에 남은 행도 다시 처리) `start_basis`(임베딩→LLM 선택→재정렬, 직접 생성과 같은 조건)를 트랜잭션 밖에서 실행한다. 이어 `lock_timeout 3s` 트랜잭션에서 `insert_project`로 프로젝트·revision 0·첫 discuss job을 만들고 시작 행을 `completed`로 함께 바꾼다. `LockNotAvailable`은 `queued`로 되돌려 다음 루프에서 재시도하고, `HTTPException`은 그 문구로, 그 외 예외는 고정 문구(`START_FAILED`, 로그에는 예외 종류만)로 `failed`가 된다. 모델 호출은 at-least-once다. 직접 생성(`start_mode=generate`)은 기존처럼 요청 안에서 처리하며 잠금 3초 초과 시 503이다.

내용 확인 질문을 준비하는 모델 요청이나 결과 검증이 실패하면 저장된 미결정 정책과 업무 확인 사항으로 목록을 구성한다. 기술 차단 조건은 검증에 남기고 기존 방식으로 답변을 저장한다.
이 대체 목록에서도 코드 발췌·코드 근거·자료형 같은 기술 확인을 현업의 업무 결정으로 묻지 않는다. 원래 정책·미확인 기록과 기술 차단 조건은 보존한다.
시안의 표시를 실제 저장·연동 구현의 근거로 삼지 않는다는 안내는 결정 카드에서 제외한다. 이미 저장된 카드도 원래 경고가 이 안내뿐이면 조회와 확정에서 제외하고, 실제 업무 기준이나 차단 오류는 검토에 남긴다.

내용 확인의 목록 생성은 모델 실행 전에 DB 연결을 반납한다. 저장할 때 최신 초안·프로젝트 버전·업무 접근권을 확인한다. 업무 연결이 잠겨 자동 보완을 시작할 수 없어도 준비한 검토 목록은 표시한다.
목록 모델 응답이 재요청 뒤에도 범위 밖·중복 index나 잘못된 수정 위치(rule/field 범위 밖, 같은 문장 중복 수정)를 담으면 전체를 대체 목록으로 바꾸지 않고 그 부분만 버린다(`business_review.build`, 로그 `business_review_plan_trimmed`에 개수만). 어떤 질문에도 남지 않은 행은 기존처럼 처리한다(live 차단 행은 검증 보정 fix). 검토 준비가 시작한 자동 보완 job(`partial.business_correction`, 재검증 아님)이 변경 없는 결과를 내면 실패 대신 초안·답·검토 계획을 그대로 두고 job을 `waiting_review`로 끝낸다(로그 `business_correction_unchanged`). 사용자가 요청한 수정의 "변경된 내용이 없습니다" 오류는 유지한다.
연결 예산(2026-12-11): 원본 UI 런타임(`ui_runtime.ui_runtime`)은 `project_runtime`·게시 미리보기 호출자의 연결을 넘겨받아 중첩 `connect()`를 열지 않는다. 역할 검토 완료 후 명세 보완 모델 호출(`developer_spec.amendments(report, findings)`)은 트랜잭션 밖에서 하고, 결과 저장·상태·`spec_workflow.prepare`는 새 짧은 트랜잭션에서 `spec_resolutions IS NULL`을 다시 확인한 뒤 처리한다.

미결정 정책과 초안 가정은 같은 대상·조건·단계의 결정이면 같은 카드에 연결한다. `decision_cards.py`는 날짜 입력 기준과 표시 범위의 선택지를 정의하며 모델 대체 경로에서도 사용한다. 기존 검토 답 저장 API의 `select`는 카드에 속한 선택과 필요한 상세 기준을 검사해 업무 기준 문장으로 저장한다. `defer`는 필수 결정에 보류를 저장한다. 일괄 반영에는 반영 대기 상태만 포함한다.

중복이 확인된 이전 검토 목록은 진행 중인 작업이 끝난 뒤 새 버전으로 한 번 전환한다. 기존 목록의 답 상태를 초기화하고 이전 답은 이미 실행한 작업의 근거 복원에만 보관한다. 초안에 반영된 정책, 화면 확인 결과, 확정 revision은 그대로 둔다.

한 날짜 필드에 새 등록의 필수 여부와 허용 범위, 기존 계획의 빈 날짜 처리까지 묶여 있으면 등록 기준과 기존 계획의 결정 카드를 나눈다. 기존 계획 카드는 빈 값에 대한 원래 초안 가정에만 답을 연결한다. 어느 카드에 먼저 답하더라도 다른 카드의 결정은 반영하지 않는다.

초안 재검증은 해당 초안의 작업 계보에서 실제 저장된 검토 답을 찾아 잘못 연결된 정책 인용을 복구한다. 다른 차단 사항은 일반 의미 검증을 수행한다.

업무 결정으로 분류한 의미 검토 충돌은 추가 질문(`validation_question`)으로 표시하고 답을 모두 저장한 뒤 일괄 반영한다. 기능에 검수 시나리오가 빠졌으면 검토 질문 대신 초안 보완 단계에서 기존 확정 기준과 연결된 검수 절차를 작성한다. 이때 실제 업무 화면에서 확인할 시나리오만 추가하고 기존 모의 실행 정의를 유지한다. 보완 작업이 끝나도 같은 기능의 절차가 없다면 `validation.repair_exhausted`로 상태를 전달한다.
시안에서 실행할 수 없는 검수는 실제 화면에서 할 절차와 기대 결과로 작성한다. 그 절차가 충분하면 모의 검수 단계가 없다는 이유로 차단하지 않는다. 현업 검증 안내는 이런 확인 절차의 보완과 개발 인계 근거의 문제를 구분한다.
생산계획 등록에서 필수 입력과 생산계획일 이상 기준이 확정됐으면 재검증에서 기존 날짜 사례의 실제 화면 저장 절차를 보완한다. 보완한 사례에 모의 실행 단계가 없다는 기존 검증 지적만 해소하며, 다른 차단 항목은 기존 검증 경로에서 처리한다.

그리드 변경 시안의 모의 표가 초안 표 대신 원본 화면 ID를 가리킬 때는 표와 필드의 열 이름·순서가 일치하고 대상이 하나일 때만 연결을 복구한다. 구조 복구 후 차단이 남으면 원래 요청과 남은 검증 지적을 수정 단계에 전달한다.
정책 ID뿐 아니라 PRD 가정·업무 공백에 저장한 답도 같은 실행 메시지와 대조해 수정 및 의미 검토 입력에 전달한다. 같은 대상의 서로 다른 질문은 별도로 보존하고 같은 질문은 최신 답을 사용한다.

개발 인계 상태는 화면 표시용 항목 이름을 포함한다. 기획서의 화면용 미리보기는 요구사항·기능 제목의 식별자 접두어를 생략한다.

확정 기획서 PDF 양식은 `handoff.py`에서 렌더링한다. 요구사항 표와 업무 단계·분기, 화면 구성 요소는 요청한 확정 버전에서 읽는다. [다운로드 계약](../docs/spec/README.md#확정본-it상세검토와-파일-제공)을 참조한다.

API는 확정 버전과 접근 권한을 확인하고 DB 연결을 닫은 뒤, 해당 흐름도와 전후 화면을 격리된 브라우저에서 렌더링해 PDF에 포함한다. 생성한 그림의 임시 작업 파일은 응답 처리 후 제거한다.

원본 UI 지침 `native.source.v2`의 신규 기획 작업은 `022_native_ui_queue.sql`의 `queued_v3`/`running_v3`로 분리한다. 질문 재개·취소·목록·검토 상태도 동일하게 처리하고 공개 API 상태는 기존 값으로 변환한다. 초안 자동 보정에서 재생성하는 모의 검수에는 이전 시나리오·표·연결과 검증 사유를 함께 전달한다. 코드 근거·검증 차단 조건을 완화하지 않는다.
기능 담당자는 PRD에 등록된 단일 역할 또는 쉼표로 구분한 등록 역할의 조합이다. 빈 항목이나 등록되지 않은 역할이 하나라도 있으면 기존처럼 차단한다.
검토 답변 반영에서 기존 정책 ID가 빠지면 누락 ID를 전달해 전체 수정안을 한 번 더 요청한다. 재요청도 누락이면 실패로 남기고 기존 정책 보존 검증을 우회하지 않는다.

업무 대화의 준비 상태 응답이 형식 검증에 실패하면 worker는 오류 위치와 유형을 사용량 기록에 남기고 같은 업무 근거와 지침으로 한 번 보정한다. 두 번째 응답도 실패하면 대화 요약과 메시지를 저장하지 않는다.

초안 재검증 작업은 checklist.revalidate.v1(첨부 자료 포함 시 v2)을 지원하고 worker가 현재 설정으로 처리한다. 읽기 전용 그리드 모의 표에 필드 정의가 모두 빠졌으면 연결된 표 열과 문자열 예시 행·검수 데이터를 대조해 표시용 필드를 복구한다. 대체된 모의 표 정책은 명시적으로 대체한 확정 정책이 하나일 때만 다시 연결한다.

생산계획의 비고 표시명을 일괄 변경할 때 준비 단계는 `production_plan_remark_label`을 네 원본 화면의 다섯 라벨 변경으로 펼친다. 대상 근거가 빠지면 부분 변경을 완료로 처리하지 않는다. [원본 화면 계약](../docs/spec/native-ui.md#생산계획의-비고-표시명)

게시 업무에서 대화를 시작할 때(`native_ui.published_ready`)는 최신 준비 작업·어댑터 버전·재게시 여부를 확인하지 않는다. 게시본의 준비 번들이 이 환경 볼륨에 있으면 그것을, 없으면 같은 snapshot의 다른 ready 번들을, 그것도 없으면 원본 UI 없이 시작한다. 업무 홈의 선택 가능 여부는 게시 여부만 본다(`BusinessHome.sourceAvailable`). 2026-12-09 JS 결정: 어댑터 변경·번들 재빌드·볼륨 차이로 팀원이 업무를 선택하지 못하는 일을 막는다.

후속 AI 수정은 화면에서 확인할 항목과 요청 원문을 같은 호출에서 받는다. 서버는 대상 화면의 표·입력란·문구·이동 연결을 대조한다. 고정 원본에서 확인한 생산계획 표의 연결과 머리글, 명확한 입력란·화면 이동 연결을 보완한다. 남은 누락은 수정안의 표시용 정보이며 기존 승인 판정과 분리한다.
