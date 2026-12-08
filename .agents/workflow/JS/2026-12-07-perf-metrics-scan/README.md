# 성능 개선 지점과 반복 평가 지표 조사

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 진행 중(조사 완료. 평가 스크립트 3개 브랜치 작성, 기준값 측정은 제품 흐름 변경으로 중단. 제품 코드·서비스는 바꾸지 않음)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 저장소·평가 기록 읽기 전용 조사, 기존 실행 기록 재집계, 이 문서 작성
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행 기록은 [개선점 전체 스캔](../2026-12-06-improvement-scan/README.md), [발표 계획](../2026-12-06-final-presentation-plan/README.md)
- 요청·목표: 지금 기준으로 성능을 개선할 곳을 찾고, 발표에서 개선 추이를 보여 줄 수 있는 평가지표(외부 라이브러리 포함)를 고른다.
- 완료 조건: 개선 지점마다 기존 측정값과 출처가 있다. 지표마다 재는 것, 도구, 비용, 현재 기준값 유무가 있다.
- 변경 범위: 이 문서와 `JS/README.md` 링크 한 줄. 2차에서 `PRJ/scripts/` 평가 스크립트(브랜치 3개, 미push)

## 읽은 근거

- `PRJ/docs/llm-comparison-results-2026-12-05.md`, `downstream-coding-eval-results-2026-12-06.md`, `golden-set-retrieval-eval-2026-12-05.md`, `evaluation-plan.md`
- [검색 지연 재측정](../2026-12-05-retrieval-latency-remeasure/README.md)
- `PRJ/scripts/`의 평가 스크립트 목록과 함수, `PRJ/backend/app/worker.py`·`planning_pipeline.py`의 usage 기록 구간
- `git log 2078c65..origin/main`(74fd60e), `git diff --stat 2078c65..origin/main -- PRJ/backend/app PRJ/prompts PRJ/scripts`

## 판단·진행 요약

- 확인한 사실
  - 2078c65 이후 `main`(74fd60e)에 들어온 것은 원본 UI·코드 그래프·발표 문서다. `PRJ/prompts`는 `ui.adapter.*`만 추가됐다. `source.v1.md`·`revision.v1.md`는 그대로다. 개선점 스캔의 항목 1(미결정)·3(수정 1회)은 고쳐지지 않았다.
  - 모든 품질 수치는 12-06 밤 병합(`business.v4`, `revision.v1`, PDF) 전 제품에서 잰 값이다. 현재 제품의 기준값은 없다.
  - job은 호출마다 단계·토큰·`elapsed_seconds`를 `usage`에 저장한다(`planning_pipeline.py` 33~38행). 새 호출 없이 단계별 시간·토큰을 집계할 수 있다.
- 기존 기록 재집계(새 호출 없음, 12-05·12-06 실행 기록)
  - 새 아이디어 경로 6회(`PRJ/docs/luna-evaluation/*.json`): 69회 호출, 모델 시간 합 669초. 수정(revise) 21.6%, 역할 검토 5종 합 29.5%. 토큰은 역할 검토 5종이 452,776으로 전체 727,479의 62%다. 호출 수 69는 12-05 결과 문서와 같다.
  - 저장소 기획 경로 4회(`.research/downstream-eval/main`, 006bbe4): 문서 1개당 모델 시간 평균 67초. repair 26.0%, 구현 계획 22.3%, 기능 17.3%.
  - 첫 집계는 같은 usage가 기록 안에 두 번 들어 있어 호출 99회로 나왔다. 항목 중복을 제거한 뒤 69회로 맞았다.
- 선택과 이유
  - 주 지표는 하위 코딩 통과 수를 유지한다. 비싸고 느리므로 무료·저가 지표를 앞단에 둔다.
  - 검색 지표는 `ranx`(0.3.21)로 nDCG와 유의성 검정을 더한다. 문서 품질은 결정적 검사(미결정 수, 구현 금지 문장, 인용 경로 실재율, 수정 보존율)를 먼저 쓴다. LLM 채점(`deepeval` 4.3.7 G-Eval)은 보조로만 쓴다.
  - 버전은 2026-12-07 PyPI 조회값이다. 설치·실행은 하지 않았다.
- 실패·대안·범위 변경: 없음

## 2차 진행 (2026-12-07 오후, JS 승인 뒤)

- JS 결정: 이 평가·지표 측정의 유료 호출은 비용 제한 없이 승인. 로컬 Claude(구독)를 써도 된다.
- 참여 에이전트: 메인 세션(설계·검토), 하위 작업자 5회(Opus) — 점수판 스크립트, Claude 에이전트 연결, 기준값 측정 3회(뒤 작업자가 앞 작업자의 중단 지점을 이어받음). Codex(gpt-6.1-terra)로 두 diff를 2차 리뷰했다.
- 만든 것(모두 origin/main 74fd60e에서 분기, push·PR 안 함)
  - `feat/eval-scoreboard`: `PRJ/scripts/scoreboard.py`(lint·usage·add·render)와 테스트. `scripts/tests` 81 passed(mock).
  - `feat/downstream-claude-agent`: `run_agent.py --agent claude`(claude-sonnet-5-5 medium, sandbox·네트워크 차단, 격리 검사). 81 passed. petstore-06 스모크 실제 실행 통과(62초).
  - `feat/downstream-eval-current-flow`: `make_studio_doc.py`를 현재 제품 흐름(원본 UI 준비 → 게시 → 업무 대화 → 상세 기획)으로 교체. 79 passed(mock). 게시 이후 단계는 live로 확인하지 못했다.
- Codex 리뷰 반영: OpenRouter 토큰 필드 읽기, result 이벤트 없는 Claude 실행을 실패로 처리. 반영하지 않은 것: 루트 파일 경로 인식(골든셋에 해당 경로 0개), response_id 없는 동일 항목 중복(live 기록은 response_id가 있음), 격리 검사가 실행 뒤에 이뤄지는 점과 한 out-root에 에이전트가 섞일 수 있는 점(에이전트별 out-root를 쓰는 것으로 운영).
- 발견 1: 기존 문서 4개의 lint 값은 통과·실패를 가르지 못한다. 미결정 개수는 petstore-01·02(통과) 4개, petstore-08(멈춤) 5개이고 구현 금지 문장은 넷 모두 1개 이상이다. 이 수치만으로 "멈춤"을 예측할 수 없다. 멈춤은 하위 실행의 "바뀐 파일 0개" 비율로 재야 한다.
- 발견 2(제품): 74fd60e의 `AI_MODE=live`에서는 jpetstore로 기획을 시작할 수 없다. 새 저장소는 항상 원본 UI 준비를 거치고(`source_api.py` 289행), 준비가 `ready`가 아니면 게시 미리보기·게시·프로젝트 생성이 409다(`ui_activation.py` `require_ready`). jpetstore는 어댑터 모델이 3회 모두 `supported=false`(JSP/Spring 서버 렌더링)를 냈다. 계약(`docs/spec/repository-native-ui.md`)과 맞는 동작이지만, 12-05·12-06 평가에 쓴 저장소를 현재 제품으로는 다시 잴 수 없다. 웹 앱이 없는 저장소도 같은 분기로 `unsupported`가 된다(`ui_setup_worker.py` 148행, 코드 확인만).
- 그래서 현재 제품의 문서 기준값은 0건이다. 실제 호출은 원본 UI 어댑터 3회(입력 36,729·출력 1,250 토큰)뿐이다. 근거: `PRJ/.research/perf-baseline/74fd60e/`.
- Claude 에이전트 재실행(실제 실행, 구독): 12-06 문서 그대로(Studio 08·12는 수정 후 문서), claude-sonnet-5-5 medium, 과제 4 × 2군 × 2회 = 16회. 결과 Studio 5 / 단독 LLM 5("차이 없음"). 에이전트 오류 0, 격리 불일치 0, 회귀 0. 기록: `.claude/worktrees/dse-claude/PRJ/.research/downstream-eval/claude-runs/`(Git 제외).
  - 불합격 6회 중 4회(LLM petstore-08 r1·r2, Studio petstore-12 r1, LLM petstore-12 r2)는 합격 테스트가 실행되지 못한 `error`다. 네 로그 모두 `MapperTestContext`의 `jdbcTemplate` 빈 생성 실패로 Spring 컨텍스트가 뜨지 않았다. 12-06 결과 문서가 "합격 테스트 결함 의심"으로 적은 것과 같은 현상이다. 이 4회를 통과로 치면 Studio 6 / LLM 8이다.
  - 나머지 2회는 Studio petstore-08 r1·r2로, 바뀐 파일이 0개다. Codex에서 본 "미결정으로 멈춤"이 다른 회사 에이전트에서도 재현됐다.
  - 한계: 문서는 12-06 이전 제품 것이다. 과제당 2회다. 16회 중 14회에서 작업 폴더 밖 읽기(`~/.m2` 등)가 오염 판정에 걸렸다(두 군 모두).

## 변경 파일

- `.agents/workflow/JS/2026-12-07-perf-metrics-scan/README.md`: 이 기록
- `.agents/workflow/JS/README.md`: 링크 한 줄

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | scratch 스크립트로 `luna-evaluation/*.json`·`downstream-eval/main/**/*.json`의 usage를 단계별 합산 | 실행 | 12-05·12-06 기록. 현재 제품 아님. 스크립트는 저장소 밖 |
| 저장소 루트 | `git log`, `git diff --stat` | 실행 | 프롬프트·평가 스크립트 변경 여부 |
| 외부 | PyPI JSON 조회(패키지 이름만 전송) | 실행 | 버전·Python 요구사항만 확인 |
| PRJ/ | 평가 실행, 모델 호출, 서비스 접속 | 미실행 | 조사 작업 |

## 결과·인계

- 완료 내용: 개선 지점 5개와 지표 후보를 대화에서 보고했다.
- 미확인·남은 작업: (1) 원본 UI 준비가 `unsupported`인 저장소의 기획 허용 여부는 JS·SY 결정이 필요하다. 정해지기 전에는 현재 제품의 문서 기준값을 잴 수 없다. (2) 합격 테스트의 컨텍스트 간섭 수정(SY 검토). (3) 세 브랜치의 PR. (4) `scoreboard.jsonl`에는 아직 행이 없다.
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음
