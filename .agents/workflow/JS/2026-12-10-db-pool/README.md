# DB 연결 풀 정리: API 풀 축소·worker 풀 추가·worker 기본 1개

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료 (커밋·push 안 함)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 조사·구현·테스트·문서
- 공동 작업의 대표 기록·관련 팀원 기록: 관련 [기획 worker 여러 개 실행](../2026-12-09-worker-replicas/README.md), [첫 초안 미리 생성](../2026-12-10-draft-prefetch/README.md)
- 요청·목표: "api pool 줄이고 worker pool 추가". 추가 요청: 일반 worker 기본 수를 2 → 1로 되돌리고 문서·예산표도 1 기준으로.
- 완료 조건: API 풀 축소, worker·ui-builder 풀 추가, 세션 잠금 연결은 풀 밖 직접 연결 유지, 연결 예산 문서화, 격리 backend 테스트에서 기준선 4건 외 새 실패 없음.
- 변경 범위: `PRJ/backend/app`의 DB 연결 경로, `PRJ/compose.yaml` replicas 기본값, README·rules 문서. 서비스 DB·실행 중 스택은 건드리지 않음.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·infra.md(worker 여러 개 실행), PRJ/README.md 테스트 명령
- `backend/app/db.py`, 세션 잠금 지점 8곳(아래), `worker.py` 메인 루프·`_start_loop`, `role_reviews.py`의 5역할 스레드, `ui_build_worker.py`, psycopg_pool 3.3.4 소스(`connection`, `getconn`, `_reset_connection`, `_shrink_pool`)

## 배경 (사실)

- 서비스 DB는 Supabase Session pooler(5432), 앱 계정 동시 연결 상한 15(공유). worker 2개로 늘린 뒤 `EMAXCONNSESSION ... pool_size: 15`로 API·worker 실패.
- 새 연결 약 504ms, 쿼리 약 50ms. 기존에는 API만 풀(2~8)을 열고 소수 경로만 `pooled()`로 빌렸고 나머지는 요청마다 새 연결.

## 판단·진행 요약

- 설계: `db.session()` = 항상 새 직접 연결(autocommit·세션 advisory lock 전용). `db.connect()` = 프로세스에 풀이 열려 있으면 풀에서 빌리고 없으면 직접 연결. 둘 다 `with` 종료 시 성공 commit·예외 rollback(`with psycopg.connect()`와 같음, psycopg는 풀 소속 연결은 닫지 않고 반납). 호출부 수백 곳은 그대로 두고 `pooled()`는 `connect()`와 같아져 제거(호출 7곳을 `connect()`로).
- 세션 상태 사용 지점(전수, `rg autocommit`·`pg_(try_)advisory_lock`): `worker.process`, `main.process_start`, `repositories.process_analysis`, `role_reviews.process_review`, `api_specs.process_api_spec`, `ui_build_worker.tick`, `attachments.prepare`, 그리고 autocommit 없이 세션 잠금을 잡는 `accounts.provision`(지시 목록에 없던 지점). 모두 `session()`으로 변경. `SET LOCAL`·`set_config(...,true)`·`pg_advisory_xact_lock`·LISTEN 없음 확인.
- 풀 크기(코드 상수, 환경변수 추가 없음):
  - API `API_POOL` 최소 1·최대 4: 인증이 매 요청 DB를 읽으므로 1개는 유지해 첫 요청 지연(0.5초)을 피한다. 4는 공유 상한 15의 약 1/4.
  - 일반 worker `WORKER_POOL` 최소 0·최대 3: 메인 루프 1 + 업무대화 시작 스레드 1 + 중첩 1. 역할 검토 5스레드는 짧은 갱신만 하므로 풀을 잠시 기다린다.
  - ui-builder `UI_BUILDER_POOL` 최소 0·최대 1: 단일 스레드 2초 루프라 1개로 충분. 같은 `db` 모듈이고 매 tick 새 연결 비용을 줄이므로 적용. manage·transfer·initialize(migration)·테스트 직접 `psycopg.connect`는 풀을 쓰지 않는다.
  - `max_idle` 60초(psycopg_pool은 60초마다 남는 연결을 하나씩 닫는다), 빌릴 때 `check_connection`(끊긴 연결 교체, 기존 설정 유지), 반납 시 열린 트랜잭션은 psycopg_pool이 rollback.
- 중첩·고갈: 같은 스레드에서 `connect()`를 겹쳐 빌리면 안쪽은 풀을 기다리지 않고(timeout 0) 없으면 직접 연결 → 서로 기다리다 멈추는 고갈이 생기지 않는다. 바깥 대여는 10초(`POOL_WAIT`) 뒤 직접 연결로 넘어가며 `db_pool_exhausted` 경고. 실패 대신 기존 동작(직접 연결)으로 돌아가는 쪽을 택했다(대안: PoolTimeout으로 실패 — 기존보다 나빠지므로 기각).
  - 최대 중첩 깊이 측정: 임시 계측(커밋 안 함)으로 전체 backend 테스트에서 `connect()` 스레드별 깊이 최대 2(예: `ui_runtime.py:18`, `planning_pipeline`→`worker.persist`, `review`→`native_ui`). 세션 잠금은 별도로 worker 메인 루프에서 최대 2(작업 잠금 안의 PDF 잠금).
- 풀 종료와 대여 경쟁: 테스트에서 여러 TestClient lifespan이 동시에 풀을 열고 닫아 `_pool`이 None이 된 뒤 반납하는 오류가 났다(1차 실행의 `test_concurrent_credential_failures_stop_at_account_limit`). 대여 시 풀 참조를 고정하고 닫힌 풀(`PoolClosed`)이면 직접 연결로 처리해 해결.
- worker 기본 수: 추가 요청으로 `STUDIO_WORKER_REPLICAS` 기본 1. 미리 생성이 실행 중이면 다른 사용자의 기획 작업이 그 미리 생성이 끝날 때까지 기다릴 수 있다는 한계를 README·infra.md에 남김.

## 연결 예산 (rules/infra.md "DB 연결 예산"과 같음)

| 프로세스 | 풀 | 세션 잠금 직접 연결 | 최대 |
| --- | --- | --- | --- |
| API ×1 | 1~4 | 1 | 5 |
| 일반 worker ×N | 0~3 | 3 | 6 |
| ui-builder ×1 | 0~1 | 1 | 2 |

합계 최대 5 + 6N + 2: N=1이면 13, N=2면 19. 공유 상한 15 기준 기본 1 권장. 직접 연결 대체 경로·역할 검토 스레드는 잠시 넘을 수 있다.

## 변경 파일

- `PRJ/backend/app/db.py`: `session()`, 풀 우선 `connect()`(중첩 비대기·대체 직접 연결), `open_pool(sizes)`·크기 상수, `pooled()` 제거, `initialize`는 직접 연결
- `PRJ/backend/app/main.py`: `open_pool(API_POOL)`, `process_start` 잠금 `session()`, `pooled`→`connect`
- `PRJ/backend/app/worker.py`: `open_pool(WORKER_POOL)`(migration·스키마 확인 뒤), `process` 잠금 `session()`
- `PRJ/backend/app/ui_build_worker.py`: `open_pool(UI_BUILDER_POOL)`, lane `session()`
- `PRJ/backend/app/{repositories,role_reviews,api_specs,attachments,accounts}.py`: 세션 잠금 `session()`
- `PRJ/backend/app/{auth,shared_api,source_api,accounts}.py`: `pooled`→`connect`
- `PRJ/backend/tests/test_db_pool.py`: 신규 단위·정적 검사
- `PRJ/compose.yaml`: worker replicas 기본 1
- `PRJ/README.md`, `PRJ/rules/infra.md`(기본 1, 한계, DB 연결 예산 절, 환경변수 표), `PRJ/rules/backend.md`(db.py 설명)

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p kosa-dbpool-full --profile test run --build --rm test` (격리 tmpfs studio_test, mock) | 4 failed, 793 passed, 5 skipped | 실패 4건은 기준선(`test_attachments::test_pdf_revision_is_single_call...`, `test_native_ui` publication/bundle 3건). 새 실패 없음 |
| PRJ/ | 같은 명령으로 `tests/test_accounts.py tests/test_db_pool.py` | 36 passed | 풀 종료 경쟁 수정 확인 |
| PRJ/ | 임시 계측 전체 실행(`kosa-dbpool-measure`) | 최대 중첩 깊이 2 | 계측 코드는 실행 뒤 원복 |
| PRJ/ | 격리 스택 `STUDIO_COMPOSE_PROJECT=kosa-dbpool-live`, 포트 54391/8091/5291, 로컬 postgres, mock AI·인증, worker 2개. 프로젝트 8개 생성(자동 job 8개 → worker가 awaiting_answers까지 처리) + `GET /api/projects` 60건(동시 30) 중 0.5초 간격 `pg_stat_activity` | 최대 8(API 4, worker 각 2) | 200초 유휴 뒤 API 1, worker 각 1. 종료 후 `down -v --rmi local`, 임시 `.env`(예제 복사) 삭제 |
| - | Supabase Session pooler 실제 연결·EMAXCONN 재현 | 미실행 | 서비스 DB 연결 금지 |

## 결과·인계

- 완료 내용: 위 변경. 커밋·push·서비스 재시작은 하지 않음.
- 남은 위험: (1) 실제 Supabase 지연에서 `check_connection`이 대여마다 왕복 1회를 더한다(약 50ms). (2) 풀 연결은 60초 간격으로 하나씩만 줄어 API가 4→1로 돌아오는 데 약 3분. (3) 첨부 업로드(`attachments.upload`)는 async 핸들러에서 `connect()`를 호출하므로 풀이 고갈되면 이벤트 루프가 최대 10초 막힐 수 있다(AUTH_MODE=mock이면 호출 없음, 기존에도 0.5초 연결을 막고 있었음). (4) 직접 연결 대체 경로는 예산을 잠시 넘을 수 있다. (5) 배포 시 실행 중 서비스에는 재시작해야 반영된다.
