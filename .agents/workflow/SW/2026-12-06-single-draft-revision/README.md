# 초안 이후 AI 수정 1회 제한

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 및 범위: Codex, Studio 대화 UI와 생성 API·worker
- 공동 작업 기록: 해당 없음
- 목표: 초안 이후 사용자가 요청한 변경만 AI 수정안 1회로 만든다.
- 완료 조건: 초안 전 흐름 유지, 초안 후 추가 질문·자체 보정 없음, 서버에서 두 번째 AI 수정안 차단.

## 계획

1. 대화·질문·생성의 진입점을 확인한다.
2. 작성자가 입력한 지시를 단일 수정 작업으로 처리하고 서버에 한도를 둔다.
3. 변경 범위와 기존 계약을 대조해 결과를 기록한다.

## 조사·구현 인계

- 확인 근거: `PRJ/rules/{project,frontend,backend}.md`, `PRJ/docs/spec/README.md`, `PRJ/docs/planning-simulation.md`, 대화·생성 API와 worker, 관련 테스트.
- 초안 이후의 입력은 기존에 `discuss`를 거쳤고, 이어진 `revise`는 첫 초안과 같은 정책 질문·의미 검토·자동 보정 단계를 사용했다.
- 초안 이후 입력과 시안의 명시적 요청을 `revision.v1`의 `revise` 한 단계로 연결했다. 첫 초안의 대화, 질문, 생성 및 검토 흐름은 유지했다.
- 프로젝트 행 잠금 안에서 저장된 AI 수정안 이력을 확인한다. 승인·거절과 무관하게 한 번만 생성하며 실패·취소는 차감하지 않는다. 직접 편집과 사용자 확인 절차는 유지한다.
- 응답을 기다리던 이전 작업은 취소할 수 있다. 첫 초안을 거절해 기준 문서가 없으면 현재 프로젝트에서 AI 작업을 다시 시작할 수 없다.
- `PRJ/backend/app/`은 상태·권한·정책 근거·모델 호출을 처리하고, `PRJ/frontend/src/`는 새 수정 요청과 한도를 표시한다. `PRJ/prompts/revision.v1.md`와 사용·API 문서를 갱신했다. DB 마이그레이션은 없다.

## 검증·인계

- `PRJ/`, 격리 `studio_test` PostgreSQL 및 mock AI: `test_business_planning.py`, `test_studio.py`, `test_planning_pipeline.py`, `test_question_feedback.py`, `test_assignments.py`, `test_api_specs.py` 123개 통과. `test_stage_evidence.py`, `test_route_limits.py` 49개 통과. 이후 추가한 수정 작업의 고정 근거 검사는 후자에서 확인했다.
- `PRJ/`, 격리 `scripts/e2e.sh`: `studio.spec.ts`, `workflow-review.spec.ts`, `app-journey-regressions.spec.ts`, `simulation.spec.ts` 49개 통과. 프런트엔드 `npm run build` 성공. 첫 실행은 WSL에 Chromium 공유 라이브러리가 없어 실패했으며, 시스템에 설치하지 않고 임시 경로에서 제공해 재실행했다.
- 전체 백엔드 첫 실행: 575개 통과, 4개 건너뜀, 14개 실패. 기존 흐름을 전제로 한 테스트를 갱신하고 고정 코드 근거 검사를 보완했다. 해당 테스트와 함께 경로 분석 시간 초과 케이스를 재실행해 통과했다. 변경 후 전체 묶음은 다시 실행하지 않았다.
- 루트에서 `git diff --check` 통과. 실제 모델 호출, 실제 Supabase, 운영 재배포는 실행하지 않았다.
