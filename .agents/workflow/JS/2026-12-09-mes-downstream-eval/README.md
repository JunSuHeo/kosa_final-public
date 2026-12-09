# MES 하위 코딩 평가

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(판정 열세 Studio 2 / 단독 LLM 7. push·PR 안 함)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 설계·사전 등록·실행·집계. 하위 작업자(Claude Opus) — 하네스를 MES·Gradle에 맞춤([agents/harness.md](agents/harness.md)). Codex `gpt-6.1-terra` medium — 합격 테스트([agents/acceptance.md](agents/acceptance.md))
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행: [하위 코딩 평가](../2026-12-06-downstream-coding-eval/README.md), [동결본 야간 검증](../2026-12-09-overnight-eval/README.md)
- 요청·목표: jpetstore가 아니라 Studio에 연결한 StandardMES로 하위 코딩 평가(통과 수·멈춤률)를 돌린다. JS 지시: 모델 호출은 `PRJ/.env`의 OpenAI 설정 기준.
- 완료 조건: 사전 등록 → 합격 테스트 커밋 → 문서 8개 → 코딩 실행 16회 → 결과 문서. 실제 호출·비용·한계 기록. 서비스 스택·서비스 DB·`main` 변경 없음.
- 변경 범위: `PRJ/scripts/downstream_eval/`, `PRJ/scripts/tests/`, `PRJ/docs/downstream-coding-eval-mes-*.md`, `PRJ/rules/backend.md`, 이 기록. worktree `kosa-mes-downstream`, 브랜치 `eval/mes-downstream-2026-12-09`(`origin/main` fdea679 + `eval/sol-2026-12-09` 병합)

## 읽은 근거

- AGENTS.md, jpetstore 사전 등록, `run_agent.py`, `acceptance/README.md`, `golden_v3_reviewed.json`
- MES 저장소 `b6cf54b`의 `build.gradle.kts`, 테스트용 `application.yaml`

## 계획

1. 사전 등록 문서 → 커밋
2. 하네스(MES·Gradle)와 합격 테스트를 병렬 작성 → mock 테스트, 원본 실패·정답 통과 확인 → 커밋
3. 격리 스택에서 문서 8개 생성(OpenAI) → 호출 기록
4. Codex 16회 실행 → summary
5. 결과 문서·기록

## 판단·진행 요약

- 확인한 사실: MES 백엔드는 Docker `eclipse-temurin:21-jdk` + `./gradlew test`로 빌드된다(2분 12초, 볼륨 `dse-gradle-mes`). 원본에는 백엔드 테스트가 없다.
- 결정: 과제는 mes-backend 4개 + 파일럿 1개 + 예비 2개. `be-a-43`은 검수 판정이 "틀림"이라 뺐다.
- 병합 충돌: `JS/README.md` 한 곳, 두 줄 모두 유지.
- 원본 UI 준비: 격리 스택에서 `mes_dashboard`(첫 후보)는 어댑터 검증 실패, `mes_fe`는 `unsupported`. 사전 등록 대체 규칙으로 직접 생성 경로를 썼다(정정 1). `make_studio_doc.py --app-path`를 더했다.
- 격리 DB는 pgvector 이미지와 `enable-source-knowledge`가 필요했다. 첫 분석은 저장소 지식이 `failed`(임베딩 단계)였고 재시도에서 `ready`가 됐다(정정 2).
- Codex 사용 한도가 13:44경 소진돼 14:09 초기화 뒤 합격 테스트 세션을 이어서 끝냈다. 코딩 실행 12회는 한도 안에서 끝났다.
- 병렬 실행을 위해 `run_agent.py`에 `DSE_GRADLE_VOLUME` 환경값을 더했고 볼륨 복사본 2개를 썼다(끝난 뒤 삭제).

## 변경 파일

- `PRJ/scripts/downstream_eval/run_agent.py`, `make_llm_doc.py`, `make_studio_doc.py`, `llm_doc_template.md`, `acceptance_mes/`(신규), `PRJ/scripts/tests/test_downstream_*.py`
- `PRJ/docs/downstream-coding-eval-mes-preregistration.md`, `downstream-coding-eval-mes-results-2026-12-09.md`(신규), `PRJ/rules/backend.md`
- 이 기록과 `agents/` 2개

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 135 passed | mock |
| PRJ | `run_agent.py prepare --target mes` | 성공, 오프라인 빌드 확인 | 실제 실행(작업자) |
| PRJ | `run_agent.py run --agent noop` be-d-13 | 원본 불합격(요청 검증 fail, 유지 pass) | 실제 실행 |
| PRJ | `make_studio_doc.py --flow generate` ×5, `make_llm_doc.py --provider openai` ×5 | Studio 3 성공·2 실패, LLM 5 성공 | 실제 호출(OpenAI `gpt-6-luna`) |
| PRJ | `run_agent.py run` 파일럿 1회 + 본 평가 12회, `record-doc-failure` ×4, `summarize --target mes` | 열세 2 / 7 | 실제 Codex 호출 |
| 격리 스택 | Compose 프로젝트 `dsemes`(포트 8041·5184·54341·5194, 로컬 pgvector DB, mock 인증) | 끝난 뒤 `down -v` | 서비스 스택·DB 미접속 |

## 결과·인계

- 결과: [결과 문서](../../../../PRJ/docs/downstream-coding-eval-mes-results-2026-12-09.md). Studio 2 / 단독 LLM 7. Studio 실패 6회는 문서 생성 실패 4회(초안 검증 단계)와 멈춤 2회(미결정)다.
- 미확인·남은 작업: be-b-37·be-e-24 초안 검증 실패가 사람 조작으로 복구되는 상태인지, 합격 테스트의 사람 검토, 현재 대화 흐름(원본 UI 준비 포함)에서의 재측정.
- 브랜치 `eval/mes-downstream-2026-12-09`는 로컬 커밋만 있다.
