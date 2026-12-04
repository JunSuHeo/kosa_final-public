# 후속: 역할 검토 근거를 전체 실패 대신 제거 (Q62)

- 담당: JS. 브랜치 `feat/knowledge-followup-review-evidence-removal`(PR #53 `feat/knowledge-followup-stage-packs` c6ca69e 위).
- 배경: [stage-packs.md](stage-packs.md#유료-측정-결과와-js-결정-q61-2026-12-04)의 측정에서 역할 검토 묶음은 인용 유효율 0.60 < 0.84로 사전 등록 판정에 미달했다. 원인은 `role_reviews.validate_evidence`가 틀린 인용 하나로 역할 출력 전체를 실패시키는 방식이었다.

## 목표·완료 조건

- `role_reviews.validate_evidence`가 #51(`planning.validate_evidence`, API 명세)과 같은 규칙으로 없는 ID(`unknown_evidence`)·인용 불일치(`quote_mismatch`, 공백뿐 포함)만 제거하고 계속한다. 형식 오류는 기존처럼 실패한다.
- 제거 기록은 결과에 ID·이유만 남는다(인용문 없음). 제거한 인용문은 기존 `stage_evidence.mask`로 가린다. worker 로그 `role_review_evidence_removed`에 이유별 개수를 남긴다.
- 화면은 지적마다 제외 안내 한 줄을 보인다. E2E(mock) 시나리오가 있다.
- 측정 하네스가 제거 건수와 두 가지 출력 비율을 기록한다. 판정 기준을 측정 전에 이 파일에 적는다.
- 전체 테스트·check_contracts·scripts·프런트 build·E2E(mock)가 통과한다. dry-run(54373, 호출 0)으로 하네스를 확인하고 유료 명령을 보고한다(실행은 메인 세션·JS).

## 결정과 근거

- 근거가 모두 빠진 지적: **심각도를 유지하고 `evidence: []`로 남긴다**. 화면은 "근거 없음" 한 줄을 보인다.
  - 역할 검토 심각도는 승인 정책에 영향을 주지 않는다(계약: "심각도는 기존 구조 검사와 승인 정책에 영향을 주지 않는다"). 그래서 기획 정책처럼 `inference`로 낮출 대상 상태가 없다.
  - 심각도를 낮추면 별도 규칙(얼마나 낮출지)이 필요하다. 가장 작은 변경은 표시만 더하는 것이다.
  - 대안: 지적 삭제. 모델의 문제 제기 자체를 잃으므로 택하지 않았다.
- 출력 계약(`role-review.schema.json`, 모델 출력)은 그대로다. `Finding.evidence`는 모델 출력에서 여전히 1개 이상이어야 한다. 빈 근거와 `evidence_removed`는 서버 저장·조회 결과에만 있다.
- 출처 종류 규칙은 역할 검토에 원래 없다. 기존 실패 경로(형식 오류, 프롬프트 버전, 묶음 손상 `PACK_MISMATCH`)는 바꾸지 않았다.

## 측정 설계 (재측정 전 사전 등록, 2026-12-04)

- 대상·조건은 [stage-packs.md 측정 설계](stage-packs.md#측정-설계-모델-호출-전-사전-등록-2026-12-04)와 같다. realworld 기획 5개, baseline·pack, 5역할, 같은 기본 근거·같은 검토 묶음.
- 호출: `--review-only`로 각 기획의 baseline 1회차 구현 계획만 새로 만든다(5회, 검토 대상). 그 뒤 역할 검토 5 × 2 × 5 = 50회.
  - 이전 측정의 구현 계획을 재사용하지 못한다. 결과 파일이 구현 계획 원문을 저장하지 않기 때문이다(코드 원문 비저장 원칙). 그래서 지시에 따라 구현 계획 5회만 새로 만든다.
  - 검토 대상이 이전 측정과 다르므로 수치를 이전 측정과 직접 비교하지 않는다. 같은 실행의 baseline과 pack만 비교한다.
- 지표 정의는 바꾸지 않는다.
  - 주 지표: 코드 근거 지적 비율 = 유효한 코드 발췌 인용이 하나 이상인 지적 / 전체 지적. 제거 전 출력에서 유효 근거만 세므로 제거 후 유효 근거 기준과 같은 값이다.
  - 인용 유효율(원래 정의, `valid_output_rate`) = 제거 없이 통과한 역할 출력 / 실행 수.
  - 완료율(새 운영 정의, `completed_output_rate`) = 오류 없이 완료된 역할 출력 / 실행 수.
  - 제거된 근거 항목 비율(`removed_entry_rate`) = 제거된 근거 항목 / 전체 근거 항목. 이유별 개수(`removed_entries`)도 기록한다.
- 판정(사전 등록): 아래 셋을 모두 만족하면 검토 묶음(`REVIEW_EVIDENCE_PACK`) 기본 on 후보다.
  1. pack 코드 근거 지적 비율 > baseline
  2. 완료율 pack ≥ baseline
  3. 제거된 근거 항목 비율 pack ≤ 15%
- 원래 정의(인용 유효율 pack ≥ baseline)의 판정도 함께 보고한다. 최종 기본값은 메인 세션·JS가 정한다. 표본이 작아 통계 검정은 하지 않는다.
- 3번 조건의 이유: 제거 방식은 완료율을 거의 항상 높인다. 근거를 많이 지어내는 상태까지 통과시키지 않도록 상한을 둔다. 15%는 메인 세션이 정한 값이다.

## 구현

- `backend/app/role_reviews.py`: `validate_evidence`가 제거 목록을 반환하고 결과에 `evidence_removed`를 남긴다. `process_role`이 로그를 남긴다.
- `frontend/src/RoleReview.tsx`·`types.ts`: 지적별 제외 안내 한 줄(`removedNotice`).
- `scripts/check_contracts.py`: 예시 검토가 제거를 일으키면 오류로 본다(`ReviewError` 예외 대신).
- `scripts/knowledge_retrieval/stage_pack_eval.py`: 제거 건수·두 출력 비율·`--review-only`.
- 테스트: `test_role_reviews.py`(제거 규칙 단위, worker 경로의 저장·가림·로그), `test_stage_pack_eval.py`(요약·인자), E2E `role-review-polling.spec.ts`.
- 문서: `docs/spec/README.md`(역할 검토 계약), `rules/backend.md`, `rules/frontend.md`.

## 검증

| 위치 | 명령 | 결과 | 구분 | 실행 |
| --- | --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 538 passed, 4 skipped(opt-in) | mock, 격리 DB | Cursor(JS)와 Claude 재실행 모두 같은 결과 |
| PRJ/backend | 전체 `uv run --frozen pytest -q`(격리 pgvector 54372 tmpfs, `STUDIO_TEST_GRAPHIFY`) | 542 passed | 실제 Graphify·pgvector | Cursor·Claude 재실행 모두 같은 결과(Claude가 띄운 54372 컨테이너는 실행 뒤 삭제) |
| PRJ/backend | `APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 | Cursor·Claude |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 32 passed | 단위 | Cursor·Claude |
| PRJ/frontend | `npm run build` | 통과 | 빌드 | Cursor·Claude |
| PRJ/ | `sh scripts/e2e.sh` | 121 passed | mock AI, 격리 Compose | Claude |
| PRJ/ | `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 11 passed(새 제외 안내 시나리오 포함) | mock AI, 격리 Compose | Claude |
| PRJ/backend | `stage_pack_eval.py --review-only --dry-run`(격리 DB 54373) | `missing_expected: []`, `model_calls: 0` | 실측, 모델 호출 없음 | Cursor |
| PRJ/backend | 하네스 mock 전체 경로(구현 5 + 검토 50) | 통과 | mock AI | Cursor |
| PRJ/backend | 유료 측정(아래 명령) | 아래 측정 결과 | live, 55회 | 메인 세션 |

- Cursor 쪽 E2E는 `scripts/e2e.sh`가 시작 직후 중단돼 결과가 없었다. Claude가 같은 명령을 다시 실행했을 때는 두 번 모두 정상 종료했다(exit 0, 격리 Compose `kosa-e2e-*` 프로젝트를 스크립트가 정리). 중단 원인은 재현되지 않아 확인하지 못했다. Cursor 실행 환경에서 프로세스가 끊긴 것으로 추정하지만 확인하지 않았다.
- 서비스 컨테이너(`planning-studio-supabase-*`)와 서비스 DB는 사용하지 않았다.
- 미실행: live AI E2E. 유료 측정은 메인 세션이 실행했다(아래).

### 유료 측정 명령 (2026-12-04 메인 세션 실행)

```bash
cd <worktree>/PRJ/backend && \
  uv run --frozen python ../scripts/knowledge_retrieval/stage_pack_eval.py \
  --database-url postgresql://studio:studio@127.0.0.1:54373/studio_knowledge_eval \
  --repos-root <scratch>/pack-eval-repos \
  --graphify <scratch>/graphify/venv/bin/graphify \
  --llm-env <서비스 PRJ/.env> \
  --review-only --workers 4
```

- 예상 호출: 구현 계획 5회(각 기획의 baseline 1회차, 검토 대상) + 역할 검토 50회(5 기획 × 2 조건 × 5 역할) = **55회**. 호출 수는 실행 전에 출력된다.
- 결과 파일: `PRJ/.research/knowledge-retrieval/stage-pack-<시각>.json`(Git 제외). `summary.implementation`은 `null`이다(구현 비교 없음).

## 측정 결과와 판정 (2026-12-04, live, 55회)

- 실행: 2026-12-04 메인 세션. `--review-only`로 55회(구현 계획 5 + 역할 검토 50), openai/gpt-6-luna, `review.source.v1`. 모델 호출 실패는 0회였다.
- 결과 파일은 `PRJ/.research/knowledge-retrieval/stage-pack-2026-12-04T082931+0000.json`이다. Git에서 제외되며 커밋하지 않는다.
- 구현 계획 5회(검토 대상, baseline 1회차)는 모두 성공했다. 토큰은 입력 60,947, 출력 14,857, 합계 75,804다.

| 역할 검토(조건별 25회) | baseline | pack |
| --- | --- | --- |
| 코드 근거 지적 비율(주, 제거 후 유효 근거 기준) | 0.0933 (7/75) | **0.1341** (11/82) |
| 완료율(새 운영 정의) | 1.0 (25/25) | 1.0 (25/25) |
| 제거된 근거 항목 비율 | 0.0909 (14/154) | **0.0492** (9/183) |
| 이유별 제거: `quote_mismatch` / `unknown_evidence` | 14 / 0 | 9 / 0 |
| 인용 유효율(원래 정의: 제거 없이 통과한 출력) | 0.68 (17/25) | 0.72 (18/25) |
| 유효 근거 항목 비율 | 0.909 | 0.951 |
| 검토 묶음을 인용한 지적 | 0 | 2 |
| 토큰 합계 | 386,314 | 457,943 (+18.5%) |

- 사전 등록 판정: **세 기준 모두 통과.**
  1. 코드 근거 지적 비율: 0.1341 > 0.0933.
  2. 완료율: 1.0 ≥ 1.0.
  3. 제거 비율: 0.0492 ≤ 15%.
- 원래 정의(인용 유효율 pack ≥ baseline)로도 0.72 ≥ 0.68로 통과한다.
- 결정(JS): `REVIEW_EVIDENCE_PACK` 기본값을 true로 바꾼다. 반영 위치는 `config.py`, `.env.example`, `rules/backend.md`·`infra.md`, `docs/spec/README.md`, `PRJ/README.md`, 기본값 테스트다. v2 동의 문구는 이미 역할 검토 발췌를 포함하므로 바꾸지 않는다. 이제 문구와 실제 동작이 일치한다.
- 주의
  - 향상 폭이 1차 측정(0.100 → 0.211)보다 작다(+0.041). 검토 대상 구현 계획이 1차와 달라 두 측정을 직접 비교하지 않는다.
  - 표본이 작아(조건별 25회, 지적 75~82개) 통계 검정은 하지 않았다.
  - 검토 묶음 발췌를 직접 인용한 지적은 2건뿐이다. 코드 근거 지적 증가분은 대부분 기본 근거·구현 계획 인용이다. 묶음이 검토 입력을 넓혀 간접적으로 영향을 줬을 가능성이 있지만, 확인하지는 않았다.
  - 토큰은 검토 1회당 약 18.5% 늘어난다.

## 기본값 전환 후 검증 (REVIEW_EVIDENCE_PACK=true)

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 538 passed, 4 skipped(opt-in) | mock, 격리 DB |
| `APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| `uv run --frozen pytest ../scripts/tests -q` | 32 passed | 단위 |
| `npm run build` | 통과 | 빌드 |
| `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 11 passed | mock AI, 격리 Compose |

- 기본값 테스트 `test_implementation_and_review_packs_are_on_by_default`를 기본 true로 바꿨다.
- 전체 E2E와 opt-in은 기본값 전환 전(같은 날 앞 단계)에 실행한 결과다. 전체 E2E 121 passed, opt-in 542 passed였다. 전환 후에는 다시 실행하지 않았다.
- 측정 DB 54373은 `docker compose -p studio-stagepack-eval down -v`로 삭제했다.

## 인계·남은 질문

1. 검토 묶음은 기본 on이다. 운영에서는 로그 `role_review_evidence_removed`의 이유별 개수와 검토 토큰 증가(약 +18.5%)를 지켜본다.
2. 측정 DB 54373은 측정이 끝나 정지·삭제했다(`docker compose -p studio-stagepack-eval down -v`).
3. 제거 방식에서는 모델이 근거를 지어내도 역할이 완료된다. 화면의 "근거 없음" 표시와 운영 로그로 관찰한다.
4. 지적 순번(`finding`)은 저장된 결과의 `findings` 순서를 가리킨다. 결과는 저장 뒤 바뀌지 않으므로 순번도 유지된다.
