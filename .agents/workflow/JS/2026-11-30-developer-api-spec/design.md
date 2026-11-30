# 개발자 역할·프로젝트 기획 공유·API 명세 설계

- 날짜: 2026-11-30 (Asia/Seoul)
- 상태: 사용자 승인 완료 (2026-11-30). 전체 구현 완료. 검증과 한계는 [구현·검토](agents/implementation.md) 참고
- 크기: 프로젝트. 하나의 설계를 세 단계로 구현한다. 1단계는 먼저 배포할 수 있다. 완료된 명세는 다시 확인하지 않으므로 2·3단계는 함께 배포한다.
- 표시: **[사용자]**는 사용자가 정하거나 동의한 내용, **[제안]**은 설계자가 정했고 승인 때 확인할 내용이다.

## 의도

기획에 API가 필요하면 개발자가 바로 검토할 수 있는 API 명세를 제공한다. 현업에게 API 결정을 맡기지 않는다. 같은 프로젝트 사람들은 어떤 기획이 있는지 서로 볼 수 있어야 한다. 작성자와 AI의 대화는 작성자만 본다.

용어: 화면과 대화의 "프로젝트"는 코드의 업무(`studio_sources`)다. "기획"은 `studio_projects`다. 이 문서에서도 이 구분을 쓴다.

## 목표

1. **[사용자]** `DEVELOPER` 역할을 추가한다.
2. **[사용자]** ADMIN이 USER와 DEVELOPER의 프로젝트 접근을 계정별로 배정한다.
3. **[사용자]** 배정된 USER1/USER2/DEVELOPER는 그 프로젝트의 모든 기획을 읽기 전용으로 본다. 확정 전 초안은 "작성 중"으로 표시한다.
4. **[사용자]** AI와의 대화는 작성자만 본다.
5. **[사용자]** API 명세는 개발자만, 현업 확인본이 저장된 뒤에 본다. 명세는 확인본 버전마다 연결한다.
6. **[사용자]** API 변경이 필요 없으면 "API 변경 없음"으로 표시한다.

## 하지 않는 것

- 다른 사람의 기획 편집·댓글·승인·내보내기, 공동 편집, IT 최종 승인.
- 명세 직접 편집, OpenAPI 파일 내보내기, `Try it out`, 실제 API 호출.
- **[제안]** 공유 화면의 "IT 전달자료"(`implementation`)와 코드 원문 제공. 기존처럼 작성자 화면에서만 본다.
- 업무에 연결되지 않은 기획의 공유와 명세 생성.
- 기존 확인본의 명세 일괄 생성.

## 실패로 보는 결과

- 작성자 외의 응답에 대화 내용이나 대화에서 복사된 값이 들어간다.
- 현업이나 ADMIN의 응답에 API 명세가 들어간다. 화면에서만 숨기는 것도 실패다.
- 명세 생성 실패로 확인본 저장이 취소되거나 작성자의 다음 작업이 막힌다.
- 서버가 메서드와 경로를 확인하지 못한 API에 "코드에서 확인됨"을 표시한다.

## 제약

- 확정 revision의 불변성, 승인 트랜잭션, 멱등성, 기존 작성자 API 응답을 유지한다. `Snapshot` 구조는 바꾸지 않는다.
- 인증 실패 401, 권한 부족 403, 없거나 배정되지 않은 리소스는 동일한 404, 상태 충돌 409.
- live 실패를 mock으로 대체하지 않는다. 코드 전송 동의와 모델 고정 규칙을 유지한다.
- AI에 보내는 코드 근거는 revision의 `source_context.evidence`(최대 32KB, 40개)뿐이다. 새 코드 발췌를 만들지 않는다. 서버 내부의 경로 확인에만 고정된 분석 파일 전체를 쓴다.

## 구현 방법 비교

| 방법 | 장단점 |
| --- | --- |
| **A. 공유 조회 API + 별도 명세 큐 (사용자 선택)** | 공개 필드만 골라 응답하고, 명세 실패가 작성자 작업과 분리된다. 새 API·테이블·worker 처리가 필요하고 확인본마다 AI 비용이 든다. |
| B. 기존 조회 API와 `studio_jobs` 확장 | 추가 구조가 적다. 응답마다 값을 빼야 해 누락 위험이 있고, 기획당 활성 작업 1개 제한 때문에 작성자 작업이 막힌다. |
| C. 공유 조회는 A, 명세는 개발자 요청 시 생성 | 비용이 적다. 첫 개발자가 기다려야 하고, 요청 전에는 API 변경 여부를 알 수 없다. |

작성자 대화를 확실히 분리하고 확인본 저장 후 명세를 자동으로 준비하려고 A를 선택했다.

## 1단계: 역할·배정·공유 조회

### 역할과 권한

| | USER1/USER2 | DEVELOPER | ADMINISTRATOR |
| --- | --- | --- | --- |
| 본인 기획 | 기존과 같음 | 조회만. 작성·수정·확인·내보내기는 기본 꺼짐 **[제안]** | 기존과 같음 |
| 배정된 프로젝트의 기획 | 읽기 | 읽기 | 불가 **[제안]** |
| API 명세 | 불가 | 읽기·생성 요청 | 불가 **[제안]** |
| 프로젝트 배정 | 기존 정책 | 기본 꺼짐 | 게시된 모든 프로젝트 |

- 새 migration(현재 기준 009)에서 `studio_accounts`와 `studio_role_permissions`의 역할 CHECK에 `DEVELOPER`를 추가한다. 기존 계정의 역할은 바꾸지 않는다.
- `seed_policy`는 DEVELOPER에 `plans.read`만 켠다. 기존 `plans.*` 일괄 허용을 DEVELOPER에 적용하지 않는다. 나머지 기존 권한은 지금처럼 ADMIN이 켤 수 있다.
- **[제안]** 새 권한 `specs.read`("API 명세 조회")는 DEVELOPER에게만 고정한다. ADMIN도 바꿀 수 없다. 현재 `FIXED` 권한은 ADMIN 전용이므로, 서버의 `read_policy`·`seed_policy`·변경 API와 프런트엔드의 `can`·권한 표에서 따로 처리한다.
- 공유 조회는 `plans.read`, 계정 역할, 배정을 모두 확인한다. ADMIN 계정이 배정돼 있어도 공유 조회는 403이다. 업무 소유자라는 이유만으로 공유 조회를 허용하지 않는다.
- mock 인증에는 계정 역할이 없다. 기존처럼 역할·권한 검사는 생략하지만 배정 검사는 유지한다. 역할 검증은 Supabase 모드 테스트로 한다.
- 로컬 테스트 계정 `developer1`(DEVELOPER)을 `seed-test-accounts`에 추가한다. 기존 계정 보존 규칙은 같다.

### 배정

- 기존 `studio_source_assignments`를 쓴다. 역할별 배정 테이블은 만들지 않는다.
- `sources.assign` 권한이 있는 ADMIN은 게시된 모든 업무의 배정을 조회·변경한다. 이 권한을 받은 다른 역할은 지금처럼 본인 업무만 배정한다. mock 인증은 기존 소유자 규칙을 유지한다.
- `GET /api/sources/assignable`은 배정할 수 있는 게시 업무의 `id`, `name`, `description`, `published_at`만 반환한다. 저장소 경로와 분석 정보는 반환하지 않는다. `request_permission`에서 `sources.assign`을 요구한다. 업무 배정 화면과 계정 관리의 배정 화면은 이 API를 쓴다. 업무 연결 설정 화면의 소유자 배정은 유지한다. **[제안]** 소유자의 기획 작성에는 배정이 필요 없지만, USER/DEVELOPER 소유자가 공유 기획을 보려면 배정이 필요하다. 소유자를 실제 배정과 무관하게 체크된 상태로 표시하지 않는다. 저장된 배정을 그대로 표시하고, ADMIN이 변경할 수 있게 한다.
- 배정된 USER의 기획 작성 권한은 유지한다. DEVELOPER는 `plans.create`가 꺼져 있어 작성할 수 없다.
- 배정을 해제하면 다음 서버 요청부터 공유 기획과 명세는 404다. 본인 기획은 기존 작성자 API로 계속 조회한다. 공유 화면은 창이 다시 활성화될 때와 30초마다 접근을 확인한다. 401/403/404를 받으면 표시하던 내용을 지운다.
- 배포하면 기존에 배정된 USER도 동료의 기존 기획과 작성 중인 초안을 볼 수 있다. 배포 안내에 적는다.

### 공유 조회 API

기존 `/api/projects`의 소유자 검사는 바꾸지 않는다. 응답은 DB 행을 그대로 쓰지 않고 허용된 필드로 새로 만든다.

- `GET /api/shared/sources/{source_id}/projects`: 작성자가 누구든 업무의 모든 기획을 반환한다. 필드는 `id`, `title`, `author_name`, `mine`, `status`, `current_version`, `updated_at`이다.
- `GET /api/shared/projects/{project_id}`: 위 필드에 `source_id`, 확인본 목록(`version`, `created_at`), `draft`(pending candidate의 공개 산출물 또는 null), `confirmed`(최신 확인본의 공개 산출물 또는 null)를 더한다.
- `GET /api/shared/projects/{project_id}/revisions/{version}`: `version`, `created_at`, `snapshot`(공개 산출물)을 반환한다. 버전 0은 404다.

공개 산출물은 `prd`, `requirements`, `features`, `flow`, `screens`, 화면 표시에 필요한 `design_profile`이다. 디자인 값의 근거 파일 경로(`design_profile.evidence`)는 빈 목록으로 반환한다. rejected/superseded 초안, 생성 중간 결과, issues와 diff는 공개하지 않는다.

- `status`는 pending 초안이 있으면 `draft`, 없고 확인본이 있으면 `confirmed`, 둘 다 없으면 `preparing`이다. 작성자의 질문 대기나 작업 실패 상태는 공개하지 않는다.
- 작성자 표시에는 계정의 `name`만 쓴다. mock에서는 `owner_id`를 쓴다. 이름을 찾지 못하면 "알 수 없음"이다.
- 상세 조회는 기존 작성자 조회처럼 읽기 전용 REPEATABLE READ에서 배정과 산출물을 함께 읽는다.
- `request_permission`에 `/api/shared` 규칙을 추가한다. 일치하지 않는 공유 경로를 권한 검사 없이 통과시키지 않는다.

### 대화 노출 방지

다음 값은 공유 API에서 반환하지 않는다.

- `project.idea`, `project.conversation_brief`
- `studio_messages`, `studio_jobs`의 모든 값
- proposal과 revision의 `summary`. AI 수정 요청이 최대 160자까지 복사될 수 있다. 화면에는 "작성 중", "확인본 vN"을 표시한다.
- 첫 설명에서 자동으로 만든 `project.title`. `idea.split("\n")[0][:55]`와 같으면 공개하지 않는다. 이 경우 공개된 초안 또는 최신 확인본의 `prd.title`을 쓰고, 산출물이 없으면 "제목 미정"을 쓴다. 작성자가 바꾼 제목은 표시한다. revision 0의 제목도 첫 설명에서 왔으므로 쓰지 않는다. v0 복원 등으로 자동 제목이 다시 들어올 수 있으므로, 모든 공유 산출물에서 자동 제목과 같은 `prd.title`도 "제목 미정"으로 바꾼다. 작성자 API와 저장된 데이터는 바꾸지 않는다. **[제안, 구현 검토에서 보완]**

산출물 본문에는 사용자가 설명한 업무 내용이 반영될 수 있다. 본문은 공유 대상이다. 원본 대화와 위의 복사본은 공유 대상이 아니다.

### 화면

```text
프로젝트 기획   [주문 관리 v]
환불 승인 개선       김현업   확인본 v2
배송 상태 알림       이현업   작성 중
제목 미정            박현업   초안 준비 중

← 프로젝트 기획    환불 승인 개선 · 김현업 · 읽기 전용
보기 [확인본 v2 v]
기획 내용 | 기능 상세 | 업무 흐름 | 화면 시안 | API 명세(DEVELOPER, 2단계)
```

- 홈에 배정된 프로젝트별 기획 목록을 추가한다. USER의 업무 선택과 "내 기획"은 유지한다. DEVELOPER에게는 새 기획 작성 영역을 숨긴다. 단, `plans.create`가 켜져 있으면 보여준다.
- USER가 자기 기획을 누르면 기존 작성 화면을 연다. 다른 사람의 기획은 별도의 읽기 전용 화면으로 연다. DEVELOPER는 자기 기획도 프로젝트 목록에서 열면 읽기 전용 화면을 쓴다.
- 읽기 전용 화면은 기존 문서·흐름·시안 컴포넌트를 읽기 모드로 재사용한다. 채팅·편집·확인·기록·역할 검토·내보내기는 없다. 작성자용 프로젝트 API를 호출하지 않는다.
- "초안 준비 중" 기획은 열 산출물이 없어 선택할 수 없다. 확인본과 초안이 모두 있으면 최신 확인본을 먼저 열고 "작성 중"으로 바꿔 볼 수 있다. 확인본이 없으면 초안을 연다.
- 공유 화면 주소는 작성자 화면의 `?project=`와 구분하며, 새로고침과 뒤로 가기로 복원한다.

## 2단계: API 명세

### 저장과 생성

- 새 테이블 `studio_api_specs`의 기본 키는 `(project_id, version)`이고 revision을 참조한다. 상태(`queued/running/completed/failed`), 결과, 정제된 오류, AI 모드·공급자·모델·prompt_version, 시도 기록과 usage, 생성·수정 시각을 저장한다.
- 새 테이블에도 RLS, 공개 역할의 권한 회수, `studio_runtime` 정책과 권한을 적용한다. 007은 이미 적용된 환경에서 다시 실행되지 않는다. `transfer.py`의 대상 테이블과 진행 중 작업 검사에도 추가한다.
- 업무에 연결된 기획을 `approve`하면 **revision과 명세 행을 같은 트랜잭션에 저장한다.** 확인본 하나에 명세 행은 하나다. approve 재요청으로 행이 더 생기지 않는다. 복원본도 새 확인본으로 저장되면 새 명세를 만든다.
- approve에서 모델을 호출하지 않는다. **[제안]** 작성자의 업무 사용 권한은 기존 `accessible_source` 규칙(소유자 또는 게시 업무의 배정자)으로 확인한다. 소유자에게는 별도 배정을 요구하지 않는다. 승인 시점에 작성자가 업무를 사용할 수 없거나 코드 전송 동의가 현재 설정과 다르면 명세를 안전한 안내 문구와 함께 `failed`로 저장하고 AI를 호출하지 않는다. **확인본 저장은 성공한다.** DB 저장 오류가 나면 확인본과 명세 행을 모두 롤백한다.
- worker는 역할 검토와 같은 방식으로 명세별 advisory lock을 사용하며 기존 job과 다른 잠금 범위를 쓴다. 재시작하면 `queued/running`을 다시 처리한다. 외부 호출은 at-least-once이고, 완료된 결과는 덮어쓰지 않는다. 명세는 기존처럼 worker 한 프로세스에서 순서대로 처리하므로, 처리하는 동안 다른 작업이 기다릴 수 있다. `studio_jobs`의 상태와 기획의 활성 작업 제한에는 영향을 주지 않는다.
- worker는 저장된 provider/model/mode와 현재 설정이 다르면 호출하지 않고 `failed`로 저장한다.
- 이미 등록된 명세는 이후 배정이 바뀌어도 등록 시점의 조건으로 완료할 수 있다. 조회할 때는 항상 현재 배정을 확인한다.

### 조회와 재생성

- `GET /api/shared/projects/{project_id}/revisions/{version}/api-spec`: `version`, `status`, `result`, `error`, `updated_at`, `can_generate`, `blocked_reason`을 반환한다. `result`에는 서버의 경로 확인 결과와 최종 판단이 포함된다. 행이 없으면 `status: "missing"`이다. `result`는 완료됐을 때만 있다. 버전 0과 없는 버전은 404다.
- `POST /api/shared/projects/{project_id}/revisions/{version}/api-spec/generate`: `missing` 또는 `failed`일 때 `queued`로 바꾼다. 요청 본문은 없다. `queued/running`이면 새 작업 없이 현재 상태를, `completed`면 409를 반환한다. 확인본 저장은 바뀌지 않는다.
- 두 API는 `specs.read`와 `plans.read`, 배정, DEVELOPER 역할을 확인한다. 생성 요청은 기획 → 업무 → 명세 순으로 행을 잠근 뒤 요청자의 배정과 코드 전송 동의를 다시 확인한다. 작성자의 현재 배정은 요구하지 않는다.
- 재생성은 명시적인 새 시도다. 현재 모델 설정과 prompt_version을 새로 고정하고 이전 시도 기록은 남긴다. **[사용자]** 기존 동의 규칙을 유지한다. 코드 전송 동의가 현재 모델과 다르면 409이며, 이전 기획에 재동의하는 기능은 만들지 않는다. 조회 응답의 `can_generate`와 `blocked_reason`으로 생성할 수 없는 이유를 알리고 생성 버튼을 비활성화한다. 완료된 명세는 계속 볼 수 있다.
- **[제안]** 배포 전 확인본은 `missing`으로 보인다. DEVELOPER가 생성 버튼을 누른 버전만 만든다. 조회만으로 AI를 호출하지 않는다.

### 입력과 결과 형식

- 입력은 해당 확인본의 산출물, `implementation`(있을 때), 고정된 `source_context`다. 대화, 프로젝트 `idea`, revision `summary`, job 내용은 넣지 않는다.
- `prompts/api_spec.v1.md`와 기존 구조화 출력 함수를 쓴다. 최대 출력은 16,000토큰이다. 현업에게 API를 묻지 않는 기존 프롬프트 규칙은 유지한다. 기획과 코드는 비신뢰 데이터로 다룬다.
- 결과는 아래의 엄격한 Pydantic 형식을 따른다. 명세 전용 JSON schema와 예시를 `docs/spec/`에 추가하고 계약 검사에 포함한다.

```text
ApiSpec
  summary
  decision             changes | none | undetermined
  decision_reason      판단 이유
  endpoints[]          0~20개
    id                 api-*
    action             reuse | modify | create
    method, path       GET/POST/PUT/PATCH/DELETE, "/"로 시작하는 경로. modify는 변경 후 값
    current            현재 method와 path. modify에만 필수, 나머지는 null
    title, description, change_summary
    feature_ids[]      하나 이상의 실제 기능 ID
    auth               인증·권한 조건. 근거가 없으면 "미확인"
    request_fields[]   location(path/query/header/body), name, type, required, description
    responses[]        status(200~599), description, fields[](name, type, required, description)
    evidence[]         evidence_id, quote
  assumptions[]
  open_questions[]
```

- 필드 type은 `string/integer/number/boolean/object/array`다. 중첩 필드 이름은 `items[].id`처럼 쓴다. 엔드포인트에는 응답이 하나 이상 있어야 한다. 문자열과 나머지 목록의 상한은 기존 schema의 크기를 기준으로 구현자가 정한다.
- 서버는 endpoint ID와 method+path의 중복, 기능 ID, 경로 변수와 path 필드의 일치를 검사한다.
- `reuse`와 `modify`는 근거가 하나 이상 필요하다. 근거 ID가 고정 발췌에 있고 비어 있지 않은 인용문이 원문에 그대로 있어야 한다. `create`에는 근거를 넣지 않는다. 이 형식·근거 검증에 실패하면 명세는 `failed`다. 자동 보정 호출은 하지 않는다. 아래의 경로 확인에 실패한 것은 명세 실패로 처리하지 않는다.
- **[사용자]** "코드에서 확인됨" 문구를 유지하고, 서버가 API 경로까지 확인한 항목에만 쓴다. `reuse`는 `method/path`, `modify`는 `current`를 확인한다. `create`는 "새로 제안됨"으로 표시한다.
- **[제안]** 서버는 기획에 고정된 `code_snapshot_id`의 저장된 분석 파일 전체(`analysis.files`)에서 API 경로를 추출한다. 코드를 실행하거나 최신 코드를 다시 읽지 않는다. AI에는 기존 발췌만 보내고, 추출한 경로 목록이나 추가 코드는 보내지 않는다.
- **[제안]** 다음을 모두 만족해야 확인된 것으로 본다. ① 지원하는 프레임워크의 경로 선언이다. ② 앱 진입점이나 프레임워크 규칙에 따른 접두사까지 정적으로 확인해 전체 경로를 만들 수 있다. ③ HTTP 메서드가 같고, 경로 변수 이름만 통일해 비교한 전체 경로도 같다. ④ 선언 파일이 AI가 인용한 근거의 파일 중 하나다. 주석이나 문자열에 경로가 있다는 것만으로는 확인하지 않는다.
- **[제안]** 지원하지 않는 프레임워크, 동적 경로, 분석에서 빠진 파일 등으로 확인하지 못한 항목은 "기존 API로 추정 · 경로 미확인"으로 표시한다. 명세 전체를 실패로 만들지 않는다. `none`이어도 미확인 `reuse`가 있으면 서버가 최종 판단을 `undetermined`로 저장하고 이유를 붙인다.
- 경로 확인 결과, 선언 파일·줄, 최종 판단은 AI 출력 형식과 분리해 서버가 저장한다. 화면에는 이 최종 판단을 쓴다. 확인 범위는 앱 코드에 선언된 메서드와 경로다. 게이트웨이나 배포 설정의 접두사, 요청·응답 필드, 실제 실행 여부는 보증하지 않는다.
- `modify`의 요청과 응답은 변경 후 제안이다. 현재 동작으로 표시하지 않고 `change_summary`에 차이를 쓴다.
- 지원하는 프레임워크와 문법은 3단계에서 정한다. 경로 확인기의 버전도 결과와 함께 저장한다.
- 발췌에서 찾지 못한 API가 기존 코드에 없다고 단정하지 않는다. `create`에는 "구현 전 전체 코드에서 기존 API를 확인하세요"라고 표시한다.
- **[제안]** `changes`에는 `modify/create`가 하나 이상 있어야 한다. `none`과 `undetermined`에는 `modify/create`가 없어야 하고 `reuse`는 있을 수 있다. 맞지 않으면 명세는 `failed`다. "API 변경 없음"은 `none`일 때만 표시한다. `undetermined`는 "API 변경 여부를 판단할 수 없음"과 이유를 표시한다. 빈 목록만 보고 변경이 없다고 판단하지 않는다.
- mock은 "로컬 데모"라고 표시한 고정 결과를 쓴다. 근거 없는 `create`, "API 변경 없음", 판단 불가 결과를 모두 검증할 수 있게 한다.

### 화면

```text
API 명세 · 확인본 v2       API 변경 2개
[새로 제안됨] POST /refunds/{refund_id}/approve
  환불 승인 · 관련 기능: 환불 요청 승인
  인증 / 요청 / 응답

[코드에서 확인됨 · 변경 제안] GET /refunds
  변경 내용 / 인증 / 요청 / 응답 / src/refunds.py:17-32
```

- 확인본을 볼 때만 DEVELOPER에게 API 명세 탭을 보여준다. 초안에서는 이전 확인본의 명세를 섞어 보여주지 않는다. v1 저장 뒤 새 초안이 있어도 v1을 선택하면 v1 명세를 본다.
- 메서드·경로를 펼쳐 보는 Swagger 형태로 직접 만든다. Swagger UI 의존성은 추가하지 않는다. 텍스트는 HTML로 실행하지 않는다.
- `queued/running`은 자동으로 다시 조회하고, `failed`에는 안내와 다시 생성 버튼을, `missing`에는 생성 버튼을 표시한다. 프로젝트나 버전을 바꾸면 늦게 온 이전 응답을 버린다.
- 근거와 확인된 선언은 파일 경로와 줄 범위만 응답한다. `evidence.quote`는 저장·검증에만 쓰고 API에서 제거한다. 가정과 미결정 사항은 명세와 함께 보여준다.

## 3단계: API 경로 확인

**[사용자]** Java Spring을 먼저 구현하고, 이어서 Java Spring Boot와 Python FastAPI를 지원한다. **[사용자]** 연결할 Spring 프로젝트는 주로 XML로 설정돼 있다. **[제안]** 첫 번째는 Boot를 쓰지 않고 XML로 설정한 Spring MVC로 해석했다. 나머지 세부 지원 범위도 **[제안]**이다.

### 공통 규칙

- worker는 AI 결과의 형식과 근거를 검증한 뒤 같은 시도에서 경로를 확인하고, 명세와 확인 결과를 함께 저장한다. 파일 하나를 분석하지 못하거나 확인기에 오류가 나도 명세는 실패하지 않는다. 확인하지 못한 항목은 "경로 미확인"이다.
- 저장소를 여러 앱·모듈로 나눠 본다. 파일이 속한 앱을 하나로 정할 수 없으면 미확인이다. `src/test`, `tests` 등의 테스트 코드는 제외한다.
- 문자열 리터럴과 그 결합, 같은 파일의 변경되지 않는 문자열 상수만 계산한다. 환경변수, 설정값, 함수 결과, 다른 파일의 상수는 계산하지 않는다.
- 경로 변수는 이름만 통일한다. `/a`와 `/a/`는 다른 경로다. 와일드카드와 FastAPI `:path` 변환기는 미확인이다. Spring의 `{id:정규식}`은 변수 이름만 통일하고 정규식 조건은 보증하지 않는다.
- 분석 파일은 얕은 경로부터 최대 360개다. **Java 컨트롤러는 폴더가 깊어 큰 저장소에서는 빠지기 쉽다.** 업무 연결의 분석 우선 경로에 컨트롤러와 웹 설정 폴더를 넣도록 안내하고, 파일 상한은 늘리지 않는다.
- `.properties`에는 비밀값이 들어 있을 수 있고 현재 분석 대상도 아니다. 분석 대상에 추가하지 않는다.

### ① Spring MVC(Boot 미사용)

- **설정:** `web.xml`의 `DispatcherServlet`과 연결된 Spring XML을 읽는다. 기본 위치(`WEB-INF/{servlet}-servlet.xml`)와 명시된 `contextConfigLocation`을 지원한다. `classpath:`는 같은 모듈의 `src/main/resources`에서 찾는다. 와일드카드 경로는 미확인이다.
- **등록 확인:** XML의 `context:component-scan` 패키지에 컨트롤러가 있어야 한다. 기본 필터와 Controller/RestController/Service/Repository 애노테이션 필터만 계산한다. Service나 Repository 애노테이션도 있는 컨트롤러는 미확인이다. **[구현 중 보완]** `mvc:annotation-driven` 또는 경로 관련 속성이 없는 표준 `RequestMappingHandlerMapping` bean도 있어야 한다. 빠진 import나 해석할 수 없는 설정이 있으면 미확인이다.
- **접두사:** 서블릿의 `/` 매핑에는 접두사가 없고, `/api/*` 매핑은 `/api`를 붙인다. `*.do` 같은 확장자 매핑은 선언된 경로도 같은 확장자로 끝날 때만 확인한다. 그 외의 매핑은 미확인이다.
- **`jsonView`:** 다음을 모두 만족하면 API로 확인한다. ① 연결된 XML에 이름이 `jsonView`인 표준 `MappingJackson2JsonView` 또는 `MappingJacksonJsonView` bean이 있다. ② 표준 `BeanNameViewResolver`가 유일한 view resolver이거나, `order` 값이 모두 명시돼 있고 그중 가장 먼저 적용된다. ③ 메서드의 모든 반환값이 `new ModelAndView("jsonView", ...)`, 문자열 `"jsonView"`, 또는 그 `ModelAndView`로 초기화한 뒤 재할당하거나 `setView/setViewName`을 호출하거나 다른 메서드에 넘기지 않은 지역 변수다. 사용자 정의 view 클래스를 쓰거나 JSP도 반환하면 미확인이다.
- Java 코드로 작성한 서블릿 설정(`WebApplicationInitializer` 등)은 처음에는 미확인이다.

### ② Spring Boot(Spring MVC)

- 같은 모듈의 `@SpringBootApplication` 클래스를 찾는다. 컨트롤러 패키지가 그 클래스의 패키지나 하위 패키지, 또는 리터럴 `scanBasePackages`에 있어야 한다. `scanBasePackageClasses`와 별도 `@ComponentScan`은 미확인이다.
- `addPathPrefix`나 사용자 정의 `RequestMappingHandlerMapping`이 있는 앱은 미확인이다.
- `server.servlet.context-path`와 `spring.mvc.servlet.path`는 배포 설정의 접두사로 보고 비교에서 제외한다. 화면에도 "설정 파일에서 붙는 경로는 제외"라고 표시한다. WebFlux와 Kotlin은 지원하지 않는다.

### Spring 컨트롤러 공통 범위

- `@Controller`와 `@RestController`의 클래스·메서드 매핑을 합친다. `@RequestMapping`과 `@GetMapping`, `@PostMapping`, `@PutMapping`, `@PatchMapping`, `@DeleteMapping`의 `value/path`와 여러 경로를 지원한다. 애노테이션은 import나 전체 이름으로 Spring 것인지 확인한다.
- 클래스와 메서드에 지정된 HTTP 메서드를 합친다. 둘 다 없으면 모든 HTTP 메서드와 맞는 것으로 보고 "메서드 제한 없음"을 표시한다. params/headers/consumes/produces 조건은 보증하지 않는다.
- `@RestController`, 클래스나 메서드의 `@ResponseBody`, `ResponseEntity/HttpEntity` 반환, 또는 위 조건을 만족하는 XML 설정의 `jsonView`가 있어야 API로 확인한다. JSP 화면을 API로 잘못 표시하지 않기 위해서다. 그 밖의 `ModelAndView`와 응답에 직접 쓰는 방식은 처음에는 미확인이다.
- 인터페이스나 부모 클래스의 매핑, 사용자 정의 애노테이션, `@Profile`과 `@Conditional*`, 함수형 라우팅은 미확인이다. Feign 클라이언트의 경로는 앱의 API로 보지 않는다.

### ③ FastAPI

- 모듈 최상위에서 만든 `FastAPI()`와 `APIRouter()`를 지원한다. `get/post/put/patch/delete`와 메서드가 리터럴로 지정된 `api_route`를 읽는다. 이름은 import로 FastAPI 것인지 확인한다.
- `APIRouter(prefix=...)`와 중첩된 `include_router(prefix=...)`를 저장된 파일 안의 정적 import를 따라 `FastAPI()`까지 연결한다. 앱에 연결되지 않은 router는 확인하지 않는다.
- 앱을 만드는 함수(`create_app()`), 조건문·반복문 안의 등록, 동적 import, 변수 재할당, `mount`로 연결한 앱은 처음에는 미확인이다. `root_path`는 배포 설정의 접두사로 보고 비교에서 제외한다.

### 파서

- Python은 표준 라이브러리 `ast`, XML은 표준 라이브러리 파서를 쓴다. XML의 `ENTITY` 선언은 거부하고 외부 자원은 읽지 않는다.
- Java는 정규식으로 찾지 않는다. `tree-sitter`와 `tree-sitter-java`를 추가하고 호환되는 버전을 `uv.lock`에 고정한다. 오류가 있는 구문 트리로는 경로를 확인하지 않는다. 설치할 수 있는 Docker 환경인지 구현 전에 확인한다.
- 대상 프로젝트를 빌드하거나 import하지 않고, 대상 프로젝트의 의존성도 설치하지 않는다.

## 완료 확인

1단계:
- 역할·배정 조합별 200/403/404를 검사한다. 게시되지 않은 업무, 다른 업무, 업무 없는 기획, 배정된 ADMIN, 배정 해제 직후를 포함한다.
- `idea`, 자동 제목, 대화 요약, 메시지, 작업, 수정안·확인본 요약에 서로 다른 표식을 넣고 **공유 API의 전체 응답에 하나도 없음을 확인한다.** 작성자 API의 기존 응답은 유지한다.
- 다른 사람의 기획에 기존 작성자 API로 조회·수정·승인·내보내기·역할 검토를 요청하면 모두 404다(해당 권한이 없으면 403).
- ADMIN은 다른 사람이 소유한 게시 업무를 배정할 수 있지만 저장소 정보와 기획은 볼 수 없다.
- 브라우저에서 USER와 DEVELOPER의 목록·읽기 전용 화면, 새로고침, 배정 해제를 확인한다.

2단계:
- USER와 ADMIN은 명세 API에서 403을 받고, 작성자 API·확인본·내보내기·역할 검토 결과에 명세가 없다.
- 첫 확인본 전에는 명세가 없고, v1/v2 명세가 섞이지 않으며, 새 초안이 있어도 이전 확인본의 명세가 유지된다.
- 승인 중복, 동시 생성 요청, worker 재시작, AI 실패, 모델·동의 변경을 검사한다. AI가 실패해도 확인본은 남고 작성자는 다음 작업을 시작할 수 있다.
- 잘못된 기능·근거·인용·경로 변수는 실패한다. 다른 메서드·경로, 무관한 인용, 주석 속 경로, 다른 앱의 같은 경로, 동적 접두사, 빠진 파일, 미지원 프레임워크에는 "코드에서 확인됨"이 붙지 않는다. 지원하는 프레임워크마다 접두사와 경로 변수를 포함한 정상 사례도 검사한다. API 변경 없음, 판단 불가, 재사용, 변경, 신규와 판단 결과·목록의 불일치를 각각 검사한다. 배정 행이 없는 소유자의 승인에서도 명세가 등록되는지 확인한다.
- live 모델 호출은 비용이 들므로 별도 요청이 있을 때만 검증하고, mock 결과와 구분해 기록한다.

3단계:
- Spring → Spring Boot → FastAPI 순으로 구현한다. 각각 최소 예제 저장소 파일로 정상·미확인 사례를 먼저 작성한다. 예제에는 비공개 프로젝트 코드를 쓰지 않는다.
- Spring MVC는 `/`, `/api/*`, `*.do` 매핑, component-scan 안팎, 빠진 XML을 검사한다. `jsonView`는 정상 설정과 반환 방식, 다른 view 클래스, view resolver 순서, 뷰 이름 변경, JSP와 섞인 반환을 검사한다. Boot는 scan 범위와 경로를 바꾸는 설정을 검사한다. 두 환경 모두 배열 경로, 상수, 메서드 제한 없음, API와 JSP 구분, 주석, Feign, 구문 오류를 검사한다.
- FastAPI는 중첩 접두사, 별칭 import, 연결되지 않은 router, 조건부 등록, `create_app()`, `mount`를 검사한다.
- 세 종류 모두 같은 경로가 있는 다중 앱, 다른 HTTP 메서드, 인용하지 않은 파일, 분석에서 빠진 파일을 검사한다.
- 경로 확인 중 AI 호출과 네트워크 접근이 없고 저장소 코드를 실행하지 않음을 확인한다.

단계마다 격리된 PostgreSQL 테스트, 계약 검사, 프런트엔드 빌드, 격리 E2E를 실행한다. 빈 DB와 008까지 적용된 DB에서 migration도 확인한다.

함께 고칠 문서는 `PRJ/docs/spec/`, `PRJ/docs/contract-decisions.md`, `PRJ/README.md`, `PRJ/rules/`의 관련 문서다. `PRJ/AGENTS.md`의 소유권 규칙에는 배정된 사용자의 읽기 전용 예외를 추가한다. 기존 소유자의 쓰기 규칙은 유지한다. Supabase 환경은 이전 API·worker·web을 모두 중지하고 migration을 명시적으로 적용한 뒤 새 서비스를 함께 시작한다. 이전 API는 DEVELOPER 정책을 읽지 못하므로 서비스 중에는 migration을 적용하지 않는다. 실제 배포는 별도 승인 후 진행한다.

## 구현자에게 맡기는 것

- 함수·컴포넌트·파일 분리, SQL 세부 구현, 조회 간격 중 명시하지 않은 값, 기존 디자인에 맞춘 배치와 문구.
- 명세 문자열·목록의 세부 상한과 오류 문구. 단, 위의 공개 범위·상태·권한·검증 규칙은 바꾸지 않는다.
