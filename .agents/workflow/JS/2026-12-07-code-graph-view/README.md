# 코드 그래프 시각화 탭

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료(브랜치 `feat/code-graph-view`, 미푸시·PR 없음)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·검증 전체)
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 배경은 [최종 발표 준비 계획](../2026-12-06-final-presentation-plan/README.md)
- 요청·목표: 저장소 연결 때 만드는 Graphify 코드 그래프를 별도 탭에서 시각화해 12-11 발표 자료 화면으로 쓴다.
- 완료 조건: 소유자 전용 파일 단위 그래프 API, 관리자 "코드 그래프" 화면, 백엔드·Playwright 테스트 통과, 1920x1080 실제 그래프 스크린샷.
- 변경 범위: `PRJ/backend/app/source_knowledge.py`, `source_api.py`, `PRJ/frontend/src`, 테스트, 문서.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·frontend.md·backend.md, PRJ/README.md
- `source_knowledge.parse_graph`·`add_mybatis_links`(그래프 형태), `source_api.snapshot_detail`(소유권 패턴), `optional/source_knowledge.sql`

## 계획

1. 파일 단위 집계 함수와 API → 단위·엔드포인트 테스트
2. 관리자 화면·내비게이션·업무 연결 설정 링크 → tsc/vite build, mock Playwright
3. 실제 Graphify 그래프로 1920x1080 화면 확인 → 배치 보정
4. 계약·안내 문서

## 판단·진행 요약

- 확인한 사실: 그래프는 `{nodes: {id: {path,name,kind,line,community?}}, edges: [[start,end,relation]]}`이고 지식 테이블은 선택 기능이다. 심볼 그래프(이 저장소 기준 노드 1,791·간선 4,674)는 슬라이드에서 읽기 어렵다.
- 선택과 이유: 서버에서 파일 단위로 집계하고 연결 많은 파일 200개만 보낸다. 배치는 d3-force를 고정 횟수 동기 실행해 새로고침해도 같은 그림이 나온다(d3 v3는 초기 배치와 난수원이 고정). 그룹별 기준점으로 당겨 덩어리를 나눈다.
- 실패·대안·범위 변경: Graphify 커뮤니티는 이 저장소에서 61개로 잘게 나뉘어 상위 8색이 파일의 일부만 칠했다. 상위 8개 커뮤니티가 파일의 60% 미만을 덮으면 기본 색 기준을 상위 폴더로 바꾸고, 범례에서 "모듈 그룹/폴더"를 전환하게 했다. 응답에 스냅샷 `commit_sha`를 추가했다(헤더 커밋 표시용).

## 변경 파일

- `PRJ/backend/app/source_knowledge.py`: `file_graph`, `MAX_GRAPH_FILES=200`
- `PRJ/backend/app/source_api.py`: `GET /api/sources/{source_id}/snapshots/{snapshot_id}/knowledge/graph`
- `PRJ/backend/tests/test_source_knowledge.py`: 집계·소유자 404 테스트
- `PRJ/frontend/src/CodeGraph.tsx`(신규), `App.tsx`, `AdminNavigation.tsx`, `SourceSettings.tsx`, `types.ts`, `hplan.css`
- `PRJ/frontend/package.json`·`package-lock.json`: `d3-force`, `@types/d3-force`
- `PRJ/frontend/tests/code-graph.spec.ts`(신규), `PRJ/scripts/e2e.sh`(목록에 추가)
- `PRJ/docs/spec/README.md`, `PRJ/docs/spec/openapi.json`(앱에서 다시 생성, 새 경로만 추가됨), `PRJ/rules/frontend.md`, `PRJ/rules/backend.md`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose --env-file .env.example -f compose.yaml -f infra/test.compose.yaml -p kosa-test-codegraph --profile test run --build --rm test uv run --frozen pytest -q tests/test_source_knowledge.py` | 통과 | 20 passed, 4 skipped(pgvector·Graphify opt-in 테스트). 일회성 tmpfs `studio_test` DB, 실행 후 `down --rmi local` |
| PRJ/frontend | `npm run build`(tsc -b + vite build) | 통과 | 종료 0 |
| PRJ/frontend | `npx vite --port 5199` 후 `E2E_BASE_URL=http://127.0.0.1:5199 npx playwright test tests/code-graph.spec.ts` | 2 passed, 1 skipped | mock API(page.route). 스크린샷 테스트는 `CODE_GRAPH_SCREENSHOT` 없으면 건너뜀 |
| PRJ/frontend | 같은 명령에 `CODE_GRAPH_SCREENSHOT=<그래프.json> CODE_GRAPH_OUTPUT=<png>` | 3 passed | 실제 Graphify 0.9.124로 이 저장소 PRJ의 133개 파일을 분석한 그래프를 `file_graph`로 집계해 mock 응답으로 넣음. 업무 이름·저장소 URL은 fixture 값 |
| - | `scripts/e2e.sh` 전체 | 미실행 | 새 spec은 목록에 추가만 함 |

## 결과·인계

- 완료 내용: 관리자 메뉴 → 코드 그래프(또는 업무 연결 설정 헤더의 "코드 그래프")에서 업무를 골라 파일 그래프를 본다. 지식 인덱스가 `ready`이고 현재 스냅샷이 있는 업무만 목록에 나온다.
- 미확인·남은 작업: 실제 서비스 화면(실제 업무·지식 인덱스)에서의 확인은 하지 않았다. 발표용 화면은 서비스에서 대상 업무를 골라 같은 화면을 캡처하면 된다. 파일 200개 초과 저장소의 배치는 fixture로만 확인했다.
- 다른 에이전트 기록·정제한 로그 링크: 없음
