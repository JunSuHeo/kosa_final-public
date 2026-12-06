# 화면 시안을 원본 저장소 UI로 렌더링 (C안)

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: PR #68 병합(6cded7b), 5178 서비스 적용 완료
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인, 설계·검토), poteto-agent(실현 가능성 프로토타입, scratch 전용)
- 요청·목표: 업무 영역에 등록한 GitHub 저장소의 실제 UI 컴포넌트로 화면 시안의 미리보기(목록 썸네일)와 상세를 보여준다.
- 완료 조건(이번 단계): 등록 저장소 1개(캐터링)에서 원본 컴포넌트로 시안 JSON을 렌더한 스크린샷과 빌드 조건·제약을 확인하고, 제품 설계안을 정한다.
- 변경 범위(이번 단계): 이 문서, `JS/README.md` 링크. 제품 코드 변경 없음.

## 확인한 사실

- 현재 미리보기·상세는 모두 `WirePage`(`Wireframes.tsx`)와 `BusinessFrame`(`ScreenLayout.tsx`)의 Studio 자체 HTML/CSS다. 원본에서는 v2 presentation 토큰(셸·탭·색·간격·폭)만 반영한다.
- 저장된 분석본은 텍스트 360개·파일당 40KB 상한(`repositories.py`)이라 원본 빌드에 쓸 수 없다. C안은 고정 커밋의 저장소 전체를 별도로 받아야 한다.
- 등록된 GitHub 업무 3개의 UI 기술이 다르다(고정 커밋 기준 확인).
  - 캐터링: React 18 + Mantine 7, yarn.lock, `layout/`(MainLayout·AppSidebar·AppTabs·MainContentTemplate·ScreenToolbar), `shared/components/grid/DataGrid`.
  - StandardMES: 앱 4개(mes_fe·mes_op·mes_tab·mes_dashboard), MUI·Radix·Tailwind, package-lock.
  - petclinic: Spring Boot + Thymeleaf 템플릿 + 정적 CSS(React 아님).
- 따라서 고정 어댑터 하나로는 일반화되지 않는다. 저장소별 어댑터(블록→원본 컴포넌트 대응)가 필요하다.
- 기존 `LOCAL_SCREEN_PREVIEWS`는 로컬 실행 앱 주소를 iframe으로 보여주는 기능으로, 시안 내용은 반영하지 않는다.

## 결정

- 사용자 결정: C안(원본 저장소 코드 기반 렌더링), 기준은 업무 영역에 등록한 GitHub 저장소.
- 남은 질문: 원본 코드 브라우저 실행을 계약으로 허용하는 조건, 어댑터 생성 방식(AI 생성 시 유료 호출), 발표(12-11) 포함 여부.

## 단계별 인계

### 1. 실현 가능성 프로토타입 (2026-12-06, 완료, 버리는 코드)

- 실행: 캐터링 고정 커밋(f4471ad) 프런트엔드를 scratch에서 `yarn install --frozen-lockfile --ignore-scripts`(30.5초, node_modules 393MB), Studio 소유 vite 설정으로 빌드(3.2초, 번들 3.7MB 중 JS gzip 158KB·CSS gzip 45KB, 나머지 Pretendard 글꼴).
- 결과: 시안 JSON 4개 화면 × 2방식(A 원본 MainLayout 셸 포함, B 본문만) 렌더 성공. 콘솔 오류 0, 외부 요청 0(fetch/XHR/WebSocket 차단).
- 원본 그대로 사용: MantineProvider+buildTheme, MainLayout·AppSidebar·AppTabs, MainContentTemplate, ScreenToolbar, DataGrid.
- 대체·주입: `useScreenButtonPermissions` 모듈 대체(API 권한 조회), zustand `useAuthStore`·`useViewStore` 상태 주입, App.tsx(인증 게이트) 대신 MainLayout 직접 마운트.
- 어댑터는 사람이 캐터링에 맞춰 쓴 것이다(블록→컴포넌트 대응·ScreenToolbar 버튼 슬롯 정규식). 다른 저장소 자동화는 미검증.
- 확인된 한계: 로그인 화면이 셸 안에 그려짐(셸 생략 규칙 필요), ScreenToolbar 고정 버튼 어휘, 사용자 설정 테마 미반영, API 결합 컴포넌트(공통코드 등)는 모듈 대체 필요, 비React(Thymeleaf) 저장소는 이 방식 불가.
- 근거 파일(로컬 scratch, Git 제외): 스크린샷 8장과 프로토타입 앱. 제품 코드·서비스·DB 변경 없음(서비스 DB는 읽기 전용 조회만).

### 2. 구현 (2026-12-06, 완료)

- 브랜치 `feat/source-ui-runtime`에 공통 런타임·catering 어댑터(poteto-agent), nexacro·idempiere 어댑터(각 poteto-agent, 별도 worktree 후 octopus 병합), 리드의 문서 보강·리뷰 수정 커밋.
- 공통: `PRJ/ui-runtime/build.sh`(고정 커밋 fetch·SHA 확인·어댑터 실행·원자적 교체), `infra/ui-runtime.compose.yaml`(profile `ui-runtime`, nginx, CSP), `backend/app/ui_runtime.py`(`UI_RUNTIME_URL`·`UI_RUNTIME_DIR`, 상세·공유 응답 `ui_runtime`), `frontend/src/SourceUiFrame.tsx`(썸네일 content·상세 full, 직접 편집은 WirePage), `docs/source-ui-runtime.md`, 계약 문구(`PRJ/AGENTS.md`, `repository-ui-wireframes.md`) 갱신.
- 어댑터: catering(원본 Mantine 컴포넌트 빌드, Docker·빌드 단계 네트워크 없음), nexacro(xadl·xfdl·xcss·테마 이미지, Python 표준 라이브러리), idempiere(ZK breeze 테마 CSS·이미지, ZK 유사 DOM).
- 결정: catering 버튼 슬롯은 라벨 정확 일치만, 상세에 "원본 UI / 화면 시안" 전환(블록 선택 기능 유지), 썸네일 lazy 로딩 제거(타이머가 마운트 기준이라 화면 밖 썸네일이 대체로 빠지는 것을 막기 위해).

### 3. 검증 (2026-12-06)

- 실제 실행: 상위 build.sh로 catering(구현 에이전트)·nexacro·idempiere(리드) 번들 생성 성공. 각 어댑터 Playwright 검사(sandbox iframe·CSP·ACAO, 4화면×2방식, 콘솔 오류 0) 통과(에이전트 실행).
- 백엔드: test_ui_runtime·test_shared_projects·test_studio·test_source_planning 45 passed, check_contracts 통과(구현 에이전트, 격리 studio_test).
- 프런트: `npm run build` 통과. `sh scripts/e2e.sh tests/visual-fit.spec.ts tests/source-ui-runtime.spec.ts tests/shared-projects.spec.ts` 18 passed(리드, 리뷰 수정 후).
- 실제 스택(격리, mock auth/AI): catering 번들로 썸네일·상세·셸 메뉴 이동·직접 편집·공유 화면, 프레임 내부 요청 차단 확인(구현 에이전트).
- 2차 의견(Codex gpt-6.1-terra 리뷰): ① 대기 타이머가 onLoad 기준이라 응답이 멈추면 빈 화면 → 마운트 기준으로 수정·테스트 추가 ② 한 화면 오류가 다른 화면까지 대체 → 화면별로 수정·테스트 추가 ③ sandbox iframe의 자기 이동으로 화면 JSON 유출 가능 → 브라우저·CSP로 막을 수 없음. `form-action 'none'` 추가, 대상 JS를 실행하는 어댑터는 신뢰 저장소 전용이라는 한계를 문서화. 근본 대안은 네트워크 없는 서버 측 렌더(이미지).
- 미실행: 실제 모델 생성 화면으로의 확인, 운영 서비스 적용, 저장소별 어댑터 자동 생성.

## 인계

- 남은 일: PR 생성·리뷰, 운영 적용 시 번들 빌드 자동화(분석 완료 시 큐), 업무와 어댑터 연결 설정(지금은 빌드 명령에 어댑터 이름을 직접 지정), 상세 시안 기본 배율(1440px가 속성 패널에 가려짐), 썸네일 iframe 수가 많을 때의 부하.
- nexacro·idempiere는 원본 런타임이 아닌 재현이다. 저장소 UI의 실제 화면 대비 픽셀 비교는 하지 않았다.

### 4. 서비스 적용 (2026-12-06)

- 원인 확인: 5178이 병합 전 `main`으로 실행 중이었고 런타임 서버·환경변수·실제 스냅샷 번들이 없어 모든 시안이 기존 렌더러로 보였다.
- PR #68 병합, 메인 체크아웃 `git pull --ff-only`(미커밋 개선점 스캔 기록 보존).
- 캐터링 번들: 스냅샷 `de104252`(기획 13건)·`e3908e29`(7건), 같은 커밋 f4471ad. 위치 `~/.local/share/studio-ui-runtime/`.
- 재시작: `make up`의 compose 파일 + `infra/ui-runtime.compose.yaml` + `--profile ui-runtime`, `UI_RUNTIME_HOST_DIR`·`UI_RUNTIME_FRAME_ANCESTORS=http://127.0.0.1:5178 http://localhost:5178`. 런타임 서버 5190.
- 확인(실제 실행): API `ui_runtime`이 두 캐터링 스냅샷에 URL, StandardMES는 null. 5190 응답 CSP·CORS 헤더 확인. 실행 중인 런타임 서버로 '통합경비마감관리 엑셀 업로드' 화면 렌더(콘솔 오류 0).
- 미확인: 로그인한 5178 화면에서의 썸네일·상세 표시(계정 로그인이 필요해 사용자 확인 대기).
- `make up` 반영: PR #69 병합(dee203c). 번들 폴더(`~/.local/share/studio-ui-runtime`)가 있으면 overlay·프로필·ui-runtime 서비스를 자동 포함하고 frame-ancestors는 `STUDIO_WEB_PORT` 기준. 확인은 `make -n up`·`docker compose config`(서비스 재시작 없음).
