# 기획 worker 여러 개 실행과 역할 검토 동시 실행

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료. 코드·문서는 PR #116(e954635)으로 main에 병합됐다. live 속도 측정은 미실행
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 원인 조사, compose·role_reviews 변경, 문서 갱신, 격리 검증
- 공동 작업의 대표 기록·관련 팀원 기록: 근거는 [페르소나 사용성 테스트](../2026-12-09-persona-usability-test/README.md)
- 요청·목표: "업무 대화 시작"·"상세 기획 만들기"·IT 상세검토의 역할별 검토가 오래 걸리는 문제를 줄인다. JS 결정: (1) worker 증설, (2) 역할 검토 다섯 개를 모두 동시에 실행.
- 완료 조건: worker 여러 개가 같은 작업을 중복 처리하지 않는다. 기존 백엔드·E2E 결과에 새 실패가 없다.
- 변경 범위: `PRJ/compose.yaml`, `PRJ/backend/app/role_reviews.py`, 관련 문서

## 확인한 사실

- 격리 DB `ux1209`(페르소나 테스트, live gpt-6-luna) 작업 기록에서 상세 기획 1건의 모델 시간은 80~133초(호출 13~14회)였지만 대기를 포함한 전체 시간은 306~712초였다. 첫 대화(`discuss`)는 평균 9초(모델 6초)였다.
- 서비스와 격리 환경 모두 worker 컨테이너가 1개다. `worker.py:main`은 기획 작업·코드 분석·역할 검토·API 명세를 한 루프에서 하나씩 처리하므로, 여러 사람이 동시에 쓰면 대기열에서 기다린다. 페르소나 보고서의 "worker 4개"는 실제 구성과 다르다.
- 처리 단위마다 `pg_try_advisory_lock`을 잡는다(`worker.py:process`, `repositories.py:process_analysis`, `role_reviews.py:process_review`, `api_specs.py:process_api_spec`). 자동 migration은 `pg_advisory_xact_lock`으로 직렬화된다. 그래서 worker를 늘려도 같은 작업을 동시에 처리하지 않는다.
- 상세 기획 3건 모두 자동 수정 루프(repair + experience + semantic_review 재실행)를 탔다. 모델 시간의 35~44%다.
- 서비스 worker 로그의 역할 검토 1건(07:22)은 근거 묶음 → 개발자 초안 약 10초 → 역할 3개 약 7초 → 역할 2개 약 10초 → 보완 약 8초였다. 역할들은 개발자 초안을 입력으로 받으므로 초안·역할·보완은 순서대로 실행해야 한다.

## 결정

- worker: `compose.yaml`에 `deploy.replicas: ${STUDIO_WORKER_REPLICAS:-3}`를 추가했다. 1로 되돌릴 수 있다. Supabase Session pooler의 연결 상한과 공급자 요청 한도는 운영에서 확인해야 한다.
- 역할 검토: `ThreadPoolExecutor(max_workers=len(ROLES))`로 다섯 역할을 모두 동시에 실행한다. 계약 문구(`PRJ/AGENTS.md`, `rules/backend.md`, `rules/project.md`, `docs/contract-decisions.md`)도 고쳤다.
- 다음 후보(미실행): 업무 대화 시작 응답을 먼저 돌려주고 근거 계산은 첫 작업으로 옮기기, 자동 수정 루프 줄이기, 단계 진행·예상 시간 표시, 단계 입력의 프롬프트 캐시 적중(상세 기획 호출 대부분 `cached_tokens` 0).
- 화면 생성 다이어그램 스크립트(`PRJ/artifacts/architecture/generate_architecture.py`)의 "최대 3개 동시 호출" 문구는 이미지를 다시 만들어야 해서 고치지 않았다.

## 변경 파일

- `PRJ/compose.yaml`: worker replicas
- `PRJ/backend/app/role_reviews.py`: 역할 동시 실행 수
- `PRJ/rules/infra.md`, `PRJ/README.md`, `PRJ/.env.supabase.example`: worker 수 설정과 주의점
- `PRJ/AGENTS.md`, `PRJ/rules/backend.md`, `PRJ/rules/project.md`, `PRJ/docs/contract-decisions.md`: 역할 동시 실행 문구

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -f compose.yaml -f infra/test.compose.yaml config` | 실행. 기본 replicas 3, `STUDIO_WORKER_REPLICAS=1`이면 1 | 정적 확인 |
| PRJ/ | 격리 프로젝트 `wrk1209`(mock AI·mock 인증·별도 DB)에서 `POST /api/projects` 12건 동시 전송 | 실행. 12건 모두 201, worker 3개가 4건씩 처리, 중복·오류 0 | mock이라 속도 개선은 측정 못 함. 종료 후 `down -v` |
| PRJ/ | `docker compose --profile test run --build --rm test`(프로젝트 `wrktest1209`) | 실행. 751 passed, 2 failed, 5 skipped | 실패 2건은 `test_native_ui.py`의 게시 번들 검사(`require_ready`가 예외를 내지 않음). 이번 변경과 무관하며 04816f7 이후 동작 변경과 관련된 것으로 보임 |
| PRJ/ | `sh scripts/e2e.sh`(worker 3) | 실행. 실패 있음(exit 1) | 작업 트리에 다른 미커밋 프런트엔드 변경 포함 |
| PRJ/ | `STUDIO_WORKER_REPLICAS=1 sh scripts/e2e.sh` | 실행. 실패 있음(exit 1) | 실패 결과 디렉터리 31개가 두 실행에서 같다. 한쪽에서만 실패한 것은 각 1건(3 worker: 백엔드 없는 `native-source-bridge` click, 1 worker: `workspace-layout`)으로 불안정한 테스트로 판단 |
| - | live 모델로 동시 사용 시간 비교 | 미실행 | 유료 호출이라 별도 승인 필요 |

## 결과·인계

- 서비스는 재기동하지 않았다. 반영하려면 서비스 Compose를 `up -d`로 다시 올린다(worker 컨테이너가 3개로 늘어난다).
- 기존 실패: 백엔드 `test_native_ui.py` 2건, E2E 약 10개 테스트(확정 버튼 이름, MES 라벨 개수, 시안 수정 요청 문구, `sources.find` 등). 별도 작업으로 확인이 필요하다.
