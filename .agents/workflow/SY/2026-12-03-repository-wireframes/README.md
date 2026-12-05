# 저장소 업무 UI 기반 화면 시안

- 날짜: 2026-12-03 (Asia/Seoul)
- 담당: SY / Codex 단독
- 상태: 진행 중
- 목표: 저장소에서 정적으로 확인되는 공통 UI와 화면 구성을 생성에 전달하고 미리보기·모의 테스트에 같은 업무 레이아웃을 제공한다.
- 완료 조건: 기존 시안 호환, 정책·모의 실행 유지, 새 업무 화면 배치·정적 추출·계약·빌드 검증.
- 범위: PRJ 서버 생성 컨텍스트, JSON 화면 계약, 프런트 렌더링, 관련 문서·검증. 운영 데이터·서비스·모델 설정 변경 없음.

## 근거와 계획

- 루트/PRJ AGENTS, rules/project·frontend·backend, source.v1, worker, repositories, schema, Wireframes, SimulationView 확인.
- 연결된 캐터링의 고정 분석본을 읽기 전용으로 확인: React/Mantine 공통 레이아웃·검색·그리드·화면 ID 등록. 마감실적 화면은 분석본에서 미확인. 원문 코드 복사 없음。
- 1. 정적 UI 메타데이터 추출 → 합성 소스로 누락・비실행・상한 확인.
- 2. 업무형/분할 배치와 공통 화면 렌더링 → 미리보기・모의 테스트・구버전 확인.
- 3. 프롬프트・계약・문서 동기화 → 테스트・빌드・브라우저 확인.

## 판단

- 저장소 코드를 실행하지 않는다. 고정 분석본에서 리터럴 UI 정보만 추출한다.
- 확인되지 않은 화면・동적 메뉴・공통코드값을 원본이라고 생성하지 않는다.
- 기존 게시 디자인 설정과 확정본은 변경하지 않는다. 새 초안・수정안 생성부터 반영한다.

## 변경·검증 결과

- 상태: 완료 (실제 서비스 배포 및 라이브 모델 생성 평가는 범위 밖)
- 서버: `repository_ui.py`가 고정 분석본의 화면 ID/제목/입력 라벨/컬럼 선언별 열·너비/공통 컴포넌트를 제한적으로 추출한다. worker가 기존 partial에 고정하고 새 생성·수정·보정에 전달한다. 질문 후 재개는 같은 힌트를 사용한다. 추가 모델 호출·신규 업무 테이블 없음.
- 계약: workspace/master_detail, detail 영역, 40열, 선택적 column_widths(열 수 일치·40~800px) 확장. 공개 API/공유의 코드 원문 노출 추가 없음.
- UI: ScreenLayout의 공통 BusinessFrame을 미리보기와 모의 테스트가 공유한다. 메뉴/활성 탭/검색 조건/액션/그리드/상세 패널과 내부 가로 스크롤, 모바일 한 열 배치. 기존 시안·소스 화면 iframe·직접 편집·공유/권한 흐름 유지. 화면 배치·요소 영역 직접 편집 제공.
- 문서: README, rules/project·frontend·backend, spec, planning-simulation, repository-ui-wireframes 안내 갱신.

| 실행 위치 | 검증 | 결과·한계 |
| --- | --- | --- |
| PRJ/backend | 별도 tmpfs PostgreSQL studio_test, AUTH/AI mock, repository_ui/source_planning/planning_pipeline/shared_projects/studio/auth_and_recovery pytest | 최종 52 passed, 기존 Starlette 경고 1개. 초기 sandbox 로컬 DB 접속 실패 후 승인된 격리 DB 접속으로 정상 실행. 서비스 DB에 테스트 실행하지 않음 |
| 루트 | node --experimental-strip-types PRJ/frontend/tests/simulation.test.ts | 기존 모의 interpreter 6 passed |
| 루트 | npm run build --prefix PRJ/frontend | 통과 |
| 루트 | scripts/check_contracts.py | 4 생성 계약 + 4 예시 일치 |
| 루트 | py_compile / git diff --check | 통과 |
| 기존 분석본 | 캐터링 정적 추출 읽기 전용 | CGSYS0001 27열/너비, CGSYS0004 두 표의 4열·20열 분리 확인. CGSYS0005 3그리드와 동적 컬럼 선언의 관계는 미확인으로 남김 |
| 브라우저 | 별도 Vite 5189, 합성 fixture로 실제 WirePage/SimulationView 마운트, Playwright CLI | 양쪽 분할 배치·180px 열 너비·승인 디자인 색상, 단종 선택 비활성, 수량 11 차단/기대 결과 일치, 3개 정상 등록/기대 결과 일치, 승인 상태 변경, 초기화 행 0, 이전 form 시안 표 2개 유지, 모바일390px에서 문서폭390px·한 열 확인 |
| 브라우저 한계 | 실제 저장소 앱 실행/픽셀 비교, 전체 인증·공유·편집 E2E | 미실행. 합성 예시 캡처이며 실제 캐터링 화면 캡처가 아님. favicon404 외 앱 오류 관찰 없음 |

## 근거·인계

- 시안 캡처: `PRJ/.research/output/playwright/repository-ui/{preview,simulation,mobile}.png` (Git 제외). CLI snapshots는 같은 폴더 cli-evidence에 보존.
- 최종 테스트 로그: `/tmp/repository-ui-final-pytest.log`, `/tmp/repository-ui-build.log`. 비밀/사용자 데이터 없음.
- 검증 DB `kosa-ui-test-20261203`는 --rm/tmpfs로 종료·제거했다. 검증 브라우저와 Vite 서버도 종료했다.
- 이 작업은 기존 서비스 재시작·설정·모델 변경을 수행하지 않았다. 마무리 시 기존 API health=ok/database=ready를 읽기 전용으로 확인했다. 동시 진행 중인 다른 작업의 Ollama 기록·SY 목록 변경은 보존했다.
- 기존 확인본은 자동 변환되지 않는다. 변경 코드로 실행되는 환경에서 새 저장소 기반 초안 또는 관련 화면 수정안을 생성해야 한다.
- 한계: 리터럴/명명 규칙 기반 정적 힌트로 AST/실제 화면 검증을 대체하지 않는다. 동적 메뉴·공통코드·실행 설정·분석에서 빠진 마감실적 화면은 확보가 필요하다. 모델의 정확한 화면 대응·배치 보존 품질은 라이브 생성 비교가 필요하다. 이 작업에서 새 라이브 호출은 하지 않았다.

## 브랜치 이동 (사용자 요청)

- 현재 미커밋 수정본을 `feat/planning-simulation-live-validation`으로 옮겼다.
- 대상이 main의 조상임을 확인한 뒤 e348a23에서 현재 main a10cad2로 fast-forward하고 체크아웃했다. 기존 main의 최근 6개 커밋을 보존했다.
- 전환 전후 수정·신규 파일 23개의 SHA-256 일치를 확인했다. 관련 없는 Ollama 작업 기록도 보존했다.
- 이 이동에서 커밋·원격 푸시·PR·병합·서비스 변경은 수행하지 않았다. 코드 내용이 바뀌지 않아 테스트는 재실행하지 않았다.
