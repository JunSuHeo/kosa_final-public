# 첫 초안의 불필요한 repair 줄이기(의미 검토 범위 조정)

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료(실제 모델 재측정 미실행)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Opus(병목 분석·설계·검증·기록), Claude Sonnet dev-sonnet(코드·테스트 구현)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 상세 초안 생성 시간의 병목을 확인하고, 첫 의미 검토의 오탐 때문에 실행되는 repair를 줄인다(사용자 선택 B안: 근거 묶음을 의미 검토에 보내지 않고 서버 검증에 맡김).
- 완료 조건: 근거 연결·ID 참조 오탐이 repair를 유발하지 않음, 실제 업무 의미 지적은 유지, 관련 단위 테스트 통과.
- 변경 범위: `PRJ/backend/app/generation.py`, `planning_pipeline.py`, `draft_structure.py`, 관련 테스트, `PRJ/rules/backend.md`

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md
- `worker.py`(_process 생성·semantic_initial·repair·semantic_final), `planning_pipeline.py`, `generation.py`, `stage_evidence.py`, `source_review.py`, `planning.py`, `draft_structure.py`
- 서비스 worker 로그(읽기), `studio_jobs.usage`·`partial` 읽기 전용 조회

## 판단·진행 요약

- 확인한 사실(job e22c4f41, business.v12): 총 약 116초 중 LLM 13회 순차 호출 약 107초. 의미 검토 → repair → experience 재생성 → 재검토 구간이 약 38초(repair 단독 19.6초).
- 최근 생성 job 43건 중 42건에서 repair 실행. 첫 검토 blocking 중 근거 연결(`evidence_ids`·`existing_targets`·심볼) 지적이 23건 job에 포함, 12건(v12는 16건 중 6건)은 blocking이 이것뿐.
- 원인: 지적된 근거 ID(`code-7221cd2b…`, `code-ff686c55…`)는 기본 근거에는 없고 구현 근거 묶음(`implementation_evidence`)에 있음(6개 job 확인). 의미 검토는 `without_pack` 입력만 받아 묶음을 볼 수 없음. 서버의 `source_review.source_issues`가 기본 근거 ∪ 묶음으로 같은 항목을 이미 결정적으로 검사함.
- v12의 모의 표 ID 지적도 대부분 실제로 유효한 ID에 대한 오탐(`planning.planning_issues`가 이미 참조 검사). 실제 잘못된 연결은 1건(시나리오가 모의 표 ID 대신 fixture block ID 사용).
- 선택(B): 묶음·ID 목록을 의미 검토 모델에 보내지 않는다(코드 전송 동의 범위 유지). 의미 검토에는 연결·형식 판단을 서버 검증에 맡긴다고 지시하고, 근거 연결 지적은 `semantic_issues`에서 제외한다. 시나리오 표 참조가 표의 block_id를 가리키면 코드로 보정한다.
- 대안: A(근거 ID·경로·심볼 목록을 의미 검토에 전달)는 동의 범위 확인이 필요해 보류.
- 남은 질문: 의미 검토 자체의 판정 흔들림(같은 심볼을 초기·재검토에서 반대로 판정)은 이번 변경으로 근거 항목에서는 사라지지만, 업무 의미 지적의 일관성은 별도 측정 필요.

## 변경 파일

- `PRJ/backend/app/generation.py`: semantic_review 지시에 근거 연결·모의 ID 참조는 서버 검증이 확인하므로 지적하지 않는다는 문장 추가
- `PRJ/backend/app/planning_pipeline.py`: `semantic_issues`에 `pack_reference_only` 필터(구현 계획 대상 + 근거 연결 문구일 때만 제외, 후보에 implementation이 있을 때만)
- `PRJ/backend/app/draft_structure.py`: 시나리오 표 참조가 유일한 모의 표의 block_id면 표 ID로 보정, 노트 "검수 시나리오의 모의 표 연결"
- `PRJ/backend/tests/test_draft_checklist.py`, `test_draft_structure_recovery.py`: 필터 유지/제외 사례, 표 참조 보정·중복 시 미보정 테스트
- `PRJ/rules/backend.md`, `PRJ/docs/planning-simulation.md`: 의미 검토 범위 설명 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 서비스 DB(읽기) | studio_jobs usage/partial 조회 | 확인 | 원인 분석용 읽기 전용 조회, 쓰기 없음 |
| PRJ/ | `docker compose -p studio-semreview-test --profile test run --build --rm test uv run --frozen pytest -q` | 764 통과, 4 실패, 5 skip | 격리 tmpfs studio_test DB, mock 모드 |
| main worktree PRJ/ | 같은 명령(`-p studio-semreview-main`) | 762 통과, 같은 4 실패 | 실패 4건(test_attachments 1, test_native_ui 3)은 main에도 있는 기존 실패 |
| 오프라인 | 최근 첫 검토 결과 43건에 새 필터 정규식 적용 | blocking 84개 중 33개 제외, repair 회피 12/43(v12 6/16) | 프롬프트 지시 효과는 실제 모델 호출 없이 미확인 |

## 결과·인계

- 완료 내용: 근거 묶음을 의미 검토에 보내지 않고(B안), 근거 연결·모의 ID 오탐이 repair를 유발하지 않게 함. 실제 잘못된 표 참조 1유형은 코드 보정.
- 미확인: 실제 모델로 첫 검토 통과율·생성 시간 재측정(유료 호출, 승인 필요). 업무 의미 지적(미확정 정책 표기 등)으로 인한 repair는 그대로 남음.
- 기존 실패 4건(test_attachments 수정 횟수 409, test_native_ui 재게시 3건)은 이번 범위 밖.
