# 프런트엔드 개발 안내

기준일: 2026-11-17, 현재 소스의 정적 확인 기준. 먼저 [project.md](project.md)를 읽는다. 경로는 `PRJ/` 기준이다.

## 구성과 진입점

React 19, TypeScript, Vite 6, React Flow(`@xyflow/react`), `lucide-react`를 사용한다. 정확한 의존성은 `frontend/package.json` / `package-lock.json`이 기준이다.

| 소스 | 책임 |
| --- | --- |
| `frontend/src/main.tsx` | 전역·React Flow CSS 로드, StrictMode로 App 마운트 |
| `frontend/src/App.tsx` | 홈·로그인·프로젝트 선택, polling, 탭, 편집 draft, proposal/확정본/과거 버전 전환 |
| `frontend/src/api.ts` | 공통 JSON 요청, Bearer 토큰, `ApiError`, 다운로드 |
| `frontend/src/types.ts` | Snapshot·Project·Job·Proposal·RoleReport·소스 분석 타입 |
| `frontend/src/Chat.tsx` | 확인 질문, 생성 진행 상태, 수정 요청 |
| `frontend/src/Documents.tsx` | PRD, 기능명세, React Flow Canvas, Inspector |
| `frontend/src/FlowCanvas.tsx` | 실측 기반 업무 흐름 조회 배치·연결 설명·배율·수동 좌표 편집 |
| `frontend/src/Wireframes.tsx` | 화면 목록·단일 화면·블록 편집, `WirePage` 미리보기 |
| `frontend/src/SourceUiFrame.tsx` | `ui_runtime` 번들을 sandbox iframe으로 표시, 프로토콜 v1 송수신, 실패·8초 무응답 시 `WirePage` 대체 |
| `frontend/src/Review.tsx` | diff·경고, 수정안 승인·거절, 역할 검토 연결 |
| `frontend/src/RoleReview.tsx` | 다섯 역할별 근거·지적·재시도, 결과 polling. 결과 `evidence_removed`가 있는 지적에는 서버가 제외한 근거 수 한 줄, 근거가 모두 빠지면 "근거 없음" 한 줄(ApiSpecView 제외 안내와 같은 방식, E2E `role-review-polling.spec.ts`) |
| `frontend/src/SharedProjects.tsx` | 홈의 배정 프로젝트별 기획 목록 |
| `frontend/src/SharedProject.tsx` | 공유 기획 읽기 전용 화면, 보기(버전)·탭 주소 |
| `frontend/src/useSharedResource.ts` | 공유 API 조회, 재확인, 취소와 접근 거부 처리 |
| `frontend/src/Sources.tsx` | `SourcePicker`, `CodePreview`, `Evidence`, `ImplementationDocument`(고정 코드 근거 아래에 `implementation_evidence`가 있으면 "구현 계획 추가 근거") |
| `frontend/src/CodeGraph.tsx` | 관리자 **코드 그래프** 화면(`/?view=graph`, `sources.manage`). 지식 인덱스가 준비된 업무의 파일 그래프를 d3-force로 고정 400회 계산해 React Flow로 표시한다. 색은 Graphify 모듈 그룹 또는 폴더(상위 8개 그룹 외 회색), 원 크기는 연결 수, 간선 색은 관계 종류다. 파일을 누르면 이웃만 강조한다. 회귀는 mock API의 `code-graph.spec.ts` |
| `frontend/src/styles.css` | 공통 스타일과 반응형 레이아웃 |

별도 전역 상태 라이브러리나 라우터 없이 hooks와 History API를 사용한다. 프로젝트 주소는 `/?project=<id>`다. 비동기 처리를 바꿀 때 프로젝트 전환·언마운트 후 늦게 도착한 응답이 현재 화면을 덮어쓰지 않는지 확인한다.

대기열에 있거나 실행 중인 기획 작업은 프로젝트 상세 응답을 받은 뒤 1.3초 후에 다시 조회한다. 작업 상태가 바뀌거나 프로젝트를 나가면 이전 조회와 예약을 취소한다. 답변 대기나 검토 대기 상태에서는 자동 조회를 멈춘다.

초안 이후에는 `bundle.ai_revision`에 따라 `Chat.tsx`를 대화에서 **AI 수정 요청** 입력으로 전환한다. `App.tsx:send`가 `kind=revise`를 직접 보내며, 수정안을 한 번 저장하면 대화·내용 확인·모의 테스트의 AI 수정 진입점을 닫는다. 예전 작업이 질문 대기 중이면 답변 카드 대신 취소 안내를 표시한다.

관리자 홈의 업무 연결 설정은 왼쪽 햄버거 메뉴에서 연다. 관리자 내비게이션이 있는 경우 오른쪽 위의 중복 바로가기는 표시하지 않는다. 관리자 내비게이션 없이 업무 관리·배정 권한을 받은 사용자는 홈의 바로가기를 사용한다.

`SourceSettings.tsx`의 `SourceAssignments.tsx`는 배정 권한이 있는 소유자에게 선택한 업무의 유저 배정을 제공한다. 미게시 업무는 게시 안내만 표시한다. 게시된 업무는 활성·준비 완료 계정의 ID·이름과 서버 배정을 조회하고 현재 소유자는 대상에서 제외한다. 체크 변경은 임시 상태이며 **배정 저장**에서 차이만 기존 PUT/DELETE API로 순차 저장한다. **변경 취소**는 마지막 서버 상태를 복원하고 업무 전환은 미저장 선택을 초기화한다. 업무별 컴포넌트를 분리해 이전 업무의 늦은 응답이 현재 선택을 덮지 않도록 한다.

저장 후 GET으로 서버 상태를 다시 확인하고 일부 실패한 항목의 선택은 재시도를 위해 보존한다. 저장·재확인 동안 업무 선택과 헤더 이동을 잠가 순차 작업이 중단되지 않게 한다. 후보에서 사라진 실패 계정은 이전 이름·실패 이유와 개별 **선택 취소**를 표시한다. 서버 반영 후 응답만 유실된 경우도 조회 결과로 확인한다. 일반 오류는 배정 영역에 표시하고 인증·권한 오류는 공통 처리한다. 재조회 실패 시 **저장 결과 확인 필요**와 **배정 다시 조회**를 표시하고 확인 전에는 추가 저장을 막는다. 여러 계정의 저장은 하나의 원자적 변경이 아니다. 별도 업무 배정·계정 관리 화면의 체크 즉시 저장 동작은 유지한다. 두 화면은 `GET /api/sources/assignable`(`AssignableSource`)로 배정할 수 있는 게시 업무를 받으며 ADMINISTRATOR는 소유자가 아닌 업무도 배정한다. 계정 관리의 배정 목록은 선택한 계정(`assignmentsFor`)의 응답이 도착한 뒤에만 표시해 이전 계정의 배정이 보이지 않게 하며, 체크 상태는 서버 배정만 반영하고 `busy` 동안만 비활성화한다. 관련 검증은 기본 `scripts/e2e.sh`에도 포함된 `frontend/tests/source-assignments.spec.ts`와 게시 흐름의 `source-planning.spec.ts`다.

브라우저 앱은 ID 로그인을 사용한다. `accounts/server.ts`가 서버 계정 API와 탭 세션·토큰 갱신을 처리하며 `accounts/index.ts`는 서버 구현만 제공한다. 브라우저 계정·정책·비밀번호 검증 구현은 제거했다. 실제 권한 검증은 API 서버가 수행한다. 실제 계정 전환의 검증 상태는 [전환 인계](../docs/supabase-transition.md)를 확인한다.

## 실제 코드 사용 예시

`App.tsx:create`의 호출 형태다. `api()`는 body가 있으면 기본 POST, 없으면 GET이며 인증 흐름에서 설정한 토큰을 붙인다.

```tsx
import { api } from "./api";
import type { Project } from "./types";

const project = await api<Project>("/api/projects", {
  id: crypto.randomUUID(),
  idea: "작은 팀의 일정 관리 서비스",
});
// 이후 project.id의 상세 응답에서 job / proposal / revision을 표시한다.
```

이 호출은 데이터와 생성 job을 만든다. 재현은 격리 mock 환경에서 한다. 동일 요청 재시도는 같은 ID를 재사용해야 서버의 멱등성 계약을 활용할 수 있다.

`App.tsx:update`는 편집 snapshot을 `structuredClone`한 뒤 콜백으로 바꾼다. 아래 예시는 편집 draft가 열린 상태를 전제로 한다.

```tsx
update((snapshot) => {
  snapshot.prd.title = "팀 일정 관리 서비스";
});
```

`수정안 검토`는 서버에 proposal을 만든다. UI 편집만으로 확정 revision·current_version을 갱신하지 않는다.

`WirePage`는 JSON 화면을 표시한다. 아래 `screen`은 `Screen` 타입이며 상태 갱신 함수는 호출자가 제공한다.

```tsx
<WirePage
  screen={screen}
  interactive
  onNavigate={(screenId) => setCurrentScreenId(screenId)}
/>
```

연결된 `target_screen_id`로 이동하는 미리보기다. AI HTML·JavaScript·CSS를 실행하는 방식으로 확장하지 않는다.

상세 응답·공유 상세에 `ui_runtime`이 있으면 목록 썸네일(variant content)과 직접 편집이 아닌 상세(variant full, **원본 UI / 화면 시안** 전환)를 `SourceUiFrame`으로 표시한다. iframe은 `sandbox="allow-scripts"`만 사용하고, 받은 메시지는 해당 iframe의 `contentWindow`인지 확인한다. 직접 편집은 항상 `WirePage`다. 프로토콜·한계는 [원본 UI 런타임](../docs/source-ui-runtime.md), 회귀는 `source-ui-runtime.spec.ts`(fixture 번들·mock API).

## 대화·산출물 배치

첫 대화의 짧은 업무 초안은 기존 assistant 메시지에 쉬운 업무 용어로 표시한다. 업무 정리에는 결정한 규칙과 미정인 업무 내용을 표시한다. ‘상세 기획 만들기’만 generate 작업을 시작하며, 새 상세 생성 작업에는 중간 질문 카드가 생기지 않는다. 첫 대화나 미정 답변만으로 상세 산출물·proposal을 만들지 않는다. 상세 산출물 이후의 ‘수정안 만들기’와 저장·승인 흐름은 유지한다.

대화 입력창 위의 중복 업무 정리는 표시하지 않고 오른쪽 업무 정리만 유지한다. 입력창 기본·최소 높이는 두 줄이며 세로 크기 조절은 유지한다. AI/데모 안내는 입력창 안 모델 표시 옆에 두고 좁은 화면에서 줄바꿈한다. 질문 카드 두 종류는 description이 있으면 짧은 title을 굵게, 설명을 별도 일반 문단으로 표시한다. 설명이 없거나 비어 있는 기존 질문은 title 원문을 보통 굵기로 표시하며 임의 분리하지 않는다. 질문 선택지와 답변 제출 형식은 유지한다.

`App.tsx`의 `conversationStage`를 `useWorkspaceWidth(stage)`에 전달한다. 데스크톱 대화 단계의 기본 폭은 42%, 저장된 초안이나 확인본이 있는 산출물 단계는 30%다. 생성 요청·중간 결과·초안 없는 실패/취소로는 산출물 단계로 전환하지 않는다. 기존 최소 폭과 구분선 드래그를 유지하며 더블클릭은 현재 단계의 기본 비율을 복원한다.

대화 단계는 기존 localStorage 키 `hplan-workspace-ratio.v1`, 산출물 단계는 `hplan-workspace-ratio.documents.v1`에 조절값을 따로 저장한다. 갱신·새 수정안·프로젝트 이동·새로고침으로 조절값을 초기화하지 않는다. 1180px 이하에서는 기존 대화/산출물 전환을 사용한다.

`Wireframes.tsx`의 상세 시안은 ResizeObserver로 원본 크기를 측정하고 확대/축소된 크기의 래퍼를 캔버스 중앙에 놓는다. 속성 패널을 제외한 가용 영역이 기준이며, 시안이 더 크면 시작 부분부터 스크롤할 수 있다. 700px 이하에서는 캔버스 폭에 맞춘 배율을 시안과 래퍼에 함께 적용한다(`--wire-scale`). 목록 썸네일의 자동 맞춤과 상세 시안의 사용자 확대/축소는 별개다. 배치 회귀는 `workspace-layout.spec.ts`, 기존 드래그·모바일 전환은 `workspace-width.spec.ts`, 목록 맞춤은 `visual-fit.spec.ts`로 확인한다.

700px 이하에서도 시안 속성 패널은 캔버스를 덮지 않고 옆 공간을 차지한다. 남은 공간보다 시안이 크면 가로 스크롤로 확인하거나 속성 패널을 닫는다. 흐름도의 inspector 배치는 별개다.

업무 흐름 조회는 `FlowCanvas.tsx`에서 카드와 여러 줄 연결 설명을 같은 스타일로 실측한 뒤 Dagre의 좌우 배치·경유점·설명 위치로 표시한다. 저장된 좌표나 snapshot은 자동 변경하지 않는다. 카드 선택은 배치를 재계산하지 않으며 흐름 내용 변경은 새 캔버스로 구분한다. 최초 배율은 75~100%이며 큰 흐름은 시작 단계부터 보여준다. 이동하거나 **전체 보기**로 축소할 수 있고 전체 보기는 되돌림 경로와 연결 설명의 영역도 포함한다. **100% 보기**는 선택한 단계(없으면 첫 단계)를 중심으로 읽는다. 직접 편집은 저장 좌표를 사용하고 카드 드래그를 기존 수정안 저장에 반영한다. 범례는 캔버스 아래 별도 공간에 두고 700px 이하에서는 미니맵을 숨긴다. 회귀는 `visual-fit.spec.ts`, `studio.spec.ts`, `shared-projects.spec.ts`에서 확인한다.
## 전체·선택 역할 분석

IT 상세 검토의 `RoleReview.tsx`는 **전체 역할 분석**과 **선택한 역할 분석**을 함께 표시한다. 전체 요청은 대상만, 선택 요청은 대상과 현재 역할의 `role`을 `/api/projects/{id}/reviews`에 보낸다. 아직 요청하지 않은 역할은 **미분석**으로 표시한다. 선택 분석이 끝난 뒤 다른 역할을 선택해 추가하거나 전체 버튼으로 남은 역할을 실행할 수 있다. 완료·실패 역할은 시작 버튼으로 다시 실행하지 않으며 실패는 기존 **이 역할만 재시도**로 처리한다.

조회·제출·검토 진행 중과 직접 편집·읽기 전용 상태에서는 시작을 막는다. 이미 요청한 역할의 선택 버튼과 미분석 역할이 없는 전체 버튼은 비활성화한다. 진행 표시는 전체 다섯 역할 중 완료한 수이며 서버의 `completed`는 요청된 역할 모두의 완료다. 역할 추가도 같은 보고서에서 queued/running polling을 사용하고 기존 근거·결과를 유지한다. 두 버튼은 좁은 패널에서 줄바꿈한다.

## 변경 시 확인할 계약

산출물 상단은 탭과 버전·행동 두 줄로 표시한다. 업무명 안내, 산출물 단계 안내, 초안 다운로드 안내와 PRD 작성률·항목 수 도구줄은 표시하지 않는다. 탭은 12px이며 준비 상태 점을 사용하지 않는다. 공유 읽기 전용 PRD에서도 작성률 도구줄은 표시하지 않는다.

첫 초안은 `초안 · 미확정`으로 표시하고 존재하지 않는 확인본 선택지는 숨긴다. 확인본이 있으면 초안과 확인본을 전환할 수 있다. 직접 편집과 내용 확인은 버전 줄에서 사용하며, 내용 확인은 기존 검토 패널을 열고 승인하지 않는다. 검토 중 문서에서의 복귀 버튼도 같은 줄에 표시한다. 내보내기는 편집 중이 아닌 확인본을 선택했을 때 탭 오른쪽에 표시하며 선택한 불변 버전만 내려받는다. 초안 없는 대화 단계 안내와 편집 충돌·임시 저장 실패 알림은 유지한다. 모바일 화면 시안 검토에서는 상태 줄의 검토 복귀 버튼을 유지한다.

- 표시 우선순위는 편집 draft → 과거 revision → 선택된 proposal → 현재 revision이다. 확정본과 검토 중인 수정안을 구분한다.
- 서버 로그인 응답 토큰·만료 시각은 `hplan-supabase-session.v1`, API 토큰은 `studio-token`에 보관한다. 초기화 시 과거 목업 계정·세션과 `local:` 토큰을 제거한다. 계정·역할 정책·감사 이력은 브라우저에 저장하지 않는다.
- 401에서 인증 초기화, 404/409 오류 표시·새 상태 조회, 프로젝트 전환 중 응답 취소를 확인한다.
- snapshot 변경은 서버 schema·검증·프롬프트·문서와 `types.ts`를 함께 검토한다.
- 역할 검토는 proposal ID 또는 확정 버전에 연결한다. 다른 대상의 결과를 재사용하지 않는다. `RoleReview.tsx`의 상태 polling은 요청이 끝난 뒤 다음 조회를 예약하며 첫 조회는 1.6초 후다. 최초 조회와 polling 모두 `getReport`가 인증 갱신 대기를 포함해 요청당 10초(`POLL_TIMEOUT_MS`)로 제한하고, 시간 초과 시 요청을 abort한다. 시간 초과는 "검토 상태 확인이 지연되고 있어요."를 표시하고 1.6초에서 12.8초까지의 백오프로 다시 조회한다. 최초 조회를 재조회하는 동안은 "불러오는 중" 표시를 유지하고 성공하면 안내를 지운다. `api()`는 signal이 전달되면 인증 갱신 대기(accessGuard)도 abort와 경쟁시켜(`waitGuard`) 그 호출만 AbortError로 끝낸다. 공용 갱신(`refreshing`)은 건드리지 않으며 signal 없는 호출은 기존과 같다. 그래서 화면 이탈 중 갱신이 끝나도 그 조회는 요청을 보내지 않는다. 다만 인증 갱신 자체가 영구 무응답이면 공용 갱신이 풀리지 않아 재조회도 시간 초과된다(공용 인증 영역의 한계). polling이 실패하면 간격을 1.6→3.2→6.4→12.8초(상한)로 늘리고 성공하면 1.6초로 되돌린다. `queued/running`이 아니면 멈춘다. 화면 이탈·대상 변경으로 인한 abort는 실패로 세지 않고 재예약하지 않으며, 이때 타이머를 정리하고 요청을 취소한다.
- 서버 키·DB 비밀·GitHub 토큰을 UI·`VITE_*`·로그에 넣지 않는다.

## 실행과 검증

다음은 `PRJ/frontend/`에서 실행한다. DB·API·worker는 별도로 필요하다.

```sh
npm ci
npm run dev
npm run build
```

개발 서버는 `127.0.0.1:5174`, `/api`·`/health` 프록시는 `127.0.0.1:8010`이다. Compose web도 기본 5174이므로 동시 실행 때 포트를 조정한다.

UI 동작 검증은 `PRJ/`에서 `sh scripts/e2e.sh`를 실행한다. 세부 전제는 [infra.md](infra.md)를 따른다. 스크립트는 테스트 환경을 기동하고 자동 할당된 주소를 Playwright에 전달한다. DB 계정 E2E는 `server-fixture.ts`로 각 테스트의 격리 DB/Auth를 초기화하고 실제 API 로그인을 사용한다. `E2E_BASE_URL`과 `E2E_AUTH_URL`은 실행 스크립트가 제공한다. 테스트 전용 Auth의 초기화 API를 실제 환경에 노출하지 않는다.

| 테스트 | 용도 |
| --- | --- |
| `frontend/tests/studio.spec.ts` | 생성·승인·직접 편집·복원·내보내기 |
| `frontend/tests/app-journey-regressions.spec.ts` | 임시 저장 실패 표시·alert 1개(대화 입력과 질문 답변이 함께 실패해도)·메모리 복원(경고 유지)·sessionStorage에 저장된 정상 초안 복원 시 실패 문구 없음과 이후 쓰기 실패 때 경고·새 작업으로 대체된 질문의 답변 키 정리·대화 전송 수락 뒤 후속 상세 조회가 멈춰 있어도 대체 질문 초안 즉시 정리·로그아웃 API 오류로 재로드되지 않아도 재로그인 시 메모리 초안 없음·다른 프로젝트 로드 완료 후 편집기·경고 없음·기준 버전이 바뀐 편집의 자동 적용 거부·650px 이하(헤더 숨김) 가시성·로그아웃 후 다른 계정 격리, 응답 유실 후 재제출, 전송 중 이동 등 화면 흐름 회귀 |
| `frontend/tests/role-review-polling.spec.ts` | 역할 검토 polling의 요청 비중복·실패 백오프와 12.8초 상한·요청 제한 시간 초과 후 재조회·최초 조회 무응답(안내 후 "불러오는 중" 유지, 재조회 성공 시 안내 제거)·인증 갱신 무응답(시간 초과 안내 후 갱신이 끝나면 재조회)·응답 헤더만 받고 본문이 멈춘 조회의 중단과 재조회·인증 갱신 대기 중 화면 이탈 시 갱신 후에도 요청 없음·시계 고정 경계(최초 조회 9999ms 직전 무안내→10000ms 시간 초과, 11600ms 재조회)·완료 중지·언마운트 abort(요청 id 기반 종료 집계로 취소 요청까지 끝난 뒤 시계 진행, `page.route` mock)·검토 추가 근거 위치 표시와 위치 목록 이동. 기본 `scripts/e2e.sh` 목록에 없어 `sh scripts/e2e.sh tests/role-review-polling.spec.ts`로 실행 |
| `frontend/tests/source-planning.spec.ts` | 저장소 기준 선택·변경 기획 |
| `frontend/tests/shared-projects.spec.ts` | 배정 기획 목록·읽기 전용 화면·배정 해제·늦은 응답 |
| `frontend/tests/live-review.spec.ts`, `live-preview.spec.ts` | 실제 호출 결과가 있는 대상 검사. 파일별 전제 확인 |
| `frontend/tests/luna-usability.spec.ts` | 지정한 기존 프로젝트의 데스크톱·모바일 관찰 |

실제 Supabase 검사와 격리 Auth/mock AI E2E를 구분한다. 기존 통과 기록을 이번 변경의 결과로 보고하지 않는다. UI 구조·사용 흐름 변경은 이 문서와 관련 테스트에 반영한다.

## 현업 기획 흐름과 임시 입력 (2026-11-23)

업무 카드를 누르면 첫 설명으로 바로 이동한다. 기획 유형은 설명 화면의 선택사항이며 기본값은 기존 기능 개선이다. 새 기획의 업무 선택과 내 기획 목록의 업무 필터는 독립이다. 초안이 없으면 대화·업무 요약에 집중하고 산출물 탭은 숨긴다. 초안 이후에는 기존 문서·흐름·화면을 확인하고 명시적으로 현업 확인본을 저장한다. 목록은 서버가 계산한 `progress_status`와 다음 행동을 표시하며 미확정 초안으로 재진입하면 내용 확인을 연다.

첫 AI 초안이 준비되면 `QuestionFeedback.tsx`에서 질문 여부에 맞는 선택 설문을 중앙 팝업으로 표시한다. 현재 탭에서 요청한 생성 job이 서버의 `question_feedback` 대상과 일치할 때 한 번 표시한다. 네이티브 `<dialog>`를 body portal에 렌더해 모바일의 산출물 영역이 숨겨져 있어도 표시하고, 배경 조작과 스크롤을 막는다. 최대 너비는 560px이고 화면 가장자리 여백은 16px이다. 긴 내용은 팝업 본문에서 스크롤하며 헤더와 제출 버튼은 유지한다.

팝업이 열리면 닫기 버튼으로 포커스를 옮긴다. 닫기·ESC·건너뛰기는 제출 없이 종료하며 배경 클릭으로는 닫지 않는다. 저장 중에는 닫기와 중복 제출을 막고, 저장 성공 시 닫으며 실패하면 입력과 오류를 유지한다. 종료 시 기존 요소로 포커스를 복원하고 해당 요소가 없어졌으면 초안 내용 확인 버튼으로 이동한다. 닫은 평가는 새로고침이나 재진입으로 다시 표시하지 않는다. 작성 흐름은 팝업을 닫은 뒤 계속 사용할 수 있다. 기존 평가 저장 API는 유지한다. `business-journey.spec.ts`에서 저장·오류·건너뛰기와 팝업 동작을 검증하고 일반 생성 테스트는 `business-helpers.ts`에서 평가를 명시적으로 건너뛴다.

업무 대화에 질문 카드가 두 개 표시되면 `Chat.tsx`는 두 답변을 한 메시지로 제출한다. 카드마다 선택이나 입력을 같은 탭에 임시 저장한다. 자유 대화 전송도 기존 방식으로 사용할 수 있다.

`drafts.ts`는 같은 탭의 sessionStorage에 계정/업무/기획/질문별 입력을 임시 보관한다. 첫 설명·유형·미전송 대화·질문 답변·직접 편집이 대상이다. 명시적 로그아웃은 임시 입력을 제거하고 인증 만료는 동일 계정의 재로그인 후 복원을 허용한다. 직접 편집은 기준 버전과 proposal ID가 같을 때만 복원한다. 다른 기준의 임시 편집은 자동 적용하지 않고 폐기를 안내한다. 서버 저장과 탭 임시 보관은 구분해 표시한다. 다른 기기나 닫힌 탭까지 복원을 보장하지 않는다.

sessionStorage 쓰기가 실패하면 입력 화면(첫 설명·대화 입력·질문 카드)과 직접 편집 상태 문구에 "임시 저장 실패, 현재 화면에만 남습니다."를 표시하고, 쓰기에 성공했을 때만 "이 탭에서 임시 저장됩니다"를 표시한다. 실패한 값은 `drafts.ts`의 모듈 메모리(`memoryDrafts`)에만 남으며 새로고침·탭 닫기 후 복원은 보장하지 않는다. 같은 키의 쓰기 성공·삭제·로그아웃(`clearTabDrafts`)이면 메모리 값도 지운다. `tabDraftSaveFailed`는 메모리 보관 값이 있으면 실패, sessionStorage에 실제 값이 있으면 성공, 값이 없으면 점검 키 쓰기 결과 순으로 판정한다. 따라서 메모리에만 남은 대화 입력·질문 답변·직접 편집은 같은 페이지 세션에서 복원되어도 경고를 유지하고, sessionStorage에 실제로 저장돼 있는 초안은 복원해도 경고하지 않으며 이후 쓰기가 실패하면 경고한다. 직접 편집의 경고는 헤더 상태가 숨겨지는 650px 이하에서도 보이도록 헤더 밖 알림(`draft-conflict` 배너)으로 표시한다. 대화 입력과 단계형 질문 답변의 저장 실패는 작성창(`Chat.tsx`의 `composer-unsent`) 하나의 `role="alert"`로 함께 알리고, 질문 카드(`Questions`·`DialogueQuestionCard`) 안에는 role 없는 문구만 둔다. 작성창 전송은 작업 생성 요청이 수락되면(`App.tsx:send`의 `onAccepted`) 후속 상세 조회 완료를 기다리지 않고 그 전송으로 대체된 질문의 초안(메모리·sessionStorage)을 `removeTabDraft`로 정리하며, 요청이 실패하면 보존한다. 이 정리는 작성창 전송 경로에만 있고 단계형 질문 카드 전송 경로는 별도다. 로그아웃은 먼저 `clearTabDrafts`로 메모리·sessionStorage 초안을 지우고, 로그아웃 API가 성공한 경우에만 페이지를 전체 재로드한다. API가 오류면 로컬 로그아웃(토큰·화면 인증 상태 해제)은 진행되지만 재로드는 건너뛰며, 초안은 이미 정리된 상태다.

알려진 한계: 직접 편집 중에도 데스크톱 분할 화면에서는 Chat 패널이 열려 있고 입력창만 비활성이어서, 편집 전에 쓴 저장 실패한 미전송 대화 입력이 남아 있으면 작성창 alert와 직접 편집 저장 실패 alert(`draft-conflict`)가 같은 "임시 저장 실패, 현재 화면에만 남습니다." 문구로 함께 표시될 수 있다.

미전송 입력이 있으면 초안/수정안 생성을 막고 전송을 안내한다. 한글 조합 중 Enter는 전송하지 않는다. 현재 질문은 카드로 한 번만 표시하고 과거 질문/답변 기록은 보존한다. 결과 확인에서는 업무별 전후 변경을 먼저 보여주고 IT 검토는 보조 기능으로 둔다. 내보내기는 명시된 현업 확인본 버전만 대상으로 하며 문서 파일(.md)/기획 데이터(.json)로 표시한다.

인증 확인의 네트워크/429/503 오류는 확인된 identity와 화면을 유지한다. 최초 복원에서 identity를 확인하지 못하면 재시도 화면을 표시한다. 실제401에서만 로컬 인증을 해제한다. 업무 입력은 보존하고 서버가 권한을 계속 검증한다. `AccountService.audit(cursor?)`는 `{items,next:string|null}`이며 이력 화면은 기존 cursor를 그대로 전달해 이전 기록을 추가한다.

이력 최신 페이지와 기존 목록 사이에 겹치는 항목이 없으면 중간 구간을 건너뛰지 않도록 최신 페이지부터 cursor를 재시작한다. 일반적인 최신 갱신에서는 이미 불러온 이전 기록을 유지한다. 비밀번호가 바뀌거나 새로고침 후 입력 동일성을 확인할 수 없으면 새 operation ID로 시도하며, 원문 비밀번호/검증값은 sessionStorage에 보관하지 않는다.

프로젝트/대화/생성의 멱등 ID는 같은 탭의 동일 입력 재시도 동안 재사용한다. 임시 저장이 실패해도 같은 페이지 세션에서는 메모리의 같은 ID를 재사용한다. 서버 POST 성공과 후속 화면 갱신 실패는 구분하고 이미 저장된 입력은 다시 전송하지 않는다. 늦은 이전 프로젝트 응답은 현재 계정·프로젝트 화면/편집을 덮지 않는다. pending 초안이 있으면 확인본에서의 직접 편집을 막고 기존 초안으로 이동하도록 안내한다.

실패·취소 작업의 다시 시도도 원래 작업에 연결된 동일 ID·요청을 보존한다. 미전송 입력이 있으면 먼저 전송하도록 안내하며 생성 버튼 외의 재시도 경로에서도 같은 검사를 한다. 수락된 작업은 응답으로 즉시 표시하고 이후 조회 실패를 새 제출 사유로 취급하지 않는다.

## 배정 기반 기획 공유

홈의 **프로젝트 기획**은 `/api/shared/sources`의 배정된 프로젝트만 선택지로 쓴다. `plans.read`가 있는 USER/DEVELOPER에게 표시하고 ADMINISTRATOR에게는 표시하지 않는다. `preparing` 기획은 선택할 수 없다. USER의 `mine` 기획만 작성 화면으로 열고 나머지는 읽기 전용 화면으로 연다. DEVELOPER는 `plans.create`가 없으면 업무 선택 영역을 숨기며 "내 기획"은 유지한다.

읽기 전용 화면의 주소는 `/?shared=<id>&version=<n|draft>&tab=<prd|features|flow|wireframes>`다. `shared`는 UUID만 받는다. 값이 잘못되면 기획 API를 호출하지 않고 접근 거부 화면을 표시한다. 버전은 양의 정수(9자리 이하)나 `draft`만 받고 다른 값은 무시한다. `shared`가 있으면 `project`와 `view`를 읽지 않으며, 작성자 API(`/api/projects`)는 목록도 호출하지 않는다. 버전을 지정하지 않으면 최신 확인본, 확인본이 없으면 초안을 연다.

`useSharedResource`는 30초마다, 그리고 창이 활성화될 때 다시 조회한다. 타이머 조회(`poll`)는 진행 중인 요청이 있으면 건너뛰므로 느린 응답을 취소하지 않는다. 그동안 다음 접근 확인은 늦어질 수 있으며, nginx는 `/api/` 응답이 300초 동안 없으면 연결을 끊는다. 창 활성화와 직접 다시 조회(`refresh`)는 이전 요청을 취소하고 새로 조회한다. 경로가 바뀌면 이전 요청을 취소하고 데이터를 바로 비운다. 401/403/404면 데이터를 비우고, 다른 오류에는 현재 경로의 데이터만 유지한다. `SharedProject`는 과거 버전을 보는 중에도 상세 API를 조회한다. 상세나 버전 응답 중 하나라도 거부되면 내용 컴포넌트를 제거해 두 응답을 모두 버린다. 계정이나 기획이 바뀔 때도 새로 마운트한다. 산출물은 브라우저 저장소에 저장하지 않는다.

`PrdDocument`·`Inspector`·`Wireframes`의 `readOnly`(기본값 `false`)는 수정 요청과 편집 동작을 숨긴다. 흐름 이동과 시안 확대·화면 이동은 유지한다. 공유 흐름도는 버전과 흐름 내용을 key로 구분한다. 바뀐 흐름은 실측과 자동 배치가 끝난 뒤 표시해 이전 흐름이 새 버전 화면에 섞이지 않게 한다. 공유 시안에는 `screenPreviews`와 `previousSnapshot`을 전달하지 않는다.

## GitHub 저장소 연결

업무 연결 설정의 기준 프로젝트 등록에서 GitHub를 선택하면 GitHub 연결을 시작할 수 있다. 승인 후 등록 폼을 다시 열고, 저장소 선택 시 URL과 기본 브랜치를 채운다. 직접 입력도 지원한다.

내 기획의 확인본 보기는 저장한 기획 내용을 바로 연다. 산출물 탭은 프로젝트 URL에 기록해 브라우저 뒤로 가기와 새로고침에서 복원한다. 업무 설명을 전송해 프로젝트가 생성되면 작성 시작 주소를 교체한다. 검토 화면은 저장 체크박스 옆에 확인 사항 개수와 첫 항목을 표시한다. 모바일 화면 시안은 처음에 캔버스 폭에 맞추며 확대와 검토 안내 복귀를 제공한다. 업무 미배정 홈은 권한이 있는 사용자에게 연결 또는 배정 설정을, 일반 사용자에게 사내 IT 담당자에게 전달할 정보를 안내한다.

### API 명세 탭

`ApiSpecView.tsx`는 확인본을 볼 때 `specs.read`가 있는 DEVELOPER에게만 표시한다. 초안이나 다른 역할에서는 `tab=api-spec`이어도 기획 내용을 열고 명세 API를 호출하지 않는다. 기획·버전마다 컴포넌트를 분리해 늦은 응답을 버린다. `queued/running`은 1.5초마다, 나머지는 30초마다 조회한다. 생성 요청 직후에는 이전 조회를 취소하고 다시 조회한다. 401/403/404면 내용을 지운다. 화면의 판단은 `verification`을 쓰고, "분석된 코드의 정적 선언과 경로 일치"는 서버가 확인한 항목에만 표시한다(제목은 "분석된 코드 기준 API 변경 없음"). `modify`는 서버가 기존(현재) 경로만 검사하므로 배지는 "현재 경로만 분석된 코드의 정적 선언과 일치"로 표시하고 변경 후 경로는 확인하지 않았다고 안내한다. 동적 등록(mount 접두사 등)·분석에서 빠진 파일·설정 접두사는 확인하지 않았으므로 별도 확인하라는 안내를 함께 둔다. 명세는 텍스트로만 렌더하고 `Try it out`은 제공하지 않는다. 코드 위치는 서버가 기본 근거와 근거 묶음에서 찾아 준 위치를 그대로 표시하고, 결과에 `retrieval`이 있으면 "추가 근거 검색 경로" 한 줄을 판단 근거 아래에 둔다(`none`은 검색 안 함, `consent_scope`는 이전 동의 범위라 추가 근거 없음). 미확인 이유가 `unknown_evidence`(발췌에 없는 근거)·`quote_mismatch`(발췌와 다른 인용문)인 항목은 서버가 그 근거를 제외했다는 한 줄을 더한다. 업무 게시 확인(`SourceSettings.tsx`)과 생성 미리보기(`Sources.tsx`의 `CodePreview`) 동의 문구에는 응답의 `consent_scope`에 맞는 추가 발췌 문장(`scopeSentence`: `plan+stage_packs.v2`는 API 명세·구현 계획·역할 검토 문장과 "코드 발췌와 AI가 작성한 구현 계획·검토 결과가 같은 공급자의 이후 단계 호출(기획 보강·검토·수정)에 포함될 수 있다"는 문장 `STAGE_SCOPE`, `plan+api_spec_pack.v1`은 API 명세 문장 `API_SPEC_SCOPE`, mock은 각 `_MOCK`)이 포함되며 E2E `source-planning.spec.ts`가 게시 화면 문구를 확인한다. 검증은 `shared-api-spec.spec.ts`(`modify` 현재 경로 확인 사례 포함)다.

기준 프로젝트 등록 화면은 분석 우선 경로에 컨트롤러와 웹 설정 폴더를 입력하도록 안내한다.

저장소 선택 화면은 소유 업무에만 지식 인덱스 준비 또는 실패 상태를 표시한다. 실패 상태에서도 기존 코드 분석을 사용한 기획은 가능하다.

## 모의 테스트 시안

`SimulationView.tsx`는 추천 시나리오·자유 체험·초기화·수정 요청, `simulation.ts`는 제한된 조건·동작 실행을 담당한다. Wireframes에서 진입하며 새로운 초안/버전/계정에서는 다시 마운트한다. 체험 상태는 메모리만 사용하고 수정 요청만 기존 대화 API로 전송한다. 기능 상세에도 BDD 검수 사례를 표시한다. [사용법·지원 범위](../docs/planning-simulation.md).

## 저장소 업무 화면 배치

`ScreenLayout.tsx`의 BusinessFrame을 WirePage·SimulationView가 공유한다. 새 workspace/master_detail 배치는 업무 메뉴·활성 탭·조회 조건/버튼·본문/상세 패널을 제공하며 이전 배치는 유지한다. 요소 region=detail과 표 column_widths(40~800px, 열 수 일치)를 지원한다. 직접 편집에서 화면 배치·요소 영역을 바꾸며 열 제목 변경 시 너비도 맞춘다. 상세 계약·한계·검증은 [저장소 업무 UI 시안](../docs/repository-ui-wireframes.md).

새 저장소 시안의 선택적 Screen.presentation과 Block.presentation은 같은 BusinessFrame·CSS 변수를 통해 미리보기/모의 테스트에 적용한다. 소스의 셸·탭·간격·크기·색상, 조회조건 열 수, 복수 표 가로 배치, 입력 형태·폭·버튼 강조를 표시한다. 소스에서 확인한 값이 design_profile보다 우선이며 과거 시안은 presentation이 없어 기존 표시를 유지한다. 표의 내부 스크롤과 모바일 한 열 배치를 유지한다. 모의 입력·선택·행위는 planning을 계속 사용한다. [v2 계약과 한계](../docs/repository-ui-wireframes.md#원본-구성스타일-반영-v2).

## PDF 첨부

`Attachments.tsx`를 최초 Intake와 Chat에서 공유한다. 파일 선택 시 업로드하고 전송 후 분석한다. 임시 저장에는 메타데이터만 둔다. 업로드 중 전송·상세 생성을 막고, 실패 시 입력을 보존한다. 메시지 첨부 카드에서 원본 다운로드·페이지별 분석을 표시한다. [계약·검증](../docs/pdf-planning.md).

## MES 원본 UI

MES `ui_runtime.required=true, protocol=2`는 썸네일·상세·직접 편집·모의 테스트에서 같은 원본을 사용한다. `SourceUiFrame`은 오류·8초 무응답을 재시도 안내로 표시하며 이 모드에서는 WirePage로 대체하지 않는다. `SourceSettings`가 ui_preparation을 폴링하고 준비 전 게시를 차단하며 BusinessHome/Intake도 새 대화를 차단한다. 원본 라벨 직접 편집은 선언된 요소만 선택한다. [계약](../docs/spec/native-ui.md) 참조.


## 저장소 공통 원본 UI 활성화

새 업무 등록은 prepare_ui=true로 모든 저장소를 공통 준비에 등록한다. UiPreparationPanel은 앱/모델 전송 범위 선택·코드/명령/원본 PNG·실패·수정 요청·IT 승인을 제공한다. 미검토 코드는 브라우저에서 실행하지 않는다. SourceSettings는 활성화 후에만 기존 게시 확인을 제공한다. 비교 이미지는 인증된 Blob으로 읽고 정리한다. [공통 계약](../docs/spec/repository-native-ui.md).

공통 bridge/guard의 원본 폼·선택 상태·저장·화면 이동 회귀는 tests/native-source-bridge.spec.ts에서 실제 런타임 파일로 검사한다. scripts/e2e.sh가 검사 환경에 소유 코드만 복사한다.

바닐라 원본의 공통 bridge는 정확한 가상 경로/query를 우선하고 화면에 표시된 제목만 보조로 사용한다. 제목 대응이 모호하면 다른 화면을 고르지 않는다. 같은 iframe의 시안 변경·원본 이동에서 합성 상태를 유지하며 새 iframe은 초기 상태다. native-source-bridge.spec.ts에 일회 초기화·장바구니·뒤로가기·서명 주소·외부 이동·중복 제목 회귀를 포함한다.
