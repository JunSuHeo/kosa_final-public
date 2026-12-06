# 새 역할이 추가된 DB와의 호환 (PR #39 백엔드 수정 이식)

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료 (push까지, PR 미생성)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code — 이식·검증
- 공동 작업의 대표 기록·관련 팀원 기록: 원본 PR #39(`fix/ignore-unknown-role-policies`)의 2026-11-30-role-policy-compat 기록
- 요청·목표: PR #39에서 백엔드 수정만 현재 main 위로 옮긴다.
- 완료 조건: 새 테스트가 수정 전 KeyError로 실패하고 수정 후 통과하며, backend 전체 테스트가 통과한다.
- 변경 범위: `PRJ/backend/app/accounts.py`, `PRJ/backend/tests/test_role_policy_compat.py`.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md, PRJ/README.md
- merge-base 7f48736...origin/fix/ignore-unknown-role-policies의 diff

## 계획

1. main에서 fix/role-policy-compat 생성 → 확인: 브랜치 전환
2. 테스트만 먼저 추가 → 확인: KeyError 실패
3. accounts.py 수정 → 확인: 새 테스트·전체 통과

## 판단·진행 요약

- 확인한 사실: PR #39의 프런트엔드 변경은 main에 이미 있다. 백엔드 두 파일만 필요하다.
- 선택과 이유: 두 파일의 diff만 적용했다. PR의 PRJ/rules/frontend.md 변경은 프런트엔드 `--wire-scale` 설명이라 이 작업 범위가 아니므로 옮기지 않았다. 백엔드 규칙 문서에 관련 설명 변경은 PR에 없었다.
- 한계: 현재 코드에 없는 역할의 계정은 이 수정으로도 쓸 수 없다.

## 변경 파일

- PRJ/backend/app/accounts.py: read_policy가 코드에 없는 역할의 행을 건너뜀
- PRJ/backend/tests/test_role_policy_compat.py: 회귀 테스트 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -p kosa-rp-red --profile test run --build --rm test uv run --frozen pytest -q tests/test_role_policy_compat.py` (수정 전) | 실패(예상대로) | KeyError: 'FUTURE_ROLE' |
| PRJ/ | `docker compose -p kosa-rp-green --profile test run --build --rm test` (수정 후) | 통과 | 574 passed, 4 skipped, 경고 1개 |
| PRJ/ | 격리 프로젝트 `down --rmi local -v` | 정리 완료 | 서비스 컨테이너·DB·.env 미접촉 |

프런트엔드·e2e는 미실행(변경 없음). 유료 모델 호출 없음(AI_MODE=mock).

## 인계

- PR 미생성. 메인 세션이 JS/README.md에 링크하고 PR을 만든다.
