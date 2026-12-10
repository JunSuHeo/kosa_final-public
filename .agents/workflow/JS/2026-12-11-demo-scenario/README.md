# 시연 시나리오 보강 (2026-12-11, JS)

## 목표
JS의 발표 시연 시나리오(현업 hjs: 업무 시작 → 방식 선택 → 업무 초안 → 내용 확인에서 빈 값 질문 답 → 현업 확정 / 개발자 developer1: 전체 역할 분석 → IT 최종 확정 → 다운로드)가 사람 손 없이 매번 끝까지 진행되고 응답이 빠르게 나오도록 한다.
- 완료 조건: 격리 스택에서 live 모델로 전 단계 연속 성공, 답이 확정본 정책에 반영, 관련 mock 테스트 통과.
- 범위: 별도 worktree `kosa_final-public-demo-scenario`, 브랜치 `js/demo-scenario-2026-12-11`. main·운영 중인 시연 스택·DB는 건드리지 않음. 적용 여부는 JS가 결정.

## 확인한 문제(live, gpt-6-luna)
1. 첫 답에서 방식 선택지가 나오지 않고 모델이 바로 열 추가로 정함.
2. 내용 확인 질문이 "실제 이름도 표시?" 등으로 나오고 빈 값 표시 질문이 안 나옴. 가끔 "열 위치" 질문이 추가로 나와 확정이 막힘.
3. 현업 확정 차단: 모의 표 체크박스 값 "□"(boolean 형식 오류), 모의 검수 연결 누락, 구현 계획의 존재하지 않는 근거 ID(모델 환각).
4. 선택한 답이 확정본에 반영되지 않고 메모로만 남아 IT 단계에서 같은 질문을 다시 함(카드에 계획 gap·의미 검토 지적이 함께 묶이거나, 확정한 정책에 trace가 없어 새 차단이 생김).
5. IT 최종 확정이 "현업에서 답할 질문 N건"으로 막힘.

## 변경
- 프롬프트: `prompts/business-readiness.md`(방식 선택지), `generation.py`(v15 policy_extract/check: 새 열 빈 값 표시를 미정 정책으로, 열 위치는 맨 뒤 확정), `business_review.py`(빈 값 질문 포함, 출처·위치 미질문).
- `planning.normalize_checkboxes` + worker 구조 보정에서 호출(체크 글리프 → boolean).
- `simulation_recovery.downgrade_broken_simulation`: 막는 지적이 모의 검수뿐이면 해당 시나리오를 "실제 화면 확인"으로 바꾸고 모델 보정을 생략(로그 `draft_simulation_downgraded`).
- `source_review.prune_unknown_evidence`: 구현 계획의 없는 근거 ID 제거, 근거 없는 적용 범위는 unverified(경고).
- `draft_checklist._writable/_write`: 정책·가정 멤버가 있는 카드는 같은 카드의 계획 gap(삭제)·의미 검토 지적(답으로 해결)과 함께 반영. 확정한 정책에 trace가 없으면 같은 카드/사용자 정책의 trace를 빌려 연결(`_link`).
- `spec_workflow` 발행 + `HandoffReview.tsx`: IT 최종 확정은 변경 요청만 막고, 남은 현업 질문은 "IT 최종 확정 시 추천안으로 정리한 현업 질문" 절에 추천안으로 기록 후 확정. **같은 날 앞선 결정("현업 질문은 자동 답하지 않음")을 뒤집는 변경이므로 JS 판단 필요.**
- 문서: `PRJ/rules/backend.md`, `PRJ/rules/frontend.md`, `PRJ/docs/spec/README.md`.

## 검증
| 항목 | 방식 | 결과 |
| --- | --- | --- |
| 관련 백엔드 테스트 8파일 | mock, 격리 compose | 117 pass, 1 fail(기존 실패 `test_semantic_blocker_repair_once_and_approval_cannot_bypass`, 2단계 승인 규칙 이전 기대값) |
| 프런트 타입 검사 | `npx tsc -b --noEmit`(에이전트 A 시점) | 통과 |
| 전체 `make test` | 변경 전 기준선만 실행: 기존 실패 5건 | 변경 후 전체는 미실행 |
| 시나리오 전 단계 | live, Playwright, 격리 스택 | 최종 빌드에서 3/3 성공(b11~b13), 확정본 미정 정책 0·메모 0, 다운로드 문서에 "빈 칸으로 표시" 확정 정책 포함 |

최종 3회 시간(초): 시작→첫 답 4.8~14.4 / 선택 답→준비 5.5 / 상세 기획 클릭→초안 표시 19~24 / 초안→내용 확인 준비 27~62(보정이 돌면 길어짐) / 현업 확정 0.3 / 전체 역할 분석→최종 확정 가능 24~28 / 최종 확정 0.2~0.3.
- 20초 목표 미달 구간: 초안 표시(약 20~24초), 초안 이후 질문 준비(보정 없으면 ~30초, 보정 시 ~60초).
- 중간 실패 이력: b6(근거 ID 환각으로 확정 막힘), b8(열 위치 질문 추가), b9(카드에 의미 검토 지적 혼합) → 각각 위 변경으로 수정 후 재측정.
- 비용: 격리 스택 live 시나리오 약 20회. 정확한 금액은 집계하지 않음(호출당 단가 기준 추정 수 US$ 이하).

## 실행 방법
```
cd ~/Desktop/vscode/prj/kosa_final-public-demo-scenario/PRJ
NATIVE_UI_URL=http://localhost:5291 UI_RUNTIME_URL=http://127.0.0.1:5290 make up
```
- 웹 http://127.0.0.1:5280, API 8114, compose 프로젝트 `planning-studio-scn`, DB 컨테이너 `studio-scn-db`(127.0.0.1:54400, 시연 DB 복사본). `.env.supabase`는 gitignore된 로컬 파일.
- 정리: `docker compose -p planning-studio-scn down`, `docker rm -f studio-scn-db`(볼륨 `studio-scn-db`, `planning-studio-scn_studio-native-ui` 삭제는 선택).

## 남은 작업
- 초안 표시·질문 준비를 20초 안으로 더 줄이려면 단계 병렬화가 필요(위험해 이번엔 안 함).
- 변경 후 전체 `make test` 미실행.
- 기존 실패 테스트 1건 기대값 갱신 여부 결정.
