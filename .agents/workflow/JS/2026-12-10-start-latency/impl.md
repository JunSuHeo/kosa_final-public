# 업무 대화 시작 지연 단축 구현 (2026-12-10, JS)

브랜치 `js/start-latency-2026-12-10` (worktree `kosa_final-public-startlat`). 커밋·push·서비스 재시작·실제 모델 호출 없음.

## 목표·완료 조건

- 재정렬 뒤 근거 2회차 계산(실측 약 1.9초)이 DB 조회·임베딩·벡터 검색을 반복하지 않는다. 같은 입력·같은 rerank 결과면 source_context가 같다.
- 시작 폴링 간격 단축: worker `_start_loop`, 프런트 `BusinessHome.tsx` start 폴링만.
- 격리 Compose mock 테스트 통과(기존 실패는 HEAD에서도 실패하는지 구분).

## 1) 재정렬 뒤 2회차 계산 제거

근거(코드 판단): 기존 `repositories.reranked`는 캐시 없는 후보면 모델 호출 뒤 `compute(rerank)`를 다시 실행했다. 게시 업무 대화 시작(`main.start_basis.basis`)의 compute는 매번
`connect()` → `published_snapshot`(원격 Supabase에서 큰 `analysis` JSON 포함 스냅샷 조회) → `planning_context`(manifest 전체 16줄 청크 분할·키워드 점수, `studio_source_knowledge` 조회, `vector_paths` pgvector 조회, RRF·그래프 확장) 를 수행한다. 미리보기(`source_api.preview`)는 여기에 `ready_snapshot`의 `native_ui.require_ready`가 더해진다.
재정렬 결과가 바꾸는 것은 `hybrid_evidence`의 최종 경로 순서(→ 근거 정렬·예산 채우기)뿐이고, retrieval(항상 hybrid)·modules·나머지 context 필드는 같다. 따라서 2회차의 원격 DB 왕복과 큰 JSON 전송·역직렬화, 청크 분할이 낭비였다.

변경:
- `hybrid_evidence`: 재정렬 반영 이후 단계(순서 적용 → 청크 정렬 → `take_evidence`)를 내부 함수 `finish(ranking)`로 묶고, rerank 콜백에 세 번째 인자로 넘긴다(`rerank(snapshot, candidates, finish)`). 순서와 무관한 규칙 파일 몫·lines_before 계산은 1회만.
- `reranked`: 1회차에서 받은 `finish`가 있으면 모델 응답 뒤 `{**result, "evidence": finish(ranking)}`로 메모리에서만 마무리한다. `finish`를 넘기지 않는 대체 compute(테스트 stand-in)는 예전처럼 다시 계산한다.
- `cached_rerank` 람다와 `scripts/knowledge_retrieval/evaluate.py`의 rerank 콜백은 `finish=None` 인자를 받도록만 바꿨다(동작 동일).
- 모델 호출은 여전히 1회차 compute의 연결이 닫힌 뒤(트랜잭션 밖)에 한다. 직접 생성(`cached_rerank`, 409 fingerprint 비교)은 compute를 한 번만 하므로 동작 변화 없음. 미리보기는 같은 `reranked`를 쓰므로 같은 결과를 더 빨리 낸다(2회차의 소유권·native_ui 재확인은 사라지지만 생성 시 잠금 트랜잭션에서 다시 검사).
- 로그 `planning_content_rerank applied=`는 `finish` 안으로 옮겨 기존처럼 1회차 False, 재정렬 반영 시 True가 남는다.

예상 절감: 실측 2회차 planning_context 약 1.9초 전부(원격 DB 왕복·스냅샷 전송이 대부분, 메모리 마무리는 정렬·예산 채우기뿐으로 수십 ms 이하 추정, 미측정).

## 2) 폴링 간격

- worker `START_POLL_SECONDS = 0.25`(기존 1초): 빈 라운드 비용은 풀 연결에서 `studio_project_starts` 상태 SELECT 1회(LIMIT 20). worker 프로세스당 초당 4회로 원격 DB에 부담이 작고, 평균 대기 0.5→0.125초(최대 1→0.25초).
- 프런트 500ms(기존 1300ms): 시작 대기 중(약 10~20초)에만 소유자 상태 GET 1건(조회 1회)을 초당 2회. 평균 0.65→0.25초(최대 1.3→0.5초). 다른 job·검토 폴링은 그대로.
- 합계 예상: 평균 약 0.8초, 최악 약 1.55초 단축.

## 검증 (mock, 격리 Compose `planning-studio-startlat-test`, 서비스 DB 미사용)

- 새 테스트 `tests/test_source_knowledge.py::test_reranked_finishes_in_memory_without_a_second_basis`: live·재정렬 설정에서 실제 `planning_context`로 `reranked` 실행 → 모델 1회, compute 1회, vector_paths 1회. 결과가 캐시 순위로 한 번 더 전체 계산한 결과와 같고 재정렬 없는 결과와는 다름. 두 번째 `reranked`는 캐시로 모델 호출 없음.
- `docker compose --profile test run --build --rm test uv run --frozen pytest -q tests/test_source_knowledge.py tests/test_business_planning.py`: 55 passed, 4 skipped.
- 전체 `... pytest -q`: 794 passed, 5 skipped, 4 failed. 실패 4건(`test_attachments.py::test_pdf_revision_is_single_call_preserves_documents_and_enforces_one_use`, `test_native_ui.py`의 3건)은 HEAD(`c70cb06`)를 git archive로 꺼내 별도 Compose 프로젝트(`planning-studio-startlat-head`)에서 돌려도 같은 4건이 실패 → 기존 실패, 이번 변경과 무관.
- `PRJ/backend`에서 `uv run --frozen pytest ../scripts/tests -q`: 143 passed, 1 skipped (evaluate.py 콜백 인자 수정 전에는 `test_rerank_strategies_reorder_only_the_last_fusion` 1건 TypeError로 실패했고 수정 후 통과).
- 프런트: `npm ci` 후 `npm run build`(tsc -b + vite build) 성공. Playwright는 미실행.

## 미실행·남은 일

- 실제 시간 측정(live 모델·원격 DB)은 이 작업 지시상 실제 모델 호출·서비스 재시작 금지로 미실행. 코드 인덱스 재생성도 하지 않았다(이 변경은 분석 버전·인덱스 형식을 바꾸지 않으므로 재생성 불필요).
- 측정 시 서비스 로그에서 `planning_content_rerank applied=True` 뒤 두 번째 `planning_hybrid_retrieval` 로그가 없어졌는지와 POST→화면 진입 시간을 비교하면 된다.

## 3) ready 스냅샷 analysis 프로세스 메모리 캐시 (live 측정 후속)

배경: 격리 live 측정(같은 작업 폴더의 `live-measure.md`. 현재는 원래 체크아웃에만 있음)에서 로컬 DB는 근거 계산 0.07~0.2초·저장 0.03초였고, 서비스(원격 Supabase)는 각각 1.7~1.9초·1.7~3.4초였다. 남은 지연은 원격 왕복과 약 550KB `studio_code_snapshots.analysis` 조회로 추정한다.

### 불변성 확인 (캐시 키·무효화 근거)

- `migrations/003_source_planning.sql`의 `studio_code_snapshot_guard` 트리거가 `OLD.status='ready'`인 행의 모든 UPDATE와 모든 DELETE를 예외로 거부한다. `CHECK ((status='ready') = (analysis IS NOT NULL))`이라 ready가 아니면 analysis가 없다.
- 코드의 `UPDATE studio_code_snapshots` 전체: `repositories.process_analysis`(queued/running→running, →failed, →ready+analysis: knowledge_status 포함 analysis는 ready 전환과 같은 UPDATE에서만 기록), `source_api.retry_analysis`(failed→queued만. knowledge 실패 재시도는 새 id의 `.retry-` 스냅샷을 INSERT, 버전 변경도 `schedule`로 새 행). `transfer`는 다른 DB로 INSERT만. `manage enable-source-knowledge`는 스키마 SQL만 실행. 테스트의 `session_replication_role=replica`는 studio_api_specs·projects·publications만 갱신한다. live-measure에서 격리 DB 트리거를 잠시 끈 것은 제품 경로가 아니며, 그런 수동 변경 뒤에는 API·worker 재시작이 필요하다(캐시가 프로세스 메모리라 재시작으로 비워짐).
- 결론: 키는 스냅샷 id만으로 충분하고 무효화 경로가 없다. 캐시는 행을 ready로 읽었을 때만 채운다(queued·running·failed는 캐시하지 않음).

### 변경

- `repositories.py`: `ANALYSES`(dict 삽입 순서 LRU, `MAX_ANALYSES=8`, `ANALYSIS_LOCK`), `cached_analysis(id)`, `keep_analysis(row)`. 저장과 반환 모두 `copy.deepcopy`(360파일 합성 analysis 기준 약 0.33ms. 파일 내용 문자열은 복사되지 않고 dict/list 구조만 복사).
  - 복사 이유: 제품 코드에서는 analysis를 고치는 곳을 찾지 못했지만(`snapshot_detail`은 행에서 analysis를 pop하고 새 dict를 만듦), `tests/test_business_readiness.py`의 stand-in이 `snapshot["analysis"]["files"].update(...)`로 반환값을 고친다. 공유 객체면 캐시가 오염되므로 복사본을 준다.
- `source_api.code_snapshot`: 캐시가 있으면 `SELECT id,source_id,commit_sha,analysis_version,dirty,status,NULL::jsonb AS analysis,error,created_at`(테이블 열 순서 유지)로 접근 조건(`id`+`source_id`)과 404를 그대로 확인하고 analysis를 붙인다. 없으면 기존 `SELECT *` 후 ready면 캐시. published_snapshot·ready_snapshot·publication_preview·snapshot_detail·knowledge 검색/그래프·retry가 모두 이 함수를 거친다.
- `worker.code_snapshot(project)`: 같은 캐시를 쓴다. 캐시가 있으면 DB 연결 없이 `{"id","analysis"}`를 반환한다. 이유: 프로젝트의 고정 스냅샷은 생성 조건상 ready이고, 이 함수는 job마다(구현 pack, 그리드 미리보기는 화면마다 반복) 같은 큰 analysis를 받는다. 없을 때는 `status`도 함께 읽어 ready만 캐시하고 행이 없으면 기존처럼 None.
- 메모리: 프로세스(API·worker 각각)당 최대 8개 × 스냅샷 크기(측정 대상 약 550KB jsonb, 큰 저장소 수 MB). 
- `PRJ/rules/backend.md` 근거 선택 문단에 캐시 설명 추가.

### 시작 경로에서 줄어드는 것

worker의 `process_start` 한 번에 `published_snapshot`이 두 번 불린다(`start_basis`의 근거 계산, `insert_project`의 잠금 트랜잭션). 이전에는 두 번 모두 analysis 전체를 받았다. 이제 같은 worker 프로세스에서 그 스냅샷의 첫 시작은 1회만 받고, 이후 시작은 0회다(경량 행 조회 1회는 남음).

### insert_project 원격 왕복 분석 (코드 기준, 보고만, 구조 변경 없음)

`_process_start`의 잠금 트랜잭션(`connect()` 풀 대여 후 같은 연결):

1. `SET LOCAL lock_timeout` (트랜잭션 시작 BEGIN 포함)
2. `pg_advisory_xact_lock`
3. `SELECT * FROM studio_projects` (재요청 확인)
4. insert_project → published_snapshot → accessible_source: `SELECT * FROM studio_sources` (+소유자가 아니면 배정 조회 1회)
5. `SELECT * FROM studio_source_publications`
6. native_ui.require_ready(게시본, MES·prepare_ui 소스): published_ready는 `SELECT id ... studio_ui_preparations` + 선택 행 `SELECT *`(catalog 포함, 크기 미측정). prepare_ui 경로는 latest + 준비 행 `SELECT *` 2회
7. code_snapshot: **이전 analysis 전체(약 550KB). 이제 캐시 적중 시 경량 행 1회**
8. `SELECT * FROM studio_sources` 재조회
9. native_ui.require_ready 재호출: 6과 같은 2회 왕복과 catalog 행 재전송
10. `INSERT studio_projects`
11. `INSERT studio_revisions` (source_context 근거 최대 40개·native_ui basis를 담은 jsonb 업로드)
12. add_job: `SELECT studio_jobs`(id), `draft_revision.state`, 진행 중 job 조회, pending proposal 조회, require_project_source(소스 접근 조회 1~2회), recent_messages, base_partial의 revision 0 native_ui 조회, attachments.pinned, `UPDATE ... waiting_review`, `INSERT studio_jobs`, 메시지 INSERT 등 약 10~12회
13. `UPDATE studio_project_starts ... completed`, COMMIT

합계 약 25~30회 순차 왕복이다. 원격 왕복이 50~100ms라면 왕복만 1.3~3초로, 실측 1.7~3.4초와 맞는 규모다. 캐시로 줄어드는 것은 7의 큰 전송뿐이다. 남는 것: 4·8 소스 중복 조회, 6·9 UI 준비 행(catalog) 중복 조회, add_job의 많은 소규모 조회, revision INSERT 업로드. 추가로 줄이려면 잠금 트랜잭션 안의 중복 조회(8·9) 제거나 add_job 조회 묶기가 후보지만, 이번 작업 범위 밖이라 구조는 바꾸지 않았다.

### 검증 (mock, 격리 Compose `planning-studio-startlat-test`)

- 새 테스트 `tests/test_source_planning.py::test_ready_snapshot_analysis_is_cached_per_process`: queued 스냅샷은 캐시되지 않음. ready 뒤 첫 조회는 `SELECT *`, 두 번째는 analysis를 받지 않는 경량 조회이며 결과 행·열 순서가 DB 전체 행과 같음. 반환값을 고쳐도 캐시가 바뀌지 않음. 다른 source_id는 404. worker.code_snapshot은 연결 없이 같은 값. ready 행 UPDATE는 DB가 거부함(무효화가 필요 없는 근거). 8개 상한에서 오래된 항목이 밀려남. 1 passed.
- 전체 `docker compose --profile test run --rm test uv run --frozen pytest -q`: 795 passed, 5 skipped, 4 failed. 실패 4건은 앞 절과 같은 기존 실패(HEAD에서도 실패)로 새 실패 0건.
- `PRJ/backend`에서 `uv run --frozen pytest ../scripts/tests -q`: 143 passed, 1 skipped.
- live 재측정은 하지 않음(실제 모델 호출·서비스 DB 금지). 원격 DB에서의 실제 절감은 미확인.

## 4) 리뷰 반영 (Codex 리뷰, 2026-12-10)

### [P2] 재정렬 캐시 경합

- 문제: 같은 스냅샷·요청의 미리보기 A·B가 동시에 캐시 미스로 모델을 부르면, A는 자기 응답으로 finish하지만 캐시는 B로 덮일 수 있다. 그러면 직접 생성의 `cached_rerank`가 B를 읽어 fingerprint가 달라지고 409가 난다.
- 변경(`repositories.planning_rerank`): 저장할 때 잠금 안에서 같은 키·같은 후보의 항목이 이미 있으면 덮지 않고 그 순위를 반환한다(먼저 저장한 값 유지). 후보가 다르면 예전처럼 덮는다. `reranked`는 `planning_rerank`가 반환한 값(=캐시에 있는 값)으로 finish한다.
- 지시는 "모델 호출 뒤 캐시를 다시 읽어 finish"였다. 재현 테스트로 확인해 보니 다시 읽기만으로는 막히지 않았다(나중에 응답한 쪽이 덮어쓴 뒤 자기 값을 다시 읽음). 먼저 저장한 값 유지가 필요충분이어서 중복인 재읽기 코드는 넣지 않았다. 확인: 새 경합 테스트가 수정 없음 → 실패, 재읽기만 → 실패, 먼저 저장 유지만 → 통과(격리 Compose, 아래 실행 기록).

### [P3] 실제 finish 경로의 fingerprint 일치

- `tests/test_source_knowledge.py`에 공용 준비 함수 `live_rerank_fixture`와 테스트 2개를 추가했다.
  - `test_concurrent_previews_finish_with_the_one_cached_ranking`: A의 모델 응답 대기 중에 B가 미스→호출→저장을 끝내고, A는 다른 응답을 받는다. A·B 결과와 직접 생성(`cached_rerank`) 결과·fingerprint가 모두 같아야 한다.
  - `test_preview_and_creation_fingerprints_match_through_finish`: 커뮤니티가 있는 그래프(`modules` 채워짐)에서 실제 `reranked`→`planning_context`→`hybrid_evidence`의 finish 경로로 만든 미리보기와 직접 생성의 `source_fingerprint`가 같고, 재정렬 없는 결과와는 다르다. compute 1회, 모델 1회.

### 알려진 동작 변화·부하 (코드 변경 없음)

- 미리보기의 두 번째 `ready_snapshot` 재확인이 없어졌다. 이전에는 모델 호출 뒤 두 번째 계산에서 소유권·스냅샷 ready·원본 UI 준비를 다시 확인했다. 이제 모델 호출(약 5초) 동안 권한이나 원본 UI 준비가 바뀌어도 미리보기는 근거를 반환한다. 생성 시 잠금 트랜잭션 안에서 같은 조건을 다시 검사하므로 그때 409(또는 404)가 난다.
- 시작 폴링 부하: `GET /api/projects/starts/{id}` 1회에 SELECT 약 4회(Supabase 인증 확인 포함)가 든다. 500ms 간격이면 대기 중 탭당 초당 최대 약 8회다(이전 1.3초 간격은 약 3회). 시작 대기(보통 10초 안팎) 동안에만 발생한다.

### 검증

- 실행함(사용자 지시 전): 격리 Compose `planning-studio-startlat-test`에서 `pytest -q tests/test_source_knowledge.py tests/test_business_planning.py tests/test_source_planning.py` → 65 passed, 4 skipped. 이때는 "재읽기 + 먼저 저장 유지"가 모두 들어간 상태였다. 이어서 `-k "concurrent_previews or fingerprints_match"`로 위 세 가지 변형을 돌렸고 원본으로 되돌렸다.
- **미실행**: 재읽기 코드를 뺀 최종 코드에서의 관련 테스트와 전체 backend pytest, `scripts/tests`. 전체 실행은 사용자 지시("오늘은 테스트 실행 안 함")로 도중에 중단했고, 이번에 만든 테스트 Compose(`planning-studio-startlat-test`)는 정리했다. 최종 코드는 위 "먼저 저장 유지만" 변형과 같은 동작이지만, 최종 상태로는 다시 확인하지 않았다.
