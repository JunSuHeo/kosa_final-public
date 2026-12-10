# 상세 기획 첫 초안 20초 이내 표시

- 날짜: 2026-12-10 (Asia/Seoul). 담당: JS. 브랜치: `js/draft-prefetch-2026-12-10` (worktree `kosa_final-public-prefetch`).
- 목표: 업무대화에서 '상세 기획 만들기'를 누른 뒤 첫 초안이 20초 안에 보이게 한다.

## 확인한 사실 (시작 시점)

- 서비스 worker 로그(타임스탬프만 확인, DB 미조회): 2026-12-10 00:04 `business.v12` 초안 job 1건이 약 122초, OpenAI 호출 13회였다.
- 호출 순서는 코드 순서로 추정했다: readiness·정책 추출·정책 점검 약 15초, prd→features→flow→wireframes 약 26초, 구현 근거 묶음과 구현 계획 약 19초, 경험·의미 검토 약 16초, 보정(repair)·경험 재생성·의미 재검토 약 45초.
- 호출 하나가 4~27초라 순차 호출만 줄여서는 20초 안에 들어오지 않는다.

## 결정

1. 미리 생성: 업무대화 응답에서 필수 질문이 없으면 화면에 보이지 않는 초안 job을 시작한다. 사용자가 생성을 누를 때 기준(마지막 메시지·기준 버전·코드 snapshot·원본 UI 기준)이 같으면 그 job의 단계별 checkpoint를 이어받아 모델 호출 없이 끝낸다. 기준이 다르면 버리고 새로 생성한다.
2. 보정 지연: 첫 검토에서 차단이 나와도 먼저 초안을 보여 주고, 보정은 뒤에서 진행한다. 승인은 보정이 끝날 때까지 막는다. 기존 proposal·job 계약 안에서 가능한 범위로 한다.

## 완료 조건

- mock 테스트: 미리 생성 일치·불일치·질문 발생·새 메시지 무효화·진행 중 이어받기를 검증한다.
- 실제 모델 격리 실행 1회: 미리 생성이 끝난 뒤 클릭했을 때 클릭부터 초안 표시까지 시간을 잰다. 비용 상한 US$5(자체 설정).

## 진행

- 2026-12-10 실제 모델 격리 측정: [결과와 한계](live-test.md). 미리 생성 완료 후 클릭 1.5초(이어받기 13회, 추가 호출 0), 질문 없는 턴 직후 클릭 126초(worker가 미리 생성을 집기 전), 비용 약 US$0.10.
- 2026-12-10 JS 요청으로 일반 worker 기본 수를 1에서 2로 변경(`compose.yaml`, `rules/infra.md`, `README.md`). 미리 생성이 다른 사용자 작업을 막지 않게 하기 위함. 서비스 스택은 재시작하지 않았으므로 다음 `up`부터 적용된다. `.env.supabase.example` 주석의 "default 3"은 기존 문구라 그대로 두었다.

- 2026-12-10 구현(A 미리 생성)·mock 테스트·문서 갱신 완료. B(보정 지연)는 설계만 남기고 구현하지 않았다(아래 이유).

## 변경 (A. 미리 생성)

- `PRJ/backend/app/draft_prefetch.py`(신규): `base_partial`(새 job 기본 입력, `add_job`과 공유), `enqueue`(대화 완료 트랜잭션에서 생성), `adopt`(새 job마다 미리 생성 폐기·일치 시 이어받기), `drop`·`discard`.
- `PRJ/backend/migrations/026_draft_prefetch.sql`(신규): 상태 `prefetch_queued`·`prefetch_running`·`prefetch_ready` 추가, 프로젝트당 하나 유일 인덱스. `job_queue.require_schema`에 026 추가, `job_queue.PREFETCH`·`PREFETCH_STATES`.
- `worker.py`: 대화 완료 시 `enqueue`, `ready_jobs`에서 사용자 job 뒤로 정렬(플래그 off면 조회 안 함), `persist`·`_process`가 prefetch 상태 허용, proposal·메시지 대신 `prefetch_ready`로 종료, 실패 시 `failed` 대신 행 삭제, 삭제된 행이면 조용히 멈춤. 로그 `draft_prefetch_ready`.
- `planning_pipeline.wait_questions`: prefetch면 질문·메시지 없이 행 삭제.
- `main.py`: `add_job` 기본 partial을 `base_partial`로 교체, 끝에서 `adopt` 호출(로그 `draft_prefetch_adopted`). 상세·목록·검토 경로의 최신 job 조회에서 prefetch 상태 제외. 승인 시 `drop`.
- `transfer.py`: 진행 중 작업 검사에 prefetch 포함.
- `config.py` `DRAFT_PREFETCH`(기본 true), `.env.example`, `rules/backend.md`·`rules/infra.md`·`docs/spec/README.md` 갱신.
- `tests/test_draft_prefetch.py`(신규 7건), `tests/test_business_planning.py`의 SQL 문자열 훅 1줄(최신 job 조회문 변경에 맞춤).

## 결정과 근거

- 별도 테이블 대신 `studio_jobs`의 새 상태: worker의 checkpoint·재개 경로(`pipeline.call`, `persist`)를 그대로 쓰고, 사용자 노출 경로는 상태 목록(`IN_PROGRESS`·`POLLABLE`)과 최신 job 조회 4곳 필터로 막는다. 이전 worker는 새 상태를 조회하지 않는다.
- 일치 판정: 미리 생성 때 넣은 기본 partial을 `partial.prefetch_inputs`에 두고, 새 job의 partial 전체(요약·history·의도·원본 UI 지침·pipeline_version·history_cutoff·target_id)와 request·기준 버전·코드 snapshot·prompt_version이 같을 때만 이어받는다. 필드별 비교보다 누락 위험이 적다. 버튼은 마지막 사용자 메시지를 request로 보내므로(`App.tsx` writeDraft) 새 메시지를 저장하지 않아 history_cutoff가 같다.
- 종료·실패·무효 행은 삭제한다: 남겨 두면 최신 job·목록에 실패/취소로 보일 수 있다.
- 첨부 PDF가 고정된 프로젝트는 미리 생성하지 않는다(`planning.v2`·문서 입력 경로는 범위 밖).
- 기본값 true: 목표(20초) 달성 경로. 비용은 질문 없는 대화 턴마다 최대 약 13회 호출이며, 새 메시지·새 job이 오면 다음 checkpoint에서 멈춘다. 비용이 문제면 `DRAFT_PREFETCH=false`.

## B. 보정 지연 — 구현하지 않음

- 막힌 이유: 지금 계약은 "proposal 생성 = job `waiting_review`"다. 첫 후보로 proposal을 먼저 저장하고 같은 job이 `running`으로 남으면 (1) 화면(`App.tsx`)은 job이 queued/running이면 진행 표시를, proposal이 있으면 초안을 보여 주고, `draft_checklist.validation_status(proposal, job)`·`question_feedback.is_first_draft`·검토 질문 준비(`needs_business_review`, review_token)가 job·candidate 상태에 묶여 있어 보정 뒤 candidate를 바꾸면 review_answers·token·changed_block_ids가 함께 무효가 된다. (2) proposal candidate는 지금 같은 행에서 바꾸지 않는다(수정은 새 proposal). 이 둘을 바꾸는 것은 승인·검토 계약 변경이라 작은 변경으로 안전하게 할 수 없다고 판단했다.
- 미리 생성(A)이 끝난 경우 보정까지 이미 checkpoint되어 있어 B의 이득은 미리 생성이 끝나기 전에 누른 경우에 한정된다.
- 설계안(후속): job에 `partial.deferred_repair`를 두고 첫 후보로 proposal을 저장하되 job 상태는 `running`(IN_PROGRESS) 유지 → 승인·AI 수정·직접 편집·검토 준비는 기존 IN_PROGRESS 409로 자동 차단. 보정 완료 시 같은 트랜잭션에서 proposal이 여전히 pending·같은 id·candidate digest가 그대로일 때만 새 proposal 행(`job_id` UNIQUE 때문에 새 job_id 대신 `studio_proposals`에 `replaces` 또는 candidate UPDATE 허용 규칙 필요)으로 교체하고 job을 `waiting_review`로. 프런트는 proposal이 있고 job이 running이면 "보정 중" 배지와 승인 버튼 비활성. 계약 문서(`docs/spec/README.md` 승인·proposal 절)와 `validation_status` 갱신이 함께 필요.

## 검증

- 실행(mock, 격리 Compose 프로젝트 `planning-studio-prefetch-test`, tmpfs `studio_test` DB): `STUDIO_COMPOSE_PROJECT=planning-studio-prefetch-test docker compose --profile test run --build --rm test uv run --frozen pytest -q`
  - 신규 `tests/test_draft_prefetch.py` 7건 통과: 생성·보이지 않음(메시지·proposal·bundle job·목록 progress_status)·이어받아 모델 호출 0회로 proposal, 사용자 job 우선·409 없음·새 대화 턴에서 폐기 후 재생성, 질문/source_blocker 시 미생성, 플래그 off, 질문 필요·실패 시 조용히 종료, request 불일치·기준 버전 불일치 시 폐기, 실행 중(flow 단계) 이어받기에서 남은 단계만 호출.
  - 전체 backend: 787 passed, 5 skipped, 4 failed. 실패 4건(`test_attachments::test_pdf_revision_is_single_call_preserves_documents_and_enforces_one_use`, `test_native_ui`의 publication/bundle 3건)은 변경 전 HEAD(`git archive HEAD`를 scratchpad에 풀어 별도 Compose 프로젝트 `planning-studio-prefetch-base`로 실행)에서도 같은 4건이 실패했다(780 passed). 이번 변경과 무관.
- 미실행: frontend(변경 없음), 실제 모델 live 측정.

## 인계

- live 측정 방법(격리 환경, `DRAFT_PREFETCH=true`):
  1. 업무대화 시작 → `GET /api/projects/{id}`의 job이 `discuss`·`completed`이고 `partial.discussion.questions=[]`, `source_blocker=null`인지 확인.
  2. 미리 생성 완료 대기: API에는 보이지 않으므로 worker 로그 `draft_prefetch_ready job=… project=…` 또는 격리 DB `SELECT status,stage,updated_at FROM studio_jobs WHERE project_id=… AND status LIKE 'prefetch_%'`로 `prefetch_ready` 확인(약 122초 예상).
  3. t0: `POST /api/projects/{id}/jobs` `{id, base_version: 0, kind: "generate", request: <마지막 사용자 메시지>, target_id: null, base_proposal_id: null}`(화면 버튼과 같음). 응답 job의 `usage` 길이가 미리 생성 호출 수와 같으면 이어받음(로그 `draft_prefetch_adopted`).
  4. 1.3초 간격(화면과 같음)으로 `GET /api/projects/{id}`를 조회해 `proposal`이 생기고 job이 `waiting_review`가 된 시각 t1. 클릭→초안 표시 = t1 − t0. worker 루프 대기(1초)와 다른 job 처리 시간이 포함된다. job `usage` 길이가 늘지 않았으면 추가 모델 호출 0회.
- 한계: worker는 한 스레드로 job을 차례로 처리하므로 다른 프로젝트의 미리 생성이 이미 실행 중이면 새 사용자 job은 그 미리 생성이 끝날 때까지(최대 약 120초) 기다린다. 우선순위는 다음 조회의 정렬만 낮췄고 실행 중인 미리 생성을 중단하지 않는다. 실행 중인 미리 생성을 같은 프로젝트에서 이어받으면 진행 중 호출이 끝날 때까지(최대 한 호출) 기다린다. 여러 worker(`STUDIO_WORKER_REPLICAS`)로 완화할 수 있다.
- 미커밋 상태. 커밋·push·live 실행은 하지 않았다.
