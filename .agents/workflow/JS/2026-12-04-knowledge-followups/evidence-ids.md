# API 명세: 입력에 없는 근거 ID 처리

- 날짜: 2026-12-04 (Asia/Seoul)
- 브랜치: `feat/knowledge-followup-evidence-ids` (`origin/feat/knowledge-retrieval-api-spec-pack`, PR #49 위)
- 담당 팀원: JS
- 참여 AI 에이전트: Claude(dev-opus) — 조사·구현·검증
- 상위 기록: [PR3 기록](../2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md). README는 수정하지 않는다.

## 목표·완료 조건

- 모델이 입력(기본 근거 + 근거 묶음)에 없는 근거 ID를 인용해도 명세 전체가 `ApiSpecError`로 실패하지 않는다. 추가 모델 호출 없음.
- 그 ID만 해당 endpoint에서 제거하고 endpoint를 미확인으로 다룬다. 제거 사실(endpoint id, 원래 ID)을 결과에 저장하고, 개발자 응답은 `_public_result` 규칙(위치를 찾을 수 없는 ID는 내보내지 않음)을 따른다.
- reuse/modify가 근거 없이 남는 경우, 모든 endpoint가 미확인이 되는 경우의 처리를 정한다.
- 기획 단계의 같은 문제는 조사만 한다.

## 확인한 사실

- 실패 지점: `api_spec_schema.validate_api_spec`의 인용 검사. 기존 메시지 하나("cites evidence that is not in the fixed excerpts")가 (a) 없는 ID, (b) 있는 ID의 인용문 불일치를 함께 가리켰다.
- 저장된 실패 기록(`PRJ/.research/knowledge-retrieval/raw/pr3-live-realworld-v2-2026-12-04.json` 4건, `pr3-live-realworld-2026-12-03.json` 4건, `pr3-live-2026-12-03.json` 1건)에는 오류 종류·메시지·토큰만 있고 모델 출력이 없다(코드 원문 비저장 원칙). 따라서 (a)/(b) 중 무엇이었는지 알 수 없고, 저장 출력으로 무료 재처리하는 것은 **불가능**하다.
- 기존 계약: 경로 확인 상태 `confirmed/unconfirmed`와 이유, `final_decision`은 `none` 결정에 미확인 reuse가 있으면 `undetermined`. `verify_routes`와 `_public_result`는 이미 없는 ID를 무시한다.

## 결정

1. 제거 대상은 reuse/modify의 **없는 ID 인용만**이다. 있는 ID의 인용문 불일치와 create의 근거 인용은 기존처럼 형식 오류다(메시지를 "quotes text that is not in the cited excerpt"로 분리해 다음 측정에서 구분 가능). 근거: 과제 범위가 "입력에 없는 근거 ID"이고, 인용문 위조는 모델이 본 발췌를 잘못 옮긴 것이라 근거 자체를 믿을 수 없다.
2. `validate_api_spec`이 제거하고 `{endpoint id: [원래 ID]}`를 반환한다. 인용이 모두 사라져도 "requires evidence" 오류를 내지 않는다(제거로 비었을 때만).
3. `_verified`가 해당 endpoint를 `unconfirmed`·`unknown_evidence`로 둔다. 남은 인용으로 경로가 확인되더라도 미확인이다(보수적: 근거를 지어낸 판단).
4. AI의 `action`·`decision`은 바꾸지 않는다. 최종 판단은 기존 규칙(`none` + 미확인 reuse → `undetermined`)을 그대로 쓰고, **모든 endpoint가 `unknown_evidence`**(새 API 없음)이면 최종 `undetermined`(고정 이유 문구)다. create가 하나라도 있으면 `changes`는 유지한다(새 API가 필요하다는 판단은 기존 근거와 무관).
5. 저장: `result.unknown_evidence=[{endpoint_id, evidence_ids}]`(제거가 있을 때만). 개발자 응답: `[{endpoint_id, count}]`. 프롬프트·확인기 버전은 바꾸지 않았다(모델 입력 동일, 새 이유는 확인기가 아닌 서버가 붙임).
6. 대안(재시도 호출, 명세 전체 실패 유지)은 과제 조건(추가 호출 없음)과 맞지 않아 택하지 않았다.

## 변경

- `PRJ/backend/app/api_spec_schema.py`: 없는 ID 제거·반환, 인용문 불일치 메시지 분리.
- `PRJ/backend/app/api_specs.py`: `_verified(..., unknown)`, `UNKNOWN_EVIDENCE_REASON`, `_public_result`의 개수 축약.
- `PRJ/scripts/knowledge_retrieval/api_spec_pack_eval.py`: 제품과 같은 경로로 호출, 실행별 `unknown_evidence`(endpoint별 개수) 기록. 요약 `reasons`에 `unknown_evidence`가 자동 집계된다.
- 프론트: `types.ts`(`unknown_evidence`), `ApiSpecView.tsx`(이유가 `unknown_evidence`면 한 줄 안내), E2E `shared-api-spec.spec.ts` 사례 추가.
- 문서: `docs/spec/README.md`(API 경로 확인 결과), `rules/backend.md`, `rules/frontend.md`.

## 기획 단계 조사(수정하지 않음)

- `planning.validate_evidence`(`planning_pipeline.prepare`의 policy_extract·policy_check 뒤): 정책 근거의 메시지/코드 ID가 없거나 인용문이 다르면 `RuntimeError` → 업무 대화 job 전체 실패. 같은 종류의 문제다(사용자에게는 "업무 정책의 원문 근거를 확인할 수 없습니다."). `call`이 검증 전에 모델 결과를 `partial`에 저장하지만, 검증 실패는 같은 처리 안에서 job을 `failed`로 끝내므로 저장된 결과가 재사용되지는 않는다(정적 확인). 영향 범위: 코드 근거가 있는 업무 대화 job의 정책 추출·정책 확인 단계 전체.
- `source_review.source_issues`: 구현 지침의 없는 근거 ID는 blocking issue(job은 완료, 승인 차단). 실패는 아니다.
- `role_reviews.validate_evidence`: 근거 대상은 기획 항목이며 `ReviewError` → 해당 역할만 재시도. 코드 근거 문제와 다르다.

## 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-evidence-ids-test --profile test run --build --rm test` | 477 passed, 4 skipped(opt-in Graphify) | mock, 격리 DB |
| PRJ/backend | `uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 24 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | `sh scripts/e2e.sh tests/shared-api-spec.spec.ts` | 11 passed(새 사례 "서버가 지어낸 근거를 제외한 항목만 안내한다" 포함. 첫 실행은 기존 사례에 미확인 항목을 더해 라벨 중복으로 실패 → 별도 테스트로 분리) | mock, 격리 Compose |
| PRJ/backend | `api_spec_pack_eval.py --dry-run`(격리 pgvector 127.0.0.1:54371, 실제 Graphify·Ollama) | preflight 통과(확인 가능 경로 19, 확인 불가 기대 경로 0), 모델 호출 0 | 실측, 무료 |
| — | opt-in Graphify 테스트(`STUDIO_TEST_GRAPHIFY`) | 미실행(변경 범위와 무관한 source_knowledge 테스트) | — |
| — | 저장 실패 출력 재처리 | 불가(모델 출력 미저장) | — |
| — | 유료 재측정 20회 | 미실행(메인 세션 승인 대상) | — |

신규 테스트: `test_api_spec_schema.py`(제거·반환 4조합, 변화 없음, 인용문 불일치·create 인용은 여전히 오류, `_verified`의 미확인 처리·전체 미확인 시 `undetermined`·create 있으면 `changes` 유지), `test_api_specs.py::test_unknown_evidence_completes_with_unconfirmed_endpoint`(worker 완료, usage 보존, 저장 ID·인용문 처리, 개발자 응답에 원래 ID 없음).

## 인계·남은 질문

1. 실패 해소의 실측 확인은 유료 재측정이 필요하다(호출 20회 = 5 케이스 × 2 조건 × 2 반복). 결과에서 `failed_runs`와 `reasons.unknown_evidence`, 그리고 남은 실패의 `error_detail`이 "quotes text…"인지 보면 (a)/(b) 비율을 알 수 있다.
2. ~~인용문 불일치(b)도 같은 방식으로 완화할지~~ → Q51로 적용(아래).
3. ~~기획 단계에 같은 완화를 적용할지~~ → Q52로 적용(아래).

## 유료 재측정 결과 (메인 세션 실행, 2026-12-04)

- 원본: `PRJ/.research/knowledge-retrieval/evidence-ids-live/api-spec-pack-2026-12-04T004427+0000.json`(Git 제외). realworld @ ee17e31, openai/gpt-6-luna, `api_spec.v1`, 20회.
- baseline: 실패 0/10, route 통과 18/18, 기대 경로 재현 0.500, create 16, 토큰 136,586.
- pack: 실패 1/10(tag-explore pack 반복 0: `api-favorite-article quotes text that is not in the cited excerpt` = 인용문 불일치), route 통과 28/28, 기대 경로 재현 0.778, create 4, 토큰 184,521.
- `unknown_evidence` 발생 0건: 이번 실행에서는 ID 환각이 없어 새 처리가 live에서 **실행되지 않았다**. 새 처리는 단위·통합 테스트로만 검증됐다.
- 분리한 오류 메시지 덕분에 남은 실패가 인용문 불일치임을 확인했다 → 아래 Q51로 같은 방식 적용.

## JS 승인 후속 (Q51·Q52)

### Q51: 인용문 불일치도 제거 + 미확인

- `validate_api_spec`은 `{"unknown_evidence": {...}, "quote_mismatch": {...}}`(endpoint id → 원래 ID)를 반환한다. 있는 ID인데 인용문이 발췌에 없거나 공백뿐이면 `quote_mismatch`로 제거한다. 처음부터 근거가 없는 reuse/modify와 근거를 인용한 create는 여전히 형식 오류다.
- `_verified(..., removed)`: 해당 항목은 이유별로 `unconfirmed`(둘 다면 `unknown_evidence`). 모든 항목이 제거 대상이면 최종 `undetermined`(`REMOVED_EVIDENCE_REASON`, 문구를 "고정 발췌와 맞지 않는 근거만"으로 일반화). 결과에 `unknown_evidence`·`quote_mismatch`를 따로 저장하고, 개발자 응답은 개수만 반환한다.
- 평가 스크립트는 실행별 `removed_evidence`(이유 → endpoint → 개수)를 기록한다(이전 키 `unknown_evidence`를 대체).
- 프론트: `quote_mismatch` 타입과 한 줄 안내("AI가 인용한 문장이 코드 발췌와 달라 그 근거를 제외했습니다."), E2E 사례 확장.

### Q52: 기획 단계 적용

- `planning.validate_evidence`: 사용자 메시지·코드 근거 중 없는 ID(`unknown_evidence`)·원문에 없는 인용(`quote_mismatch`)을 제거한다. 근거가 모두 빠진 `confirmed` 정책은 `status=unresolved`, `origin=inference`로 낮춘다. 기존 규칙상 `inference`는 `confirmed`가 될 수 없어(planning.py·스키마 검사·business.v3 프롬프트) "추정 = 확인 필요"로 맞췄다. `unresolved`는 기존대로 경고("확인 필요")가 되고 승인을 막지 않는다.
- 범위 결정: 지시는 `existing_code`였지만 `user` 출처 확정 정책도 같은 규칙을 적용했다. 그러지 않으면 같은 원인으로 job이 계속 실패하고, 프롬프트의 "AI 제안을 사용자 확정으로 취급하지 않는다" 원칙과도 맞다. 확정이 아닌 정책은 근거만 빼고 상태·출처는 그대로 둔다. 출처 종류 불일치(user에 code 근거 등)와 원래부터 근거 없는 확정 정책은 기존처럼 실패한다.
- 기록: 반환값(정책 ID, 근거 kind·ID·이유, 강등 여부; 인용문 없음)을 `planning_pipeline.record_removed`가 `partial.policy_evidence_removed[단계 키]`(`policy_chunk_N`/`policy_check_N`)에 둔다. 재개 시에는 이미 정리된 checkpoint를 다시 검사해 빈 결과가 나오므로 기존 기록을 지우지 않는다.
- 동작 변경: 기존 테스트 `test_provenance_rejects_assistant_claim_and_removed_policy`는 assistant 메시지를 근거로 든 확정 정책이 실패하던 것을, 근거 제거 + `unresolved/inference` 강등으로 바꿔 검증한다.
- 문서: `docs/planning-simulation.md`, `rules/backend.md`, `docs/spec/README.md`, `rules/frontend.md`.

### Q51·Q52 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | 표준 백엔드 테스트(`studio-evidence-ids-test`) | 487 passed, 4 skipped(opt-in Graphify) | mock, 격리 DB |
| PRJ/backend | `check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| PRJ/backend | `pytest ../scripts/tests` | 24 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | `sh scripts/e2e.sh tests/shared-api-spec.spec.ts tests/business-journey.spec.ts` | 20 passed | mock, 격리 Compose |
| — | 유료 재측정(Q51 적용 후) | 미실행 | — |

신규·변경 테스트: `test_api_spec_schema.py`(이유별 제거 6조합×action, 한 항목에 두 이유, 미확인·전체 `undetermined`·create 유지), `test_api_specs.py::test_unbacked_evidence_completes_with_unconfirmed_endpoint`, `test_planning_pipeline.py`(제거·강등 단위, 미확정 정책 유지, 실패 유지 조건, job이 `waiting_review`까지 진행하고 `partial.policy_evidence_removed` 기록).

## JS 결정 (Q54·Q55)과 rebase

- Q54: `user` 출처 확정 정책까지 강등하는 범위 확장을 유지한다. PR 본문에도 명시한다.
- Q55: Q51 적용 후 유료 재측정은 생략한다. 근거: 인용 오류는 드물어 20회로 재현이 보장되지 않는다(직전 재측정에서 ID 환각 0건, 인용문 불일치 1건). 처리 자체는 단위·통합 테스트로 검증했고, 운영에서는 로그로 빈도를 확인한다.
- 운영 확인 수단: Q55의 "운영 로그로 확인"을 실제로 할 수 있도록 worker가 제거가 있을 때 `api_spec_evidence_removed project=… version=… quote_mismatch=N unknown_evidence=N`(개수만, ID·인용문 없음)을 WARNING으로 남기게 했다. 평가 스크립트의 실행 기록 키는 `removed_evidence`다. 기획 단계는 job `partial.policy_evidence_removed`로 확인한다(로그 없음).
- PR 순서(Q60): #49 ← graph-cache ← evidence-ids ← stage-packs. 이 브랜치를 로컬 `feat/knowledge-followup-graph-cache`(45bb7a0) 위로 rebase했다. 충돌 없음(graph-cache는 `repositories.py`·`source_knowledge.py`·`conftest.py`·`test_source_knowledge.py`·`rules/backend.md`의 다른 줄을 바꿈).

### rebase 후 검증 (45bb7a0 기준)

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| 루트 | `git diff --check feat/knowledge-followup-graph-cache` | 통과 | 정적 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | `sh scripts/e2e.sh tests/shared-api-spec.spec.ts tests/business-journey.spec.ts` | 20 passed | mock, 격리 Compose |
| PRJ/ | 표준 백엔드 테스트(`studio-evidence-ids-test`) | 489 passed, 4 skipped(opt-in Graphify) (로그 추가 후 재실행) | mock, 격리 DB |
| PRJ/backend | `APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | mock |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 24 passed | 단위 |
| — | opt-in Graphify·전체 E2E·유료 재측정 | 미실행(무관 범위·Q55) | — |

## gpt-reviewer 리뷰 반영 (e23ddd9 위 rebase 후)

- rebase: `feat/knowledge-followup-graph-cache` 최신 e23ddd9(origin) 위로 다시 rebase했다. 충돌 없음.
- 반영 내용과 회귀 테스트는 [PR 본문](pr-evidence-ids-body.md#리뷰-반영-gpt-reviewer)의 표에 정리했다. 요약:
  - 제거 ID·8자 이상 인용문을 저장 전에 명세 자유 텍스트에서 가린다. 8자 기준은 짧은 인용이 일반 단어를 가리지 않게 하려는 값이다.
  - 강등된 대체안은 대체를 무효로 하고 대체된 정책을 이전 상태로 복원한다.
  - 출처 규칙은 제거 전에 검사한다. 정책 검사·정리는 체크포인트 저장 전에 하고, 원본 그대로 저장된 옛 체크포인트는 재개 때 정리한다.
  - `check_contracts.py`는 예시 명세의 제거를 오류로 본다. 판단 이유 문구를 바꿨고, 공백뿐인 정책 인용도 제거한다.
- 주의: 작성자 조회(`GET /api/projects/{id}`)는 job 행 전체를 반환하므로 `partial.policy_evidence_removed`(ID·이유, 인용문 없음)가 작성자에게 보인다. 기존 partial 노출 범위와 같다.

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | 표준 백엔드 테스트 | 496 passed, 4 skipped | mock, 격리 DB |
| PRJ/backend | `check_contracts.py`(mock) | 통과 | mock |
| PRJ/backend | `pytest ../scripts/tests -q` | 24 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | E2E `shared-api-spec`·`business-journey` | 20 passed | mock, 격리 Compose |
| 루트 | `git diff --check` | 통과 | 정적 |
