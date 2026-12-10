# Studio v2 계약

2026-10-15 전체 재구축 계약이다. 보관된 v1 구현/설계 파일 대신 이 디렉터리를 기준으로 한다. 사용자가 선택한 1차 범위는 핵심 기획 흐름과 와이어프레임이다.

## 데이터

`Snapshot = prd + requirements + features + flow + screens`. Pydantic/JSON schema는 미정의 필드를 거부한다.

- PRD: 섹션의 고정 ID, 그룹·제목·본문, 사용자 역할, 플랫폼, 가정.
- 요구사항: ID, 설명, P0/P1/P2 중요도, 수용 기준. P1/P2는 사용자가 기획하는 제품의 우선순위이며 이 서비스의 범위 확대를 뜻하지 않는다.
- 기능: 요구사항 ID, 역할, 사전 조건·정상 동작·예외·검수 조건.
- 흐름: `start/screen/decision/action/end` 노드, 위치·연결 기능·간선 조건.
- 화면: 실제 screen 노드 ID, 모바일/데스크톱, 제한된 block 목록.
- block: `heading/text/input/button/card/list/stat/navigation`, 표시 문자열과 선택적인 대상 화면 ID. 실행 코드/HTML은 지원하지 않는다.

전역 ID 중복, 끊긴 참조, 없는 역할, 시작/종료 누락, 시작에서 도달 불가, 불완전한 분기는 blocking이다. 가정·빈 검수/예외·항목 삭제는 warning이다. warning은 명시적인 확인 후에만 승인할 수 있다.

## 확정과 수정

프로젝트+revision 0+초기 생성 job+사용자 메시지를 원자 저장한다. revision 0은 빈 기획이며 내보낼 수 없다. revision은 DB trigger로 UPDATE/DELETE를 거부한다.

AI 결과와 직접 편집은 proposal이다. 기존 proposal candidate는 수정하지 않고 새 proposal을 만든다. 예외는 첫 상세 생성의 보완 지연(아래 '짧은 업무 초안 우선')뿐이다. 실행 중인 job이 먼저 저장한 자기 proposal을 그 job이 끝날 때 같은 행에서 최종 결과로 바꾼다. 그 전에는 승인·거절·편집·검토가 모두 409라 바뀌는 검토 상태가 없다. 직접 편집은 이전 pending을 superseded로 바꾸고 새 candidate를 저장한다. 기준 revision은 바꾸지 않는다.

승인/거절은 project row lock 후 처리한다. 승인 때 기준 버전과 현재 버전을 비교하고 같은 서버 검증을 다시 실행한다. revision+current_version+proposal+job+메시지는 같은 트랜잭션이다. 동일 결정 재요청은 기존 결과를 반환하고 반대 결정은 409다. 과거 버전 복원도 현재 버전을 기준으로 한 새 proposal이다.

## 실행

`queued → running → awaiting_answers → queued → running → waiting_review → completed`

각 생성 단계는 `questions → prd → features → flow → wireframes → validation`이다. 수정은 확정 snapshot에서 `revise → validation`으로 진행한다. 실패/취소는 확정본을 바꾸지 않는다.

첫 AI 초안이 저장된 뒤에는 사용자가 작성한 `kind=revise` 요청만 받는다. 현재 미확정 초안 또는 현업 확인본을 바탕으로 `revision.v1`(PDF가 있으면 `revision.v2`) 모델 단계 한 번과 서버 구조 검사를 실행한다. 추가 질문·AI 의미 검토·추가 모델 호출은 실행하지 않는다. 서버는 대상이 명확한 시안 연결을 보완한다. AI 수정 요청 횟수에는 제한이 없으며 미확정 초안 또는 현업 확인본을 기준으로 계속 요청할 수 있다(진행 중인 작업이 있거나 기준 버전·초안이 오래됐으면 409). 초안 이후 `generate`, `discuss`, `repair`, 이전 질문 답변 요청은 409다. 최초 초안을 거절해 수정할 기준이 없으면 같은 프로젝트에서 AI 작업을 다시 시작할 수 없다. 프로젝트 상세의 `ai_revision`은 `has_draft`(AI 초안 이력 또는 확인본 있음)과 `used`(AI 수정안 저장 이력 있음, 요청 가능 여부와 무관한 표시용)를 반환한다.

job에 AI 모드·공급자·모델을 생성 당시 기록으로 저장하되 실행은 현재 서버 설정을 따른다. worker는 job별 세션 advisory lock을 유지한다. 완료 단계의 partial/usage를 저장하고 재시작 시 다음 단계부터 재개한다. 외부 호출의 정확히 한 번 실행은 보장하지 않는다. proposal.job_id UNIQUE로 DB 결과 중복은 방지한다. 이미 커밋된 proposal/결정을 worker 실패로 덮어쓰지 않는다.

질문 재개는 project 소유권, job ID, base_version, 현재 회차의 question key를 검증한다. `business.v10`은 부분 답변을 받으며 이전 작업은 해당 회차의 전체 key를 요구한다. 같은 답변 재요청은 멱등이다. 질문 대기는 worker를 점유하지 않는다. 상세 기획 준비의 모델 응답이 형식 검증에 실패하면 검증 항목을 저장해 같은 회차에 한 번 보정한다. 보정에도 실패한 출력은 failed다. 연결 검증 blocking은 한 번 보정한 후에도 남으면 승인을 차단하는 proposal로 저장한다.

## API와 인증

`/api/projects`, `/api/projects/{id}`와 하위 jobs/answers/cancel, proposals/approve/reject, revisions/export가 공개 계약이다. 상세 요청 schema는 [OpenAPI](openapi.json)에 있다.

- Bearer 인증. body 사용자 ID는 허용하지 않는다.
- Supabase JWT/JWKS: RS256/ES256, issuer·audience·sub·iat·exp 검증.
- mock: APP_ENV=local 전용이며 UI에 표시한다. 운영 환경은 시작을 거부한다.
- 401 인증 실패, 404 리소스 없음/타인 소유 동일, 409 버전/결정/실행 충돌, 422 입력 오류.
- 비밀값과 모델의 원문 오류를 로그/API 오류에 포함하지 않는다.

## 내보내기

`GET /api/projects/{id}/revisions/{version}/export?format=json|markdown`은 지정된 승인 revision만 읽는다. pending candidate를 내보내지 않는다. LLM 호출이나 저장 파일을 만들지 않는다.

JSON envelope는 project_id/version/created_at/snapshot이다. Markdown에는 PRD·가정·요구사항·기능·노드/간선·와이어프레임·block과 연결 ID를 포함한다. 파일 저장과 만료를 운영하는 v1 큐 계약은 폐기하고 즉시 다운로드 방식으로 변경했다.


## API 명세 형식

개발자용 API 명세의 AI 결과는 [JSON schema](api-spec.schema.json), 예시는 [fixture](example-api-spec.json)다. 서버의 경로 확인 결과와 최종 판단은 AI 결과와 분리해 저장하며 AI 결과를 바꾸지 않는다. 확인본별 명세 작업은 `studio_api_specs`(`backend/migrations/010_api_specs.sql`)에 저장하며, 업무에 연결된 기획을 승인하면 `backend/app/api_specs.py`가 확인본과 같은 트랜잭션에서 `queued`(권한·동의 문제가 있으면 안내 문구와 함께 `failed`) 행을 만든다. 구현은 `backend/app/api_spec_schema.py`(형식·검증)와 `backend/app/route_verification/`(경로 확인, 현재 `routes.v1`은 Spring MVC·Spring Boot·FastAPI의 정적 선언을 확인)다. 확인 결과의 형식은 [API 경로 확인 결과](#api-경로-확인-결과)를 따른다.

## 역할별 AI 검토

개발자(developer)·기획자(planner)·보안(security)·UI/UX(ux)·QA(qa)가 같은 저장된 snapshot을 독립적으로 검토한다. 생성 job과 별도 큐이며 `queued → running → completed | partial | failed`다. 각 역할은 `queued → running → completed | failed`다. 최대 세 역할을 동시에 호출한다. 일부 실패 시 완료 결과를 보존하고 실패 역할만 재시도한다. worker 재시작은 미완료 역할부터 재개한다.

- `POST /api/projects/{id}/reviews`: `version>=1`과 선택적 `role`(`developer|planner|security|ux|qa`). role 생략 또는 null은 전체 역할, 지정하면 해당 역할만 실행한다. 새 실행과 재시도는 확정 revision만 허용한다. 기존 proposal 보고서는 조회할 수 있다. 같은 대상의 같은 역할 요청은 동일 보고서를 반환하고 다시 실행하지 않는다. 실행이 끝난 보고서에는 아직 요청하지 않은 역할만 추가할 수 있다. 전체 요청도 미분석 역할만 추가하며 완료·실패 결과는 보존한다. 진행 중 새 역할 추가는 409다.
- `GET /api/projects/{id}/reviews?proposal_id=...` 또는 `?version=...`: 해당 대상의 검토 또는 null. 소유권 확인 후 조회한다.
- `POST /api/projects/{id}/reviews/{review_id}/retry`: `{role}`. 진행 중 재시도와 완료 역할의 재시도는 409다.

`agents`에는 요청된 역할만 포함되며 없는 역할은 미분석이다. 보고서 `completed`는 요청된 역할이 모두 완료되었음을 뜻한다. 일부 성공·일부 실패는 `partial`, 모두 실패하면 `failed`다. 같은 보고서에 역할을 추가하면 `queued`로 전환하며 snapshot·모델·프롬프트·기존 결과를 유지한다. 추가 코드 근거가 손상되어 새 검토로 교체하는 재시도도 기존에 요청했던 역할 범위를 유지한다.

보고서에는 대상 ID/버전, snapshot_hash, 모드·공급자·모델·prompt_version, 역할별 상태·결과·오류·usage를 저장한다. 프롬프트 버전은 고정하며 모델/공급자/모드는 생성 당시 기록이고 실행은 현재 서버 설정을 따른다. 역할 출력 계약은 [JSON schema](role-review.schema.json), 예시는 [fixture](example-role-review.json)다.

새 검토는 공통 `prompts/review.v3.md`와 담당 역할의 `prompts/review.{developer,planner,ux,qa}.v1.md`와 보안 `prompts/review.security.v2.md`만 합쳐 사용한다. 공통 규칙은 근거·심각도·출력 형식, 역할 지침은 검토 순서·판단 조건·예시·한계를 정의한다. 조합 버전은 `review.v2+roles.v3`, 코드 기반 기획은 `review.source.v2+roles.v3`이다. `+roles.v2`로 저장된 검토는 공통 `review.v2.md`로, `+roles.v1`로 저장된 검토는 공통 `review.v2.md`와 v1 역할 파일로 재개·재시도하며 버전 문자열은 공통 파일·역할 묶음 양쪽 버전을 포함한다. 기존 `review.v1` / `review.source.v1` 검토의 재개·재시도는 `review.v1.md`와 당시의 짧은 역할 기준을 사용하고 버전을 유지한다. 버전 파일은 수정하지 않고 지침 변경 시 새 파일·조합 버전을 추가한다. 지원하지 않는 버전이나 누락된 파일로 새 지침에 자동 전환하지 않는다.

지적의 심각도는 critical/warning/suggestion이다. 근거의 target_id는 기획에 실재해야 하며 quote는 해당 항목의 문자열 값에 연속해서 나타나야 한다. 이를 어긴 근거(입력에 없는 ID `unknown_evidence`, 원문에 없거나 공백뿐인 인용 `quote_mismatch`)는 역할을 실패시키지 않고 그 근거만 제거한다. 저장·조회 결과의 `evidence_removed`에 `{finding(지적 순번), target_id, reason}`만 남기고 인용문은 남기지 않으며, 제거한 인용문은 자유 텍스트에서 `[제외된 근거]`로 가린다. 근거가 모두 빠진 지적은 심각도를 유지한 채 `evidence: []`로 남고 화면은 "근거 없음"으로 표시한다. 출력 형식 오류는 기존처럼 역할 실패다. summary와 검토 기준, 지적별 근거·이유·수정 제안·관찰 가능한 수용 기준을 반환한다. 입력 문서 안의 명령은 지시가 아닌 검토 데이터로 취급하도록 프롬프트에 명시한다.

검토 대상의 복사본과 해시를 고정한다. 새 proposal이나 다른 revision에는 이전 검토를 표시하지 않는다. 직접 편집 중에는 저장을 먼저 안내한다. 검토는 확정본/수정안을 변경하지 않으며 심각도는 기존 구조 검사와 승인 정책에 영향을 주지 않는다. 모델 판단은 실제 구현에 대한 보안 감사나 품질 보증이 아니다.

## 기준 프로젝트와 코드 스냅샷

- `POST /api/sources`는 이름, 설명, 로컬 상대 경로 또는 GitHub URL, 브랜치, 선택적인 분석 우선 경로를 받는다. `GET /api/sources`는 로그인 사용자의 등록 목록과 최근 확인 상태를 반환한다.
- `GET /api/sources/github`는 GitHub App 설정과 현재 H‑PlanIT 계정의 연결 상태를 반환한다. `POST /api/sources/github/start`는 10분 동안 유효한 일회성 OAuth 요청을 생성하고, `POST /api/sources/github/complete`는 동일 계정의 state와 PKCE를 확인하고 코드를 교환한다. `GET /api/sources/github/repositories`는 GitHub App 및 연결 계정이 읽을 수 있는 저장소의 이름·기본 브랜치·공개 여부를 반환한다. 네 경로 모두 `sources.manage` 권한을 검사한다. GitHub 토큰은 서버에 암호화해 보관한다.
- `POST /api/sources/{source_id}/analyze`는 현재 참조를 commit SHA로 확인하고 `source_id/commit_sha/analysis_version` 당 하나의 분석을 예약한다. 커밋 확인 실패는 기준 프로젝트의 오류로 기록한다.
- `GET /api/sources/{source_id}/snapshots/{snapshot_id}`는 상태·제외 사유·읽은 파일의 경로와 SHA-256을 반환한다. `POST .../retry`는 같은 커밋의 실패 분석만 재개한다. 실패한 분석이 현재와 다른 분석 버전이면 같은 커밋의 현재 버전 분석을 예약한다. 준비된 분석은 DB에서 수정할 수 없다. 최신 분석의 지식 인덱스만 실패한 경우 재시도는 같은 커밋의 새 분석 스냅샷을 만든다.
- `POST .../preview`는 `{idea}`로 모델에 전달할 발췌, 공급자·모델, 동의 범위 `consent_scope`(현재 `plan+stage_packs.v2`: 기획 발췌 + API 명세·구현 계획·역할 검토를 만들 때 같은 코드 기준의 추가 발췌. 동의 문구는 코드 발췌와 이를 바탕으로 AI가 작성한 구현 계획·검토 결과가 같은 AI 공급자의 이후 단계 호출(기획 보강·검토·수정)에 포함될 수 있음을 함께 알린다. 이전 `plan+api_spec_pack.v1`은 API 명세 추가 발췌까지), 확인 fingerprint(발췌·모델·요청·동의 범위)를 계산한다. 프로젝트 생성은 이 범위를 `code_consent_scope`로 고정한다(mock 모드는 외부 전송이 없지만 같은 범위를 기록한다). live 모드의 직접 생성은 `code_consent`와 함께 미리보기의 `consent_scope`를 보내야 하며, 현재 범위와 다르면(값 없음 포함) 409다. 모델은 fingerprint로 묶인다. 이 요청에서 생성 모델을 호출하지 않는다. 하이브리드 근거 선택(`SOURCE_HYBRID_RETRIEVAL`)이 켜져 있고 스냅샷에 지식 인덱스가 있으면, 접근 확인 뒤 질문 텍스트가 임베딩 서버(`SOURCE_EMBEDDING_URL`)로 전달된다. 임베딩 실패는 `keyword_graph` 근거로 대체되며 사용한 경로는 `context.retrieval`에 남는다. live 모드에서 `SOURCE_LLM_PICK`(기본 true)이 켜져 있고 벡터 후보가 있으면, 근거 순위에 쓸 파일 선택을 위해 요청과 스냅샷 분석 파일 경로 목록(발췌 없음)이 코드 전송 확인 전에 설정한 AI 공급자·모델로 전달된다. 선택은 서버 메모리에 보관해 같은 요청의 프로젝트 생성이 재사용하며, 재사용할 수 없으면 근거가 달라져 409로 다시 확인을 요청한다. 선택 호출 실패는 선택 없이 진행한다. live 모드에서 `SOURCE_CONTENT_RERANK`(기본 true)가 켜져 있고 벡터 후보가 있으면, 최종 순위의 분석 파일 상위 30개(규칙 파일 제외)의 경로와 파일 골격(주석 첫 줄, import 앞 6줄, 클래스·함수·필드 선언처럼 보이는 줄, 파일당 1,200자 상한, 비밀 패턴 줄 제외)이 요청과 함께 코드 전송 확인 전에 같은 공급자·모델로 전달되어 후보 순서를 다시 매긴다. 그 순서로 근거 묶음을 먼저 채우며 `source_context` 형식은 같다. 재정렬도 서버 메모리에 보관해 같은 요청·후보의 프로젝트 생성이 재사용하고, 재사용할 수 없으면 409로 다시 확인을 요청한다. 게시 업무의 대화 시작은 잠금 밖에서 새로 정렬할 수 있다. 재정렬 실패·시간 초과(15초)는 기존 순서로 진행한다.
- 선택 기능을 켜면 스냅샷 분석 결과에 `knowledge_status` (`ready` 또는 `failed`)가 나타난다. 업무 소유자는 `POST /api/sources/{source_id}/snapshots/{snapshot_id}/knowledge/search`에 `{"idea":"검색할 질문"}`을 보내 코드 발췌 후보·커밋 메시지와 출처, 관련 경로를 조회할 수 있다. 인덱스 준비 전에는 409, 검색 서비스 장애에는 503을 반환한다.
- `GET /api/sources/{source_id}/snapshots/{snapshot_id}/knowledge/graph`는 저장된 Graphify 그래프를 파일 단위로 모아 `{graph_version, commit_sha, totals: {nodes, edges, files}, files: [{path, symbols, community, degree}], links: [{source, target, relation, count}], truncated}`를 반환한다. 다른 파일과의 간선 수(`degree`)가 많은 파일 200개(같으면 경로순)만 남기고, 남은 파일 사이의 간선만 `(source, target, relation)`별 개수로 합친다. 같은 파일 안의 간선은 뺀다. `community`는 그 파일 노드에 가장 많은 Graphify 커뮤니티(같으면 작은 번호)이며 없으면 `null`이다. 소유자 전용이며 다른 소유자·없는 스냅샷·지식 테이블이나 그래프 행이 없는 경우 모두 404다.
- `POST /api/projects`에 `source_id`와 `code_snapshot_id`를 함께 보내면 기존 프로젝트 기획이 된다. live에서는 동일 요청·스냅샷·모델의 `code_consent`가 필요하다. 미리보기와 같은 조건이면 생성 요청에서도 소유권·배정·스냅샷 연결·재요청 여부를 확인한 뒤에만 질문 텍스트를 임베딩 서버로 전달한다(생성 모델 호출 없음). `forked_from`은 같은 기준 프로젝트의 다른 스냅샷에 새 작업을 연결한다. 두 참조를 생략하면 신규 서비스 기획으로 처리한다.
- 소유권과 준비 상태를 서버에서 검사하고, 기준을 revision 0·생성 job과 한 트랜잭션으로 저장한다. `GET /api/projects?source_id=...`로 기준 프로젝트별 작업을 조회한다. 프로젝트의 기준 참조를 바꾸는 API는 제공하지 않는다.
- 기존 프로젝트의 생성에는 `implementation` 단계가 추가된다. 질문·수정·보정·역할 검토는 같은 기준의 고정 발췌를 받는다. 수정안의 근거 원문, 줄 범위, 경로, 내용 해시를 확정본의 서버 발급 기준과 대조한다. 구현 작업의 기존 대상 및 요구사항·근거·수용 기준 ID를 연결 검사한다.
- 구현 계획 추가 근거(`IMPLEMENTATION_EVIDENCE_PACK`, 기본 true, 동의 범위 `plan+stage_packs.v2` 프로젝트만): 생성 job의 `implementation` 단계 전에 같은 job의 기능·흐름으로 추가 발췌 묶음 `{version: "implementation_pack.v1", snapshot_id, retrieval, evidence(최대 20), hash}`을 만들어 snapshot의 `implementation_evidence`로 저장한다. `source_context.evidence`는 바뀌지 않는다. 구현 작업·적용 목록의 근거 ID는 `source_context.evidence` ∪ `implementation_evidence.evidence`로 검사한다. 한 번 저장한 묶음은 이후 AI 수정·보정·직접 편집에서 그대로 유지해야 하며, 바꾸거나 지우면 수정안 검증의 blocking(`implementation_evidence`), 직접 편집은 422다(직접 편집 snapshot에 키가 없으면, 예를 들어 묶음 이전 revision을 복원하면, 현재 묶음을 그대로 붙인다. 승인할 수정안에 키가 없으면(이전 API·worker가 쓴 수정안) 현재 확정본의 묶음을 붙여 저장한다). 묶음 발췌는 모델 호출 중 `implementation` 단계에만 보낸다(정책·대화·질문·수정·보정·경험 보강·의미 검토 호출은 기본 근거만, 후보 snapshot을 넘길 때도 `implementation_evidence`를 뺀다). 묶음 사용 여부(미사용 포함)는 그 단계의 첫 모델 호출 전에 job에 저장돼, 재시작 때 플래그가 달라도 바뀌지 않는다. 저장된 묶음은 쓰기 전에 형식·버전과 기획의 코드 기준(snapshot_id·hash)을 확인하고, 모델로 보내기 직전에는 각 발췌를 고정 코드와 대조한다. 하나라도 맞지 않거나 `null`이 아닌 다른 값(`{}`·`[]`·`false` 포함)이면 손상으로 보아 병합하지 않고 고정 문구로 실패한다(검토 시작 422, 생성 job·API 명세·검토 역할은 `failed`, 명세 조회 409). 동의 밖 모델 호출에 넘기는 기획(경험 보강·의미 검토·수정·보정 입력)에서는 묶음을 빼고, 구현 계획 자유 텍스트에 복사된 묶음 발췌도 가린다(저장본은 그대로). 이 묶음이 있는 확정본의 API 명세는 그 발췌를 기본 근거로 함께 쓴다. 모델 전송·검증·조회 직전마다 프로젝트 동의 범위가 `plan+stage_packs.v2`인지 다시 확인하며, 다르면(이전·복구 데이터) 저장된 묶음이 있어도 기본 근거만 쓴다.
- 역할 검토 추가 근거(`REVIEW_EVIDENCE_PACK`, 기본 true, 같은 동의 범위): 검토 처리 전에 기능과 구현 작업으로 만든 묶음 `review_pack.v1`을 검토 행에 한 번 저장한다(검토 대상 snapshot과 `snapshot_hash`는 그대로). 검토 근거의 `target_id`는 기획 항목, 기본 근거, 구현 계획 묶음, 검토 묶음의 ID다. 검토 조회 응답은 묶음 원문을 포함하지 않는다: 검토 묶음을 인용한 근거는 `quote` 대신 `{target_id, path, start_line, end_line}`이고, 응답의 `evidence_locations`(`{evidence_id, path, start_line, end_line}`)에 묶음 위치가 있다. 저장된 묶음이 코드 기준·고정 스냅샷과 맞지 않거나 동의 범위가 다르면 위치 없이 `target_id`만 남기고 `evidence_locations`는 빈 목록이다. 역할 결과는 묶음 인용문 없이 저장한다(위치만). 검토 묶음 ID는 같은 ID의 기획 항목보다 우선하며, 새 검토 묶음은 기획 항목 ID와 겹치는 발췌를 뺀다. 가림은 자유 텍스트 필드(요약·확인 항목·제목·근거 설명·권고·수용 기준)에만 하고, 심각도 같은 열거값·ID·경로는 바꾸지 않는다. 자유 텍스트에 복사된 인용문과, 인용하지 않은 것까지 포함한 검증된 검토 묶음 발췌(전체·줄 단위)는 공백 차이를 무시하고 `[제외된 근거]`로 가린다(공백을 줄여 8자 미만인 조각은 남긴다). 그래서 롤백한 이전 API도 원문을 내보내지 않는다. 조회 시에는 기획 항목·기본 근거(동의 범위에 맞으면 구현 묶음 포함)에 없는 ID의 인용을 모두 같은 방식으로 처리한다. 묶음 사용 여부는 첫 역할 실행 전에 정해진다. 역할을 실행한 뒤 플래그를 켜도 그 검토에는 묶음이 생기지 않는다. 저장된 묶음(JSON `null` 포함)의 형식·버전이 다르거나(손상) 코드 기준과 맞지 않으면, 대기 중인 역할을 고정 문구(`PACK_MISMATCH`)로 `failed` 처리한다. 그 역할을 재시도하면 이 검토는 다른 키로 보존하고 같은 대상의 새 검토(새 `id`, 모든 역할 대기)를 만들어 돌려준다. 이미 교체된 검토의 ID로 다시 보내면 현재 검토를 그대로 돌려준다. 고정한 모델 설정이 바뀐 검토는 묶음을 만들지 않고 역할이 실패한다.
- 승인 snapshot은 `source_context`와 `implementation`(있으면 `implementation_evidence`)을 보존한다. JSON에는 인계 지시 `handoff`를 추가하고 Markdown에는 고정 커밋·근거·적용 범위·구현 순서·검수·미결정을 포함한다.
- 역할 검토는 코드 스냅샷과 커밋도 표시한다. `attempts`에는 호출별 상태·시간·오류·응답 usage가 남는다. 프로세스 중단이나 공급자가 사용량을 반환하지 않은 경우에는 확인 가능한 상태만 기록한다.

## H-PlanIT 업무 대화 계약 (2026-11-16)

기존 API와 불변 revision 계약을 유지하며 다음 흐름을 추가한다. 이 문단은 2026-11-16 당시 범위의 기록이다. 계정/권한 관리는 이후 구현되어 [DB 계정·로그인·권한 (2026-11-20)](#db-계정로그인권한-2026-11-20)에 계약이 있으며, IT 최종 승인 분리는 현재도 후속 범위다. 화면의 ‘현업 확인본 저장’은 기존 approve에 해당하며 IT 승인 상태를 만들지 않는다.

- 홈은 게시된 업무를 선택한다. 첫 업무 설명을 전송할 때 `POST /api/projects`에 `start_mode=conversation`, `planning_intent=new_feature|improve|process`, `source_publication_id`와 대응하는 source/snapshot을 보낸다. 응답은 202 `{id, status: queued|running|completed|failed, project_id, error}`이며 요청 안에서는 잠금 없는 권한·게시 기준 검사만 하고 임베딩·모델을 호출하지 않는다. worker가 근거(임베딩·LLM 파일 선택·재정렬)를 계산한 뒤 프로젝트·revision 0·첫 메시지·discuss job을 한 트랜잭션에 원자 저장하고 시작 요청을 completed로 바꾼다. 상태는 소유자만 `GET /api/projects/starts/{id}`로 조회한다(그 외 404). `id`는 만들어질 프로젝트 ID이자 멱등 키다. 프로젝트가 이미 있으면 201로 그 프로젝트를, 같은 요청의 시작 행이면 그 상태를(failed는 다시 queued) 반환하고, 다른 요청이면 409다. 기존 generate 모드와 source 없는 과거 기획은 호환한다(직접 생성은 201 동기 처리).
- `POST /api/projects/{id}/jobs`의 kind는 generate/revise/discuss/repair다. discuss는 업무 대화와 `project.conversation_brief`만 저장한다. generate/revise는 사용자의 명시적인 작성 요청에서 실행한다. 실행에는 prompt_version, 대화 요약과 최근 대화(최대 24,000자), 대상 항목을 고정한다.
- 미확정 초안을 수정할 때 `base_proposal_id`를 지정한다. 해당 candidate가 생성 기준이며 확정 revision은 그대로다. 현재 pending ID와 일치하지 않으면 409다. 이전 waiting_review job은 completed로 정리하지만 pending candidate는 새 결과의 저장 성공 때만 superseded로 전환한다. 실패·취소는 이전 candidate를 보존한다.
- 직접 편집은 `base_proposal_id`를 지원한다. conversation 모드의 편집은 현재 pending ID를 검증한다. 승인 시 서버 검증과 기준 revision 대비 diff를 다시 적용한다.
- Bundle은 프로젝트의 업무 요약, job의 대화 결과/suggestions, `changed_block_ids`를 제공한다. 변경 요소는 생성의 기준 초안 또는 현업 확인본과 비교하며 재접속 후에도 복원된다.

### 업무 게시와 코드 기준

- `POST /api/sources/{id}/snapshots/{snapshot_id}/publication-preview`는 선택적 design_profile을 받고 사용 가능한 필터링된 파일 manifest, 발췌 예시, 공급자/모델, 디자인, `consent_scope`, fingerprint(동의 범위 포함)를 반환한다. 외부 모델을 호출하지 않는다.
- `POST /api/sources/{id}/publish`는 snapshot_id/design_profile/fingerprint와 확인 화면에 보인 미리보기의 `consent_scope`·`model`을 받는다. 둘 중 하나라도 현재 서버의 동의 범위·모델과 다르면(값 없음 포함) 409다. 소유자가 확인한 전체 허용 manifest·모델·디자인·동의 범위를 불변 publication으로 저장한다. 이 publication으로 시작한 기획은 publication의 동의 범위를 그대로 고정한다(011 이전 publication은 범위 없음). 같은 fingerprint 재요청은 같은 publication을 반환한다.
- 새 업무 대화는 현재 게시된 publication을 검증하고 요청 관련 발췌와 디자인을 revision 0에 고정한다. 게시 확인 화면의 공급자/모델은 게시 시점의 확인용이며 대화 시작 때 게시본의 모델과 현재 서버 AI 설정이 같은지 검사하지 않는다. 프로젝트는 시작 시점의 현재 서버 공급자/모델/모드로 코드 전송 동의(`code_model_consent`)를 고정하고(mock이면 없음), 게시본의 `consent_scope`는 그대로 따른다. 이미 만든 프로젝트·job의 저장 값은 생성 당시 기록이며 다른 설정에서도 현재 설정으로 이어 실행한다.
- `POST /api/sources/{id}/check`는 5분 간격으로만 백그라운드에서 코드 변경 확인을 예약한다. 현재 기획이나 게시된 기준은 자동 교체하지 않는다. 원본 UI 준비 대상 저장소(MES·`prepare_ui`)는 확인한 커밋이 현재 분석 커밋과 다르거나, 현재 스냅샷의 분석 버전이 지금 설정의 분석 버전과 다르거나, 미커밋 변경이 있을 때만 새 UI 준비·설정 작업을 만든다. 커밋 확인에 성공하면 새 작업이 없어도 저장소의 마지막 오류를 지우고 미커밋 여부를 갱신한다. 같은 커밋이면 기존 준비를 유지하고 어댑터·검증 버전이 바뀐 경우에만 다시 예약한다.
- 기존의 요청별 코드 preview/consent API는 이전 generate 모드에서 유지한다. 게시 기능의 소유권은 기존 인증을 사용하며 IT라는 표시는 새로운 역할 권한을 뜻하지 않는다.

### 제한된 화면 디자인

Snapshot의 선택적 design_profile은 검증된 hex 색상 4개, 열거형 글꼴/공통 배치, 8~32px 간격과 0~24px 모서리 값, 분석된 근거 파일 목록이다. 정적 소스에서 확인 가능한 CSS 값만 후보로 추출하고 소유자가 보완한다. 임의 CSS나 스크립트를 실행하지 않는다.

Screen에 form/list/detail/dashboard layout, Block에 header/navigation/filters/content/actions region을 추가한다. table block은 columns와 열 수가 일치하는 rows를 사용한다. 구형 데이터는 기본 배치로 표시한다. 디자인 기준은 AI 결과에서 변경할 수 없으며 서버가 보존한다.


### 짧은 업무 초안 우선 (2026-12-06)

새 업무대화의 `discuss`는 `business.v13`을 고정한다. 기존 준비 작업도 읽는다. 변경할 업무와 화면, 사용자가 화면에서 하려는 일, 필요한 변화에 미결정 사항이 있으면 `partial.discussion.questions`에 한 묶음으로 제공한다. 질문은 `key`, `title`, `description`, `options`를 사용한다. 원본 UI 준비가 필요하면 `partial.discussion.source_blocker`에 사유를 제공한다. 업무 초안과 답은 기존 대화 메시지와 `project.conversation_brief`에 저장한다.

새 첫 상세 생성 `business.v14`는 산출물 생성 전에 `readiness`를 실행한다. 이전 worker는 새 작업 버전을 처리하지 않는다. 필수 결정이 있으면 기존 `awaiting_answers`로 전환한다. 답변 요청에는 기준 버전과 현재 `question_round`, 해당 회차 질문 키로 구성한 비어 있지 않은 `answers`를 보낸다. 결정된 답변을 한 건 이상 제출하면 같은 작업을 재개한다. 이미 해결한 질문은 다시 묻지 않는다(같은 key 또는 공백·문장부호를 뺀 같은 제목). 회차 횟수에 제한은 없지만 같은 질문은 한 번만 다시 묻는다. 바꿀 화면·참고 화면 질문의 답은 서버가 검증된 화면으로 해석해 고정하고, 해석된 화면을 가리키는 결정은 다시 묻지 않는다. 두 번 답해도 해석되지 않으면 답과 비슷한 화면으로 좁혀 한 번 더 묻고, 그래도 정하지 못하면 질문을 반복하지 않고 준비 사유를 표시한다. 검증된 원본이 없거나 요청한 기존 화면 변경을 원본에서 지원하지 않으면 준비 사유를 표시하고 생성 작업을 종료한다. 신규 화면에는 사용자가 지정한 검증된 화면을 파생 기준으로 연결한다. 이전 `business.v7/v8` 작업과 승인 계약은 기존 규칙을 따른다.

`business.v15`(2026-12-10)는 v14와 같은 지침·질문 계약을 쓰되 정책 단계를 겹쳐 실행한다. 정책 추출은 readiness와 동시에, 정책 점검은 기획서·기능·흐름·화면 작성과 동시에 실행한다. 기획서·기능·흐름·화면은 추출된 업무 정책으로 작성하고, 구현 계획·경험·의미 검토·보정과 proposal의 `planning.policies`는 점검된 정책을 쓴다. readiness가 질문하면 그 회차의 추출 결과는 저장하지 않는다. 이전 `business.v14` 작업은 기존 순서로 처리한다.

첫 상세 생성 미리 생성(`DRAFT_PREFETCH`, 기본 true): `business.v13` 업무대화가 질문과 준비 사유 없이 끝나면 서버는 같은 프로젝트에 보이지 않는 첫 상세 생성 작업(현재 `business.v15`)을 시작한다. 이 작업은 프로젝트 상세·목록의 job과 진행 상태, 진행 중 409 검사에 나타나지 않고 메시지·수정안을 만들지 않는다. 질문이 필요하거나 실패하면 흔적 없이 끝난다. 사용자가 마지막 사용자 메시지를 request로 생성을 요청하고(화면의 '상세 기획 만들기') 기준 버전·코드 기준·대화 이력·요약·원본 UI 기준이 미리 생성 때와 같으면, 새 작업은 미리 생성의 단계 결과와 usage를 이어받아 남은 단계만 실행한다. 응답 계약(201 job, 이후 `waiting_review`와 proposal)은 같다. 새 작업 요청(대화 포함)은 미리 생성을 항상 폐기한다.

첫 초안 보완 지연(2026-12-10): `business.v14`·`business.v15` generate job은 prd·features·flow·wireframes가 준비되면 job을 running에 둔 채 그 결과로 proposal(`job_id`=그 job, planning·implementation 없음)을 먼저 저장한다. 프로젝트 상세는 이 proposal과 진행 중 job을 함께 반환하며 `proposal.validation.state`는 `running`이다. 구현 계획·경험 설계·의미 검토·보정이 끝나면 한 트랜잭션에서 같은 proposal 행(ID·created_at 유지)의 candidate·issues·diff·검토 답변·review_changes를 최종 결과로 바꾸고, job을 `waiting_review`로 바꾸며 초안 준비 메시지를 남긴다. 그 전까지 승인·거절·직접 편집·AI 수정 요청·검토 준비(`review/prepare`)·검토 답변·반영·재검증·첫 초안 평가는 409다. 후처리가 실패하거나 job이 취소되면 먼저 저장한 proposal을 지운다(job은 failed/cancelled). 검사 전 초안을 승인 가능한 상태로 남기지 않으며, 프로젝트는 첫 초안 생성 실패 뒤와 같아 생성을 다시 요청할 수 있다. revise·repair·검토 반영과 이전 버전 작업은 끝난 뒤 한 번에 저장한다. `business.v15` generate job은 구현 계획을 경험 설계와 동시에 실행해 의미 검토 전에 합치고, 첫 검사의 차단이 의미 검토 지적뿐이면(구조·근거 차단·의미 검토 충돌 없음) 보정하지 않고 그 지적을 검토 항목으로 남긴다(확정을 막지 않으며 답하지 않으면 IT 확인 메모). 같은 job이 끝나기 전에 현업 검토 계획을 만들어 job 종료 트랜잭션에서 저장하므로 `review/prepare`는 보통 모델 호출 없이 끝난다(저장하지 못하면 기존처럼 `review/prepare`가 만든다). 확정본의 `implementation`·`implementation_evidence` 계약은 바뀌지 않는다.

미리 생성 넘겨받기(2026-12-10): 일치하는 미리 생성이 아직 대기·실행 중이면 새 job 행을 만들지 않고 미리 생성 행이 사용자 job이 된다(같은 job ID, 상태는 사용자 job의 queued 또는 running). 실행 중이던 모델 호출은 버리지 않는다. 201 응답 job의 `id`는 요청 `id`와 다를 수 있으며 화면은 응답 job과 프로젝트 상세를 따른다. 같은 요청 `id`의 재요청은 같은 job을 반환한다. 완료된 미리 생성은 위처럼 단계 결과를 새 job에 복사한다.

### 이전 현업 대화 질문 카드 (2026-11-17)
`business.v2`에 고정된 이전 대화는 기존 지침을 사용한다. `discuss`는 `requirement_evaluation.md`를 읽고, 생성 단계는 `business.v2.md`를 읽는다. `discuss` 결과는 기존 `reply`, `brief`, `suggestions`와 `questions`를 반환한다. 질문은 최대 2개이며, 질문마다 고유한 `key`, `title`, 선택지 `options` 2~5개를 제공한다. 화면에서는 직접 입력도 제공하며 두 카드가 있으면 두 답변을 한 번에 전송할 수 있다. 질문과 선택지는 다음 대화를 위해 assistant 기록에 저장한다. 내용이 충분하면 작성 행동을 안내한다. 기존 `business.v1`과 `awaiting_answers`는 기존 계약으로 처리한다.

### 첫 AI 초안의 질문 평가

작성자용 프로젝트 상세의 `question_feedback`은 첫 AI 초안이 검토 대기 중이고 그 생성 job이 최신 작업일 때 `{proposal_id, question_count}`를 반환한다. 그 외에는 `null`이다. 질문 수에는 업무 대화의 카드와 초안 생성 중 받은 정책 확인 질문의 모든 회차가 포함된다.

`POST /api/projects/{project_id}/proposals/{proposal_id}/question-feedback`은 작성자가 선택한 `{result, reasons?, other?}`를 받는다. `result`는 `appropriate` 또는 `inappropriate`다. 부적합이면 질문 카드 유무에 맞는 `reasons`를 하나 이상 고른다. `other` 사유를 선택한 경우 텍스트 입력이 필수다. 첫 정상 응답과 같은 초안에 대한 추가 요청은 `{status: "saved"}`를 반환하며, 파일에는 처음 제출한 사례 한 건을 유지한다. 사용자 입력, 질문 카드, 사유는 서버 전용 Markdown에 보관한다.

`business.v2`·`business.v4`의 실제 모델 `discuss`는 같은 작성자·업무·공급자·모델·AI 모드의 최근 사례를 적합성과 부적합성별로 최대 2개씩 참고한다. 사례는 사용자 입력 데이터로 전달하며, 다른 기획 단계에서는 읽지 않는다. 사용할 수 있는 사례가 없으면 기본 판단 지침으로 대화를 진행한다.


### 문서를 보며 내용 확인 (2026-11-17)
내용 확인 진입 시 과거 버전 선택을 해제하고 현재 pending 초안을 보여준다. 초안이 없으면 최신 현업 확인본, 확인본도 없으면 대화·작성 안내를 표시한다. 기획 내용 → 담당자·처리 순서·업무 규칙 → 업무 흐름 → 화면 시안 순으로 이동하며 이름이 있는 실제 항목을 선택·강조한다. 모바일에서는 문서와 안내를 전환한다. 선택한 문서 항목은 기존 target_id와 base_proposal_id로 수정 대화에 전달한다.
첫 초안은 전체 문서, 이후 수정안은 마지막 현업 확인본 기준의 변경 항목을 먼저 안내한다. 변경 건수와 필드 비교는 접힌 상세에 보관한다. 현업의 가정·정책·삭제 확인과 시스템의 연결 보정을 구분하고, 기술 원문은 IT 상세 검토에 제공한다. 기존 acknowledge_warnings·blocking·busy 저장 제한을 유지하며 API/DB/프롬프트 계약은 변경하지 않는다. 안내는 저장된 산출물과 검증 결과로 만들고 별도 모델 요약을 호출하지 않는다.

프로젝트 묶음 조회는 읽기 전용 반복 읽기 트랜잭션으로 프로젝트·확인본·초안·작업·메시지를 같은 시점에 반환한다. 작업 완료와 초안 저장이 조회 사이에 일어나도 완료 상태만 먼저 노출하지 않는다.


### DB 계정·로그인·권한 (2026-11-20)

브라우저 앱은 서버 AccountService만 사용한다. 계정·역할·활성 상태는 `studio_accounts`, 역할별 권한은 `studio_role_permissions`, 등록/변경 작업은 `studio_account_operations`, 세션은 `studio_auth_sessions`, 이력은 `studio_audit`, 로그인 제한은 `studio_login_attempts`에 저장한다. 비밀번호 검증은 Supabase Auth가 수행하며 앱 테이블(DB)에는 비밀번호와 검증값을 저장하지 않는다. sessionStorage(탭 수명)에는 서버가 발급한 세션 토큰·만료 시각, 요청 재시도용 작업 ID와 작업 키(생성은 로그인 ID·이름·역할, 재설정은 대상 계정 ID), 업무 임시 입력(`drafts.ts`), GitHub 연결 폼 입력(`githubConnection.ts`)을 보관한다. 재시도 동일성 비교용 비밀번호 원문은 페이지 메모리에만 남는다. 요청 성공, 작업 대체(`account_operation_superseded`) 거절, 명시적 로그아웃, 새로고침 때 사라지며 그 밖의 실패 뒤와 인증 만료만으로는 지워지지 않는다. 다만 성공·작업 대체 정리(`forget`)는 sessionStorage 작업 ID 갱신이 먼저이고 이 쓰기가 실패하면 메모리 삭제 전에 예외가 나 원문이 남을 수 있으며, 로그아웃도 세션·작업 ID의 저장소 정리를 먼저 하므로 저장소 작업이 실패하면 메모리 정리에 이르지 못할 수 있다. localStorage·sessionStorage 등 브라우저 영속 저장소에는 비밀번호와 검증값을 저장하지 않는다. 이전 목업 계정/세션은 초기화 시 제거하며 `local:` 토큰이나 브라우저 권한 변조로 로그인할 수 없다.

- `POST /api/auth/login`: ID·비밀번호로 로그인한다. 응답은 access/refresh token, expires_in, identity(account/policy)다.
- `POST /api/auth/refresh`, `POST /api/auth/logout`, `GET /api/auth/me`: 갱신·세션 해제·현재 DB 계정/정책 조회다. 서버는 JWT와 등록된 세션 버전·계정 활성 상태를 확인한다.
- `GET/POST /api/accounts`, `PATCH /api/accounts/{account_id}`, `POST /api/accounts/{account_id}/reset-password`: 관리자 계정 조회·등록·이름/역할/상태 변경·비밀번호 재설정이다. 생성·재설정은 operation_id로 재시도하며 다른 입력에 같은 ID를 사용하면 409다.
- `GET /api/accounts/assignment-options`: 업무 배정 권한으로 활성 계정의 배정용 최소 필드를 조회한다.
- `GET /api/roles`, `PUT /api/roles/{role}/{permission}`, `GET /api/audit`: 관리자 정책·감사 이력 관리다. 계정/권한/감사 기능은 관리자에게 고정한다. 마지막 활성 관리자의 사용 중지·역할 해제는 409다.

서버가 요청마다 권한을 검사하며 권한 부족은 403이다. 역할·활성 상태·비밀번호 변경은 세션을 해제한다. 화면은 서버 정책을 표시하고 탭 간 알림·포커스·주기적 조회로 변경을 반영한다. 로그인 전 보호된 데이터를 요청하지 않으며 새로고침은 등록된 서버 세션으로 복원한다.

로그인 폼의 마지막 키보드 이벤트에서 Caps Lock이 켜진 것으로 확인되고 비밀번호 입력칸에 포커스가 있으면, 비밀번호 표시 여부와 관계없이 입력칸 아래의 상태 영역에 ‘Caps Lock이 켜져 있습니다.’를 표시한다. Caps Lock이 꺼지거나 입력칸의 포커스가 벗어나면 문구를 숨긴다. 창이 포커스를 잃으면 확인한 상태를 초기화한다. 페이지를 처음 열거나 창으로 돌아온 뒤에는 로그인 폼에서 상태를 확인할 수 있는 첫 키보드 이벤트까지 문구를 표시하지 않는다.

`seed-test-accounts`는 local Supabase 환경에서 admin(ADMINISTRATOR)/user1(USER1)/user2(USER2)/developer1(DEVELOPER)를 명시적으로 구성하는 관리 명령이다. 비밀번호는 대화형 또는 파일로 받고 앱 시작 시 자동 실행하지 않는다. 없는 계정만 생성하며 기존 계정 ID·권한·표시 이름·비밀번호는 유지한다. 예상 역할·활성 상태가 다르면 충돌을 보고하고, `--reset-passwords`를 지정한 경우에만 기존 비밀번호와 세션을 변경한다. 초기 USER1/USER2의 기획 권한은 동일하며 DEVELOPER는 `plans.read`만 기본 허용한다. 기존 정책 행은 덮어쓰지 않는다. 브라우저 목업의 계정 ID·검증값과 기존 로컬 DB 데이터는 자동 이전하지 않는다.

## 업무 배정

`studio_source_assignments(source_id,account_id)`는 서버 관계다. GET 업무 목록은 소유 업무와 배정받은 게시 업무를 합친다. 배정자는 이름·설명·게시 ID/스냅샷·게시 시각·모델 정보만 받으며, 저장소 경로와 분석 상세는 업무 소유자에게만 제공한다. `can_manage`는 소유 여부이고 역할 권한과 별도로 판단한다.

배정 조회/변경은 `GET /api/sources/{id}/assignments`, `PUT/DELETE /api/sources/{id}/assignments/{account_id}`다. 인증 actor는 토큰에서만 얻는다. 업무 소유자는 본인 업무를, 실제 인증(Supabase) 모드의 ADMINISTRATOR는 게시된 모든 업무를 배정한다(저장소 경로·분석 상세는 받지 않는다). 그 외에는 동일한 404다. `GET /api/sources/assignable`은 `sources.assign` 권한이 필요하며 ADMINISTRATOR에게는 게시된 모든 업무를, 나머지에게는 본인의 게시 업무를 `[{id,name,description,published_at}]`로 반환한다. 게시 업무만 배정한다. 프로젝트 생성은 소유자 또는 배정자를 검사하고 프로젝트 owner는 항상 인증 actor다. 다른 사람의 기획에 대한 관리자 예외는 없다(배정 관리는 기획 열람과 별개다).

새 AI 요청·질문 답변 재개·역할 검토 시작/재시도는 source row를 잠그고 배정을 재검사한다. 배정 해제와 새 작업 시작은 같은 잠금으로 직렬화하며 이미 시작한 작업은 고정된 기준으로 완료할 수 있다. 동일 실행 ID의 재요청은 새 작업을 만들지 않는다. 배정 해제 뒤에도 본인 프로젝트·revision·확인본 내보내기는 유지한다. 프로젝트 묶음의 `source_access`로 화면에도 상태를 안내한다.

005 마이그레이션은 project source/owner 복합 FK를 source FK로 대체한다. snapshot/source 복합 FK와 프로젝트 기준·publication·revision 불변성은 유지한다. 기획 기능 허용 정책과 소유권·배정 조건은 서버에서 함께 검사한다.

## 인증 안정화·현업 진행 상태 보완 (2026-11-23)

- reset은 계정 ready/active를 변경하지 않고 operation과 세션 폐기를 관리한다. 완료된 operation 재요청은 멱등이며 오래된 미완료 reset이 새 reset을 덮어쓰지 못한다. 원격 쓰기 결과가 불명확하면503 `detail.code=auth_write_uncertain`이며 재인증 후 재시도할 수 있다. 인증 서버429/JWKS 연결503을 인증 실패401과 구분한다.
- 자격증명 실패는 계정별15분30회, IP 전체 요청은 별도15분600회다. 성공 로그인/인증 인프라 오류는 자격증명 실패에 포함하지 않는다.
- 감사 조회의 기존 `before`와 `limit`를 유지하며 `{items,next}`의 next는 문자열/null이다. 이력 화면이 이전 페이지를 이어서 조회한다.
- 프로젝트 목록에 읽기 전용 `progress_status`를 추가한다. 최신 작업이 답변 대기이면 awaiting_answers, queued/running이면 generating, 최신 실패이면 failed, pending 초안이면 review_ready, 확인본이 있으면 confirmed, 나머지는 conversation이다. 취소된 작업과 실패하지 않은 대화 작업은 이 상태 계산에서 제외한다. 더 나중에 완료된 대화는 이전 대화 실패 표시를 해제하지만 문서 생성 실패를 해제하지는 않는다.
- 업무 선택과 목록 필터는 독립이다. 업무 선택 후 설명에서 유형(기본 improve)을 변경할 수 있다. 생성 전에는 대화/업무 요약, 생성 후에는 기존 산출물과 확인 안내를 표시한다. 현재 질문은 중복 표시하지 않으며 기존 대화 기록은 유지한다. 현업 대화에서 초안·수정안 생성이 최근 사용자 메시지를 재사용해도 같은 대화 기록을 한 번 더 추가하지 않는다.
- 미전송 입력은 생성에 암묵적으로 포함하지 않고 먼저 전송하도록 안내한다. 같은 탭에서 계정별 임시 입력과 기준 버전에 연결된 직접 편집을 복원한다. 인증 만료 시 보존하며 명시적 로그아웃 시 제거한다. 임시 보관은 서버 저장/확정과 다르다. 기존 확인본만 내보내며 자동 승인·외부 전달은 추가하지 않는다.

계정 등록 재시도는 pending 계정의 loginId/이름/역할이 동일한 경우 기존 계정/인증 UID를 사용해 완료한다. 새 작업에서 요청한 비밀번호를 실제로 적용한 뒤 ready로 전환한다. ready 계정 중복 등록 및 pending 메타데이터 불일치는409이며, 오래된 미완료 작업은 새 작업을 덮어쓰지 못한다.

### 공유 조회 API

배정된 USER/DEVELOPER는 공유 API(`/api/shared`)로만 읽는다. 기획 원문 편집과 작성자 API(`/api/projects`)는 소유자 전용이다. 기획 조회에는 `plans.read`가 필요하다. DEVELOPER는 배정·업무 연결·게시 여부와 관계없이 승인된 revision 1 이상을 공유 API로 조회할 수 있다. 미배정 기획의 진행 중 수정안은 반환하지 않는다. Supabase 모드의 ADMINISTRATOR는 배정돼 있어도 403이며 소유 업무라는 이유만으로 허용하지 않는다. 조회 범위 밖의 리소스는 없는 리소스와 동일한 404다. mock 인증은 역할 검사를 생략하지만 배정은 검사한다.

- `GET /api/shared/projects`: DEVELOPER의 전체 현업 확정본 목록. 업무별 목록의 공통 필드와 현재 확정 버전의 `review_progress`를 반환하며 상태는 confirmed다.
- `GET /api/shared/sources`: 배정된 게시 업무 `[{id,name}]`.
- `GET /api/shared/sources/{source_id}/projects`: 업무의 모든 기획 `[{id,title,author_name,mine,status,current_version,updated_at}]`, `updated_at` 내림차순. `status`는 `draft`/`confirmed`/`preparing`.
- `GET /api/shared/projects/{project_id}`: 위 필드와 `source_id`(업무가 없으면 null), `assigned`(게시 업무의 현재 배정 여부), `revisions[{version,created_at}]`, `draft`, `confirmed`, `ui_runtime`(`{url}` 또는 null, [원본 UI 런타임](../source-ui-runtime.md)). 읽기 전용 REPEATABLE READ.
- `GET /api/shared/projects/{project_id}/revisions/{version}`: `{version,created_at,snapshot}`. 버전 0은 404.

공개 산출물은 `prd`, `requirements`, `features`, `flow`, `screens`, `design_profile`(`evidence`는 빈 목록)이다. `idea`, `conversation_brief`, 메시지, job 값, proposal/revision `summary`, issues/diff는 반환하지 않는다. 첫 설명에서 자동 생성된 `title`은 숨기고 `prd.title` 또는 "제목 미정"을 쓴다. 모든 공유 응답(목록·상세 제목, `draft`, `confirmed`, revision `snapshot`)에서 `prd.title`이 같은 값이면 "제목 미정"으로 바꾼다(작성자가 바꾼 프로젝트 제목은 그대로 공유). 구현은 `backend/app/shared_api.py`다.

### DEVELOPER 전용 API 명세

`specs.read`는 DEVELOPER에게만 고정한다. DB 값이나 ADMIN 설정으로 바꿀 수 없다. 조회와 생성에는 `plans.read`와 현재 배정도 필요하다. 다른 역할은 리소스를 조회하기 전에 403이다. 작성자 API, 내보내기, 역할 검토에는 명세를 포함하지 않는다.

- `GET /api/shared/projects/{id}/revisions/{version}/api-spec`: `version, status, result, error, updated_at, can_generate, blocked_reason`을 반환한다. 행이 없으면 `missing`이며 조회로 행을 만들거나 바꾸지 않는다. `result`는 완료됐을 때만 있다. 근거는 `{evidence_id, path, start_line, end_line}`이고 코드 인용문, 사용량, 모델, 시도 기록은 공개하지 않는다. 근거 위치는 확인본의 기본 근거와 명세 행에 고정 저장한 추가 근거 묶음(`API_SPEC_EVIDENCE_PACK`)을 함께 찾는다. 묶음을 써서 만든 결과에는 `result.retrieval`(`vector_graph`/`keyword_graph`/`keyword`는 추가 근거를 찾은 경로, `none`은 기획에 기능이 없어 검색하지 않음·빈 묶음, `consent_scope`는 프로젝트의 코드 전송 동의가 추가 발췌를 포함하기 전 범위라 기본 근거만 사용)이 있고, 묶음 없이 만든 결과(플래그 off로 생성, 011 이전 결과)에는 키가 없다. 저장된 묶음이 기획의 코드 기준(snapshot_id·hash)이나 고정 스냅샷의 발췌(경로·파일 해시·줄 범위·원문)와 맞지 않으면 그 묶음의 근거 위치는 반환하지 않는다. 묶음을 만들 때 기능 설명으로 만든 질의가 임베딩 서버(`SOURCE_EMBEDDING_URL`)로 전달될 수 있다.
- `POST .../api-spec/generate`: `missing/failed`를 `queued`로 바꾼다. 현재 AI 설정을 기록하고 이전 시도 기록은 유지한다. `queued/running`은 현재 상태를 반환하고, 완료됐으면 409다. 작성자의 현재 배정은 확인하지 않는다.

### API 경로 확인 결과

`verification`은 확인기 버전, 최종 판단과 이유, 기존 API별 확인 결과를 저장한다. 상태는 `confirmed/unconfirmed`다. 미확인 이유는 `not_found/uncited_file/ambiguous_app/verifier_error/unknown_evidence/quote_mismatch` 중 하나다. 기존 API(reuse/modify)의 인용이 고정 발췌로 뒷받침되지 않으면 명세 전체를 실패시키지 않고(추가 모델 호출 없음) 그 인용만 제거해 근거로 쓰지 않는다. 모델 입력(기본 근거 + 근거 묶음)에 없는 근거 ID는 `unknown_evidence`, 있는 ID인데 인용문이 발췌에 없으면(공백뿐인 인용 포함) `quote_mismatch`이며, 남은 인용과 관계없이 그 항목을 해당 이유로 미확인 처리한다(둘 다면 `unknown_evidence`). 인용이 모두 제거돼 근거가 없어도 형식 오류로 보지 않는다. AI의 `action`·`decision`은 그대로 두고 서버 최종 판단만 기존 규칙(`none`에 미확인 기존 API가 있으면 `undetermined`)을 따르며, 모든 항목이 이렇게 미확인이면(새 API 없음) 최종 판단은 `undetermined`다. 제거 사실은 결과 `unknown_evidence`·`quote_mismatch`(`[{endpoint_id, evidence_ids}]`)에 저장하고, 개발자 조회에는 `[{endpoint_id, count}]`만 반환한다(제거가 없으면 키 없음). 제거한 근거 ID와 8자 이상인 제거 인용문은 저장 전에 명세의 자유 텍스트(요약·판단 이유·설명·변경 내용·인증·필드 설명·가정·미결정 사항)에서 `[제외된 근거]`로 가린다(ID·경로·메서드·필드 이름 같은 구조 값은 바꾸지 않음). 개발자 조회 응답은 인용문을 내보내지 않으므로, 저장된 인용문과 조회 시 확인된 발췌(기본 근거·구현 묶음·API 명세 묶음, 전체·줄 단위)가 명세 자유 텍스트 필드(요약·판단 이유·제목·설명·변경 내용·인증·가정·미결정 사항)나 `verification.reason`에 복사돼 있으면(상태·항목별 이유 코드 같은 열거값은 바꾸지 않음) 공백 차이를 무시하고 `[제외된 근거]`로 가린다(공백을 줄여 8자 미만인 조각은 남긴다). 새 API(create)가 근거를 인용하거나 처음부터 근거가 없는 기존 API는 기존처럼 형식 오류로 실패한다. 확인된 항목에는 선언 파일과 줄 번호, 메서드 제한이 없는지, 설정 접두사를 비교에서 제외했는지가 포함된다. 지원 범위는 [백엔드 안내](../../rules/backend.md#api-경로-확인)를 따른다.

## 정책·모의 실행 확장

Snapshot.planning은 선택 필드이며 과거 revision은 그대로 읽는다. 정책·추적 관계·BDD·제한된 JSON 모의 동작을 포함한다. 기존 생성 작업의 중요한 질문은 answers API에 question_round를 전달하며, 새 업무 대화의 상세 생성에는 질문이 없다. [상세 계약](../planning-simulation.md), [합성 예시](../../frontend/tests/simulation-fixture.json).

## 저장소 업무 UI 배치 확장

Screen.layout의 workspace/master_detail, Block.region의 detail, 선택적 column_widths(기본 [], 지정 시 열 수 일치·40~800px), 최대 40열을 지원한다. 이전 JSON은 그대로 읽는다. 생성 힌트는 고정 분석본에서 기존 job.partial에 저장하며 새 공개 API나 DB 테이블은 없다. [구성·호환·검증](../repository-ui-wireframes.md).

### 질문 제목과 설명

질문 객체는 `key`, `title`, `options`와 선택적 `description`(문자열 또는 null)을 갖는다. `title`은 짧은 업무 주제, `description`은 배경·확인 이유다. 정책 확인 질문은 conflict의 title/reason을 각각 전달한다. 새 질문은 카드에서 제목과 설명을 별도 문단으로 표시한다. 설명이 누락·null·빈 문자열인 기존 질문은 원문을 임의 분리하거나 저장 데이터를 변경하지 않고 보통 굵기로 표시한다. 질문 ID·key·답변 제출 계약은 유지하며 대화 기록에는 설명도 포함한다.

### 원본 UI 표시 설정

Screen의 source_screen_id/presentation, Block의 source_element_id/presentation은 선택적 nullable 필드다. presentation은 서버가 고정 분석본에서 검증한 표시값으로 채운다. 화면은 셸·탭·가로/세로 배치·조회조건 열 수와 SourceStyle을, 요소는 text/number/date/select/checkbox/textarea·40~800px 폭·primary/secondary/danger 강조·정적 옵션을 지원한다. 색상은 #RRGGBB, 글꼴은 기존 계열 열거값, 크기는 snapshot.schema.json의 제한을 따른다. 직접 편집은 해당 참조·표시값을 변경하지 못한다(422). 공유 snapshot은 원본 참조를 제거하고 표시 설정을 제공한다. JSON export는 표시값을 포함한다. 기존 JSON·revision은 변환하지 않는다. [추출·우선순위·호환성](../repository-ui-wireframes.md#원본-구성스타일-반영-v2).

## PDF 첨부

업로드·메시지 첨부·페이지 분석·planning.v2 문서 근거·보관 계약은 [PDF 업무 기획](../pdf-planning.md)을 따른다. 기존 API 입력은 attachment_ids=[]로 호환되며 기존 고정 프롬프트와 planning.v1은 유지한다.

- [MES 원본 UI 준비·시안 계약 v1](native-ui.md): 고정 번들, 준비 gate, 선언된 변경과 실패 처리.

- [저장소 공통 원본 UI 활성화 v1](repository-native-ui.md): admin(IT)의 앱 선택·AI 어댑터·격리 검증·코드/원본 비교 승인과 기존 MES 보존.

## 확정본 IT상세검토와 파일 제공

현업 확정 후 기획서는 PDF로 제공한다. 개발 인계는 같은 버전의 개발·기획·보안·UX·QA 분석이 모두 성공하면 시작한다. GET handoff는 분석 상태와 조치 목록을 반환한다. POST handoff는 기존 분석에서 초안을 복원한다. 개발자는 업무 배정 없이 공유 경로에서 확정본의 IT 상세 검토를 진행한다. `GET .../revisions/{version}/role-review`는 다섯 역할의 진행 상태와 기획 항목에 연결된 검토 결과를 반환한다. 최신 확정본에 대한 POST handoff는 전체 또는 선택한 역할(선택적 role 쿼리)의 분석과 실패 역할 재시도를 시작한다.

개발자 전체 확정본 목록과 공유 역할 검토 응답의 `review_progress`는 같은 버전의 `stage`, `completed`, `failed`만 제공한다. 단계는 `not_started`, `queued`, `drafting`, `reviewing`, `roles_remaining`, `retry_needed`, `refining`, `refinement_failed`, `awaiting_publication`, `published`다. 아직 시작하지 않은 역할 검토 단건 응답은 기존대로 null이다. 모델 설정 불일치로 실패한 기존 역할은 공유 응답에 안전한 전용 사유를 표시한다.

초안 상태는 not_started, draft, blocked, completed이다. POST handoff/decision은 generation을 검사하고 명세 반영·설계 검토·업무 변경 요청·IT 최종 확정을 기록한다. POST handoff/answers로 현업이 보완한 업무 기준은 수정안이 되고 현업이 확정하면 새 버전에서 다시 분석한다. 최종 발행은 현재 버전의 업무 기준 변경 요청이 없어야 한다(409). 남은 현업 질문은 발행을 막지 않으며, 최종 명세의 `IT 최종 확정 시 추천안으로 정리한 현업 질문` 절에 질문별로 "초안 기준을 그대로 따르고 개발 중 IT가 확인합니다."를 남기고 발행 뒤 상태의 questions는 비운다(2026-12-11 JS 결정). 명세에 반영되지 않았거나 실행 검수 외 설계 검토가 끝나지 않은 조치는 발행 요청이 같은 트랜잭션에서 현재 추천 문장·검수 기준 그대로 반영 처리하고(실행 검수 외 조치는 검증 완료, 근거 "IT 최종 확정 시 추천 조치를 그대로 반영했습니다.", 실행 검수 조치는 반영만) 그 상태로 최종 명세를 만든다(2026-12-11 JS 결정). 개발 후 실행 검수의 대기는 명세 발행을 막지 않는다.

상태 응답의 `runtime_checks`는 실행 검수의 index·제목·검수 기준과 pending/passed/failed 상태·근거·기록 시각을 제공한다. 명세 발행 후 같은 decision 경로에 verify/fail, generation, execution_generation, index, evidence를 보내 실행 결과를 별도로 기록한다. 누락·오래된 실행 generation은 409이며 빈 근거는 422다. 발행한 명세 문장·최종 문서는 변경할 수 없다. 새 확인본이 생기면 이전 버전의 결과 기록도 409다. 발행 전 실제로 확인한 실행 결과는 보존한다. 명세 발행은 실제 실행 검수의 통과를 뜻하지 않는다는 안내를 다운로드 문서에도 포함한다.

`format=pdf`는 `기획서.pdf`를 반환한다. PDF는 기획내용(요구사항 표 포함), 업무흐름, 화면시안 순서로 구성한다. 업무흐름도와 화면시안은 서비스와 같은 렌더러를 사용한다. 시안은 확정본과 직전 버전의 화면을 짝지으며, 이전 시안이 없는 원본 화면은 같은 원본 번들의 변경 전 화면과 비교한다. 비교 대상이 없는 신규 화면에는 이전 화면이 없음을 표시한다. 캡처 실패 시 재시도할 수 있도록 503을 반환한다. IT 최종 확정이 끝난 버전의 `format=spec`은 개발명세만 담은 `개발명세.md`를 반환한다. 완료 버전의 `format=handoff`는 같은 기획서와 개발명세서를 합친 Markdown을 반환한다. 소유자 다운로드는 plans.export, 개발자 다운로드는 공유 API `GET /api/shared/projects/{id}/revisions/{version}/handoff/export`와 specs.read·plans.read를 사용한다. 공유 상태 조회는 같은 경로에서 /export를 뺀 주소로 준비 여부만 반환한다. 인계 문서는 업무 필드로 구성하며 저장소 경로·코드 근거·구현 메타데이터·원본 문서 인용은 가져오지 않는다.

## 초안 검토 목록

프로젝트 상세의 proposal.review_items는 항목 ID, 질문, 표시 상태와 허용 선택지를 제공한다. 작성자는 PUT /api/projects/{project_id}/proposals/{proposal_id}/review/items/{item_id}에 현재 review_token, action(confirm/change), answer를 보낸다. 응답 token은 다음 쓰기의 기준이다. POST .../review/apply에 실행 UUID id와 token을 보내면 서버가 저장된 답을 한 작업으로 반영한다. 같은 ID·기준 요청 재전송은 같은 작업을 반환한다. 최신 초안이나 답이 달라지면 409다. review_changes는 바로 전 초안과의 차이다. 미확인·차단 항목이 남으면 acknowledge_warnings만으로 승인할 수 없다.

확정 조건(2026-12-10): 반영 대기(queued) 답은 review/apply 없이 승인할 수 있다. 승인은 모델을 호출하지 않는다. 보기 선택 답 중 미결정 정책·PRD 가정에 그대로 쓸 수 있는 답은 본문에 쓰고(정책은 `confirmed`/`user`, 근거는 승인 때 저장하는 사용자 메시지), 나머지 답은 본문을 바꾸지 않고 확정 snapshot의 `decision_notes`에 `{kind: "answer", question, answer}`로 보관한다. 쓴 답이 새 차단 검증을 만들면 모든 답을 메모로 보관한다. 초안 job의 AI 의미 검토 지적은 승인을 막지 않고, 답하지 않았거나 `확정 후 IT 확인` 지적이면 `{kind: "check", question, answer: ""}`로 보관한다. 구조·근거·첨부·원본 검사(쓴 본문 기준), 화면 보정 대기, 답하지 않았거나 보류한 그 밖의 항목은 계속 409다. 쓰거나 보관할 답이 있으면 review_token이 현재 검토 토큰과 같아야 한다(다르면 409). 프로젝트 상세의 `proposal.approval_preview`는 `{ready, written: [{question, before, after}], notes: [{kind, question, answer}]}`로 같은 계산 결과를 미리 보여 준다(검토 준비·job 진행 중 null). `decision_notes`는 기획서 Markdown·PDF·개발 인계 Markdown의 `현업 결정 메모`, 공유 snapshot, IT 상세 검토 조치(`현업 결정 메모` 항목)로 전달된다. 이전 revision에는 없다.

화면 확인 결과는 review/screens/{check_id}에서 해당 초안 검토 토큰으로 기록한다. 화면 확인 항목이 있는 승인 요청은 review_token을 전달해야 한다. 확정본의 screen_actions에는 해당 버전에 인계된 화면별 IT 조치가 보관된다.

재검증 뒤 추가로 답해야 할 항목에는 `validation_question`이 표시된다. 필수 추가 질문에 저장한 답이 없거나 보류 중이면 `/review/apply`는 422를 반환한다. 답을 저장한 뒤 사용자가 반영을 요청하면 새 초안을 보완·검증한다. 업무 결정을 요구하지 않는 검수 절차 누락은 `/review/revalidate`에서 기존 업무 기준으로 보완한다. 보완 결과에 같은 절차 누락이 남으면 `validation.repair_exhausted`로 알리고 같은 초안의 재검증 요청은 409를 반환한다.

모의 검수 전용 표와 저장 버튼은 planning.simulation.fixture_controls에 보관하며 원본 화면과 분리한다. [모의 실행과 저장·재조회 검증](../planning-simulation.md)을 참조한다.

### 신규 IT 검토의 개발명세 자동 보완

최초 검토 시작 시 버전별 절차를 고정한다. 이전에 분석 또는 인계 검사를 시작한 버전은 기존 절차를 사용한다. 신규 버전은 개발자 초안 생성, 같은 초안에 대한 다섯 역할 분석, 근거 기반 자동 보완을 순서대로 진행한다. 실패 후 재시도하면 이미 확보한 초안과 완료된 역할 결과를 재사용한다.

handoff 상태의 `auto_spec`으로 화면을 선택한다. 신규 흐름에서 `draft_changes`는 처음 반영한 문장과 근거, `items`는 역할별 후속 조치와 검증 상태를 제공한다. decision의 `answer`는 개발자의 답으로 명세와 검수 절차를 함께 수정한다. 화면 동작 재시험은 별도 검증 결과를 입력해야 완료된다. 명세를 최종 확정해야 같은 버전의 기획서와 함께 다운로드할 수 있다.

개발 인계 화면의 상태 응답에는 항목 ID를 표시 이름에 연결하는 `item_names`가 포함된다. 확정 기획서 미리보기는 항목 제목의 ID 접두어를 생략하고, 다운로드는 문서 버전과 참조 식별자를 사용한다.

### 원본 UI v2 작업 대기열

`native.source.v2` 기획 작업은 DB에서 `queued_v3`/`running_v3`로 격리하며 공개 API는 `queued`/`running`을 반환한다. `022_native_ui_queue.sql`의 잠금 검사와 배포 순서는 [인프라 안내](../../rules/infra.md#원본-ui-지침-v2-대기열)를 따른다. 확정본·작업별 지침 버전은 바꾸지 않는다.

후속 AI 수정 결과의 화면 기대 항목은 worker가 같은 수정 작업에서 검사한다. 소유자의 프로젝트 상세 응답은 현재 수정안에 `preview_omissions: [{item, reason}]`을 제공한다. 누락이 없으면 빈 목록이다. 이 정보는 승인 차단 사유나 불변 snapshot 필드에 포함되지 않는다.
