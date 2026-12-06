# 짧은 업무 초안을 먼저 보여주는 기획 흐름

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI 에이전트·담당 범위: Codex 단독, 대화 지침·답변 전달·화면 안내·검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 명확한 업무 변경 요청에는 대화 1회로 짧은 업무 초안을 제공하고, 상세 산출물은 명시적인 별도 요청으로 생성한다.
- 완료 조건: 질문 없는 첫 초안, 미정·추천안 구분과 대화 복원, 상세 생성의 전체 답변 전달, 기존 지침 버전 호환, 격리 mock 회귀·브라우저 검사 및 합성 업무의 실제 모델 측정.
- 변경 범위: PRJ 대화 프롬프트·생성 선택·worker 입력·관련 화면 안내와 테스트·소유 문서. API·DB 테이블 추가 없음. 사용 중인 서비스·모델 설정·사용자 기획은 변경하지 않는다.

## 읽은 근거

- 루트 및 PRJ/AGENTS.md, PRJ/rules/project.md·frontend.md·backend.md·infra.md
- PRJ/docs/spec/README.md, PRJ/docs/planning-simulation.md, PRJ/README.md
- .agents/workflow/README.md, studio-pr-check·playwright·supabase-postgres-best-practices 스킬
- generation.py·worker.py·planning_pipeline.py·main.py와 관련 backend/브라우저 테스트

## 계획

1. 새 대화 지침 버전과 첫 업무 초안 적용 → 대화 1회·상세 호출 0회·구버전 호환 검사.
2. 질문 회차 전체를 후속 모델 입력에 전달하고 화면 행동을 상세 생성으로 안내 → 답변 근거·복원·승인 경계 검사.
3. 격리 backend·UI 빌드·E2E·합성 live 측정 → 실제 결과와 미확인 범위를 구분해 기록.

## 판단·진행 요약

- 기존 Discussion.reply와 brief를 사용한다. 새 저장 구조나 별도 초안 생성 모델 호출을 추가하지 않는다.
- 새 discuss 작업에만 새 프롬프트 버전을 고정하고 기존 작업의 지침 파일과 버전은 보존한다.
- 상세 생성 답변은 partial.decisions에 누적되지만 기존 공통 context에는 마지막 answers만 있어 이전 질문·답변·근거가 후속 단계에서 빠진다.
- 사용자 데이터 및 원시 대화는 이 기록에 저장하지 않는다. 재현과 live 검증은 합성 업무를 사용한다.

## 변경 파일

- PRJ/prompts/business.v4.md: 첫 업무 초안, 필요한 질문의 경계, 미정·추천안과 사용자 결정 구분. 일반 텍스트와 요청 밖 권한 제한 금지.
- PRJ/backend/app/generation.py·main.py·worker.py: 새 discuss 버전 선택과 기존 질문 지침·평가 사례 호환.
- PRJ/backend/app/planning_pipeline.py: 전체 답변 회차를 후속 모델 단계에 전달.
- PRJ/frontend/src/App.tsx·Chat.tsx·Review.tsx: 상세 생성 행동 명칭과 업무 규칙·미정 표시.
- 관련 backend·브라우저 테스트, PRJ/README.md·rules·docs/spec/README.md·docs/planning-simulation.md: 회귀와 소유 문서 갱신.

## 단계별 인계

- 조사 완료: 첫 대화는 기존 reply·brief 저장 경로로 처리할 수 있다. 별도 API·DB 구조·모델 호출 추가가 필요하지 않다.
- 구현 완료: 새 discuss는 business.v4, 이전 business.v1/v2와 상세 생성 business.v3는 기존 계약을 유지한다. 답변 회차 전체를 공통 context에 전달한다.
- 검증 완료: 전체 backend 576 통과·4 건너뜀·범위 밖 3 시간 초과, 전체 브라우저 138 통과. 격리 검사 컨테이너·볼륨·이미지는 각 실행의 정리 절차로 제거했다. 현재 서비스는 재시작하지 않았다.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend | npm ci && npm run build | 통과 | 일반 sandbox의 esbuild 하위 프로세스 제한 후 정상 권한으로 실행. 의존성 변경 없음. |
| PRJ/backend | UV_CACHE_DIR=/tmp/kosa-short-draft-uv uv run --frozen python ../scripts/check_contracts.py (local/mock) | 통과 | 생성 계약 4개와 예시 4개 일치. |
| 저장소 루트 | make test | 576 passed, 4 skipped, 3 failed | 별도 kosa-test-123701 Compose와 studio_test DB. 실패 3건은 변경하지 않은 test_route_limits.py의 fastapi-mounts·functions·lookups 하위 프로세스 10초 시간 초과. 전체 명령은 실패이며 통과로 표시하지 않는다. |
| 저장소 루트 | make e2e | 통과, 138 passed (18.0m) | 별도 kosa-e2e-y0mgnuc9 DB·Auth·자동 할당 포트·합성 저장소. 종료 코드 0, 검사 자원 정리 완료. |
| PRJ | scripts/e2e.sh tests/business-journey.spec.ts --grep '명확한 비고 변경 요청' | 통과, 1 passed | 최종 프롬프트·화면의 격리 재검증. 검토용 화면은 output/playwright/short-business-draft.png에 보존하고 직접 확인했다. |
| PRJ/backend | 현재 모델을 사용하는 별도 프로세스의 합성 discuss 실제 호출 | 통과 | OpenAI gpt-6-luna. DB·API·worker·브라우저를 사용하지 않는 모델 시간이며 전체 화면 응답 시간을 뜻하지 않는다. |
| 저장소 루트 | git diff --check·추가 문서/프롬프트 경로 확인 | 통과 | 기존 지침 파일·계약 JSON·환경 설정·의존성 잠금 파일의 변경 없음. |

### 실제 모델 측정

- 최종 business.v4 프롬프트 hash와 대조한 합성 비고 목록 관리 첫 초안: 2.806초, 질문 0개. 미정 후속 답변: 2.628초, 질문 0개.
- 목록 선택만 요청한 합성 사례: 이전 business.v2 2.961초·질문 1개, 새 business.v4 2.742초·질문 0개. 새 응답에 요청 밖 관리 기능을 확정하지 않았다.
- 대상·변경 내용이 없는 합성 요청: 1.687초, 질문 1개. 추천안은 미확정이며 일반 텍스트로 출력됐다. 비고 필수 여부·기존 기록 처리를 확정 규칙으로 만들지 않았다.
- 초기 측정에서 Markdown 기호와 요청 밖 배타적 관리자 권한 표현을 발견해 새 지침에 반영하고 최종 지침으로 다시 측정했다.
- 불명확 사례의 초기 fixture에 구체적인 변경 idea가 섞여 질문을 요구하는 assertion이 실패했다. 실제로 불명확한 idea·request로 바로잡아 해당 경계 1건을 다시 확인했다. 제품 코드를 테스트 실패에 맞춰 완화하지 않았다.
- 측정 JSON은 Git 제외 PRJ/.research/short-draft-live-20261206/에만 보관한다. 키는 메모리로만 전달했고 출력·파일 저장하지 않았다. 실제 사용자 대화·코드·DB를 모델에 추가 전송하지 않았다.

### 전체 backend의 남은 실패

- 새 대화·이전 버전·평가 사례·정책 답변·보정·의미 검토 테스트는 통과했다. 전체 backend의 3개 실패는 경로 분석 한도 테스트이며 source/route 관련 파일은 Git diff가 없음을 확인했다.
- [이전 화면 작업의 검증](../2026-12-04-chat-question-layout/README.md)에도 동일한 세 사례가 전체·단독 검사에서 시간 초과한 기록이 있다. 이번에 원인을 해결했다고 주장하지 않으며 범위 밖 경로 분석기나 테스트 제한을 수정하지 않았다.

## 결과·인계

- 명확한 요청은 대화 1회로 업무 초안을 제공한다. 미정·추천안을 구분하고 상세 생성은 별도 버튼으로 요청한다. 전체 답변 회차·근거를 생성·보정·검토에 전달한다.
- UI 빌드·계약 검사·전체 E2E 138건과 합성 실제 모델 검증을 완료했다. backend는 576 통과·4 건너뜀·기존 경로 분석 한도 3 시간 초과로 전체 명령이 실패했다. 이 세 실패는 후속 확인 대상으로 남긴다.
- 구현·격리 검증 단계에서는 사용 중인 앱·DB·모델 설정을 변경하지 않았다. 이후 사용자 추가 요청으로 API·worker·web을 재빌드·재시작해 적용했다(아래). 새 DB migration은 없다.
- 기존 미추적 output/playwright 파일은 보존했고 이번 검토용 short-business-draft.png만 추가했다. Git 커밋·PR·병합은 요청되지 않아 수행하지 않았다.

## 추가 요청: 로컬 서비스 적용

- 사용자 요청: 서비스를 내렸다 올리고 로컬 접속 링크를 제공한다.
- 계획: 기존 planning-studio-supabase 구성·포트·모델 확인 → 데이터 볼륨을 보존하며 종료 → 변경 코드 재빌드·기동 → 웹·health·프롬프트 배포 확인.
- 실행 전 확인: 웹 5178, API 8014의 Supabase 앱이 실제 사용 대상이다. 다른 프로젝트의 서비스는 변경하지 않는다.
- 상태: 완료.
- 실행: `make down` 뒤 `make up`. 종료 코드 0. 데이터 볼륨을 삭제하지 않았으며 임베딩 준비와 API·worker·web 재빌드·healthy 확인을 완료했다.
- 검증: http://127.0.0.1:5178/ 와 웹 프록시 /health 정상. DB ready, Supabase 인증·live OpenAI gpt-6-luna 유지. 실제 웹 bundle에 새 안내·버튼이 포함되며 API·worker의 생성 코드·전체 답변 전달 코드·business.v4 프롬프트 hash가 현재 작업 공간과 일치한다.
- 접속: 웹 http://localhost:5178/ , API 문서 http://localhost:8014/docs . 이번 재시작 검증에서 사용자 기획을 새로 생성하거나 실제 모델을 추가 호출하지 않았다.
