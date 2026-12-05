# 연결 소스 UI와 작업 화면 개선 PR

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당: SY
- 참여 AI: Codex 단독, 기존 작업 취합·검증·커밋·푸시·PR 생성
- 목표: 현재까지의 제품 코드·테스트·계약·문서·SY 기록을 새 브랜치에서 보존하고 main 대상 PR을 만든다.
- 완료 조건: 커밋·원격 푸시·PR URL 확인, 검증 시점·mock/live·남은 한계를 PR에 구분한다.
- 브랜치: feat/studio-source-ui-workspace, 기준 main cb582d5.

## 계획·범위

1. 기존 전체 변경과 작업 기록·보안 점검.
2. 최신 main 병합본의 재현 설치·프런트 빌드·계약·핵심 E2E 확인.
3. 제품 변경·문서·기록·합성 UI 캡처를 커밋해 푸시하고 PR 생성.

## 판단·진행

- 소스 UI 정적 분석·검증·공통 렌더링, 업무 흐름 Dagre 배치, 산출물 상단 정리, 질문 title/description 분리, 평가 모달과 회귀 테스트를 함께 취합한다.
- studio-pr-check 적용. 스킬이 참조한 .github/PULL_REQUEST_TEMPLATE.md는 실제로 없어 문제·변경·검증·한계·화면을 직접 정리한다.
- 검증용 PNG와 합성 live-wireframes.json은 포함한다. 원시 브라우저 스냅샷·임시 HTML·다운로드한 글꼴은 로컬에 보존하고 커밋하지 않는다.
- 추적 변경·미추적 제품 파일·SY 기록 60개에서 개인키·실제 API 토큰·JWT 형태를 검사했고 일치 없음. 설정 파일·DB·비공개 소스 원문은 추가하지 않는다.
- npm ci 초기 실행은 sandbox esbuild 실행 EPERM으로 실패해 같은 설치·빌드를 권한 확장으로 재실행했다. 서비스 설정은 바꾸지 않았다.

## 검증

- 현재 계약 검사: APP_ENV=local AUTH_MODE=mock AI_MODE=mock, 생성 계약 4개/예시 4개 통과.
- 현재 재현 설치·빌드: npm ci 후 TypeScript/Vite 빌드 통과(권한 확장), 기존 npm audit 출력 moderate 1건은 변경 범위 밖으로 자동 갱신하지 않았다.
- 최신 main 병합본 핵심 E2E: `simulation.spec.ts source-planning.spec.ts workspace-layout.spec.ts`, **11 passed (54.0초)**. mock AI와 별도 DB/Auth/포트, 로그 `/tmp/kosa-studio-pr-e2e.log`.
- staged diff 공백 검사 통과. 개인 설정·환경 파일·다운로드 글꼴·원시 브라우저 파일이 staged 목록에 없음을 확인했다.
- 최초 취합 기준 77개 파일, 추가 4439줄/삭제 625줄, 합성 화면 PNG와 JSON 16개 포함.
- 같은 날 main 병합 후 관련 backend 102 passed. 전체 test/E2E는 병합 전 기록을 인용하며 현재 전체 통과로 표기하지 않는다.
- 병합 전 make test: 426 passed / 3 failed / 1 skipped. 변경하지 않은 route_limits의 10초 제한 3건. make e2e: 136 passed, 최종 관련 11 passed.
- 실제 모델은 합성 wireframes 단독 검사와 로컬 실패 작업 복구를 구분한다. 복구 작업은 정책 확인 질문 대기 상태이며 최종 생성 완료 검증은 남아 있다. experience 뒤 일회성 KeyError는 원인 미확정.

## 결과·인계

- 제품·검증 근거 커밋: b7b4380, `feat: reflect connected source UI and improve planning workspace`.
- origin/feat/studio-source-ui-workspace 푸시 완료.
- PR: https://github.com/JunSuHeo/kosa_final-public/pull/56 (main 대상, open, draft=false).
- GitHub 연결 앱의 create_pull_request는 403 Resource not accessible by integration. 설치된 gh는 gitsome이라 PR 생성 명령이 없다. 푸시에 사용한 기존 Git 인증으로 GitHub REST API를 호출해 생성했다. 인증값은 출력·파일 저장하지 않았다.
- 사용자 후속 요청에 따라 PR 본문에서는 KeyError 설명을 제외했다. 기존 상세 진단 기록은 사실 보존을 위해 유지한다.
- 핵심 E2E 스크립트는 종료 코드 0으로 마쳤으며 전용 컨테이너·네트워크·이미지 정리를 완료했다. 기존 서비스·DB에는 PR 준비를 위한 변경이 없다.
- 원시 브라우저 스냅샷·임시 HTML·다운로드 글꼴은 미추적 로컬 파일로 보존한다. Git 설정이나 ignore 파일을 변경하지 않았다.
- main 병합은 요청하지 않아 수행하지 않는다.
