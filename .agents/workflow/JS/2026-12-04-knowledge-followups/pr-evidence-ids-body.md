# PR: API 명세·기획 근거의 입력 밖 인용을 실패 대신 제거

- 브랜치: `feat/knowledge-followup-evidence-ids` → 대상 `feat/knowledge-followup-graph-cache`(e23ddd9). PR 순서(Q60): #49 ← graph-cache ← evidence-ids ← stage-packs. 앞 PR이 병합되면 대상을 바꾼다.
- 작업 기록: [evidence-ids.md](evidence-ids.md)

## 요약

모델이 받은 고정 발췌·메시지로 뒷받침되지 않는 근거를 인용하면, 지금까지는 API 명세 전체(유료 측정 20회 중 4회)나 업무 대화 job 전체가 실패했다. 이 PR은 추가 모델 호출 없이 그 인용만 빼고, 판단을 "미확인/확인 필요"로 낮춘 뒤 계속 진행한다. 제거 사실은 결과에 남긴다.

## 변경

- API 명세(`api_spec_schema.py`, `api_specs.py`)
  - reuse/modify의 인용 중 입력에 없는 ID(`unknown_evidence`)와, 있는 ID지만 인용문이 발췌에 없는 경우(`quote_mismatch`)를 제거한다.
  - 해당 endpoint는 이유별로 `unconfirmed`가 되며, 남은 인용으로 경로가 맞아도 미확인이다. 두 이유가 함께 있으면 `unknown_evidence`로 표시한다.
  - AI의 `action`·`decision`은 바꾸지 않는다. 최종 판단은 기존 규칙을 따르고, 모든 endpoint가 제거 대상이면(새 API 없음) `undetermined`다.
  - 결과에 `unknown_evidence`·`quote_mismatch`(`[{endpoint_id, evidence_ids}]`)를 저장한다. 개발자 응답은 `[{endpoint_id, count}]`만 보낸다. worker 로그 `api_spec_evidence_removed`에는 이유별 개수만 남긴다.
  - 제거한 ID와 8자 이상 제거 인용문은 저장 전에 명세 자유 텍스트(요약·설명·가정 등)에서 `[제외된 근거]`로 가린다. 구조 값(ID·경로·메서드·필드 이름)은 바꾸지 않는다. 8자 미만은 일반 단어를 가릴 수 있어 두었다.
  - 전체 미확인일 때 판단 이유: "고정 발췌와 맞지 않는 인용이 있어 기존 API 판단을 확인할 수 없습니다."
  - create의 근거 인용과 처음부터 근거가 없는 reuse/modify는 기존처럼 형식 오류다. 프롬프트·확인기 버전은 바꾸지 않았다.
- 기획 단계(`planning.validate_evidence`, `planning_pipeline.py`)
  - 출처 규칙(확정 정책은 출처에 맞는 종류의 근거 필요, 추정은 확정 불가)을 모델 출력 그대로 **먼저** 검사한다. 어기면 기존처럼 실패한다(예: confirmed/existing_code에 message 근거만, confirmed/inference에 잘못된 인용).
  - 그 뒤 정책 추출·정책 확인에서 같은 두 경우(공백뿐인 인용 포함)의 근거를 제거하고 job을 계속 진행한다.
  - 근거가 모두 빠진 확정 정책은 `unresolved`/`inference`(확인 필요)로 낮춘다. 기존 규칙상 `inference`는 확정될 수 없다.
  - 강등된 정책의 대체(`replaces`)는 무효로 하고, 대체된 정책은 모델에 준 이전 상태로 되돌린다(`cancelled_replaces`·`restored` 기록).
  - 검사·정리는 체크포인트 저장 **전**에 한다(`planning_pipeline.call`의 `check`). 제거한 인용문은 job `partial`과 작성자 조회 응답에 남지 않는다. 이전에 원본 그대로 저장된 체크포인트도 재개 때 정리한다.
  - 제거·강등 기록은 job `partial.policy_evidence_removed[단계 키]`에 ID·이유·강등 여부만 남긴다.
  - **범위 확장(Q54, JS 승인):** 지시 범위는 `existing_code` 정책이었지만 `user` 출처 확정 정책에도 같은 강등을 적용한다. 그러지 않으면 같은 원인으로 job이 계속 실패한다. 그 결과 assistant 메시지를 근거로 든 확정 정책은 이제 실패하지 않고 강등된다(기존 테스트를 이 동작으로 변경).
  - 출처 종류 불일치와 원래부터 근거 없는 확정 정책은 기존처럼 실패한다.
- 프론트: `ApiSpecResult`에 `unknown_evidence`·`quote_mismatch` 타입을 추가했다. `ApiSpecView`는 해당 이유의 endpoint에 "그 근거를 제외했습니다" 안내 한 줄을 더한다.
- 계약 검사: `check_contracts.py`는 예시 명세에서 제거가 생기면 실패한다.
- 평가 하네스: `api_spec_pack_eval.py`가 제품과 같은 경로로 검증하고 실행별 `removed_evidence` 개수를 기록한다.
- 문서: `docs/spec/README.md`(API 경로 확인 결과), `docs/planning-simulation.md`, `rules/backend.md`, `rules/frontend.md`.

## 측정

- 근거: 직전 realworld 유료 측정(v2, 20회)에서 `ApiSpecError` 4건이 났다. 저장 기록에 모델 출력이 없어 무료 재처리는 불가능했다.
- 수정 1차 뒤 메인 세션의 유료 재측정(live, 20회, `openai`/`gpt-6-luna`):
  - baseline 실패 0, pack 실패 1(인용문 불일치). 기대 경로 재현 0.500 → 0.778, create 16 → 4, 토큰 136,586 / 184,521.
  - ID 환각은 0건이라 `unknown_evidence` 처리는 live에서 실행되지 않았다.
  - 남은 1건(인용문 불일치)을 Q51로 같은 방식에 포함했다.
- **Q51 적용 후 유료 재측정은 생략(Q55, JS 결정).** 이 오류는 드물어 20회로 재현이 보장되지 않는다. 처리는 단위·통합 테스트로 검증했고, 운영에서는 로그 `api_spec_evidence_removed`로 빈도를 확인한다.

## 리뷰 반영 (gpt-reviewer)

| 지적 | 반영 | 회귀 테스트 |
| --- | --- | --- |
| P2 제거 ID·인용문이 자유 텍스트로 공개됨 | 저장 전 `[제외된 근거]`로 가림 | `test_removed_ids_and_quotes_are_masked_in_free_text`, `test_unbacked_evidence_completes_with_unconfirmed_endpoint`(공개 응답) |
| P2 강등된 대체안이 확정 정책을 superseded로 만듦 | 대체 무효·이전 상태 복원·기록 | `test_downgraded_policy_cannot_supersede_a_confirmed_policy` |
| P2 출처 검사가 제거 뒤에 실행됨 | 제거 전 원래 출력으로 검사 | `test_provenance_rejects_assistant_claim_and_removed_policy` |
| P2 첫 체크포인트에 제거 대상 인용문 저장 | 저장 전 정리, 기록과 함께 저장 | `test_resumed_raw_checkpoint_is_cleaned_and_new_output_is_checked_before_storing`, `test_unbacked_policy_evidence_keeps_the_job_going`(작성자 조회) |
| P3 계약 예시의 제거 건수 무시 | 제거가 있으면 실패 | `check_contracts.py` 실행 |
| P3 판단 이유 문구 | "고정 발췌와 맞지 않는 인용이 있어…" | 기존 테스트(상수 사용) |
| 기존 결함: 공백뿐인 정책 인용 통과 | `quote_mismatch`로 제거 | `test_unbacked_policy_evidence_is_removed` |

## 검증 (2026-12-04, e23ddd9 위 rebase·리뷰 반영 후)

| 변경 범위 | 명령 | 결과 | 환경 |
| --- | --- | --- | --- |
| 문서 | `git diff --check feat/knowledge-followup-graph-cache`, 링크·경로 확인 | 통과 | 정적 |
| 프런트엔드 | `(cd PRJ/frontend && npm run build)` | 통과 | 빌드 |
| UI·API 연동 | `sh scripts/e2e.sh tests/shared-api-spec.spec.ts tests/business-journey.spec.ts` | 20 passed | mock AI, 격리 Compose |
| 백엔드·worker | `docker compose -p studio-evidence-ids-test --profile test run --build --rm test`(`make test`와 같은 테스트) | 496 passed, 4 skipped(opt-in Graphify) | mock, 격리 DB |
| 계약 | `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)` | 4 contracts, 4 examples 통과 | mock |
| 평가 스크립트 | `uv run --frozen pytest ../scripts/tests -q` | 24 passed | 단위 |

- 회귀 테스트: `test_api_spec_schema.py`(이유별 제거, 두 이유 동시, 미확인·전체 `undetermined`·create 유지, 여전히 오류인 경우), `test_api_specs.py::test_unbacked_evidence_completes_with_unconfirmed_endpoint`(worker 완료·usage 보존·저장·로그·개발자 응답에 원래 ID 없음), `test_planning_pipeline.py`(제거·강등·대체 무효 단위, 출처 선검사, 미확정 정책 유지, 체크포인트 저장 전 정리, job이 `waiting_review`까지 진행·partial 기록·작성자 조회에 인용문 없음), E2E `서버가 지어낸 근거를 제외한 항목만 안내한다`.
- 미실행:
  - 전체 E2E: API 명세·업무 흐름 두 파일만 실행했다.
  - opt-in Graphify 테스트: source_knowledge 범위라 이번 변경과 무관하다.
  - Q51 적용 후 유료 재측정: Q55로 생략했다.
  - live AI E2E: 유료.
  - 서비스 DB 적용: 마이그레이션 없음.
- 화면: 안내 문구 한 줄 추가뿐이라 스크린샷은 첨부하지 않았다. E2E가 해당 문구와 다른 미확인 항목에는 표시되지 않음을 확인한다.

## 기획 단계 영향 (참고)

- `source_review`의 없는 근거 ID는 이미 승인 차단 issue로 처리돼 job이 실패하지 않으므로 바꾸지 않았다.
- `role_reviews`는 기획 항목을 근거로 쓰고 역할별로 재시도하므로 바꾸지 않았다.
