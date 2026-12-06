# 하위 코딩 평가 사전 등록과 단독 LLM 문서 생성기

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료 (2단계: JS 결정 반영, 파일럿 petstore-06 문서 생성까지. 합격 테스트·코딩 에이전트 실행은 다음 단계)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(서브에이전트) — 문서·스크립트·테스트 작성
- 공동 작업의 대표 기록·관련 팀원 기록: [최종 발표 준비 계획](../2026-12-06-final-presentation-plan/README.md)(`feat/llm-doc-comparison-and-final-plan` 브랜치)이 대표 기록이다. SW 실행 스크립트와 SY 합격 테스트 기록은 만들어지면 연결한다.
- 요청·목표: Studio 문서 vs 단독 LLM 문서를 코딩 에이전트에 주는 하위 평가의 설계를 사전 등록하고, B군 문서 생성 도구를 만든다.
- 완료 조건: 사전 등록 문서, 템플릿, 생성 스크립트, mock 테스트. 유료 호출은 하지 않는다.
- 변경 범위: `PRJ/docs`, `PRJ/scripts/downstream_eval`, `PRJ/scripts/tests`, `PRJ/rules/backend.md`, 이 기록. 제품 코드는 바꾸지 않는다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md
- 최종 발표 준비 계획 기록(origin 브랜치, `git show`)
- `PRJ/backend/app/main.py`의 `export`·`markdown()`, `source_review.py`의 `source_markdown`, `schema.py`의 `ImplementationPlan`
- `PRJ/scripts/compare_baseline.py`(`post_openrouter`), `knowledge_retrieval/golden.json`

## 계획

1. 사전 등록 문서 → 설계 항목이 합의와 같은지 대조
2. 템플릿 → 헤딩이 `source_markdown` 출력과 같은지 대조
3. 생성 스크립트와 테스트 → mock pytest 통과

## 판단·진행 요약

- 확인한 사실
  - `compare_baseline.py`에 `post_openai`는 없고 `post_openrouter`만 있다. 스크립트는 이것을 지연 import해 재사용한다. 모델은 `openai/gpt-6-luna`, 키는 `OPENROUTER_API_KEY`다.
  - Studio export는 `# {PRD 제목}` 계획 구간 뒤에 `# 코딩 도구 인계` 구간(`source_markdown`)이 붙는다. 헤딩 목록은 사전 등록 문서에 있다.
  - 계획 필드는 `schema.py` 상한(3000·1500자 등)이 있고 코드 근거 인용은 32,000바이트 안이다.
- 결정
  - 길이 상한 12,000자. 인용을 뺀 계획 구간 기준. 근거는 사전 등록 문서 §3.
  - 파일 목록: `git ls-files` 전체에서 바이너리(NUL) 제외, 경로만.
  - 집계: 실행 단위 통과는 "빌드 성공 + 모든 합격 테스트 통과". 테스트 수가 과제마다 달라 합산하면 가중이 생기고, 부분 구현을 통과로 세지 않기 위해서다.
  - 합의에 없던 "Studio 통과가 더 많지만 회귀도 더 많은" 조합은 "혼재"로 두었다. JS 확인이 필요하다.
  - API 명세를 붙이는 과제는 현재 0개로 판단했다(서버 렌더링 화면 변경). 문서 생성 전에 JS가 확인한다.
- 범위 밖
  - 문서 실제 생성, Codex 실행 스크립트, 합격 테스트는 하지 않았다.

## 변경 파일

- `PRJ/docs/downstream-coding-eval-preregistration.md`: 사전 등록
- `PRJ/scripts/downstream_eval/llm_doc_template.md`: B군 프롬프트 템플릿
- `PRJ/scripts/downstream_eval/make_llm_doc.py`: 생성 스크립트
- `PRJ/scripts/tests/test_downstream_eval.py`: mock 테스트
- `PRJ/rules/backend.md`: 스크립트 한 줄
- `.agents/workflow/JS/README.md`: 목록 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `backend/.venv/bin/python -m pytest -q scripts/tests/test_downstream_eval.py` | 6 passed | fake post만 사용. 실제 모델 호출·실제 jpetstore 저장소로는 실행하지 않았다. |

## 결과·인계

- 완료 내용: 위 변경 파일.
- 사전 등록 커밋 해시: 커밋 후 아래에 적는다.
- 미확인·남은 작업
  - 실제 문서 생성(JS): jpetstore 고정 커밋 체크아웃, `OPENROUTER_API_KEY`, `--confirm-live`, Studio에서 과제별 프로젝트·revision 생성과 export가 필요하다. 출력은 `PRJ/.research/downstream-eval/`.
  - SY 합격 테스트 커밋 전에는 생성 문서를 공유하지 않는다.
  - SW 실행 스크립트(Codex 실행, Docker Maven 테스트)는 별도 작업이다.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음

## 2단계: JS 결정 반영과 파일럿 문서 생성 (2026-12-06)

- 목표: JS 결정 3가지를 사전 등록·스크립트에 반영하고, 파일럿 petstore-06의 A군(Studio)·B군(단독 LLM) 문서를 실제 호출로 만든다.
- 완료 조건: mock 테스트 통과, 사전 등록 갱신 커밋이 문서 생성보다 먼저, A·B 문서와 호출 기록이 `PRJ/.research/downstream-eval/pilot/petstore-06/`(Git 제외)에 있음, 격리 스택 정리. 비용 상한 US$30.
- 브랜치: `feat/downstream-coding-eval`을 `feat/llm-doc-comparison-and-final-plan`(PR #60) 위로 rebase. `post_openai`를 쓰기 위해서다.

### 반영한 결정

1. 범위·길이: B군은 A군 export 전체와 같은 고정 헤딩(`make_llm_doc.py` `OUTLINE`)을 쓴다. A군(`start_mode=generate`) export에는 planning 구간(업무 정책·확인 필요·검수 시나리오)이 없어 A군 생성 뒤·B군 생성 전에 템플릿과 `OUTLINE`에서 뺐다(커밋 b158f79, 사전 등록 "정정 2"). 상한은 과제별 A군 문서 길이(코드 근거 인용 줄 제외, `measured_length`). 고정 12,000자 상한은 없앴다. A군 헤딩이 `OUTLINE`과 다르면 호출하지 않는다.
2. 호출 경로: B군은 `compare_baseline.post_openai`로 OpenAI 직접 호출, 모델 `gpt-6-luna`, 키 `OPENAI_API_KEY`. OpenRouter 경로를 없앴다.
3. "혼재" 판정 유지(확정 표시).
- A군 생성 절차를 `make_studio_doc.py`로 고정했다. 질문 규칙: 일반 질문은 빈 답(화면 "AI가 가정하고 바로 진행"과 같음), 중요 정책 질문은 각 질문의 첫 선택지(화면이 건너뛰기를 막음), 3회 초과 시 실패. 승인은 `acknowledge_warnings=true`. 승인 직전에 worker를 멈춰 승인 후 API 명세 job이 돌지 않게 한다(API 명세는 이 평가에서 붙이지 않음).
- 결정하지 않은 것: B군 추론 강도는 지정하지 않았다(모델 기본값). Studio는 단계마다 `reasoning.effort=low`다. JS 확인 필요.

### 파일럿 실행 결과 (petstore-06)

산출물: `PRJ/.research/downstream-eval/pilot/petstore-06/{studio.md, studio.calls.json, llm.md, llm.call.json}` (이 worktree, `.gitignore`의 `.research/`로 Git 제외 확인). 문서 내용은 이 기록에 넣지 않는다. SY 합격 테스트 커밋 전 공유 금지.

| 항목 | A군 (Studio) | B군 (단독 LLM) |
| --- | --- | --- |
| 전체 길이(문자) | 14,303 | 6,144 |
| 측정 길이(코드 근거 인용 줄 제외) | 10,839 (= B군 상한) | 6,144 |
| 고정 헤딩 `OUTLINE` 일치 | 일치 | 일치 (`outline_match: true`) |
| 모델 호출 수 | 6 (questions·prd·features·flow·wireframes·implementation) | 1 |
| 입력 / 출력 토큰 | 95,444 / 6,280 (추론 772) | 2,368 / 4,077 (추론 1,278) |
| 소요 시간 | 전체 61.2초 (분석 10.2초, 생성 47.4초) | 24.9초 |
| 비용 | OpenAI 응답에 비용 없음. 미보고 | 미보고 |

- A군 세부: 분석 `git-text.v1.knowledge-v4`, 86개 파일, 지식 인덱스 ready, preview 근거 39개·retrieval `hybrid`. 질문 1회차(일반 질문 2개: 정렬 방향, 적용 범위)에 빈 답(AI 가정). 중요 정책 질문 없음. 수정안 blocking 0·warning 2 → `acknowledge_warnings=true`로 승인, v1 export. 승인 전에 worker를 멈춰 API 명세 job은 실행되지 않았다.
- B군 세부: 파일 목록 119개(`git ls-files` 텍스트 파일), 프롬프트 7,228자, finish `stop`, 상한 안.
- 격리: Compose 프로젝트 `studio-downstream-eval`(pgvector/pgvector:pg17 DB 54351, API 8031, web 미기동), `AUTH_MODE=mock`·`AI_MODE=live`·`LLM_PROVIDER=openai`·`OPENAI_MODEL=gpt-6-luna`, 저장소 지식 설정은 서비스와 같음(Graphify, `embeddinggemma:latest`, 호스트 Ollama). 키는 서비스 `PRJ/.env`를 `env_file`로 읽기만 했다. 종료 후 `down -v`(이미지 삭제 없음). 서비스 컨테이너(planning-studio-*)는 건드리지 않았다.
- 비용 추정: OpenAI 직접 호출은 비용을 돌려주지 않는다. 단가를 확인하지 않아 정확한 금액은 미확인이다. 과거 OpenRouter 보고 기준 Luna Studio 6회 약 US$0.11을 참고하면 이번 단계는 US$1 미만으로 추정한다(추정).

### 이상 사항

- 사전 템플릿 결함: 템플릿 설명 문단에 구분선 문자열이 인용돼 있어 `build_prompt`가 그 위치에서 잘라 system 프롬프트가 비어 있었다(dd9e812부터). dry-run에서 발견해 줄 단독 구분선으로 나누도록 고치고 테스트를 추가했다(커밋 26f74b4). 실제 호출은 고친 뒤 1회만 했다.
- A군 export에 planning 구간이 없음(위 결정 1). JS가 기대한 목차와 다르다.
- A군 길이(측정 10,839자)가 B군(6,144자)의 약 1.8배다. B군은 상한을 다 쓰지 않았다. 결과 표에 그대로 적는다.
- B군 추론 강도는 기본값, A군은 단계마다 low다. 미결정(JS 확인).

### 본 평가 4과제 예상

- 호출: A군 과제당 약 6~8회(질문 회차·중요 질문에 따라 더), B군 1회. 4과제 약 30회.
- 토큰: A군 과제당 입력 약 10만·출력 약 6천, B군 입력 약 2.4천·출력 약 4천. 4과제 합계 입력 약 40만, 출력 약 4만.
- 시간: 스택 기동·정리 포함 과제당 약 2~3분, 4과제 약 15분(분석은 같은 스냅샷을 재사용할 수 있으나 스크립트는 과제마다 등록을 시도하므로 한 스택에서 돌리려면 소스 등록 409 처리가 필요하다).
- 비용: 위 추정 방식으로 US$5 미만(추정).

## 검증 (2단계)

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `backend/.venv/bin/python -m pytest -q scripts/tests/test_downstream_eval.py scripts/tests/test_compare_baseline.py` | 25 passed | mock. 실제 템플릿 분할 테스트 포함 |
| PRJ/ | `make_llm_doc.py --dry-run` | system·user 분리, 상한 10839자 확인 | 호출 없음 |
| 격리 스택 | `make_studio_doc.py --confirm-live` | ok, v1 export | 실제 호출(live) |
| PRJ/ | `make_llm_doc.py --confirm-live` | ok, outline_match true | 실제 호출(live) |

## 결과·인계 (2단계)

- 커밋: 79e8141(결정 반영·Studio 생성기), b158f79(목차 정정 2), 26f74b4(템플릿 분할 수정), 이 기록 커밋. `feat/downstream-coding-eval`에 force-with-lease push. PR 없음.
- 남은 작업: B군 추론 강도 결정(JS), SY 합격 테스트 커밋, 본 평가 4과제 문서 생성, SW 실행 스크립트.

## 진행 (3단계, 2026-12-06): JS 결정 반영과 파일럿 B군 재생성

- JS 결정: (1) B군 추론 강도를 A군과 같은 low로 고정, (2) A군 생성 경로에 planning 구간이 없으므로 B군 목차에서 뺀 상태를 확정(사전 등록 정정 2 확정, 정정 3 추가), (3) `make_studio_doc.py`가 같은 저장소 소스가 있으면 등록 대신 재사용(두 번째 과제의 409 방지).
- 변경: `make_llm_doc.py`(`reasoning.effort=low` 전송, 호출 기록 `reasoning_effort`), `make_studio_doc.py`(`find_source`), 사전 등록 문서, 테스트 2건 추가. 커밋 dfba4ae.
- 파일럿 B군 재생성(유료 호출 1회, 고정 커밋 20055b5b, A군 상한 10,839자 그대로): 이전 결과는 `llm.v1-default-effort.{md,call.json}`로 보존, 새 결과는 `llm.{md,call.json}`(Git 제외 경로).

| 항목 | B군 v1 (기본 강도) | B군 v2 (low) |
| --- | --- | --- |
| 측정 길이(문자) | 6,144 | 5,310 |
| 입력 / 출력 토큰 | 2,368 / 4,077 (추론 1,278) | 2,368 / 2,806 (추론 343) |
| 소요 시간 | 24.9초 | 19.8초 |
| reasoning_effort | 미지정 | low |
| outline_match | true | true |

- 검증(PRJ/): `pytest -q scripts/tests/test_downstream_eval.py` 12 passed(mock), `git diff --check` 통과, 실제 호출(live) 1회 ok.
- 남은 작업: SY 합격 테스트 커밋, 본 평가 4과제 문서 생성, SW 실행 스크립트.
