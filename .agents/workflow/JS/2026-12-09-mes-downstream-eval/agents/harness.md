# 하네스 MES·Gradle 대응 (하위 작업자 Claude Opus)

- 날짜: 2026-12-09 (Asia/Seoul)
- 범위: `PRJ/scripts/downstream_eval/`(run_agent.py, make_llm_doc.py, make_studio_doc.py, llm_doc_template.md), `PRJ/scripts/tests/`, `PRJ/rules/backend.md`
- 하지 않은 것: 유료 호출(OpenAI·OpenRouter·Codex), 서비스 컨테이너·서비스 DB 접속, 제품 코드·의존성 파일 변경, commit·push, `acceptance_mes/` 파일 생성·수정

## 바꾼 파일

- `run_agent.py`
  - 대상 저장소 프로필 `PROFILES`(`jpetstore`·`mes`)와 `profile_of(task)`. `be-*` 과제는 MES(저장소 `uzini-1412/standard-single-process-mes`, 커밋 `b6cf54b`, 하위 폴더 `mes_backend/mes`, 이미지 `eclipse-temurin:21-jdk`, 볼륨 `dse-gradle-mes:/root/.gradle`, 합격 패키지 `com.mes.acceptance`, 합격 테스트 루트 `acceptance_mes/<과제>/files`(저장소 루트 기준 경로)). 과제: 파일럿 `be-d-13`, 본 평가 `be-b-37·be-c-12·be-b-24·be-e-24`, 예비 `be-d-07·be-a-01`(`--task` choices 포함).
  - Gradle 실행: `bash gradlew --no-daemon --init-script /harness/ignore-test-failures.gradle test --offline`(합격 테스트만은 `--tests com.mes.acceptance.*`). `./gradlew` 대신 `bash gradlew`를 쓴다(원본 `gradlew` 모드가 100644라 `chmod +x` 하면 바뀐 파일로 잡힌다).
  - init script(체크아웃 밖 `.research/downstream-eval-mes/gradle-init/`를 읽기 전용 마운트): 테스트 실패가 빌드를 멈추지 않게 하고(`ignoreFailures`), 테스트마다 `클래스\t메서드\t결과`를 `build/test-results/test/harness-results.tsv`에 남긴다. **JUnit XML(`TEST-*.xml`)은 쓰지 않는다**: Gradle 9.3 XML은 `@DisplayName`·`@ParameterizedTest` 테스트의 `name`에 표시 이름("표시 이름", "[1] i = 1")을 써서 메서드와 맞출 수 없다(실제 확인). TSV는 surefire와 같은 꼴(`named()`, `param(int)[1]`, `Outer$Inner#nested()`)이고 실패 구분은 AssertionError → fail, 그 밖 → error.
  - `prepare --target mes`: 임시 테스트 2개(`com.mes.harnessprepare`: 빈 JUnit 테스트, `@SpringBootTest` contextLoads)를 넣고 온라인 `test` → 같은 임시 테스트로 `--network none`·`--offline` `test` → 원본 그대로 오프라인 기준선. 임시 테스트는 체크아웃과 함께 지운다. 기준선 `.research/downstream-eval-mes/baseline-tests.json`(테스트 0개, `prepare_checks`에 두 확인 결과).
  - 빌드 산출물 제외: MES는 `mes_backend/mes/build/`, `mes_backend/mes/.gradle/`, `.gradle/`(jpetstore는 기존 `target/` 규칙 그대로).
  - 실행 기록에 `changed_file_count`. `summarize`에 "바뀐 파일 0개 실행"(군별 `no_change`). 문서 생성 실패 기록은 세지 않고, 이 필드가 없는 이전 기록은 `changed_files` 길이로 센다. `summarize --target mes`는 MES 과제를 분모로 두고 판정의 회귀 조건을 빌드 오류 수로 바꾼다(사전 등록 §6, `verdict_metric`).
  - 기록 파일 이름: MES는 `*.gradle-build.log`, `*.gradle-acceptance.log`(jpetstore는 기존 `mvn-*`). jpetstore 기록·명령·기준선 경로는 그대로다.
- `make_llm_doc.py`
  - `--provider openai`: `compare_baseline.post_openai`(12-06 `79e8141` 경로)로 직접 호출. 키 `OPENAI_API_KEY`, 모델 `--model` 없으면 `OPENAI_MODEL` 환경값(없으면 거부). OpenRouter 예산 가드는 `openrouter`일 때만.
  - 호출 기록에 `provider`, `model`, `response_model`, `tokens`(input·cached·output·reasoning).
  - `load_task`: 과제 id가 `be-*`면 `golden_v3_reviewed.json`의 `mes-backend`, 아니면 기존 `golden.json` `jpetstore`. `--golden` 기본값은 과제 id로 고른다.
  - 목차: A군 문서가 업무 대화 흐름이면 export에 `# 업무 정책`·`# 확인 필요`·`# 검수 시나리오 (모의 검토용)`이 있다(`main.py` `markdown`의 `if s.get("planning")`). 기존 `OUTLINE`만 허용하면 B군 생성이 거부되므로 `OUTLINE_PLANNING`도 허용하고, 그때만 프롬프트 목차의 `# 코딩 도구 인계` 앞에 세 구간(79e8141 템플릿 문구)을 넣는다. `outline_match`는 A군 목차 기준. generate 흐름 프롬프트는 바이트 단위로 같다.
- `llm_doc_template.md`: 설명 문단에 위 목차 규칙 한 줄(프롬프트에 들어가지 않는 부분).
- `make_studio_doc.py`
  - `--provider openai`: health 기대값 `provider=openai`, 모델 `EVAL_DOC_MODEL` 없으면 `OPENAI_MODEL`(둘 다 없으면 거부). OpenRouter `check_budget`·usage 조회를 하지 않고 기록에 `provider`를 남긴다. 토큰은 기존대로 job usage(`.calls.json`의 `job.usage`, `discuss.usage`).
  - `be-*` 과제: 소스 이름 `mes-backend`, `analysis_paths` `["mes_backend"]`로 찾기·등록(`--register-only --task-id be-...`)·생성. 과제 로딩은 `make_llm_doc.load_task`를 그대로 쓴다.
  - 코드로 확인: conversation·generate 두 흐름 모두 과제 로딩·소스 찾기·health·예산 가드 외에는 저장소별 가정이 없다. `analysis_paths`는 제품에서 우선순위(`repositories.py` `priorities`)라 원본 UI 준비의 앱 후보를 막지 않는다.
- 테스트: `test_downstream_runner.py` 6개, `test_downstream_eval.py` 5개 추가(프로필, TSV 파싱·합격 매칭, 빌드 산출물, 바뀐 파일 0개 집계·빌드 오류 판정, MES 기준선 없을 때 거부, golden v3 로딩, OpenAI 경로 예산 가드 생략·토큰 기록, 업무 대화 목차, Studio OpenAI 스택·MES 소스).
- `PRJ/rules/backend.md`: 평가 스크립트 설명에 MES 사용법 한 문단.

## 실행한 명령과 결과 (실제 실행)

| 명령 | 결과 |
| --- | --- |
| `cd PRJ/backend && uv run --frozen pytest ../scripts/tests -q` | 135 passed (변경 전 124) |
| `backend/.venv/bin/python scripts/downstream_eval/run_agent.py prepare --target mes --work-root <scratch>` | 성공, 6분 34초. 온라인·오프라인 확인 모두 `PrepareDependencyTest#runs()`, `PrepareContextTest#contextLoads()` pass(H2 컨텍스트가 오프라인에서 뜸). 기준선 테스트 0개, 오프라인 빌드 1분 34초 |
| `run --task be-d-13 --arm studio --repeat 1 --agent noop --acceptance-root <scratch 임시 더미> ...` (1차, XML 파싱) | 채점 경로 끝까지 돎. `@DisplayName` 테스트가 missing 으로 잡혀 XML 대신 TSV로 바꿈 |
| Gradle 실험(scratch, 오프라인): 일반·`@DisplayName`·`@ParameterizedTest`·`@Nested`·assert 실패·예외·`@Disabled` | TSV에 메서드 이름과 pass/fail/error/skipped가 맞게 남음. XML은 표시 이름 |
| 같은 noop 실행(2차, TSV) | 3분 16초. `changed=0`, `build_ok=True`, 합격 `passes=pass, displayNamed=pass, fails=fail` → `acceptance_failed`. `summarize --target mes` 표에 "바뀐 파일 0개 실행"·빌드 오류 판정 문구 |
| 컴파일 실패 확인(scratch 스크립트, `MaterialInputRecordRepository.java`에 잘못된 줄) | `build_and_test` exit 1(27초) → 실행이면 `build_error`. `changed_files`에 그 파일 1개 |
| `make_llm_doc.py --task-id be-b-37 --repo <MES 체크아웃> --fixed-max-chars 12000 --provider openai --model gpt-6-luna --dry-run` | 호출 없음. 파일 989개(990개 중 바이너리 1개 제외), 프롬프트 64,342자 |

- 임시 더미 합격 테스트·실행 기록·scratch 체크아웃은 지웠다. `acceptance_mes/`는 만들거나 건드리지 않았다.
- 미실행: 격리 Studio 스택 기동, `make_studio_doc.py` 실제 실행(두 흐름 모두 mock 테스트로만 확인), 모든 유료 호출, Codex 실행.

## 문서 생성 명령 (예시, 미실행)

PRJ에서 실행한다. `OPENAI_API_KEY`·`OPENAI_MODEL`은 `PRJ/.env`에서 환경으로 넣고 값을 출력하지 않는다. MES 고정 커밋 체크아웃은 HEAD가 `b6cf54b`여야 한다.

```bash
D=.research/downstream-eval-mes/docs
# A군(Studio). 격리 스택: AUTH_MODE=mock, AI_MODE=live, LLM_PROVIDER=openai, OPENAI_MODEL=gpt-6-luna
backend/.venv/bin/python scripts/downstream_eval/make_studio_doc.py --api http://127.0.0.1:<격리 포트> --provider openai \
  --task-id be-b-37 --repository <LOCAL_REPOSITORY_ROOT 아래 MES 체크아웃 상대 경로> --flow conversation \
  --out $D/be-b-37/studio.md --confirm-live
# 대체 규칙(원본 UI 준비가 ready 가 안 되면 모든 과제를 generate 로): AI_MODE=mock 스택에서 먼저 등록
backend/.venv/bin/python scripts/downstream_eval/make_studio_doc.py --api http://127.0.0.1:<격리 포트> \
  --task-id be-b-37 --repository <같은 상대 경로> --register-only
#   같은 DB 로 AI_MODE=live 재기동 뒤 ... --flow generate ...

# B군(단독 LLM). --dry-run 으로 먼저 확인
backend/.venv/bin/python scripts/downstream_eval/make_llm_doc.py --provider openai --task-id be-b-37 \
  --repo <MES 고정 커밋 체크아웃> --studio-doc $D/be-b-37/studio.md --out $D/be-b-37/llm.md --confirm-live
# A군 생성 실패 과제: --studio-doc 대신 --fixed-max-chars 12000
```

## 코딩 실행 16회 명령 (예시, 미실행)

```bash
R=.research/downstream-eval-mes/runs; D=.research/downstream-eval-mes/docs
backend/.venv/bin/python scripts/downstream_eval/run_agent.py prepare --target mes   # 이미 했으면 생략(기준선 있음)
# 파일럿(집계 제외)
backend/.venv/bin/python scripts/downstream_eval/run_agent.py run --task be-d-13 --arm studio --repeat 1 --doc $D/be-d-13/studio.md --out-root $R
for t in be-b-37 be-c-12 be-b-24 be-e-24; do for a in studio llm; do for n in 1 2; do
  backend/.venv/bin/python scripts/downstream_eval/run_agent.py run --task $t --arm $a --repeat $n --doc $D/$t/$a.md --out-root $R
done; done; done
# 문서 생성 실패 과제는 run 대신
backend/.venv/bin/python scripts/downstream_eval/run_agent.py record-doc-failure --task <과제> --arm studio --calls $D/<과제>/studio.calls.json --out-root $R
backend/.venv/bin/python scripts/downstream_eval/run_agent.py summarize --target mes --out-root $R
```

- 실행당 하네스 시간(에이전트 제외): 빌드 1.5~2.5분 + 합격 테스트 1.7~3.5분. 에이전트 상한 30분. 16회 순차면 약 1.5~9시간.

## 남은 위험

- 예비 과제로 바꾸면 `PROFILES["mes"]["main_tasks"]`를 문서 생성 전에 고쳐야 `summarize` 분모가 맞는다(지금은 사전 등록의 본 평가 4개 고정).
- 업무 대화 흐름 A군일 때 B군 목차에 세 구간을 넣는 것은 "B군은 A군 export와 같은 목차" 규칙을 따른 것이지만 프롬프트 변경이다. 사전 등록 정정으로 적을지 메인 세션·JS가 정한다. A군이 generate 로 대체되면 프롬프트는 기존과 같다.
- Codex 샌드박스는 네트워크가 없고 호스트에 Gradle 배포본이 없을 수 있어 에이전트가 빌드·테스트를 못 돌릴 수 있다. 에이전트가 `chmod +x gradlew`를 하면 모드 변경이 바뀐 파일(범위 밖 수정)로 잡힌다.
- 합격 테스트는 TSV 결과로 맞춘다. 클래스 수준 실패(컨텍스트 로딩 실패 등)는 테스트별 이벤트가 없으면 missing으로 남아 `acceptance_failed`가 된다(불합격으로는 맞다).
- 합격 테스트 작성자의 "원본 실패·정답 통과" 확인은 이 하네스의 init script 없이 했을 수 있다. 본 실행 전 원본 커밋 noop 한 번으로 합격 테스트가 실패하는지 확인하는 것을 권한다(`run --agent noop --out-root <별도 폴더>`).
- `make_studio_doc.py` OpenAI 경로·MES 소스는 mock 테스트로만 확인했다. MES 원본 UI 준비가 live에서 ready가 되는지는 확인하지 않았다.
- 볼륨 `dse-gradle-mes`를 지우면 `prepare --target mes`를 다시 해야 한다. 병렬 실행은 Gradle 사용자 홈 잠금으로 가능할 것으로 보지만 확인하지 않았다.
