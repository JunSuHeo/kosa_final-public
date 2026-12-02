# Studio vs 단독 LLM 비교 평가 하네스

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 완료(코드·문서·mock 테스트). 실제 모델 호출 평가는 미실행
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-sonnet) — 스크립트·테스트·문서 작성
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: Studio 파이프라인과 상용 LLM 단독 사용을 같은 입력·같은 채점으로 비교할 하네스와 평가표 문서를 만든다. 실제 모델 호출은 하지 않는다.
- 완료 조건: 기준선 호출 스크립트(모델 ID 인자, 비용 상한 가드), 동일 schema 채점, 블라인드 시트, 평가 계획 문서, rules 갱신, mock 테스트 통과.
- 변경 범위: `PRJ/scripts/compare_baseline.py`, `PRJ/scripts/tests/test_compare_baseline.py`, `PRJ/docs/comparison-evaluation-plan.md`, `PRJ/rules/backend.md`, `PRJ/.gitignore`(산출물 폴더 제외), `.agents/workflow/JS/README.md`(링크)

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md, .agents/workflow/README.md
- PRJ/docs/evaluation-plan.md, luna-evaluation-report.md, scripts/evaluate_luna.py, summarize_luna_evaluation.py, backend/app/schema.py, generation.py, prompts/studio.v1.md

## 계획

1. 기존 평가 흐름·schema 검증 확인 → 재사용 지점 결정
2. 하네스 구현(baseline/score/blind-sheet/plan) → mock pytest
3. 계획 문서·rules·기록 갱신

## 판단·진행 요약

- Studio 군은 `evaluate_luna.py`를 수정하지 않고 저장된 결과를 읽어 `evaluate_luna.CASES`·`usage`를 재사용한다. 기준선도 동일 채점 함수로 처리한다.
- 기준선에는 형식 계약(JSON Schema)만 주고 Studio 지침·질문·strict 출력·재시도는 제외했다. 모델 효과와 파이프라인 효과가 섞이므로 같은 모델 쌍만 효과로 해석한다(문서에 한계로 명시).
- 비용 가드는 `evaluate_luna.py`와 같은 방식(미확인 비용 호출당 US$0.25 예약)을 쓰되 `--max-cost-usd`를 필수 인자로 했다. 실패는 재호출하지 않고 완료 기록은 재실행에서 건너뛴다.
- 제외 범위 검사는 키워드 휴리스틱(제외 표현 문자열은 무시)이라 후보로만 취급한다.
- 테스트를 `PRJ/scripts/tests/`에 둔 이유: `backend/tests/conftest.py`가 모든 테스트에 PostgreSQL 격리 DB를 요구하는데 이 하네스는 DB가 필요 없다.

## 검증

- 실행(mock): `cd PRJ/backend && uv run --frozen pytest ../scripts/tests -q` → 10 passed. 검증 내용: schema·참조 오류 계수, 제외 범위 키워드, 수정 diff, 실패·비재시도·재실행 건너뜀, 예산 가드, 미확인 비용 예약, 누락 실행의 분모 포함, 블라인드 시트의 출처 비노출·시드 재현, 호출 수 추정.
- 실행: `compare_baseline.py plan` 출력 확인, `baseline`은 `--confirm-live`/키 없이 거부됨을 확인.
- 미실행: 실제 OpenRouter 호출(기준선·Studio 모두), 실제 OpenRouter 응답 형식(`usage.cost` 등)과의 일치, 기존 backend 전체 테스트·E2E.

## 인계

- 호출 전 사용자가 정할 값: 비교 모델 ID·라벨, 누적 비용 상한과 모델별 단가 확인, 반복 횟수, reasoning effort, 블라인드 시드, 평가자(2인 이상 권장). 상세는 [계획 문서](../../../../PRJ/docs/comparison-evaluation-plan.md).
- 실제 첫 호출은 모델 1개·`--repeats 1` 소액으로 응답 형식과 비용 필드를 먼저 확인하는 것을 권장한다(미실행).
- 공용 `.agents/workflow/README.md`는 수정하지 않았다.
