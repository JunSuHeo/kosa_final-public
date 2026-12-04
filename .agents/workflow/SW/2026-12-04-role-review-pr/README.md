# 역할 검토 프롬프트·분석 범위 PR

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex / 변경 검토·PR 검증·커밋·게시
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 공통·역할별 검토 MD 분리와 전체·선택 역할 분석 기능을 하나의 PR로 게시한다.
- 완료 조건: 요청 범위의 변경만 커밋·푸시하고 main 대상 PR 링크와 실제 검증 결과를 확인한다.
- 변경 범위: 앞선 조사·프롬프트·분석 버튼 작업 및 이번 PR 기록. 서비스 배포·병합은 요청 범위에 없다.

## 읽은 근거

- 루트 AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·frontend.md·infra.md, PRJ/README.md
- .agents/skills/studio-pr-check/SKILL.md, .agents/workflow/README.md
- [프롬프트 분리](../2026-12-04-role-review-prompts/README.md), [분석 버튼 분리](../2026-12-04-role-review-selection/README.md)
- 변경 소스·테스트·OpenAPI, Makefile, PRJ/scripts/e2e.sh, 격리 Compose 설정

## 계획

1. 변경 범위·현재 브랜치·원격 main·GitHub 인증을 확인한다.
2. PR 지침에 따른 백엔드·브라우저·계약 검사와 기존 검증의 근거·한계를 정리한다.
3. 작업 브랜치에 커밋·푸시하고 PR 본문·링크·상태를 확인한다.

## 판단·진행 요약

- 확인한 사실: 현재 main에 앞선 세 작업의 미커밋 변경이 있으며 모두 보존한다. Windows gh는 인증되어 있고 WSL gh는 인증되어 있지 않다.
- 선택과 이유: PR 게시에는 인증된 Windows gh를 사용한다. 서비스와 분리된 검증 환경만 사용한다.
- 실패·대안·범위 변경: 스킬이 참조하는 .github/PULL_REQUEST_TEMPLATE.md는 현재 체크아웃에 없다. 문제·변경·검증·한계를 직접 작성한다.
- 단계별 인계(검증 준비): origin/main과 HEAD는 같은 커밋 cb582d5이며 작업 브랜치 feat/role-review-prompts-and-selection을 생성했다. make test는 고유 Compose 프로젝트에서 실행 중이다. 최초 make e2e는 WSL이 Windows npm을 선택해 esbuild 설치 시 UNC 경로 오류로 실패했다. 호스트 설정을 바꾸지 않고 임시 Node Docker 컨테이너에서 같은 make e2e를 실행한다.
- 검증 중 보완: 기존 studio.spec.ts가 이전 버튼명 "다섯 역할 검토 시작"을 찾는 것을 확인했다. 새 버튼명으로 갱신하고 선택 분석 1/5 이후 전체 분석 5/5로 진행하는 기존 시나리오를 보강했다. 이미 실행 중인 E2E는 시작 시 복사한 이전 테스트를 사용하므로 이 시나리오는 새 소스로 따로 재검증한다.

## 리뷰 화면

2026-12-04 앞선 버튼 구현 검증에서 캡처한 390×844 화면이다. 합성 프로젝트·합성 API 응답만 사용했다. 개발자와 QA 분석 후 기존 결과를 보존하고 남은 세 역할을 전체 분석할 수 있는 상태다.

![전체·선택 역할 분석 버튼](selection-mobile.png)

## 검증

- 기존 작업의 검증은 위 기록에 실행 시점·범위와 함께 보존되어 있다.
- make test: 3 failed, 552 passed, 4 skipped, 1 warning in 606.28s. 실패는 test_route_limits.py의 fastapi-mounts·functions·lookups 세 경우 모두 subprocess 10초 제한의 TimeoutExpired다. 해당 테스트와 app/route_verification/는 origin/main과 diff가 없다. 변경 범위 밖 제한 검사와 전체 통과는 구분해 PR에 남긴다. 역할 검토·추가 근거 회귀는 이 전체 실행에서 통과했다. 별도 test-db·네트워크·이미지는 자동 정리됐다.
- Node Docker runner에서 npm --prefix /app run build: 종료 코드 0, tsc -b와 Vite build 통과. 이후 새 E2E 격리 웹 이미지도 npm ci·build에 성공했다.
- Node Docker runner에서 sh scripts/e2e.sh tests/studio.spec.ts --grep '선택 역할 검토 후': 1 passed (17.6s). 실제 mock API·worker 연동으로 선택 분석 1/5, 선택 버튼 비활성화, 전체 분석 5/5, 기획 원문 이동·current_version 0 유지 확인. 검증 Compose 컨테이너·볼륨·네트워크·이미지 자동 정리.
- 앞선 단독 E2E 필터 tests/studio.spec.ts:159는 테스트 시작 행이 160이라 No tests found. 테스트 통과로 세지 않고 이름 필터로 바로잡아 위 결과를 확인했다.
- Node Docker runner의 make e2e 전체: 120 passed, 1 failed (14.2m). 실패는 실행 시작 시 복사한 이전 studio.spec.ts가 "다섯 역할 검토 시작"을 기다린 45초 시간 초과다. 이 파일은 새 버튼과 선택→전체 흐름으로 수정했고 위 단독 재검증에서 1 passed를 확인했다. 전체를 다시 실행한 결과로 합산하지 않는다. 실패 근거는 Git 제외 PRJ/.research/e2e.qTrR8w9i에 보존한다.
- 계약 검사: PRJ를 읽기 전용으로 마운트한 별도 백엔드 컨테이너에서 APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python /workspace/scripts/check_contracts.py 실행. 종료 코드 0, 4 generated contracts and 4 examples verified.
- git diff --check: 종료 코드 0.
- 최종 정리: 전체 E2E의 컨테이너·볼륨·네트워크·이미지와 임시 Node runner가 제거됐다. docker ps/network ls/volume ls의 해당 이름 필터 결과가 비어 있음을 확인했다. 실패 로그·스크린샷은 Git 제외 .research에 보존하고 실행 설정·실제 서비스는 변경하지 않았다.

## 결과·인계

- PR: [#55](https://github.com/JunSuHeo/kosa_final-public/pull/55), main 대상 일반 PR. 기능 커밋 20d532e를 feat/role-review-prompts-and-selection에 푸시했다.
- 단계별 인계(게시): 공통·역할 MD와 전체·선택 분석 기능, 기존 E2E 보강, 작업 기록·모바일 리뷰 화면을 게시했다. 선택→전체 분석·빌드·계약 검사는 통과했고 전체 백엔드의 변경 범위 밖 10초 제한 실패 3건과 전체 E2E·수정 후 단독 재검증 결과를 명시했다.
- 미확인·남은 작업: 경로 분석 제한의 시간 초과 3건은 이번 변경 범위 밖이며 수정하지 않았다. 실제 모델 평가 품질·배포·병합은 수행하지 않았다. GitHub의 Supabase Preview 검사는 SKIPPED로 완료됐으며 전체 CI 통과로 해석하지 않는다.
- 실제 서비스 배포·유료 모델 호출: 없음.
