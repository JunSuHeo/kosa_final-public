# 발표 자료의 spec-first 설명 보강

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW
- 참여 AI 에이전트·담당 범위: Codex, 발표 문구 작성과 확인
- 요청·목표: `workflow/presentation.md`에 현재 워크플로의 spec-first 적용 방식 정리
- 완료 조건: 명세 확인, 계획 승인, 계약 변경 시 문서 갱신, 자동 검사 범위를 실제 구현과 일치하게 설명
- 변경 범위: 발표 자료 4절과 SW 작업 기록

## 계획

1. Issue 분석·승인과 구현 전 문서 확인을 설정 및 런타임과 대조한다.
2. 4절을 보강하고 링크와 변경 범위를 확인한다.

## 근거와 변경

- `workflow/config/projects/prj.json`, `workflow/runtime/issue_workflow.py`, `workflow/runtime/run.py`에서 기준 문서 제공, 읽기 전용 분석, 계획 승인, 구현 프롬프트를 확인했다.
- `workflow/specs/requirements.md`의 명세 갱신 규칙과 `workflow/runtime/test_runner.py`의 검증 범위를 대조했다.
- `workflow/presentation.md` 4절에 명세 확인부터 PR 리뷰까지의 순서와 자동화 범위를 정리했다. 기존 Runner 항목은 보존했다.

## 검증·인계

- 저장소 루트에서 `git diff --check` 통과. 추가한 링크 대상과 명세 관리 규칙 제목을 확인했다.
- 문서만 변경했다. 워크플로 실행과 테스트는 수행하지 않았다. 후속 작업 없음.

## 후속 보강

- `workflow/README.md`의 `/plan` 절차와 `workflow/runtime/run.py`의 승인된 결정 적용 지침을 근거로, 댓글로 명세 변경을 계획에 반영하고 승인 후 실행 단계에서 문서를 갱신하는 흐름을 4절에 추가했다.
