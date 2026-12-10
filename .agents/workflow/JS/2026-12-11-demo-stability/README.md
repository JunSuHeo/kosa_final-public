# 데모 안정화: DB 연결 중첩·트랜잭션 안 모델 호출·검토 계획 폐기·무변경 보정 실패

- 날짜: 2026-12-11 (Asia/Seoul)
- 상태: 구현 완료, 테스트 미실행(정적 확인만)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) 구현·기록. 테스트 실행·검증은 하지 않았다.
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 배경은 [DB 연결 풀 정리](../2026-12-10-db-pool/README.md)와 live 로그 진단(공유 Supabase Session pooler 상한 15, `EMAXCONNSESSION`으로 500).
- 요청·목표:
  - (a) 공유 프로젝트 조회 등에서 `ui_runtime`이 호출자 연결을 두고 새 `connect()`를 여는 중첩 대여를 없앤다.
  - (b) 역할 검토 완료 후 명세 보완 모델 호출을 트랜잭션 밖으로 옮긴다.
  - (c) 현업 검토 계획 모델 응답의 잘못된 index·수정 위치 때문에 계획 전체가 대체 목록으로 떨어지지 않게 한다.
  - (d) 검토 준비가 만든 자동 보완 job이 변경 없음으로 실패하지 않게 한다.
- 완료 조건: 네 항목 구현, 기존 동작 유지(사용자 요청 수정의 무변경 오류 등), 변경 파일 `py_compile` 통과, backend.md 갱신. pytest·Playwright·compose·서비스 재시작·실제 모델·서비스 DB는 쓰지 않는다.
- 변경 범위: `PRJ/backend/app/{ui_runtime,source_api,role_reviews,business_review,worker}.py`, `PRJ/backend/tests/test_draft_checklist.py`, `PRJ/rules/backend.md`.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/backend.md(db.py·role_reviews·내용 확인 목록), PRJ/rules/infra.md(DB 연결 예산)
- `ui_runtime.py`, `native_ui.catalog_for`, `ui_activation.runtime_cap`, 호출부(`shared_api.get_project`, `main.py` 번들·PDF export, `source_api.publication_preview`)
- `role_reviews.process_review`, `developer_spec.amendments`
- `business_review.build`, `main.build_review_plan`·`save_review_plan`·`prepare_review`·`needs_business_review`·`start_validation`·`add_job`
- `worker._process` 최종 트랜잭션, `draft_checklist.validation_status`, `job_queue`

## 계획

1. (a) `ui_runtime`에 선택 인자 `c` → 호출부 확인(rg)
2. (b) 읽기·모델 호출·쓰기 세 단계로 분리 → 실패·동시 기록 조건 확인
3. (c) 잘못된 부분만 버리기 → 기존 테스트 수정·새 테스트 추가(미실행)
4. (d) 무변경 자동 보완을 성공 종료 → 사용자 요청 수정은 오류 유지 확인
5. backend.md·기록 갱신, `python3 -m py_compile`

## 판단·진행 요약

- 확인한 사실
  - `catalog_for`·`runtime_cap`은 SELECT만 하므로 shared_api의 READ ONLY·REPEATABLE READ 트랜잭션에서도 그대로 쓸 수 있다. `source_api.publication_preview`도 연결 `c`를 들고 같은 중첩을 하고 있었다.
  - `developer_spec.amendments`는 연결을 받지 않는다(모델 호출과 순수 검증만).
  - `business_review.build`에서 어떤 decision에도 속하지 않은 행은 live에서 차단 행이면 `VALIDATE_RULE` fix가 되고, 아니면 질문하지 않는다. 버린 index의 행도 이 경로를 그대로 탄다.
  - 자동 보완 job은 `main.start_validation`이 `partial.business_correction=true`로 만든다. 그 전에 `save_review_plan`이 검토 계획을 저장하므로, 초안을 그대로 두면 `needs_business_review`가 false라 prepare가 계획·보완 job을 다시 만들지 않는다. 시작할 때 `add_job`이 기존 `waiting_review` job을 `completed`로 바꾼다.
- 선택과 이유
  - (a) `ui_runtime(snapshot_id, native=None, c=None)`: `c`가 있으면 `nullcontext(c)`로 같은 연결을 쓰고, 없으면 기존처럼 `connect()`. `project_runtime`과 `publication_preview`가 자기 연결을 넘긴다.
  - (b) 첫 짧은 트랜잭션에서 agent 상태·`read_report`를 읽고, 연결 없이 `amendments`를 호출한 뒤, 새 트랜잭션에서 `spec_resolutions IS NULL`을 `FOR UPDATE`로 다시 확인하고 저장·상태·`prepare`를 처리한다. 이미 저장돼 있으면 결과를 덮지 않고 원래 코드에서 조건이 거짓일 때처럼 상태·prepare만 진행한다. 모델 실패 시 `status='failed'`·고정 `spec_error`(아직 NULL일 때만) 후 return.
  - (c) decision마다 범위 안·처음 보는 index만 남기고(내부 중복 제거), 남는 게 없으면 decision을 버린다. rule/field가 범위 밖이거나 이미 수정한 field인 correction은 건너뛴다. 재시도 루프는 그대로. 로그 `business_review_plan_trimmed`에는 개수만 남긴다. 쓰이지 않게 된 `ModelError` import를 지웠다.
  - (d) `partial.business_correction`이고 재검증이 아닌 job이 무변경이면 proposal·답·계획을 건드리지 않고 job만 `waiting_review`·`stage='done'`(정상 보완 완료와 같은 상태)으로 바꾸고 return(로그 `business_correction_unchanged`). 상태가 아직 실행 중일 때만 갱신해 취소를 덮지 않는다. 의미 검토 등 뒤 단계 모델 호출도 하지 않는다. 사용자 요청 수정은 기존 RuntimeError 유지.
- 대안
  - (d)를 정상 최종 트랜잭션으로 흘려 같은 내용의 새 proposal을 만드는 방법은 proposal ID가 바뀌고 의미 검토 호출이 더 들어 택하지 않았다.

## 변경 파일

- `PRJ/backend/app/ui_runtime.py`: `ui_runtime`에 `c` 인자, `project_runtime`이 연결 전달
- `PRJ/backend/app/source_api.py`: `publication_preview`가 연결 전달
- `PRJ/backend/app/role_reviews.py`: `process_review` 마지막 블록을 읽기·모델 호출·쓰기로 분리
- `PRJ/backend/app/business_review.py`: `build`가 잘못된 decision index·correction만 버리고 개수 경고 로그
- `PRJ/backend/app/worker.py`: 무변경 자동 보완 job 성공 종료
- `PRJ/backend/tests/test_draft_checklist.py`: `test_review_projection_rejects_repeated_invalid_indices` → `..._drops_repeated_invalid_indices`(중복 제거 후 그룹 유지), `test_review_projection_drops_only_invalid_parts` 추가(범위 밖 decision·correction 무시, 차단 행은 fix)
- `PRJ/rules/backend.md`: 내용 확인 목록 문단에 (a)~(d) 동작 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `python3 -m py_compile app/ui_runtime.py app/source_api.py app/role_reviews.py app/business_review.py app/worker.py tests/test_draft_checklist.py` | 통과 | 문법만 확인 |
| PRJ/backend | pytest(추가·수정한 테스트 포함) | 미실행 | 요청 범위상 실행하지 않음 |
| - | live·격리 DB 실행 | 미실행 | 실제 연결 수 감소·EMAXCONNSESSION 재발 여부 미확인 |

## 결과·인계

- 완료 내용: (a)~(d) 구현, 테스트 2개 작성(미실행), backend.md 갱신.
- 미확인·남은 작업:
  - pytest 실행 필요: `tests/test_draft_checklist.py -k review_projection`, `tests/test_role_reviews.py`, `tests/test_ui_activation.py`, `tests/test_draft_prefetch.py`.
  - (d) worker 통합 테스트(무변경 자동 보완 → job `waiting_review`, proposal 불변)는 작성하지 않았다.
  - (b) 모델 호출 동안 다른 경로가 review 상태를 바꾸면(예: 역할 재시도 API) 마지막 상태 기록이 그 값을 덮을 수 있다. 원래 코드와 같은 동작이며 advisory lock으로 같은 review의 worker 중복은 막힌다.
  - (d) 무변경으로 끝난 뒤 남은 차단 지적은 내용 확인의 차단 사유로 그대로 보인다(실패 문구 "자동 점검을 마치지 못했어요"는 나오지 않음).
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음


## 시연 전용 DB 전환 (2026-12-11)

- 배경: 재시작 뒤 한 사이클에서도 6개 job 중 3개(업무 대화 2, 자동 보정 1)를 같은 공유 Supabase에 붙은 외부 worker(구버전 코드)가 처리했다. 자동 보정은 (d) 수정 전 문구로 실패했다. 앱 계정 연결도 15/15였다.
- 결정(JS): 시연 전용 DB 사용.
- 구성: 로컬 컨테이너 `studio-demo-db`(pgvector/pgvector:pg17, 127.0.0.1:54399, 볼륨 `studio-demo-db`, restart unless-stopped). 공유 Supabase의 `public` 스키마를 `pg_dump -n public --no-owner --no-privileges`로 복사했다(2026-12-11 00:21 KST 시점, migration 027까지). 복원할 때 RLS 정책·ROW SECURITY 항목은 뺐다. 테이블 32개, 프로젝트 56개, 계정 8개. 복원 오류 없음.
- 연결: Git 제외 `PRJ/.env.demo`가 `DATABASE_URL`을 데모 DB로 덮어쓴다. api·worker·ui-builder만 다시 만들었고 이미지는 다시 빌드하지 않았다. 인증은 기존 Supabase Auth를 그대로 쓴다.
- 확인: 세 컨테이너의 `DATABASE_URL`이 데모 DB를 가리키고, `/health`가 200을 반환했다. 브라우저의 기존 세션으로 공유 프로젝트 조회가 200이었다. 시연 시나리오 전체는 실행하지 않았다.
- 한계: 덤프 뒤 공유 Supabase에 생긴 변경은 반영되지 않는다. 데모 DB에서 만든 기획도 공유 DB로 돌아가지 않는다. 덤프 파일은 작업 임시 폴더에만 두었고 저장소에는 넣지 않았다.
- 되돌리기: `.env.demo` 없이 기존 명령으로 api·worker·ui-builder를 다시 올린다(아래 명령에서 `--env-file .env.demo`만 뺀다).

```
cd PRJ && UI_RUNTIME_HOST_DIR=$HOME/.local/share/studio-ui-runtime NATIVE_UI_AUTH_MODE=supabase docker compose --env-file .env --env-file .env.supabase --env-file .env.demo -f compose.yaml -f infra/supabase.compose.yaml -f infra/dev.compose.yaml -f infra/native-ui.compose.yaml -f infra/ui-runtime.compose.yaml --profile ui-runtime up -d --no-build api worker ui-builder
```

### 재기동 후 공유 DB 복귀와 고정 (2026-12-11)

- JS가 `make up`으로 다시 띄웠더니 `.env.demo`를 읽지 않아 공유 Supabase로 돌아갔다(00:23 KST). 그 사이클의 반영 job과 자동 보정 job은 외부 worker가 처리했다.
- 고정: Git 제외 `PRJ/.env.supabase`의 `DATABASE_URL`·`MIGRATION_DATABASE_URL`을 시연 DB로 바꿨다. 원본은 `PRJ/.env.supabase.shared-backup`(600)에 있다. 이제 `make up`(migrate 포함)도 시연 DB를 쓴다. 되돌리려면 백업 파일로 다시 덮어쓰고 재기동한다.
- 같은 사이클의 측정: 초안 표시까지 96초. 의미 검토가 `prd.roles`가 비었다고 차단해 repair(35초)·experience(9초)·재검토(3.5초)가 붙었다. 반영 job은 revise 30초 + 의미 검토 5초였고, 이어서 자동 보정 job이 같은 시간만큼 더 걸렸다. IT 최종 확정은 현업 질문 1건과 미반영·미검증 조치 2건 때문에 막혔다(`spec_workflow.decide`의 publish 조건). "추천으로 세팅해 확정"하는 기능은 코드에 없다.

## 초안 표시 시점과 IT 최종 확정 추천 반영 (2026-12-11)

- 요청(JS): ① repair 전에 첫 초안을 보이기, ③ IT 최종 확정 때 남은 IT 조치를 추천안으로 세팅(현업 질문은 자동 답하지 않음). 테스트 실행·실모델·DB·서비스 재시작 없음.
- 담당: Claude(dev-opus) 구현·기록.

### ① 초안 표시

- 확인한 사실: 사용자 job(미리 생성 아님)은 이미 implementation 직전(prd~wireframes 결과)에 초안을 보이고 repair·경험 재실행·재검토는 보완 지연 후처리로 돈다(`show_draft`, `post_generate`). 96초 측정의 로그 순서(repair 35초 뒤 `draft_shown`)는 job이 실행 중 미리 생성이었고 사용자가 repair 호출 도중 넘겨받은 경우와 맞다. 기존 코드는 넘겨받은 뒤 다음 후처리 호출 직전에만 `show_draft`를 불러, 진행 중이던 repair가 끝날 때까지 초안이 보이지 않았다. (측정 시점의 worker 로그는 컨테이너에서 확인하지 못했다. 위 판단은 로그 순서와 소스로 한 추론이다.)
- 결정: 요청 문구의 "첫 의미 검토 뒤 repair 전 후보를 보이고 나중에 교체"는 사용자 job에서는 이미 더 이른 시점(implementation 전)에 같은 방식(같은 행 교체, 승인·검토 409, 실패 시 삭제)으로 동작한다. 남은 지연은 넘겨받기 시점이라, 가장 작은 변경으로 미리 생성 상태에서 시작한 후처리 호출(implementation·experience·semantic_review·repair)을 별도 스레드에서 실행하고 job 스레드가 1초마다 `show_draft`를 부르게 했다. 넘겨받으면 그 호출이 끝나기 전에 초안(prd~wireframes, planning 없음)이 보인다. 표시·교체·차단·실패 규칙은 바꾸지 않았다.
- 버린 대안: 첫 의미 검토 뒤 후보(구현 계획·경험 포함)로 표시 중 행을 한 번 더 바꾸는 안. 사용자 job에서는 표시가 늦어지지 않고, 넘겨받기 지연은 해결하지 못한다.
- 변경: `PRJ/backend/app/worker.py`(`post_generate`, `_SHOW_WAIT`, `SHOW_POLL_SECONDS`), 테스트 `tests/test_draft_prefetch.py::test_prefetch_taken_over_during_a_long_call_shows_the_draft_before_the_call_returns`(미실행), `PRJ/rules/backend.md` 보완 지연 문단.
- 프런트 변경 없음: 보완 중 표시(`보완 중 · 끝나면 확정할 수 있어요`)가 이미 있다.

### ③ IT 최종 확정

- 결정(JS): 확정 때 남은 IT 조치는 추천안으로 자동 반영, 현업 질문·업무 기준 변경 요청은 계속 확정을 막는다.
- 변경: `spec_workflow.decide` publish가 현업 질문·`change_request`만 409로 막고, 반영·검증이 남은 조치를 현재 sentence·checks 그대로 `applied=True`, `verified=not runtime`, 근거 `PUBLISH_EVIDENCE`("IT 최종 확정 시 추천 조치를 그대로 반영했습니다.", runtime은 빈 값, `answer` 분기와 같은 규칙)로 바꾸고 같은 UPDATE에서 items·최종 명세·발행을 저장한다. 모델 호출 없음. 공유 API(`shared_api.decide_handoff`)와 작성자 API(`main.decide_handoff`)가 같은 함수를 쓴다.
- 화면: `HandoffReview.tsx`의 publishRequirements에서 "설계 검토할 조치가 N건 남았습니다"를 빼고, 다른 조건이 없고 남은 조치가 있으면 버튼 위에 "남은 조치 N건은 추천안으로 반영하고 확정합니다."를 표시한다. 질문(변경 요청 포함) 조건은 그대로.
- 테스트: `test_spec_execution.py`의 "미반영 시 publish 409" 단언과 `test_handoff.py`의 같은 단언을 지우고, `test_publish_sets_the_remaining_it_actions_to_their_recommendation`(변경 요청 409 → 기존 기준 유지 → 확정 시 문장 유지·비 runtime 검증·근거 문구·runtime 미검증) 추가(미실행).
- 문서: `PRJ/docs/spec/README.md`(발행 조건), `PRJ/rules/backend.md`·`frontend.md`, `PRJ/README.md` 개발 인계 문단. openapi는 operation enum만 있어 변경 없음.

### 검증

| 실행 위치 | 명령 | 결과 | 한계 |
| --- | --- | --- | --- |
| PRJ/backend | `python3 -m py_compile app/worker.py app/spec_workflow.py tests/test_draft_prefetch.py tests/test_spec_execution.py tests/test_handoff.py` | 통과 | 문법만 |
| PRJ/frontend | `npx tsc -b --noEmit` | 통과(exit 0) | 타입만 |
| PRJ/backend | pytest | 미실행 | 요청 범위상 실행하지 않음 |
| - | live·화면 | 미실행 | 실제 넘겨받기 시점 단축은 미측정 |

### 남은 위험

- ①: 미리 생성 상태의 후처리 호출이 다른 스레드에서 실행된다(모델 호출은 이미 `in_background`에서도 다른 스레드에서 실행). 기존 테스트 중 mock generate 안에서 TestClient를 부르는 테스트(`click_during_experience` 등)도 그 스레드에서 실행된다. 호출 중 `show_draft`가 예외를 내면 job은 기존처럼 실패하지만 진행 중 호출은 끝날 때까지 스레드 1개를 차지한다. 미리 생성 실행 중 1초마다 job 상태 SELECT가 1회 늘어난다.
- ①: 넘겨받기 없이 사용자 job으로 시작한 경우의 "초안 표시 뒤 검토 가능까지" 시간(repair 포함)은 그대로다. 검토 가능 시점을 repair 앞으로 당기려면 보완 중 승인·검토 409를 풀어야 해 이번 범위에서 하지 않았다(3단계 B 판단과 같음).
- ③: 개발자가 `fail`로 기록한 조치도 확정 때 추천 문장 그대로 검증 완료가 된다(결정의 "남은 조치 전부"에 포함). 화면은 확정 전 별도 확인 창 없이 안내 문구만 보인다.
