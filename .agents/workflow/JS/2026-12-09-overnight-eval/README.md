# 동결본 야간 검증 (2026-12-09)

- 날짜: 2026-12-09 00:15~02:50 (Asia/Seoul)
- 상태: 완료. JS 결정(12-09): 결과는 "이런 측정 결과가 있었다"는 기록으로만 남기고 결론·발표 주장에 쓰지 않는다. 브랜치 `eval/sol-2026-12-09`로 PR
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 실행·집계·기록. 하위 작업자 1명(Claude Opus) — 평가 스크립트를 현재 흐름·OpenRouter에 맞춤, 예산 가드, 인용 recall 스크립트, 파일럿
- 요청·목표: JS가 자는 동안 동결 `main`(5d29a89)에서 (1) 전체 회귀 (2) 발표용 검색 수치 재현 (3) 하위 코딩 평가 재실행 (4) 기획서 인용 recall을 돌린다. 유료 호출은 OpenRouter로만, 합계 US$15 이하.
- 완료 조건: 네 항목의 실제 실행 결과와 한계, 비용 기록. 서비스 DB·서비스 재시작·`main` 커밋 없음.
- 변경 범위: `PRJ/scripts/downstream_eval/`, `PRJ/scripts/knowledge_retrieval/citation_recall.py`(신규), `PRJ/scripts/or_budget.py`(신규), `PRJ/scripts/tests/`, `PRJ/docs/`(사전 등록 정정 6·인용 recall 보충), `PRJ/rules/backend.md`, 이 기록. 제품 코드는 바꾸지 않았다.

## 결과 요약

| 항목 | 결과 | 구분 |
| --- | --- | --- |
| 1. `make test` 3회 | 3회 모두 726 passed, 5 skipped, 실패 0 (178·203·255초) | 실제 실행, 격리 DB |
| 1. `make e2e` 2회 | 1회차 151 passed / 11 failed, 2회차 150 / 12 | 실제 실행, 격리 Compose, mock AI |
| 2. 골든셋 v3(476) | `llm_vote_w2` 0.944, `rerank_fill` 0.9715. 근거 묶음 476/476 이전과 동일 | 실제 실행, 저장 응답, 유료 0 |
| 2. 골든셋 v4(434) | `llm_vote_w2` 0.9677, `rerank_fill` 0.9787. 근거 묶음 434/434 이전과 동일 | 실제 실행, 저장 응답, 유료 0 |
| 3. 하위 코딩 평가 16회 | **열세 Studio 6 / 단독 LLM 7** (12-06: 4 / 7). 회귀 0 / 0 | 실제 호출(문서 OpenRouter, 에이전트 Codex) |
| 4. 기획서 인용 recall | **0.797 [0.717, 0.873]** (30케이스 × 2회, 실패 0). mes-fe 0.868, mes-backend 0.717 | 실제 호출(OpenRouter) |
| 비용 | OpenRouter 누적 usage 8.472 → 9.916, **약 US$1.44**(파일럿 포함, 다른 세션 사용분이 섞였을 수 있음). 인용 recall job 비용 합 US$1.15 | 상한 US$15 |

## 확인한 사실

### 1. E2E 실패
- 두 회 모두 실패한 10개는 SY 기록 [PR #100 E2E 실패 조사](../../SY/2026-12-08-pr100-e2e-regressions/README.md)에서 "기준 커밋에서도 실패, 후속 정비 대상"으로 남긴 것과 같다: shared-api-spec, shared-projects(ID·버전), simulation, source-planning, studio, users, visual-fit, workflow-review 2개, workspace-width.
- `native-source-bridge`(원본 폼 click): 전체 실행에서는 두 번 모두 실패, 단독 `--repeat-each 3`은 12/12 통과. 순서·상태 의존으로 추정(원인 미확인).
- `business-journey`(질문 평가 저장 실패 후 재전송): 2회차에서만 실패. fixture 초기화가 500. 단독 3회 51/51 통과. 간헐 실패로 판단.

### 2. 검색 재현
- v4 첫 실행은 `rerank_fill` 434건 모두 `planning_content_rerank_failed type=KeyError`로 기본 순서가 됐다. 원인은 입력 파일: scratch의 `reranks.json`은 `text`·`prompt_chars`가 없는 측정 형식이다. `content_rerank.py export`로 제품 형식을 다시 만들어 재실행하니 434/434 일치. 측정 결과 자체는 문제없다.

### 3. 하위 코딩 평가
- 현재 제품 흐름(원본 UI 준비 → 게시 → 대화)은 jpetstore(JSP)에서 UI 준비가 `unsupported`로 끝나 문서를 만들 수 없다(계약과 일치). 그래서 12-06과 같은 직접 생성 경로(`--flow generate`, `prepare_ui=false`)로 만들었다. 사전 등록 정정 6으로 적었고 **JS 확인이 필요하다.**
- 문서: Studio 3/4 성공, 단독 LLM 4/4. petstore-08 Studio는 초안 검증이 `blocked`(연결된 기능 없음, 정한 업무 기준과 다른 문장 2건)로 승인 409 → 재생성 없이 `doc_generation_failed` 기록.
- 문서가 있는 과제에서 Studio는 6/6 통과. 단독 LLM은 petstore-08 r2 빌드 오류 1회. 12-06에 실패한 petstore-12 Studio 문서는 이번에 만들어졌고 2/2 통과했다.
- 기록: `PRJ/.research/downstream-eval/rerun-1209/`(문서), `rerun-1209-runs/summary.md`(Git 제외, worktree `kosa-overnight-1209`).

### 4. 인용 recall
- 정의: 초안 `implementation.tasks[].existing_targets` 경로 중 정답 파일 비율. golden_v3_reviewed MES 399개에서 시드 20261209로 30개, 각 2회.
- 모델에 준 근거 묶음 recall은 0.969인데 초안 인용은 0.797이다. 근거에는 정답이 들어가지만 초안이 평균 3.8개 경로만 적으며 일부를 빠뜨린다.
- 기록: `PRJ/.research/citation-recall/main-1209/`(Git 제외).

## 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| 루트 | `make test` ×3 | 726 passed ×3 | 실제 실행 |
| 루트 | `make e2e` ×2 | 11·12 failed(위 참고) | 실제 실행, mock AI |
| PRJ | `scripts/e2e.sh tests/native-source-bridge.spec.ts --repeat-each 3` | 12 passed | 실제 실행 |
| PRJ | `scripts/e2e.sh tests/business-journey.spec.ts --repeat-each 3` | 51 passed | 실제 실행 |
| PRJ/backend | `evaluate.py --strategies llm_vote_w2,rerank_fill` v3·v4 | 묶음 476/476, 434/434 일치 | 격리 pgvector(tmpfs, down -v) |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 124 passed | mock(하위 작업자 실행) |
| PRJ | `make_studio_doc.py --flow generate` ×4, `make_llm_doc.py` ×4 | 7 성공, 1 blocked | 실제 호출 |
| PRJ/backend | `run_agent.py run` ×14, `record-doc-failure`, `summarize` | 열세 6 / 7 | 실제 Codex 호출 |
| PRJ | `citation_recall.py run`·`summarize` | 60/60 완료 | 실제 호출 |

모든 격리 스택(`dse1209-*`, `studio-ov1209-*`, `kosa-e2e-*`, `kosa-test-*`)은 내렸다. 서비스 스택·DB는 건드리지 않았다.

## 추가 실행: 문서 모델 gpt-6.2-sol (정정 7, 2026-12-09 08:50~10:35)

- 요청: JS가 두 군 모두 문서 모델을 OpenRouter `openai/gpt-6.2-sol`로 바꿔 16회를 다시 돌리라고 했다. 다른 조건은 정정 6 재실행과 같다(직접 생성 경로, 코딩 에이전트 Codex `gpt-6.2-sol`).
- 변경: `make_studio_doc.py`의 기대 모델을 `EVAL_DOC_MODEL`로 바꿀 수 있게 함(기본값 유지), 사전 등록 정정 7. 브랜치 `eval/sol-2026-12-09`.
- 문서: 8/8 생성(호출 기록 모델 모두 `openai/gpt-6.2-sol` 확인). petstore-08 Studio 문서도 이번에는 승인까지 갔다.
- 결과: **열세 Studio 3 / 단독 LLM 5**. 회귀 Studio 3(petstore-12) / LLM 0, 빌드 오류 1 / 2, 범위 밖 수정 14 / 2.

| 과제 | Studio | 단독 LLM |
| --- | --- | --- |
| petstore-01 | 2/2 | 2/2 |
| petstore-02 | 1/2 (r2 빌드 오류) | 2/2 |
| petstore-08 | 0/2 (합격 테스트 실패) | 1/2 |
| petstore-12 | 0/2 (합격 실패, 회귀 1·2) | 0/2 (빌드 오류 ×2) |

- luna 문서(6 / 7)보다 두 군 모두 낮다. 모델을 올려도 Studio 우위는 나오지 않았다. 과제당 2회라 변동이 커서 원인(문서 길이·범위 차이 등)은 확인하지 않았다.
- 비용: OpenRouter 누적 usage 9.948 → 11.805, **약 US$1.86**. 12-09 전체 누계 약 US$3.33 / 상한 15.
- 기록: `PRJ/.research/downstream-eval/rerun-1209-sol/`, `rerun-1209-sol-runs/summary.md`(Git 제외). 격리 스택 `dsesol-*`는 모두 내렸다.

## 결과·인계

- JS 결정(12-09): 정정 6·7 재실행 결과(luna 6 / 7, sol 3 / 5)는 측정 기록으로만 남긴다. 판정을 결론으로 내세우지 않는다.
- 후속 후보: E2E 기준 실패 10개 정비(SY 기록), `native-source-bridge` 순서 의존 원인, petstore-08 blocking 원인.
