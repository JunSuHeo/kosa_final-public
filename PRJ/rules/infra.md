# 인프라·실행 개발 안내

기준일: 2026-11-17, 현재 설정 파일의 정적 확인 기준. 포트·모드는 기본 설정이며 현재 실행 상태를 뜻하지 않는다. 먼저 [project.md](project.md)를 읽는다. 명령은 별도 표시가 없으면 `PRJ/`에서 실행한다.

## 구성과 요청 흐름

```text
브라우저 → web nginx (:5174 → :80)
             ├─ 정적 frontend/dist + SPA fallback
             └─ /api/, /health → api (:8000)
호스트 API 접근 (:8010) ───────────┘
api / worker → db PostgreSQL (:5432)
호스트 DB 접근 (:54331) ───────────┘
worker → 모델 공급자 / 허용된 로컬 저장소 / GitHub
```

| 파일·서비스 | 현재 구성 |
| --- | --- |
| `compose.yaml` | 기본 프로젝트명 `planning-studio`, db/api/worker/web |
| `db` | PostgreSQL 17 Alpine, named volume `studio-data`, 호스트 loopback 공개 |
| `api` | backend 이미지, uvicorn `app.main:app`, DB healthcheck 뒤 시작 |
| `worker` | API와 같은 이미지·환경, `python -m app.worker`. `STUDIO_WORKER_REPLICAS`(기본 1)개 컨테이너로 실행. 업무 대화 시작은 프로세스 안 별도 스레드 |
| `web` | frontend 빌드 후 nginx, API healthcheck 뒤 시작 |
| `backend/Dockerfile` | uv/Python 3.12, Git, frozen 서버 의존성, 코드·프롬프트 |
| `infra/frontend.Dockerfile` | Node 24에서 npm ci·build, nginx로 배포 |
| `infra/nginx.conf` | Docker DNS로 API 주소 갱신, API proxy, 300초 read timeout, SPA fallback |
| `infra/repositories.compose.yaml` | opt-in 읽기 전용 `/repositories` 마운트, API·worker에 같이 제공 |
| `infra/supabase.compose.yaml` | opt-in 외부 PostgreSQL 접속, API·worker에 동일 URL 전달, 내장 DB의 자동 실행 해제 |
| `test-db`, `test` | test profile, tmpfs PostgreSQL `studio_test`, mock pytest |

실제 volume 이름은 Compose 프로젝트명에 따라 달라진다. 기본은 `planning-studio_studio-data`다. 사용자 DB volume을 삭제하거나 테스트 대상으로 재사용하지 않는다.

## 서비스 확인과 신규 실행

Supabase 구성은 `infra/supabase.compose.yaml`의 `manage` 서비스를 통해 스키마 변경·초기 관리자 생성·데이터 이전을 명시적으로 실행한다. API·worker는 `AUTO_MIGRATE=false`이며 worker에는 Auth 관리자 키와 이전용 DB 연결을 전달하지 않는다. 현재 준비 상태와 후속 절차는 [전환 인계](../docs/supabase-transition.md)를 확인한다.

DEVELOPER 역할(009 migration)을 배포·롤백하는 절차는 순서가 중요하다. 이는 지켜야 할 절차이며 실행한 기록이 아니다. migrate 뒤 seed가 DEVELOPER 정책 행을 저장하면 이전 API는 정책을 읽다 오류가 나 로그인·갱신·`/api/auth/me`·권한 검사 요청이 500을 낸다. 롤아웃은 이전 API·worker·web 중지, migrate(009와 010), 새 API·worker·web 동시 시작 순서이며 이전 API가 서비스 중일 때 migrate하지 않는다. 롤백은 새 서비스를 중지하고, 관리자가 DEVELOPER 계정의 처리 방법을 명시적으로 결정한 뒤(USER1/USER2로 임의 변환하면 작성 권한이 생기므로 금지) DEVELOPER 정책 행을 백업·삭제하고 이전 API를 시작한다. 넓힌 CHECK 제약은 유지한다. 010 migration의 `studio_api_specs` 테이블과 행은 추가 전용이므로 롤백해도 삭제하지 않는다. 새 API는 승인 때 이 테이블에 쓰므로 010은 새 API 시작 전에 적용한다. 자동화는 두지 않는다.

2026-11-20 이 체크아웃의 관리형 Supabase 앱은 별도 `planning-studio-supabase` 프로젝트의 웹 5178/API 8014에서 실제 인증·mock AI로 검증했다. 실행 명령은 [README의 Supabase 연결](../README.md#supabase-postgresql-연결), 실제 확인 사항은 [실계정 검증](../docs/supabase-verification.md#관리형-supabase-연결-검증-2026-11-20)을 따른다. 기존 기본 프로젝트의 로컬 DB·서비스와 구분한다.

팀 개발용 `make up`은 저장소 루트에서 실행한다. `.env`와 `.env.supabase`로 Supabase 앱을 실행한다. 서비스를 올리기 전에 `manage` 컨테이너(`supabase-tools` 프로필)로 미적용 migration을 먼저 적용한다(API·worker는 필요한 migration이 없으면 시작하지 않는다). `infra/dev.compose.yaml`은 기본적으로 체크아웃 전용 프로젝트와 자동 할당 포트를 사용하고, `.env.supabase`의 `STUDIO_COMPOSE_PROJECT`, `STUDIO_API_PORT`, `STUDIO_WEB_PORT`로 기존 앱을 재사용할 수 있다. 로컬 DB는 자동 실행하지 않는다. `UI_RUNTIME_HOST_DIR`(기본 `~/.local/share/studio-ui-runtime`) 폴더가 있으면 `infra/ui-runtime.compose.yaml`과 `ui-runtime` 프로필을 더해 원본 UI 런타임 서버(기본 5190)도 띄우며, frame-ancestors 기본값은 `STUDIO_WEB_PORT`의 Studio 주소다. 폴더가 없으면 기존과 같다. 나머지 공용 명령은 [팀 개발 가이드](../../README.md#자주-쓰는-명령)를 참고한다.

기존 상태를 먼저 확인한다. `.env` 원문은 로그에 출력하지 않는다.

```sh
docker compose ps
curl -fsS http://localhost:8010/health
```

`/health`는 DB 연결과 API의 인증/AI 모드·공급자·모델을 보여준다. worker 설정·처리 상태는 별도로 확인한다.

처음 설치할 때만 예제 환경 파일을 복사한다. 아래 명령은 기존 `.env`를 덮어쓰지 않는다.

```sh
test -f .env || cp .env.example .env
cd .. && make up
```

설정 변경·재기동은 사용자 요청 범위와 서비스 영향을 확인한 뒤 수행한다. 문서·정적 코드 작업 때문에 서비스나 모델 설정을 변경하지 않는다.

## worker 여러 개 실행

worker 한 프로세스는 기획 작업·코드 분석·역할 검토·API 명세를 한 루프에서 하나씩 처리한다. 그래서 worker가 하나면 여러 사람이 동시에 쓸 때 앞사람의 상세 기획이 끝날 때까지 다음 작업이 기다린다. Compose는 `STUDIO_WORKER_REPLICAS`(기본 1)개의 worker를 띄운다. 기본값 1은 공유 Supabase Session pooler의 연결 상한(15) 안에 머물기 위함이다(아래 [DB 연결 예산](#db-연결-예산)). 한계: worker가 하나면 업무대화 뒤 보이지 않는 초안 미리 생성(`DRAFT_PREFETCH`)이 실행 중일 때 다른 사용자의 기획 작업이 그 미리 생성이 끝날 때까지 기다릴 수 있다(대기 중인 사용자 job은 미리 생성보다 먼저 조회되지만 이미 실행 중인 미리 생성을 멈추지는 않는다). DB 연결 여유가 있으면 `.env`에 `STUDIO_WORKER_REPLICAS=2`처럼 늘린다. 업무 대화 시작(`main.py:process_start`)은 각 worker 프로세스의 별도 스레드(`worker.py:_start_loop`, 1초 간격)가 처리하므로 긴 기획 작업 중에도 기다리지 않는다. 각 처리 단위는 `pg_try_advisory_lock`으로 잡으므로(업무 대화 시작 `main.py:process_start`, 작업 `worker.py:process`, 분석 `repositories.py:process_analysis`, 검토 `role_reviews.py:process_review`, 명세 `api_specs.py:process_api_spec`) 같은 작업을 두 worker가 동시에 처리하지 않는다. 자동 migration도 `pg_advisory_xact_lock`으로 순서대로 적용된다.

- worker마다 세션 잠금용 직접 연결과 작은 연결 풀을 쓴다. 아래 연결 예산으로 Supabase Session pooler의 연결 상한을 넘지 않도록 수를 정한다.
- 모델 공급자의 분당 요청 한도에 worker 수만큼 더 빨리 다가간다.
- 다시 하나로 줄이려면 `.env`의 `STUDIO_WORKER_REPLICAS`를 지우거나 1로 두고 다시 `up`한다. 원본 UI 준비 worker(`ui-builder`)는 이 값과 무관하다.

## DB 연결 예산

서비스 DB는 Supabase Session pooler(5432)이며 앱 계정의 동시 연결 상한은 15다(팀 공유 DB라 다른 스택도 같은 상한을 나눠 쓴다). 넘으면 `EMAXCONNSESSION max clients reached in session mode`로 API·worker 요청이 실패한다. 새 연결 한 번은 TLS·인증 때문에 약 0.5초, 짧은 쿼리는 약 50ms라 짧은 트랜잭션은 프로세스별 풀(`backend/app/db.py`)에서 빌려 쓴다. 값은 `db.py`의 코드 상수다.

| 프로세스 | 풀(최소~최대) | 세션 잠금 직접 연결(동시 최대) | 프로세스당 최대 |
| --- | --- | --- | --- |
| API (1개) | 1~4 | 1 (계정 생성·재설정 `accounts.provision`) | 5 |
| 일반 worker (`STUDIO_WORKER_REPLICAS`개) | 0~3 | 3 (메인 루프 작업 잠금 1 + 그 안의 PDF 분석 잠금 1 + 업무대화 시작 스레드 1) | 6 |
| ui-builder (1개, native-ui 구성) | 0~1 | 1 (빌드 lane) | 2 |
| manage (명시 실행 때만) | 없음 | 직접 연결 1~2 | 일시 |

합계 최대 = 5 + 6 × `STUDIO_WORKER_REPLICAS` + 2. 기본 1이면 13, 2면 19다. 공유 상한 15와 다른 스택의 사용분을 생각해 **기본 1을 권장**하고, 2 이상은 이 DB를 다른 스택이 쓰지 않거나 상한을 늘린 환경에서만 쓴다. 평소에는 유휴 60초 뒤 풀 연결을 닫으므로 API 1, worker 1~2(1초 간격 조회), ui-builder 1~2개 정도만 유지된다.

- 같은 스레드에서 `connect()`를 겹쳐 빌리면(테스트 전체 기준 최대 깊이 2) 안쪽은 풀을 기다리지 않고, 풀이 비었으면 직접 연결로 처리해 서로 기다리다 멈추지 않는다. 바깥 대여는 10초 기다린 뒤 직접 연결로 넘어가며 `db_pool_exhausted` 경고를 남긴다. 이 예외 경로와 역할 검토의 다섯 역할 스레드는 표의 최대를 잠시 넘을 수 있다(역할 스레드는 풀을 기다린다).
- 세션 잠금·autocommit 연결은 `db.session()`(항상 새 직접 연결)만 쓴다. 풀 연결에 세션 상태를 남기지 않는다.

## 기획 작업 대기열 배포

같은 PostgreSQL을 쓰는 앱은 Compose 이름이나 웹 포트가 달라도 같은 작업을 읽는다. `016_planning_queue.sql`은 새 업무 대화와 첫 상세 기획의 대기·실행 상태를 `queued_v2`·`running_v2`로 저장한다. `queued`·`running`만 조회하는 이전 worker는 이 작업을 가져가지 못한다.

1. 같은 DB에 `business.v7/v8` 작업을 넣는 API를 중지한다. 기존 worker가 잡고 있는 작업은 끝날 때까지 기다린다.
2. Supabase에서는 기존 Compose 구성으로 `run --build --rm manage python -m app.manage migrate`를 실행한다. 기존 v7/v8의 진행 상태만 옮기고 단계별 결과와 종료 상태는 보존한다. worker가 이 작업의 잠금을 잡고 있으면 migration 전체가 취소된다. worker가 작업을 놓은 뒤 다시 적용한다.
3. 새 API와 worker를 함께 시작한다. 둘 다 migration 016을 확인하고 시작한다. 남아 있는 이전 worker는 새 대기열을 조회하지 못한다. 서로 다른 모델 설정으로 개발하는 배포는 별도 DB를 사용한다.

롤백 시 v7/v8을 처리할 수 있는 새 worker로 보호된 작업을 마치거나 앱에서 취소한 뒤, v7/v8을 생성하지 않는 API·worker 조합으로 돌아간다. 016 제약을 제거하거나 작업 상태를 구버전 대기열로 되돌리지 않는다.

`026_draft_prefetch.sql`은 미리 생성 상태(`prefetch_*`)를 상태 제약에 더한다. 새 API·worker는 026을 확인하고 시작한다. 이전 worker는 이 상태를 조회하지 않고, 이전 API는 미리 생성 행을 최신 job으로 보여 줄 수 있으므로 API와 worker를 함께 바꾼다. 롤백 전에는 `DRAFT_PREFETCH=false`로 새 행을 막고 `DELETE FROM studio_jobs WHERE status LIKE 'prefetch_%'`로 남은 행을 지운다(사용자 기록이 아니다).

`027_job_request_id.sql`은 `studio_jobs.request_id`(nullable)를 더한다. 새 API·worker는 027을 확인하고 시작한다. 실행 중 미리 생성을 넘겨받은 job의 요청 ID 재요청에만 쓰이며 이전 코드는 이 열을 읽지 않는다. 첫 초안 보완 지연(`worker.show_draft`)은 job이 running인 동안 proposal을 저장한다. 이전 API는 그 사이 검토 준비(`review/prepare`)를 막지 않고 취소 때 그 proposal을 지우지 않으므로 API와 worker를 함께 바꾼다.

## 환경변수 연결

| 설정 | 용도·조건 |
| --- | --- |
| `APP_ENV`, `AUTH_MODE`, `AI_MODE` | 인증·AI는 독립. mock은 local에서만 허용 |
| `LLM_PROVIDER` | openai / openrouter |
| `LLM_MODEL`, `LLM_API_KEY` | 공급자별 모델·키보다 우선 |
| `OPENROUTER_MODEL`, `OPENROUTER_API_KEY`, `OPENAI_MODEL`, `OPENAI_API_KEY` | 서버 공급자 설정. 코드 기본값과 배포값 구분 |
| `DATABASE_URL` | 직접 실행 DB. 기본 Compose는 `db:5432/studio`, Supabase 구성은 Git 제외 `.env.supabase`의 URL을 사용 |
| `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_AUDIENCE` | 실제 로그인·JWT 검증 |
| `LOCAL_REPOSITORY_ROOT` | API·worker의 허용 저장소 루트 |
| `STUDIO_REPOSITORY_HOST_ROOT` | 선택적 마운트의 호스트 절대 경로 |
| `GITHUB_USER_TOKENS`, `GITHUB_LOCAL_TOKEN` | 서버 전용. H‑PlanIT 계정 ID별 매핑 / local 검증용 |
| `LOCAL_SCREEN_PREVIEWS` | local HTTP 미리보기 매핑, config.py 제약 확인 |
| `UI_RUNTIME_URL`, `UI_RUNTIME_DIR` | API 전용. 원본 UI 번들의 브라우저용 기본 URL과 읽기 전용 번들 경로. 둘 다 비면 사용 안 함 |
| `UI_RUNTIME_HOST_DIR`, `UI_RUNTIME_PORT`, `UI_RUNTIME_FRAME_ANCESTORS` | `infra/ui-runtime.compose.yaml`(profile `ui-runtime`)의 out-root 마운트·루프백 포트(기본 5190)·허용 Studio origin |
| `STUDIO_COMPOSE_PROJECT`, `STUDIO_DB_PORT`, `STUDIO_API_PORT`, `STUDIO_WEB_PORT` | Compose 프로젝트·포트 격리 |
| `STUDIO_WORKER_REPLICAS` | 일반 worker 컨테이너 수(기본 1). 위 [worker 여러 개 실행](#worker-여러-개-실행)과 [DB 연결 예산](#db-연결-예산) 참고 |
| `DRAFT_PREFETCH` | worker 전용, 기본 true. 질문 없이 끝난 업무대화 뒤 첫 상세 기획을 보이지 않게 미리 생성한다(`draft_prefetch.py`). live에서는 사용자가 생성을 누르지 않거나 대화를 이어가도 미리 생성의 모델 호출 비용이 든다(대화 한 번에 최대 약 13회, 새 메시지가 오면 다음 단계 저장에서 멈춤). false면 새 미리 생성을 만들거나 처리하지 않는다 |
| `QUESTION_FEEDBACK_DIR` | API와 worker가 쓰는 질문 평가 디렉터리. Compose는 `/var/lib/hplanit/feedback`, `PRJ/backend/`에서 직접 실행할 때의 기본값은 `../.research/question-feedback` |

API와 worker는 같은 `.env`와 주요 environment를 사용한다. 프런트엔드 `VITE_*`에는 서버 키·JWT/DB 비밀·GitHub 토큰을 넣지 않는다. 환경변수를 펼치는 `docker compose config` 등의 출력을 기록에 복사하지 않는다.

Compose는 `studio-question-feedback` 영속 볼륨을 API에는 읽기·쓰기, worker에는 읽기 전용으로 마운트한다. 첫 정상 제출에 `question-feedback.md`가 생성된다. 재시작하거나 컨테이너를 다시 만들어도 같은 볼륨의 기록을 사용한다. API와 worker는 동일한 PostgreSQL과 볼륨을 공유한다. 평가 파일에는 업무 입력이 포함되므로 볼륨에 접근할 수 있는 운영자만 취급한다.

외부 DB 실행은 [Supabase PostgreSQL 연결](../README.md#supabase-postgresql-연결)을 따른다. Supabase 구성은 Compose의 `!reset`을 지원하는 Docker Compose를 사용한다. DB 비밀번호가 들어간 `.env.supabase`는 Git과 Docker 빌드 컨텍스트에서 제외하고 API·worker의 실행 환경으로만 전달한다.

허용된 로컬 저장소 분석을 활성화하는 예시다. 마운트 경로에는 분석을 허용하는 저장소만 둔다.

```sh
STUDIO_REPOSITORY_HOST_ROOT=/절대경로/허용저장소모음 \
  docker compose -f compose.yaml -f infra/repositories.compose.yaml up --build -d
```

원본 UI 런타임은 `infra/ui-runtime.compose.yaml`을 추가하고 `--profile ui-runtime`으로 nginx 정적 서버를 Studio와 다른 origin(루프백 포트)에서 실행한다. 같은 파일이 API에 out-root를 읽기 전용으로 마운트한다. 서버에는 인증이 없으므로 외부에 바인딩하지 않는다. 번들 빌드(`ui-runtime/build.sh`)는 일회용 Docker 컨테이너를 사용한다. [원본 UI 런타임](../docs/source-ui-runtime.md).

저장소 루트는 앱 소스와 분리하고 읽기 전용으로 유지한다. `repositories.py`의 상한은 파일당 40,000 bytes, 360개, 총 2,400,000 bytes, 모델 발췌 32,000 bytes다. 로컬 저장소 분석은 전체 60초로 제한한다. GitHub 백그라운드 분석은 개별 네트워크 요청 타임아웃을 적용한다.

## 격리 검증 사용 예시

Backend 테스트는 별도 tmpfs `studio_test`를 사용한다.

```sh
docker compose --profile test run --build --rm test
```

Issue 승인 워크플로의 백엔드 검사는 `../workflow/config/projects/prj.json`에서 `required: true`, `run_if: always`다. Linux는 Bubblewrap을 사용하고 macOS는 GitHub runner에서 launcher를 `/bin/bash`로 직접 실행한다. macOS 백엔드는 sandbox-exec와 격리 점검을 사용하지 않는다. 두 경로 모두 별도 scratch의 `studio_test`를 사용한다. 시스템 PATH의 `uv`, Python 3.12 이상 및 PostgreSQL 서버 도구가 필요하며 Actions가 기준 checkout의 잠금 파일로 준비한 캐시를 오프라인 검사에 제공한다. launcher는 TCP 수신 없이 scratch의 Unix 소켓으로 DB에 연결하고 종료 시 정리한다. macOS 직접 실행은 OS 수준의 호스트 파일·네트워크 차단을 적용하지 않으며 인증 환경변수는 상속하지 않는다. 준비 실패·pytest 실패·시간 초과는 실제 결과대로 남긴다. 실행과 opt-in 검증은 [워크플로 안내](../../workflow/runtime/README.md#독립-테스트-설정과-실행)를 따른다.

macOS의 검증 복사본과 테스트 scratch는 `/private/tmp` 아래에 생성하고 실제 경로로 정규화한다. PRJ 백엔드는 직접 실행하며 검사 결과의 `environment`는 `macos-native`다. 계산기 데모 등 macOS 일반 검사의 격리 점검 실패는 `isolation_stage`와 점검 종료 코드·정제된 출력으로 남긴다. PRJ의 테스트 실패·실행 불가 후 일반 PR 게시 정책은 유지한다.

macOS 일반 검사에 적용하는 sandbox profile의 `file-map-executable`은 기존 읽기 허용 경로와 검증 복사본·scratch에만 허용한다. 해당 격리 점검의 Python 본문 진입은 `python_imports`로 표시하고 음수 점검 종료 코드는 `SIGABRT` 같은 신호 이름으로 사유에 기록한다.

UI·API·worker 통합 검증은 다음을 사용한다.

```sh
sh scripts/e2e.sh
```

스크립트는 실행마다 별도 Compose 프로젝트, DB 볼륨, 임시 Git fixture와 루프백 포트를 사용한다. `infra/test.compose.yaml`과 `infra/e2e.compose.yaml`로 예제 설정, 별도 `studio_e2e` DB, 테스트 전용 Auth와 mock AI를 지정한다. Auth fixture는 ES256 JWT/JWKS를 제공하며 각 테스트 시작 시 DB/Auth를 초기화한다. 전용 DB 이름·호스트·fixture 키를 검사하며 실제 Supabase 설정을 읽지 않는다. 종료 시 해당 실행의 컨테이너·볼륨·빌드 이미지를 정리하고 실패 시 브라우저 증거와 테스트 서비스 로그를 보존한다. 같은 호스트에서 병렬로 실행할 수 있다.

운영 검증은 [README](../README.md)의 별도 `planning-studio-ops` / `54333/8012/5176` 전제를 따른다. 원본 DB를 덮어쓰지 않고 별도 DB에 복원한다. dump·민감 원시 로그는 Git 제외 경로에 둔다.

## 변경 후 확인

- 기본 `test` 서비스는 계약 예시와 프런트엔드 공용 fixture를 각각 `/docs/spec`, `/frontend/tests`에 읽기 전용으로 마운트한다. `make test` 실행 시 두 경로를 포함한 체크아웃이 필요하다.
- 해당 이미지 build·healthcheck·프록시·worker 재연결을 검증한다. API 재생성 뒤 프록시 확인 도구는 `scripts/verify_proxy_recovery.py`다.
- migration·재시작·백업 복구는 격리 환경에서 한다. 사용자 volume의 `down -v` / prune을 사용하지 않는다.
- 의존성 변경은 uv.lock / package-lock.json과 frozen 설치를 확인한다.
- 실행법·환경변수·포트 변경은 README.md, .env.example, 이 문서에 반영한다.
- 실제 명령·결과·mock/live·미확인 사항을 PR에 기록한다.

검토 카드의 이전 목록 전환 E2E는 `scripts/e2e.sh`가 전달하는 `E2E_COMPOSE_PROJECT`로 해당 검증용 API 컨테이너를 찾는다. 테스트는 mock AI와 격리 DB를 확인한 뒤 테스트 초안 한 건을 준비한다.

## Issue 워크플로 PR 게시 정책 (2026-11-28)

`workflow/config/projects/prj.json`은 `pr_policy.require_branch_protection=false`, `allow_pr_on_failure=true`, `publishing.draft=false`로 보호 규칙 없이 테스트 실패·시간 초과·실행 불가에도 일반 PR을 게시한다. 실패 근거는 이슈 댓글·PR 본문·실행 결과에 유지한다. 저장소 identity·Push 권한·기준 SHA·코드 범위·검증 근거·Issue의 `/approve` 확인은 계속 적용한다. 보호 규칙이 없으면 GitHub가 병합 전 사람 리뷰와 검사 통과를 강제하지 않으며, 워크플로는 자동 병합하지 않는다. 생략된 새 정책의 기본값은 보호 규칙 필수·일반 PR 실패 예외 금지다. 상세 조건은 [게시 안내](../../workflow/runtime/PUBLISHING.md)를 따른다.

## 신뢰 프록시 경계 (2026-11-23)

Compose의 web은 전용 `studio-proxy` 네트워크에만 참여하고 API는 해당 네트워크와 기존 backend 네트워크에 참여한다. nginx는 X-Forwarded-For/X-Real-IP/X-Forwarded-Proto를 클라이언트 값에 덧붙이지 않고 덮어쓴다. API의 `python -m app.proxy` 런처는 Docker DNS의 자신의 `studio-proxy-api` 별칭과 Linux `/proc/net/route`로 해당 네트워크의 실제 CIDR을 구해 Uvicorn에 지정한다. 이를 찾지 못하면 시작을 거부한다. `*` 신뢰나 고정 서브넷을 사용하지 않아 격리 Compose를 병렬 실행할 수 있다. 직접 호스트 API나 다른 backend 네트워크에서 주입한 전달 헤더는 신뢰하지 않는다. Compose 밖 실행은 기존 uvicorn 명령을 사용하고 배포 환경이 별도라면 실제 신뢰 프록시 경계를 명시한다.

## GitHub 저장소 연결

GitHub App 연결은 API·worker의 공통 환경변수 5개와 `008_github_connections.sql`이 필요하다. 웹 콜백 `/github/callback`은 OAuth 쿼리 로그와 Referrer 전송을 끈다. [GitHub 승인 설정](../README.md#업무-연결에서-github-승인)을 따른다.

## API 경로 확인 의존성

backend 이미지에는 Java 구문 분석용 `tree-sitter==0.27.0`과 `tree-sitter-java==0.23.5`가 포함된다. 버전은 `uv.lock`에 고정한다. 대상 프로젝트의 빌드 도구나 의존성은 설치하지 않는다.

## 저장소 지식 인덱스 (선택 기능)

- 표준 마이그레이션 이후 migration owner로 `PRJ/backend`에서 `uv run --frozen python -m app.manage enable-source-knowledge`를 실행한다. 관리 명령은 `backend/optional/source_knowledge.sql`을 적용한다. DB 서버에 pgvector가 설치돼 있어야 한다. 이 SQL은 표준 자동 마이그레이션과 별도로 적용하며, 서비스 DB에는 배포 절차에 따라 적용한다.
- API·worker·ui-builder에 아래 세 값을 함께 설정한다. backend 이미지에는 Graphify 0.9.124가 `/opt/graphify/bin/graphify`에 들어 있다. 앱과 요구하는 `tree-sitter` 버전이 달라 별도 Python 환경을 사용하며, 의존성은 해시를 포함해 `backend/graphify-requirements.txt`에 고정한다. 버전을 올릴 때는 파일 첫 줄의 명령으로 다시 생성하고 `source_knowledge.py`의 `GRAPHIFY_VERSION`과 `repositories.py`의 분석 버전도 변경한다. 호스트에서 직접 실행한다면 같은 파일로 별도 환경을 만들고 그 실행 파일의 절대 경로를 지정한다.
- 임베딩 URL은 서비스 관리자가 통제하는 전용 Ollama 호환 서버를 지정한다. 해당 서버는 코드·커밋 메시지·검색 질문을 처리한다. 로컬 모델을 미리 로드하고, 동일 모델 이름의 가중치를 바꾸지 않는다. 신뢰할 수 없는 저장소를 분석하는 worker의 파일·네트워크 권한은 운영 환경에서 제한한다.

```dotenv
SOURCE_GRAPHIFY_BINARY=/opt/graphify/bin/graphify
SOURCE_EMBEDDING_URL=http://127.0.0.1:11434
SOURCE_EMBEDDING_MODEL=embeddinggemma
# 기획 근거 하이브리드 검색. 기본 true. 바꾸면 API·worker 모두 같은 값으로 두고 저장소를 다시 분석한다.
SOURCE_HYBRID_RETRIEVAL=true
# live 모드 하이브리드 근거에 LLM 파일 선택을 순위 하나로 더한다. 기본 true. 요청과 파일 경로 목록이 AI 공급자로 간다. API에서 쓴다.
SOURCE_LLM_PICK=true
# live 모드 하이브리드 근거의 상위 후보 30개를 파일 골격(주석 첫 줄·import·선언 줄 일부)과 함께 AI 공급자에 보내 순서를 다시 매긴다. 기본 true. 확인 전에 골격이 공급자로 간다. API에서 쓴다.
SOURCE_CONTENT_RERANK=true
# API 명세 생성 때 추가 근거 묶음. 기본 true. 인덱스가 없으면 키워드로 진행하며 API·worker 모두 같은 값으로 둔다.
API_SPEC_EVIDENCE_PACK=true
# 구현 계획·역할 검토 추가 근거 묶음. 기본 true(측정 통과). 동의 범위 plan+stage_packs.v2 프로젝트에만 적용하며 API·worker 모두 같은 값으로 둔다.
IMPLEMENTATION_EVIDENCE_PACK=true
REVIEW_EVIDENCE_PACK=true
```

`make up`은 `infra/dev.compose.yaml`로 위 세 값을 API·worker·ui-builder에 설정한다. 임베딩 주소의 기본값은 `http://host.docker.internal:11434`다. 다른 주소를 쓰는 장비에서만 `PRJ/.env`에 컨테이너에서 접속할 수 있는 `SOURCE_EMBEDDING_URL`을 설정한다. 컨테이너에서 `localhost`는 컨테이너 자신을 가리킨다.

서비스를 시작하기 전에 worker와 같은 설정의 컨테이너에서 `app.prepare_embedding`을 실행한다. Ollama 연결을 확인하고, 모델이 없으면 내려받는다(약 622MB). 모델의 digest와 실제 임베딩 응답도 확인한다. 하나라도 실패하면 안내를 출력하고 멈추며, 실행 중인 서비스는 바꾸지 않는다. 모델을 바꾸려면 `MODEL_DIGEST`와 분석 버전을 함께 변경하고 저장소를 다시 분석한다.

### Ollama 준비

- macOS: Ollama를 설치하고 실행한다.
- Windows WSL과 Docker Desktop(권장): Docker Desktop의 **Settings → Resources → WSL integration**에서 사용하는 배포판을 켠다. Ollama는 **Windows에** 설치해 실행한다. 기본 주소를 사용하므로 `SOURCE_EMBEDDING_URL`은 비워 둔다. WSL에 Ollama를 또 설치하면 포트가 겹칠 수 있으므로 한 곳에만 설치한다.
- WSL 안에 Docker Engine을 설치한 경우: Ollama도 같은 WSL 배포판에 설치한다. Ollama는 기본적으로 `127.0.0.1`에서만 연결을 받아 컨테이너가 접속할 수 없다. systemd를 사용하는 배포판에서 `sudo systemctl edit ollama`로 아래 내용을 추가하고 `sudo systemctl restart ollama`를 실행한다. `172.17.0.1`은 Docker의 기본 브리지 주소이며 `ip -4 addr show docker0`에서 확인한다. 외부에 노출될 수 있으므로 `0.0.0.0`은 사용하지 않는다.

```ini
[Unit]
After=docker.service

[Service]
Environment="OLLAMA_HOST=172.17.0.1:11434"
```

- 저장소는 `/mnt/c`가 아닌 WSL 홈 디렉토리(예: `~/projects`)에서 `git clone`한다. Windows Git으로 받으면 줄바꿈이 CRLF로 바뀌어 Makefile과 셸 스크립트가 실패할 수 있다. WSL에 `make`가 없으면 Ubuntu에서는 `sudo apt install make`로 설치한다.
- 올바른 비밀번호로도 로그인이 401이면 시계를 확인한다. 절전 후 WSL의 시계가 느려질 수 있다. PowerShell에서 `wsl --shutdown`을 실행한 뒤 Docker Desktop과 WSL을 다시 시작한다. 이 명령은 실행 중인 모든 WSL 배포판을 종료한다.

예시 URL은 호스트에서, 예시 Graphify 경로는 backend 컨테이너에서 사용하는 값이다. 컨테이너에서는 전용 네트워크에서 해석되는 임베딩 서비스 주소를 지정한다. 셋을 모두 비워 두면 기존 코드 분석으로 동작한다. Graphify는 스냅샷 작업마다 임시 디렉터리에서 실행한다. API 키를 상속하지 않는 환경에서 `--code-only`와 `GRAPHIFY_BACKEND=none`으로 실행해 LLM을 호출하지 않는다. `graphify install`은 실행하지 않는다.

기존 Gortex 인덱스를 사용한 DB에는 `enable-source-knowledge`를 다시 실행한다. `gortex_version` 컬럼의 이름을 `graph_version`으로 바꾸며 데이터는 보존한다. 분석 버전이 바뀌므로 저장소를 다시 분석하고, 새 스냅샷을 기획에 사용하려면 다시 게시한다. 같은 DB를 쓰는 모든 API·worker를 함께 갱신한다.

옵션 통합 테스트는 표준 테스트와 같은 mock 인증·AI 설정 및 별도 `studio_test` DB를 전제로 한다. pgvector가 설치된 해당 DB를 지정하고, `PRJ/backend`에서 `STUDIO_TEST_GRAPHIFY=/절대경로/graphify uv run --frozen pytest -q tests/test_source_knowledge.py`를 실행한다. 테스트는 임베딩 결과를 대체한다.

## PDF 저장 볼륨

`studio-attachments`를 API에 rw, worker에 ro로 같은 ATTACHMENTS_DIR에 마운트한다. 첨부 POST만 11MiB 요청을 허용한다. backend·E2E 검증의 Compose 프로젝트·DB·첨부 볼륨은 실제 서비스와 분리한다. DB 이전 도구는 첨부 메타데이터를 포함하나 파일 바이트는 별도 복원해야 한다. [백업·복원·검증](../docs/pdf-planning.md#저장운영).

## MES 원본 UI 실행 구성

`infra/native-ui.compose.yaml`은 ui-builder(단일 빌드 lane·4GB·2 CPU·15분 제한), 별도 origin의 native-ui nginx와 `studio-native-ui` 영속 볼륨을 추가한다. API와 기획 worker는 같은 주소로 같은 번들을 읽기 전용으로 사용한다. ui-builder는 번들을 쓴다. native-ui nginx는 auth_request 허용 결과를 60초 캐시하고 해시 자산에 1시간 immutable 캐시와 gzip을 적용한다(템플릿 변경은 native-ui 컨테이너를 다시 만들어야 반영된다). Makefile의 Supabase 개발 실행에 포함되며 legacy UI_RUNTIME_HOST_DIR와 독립이다. migration 014를 명시적으로 적용한 뒤 실행한다. [원본 UI 계약](../docs/spec/native-ui.md)과 [README](../README.md)의 적용·백업 안내를 따른다.

팀원 간 번들 공유: 커밋된 `infra/native-ui-bundles.tgz`를 `make up`이 스택 기동 후 자동으로 가져오고, 실패(exit 1)는 경고만 출력하며 `make up`을 막지 않는다. 새 승인 후 `make ui-bundles-export`(기본 `FILE`이 같은 경로)로 갱신해 커밋한다. 저장소가 공개이므로 공개 소스 저장소의 번들만 담는다. 다른 파일은 `FILE=...`로 지정한다. 내보내기 대상은 현재·지난 게시본(프로젝트가 고정한 게시본) 모두의 ready 번들이다. 로컬 번들이 없거나(missing) 해시가 DB와 다른(invalid) 대상은 넣지 않고 stderr에 표시하며(지난 게시본은 `(past)`), 현재 게시본의 missing·invalid나 지난 게시본의 invalid가 있으면 exit 1로 끝나 `FILE.part`만 남긴다. 지난 게시본의 missing은 다른 컴퓨터에만 있을 수 있어 통과한다. 실행 중인 `ui-builder`에서 `app.manage export-ui-bundles`/`import-ui-bundles`(`app/ui_bundles.py`)를 stdout/stdin으로 실행한다. DB 행(ready·같은 bundle_hash)과 해시가 맞는 게시본 번들만 설치하고 기존 디렉터리는 덮어쓰지 않으므로 다시 빌드하거나 모델을 호출하지 않는다.


## 저장소 공통 원본 UI 활성화

native-ui overlay는 DB coordinator, 기존 MES 실행기, package/lock만 읽는 ui-dependencies, 네트워크 없는 ui-adapter-executor와 정적 서버를 포함한다. 작업별 UID/no_new_privs와 고정된 toolchain lock을 사용한다. 모델/DB/GitHub 키·원본 archive를 의존성 자식에 전달하지 않는다. 015와 studio-adapter-work·번들·DB의 같은 시점 백업이 필요하다. [공통 실행/보안 계약](../docs/spec/repository-native-ui.md).

MES 생산계획의 변경 후 표를 보여 줄 때 정적 서버는 `grid_preview=1`인 HTML에만 읽기 전용 `ui-runtime/mes-grid-preview.js`를 연결한다. 기존 업무에 게시한 번들도 같은 방식으로 표시한다.

바닐라 원본 지원은 기존 구성·볼륨을 사용하며 추가 migration이 없다. 신규 준비는 ui.adapter.v2, 기존 행은 이전 고정 지침을 사용한다. 준비 작업이 유휴일 때 API/worker/ui-builder와 ui-dependencies/ui-adapter-executor에 같은 소유 실행 도구를 반영한다. 실행 중 작업의 도구 해시를 바꾸지 않는다. 원본 저장소는 수정하지 않으며 같은 고정 커밋 재시도로 새 검토 작업을 만든다. 최종 활성화·업무 게시는 IT 사용자가 수행한다.

공통 검증은 고정 Chromium 소프트웨어 렌더러와 글꼴 위치(`--disable-font-subpixel-positioning`), 1920×1080 CSS viewport·deviceScaleFactor=2·reduced-motion을 사용한다. PNG 바이트가 같으면 즉시 통과하고 다른 경우에만 최대 16픽셀·RGB 차이 1·alpha 차이 0의 극소 반올림을 검사한다. DOM·배치는 정확히 같아야 한다. 이 허용은 2026-12-07 사용자 확인으로 무변경 비교에도 적용했다. 독립 input 검사는 새 iframe fixture에서 시작해 이전 검사 값과 실제 세션 상태 보존을 혼동하지 않는다.

개발 Compose의 ui-builder도 API/worker와 같은 knowledge 설정을 상속한다. 분석 버전을 선택하는 준비 worker에서 이 설정이 빠지면 같은 커밋의 오래된 git-text.v2 실패 분석본을 선택할 수 있으므로 세 서버의 분석 버전을 일치시킨다.

Supabase 개발 스택을 수동 갱신할 때도 Makefile의 DEV와 같이 `NATIVE_UI_AUTH_MODE=supabase`를 명시한다. `.env`의 mock 기본값이 준비 coordinator에 적용되지 않도록 실행 뒤 세 서버의 인증 모드를 확인한다. `make up`은 이 인자를 이미 포함한다.

## 개발 인계 파일


## 초안 검토 목록 배포

API와 worker 배포 전에 기존 마이그레이션 절차로 018_draft_checklist.sql을 적용한다. 두 서버를 같은 버전으로 배포해야 checklist.v1/v2 작업을 처리할 수 있다.

화면 확인 및 인계 기능 배포 전 기존 관리 명령으로 019_screen_actions.sql을 적용한다. revision 0 및 배포 전 버전의 비어 있는 화면 조치는 없음으로 취급한다.

API와 worker 교체 전 migration 020_spec_publications.sql을 적용한다. 기존 인계 검사 기록만 있는 버전은 다섯 역할 분석 및 IT 최종 확정 이후 다운로드한다.
설계 검토와 개발 후 실행 검수 분리 기능은 `023_spec_executions.sql`을 별도 DB에서 먼저 검증하고, 배포 전 명시적 migration 절차로 적용한다. API와 웹을 함께 갱신한다. 기존 발행 문서는 그대로 유지하며 실행 결과만 새 테이블에 기록한다.

IT 역할 검토 워커 배정 변경에는 DB 마이그레이션이 없다. 배포 전에 같은 DB에서 역할 검토를 읽는 모든 워커를 확인한다. 진행 중인 작업을 마친 구형 워커를 모두 교체한 뒤 검토의 공급자·모델·AI 모드와 일치하는 워커가 실행 중인지 확인한다. 일치하는 워커가 없으면 새 검토와 재시도는 대기한다. 이전 설정 불일치로 실패한 역할은 개발자가 최신 확정본에서 하나씩 재시도한다.

신규 개발자 초안 흐름 배포 전 021_developer_draft.sql을 적용한다. 이미 시작한 역할 분석에는 기존 절차를 유지한다.

기획서 PDF의 그림은 `pdf-capture`가 렌더링한다. API와 작업 볼륨만 공유하며 외부 네트워크와 DB에 연결하지 않고 서비스 키를 받지 않는다. 원본 UI 오버레이는 원본 번들을 읽기 전용으로 마운트한다.

### 원본 UI 지침 v2 대기열

`022_native_ui_queue.sql` 적용 후 `native.source.v2` 기획 작업은 내부적으로 `queued_v3`·`running_v3`를 사용한다. 기존 `queued_v2`까지 처리하는 worker가 새 지침 작업을 가져가 실패시키지 않도록 분리하며, API 응답은 기존 `queued`·`running`을 유지한다. 배포 전 같은 DB의 API 쓰기와 실행 중인 기획 작업을 중지·완료하고 migration을 적용한 뒤 API와 worker를 함께 갱신한다. migration은 기존 대상 작업의 advisory lock을 얻지 못하면 중단하고 기존 데이터를 보존한다. 이전 worker는 새 작업을 처리하지 못하므로 모든 환경에서 worker를 갱신해야 한다. 롤백은 v3 작업을 완료하거나 취소한 후 수행한다.

생산계획 비고 표시명 지원을 배포할 때 API·worker, 새 원본 준비용 MES builder/executor, PDF 캡처 이미지와 native-ui Compose 마운트·nginx 템플릿을 함께 갱신한다. 기존 배포 번들은 `plan_labels=1`에서 서버 소유 `mes-plan-labels.js`를 읽는다. 이미 준비 안내를 받은 기획은 같은 대화에 요청을 다시 전송한다.
