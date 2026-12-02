# 문서 동기화: 폴링·API 문구·임시 저장·불일치 교정

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 완료 (문서만 수정)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(문서 수정·정적 확인). 소스·테스트 코드는 수정하지 않음
- 공동 작업의 대표 기록·관련 팀원 기록: [polling-backoff](../2026-12-02-polling-backoff/README.md), [api-route-wording](../2026-12-02-api-route-wording/README.md), [draft-save-failure](../2026-12-02-draft-save-failure/README.md)의 문서 갱신 인계를 처리
- 요청·목표: 위 세 작업이 남긴 문서 갱신과, 분석에서 확인된 문서-구현 불일치를 바로잡는다.
- 완료 조건: 문서 문구가 현재 소스와 일치 / 기존 미커밋 변경 보존 / 의도한 파일만 변경

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, rules/project.md·frontend.md, workflow 기록 형식, 세 작업 기록
- 소스: `RoleReview.tsx`(폴링), `ApiSpecView.tsx`, `drafts.ts`, `BusinessHome.tsx`, `Chat.tsx`, `App.tsx`, `accounts/server.ts`, `api.ts`

## 판단·진행 요약

- API 문구: 새 UI 문구와 동적 등록·분석 누락·설정 접두사는 별도 확인이라는 안내를 맞췄다.
- 임시 저장: `drafts.ts`의 `memoryDrafts`(쓰기 실패 값만 보관), 성공일 때만 안내 문구 표시, 성공·삭제·`clearTabDrafts` 시 메모리 삭제를 근거로 썼다.
- 폴링: `RoleReview.tsx`의 `setTimeout(poll, 1600)`, `min(1600*2**failures, 12800)`를 근거로 썼다.
- 불일치 교정: 2026-11-16 절의 "후속"은 당시 범위 기록으로 표시하고 계정·권한 계약 절로 연결했다. IT 최종 승인은 PRJ/README.md, docs/verification.md, docs/implementation-plan.md가 모두 후속이라 하고 코드에 해당 구현이 없어 "현재도 후속"으로 썼다. project.md 홈 입력 진입점은 `BusinessHome.tsx`의 `Intake`가 `useTabDraft`를 쓰고 `App.tsx`에는 `Home` 함수가 없어 교정했다. README의 sessionStorage 설명은 세션(`hplan-supabase-session.v1`), 작업 ID(`hplan-account-operations.v1`), 탭 임시 입력(`hplan-tab-draft.v1:`)을 반영했다.

## 변경

- `PRJ/rules/frontend.md`: API 명세 탭 문구, 임시 입력 저장 실패 문단, 멱등 ID 문장, 역할 검토 폴링 문장, 테스트 표 2행
- `PRJ/README.md`: 경로 확인 문구, sessionStorage 보관 범위
- `PRJ/docs/contract-decisions.md`: 경로 확인 표기
- `PRJ/docs/spec/README.md`: 2026-11-16 절의 후속 범위 문구
- `PRJ/rules/project.md`: 홈 입력 진입점
- `.agents/workflow/JS/README.md`: 작업 4건 연결(기존 미커밋 연결 항목 유지)

## 검증

실행함(정적 확인만): 수정 전 사용자 미커밋 diff 저장 후 수정 뒤 대조, `git diff --stat`, 상대 링크·앵커·인용 파일명·테스트 파일 존재 확인, 인용 상수·문구를 소스에서 grep.
실행하지 않음: 테스트·빌드·E2E(문서만 변경), 서비스·DB 연결.

## 인계

- 발견했지만 수정하지 않은 불일치는 최종 보고 참조.

## 후속 수정(리뷰 반영)

- `PRJ/README.md`·`PRJ/docs/spec/README.md`: sessionStorage(탭 수명) 보관 항목에 계정 작업 키(생성: 로그인 ID·이름·역할, 재설정: 대상 계정 ID), 업무 임시 입력(`drafts.ts`), GitHub 연결 폼 입력(`githubConnection.ts`)을 추가했다. 근거는 `accounts/server.ts`의 `operation()`(OPERATIONS 키, `operationInputs` Map에 비밀번호 원문)과 `githubConnection.ts:leaveForGitHub`다. 비밀번호 원문은 페이지 메모리에만 있고 성공·로그아웃·새로고침 시 사라진다고 명시했다.
- `PRJ/rules/project.md` 홈 입력 행: `App.tsx:create`가 `start_mode=conversation`을 보내고 `main.py:create_project`가 discuss job을 만들며, generate는 그 외 모드일 때만임을 적었다.
- 검증(정적 확인만): 인용한 코드 줄을 소스와 대조, `git diff --stat`로 사용자 기존 변경 보존 확인(기존 줄은 해당 문장만 수정).
- 미실행: 문서 변경 부분은 테스트 없음.

## 후속 수정(2차 리뷰 반영, frontend.md)

- `PRJ/rules/frontend.md`만 수정했다.
  - 임시 입력: 메모리 복원 시 `tabDraftSaveFailed`로 경고 유지, 직접 편집 경고는 650px 이하에서도 보이도록 헤더 밖 `draft-conflict` 알림으로 표시, 대화 입력·질문 답변은 하나의 공통 `role="alert"`(질문 카드에는 없음), 로그아웃은 `clearTabDrafts` 후 로그아웃 API가 성공한 경우에만 전체 재로드(오류 시 재로드 생략은 4차에서 정정).
  - 역할 검토 폴링: 요청별 10초 제한 시간(`POLL_TIMEOUT_MS`), 시간 초과는 일반 실패처럼 백오프(1.6초~12.8초)로 재조회하고 안내 문구 표시, 화면 이탈·대상 변경 abort는 재예약하지 않음.
  - API 명세: `modify`는 현재 경로만 검사하므로 "현재 경로만 분석된 코드의 정적 선언과 일치" 배지로 표시함을 기존 경로 일치 문장과 함께 정리.
  - 테스트 표 3행: `app-journey-regressions.spec.ts`, `role-review-polling.spec.ts`, `shared-api-spec.spec.ts` 시나리오 보강.
- 근거: `drafts.ts`, `App.tsx`(draft-conflict·`clearTabDrafts`), `Chat.tsx`(`unsentSaveFailed`), `RoleReview.tsx`, `ApiSpecView.tsx` 줄 37·58과 세 테스트 파일의 테스트명.
- 검증(정적 확인만): 인용 상수·함수·문구를 소스에서 grep, 테스트명 대조, `git diff --stat`로 의도한 파일만 변경 확인.
- 미실행: 테스트·빌드·E2E.

## 후속 수정(2차 리뷰 반영, README·계약 문서)

- [P2] 사실 확인 후 수정: `accounts/server.ts`에서 `operationInputs`는 성공(`forget`)·`account_operation_superseded` 거절·명시적 로그아웃(`operationInputs.clear()`)에서만 지워지고, 그 밖의 실패나 `clear()`(인증 만료)로는 지워지지 않는다. `PRJ/README.md`·`PRJ/docs/spec/README.md`를 (a) 앱 테이블(DB) 미저장, (b) localStorage·sessionStorage 등 브라우저 영속 저장소 미저장, (c) 페이지 메모리 보관과 정확한 정리 시점으로 구분해 고쳤다.
- [P3] 사실 확인 후 수정: `route_verification/__init__.py:32`는 modify일 때 `endpoint["current"]`만 검사하고 `ApiSpecView.tsx:58`이 "변경 후 경로는 확인하지 않았습니다"를 표시한다. `PRJ/README.md`와 `PRJ/docs/contract-decisions.md`에 같은 범위를 명시했다.
- 검증(정적 확인만): 인용 코드 줄 대조, 수정 전후 diff·`git diff --stat` 비교. 테스트·빌드는 실행하지 않았다.

## 후속 수정(3차 리뷰 반영, frontend.md)

- `PRJ/rules/frontend.md`만 수정했다. 이미 넣은 같은 주제 문장을 고쳤고 중복 추가하지 않았다.
  - 역할 검토 폴링: 최초 조회와 polling 모두 `getReport`가 인증 갱신 대기를 포함해 요청당 10초(`POLL_TIMEOUT_MS`)로 제한, 시간 초과 시 abort 후 지연 안내와 1.6~12.8초 백오프 재조회, 최초 조회 재조회 중 "불러오는 중" 유지·성공 시 안내 제거, 화면 이탈·대상 변경 abort는 재조회 안 함. 한계로 인증 갱신이 영구 무응답이면 공용 갱신 promise가 풀리지 않아 재조회도 시간 초과됨을 명시.
  - 임시 입력: 저장 실패 alert는 작성창(`composer-unsent`) 하나로 대화 입력·단계형 질문 답변을 함께 표시하고 질문 카드(`Questions`·`DialogueQuestionCard`)에는 role 없는 문구만 있음을 소스로 확인해 문장을 정확히 고침. `tabDraftSaveFailed` 판정 순서(메모리 값→실패, sessionStorage 실제 값→성공, 값 없음→점검 키 쓰기 결과)와 전송 성공 시 대체 질문의 `removeTabDraft` 정리를 추가.
  - 테스트 표 2행: `role-review-polling.spec.ts`(최초 조회 무응답·인증 갱신 무응답·요청 id 기반 종료 집계), `app-journey-regressions.spec.ts`(alert 1개·복원된 정상 초안 경고 없음·대체 질문 키 정리·대상 프로젝트 로드 후 경고 없음).
- 검증(정적 확인만): `RoleReview.tsx`·`drafts.ts`·`Chat.tsx`의 상수·함수·문구와 두 spec의 테스트명·단언을 대조, `git diff --stat`로 의도한 파일만 변경 확인.
- 미실행: 테스트·빌드·E2E, 서비스·DB 연결.

## 후속 수정(4차 리뷰 반영, frontend.md·README)

- `PRJ/rules/frontend.md`: 이미 있던 같은 주제 문장을 고쳤고 중복 추가하지 않았다.
  - 역할 검토 폴링: `api()`가 signal이 있으면 인증 갱신 대기(accessGuard)도 abort와 경쟁시켜(`waitGuard`) AbortError로 끝냄, 공용 `refreshing`은 그대로이고 signal 없는 호출은 기존과 같음. 인증 갱신이 영구 무응답이면 공용 갱신이 풀리지 않아 재조회가 시간 초과되는 한계와 합쳐 서술.
  - 임시 입력: 작성창 전송은 작업 생성 요청이 수락되면(`onAccepted`) 후속 상세 조회를 기다리지 않고 대체된 질문 초안을 정리, 실패 시 보존, 질문 카드 전송 경로는 별도. 로그아웃은 `clearTabDrafts`가 먼저이므로 API 오류로 재로드가 생략돼도 초안은 정리되고, 재로드는 API 성공 때만(`useAuth.logout`이 오류를 다시 던져 `.then` 생략, 로컬 토큰·인증 상태는 `finally`에서 해제).
  - 알려진 한계: 직접 편집 중에도 Chat 패널이 열려 있고 입력창만 비활성이라, 저장 실패한 미전송 대화 입력이 있으면 작성창 alert와 직접 편집 `draft-conflict` alert가 같은 문구로 함께 뜰 수 있음(`App.tsx` `panel === "chat"`, `Chat.tsx` `unsentSaveFailed`).
  - 테스트 표: `role-review-polling.spec.ts`(본문 중단, 갱신 대기 중 화면 이탈, 9999/10000ms·11600ms 경계), `app-journey-regressions.spec.ts`(수락 후 상세 조회 지연 시 대체 질문 초안 정리, 로그아웃 API 오류 후 재로그인 시 메모리 초안 없음). 테스트명은 spec에서 확인.
- `PRJ/README.md`·`PRJ/docs/spec/README.md`: 비밀번호 원문 정리 설명에 순서·예외를 덧붙임. `accounts/server.ts`의 `forget()`은 sessionStorage `setItem`이 먼저라 실패하면 `operationInputs.delete` 전에 예외가 나고, 로그아웃 `finally`도 `clear()`·`removeItem` 뒤에 `operationInputs.clear()`를 호출함.
- 검증(정적 확인만): `api.ts`·`App.tsx`·`Chat.tsx`·`drafts.ts`·`useAuth.ts`·`accounts/server.ts`의 함수·문구와 두 spec의 테스트명·단언 대조, 수정 전 `git diff`와 비교해 사용자 기존 변경 보존, `git diff --stat`.
- 미실행: 테스트·빌드·E2E, 서비스·DB 연결.
