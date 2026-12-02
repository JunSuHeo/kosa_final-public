# 임시 저장 실패 표시와 요청 ID 유지

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 완료 (문서 갱신은 별도 작업으로 이관)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·테스트·기록). RoleReview.tsx, ApiSpecView.tsx, PRJ/rules 문서는 다른 작업 범위라 수정하지 않음
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: sessionStorage 쓰기 실패를 사용자에게 알리고, 실패해도 같은 화면의 재제출이 같은 요청 ID를 쓰게 한다.
- 완료 조건:
  - 쓰기 함수가 성공 여부를 반환하고 읽기 실패 시 초기값 반환은 유지
  - 첫 설명·대화·질문·직접 편집에서 실패 시 경고, 성공일 때만 "이 탭에서 임시 저장됩니다" 표시
  - 저장 실패 후 응답 유실 재제출이 같은 ID·payload 사용
  - 기존 복원 규칙(기준 버전·proposal ID 일치 시 복원) 불변
- 변경 범위: PRJ/frontend/src/{drafts.ts, BusinessHome.tsx, Chat.tsx, App.tsx}, tests/app-journey-regressions.spec.ts. 서버 초안 API 없음.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·frontend.md(현업 기획 흐름과 임시 입력), PRJ/README.md
- 소스: drafts.ts, BusinessHome.tsx, Chat.tsx, App.tsx. 테스트: app-drafts.spec.ts, app-journey-regressions.spec.ts

## 계획

1. drafts.ts: 쓰기 성공 여부 반환, 실패 값은 모듈 메모리에 보관 → tsc/테스트
2. useTabDraft에 저장 실패 상태(4번째 반환값) 추가 → 화면별 경고
3. 실패 주입 Playwright 테스트 추가 → 기존 테스트와 함께 실행

## 판단·진행 요약

- 확인한 사실: writeTabDraft가 실패를 삼키고, 첫 설명 문구는 무조건 표시됐다. 요청 ID(create/send/writeDraft/retryJob)는 readTabDraft로 이전 operation을 찾으므로 저장 실패 시 매번 새 UUID가 만들어졌다.
- 선택과 이유: 쓰기 실패한 키만 모듈 메모리 Map에 보관하고 readTabDraft가 이를 먼저 읽는다. 호출부(App 요청 ID 로직)를 바꾸지 않고 같은 페이지 세션에서 같은 ID가 재사용된다. 쓰기 성공·remove·clearTabDrafts(로그아웃)에서 메모리 항목을 지운다.
- 초기 상태는 setItem/removeItem 프로브로 저장 가능 여부를 판단해, 아직 쓰지 않은 입력 화면에서도 불가 환경이면 성공 문구를 보이지 않게 했다.
- 한계(의도): 메모리 보관은 새로고침·탭 닫기 후 복원을 보장하지 않는다. 경고 문구도 복원을 약속하지 않는다. 쓰기가 실패한 편집·입력 초안은 같은 페이지 세션 안에서 readTabDraft로 다시 읽힐 수 있다(예: 프로젝트 재진입).
- 직접 편집 경고는 헤더 상태 문구에 표시한다(editSaveFailed ref, 편집 state 갱신 시 같이 재렌더).

## 변경 파일

- PRJ/frontend/src/drafts.ts: DRAFT_SAVE_FAILED 상수, tabStorageAvailable, 메모리 대체, writeTabDraft가 boolean 반환, useTabDraft 4번째 반환값(saveFailed)
- PRJ/frontend/src/BusinessHome.tsx: 첫 설명 화면에서 실패 시 경고(role=alert), 성공일 때만 기존 문구
- PRJ/frontend/src/Chat.tsx: 질문 카드·대화 질문 카드·대화 입력의 실패 경고, onUnsentChange에 실패 여부 전달
- PRJ/frontend/src/App.tsx: 직접 편집 쓰기 결과 기록, 헤더 상태 문구에 실패 표시(미전송 입력 포함), onUnsentChange useCallback
- PRJ/frontend/tests/app-journey-regressions.spec.ts: 실패 주입 테스트 3건 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend | `npx tsc -b`, `npm run build` | 통과 | 오류 없음, 번들 생성 |
| PRJ/frontend | `E2E_BASE_URL=http://127.0.0.1:5175 npx playwright test tests/app-journey-regressions.spec.ts tests/app-drafts.spec.ts --trace=off` (vite dev 5175, API는 route mock) | 23건 통과 (신규 3, 기존 20) | DB·서비스 미연결. 기존 복원·기준 버전 충돌(app-drafts)·응답 유실·전송 중 이동 시나리오 포함. 계정 전환 전용 테스트는 이 두 파일에 없어 추가 확인하지 못함 |
| PRJ/ | `sh scripts/e2e.sh` | 미실행 | Docker 격리 전체 E2E. 이번 변경은 mock 기반 spec으로만 확인 |

처음 기본 옵션(trace 켬) 실행에서 test-results 트레이스 파일 ENOENT로 5건이 실패했으나, 서버 기동 직후 중복 산출물 경로 문제였고 `--trace=off --output=<임시>`로 재실행해 전부 통과했다.

## 결과·인계

- 완료 내용: 위 변경 및 테스트. 커밋·push 없음.
- 미확인·남은 작업: e2e.sh 전체, 계정 전환 시 입력 비상속 전용 테스트 재확인, 직접 편집 경고의 모바일 폭 표시 확인.
- 문서 갱신 필요: PRJ/rules/frontend.md "현업 기획 흐름과 임시 입력" 둘째 문단 끝에 추가 제안 — "sessionStorage 쓰기가 실패하면 입력 화면에 '임시 저장 실패, 현재 화면에만 남습니다'를 표시하고 성공일 때만 '이 탭에서 임시 저장됩니다'를 표시한다. 실패한 값은 현재 페이지 메모리에만 남으며 새로고침 후 복원은 보장하지 않는다." 멱등 ID 문단에는 "저장 실패 시에도 같은 페이지 세션에서는 메모리의 같은 ID를 재사용한다." 추가. 테스트 표의 app-journey-regressions.spec.ts 행 반영도 필요(표에는 현재 없음).

## 후속 수정(리뷰 반영)

리뷰 4건을 코드로 재확인했고 모두 사실이라 수정했다.

- 변경
  - drafts.ts: `tabDraftSaveFailed(key)`(메모리 보관 값 존재 또는 저장 불가)를 추가. useTabDraft의 초기 실패 상태와 키 변경·clear 후 실패 상태가 이 함수를 쓴다. 키가 바뀌면 이전 키의 실패 상태를 물려받지 않는다. 키는 계정·프로젝트별 그대로다.
  - App.tsx: 직접 편집 복원 시 `editSaveFailed`를 메모리 보관 여부로 설정, 프로젝트 전환·편집 버리기에서 초기화. 편집 중 실패 시 `draft-conflict` 배너(role=alert)를 헤더 밖에 표시해 650px 이하에서도 보인다(헤더 문구는 유지, role 없음).
  - Chat.tsx: 질문 카드가 `onDraftChange(key, pending, failed)`로 실패 여부를 함께 보고. unsentSaveFailed는 대화 입력과 현재 질문 답변을 같이 집계. 질문 카드의 role=alert를 제거하고 작성창의 alert 하나만 둔다(단계형 Questions 카드는 composer 집계 대상이 아니라 기존 alert 유지).
  - tests/app-journey-regressions.spec.ts: 신규 5건(대화 입력 재진입 복원+경고, 직접 편집 재진입 복원+경고+다른 프로젝트 비유출, 기준 버전 변경 시 미적용·경고 없음, 390px 가시성, 로그아웃 후 다른 계정 비유출) + 기존 질문 실패 테스트의 alert 단언 1건 수정(alert 1개).
- 검증(실제 실행, DB·서비스 미연결, vite 5176, `--output`은 /tmp 임시 폴더)
  - `npx tsc -b`, `npm run build` 통과
  - `tests/app-journey-regressions.spec.ts` + `tests/app-drafts.spec.ts` `--workers=1`: 28건 통과
- 미실행·한계: `sh scripts/e2e.sh` 미실행. 로그아웃은 `window.location.replace`로 전체 재로드하므로 모듈 메모리는 재로드가 비우고 `clearTabDrafts()`는 sessionStorage를 비운다. 계정 전환 테스트는 이를 end-to-end로만 확인(메모리 Map 단독 격리는 키에 계정 ID가 들어가는 구조로 보장). 수정 전 코드에서 신규 테스트가 실패하는지는 확인하지 않음.

## 후속 수정(2차 리뷰 반영)

2차 리뷰 4건을 코드로 재확인했고 모두 사실이라 수정했다.

- 변경
  - [P3] Chat.tsx: 단계형 질문(Questions) 카드의 role=alert를 제거하고 저장 실패 여부를 `onSaveFailed`로 Chat에 알린다. 작성창의 alert 하나가 대화 입력·질문 실패를 함께 표시한다. 카드 안 문구(역할 없음)는 유지. BusinessHome의 첫 설명 alert는 프로젝트 목록 쪽 화면이라 Chat과 동시에 표시되지 않는다.
  - [P3] drafts.ts: `tabDraftSaveFailed`가 "메모리에 보관된 실패 값이 있으면 실패, sessionStorage에 실제 값이 있으면 성공, 값이 없을 때만 쓰기 점검 결과"로 판단한다. 정상 저장된 초안 복원 시 점검 키 쓰기가 실패해도 경고하지 않고, 이후 실제 쓰기가 실패하면 useTabDraft/편집 쓰기 결과로 경고한다.
  - [P2] Chat.tsx: 작성창 전송이 성공하면 그 시점에 화면에 있던 질문(현재 작업 ID 기준)의 답변 키를 removeTabDraft로 지운다. 전송 실패·재진입 등 같은 작업으로 돌아오는 경우는 복원이 유지된다. 키는 계정:프로젝트 범위·작업 ID·질문 키 그대로.
  - [P2] tests/app-journey-regressions.spec.ts: 프로젝트 이동 테스트는 대상 프로젝트 로드(직접 편집 버튼·대화 입력 표시) 후 단언. 로그아웃 테스트는 로그아웃 전에 성공 저장 키를 넣어 sessionStorage 정리를 검증. 신규 3건(alert 1개, 복원된 정상 저장 초안에 실패 문구 없음, 새 작업 후 대체 질문 키 정리·같은 작업 복원).
- 검증(실제 실행, DB·서비스 미연결, vite 5176 `--host 127.0.0.1`, Playwright `--output` 임시 폴더)
  - `npx tsc -b`, `npm run build` 통과
  - `tests/app-journey-regressions.spec.ts` + `tests/app-drafts.spec.ts` `--workers=1 --retries=0`: 31건 통과
  - 질문 키 정리 코드를 임시로 빼고 신규 정리 테스트를 돌리면 실패함을 확인(코드 복원 후 재통과). 다른 신규 테스트의 수정 전 실패 여부는 확인하지 않음.
- 미실행: `sh scripts/e2e.sh`
- 남은 한계
  - 로그아웃은 전체 재로드라 메모리 Map 삭제(clearTabDrafts)와 재로드에 의한 삭제를 페이지에서 구분할 수 없다. 메모리 정리는 sessionStorage 정리와 키 격리만 e2e로 확인.
  - 저장 불가 환경에서 비어 있는 질문 카드는 입력 전에도 경고 문구를 보인다(기존 동작 유지).
  - 새 작업으로 대체된 질문 키 정리는 작성창 전송 경로만 대상이다.
- 문서 갱신 제안(frontend.md, 이번 작업에서 수정 안 함): "임시 저장 실패 경고 alert는 작성창 하나로 합쳐 대화 입력·단계형 질문 답변 실패를 함께 표시한다." "복원한 초안이 sessionStorage에 실제로 저장돼 있으면 경고하지 않고, 이후 쓰기가 실패하거나 메모리에만 있는 값일 때 경고한다." "작성창 전송이 성공하면 대체된 질문의 메모리 답변을 정리한다."

## 후속 수정(3차 리뷰 반영)

3차 리뷰 3건을 코드로 재확인했다. P2·P3(로그아웃 테스트)는 사실이라 수정했고, 중복 alert는 이번 라운드에서 수정하지 않고 가능 여부만 확인했다.

- 변경
  - [P2] App.tsx `send`가 선택 인자 `onAccepted`를 받아 작업 생성 POST 수락 직후(후속 `refresh()` 전) 호출한다. Chat.tsx 작성창 전송은 화면에 있던 질문의 답변 키(계정:프로젝트·작업 ID·질문 키)를 이 콜백에서 removeTabDraft한다. 기존의 전송 후 정리 코드는 콜백으로 옮겼다. POST 실패 시 콜백이 호출되지 않아 같은 작업 복원은 유지된다. 키 구조·기준 버전 비교는 불변.
  - [P3] 로그아웃 테스트 추가: 로그아웃 API를 500으로 막아 재로드가 일어나지 않게 한 뒤 같은 페이지에서 로그인 상태로 돌아가 메모리에만 있던 입력이 비어 있는지 확인(`clearTabDrafts()`의 메모리 삭제만 검증). 테스트 전용 export·window 노출은 추가하지 않았다. 기존 로그아웃 테스트는 그대로 둠.
  - tests/app-journey-regressions.spec.ts: 신규 2건(POST 수락 후 상세 GET이 멈춰도 대체된 질문 키가 정리됨 / 로그아웃 API 실패 시 메모리 입력 삭제), mock에 `holdDetail` 추가.
- [P3] 중복 alert(보류, 수정 안 함): 동시 표시가 가능하다. 직접 편집 진입 시 Chat 패널은 열린 채 입력만 `disabled`이고 글자는 남으므로, 저장 실패한 대화 입력(Chat.tsx composer alert)과 직접 편집 저장 실패(App.tsx draft-conflict alert)가 같은 문구로 함께 뜬다(데스크톱 분할 화면). 가장 작은 수정안: App.tsx에서 `edit && editSaveFailed.current && !unsentSaveFailed`일 때만 편집 alert를 렌더.
- 검증(실제 실행, DB·서비스 미연결, vite 127.0.0.1:5176, `--output` 임시 폴더, 종료 후 프로세스 정리)
  - `npx tsc -b`, `npm run build` 통과
  - `tests/app-journey-regressions.spec.ts` + `tests/app-drafts.spec.ts` `--workers=1 --retries=0`: 33건 통과
  - 수정 전 실패 확인: `onAccepted` 호출을 빼면 신규 정리 테스트 실패, `clearTabDrafts()`를 주석 처리하면 신규 로그아웃 테스트 실패(각각 복원 후 통과).
- 미실행: `sh scripts/e2e.sh`.
- 남은 한계: 정리 대상은 작성창 전송 경로뿐(단계형 질문 카드 전송 경로는 별도). 신규 정리 테스트는 실제 sessionStorage 키 삭제로 확인하며, 저장 실패(메모리) 키 삭제는 기존 "새 작업 대체" 테스트가 확인한다. 로그아웃 API 실패 테스트는 API 오류 시 재로드를 건너뛰는 현재 동작에 의존한다.
- 문서 갱신 제안(frontend.md, 이번 작업에서 수정 안 함): "작성창 전송은 작업 생성 요청이 수락되면 후속 상세 조회 완료를 기다리지 않고 대체된 질문 초안을 정리한다."
