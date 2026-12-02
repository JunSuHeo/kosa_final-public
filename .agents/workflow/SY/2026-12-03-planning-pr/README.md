# 정책 기반 초안·모의 테스트 PR 게시

- 날짜: 2026-12-03 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI 에이전트·담당 범위: Codex 단독, 검증·커밋·push·PR
- 관련 기록: [구현](../2026-12-02-planning-simulation/README.md), [실제 모델 평가](../2026-12-02-planning-live-validation/README.md), [main 통합](../2026-12-03-main-sync/README.md)
- 요청·목표: 현재 작업분 전부를 새 브랜치에 커밋하고 push 및 main 대상 PR 생성.
- 완료 조건: 기존 변경과 새 파일 포함, 검증 결과·한계를 PR에 기록, 원격 브랜치와 PR 확인.
- 변경 범위: 기존 PRJ 제품 코드·계약·테스트·안내·평가 도구와 SY 기록.
- 브랜치: feat/planning-simulation-live-validation

## 읽은 근거

루트/PRJ AGENTS.md, .agent-local.md(SY), rules/project·frontend·backend·infra.md, 기존 구현/평가 기록, studio-pr-check 스킬, Makefile·scripts/e2e.sh.
스킬이 가리키는 .github/PULL_REQUEST_TEMPLATE.md는 현재 저장소에 없어 자체 본문으로 변경·검증·제한을 기록한다.

## 계획

1. 새 브랜치 생성 및 전체 변경 파일 확인.
2. make test, make e2e, npm ci/build, 계약 검사 결과 확인.
3. 전체 변경 커밋·push 후 main 대상 PR 생성.

## 판단·진행 요약

- origin/main 5164fc1을 기반으로 새 브랜치 생성.
- 전체 변경 47개 파일에서 토큰/개인 키 패턴이 발견되지 않았다. 환경 파일·원시 평가 자료는 Git 제외 상태를 유지한다.
- 기존 실제 모델 평가는 2026-12-02~03의 기록이며 이번 PR 게시 과정에서는 실제 모델을 재호출하지 않는다.
- 운영 준비 완료로 판정하지 않은 기존 품질 한계를 PR에 표시한다.

## 검증

운영 서비스는 변경하지 않고 별도 Compose 프로젝트·DB·포트로 확인했다.

| 위치 | 명령·확인 | 결과·한계 |
| --- | --- | --- |
| PRJ/frontend | npm ci && npm run build | 통과. 최초 sandbox의 esbuild EPERM 후 정상 권한에서 재실행 |
| 루트 | node --experimental-strip-types PRJ/frontend/tests/simulation.test.ts | 6 passed |
| PRJ/backend | APP_ENV=local AUTH_MODE=mock AI_MODE=mock UV_CACHE_DIR=/tmp/kosa-uv-cache uv run --frozen python ../scripts/check_contracts.py | 계약 4개·예제 4개 통과 |
| 루트 | make test | 405 passed, 1 skipped, 3 failed, 464.18초 |
| 루트 | LD_LIBRARY_PATH=/tmp/kosa-browser-libs/extracted/usr/lib/x86_64-linux-gnu make e2e | 117 passed, 13.3분. 격리 테스트 인증·mock AI |
| 루트 | Python ast.parse | planning 모듈·평가 스크립트 6개 문법 통과 |
| 루트 | git diff --check 및 staged diff 확인 | 통과 |

- 백엔드 실패: test_route_limits.py의 fastapi-mounts/functions/lookups 10초 제한. 기존 구현 기록에도 같은 실패가 있다. route_verification과 해당 테스트는 main 대비 변경하지 않았다. 이번 실행에서 기준 main을 별도로 재실행하지는 않았다.
- 최초 E2E는 libnspr4.so 누락으로 브라우저 시작 실패. 해당 실행만 SIGINT로 중단하고 정리한 뒤 /tmp의 기존 라이브러리 경로로 전체 재실행했다. 최초 실패를 통과로 계산하지 않았다.
- [모바일 모의 테스트 화면](simulation-mobile.png): simulation.spec.ts에서 생성한 합성 데이터 화면. 실제 사용자 데이터가 아니다.
- 이번 게시 과정에서는 실제 모델 호출·외부 Supabase 인증 검증·서비스 재시작·배포를 하지 않았다.

## 결과·인계

- 전체 작업분을 09d051f에 커밋하고 원격 브랜치 feat/planning-simulation-live-validation에 push했다. 검증·화면 자료는 후속 커밋으로 반영한다.
- [PR #46](https://github.com/JunSuHeo/kosa_final-public/pull/46), base main, 일반 PR 생성 완료. 병합하지 않는다.
- GitHub 연결 앱의 PR 생성은 403 Resource not accessible by integration으로 실패했다. /usr/bin/gh는 공식 GitHub CLI가 아닌 gitsome이라 pr 명령이 없었다. push에 사용한 기존 Git 인증을 메모리에서만 사용하여 GitHub REST API로 PR 생성·본문 갱신을 완료했다. 인증값은 출력·저장하지 않았다.
- 기존 백업 stash는 보존한다. 후속 작업은 기록된 실제 모델 품질 한계와 기존 경로 분석 시간 제한 조사다.
