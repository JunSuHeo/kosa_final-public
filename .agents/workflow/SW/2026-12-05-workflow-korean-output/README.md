# Workflow 코딩·PR 작성 언어를 한국어로 통일

- 날짜: 2026-12-05 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex 단일 에이전트, 지침·PR 생성 문구·검증·기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 승인 후 AI 코딩과 PR 게시에서 사람이 읽는 설명을 한국어로 작성하도록 지침을 추가한다.
- 완료 조건: 수동·승인 Issue 코딩 프롬프트에 한국어 규칙이 전달되고, PR 제목·본문·자동 커밋 설명이 한국어로 작성되며 기술 식별자·원문 요청·진단 근거는 보존된다. 관련 Mock 테스트를 통과한다.
- 변경 범위: `workflow/runtime/`의 코딩 지침·PR 문구·관련 테스트·안내, 요구사항 문서, 작업 기록·SW 목록

## 읽은 근거

- 루트 AGENTS.md, `.agent-local.md`, `.agents/workflow/README.md`, `PRJ/AGENTS.md`, `PRJ/rules/project.md`
- `workflow/specs/requirements.md`, `workflow/runtime/README.md`, `workflow/runtime/PUBLISHING.md`
- `workflow/runtime/run.py`, `publish.py`, `issue_workflow.py`
- `workflow/runtime/tests/test_run.py`, `test_publish.py`, `test_issue_workflow.py`, `test_orchestrator.py`
- 기존 caveman 지침 적용. 명시된 hive-images는 이미지 요청이 없어 생성하지 않는다.

## 계획

1. 프롬프트와 PR 문구의 생성 경로를 확인한다. 확인: 소스·기존 테스트.
2. 코딩 지침과 PR·커밋 설명을 한국어로 수정하고 안내에 반영한다. 확인: 기술 값·원문 보존, 승인·게시 정책 유지.
3. 관련 Mock 테스트와 diff 확인을 수행한다. 확인: 실제 Codex·GitHub·제품 DB 호출 없이 통과.

## 판단·진행 요약

- 분석 프롬프트에는 한국어 규칙이 있으나 승인 후 사용하는 공통 코딩 프롬프트에는 없다. PR 본문과 자동 커밋 설명은 게시 코드에서 영어로 생성된다.
- 승인된 계획의 한국어 목적을 PR 제목에 우선 사용한다. 한국어 설명이 없는 입력은 한국어 기본 제목으로 표시하고 원문 요청은 본문에 보존한다. 별도 번역 모델 호출이나 설정 확장은 추가하지 않는다.
- 파일 경로·명령·API·상태 값·요청 원문·진단 원문은 변경하지 않는다. 코드 주석과 문서의 새 설명은 한국어 지침 대상이며 무관한 기존 문장을 일괄 번역하지 않는다.
- 기존 미커밋 변경: playwright 스크립트, SW 작업 목록, 발표 문서·기록. 기존 내용을 보존한다.

## 변경 파일

- `workflow/runtime/run.py`: 수동·승인 Issue 코딩 프롬프트에 한국어 작성 및 기술 값·원문 보존 지침 추가
- `workflow/runtime/publish.py`: 승인된 한국어 계획 목적 우선 제목, 한국어 기본 제목·본문 안내·변경 구분·자동 커밋 설명 적용
- `workflow/runtime/tests/test_run.py`, `test_issue_workflow.py`: 실제 전달 프롬프트의 한국어 지침 확인
- `workflow/runtime/tests/test_publish.py`: 한국어 제목·본문·커밋, 원문 보존, 실패 상태 유지 확인
- `workflow/specs/requirements.md`, `workflow/runtime/README.md`, `PUBLISHING.md`: 작성 언어와 제목·원문 보존 규칙 명시
- `.agents/workflow/SW/README.md`, 이 작업 기록: 작업 연결·검증·인계 기록

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | 관련 문서·프롬프트·PR 생성 경로 확인 | 완료 | 읽기 전용 조사 |
| WSL `/root/work/kosa_final-public` | `python3 -B -m unittest workflow.runtime.tests.test_run workflow.runtime.tests.test_publish workflow.runtime.tests.test_orchestrator workflow.runtime.tests.test_issue_workflow` | 통과 | Python 3.14.4, 173개, 9.732초, 종료 코드 0. Mock 및 임시 로컬 Git fixture 사용. |
| 저장소 루트 | `git diff --check`, 관련 파일 diff 확인 | 통과 | 종료 코드 0. 기존 발표·playwright 변경 보존, 실행 설정·모델·DB·승인·게시 정책 변경 없음. |

## 결과·인계

- 완료 내용: 승인 후 코딩 지침과 자동 PR·커밋 설명의 한국어 규칙 반영, 관련 Mock 테스트 173개 통과.
- 미확인·남은 작업: 구현에 남은 작업 없음. 실제 Codex의 한국어 준수와 실제 GitHub 게시를 실행하지 않았다. Actions는 신뢰된 기준 브랜치를 읽으므로 자동 실행에 적용하려면 이 변경을 기준 브랜치에 반영해야 한다. 현재 작업에서는 commit·push·PR 생성·병합·서비스 재시작을 수행하지 않았다.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음

## PR 인계

- [PR #58](https://github.com/JunSuHeo/kosa_final-public/pull/58)에 발표 자료와 함께 제출했다. 게시 결과는 [PR 작업 기록](../2026-12-05-workflow-pr/README.md)을 따른다.
