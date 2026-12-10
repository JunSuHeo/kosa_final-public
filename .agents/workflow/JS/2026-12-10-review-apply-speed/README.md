# 검토 답 반영 속도: 직접 반영·검토 계획 이어받기·재검증 범위와 반복 제한

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 구현 완료, 테스트 미실행(검증은 별도 에이전트 담당)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) 구현·기록. 검증은 다른 에이전트가 맡는다.
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 배경은 [사용성 테스트 보고](../2026-12-09-persona-usability-test/report.md)(반영 1회 50초~1분, 최악 7회 반복·16분).
- 요청·목표: 내용 확인 화면에서 "변경 N건 반영하기" 한 번의 시간과 반복 횟수를 줄인다.
  - A. 보기 선택 답은 전체 revise 모델 호출 없이 직접 반영. 직접 반영할 수 없는 답이 섞이면 기존 경로를 쓴다.
  - B. 새 초안에 검토 계획(`_business_review_v1`)을 이어 붙여 review/prepare의 모델 호출과 자동 보정 job을 건너뛴다.
  - C. checklist_semantic은 바뀐 정책·기능만 다시 본다. 반영이 반복되면 새 차단 지적을 비차단으로 낮춘다.
- 완료 조건: A/B/C 구현, 각 동작의 백엔드 테스트 추가, `py_compile` 통과, backend.md 갱신. 실제 모델·서비스 DB·재시작은 쓰지 않는다.
- 변경 범위: `PRJ/backend/app/{worker,draft_checklist,business_review,planning_pipeline,generation}.py`, `PRJ/backend/tests/test_draft_checklist.py`, `PRJ/rules/backend.md`.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md(초안 검토 목록)
- `worker.py`의 revise·checklist 분기, `draft_checklist.py`, `business_review.py`, `main.py`(prepare_review·save_review_answer·apply_review_answers·decide), `planning_pipeline.py`, `checklist_evidence.py`, `decision_cards.py`, `screen_review.py`, `planning_mock.apply_review_answers`, `generation.revise_assumptions`
- 테스트 스타일: `tests/test_draft_checklist.py`(단위·client 통합)

## 계획

1. A 직접 반영 함수와 worker 분기 → 단위 테스트(성공·폴백 4종), 통합 테스트(revise 호출 0회)
2. B 계획 이어받기 → 단위 테스트(이어받음·새 질문·반영 실패 시 거부), 통합 테스트(`review_needs_preparation` false)
3. C 재검증 범위·반복 제한 → 단위 테스트(범위 계산, 늦은 지적 강등·확인 카드)
4. backend.md·작업 기록 갱신, `python3 -m py_compile`

## 판단·진행 요약

- 확인한 사실
  - 반영 1회는 revise(초안 전체 재작성) → 필요 시 시나리오 보완 → checklist_semantic → 새 초안 → prepare의 `business_review.build` 모델 호출(그리고 보정 job)로 이어진다. 새 초안에 계획이 없어 매번 prepare가 다시 돈다.
  - mock의 `planning_mock.apply_review_answers`가 이미 정책 확정·가정 교체를 결정적으로 한다. PRD 가정만 답한 경우는 `generation.revise_assumptions`가 문장만 받아 교체한다.
  - 승인은 계획 그룹 안의 카드가 모두 confirmed이고 차단 지적이 없어야 한다. 그룹 밖 경고는 `acknowledge_warnings`로 넘어간다.
- A 결정
  - 직접 반영 조건(`draft_checklist.direct_answers`): 반영 대기 카드의 답 문장이 모두 그 카드 보기의 `answer`(상세 입력 없는 보기)로만 이루어지고, 카드의 원래 질문이 미결정 정책 또는 PRD 가정이며, 대기 중인 검증 보정(`current_fixes`)이 없다. 정책은 statement=답, `confirmed`/`user`, 근거는 이번 반영 메시지의 답 인용이다(mock·저장 답 복원과 같은 형태). 근거 검사·복원은 기존 `check_revision`을 그대로 거친다.
  - 폴백: 자유 입력(change)·상세 입력·업무 공백·화면 이동 선택·검증 보정·재검증/보정 job. 직접 반영안에 새 차단 검증이 생겨도(누락 검수 시나리오 제외, 이후 기존 보완 단계가 처리) 폴백한다.
  - 정책만 확정하고 기능·화면 문장은 그대로라 어긋날 수 있다. 그래서 이어지는 checklist_semantic이 새 차단 지적을 내면 같은 job을 기존 revise 경로로 다시 처리한다(`partial.direct_rejected`, 직접 반영용 checkpoint 삭제). 이 경우 의미 검토 1회가 추가된다.
  - `plan["text_edits"]` 확장(보기별 교체 문장을 prepare 때 미리 받기)은 build 모델 출력 형식을 바꿔야 해 실제 모델 검증 없이 넣지 않았다.
- B 결정
  - 이어받는 조건(`draft_checklist.carry_plan`): 이전 계획이 현재 `card_version`이고, 새 초안의 모든 질문 행이 (a) 이전과 같은 ID·지문이며 반영 대기 상태가 아니었던 행, (b) 같은 대상에서 선택한 답 문장이 질문 자리에 들어간 행(교체된 PRD 가정), (c) C의 늦은 지적 경고 중 하나이고, 현재 이슈에 남은 검증 보정이 없고, 모의 보정(`simulation_recovery.repair`)이 필요 없을 때. 조건 한 줄 주석은 worker 호출부에 있다.
  - 이어받을 때 `fixes`·`text_edits`·`legacy_answers`는 비우고 `correct_now`·`repair_simulation`은 false로 둔다(반영 job에서 이미 처리). 화면 확인은 바뀌지 않은 정책·화면 쌍만 유지하고, 새로 확정된 쌍에는 모델 실패 시와 같은 표준 확인 항목(`business_review.screen_spec`, build의 mock 경로에서 추출)을 붙인다.
  - 보정 job(`business_correction`)은 반영 대기 답을 유지하므로 이어받지 않는다(기존 동작 유지).
- C 결정
  - 범위(`planning_pipeline.review_scope`): 바뀐 정책·기능 + trace로 연결된 정책·기능(바뀐 요구사항·기능·화면·시나리오에 연결된 정책, 바뀐 정책의 기능). `review_scope`를 의미 검토 입력에 넣고 "새 지적은 범위 안만, 이전 지적은 계속 재확인" 지시를 추가했다. 이전 지적을 코드로 남기지 않는 이유: 답한 업무 충돌(`planning-semantic`)은 대상 ID가 없어 범위로 판단할 수 없고, 모델이 해소 여부를 다시 봐야 한다.
  - 호출 생략: 반영 job에서 바뀐 정책·기능이 없고 모든 답이 PRD 가정이면 의미 검토를 건너뛰고 이전 지적을 `draft_revision.unchanged_issues`로 유지한다. 재검증·보정 job은 기존대로 전체를 본다.
  - 반복 제한: 반영 횟수를 새 초안의 `review_answers._apply_rounds.count`로 이어 센다(반영 job만 +1, 보정 job은 유지, 자유 AI 수정으로 새 계열이 되면 0). 3회째 반영부터(`REPEAT_APPLY_LIMIT=2`) 이전 지적에 없던 차단 지적과 업무 충돌은 `확정 후 IT 확인: ` 접두의 warning으로 바꾼다(`defer_new_findings`, 저장된 `checklist_semantic`에도 반영해 조회·승인과 같은 결과). 같은 대상(일반 대상 `planning`·`planning-semantic` 제외)의 기존 차단 지적이 있으면 표현이 달라도 차단을 유지한다.
  - 표시 방식: 기존 비차단 표시인 warning 카드다. `business_review.build`·`carry_plan`은 이 행을 보기 없는 단독 확인 카드(`late_group`)로 둔다. 모델이 결정 질문으로 바꿔 다시 반영을 요구하지 않게 하기 위함이다. 승인 전 확인 클릭은 필요하다. 구조·근거·원본 검사의 차단은 낮추지 않는다.
  - 근거: 보고서의 최악 사례(7회)에서 반복은 반영마다 새로 생기는 질문 때문이다. 2회까지는 기존처럼 막고, 그 뒤 새 지적은 확정 후 IT 상세 검토(역할 검토)에서 다시 다룬다.

## 변경 파일

- `PRJ/backend/app/draft_checklist.py`: `direct_answers`, `carry_plan`, `APPLY_ROUNDS`
- `PRJ/backend/app/business_review.py`: `LATE_FINDING`, `late_group`, `screen_spec`(mock 화면 확인 생성 추출), build에서 늦은 지적을 확인 카드로 분리
- `PRJ/backend/app/planning_pipeline.py`: `REPEAT_APPLY_LIMIT`, `review_scope`, `defer_new_findings`
- `PRJ/backend/app/generation.py`: 의미 검토의 `review_scope` 지시 1줄
- `PRJ/backend/app/worker.py`: 직접 반영 분기와 새 차단 검증 확인, 의미 검토 범위·생략·늦은 지적 강등·직접 반영 거부 시 재처리, 반영 횟수 저장, 계획 이어받기
- `PRJ/backend/tests/test_draft_checklist.py`: 아래 테스트 6개(파라미터 포함 9건)
- `PRJ/rules/backend.md`: 초안 검토 목록에 반영 속도 단락 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend/app | `python3 -m py_compile worker.py draft_checklist.py business_review.py planning_pipeline.py generation.py` | 통과 | 문법만 확인 |
| PRJ/backend/tests | `python3 -m py_compile test_draft_checklist.py` | 통과 | 문법만 확인 |
| PRJ/backend | `pytest tests/test_draft_checklist.py` 등 | 미실행 | 지시에 따라 검증 에이전트가 실행 |

추가한 테스트(`tests/test_draft_checklist.py`, 모두 미실행):

- `test_selected_answers_are_written_in_place_without_the_revision_model`
- `test_answers_the_draft_cannot_take_verbatim_go_to_the_revision_model` (free_text·detail·gap·fix)
- `test_review_plan_carries_over_when_the_revision_only_took_the_answers`
- `test_semantic_review_scope_follows_changed_policies_and_features`
- `test_repeated_applies_turn_new_semantic_blockers_into_confirm_only_cards`
- `test_selected_answers_apply_without_revision_call_and_skip_review_preparation` (client·PostgreSQL 통합, mock 모델)

미검증: 직접 반영 거부 뒤 재처리(`direct_rejected`), 3회째 반영의 worker 경로(반영 횟수 저장→강등), live 모델에서 `review_scope` 지시의 효과와 실제 소요 시간.

## 결과·인계

- 완료 내용: A/B/C 구현과 테스트 추가, backend.md 갱신.
- 남은 질문·위험
  - 직접 반영은 정책 문장만 바꾼다. 기능·화면 문장이 답과 어긋나면 의미 검토가 잡아 revise로 재처리한다. 이때는 이전보다 의미 검토 1회만큼 느리다. 어긋남을 못 잡으면 초안 안에서 정책과 화면이 다를 수 있다.
  - `review_scope`는 프롬프트 지시라 모델이 범위 밖 지적을 낼 수 있다. 결과를 코드로 거르지 않았다.
  - 강등 기준 2회와 `확정 후 IT 확인` 문구는 JS 확인이 필요하다. 강등된 항목은 승인본에 따로 저장되지 않는다(IT 상세 검토에서 다시 찾는 것을 전제).
  - 이어받은 계획의 새 화면 확인은 모델이 고른 것이 아니라 확정 정책·화면 쌍마다 붙는 표준 문구다.
  - 프런트엔드 변경은 없다(`review_needs_preparation`이 false면 prepare를 부르지 않는 기존 동작을 이용).
- 후속: 검증 에이전트의 pytest 실행, 격리 환경 live 1회로 반영 1회 시간 재측정(유료 호출은 JS 승인 필요).

## 2단계: 반영 job 없이 확정 (2026-12-10)

- 요청·목표: 내용 확인에서 답을 저장한 뒤 "변경 N건 반영하기" 없이 바로 현업 확인본으로 확정한다.
- 결정(JS): 직접 입력 답은 본문을 바꾸지 않고 확정본에 **현업 결정 메모**로 붙여 IT에 넘긴다. AI 의미 검토 지적은 확정을 막지 않고 확정 후 IT 확인 항목으로 넘긴다. 구조·근거 검사 차단과 '나중에 결정' 규칙은 그대로다.
- 완료 조건: 승인 경로의 결정적 반영·메모·미리보기, 프런트 확정 조건·미리보기, 계약·안내 문서 갱신, `py_compile`·`tsc -b --noEmit` 통과. 테스트 실행·실모델·서비스 DB·재시작 없음(오늘 지시).

### 구현

- `draft_checklist`: worker 직접 반영 로직을 `_writable`/`_write` 순수 함수로 나누고 `direct_answers`(동작 동일)와 새 `approval`이 함께 쓴다. `approval`은 보기 답을 본문에 쓰고(반영 전/후 문장 기록), 나머지 반영 대기 답은 `{kind: "answer"}` 메모, 의미 검토 지적만으로 된 미답 행·늦은 지적·행이 없는 차단 지적은 `{kind: "check"}` 메모, 그 밖의 미확인 행은 `left`로 센다.
- `main.approval_plan`: 구조·근거·첨부 검사를 쓴 본문으로 다시 실행한다. 새 차단이 생기면 아무 답도 쓰지 않고 모두 메모로 둔다. 초안 job의 의미 검토 지적(`SEMANTIC_REDO` 제외)은 차단에서 빼고, 화면 확인이 덮는 지적은 메모에서 뺀다(screen_actions로 감). 직접 편집 초안의 `planning-semantic`은 서버 검사라 계속 차단한다.
- `decide`: 쓰거나 메모할 답이 있으면 `review_token` 일치를 요구한다. 쓴 답의 정책 근거로 사용자 메시지(`checklist_evidence.APPROVE_PREFIX`)를 남기고, snapshot에 `decision_notes`를 붙여 revision을 저장한다.
- `get_project`: `proposal.approval_preview`(`ready`, `written`, `notes`). 검토 준비·job 진행 중에는 null.
- 저장 위치: `schema.DecisionNote`, `Snapshot.decision_notes`(선택, 최대 100). 보이는 곳: `Documents.tsx:PrdDocument`(작성자·공유 확정본), 확정본 Markdown(`main.markdown`)·JSON, PDF·개발 인계 Markdown(`handoff.business_plan`), 공유 snapshot(`shared_api.public_snapshot`), IT 상세 검토 조치(`spec_workflow.prepare`의 `현업 결정 메모` 항목, auto_spec이면 화면 조치처럼 명세에 미리 반영하고 IT 검증 대기).
- 프런트: `DraftChecklist`의 확정 버튼은 `approval_preview.ready`를 따른다. 확정 버튼 위에 "확정하면 이렇게 반영돼요"(반영 전/후, 현업 결정 메모·IT 확인 필요)를 표시한다. "변경 N건 반영하기"는 확정 가능하면 보조 버튼으로 남는다.
- 문서: `docs/spec/README.md`(초안 검토 목록의 확정 조건), `snapshot.schema.json`(pydantic으로 재생성, 추가분만 diff), `openapi.json`(오래된 파일이라 재생성하지 않고 `DecisionNote`·`decision_notes`만 삽입), `rules/backend.md`, `rules/frontend.md`.
- 테스트(추가·수정, 모두 미실행): `test_approval_writes_selected_answers_and_keeps_free_text_as_decision_notes`, `test_approval_sends_unanswered_semantic_findings_to_it_and_holds_other_open_rows`. 의미 검토 지적이 승인을 막는다고 기대하던 `test_existing_checklist_uses_latest_candidate_review_for_display_and_approval`, `test_existing_date_input_with_text_value_does_not_block_approval`의 409 기대를 `approval_preview`(ready·check 메모) 확인으로 바꿨다.

### 검증

| 실행 위치 | 명령 | 결과 | 한계 |
| --- | --- | --- | --- |
| PRJ/backend | `python3 -m py_compile` (main, draft_checklist, planning_pipeline, schema, checklist_evidence, handoff, spec_workflow, shared_api, tests/test_draft_checklist.py) | 통과 | 문법만 |
| PRJ/frontend | `npx tsc -b --noEmit` | 통과 | 타입만 |
| PRJ/backend | pytest | 미실행 | 오늘 테스트 실행 금지 |

### 남은 위험

- 승인 때 쓴 정책에는 화면 확인 항목이 새로 붙지 않는다(기능·화면 문장도 그대로). 정책과 화면이 어긋나면 IT 상세 검토에서 잡아야 한다.
- `approval_preview`는 GET 프로젝트마다 `review()`(원본 UI 카탈로그 조회 포함)를 한 번 더 실행한다. job 진행 중에는 계산하지 않는다.
- 직접 편집으로 만든 다음 수정안을 확정하면 이전 버전의 메모는 새 snapshot에 남지 않는다(이전 revision과 IT 조치 이력에는 남음).
- 의미 검토 지적이 확정을 막지 않으므로, 기존 e2e·통합 테스트 중 의미 지적으로 409를 기대하는 다른 테스트가 더 있을 수 있다(정적으로 찾은 두 건만 수정).

## 3단계: 초안 표시 뒤 현업 검토 가능까지 단축 (2026-12-10)

- 요청(JS): A 의미 검토 지적만이면 자동 보정 생략, B 구현 계획이 현업 검토를 막지 않게, C 검토 질문 준비를 worker에서 바로. 테스트 실행·실모델·서비스 DB·커밋 없음(오늘 지시).
- 측정 근거(live, 상세 기획 job 1건, gpt-6-luna): claim→draft_shown 30초(7호출). 그 뒤 79초 "초안을 정리하고 있어요": implementation 13.3 → experience 10.3 → semantic_review 4.1 → repair 22.6 → experience 12.9 → semantic_review 4.8(모델 합 68.0, 나머지 약 11초는 검사·저장). job 종료 뒤 /review/prepare의 business_review.build 약 10초.

### 확인한 사실

- experience 입력 후보에는 implementation이 들어 있었지만 출력(traces·scenarios·simulation)은 정책·요구사항·기능·화면 ID만 참조한다(planning_schema, prompts/business.v8.md experience 지시). semantic_review는 구현 계획을 보고 "근거 ID 연결은 서버가 본다"는 지시를 받는다. repair는 구현 계획을 포함한 전체 snapshot을 고친다.
- `semantic_validation.candidate_hash`는 최종 candidate 전체(구현 계획 포함)의 digest다. 구현 계획을 검토 가능 뒤에 채우면 hash가 바뀌어 `SEMANTIC_REDO` 차단이 생긴다.
- 보완 지연 중에는 승인·편집·검토 답변·prepare가 모두 IN_PROGRESS 409이고, 프런트도 job이 running이면 버튼을 막는다. 최종 트랜잭션은 review_answers를 통째로 쓴다.
- live `business_review.build`는 질문으로 묶이지 않은 차단 행을 `VALIDATE_RULE` fixes로 넣고, 그룹이 없으면 `correct_now` → prepare가 보정 job(revise 호출)을 시작한다. 그대로 두면 A로 건너뛴 보정이 보정 job으로 다시 생긴다.

### 결정

- 적용 범위: `business.v15` generate(`worker._process`의 `parallel`: enhanced·strict_draft·generate·`PARALLEL_DRAFT_VERSIONS`). 현재 '상세 기획 만들기'가 만드는 버전만이다. v14 이하·revise·repair·검토 반영은 그대로다. 새 prompt_version을 만들지 않은 이유: 프롬프트·스키마가 같고, 이전 코드가 남긴 v15 checkpoint(구현 계획·보정 결과)도 새 코드에서 그대로 이어진다(보정 결과 checkpoint는 A 조건이면 쓰지 않음).
- A: 첫 검사에서 `review()` 차단이 없고 의미 검토 conflicts가 없으며 의미 검토 issues만 차단이면 repair·experience 재실행·semantic_final을 하지 않는다. `partial.semantic_left_for_review=true`. conflicts가 있거나 결정적 차단이 있으면 기존 보정 경로다. 2단계 규칙으로 이 지적은 확정을 막지 않고 질문 카드 또는 IT 확인 메모가 된다. 이 표시가 있는 초안의 live build는 답하지 않은 의미 검토 지적을 자동 보정 fixes에 넣지 않는다(위 사실 4).
- B(축소안 채택): 구현 계획을 현업 검토 가능 뒤로 미루는 안은 택하지 않았다. 이유: (1) 검토 가능 상태에서 job이 계속 돌면 승인·검토 답변·prepare·편집의 IN_PROGRESS 409와 `validation_status`, 프런트 busy 처리를 모두 예외로 바꿔야 하고, 최종 저장이 사용자가 그 사이 저장한 review_answers·화면 확인·PLAN_KEY와 병합돼야 한다. (2) 구현 계획을 넣으면 candidate digest가 바뀌어 의미 검토 결과(semantic_validation)와 review_token·검토 행 지문이 무효가 된다. (3) 계산상 이득 차이가 작다(아래 표, 약 3초). 대신 구현 계획을 경험 설계와 동시에 실행하고 경험 설계 직후 합친다(`in_background`에 `keys` 인자 추가). semantic_review·결정적 검사·repair 입력은 이전과 같고, experience 입력에서만 구현 계획이 빠진다.
- B 확정 규칙: "기다리게 한다". 구현 계획은 job 종료 트랜잭션 전에 항상 채워지고, job이 끝나기 전에는 기존 IN_PROGRESS 409가 승인·검토를 막는다. 그래서 review_answers를 덮어쓸 사용자 변경이 존재할 수 없고, 확정본의 implementation·implementation_evidence 계약도 그대로다.
- 재시작: 구현 계획 결과는 job 스레드가 합칠 때 저장된다. 합치기 전에 worker가 죽으면 재개 때 stage 루프가 implementation을 다시 백그라운드로 실행한다(그 호출만 반복 가능, at-least-once). 미리 생성은 같은 경로로 checkpoint를 모두 저장하므로 넘겨받기(ready·실행 중)도 그대로다.
- C: `main.prepare_review`를 `review_basis`(규칙·이전 job 문맥·의미 검토 지적), `build_review_plan`(build+fallback), `save_review_plan`(잠금 안의 계획 저장·보정 job 시작)으로 나누고 API와 worker가 같이 쓴다. worker는 최종 트랜잭션 직전 job이 사용자 running이고 `needs_business_review`가 참이면 계획을 만든다(`prepared_review`). 최종 트랜잭션에서 job을 `waiting_review`로 바꾸고 메시지를 남긴 뒤, savepoint 안에서 저장된 proposal의 candidate·issues·review_answers digest가 같고 계획이 없을 때만 저장한다(`store_review_plan`). 실패는 로그만 남기고 저장하지 않는다. 중복: job이 진행 중인 동안 프런트 prepare는 409이고, 저장은 job 종료와 같은 트랜잭션이라 프런트가 이후 보는 행에는 이미 계획이 있다. 프런트 변경 없음(`review_needs_preparation`이 거짓이면 prepare를 부르지 않는 기존 동작).

### 예상 단축(계산, 미측정)

| 경우 | 이전(draft_shown → 질문 준비 완료) | 변경 뒤 | 근거 |
| --- | --- | --- | --- |
| 의미 검토 지적만 있는 초안(측정 job) | 79 + 10(prepare) ≈ 89초 | max(13.3, 10.3) + 4.1 + 10(build) = 27.4 + 고정 약 5 → 약 32초 | A로 22.6+12.9+4.8 제거, B로 10.3 겹침, C로 prepare 왕복 제거 |
| 결정적 차단이 있는 초안 | 약 89초 | 약 78초 | B만 적용(10.3초) |
| 구현 계획을 검토 가능 뒤로 미루는 안(미구현) | - | 10.3 + 4.1 + 10 = 24.4 + 고정 | 축소안과 약 3초 차이 |

모델 호출 수: A 경로 3회 감소(repair·experience·semantic_review), B 동일, C는 prepare가 하던 1회를 job 안에서 한다. 계획을 저장하지 못하면(드묾: 저장 전 행이 바뀜·기타 오류) 프런트 prepare가 다시 1회 호출한다.

### 변경 파일

- `PRJ/backend/app/worker.py`: 구현 계획 백그라운드 실행·합치기, A 조건, `prepared_review`·`store_review_plan`와 최종 트랜잭션 호출
- `PRJ/backend/app/planning_pipeline.py`: `in_background(..., keys=POLICY_KEYS)`
- `PRJ/backend/app/main.py`: `review_basis`·`build_review_plan`·`save_review_plan`로 prepare_review 분리(동작 동일), `semantic_left_for_review` 전달
- `PRJ/backend/app/business_review.py`: 표시된 초안의 의미 검토 지적을 live 자동 보정 fixes에서 제외
- `PRJ/backend/tests/test_parallel_draft.py`: 테스트 4개 추가(미실행)
- `PRJ/rules/backend.md`, `PRJ/docs/spec/README.md`

### 검증

| 실행 위치 | 명령 | 결과 | 한계 |
| --- | --- | --- | --- |
| PRJ/backend | `python3 -m py_compile app/worker.py app/main.py app/planning_pipeline.py app/business_review.py tests/test_parallel_draft.py` | 통과 | 문법만 |
| PRJ/backend | pytest | 미실행 | 오늘 테스트 실행 금지 |
| - | live 측정 | 미실행 | 유료 호출은 JS 승인 필요 |

추가 테스트(미실행): `test_implementation_runs_beside_experience_and_joins_before_the_semantic_review`, `test_semantic_only_findings_skip_the_automatic_repair`, `test_the_draft_job_stores_the_business_review_plan_so_prepare_needs_no_model_call`, `test_a_plan_built_for_another_draft_is_not_stored`.

### 남은 위험

- mock에서도 `needs_business_review`가 참인 v15 초안은 worker가 계획을 저장하고, 필요하면 보정 job을 시작한다(이전에는 테스트가 prepare를 부를 때만). v15 초안 뒤 job 상태를 `waiting_review`로 기대하는 기존 테스트(`test_business_readiness`·`test_draft_prefetch` 등)가 보정 job 때문에 `completed`를 보거나, prepare 결과를 기대하는 테스트가 달라질 수 있다. 실행 확인 필요.
- A 뒤 의미 검토 지적은 자동으로 고쳐지지 않는다. 모델 질문 카드로도 안 묶이면 확정 때 IT 확인 메모로만 남아 초안 품질이 이전(보정 1회)보다 낮을 수 있다.
- experience가 구현 계획 없이 작성된다. 시나리오 ID가 구현 작업 ID와 겹치면 결정적 검사 차단이 되어 기존 보정 경로로 간다(드묾).
- worker의 build는 job 안에서 실행되어 화면은 그동안 "초안을 정리하고 있어요"를 표시한다("질문을 모으고 있어요" 대신).
- 백그라운드 구현 계획 호출은 경험 설계가 실패·취소돼도 응답까지 남는다(저장하지 않음). WORKER 스레드 풀 4개를 정책 호출과 공유한다.
