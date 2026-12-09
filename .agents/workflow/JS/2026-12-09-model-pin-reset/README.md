# 고정 모델 설정 일괄 변경과 스택 재기동

- 담당: JS / 날짜: 2026-12-09 (Asia/Seoul)

## 목표·완료 조건

- "생산계획 등록 — 생산완료예정일 추가" 기획서의 "실패한 역할 다시 분석"이 동작하지 않는 원인 확인.
- JS 요청: 저장된 고정 모델 설정을 전부 `openai` / `gpt-6-luna` / `live`로 바꾸고 `planning-studio-supabase` 스택 재기동.

## 확인한 사실

- 재시도 요청(공유 handoff POST)은 200으로 접수됐고, `backend/app/role_reviews.py`의 `run_agent`가 검토 고정값(`openrouter` / `openai/gpt-6.2-sol` / `live`)과 worker 설정(`openai` / `gpt-6-luna` / `live`)이 달라 모델 호출 전에 실패 처리했다.
- `backend/app/shared_api.py`의 `analyze_handoff`는 실패 역할 중 첫 번째 하나만 재시도 큐에 넣는다. 실패 역할이 여러 개면 여러 번 눌러야 한다.

## 변경 (실제 실행, 운영 Supabase DB)

- 고정값이 현재 설정과 다른 행의 `provider`·`model`·`ai_mode`를 `openai` / `gpt-6-luna` / `live`로 UPDATE: `studio_reviews` 2행, `studio_api_specs` 4행, `studio_jobs` 66행. 완료·mock 행 포함.
- 변경 전 값(기본키·고정값·상태)은 Git 제외 경로 `.research/model-pin-backup-2026-12-09.json`에 보관.
- `make up`으로 스택 재기동. 코드·env 파일 변경 없음.

## 결정과 근거

- `PRJ/AGENTS.md`의 "변경된 설정으로 이전 job을 이어서 실행하지 않는다" 계약에서 벗어나는 수동 데이터 변경이다. JS가 범위(전부)를 명시해 승인했다.
- 결과: 과거 완료 행의 모델 기록이 실제 생성 모델과 다르다. 실제 값은 백업 파일로만 확인할 수 있다.

## 검증

- 실제 실행: UPDATE 뒤 세 테이블의 불일치 행 0 확인. worker 환경 `openai gpt-6-luna live supabase`, web 5178 응답 200.
- 미실행: 브라우저에서 "실패한 역할 다시 분석" 재시도(유료 모델 호출).

## 인계

- 남은 일: 브라우저에서 재시도해 QA·UX 역할 완료 확인.
- 되돌리기: 백업 파일의 기본키별 값으로 UPDATE.

## 추가: StandardMES 업무 선택 막힘 (2026-12-09)

- 원인: PR #112가 MES 어댑터 파일을 바꿔 `ADAPTER_VERSION`이 바뀌었고 새 준비 작업이 최신 행이 됐다. 업무 홈(`sourceAvailable`)과 대화 시작(`native_ui.require_ready`)이 "최신 준비 = 게시본 준비 + 번들 존재 + 현재 버전"을 요구해, 새 번들이 이 볼륨에 없으면 모두 막혔다. DB(Supabase)는 팀 공유인데 번들 볼륨은 PC마다 달라, 한 사람이 다시 빌드·게시해도 다른 사람은 막힌다.
- 변경: 게시 업무 시작은 게시본 번들 → 같은 snapshot의 다른 ready 번들 → 원본 UI 없이 순서로 진행(`native_ui.published_ready`). 업무 홈 선택 가능 여부는 게시 여부만 본다.
- 같은 브랜치에 모델 고정 검사 제거 포함(테스트 11건 실패 상태에서 JS 지시로 중단). JS 지시로 테스트 생략, `make up`으로 반영. 미커밋.

## 추가: 개발 인계 500 (2026-12-09)

- 원인: 공유 Supabase DB에 `023_spec_executions.sql` 미적용(`studio_spec_executions` 없음). Supabase 스택은 `AUTO_MIGRATE=false`.
- JS 승인 후 `manage`로 적용. 기존 `manage` 이미지가 023 이전 빌드라 첫 실행은 "applied"만 출력하고 적용하지 않았고, `run --build`로 다시 실행해 적용. 직후 handoff API 200 확인.
