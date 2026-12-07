# 발표 자료에 GitHub Runner 등록 추가

- 날짜: 2027-01-26 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex, 문서 수정과 정적 확인
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 발표 자료 8번에 GitHub Runner의 운영체제와 라벨을 추가한다.
- 완료 조건: 8번에 OS와 라벨이 Actions 설정과 일치하고 기존 8·9번이 9·10번으로 이어진다.
- 변경 범위: `workflow/presentation.md`, 이 작업 기록, SW 작업 목록

## 읽은 근거

- `workflow/presentation.md`, `workflow/specs/github_runner.md`, `.github/workflows/issue-approval.yml`

## 계획

1. Runner 등록 항목을 추가하고 이후 번호를 조정한다.
2. 제목 번호, 라벨, 상대 링크와 문서 변경 범위를 확인한다.

## 변경·검증·인계

- 8번에 macOS ARM64와 Runner 라벨 4개를 추가했다. 기존 두 항목은 제목 번호만 9·10번으로 조정했다.
- 제목 1~10번 연속, Actions `runs-on`과의 라벨 일치, 발표 문서의 상대 링크를 정적으로 확인했다. 추적 중인 문서의 `git diff --check`는 종료 코드 0이었다.
- 문서만 변경했다. 실제 Runner 상태 조회와 Actions 실행은 하지 않았다. 남은 문서 작업은 없다.

## 후속 요청: 라벨 설명

- 목표·완료 조건: 8번에 라벨의 뜻과 작업 배정 방식을 짧게 설명한다.
- 계획: 발표 문구를 추가하고 `runs-on` 설정 및 변경 범위와 대조한다.
- 결과·인계: 라벨을 Runner를 고르는 이름표로 설명하고, 요구 라벨을 모두 가진 Runner에만 작업을 배정한다고 덧붙였다. `runs-on`과 대조했고 `git diff --check`를 통과했다. 실행 검증은 하지 않았다.
