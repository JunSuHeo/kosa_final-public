# H-PlanIT (에이치플래닛)

REA로 매니패스트의 공개 JavaScript를 분석하고 로그인된 편집기의 동작을 관찰한 뒤, 소스 재사용 없이 새로 만든 AI 기획 작업 공간이다. 이전 구현은 별도 보관했다.

업무 선택 → 대화에서 짧은 업무 초안 확인·수정 → 명시적 상세 기획 작성 → 기획 내용·기능 상세·업무 흐름·화면 시안 → 현업 확인본·내보내기를 연결한다. 업무 대화는 쉬운 말로 진행하며 대상과 변경 내용이 명확하면 먼저 초안을 제공한다. ‘상세 기획 만들기’를 누르면 AI가 미정인 업무 동작을 초안 가정으로 정리하며 추가 질문 없이 생성한다. 실제 생성은 OpenRouter/OpenAI의 서버 API를 사용한다. REA는 개발 중 조사 도구이며 서비스 실행에는 필요하지 않다.

## 실행

팀 개발용 Supabase 환경과 공용 명령은 [루트 팀 개발 가이드](../README.md)를 참고한다. 아래 명령은 `PRJ/`에서 실행한다.

Docker Desktop과 [Ollama](rules/infra.md#ollama-준비)가 필요하다. 처음 설치할 때 예제에서 로컬 환경 파일을 만든다.

```sh
test -f .env || (umask 077; cp .env.example .env)
# 아래 Supabase 연결 절차로 .env.supabase 및 스키마·계정을 먼저 준비한다.
cd ..
make up
make ps
```

기존 체크아웃을 갱신할 때는 추적 해제 전에 로컬 `.env`를 안전한 위치에 백업한다. 공용 설정이 필요하면 예제에서 다시 만들고 현재 발급된 값으로 채운다.

- 웹/API: `make up` 출력 또는 `make ps`의 포트를 사용한다. 이 장비의 Supabase 앱은 웹 5178/API 8014다.
- DB: `.env.supabase`의 외부 Supabase PostgreSQL. 기존 로컬 DB는 자동 실행하거나 이전하지 않는다.
- `make up`은 서비스를 올리기 전에 관리 컨테이너(`manage`, `supabase-tools` 프로필)로 `python -m app.manage migrate`를 먼저 실행해 아직 적용하지 않은 migration을 `.env.supabase`의 DB(`MIGRATION_DATABASE_URL`, 없으면 `DATABASE_URL`)에 적용한다. 공유 DB를 쓰면 한 사람의 `make up`이 모두에게 적용되므로, 롤아웃 순서가 필요한 migration(011·012 등)은 [명시적 마이그레이션 절차](docs/supabase-transition.md)를 먼저 확인하고 `main`에 반영한다.
- 소스: `frontend/`, `backend/app/`, `backend/migrations/`, `prompts/`

`.env.example`은 공통 설정과 격리 백엔드 테스트용 mock 값을 제공한다. 브라우저 앱은 `.env.supabase`와 Supabase Compose 구성으로 실행한다. mock 인증은 백엔드 격리 검사 전용이며 브라우저 계정 저장소는 사용하지 않는다.

## Supabase PostgreSQL 연결

1. Supabase 프로젝트의 **Connect → Session pooler**에서 포트 `5432` 연결 문자열을 복사한다. 실행 환경에서 직접 접속이 가능하면 **Direct connection**도 사용할 수 있다. worker가 PostgreSQL 세션 잠금을 사용하므로 **Transaction pooler**는 사용하지 않는다. [Supabase 연결 가이드](https://supabase.com/docs/guides/database/connecting-to-postgres)
2. 예제를 복사해 `.env.supabase`를 준비한다.

   ```sh
   test -f .env.supabase || (umask 077; cp .env.supabase.example .env.supabase)
   ```

3. `MIGRATION_DATABASE_URL`은 스키마를 관리하는 계정에, `DATABASE_URL`은 `studio_runtime`을 상속하는 전용 실행 계정에 연결한다. 연결 문자열은 비밀번호를 URL 인코딩한 뒤 작은따옴표로 감싸고 `sslmode=require`를 지정한다. API와 worker는 시작할 때 마이그레이션을 실행하지 않는다.
4. 인증 값과 명시적 마이그레이션, 초기 관리자 생성, 데이터 이전의 전제는 [Supabase 전환 안내](docs/supabase-transition.md)를 확인한다. 운영에 적용하기 전에 별도 DB와 테스트 계정으로 검증한다.

2026-11-20 이 체크아웃에서 관리형 Supabase 연결을 검증했다. 기존 로컬 DB와 별도로 새 스키마·전용 실행 계정·초기 `admin`을 구성했으며 데이터 이전은 수행하지 않았다. 초기 비밀번호는 Git 제외 파일 `.env.supabase.admin-password`에 저장한다. 검증 앱은 다음 명령으로 실행하며 웹은 `http://localhost:5178`, API는 `http://localhost:8014`다.

```sh
STUDIO_COMPOSE_PROJECT=planning-studio-supabase STUDIO_API_PORT=8014 STUDIO_WEB_PORT=5178 APP_ENV=local AI_MODE=mock \
  docker compose --env-file .env --env-file .env.supabase \
  -f compose.yaml -f infra/supabase.compose.yaml up --build -d api worker web
```

worker는 기본 1개로 실행한다(공유 Supabase의 연결 상한 15 안에 머물도록). 이때 업무대화 뒤 초안 미리 생성이 실행 중이면 다른 사용자의 기획 작업이 그 미리 생성이 끝날 때까지 기다릴 수 있다. DB 연결 여유가 있는 환경에서 여러 사용자의 작업을 동시에 처리하려면 `.env`에 `STUDIO_WORKER_REPLICAS=2`처럼 늘린다. 업무 대화 시작은 각 worker의 별도 스레드가 처리하므로 worker가 하나여도 긴 기획 작업 뒤에서 기다리지 않는다. 연결 상한과 되돌리는 방법은 [worker 여러 개 실행](rules/infra.md#worker-여러-개-실행)을 따른다.

실제 DB·인증과 mock AI를 사용한 검증 결과 및 제한은 [Supabase 실계정 검증](docs/supabase-verification.md#관리형-supabase-연결-검증-2026-11-20)에 기록한다. 재실행에는 이 장비의 Git 제외 설정 파일이 필요하다.

업무 대화(`business.v7`)와 첫 상세 기획(`business.v8`)은 migration `016_planning_queue.sql`이 필요하다. 외부 DB에서는 API와 worker를 갱신하기 전에 관리 계정으로 migration을 적용한다. 같은 DB를 쓰는 배포의 적용 순서와 롤백 조건은 [기획 작업 대기열 배포](rules/infra.md#기획-작업-대기열-배포)를 따른다.

## 실제 AI

서버 `.env`에서 설정한다. 키를 프런트엔드 또는 `VITE_*` 변수에 넣지 않는다.

```dotenv
APP_ENV=local
AUTH_MODE=supabase
AI_MODE=live
LLM_PROVIDER=openrouter
OPENROUTER_MODEL=openai/gpt-6.1-sol
OPENROUTER_API_KEY=서버에서만_사용할_키
```

기존 `LLM_API_KEY`와 `LLM_MODEL`도 지원하며 공급자별 키/모델보다 우선한다. 공급자를 바꿀 때 일반 키와 모델도 함께 변경한다. OpenAI는 `LLM_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL`을 사용한다.

```sh
cd .. && make up
```

실패한 실제 호출을 mock으로 대체하지 않는다. 실행에 AI 모드·공급자·모델을 고정하며, 설정을 바꾼 뒤 이전 실행을 이어서 처리하지 않는다. 실제 모델 출력은 서버에서 JSON schema와 항목 연결을 검증한다. 연결 오류의 보정은 최대 한 번이다.

## 사용

대화 입력창은 기본 두 줄 높이이며 안내는 입력창 안의 모델 표시 옆에 표시한다. 업무 정리는 오른쪽에서 확인한다. 새 확인 질문은 굵은 주제 제목과 별도 설명 문단으로 구분하고, 설명이 없는 기존 질문은 원문을 보통 굵기로 표시한다.

1. IT 담당자는 **업무 연결 설정**에서 저장소를 등록하고 분석한다. 확인 가능한 색상·글꼴·간격·공통 배치를 보완하고 코드 사용 범위와 AI 공급자/모델을 확인한 뒤 **업무 게시**를 누른다. 기존 등록 업무도 처음 한 번 게시해야 홈에서 선택할 수 있다. 배정 권한이 있는 소유자는 같은 화면의 **유저 배정**에서 사용할 계정을 선택하고 **배정 저장**을 누른다.
2. 현업은 홈에서 업무와 기획 유형(신규 기능/기존 기능 개선/업무 프로세스 변경)을 선택하고 **기획 시작하기**를 누른다. 처음 업무 설명을 보낼 때 기획 작업이 저장된다.
3. 현재 업무, 불편한 점, 원하는 변화와 업무 규칙을 AI와 대화한다. 대화만으로 산출물을 자동 생성하지 않는다.
4. **기획 초안 만들기**를 누르면 기획 내용·기능 상세·업무 흐름·화면 시안을 만든다. 시안 요소를 선택하면 이름 태그가 대화에 연결된다.
   현재 탭에서 요청한 첫 초안이 준비되면 AI 추가 질문의 적절성을 묻는 팝업이 한 번 열린다. 평가는 선택사항이며 닫기·ESC·건너뛰기로 제출 없이 닫고 초안 확인과 저장을 진행할 수 있다. 배경 클릭으로는 닫히지 않으며 평가 저장 중에는 닫기를 막는다.
5. 초안을 검토한 뒤 바꿀 내용을 입력하고 **AI 수정 요청**을 누른다. AI는 추가 질문 없이 수정안을 만들며 횟수 제한은 없다. 실패·취소 시 이전 초안이 남는다.
6. **내용 확인**에서 기획 내용·담당자와 처리 순서·업무 흐름·화면 시안을 본다. **내용 보기**는 현재 초안의 해당 항목을 강조하고, AI 수정이 가능하면 **이 내용 수정하기**로 요청을 작성한다. 모바일은 **확인 안내로 돌아가기**로 복귀한다. 수정안은 마지막 확인본과 달라진 내용을 먼저 안내한다. 연결 오류는 직접 확인하고 수정해야 저장할 수 있다.
7. **현업 확인본 저장**은 버전을 보관하는 기능이며 IT 최종 승인을 의미하지 않는다. 확인본의 Markdown/JSON을 내보낼 수 있다.
8. 기록에서 이전 확인본을 조회하고 복원 수정안을 만들 수 있다. 좁은 화면은 **대화/산출물** 전환과 **기획 도구** 메뉴를 사용한다.

산출물은 상단 탭과 버전·행동 두 줄로 확인한다. `초안 · 미확정`의 **내용 확인**에서 검토한 뒤 확인본을 저장한다. 확인본을 선택하면 **내보내기**가 표시된다. 업무 안내와 작성률·항목 수는 본문 공간 확보를 위해 표시하지 않는다.

**업무 흐름** 조회는 저장된 순서를 바탕으로 카드를 왼쪽에서 오른쪽으로 자동 정리하며 긴 제목과 연결 조건을 여러 줄로 표시한다. 화면 배치는 저장된 기획 데이터를 변경하지 않는다. 큰 순서도는 **전체 보기**로 확인하고 **100% 보기**로 선택한 단계(없으면 첫 단계)를 읽는다. 직접 편집에서는 기존 저장 좌표와 카드 드래그 배치를 유지하고 **수정 내용 확인**을 통해 수정안을 만든다.

배정된 USER/DEVELOPER는 홈의 **프로젝트 기획**에서 프로젝트를 고르고 기획을 읽기 전용으로 본다. 확인본이 있으면 최신 확인본을 먼저 열며, **보기**에서 이전 확인본이나 **작성 중** 초안으로 바꿀 수 있다. USER가 자기 기획을 고르면 작성 화면이 열린다. 대화는 작성자만 볼 수 있다. DEVELOPER는 **전체 현업 확정본**에서 배정과 관계없이 현업이 확정한 기획을 열면 **IT 상세 검토**로 바로 이동한다. 개발자는 최신 확정본에서 다섯 역할의 분석과 명세 보완·검증, 개발명세서 최종 확정을 진행한다. 배정을 해제하면 배정으로 열람하던 초안의 접근 권한은 사라진다. 열린 화면은 창을 다시 활성화할 때와 30초마다 접근을 확인한다.

현업 확인본을 저장하면 worker가 버전별 API 명세를 만든다. 배정된 DEVELOPER만 확인본의 **API 명세** 탭에서 볼 수 있다. 명세가 없거나 생성에 실패하면 직접 생성할 수 있지만, 코드 전송에 동의한 모델과 현재 모델이 다르면 생성할 수 없다. 업무에 연결된 기획의 확인본을 저장할 때마다 AI 비용이 든다(mock 모드 제외).

"분석된 코드의 정적 선언과 경로 일치"는 저장된 분석 파일의 정적 선언에서 HTTP 메서드와 전체 경로가 맞는다는 뜻이다. 동적 등록(mount 접두사 등)·분석에서 빠진 파일·설정 접두사는 확인하지 않으며 요청·응답과 실제 동작도 확인하지 않는다. 변경 제안(modify)은 서버가 현재(변경 전) 경로만 검사하며 변경 후 경로는 확인하지 않으므로 "현재 경로만 분석된 코드의 정적 선언과 일치"로 표시한다. XML로 설정한 Spring MVC, Spring Boot, FastAPI를 지원하며 세부 조건은 [백엔드 안내](rules/backend.md#api-경로-확인)에 있다. 큰 저장소는 **분석 우선 경로**에 컨트롤러와 웹 설정 폴더를 입력한다.

**배포 안내:** 이 기능을 배포하면 이미 업무에 배정된 USER도 같은 업무에 있는 동료의 기존 기획과 작성 중인 초안을 볼 수 있다. 배포 전에 업무별 배정을 확인한다.

**롤아웃·롤백 절차(실행한 기록이 아니라 지켜야 할 절차):** 009 migration 뒤 seed가 DEVELOPER 정책 행을 저장하므로 이전 API는 DEVELOPER 정책을 읽다 오류(로그인·갱신·`/api/auth/me`·권한 검사 요청이 500)가 난다. Supabase 환경은 `AUTO_MIGRATE=false`라 migrate를 따로 실행한다.

- 롤아웃: 이전 API·worker·web을 중지하고 migrate(009와 010)를 실행한 뒤 새 API·worker·web을 함께 시작한다. 이전 API가 서비스 중일 때 migrate하지 않는다. 010의 `studio_api_specs`는 새 API가 승인 시 기록하므로 새 API 시작 전에 적용돼 있어야 한다.
- 011(`studio_api_specs.evidence_pack`, 한 번 저장한 묶음 변경을 막는 트리거, 프로젝트·publication의 코드 전송 동의 범위 열): migration은 파일 이름으로 한 번만 적용되므로(`studio_schema_migrations`), 병합 전 이 기능 브랜치의 이전 커밋으로 011을 적용한 로컬·검증 DB는 동의 범위 열이 없다. 그런 DB는 다시 만든다(서비스 DB에는 적용된 적 없음). 010과 같은 순서로 이전 API·worker를 중지한 뒤 적용하고 새 API·worker를 시작한다. 새 코드는 이 열을 읽으므로 011 없이 시작하면 명세 처리와 조회가 실패한다. 열은 nullable이라 기존 행은 그대로 읽힌다(결과에 `retrieval` 없음). 롤백 시 이전 API·worker는 이 열을 무시하므로 열·트리거·저장된 묶음은 삭제하지 않고 둔다. 011 이전에 동의한 프로젝트·publication은 동의 범위가 비어 있어 API 명세에 기본 근거만 쓴다(저장된 묶음이 있어도 같다). 추가 발췌를 쓰려면 업무를 다시 게시하고(게시 확인 화면의 새 문구로 동의) 새 기획을 시작한다. 게시·생성 요청은 미리보기의 `consent_scope`(게시는 `model`도)를 함께 보내야 하며, 현재 서버 값과 다르면 409다(이전 화면을 연 탭은 미리보기를 다시 받아야 한다). 이전 코드로 만든 명세는 묶음 없이 만들어지며, 다시 새 코드로 올리면 저장된 묶음이 있는 행은 그 묶음을 재사용한다. 데이터 이전(`app.transfer`)은 대상에만 있는 nullable·기본값 없는 열을 NULL로 비교하고, 그 밖의 구조 차이는 dry-run에서 중단한다.
- 012(`studio_reviews.evidence_pack`, 한 번 저장한 검토 묶음 변경을 막는 트리거): 011과 같은 순서로 이전 API·worker를 중지한 뒤 적용하고 새 API·worker를 시작한다. 새 worker는 이 열을 읽으므로 012 없이 시작하면 역할 검토 처리가 실패한다. 동의 범위가 `plan+stage_packs.v2`로 바뀌어 이전 화면을 연 탭의 게시·생성은 409로 거절되며 미리보기를 다시 받아야 한다. `plan+api_spec_pack.v1`로 동의한 프로젝트·publication은 API 명세 묶음만 쓰고, 구현 계획 묶음(`IMPLEMENTATION_EVIDENCE_PACK`, 기본 true)·역할 검토 묶음(`REVIEW_EVIDENCE_PACK`, 기본 true)은 새 문구로 업무를 다시 게시한 뒤 시작한 기획부터 적용된다. 새 문구는 코드 발췌와 이를 바탕으로 AI가 작성한 구현 계획·검토 결과가 같은 AI 공급자의 이후 단계 호출(기획 보강·검토·수정)에 포함될 수 있음도 알린다. 롤백 시 열·트리거는 그대로 둔다(이전 코드는 무시). 이전 코드는 snapshot의 `implementation_evidence`를 모르는 `Snapshot` 모델로 검증하므로, 묶음이 저장된 초안·확정본을 이전 코드로 직접 편집할 수 없다. 다만 이전 worker·API가 만든 수정안과 확정본에는 묶음이 빠질 수 있다. 새 코드는 그런 수정안을 승인할 때 현재 확정본의 묶음을 붙인다. 롤백 중 이전 코드로 승인된 확정본은 묶음 없는 기획으로 다룬다(다음 생성 job이 새 묶음을 만든다). 역할 검토 결과는 묶음 인용문 없이 저장되므로, 이전 API로 조회해도 묶음 원문은 나가지 않는다(이전 화면에서는 해당 근거의 인용문이 비어 보인다).
- 롤백: 새 서비스를 중지한다. 이전 API는 DEVELOPER 계정을 처리하지 못하므로 관리자가 해당 계정의 처리 방법을 명시적으로 결정한다(작성 권한이 생기는 USER1/USER2로 임의 변환 금지). DEVELOPER 정책 행을 백업한 뒤 삭제하고 이전 API를 시작한다. 넓힌 CHECK 제약은 그대로 둔다. 추가된 `studio_api_specs` 테이블과 행은 삭제하지 않고 그대로 둔다.

계정·권한은 서버 계정 API와 DB로 관리하며 비밀번호 검증은 Supabase Auth가 담당한다. IT 최종 승인은 후속 범위다. 업무 연결은 소유자가 준비·게시하고 계정별로 배정한다. 관리자는 다른 계정의 기획을 열람하지 않는다. 코드 변경은 5분 간격으로 백그라운드 확인하며 기존 기획의 코드 기준을 자동 교체하지 않는다.

유저 배정의 체크 변경은 **배정 저장**을 눌러야 반영된다. **변경 취소**는 마지막으로 확인한 서버 배정으로 되돌린다. 업무를 전환하면 저장 전 선택은 초기화되며 저장 중에는 업무 선택과 헤더 이동을 잠근다. 일부 저장이 실패하면 성공 항목은 유지하고 실패 항목의 선택을 보존하므로 다시 저장할 수 있다. 선택 후 비활성화된 계정도 실패 결과에 이름을 남기며 **선택 취소**로 해당 항목만 제거할 수 있다. **저장 결과 확인 필요**가 표시되면 **배정 다시 조회**로 서버 상태를 확인한 뒤 계속한다. 배정 해제 후에도 기존 문서와 확인본은 보존한다. 기존 별도 업무 배정·계정 관리 화면은 체크 즉시 저장 방식을 유지한다.

새로고침과 재접속 후에도 프로젝트·질문·메시지·proposal·확정본이 PostgreSQL에 유지된다. worker 재시작은 저장된 단계부터 재개한다. DB 결과는 중복 생성하지 않지만, 저장 직전에 중단된 외부 모델 호출은 다시 일어날 수 있다.

## 인증

실제 인증은 `AUTH_MODE=supabase`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_JWT_AUDIENCE`로 설정한다. 서버에 등록된 계정의 ID와 비밀번호로 로그인한다. 서버는 계정 관리에 `SUPABASE_SERVICE_ROLE_KEY`를 사용한다. 서버는 JWKS와 RS256/ES256 서명, issuer/audience/sub/iat/exp를 확인한다. 서버 인증 구현은 만료된 토큰을 갱신하고 갱신에 실패하면 로그인 화면으로 이동한다. 회원가입·조직·초대는 이번 범위에 없다.

로컬 테스트 계정은 `admin`(ADMINISTRATOR), `user1`(USER1), `user2`(USER2), `developer1`(DEVELOPER)다. 명시적 관리 명령으로 구성하며, 앱 시작이나 브라우저 진입 시 자동 생성·초기화하지 않는다. admin의 기존 내부 ID와 기획 소유권을 유지하고 일반 계정에는 서버가 고유 ID를 발급한다. 브라우저 목업의 계정 ID·비밀번호 검증값은 이전하지 않는다.

```sh
docker compose --env-file .env --env-file .env.supabase \
  -f compose.yaml -f infra/supabase.compose.yaml run --rm manage seed-test-accounts
```

비밀번호는 대화형 입력 또는 읽기 전용으로 마운트한 파일의 `--password-file`로 전달한다. 명령은 `APP_ENV=local`, `AUTH_MODE=supabase`에서만 허용한다. 기존 계정은 유지하고 없는 계정만 생성하며 역할·활성 상태가 다르면 오류로 중단한다. 기존 비밀번호도 바꾸려는 경우에만 `--reset-passwords`를 붙인다. 이 장비의 세 계정은 사용자 지정 공통 테스트 비밀번호로 구성하며 관리자 비밀번호 파일도 Git 제외 상태로 유지한다.

관리자의 왼쪽 위 메뉴에서 **계정 관리 / 역할·권한 설정 / 변경 이력**을 연다. 계정 등록·이름/역할/상태 변경·비밀번호 재설정·게시 업무 배정을 지원하며 마지막 활성 관리자는 보호한다. 업무는 연결 소유자가 게시한 뒤 배정하고, 사용자는 배정된 업무로 본인 기획을 만든다. 배정을 해제해도 기존 문서와 확인본 내보내기는 유지되지만 새 AI 요청은 차단된다.

`frontend/src/accounts/types.ts`의 비동기 `AccountService`는 서버 구현만 사용한다. `studio_accounts`는 계정·역할·활성 상태를, `studio_role_permissions`는 역할별 권한을, `studio_auth_sessions`는 세션 버전과 해제 상태를, `studio_audit`는 변경 이력을 저장한다. 비밀번호 검증은 Supabase Auth가 담당하며 앱 테이블(DB)에는 비밀번호·검증값을 저장하지 않는다. 브라우저의 sessionStorage(탭 수명)에는 서버 세션 토큰·만료 시각, 계정 요청 재시도용 작업 ID와 그 작업 키(생성은 로그인 ID·이름·역할, 재설정은 대상 계정 ID), 같은 탭의 업무 임시 입력(`drafts.ts`), GitHub 연결 폼 입력(`githubConnection.ts`, 승인 복귀 때 삭제)을 보관한다. 계정 생성·재설정을 재시도할 때 입력한 비밀번호 원문은 같은 입력인지 비교하려고 페이지 메모리(모듈 변수)에만 남는다. 요청이 성공하거나 서버가 작업 대체(`account_operation_superseded`)로 거절하거나 명시적 로그아웃·페이지 새로고침(닫기)을 하면 사라지며, 그 밖의 실패 뒤와 인증 만료만으로는 지워지지 않는다. 다만 성공·작업 대체 정리(`forget`)는 sessionStorage 작업 ID 갱신이 먼저이고 이 쓰기가 실패하면 메모리 삭제 전에 예외가 나 원문이 남을 수 있으며, 로그아웃도 세션·작업 ID의 저장소 정리를 먼저 하므로 저장소 작업이 실패하면 메모리 정리에 이르지 못할 수 있다. localStorage·sessionStorage 등 브라우저 영속 저장소에는 비밀번호와 검증값을 저장하지 않는다. 과거 브라우저 목업 계정·세션은 초기화 시 제거한다. 역할·사용 상태·비밀번호 변경은 서버 세션을 해제하며 권한 정책은 서버 요청마다 검증한다.

업무 배정 API는 `GET /api/sources/{id}/assignments`, `PUT/DELETE /api/sources/{id}/assignments/{account_id}`다. actor는 인증 토큰에서만 가져오며 대상 account_id만 경로로 전달한다. `005_source_assignments.sql`은 배정 관계를 추가하고 프로젝트의 source-owner 복합 FK를 source FK로 바꾼다. 스냅샷·게시 기준·revision 불변성과 snapshot/source 복합 FK는 유지된다. 브라우저 사이트 데이터를 삭제해도 서버의 계정·정책·이력과 기획 데이터는 유지된다.

mock Bearer 인증은 격리 백엔드 테스트 전용이다. 브라우저 앱은 Supabase 인증을 사용한다. 모든 API는 서버에서 소유권을 검사한다. 인증 오류는 401, 없는/다른 소유자의 리소스는 동일한 404, 버전·멱등성 충돌은 409다.

개발 인계의 **개발명세서 최종 확정**은 개발 전 설계 검토 완료를 뜻한다. 현업 질문·업무 기준 변경 요청이 끝나면 발행할 수 있고(남은 IT 조치는 확정 때 추천안 그대로 반영된다), 개발 후 실행 검수는 별도 영역에서 통과·실패 결과를 기록한다. 실행 검수 대기·실패를 실제 동작 통과로 표시하지 않으며 발행 문서는 유지한다. 배포에는 migration `023_spec_executions.sql`이 필요하다.

## 검증

저장소 루트의 `make test`는 별도 PostgreSQL에서 백엔드 검사를 수행한다. 테스트 컨테이너는 `docs/spec`과 `frontend/tests`의 공용 fixture를 읽기 전용으로 마운트한다. 서비스 DB는 사용하지 않는다.

2026-11-10 이후 남은 작업과 실행 근거는 [작업 목록](docs/remaining-work.md), [평가 조건](docs/evaluation-plan.md), [3일 사용성 기록](docs/usability-log.md)에 정리한다. 실계정 로그인과 사람의 의미 품질 평가는 자동 테스트 결과와 구분한다.

Luna 실제 호출 재현(모델 사용료 발생, 전용 검증 프로젝트 생성):

```sh
python3 scripts/live_smoke.py --output docs/luna-live-smoke.json
python3 scripts/live_revision_smoke.py --input docs/luna-live-smoke.json --output docs/luna-live-revision-smoke.json
# 생성 결과의 project_id를 사용한다.
python3 scripts/live_review_smoke.py PROJECT_ID --output docs/luna-live-review-smoke.json
```

위 smoke는 새로운 실행 근거를 작성하므로 기존 증거를 보존하려면 다른 출력 파일명을 지정한다. 반복 평가는 고정된 6개 사례를 저장하고 완료된 사례는 건너뛴다. 관찰 시간 초과 시 job/review의 저장 상태를 확인하고 같은 사례를 이어서 관찰한다.

```sh
python3 scripts/evaluate_luna.py
python3 scripts/summarize_luna_evaluation.py
```

운영 검증은 제품과 다른 Compose 프로젝트·포트·볼륨에서 mock으로 실행한다. dump는 Git 제외 `.research/operations/`에 보존하고, 매 실행마다 별도 이름의 복원 DB를 만든다. `down`은 검증 컨테이너만 종료하며 볼륨은 보존한다.

```sh
STUDIO_COMPOSE_PROJECT=planning-studio-ops STUDIO_DB_PORT=54333 STUDIO_API_PORT=8012 STUDIO_WEB_PORT=5176 AI_MODE=mock AUTH_MODE=mock docker compose up --build -d db api worker
python3 scripts/verify_operations.py
python3 scripts/verify_proxy_recovery.py
STUDIO_COMPOSE_PROJECT=planning-studio-ops docker compose down
```

Luna 검증 프로젝트를 읽기 전용으로 화면 검사한다. 역할 검토가 완료된 프로젝트 ID가 필요하다.

```sh
cd frontend
E2E_BASE_URL=http://localhost:5174 LUNA_PROJECT_ID=PROJECT_ID npx playwright test tests/luna-usability.spec.ts --output=test-results-live/luna
```

Backend는 서비스 DB와 다른 `studio_test` PostgreSQL에서 실행한다.

```sh
docker compose --profile test run --build --rm test
```

GitHub Issue 승인 워크플로에서는 같은 백엔드 pytest를 Linux Bubblewrap 또는 macOS `sandbox-exec` 안의 일회성 `studio_test` DB로 실행한다. `workflow/config/projects/prj.json`의 백엔드는 모든 승인 실행에서 필수 검사다. Actions는 기준 브랜치의 `backend/uv.lock`으로 캐시를 준비하고 실제 검사는 오프라인으로 실행한다. 러너에 시스템 PATH의 `uv`, Python 3.12 이상, PostgreSQL 서버·클라이언트 도구가 필요하다. macOS Homebrew의 versioned PostgreSQL 경로도 지원한다. 설치와 macOS 실제 capability 검증은 러너에서 별도 확인하며, 상세 준비 조건과 opt-in 통합 검증은 [워크플로 실행 안내](../workflow/runtime/README.md#독립-테스트-설정과-실행)를 따른다. 서비스 DB와 모델 키를 테스트에 사용하지 않는다.

이 승인 워크플로는 테스트 실패·시간 초과·실행 불가를 이슈 댓글에 기록하고 검토용 일반 PR 게시를 진행한다. `pr_policy.allow_pr_on_failure=true`, `publishing.draft=false`를 사용하며 검증 결과는 실패로 유지한다. `pr_policy.require_branch_protection=false`로 GitHub 보호 규칙이 없어도 게시하지만 저장소 식별·Push 권한·기준 SHA는 확인한다. 코드 생성 실패, 허용 경로 위반, 테스트 입력 변경 또는 검증 근거 손상은 게시를 차단한다. `/approve`는 구현 실행 승인이고 자동 병합은 하지 않는다.

Frontend 재현 설치와 빌드:

```sh
cd frontend
npm ci
npm run build
```

격리 E2E는 `PRJ/`에서 다음을 실행한다(저장소 루트에서는 `make e2e`). 실행마다 별도 Compose 프로젝트·DB volume·자동 할당된 루프백 포트를 사용한다. `infra/e2e.compose.yaml`의 테스트 전용 Auth가 ES256 JWT/JWKS를 제공하고 실제 API·DB 계정·권한 경로를 검증한다. 각 테스트는 전용 DB/Auth 상태를 초기화하며 실제 Supabase 키·DB와 모델은 사용하지 않는다. 종료 시 해당 실행의 컨테이너와 볼륨을 정리하고 실패 증거는 Git 제외 `.research/`에 보존한다.

기존 E2E 업무 fixture에는 승인된 원본 번들이 없어 테스트 전용 API가 `business.v7/v8`을 사용한다. 새 필수 결정과 원본 연결은 격리 PostgreSQL의 `test_business_readiness.py`에서 검증한다. 브라우저의 질문과 화면 전환은 `required-planning.spec.ts`와 `source-ui-runtime.spec.ts`에서 검증한다. 기본 E2E에는 생산계획 목록·등록 표의 열 추가와 게시된 MES 번들의 비고 표시명 변경을 확인하는 `mes-grid-preview.spec.ts`와 `mes-plan-labels.spec.ts`도 포함된다.

```sh
sh scripts/e2e.sh
```

실제 AI smoke는 localhost:8010의 명시적인 `AUTH_MODE=mock`, `AI_MODE=live` 환경에서만 실행한다. 실제 공급자 호출 비용이 발생하며, 검증용 프로젝트 한 개를 생성하고 승인하지 않는다.

```sh
python3 scripts/live_smoke.py
```

실제 수정까지 확인하려면 먼저 위 생성 smoke를 새로 실행한 뒤 다음을 실행한다. 검증 스크립트가 만든 이름의 프로젝트만 승인하고, 버튼 문구 하나의 수정 결과는 pending으로 남긴다.

```sh
python3 scripts/live_revision_smoke.py
```

자세한 결과와 미검증 범위는 [검증 기록](docs/verification.md)을 확인한다.

## 문서와 범위

- [관찰·REA 증거·분석 한계](docs/reverse-engineering.md)
- [새 데이터/API 계약](docs/spec/README.md), [OpenAPI](docs/spec/openapi.json), [Snapshot schema](docs/spec/snapshot.schema.json)
- [계약 변경 결정](docs/contract-decisions.md), [구현 상태](docs/implementation-plan.md)

실행 로그·원본 평가 자료·스크린샷·업무 저장소 검증 자료는 내부 보관 자료다. 팀원은 [환경 설정 예제](.env.example)와 [Supabase 연결 예제](.env.supabase.example)를 복사해 각자 환경 파일을 만든다. 서버 비밀은 권한 있는 팀원이나 배포 서버에 팀의 비밀 저장소를 통해 전달한다.

관리자·개발자는 확정본의 **내용 확인 → IT 상세 검토**에서 **전체 역할 분석**으로 개발자·기획자·보안·UI/UX·QA를 함께 실행하거나, 역할을 고른 뒤 **선택한 역할 분석**으로 하나만 실행한다. 선택 분석 이후 다른 미분석 역할을 추가하거나 전체 버튼으로 남은 역할을 실행할 수 있다. 완료 결과는 보존하며 실패한 역할은 **이 역할만 재시도**로 처리한다. 분석 중에는 새 역할 실행을 막는다. 역할마다 원문 근거·수정 제안·검수 기준을 보여주며 검토 결과는 기획을 자동 수정하지 않는다.

새 검토는 아래 공통 지침과 선택한 역할의 지침 하나를 함께 사용한다. 역할 문서는 검토 순서·판단 조건·지적 예시·판단 한계를 담는다.

- [공통 규칙](prompts/review.v3.md)
- [개발자](prompts/review.developer.v1.md), [기획자](prompts/review.planner.v1.md), [보안](prompts/review.security.v2.md), [UI/UX](prompts/review.ux.v1.md), [QA](prompts/review.qa.v1.md)

조합 버전은 `review.v2+roles.v3`(코드 기반은 `review.source.v2+roles.v3`)으로 기록한다. 역할 묶음 v3은 공통 규칙으로 `review.v3.md`(확인 방법 `verification_target` 선택 기준·동작 기준 수용 기준)를 쓰고, 보안은 `review.security.v2.md`, 나머지 역할은 v1 파일을 쓴다. `+roles.v2`로 저장된 검토는 공통 `review.v2.md`로, `+roles.v1`로 저장된 검토는 공통 `review.v2.md`와 v1 역할 파일로 재개·재시도한다. 기존 `review.v1` / `review.source.v1` 검토는 이전 지침으로 재개·재시도한다. 지침을 바꿀 때는 새 버전 파일과 조합 버전을 함께 추가한다. Docker는 프롬프트 디렉터리 전체를 이미지의 `/prompts/`로 복사하므로 배포 시 API·worker 코드와 모든 지침 파일을 같은 빌드에 포함한다. 저장된 완료 보고서는 다시 생성하지 않는다.

결제·공동편집·외부 공유·제품 MCP는 구현 범위에 포함하지 않았다. 파일 업로드는 업무 기획용 PDF에 한해 지원한다. 매니패스트의 백엔드·원본 프롬프트·DB를 복원했다고 주장하지 않는다.


역할 검토의 실제 모델 검증은 저장된 프로젝트를 대상으로 실행한다. 확정/수정안은 바꾸지 않으며 최대 다섯 역할의 호출 비용이 발생한다. 이미 검토한 동일 대상은 보관된 결과를 반환한다.

```sh
python3 scripts/live_review_smoke.py <project_id>
```

## 저장소 연결과 검증

**업무 연결 설정**의 **기준 프로젝트 등록**으로 GitHub URL과 브랜치를 등록하거나 허용된 로컬 저장소의 상대 경로를 입력한다. 로컬 저장소는 Git 메타데이터를 가진 일반 체크아웃을 지원한다. 대규모 저장소에는 `frontend/src`처럼 분석에서 먼저 읽을 경로를 지정할 수 있다.

로컬 분석을 사용할 때는 별도 읽기 전용 마운트를 연결한다. 마운트 대상에는 분석을 허용하는 저장소만 둔다.

```sh
STUDIO_REPOSITORY_HOST_ROOT=/절대경로/저장소모음 \
  docker compose -f compose.yaml -f infra/repositories.compose.yaml up --build -d
```

호스트에서 API와 worker를 실행할 때는 두 프로세스에 동일한 `LOCAL_REPOSITORY_ROOT`를 설정한다. GitHub 공개 저장소는 토큰 없이 읽을 수 있다. 수동 설정으로 비공개 저장소를 읽으려면 서버의 `GITHUB_USER_TOKENS`에 저장소 소유자의 H‑PlanIT 계정 ID(`studio_accounts.id`)별 읽기 전용 토큰을 매핑한다. `GITHUB_LOCAL_TOKEN`은 로컬 mock의 기본 웹 사용자 검증용이다.

### 업무 연결에서 GitHub 승인

1. [GitHub App을 등록한다](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app). Repository permissions에서 **Contents: Read-only**를 부여하고, 만료형 사용자 토큰을 활성화한다. Callback URL은 웹 서비스 주소 뒤에 `/github/callback`을 붙인다. 예를 들어 웹이 5178이면 `http://localhost:5178/github/callback`을 등록한다.
2. API·worker 서버 환경에 `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET`, `GITHUB_APP_CALLBACK_URL`, `GITHUB_APP_SLUG`, `GITHUB_TOKEN_ENCRYPTION_KEY`를 같은 값으로 설정한다. 암호화 키는 서버 Python에서 `python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'`로 생성해 서버 비밀 저장소에 보관한다. Supabase 구성에서는 [Supabase 마이그레이션 절차](docs/supabase-transition.md)로 `008_github_connections.sql`을 적용한 뒤 API·worker·web을 갱신한다.
3. **업무 연결 설정 → 기준 프로젝트 등록 → GitHub → GitHub 연결**에서 승인한다. 목록에 저장소가 없으면 **GitHub App 설치·저장소 권한 설정**에서 대상 저장소를 허용하고 목록을 새로고침한다. 저장소를 선택하면 기본 브랜치가 채워진다. 필요하면 브랜치를 수정하고 등록한다. 이미 등록한 비공개 저장소는 동일 소유자 계정에서 연결한 뒤 분석을 다시 시작한다.

GitHub App이 허용한 저장소 중 로그인한 GitHub 사용자가 접근할 수 있는 저장소가 표시된다. 토큰은 서버에서 암호화해 저장하고 API·worker가 만료 전에 갱신한다. 설정하지 않은 배포에서는 URL 직접 입력과 기존 서버 토큰을 사용할 수 있다.

분석을 시작하면 branch에서 확인한 커밋만 읽는다. 워킹 트리의 미커밋 변경은 상태에 표시한다. 분석에 포함하는 개별 파일 40KB, 최대 360개, 총 2.4MB, 모델 발췌 32KB를 상한으로 적용한다. GitHub 응답 다운로드에는 별도 바이트 상한을 두지 않는다. 응답을 메모리에 누적하므로 큰 파일 목록·커밋 변경 내역은 메모리와 다운로드 시간이 늘 수 있다. 로컬 저장소 분석에는 전체 60초 제한이 적용된다. GitHub 백그라운드 분석에는 전체 시간 제한을 두지 않으며 요청별 네트워크 타임아웃과 GitHub 읽기 한도를 적용한다. 읽기 상한·제외 규칙·민감 패턴에 해당하는 파일은 분석 결과에 사유를 기록한다. 등록과 분석은 저장소의 설치 스크립트와 애플리케이션을 실행하지 않는다.

업무 연결 설정에서 소유자가 허용 코드 범위와 AI 공급자/모델을 확인하고 게시한다. live 모델은 허용 범위 안에서 요청 관련 발췌를 전송하며, H-PlanIT은 고정 기준과 발췌를 기획·검토 기록에 보관한다. 게시 확인의 공급자/모델은 게시 시점 확인용이며, 이후 서버 AI 설정이 바뀌어도 게시 업무에서 대화를 시작할 수 있다. 이때 코드 발췌는 시작 시점의 현재 서버 공급자/모델로 전송되므로 공급자를 바꿨다면 전송 대상이 게시 때 확인한 곳과 다를 수 있다. 시작한 프로젝트는 그 시점 설정에 고정된다. 공급자에서의 처리와 보관은 해당 공급자 설정과 정책을 따른다. 민감 패턴 검사는 자동 필터이므로 비공개 저장소를 전송하기 전에 발췌를 검토한다.

**자료 → IT 전달자료**의 구현 지침에 현재·제안 동작, 적용·제외 범위, 근거, 구현 순서와 수용 테스트가 있다. 코드 변경은 백그라운드에서 확인하며, 새 스냅샷을 사용할 때는 업무 연결 설정에서 검토·게시하고 새 기획을 시작한다. 기존 확인본은 고정된 기준으로 계속 내보낼 수 있다. [API 계약](docs/spec/README.md) · [검증 기록](docs/verification.md)

## H-PlanIT 현업 개편 검증

가상 발주 업무 fixture만 사용한 PostgreSQL/브라우저 검증은 기존 명령과 같다. 시스템에 Chromium 실행 의존성이 필요하다.

```sh
cd frontend
npx playwright install --with-deps chromium
cd ..
sh scripts/e2e.sh
```

실제 모델 평가는 별도의 8013 API와 읽기 전용 `business-live-fixture` 저장소에서 실행한다. 외부 모델 호출 비용이 발생하며, 실제 업무 코드나 운영 데이터를 사용하는 명령이 아니다. 기존 결과를 보존하기 위해 새 출력 파일명을 지정한다.

```sh
python3 scripts/business_live_smoke.py --base-url http://localhost:8013 --output docs/business-live-smoke-new.json
```

이 검증은 명시적 초안 생성·현업 용어·선택 버튼 label만 수정·기준 디자인/확정본 보존을 기록한다. 사람의 현업 적합성 평가는 별도로 수행한다. [최신 계약](docs/spec/README.md) · [검증 기록](docs/verification.md).

승인된 변경안의 **구현 지침**에 현재·제안 동작, 적용·제외 범위, 근거, 구현 순서와 수용 테스트가 있다. **최신 코드 확인**으로 기준 커밋과 비교할 수 있다. 최신 스냅샷으로 이어가려면 **새 코드 기준으로 분기**를 사용한다. 기존 승인본은 같은 기준으로 내보낼 수 있다. [API 계약](docs/spec/README.md) · [검증 요약](docs/verification.md)

### 인증 안정화와 현업 이어하기 (2026-11-23)

업무 카드를 선택해 설명을 작성하고 대화를 정리한 뒤 초안을 만든다. 유형은 첫 설명의 선택사항이다. 전송 전 입력과 직접 편집은 같은 탭에 임시 보관되며 명시적 로그아웃 때 지운다. 일시적인 연결 장애는 로그인 만료와 구분해 재시도할 수 있다. 미전송 내용을 먼저 보낸 뒤 초안을 만들고 현업 확인본을 저장한 후 내려받는다. 목록은 답변·초안 확인·생성 실패 등의 다음 행동을 안내한다.

데스크톱에서 초안이 나오면 왼쪽 대화창의 기본 폭을 42%에서 30%로 줄여 생성 내용을 넓게 표시한다. 구분선으로 조절한 폭은 대화/산출물 단계별로 기억한다. 구분선을 더블클릭하면 업무 대화에서는 기본 폭으로 돌아가고, 내용 확인에서는 왼쪽 대화창이 최소 폭(25%, 최소 320px)으로 줄어든다. 카드에서 연 화면 시안은 기본 65%로 속성 패널을 제외한 미리보기 영역의 가로 중앙에 표시한다. 큰 시안은 스크롤로 확인하고 좁은 화면은 기존 대화/산출물 전환을 사용한다.

Compose API는 전용 nginx 네트워크만 신뢰하는 `app.proxy` 런처를 사용한다. Linux Docker의 네트워크 라우팅 정보를 전제로 한다. 운영/기존 서비스를 재시작하거나 실제 DB로 검증하지 않고 `make test`, `make e2e`의 일회성 환경으로 확인한다.

저장소를 분석할 때 Graphify 코드 그래프와 커밋 이력의 벡터 검색을 함께 쓰려면 [저장소 지식 인덱스 설정](rules/infra.md#저장소-지식-인덱스-선택-기능)을 참고한다.

### 정책 기반 초안과 모의 테스트

새 업무 대화의 초안 생성 시 합의사항·중요 충돌·검수 시나리오·시안 동작·의미 검토를 연결한다. 이후에는 사용자가 명시적으로 요청한 변경만 AI 수정안으로 만든다(횟수 제한 없음). 화면 시안에서 직접 가상 입력과 등록·상태 변경을 체험한다. 사용법과 제한·검증 명령은 [생성·모의 테스트](docs/planning-simulation.md)를 참고한다.

현재 모델의 실제 호출 품질·시간·비용과 남은 보완점은 [실제 모델 평가](docs/planning-live-validation.md)에 기록했다. 생성 완료와 체험 품질 통과를 구분하며, 운영 준비 완료로 판정한 결과는 아니다.

저장소의 업무 UI를 참고하는 시안 생성·분할 배치·모의 테스트 호환은 [저장소 업무 UI 시안 안내](docs/repository-ui-wireframes.md)를 참고한다. 기존 확인본은 자동 변환하지 않는다.

저장소 기반 새 시안은 고정 분석본의 화면·공통 컴포넌트·테마에서 확인된 구성과 스타일을 반영한다. 소스에서 확인한 값이 저장된 디자인보다 우선하며, 기존 기획은 해당 화면의 UI 개선 수정안을 생성한 뒤 검토·저장한다. 화면 하단에서 기존 화면 또는 공통 구성의 참고 여부를 확인한다. 동적 테마·메뉴·미확인 표현은 실제 화면과 다를 수 있다. [지원 범위와 v2 계약](docs/repository-ui-wireframes.md#원본-구성스타일-반영-v2).

## PDF로 업무 설명하기

최초 업무 설명과 대화 입력에서 **PDF 첨부**를 선택한다. PDF만 보내도 된다. 최대 3개, 각각 10MB·30쪽이며 스캔·표·도식도 분석한다. 원본과 분석은 기획에 보관하고 후속 대화에서 재사용한다. [API·파일 보관·백업·검증 안내](docs/pdf-planning.md).

## MES 원본 화면 준비

StandardMES 관리자 웹 `mes_fe`는 원본 준비 완료와 새 업무 게시 후 대화를 시작한다. [계약·검증 범위](docs/spec/native-ui.md)를 확인한다. 모델·인증·기존 revision은 변경하지 않는다.

기존 환경에는 migration **014_native_ui.sql**을 먼저 명시적으로 적용한다. Supabase 관리 컨테이너는 `run --rm manage python -m app.manage migrate`로 실행한다(기존 Compose 옵션·관리 프로필 필요). 이후 `make up`은 API·일반 worker·web과 함께 `ui-builder`(DB 큐 조정), `ui-executor`(서비스 키·DB·PDF 볼륨 없는 원본 빌드), `native-ui`를 실행한다. 원본 UI는 기본 `http://localhost:5191`이며 Studio와 다른 origin이어야 한다. 포트 변경 시 NATIVE_UI_PORT/NATIVE_UI_URL을 함께 맞춘다. 수동 Compose 실행은 기존 파일에 `-f infra/native-ui.compose.yaml`을 추가한다. 특정 호스트 번들 폴더는 필요하지 않다.

`studio-native-ui`는 API/nginx 읽기 전용·ui-builder 쓰기 전용의 영속 번들 볼륨이다. `studio-ui-work`는 조정 worker와 키 없는 실행기만 사용하는 작업 볼륨이다. 실행기는 검증된 package/lock hash·개발자 소유 설정만 사용하고 전체 화면·원본 비교를 통과한 결과만 조정 worker가 영속 번들로 복사한다. 준비 작업은 1개씩 실행하며 작업당 15분 후 자식 프로세스 그룹을 종료한다. 지원되지 않는 어댑터/의존성은 개발자 구현 대기로 표시한다.

백업은 쓰기·worker·빌드 실행기를 멈추고 DB와 `studio-native-ui`를 같은 시점으로 보관한다. DB 이전 목록에 `studio_ui_preparations`를 포함하며 파일 볼륨은 별도로 복사한다. 복원 시 preparation UUID 디렉터리와 bundle/catalog hash를 보존한다. 볼륨 없이 DB만 복원하면 기존 원본 시안은 명시적 오류로 표시하고 게시/새 대화를 막는다. 작업 볼륨은 미완료 준비를 재개하려면 함께 복원하고, 완료 번들의 열람만 복원할 때는 필요하지 않다. 기존 번들·승인 revision을 지우거나 새 기준으로 덮어쓰지 않는다.

같은 공유 DB를 쓰는 팀원은 게시된 업무(greating·StandardMES 등)의 원본 UI를 다시 빌드하지 않고 저장소에 커밋된 `infra/native-ui-bundles.tgz`로 받는다. `git pull` 후 `make up`이 스택을 올린 뒤 이 파일을 자동으로 가져온다. 가져오기에 실패하거나 건너뛴 대상(예: 그 준비 행이 없는 DB)이 있으면 경고만 출력하고 `make up`은 계속한다. 새 원본 UI를 승인(재빌드)한 사람은 `make ui-bundles-export`(기본 `FILE`이 이 경로)로 다시 내보내 커밋한다. 이 저장소는 공개이므로 이 파일에는 공개 소스 저장소의 번들만 넣는다. 다른 파일은 `make ui-bundles-export FILE=...`·`make ui-bundles-import FILE=...`로 주고받는다. 대상은 현재 게시본과 지난 게시본(프로젝트가 시작할 때 고정한 게시본) 모두의 준비 완료(`ready`) 번들이다. 내보내기는 대상마다 `exported`·`missing`(로컬 번들 없음)·`invalid`(파일 해시가 DB bundle_hash와 다름)를 stderr에 표시하고(지난 게시본은 `(past)`를 붙인다), missing·invalid는 파일에 넣지 않는다. 지난 게시본의 missing은 다른 컴퓨터에만 있을 수 있어 실패로 보지 않는다. 현재 게시본의 missing·invalid나 지난 게시본의 invalid(이 컴퓨터의 번들이 손상됨)가 하나라도 있으면 실패(exit 1)로 끝나며 `FILE`을 만들지 않고 일부만 담은 `FILE.part`를 남긴다. 가져오기는 manifest의 preparation UUID·bundle_hash가 DB 행과 같고 압축 해제 결과의 해시도 같을 때만 설치한다. 이미 있는 디렉터리는 해시가 같으면 건너뛰고 다르면 거부하며 덮어쓰지 않는다. 재실행해도 결과가 같다.


## 모든 저장소의 원본 UI 준비

admin(IT)의 새 **업무 연결**에서 저장소를 등록하면 웹 앱 후보를 탐지한다. 대상 앱과 원본 코드 전송 범위를 확인하고 어댑터 준비를 시작한다. 서비스에서 코드·빌드 명령·합성 자료·원본 비교 이미지를 검토하고 **검토 승인하고 원본 UI 활성화**를 누른 뒤 업무를 게시한다. 일반 사용자는 게시된 업무에서 기획을 시작한다. 기존 MES 원본 어댑터는 재사용하며 과거 기획을 덮어쓰지 않는다. [공통 계약·제한·API](docs/spec/repository-native-ui.md).

배포 전 API/worker를 중지하고 관리 컨테이너의 `python -m app.manage migrate`로 **015_ui_activation.sql**을 적용한다. 이후 `make up`은 원본 수집/모델 coordinator와 기존 MES 실행기 외에 `ui-dependencies`와 네트워크 없는 `ui-adapter-executor`를 시작한다. 서비스 키·DB·PDF·Docker socket은 두 실행 서비스에 주지 않는다. API는 검토 이미지를 위해 `studio-adapter-work`를 읽기 전용으로 사용한다. 수동 Compose 실행에도 native-ui overlay와 두 서비스를 포함한다. 새로운 UI server 설정은 `infra/native-ui.nginx.conf.template`이다.

기존 non-MES 연결은 원본 준비/IT 승인을 완료하고 다시 게시해야 새 대화를 시작한다. 이전 작업·확정본·내보내기는 보존한다. 코드/어댑터/검증이 같은 결과는 재사용하며, 미지원 실행 환경·누락 화면은 이유와 재시도를 표시한다. 비교/검토를 통과하지 않은 원본을 기본 시안으로 대체하지 않는다.

백업은 쓰기와 모든 worker/수집기/실행기를 멈춘 뒤 DB·`studio-native-ui`·`studio-adapter-work`를 같은 시점에 보관한다. DB에는 준비/승인/런타임 capability 키도 포함돼야 한다. 환경 파일과 실제 키는 별도의 기존 비밀 보관 절차를 유지한다. 분리된 DB/Compose에서 검증한 후 적용하며, 실제 실행 결과와 미확인 항목은 검증 문서를 따른다.

바닐라 JavaScript SPA도 새 준비부터 `ui.adapter.v2`로 원본을 한 번 초기화하고 원본 라우터로 이동한다. 가상 location/history는 실제 서명 URL을 유지하며 외부 이동을 차단한다. 해체 함수가 없다는 이유만으로 미지원 판정하지 않는다. 추가 migration·API 변경은 없다. 준비 worker 유휴 상태에서 API/worker/ui-builder와 ui-dependencies/ui-adapter-executor를 같은 코드로 갱신한 뒤 기존 실패를 보존해 재시도한다. 원본/무변경 DOM·PNG 및 선언 변경 검증과 IT 승인은 유지한다. [실행 방식](docs/source-ui-runtime.md#바닐라-javascript-원본-ui).

개발 Compose의 API·worker·ui-builder는 같은 knowledge 설정을 사용한다. 준비 worker도 코드 분석 버전을 선택하므로 `infra/dev.compose.yaml`의 공통 설정 상속을 유지한다. 설정이 다르면 같은 커밋의 과거 실패 분석본을 선택할 수 있다. 분석 버전 불일치로 실패했다면 정상 분석 재시도로 현재 버전의 같은 커밋 분석본을 선택한 뒤 원본 UI 준비를 다시 진행한다.

Supabase 스택의 관련 서비스를 수동 Compose로 갱신할 때도 표준 `make up`과 같이 `NATIVE_UI_AUTH_MODE=supabase`를 지정한다. 원본 준비 coordinator의 인증 모드도 API·일반 worker와 일치해야 한다.

확정 기획서 PDF와 개발 인계를 배포할 때 API 시작 전 migration 017_handoff.sql을 적용한다. API 이미지에는 한글 PDF용 fonts-nanum과 잠긴 ReportLab 의존성이 필요하다. Docker 외부에서 API나 PDF 테스트를 실행할 때도 NanumGothic.ttf를 설치하거나 해당 글꼴 디렉토리를 RL_TTFSearchPath로 지정한다.

원본 UI 지침 v2 작업의 구버전 worker 충돌을 막으려면 `022_native_ui_queue.sql`을 API·worker 갱신 전에 적용한다. 대기·실행 중인 해당 작업의 worker 잠금이 남아 있으면 migration이 중단되므로 작업을 완료하거나 worker를 안전하게 비운 뒤 재시도한다. 새 API·worker를 함께 갱신하고 같은 DB를 사용하는 다른 환경도 최신 worker로 맞춘다. 상세 순서는 [대기열 배포](rules/infra.md#원본-ui-지침-v2-대기열)를 따른다.
