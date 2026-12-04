# 연결 업무의 실제 UI를 반영하는 화면 시안

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료 (운영 배포·재시작 및 전체 live 파이프라인 평가는 미실행)
- 담당 팀원: SY
- 참여 AI: Codex 단독, 소스 분석·계약·렌더링·검증
- 공동 작업의 대표 기록: 해당 없음
- 목표: 고정 분석본의 실제 화면 구성과 스타일을 새 초안·수정안에 반영한다.
- 완료 조건: 영역·복수 표·스타일 추출과 서버 참조 검증, 미리보기/모의 테스트 일치, 과거 시안 호환, 격리 회귀 검증.
- 범위: PRJ 생성 컨텍스트·화면 JSON·표시·관련 계약/문서. 기존 미커밋 변경을 보존했다.

## 읽은 근거

- 루트/PRJ AGENTS.md, .agent-local.md(SY), rules/project.md·frontend.md·backend.md·infra.md
- repository_ui.py, worker.py, schema.py, generation.py, shared_api.py, ScreenLayout.tsx, Wireframes.tsx, SimulationView.tsx
- docs/spec/README.md, docs/repository-ui-wireframes.md, docs/planning-simulation.md, 기존 저장소 UI 작업 기록
- caveman, studio-pr-check, playwright, cloud-environment-runtime, supabase-postgres-best-practices 스킬

## 계획과 단계별 인계

1. 조사: 기존 구현은 리터럴 후보·공통 업무 틀 위주였다. 캐터링의 저장된 분석본을 읽기 전용으로 대조했다. 코드 원문을 기록·제품에 복사하지 않았다.
2. 구현: TSX 구문과 분석본 내부 참조, 안전한 표시 계약, 서버 검증·고정, 공통 렌더링을 확장했다. 실제 코드·업무 API는 실행하지 않았다.
3. 검증: 격리 PostgreSQL/Compose, 합성 저장소와 실제 React 컴포넌트, 실제 모델의 wireframes 단계 1회를 확인했다. 결과와 한계는 아래와 같다.

## 판단·진행 요약

- 사용자 결정: 캐터링 우선·공통화, 원본 구성/스타일 반영, 소스 스타일 우선, 기존 기획은 수정안으로 반영.
- 같은 code_snapshot_id의 분석본만 읽고 repository-ui.v2 힌트를 job.partial에 고정한다. 질문 후 재개는 재추출하지 않는다. 저장된 v1 힌트는 v1 동작을 유지한다.
- 화면 ID/제목·대화 요약·답변·선택 화면으로 후보를 먼저 정렬한다. 최대 80개 화면과 관련 의존성 24개, 캐시 104개, 값 중첩 32단계로 제한한다.
- JSX 영역, 어휘 범위의 상수·분석본 내부 import, 표별 열/너비, 컨테이너 가로/세로, 전달된 toolbar callback의 리터럴 버튼을 확인한다. 숨긴 별도 모달 입력·동적 표·동적 spread는 본문 근거로 확정하지 않는다.
- CSS 전역 토큰·정적 테마·셸 크기와 안전한 표시값만 저장한다. 팔레트 기본 입력색은 강조색에 참고하며 생성된 개별 색상·사용자 설정의 실행값은 주장하지 않는다.
- 모델이 선택한 화면/요소 참조와 유형을 서버에서 검사하고 표시 정보를 원본 힌트로 교체한다. 직접 편집의 참조 위조를 차단한다. 요소 유형을 바꾸면 해당 참조/표시를 해제해 기존 편집을 유지한다. 화면 배치 변경도 유지한다.
- 디자인 설정 자체는 불변이다. 새 시안에서 확인된 소스 값을 우선하고 없는 값은 기존 디자인/렌더러로 보완한다. 과거 확인본을 자동 변환하지 않는다.
- 공유 응답은 원본 화면/요소 참조를 제거하고 표시값만 전달한다. 새 DB 테이블·마이그레이션·API는 없다.

## 변경 파일

- backend/app/repository_ui.py, repository_ui_ast.py: TSX 분석, 순위, 정적 스타일과 서버 참조 고정.
- backend/app/schema.py, worker.py, main.py, shared_api.py: 선택적 표시 계약, 생성/보정, 직접 편집/공유 경계.
- backend/pyproject.toml, uv.lock: tree-sitter-typescript==0.23.2 고정. 기존 다른 의존성 버전은 유지.
- backend/tests/test_repository_ui.py: 추출·범위·import·동적 값·참조 위조·재개·공유·편집 회귀.
- frontend/src/ScreenLayout.tsx, Wireframes.tsx, SimulationView.tsx, types.ts, hplan.css: 같은 표시값으로 미리보기/모의 실행, 소스 컨트롤·폭·강조·분할·반응형 표시.
- prompts/source.v1.md, docs/spec/README.md·openapi.json·snapshot.schema.json, docs/repository-ui-wireframes.md, rules/project.md·frontend.md·backend.md, README.md: 계약·사용·한계 동기화.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 루트 | make test, 고유 Compose 프로젝트·tmpfs studio_test | 최종 전체 실행 426 passed, 3 failed, 1 skipped | /tmp/source-ui-make-test-final.log. 실패는 변경하지 않은 test_route_limits의 fastapi-mounts/functions/lookups 시간제한. 처음 전체 실행은 424 passed/4 failed/1 skipped였고 표시 직렬화 회귀 2건은 수정 후 관련 검사 통과 |
| 격리 DB | 관련 repository_ui/business_planning/shared_projects/studio pytest | 55 passed, 후속 편집 호환 관련 45 passed | /tmp/source-ui-focused-verified.log, /tmp/source-ui-final-targeted.log. 최종 AST 범위 보완은 아래 13건으로 추가 검사 |
| 격리 DB | 최종 tests/test_repository_ui.py | 13 passed | /tmp/source-ui-ast-verified.log. 현재 최종 추출/참조/편집 코드의 검사 |
| 루트 | make e2e | 136 passed (15.9분) | /tmp/source-ui-make-e2e.log. 격리 인증·DB·API·worker·포트, mock AI |
| PRJ | 최종 소스로 scripts/e2e.sh tests/simulation.spec.ts tests/source-planning.spec.ts tests/workspace-layout.spec.ts | 11 passed | /tmp/source-ui-e2e-final.log. 마지막 호환 보완 뒤 관련 흐름 재검사 |
| 루트 | npm run build --prefix PRJ/frontend | 통과 | /tmp/source-ui-build-delivery.log, TypeScript/Vite |
| 루트 | check_contracts.py, simulation.test.ts, py_compile, git diff --check, 문서 링크 확인 | 통과 | 생성 계약 4개/예시 4개 일치, 모의 실행기 6 passed |
| 기존 분석본 | 캐터링 CGSYS0001/CGSYS0004 읽기 전용 정적 대조 | 확인 | 단일 표 27열, 복수 표 4열/20열·가로 배치, 메뉴 260px/헤더 48px/탭 38px, 기본 팔레트 입력색 #1e3a5f, 고딕 계열. 실행 화면·사용자 테마는 미확인 |
| 실제 모델 | 현재 설정 OpenAI gpt-6-luna, 합성 소스, wireframes 1회 | 확인 | 원본 화면 1개·요소 5개 참조, 서버 기본색 #0c7a6b, 화면 구조 오류 0. 입력 5525/출력 898 토큰, 약 5.9초. 전체 정책/experience 파이프라인 live 평가는 하지 않음 |
| 브라우저 | Playwright CLI, 실제 Wireframes/WirePage/SimulationView, 합성 fixture | 확인 | 소스색 우선, 메뉴 260px/헤더 48px, 표 좌우 배치, 수량 11 차단, 3개 등록·승인, 단종 선택 불가, 초기화 0행. 95% 배율에서 950px, 390px 문서 폭 유지·자동 맞춤 334px, 모바일 한 열·표 내부 스크롤. favicon 404 외 앱 오류 없음 |
| 변경 전 HEAD 코드 | /tmp의 git archive 기반 route 분석 한정 재현 | 기존 한계 확인 | functions/lookups 각각 약 10초 TimeoutExpired 재현. mounts는 약 9.97초로 통과하여 10초 경계의 환경 의존성을 관찰했다. 관련 코드는 수정하지 않음 |

## 실패·대안

- 초기 .agents 쓰기/Docker/패키지 네트워크 접근은 sandbox에서 거부되어 필요한 명령만 승인된 실행으로 처리했다. 자동 승인 검토의 최종 거절은 없었다.
- 모델 직렬화가 선택적 표시 필드의 null을 채워 무관한 화면 diff를 만들던 문제를 정규화 비교와 이전 원문 복원으로 해결했다.
- 공유 검사 fixture가 컨테이너에 없는 docs 파일을 읽던 테스트를 실제 생성 snapshot으로 바꿨다.
- 보조 시간제한 검사를 같은 임시 DB에서 동시에 시작해 후반 공유 테스트 2건이 충돌했다. 보조 컨테이너를 즉시 중지하고 순차 재검사해 55건 통과를 확인했다. 운영 DB와는 무관하다.
- CLI 기본 Chrome 및 시스템 라이브러리가 없어서 기존 Chromium과 /tmp의 기존 브라우저 라이브러리를 사용했다. 호스트 패키지·운영 서비스 설정은 바꾸지 않았다.

## 결과·인계

- 구현 및 관련 회귀 검증 완료. 기존 서비스·모델 설정·업무 데이터·확정 revision은 변경하지 않았다. 운영 서비스 재시작은 하지 않았다.
- 배포 후 새 초안 또는 해당 화면의 UI 개선 수정안을 생성하고 검토·저장해야 반영된다.
- 남은 작업: 전체 backend 시간제한 실패 3건의 별도 성능 조사, 실제 캐터링 실행 화면과의 비교, 전체 live 정책 생성 품질 평가는 별도 범위다.
- 증거: output/playwright/source-ui/의 live-model.png, preview.png, simulation.png, mobile-preview.png, mobile-simulation.png, live-wireframes.json 및 cli-evidence. 모두 합성 데이터이며 실제 캐터링 실행 캡처가 아니다.
- 브라우저·5189 Vite·격리 DB/Compose/이미지는 정리했다. 캐터링 분석본 임시 파일과 검증용 프런트 파일도 제거했다. 기존 미커밋 변경과 다른 작업의 기록은 보존했다.
