# make up에서 migration 자동 적용·worker 기본 1개·대화 시작 전용 스레드

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(정적 확인만)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Opus(변경·기록)
- 공동 작업의 대표 기록·관련 팀원 기록: [업무 대화 시작의 근거 계산을 worker로 이동](../2026-12-09-conversation-start-worker/README.md)
- 요청·목표: 다른 컴퓨터에서 `git pull` 후 `make up`만 해도 새 migration(024 등)이 적용되게 한다.
- 완료 조건: `make up`이 서비스 기동 전에 `app.manage migrate`를 실행. README·rules/infra.md 갱신.
- 추가 요청: 사양 낮은 컴퓨터에서 worker 3개가 부담 → 기본 1개로 낮추고, 대화 시작은 worker 안 별도 스레드로 처리해 긴 기획 작업 뒤에서 기다리지 않게 한다.
- 변경 범위: Makefile, PRJ/compose.yaml(`STUDIO_WORKER_REPLICAS` 기본 3→1), PRJ/backend/app/worker.py(`_start_loop` 데몬 스레드, 메인 루프의 `_process_starts` 호출 제거), PRJ/README.md, PRJ/rules/infra.md, PRJ/rules/backend.md

## 판단·진행 요약

- 확인한 사실: PR #121 병합 뒤 `make up`이 `api is unhealthy`로 실패. API 로그 `Apply migration 024_project_starts.sql before starting the API and worker.` 기존 README는 "make up은 migration을 실행하지 않는다"였다.
- 선택과 이유: 사용자 요청으로 `up` 첫 단계에 `manage`(supabase-tools 프로필) `migrate`를 추가. 이미 적용한 migration은 `studio_schema_migrations`로 건너뛴다.
- 위험: 공유 Supabase DB에서는 한 사람의 `make up`이 모두에게 migration을 적용한다. README에 롤아웃 순서가 필요한 migration은 main 반영 전에 절차를 확인하라고 적었다.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `python3 -m py_compile backend/app/worker.py` | 통과 | 문법만 확인 |
| 루트 | `make -n up` | 확인 | migrate가 첫 단계로 전개됨. 명령 전개만 확인, 실제 실행은 하지 않음(사용자 지시: 테스트 미실행) |
| PRJ/ | `docker compose -f compose.yaml config` | 확인 | worker replicas 1 |
