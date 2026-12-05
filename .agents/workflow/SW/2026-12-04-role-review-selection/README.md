# 전체·선택 역할 분석 버튼 분리

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex / 역할 실행 API·화면·회귀 검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: IT 상세 검토에서 전체 역할 분석과 선택한 역할 분석을 별도 버튼으로 제공한다.
- 완료 조건: 전체 버튼은 다섯 역할, 선택 버튼은 선택한 역할만 실행한다. 같은 대상에 미분석 역할을 추가하고 완료 결과·고정 프롬프트·근거를 보존한다. 중복 요청·진행 중 추가 실행·권한·재시도 경계를 검증한다.
- 변경 범위: PRJ/backend/app/main.py·role_reviews.py, frontend/src/RoleReview.tsx·필요한 스타일, 관련 테스트·계약·안내.

## 읽은 근거

- 루트 AGENTS.md, PRJ/AGENTS.md, rules/project.md, rules/frontend.md, rules/backend.md, rules/infra.md, README.md
- 기존 역할 검토 API·worker·화면·DB 제약·역할 검토와 polling 테스트·OpenAPI 계약
- supabase-postgres-best-practices, playwright 스킬
- 이전 작업: [프롬프트 분리](../2026-12-04-role-review-prompts/README.md)

## 계획

1. 선택한 역할만 저장하고, 같은 대상에 미분석 역할을 추가하는 API·상태 정책을 정한다.
2. 두 버튼과 미분석 상태, 서버 실행 범위·문서·회귀 테스트를 갱신한다.
3. 별도 Compose DB·브라우저 환경에서 관련 테스트·프런트 빌드를 확인한다.

## 판단·진행 요약

- 확인한 사실: 기존 review_agent 테이블은 역할별 행을 저장하며 상태는 queued/running/completed/failed다.
- 선택과 이유: 요청한 역할만 행을 생성해 기존 DB 상태·제약을 유지한다. 별도 미분석 상태나 DB migration은 필요 없다. 전체 실행은 아직 행이 없는 역할을 추가한다. 완료·실패 역할은 시작 API로 재실행하지 않으며 실패는 기존 retry API를 사용한다.
- 단계별 인계(구현): 선택적 ReviewInput.role, 요청한 역할만 생성하는 create_review, 같은 보고서의 미분석 역할 추가, 요청된 역할 수 기준의 completed 집계를 적용했다. 전체 요청의 기본 동작과 고정 snapshot·모델·프롬프트·추가 근거를 유지한다. PACK_MISMATCH 교체도 기존 역할 집합을 유지한다.
- 단계별 인계(화면): 전체·선택 버튼을 항상 표시하고 미분석·선택 역할 안내를 추가했다. 진행 중·직접 편집·권한 제한·이미 요청된 역할은 시작을 막는다. 완료된 결과와 실패 역할 재시도는 유지한다. 좁은 패널에서는 버튼이 필요에 따라 줄바꿈한다.
- 실패·대안·범위 변경: WSL에는 Linux node가 없어 프런트 빌드·기존 polling 회귀는 별도 Node Docker 환경을 사용했다. Windows Node로 기존 polling을 직접 실행한 두 시도는 출력이 [[object Object]]뿐이라 성공 근거로 쓰지 않았고 Docker에서 11 passed를 확인했다. CLI 새 버튼 검증은 native Windows npx로 설치한 Playwright CLI의 별도 headless Chrome 세션에서 수행했다. 스킬의 CLI 우선 지침에 따라 새 Playwright spec 파일은 추가하지 않았고 저장소 지침의 기존 회귀 테스트만 실행했다.

## 변경 파일

- PRJ/backend/app/main.py: 선택적 role·미분석 역할 추가·진행 중 추가 차단·교체 범위 보존.
- PRJ/backend/app/role_reviews.py: 요청된 역할 전체의 완료를 집계.
- PRJ/frontend/src/RoleReview.tsx, styles.css: 두 실행 버튼·역할별 미분석 표시·상태 안내·반응형 버튼 배치.
- PRJ/backend/tests/test_role_reviews.py: 선택 역할만 호출, 다른 역할 추가 후 전체 전환, 중복·권한·활성 상태, revision 분리, 실패 재시도·교체 범위 회귀.
- PRJ/docs/spec/README.md·openapi.json, rules/project.md·backend.md·frontend.md, README.md: API·보고서 상태·실행 방식 안내.
- 이 작업 README와 SW/README.md: 계획·변경·검증·인계 기록.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | WSL git status --short | 확인 | 앞선 조사·프롬프트 분리의 미커밋 변경 보존 |
| PRJ/ | docker compose --env-file .env.example -p studio-role-selection-20261204-sw --profile test run --build --rm test uv run --frozen pytest -q tests/test_role_reviews.py tests/test_stage_evidence.py | 통과 | 종료 코드 0. 67 passed, 1 warning in 123.55s. 별도 PostgreSQL tmpfs studio_test. warning은 기존 Starlette/httpx TestClient 사용 중단 예정 안내 |
| PRJ/ | docker build --target build -f infra/frontend.Dockerfile -t studio-role-selection-frontend-sw . | 통과 | 종료 코드 0. npm ci 캐시·tsc -b·Vite production build. 임시 이미지에 현재 프런트 소스와 기존 테스트 포함 |
| 별도 Docker | npx playwright install --with-deps chromium 후 E2E_BASE_URL=http://127.0.0.1:32768 npx playwright test tests/role-review-polling.spec.ts --reporter=dot | 통과 | 종료 코드 0. 11 passed (31.4s). 기존 polling·시간 초과·근거 안내 회귀. page.route mock으로 실제 API·인증·서비스 DB에 연결하지 않음 |
| CLI headless Chrome | 별도 preview + 합성 API fixture에서 snapshot·click·eval·resize·screenshot | 확인 | developer 단독 POST {version:1, role:developer}, QA 단독 POST {version:1, role:qa}, 전체 POST {version:1}. 1/5→2/5→5/5, 미분석·완료 버튼 상태·기존 결과 보존 확인 |
| CLI headless Chrome | 390×844 모바일 캡처·버튼 경계 측정 | 확인 | 두 버튼 모두 viewport 내부. 왼쪽 16~190.5, 오른쪽 198.5~373. 스크린샷은 임시 디렉터리의 output/playwright/selection-mobile.png |
| 저장소 루트 | git diff --check / OpenAPI JSON 파싱 | 통과 | 종료 코드 0. 기존 JSON 출력 계약은 유지하고 요청의 선택적 role만 추가 |
| 별도 검증 환경 | CLI 세션 close / preview·polling 컨테이너 rm / 검증 Compose down·ps -a | 통과 | 종료 코드 0. 임시 브라우저·컨테이너·네트워크를 정리했고 남은 검증 컨테이너 없음 |

## 결과·인계

- 완료 내용: 전체·선택 역할 분석 버튼과 서버 실행 범위를 소스에 적용했다. backend 67개·기존 화면 11개·프런트 빌드 및 CLI 신규 흐름 검증을 완료했다.
- 단계별 인계(검증): 한 역할 분석을 마치면 같은 보고서에 미분석 역할을 추가할 수 있다. 완료된 역할은 재호출하지 않고 실패 역할은 retry로 처리한다. 요청 범위·제약·동시성 검증을 통과했으며 DB migration은 없다.
- 미확인·남은 작업: 소스 변경 완료. 실행 중 서비스 반영에는 API·worker·web에 같은 변경을 배포해야 한다. 실제 모델의 새 버튼 실행과 운영 서비스 배포는 미실행이다.
- 실제 서비스 배포·유료 모델 호출: 없음. 검증의 API·모델·인증 입력은 mock 또는 합성 fixture다.
