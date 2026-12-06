# 연결 오류 정리 작업의 같은 질문 반복 수정

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료(PR #63 병합). 남은 blocking 2건은 별도 문제로 인계
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(조사·수정·테스트)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: PRD 탭에서 "기획 시작"을 눌러도 같은 질문이 반복되는 문제를 고치고 다시 테스트한다.
- 완료 조건: repair 작업의 정책 확인 단계가 지적된 오류 목록을 받는다. 회귀 테스트가 수정 전 실패·수정 후 통과한다. 백엔드 전체 테스트가 통과한다.
- 변경 범위: `PRJ/backend/app/worker.py`, `PRJ/backend/tests/test_planning_pipeline.py`, `PRJ/prompts/business.v3.md`(policy_check·repair 각 한 문장)

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/backend.md
- `worker.py`(`_process`), `planning_pipeline.py`(`prepare`, `wait`), `main.py`(`answer`), `prompts/business.v3.md`(policy_check), `frontend/src/Chat.tsx`(`Questions`)

## 판단·진행 요약

- 확인한 사실: 문제 작업은 `kind=repair`, 요청 "지적된 연결 오류만 정리해 주세요.", `pipeline_version=planning.v1`, `status=awaiting_answers`, `stage=policy_check`. 같은 질문("수정할 연결 오류 대상")에 답한 기록(`decisions`)이 2회 쌓이고 3회차 질문이 다시 열려 있었다.
- 원인: `worker._process`가 repair의 `context["issues"]`(`review(revision, revision)[0]`)를 `pipeline.prepare` 이후에 넣었다. 그래서 `policy_check`는 고칠 오류 목록 없이 실행되어 대상을 묻는 중요 충돌을 만들고, 선택지는 실제 정보를 담지 못해 답변 후에도 같은 충돌이 반복됐다. 중요 질문은 "AI가 가정하고 바로 진행"도 숨겨 화면에서 빠져나올 수 없었다.
- 선택 1: repair의 issues를 `pipeline.prepare` 앞에서 넣는다. 값은 `review(revision, revision)` 재계산 대신 초안에 저장된 `proposal["issues"]`(화면에 보인 의미 검토 지적 포함)를 쓴다. 재계산은 의미 검토 blocking(예: scenario-2)을 빠뜨렸다.
- 선택 2: 1만 반영한 실제 재시도에서도 모델이 "오류 목록이 없다"며 같은 질문을 냈다. business.v3 policy_check에 "issues가 주어지면 수정 대상은 그 issues이므로 대상을 묻지 않는다"를 추가했다.

## 검증

- 실행 위치 `PRJ/`, 격리 Compose 프로젝트 `studio-repairfix-test`(mock, `studio_test` DB, 실행 후 down -v).
- 회귀 테스트 `test_repair_policy_check_sees_flagged_issues`: 수정 전 실패(`policy_check`의 issues가 None), 수정 후 통과.
- 백엔드 전체: `574 passed, 4 skipped`.
- 서비스(5178) api/worker 재빌드 2회(사용자 요청). Chrome 확장 도구가 연결되지 않아 API 컨테이너에서 화면과 같은 처리 함수(`main.answer`, `main.cancel`, `main.create_job`)를 호출했다. 실제 모델 호출(live).
  - 기존 작업 `1ef60a81`: 수정 후에도 같은 질문. 이전 회차 답변이 "대상 미확인" 추정 정책(policy-7)으로 누적되어 오염. 취소.
  - 새 repair 작업 `247cbec0`: 정책 확인 충돌 0건. 의미 검토가 실제 지적(scenario-2) 선택 질문 1건을 냈고, 답변 1회 뒤 `waiting_review`로 완료. 반복 없음.
- 별도 발견(이후 수정): 새 초안 `386cc0d6`은 repair 모델 출력이 requirements·features·screens를 빈 목록으로 반환해 산출물이 비었다(blocking 다수). job 단위 repair 결과에는 `artifact_parts` 보존 검사가 없어 그대로 채택된다. 이전 초안 `7ac48bf6`은 superseded 상태가 됐다.

## 인계

- 반영: `PRJ/`에서 기존 서비스와 같은 파일 조합으로 `api worker`만 재빌드한다(`-f compose.yaml -f infra/supabase.compose.yaml -f infra/dev.compose.yaml`, env `.env`·`.env.supabase`).
- 이미 멈춘 작업도 반영 후 한 번 더 답하면 새 회차 키(`policy_check_3`)로 issues를 받은 정책 확인이 실행된다(이전 회차 체크포인트는 키가 달라 재사용하지 않음). 깨끗하게 확인하려면 취소 후 연결 오류 정리를 다시 시작한다.

## 후속: repair 결과의 산출물 비움

- 사용자 요청으로 함께 수정.
- 선택: job 단위 repair 결과에서 원래 초안에 있던 PRD 본문·요구사항·기능·흐름·화면·구현이 비면 원래 값으로 유지한다(`worker.restore_dropped`). repair 지침에 "수정하지 않은 항목도 비우지 않고 전체 snapshot을 반환"을 추가했다.
- 대안: 비면 job 실패 처리. 같은 출력이 반복되면 사용자가 빠져나올 수 없어 보류했다.
- 검증: 회귀 테스트 `test_repair_job_keeps_parts_the_model_dropped` 수정 전 실패(`[] == ['req-1','req-2','req-3']`), 수정 후 통과. 백엔드 전체 `575 passed, 4 skipped`(mock, 격리 DB). 서비스 api/worker 반영 확인.
- 범위 밖: revise 작업도 같은 구조지만 산출물 비움이 관찰되지 않아 바꾸지 않았다.

## 후속: 초안 복구와 실제 모델 재확인 (병합 후)

- 사용자 승인으로 서비스 DB에서 초안 상태만 맞바꿨다: `7ac48bf6` pending, `386cc0d6` superseded.
- 새 repair 작업 `6b9641d6`(실제 모델): 질문 0회로 `waiting_review` 완료. 모델 repair 출력과 새 초안 `0bf321e6`의 요구사항 3·기능 6·화면 2·PRD 본문 4·흐름 노드 10이 원래 초안과 같다. 산출물 비움 없음. 이번 출력은 비지 않아 `restore_dropped`는 동작하지 않았다(지침 문장 효과로 추정, 1회 관찰).
- 남은 문제(미수정): 새 초안에도 blocking 2건이 남았다.
  - `policy-4`: 정책 추출 결과에서 superseded인 policy-4가 `replaces=["policy-5"]`, confirmed인 policy-5가 `replaces=["policy-4"]`로 서로를 대체한다(`planning.py` 대체 검사). repair는 planning_policies를 바꾸지 않으므로 연결 오류 정리로는 고칠 수 없다.
  - `scenario-2`: 비홈 화면 검수 사례가 실행 불가인데 시작 화면 연결이 남아 있다. repair·보정 후에도 해소되지 않았다.

## 후속: 남은 blocking 2건 수정

- `policy-4`: 정책 추출 결과가 policy-4(superseded)↔policy-5(confirmed)를 서로 대체로 기록했다. `planning.validate_evidence`에서 superseded 정책이 적용 중 정책을 대체하는 연결만 취소하고 제거 기록(`cancelled_replaces`)에 남긴다. 새 정책 쪽 연결은 유지한다.
- `scenario-2`: 실행하지 않는 사례(needs_confirmation/unsupported)는 시작 화면이 없을 수 있다(계획에 없는 비홈 화면). `planning_issues`가 ready 사례나 값이 있을 때만 시작 화면을 검사한다. 프런트 모의 실행은 이미 빈 값이면 현재 화면을 쓴다.
- 검증(mock, 격리 DB): 새 테스트 2개 수정 전 실패·수정 후 통과. 백엔드 전체 `576 passed, 4 skipped`.
- 실제 모델(5178 반영 후): 현재 초안 `0bf321e6`에서 repair 작업 `8454db26` 실행. 질문 0회, 새 초안 `ceb6bb50` blocking 0건. policy-4 역방향 연결 취소 기록 확인, scenario-2는 needs_confirmation·시작 화면 없음, 요구사항 3·기능 6·화면 2 유지.
- 참고: 이 프로젝트 대화에는 테스트 중 제출한 답변이 정책 policy-6·policy-7로 남아 있다. 사용자 업무 결정이 아니므로 승인 전 확인이 필요하다.
- 상태: 브랜치 `fix/repair-remaining-blockers`, 미커밋.
