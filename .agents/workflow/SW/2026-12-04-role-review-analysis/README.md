# IT 상세 역할 검토 로직 조사

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW (`.agent-local.md` 기준)
- 참여 AI 에이전트·담당 범위: Codex / 화면·API·역할 검토·프롬프트 정적 조사
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 기획 초안 생성 후 내용 확인의 IT 상세 검토 탭에서 역할별 AI 평가 구현과 참조 Markdown을 설명한다.
- 완료 조건: UI 진입점, 검토 대상, 역할별 모델 입력·출력, 서버 검증, 상태·재시도, 실제 읽는 Markdown을 소스로 확인한다.
- 변경 범위: 조사 기록만 작성한다.

## 읽은 근거

- 루트 AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/frontend.md, PRJ/rules/backend.md
- .agents/workflow/README.md, .agents/skills/caveman/SKILL.md
- [역할 검토 계약](../../../../PRJ/docs/spec/README.md), PRJ/README.md, PRJ/backend/Dockerfile
- [화면 진입점](../../../../PRJ/frontend/src/Review.tsx), [역할 검토 화면](../../../../PRJ/frontend/src/RoleReview.tsx), PRJ/frontend/src/App.tsx
- [검토 API](../../../../PRJ/backend/app/main.py), [역할 검토 처리](../../../../PRJ/backend/app/role_reviews.py), PRJ/backend/app/worker.py
- [공통 검토 프롬프트](../../../../PRJ/prompts/review.v1.md), PRJ/backend/app/generation.py, PRJ/backend/app/stage_evidence.py, PRJ/backend/app/api_spec_evidence.py, PRJ/backend/app/config.py
- [역할 검토 테스트](../../../../PRJ/backend/tests/test_role_reviews.py), [추가 코드 근거 테스트](../../../../PRJ/backend/tests/test_stage_evidence.py), PRJ/backend/migrations/002_role_reviews.sql

## 계획

1. IT 상세 검토 화면과 API 연결을 찾고 호출 조건을 확인한다.
2. 역할별 모델 호출·근거 검증·프롬프트 로딩과 관련 테스트를 확인한다.
3. 실제 구현과 참조 Markdown 경로를 설명하고 정적 확인의 한계를 기록한다.

## 판단·진행 요약

- 확인한 사실:
  - IT 상세 검토는 Review.tsx의 roles 보기에서 RoleReview.tsx를 표시한다. 탭을 열면 기존 보고서를 조회하고, 보고서가 없으면 사용자가 다섯 역할 검토 시작을 눌러 실행한다.
  - 초안은 proposal.candidate, 확정본은 선택한 revision.snapshot을 대상으로 한다. API는 대상 복사본·SHA-256 해시·공급자·모델·AI 모드·프롬프트 버전·코드 snapshot ID를 별도 검토 행에 고정한다. 같은 대상의 중복 요청은 기존 보고서를 반환한다.
  - worker가 별도 review 큐를 처리한다. role_reviews.process_review는 advisory lock으로 중복 처리를 막고 ThreadPoolExecutor(max_workers=3)로 다섯 역할을 독립 호출한다. 모든 역할은 같은 입력을 받고 다른 역할의 출력은 입력에 포함하지 않는다.
  - live 호출의 시스템 지침은 prompts/review.v1.md 원문에 ROLES의 역할 이름·검토 기준을 붙인다. 로컬 경로가 없으면 /prompts/review.v1.md를 읽으며 Dockerfile이 prompts를 /prompts로 복사한다. 역할별 별도 Markdown은 없다. source_context가 있을 때 버전 표시는 review.source.v1이지만 읽는 파일은 같은 review.v1.md다.
  - 입력은 snapshot과 evidence_items다. 근거에는 PRD·요구사항·기능·흐름·화면·블록, 존재하는 정책·시나리오·구현 작업·수용 기준이 들어간다. 코드 기반 기획은 기본 코드 근거와 동의 범위에 맞는 구현·검토 추가 근거를 포함한다.
  - 검토 추가 근거는 기능·구현 작업으로 검색해 같은 코드 snapshot에서 뽑고 보고서 evidence_pack에 한 번 저장한다. REVIEW_EVIDENCE_PACK 기본값 true와 plan+stage_packs.v2 동의 범위가 필요하다. 재시도는 저장한 묶음을 다시 대조해 사용한다.
  - 모델 결과는 엄격한 AgentResult JSON이다. 요약, 실제 확인 항목 3~6개, 지적 최대 5개, 각 지적의 심각도·제목·근거 1~3개·이유·권고·수용 기준 1~4개를 받는다. 인용은 300자 이하다.
  - 서버가 ID 존재와 항목 문자열의 연속 부분 일치를 검증한다. 불일치 근거는 제거하고 evidence_removed로 이유를 남긴다. 근거가 모두 빠져도 지적과 심각도는 남으며 화면이 근거 없음으로 안내한다. 출력 형식 오류는 해당 역할 실패다. 검토 묶음 인용은 원문 대신 검증된 파일·줄 위치로 저장·표시한다.
  - 결과는 studio_reviews와 studio_review_agents에 저장한다. 일부 성공은 partial, 전부 성공은 completed, 전부 실패는 failed다. 일반 재시도는 실패한 역할만 다시 실행하고 완료 결과를 유지한다. PACK_MISMATCH 재시도는 이전 기록을 보존하고 모든 역할이 대기하는 새 검토를 만든다.
  - 검토는 proposal·revision·current_version을 변경하지 않으며 지적 심각도가 승인 조건을 변경하지 않는다. mock 모드에서는 실제 모델 호출 없이 역할별 고정 예시를 만든다.
  - requirement_evaluation.md와 source.v1.md 등은 generation.generate의 대화·생성 단계 지침이다. 역할 검토는 generate를 거치지 않고 structured_completion을 직접 호출한다.
- 선택과 이유: 설명 요청이므로 현재 체크아웃의 소스와 테스트를 정적으로 조사한다.
- 실패·대안·범위 변경: Windows Git은 WSL 저장소 소유권 오류를 반환했다. 설정을 바꾸지 않고 WSL Git으로 상태를 확인했다. Windows에서 rg의 셸 glob과 따옴표가 포함된 한 쿼리가 오류를 반환해 파일 목록과 단순 패턴으로 필요한 경로·행을 확인했다. 긴 출력 일부는 잘려 필요한 소스 범위를 별도로 읽었다.

## 변경 파일

- 이 README: 조사 계획·결과 기록.
- ../README.md: 작업 목록 연결.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | WSL Git status --short | 확인 | 시작 시 미커밋 변경 없음 |
| PRJ/ | Get-Content -Encoding UTF8, rg로 소스·프롬프트·계약·관련 테스트 확인 | 완료 | 독립 호출·대상 고정·근거 제거·재시도·묶음 동의 조건에 대한 테스트 정의를 확인했다. 테스트 실행 결과는 아님 |
| PRJ/ | 실제 모델 호출·API/브라우저 실행·DB 테스트 | 미실행 | 현재 배포 모델·AI 모드·배포 프롬프트 일치 여부는 미확인 |
| 저장소 루트 | WSL git diff --check / 기록의 로컬 링크 Test-Path | 통과 | 종료 코드 0. 기록의 로컬 링크 8개 모두 존재. 변경 범위는 SW 기록 2개뿐 |

## 결과·인계

- 완료 내용: 현재 체크아웃의 IT 상세 검토 흐름과 직접 읽는 Markdown을 소스 근거로 확인했다. 서비스 코드는 변경하지 않았다.
- 미확인·남은 작업: 요청 범위의 후속 작업 없음. 실행 중인 서비스 설정과 실제 모델 출력 품질은 이번 정적 조사에서 확인하지 않았다.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음.
