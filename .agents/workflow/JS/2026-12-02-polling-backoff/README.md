# 역할 검토 상태 폴링 백오프

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 완료 (일부 검증 제한 있음, 아래 참조)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·테스트·기록). `RoleReview.tsx`와 역할 검토 테스트만 담당
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: `RoleReview.tsx`의 상태 폴링(고정 1.6초 `setInterval`)을 요청 완료 후 재예약 방식으로 바꾸고, 실패 시 간격을 늘리며, 대상 변경 후 이전 응답이 새 대상에 반영되지 않게 한다.
- 완료 조건: 요청이 겹치지 않음 / 연속 실패 시 간격 증가(상한) / 성공 시 1.6초 복구 / 완료(queued·running 아님) 시 중지 / 언마운트·대상 변경 시 타이머 정리와 abort 유지 / 이전 대상 응답 미반영
- 변경 범위: `PRJ/frontend/src/RoleReview.tsx`, `PRJ/frontend/tests/role-review-polling.spec.ts`(신규). App.tsx 등 다른 작업자 파일과 `App.tsx` job 폴링은 범위 밖.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/frontend.md(검증 명령, "역할 검토는 대상에 연결, 다른 대상 결과 재사용 금지"), PRJ/README.md
- `PRJ/frontend/src/RoleReview.tsx`, `Review.tsx`(`key={projectId:proposalId|version}`로 RoleReview 마운트), `api.ts`(재시도 없음, signal 전달)

## 계획

1. 폴링을 setTimeout 재예약으로 교체 → 지연 GET 테스트
2. 실패 백오프 `min(1600*2^연속실패, 12800)`, 성공 시 0으로 복구 → 실패/성공 시퀀스 테스트
3. 대상 변경 stale 응답 방어 점검 → 코드 확인

## 판단·진행 요약

- 확인한 사실: 기존 폴링은 `setInterval`이라 느린 응답이 겹칠 수 있었다. 초기 조회는 `alive` ref로 stale을 막으려 했으나 `alive`는 effect 재실행 시 true로 되돌아가므로, 대상 변경 직후 이미 resolve된 이전 응답은 새 대상에 반영될 수 있었다.
- 결정:
  - 폴링: `poll()` 완료 후(`finally`) 다음 `setTimeout` 예약. 첫 조회는 1.6초 후. 실패 시 1.6→3.2→6.4→12.8초(상한), 성공 시 1.6초. cleanup은 `clearTimeout`+`abort`, abort된 요청은 재예약하지 않음. 완료되면 `active`가 false가 되어 effect가 정리됨.
  - 초기 조회: `alive.current` 대신 해당 effect의 `controller.signal.aborted`로 비교(대상별 정확한 판별).
  - 제출(`submit`): 요청 시작 시점의 `path?query`를 `currentKey` ref와 비교해 대상이 바뀌었으면 결과·오류를 반영하지 않음. 컴포넌트가 `key`로 대상마다 다시 마운트되지만 방어를 위해 추가했다.
- 대안: 지수 백오프 대신 선형 증가 — 구현 차이가 작아 지수(상한 12.8초) 선택. 상한값은 임의 선택이며 조정 가능.
- 남은 질문: 상한(12.8초)이 적절한지 확인 필요.

## 변경

- `PRJ/frontend/src/RoleReview.tsx`: 폴링 setTimeout 재예약·백오프, 초기 조회 stale 비교를 signal 기준으로 변경, submit에 대상 키 비교 추가.
- `PRJ/frontend/tests/role-review-polling.spec.ts`(신규): `page.route` 가짜 API와 `page.clock`으로 3개 시나리오. 실제 서비스·DB 미사용.
  1. 지연 GET 중 동시 요청 1개(최대 동시 1, 지연 중 추가 요청 없음, 해제 후 1.6초에 다음 요청)
  2. 실패 2회 후 간격 증가(3.2/6.4초), 성공 후 1.6초 복구, completed 후 60초간 요청 없음
  3. 언마운트(IT 상세 검토 → 업무 내용 확인) 시 진행 중 요청 abort, 이후 요청 없음

## 검증

실행한 것(작업 디렉토리 `PRJ/frontend/`, 격리 vite dev 서버 `127.0.0.1:5175`, `E2E_BASE_URL`로 지정, API는 전부 route mock):

- `npx tsc -b` → 통과
- `npm run build` → 통과
- `npx playwright test tests/role-review-polling.spec.ts` → 3 passed(연속 3회 실행 중 첫 실행에서 이전 실패 산출물 정리 관련 `trace ENOENT`로 1건 실패한 적 있으나 재실행 2회 모두 통과)
- 같은 spec을 변경 전(HEAD) `RoleReview.tsx`로 되돌려 실행 → 겹침·백오프 2건 실패, 언마운트 abort는 통과(기존 동작 유지 확인). 이후 수정본 복원.
- `npx playwright test tests/app-journey-regressions.spec.ts tests/app-drafts.spec.ts` → 18 passed, 5 failed. 실패는 `failedGeneration`·임시 저장 경고 등 다른 작업자가 수정 중인 `drafts.ts`/`App.tsx`/`Chat.tsx` 및 해당 spec 영역이며 RoleReview와 무관해 보이나, 변경 전 기준선 대조는 못 했다(HEAD 비교 실행은 서버 파일 교체 중 전체 실패해 무효). 미확인.

실행하지 않은 것:

- `sh scripts/e2e.sh`(Docker 격리 전체 E2E) — 미실행
- 대상 변경 시 stale 응답 차단·submit 대상 키 비교 전용 테스트 — 없음(코드 검토만, 컴포넌트가 `key`로 재마운트되는 구조라 재현 어려움)
- 실제 서비스·실제 DB·live 검사 — 미실행

## 인계

- 다른 작업자 파일은 수정하지 않았다. 공용·팀원 README 연결은 메인 에이전트가 처리.
- 후속: 백오프 상한 확정, `scripts/e2e.sh` 전체 실행, `app-journey-regressions` 5건 실패의 기준선 확인, 필요하면 frontend.md의 테스트 표에 `role-review-polling.spec.ts` 추가(이번 범위에서는 rules 문서 미수정).

## 후속 수정(리뷰 반영)

코드 리뷰 지적 2건을 직접 재확인했고 둘 다 사실이어서 수정했다.

- [P2] 응답이 끝나지 않는 GET이 폴링을 멈춤: 사실. 다음 조회는 현재 요청의 `finally`에서만 예약되고 요청 제한 시간이 없어, 응답이 오지 않으면 영원히 "검토 중"으로 남을 수 있었다.
  - `RoleReview.tsx`: 폴링 조회마다 요청용 `AbortController`와 `POLL_TIMEOUT_MS = 10000` 타이머를 둔다. 제한 시간이 지나면 요청만 abort하고 실패로 처리해 기존 백오프(1.6→…→12.8초)로 재예약하며 "검토 상태 확인이 지연되고 있어요." 안내를 띄운다. 화면 이탈·대상 변경으로 바깥 controller가 abort되면 요청도 중단하고 재예약하지 않는다. 요청 종료 시 타이머·리스너를 정리한다.
  - 제한 시간 근거: 상태 조회는 짧은 GET이라 정상 응답은 이보다 훨씬 빠르다. 최대 백오프(12.8초)와 비슷한 규모로 잡아 멈춘 요청 하나가 화면을 오래 붙잡지 않게 했다. 10초는 임의 선택이며 조정 가능.
- [P3] 테스트 간헐 실패 가능성: 사실. `inflight`가 `route.fulfill()` 전에 0이 되어, 브라우저가 응답을 처리해 다음 타이머를 예약하기 전에 가상 시계를 진행할 수 있었다.
  - `role-review-polling.spec.ts`: 화면 쪽 init script로 `/reviews` 조회의 시작 시각(가상 시계)과 종료 횟수(`fetch` 거부·`Response.json` 완료)를 기록한다. 시계를 진행하기 전에 직전 조회의 종료와 응답 처리를 기다리고(`idle`), 다음 요청이 도착할 때까지 100ms씩 진행하며(`advanceToRequest`) 요청 시작 시각 간격이 기대 지연 이상·기대+1초 미만인지 단언한다. 고정 `expect.poll(inflight)` 의존을 제거했다.
  - 추가 테스트: 연속 실패 간격 12.8초 상한, 응답이 끝나지 않는 GET이 10초 뒤 abort되고 3.2초 백오프 뒤 재조회되어 completed 후 멈춤. 기존 느린 GET 테스트는 제한 시간 안(8초)에 응답하도록 바꿨고, 언마운트 테스트에 화면 이탈 뒤 늦게 도착한 응답이 새 요청을 만들지 않는 단언을 추가했다.

검증(실행, 작업 디렉토리 `PRJ/frontend/`, 격리 vite dev 서버 `127.0.0.1:5177`, 모든 API는 route mock, 실제 DB·서비스 미사용, Playwright `--output`은 시스템 임시 폴더):

- `npx tsc -b` 통과, `npm run build` 통과
- `tests/role-review-polling.spec.ts --workers=1` 연속 6회 모두 5 passed(간헐 실패 없음)
- 제한 시간을 사실상 무한(`1e9`)으로 바꿔 실행 → 새 "응답이 끝나지 않는 조회" 테스트만 실패(나머지 통과). 테스트가 제한 시간 동작을 실제로 검증함을 확인하고 원복했다.
- 수정 전 `RoleReview.tsx`(HEAD 대비 제한 시간 없는 상태)와 동일한 효과를 위 변이로 대체했다. HEAD 원본(백오프 자체가 없음)과의 비교는 이번에 다시 실행하지 않았다.

미실행·한계:

- `sh scripts/e2e.sh`(Docker 격리 E2E), 다른 spec(`app-journey-regressions` 등) — 미실행(다른 작업자 변경 중)
- 실제 대상(확정본 version·수정안 proposal) 전환 중 늦은 응답 차단 — UI에서 전환 경로를 만들기 어려워 언마운트(화면 이탈) 기준으로만 검증
- 실제 서비스·live 검사 — 미실행
- 개발 서버(StrictMode)에서 최초 조회가 effect 중복 실행으로 두 번 시작되어 테스트는 마지막 두 시작 시각만 비교한다.

## 후속 수정(2차 리뷰 반영)

2차 코드 리뷰 지적 2건을 직접 재확인했고 둘 다 사실이어서 수정했다.

- [P2] 제한 시간이 후속 폴링에만 적용됨: 사실. 최초 GET은 제한이 없어 무응답이면 안내·재조회가 없었고, `api()`는 `accessGuard`(`ensureSession`의 토큰 갱신) 대기에 signal을 쓰지 않아 폴링 제한(요청 signal abort)도 인증 갱신 대기는 끊지 못했다.
  - `RoleReview.tsx`: `getReport()` 헬퍼를 추가해 최초 조회·폴링 모두 `Promise.race`로 요청 전체(인증 대기 포함)를 `POLL_TIMEOUT_MS`(10초)로 제한한다. 시간 초과 시 요청을 abort하고 `PollTimeout`으로 거절한다. 바깥 controller(화면 이탈·대상 변경) abort는 요청도 중단하고 재예약하지 않는 기존 동작을 유지한다.
  - 폴링: 시간 초과는 기존 실패 백오프로 처리. 최초 조회: 시간 초과 시 "검토 상태 확인이 지연되고 있어요." 안내 후 같은 백오프(1.6→…→12.8초)로 재조회하며 조회 중 상태를 유지한다. 시간 초과 외 오류는 기존대로 안내 후 종료한다. 재조회 성공 시 안내를 지운다.
  - `api.ts`는 수정하지 않았다. 갱신 무응답을 abort해도 `server.ts`의 공용 `refreshing` promise는 건드리지 않으며(갱신 fetch는 별도 호출로 signal 없음), 늦게 끝난 갱신 뒤 남은 호출은 이미 abort된 signal로 fetch가 즉시 거절되어 네트워크 요청이 새지 않는다. 한계: 갱신 자체가 영구 무응답이면 `refreshing`이 풀리지 않아 재조회도 계속 시간 초과된다(공용 인증 영역이라 이번 범위 밖).
- [P2] 테스트가 직전 요청 종료를 보장하지 않음: 사실. 종료를 단순 집계(`settled`)해 StrictMode에서 취소된 최초 fetch가 집계에 섞일 수 있었다.
  - `role-review-polling.spec.ts`: 화면 쪽에서 요청마다 id를 붙여 시작 시각과 종료(거절 또는 본문 처리 완료)를 같은 id로 기록하고, `idle()`은 시작된 모든 요청(취소된 것 포함)이 종료될 때까지 기다린다. 완료 중지 테스트는 진행 표시(`.spin`)가 사라진 뒤에 시계를 진행한다. 기존 MessageChannel 3회는 1회 보조로 줄였다.
  - 추가 테스트: 최초 조회 무응답(10초 후 안내·1.6초 백오프 후 재조회·완료 후 멈춤), 인증 갱신 무응답(10초 후 안내, 갱신 해제 후 재조회 성공). 갱신 시나리오용으로 mock 로그인·갱신 응답의 `expires_in`을 조정(30초)하고 `/api/auth/refresh`를 보류하는 옵션을 추가했다.
  - 최초 조회 재조회 간격 단언은 시작 시각 반올림 오차(1ms)로 11600 대신 11500 이상으로 했다.

검증(실행, `PRJ/frontend/`, 격리 vite `127.0.0.1:5177`, 전부 route mock, 실제 DB·서비스 미사용, Playwright `--output`은 시스템 임시 폴더):

- `npx tsc -b`, `npm run build` 통과
- `tests/role-review-polling.spec.ts --workers=1 --retries=0` 연속 8회 모두 7 passed (같은 방식 앞선 8회 중 2회는 위 1ms 오차로 실패해 기준을 고친 뒤 새로 8회)
- `POLL_TIMEOUT_MS`를 `1e9`로 바꿔 실행 → 최초 무응답·인증 갱신 무응답·폴링 무응답 3건 실패(나머지 통과). 확인 후 10000으로 복원.

미실행·한계: `sh scripts/e2e.sh`, 다른 spec, 실서비스·live 검사. 갱신 영구 무응답 시 복구는 위 한계 참조.

## 후속 수정(3차 리뷰 반영)

3차 코드 리뷰 지적 3건을 직접 재확인했고 모두 사실이어서 수정했다.

- [P2] 인증 갱신 대기가 취소되지 않음: 사실. `RoleReview`의 `Promise.race`는 화면 쪽 대기만 끊고, `api()` 안의 `accessGuard`(→`ensureSession`의 공용 `refreshing`) 대기는 signal을 보지 않아 재조회마다 대기가 쌓이고 화면 이탈 뒤 갱신이 끝나면 이탈한 조회가 fetch 호출까지 이어졌다.
  - `api.ts`: `waitGuard()`를 추가해 signal이 있는 호출만 가드 대기를 abort와 경쟁시킨다(abort 시 `signal.reason`=AbortError로 거절, 이미 abort됐으면 가드를 호출하지 않고 즉시 거절, 대기가 끝나면 abort 리스너 제거). 공용 `refreshing` promise와 `server.ts`·`useAuth.ts`는 수정하지 않았다(`server.ts` 변경 불필요).
  - `RoleReview.tsx`: 주석만 갱신(시간 초과 abort가 갱신 대기도 끝낸다).
  - 공용 흐름 영향 분석: signal이 없으면 `waitGuard`는 `accessGuard?.(path, method)`를 그대로 반환하므로 기존 `await accessGuard?.(...)`와 동일(성공·갱신 실패 처리·가드 null 모두). `download()`는 변경 없음. signal을 넘기는 기존 호출자(`App.tsx` health·프로젝트 상세, `useSharedResource`, `RoleReview`)는 abort된 뒤 가드 대기에서 더 빨리 AbortError로 끝난다. 이전에는 대기가 끝난 뒤 fetch가 같은 AbortError로 거절됐다. 단 abort 상태에서 갱신이 401 등으로 실패하면 이전엔 그 오류가, 이제는 AbortError가 전달된다(abort된 호출의 결과는 어차피 무시됨). 갱신 fetch 자체와 다른 호출자의 `refreshing` 대기는 영향 없음.
- [P3] 본문 중단 시 `idle()`이 끝나지 않음: 사실. `json()` 래퍼가 성공 경로에서만 종료를 기록했다. `finally`로 성공·거절 모두 종료로 기록하게 고쳤고, 화면 쪽 init script에 "헤더 200 후 본문이 멈추고 abort 시 본문 읽기가 거절되는" 응답을 만드는 `stall` 옵션과 테스트 "응답 헤더만 받고 본문이 멈춘 조회…"를 추가했다(10초 후 안내, 3.2초 백오프 뒤 재조회).
- [P3] 최초 재조회 테스트 시간 경계 느슨: 사실. 시계를 멈춘 채(`freeze`) 화면에 진입하고 9999ms에는 abort 없음, 10000ms에 abort, 11600ms 직전(1599ms 뒤)에는 재조회 없음, 11600ms에 재조회로 바꾸고 시작 시각 간격을 정확히 `11600`으로 단언한다(100ms 완화 제거). 새 본문 중단 테스트는 폴링 타이머 위치 편차로 불안정해(8회 중 4회 실패) 조회 시작 시각 기준으로 제한 시간에 맞추도록 고쳤다.
- 추가 테스트: "인증 갱신 대기 중 화면을 떠나면 갱신이 끝나도 그 조회는 요청을 보내지 않는다" — 갱신 보류 중 이탈 후 갱신을 풀어도 화면 쪽 `/reviews` fetch 호출 수가 늘지 않음을 확인.

검증(실행, `PRJ/frontend/`, 격리 vite `127.0.0.1:5177`, 전부 route mock, 실제 DB·서비스 미사용, Playwright `--output`은 시스템 임시 폴더, 작업 후 vite 종료):

- `npx tsc -b`, `npm run build` 통과
- `tests/role-review-polling.spec.ts --workers=1 --retries=0` 연속 8회 모두 9 passed (본문 중단 테스트 보정 후 기준), 이후 최종 1회 추가 통과
- 변이 확인: `api.ts`를 가드 signal 무시로 되돌리면 새 "화면 이탈" 테스트만 실패, `json()` 래퍼를 `finally`에서 `then`으로 되돌리면 "본문이 멈춘" 테스트만 실패(`idle` 시간 초과). 확인 후 모두 복원.

미실행·한계: `sh scripts/e2e.sh`, 다른 spec(다른 작업자 변경 중), 실서비스·live 검사. 갱신 자체가 영구 무응답이면 공용 `refreshing`이 풀리지 않아 재조회는 계속 시간 초과된다(공용 인증 영역이라 범위 밖). 본문 중단은 실제 네트워크 정지가 아닌 페이지 쪽 가짜 `Response`(ReadableStream)로 재현했다.
