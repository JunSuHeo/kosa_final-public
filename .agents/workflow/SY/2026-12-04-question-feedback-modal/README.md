# 초안 생성 후 질문 평가 팝업

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI 에이전트·담당 범위: Codex, 평가 팝업·관련 회귀 테스트·문서
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 첫 초안의 질문 적절성 평가를 화면 내 설문에서 중앙 팝업으로 이동한다.
- 완료 조건: 기존 평가 대상·저장 계약 유지, 닫기/ESC/건너뛰기, 포커스와 모바일 배치 검증, 빌드와 격리 mock E2E 결과 기록
- 변경 범위: 프런트엔드 설문·스타일·테스트·사용 안내. 기존 미커밋 변경을 보존하며 API·DB·실행 중인 서비스는 변경하지 않는다.

## 읽은 근거

- 루트 AGENTS.md, .agent-local.md, PRJ/AGENTS.md
- PRJ/rules/project.md, frontend.md, infra.md, PRJ/README.md, PRJ/docs/spec/README.md
- QuestionFeedback.tsx, App.tsx의 평가 대상 조건, AdminNavigation.tsx, journey.css
- frontend/tests/business-journey.spec.ts, business-helpers.ts, scripts/e2e.sh

## 계획

1. 기존 평가 폼을 네이티브 dialog로 이동하고 화면 크기·포커스·닫기 동작을 구현한다.
2. 기존 평가 테스트와 공통 생성 도우미를 조정하고 팝업 회귀 사례를 추가한다.
3. 프런트엔드 빌드와 격리 mock E2E를 실행하고 안내·검증 결과를 정리한다.

## 판단·진행 요약

- 확인한 사실: App.tsx가 현재 탭에서 요청한 첫 생성 job과 서버 평가 대상을 대조하며 한 번만 설문을 연다. 기존 설문은 문서 위에서 최대 42vh를 차지한다.
- 선택과 이유: 네이티브 dialog와 body portal로 배경 조작을 막고, 모바일 부모 영역의 숨김 여부와 무관하게 표시한다. 별도 모달 라이브러리는 추가하지 않는다.
- 닫기 정책: 닫기·ESC·건너뛰기는 제출 없이 종료한다. 배경 클릭은 유지한다. 저장 중에는 닫기를 막으며 실패 시 입력을 유지한다.
- 실행 환경: 기본 권한에서는 Docker 소켓 접근이 거부되었다. 격리 테스트 접근 가능 여부를 별도 확인한다.
- 검증 준비: Docker 추가 권한 조회는 성공했다. 첫 격리 E2E는 Chromium의 libnspr4.so 누락으로 16건 모두 브라우저 시작 전에 실패했다. 기존 `/tmp/kosa-browser-libs/extracted/usr/lib/x86_64-linux-gnu`를 테스트 프로세스의 LD_LIBRARY_PATH로 지정해 해결한다. 시스템 패키지·서비스 설정은 변경하지 않는다.
- 초기 구현 회귀: 11건 통과, 5건 실패. 네이티브 dialog의 첫 항목에서 Shift+Tab을 누르면 브라우저 영역으로 포커스가 빠지는 동작을 확인해 경계 Tab 순환을 추가했다. 나머지 두 실패는 새 테스트에서 확인 화면을 대화 화면으로 바꾸지 않은 것이 원인이어서 실제 UI 전환을 추가했다.
- 화면 확인: 1440px·390px/높이 420px 캡처에서 배경 dim, 중앙 배치, 가장자리 여백, 헤더·제출 버튼 고정과 본문 스크롤을 확인했다. 최종 제품 코드의 전체 격리 E2E와 보완한 테스트의 재검증을 완료했다.
- 최종 코드 전체 검증 중 새 테스트의 화면 상태 가정 두 건을 추가 보완했다. 재진입은 초안 내용 확인 화면일 수 있으므로 문서 표시로 로드를 확인하고, 업무 대화가 이미 열린 경우 rail 버튼을 다시 눌러 패널을 접지 않게 했다. 제품 코드는 바꾸지 않았다. 보완한 건너뛰기·생성 상태/기존 포커스 두 사례는 별도 격리 프로젝트에서 모두 통과했다.
- 화면 증거: 최종 코드의 짧은 데스크톱·모바일 화면 캡처를 `output/playwright/question-feedback/`에 보관했다. 테스트에서 팝업 종료 전후 배경 영역의 크기가 같음을 확인했다.

## 변경 파일

- PRJ/frontend/src/QuestionFeedback.tsx: body portal의 네이티브 dialog, 닫기·ESC·포커스·저장 중 잠금
- PRJ/frontend/src/journey.css: 팝업 폭·높이·배경 dim·본문 스크롤·모바일 표시
- PRJ/frontend/tests/business-journey.spec.ts: 기존 평가 회귀와 닫기·포커스·저장 중 잠금·표시 시점·반응형 검증
- PRJ/frontend/tests/business-helpers.ts, users.spec.ts: 일반 생성 흐름에서 평가 명시적 건너뛰기
- PRJ/README.md, PRJ/rules/frontend.md: 팝업 사용법·구현·검증 안내
- .agents/workflow/SY/README.md 및 이 기록: 작업 연결·판단·검증 결과

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | Docker 서버 조회 | 실행 불가 | 기본 권한의 소켓 접근 거부, 서비스 변경 없음 |
| PRJ/frontend | npm run build | 통과 | TypeScript·Vite 빌드, exit 0 |
| PRJ | sh scripts/e2e.sh tests/business-journey.spec.ts | 실행 실패 | 16건 모두 브라우저 라이브러리 누락으로 시작 전 실패, exit 1. 테스트 Compose 컨테이너·볼륨 정리 완료 |
| PRJ | LD_LIBRARY_PATH 지정 후 sh scripts/e2e.sh tests/business-journey.spec.ts | 11 통과 / 5 실패 | 초기 구현. Shift+Tab과 새 테스트의 화면 전환을 수정함. Compose 정리 완료, exit 1 |
| PRJ/frontend | npm run build (포커스·모바일 최종 보완 후) | 통과 | TypeScript·Vite 빌드, exit 0 |
| 저장소 루트 | git diff --check | 통과 | 기존 변경 포함 공백 오류 없음 |
| PRJ | LD_LIBRARY_PATH 지정 후 sh scripts/e2e.sh tests/business-journey.spec.ts --grep '팝업을 건너뛰기\|생성 중·실패' | 통과 | 보완한 테스트 2 passed, 35.1초, exit 0. 별도 DB/Auth·mock AI, 상태 표시 일부는 page.route로 제어. 테스트 Compose 정리 완료 |
| PRJ | LD_LIBRARY_PATH 지정 후 sh scripts/e2e.sh | 129 통과 / 2 실패 | 131건, 13.9분, exit 1. 실패 두 건은 새 테스트의 화면 전환 가정이며 실행 중 테스트만 보완했다. 위 별도 재검증에서 둘 다 통과함. 전체 실행 후 제품 코드는 변경하지 않았고 테스트 Compose 컨테이너·볼륨·이미지 정리 완료 |

## 결과·인계

- 완료 내용: 첫 초안 평가를 문서 공간을 차지하지 않는 팝업으로 이동했다. 기존 평가 대상·질문별 항목·API를 유지하며 닫기/ESC/건너뛰기, 배경 클릭 유지, 키보드 순환과 포커스 복원, 저장 중 잠금, 오류 후 입력 보존을 확인했다. 빌드 통과, 전체 129건 통과 및 보완한 2건의 별도 재검증 통과로 131개 시나리오를 확인했다. 전체 131건이 한 번의 실행에서 모두 통과했다고 기록하지 않는다.
- 미확인·남은 작업: 구현 범위 내 남은 작업 없음. 실행 중인 서비스 재시작·배포는 하지 않았다. 실제 모델 호출과 외부 Supabase 인증은 이번 UI 작업의 검증 대상이 아니다.
- 단계별 인계: 조사 — 기존 평가 대상과 탭별 일회 표시 조건 확인. 구현 — 독립 팝업과 반응형·포커스·닫기 처리. 검증 — 브라우저 환경 누락, Shift+Tab, 테스트 화면 전환 가정을 보완하고 최종 제품 코드의 전체/관련 재검증 완료.
- 다른 에이전트 기록·정제한 로그 링크: 다른 에이전트 참여 없음. 테스트 로그는 `/tmp/question-feedback-full-e2e.log`, `/tmp/question-feedback-recheck-e2e.log`. 화면 증거는 [모바일](../../../../output/playwright/question-feedback/question-feedback-390.png), [데스크톱](../../../../output/playwright/question-feedback/question-feedback-1440.png).
