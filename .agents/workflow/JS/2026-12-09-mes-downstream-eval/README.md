# MES 하위 코딩 평가

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 진행 중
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
