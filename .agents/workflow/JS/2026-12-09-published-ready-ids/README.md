# 업무 대화 시작 지연: 원본 UI 카탈로그 21MB 조회와 업무 행 잠금 제거

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(정적 확인만, 실제 시작 시간 재측정 미실행)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Opus(진단·수정·기록)
- 공동 작업의 대표 기록·관련 팀원 기록: [대화 시작 worker 이동](../2026-12-09-conversation-start-worker/README.md), [make up migration](../2026-12-09-make-up-migrate/README.md)
- 요청·목표: worker로 옮긴 뒤에도 "업무 대화 시작"이 3분가량 돌기만 하는 원인을 찾아 고친다.
- 변경 범위: PRJ/backend/app/native_ui.py, PRJ/backend/app/main.py, PRJ/backend/app/source_api.py

## 판단·진행 요약

- 확인한 사실(worker 로그, UTC): claim 10:07:45 → 임베딩 3초 → LLM 선택 4초 → 근거 계산 110초 → 재정렬 4초 → 근거 계산 약 60초. LLM은 빠르고 근거 계산이 느렸다.
- 원인: `published_snapshot` → `native_ui.require_ready` → `published_ready`가 업무 636d21d5의 한 스냅샷에 쌓인 ready 준비 행 295개를 catalog까지(약 21MB) 매번 읽었다. 대화 시작 한 번에 3회(근거 계산 2회 + 잠금 안 1회). 잠금 안 회차는 `studio_sources` FOR UPDATE를 잡은 채 진행돼 ui-builder 등 다른 세션도 대기했다(pg_stat_activity에서 ClientWrite·Lock 대기 확인).
- 선택: (1) `published_ready`는 id만 조회해 번들이 있는 첫 행을 고르고 그 행만 읽는다. (2) 대화 시작은 고정 게시본이 불변(트리거)이므로 근거를 잠금 밖에서 한 번 계산하고, 저장 트랜잭션은 잠금 없이 `published_snapshot`으로 접근·스냅샷만 재확인한다. 쓰이지 않게 된 `published_basis` 삭제.
- 남은 질문: 한 스냅샷에 ready 준비 행이 295개 쌓인 원인 미조사.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `python3 -m py_compile` main.py·source_api.py·native_ui.py | 통과 | 문법만 |
| 루트 | `make up` | 종료 0 | 새 코드로 기동. 수정 후 실제 대화 시작 시간은 미측정 |
| - | pytest·E2E | 미실행 | 사용자 지시(요청 전 테스트 금지) |
