# 자동 보정이 비운 산출물을 원래 값으로 유지

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료(로컬 커밋, push·PR 전). live 확인은 메인 세션 담당
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(수정·테스트·기록). live 검증은 메인 세션
- 공동 작업의 대표 기록·관련 팀원 기록: 원인 진단 [diagnose-blocking.md](../2026-12-06-downstream-coding-eval/diagnose-blocking.md)(평가 브랜치 `feat/downstream-eval-runner`)
- 요청·목표: 저장소 기반 기획 생성에서 자동 repair가 ID 오류를 고치고도 결과가 버려져 수정안이 blocking(승인 409)으로 남는 결함을 고친다.
- 완료 조건: repair가 구현 계획만 내고 나머지를 비운 출력에서 수정안 blocking 0, 다른 산출물 유지, ID가 고쳐진 구현 계획. 회귀 테스트가 수정 전 실패·수정 후 통과. 백엔드 전체 통과.
- 변경 범위: `PRJ/backend/app/worker.py`, `PRJ/backend/tests/test_source_planning.py`, `PRJ/rules/backend.md`

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md
- `worker.py`(`_process`, `artifact_parts`, `restore_dropped`), `generation.py`(mock `implementation`·`repair`), `source_review.py`, `prompts/source.v1.md`
- 기존 테스트 `test_studio.py::test_repair_keeps_original_when_it_drops_generated_artifacts`, `test_planning_pipeline.py::test_repair_job_keeps_parts_the_model_dropped`

## 판단·진행 요약

- 확인한 사실: 수정 요청 경로의 repair job은 이미 `restore_dropped`(PR #63)로 빈 산출물을 원래 값으로 채운다. 생성 경로의 자동 repair만 `artifact_parts` 보호 조건으로 결과를 통째로 버렸다. 진단의 live 출력(구현 계획만, 나머지 빈 배열)이 정확히 이 경우다.
- 데이터 모양: 산출물 단위는 `prd` 전체, `requirements`, `features`, `flow` 전체(nodes·edges 함께), `screens`, `implementation`. repair 결과에서 단위가 비어 있고(`prd.sections`·`flow.nodes` 기준) 원래 후보에는 있으면 원래 단위를 통째로 쓴다. 단위 안의 일부 항목은 섞지 않는다. 빈 값은 "변경 없음"으로 읽는다.
- 선택: 생성 경로도 같은 `restore_dropped`를 repair 직후에 부른다. 병합 뒤에는 원래 있던 단위가 항상 남아 보호 조건이 늘 참이 되므로, 조건과 `artifact_parts`를 지웠다. 병합본은 기존처럼 `review`(enhanced면 경험 보강·의미 검토)로 전체 재검증한다.
- 신호: `restore_dropped`가 단위를 복원하면 worker 로그에 `repair_restored job=<id> parts=<단위 목록>`을 남긴다(INFO, worker는 INFO로 설정). job 저장 구조·API는 바꾸지 않았다. 이번 진단처럼 repair 재호출 없이 축약 출력 여부를 바로 본다.
- 지침(`prompts/source.v1.md:6` "repair는 지적된 연결 오류만 보정한다"): 바꾸지 않았다. 병합으로 축약 출력이 결과에 영향을 주지 않고, 문장 변경의 효과는 측정 근거가 없다.
- 범위 밖(기록만): revise 출력 자체의 축약(PR #62 유형)은 병합 대상이 아니다. revise는 산출물을 지우는 요청이 정당할 수 있어 같은 규칙을 그대로 쓸 수 없다.

## 변경 파일

- `PRJ/backend/app/worker.py`: `restore_dropped(original, candidate, job_id)`가 복원한 단위를 로그로 남긴다. 생성 경로 자동 repair 결과에 병합을 적용하고 `artifact_parts`와 보호 조건을 제거.
- `PRJ/backend/tests/test_source_planning.py`: `test_generation_repair_keeps_parts_it_left_empty` 추가.
- `PRJ/rules/backend.md`: 생성·승인 흐름 3단계에 repair 병합 설명.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p repairmerge-red-… --profile test run --build --rm test uv run --frozen pytest -q tests/test_source_planning.py -k repair_keeps_parts` (수정 전) | 실패(의도) | `TASK-1` "요구사항 또는 수용 기준 ID를 찾을 수 없습니다." blocking 잔존. 커밋 `9ef677b` |
| PRJ/ | 같은 명령(수정 후) | 통과 | `1 passed, 5 deselected` |
| PRJ/ | 같은 방식 `-k repair`로 4개 파일 | 통과 | `6 passed, 50 deselected`. 기존 repair 테스트 포함 |
| PRJ/ | `docker compose -p repairmerge-full-… --profile test run --build --rm test` | 통과 | `577 passed, 4 skipped` (mock, `studio_test` tmpfs, 실행 후 `down -v`) |
| - | live 생성 | 미실행 | 메인 세션 담당 |

## 결과·인계

- 완료 내용: 생성 경로 자동 repair가 비운 산출물 단위를 원래 후보 값으로 채운 뒤 전체 재검증한다. 테스트로 blocking 0·다른 산출물 동일·ID 수정·승인 200을 확인(mock).
- 미확인·남은 작업: live에서 축약 repair 출력이 이 병합으로 승인 가능해지는지(메인 세션). repair가 단위 안의 일부 항목만 내는 축약(예: 요구사항 4개 중 1개)은 병합하지 않으므로 다른 blocking이나 내용 손실로 남을 수 있다. revise 축약은 범위 밖.

## 2차: 항목 삭제 repair 거부 (메인 세션, Codex 리뷰 반영)

- Codex 리뷰(gpt-6.1-terra) P1: 한 산출물은 비우고 다른 산출물은 일부 항목만 남긴 repair를, 빈 쪽만 복원한 뒤 그대로 채택한다. 첫 생성은 빈 revision과 비교해 삭제 경고가 없으므로 항목이 조용히 사라진 채 승인될 수 있다. 이전 코드는 이 경우 repair 전체를 버렸다. 타당하다고 판단했다.
- 결정: 자동 repair는 연결을 고치는 단계이며 기획 항목을 지울 수 없다. `worker.dropped_ids`가 병합 뒤에도 사라진 ID(PRD 섹션·요구사항·기능·흐름 노드·화면·구현 작업·수용 기준)를 찾으면 repair 결과를 쓰지 않고 `repair_discarded` 로그를 남긴다. 흐름 연결선은 끊긴 연결을 지우는 정당한 수정이 있을 수 있어 뺐다.
- 대안(채택 안 함): ID 단위 합집합 병합. 더 많은 repair를 살리지만 구현 계획 안의 여러 목록까지 다뤄야 해 동결 전 변경으로 크다.
- 검증(격리 Compose test, mock): 새 테스트 `test_generation_repair_that_drops_items_is_not_used` 수정 전 실패(PRD 섹션 1개만 남은 후보 채택) → 수정 후 `-k repair` 2 passed. 전체 `578 passed, 4 skipped`.
