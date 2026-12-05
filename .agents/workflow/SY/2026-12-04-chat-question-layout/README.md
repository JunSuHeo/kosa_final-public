# 대화 영역 간소화와 질문 제목·설명 분리

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI: Codex 단독, 질문 데이터·표시·검증
- 공동 작업: 해당 없음
- 목표: 승인된 네 가지 UI 변경과 질문 description 호환 구현.
- 완료 조건: 제목·설명 분리, 기존 질문 원문 보존, 입력창 두 줄, 중복 요약 제거, 안내 이동, 격리 검증 통과.
- 범위: 대화 UI·질문 스키마·생성 지침·대화 기록·문서·관련 테스트. 기존 미커밋 변경 보존. DB migration·서비스 설정 변경 없음.

## 근거·계획

- 루트/PRJ AGENTS.md, .agent-local.md, workflow README, PRJ/rules/project.md·frontend.md·backend.md·infra.md, PRJ/README.md 확인.
- Chat.tsx는 title 전체를 h3로 표시한다. planning_pipeline.wait는 conflict title과 reason을 합쳐 저장한다.
- 선택: description을 선택적 nullable 문자열로 추가하고 신규 정책 질문은 reason을 별도로 전달한다. 기존 질문은 파싱·재작성 없이 보통 굵기 표시.
- 계획: 질문 생성·표시·스타일 수정, 계약/안내 갱신, 신·구 호환 및 회귀 검증, 결과 기록.

## 변경·검증

- Chat.tsx/types.ts: 중복 정리 제거, 두 줄 입력창, 모델 옆 안내 이동, 질문 description 표시와 기록 중복 제거 반영. 기존 질문은 일반 굵기 원문 표시.
- hplan.css/styles.css: 두 줄 높이와 모바일 줄바꿈, 제목/설명 계층, 제거한 UI의 전용 스타일 정리. 선택지 스타일은 유지.
- schema.py/generation.py/planning_pipeline.py/worker.py/question_feedback.py: 선택적 nullable description, 생성 지침, 정책 title/reason 분리, 대화·질문 평가 기록에 설명 보존.
- requirement_evaluation.md/business.v3.md 및 README·rules/frontend.md·rules/backend.md·docs/spec/README.md: 질문 계약과 표시 안내 갱신. 기존 미커밋 문서·계약 JSON 변경은 보존.
- 관련 신·구 질문 호환/정책 질문/설명 기록 테스트와 데스크톱·모바일 UI 회귀 추가.
- 실제 AI 호출 및 운영 DB 쓰기 없음. 실행 중 사용자 서비스 재시작 없음.

### 실행 근거

| 위치 | 명령·방법 | 결과·한계 |
| --- | --- | --- |
| PRJ/frontend | npm ci && npm run build, 최종 npm run build | 통과. 일반 sandbox의 esbuild 실행 제한은 권한 확장 후 해결. |
| PRJ/backend | UV_CACHE_DIR=/tmp/kosa-chat-uv-cache APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py | 4개 생성 계약·4개 예시 통과. 기본 uv cache 쓰기 제한을 /tmp cache로 해결. 생성 계약 JSON의 추가 갱신은 필요하지 않음. |
| 저장소 루트 | make test | 별도 일회성 Compose/DB. 421 passed, 1 skipped, 3 failed. 실패는 변경하지 않은 test_route_limits.py의 fastapi-mounts/functions/lookups subprocess 10초 제한 초과. |
| PRJ | 별도 kosa-chat-description-check 프로젝트의 test 서비스에서 pytest -q tests/test_question_feedback.py tests/test_business_planning.py tests/test_planning_pipeline.py | 29 passed. 질문 description과 대화·평가 기록 및 답변 재개 검사 통과. |
| PRJ | 별도 kosa-chat-route-limit-check 프로젝트의 test 서비스에서 pytest -q tests/test_route_limits.py | 4 passed, 3 failed. 같은 3건이 단독 재실행에서도 시간 초과. route_verification 및 test_route_limits.py의 Git diff 없음 확인. 범위 밖 코드는 변경하지 않음. |
| PRJ | scripts/e2e.sh의 격리 브라우저 검사 | 최초 Chromium 라이브러리 누락 실패. 기존 /tmp/kosa-browser-libs/extracted/usr/lib/x86_64-linux-gnu를 LD_LIBRARY_PATH로 지정하여 재실행. 모의 API·전용 Auth/DB 사용. |
| 저장소 루트 | git diff --check | 통과. |

- 새 UI 테스트의 초기 화면 대기 조건과 live health fixture의 필수 model 누락은 테스트를 수정해 재실행했다. 제품 코드를 이에 맞춰 변경하지 않았다.
- 브라우저 최종 결과: 기존 대화·질문 평가 회귀 49건 통과. 새 테스트 초기 fixture 오류가 있던 실행은 50 passed/4 failed이며, fixture 수정 후 신규 UI 5건 별도 재실행이 모두 통과했다. 고유 시나리오 54건의 최종 통과를 확인했다.
- 신규 UI 5건: discuss/generate 각각 1440px·390px에서 제목/설명 굵기·문단, 중복 기록 제거, 입력창 실제 높이·최소 높이 두 줄, 안내 위치·전송 버튼 겹침 없음, 기존 답변 제출 형식 확인. 기존 질문 원문·일반 굵기 및 데모 안내도 확인.
- 데스크톱 정책 질문과 모바일 대화 질문의 캡처를 직접 확인했다. 캡처는 저장소 루트 output/playwright/chat-question-layout/ 아래 합성 fixture만 포함한다.
- 원시 실행 출력은 /tmp/kosa-chat-*.log에 보관하며 이 기록에는 정제한 결과만 남긴다.

## 인계

- 완료: 승인된 네 가지 표시 변경과 신규/기존 질문 호환, 설명 기록 보존, 문서·관련 검증 완료.
- 남은 사항: 변경하지 않은 라우트 분석의 10초 시간제한 실패 3건은 별도 후속 점검 대상이다. 전체 백엔드 검사를 통과했다고 보고하지 않는다.
- 실행 중 사용자 서비스에는 재배포하지 않았다. UI의 live 표시는 mock health 응답으로 검사했으며 실제 모델 생성 품질·외부 인증은 미검증이다.

## 로컬 서버 반영 요청

- 상태: 완료.
- 사용자 추가 요청: 구현을 기존 로컬 서버에 반영하고 접속 링크 제공.
- 계획·완료 조건: 기존 환경으로 make up 실행 후 웹·API health 및 worker 실행 확인. 모델·환경 파일·DB 스키마는 변경하지 않는다.
- 실행: 저장소 루트 make up 종료 코드 0. 임베딩 준비·빌드 통과, API·worker·web 재생성 후 준비 확인.
- 검증: make ps에서 API healthy 및 web·worker 실행. 웹 루트·API docs HTTP 200, 웹 /health status=ok/database=ready. 배포된 JS에서 question-description/question-legacy-title과 중복 요약 제거 확인. 검증 명령 종료 코드 0.
- 기존 auth_mode=supabase, ai_mode=live, provider=openai, model=gpt-6-luna 유지. 환경 파일·DB schema 변경 및 실제 모델 호출 없음.
- 접속: http://localhost:5178/ 및 http://localhost:8014/docs.
