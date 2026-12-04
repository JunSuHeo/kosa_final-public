# PR: 역할 검토의 근거 불일치를 역할 실패 대신 근거 제거로 처리하고 검토 묶음 기본 on (Q62)

- 브랜치: `feat/knowledge-followup-review-evidence-removal` → 대상 `feat/knowledge-followup-stage-packs`(PR #53). #53이 병합되면 대상을 바꾼다.
- 작업 기록: [review-evidence-removal.md](review-evidence-removal.md)

## 요약

`role_reviews.validate_evidence`는 지적 하나의 근거가 틀려도 역할 출력 전체를 실패시켰다. 이 방식이 #53 측정에서 검토 묶음의 인용 유효율을 0.84에서 0.60으로 떨어뜨렸다. 이 PR은 #51(업무 정책, API 명세)과 같은 규칙으로 맞춘다. 맞지 않는 근거만 제거하고 역할은 계속 진행한다. 재측정에서 사전 등록 기준을 모두 통과해 `REVIEW_EVIDENCE_PACK` 기본값을 true로 바꾼다(JS 결정).

## 변경

- 근거 검증(`backend/app/role_reviews.py`)
  - 지적의 근거 중 입력에 없는 ID(`unknown_evidence`)와 원문에 없거나 공백뿐인 인용(`quote_mismatch`)만 제거한다.
  - 제거 기록은 결과 `evidence_removed: [{finding, target_id, reason}]`에 남긴다. 인용문은 남기지 않는다.
  - 제거한 인용문은 기존 `stage_evidence.mask`로 자유 텍스트에서 `[제외된 근거]`로 가린다.
  - worker 로그 `role_review_evidence_removed`에는 이유별 개수만 남긴다.
  - 출력 형식 오류, 프롬프트 버전, 묶음 손상(`PACK_MISMATCH`)은 기존처럼 실패한다.
- 근거가 모두 빠진 지적
  - 심각도를 유지하고 `evidence: []`로 남긴다.
  - 화면은 "근거 없음" 한 줄로 표시한다.
  - 선택 근거: 역할 검토의 심각도는 승인 정책에 영향을 주지 않는다. 그래서 정책처럼 강등할 상태가 없고, 표시만 더하는 것이 가장 작은 변경이다. 기록에 자세히 적었다.
- 화면(`RoleReview.tsx`, `types.ts`): 지적마다 제외 안내 한 줄을 표시한다. 일부가 빠지면 개수를, 모두 빠지면 "근거 없음"을 보여 준다. ApiSpecView의 제외 안내와 같은 방식이다.
- 계약
  - 모델 출력 schema(`role-review.schema.json`)는 바꾸지 않았다.
  - `docs/spec/README.md`에 저장·조회 결과의 `evidence_removed`와 빈 근거를 적었다.
  - `rules/backend.md`·`frontend.md`를 갱신했다.
  - `check_contracts.py`: 예시 검토에서 근거가 제거되면 오류로 처리한다.
- 검토 묶음 기본 on: `config.py`, `.env.example`, `rules/backend.md`·`infra.md`, `docs/spec/README.md`, `PRJ/README.md`, 기본값 테스트. v2 동의 문구는 이미 역할 검토 발췌를 포함하므로 그대로 둔다. 이제 문구와 실제 동작이 일치한다.
- 측정 하네스(`stage_pack_eval.py`)
  - 지표 정의는 유지했다.
  - 인용 유효율(원래 정의: 제거 없이 통과한 출력 비율)과 완료율(새 운영 정의: 오류 없이 완료된 출력 비율)을 함께 기록한다.
  - 이유별 제거 건수와 제거 비율도 기록한다.
  - `--review-only`를 추가했다. 검토 대상 구현 계획(기획별 baseline 1회차)만 만든 뒤 역할 검토를 실행한다.

## 측정 (완료, 2026-12-04, live, 55회)

- 메인 세션이 `--review-only`로 실행했다. 구현 계획 5회(검토 대상)와 역할 검토 50회이며, 모델은 openai/gpt-6-luna, 호출 실패는 0회다. 결과 파일은 Git에서 제외된다.

| 역할 검토(조건별 25회) | baseline | pack |
| --- | --- | --- |
| 코드 근거 지적 비율(주) | 0.0933 | **0.1341** |
| 완료율 | 1.0 | 1.0 |
| 제거된 근거 항목 비율(`quote_mismatch`, `unknown_evidence` 0) | 0.0909 (14건) | 0.0492 (9건) |
| 인용 유효율(원래 정의) | 0.68 | 0.72 |
| 유효 근거 항목 비율 | 0.909 | 0.951 |
| 검토 묶음 인용 지적 | 0 | 2 |
| 토큰 | 386,314 | 457,943 (+18.5%) |

- 사전 등록 판정: 세 기준을 모두 통과했다. pack 비율이 baseline보다 높고, 완료율이 같거나 높고, 제거 비율이 15% 이하다. 원래 정의로도 통과다.
- 주의할 점이 세 가지 있다.
  - 향상 폭이 1차 측정(0.100 → 0.211)보다 작다. 검토 대상 구현 계획이 1차와 달라 두 측정을 직접 비교하지 않는다.
  - 표본이 작다.
  - 검토 묶음을 직접 인용한 지적은 2건뿐이다.

## 검증

| 범위 | 명령 | 결과 | 환경 |
| --- | --- | --- | --- |
| 백엔드·worker | `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 538 passed, 4 skipped(opt-in) | mock, 격리 DB |
| 백엔드 opt-in | 전체 `uv run --frozen pytest -q`(격리 pgvector 54372, `STUDIO_TEST_GRAPHIFY`) | 542 passed | 실제 Graphify·pgvector |
| 계약 | `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)` | 4 contracts, 4 examples 통과 | mock |
| 평가 스크립트 | `uv run --frozen pytest ../scripts/tests -q` | 32 passed | 단위 |
| 프런트엔드 | `(cd PRJ/frontend && npm run build)` | 통과 | 빌드 |
| UI·API 연동 | `sh scripts/e2e.sh` | 121 passed | mock AI, 격리 Compose |
| 역할 검토 화면 | `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 11 passed(제외 안내·근거 없음 시나리오 추가) | mock AI, 격리 Compose |
| 측정 하네스 | `stage_pack_eval.py --review-only --dry-run`(격리 DB 54373) | `missing_expected: []`, `model_calls: 0` | 모델 호출 없음 |
| 측정 | `stage_pack_eval.py --review-only`(격리 DB 54373) | 위 측정 표 | live 55회(메인 세션) |

- 실행 시점: 표준 테스트, 계약 검사, 평가 스크립트, 프런트 build, `role-review-polling`은 검토 묶음 기본 on 이후에 다시 실행했다. 전체 E2E(121)와 opt-in(542)은 기본 on 이전의 같은 날 실행 결과다.
- 회귀 테스트
  - `test_role_reviews.py`: 제거 규칙 단위 테스트(없는 ID, 불일치, 공백 인용, 정상 근거 유지).
  - `test_role_reviews.py`: worker 경로에서 저장, 심각도 유지, 인용문 가림, 로그 개수 확인.
  - `test_stage_evidence.py`: 이전 동의 범위에서 검토 묶음 ID를 인용하면 `unknown_evidence`로 제거되고 원문이 저장되지 않는지 확인.
  - `test_source_planning.py`: 형식 오류는 여전히 역할 실패인지 확인.
  - `test_stage_pack_eval.py`: 두 비율과 제거 비율 확인.
  - `test_stage_evidence.py`: 기본값(구현·검토 묶음 모두 on) 확인.
- 미실행: live AI E2E(유료 호출이 필요하다).
- 화면: 지적에 제외 안내 한 줄이 추가된다. E2E로 확인했다. 스크린샷은 첨부하지 않았다.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
