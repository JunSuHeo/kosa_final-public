# 한 화면에 입력란과 표 열을 함께 추가하는 결정 허용

- 날짜: 2026-12-10 (Asia/Seoul)
- 상태: 완료 (커밋·push 전, JS 확인 대기)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·mock/격리 테스트). 실제 모델 검증은 별도 진행.
- 공동 작업의 대표 기록·관련 팀원 기록: 제약 도입 기록 SY 4e92326(2026-12-09, 원본 생산계획 표 보존)
- 요청·목표: "생산계획등록 화면에 생산완료예정일 입력기능 + 등록 품목표·생산계획 목록에 컬럼 추가" 업무 대화가 `readiness.screens.0: 표에 추가할 열은 다른 시안 변경과 구분…` 형식 오류로 실패하는 문제 수정.
- 완료 조건: 실패 job과 같은 모양의 readiness가 수정 전 실패·수정 후 통과하는 pytest, 나눠 보낸 기존 화면 결정 병합 테스트, 상세 기획 검증(native_ui.issues·verify_screens) 통과 테스트, 관련 문서 갱신.
- 변경 범위: PRJ/backend(business_readiness, native_ui, pdf_capture, generation 지침 문구), PRJ/prompts/business-readiness.md, PRJ/frontend/src/Wireframes.tsx, rules·spec 문서.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·frontend.md(grid_preview 부분)·infra.md(테스트·대기열 배포)
- 커밋 4e92326 diff, `business_readiness.py`, `native_ui.py`, `worker.py`(original_grids·형식 재시도), `generation.py`, `mes_grid_preview.py`, `pdf_capture.py`, `ui-runtime/pdf-capture.mjs`, `Wireframes.tsx`, `SourceUiFrame.tsx`, `ui-runtime/mes-grid-preview.js`

## 계획

1. 재현 테스트 작성 → 수정 전 실패 확인
2. `ScreenDecision`·`native_ui.issues` 제약 완화, `check`에서 기존 화면 결정 병합 → 테스트 통과
3. 이 조합이 지나는 경로(verify_screens, worker original_grids, mock_bind_screens, PDF, 웹 미리보기) 확인·보정
4. 지침·문서 갱신, 관련 테스트 파일·프런트 빌드

## 판단·진행 요약

- 확인한 사실: 제약은 `ScreenDecision.check_kind`(grid 열 + preview_inputs/native_changes 금지)와 `native_ui.issues`(preview_inputs + grid_preview_block_id 금지) 두 곳. `verify_screens`, `worker` original_grids/`preserve_headers`, `mock_bind_screens`, 웹 카드·상세(원본 보기는 입력란·변경 제거, 변경 후 보기는 `grid_preview=1` 원본 + 바깥 입력란)는 이미 조합을 처리함.
- 선택과 이유:
  - 각 목록 안 중복만 금지(입력란·열 이름이 같아도 허용).
  - 병합은 `business_readiness.check`에서 `Readiness` 검증 직후·화면 확인 루프 전(`merge_existing`). 같은 잘못된 source_screen_id로 나뉜 결정도 하나로 합쳐져 확인된 화면 대체 규칙(같은 종류 결정 1개)에 들어간다. 합친 목록 중복은 `ScreenDecision` 재검증의 ValidationError로 기존처럼 실패. derived는 합치지 않음.
  - PDF 변경 전 이미지: grid 화면의 before가 `preview_inputs`를 남겨 새 입력란을 보이던 문제를 제거. 변경 후 이미지는 블록 시안(WirePage)이라 입력란이 빠질 수 있어 WirePage가 grid 시안일 때 같은 이름 입력 블록이 없는 `preview_inputs`를 시안 아래에 표시.
  - prompt_version: 상향하지 않음. 근거: (1) 변경은 검증 완화와 지침 문구 추가로, 기존 v9~v12 job·저장 결과가 모두 계속 유효하다. (2) discuss 결과는 readiness screens를 저장하지 않고, 상세 기획의 readiness는 같은 job 안에서 다시 검증된다. (3) `business-readiness.md`는 버전별 파일이 아니라 v9/v11/v10/v12가 공유하며, 4e92326의 버전 상향은 새 필드(grid_preview_columns)를 모르는 구 worker를 대기열에서 분리하기 위한 것이었다. 이번에는 스키마 필드가 늘지 않았다. 실패한 v11 job은 재시도 시 새 검증으로 처리된다.
- 실패·대안·범위 변경: mock_readiness가 이 조합을 내도록 바꾸지 않음(요청 범위 밖). E2E 미실행.

## 변경 파일

- PRJ/backend/app/business_readiness.py: `check_kind` 완화(열 목록 중복만 금지), `merge_existing` 추가, `check`에서 호출
- PRJ/backend/app/native_ui.py: preview_inputs 검증에서 grid_preview_block_id 배제 조건 제거
- PRJ/backend/app/pdf_capture.py: grid 화면 변경 전 이미지에서 preview_inputs 제거
- PRJ/backend/app/generation.py: 상세 기획 지침(입력란+열 함께 반영), 대화 형식 보정 지침(한 화면 변경은 결정 하나)
- PRJ/prompts/business-readiness.md: 표 열만일 때만 다른 목록 비움, 한 화면 결정 하나 규칙
- PRJ/frontend/src/Wireframes.tsx: grid 블록 시안에 preview_inputs 표시
- PRJ/backend/tests/test_business_readiness.py: 재현·병합·상세 검증·worker 경로·PDF before 테스트 5개
- PRJ/rules/backend.md, PRJ/rules/frontend.md, PRJ/docs/spec/repository-native-ui.md: 동작 설명

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `STUDIO_COMPOSE_PROJECT=gridinput-test docker compose -p gridinput-test --profile test run --build --rm test uv run --frozen pytest -q <새 테스트 4개>` (수정 전) | 4 실패 | 재현 확인. PDF 테스트는 pdf_capture 수정만 되돌려 실패 확인 |
| PRJ/ | 같은 방식, 수정 후 새 테스트 | 5 통과 | 격리 tmpfs studio_test, mock AI |
| PRJ/ | 같은 방식 `tests/test_business_readiness.py test_native_ui.py test_screen_question_replay.py test_draft_structure_recovery.py test_business_planning.py test_ui_runtime.py test_handoff.py test_shared_projects.py` | 101 통과, 3 실패 | 실패 3건(test_native_ui의 publication/pin/republish)은 HEAD(9ca42fc) 원본 사본에서도 동일 실패 — 기존 문제 |
| PRJ/frontend | `npm ci`, `npm run build`(tsc -b + vite build) | 통과 | |
| PRJ/frontend | Playwright E2E | 미실행 | 영향 가능: mes-grid-preview, source-ui-runtime, pdf-planning, source-planning, visual-fit |
| 실제 모델 | business.v11 live 재시도 | 미실행 | JS가 별도 진행 |

## 결과·인계

- 완료 내용: 한 기존 화면 결정에 입력란·표 열 동시 허용, 나눠 보낸 기존 화면 결정 병합, 상세 기획 검증·PDF·블록 시안 보정, 지침·문서 갱신.
- 미확인·남은 작업: 실제 모델이 새 지침으로 결정 하나에 모으는지(live), 기획서 PDF 실제 렌더 이미지(pdf-capture 컨테이너 재빌드 필요), E2E. 운영 반영 시 API·worker·web·pdf-capture 이미지를 함께 갱신해야 한다(구 worker가 새 결정이 저장된 상세 기획 job을 재개하면 이전 검증으로 실패할 수 있음).
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음

## 실제 모델 검증

- [격리 live 재생 결과](live-replay.md): 실패했던 대화가 형식 오류 없이 완료되고 첫 초안까지 생성됨(추정 US$0.054). 브라우저 렌더링·분할 결정 병합 경로는 live에서 미확인.
