# 새 역할이 추가된 DB와의 호환

- 날짜: 2026-11-30 (Asia/Seoul)
- 상태: 완료 (PR 검토 대기)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code — 조사·수정·검증
- 공동 작업의 대표 기록·관련 팀원 기록: [Wireframes 병합 오류 수정](../2026-11-30-wireframes-merge-fix/README.md)
- 요청·목표: 공용 DB에 새 역할의 권한 정보가 먼저 추가돼도 기존 계정의 로그인과 권한 확인을 유지한다.
- 완료 조건: 모르는 역할의 정책 행을 무시하고 기존 정책은 그대로 읽는다.
- 변경 범위: 정책 조회와 테스트. DB migration과 새 역할은 포함하지 않는다.

## 판단·진행 요약

- `read_policy`가 현재 코드에 없는 역할의 행을 읽으면 `KeyError`가 발생했다. 격리 PostgreSQL 테스트로 재현한 뒤 모르는 역할의 행을 건너뛰게 했다.
- 현재 코드에 없는 역할의 **계정**은 이 수정으로도 쓸 수 없다. 모든 앱을 새 역할을 지원하는 버전으로 바꾸기 전에는 그런 계정을 만들지 않는다.
- `main`의 web 빌드를 복구하려고 기존 Wireframes 수정 커밋을 함께 넣었다.

## 변경 파일

- `PRJ/backend/app/accounts.py`, `PRJ/backend/tests/test_role_policy_compat.py`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | 격리 PostgreSQL에서 새 테스트 (수정 전) | 실패 | `KeyError: 'FUTURE_ROLE'` 재현 |
| PRJ/ | 격리 PostgreSQL backend 전체 (수정 후) | 통과 | 113개. 기존 경고 1개 |
| PRJ/frontend/ | `npm ci && npm run build` | 통과 | 종료 코드 0 |
| PRJ/ | `sh scripts/e2e.sh` | 실패 | 80개 통과, 1개 실패. 격리 DB/Auth·mock AI. `users.spec.ts:233`은 이번 수정이 없던 이전 검사에서도 실패했다. 이번 PR에서는 고치지 않음 |

API 계약은 바뀌지 않아 계약 검사는 실행하지 않았다. 실제 Supabase는 변경하지 않았고, 실제 Supabase에서 검증하지도 않았다.
