# 초안 이후 AI 수정 요청 횟수 제한 제거

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(테스트 미실행)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude, 백엔드 검증·프런트엔드 입력 상태·테스트 기대값·문서
- 공동 작업의 대표 기록·관련 팀원 기록: 원래 제한을 넣은 [SW 2026-12-06 초안 이후 AI 수정 1회 제한](../../SW/2026-12-06-single-draft-revision/README.md)
- 요청·목표: 초안 이후 AI가 같은 추가 질문을 반복하지 않게 한 단일 revise 단계는 유지하고, 프로젝트당 1회 횟수 제한만 제거한다.
- 완료 조건: 수정안 저장 뒤에도 미확정 초안 또는 현업 확인본이 있으면 `revise`를 계속 요청할 수 있다. 초안 이후 `generate`/`discuss`/`repair` 409, 진행 중 작업·base_version·base_proposal 오래됨 409는 유지한다. 문서·테스트 기대값이 새 동작과 맞다.
- 변경 범위: `PRJ/backend/app/main.py`, `PRJ/frontend/src/{App,Chat}.tsx`, 테스트 4개, `PRJ/` 문서

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/{project,backend,frontend}.md
- 커밋 e170328(PR #71), SW 작업 기록, `main.py` 작업 생성 검증, `draft_revision.py`, `Chat.tsx`, `App.tsx`

## 계획

1. 한도 분기(409)와 프런트 `revisionUsed` 제거 → 정적 확인
2. 테스트 기대값 갱신 → 테스트 의도 확인
3. 문서의 1회 제한 서술 갱신 → `rg`로 잔여 서술 확인

## 판단·진행 요약

- 원래 의도: 초안 이후 AI가 같은 추가 질문을 되풀이하는 것을 막는 것. 그 수단은 초안 이후 `revise`를 정책 질문·의미 검토·자동 보정 없는 `revision.v1`/`v2` 단일 단계로 돌리는 것이며, 1회 한도는 그 위에 더한 제한이었다.
- 결정(사용자): 질문 반복 방지는 유지하고 횟수 제한만 제거한다. 초안 이후 AI 수정을 계속 요청할 수 있어야 한다.
- 유지: `draft_revision.state()`와 `ai_revision.used`(Chat의 "수정안이 준비됐어요" 라벨이 사용). 초안 이후 `generate`/`discuss`/`repair` 409, 진행 중 작업 409, base_version·base_proposal 오래됨 409.
- 테스트 판단: `test_business_planning`의 "승인 후 추가 수정"은 한도 때문에 409였으므로 201로 바꿨다. 그 앞의 오래된 base_proposal 요청은 "초안이 변경되었습니다" 409가 남아 그대로 둔다. `test_draft_checklist`의 `used` 단언과 `workflow-review`·`business-journey`의 `used` 단언은 필드 유지로 여전히 맞다. `studio.spec`은 수정 뒤 입력 `toBeEnabled`로 바꿨다(거절해 초안이 없어진 뒤의 `toBeDisabled`는 기준 초안 없음 때문이라 유지). `pdf-planning.spec`은 마지막 "추가 요청 차단"을 "버튼 존재·PDF 선택 활성"으로 뒤집었다.

## 변경 파일

- PRJ/backend/app/main.py: "AI 수정안 1회를 이미 사용" 409 분기 삭제
- PRJ/frontend/src/App.tsx: `canRequestRevision = afterDraft && hasDraftBasis`, 미사용 `revisionUsed` 제거
- PRJ/frontend/src/Chat.tsx: 안내 문구에서 횟수 언급 제거, 입력 비활성 placeholder의 "1회 사용" 분기 제거
- PRJ/backend/tests/test_business_planning.py, PRJ/frontend/tests/{studio,pdf-planning}.spec.ts: 기대값 갱신
- PRJ/docs/spec/{README,native-ui,repository-native-ui}.md, PRJ/docs/{planning-simulation,pdf-planning}.md, PRJ/rules/{project,backend,frontend}.md, PRJ/README.md, PRJ/scripts/paid_metrics.py(docstring): 1회 제한 서술 갱신
- 수정하지 않음: PRJ/prompts/ 고정 프롬프트, docs/verification.md·과거 workflow 기록

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | pytest, Playwright, e2e | 미실행 | 2026-12-09 사용자 지시로 테스트 실행 금지 |
| PRJ/ | `python -m py_compile` 변경 파이썬 파일 | 통과(main.py, test_business_planning.py, paid_metrics.py) | 정적 확인 |
| PRJ/frontend | `npx tsc --noEmit -p .` | 통과(종료 코드 0, 출력 없음) | 정적 확인 |
| 저장소 루트 | `git diff --check` | 통과(종료 코드 0) | 정적 확인 |

## 결과·인계

- 완료 내용: 위 변경. 동작 변경은 `main.py` 한 분기와 프런트 입력 가능 조건이다.
- 미확인·남은 작업: 백엔드·Playwright 테스트 전부 미실행이다. 테스트가 가능한 날 `test_business_planning.py`, `test_draft_checklist.py`, `studio.spec.ts`, `pdf-planning.spec.ts`를 격리 환경에서 실행해 확인한다. 반복 수정이 무한히 쌓이는 것에 대한 별도 상한은 두지 않았다.
