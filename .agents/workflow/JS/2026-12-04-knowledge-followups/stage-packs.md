# 후속: 구현 계획·역할 검토 단계별 근거 묶음 (원래 계획 PR4 + 다음 단계)

- 날짜: 2026-12-04 (Asia/Seoul)
- 브랜치: `feat/knowledge-followup-stage-packs` (처음 PR #49 3556549 위, 이후 PR #51 684f6ba 위로 rebase)
- 담당 팀원: JS
- 참여 AI 에이전트: Claude(dev-opus) — 구현·검증·측정 준비. 유료 모델 호출 없음.
- 상위 기록: [../2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md](../2026-12-03-knowledge-retrieval/pr3-api-spec-pack.md). README는 수정하지 않는다(지시).

## 목표·완료 조건

- 구현 계획(implementation 단계)과 역할 검토에 API 명세와 같은 방식의 추가 근거 묶음을 둔다. 기본 `source_context.evidence`는 바뀌지 않는다.
- 구현 계획 묶음: revision snapshot의 새 키 `implementation_evidence`, 한 번 쓰면 불변(`source_issues` 규칙). 역할 검토 묶음: `studio_reviews.evidence_pack`(012), `snapshot_hash` 검증과 독립.
- 검색·상한·fallback·트랜잭션 밖 임베딩·`fixed` 대조는 `api_spec_evidence` 재사용. 근거 ID 검증은 기본 ∪ 해당 묶음.
- 동의 범위 `plan+stage_packs.v2`: v2 프로젝트만 구현·검토 묶음, v1은 API 명세 묶음만, 구 범위(NULL)는 기본 근거만.
- 기능 플래그 `STAGE_EVIDENCE_PACKS` 기본 false. 측정 지표는 측정 전에 등록하고, 무료 dry-run까지만 실행한다.

## 결정과 근거

1. **공통 모듈 추출은 최소화.** `api_spec_evidence.py`의 코드를 옮기지 않고 `build(connect, snapshot, plan, texts=None, version=PACK_VERSION)`로 질의·버전 인자 2개만 더했다(본문 3줄 변경, 기존 호출은 그대로). 새 `stage_evidence.py`(약 70줄)가 질의 구성·버전·저장 전 `fixed` 대조만 맡는다. 근거: 다른 에이전트가 같은 파일(근거 ID 환각 처리)을 수정 중이라 이동하면 충돌이 커진다. 로그 문구 `api_spec_pack_fallback`은 단계 묶음에서도 그대로 나온다(바꾸지 않음).
2. **구현 계획 묶음 위치·시점.** 생성 job의 implementation 단계 직전, 같은 job이 만든 요구사항·기능·흐름으로 기능별 질의(API 명세와 같은 `queries`). 묶음은 `partial.implementation_evidence`에 checkpoint한 뒤(재시작 시 재사용) 초안의 `implementation_evidence`로 넣는다. 기준 snapshot(확정본·초안)에 이미 묶음이 있으면 다시 만들지 않고 그대로 복사한다. revise/repair job은 새로 만들지 않는다(기존 묶음만 유지). 질문 답변으로 단계 결과를 지울 때 checkpoint도 함께 지운다(`main.py` 기존 목록에 키 추가).
3. **불변 규칙.** `source_issues`: 이전 snapshot에 묶음이 있는데 바뀌거나 지워지면, 또는 새 묶음의 version·snapshot_id·hash가 맞지 않으면 blocking. 직접 편집은 기준(초안 또는 확정본)과 묶음이 다르면 422(`main.py`, `source_context`와 같은 방식). 따라서 묶음을 추가할 수 있는 경로는 worker뿐이다.
4. **역할 검토 묶음은 별도 열.** `studio_reviews.snapshot`은 그대로 두고 `evidence_pack` 열(012, 한 번 쓰면 트리거가 변경 거부)에 둔다. `snapshot_hash`가 덮는 대상이 바뀌지 않아 기존 검증과 충돌이 없다. 묶음은 `process_review`의 FOR UPDATE 트랜잭션이 끝난 뒤, 역할 실행 전에 만든다(임베딩 중 열린 트랜잭션 없음, 회귀 테스트). 재시도는 저장된 묶음을 `usable`(snapshot_id·hash·`fixed`)로 다시 대조해 쓰고, 불일치면 예외(기존 snapshot hash 불일치와 같은 처리). 질의는 기능별 질의 + 구현 작업별 질의(작업 설명·기존·신규 대상). 기본 ∪ 구현 묶음과 ID가 겹치지 않는다.
5. **API 명세와의 관계.** 구현 계획 묶음이 있는 확정본의 API 명세는 그 발췌를 기본 근거 뒤에 붙여 쓴다(`stage_evidence.with_implementation`, `api_specs.py` 2곳). 이유: 구현 작업이 묶음 ID를 인용하므로, 명세 모델이 그 ID를 인용하면 기존 코드로는 "fixed excerpts에 없음" 실패가 된다. API 명세 묶음 검색의 중복 제외에도 포함된다.
6. **동의 범위.** `CONSENT_SCOPE = "plan+stage_packs.v2"`, `API_SPEC_SCOPES = (v1, v2)`. 문구는 v1 문장과 합쳐 한 문장: "API 명세·구현 계획·역할 검토를 만들 때 같은 코드 기준에서 관련 발췌가 추가로 전송될 수 있습니다."(mock: "…사용할 수 있습니다."). 화면은 응답의 `consent_scope`로 문장을 고른다(v1 응답이면 이전 문장). 서버 409·fingerprint는 상수만 바뀌어 기존 검사(`check_confirmed_scope`, fingerprint 입력)가 그대로 v2를 요구한다. 마이그레이션 012는 열 추가만이고 동의 범위 열은 011 그대로다.
7. **역할 검토 모델 입력.** 발췌 원문은 `evidence_items`로 한 번만 보낸다(snapshot의 `implementation_evidence`는 모델 입력에서 뺌). `evidence_items(snapshot, pack)` = 기획 항목 + 기본 ∪ 구현 묶음 ∪ 검토 묶음.
8. **화면.** 구현 지침 문서에 "구현 계획 추가 근거" 목록, 검토 근거 이동(`App.tsx`)이 구현 묶음 ID도 구현 탭으로 보낸다. 검토 묶음 ID는 snapshot에 없어 이동 대상이 없다(기존처럼 흐름 탭으로 감, 원문은 카드에 표시됨). 응답에 검토 묶음을 넣지 않았다.

대안(채택 안 함): 검토 묶음을 snapshot에 넣고 hash를 다시 계산 — 기존 `snapshot_hash` 의미(검토 대상 고정)가 바뀌어 제외. 공통 모듈로 코드 이동 — 병렬 작업 충돌로 제외.

## 측정 설계 (모델 호출 전 사전 등록, 2026-12-04)

- 저장소·기획: realworld(gothinkster/spring-boot-realworld-example-app @ ee17e31) 기획 5개(`api_spec_cases_realworld.json` 재사용). 분석 knowledge-v4(Graphify 0.9.124, Ollama embeddinggemma), 격리 pgvector `studio-stagepack-eval`(127.0.0.1:54373, tmpfs).
- 기대 파일(`PRJ/scripts/knowledge_retrieval/stage_pack_cases_realworld.json`, 결과를 보기 전 고정): 각 기획을 구현하려면 고쳐야 할 기존 Java 파일 23개(케이스별 3~6개). 사람이 저장소 구조만 보고 정했다.
- 조건: `baseline`(기본 근거만) vs `pack`(기본 + 해당 단계 묶음). 같은 기본 근거·같은 묶음을 반복마다 재사용.
- 구현 계획: 제품 `generate("implementation")`(studio.v1 + source 지침), 5 × 2 × 2 = **20회**.
  - 주 지표: 기대 파일 재현율 = 작업 `existing_targets`의 파일 경로가 맞힌 기대 파일 수 / 기대 파일 수(실패 실행 포함 분모).
  - 보조: 대상 정밀도(맞힌 수 / 제시한 기존 대상 파일 수), blocking `source_issues`가 있는 실행 수(근거 ID·원문 불일치 등), 근거 없는 작업 경고 수, 묶음을 인용한 작업 수, 토큰.
- 역할 검토: 제품 `run_agent`, 5 기획 × 2 조건 × 5 역할 = **50회**. 검토 대상은 각 기획 + baseline 1회차 구현 계획(기본 근거 ID만 인용해 두 조건에서 같은 대상). 1회차가 실패한 기획은 구현 계획 없이 검토(기록에 표시).
  - 주 지표: 코드 근거 지적 비율 = 유효한 코드 발췌 인용(기본·구현·검토 묶음 ID, 원문 일치)이 하나 이상인 지적 / 전체 지적.
  - 보조: 근거 인용 유효율(제품 `validate_evidence` 통과 역할 출력 / 실행 수), 유효 근거 항목 비율, 검토 묶음을 인용한 지적 수, 토큰.
- 판정(사전 등록): 구현 계획은 pack 재현율 > baseline 이고 blocking 실행 수 pack ≤ baseline, 역할 검토는 pack 코드 근거 지적 비율 > baseline 이고 인용 유효율 pack ≥ baseline 이면 해당 단계 기본 on 후보. 최종 기본값은 메인 세션·JS가 정한다. 표본이 작아 통계 검정은 하지 않는다.
- 하네스: `PRJ/scripts/knowledge_retrieval/stage_pack_eval.py`(preflight: 기대 파일이 분석 manifest에 없으면 호출 없이 중단, 호출 수를 호출 전에 출력, 코드·모델 원문은 결과 파일에 저장하지 않음: 경로·ID·고정 서버 문구·수치만).

### 무료 dry-run (2026-12-04, 모델 호출 0회)

- 격리 DB 54373, 실제 Graphify·Ollama·pgvector. preflight: 기대 파일 23개 모두 분석 manifest에 있음(`missing_expected: []`). 분석 109개 파일.

| 기획 | 기본 근거 | 구현 계획 묶음 | 기대 파일 ⊂ 기본 근거 | 기대 파일 ⊂ 기본+묶음 |
| --- | --- | --- | --- | --- |
| article-draft | 40 (hybrid) | 20·15,828 bytes·vector_graph | 3/6 | 6/6 |
| comment-moderation | 40 (hybrid) | 20·14,151 bytes·vector_graph | 3/3 | 3/3 |
| follow-feed | 40 (hybrid) | 20·14,853 bytes·vector_graph | 4/4 | 4/4 |
| tag-explore | 40 (hybrid) | 20·15,321 bytes·vector_graph | 5/5 | 5/5 |
| account-settings | 40 (hybrid) | 20·15,896 bytes·vector_graph | 5/5 | 5/5 |

- 검토 묶음은 dry-run에 구현 계획이 없어 구현 묶음과 같은 질의 → 같은 경로였다. 실제 측정에서는 baseline 1회차 구현 계획의 작업 질의가 더해진다.
- 제품 mock AI로 전체 호출 경로(구현 20 + 검토 50, 외부 호출 없음)를 돌려 하네스가 끝까지 동작함을 확인했다(`stage-pack-…` scratch 결과, 수치는 mock이라 의미 없음). 이때 검토 대상 5개 모두 구현 계획을 포함했다.
- **측정 전 주의(판별력):** 기대 파일 23개 중 20개가 이미 기본 근거 파일에 있다(기본 근거 40개가 파일당 여러 창을 포함). 묶음이 새 파일을 더하는 기획은 article-draft(3/6 → 6/6)뿐이다. 따라서 구현 계획 주 지표는 천장 효과로 차이가 작게 나올 수 있다. 사전 등록 원칙상 기대 파일·지표는 바꾸지 않았고, 이 한계를 결과 해석에 함께 적는다.

### 유료 측정 명령 (실행하지 않음, 메인 세션용)

- 격리 DB `studio-stagepack-eval-db-1`(127.0.0.1:54373, tmpfs)에 realworld 분석·인덱스가 있어 그대로 둔다. 내려가 있으면 `KNOWLEDGE_EVAL_DB_PORT=54373 docker compose -p studio-stagepack-eval -f <worktree>/PRJ/scripts/knowledge_retrieval/compose.yaml up -d --wait` 뒤 같은 명령이 다시 분석한다.
- 필요: 호스트 Ollama(127.0.0.1:11434, embeddinggemma), scratch Graphify, 서비스 `PRJ/.env`의 공급자·모델·키(값 출력 없음).

```bash
cd /Users/jsheo/Desktop/vscode/prj/kosa_final-public/.claude/worktrees/agent-a347c9e46c99d763d/PRJ/backend && \
  uv run --frozen python /Users/jsheo/Desktop/vscode/prj/kosa_final-public/.claude/worktrees/agent-a347c9e46c99d763d/PRJ/scripts/knowledge_retrieval/stage_pack_eval.py \
  --database-url postgresql://studio:studio@127.0.0.1:54373/studio_knowledge_eval \
  --repos-root /private/tmp/claude-501/s/899843797911/scratchpad/pack-eval-repos \
  --graphify /private/tmp/claude-501/s/899843797911/scratchpad/graphify/venv/bin/graphify \
  --llm-env /Users/jsheo/Desktop/vscode/prj/kosa_final-public/PRJ/.env \
  --repeats 2 --workers 4
```

- 예상 호출: 구현 계획 20회 + 역할 검토 50회 = **70회**. 입력 토큰은 PR3 측정(호출당 약 12~17k)을 근거로 약 1.1M, 출력 약 0.2M로 추정(미확인 추정치, 단가 미확인으로 금액 미산출). 줄이려면 `--roles developer qa`(검토 20회, 합계 40회)도 가능하지만 사전 등록 설계는 5역할이다.
- 측정 후 정리: `docker compose -p studio-stagepack-eval -f <worktree>/PRJ/scripts/knowledge_retrieval/compose.yaml down`.

## 구현

- `backend/app/stage_evidence.py`(신규): `enabled(scope)`, `base`, `with_implementation`, `review_queries`, `implementation_pack`, `review_pack`, `usable`.
- `api_spec_evidence.py`: `build`에 `texts`·`version` 인자(기본값은 기존 동작).
- `worker.py`: 묶음 checkpoint·생성·후보/보정 결과에 묶음 유지, 모델 입력 `source_context` = 기본 ∪ 묶음, 모델 입력 snapshot에서 묶음 키 제외.
- `source_review.py`: 불변 규칙, 근거 ID = 기본 ∪ 묶음, 인계 Markdown 코드 근거에 묶음 포함. `planning.py`: ID 중복 검사에 묶음 ID 포함(`validate_evidence`는 worker가 넘기는 `source_context`가 이미 기본 ∪ 묶음).
- `role_reviews.py`: `review_evidence`, `evidence_items(snapshot, pack)`, 모델 입력.
- `api_specs.py`: `API_SPEC_SCOPES`, 구현 묶음을 기본 근거로. `source_api.py`: 범위 상수. `main.py`: 직접 편집 422, checkpoint 삭제 목록. `schema.py`: `EvidencePack`, `Snapshot.implementation_evidence`. `config.py`: 플래그.
- `migrations/012_stage_evidence_packs.sql`, 프론트 `Sources.tsx`·`types.ts`·`App.tsx`, E2E `source-planning.spec.ts` 기대 문구.
- 문서: `docs/spec/README.md`·`openapi.json`·`snapshot.schema.json`(생성 결과에서 해당 부분만), `rules/backend.md`·`frontend.md`·`infra.md`, `PRJ/README.md`(012 롤아웃), `.env.example`.
- 테스트: `tests/test_stage_evidence.py`(17개), 기존 범위 상수 단언 2곳(`test_api_spec_evidence.py`, `test_source_knowledge.py`) 갱신, `scripts/tests/test_stage_pack_eval.py`(7개).
- 병렬 작업 파일: `api_spec_evidence.py`(위 1번, 인자 2개), `api_specs.py`(위 5·6번, 6줄). `source_knowledge.py`·`repositories.py`·`golden.json`·`evaluate.py`는 수정하지 않았다(`evaluate.checkout/analyzed/index_options` import).

## 검증

| 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 486 passed, 4 skipped(opt-in) | mock, 격리 DB |
| PRJ/backend | 전체 `uv run --frozen pytest -q`(격리 pgvector `studio-stagepack-optin` 127.0.0.1:54372 tmpfs, `STUDIO_TEST_GRAPHIFY`) | 490 passed(opt-in 포함, skip 0) | 실제 Graphify·pgvector, 임베딩 fixture |
| PRJ/backend | `uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 | 정적 |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 31 passed | 단위 |
| PRJ/frontend | `npm run build` | 통과 | 빌드 |
| PRJ/ | `sh scripts/e2e.sh`(기본 `STAGE_EVIDENCE_PACKS=false`) | 120 passed | mock AI, 격리 Compose |
| PRJ/ | `sh scripts/e2e.sh`(`.env.example`을 실행 동안만 `STAGE_EVIDENCE_PACKS=true`) | 120 passed(실행 중 묶음이 실제로 만들어졌는지는 로그를 남기지 않아 미확인) | mock AI, 격리 Compose |
| PRJ/backend | `stage_pack_eval.py --dry-run`(격리 DB 54373) | 위 표 | 실측, 모델 호출 없음 |
| PRJ/backend | `stage_pack_eval.py` 유료 측정 | 미실행(지시: 메인 세션 실행) | — |

- 변이 확인: 직접 편집 422 검사, `source_issues` 불변 규칙, API 명세의 구현 묶음 기본 근거 처리를 각각 제거하면 해당 테스트가 실패함을 확인했다.
- 미실행: live AI E2E, 서비스 DB 마이그레이션 적용, 유료 측정.

## 인계·남은 질문

1. 유료 측정(70회) 실행 여부와 역할 수(5역할 70회 / 2역할 40회). 결과 전까지 `STAGE_EVIDENCE_PACKS=false`.
2. 구현 계획 주 지표의 천장 효과(기대 파일 20/23이 이미 기본 근거에 있음). 판별력이 부족하면 측정 후 지표 보강(예: 인용 원문과 기존 대상 심볼 일치율)은 사후 변경으로 기록해야 한다.
3. revise/repair job은 묶음을 새로 만들지 않는다. 플래그를 켜기 전에 확정된 기획은 다음 "생성" job부터 묶음을 얻는다. revise에서도 만들지 여부.
4. 검토 묶음 근거는 화면에서 이동 대상이 없다(원문은 카드에 표시). 개발자 응답처럼 위치를 내보낼지.
5. 저장된 검토 묶음이 `fixed`와 맞지 않으면 기존 snapshot hash 불일치처럼 예외로 재시도만 반복된다(역할이 queued로 남음). 실패 처리로 바꿀지.
6. 병합 순서: 이 브랜치는 PR #49 위다. #49가 바뀌면 `api_spec_evidence.build` 인자와 `api_specs.py` 범위 상수 부분이 충돌 지점이다.

## JS 결정 반영 (Q56·Q58·Q59, 2026-12-04)

| 번호 | 결정 | 수정 | 회귀 테스트 |
| --- | --- | --- | --- |
| Q56 | 저장된 검토 묶음 대조 실패 → 고정 문구 실패 | `review_evidence`가 `ReviewError(PACK_MISMATCH)`, `process_review`가 대기 중 역할을 `failed`로 저장하고 역할 실행을 건너뜀(이전: 예외로 worker가 매초 재시도) | `test_tampered_review_pack_is_never_used`: hash 변조 → 모델 호출 없이 qa `failed`·고정 문구, 검토 `partial`, 다시 처리해도 대기 없음 |
| Q58 | 검토 응답에 묶음 근거 위치 노출, 화면 이동 | `read_report`: 검토 묶음 인용을 `{target_id, path, start_line, end_line}`(인용문 없음)로, `evidence_locations` 추가. 묶음이 `usable`(snapshot_id·hash·`fixed`)이고 동의 범위 v2일 때만 위치, 아니면 ID만. 화면(`RoleReview.tsx`): 위치 근거 버튼은 `경로:줄`로 표시, 누르면 "검토 추가 근거 위치" 목록의 해당 항목으로 포커스 이동 | 백엔드: 저장 묶음 테스트에 조회 응답 위치·원문 미포함 단언, 변조 테스트에 위치 없음·ID만. E2E `role-review-polling.spec.ts` 새 시나리오(`page.route` mock) |
| Q59 | revise job은 묶음 생성 안 함 | 현행 유지(코드 변경 없음) | — |
| Q57 | 유료 측정은 사전 등록대로 5역할 70회, 메인 세션 실행 | 실행하지 않음. 격리 DB 54373 유지 | — |

- 판단: 변조 테스트는 묶음 항목을 줄이는 대신 hash만 바꿨다. 항목을 지우면 지운 ID를 인용한 이전 결과는 "묶음 ID"로 인식되지 않아 원문이 그대로 남는다(저장소 외부 변조에서만 생기는 경우라 범위 밖으로 둠).
- `role-review-polling.spec.ts`는 `scripts/e2e.sh` 기본 목록에 없어 인자로 따로 실행했다.

### 검증

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `docker compose -p studio-stagepack-test --profile test run --build --rm test` | 486 passed, 4 skipped | mock, 격리 DB |
| 전체 pytest(격리 pgvector 54372, Graphify) | 490 passed | opt-in 포함 |
| `check_contracts.py` | 통과 | 정적 |
| `pytest ../scripts/tests` | 31 passed | 단위 |
| `npm run build` | 통과 | 빌드 |
| `sh scripts/e2e.sh` | 1회차 1 failed(`shared-api-spec.spec.ts` fixture DB 초기화 500, 이 변경과 무관한 기존 불안정), 재실행 120 passed | mock E2E |
| `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 10 passed(새 시나리오 포함, 첫 실행은 내 테스트의 선택자 중복으로 실패 → 수정) | mock E2E |

## rebase (684f6ba, PR #51 위, 2026-12-04)

- `origin/feat/knowledge-followup-evidence-ids`(684f6ba; 아래 #50 graph-cache e23ddd9) 위로 rebase했다. 충돌은 `api_specs.py` import 두 줄(`REMOVAL_REASONS`·`unconfirmed` 유지 + `stage_evidence`·`API_SPEC_SCOPES`)과 `rules/backend.md`·`rules/frontend.md` 문단 한 개씩이었다. #51 문장을 유지하고 이 작업의 문장을 다시 넣었다. `planning.py`·`planning_pipeline.py`·`repositories.py`·`source_knowledge.py`는 자동 병합됐다.
- 근거 제거 규칙과의 일관성:
  - API 명세 `validate_api_spec`는 기본 근거 ∪ 구현 묶음(`with_implementation`) ∪ API 명세 묶음 기준이다. 구현 묶음 인용은 유지하고, 없는 ID·인용문 불일치는 제거한다.
  - 정책 `validate_evidence`는 worker가 넘긴 기본 근거 ∪ 구현 묶음 기준으로 제거·강등한다.
  - 두 동작을 고정하는 회귀 테스트 `test_removal_rules_treat_the_implementation_pack_as_given_evidence`를 추가했다. 코드 수정은 없다.
- 차이(보고만, 수정 안 함): `role_reviews.validate_evidence`는 아직 전체 실패 방식이다. 없는 target_id나 인용문 불일치가 하나라도 있으면 그 역할 출력 전체가 `ReviewError`가 되고 역할 재시도로 넘어간다. 검토 묶음 근거에도 같은 규칙이 적용된다.
- 검증(rebase 후):
  - docker 표준: 514 passed, 4 skipped.
  - opt-in(54372, Graphify): 518 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과.
  - E2E 기본: 121 passed. `role-review-polling`: 10 passed.
  - dry-run(54373): preflight 통과, 묶음 수치가 rebase 전과 같다.
- 유료 측정 명령과 예상 호출 수(70회)는 위 "유료 측정 명령"과 같다. PR 본문: [pr-stage-packs-body.md](pr-stage-packs-body.md).

## 유료 측정 결과와 JS 결정 (Q61, 2026-12-04)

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

### Q61: 플래그 분리

- `STAGE_EVIDENCE_PACKS`를 `IMPLEMENTATION_EVIDENCE_PACK`(기본 true)과 `REVIEW_EVIDENCE_PACK`(기본 false)으로 나눴다.
- 반영 위치: `config.py`, `stage_evidence.enabled(scope, review=False)`, `worker.py`·`role_reviews.py` 호출, `.env.example`, `rules/backend.md`·`infra.md`, `docs/spec/README.md`, `PRJ/README.md`, 테스트. 사전 등록 파일 `stage_pack_cases_realworld.json`의 설명은 측정 당시 이름 그대로 둔다.
- 동의 범위 v2 문구는 그대로다. 검토 묶음이 꺼져 있어도 문구에는 역할 검토 발췌 전송이 포함되므로, **문구가 실제 동작보다 넓다**. 이는 미래 사용을 포괄하려는 의도된 결정이며 `docs/spec/README.md`에 적었다.
- 기본값 on으로 드러난 문제와 수정(최소):
  - 묶음 이전 revision(예: revision 0)을 직접 편집으로 복원하면, snapshot에 `implementation_evidence` 키가 없어 "구현 계획의 추가 코드 근거는 변경할 수 없습니다" 422가 났다. `test_shared_projects.py::test_generated_title_is_masked_in_every_snapshot`가 실패하면서 드러났다.
  - `main.manual_edit`에서 키가 아예 없으면 현재 묶음을 붙이도록 고쳤다. 명시적 `null`이나 다른 묶음은 여전히 422다.
  - 회귀 테스트 `test_restoring_a_revision_from_before_the_pack_keeps_the_pack`를 추가했다. 이 수정을 되돌리면 실패함을 확인했다. 기존 테스트의 "키 생략 → 422" 단언은 "명시적 null → 422"로 바꿨다.
  - `test_api_spec_evidence.py`의 기대값을 기본 근거 ∪ 구현 묶음(`stage_evidence.base`)으로 고쳤다. 동작은 의도대로였다.
  - `getattr(settings(), flag)`로 짠 첫 구현은 `test_fastapi_routes.py::test_studio_source_matches_its_real_routes`를 깨뜨렸다. 경로 확인기가 Studio 소스의 동적 `getattr`을 보고 앱을 판단하지 않는다. 그래서 속성을 직접 읽도록 바꿨다.
- 검증(Q61 후):
  - docker 표준: 515 passed, 4 skipped.
  - opt-in(54372, Graphify): 519 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과(프런트 변경 없음).
  - E2E(mock, 구현 묶음 기본 on): 아래 표.
  - 측정 DB 54373은 Q62 재측정을 위해 유지한다.

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `sh scripts/e2e.sh`(`.env.example` 기본값, 구현 묶음 on) | 121 passed | mock E2E |
| `sh scripts/e2e.sh tests/role-review-polling.spec.ts` | 10 passed | mock E2E |

- E2E 실행 중 구현 묶음이 실제로 만들어졌는지는 로그를 남기지 않아 확인하지 못했다.
- 남은 일: Q62 재측정(측정 DB 54373 유지). 검토 묶음은 `validate_evidence` 방식을 정한 뒤 다시 측정한다.

## gpt-reviewer 리뷰 반영 (3005d66 대상, 2026-12-04)

- 지적별 반영과 회귀 테스트는 [PR 본문의 리뷰 반영 표](pr-stage-packs-body.md#리뷰-반영-gpt-reviewer-3005d66)에 있다.
- 결정:
  - 구현 묶음은 `implementation` 단계 호출에만 보낸다. 수정·보정(repair) 호출도 구현 계획을 다시 쓰지만, 동의 문구("구현 계획을 만들 때")를 좁게 읽어 기본 근거만 보낸다. 대신 구현 작업이 인용한 묶음 ID는 서버 검증(기본 근거 ∪ 묶음)에서 유지된다. 품질 영향은 측정하지 않았다.
  - 정책 단계는 이제 기본 근거만 받는다. 이전 기록의 "정책도 기본 근거 ∪ 구현 묶음 기준"은 더 이상 맞지 않는다(테스트 기대도 바꿨다).
  - API 명세 개발자 응답은 원래 인용문을 내보내지 않으므로, 자유 텍스트 가림을 기본 근거 인용문까지 넓혔다.
  - PACK_MISMATCH 재검토는 프론트 변경 없이 기존 "재시도" 버튼으로 동작한다. 응답이 새 검토 `id`이고, 이전 검토는 `target_key …:replaced:<id>`로 DB에만 남는다(조회 API 없음).
- 변이 확인: 수정 10곳을 하나씩 되돌리면 해당 회귀 테스트가 실패했다.
- 검증:
  - docker 표준: 525 passed, 4 skipped.
  - opt-in(54372): 529 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과.
  - E2E 기본(구현 묶음 on): 121 passed. `role-review-polling`: 10 passed.
- 측정 DB 54373은 유지한다(Q62). 측정 하네스는 새 시그니처(`review_pack(..., scope)`, `evidence_items(..., scope)`)에 맞게 고쳤고, 측정 조건은 바뀌지 않는다.

## gpt-reviewer 재리뷰 반영 (dd560f1 대상, 2026-12-04)

- 지적별 반영과 회귀 테스트는 [PR 본문의 재리뷰 반영 표](pr-stage-packs-body.md#재리뷰-반영-gpt-reviewer-dd560f1)에 있다.
- 결정:
  - 가림 기준을 공백 정규화로 넓혔다. 공백을 줄여 8자 미만인 조각은 #51 정책대로 남긴다. 일반 단어를 가리지 않기 위해서다.
  - 발췌 줄 단위 가림 때문에 8자 이상인 일반 코드 줄(예: `return null;`)이 같은 텍스트에 있으면 함께 가려진다. 원문 노출 방지를 우선했다.
- 모델 입력 전수 점검 결과: `generation.generate`를 쓰는 worker·pipeline 모든 단계, API 명세, 역할 검토 세 경로다. 테스트는 생성 job과 revise의 모든 모델 입력 직렬화에서 묶음 ID·키를 검사한다. repair 단계는 이 테스트 흐름에서 호출되지 않을 수 있어, 코드 확인(`repair_context`가 키를 뺌)으로만 확인했다.
- 검증:
  - docker 표준: 528 passed, 4 skipped.
  - opt-in(54372): 532 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과.
  - E2E 기본: 121 passed. `role-review-polling`: 10 passed.
  - 측정 DB 54373은 유지한다.

## gpt-reviewer 3차 리뷰 반영 (b9d5a09 대상, 2026-12-04)

- 지적별 반영과 회귀 테스트는 [PR 본문의 3차 리뷰 반영 표](pr-stage-packs-body.md#3차-리뷰-반영-gpt-reviewer-b9d5a09)에 있다.
- 결정:
  - 고정 코드 대조(`fixed`)는 모델 전송 직전에만 한다. 조회·검토 시작은 형식·snapshot_id·hash까지만 확인한다(코드 분석 로드 비용 때문).
  - 동의 밖 호출 입력의 가림은 구현 계획 자유 텍스트 필드에만 한다. 앞 단계(prd·기능·흐름·화면)는 묶음을 보기 전에 생성되므로 묶음 발췌가 들어갈 경로가 없다고 판단했다.
- 검증:
  - docker 표준: 537 passed, 4 skipped.
  - opt-in(54372): 541 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과.
  - E2E 기본: 121 passed. `role-review-polling`: 10 passed.
  - 측정 DB 54373은 유지한다.

## gpt-reviewer 4차 리뷰와 JS 결정 Q64 (f93ac09 대상, 2026-12-04)

- P1 2건(부분 발췌 복사가 동의 밖 단계로 감)은 문구 변경으로 처리했다. v2 동의 문구(프론트 `STAGE_SCOPE`·`STAGE_SCOPE_MOCK`, docs/spec, rules/frontend, README)에 "코드 발췌와, 이를 바탕으로 AI가 작성한 구현 계획·검토 결과는 같은 AI 공급자의 이후 단계 호출(기획 보강·검토·수정)에 포함될 수 있습니다."를 추가했다. mock 문구는 공급자 전송이 없으므로 "…이후 단계(기획 보강·검토·수정)에 함께 사용될 수 있습니다."로 썼다. 문자열 가림은 넓히지 않았다.
- 범위 버전 `plan+stage_packs.v2`는 유지했다. 미배포라 이 문구로 동의한 실제 데이터가 없고, fingerprint는 범위 문자열만 포함해 문구 변경이 서버 대조에 영향을 주지 않는다. 다만 이 브랜치 코드로 게시한 로컬·검증 DB에는 이전 문구로 v2에 동의한 기록이 남을 수 있다(서비스 DB 해당 없음).
- P2 `stage_evidence.implementation`: 코드 조회 결과 None이면 손상으로 처리한다(`SHAPE_ONLY` 구분). 회귀 테스트 `test_a_missing_code_snapshot_fails_the_excerpt_check`를 추가했고, 변이 확인을 마쳤다.
- 나머지 P2 4건은 [PR 본문 후속 작업](pr-stage-packs-body.md#후속-작업)에 기록했다.
- 검증:
  - docker 표준: 538 passed, 4 skipped.
  - opt-in(54372): 542 passed.
  - `check_contracts`: 통과. scripts 테스트: 31 passed. 프런트 build: 통과.
  - E2E 기본: 121 passed(게시 화면 문구 단언 갱신). `role-review-polling`: 10 passed.
  - 측정 DB 54373은 유지한다.
