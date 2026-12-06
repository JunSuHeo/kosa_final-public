# 파일럿 실행 (petstore-06, 2026-12-06)

- 담당 팀원: JS. 참여 AI: Claude Code(메인 세션) — 하네스·합격 테스트 브랜치 병합, 파일럿 실행, 기록
- 목표: 하네스(`run_agent.py`, [runner.md](runner.md))와 합격 테스트([acceptance.md](acceptance.md))로 파일럿 과제를 군마다 1회 실제 실행해 처음부터 끝까지 동작하는지 확인한다. 본 평가 집계에는 넣지 않는다(사전 등록 §2).
- 브랜치: `feat/downstream-eval-runner`에 `feat/downstream-eval-acceptance`(3af4244)를 병합했다.

## 실행 조건

- 문서: 이미 만든 파일럿 문서(Git 제외 경로, `PRJ/.research/downstream-eval/pilot/petstore-06/`). studio.md sha256 `27f78435…`(14,303자), llm.md(reasoning low) sha256 `dfa71f47…`(5,310자).
- 코딩 에이전트: Codex CLI 0.173.0, `gpt-6.2-sol`, medium, workspace-write, 네트워크 차단, 격리 CODEX_HOME. 모델 id는 거부되지 않았다.
- 채점: `maven:3.9-eclipse-temurin-21`, `--network none`, `mvn -o`. 기준선 기존 테스트 98/98 통과.
- 실행 순서: studio → llm, 순차.

## 결과 (실측, 군마다 1회)

| 군 | 통과 | 합격 테스트 | 회귀 | 빌드 | 바뀐 파일 | 범위 밖 | 토큰 입력/캐시/출력/추론 | 시간(초) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| studio | 통과 | 2/2 | 0 | 성공 | 2 (컨트롤러, 컨트롤러 테스트) | 0 | 251,237/226,560/3,211/100 | 104.2 |
| llm | 통과 | 2/2 | 0 | 성공 | 7 (매퍼 인터페이스·XML, 서비스, 컨트롤러, 테스트 3개) | 0 | 353,264/322,816/3,439/347 | 111.6 |

- 구현 방식: studio는 컨트롤러에서 이름순으로 정렬했다. llm은 정렬 전용 매퍼 쿼리(`ORDER BY NAME`)를 새로 만들고 서비스와 컨트롤러를 거쳐 연결했으며, 화면 통합 테스트(`ScreenTransitionIT`)도 고쳤다.
- 해석: 1회씩이고 파일럿이라 우열을 말하지 않는다. 두 군 모두 통과해 이 과제는 천장이다. 변경 범위와 토큰 차이는 관찰값일 뿐이다.

## 하네스 점검

- Codex `--json` 형식: `thread.started`, `item.started/completed`(`command_execution`, `file_change`, `agent_message`), `turn.completed`가 나왔다. 토큰을 0이 아닌 값으로 파싱한 것을 확인했다(runner.md의 미확인 항목 해소).
- 오염 점검: 평가 관련 문자열(markers)이 나온 명령은 0개다. 체크아웃 밖 경로를 본 명령은 있었다. studio는 상위 디렉토리의 AGENTS.md를 찾았고 JDK·Maven도 찾았다. llm은 `~/.gradle`에서 jar를 찾았다. 둘 다 빌드 도구 탐색이며 `.research`·합격 테스트·다른 군의 경로는 읽지 않았다.
- 새로 안 사실: 호스트에 `openjdk@21`(Homebrew)이 있다. studio 실행은 이 JDK로 stub을 만들어 컴파일을 확인했다. 두 군의 조건은 같지만 "로컬에 Java 없음"이라는 기존 기록과 다르다.
- 수정: 기록이 하나도 없으면 `summarize`가 "차이 없음"이 아니라 "미실행"으로, 일부만 있으면 판정 뒤에 "(미완료: …)"를 붙이도록 고쳤다. 테스트를 추가했다.

## 본 평가 전에 남은 결정 (JS·SY)

1. 사전 등록 순서: 파일럿 문서가 합격 테스트보다 먼저 만들어졌다. 테스트 작성 에이전트는 문서를 열지 않았다(acceptance.md). 결과 문서에 적는다. 본 평가 4과제는 테스트 커밋(3af4244) 뒤에 문서를 생성해야 한다.
2. 요청 전 동작을 고정한 기존 테스트가 있다. petstore-08은 `OrderServiceTest.shouldCallTheMapperToInsert`, petstore-01은 `ProductMapperTest.searchProductList`다. 올바르게 구현해도 회귀로 잡힐 수 있다. 회귀로 셀지, 에이전트가 기존 테스트를 고친 경우를 어떻게 볼지 실행 전에 정해야 한다.
3. 합격 테스트는 SY 검토 전 초안이다.

## 검증

| 실행 위치 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `run_agent.py run --task petstore-06 --arm {studio,llm} --repeat 1 …` | 둘 다 pass | 실제 Codex 호출 2회 |
| PRJ/ | `pytest -q scripts/tests/test_downstream_runner.py scripts/tests/test_downstream_eval.py` | 36 passed | 단위 |
| PRJ/ | `run_agent.py summarize --out-root .research/downstream-eval/pilot-runs` | 미실행, 파일럿 표 2행 | 정적 집계 |

- 비용: Codex는 ChatGPT 로그인으로 실행했고 금액은 보고되지 않았다. 위 토큰만 기록한다.
