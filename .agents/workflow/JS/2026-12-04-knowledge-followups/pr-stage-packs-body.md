# PR: 구현 계획·역할 검토에 단계별 코드 근거 묶음 추가 (구현 계획만 기본 on)

- 브랜치: `feat/knowledge-followup-stage-packs` → 대상 `feat/knowledge-followup-evidence-ids`(684f6ba, PR #51). PR 순서: #49 ← #50 graph-cache ← #51 evidence-ids ← 이 PR. 앞 PR이 병합되면 대상을 바꾼다.
- 작업 기록: [stage-packs.md](stage-packs.md)

## 요약

API 명세에만 있던 추가 코드 근거 묶음을 구현 계획 단계와 역할 검토에도 둔다. 검색기·상한·fallback·고정 대조는 `api_spec_evidence`를 그대로 쓰고, 질의와 버전만 바꾼다. 사전 등록한 유료 측정 결과에 따라 플래그를 나눴다. 구현 계획 `IMPLEMENTATION_EVIDENCE_PACK`은 기본 true, 역할 검토 `REVIEW_EVIDENCE_PACK`은 기본 false다(Q61).

## 변경

- 구현 계획 묶음(`stage_evidence.py`, `worker.py`)
  - 같은 job이 만든 요구사항·기능·흐름으로 기능별 질의를 만든다. 묶음 `implementation_pack.v1`(최대 20개, 16,000 bytes, 파일당 3개, 기본 근거 ID와 겹치지 않음)을 job `partial`에 checkpoint한다. 이후 초안·확정본 snapshot의 `implementation_evidence`로 저장한다.
  - 한 번 저장한 묶음은 바뀌지 않는다. 변경·삭제나 다른 버전의 묶음은 `source_issues`에서 blocking으로 막고, 직접 편집하면 422를 반환한다. revise/repair job은 묶음을 새로 만들지 않는다(Q59).
  - 임베딩은 DB 트랜잭션 밖에서 한다. 저장 전에 `fixed`로 고정 스냅샷과 대조한다.
- 역할 검토 묶음(`role_reviews.py`, migration `012`)
  - 질의는 기능 질의와 구현 작업별 질의(설명·기존·신규 대상)다. 묶음 `review_pack.v1`을 `studio_reviews.evidence_pack`에 한 번 저장하며, 이후 변경은 트리거가 막는다. snapshot hash의 의미는 그대로 둔다.
  - 저장된 묶음이 고정 기준과 맞지 않으면 모델을 호출하지 않는다. 대기 중인 역할은 고정 문구로 `failed` 처리한다(Q56).
  - 조회 응답의 묶음 인용은 인용문 대신 위치(`path`·줄)로 바꾸고 `evidence_locations`를 추가한다. 화면에서는 "검토 추가 근거 위치"로 이동할 수 있다(Q58).
- 직접 편집 snapshot에 `implementation_evidence` 키가 없으면(묶음 이전 revision 복원) 현재 묶음을 붙인다. 명시적 `null`이나 다른 묶음은 422다. 구현 묶음을 기본 on으로 바꾸면서 드러난 복원 422를 고친 것이다.
- 근거 ID 검증은 기본 근거 ∪ 묶음 기준이다. API 명세는 구현 묶음을 기본 근거로 취급한다(`with_implementation`).
- 동의 범위: `plan+stage_packs.v2`(현재 `CONSENT_SCOPE`)로 올린다. v2 프로젝트만 구현·검토 묶음을 쓴다. `plan+api_spec_pack.v1`은 API 명세 묶음만, 이전 범위(NULL)는 기본 근거만 쓴다. 409·fingerprint 규칙은 기존과 같다. 동의 문구는 범위별로 하나로 합친 문장을 쓴다. v2 문구에는 코드 발췌와 AI가 작성한 구현 계획·검토 결과가 같은 공급자의 이후 단계 호출에 포함될 수 있다는 문장이 있다(Q64). v2 문구는 역할 검토 발췌 전송을 포함하므로, 검토 묶음이 꺼진 동안에는 실제 동작보다 넓다(미래 사용 포괄, 의도된 결정).
- 계약·문서: `snapshot.schema.json`, `openapi.json`(`EvidencePack`), `docs/spec/README.md`, `rules/backend.md`·`frontend.md`·`infra.md`, `PRJ/README.md`(012 적용 순서), `.env.example`.
- 평가 하네스: `scripts/knowledge_retrieval/stage_pack_eval.py`(preflight, `--dry-run`)와 기대 파일 `stage_pack_cases_realworld.json`.

## #51 근거 제거 규칙과의 관계 (rebase 후 확인)

- API 명세: `validate_api_spec`는 기본 근거 ∪ 구현 묶음 ∪ API 명세 묶음을 입력으로 받는다. 구현 묶음 ID 인용은 유지된다. 없는 ID는 `unknown_evidence`, 인용문 불일치는 `quote_mismatch`로 제거된다.
- 업무 정책: 리뷰 반영 후 worker는 정책 단계에 기본 근거만 넘긴다. 정책에서 묶음 ID를 인용하면 `unknown_evidence`로 제거된다.
- 두 동작은 `test_removal_rules_treat_the_implementation_pack_as_given_evidence`로 고정했다.
- **차이(고치지 않음):** `role_reviews.validate_evidence`는 여전히 전체 실패 방식이다. 지적 하나의 근거라도 없는 ID이거나 인용문이 맞지 않으면 그 역할 출력 전체가 `ReviewError`가 되고 역할 재시도로 넘어간다. 검토 묶음 근거도 같은 규칙을 따른다. 제거 방식으로 맞출지는 별도 결정이 필요하다.

## 측정 (2026-12-04, live, 70회)

- 실행: 2026-12-04 메인 세션, 70회(구현 계획 20 + 역할 검토 50), 모델 호출 실패 0회, 토큰 합계 약 1.19M. 결과 파일은 `PRJ/.research/knowledge-retrieval/stage-pack-2026-12-04T035844+0000.json`이고 Git에서 제외된다.

| 단계 | 지표 | baseline | pack |
| --- | --- | --- | --- |
| 구현 계획(각 10회) | 기대 파일 재현율(주) | 0.826 (38/46) | **0.891** (41/46) |
| | 대상 정밀도 | 0.481 | 0.540 |
| | blocking 있는 실행 / blocking 건수 | 10 / 15 | 9 / **22** |
| | 근거 없는 작업 / 묶음 인용 작업 | 0 / 0 | 2 / 18 |
| | 토큰 | 151k | 199k |
| 역할 검토(각 25회) | 코드 근거 지적 비율(주) | 0.100 (8/80) | **0.211** (19/90) |
| | 인용 유효율(`validate_evidence` 통과 출력) | 0.84 (21/25) | **0.60** (15/25) |
| | 유효 근거 항목 비율 | 0.971 | 0.880 |
| | 검토 묶음 인용 지적 | 0 | 4 |
| | 토큰 | 388k | 454k |

- 사전 등록 판정:
  - **구현 계획은 통과.** 재현율이 올랐고(pack > baseline), blocking 실행 수도 9 ≤ 10이다.
  - **역할 검토는 미달.** 코드 근거 지적 비율은 올랐지만 인용 유효율이 0.60으로 baseline 0.84보다 낮다.
- 검토 미달 원인: `role_reviews.validate_evidence`가 전체 실패 방식이다. 인용 하나만 틀려도 그 역할 출력 전체가 실패한다. 묶음이 근거를 늘리면 인용 수(173 → 191)와 틀린 인용(5 → 23)이 함께 늘어, 출력 단위 유효율이 떨어졌다. #51처럼 틀린 인용만 제거하는 방식이면 판정이 달라질 수 있지만, 이번 측정으로는 확인하지 않았다(Q62 재측정 예정).
- 주의(blocking 건수 증가): blocking 실행 수는 줄었지만 건수는 15 → 22로 늘었다.
  - 근거 ID 불일치("이 코드 스냅샷에 없는 근거 ID", 적용 목록 포함)가 2 → 7건으로 늘었다.
  - 요구사항·수용 기준 ID 불일치가 3 → 6건으로 늘었다.
  - 근거 없는 작업도 0 → 2개가 생겼다.
  - 묶음으로 입력이 길어지면서 ID를 잘못 옮겨 적는 경우가 늘어난 것으로 보인다(추정). 기본 on 이후 승인 차단 빈도를 지켜봐야 한다.
- 천장 효과: 기대 파일 23개 중 20개가 이미 기본 근거에 있다. 묶음이 새 파일을 더하는 기획은 article-draft 하나뿐이다. 재현율 향상 폭(+0.065)은 이 조건에서 나온 값이라 다른 저장소에 일반화하기 어렵다.

- 사전 등록과 dry-run 내용은 [stage-packs.md](stage-packs.md)에 있다.

## 리뷰 반영 (gpt-reviewer, 3005d66)

| 지적 | 반영 | 회귀 테스트 (`test_stage_evidence.py`) |
| --- | --- | --- |
| P1 동의 문구 밖 모델 호출(discuss·정책·수정·보정 등)에 구현 묶음 원문 병합 | worker 공통 context는 기본 근거만 쓴다. 묶음은 `implementation` 단계 호출에만, 동의 범위 v2일 때만 붙인다. 정책 근거 검사도 기본 근거 기준이 됐다. | `test_only_the_implementation_stage_sends_the_pack`(생성 각 단계와 revise), `test_removal_rules_…`(정책 쪽 기대 변경) |
| P1 롤백으로 묶음이 빠진 수정안 승인 / 이전 검토 API가 저장된 인용문 반환 | 승인 시 수정안에 키가 없으면 현재 확정본의 묶음을 붙인다. 역할 결과를 저장할 때 묶음 인용문을 위치로 바꾸고 자유 텍스트의 복사본은 가린다(`conceal`). 이전 API로 조회해도 원문이 없다. README 롤백 안내를 고쳤다. | `test_approval_keeps_the_pack_of_a_proposal_written_without_it`, `test_review_results_are_stored_without_pack_quotes_and_mask_copies` |
| P2 모델 전송·공유 조회 직전 v2 범위 재확인 | `stage_evidence.allowed`. `base`·`with_implementation`·`evidence_items`가 범위를 받는다(API 명세 처리·조회, 검토 입력·검증·조회, worker 구현 단계). | `test_an_older_scope_never_sends_or_counts_the_implementation_pack`, `test_model_input_sends_each_excerpt_once`(V1 범위 추가) |
| P2 손상 묶음 500·무한 running, 사라진 ID의 원문 노출 | `well_formed`(EvidencePack 형식·버전)을 `usable` 앞에 둔다. 손상 묶음은 고정 문구 실패. 조회는 기획 항목·기본 근거 밖 ID 인용을 모두 원문 없이 내보낸다. | `test_a_damaged_pack_fails_once_and_retry_starts_a_new_review`, `test_a_cited_id_outside_the_plan_and_pack_shows_no_quote` |
| P2 묶음 사용 여부를 첫 호출 전에 고정 | 검토: 시도가 있는 검토에는 묶음을 새로 만들지 않는다. 구현: 구현 단계 결과가 checkpoint돼 있으면 만들지 않는다. | `test_a_review_that_ran_without_a_pack_never_gains_one`, `test_a_checkpointed_implementation_never_gains_a_pack` |
| P2 자유 텍스트의 묶음 인용문 | 검토는 `conceal`, API 명세 개발자 응답은 인용한 원문(8자 이상)을 #51의 `_mask`로 `[제외된 근거]` 처리한다. 개발자 응답은 원래 인용문을 내보내지 않으므로 기본 근거 인용문도 같이 가린다(지적보다 넓음). | `test_review_results_…`, `test_api_spec_view_masks_quotes_copied_into_free_text` |
| P2 PACK_MISMATCH 후 재검토 경로 | 그 역할을 재시도하면 기존 검토의 `target_key`를 `…:replaced:<id>`로 바꿔 보존하고, 같은 대상의 새 검토를 만들어 돌려준다(`main.create_review`로 생성 공통화). 고정 문구도 이 동작에 맞게 바꿨다. | `test_a_damaged_pack_fails_once_and_retry_starts_a_new_review` |
| P3 설정 검증을 묶음 생성 앞으로 | `process_review`가 고정 모델 설정을 먼저 비교한다. 다르면 묶음을 만들지 않는다(역할은 기존처럼 설정 변경으로 실패). | `test_a_changed_model_setting_builds_no_review_pack` |
| P3 트리거 존재 확인 | `tgrelid='studio_reviews'::regclass` 조건 추가 | 전체 테스트(마이그레이션 적용) |

- 변이 확인: 위 수정을 하나씩 되돌리면 해당 회귀 테스트가 실패했다(10건).
- 구버전 웹 + 새 API: 키 없는 직접 편집·복원(기존 `test_restoring_…`)과 키 없는 수정안 승인으로 확인했다. 이전 화면에서 위치만 있는 검토 근거는 인용문이 비어 보인다(README에 기록).
- 고치지 않은 것: `role_reviews.validate_evidence`의 전체 실패 방식(지시대로 보고만 함).

## 재리뷰 반영 (gpt-reviewer, dd560f1)

| 지적 | 반영 | 회귀 테스트 (`test_stage_evidence.py`) |
| --- | --- | --- |
| P1 experience·semantic_review 입력 후보에 구현 묶음 원문 | 저장용 후보는 그대로 두고, 두 모델 입력에서만 `implementation_evidence`를 뺀다(`planning_pipeline.model_candidate`). 모델 입력 지점 전수 점검: `generation.generate`(worker·pipeline 모든 단계), `api_specs.generate_api_spec`(`INPUT_KEYS` + 구현 + 근거만), `role_reviews.run_agent`(키 제외)에서 그 밖의 경로는 없다. | `test_only_the_implementation_stage_sends_the_pack`: 모든 모델 입력 직렬화에서 묶음 ID·키를 찾는다. 구현 단계만 허용하며 experience·semantic_review 포함, revise도 검사 |
| P2 검토 자유 텍스트 가림 기준 | 검증된 검토 묶음 발췌 전체와 각 줄(인용하지 않은 발췌 포함), 그리고 인용문을 공백 차이 무시로 가린다(`stage_evidence.mask`). 공백을 줄여 8자 미만인 조각은 기존 정책대로 남긴다. | `test_review_results_are_stored_without_pack_quotes_and_mask_copies`(미인용 발췌 줄, 공백 변형, 짧은 조각 유지) |
| P2 개발자 응답 `verification.reason` | 같은 가림을 응답 전체(명세 자유 텍스트 + verification)에 적용한다. 기준은 인용문과 조회 시 확인된 발췌(기본·구현·명세 묶음)다. | `test_api_spec_view_masks_quotes_copied_into_free_text` |
| P2 묶음 미사용 결정 저장 | 첫 구현 호출 전에 `partial.implementation_evidence`를 묶음 또는 `null`로 저장한다. 재시작 때 플래그가 바뀌어도 결정을 유지한다. | `test_no_pack_decision_is_stored_before_the_first_implementation_call` |
| P2 교체된 검토 ID 재전송 | `target_key`가 교체된 검토이면 원래 키의 현재 검토를 돌려준다. 새 보존 키·새 검토를 만들지 않는다. | `test_a_damaged_pack_fails_once_and_retry_starts_a_new_review`(재전송, 검토 2건 유지) |
| P2 JSONB null과 SQL NULL | `evidence_pack IS NOT NULL AS has_pack`으로 저장 여부를 SQL에서 판단한다. JSON `null`은 손상으로 보아 `PACK_MISMATCH`이며 다시 만들지 않는다. | `test_a_stored_json_null_review_pack_is_damaged` |
| P2 확정본 구현 묶음 손상 | `stage_evidence.implementation`이 병합 전에 형식·버전을 확인한다. 손상이면 `DamagedPack` 고정 문구로 처리한다: 검토 시작 422, worker job `failed`, API 명세 `failed`, 명세 조회 409, 기존 검토 조회는 묶음 없이 처리. | `test_a_damaged_implementation_pack_is_never_merged` |

- 변이 확인: 수정을 하나씩 되돌리면 해당 테스트가 실패했다(9건, JSON null은 판단 조건을 바꿔 확인).
- 가림 정규식은 공백만 정규화하므로, 복사본 끝의 줄바꿈 같은 앞뒤 공백은 남을 수 있다(테스트에 명시).

## 3차 리뷰 반영 (gpt-reviewer, b9d5a09)

| 지적 | 반영 | 회귀 테스트 (`test_stage_evidence.py`) |
| --- | --- | --- |
| P1 다른 snapshot·변조된 정상 형식 구현 묶음이 모델로 감 | `stage_evidence.implementation(snapshot, code)`: 형식·버전 외에 snapshot_id·hash를 항상 확인한다. 모델 전송 직전(worker 구현 단계, API 명세, 검토 처리)에는 각 발췌를 고정 코드와 대조(`fixed`)한다. 불일치면 `DamagedPack`. | `test_a_foreign_or_altered_implementation_pack_never_reaches_a_model`(변조 발췌: 명세·검토·생성 모두 모델 호출 전 실패, 다른 snapshot: 검토 시작 422) |
| P1 구현 모델이 자유 텍스트에 복사한 묶음 발췌가 experience·semantic_review 입력에 남음 | `without_pack`: 묶음을 빼고 구현 계획 자유 텍스트(`IMPLEMENTATION_TEXT`)의 묶음 발췌(전체·줄)를 가린다. pipeline 후보, worker의 기획 context, repair 입력에 적용하며 저장본은 그대로 둔다. | `test_pack_excerpts_copied_into_the_plan_are_masked_for_later_models` |
| P1 기획 항목 ID와 검토 묶음 ID가 같으면 원문 저장·반환 | 분류에서 검토 묶음 ID가 우선한다(저장·조회 모두 위치만). 새 검토 묶음은 기획 항목·기본 근거 ID와 겹치는 발췌를 빼고 hash를 다시 계산한다. | `test_a_review_pack_id_wins_over_a_plan_item_with_the_same_id` |
| P2 `{}`·`[]`·`false` 손상값이 검증을 건너뜀 | `implementation`은 `None`만 "묶음 없음"으로 본다. `with_implementation`도 진위 판정 대신 이 검사를 거친다. | `test_a_falsy_implementation_pack_is_damaged`(5개 값) |
| P2 가림이 status·severity 같은 열거값까지 바꿈 | `mask(value, needles, fields)`는 지정한 자유 텍스트 필드만 바꾼다. 검토는 `REVIEW_TEXT`, 명세는 `SPEC_TEXT`와 `verification.reason`만 대상이다. 항목별 `reason` 코드·`status`·`severity`·ID·경로는 바꾸지 않는다. | `test_masking_changes_free_text_fields_only` |

- 변이 확인: 수정을 하나씩 되돌리면 해당 테스트가 실패했다.

## 4차 리뷰 반영 (gpt-reviewer, f93ac09) — JS 결정 Q64

| 지적 | 처리 | 회귀 테스트 |
| --- | --- | --- |
| P1 2건: 부분 발췌 복사가 동의 밖 단계 모델·응답으로 감 | Q64에 따라 문구 변경으로 처리한다. 문자열 가림은 더 넓히지 않는다. v2 동의 문구에 "코드 발췌와, 이를 바탕으로 AI가 작성한 구현 계획·검토 결과는 같은 AI 공급자의 이후 단계 호출(기획 보강·검토·수정)에 포함될 수 있습니다."를 추가했다(mock 문구는 "…이후 단계(기획 보강·검토·수정)에 함께 사용될 수 있습니다."). 범위 버전 문자열은 `plan+stage_packs.v2` 그대로다(미배포). | E2E `source-planning.spec.ts` 게시 화면 문구 단언 갱신 |
| P2 고정 코드 조회 결과가 None이면 대조 생략(stage_evidence.py:45) | 코드를 넘기지 않은 경우(`SHAPE_ONLY`)와 조회 결과 None을 구분한다. None이면 손상으로 처리한다. | `test_a_missing_code_snapshot_fails_the_excerpt_check`(변이 확인) |
| P2 나머지 4건 | 아래 후속 작업으로 넘김 | — |

## 후속 작업

- 재개 작업의 falsy 손상값(worker.py:126): job `partial.implementation_evidence`에 `null`이 아닌 falsy 손상값이 있으면 묶음 없음으로 처리된다.
- 이전 동의 범위로 복구된 데이터의 복사 원문(role_reviews.py:210, api_specs.py:84): 범위가 v2가 아니어도 구현 계획 자유 텍스트에 복사된 묶음 발췌는 검토·API 명세 모델 입력에 남는다.
- 검토 묶음이 손상되면 ID가 겹치는 인용이 반환됨(role_reviews.py:292): 저장된 검토 묶음이 형식 검사에 실패하면 묶음 ID를 알 수 없다. 그래서 기획 항목과 ID가 같은 이전 인용의 원문이 반환될 수 있다(새 코드가 저장한 결과는 이미 위치만 있음).
- 수정·보정 결과에 `[제외된 근거]` 저장(worker.py:268): 가린 입력을 받은 revise·repair 모델이 그 표시를 그대로 옮겨 쓰면 저장본에 남는다.
- 부분 발췌 복사: Q64로 문구 고지 처리했다. 문자열 가림은 공개 응답의 인용문·발췌 전체·줄 단위와 동의 범위가 다른 데이터까지만 한다.

## 검증 (2026-12-04, 684f6ba 위 rebase, Q61·Q64·리뷰 1~4차 반영 후)

| 변경 범위 | 명령 | 결과 | 환경 |
| --- | --- | --- | --- |
| 백엔드·worker·migration | `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 538 passed, 4 skipped(opt-in) | mock, 격리 DB |
| 백엔드 opt-in | 전체 `uv run --frozen pytest -q`(격리 pgvector 54372, `STUDIO_TEST_GRAPHIFY`) | 542 passed | 실제 Graphify·pgvector |
| 계약 | `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)` | 4 contracts, 4 examples 통과 | mock |
| 평가 스크립트 | `uv run --frozen pytest ../scripts/tests -q` | 31 passed | 단위 |
| 프런트엔드 | `(cd PRJ/frontend && npm run build)` | 통과 | 빌드 |
| UI·API 연동 | `sh scripts/e2e.sh`(구현 묶음 기본 on) | 121 passed | mock AI, 격리 Compose |
| 역할 검토 화면 | `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 10 passed | mock AI, 격리 Compose |
| 측정 | `stage_pack_eval.py` dry-run 후 live 70회(메인 세션) | 위 측정 표 | 격리 DB 54373 |

- 회귀 테스트(`test_stage_evidence.py`):
  - 기본값: 구현 on, 검토 off.
  - 단계별 플래그·동의 범위 조건.
  - 묶음 이전 revision 복원 시 묶음 유지(수정을 되돌리면 실패함을 확인).
  - 근거 제거 규칙과의 관계, 변조 묶음 실패, 위치 노출.
- E2E 실행 중 구현 묶음이 실제로 만들어졌는지는 로그를 남기지 않아 확인하지 못했다.
- 미실행 항목:
  - 검토 묶음 on 재측정: Q62 예정.
  - live AI E2E: 유료 호출이 필요하다.
  - 서비스 DB 012 적용: 서비스 DB에 손대지 않는다는 지시에 따랐다.
- 화면: 동의 문구와 검토 근거 위치 버튼·목록이 추가된다. E2E가 문구와 이동을 확인한다. 스크린샷은 첨부하지 않았다.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
