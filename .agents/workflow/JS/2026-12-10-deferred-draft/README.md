# 첫 초안 보완 지연과 실행 중 미리 생성 넘겨받기

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료(mock 검증). live 측정은 JS가 별도로 진행
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(Opus) 구현·mock 테스트·문서. 모델 호출 없음
- 공동 작업의 대표 기록·관련 팀원 기록: 이전 작업 [상세 기획 첫 초안 미리 생성](../2026-12-10-draft-prefetch/README.md), [live 측정](../2026-12-10-draft-prefetch/live-test.md)
- 요청·목표: '상세 기획 만들기' 클릭부터 첫 초안 표시까지 20초 또는 그에 가깝게(`business.v14`, 대화 시작 모드). live 로그 기준 지금은 클릭 뒤 약 100초다.
- 완료 조건: (1) 이전 기록의 "B. 보정 지연" 구현: prd·features·flow·wireframes가 나오면 초안을 먼저 보이고, 구현 계획·경험·의미 검토·보정은 뒤에서 진행하며 그동안 승인·편집·검토는 409. (2) 실행 중 미리 생성을 버리지 않고 사용자 job으로 넘겨받기. (3) mock 테스트와 격리 Compose의 backend 전체 실행, frontend build.
- 변경 범위: `PRJ/backend/app`(worker·draft_prefetch·main·draft_checklist·job_queue), migration 027, 테스트, `PRJ/frontend/src`(App·Chat·types), 계약·안내 문서
- 브랜치·worktree: `js/deferred-draft-2026-12-10` / `kosa_final-public-deferred`(main c70cb06 기준). 커밋·push 하지 않음

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·frontend.md·infra.md
- 이전 기록의 단계별 시간: readiness 1.8, policy_extract 2.6, policy_check 6.0, prd 7.3, features 9.1, flow 5.6, wireframes 6.4(여기까지 약 38초), implementation 23.3, experience 10.2, semantic_review 3.6, repair 32.6, experience 18.8, semantic_review 4.3
- 소스: `worker.py`(`_process`·최종 트랜잭션), `draft_prefetch.py`(`adopt`), `planning_pipeline.py`(`call`·`wait_questions`·`semantic_results`), `main.py`(`add_job`·`decide`·`manual_edit`·`prepare_review`·`current_checklist`·`cancel`·`get_project`), `draft_checklist.validation_status`, `question_feedback.is_first_draft`, `draft_revision.state`, `App.tsx`·`Chat.tsx`·`DraftChecklist.tsx`

## 계획

1. 차단 경로 확인 → 각 409 경로를 소스에서 대조
2. worker 보완 지연 구현 → mock 테스트(표시 시점 상태·409·최종 교체·실패/취소)
3. 미리 생성 넘겨받기 → mock 테스트(실행 중 호출 수·대기 중·재요청 멱등·ready 0회·불일치 폐기)
4. 화면 표시 → `npm run build`
5. 격리 Compose 전체 backend 실행 → 기준 실패 4건 외 실패 없음 확인

## 판단·진행 요약

- 확인한 사실:
  - 승인·거절(`decide`), 직접 편집(`manual_edit`), AI 수정·재생성(`add_job`), 검토 답변·화면 확인·반영·재검증(`current_checklist`)은 이미 프로젝트의 `IN_PROGRESS` job이 있으면 409다. 첫 초안 평가는 `is_first_draft`가 job `waiting_review`를 요구해 409다.
  - `review/prepare`는 첫 조회에서 진행 중 검사를 하지 않고(카드 업그레이드 때만) 모델 호출 후 `review_answers`를 쓴다 → 보완 중 초안에서 실행되면 최종 교체 때 결과가 버려진다. 새 409 가드가 필요했다.
  - `semantic_results`는 candidate에 planning이 없으면 의미 검토 차단을 만들지 않는다. 먼저 보인 초안에는 planning이 없으므로, job이 실패·취소된 뒤 proposal을 남기면 의미 검토 없이 승인 가능해질 수 있다.
  - `draft_revision.state.has_draft`는 상태와 무관하게 job_id가 있는 proposal이 하나라도 있으면 true다 → 실패 시 superseded로만 바꾸면 사용자가 생성을 다시 할 수 없다.
  - v14는 `ASSUMPTION_DRAFT_VERSIONS`라 초안 이후 단계에서 질문(`awaiting_answers`)으로 가지 않는다.
  - 화면은 job이 queued/running이면 `busy`로 직접 편집·수정 요청·검토 준비·확정 버튼을 이미 비활성화하고 1.3초 polling을 계속한다.
- 선택과 이유:
  1. 같은 proposal 행 교체(새 행 아님): `studio_proposals.job_id` UNIQUE를 바꾸지 않아도 되고, 보완 중에는 모든 변경·검토 경로가 409라 교체 시점에 사용자가 만든 검토 상태(review_answers·token·화면 확인)가 없다. 최종 트랜잭션은 candidate·summary·issues·diff·review_answers·review_changes를 새 값으로 바꾸므로 review_token·changed_block_ids·validation은 다음 조회에서 새 candidate로 다시 계산된다. proposal ID와 created_at(=초안 표시 시각)은 유지.
  2. 실패·취소 시 proposal 삭제(유지+차단 대신): 위 `semantic_results`·`has_draft` 사실 때문에 남기면 승인 우회 또는 재시도 불가가 생긴다. 삭제하면 "첫 초안 생성 실패" 상태와 같아 기존 다시 시도 경로를 그대로 쓴다. 대가: 이미 본 초안이 사라진다.
  3. 대상은 `READINESS_DRAFT_VERSIONS` generate(`enhanced`)만. revise·repair·검토 반영·이전 버전은 그대로.
  4. 보완 중 상태 표시는 기존 `validation.state="running"`을 재사용(proposal의 job이 queued/running이면). 프런트 DraftChecklist가 이미 이 상태로 확정을 막는다.
  5. 넘겨받기: 미리 생성 행 자체를 사용자 job으로 바꾼다(새 행 삭제, 상태를 사용자 queued/running으로). worker는 claim 때 `prefetch=True`를 기억하므로 저장 시점(`show_draft`, 최종 트랜잭션)에서 DB 상태를 다시 읽어 사용자 job으로 끝낸다. claim은 읽은 상태에서만 전환해 넘겨받기와 경합해 사용자 job을 다시 prefetch로 되돌리지 않게 했다.
  6. 넘겨받은 job의 ID는 미리 생성 행 ID라 요청 ID와 다르다. 같은 요청 ID 재요청이 409가 되지 않도록 `studio_jobs.request_id` 열(migration 027)을 추가했다. partial에 넣는 방법은 실행 중 worker가 다음 저장에서 partial을 덮어써 쓸 수 없었다.
- 실패·대안·범위 변경:
  - 처음 실행에서 기존 `test_running_prefetch_is_adopted_from_its_last_checkpoint`가 실패(넘겨받기로 첫 process에서 끝나 두 번째 process 호출이 0회) → 새 동작 테스트로 교체.
  - (수정됨) 처음 구현은 `show_draft`를 wireframes 직후에만 불러, wireframes 이후에 넘겨받은 job은 초안이 최종 완료 때야 보였다. live S3(대화 턴 41초 뒤 클릭, 넘겨받을 때 implementation 단계·7회 호출)에서 t1=t2=클릭 후 84.1초로 확인(S2 +12초 클릭은 29.4초). 수정: `show_draft`를 멱등으로 바꾸고(표시 후·미리 생성 상태면 no-op) 후처리 호출(implementation·experience·semantic_review·repair) 직전마다 부른다(`post_generate`). 넘겨받은 job은 진행 중이던 호출이 끝난 뒤 다음 호출 직전(=다음 checkpoint)에 초안을 보인다. 진행 중 호출이 마지막 후처리 호출이면 최종 완료와 같이 보인다.
  - API `adopt` 트랜잭션에서 바로 보이는 방안은 택하지 않았다: candidate 생성이 worker 문맥(readiness의 screen_decisions, 원본 표 열 `original_grids`, native catalog 구조 보정, 문서 입력)에 묶여 있어 API에 같은 로직을 복제해야 하고, API 요청 안에서 코드 snapshot 조회 같은 무거운 작업이 생긴다. 대가: 진행 중 호출이 repair(약 30초)면 그만큼 늦다.
  - `prefetch_ready` 이어받기는 호출 0회로 바로 끝나므로 그대로 둔다.
  - 화면 Playwright E2E는 추가·실행하지 않았다(아래 미확인).

## 변경 파일

- `PRJ/backend/app/worker.py`: `show_draft`(wireframes 뒤 proposal 선저장, 로그 `draft_shown`), 최종 트랜잭션의 같은 행 교체·넘겨받은 상태 허용·prefetch 판정을 DB 상태로, `fail`(실패 시 선저장 proposal 삭제), claim을 읽은 상태 조건부로, 재시작 때 자기 proposal은 초안 존재 검사에서 제외, 완료 로그 `planning_job_finished … deferred=`
- `PRJ/backend/app/draft_prefetch.py`: `adopt`의 queued/running 넘겨받기(로그 `draft_prefetch_taken_over`)
- `PRJ/backend/app/main.py`: `add_job` 멱등 조회에 `request_id`, `cancel`에서 선저장 proposal 삭제, `prepare_review`에 proposal의 job 진행 중 409
- `PRJ/backend/app/draft_checklist.py`: `validation_status`가 proposal 자신의 job이 queued/running이면 `running`
- `PRJ/backend/app/job_queue.py`: `require_schema`에 027
- `PRJ/backend/migrations/027_job_request_id.sql`(신규): `studio_jobs.request_id` + 부분 유일 인덱스
- `PRJ/backend/tests/test_draft_prefetch.py`: 실행 중 이어받기 테스트를 넘겨받기 테스트로 교체, 대기 중 넘겨받기·보완 지연(표시·409·최종 교체)·실패/취소 테스트 추가, `press_generate`에 요청 ID 인자
- `PRJ/frontend/src/App.tsx`: 보완 중 초안 자동 열기(1회)·버전 줄 `보완 중` 표시, `Chat.tsx`: 초안 카드 `보완 중`, `types.ts`: `Proposal.job_id`
- 문서: `PRJ/docs/spec/README.md`(확정과 수정의 예외, 보완 지연·넘겨받기 계약), `PRJ/rules/backend.md`·`frontend.md`·`infra.md`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `STUDIO_COMPOSE_PROJECT=planning-studio-deferred-test docker compose -p planning-studio-deferred-test --profile test run --build --rm test uv run --frozen pytest -q` | 796 passed, 5 skipped, 4 failed | 실패 4건은 과제에 명시된 main 기준 실패와 같음(`test_attachments::test_pdf_revision_is_single_call_preserves_documents_and_enforces_one_use`, `test_native_ui` publication/bundle 3건). mock·tmpfs `studio_test` DB |
| PRJ/ | 같은 프로젝트에서 `tests/test_draft_prefetch.py`(소스 볼륨 마운트) | 10 passed | 신규·교체 4건 포함 |
| PRJ/ | (S3 수정 후) 같은 격리 프로젝트, `--build`로 `tests/test_draft_prefetch.py` 후 전체 | 11 passed / 전체 797 passed, 5 skipped, 4 failed | 실패 4건은 기준 실패와 같음. 새 테스트: experience 호출 중 넘겨받으면 다음 semantic_review 호출 전에 proposal 존재·job running·validation running, 최종은 같은 proposal ID, 호출 중복·유실 없음. 정리 `down -v`·이미지 삭제 |
| PRJ/frontend | `npm ci && npm run build`(tsc -b + vite build) | 통과 | 타입 검사 포함 |
| PRJ/ | `node --experimental-strip-types frontend/tests/simulation.test.ts` | 통과(fail 0) | 이번 변경과 무관한 단위 검사 |
| PRJ/ | `down -v --remove-orphans`, 테스트 이미지 삭제 | 정리됨 | 서비스 Compose `planning-studio-supabase`·DB에는 연결하지 않음 |
| - | Playwright E2E, live 모델 호출 | 미실행 | E2E fixture는 `business.v7/v8`이라 이 경로를 타지 않음. live는 JS가 별도 측정 |

테스트가 확인한 것(mock):
- 보완 중(experience 호출 시점): proposal 존재·job running·candidate에 planning 없음·`validation.state=running`·첫 초안 평가 대상 아님·메시지 추가 없음, 승인·거절·직접 편집·AI 수정·검토 준비·검토 반영·평가 모두 409. 끝난 뒤 같은 proposal ID에 planning 있는 candidate, job `waiting_review`, 메시지 1건, proposal 행 1개.
- 실패(experience에서 예외): job failed, proposal 없음, `has_draft=false`, 생성 재요청 201. 취소: 200, job cancelled, proposal 없음.
- 실행 중 넘겨받기(flow 호출 중 클릭): 응답 job ID = 미리 생성 ID·상태 running, 미리 생성 행 없음, flow 호출 1회·usage 수 = 실제 호출 수, 메시지 1건, 같은 요청 ID 재요청이 같은 job, 재처리 호출 0회. 대기 중 넘겨받기: 같은 ID·queued·사용자 job으로 조회됨.
- 기존: ready 이어받기 모델 호출 0회, request·기준 버전 불일치 폐기, 질문·실패 시 조용히 종료, 플래그 off.

## 결과·인계

- 완료 내용: 위 변경. 커밋·push·서비스 재시작 없음.
- 기대 효과(추정, 미측정): 미리 생성 없이 클릭하면 초안 표시가 readiness~wireframes 호출 합(약 38초)+대기. 클릭 전에 미리 생성이 일부 진행됐으면 그만큼 줄어든다. 20초 안은 미리 생성이 클릭 전에 policy_check 이상을 끝낸 경우에만 기대할 수 있다.
- 미확인·남은 작업: live 측정, 브라우저 화면 확인(자동 열기·배지), 넘겨받은 job의 partial에 `prefetch_inputs`가 남는 점(응답 크기만 늘고 동작 영향 없음), API 로거 INFO 미출력으로 `draft_prefetch_taken_over`가 API 로그에 안 보일 수 있음(이전 기록의 추정과 같음).

## live 측정 결과

- 2026-12-10 실제 모델 격리 측정: [결과](live-test.md). 클릭→초안 S1(미리 생성 off) 43.1초, S2(대화 12초 뒤 클릭) 29.4초, S3'(42초 뒤, 수정 후) 10.6초. 약 US$0.20.
- 2026-12-10 v15 재측정: [결과](live-test.md#2차-측정-businessv15-정책-단계-병렬화-같은-날). 클릭→초안 V1(off) 34.0초, V2(12초 뒤) 21.1초, V3(42초 뒤) 13.9초. 약 US$0.15.

## live 측정 방법(JS 진행용)

- 환경: 이 worktree의 `PRJ/`에서 별도 Compose 프로젝트·포트·볼륨(예: `STUDIO_COMPOSE_PROJECT=deferred1210-live`, `-p deferred1210-live`, API 8079). `APP_ENV=local AUTH_MODE=mock AI_MODE=live`, `STUDIO_WORKER_REPLICAS=1`. 원본 UI 게시 데이터 준비는 [이전 live 측정](../2026-12-10-draft-prefetch/live-test.md#환경과-확인)과 같다. migration 027은 API·worker 시작 시 자동 적용(`/health`와 `studio_schema_migrations`에서 확인).
- 시나리오 1(보완 지연만): `DRAFT_PREFETCH=false`. 질문 없는 대화 턴 뒤 t0에 `POST /api/projects/{id}/jobs`(화면 버튼과 같은 body).
- 시나리오 2(넘겨받기+보완 지연): `DRAFT_PREFETCH=true`. 질문 없는 대화 턴 뒤 약 11초 후 t0 클릭(실사용 간격). 응답 job `id`가 미리 생성 ID이고 status가 running/queued면 넘겨받기. DB `studio_jobs.request_id`가 요청 ID.
- 초안 표시 시각 t1: `GET /api/projects/{id}`(1.3초 간격)에서 `proposal`이 처음 생기고 `job.status`가 `running`, `proposal.validation.state`가 `running`. worker 로그 `draft_shown job=… calls=N`. DB `studio_proposals.created_at`(job_id=해당 job).
- 보완 완료 시각 t2: `job.status`가 `waiting_review`. worker 로그 `planning_job_finished … deferred=True`. DB `studio_jobs.updated_at`(status `waiting_review`). proposal ID는 t1과 같아야 한다.
- 호출 수: job `usage` 길이(넘겨받기면 미리 생성 때 호출 포함). 버려진 호출 없음은 usage의 stage 목록에서 readiness~implementation이 한 번씩만 있는지로 본다(experience·semantic_review는 repair가 있으면 두 번이 정상).

## 추가 작업 3: 첫 초안까지의 순차 호출 줄이기 (business.v15)

- 요청: 대화 응답 12초 뒤 클릭 → 초안 20초 이내, 미리 생성 없는 경우도 최대한 단축. live 단계 시간(S1, gpt-6-luna): readiness 1.8, policy_extract 6.1, policy_check 7.5, prd 5.3, features 8.6, flow 5.4, wireframes 5.9 = 순차 40.6초. live 결과는 [live-test.md](live-test.md).
- 확인한 의존성(소스 기준, 모델 입력은 context 전체 JSON):
  - readiness: 메시지·결정·원본 UI 전체. 질문이 남으면 job을 멈추는 유일한 지점(v14·v15는 `ASSUMPTION_DRAFT_VERSIONS`라 policy_check 충돌·의미 검토 충돌은 멈추지 않음).
  - policy_extract: 메시지(답변 포함)·기준 snapshot 정책·코드 근거·문서만 읽음 → readiness와 무관.
  - policy_check: `{**context, policies, decisions}` → readiness가 정한 screen_decisions·좁힌 native_ui와 추출 결과를 읽음.
  - prd→features→flow→wireframes: 각각 앞 단계 결과(`generated`)와 `planning_policies`·`policy_gaps`·`policy_conflicts`를 읽음. features의 actor는 prd.roles, 화면은 flow 노드(node_id)를 참조하므로 이 사슬은 실제 의존이라 병렬화하지 않음.
  - reasoning effort는 이미 `low`(OpenAI·OpenRouter 모두). 더 낮은 값의 지원 여부는 live 없이 확인할 수 없어 바꾸지 않음.
  - 출력 줄이기: 작성 단계 출력은 모두 화면에 쓰임. policy_check가 정책 전체를 다시 내보내는 부분(1267 토큰)은 차이만 내보내게 바꿀 수 있지만 스키마·검증 변경이라 보류.
- 선택: `business.v15`(프롬프트 파일·스키마는 v14와 같고 실행 순서와 작성 단계의 정책 입력만 다름).
  1. policy_extract를 readiness와 동시에 실행(입력이 같아 결과 동일).
  2. policy_check를 prd 시작과 동시에 실행(입력은 serial과 동일). prd~wireframes는 추출된 정책으로 작성(gaps·conflicts 없음). implementation 직전에 점검 결과를 합쳐 이후 단계·proposal 정책은 이전과 같음.
  - 버린 대안: 투기적 prd(점검 결과가 추출 결과와 같을 때만 유지)는 점검이 거의 항상 상태·gaps를 바꿔 적중률이 낮다고 판단. 작성 단계가 정책을 전혀 기다리지 않는 안(readiness만 기다림)은 1.8+25.2=27.0초로 더 빠르지만 v8 지침의 "planning_policies가 공통 생성 기준" 계약을 벗어나 품질 위험이 더 커서 보류(후속 후보).
- 구현: `planning_pipeline.policy_messages·extract_policies·check_policies·apply_check`(기존 `prepare`를 나눔, v14 이하는 `prepare` 그대로), `in_background`(정책 checkpoint 사본으로 다른 스레드에서 실행, DB·persist·공유 상태 없음, job 스레드의 merge만 저장), `worker._process`의 v15 분기, `generation.PARALLEL_DRAFT_VERSIONS`·`READINESS_DRAFT_VERSION="business.v15"`, `Chat.tsx` readiness 버전 목록에 v15.
- 계산한 클릭→초안(모델 호출 합, live 고정 지연 별도. S1 실측 43.1 대 계산 40.6, S2 29.4 대 28.6):

| 경우 | 이전(v14) 계산 | v15 계산 | 비고 |
| --- | --- | --- | --- |
| 미리 생성 없음 | 40.6 (실측 43.1) | max(1.8, 6.1)+25.2 = **31.3** (+고정 약 2.5 → 약 34) | 9.3초 단축 |
| 응답 12초 뒤 클릭 | 28.6 (실측 29.4) | 31.3−12 = **19.3** (+약 0.8 → 약 20) | 목표 경계. 미리 생성 시작 지연에 민감 |
| 응답 42초 뒤 클릭 | (실측 10.6) | 미리 생성이 31.3초에 작성 단계를 끝내고 implementation(23.3) 진행 중 → 넘겨받으면 그 호출이 끝난 뒤(54.6) 표시 → 약 12.6 | 넘겨받기 시점의 진행 중 호출이 길면 늦음(이전 추가 작업의 한계와 같음) |

- 위험: 작성 단계가 점검 전 정책(gaps·conflicts 없음)을 써서 의미 검토 차단·repair가 늘 수 있음(초안 표시 시간이 아니라 확정 가능 시간에 영향, live 품질 미확인). readiness가 질문하는 회차마다 추출 호출 1회가 버려짐(비용). 버려진 스레드는 모델 응답까지 남지만 DB·partial에 쓰지 않음. 점검 결과는 stage 경계에서 저장되므로 그 사이 worker가 죽으면 점검만 다시 호출. worker 프로세스당 스레드 풀 4. usage 순서가 호출 완료 순서와 다를 수 있음. 배포 직후 남아 있는 v14 미리 생성은 사용자 job(v15)과 버전이 달라 폐기됨.
- 검증(mock, 격리 `planning-studio-deferred-test`, 끝나고 `down -v`·이미지 삭제):
  - 신규 `tests/test_parallel_draft.py` 3건: readiness↔policy_extract, policy_check↔prd가 실제로 겹침(서로 시작을 기다리는 이벤트, 순차면 시간 초과로 실패), 점검 입력이 serial과 같음(screen_decisions 있음·planning_policies 없음·추출 결과), prd는 추출 정책·gaps 없음, implementation·experience와 proposal 정책은 점검 결과, checkpoint·usage 수 일치 / flow에서 worker 중단 후 재개 시 readiness·추출·prd·features 재호출 없음, 점검은 저장됐으면 0회·아니면 1회 / v14 job은 기존 순서.
  - 수정: `test_business_readiness`(질문 회차에서 추출 호출이 있어도 정책 checkpoint가 저장되지 않음, 답 뒤 점검 입력에 답이 포함됨 — 기존 단언), `test_draft_prefetch`(버전·첫 호출 순서).
  - `test_parallel_draft.py`+`test_draft_prefetch.py` 5회 반복: 매번 14 passed.
  - backend 전체(`--build`): 800 passed, 5 skipped, 4 failed(기준 실패 4건과 같음).
  - frontend `npm run build` 통과.
- 미확인: live 시간·품질(repair 빈도), OpenAI/OpenRouter에서 동시 호출 2개의 속도 저하 여부.
