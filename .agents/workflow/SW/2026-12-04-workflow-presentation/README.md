# Workflow 발표 자료 작성

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex 단일 에이전트, 자료 조사·Markdown 작성·정적 확인
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 첨부 `mini_project_week3.txt`의 모든 조건을 다루는 간결한 발표 자료를 `workflow/presentation.md`에 작성한다.
- 완료 조건: 과제의 10개 조건을 빠짐없이 설명하고, 현재 소스·설정에 근거한 흐름·테스트·적용 상태를 제시하며, 상대 링크와 변경 범위를 확인한다.
- 변경 범위: 발표 문서, 이 작업 기록, SW 작업 목록

## 읽은 근거

- 루트 `AGENTS.md`, `.agent-local.md`, `.agents/workflow/README.md`, `PRJ/AGENTS.md`, `PRJ/rules/project.md`
- 첨부 `mini_project_week3.txt`
- `workflow/README.md`, `workflow/specs/requirements.md`, `workflow/specs/architecture.md`
- `workflow/runtime/README.md`, `workflow/runtime/ISSUE_APPROVAL.md`, `workflow/runtime/PUBLISHING.md`
- 프로젝트 설정, Issue·생성·검증·게시 소스와 관련 테스트, Actions 진입점, 계산기 데모
- 스킬: `caveman`(대화에 적용), `hive-images`(명시된 지침 확인; Markdown 요청으로 이미지 생성 없음)

## 계획

1. 첨부 조건과 현재 구현을 대조한다. 확인: 문서·설정·소스·테스트의 근거.
2. 발표용 Markdown을 작성한다. 확인: 10개 조건 대응표와 짧은 단계별 설명.
3. 링크·내용·변경 범위를 확인한다. 확인: 로컬 경로 존재와 Git diff.

## 판단·진행 요약

- 확인한 사실: 담당자는 로컬 설정의 SW다. 기존 작업에서 변경된 `.agents/skills/playwright/scripts/playwright_cli.sh`가 있다.
- 선택과 이유: 현재 구현을 발표 기준으로 삼고, 과거 설계안이나 테스트 코드의 존재를 현재 실행 성공으로 표현하지 않는다.
- 문서 불일치: `workflow/README.md`는 Issue 연동을 별도 비공개 저장소에서 구성한다고 설명하지만 현재 체크아웃에 `.github/workflows/issue-approval.yml`이 존재한다. 발표는 진입점 존재와 실제 운영 확인을 구분한다.
- 추가 불일치: 계산기 README의 `prj.json` 데모 매핑 설명과 런타임 README의 Linux/WSL 한정 설명은 현재 프로젝트 설정 및 macOS preflight 테스트와 다르다. 발표는 현재 설정·Actions 진입점·테스트 코드를 기준으로 작성했다. 기존 안내의 수정은 요청 범위에 포함하지 않았다.
- 정책 구분: 요구사항 문서의 실패 시 Draft 원칙과 달리 현재 PRJ 설정은 실패한 일반 PR 게시를 허용한다. 발표에서 현재 예외 정책과 브랜치 보호 미요구를 명시했다.
- 성과 근거: 2026-11-17 데모의 실제 Codex 실행·Unit 4개·CLI E2E 4개 통과는 기존 런타임 README의 날짜가 있는 기록으로 인용했다. 현재 재실행 결과로 표현하지 않았다.
- 실패·대안: Windows Git의 최초 상태 조회가 dubious ownership으로 실패했다. 전역 설정 변경 없이 명령별 `safe.directory`로 조회했다.

## 변경 파일

- `workflow/presentation.md`: 8개 발표 주제, 과제 조건 10개 대응표, 전체 흐름, 승인 방식, 구조·재사용, 테스트 정책, PRJ 적용·기존 성과, 시연 예시와 참고 링크
- 이 작업 README: 계획·근거·검증·인계 기록
- `.agents/workflow/SW/README.md`: 작업 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | 첨부·관련 문서·설정 읽기, 파일 목록과 Git 상태 조회 | 완료 | 읽기 전용 조사. 기존 변경을 확인했다. |
| 저장소 루트 | PowerShell로 과제 대응표 행 수·Markdown 상대 링크·끝 공백 확인 | 통과 | 조건 10개, 링크 10개 모두 확인. 171행이며 끝 공백 없음. |
| 저장소 루트 | 명령별 safe.directory를 지정한 `git status --short`, `git diff --check` | 통과 | 종료 코드 0. 발표·작업 기록·SW 목록만 추가 변경. 기존 playwright 스크립트 변경 보존. |
| 저장소 루트 | 제품·Workflow 실행 테스트 | 미실행 | 문서 전용 작업. 기존 실행 결과를 새 통과 결과로 인용하지 않는다. |

## 결과·인계

- 완료 내용: 요청한 `workflow/presentation.md` 작성과 정적 확인 완료. 지정한 과제 조건을 모두 담고 현재 적용 범위·한계를 명시했다.
- 미확인·남은 작업: 자료 작성에 남은 작업 없음. 실제 발표 전 GitHub runner 운영·PRJ 실 PR·병합 사례 및 처리 지표를 확인하면 성과 근거를 보강할 수 있다. 현재 운영 상태는 조회하지 않았고 제품·Workflow·Codex 실행은 수행하지 않았다.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음

## 2026-12-05 청중용 발표 자료로 수정

- 상태: 완료
- 요청·목표: 발표 중 청중에게 직접 보여주는 자료라는 사용자의 의도에 맞게 같은 Markdown을 수정한다.
- 완료 조건: 실행 명령·작성 과정 설명을 제거하고, 짧은 핵심 문장·흐름도·표로 구성하되 첨부 조건 10개와 현재 적용·검증 범위를 유지한다.
- 계획: 기존 문서·첨부·기록 확인, 청중용 슬라이드 구성으로 수정, 조건 누락·상대 링크·변경 범위 정적 확인.
- 판단: 기존 자료는 운영·시연 준비 안내가 섞여 발표자 참고 문서에 가까웠다. 기존에 확인한 구현 사실과 날짜가 있는 성과 근거는 유지한다.
- 변경 범위: `workflow/presentation.md`, 이 후속 작업 기록.
- 변경 결과: 표지와 10개 발표 주제로 재구성했다. 과제 점검표·설치와 CLI 실행 안내·작성 과정 설명을 제거하고, 짧은 핵심 문장·흐름도·표로 설명했다. Issue·PR·spec-first의 의미, 승인 방식, 검사·게시 정책, 재사용 구조, 최종 프로젝트 연결·성과·시연 예시는 유지했다.
- 정적 검증: PowerShell로 발표 주제 10개, 상대 링크 1개 존재, 끝 공백 없음, 발표자용 실행 안내 없음 확인. 첨부 조건 10개를 문구와 내용으로 대조해 누락 없음 확인. 문서는 153행이다. `git diff --check` 종료 코드 0.
- 미실행: 서비스·Workflow·Codex·브라우저 실행. 기존 날짜가 있는 데모 성과를 현재 실행 결과로 표현하지 않았다.
- 인계: 청중에게 직접 보여줄 Markdown 수정 완료. 실제 PRJ 병합 실적과 운영 지표는 후속 확인 항목으로 남긴다.

## 2026-12-05 실행 환경·Codex 제공자 설명 추가

- 상태: 완료
- 요청·목표: 시연 예시를 삭제하고, macOS GitHub Actions Runner 구성 및 사용자가 제공한 AI Workspace Codex 등록 설정을 발표 자료에 추가한다.
- 완료 조건: 시연 예시 없음, macOS self-hosted Runner 명시, 제공받은 TOML 원문 일치, 연속된 발표 번호·상대 링크 확인.
- 계획: 현재 발표·Actions 진입점·Codex 어댑터 확인, 요청한 세 부분 수정, 정적 확인·인계 기록.
- 확인한 사실: Actions의 실행 라벨은 self-hosted/macOS/ARM64/workflow-isolated다. 어댑터는 Codex 사용자 설정을 사용하며 프로젝트의 모델 값을 `--model`로 전달하고, AI Workspace 인증 환경변수를 Codex 프로세스에 전달한다.
- 결정: 제공자 설정은 사용자가 제시한 원문을 그대로 싣는다. 실제 Codex 설정 파일·인증 값·실행 환경은 변경하거나 조회하지 않는다.
- 변경 범위: `workflow/presentation.md`, 이 후속 기록.
- 변경 결과: 계산기 시연 예시를 삭제하고, 공통 엔진 설명에 macOS ARM64 self-hosted Runner 구성을 추가했다. AI Workspace 제공자 등록을 8번 주제로 추가해 사용자 TOML 원문·Responses API·인증 환경변수·프로젝트 모델 지정 관계를 설명했다. 최종 프로젝트 성과를 9번으로 조정했다.
- 정적 검증: 시연 예시·뺄셈 문구 삭제, macOS Runner 문구, 제공받은 TOML 원문 완전 일치, 발표 번호 1~10 연속, 상대 링크 1개 존재, 끝 공백 없음 확인. `git diff --check` 종료 코드 0.
- 미실행: Codex·제공자 API·GitHub Actions·서비스 실행. 문서 작성만 수행했으며 실제 설정·인증·런타임 코드는 이번 수정에서 변경하지 않았다.
- 인계: 요청한 세 가지 발표 문서 수정 완료.

## PR 인계

- [PR #58](https://github.com/JunSuHeo/kosa_final-public/pull/58)에 한국어 작성 지침과 함께 제출했다. 게시 결과는 [PR 작업 기록](../2026-12-05-workflow-pr/README.md)을 따른다.
