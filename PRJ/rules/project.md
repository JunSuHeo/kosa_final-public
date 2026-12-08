# 프로젝트 개발 안내

기준일: 2026-11-17. 현재 체크아웃을 정적으로 확인한 안내다. 실행 중인 서비스 상태나 테스트 통과를 보증하지 않는다. 경로는 별도 표시가 없으면 `PRJ/` 기준이다.

## 개발 전 읽기 순서

1. [루트 AGENTS.md](../../AGENTS.md)와 [PRJ/AGENTS.md](../AGENTS.md): 작업 규칙과 제품 불변 조건.
2. 이 문서: 제품 흐름과 변경 지점.
3. 변경 영역의 [frontend.md](frontend.md), [backend.md](backend.md), [infra.md](infra.md).
4. [데이터/API 계약](../docs/spec/README.md), [계약 결정](../docs/contract-decisions.md), 해당 소스와 테스트.

안내 문서는 탐색을 돕는 요약이다. 구현과 문서가 다르면 실제 코드·테스트를 확인하고 계약과의 차이를 기록한다. 과거 계획이나 검증 보고서만으로 현재 구현·운영 상태를 단정하지 않는다.

## 제품과 디렉토리

기획실 Studio는 아이디어를 확인 질문 → PRD → 요구사항·기능명세 → 유저플로우 → 와이어프레임으로 구체화하는 웹 서비스다. AI와 직접 편집은 수정안(proposal)을 만들며 사용자의 승인을 거쳐 확정본(revision)이 된다.

기준 저장소의 특정 커밋을 분석하고 코드 근거와 구현 지침이 포함된 변경 기획을 만드는 기능도 구현되어 있다. 대상 저장소에 구현 코드를 자동 적용하는 기능은 아니다.

```text
kosa_final-public/
├── AGENTS.md                # 전체 작업 진입점
└── PRJ/                     # 실제 서비스 개발 영역
    ├── AGENTS.md            # 제품 개발 규칙
    ├── rules/               # 개발 전 읽는 안내 문서
    ├── frontend/src/        # React UI와 API 클라이언트
    ├── frontend/tests/      # Playwright 시나리오
    ├── backend/app/         # FastAPI, worker, 모델 호출, 저장소 분석
    ├── backend/migrations/  # PostgreSQL SQL
    ├── backend/tests/       # PostgreSQL 기반 pytest
    ├── prompts/             # 생성·역할 검토·소스 기반 기획·API 명세 프롬프트
    ├── infra/               # 이미지 빌드, nginx, 선택적 저장소 마운트
    ├── scripts/             # E2E, smoke, 평가·운영 검증
    ├── docs/                # 계약, 구현 계획, 기존 검증 근거
    ├── artifacts/           # 기존 아키텍처 설명 산출물
    └── compose.yaml         # 서비스·테스트 구성
```

계정·역할 정책·세션·감사 이력은 서버 DB에서 관리하고 비밀번호 검증은 Supabase Auth를 사용한다. 브라우저 계정 저장소는 사용하지 않는다. local 전용 `seed-test-accounts` 관리 명령으로 admin/user1/user2/developer1을 명시적으로 구성한다.

제품의 역할별 검토 데이터는 PostgreSQL의 `studio_reviews` / `studio_review_agents`에 저장한다.

## 실제 사용 흐름과 코드 연결

| 사용 예시 | UI 진입점 | 서버 처리·조건 |
| --- | --- | --- |
| 홈에서 “작은 팀의 일정 관리 서비스” 입력 | `BusinessHome.tsx`의 `Intake`(탭 임시 입력 `useTabDraft`), `App.tsx:create` | `main.py:create_project`: 프로젝트·revision 0·discuss job(`start_mode=conversation`, 대화만 저장)을 같은 트랜잭션으로 생성. 새 discuss는 `business.v7`로 짧은 업무 초안을 반환한다. ‘상세 기획 만들기’로 시작하는 `business.v8` generate는 추가 답변 없이 진행한다. generate job은 `start_mode`가 conversation이 아닐 때만 자동 생성한다 |
| 질문에 답하거나 AI 가정으로 진행 | `Chat.tsx`, `App.tsx:submitAnswers` | `main.py:answer`: 전체 질문 key·기준 버전 검증, `worker.py`: 단계별 생성 |
| PRD·기능명세·흐름·화면 확인 | `Documents.tsx`, `Wireframes.tsx` | `schema.py`로 구조·연결을 검증한 JSON 표시 |
| 첫 AI 초안에서 추가 질문 평가 | `QuestionFeedback.tsx` | 작성자가 제출하면 `question_feedback.py`가 서버 전용 Markdown에 사례 저장 |
| 직접 편집 또는 AI 수정 요청 | `App.tsx`, `Review.tsx`, `Chat.tsx` | `main.py:manual_edit` 또는 job → proposal. 승인 전 current_version 유지 |
| diff·경고를 확인하고 승인·거절 | `Review.tsx` | `main.py:decide`, `review.py`: 승인 재검증과 원자적 버전 갱신 |
| 개발자·기획자·보안·UX·QA 전체 또는 선택 역할 검토 | `RoleReview.tsx` | `main.py`의 선택적 role과 `role_reviews.py`: 같은 snapshot, 요청한 역할만 실행·미분석 역할 추가, 최대 3개 동시 호출, 기획 자동 변경 없음 |
| 과거 버전 조회·복원 제안·다운로드 | `App.tsx` | 복원도 새 proposal. `main.py:export`는 선택한 확정 revision만 사용 |
| 배정된 프로젝트의 기획을 읽기 전용으로 조회 | `SharedProjects.tsx`, `SharedProject.tsx` | `shared_api.py`: 배정 확인 후 허용 필드만 응답, 작성자 API와 분리 |
| 기준 저장소 등록 → 코드 범위 확인 → 변경 기획 | `Sources.tsx`, `App.tsx` | `source_api.py`, `repositories.py`, `source_review.py`, `source.v1.md` |

재현 시나리오: [studio.spec.ts](../frontend/tests/studio.spec.ts), [source-planning.spec.ts](../frontend/tests/source-planning.spec.ts), [test_studio.py](../backend/tests/test_studio.py), [test_source_planning.py](../backend/tests/test_source_planning.py).

## 변경할 때 함께 확인할 곳

| 변경 대상 | 함께 검토할 파일·문서 |
| --- | --- |
| snapshot 필드·연결 규칙 | `schema.py`, `frontend/src/types.ts`, 프롬프트, `docs/spec/`의 schema·예시, 관련 테스트 |
| API 요청·응답 | `main.py` / `source_api.py`, 호출 UI, `docs/spec/README.md` / `openapi.json`, 관련 테스트 |
| 생성·복구·취소 | `worker.py`, `generation.py`, job 저장 구조, `test_auth_and_recovery.py` |
| 역할 검토 | `role_reviews.py`, `RoleReview.tsx`, 공통 `review.v2.md`와 역할별 `review.{developer,planner,security,ux,qa}.v1.md`, `test_role_reviews.py` (이전 검토는 `review.v1.md`) |
| API 명세 생성 | `api_specs.py`, `api_spec_schema.py`, `worker.py`, `api_spec.v1.md`, `test_api_specs.py` |
| 배정 기반 공유 | `shared_api.py`, `useSharedResource.ts`, `SharedProjects.tsx`, `SharedProject.tsx`, `shared-projects.spec.ts` |
| 저장소 분석·구현 인계 | `repositories.py`, `source_api.py`, `source_review.py`, `Sources.tsx`, `source.v1.md` |
| API 명세 | `api_spec_schema.py`, `api_specs.py`, `route_verification/`, `shared_api.py`, `ApiSpecView.tsx`, `api_spec.v1.md`, 관련 테스트 |
| 실행·배포·환경변수 | `compose.yaml`, `infra/`, `config.py`, `.env.example`, `README.md` |
| 원본 UI 런타임 | `ui-runtime/`, `ui_runtime.py`, `SourceUiFrame.tsx`, `infra/ui-runtime.*`, `docs/source-ui-runtime.md`, `source-ui-runtime.spec.ts`, `test_ui_runtime.py` |

## 작업과 검증

1. 목표와 완료 조건을 정한다.
2. 관련 안내 → 계약 → 실제 구현·테스트를 확인하고 필요한 코드만 변경한다.
3. 변경 규모에 맞는 검증을 수행한다. 실행 위치와 전제는 각 영역 문서를 따른다.
4. 구조·사용법·계약 변경은 해당 `rules/*.md`와 원래 소유 문서에 함께 반영한다.
5. PR에 실제 실행 결과와 미확인 항목을 기록한다.

소스 기본 모델과 현재 실행 모델은 구분한다. 실제 설정은 `/health`와 API/worker 환경을 확인하되 비밀값을 출력하지 않는다. 후속 품질·사용성 항목은 [remaining-work.md](../docs/remaining-work.md)의 날짜와 검증 환경을 확인한다.

결제·공동편집·파일 업로드·외부 공유·제품 MCP는 기존 프로젝트 규칙상 범위 밖이다.

## 현업 흐름 보완 (2026-11-23)

업무 선택 후 첫 설명으로 바로 이동하고 유형은 그 화면에서 선택적으로 바꾼다. 대화·업무 요약에서 명시적 초안 생성, 내용 확인과 항목별 수정, 현업 확인본 저장으로 이어진다. 대화·편집 중 입력은 같은 탭에서 복원하며 목록의 진행 상태로 다음 행동을 안내한다. API·권한·확정 원칙은 유지한다. 상세 입력/인증 상태는 frontend.md, 원격 인증 오류와 진행 상태 API는 backend.md, 신뢰 프록시 경계는 infra.md를 함께 확인한다.

## 정책 기반 생성과 모의 테스트

업무 대화의 첫 상세 초안은 정책 구조화·공통 정책 생성·검수 시나리오·의미 검토를 수행한다. AI는 미정 업무 동작의 초안 기준을 판단하며 생성 중에는 질문하지 않는다. 초안 이후에는 사용자가 입력한 수정 요청만 처리하고, 프로젝트당 AI 수정안을 한 번 저장한다. 화면 시안에서 합성 데이터로 체험하고 직접 수정 요청을 보낼 수 있다. 계약·실행 범위는 [생성·모의 테스트 안내](../docs/planning-simulation.md)를 따른다.

저장소 업무 UI를 참고하는 새 시안은 기존 JSON 렌더러를 확장한 업무형/본문·상세 분할 배치를 지원한다. [저장소 업무 UI 시안](../docs/repository-ui-wireframes.md)에 추출 범위·이전 버전 호환·검증을 정리한다.

[원본 UI 런타임](../docs/source-ui-runtime.md)은 업무 저장소의 실제 UI를 별도 빌드 번들로 만들어 화면 시안 목록·상세에서 sandbox iframe으로 표시한다. 과거 캐터링 v1만 선택적 기본 렌더러를 유지한다. MES와 새 공통 활성화의 필수 원본은 실패 시 이유·재시도를 표시하며 기본 시안으로 대체하지 않는다.

저장소 UI v2는 고정 분석본의 TSX·공통 컴포넌트·스타일을 분석하고 검증된 표시 설정을 새 시안에 저장한다. 원본 스타일을 우선하며 과거 시안은 수정안으로 반영한다. [지원 범위·호환·검증](../docs/repository-ui-wireframes.md#원본-구성스타일-반영-v2).

## PDF 업무 자료

최초·후속 대화에서 PDF를 첨부하고 분석 결과를 대화·상세 기획에 재사용한다. [PDF 흐름·API·운영 안내](../docs/pdf-planning.md). 첨부 원본·분석은 소유자 전용이고 승인 절차는 동일하다.

- MES 관리자 웹 전체 원본 준비·게시/대화 차단·새 시안 프로토콜은 [원본 UI 계약](../docs/spec/native-ui.md), 실행은 [인프라 안내](infra.md)를 따른다. 기존 MES 연결의 원본 어댑터·번들을 유지하며 새 저장소 연결은 아래 공통 활성화를 따른다.


## 저장소 공통 원본 UI 활성화

서비스의 모든 신규 업무 연결은 [공통 원본 UI 활성화](../docs/spec/repository-native-ui.md)를 사용한다. 원본 수집/앱 선택·AI 어댑터·격리 비교·IT 승인 후 게시한다. 기존 MES 원본 품질과 과거 승인본을 보존한다. v1 근사 어댑터는 새 활성화의 성공 증거로 사용하지 않는다.

현업이 기획서를 확정하면 보관용 PDF를 받을 수 있다. 같은 버전의 IT상세검토가 완료되면 사내 에이전트용 개발 인계 Markdown을 제공한다. [상세 계약](../docs/spec/README.md#확정본-it상세검토와-파일-제공)

## 초안 검토 목록

초안의 업무 검토 답은 서버에 보관한다. 일괄 반영은 일반 AI 수정 1회와 별개이며 승인 전까지 미확정 초안이다. [검토 API 계약](../docs/spec/README.md#초안-검토-목록)을 따른다.

현업 확인본 인계 후 다섯 역할 분석, 조치별 명세 반영과 검증, IT 최종 확정 순으로 진행한다. 발행한 개발명세서와 기준 기획서를 같은 버전의 Markdown으로 내려받는다.

새로 시작하는 IT 상세 검토에서는 개발자 초안을 먼저 작성한다. 다섯 역할의 검토 후 근거가 충분한 내용은 자동 보완하고 남은 결정과 재시험을 마친 뒤 IT 담당자가 발행한다.
