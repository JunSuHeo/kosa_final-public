# 첫 화면 목록 조회 지연 줄이기

- 담당: JS
- 날짜: 2026-12-09 (Asia/Seoul)
- 브랜치: `js/first-page-queries-2026-12-09`

## 목표·완료 조건

첫 화면 API(`/api/sources`, `/api/shared/sources/{id}/projects`, `/api/projects`)의 DB 왕복·전송량을 줄인다. 2차 요청(같은 날): 커넥션 풀(1)과 프론트 중복 호출(4)도 처리하고 한 번 호출해 측정한다.

- 인증·첫 화면 목록 조회가 요청마다 새로 접속하지 않는다.

- 업무별 프로젝트 목록을 쿼리 1개로 조회하고 제목만 읽는다. 응답 형식은 그대로 둔다.
- 업무 목록의 원본 UI 준비 상태 조회가 `catalog` 등 큰 열을 읽지 않는다.
- 목록 조회용 인덱스 migration을 추가한다.

## 확인한 사실

- 서비스(`make up`)는 원격 Supabase pooler(ap-northeast-1)에 접속한다. TCP 연결만 47~63ms 걸렸다(로컬에서 측정).
- `db.connect()`는 요청마다 새로 접속하고(풀 없음), Supabase 인증 모드에서는 `current_user`도 별도로 접속한다. 이번 범위 밖이다(남은 작업 참고).
- `shared_api.list_projects`는 프로젝트마다 `draft_candidate`·`confirmed_revision`으로 수정안·확정본 JSON 전체를 읽었다(테스트 DB 평균 29kB/17kB). 쓰는 값은 `prd.title`뿐이다.
- `native_ui.summary`는 `latest()`(`SELECT *`)로 `catalog`까지 읽었다. `ui_activation.summary`의 준비 행 조회도 `SELECT *`였지만 `artifact_exists`에는 `id`만 필요하다.
- `studio_jobs.project_id`에는 진행 중 상태용 부분 유일 인덱스만 있고, `studio_projects.source_id`에는 인덱스가 없었다.

## 변경

- `backend/app/shared_api.py`: `list_projects`를 수정안·확정본 LEFT JOIN 한 쿼리로 바꾸고 `->'prd'->>'title'`만 읽는다. 기존 `summary`에 같은 형태(`{"prd": {"title": …}}` 또는 `None`)를 넘겨 응답은 같다. `draft_candidate`·`confirmed_revision`은 상세 조회에서 계속 쓴다.
- `backend/app/native_ui.py`: `summary`가 상태 열(id·snapshot_id·버전·status·error·화면 수)만 조회한다. `latest()`는 다른 호출부가 있어 그대로 둔다.
- `backend/app/ui_activation.py`: `summary`의 준비 행 조회를 `SELECT id`로 줄였다.
- `backend/migrations/025_list_indexes.sql`: `studio_jobs(project_id, created_at DESC, id DESC)`, `studio_projects(source_id, updated_at DESC) WHERE source_id IS NOT NULL`.
- `PRJ/rules/backend.md`: migration 표에 025를 추가했다.

### 2차: 커넥션 풀·프론트 호출

- `backend/app/db.py`: `open_pool`/`close_pool`/`pooled` 추가(`psycopg_pool`, min 2·max 8, `check_connection`). `main.lifespan`에서 API 프로세스만 연다.
- `pooled()` 사용처: `auth.current_user`, `accounts.me`, `main.projects`, `source_api.list_sources`, `shared_api.list_sources`·`list_projects`. autocommit·세션 advisory lock을 쓰는 경로(worker, `api_specs`, `attachments`, `main` 시작 처리 등)는 `connect()` 그대로다.
- `backend/pyproject.toml`·`uv.lock`: `psycopg-pool>=3.2,<4`(3.3.4) 추가.
- 프론트(4): 변경 없음. 현재 코드를 빌드해 Playwright(API 모두 route 고정, CDP로 요청 출처 기록)로 로그인·새로고침을 확인하니 첫 화면 API가 각 1회였다. ux1209 로그의 `/api/sources` 2회는 그 웹 컨테이너가 오늘 12:53에 빌드된 이전 코드라서로 보인다(원인 코드는 특정하지 못함). 남은 순차 호출은 `/health` → `/api/auth/me` → 목록 3개 → `/api/shared/sources/{id}/projects` 순이다.

## 판단·대안

- 업무별 원본 UI 상태 조회를 한 번에 묶는 것(N+1 제거)은 하지 않았다. `summary`가 두 경로(`ui_activation`/`native_ui`)로 갈라지고 다른 API 5곳에서도 쓰여 변경 범위가 커진다. 업무 수가 적어 큰 열을 읽지 않게 한 것만으로 효과가 크다고 판단했다.
- 풀은 빌릴 때마다 연결을 확인해 1왕복이 더 든다. pooler가 끊은 연결을 그대로 건네 첫 요청이 실패하는 것보다 낫다고 판단했다. 최대 8개는 Supabase session pooler 연결 한도를 worker와 나눠 쓰는 것을 고려한 값이다.
- 풀을 모든 `connect()`에 적용하지 않았다. autocommit·세션 잠금을 쓰는 경로가 있어 상태가 다음 요청으로 새기 때문이다.
- 인덱스는 `CONCURRENTLY`가 아니다. migration이 트랜잭션 안에서 실행되고 표가 작아 잠금 시간이 짧다.

## 검증

- 정적: `python3 -m py_compile` 3개 파일 통과.
- 쿼리: 격리된 `ux1209` e2e DB(`studio_e2e`)에서 새 목록 쿼리 `EXPLAIN ANALYZE` 실행 성공(18행, 7.5ms). 025 migration을 `BEGIN … ROLLBACK`으로 적용해 문법을 확인했다.
- pytest·E2E: 미실행(JS는 "한 번 호출만" 테스트를 요청).
- 호출 측정(실제 실행, mock 인증·mock AI): ux1209 e2e DB를 덤프해 별도 컨테이너(`kosa-fp-db`)에 복원하고, 왕복 50ms 지연 프록시(편도 25ms)를 거쳐 main(worktree)과 이 브랜치 API를 각각 띄워 첫 화면 순서대로 한 번씩 호출했다. 두 번 반복해 같은 결과였다.

  | 요청 | main | 브랜치 |
  | --- | --- | --- |
  | `/api/shared/sources` | 0.40s | 0.43s |
  | `/api/projects` | 0.40s | 0.22s |
  | `/api/sources` | 0.47s | 0.27s |
  | `/api/shared/sources/{id}/projects`(18개) | 2.63s | 0.40s |
  | 전체(목록 3개 병렬 → 업무별 목록) | 3.18s | 0.91s |

- 같은 DB에서 두 버전의 4개 응답 JSON을 비교해 모두 같았다.
- 한계: 프록시는 TLS가 없어 실제 pooler 접속 비용(TLS·인증 왕복)보다 main이 유리하다. mock 인증이라 `current_user`의 DB 조회(풀 적용)는 측정에 없다. `/api/auth/me`는 mock 계정이 `studio_accounts`에 없어 404였다. 원격 Supabase 실측은 하지 않았다.
- 측정용 컨테이너·worktree·프록시는 정리했다.

## 남은 작업

- 원격 Supabase에서의 실측(서비스 재시작 필요, 미실행).
- 남은 순차 호출(`/health` → `/api/auth/me` → 목록)과 `/api/shared/sources` → 업무별 목록의 2단계 호출.
- 서비스 반영은 다음 `make up` 때 이미지 재빌드(`psycopg-pool`)와 025 migration이 자동 적용된다.
