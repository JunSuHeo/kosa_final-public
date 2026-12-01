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
| `worker` | API와 같은 이미지·환경, `python -m app.worker` |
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

팀 개발용 `make up`은 저장소 루트에서 실행한다. `.env`와 `.env.supabase`로 Supabase 앱을 실행한다. `infra/dev.compose.yaml`은 기본적으로 체크아웃 전용 프로젝트와 자동 할당 포트를 사용하고, `.env.supabase`의 `STUDIO_COMPOSE_PROJECT`, `STUDIO_API_PORT`, `STUDIO_WEB_PORT`로 기존 앱을 재사용할 수 있다. 로컬 DB는 자동 실행하지 않는다. 나머지 공용 명령은 [팀 개발 가이드](../../README.md#자주-쓰는-명령)를 참고한다.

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
| `STUDIO_COMPOSE_PROJECT`, `STUDIO_DB_PORT`, `STUDIO_API_PORT`, `STUDIO_WEB_PORT` | Compose 프로젝트·포트 격리 |

API와 worker는 같은 `.env`와 주요 environment를 사용한다. 프런트엔드 `VITE_*`에는 서버 키·JWT/DB 비밀·GitHub 토큰을 넣지 않는다. 환경변수를 펼치는 `docker compose config` 등의 출력을 기록에 복사하지 않는다.

외부 DB 실행은 [Supabase PostgreSQL 연결](../README.md#supabase-postgresql-연결)을 따른다. Supabase 구성은 Compose의 `!reset`을 지원하는 Docker Compose를 사용한다. DB 비밀번호가 들어간 `.env.supabase`는 Git과 Docker 빌드 컨텍스트에서 제외하고 API·worker의 실행 환경으로만 전달한다.

허용된 로컬 저장소 분석을 활성화하는 예시다. 마운트 경로에는 분석을 허용하는 저장소만 둔다.

```sh
STUDIO_REPOSITORY_HOST_ROOT=/절대경로/허용저장소모음 \
  docker compose -f compose.yaml -f infra/repositories.compose.yaml up --build -d
```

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

- 해당 이미지 build·healthcheck·프록시·worker 재연결을 검증한다. API 재생성 뒤 프록시 확인 도구는 `scripts/verify_proxy_recovery.py`다.
- migration·재시작·백업 복구는 격리 환경에서 한다. 사용자 volume의 `down -v` / prune을 사용하지 않는다.
- 의존성 변경은 uv.lock / package-lock.json과 frozen 설치를 확인한다.
- 실행법·환경변수·포트 변경은 README.md, .env.example, 이 문서에 반영한다.
- 실제 명령·결과·mock/live·미확인 사항을 PR에 기록한다.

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
- API·worker에 아래 세 값을 함께 설정한다. backend 이미지에는 Graphify 0.9.124가 `/opt/graphify/bin/graphify`에 들어 있다. 앱과 요구하는 `tree-sitter` 버전이 달라 별도 Python 환경을 사용하며, 의존성은 해시를 포함해 `backend/graphify-requirements.txt`에 고정한다. 버전을 올릴 때는 파일 첫 줄의 명령으로 다시 생성하고 `source_knowledge.py`의 `GRAPHIFY_VERSION`과 `repositories.py`의 분석 버전도 변경한다. 호스트에서 직접 실행한다면 같은 파일로 별도 환경을 만들고 그 실행 파일의 절대 경로를 지정한다.
- 임베딩 URL은 서비스 관리자가 통제하는 전용 Ollama 호환 서버를 지정한다. 해당 서버는 코드·커밋 메시지·검색 질문을 처리한다. 로컬 모델을 미리 로드하고, 동일 모델 이름의 가중치를 바꾸지 않는다. 신뢰할 수 없는 저장소를 분석하는 worker의 파일·네트워크 권한은 운영 환경에서 제한한다.

```dotenv
SOURCE_GRAPHIFY_BINARY=/opt/graphify/bin/graphify
SOURCE_EMBEDDING_URL=http://127.0.0.1:11434
SOURCE_EMBEDDING_MODEL=embeddinggemma
```

`make up`으로 실행하는 장비에서는 위 세 값을 API·worker 환경변수로 Git 제외 파일 `infra/local.compose.yaml`에 둔다. 이 파일이 있으면 `make up`·`ps`·`logs`·`down`이 마지막 Compose 파일로 함께 읽고, 없으면 기존 구성만 사용한다. `docker compose`를 직접 실행할 때는 `-f infra/local.compose.yaml`을 마지막에 붙인다.

예시 URL은 호스트에서, 예시 Graphify 경로는 backend 컨테이너에서 사용하는 값이다. 컨테이너에서는 전용 네트워크에서 해석되는 임베딩 서비스 주소를 지정한다. 셋을 모두 비워 두면 기존 코드 분석으로 동작한다. Graphify는 스냅샷 작업마다 임시 디렉터리에서 실행한다. API 키를 상속하지 않는 환경에서 `--code-only`와 `GRAPHIFY_BACKEND=none`으로 실행해 LLM을 호출하지 않는다. `graphify install`은 실행하지 않는다.

기존 Gortex 인덱스를 사용한 DB에는 `enable-source-knowledge`를 다시 실행한다. `gortex_version` 컬럼의 이름을 `graph_version`으로 바꾸며 데이터는 보존한다. 분석 버전이 바뀌므로 저장소를 다시 분석하고, 새 스냅샷을 기획에 사용하려면 다시 게시한다. 같은 DB를 쓰는 모든 API·worker를 함께 갱신한다.

옵션 통합 테스트는 표준 테스트와 같은 mock 인증·AI 설정 및 별도 `studio_test` DB를 전제로 한다. pgvector가 설치된 해당 DB를 지정하고, `PRJ/backend`에서 `STUDIO_TEST_GRAPHIFY=/절대경로/graphify uv run --frozen pytest -q tests/test_source_knowledge.py`를 실행한다. 테스트는 임베딩 결과를 대체한다.
