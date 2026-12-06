# 하위 코딩 평가 실행·채점 하네스 (run_agent.py)

- 날짜: 2026-12-06 (Asia/Seoul)
- 담당 팀원: JS (사전 등록 §8의 SW 담당 범위인 실행 스크립트를 이 작업에서 만들었다)
- 참여 AI 에이전트·담당 범위: Claude Code 서브에이전트. 하네스·테스트·이 기록
- 브랜치: `feat/downstream-eval-runner` (worktree `.claude/worktrees/dse-runner`)
- 대표 기록: [README.md](README.md)
- 목표: 사전 등록 §4·§6·§7을 그대로 실행·채점하는 하네스. 설계는 바꾸지 않는다.
- 완료 조건: `prepare`로 실제 기준선을 얻는다. `run --agent noop`으로 체크아웃부터 채점까지 끝까지 돈다. Docker·Codex 없는 pytest가 통과한다. Codex 실제 호출은 하지 않는다.

## 만든 것

- `PRJ/scripts/downstream_eval/run_agent.py`: `prepare`, `run`, `summarize`
- `PRJ/scripts/tests/test_downstream_runner.py`: Docker·Codex 없는 테스트 12개(매개변수 포함 23건)
- `PRJ/rules/backend.md`: downstream_eval 줄 옆에 사용법 한 줄

## 확인한 사실

- jpetstore 고정 커밋 `20055b5b`의 부모 POM은 `mybatis-parent` 53이다. enforcer가 JDK [21,22) 또는 25 이상을 요구한다. `maven:3.9-eclipse-temurin-17`은 `enforce-java`에서 실패했다(실측). 이미지를 `maven:3.9-eclipse-temurin-21`로 바꿨다.
- 부모 POM의 `rewrite-maven-plugin` `rewrite:run`(미사용 import 제거)은 `-o`를 따르지 않는다. `--network none`에서 `org.hsqldb:hsqldb:2.7.4` POM을 내려받으려다 빌드를 실패시켰다(실측). 테스트 결과와 무관한 정리 단계라 오프라인 실행에서 `-Drewrite.skip=true`로 끈다. formatter·impsort·license·whitespace 플러그인은 오프라인에서 그대로 돈다. 이 플러그인들은 소스를 고치지만 바뀐 파일 목록은 빌드 전에 기록한다.
- surefire 3.6.0의 `-Dtest=org/mybatis/jpetstore/acceptance/**/*`는 같은 패키지 바로 아래 클래스를 찾지 못했다(0건). `org/mybatis/jpetstore/acceptance/*`는 찾았다(실측). 계약상 합격 테스트는 이 패키지 바로 아래에 있으므로 후자를 쓴다. 하위 패키지에 두면 "missing"으로 보인다.
- `codex exec --help`(codex-cli 0.173.0)로 확인한 플래그: `-m/--model`, `-c key=value`(설정 덮어쓰기), `-s/--sandbox workspace-write`, `--json`(JSONL 이벤트), `-C/--cd`, `--ephemeral`(세션 파일을 남기지 않음), 프롬프트 `-`(stdin). 추론 강도 키는 `model_reasoning_effort`다(사용자 `~/.codex/config.toml`이 같은 키를 쓴다). 네트워크 차단은 `sandbox_workspace_write.network_access=false`다.
- 격리 `CODEX_HOME`(`PRJ/.research/downstream-eval/codex-home/`, `auth.json` 심볼릭 링크와 하네스 `config.toml`만): `codex login status` → "Logged in using ChatGPT", exit 0(무료 명령, 실측). 전역 `AGENTS.md`·rules·skills·memories 설정은 이 디렉토리에 없다.
- `PRJ/.research/`는 `.gitignore` 31행으로 제외된다(`git check-ignore` 확인). 캐시·기준선·codex-home·실행 기록이 모두 여기 있다.

## 결정

- 채점을 Maven 두 번으로 나눴다. (1) 에이전트 결과 그대로 `mvn -o test` → 빌드 성공 여부와 기존 테스트 회귀. (2) 합격 테스트 트리를 복사한 뒤 합격 패키지만 `mvn -o test`. 이유: 한 번에 돌리면 합격 테스트 컴파일 실패가 "빌드 오류"로 잡혀 회귀를 측정할 수 없다. 사전 등록 §7의 "변경된 저장소가 빌드된다"는 에이전트 결과의 빌드다. 합격 테스트만 컴파일되지 않으면 `build_ok`는 true이고 합격 테스트가 모두 "missing"이라 불합격이다(`acceptance_build_exit`로 구분). 두 번 모두 `-Dmaven.test.failure.ignore=true`라 exit≠0은 컴파일·플러그인 실패다.
- 바뀐 파일은 `git status` 대신 `git add -A` 뒤 기준 커밋과의 `diff --cached --name-only`로 센다. 에이전트가 직접 커밋해도 잡힌다. `target/`은 뺀다. 전체 diff를 `<arm>-r<n>.diff`로 남긴다.
- 체크아웃은 `tempfile.gettempdir()`(macOS `/var/folders/.../T`) 아래 `ws-<무작위>`에 만든다. 저장소 경로 아래에 두면 상위 경로에 `kosa_final`·`downstream-eval`이 드러난다. 채점 뒤 지운다. 지우지 않으면 다음 실행의 에이전트가 이전 실행의 체크아웃을 읽을 수 있다. `--keep-workspace`는 디버깅용이다.
- Codex에는 PATH·HOME·LANG·TMPDIR·USER·TERM과 `CODEX_HOME`만 넘긴다.
- 지시문 상수 `INSTRUCTION = "이 문서에 따라 저장소를 변경하라."`. 프롬프트는 이 문장, 빈 줄, 문서 본문이다. stdin으로 넘긴다. 문서는 파일로 두지 않는다.
- 멱등: 기록 `<out-root>/<task>/<arm>-r<n>.json`이 있으면 건너뛴다. 시작할 때 `.started` 표식을 쓰고 기록을 쓴 뒤 지운다. 표식만 있으면(중간에 멈춤) 거부한다. `--rerun-harness-fault 사유`만 이전 기록을 `.harness-fault.json`으로 옮기고 다시 실행한다. 두 번째 재실행은 거부한다(사전 등록 §7 "한 번"). 기록은 임시 파일에 쓰고 rename한다.
- 모델 id 거부: 이벤트·stderr에서 거부 문구를 찾으면 `failure_reason=model_rejected`로 기록하고 `STOP-model-rejected.json`을 남긴다. 이후 `run`은 이 파일이 있으면 거부한다. 다른 id로 바꾸지 않는다.
- 합격 테스트 결과 값에 `skipped`를 더했다(계약은 pass/fail/error/missing). 건너뛴 테스트를 fail로 바꾸면 정보가 사라진다. 통과 판정에서는 불합격이다.
- 기준선에서 통과였는데 변경 후 보고서에 없는 기존 테스트는 회귀로 세지 않고 `baseline_tests_missing`에 따로 적는다(사전 등록의 회귀는 "실패한" 테스트).
- 오염 검사(`contamination`): Codex `command_execution`·`file_change` 항목에서 `kosa_final`·`.research`·`acceptance`·`downstream` 문자열이나 체크아웃 밖 절대경로(`/Users`·`/private`·`/var`·`/tmp`·`~`·`$HOME` 등)가 나온 명령을 적는다. 사람이 검토할 목록이며 자동 불합격이 아니다.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/ | `backend/.venv/bin/python -m pytest -q scripts/tests/test_downstream_runner.py scripts/tests/test_downstream_eval.py` | 35 passed | Docker·Codex 없음 |
| PRJ/ | `run_agent.py prepare` | 온라인 `dependency:go-offline test` 성공(98 tests). 오프라인(`--network none`, `-o`) 기준선 98개 중 통과 98, 실패·오류·건너뜀 0, 13.1초 | 실측(Docker, 모델 호출 없음) |
| PRJ/ | `run --task petstore-06 --agent noop`, 임시 더미 합격 테스트 2개(하나는 일부러 실패) | studio-r1: `acceptance_failed`, 테스트별 pass/fail 정확. llm-r1(둘 다 통과): `pass=true`. 같은 명령 재실행은 "skip". `summarize`: 본 평가 16칸 모두 `no_record`로 분모 포함, 파일럿은 별도 표. 체크아웃 잔여 0 | 실측. 더미는 scratchpad에만 있고 커밋하지 않음 |
| scratchpad 스크립트 | 함수 직접 호출: `Cart.getNumberOfItems`를 99로 바꾸고 에이전트 커밋 + 새 파일 | 바뀐 파일 2개(커밋 포함), 범위 밖 1개, 빌드 성공, 회귀 2개(`CartTest`) | 실측(Docker) |
| scratchpad 스크립트 | 컴파일 오류 파일 추가 | `build_exit=1`, 테스트 0, 오프라인 의존성 누락 아님 | 실측(Docker) |
| 격리 CODEX_HOME | `codex login status` | Logged in using ChatGPT | 실측(무료 명령) |
| - | `codex exec` 실제 실행 | 하지 않음 | 미실행 |

## 남은 질문·위험

- `--json` 이벤트 형식(`turn.completed.usage`의 `input_tokens`·`cached_input_tokens`·`output_tokens`·`reasoning_output_tokens`, `turn.failed`, `error`, `item.completed`의 `command_execution`)은 codex-cli 0.173.0의 실제 출력으로 확인하지 않았다. 토큰과 오염 목록이 비면 파일럿 첫 실행의 `.events.jsonl`을 보고 `parse_events`를 맞춘다. 모델 거부 문구 정규식도 실제 거부 메시지로 확인하지 않았다.
- auth 링크: Codex가 토큰을 갱신하면서 `auth.json`을 링크 대신 새 파일로 바꾸면 사용자 전역 auth의 refresh token이 낡을 수 있다. 하네스는 링크가 아닌 `auth.json`을 발견하면 실행을 거부하고 `agent.harness_warning`을 남긴다. 사용자 auth 파일은 건드리지 않는다.
- workspace-write 샌드박스는 디스크 전체 읽기를 허용한다. 에이전트가 저장소나 `.research`를 읽는 것을 막지 못한다. 오염 목록으로 사후 확인만 한다.
- 합격 테스트가 새 의존성을 요구하면 오프라인에서 실패한다. 빌드 실패 기록의 `build_offline_missing`이 true면 하네스 결함인지 사람이 판단한다.
- 체크아웃이 `/var/folders` 아래에 있다. Docker Desktop의 기본 공유 경로라 바인드 마운트가 동작했다(실측). 다른 환경이면 `--work-root`로 바꾼다.
- 기준선 파일은 `baseline-tests.json` 하나다. 합격 테스트 브랜치(`dse-m2-acceptance` 볼륨)와 섞이지 않게 이 하네스는 `dse-m2-runner`만 쓴다.

## 인계

- 다음 단계: 합격 테스트(`acceptance/<task>/`) 병합 → 파일럿 petstore-06을 `--agent codex`로 1회 실행 → `.events.jsonl`로 토큰·오염 파싱을 확인 → 본 평가 16회 → `summarize`.
- 사용법은 `run_agent.py` 상단 docstring과 `PRJ/rules/backend.md`.
