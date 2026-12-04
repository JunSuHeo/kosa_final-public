# PR: 구현 계획·역할 검토에 단계별 코드 근거 묶음 추가 (기본 off)

- 브랜치: `feat/knowledge-followup-stage-packs` → 대상 `feat/knowledge-followup-evidence-ids`(684f6ba, PR #51). PR 순서: #49 ← #50 graph-cache ← #51 evidence-ids ← 이 PR. 앞 PR이 병합되면 대상을 바꾼다.
- 작업 기록: [stage-packs.md](stage-packs.md)

## 요약

API 명세에만 있던 추가 코드 근거 묶음을 구현 계획 단계와 역할 검토에도 둔다. 검색기·상한·fallback·고정 대조는 `api_spec_evidence`를 그대로 쓰고, 질의와 버전만 바꾼다. 플래그 `STAGE_EVIDENCE_PACKS`는 기본 false이며, 사전 등록한 유료 측정 결과를 보고 기본값을 정한다.

## 변경

- 구현 계획 묶음(`stage_evidence.py`, `worker.py`)
  - 같은 job이 만든 요구사항·기능·흐름으로 기능별 질의를 만든다. 묶음 `implementation_pack.v1`(최대 20개, 16,000 bytes, 파일당 3개, 기본 근거 ID와 겹치지 않음)을 job `partial`에 checkpoint한다. 이후 초안·확정본 snapshot의 `implementation_evidence`로 저장한다.
  - 한 번 저장한 묶음은 바뀌지 않는다. 변경·삭제나 다른 버전의 묶음은 `source_issues`에서 blocking으로 막고, 직접 편집하면 422를 반환한다. revise/repair job은 묶음을 새로 만들지 않는다(Q59).
  - 임베딩은 DB 트랜잭션 밖에서 한다. 저장 전에 `fixed`로 고정 스냅샷과 대조한다.
- 역할 검토 묶음(`role_reviews.py`, migration `012`)
  - 질의는 기능 질의와 구현 작업별 질의(설명·기존·신규 대상)다. 묶음 `review_pack.v1`을 `studio_reviews.evidence_pack`에 한 번 저장하며, 이후 변경은 트리거가 막는다. snapshot hash의 의미는 그대로 둔다.
  - 저장된 묶음이 고정 기준과 맞지 않으면 모델을 호출하지 않는다. 대기 중인 역할은 고정 문구로 `failed` 처리한다(Q56).
  - 조회 응답의 묶음 인용은 인용문 대신 위치(`path`·줄)로 바꾸고 `evidence_locations`를 추가한다. 화면에서는 "검토 추가 근거 위치"로 이동할 수 있다(Q58).
- 근거 ID 검증은 기본 근거 ∪ 묶음 기준이다. API 명세는 구현 묶음을 기본 근거로 취급한다(`with_implementation`).
- 동의 범위: `plan+stage_packs.v2`(현재 `CONSENT_SCOPE`)로 올린다. v2 프로젝트만 구현·검토 묶음을 쓴다. `plan+api_spec_pack.v1`은 API 명세 묶음만, 이전 범위(NULL)는 기본 근거만 쓴다. 409·fingerprint 규칙은 기존과 같다. 동의 문구는 범위별로 하나로 합친 문장을 쓴다.
- 계약·문서: `snapshot.schema.json`, `openapi.json`(`EvidencePack`), `docs/spec/README.md`, `rules/backend.md`·`frontend.md`·`infra.md`, `PRJ/README.md`(012 적용 순서), `.env.example`.
- 평가 하네스: `scripts/knowledge_retrieval/stage_pack_eval.py`(preflight, `--dry-run`)와 기대 파일 `stage_pack_cases_realworld.json`.

## #51 근거 제거 규칙과의 관계 (rebase 후 확인)

- API 명세: `validate_api_spec`는 기본 근거 ∪ 구현 묶음 ∪ API 명세 묶음을 입력으로 받는다. 구현 묶음 ID 인용은 유지된다. 없는 ID는 `unknown_evidence`, 인용문 불일치는 `quote_mismatch`로 제거된다.
- 업무 정책: worker가 기본 근거 ∪ 구현 묶음을 `source_context`로 넘기므로 `planning.validate_evidence`의 제거·강등도 같은 기준으로 동작한다.
- 두 동작은 `test_removal_rules_treat_the_implementation_pack_as_given_evidence`로 고정했다.
- **차이(고치지 않음):** `role_reviews.validate_evidence`는 여전히 전체 실패 방식이다. 지적 하나의 근거라도 없는 ID이거나 인용문이 맞지 않으면 그 역할 출력 전체가 `ReviewError`가 되고 역할 재시도로 넘어간다. 검토 묶음 근거도 같은 규칙을 따른다. 제거 방식으로 맞출지는 별도 결정이 필요하다.

## 측정 (실행 예정)

- 사전 등록: realworld 기획 5개를 baseline(기본 근거)과 pack(기본 근거 + 단계 묶음)으로 비교한다. 구현 계획은 기대 파일 재현율, 역할 검토는 코드 근거 지적 비율을 본다. 판정 기준은 기록에 있다.
- 무료 dry-run(rebase 후, 모델 호출 0회): preflight를 통과했다(기대 파일 23개 모두 분석 manifest에 있음). 묶음은 5개 기획 모두 20개, 14,151~15,896 bytes, `vector_graph`다. 기대 파일은 기본 근거에 20/23개, 묶음 포함 시 23/23개 들어 있다(article-draft 3/6 → 6/6). 천장 효과가 있을 수 있다.
- 유료 측정: 구현 계획 20회 + 역할 검토 50회, **70회 실행 예정**(메인 세션). 결과가 나오기 전까지 `STAGE_EVIDENCE_PACKS=false`로 둔다.

## 검증 (2026-12-04, 684f6ba 위 rebase 후)

| 변경 범위 | 명령 | 결과 | 환경 |
| --- | --- | --- | --- |
| 백엔드·worker·migration | `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 514 passed, 4 skipped(opt-in) | mock, 격리 DB |
| 백엔드 opt-in | 전체 `uv run --frozen pytest -q`(격리 pgvector 54372, `STUDIO_TEST_GRAPHIFY`) | 518 passed | 실제 Graphify·pgvector |
| 계약 | `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)` | 4 contracts, 4 examples 통과 | mock |
| 평가 스크립트 | `uv run --frozen pytest ../scripts/tests -q` | 31 passed | 단위 |
| 프런트엔드 | `(cd PRJ/frontend && npm run build)` | 통과 | 빌드 |
| UI·API 연동 | `sh scripts/e2e.sh` | 121 passed | mock AI, 격리 Compose |
| 역할 검토 화면 | `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 10 passed | mock AI, 격리 Compose |
| 측정 하네스 | `stage_pack_eval.py --dry-run`(격리 DB 54373) | 통과(위 수치) | 모델 호출 없음 |

- 미실행 항목:
  - 유료 측정: 메인 세션이 실행한다.
  - live AI E2E: 유료 호출이 필요하다.
  - 서비스 DB 012 적용: 서비스 DB에 손대지 않는다는 지시에 따랐다.
- 화면: 동의 문구와 검토 근거 위치 버튼·목록이 추가된다. E2E가 문구와 이동을 확인한다. 스크린샷은 첨부하지 않았다.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
