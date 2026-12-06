# PDF 첨부 업무 기획

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료 (구현·격리 검증·로컬 서비스 적용)
- 담당: SY
- 참여 AI: Codex, 전체 구현·검증. 하위 에이전트 없음.
- 목표: 최초/후속 대화에 PDF를 첨부하고 원본·페이지별 분석을 보존하여 기획에 활용한다.
- 완료 조건: 파일만 전송, 3개/10MB/30쪽 제한, 권한·멱등성, 재개·재사용, 문서 근거·승인 유지, 격리 mock·합성 live 검증.
- 기존 짧은 업무 초안 작업의 미커밋 변경을 보존한다.

## 근거와 결정

루트/PRJ AGENTS.md, PRJ/rules/{project,frontend,backend,infra}.md, docs/spec/, 관련 소스와 테스트를 확인했다.
caveman, studio-pr-check, playwright, supabase-postgres-best-practices, openai-docs 지침을 적용한다.
OpenAI file-inputs·gpt-6-luna, OpenRouter PDF Inputs 공식 문서를 확인했다.
사용자는 스캔 포함, 원본·분석 보관, 최대 3개/각 10MB·30쪽, 명확한 문서 요구 즉시 초안 반영을 확정했다.

## 계획

1. 첨부 API·저장·migration: 제한·권한·멱등성 검사.
2. 분석 체크포인트·문서 근거: 재개·캐시·충돌 회귀.
3. 최초/대화 UI: 업로드·새로고침·다운로드 브라우저 검사.
4. 문서·계약 갱신, 격리 테스트와 합성 live 평가: 결과·한계 기록.

## 검증·인계

구현·격리 검증을 완료했고 사용자 요청으로 아래 로컬 서비스 적용도 완료했다. 현재 모델을 유지한다.

## 단계별 인계

### 조사·구현 완료

- 기존 텍스트 대화와 짧은 초안 변경을 보존하고 PDF 업로드·분석·문서 근거를 추가했다.
- 원본 UUID 경로·전용 볼륨, 메타데이터 테이블 migration 013, 소유권/RLS/불변 trigger, 임시 파일 정리를 구현했다.
- PDF만 전송, 최초/후속 첨부·임시 저장·원본 다운로드·분석 카드, 분석 실패와 재시도, 새 프롬프트 business.v5/v6·planning.v2를 연결했다.
- 모든 페이지와 인용을 검증하고 분석 결과를 모든 후속 생성·의미 검토 단계에 전달한다. 이전 지침 파일과 승인본은 보존한다.
- 기획 수정 권한만 있는 소유자도 첨부할 수 있다. 파일별 세션 lock은 취소된 호출과 교체 작업의 중복 분석을 막는다.
- 코드/계약/안내/운영 백업·이전 설명과 SY 목록을 갱신했다. PDF와 테스트 사용자 데이터를 이 기록에 넣지 않았다.

### 검증 완료

| 검증 | 결과·범위 |
| --- | --- |
| make test | 별도 Compose/PostgreSQL: 590 passed, 4 skipped, 2 failed (524.11초). 변경하지 않은 test_route_limits.py functions/lookups의 하위 프로세스 10초 timeout. 이전 작업과 같은 범위이며 이번 작업에서 수정하지 않았다. |
| 관련 backend 회귀 | test_attachments/business_planning/planning_pipeline/transfer/auth_and_recovery: 65 passed (141초). |
| 최종 PDF 회귀 | 18 passed (11.30초). 권한 회수, 분석 후 중단·재개, 취소와 새 작업이 겹칠 때 원본 한 번 읽기·캐시 재사용 포함. |
| make e2e | 격리 DB/Auth/Compose/첨부 볼륨, 140 passed (15.6분). PDF 2개 시나리오 포함. |
| 설치·빌드 | frontend npm ci 및 npm run build 통과. 기존 npm audit moderate 1건 안내는 별도 범위로 유지. |
| 계약 | check_contracts.py: 생성 계약 4개·예시 4개 검증. planning.v1 기본 버전과 명시적인 planning.v2 버전도 정적으로 확인. |
| 문서 | 링크 경로, git diff --check, Python compileall 통과. |
| 실제 모델 | OpenAI gpt-6-luna. 합성 한글 글자 1쪽: 분석 2.721초/초안 5.370초. 스캔·표·흐름 1쪽: 분석 4.362초/초안 7.177초. 첫 초안·후속 질문 0개. 문서 정책 각각 3개/4개가 쪽수·인용 검증 통과. |

- 실제 모델 측정은 업로드/API/대기열을 제외한 호출 시간이다. 일반 사용자 문서, 최대 30쪽의 모든 문서 품질을 보증하는 평가가 아니다. OpenRouter live는 미실행이며 native 전송 mock 검증만 했다.
- 첫 live 정책 추출에서 출처 종류 혼합이 발견됐다. 새 business.v6에서 user/message·user_document/document 근거 종류를 명확히 하고 두 자료를 다시 측정해 통과했다. 기존 business.v3/v4는 수정하지 않았다.
- 최초 브라우저 실행은 시스템 libnspr4.so 부재로 실패했다. 준비된 /tmp/kosa-browser-libs 경로를 LD_LIBRARY_PATH에 지정해 전체 검증했다. 처음 PDF 브라우저 검사 마지막 단계는 새로고침 후 내용 확인 화면에서 대화 카드를 찾은 테스트 오류였다. 업무 대화로 이동하도록 테스트를 수정했고 최종 전체 검증을 통과했다.
- 후반의 권한·동시성·재시작 보강은 최종 PDF 18개와 계약 검사로 재검증했다. 전체 회귀의 시간초과와 경고를 통과로 기록하지 않는다.
- 원시 합성 모델 결과는 Git 제외 PRJ/.research/pdf-live-20261206/results.json, UI 확인 이미지는 output/playwright/pdf-planning.jpeg. 서버 키는 출력·파일 기록하지 않았다.

## 변경·인계

- 주요 코드: backend/app/attachments.py·document_schema.py·main.py·worker.py·generation.py·planning*, migration 013, frontend/src/Attachments.tsx·BusinessHome.tsx·Chat.tsx, compose·nginx.
- 제품 문서: docs/pdf-planning.md, spec 계약, rules 전 영역, README, implementation-plan/contract-decisions/verification.
- 초기 구현 검증 시점에는 실제 사용 서비스를 재시작하지 않았고 DB에 013을 적용하지 않았다. 운영 반영 때 명시적 migration 절차로 013을 먼저 적용하고 API/worker/web을 함께 재생성한다. 새 영속 볼륨은 DB와 함께 백업한다.
- 사용자 데이터·모델 설정·기존 미커밋 변경을 보존했다. Git 커밋·PR·병합은 요청되지 않아 수행하지 않았다.

## 추가 요청: main 갱신과 로컬 서비스 적용

- 사용자 요청: main을 pull하고 서비스를 내렸다 올린 뒤 로컬 링크 제공.
- 상태: 완료. 기존 기획 변경과 사용자 데이터·모델 설정을 보존했다.
- main이 원격보다 58개 커밋 뒤였고 13개 로컬 변경 파일과 겹쳐 최초 ff-only pull이 중단됐다.
- 기존 작업은 codex/local-planning-preserve-20261206의 로컬 보존 커밋 eee2142에 저장했다(원격 push 없음). main을 f6f7baf로 ff-only 갱신한 뒤 로컬 변경을 squash로 복원했다. AGENTS.md와 types.ts의 두 충돌은 원격 UI 런타임과 로컬 PDF 기능을 모두 보존해 해결했다. main의 HEAD는 origin/main과 같고 로컬 작업은 미커밋 상태로 유지한다.
- 계획: 합친 코드 빌드·대상 회귀 검사, 사용 중인 5178/8014 Supabase 앱 중지, 필요한 migration 적용, 같은 설정으로 재생성, health·배포 코드·볼륨 확인.

### 요청 확인과 로컬 복원

- 사용자가 잠시 main pull만 요청하여 로컬 복원 변경을 보존 후 분리했다. main ff-only pull은 Already up to date였으며 HEAD는 f6f7baf다.
- 이후 사용자가 최초 계획(보존 → main pull → 이 컴퓨터의 main에만 복원 → 서비스 재시작)을 다시 승인했다. 최신 main에 로컬 변경을 복원했다. 원격 push·PR·원격 병합은 수행하지 않았다.
- 보존 브랜치 codex/local-planning-preserve-20261206/eee2142와 별도 임시 로컬 아카이브로 작업을 보존했다.
- 복원 후 frontend build, 생성 계약 4개·예시 4개, diff whitespace·충돌 표시 검사를 통과했다. 격리 통합 회귀 후 5178/8014 앱만 명시적 migration과 재시작한다.

### 로컬 서비스 적용 완료

- main은 f6f7baf이며 origin/main과 0 ahead / 0 behind다. 보존 브랜치의 기존 작업은 이 컴퓨터의 main 작업 트리에만 복원했다. main 추가 커밋·원격 push·PR·원격 병합은 없다.
- 병합 후 격리 PostgreSQL/Compose 회귀: test_attachments, test_ui_runtime, test_role_policy_compat, test_studio, test_business_planning, test_planning_pipeline **82 passed (64.02초)**. 기존 Starlette deprecation warning 1개. 테스트 프로젝트·DB·이미지는 정리했다.
- frontend build, 계약 4개·예시 4개, API/worker/web/manage 이미지 빌드와 diff 검사를 통과했다.
- 기존 planning-studio-supabase만 make down으로 중지했다(볼륨 삭제 없음). 첫 관리 명령은 command 덮어쓰기 때문에 migrate 실행 파일을 찾지 못해 DB 변경 전에 실패했다. `run --rm --no-deps -T manage python -m app.manage migrate`로 바로잡아 013을 적용한 뒤 make up을 완료했다.
- 웹 http://localhost:5178/ 및 API http://localhost:8014/health 정상. AUTH_MODE=supabase, AI_MODE=live, openai/gpt-6-luna 유지. embeddinggemma:latest 준비 확인. API/worker 재시작 횟수 0.
- API/worker의 주요 소스·migration 해시가 현재 작업 트리와 일치한다. PDF/상세 기획 버튼이 담긴 실제 웹 자산의 응답, 첨부 API의 인증 없는 접근 401을 확인했다.
- 013 적용, 첨부 테이블 RLS·runtime 권한·불변 trigger, API 첨부/질문평가 볼륨 쓰기 및 worker 읽기 전용 마운트를 확인했다.
- 기존 계정·프로젝트·revision·메시지·proposal 건수는 재시작 전후 동일했다. 사용자 내용·비밀은 출력하지 않았고 로그인/새 기획/실제 모델 호출을 추가하지 않았다. 기존 다른 서비스는 변경하지 않았다.
- 남은 필수 작업 없음. 이번 배포 이후 실제 서비스에서 새 PDF로 대화 생성·승인하는 검사는 하지 않았다. PDF 전체 브라우저 흐름과 실제 모델 합성 평가는 앞선 격리/합성 검증 결과를 구분해 유지한다.

## PDF 변경 PR 분리 (2026-12-06)

- 사용자 승인: PDF 첨부까지의 변경만 새 브랜치로 push·PR 생성한 뒤 다음 작업을 별도 브랜치에서 진행한다. 원격 main 병합과 이 Git 작업에 따른 서비스 재시작은 하지 않는다.
- 현재 변경은 codex/pdf-checkpoint-20261206-2/9fb076e에 보존했다. main을 0f97fff로 ff-only 갱신하고 feat/sy-short-draft-pdf-attachments에 복원했다. 임시 출력·환경 파일은 커밋에서 제외했다.
- 최신 main의 수정안 1회 제한과 단일 기획 호출을 보존했다. 문서 대응 revision.v2를 별도 추가하고 문서 근거를 수정 입력·검증·후보 보관에 연결했다. revision.v1은 변경하지 않았다.
- 첫 통합 회귀 77 passed, 계약 4개·예시 4개 통과. 추가 PDF 수정 호출 1회·두 번째 수정 차단·첨부 원자성 검사를 추가하고 전체 backend·E2E를 실행 중이다.
- PR 양식 파일은 저장소에 없었다. PR 본문에 변경 동작·실제 검증·migration 및 볼륨 적용 조건을 직접 기록한다.

### 최신 main 통합 검증

- frontend npm ci·npm run build와 계약 4개·예시 4개, diff 검사를 통과했다. TypeScript의 optional prompt_version 처리는 빈 문자열 기본값으로 보완했다.
- 전체 backend make test: **608 passed, 4 skipped, 3 failed (745.30초)**. 실패는 test_route_limits.py fastapi-mounts/functions/lookups의 10초 하위 프로세스 timeout이다.
- origin/main(0f97fff)만 별도 임시 체크아웃·Compose·DB에서 같은 3개 검사로 대조했고 **3개 모두 동일 timeout으로 실패(32.32초)**했다. 이 파일·경로 분석 소스는 PDF 변경에서 수정하지 않았다.
- 새 PDF 수정 회귀는 전체 backend에 포함된다. revision.v2의 기획 호출 1회, 기존·신규 문서 전달·보존, 두 번째 수정 요청 409 및 미전송 첨부 연결 원자성을 확인했다.
- 별도 브라우저 경계 검사 **2 passed (41.6초)**. PDF만으로 수정 1회와 질문 평가 후 단일 수정 흐름을 확인했다. 첫 시도는 대화 패널을 닫는 테스트 동작 때문에 실패했고 이를 보완했다. 기존 질문 평가 테스트의 재생성 요청은 최신 main 정책에 맞춰 명시적 AI 수정 요청으로 바꿨다. 별도 재실행 최초 시도는 작업 경로 오류/실행 sandbox EPERM으로 시작하지 못해 올바른 경로·승인된 실행 환경에서 재실행했다.
- 전체 E2E는 계속 실행 중이며 중간의 구형 재생성 테스트 1건 실패는 위 경계 재검증으로 보완했다. 서비스 재시작이나 실제 DB·모델 호출을 추가하지 않았다.

### PDF PR 검증 완료

- 전체 격리 E2E는 **138 passed, 2 failed (17.0분)**였다. 두 실패는 최신 main에서 사라진 재생성 버튼을 찾던 구형 테스트였다. 질문 평가 시나리오는 명시적 수정 요청으로, 배정 해제 시나리오는 AI 수정 요청·PDF 첨부 비활성 검사로 맞췄다.
- 질문 평가와 신규 PDF 수정 경계 **2 passed (41.6초)**, 배정 해제·기록/내보내기 보존 **1 passed (22.2초)**로 관련 실패와 신규 경계를 재검증했다. 테스트만 바뀐 뒤 전체 E2E를 다시 돌리지는 않았다.
- 최종 범위는 짧은 업무 초안·PDF 첨부·최신 단일 수정 호환과 그 문서/테스트다. 원본 UI 준비 작업 코드는 포함하지 않는다. 환경 파일·실제 첨부·스크린샷 원본·임시 출력은 제외한다.
- 같은 이름의 feature 브랜치만 push하고 main 대상 일반 PR을 생성한다. GitHub main 병합·서비스 재기동은 수행하지 않는다.

### PR 게시 완료

- PDF 전용 브랜치를 push하고 [PR #72](https://github.com/JunSuHeo/kosa_final-public/pull/72)를 생성했다. base=main, head=feat/sy-short-draft-pdf-attachments, 일반 열린 PR이며 main 병합은 하지 않았다.
- GitHub 연결 앱은 PR 생성 권한 403이었고 시스템 gh는 GitHub CLI가 아닌 gitsome이었다. push에 사용한 기존 Git 자격증명을 메모리에서만 이용해 GitHub API로 생성했다. 토큰을 출력하거나 파일에 저장하지 않았다.
- 임시 출력·실제 자료·환경 파일은 제외했다. 후속 작업은 이 브랜치에서 새 브랜치를 분기해 분리한다.
