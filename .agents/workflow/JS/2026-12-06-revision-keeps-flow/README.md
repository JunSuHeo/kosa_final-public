# 정책 기반 AI 수정의 흐름 유실 진단

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료(진단·회귀 테스트). 제품 코드 수정은 계약 결정이 필요해 보류
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(Opus) 서브 에이전트 — 원인 진단, mock 회귀 테스트, 격리 pytest, 기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: Luna 평가(2026-12-05, gpt-6-luna) events-1·2에서 좁은 문구 수정 후보가 흐름 node·edge를 모두 잃은 원인을 찾고, 서버가 빈 값으로 덮는 곳이 있으면 최소 수정한다.
- 완료 조건: 모델 출력과 서버 병합 중 어디서 비었는지 구분, mock 재현 테스트, 계약에 맞는 처리 선택과 이유 기록, 격리 backend pytest 통과.
- 변경 범위: `PRJ/backend/tests/test_studio.py` 테스트 1개 추가, 이 기록. 제품 코드·프롬프트·계약 문서 변경 없음.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md, PRJ/README.md
- PRJ/docs/spec/README.md(데이터·확정과 수정·실행), PRJ/docs/contract-decisions.md
- PRJ/backend/app/worker.py, generation.py, planning_pipeline.py, review.py, schema.py, main.py(job 생성)
- PRJ/prompts/studio.v1.md, PRJ/scripts/compare_baseline.py, evaluate_luna.py
- 증거: 메인 체크아웃의 PRJ/docs/luna-evaluation/events-1.json, events-2.json, reading-1.json, rooms-1.json(Git 제외, 읽기만)

## 계획

1. 저장된 job·proposal·usage로 빈 값이 생긴 단계 확인 → JSON 비교
2. 수정 경로의 병합 코드 확인 → worker/pipeline 정적 확인
3. mock 모델로 재현 테스트 → 격리 Compose pytest
4. 계약에 맞는 처리 선택 → 선택지와 이유 기록

## 판단·진행 요약

- 확인한 사실:
  - events-1·2 수정 job은 `kind=revise`, `prompt_version=studio.v1`, partial에 `pipeline_version`이 없다. 정책 기반(business.v3/planning.v1) 경로가 아니라 일반 수정 경로다.
  - usage는 `revise`(출력 489·1,081 토큰) → `repair`(308·806 토큰)다. 흐름을 유지한 reading-1(6,289)·rooms-1(9,387)은 repair 없이 끝났다. 전체 snapshot을 쓰기에 부족한 출력량이므로 revise 모델 출력 자체가 수정한 block 하나만 담은 축약본이었다(원문 출력은 job에 저장되지 않아 토큰 수와 결과로 추정).
  - 후보는 PRD 제목만 남고 sections·roles·platforms·assumptions, requirements, features, flow가 모두 비었고 screens는 수정 block 하나만 남은 1개다(기준 4개). 같은 원인으로 PRD·기능·요구사항·화면이 함께 빠졌다.
  - 서버 병합은 없다. worker는 revise·repair 결과를 전체 snapshot으로 그대로 후보로 쓰고 `source_context`·`implementation_evidence`·`design_profile` 같은 서버 소유 필드만 덧붙인다. planning_pipeline도 병합하지 않는다.
  - 서버 검증은 이 후보를 막았다. 저장된 proposal issues와 현재 `validate_snapshot` 재실행 모두 blocking("PRD·요구사항·기능·흐름·와이어프레임을 모두 작성해 주세요.", 화면 노드 연결 오류)이 있다. evaluate_luna의 `no_blocking`도 false다.
  - "schema 오류 0, blocking 0"은 `compare_baseline.score_run`이 `validate(before)`, 즉 첫 생성본만 검증한 값이다. 수정 후보 검증 결과가 아니다.
  - repair 입력은 축약된 후보와 issues뿐이고 기준 확정본이 없다. 그래서 보정 단계가 빠진 항목을 복원할 수 없었다. repair 채택 조건(`artifact_parts`)은 보정 전 후보와만 비교하므로 이미 빈 영역은 검사하지 않는다.
- 선택과 이유:
  - 계약(spec/README.md): AI 결과는 전체 snapshot proposal, 영역 누락은 blocking, 항목 삭제는 warning, 연결 blocking은 한 번 보정 뒤 남으면 승인 차단 proposal로 저장. 현재 동작은 이 계약대로 "차단으로 드러냄"에 해당하므로 제품 코드를 바꾸지 않았다.
  - 서버가 빈 영역을 기준본으로 채우는 방식은 채택하지 않았다. events-1에 영역 단위 복원을 적용해 `review`를 다시 실행하면 blocking이 사라지고 "기존 항목 34개 삭제" warning만 남는다. 요청하지 않은 화면 3개 삭제가 warning 확인만으로 승인 가능해지므로 현재보다 위험하다(events-2는 blocking 2개가 남음).
  - 회귀 테스트로 계약 동작을 고정했다: mock 모델이 수정 block만 반환해도 후보는 모델 출력 그대로 저장되고 blocking으로 승인 409, 확정본의 흐름은 유지된다.
- 실패·대안·범위 변경 — 계약 변경이 필요해 구현하지 않은 선택지:
  1. revise·repair 단계 지시 보강("변경하지 않은 항목을 포함한 전체 산출물 반환"). 프롬프트 계약 변경이며 prompt_version 처리 결정과 유료 재평가가 필요하다.
  2. 보정 입력에 기준 snapshot 추가. 모델 입력 계약 변경이며 효과는 실제 모델로만 확인 가능하다.
  3. 기준본 대비 영역을 비운 AI 수정 결과를 job 실패로 처리. 미확정 초안 수정 중이면 이전 pending 초안을 보존하는 장점이 있으나 "blocking proposal 저장" 계약과 다르다.
  4. 변경 항목만 받는 patch 형식 수정. schema·프롬프트·병합 계약 변경이다.
  5. 요청하지 않은 대량 항목 삭제를 blocking으로 격상. 삭제 warning 계약 변경이다.

## 변경 파일

- PRJ/backend/tests/test_studio.py: `test_revise_output_without_unchanged_artifacts_stays_blocked` 추가(mock 모델이 revise·repair에서 수정 block만 반환)
- .agents/workflow/JS/2026-12-06-revision-keeps-flow/README.md: 이 기록

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend/ | 임시 스크립트로 events-1·2 후보에 `validate_snapshot` 실행 | 확인 | 두 후보 모두 blocking. DB 불필요 |
| PRJ/backend/ | 임시 스크립트로 영역 단위 복원 후 `review` 실행 | 확인 | events-1 blocking 0·삭제 warning 34개, events-2 blocking 2개 |
| PRJ/ | `STUDIO_COMPOSE_PROJECT=fix-revision-keeps-flow-test docker compose --profile test run --build --rm test uv run --frozen pytest -q tests/test_studio.py` | 통과 | 18 passed. 새 테스트는 현재 코드에서 바로 통과(재현할 서버 결함 없음) |
| PRJ/ | `STUDIO_COMPOSE_PROJECT=fix-revision-keeps-flow-test docker compose --profile test run --rm test` | 통과 | 574 passed, 4 skipped. mock AI·tmpfs studio_test DB |
| PRJ/ | `... docker compose --profile test down -v --remove-orphans --rmi local` | 완료 | 격리 컨테이너·네트워크·이미지 제거. 서비스 컨테이너·DB·.env 미사용 |
| - | 실제 모델 호출 | 미실행 | 유료 호출 금지. 원인은 저장된 결과로만 판단 |

## 결과·인계

- 완료 내용: 원인은 서버 병합이 아니라 revise 모델 출력의 축약이다. 서버는 계약대로 blocking proposal로 저장했고 확정본은 바뀌지 않았다. 계약 동작을 고정하는 mock 회귀 테스트를 추가했다.
- 미확인·남은 작업: 위 선택지 1~5 중 채택 여부(사용자 결정). 미확정 초안을 수정할 때 축약 결과가 이전 pending 초안을 superseded로 바꾸는 점. 평가 요약 지표가 수정 후보가 아닌 첫 생성본을 검증한다는 점(`compare_baseline.score_run`)의 표기 정리.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음
