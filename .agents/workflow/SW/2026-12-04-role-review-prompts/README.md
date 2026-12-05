# 공통·역할별 검토 프롬프트 분리

- 날짜: 2026-12-04 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SW (`.agent-local.md` 기준)
- 참여 AI 에이전트·담당 범위: Codex / 검토 프롬프트·호출·회귀 검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: IT 상세 검토에 공통 Markdown과 다섯 역할의 상세 Markdown을 분리해 적용한다.
- 완료 조건: 새 검토가 공통 파일과 해당 역할 파일만 전달하고, 기존 버전 재시도·근거 검증·독립 호출이 유지된다. 관련 안내와 의미 있는 회귀 테스트를 갱신하고 격리 환경에서 확인한다.
- 변경 범위: PRJ/prompts, backend/app/role_reviews.py, 관련 테스트·안내 및 SW 작업 기록.

## 읽은 근거

- 루트 AGENTS.md, PRJ/AGENTS.md, rules/project.md, rules/backend.md, rules/infra.md
- PRJ/backend/app/role_reviews.py, main.py, generation.py, backend/tests/test_role_reviews.py, test_stage_evidence.py, tests/conftest.py
- PRJ/prompts/review.v1.md, docs/spec/README.md, PRJ/README.md, backend/Dockerfile, compose.yaml
- 이전 조사: [IT 상세 역할 검토 로직 조사](../2026-12-04-role-review-analysis/README.md)

## 계획

1. 새 조합 버전과 기존 검토 호환 처리 방식을 정한다.
2. 공통 규칙·역할별 검토 순서·판단 조건·예시·한계를 작성하고 호출·안내·테스트를 갱신한다.
3. 별도 DB·Compose 프로젝트로 관련 회귀를 검증하고 변경·결과·인계를 기록한다.

## 판단·진행 요약

- 확인한 사실: 기존 review.v1 / review.source.v1 검토는 버전을 고정하지만 worker는 현재 파일만 읽는다.
- 선택과 이유: 기존 파일과 짧은 역할 기준을 보존해 이전 검토 재시도를 지원하고 새 검토에 분리된 공통·역할 지침을 적용한다.
- 구현 완료: 공통 review.v2.md와 다섯 역할 review.{role}.v1.md를 추가했다. 공통 규칙과 해당 역할의 파일만 조합하며 새 버전은 review.v2+roles.v1 / review.source.v2+roles.v1이다. 기존 review.v1 / review.source.v1은 이전 파일·ROLES 기준으로 재개한다. 공급자 어댑터에도 저장된 버전을 전달한다.
- 역할 지침: 각 역할의 검토 순서·문제로 판단할 조건·입력에 같은 문제가 있을 때만 적용하는 예시·판단 한계를 작성했다. 공통 파일은 원문 근거·심각도·출력 형식·지적 상한·미정 사항과 추론 구분을 소유한다.
- 단계별 인계(구현): 프롬프트·호출·문서·회귀 테스트 변경을 완료했다. 별도 Compose 프로젝트 studio-role-prompts-20261204-sw의 tmpfs studio_test에서 검증했다. 실제 서비스·모델 설정은 변경하지 않았다.
- 실패·대안·범위 변경: 해당 없음.

## 변경 파일

- PRJ/prompts/review.v2.md: 공통 규칙.
- PRJ/prompts/review.developer.v1.md, review.planner.v1.md, review.security.v1.md, review.ux.v1.md, review.qa.v1.md: 역할별 상세 기준.
- PRJ/backend/app/role_reviews.py: 새 조합과 이전 버전의 프롬프트 로딩, UTF-8, 파일 누락 안내, 저장된 버전 전달.
- PRJ/backend/tests/test_role_reviews.py: 역할별 입력 분리, 일반·코드 기반 신구 버전, 이전 버전 worker 재개, 미지원 버전·파일 누락 회귀.
- PRJ/README.md, PRJ/rules/project.md, PRJ/rules/backend.md, PRJ/docs/spec/README.md: 파일 소유·버전·호환·배포 안내.
- 이 작업 README와 SW/README.md: 계획·결과·작업 목록.

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| 저장소 루트 | WSL git status --short | 확인 | 앞선 조사 기록 변경만 존재 |
| 저장소 루트 | WSL git diff --check | 통과 | 종료 코드 0 |
| PRJ/ | 새 프롬프트 README 링크 Test-Path | 통과 | 공통·역할 파일 6개 링크 모두 존재 |
| PRJ/ | docker compose --env-file .env.example -p studio-role-prompts-20261204-sw --profile test run --build --rm test uv run --frozen pytest -q tests/test_role_reviews.py tests/test_stage_evidence.py | 통과 | 종료 코드 0. 57 passed, 1 warning in 105.90s. 별도 PostgreSQL tmpfs studio_test. API·worker 서비스는 실행하지 않음. Docker COPY prompts/ /prompts/ 빌드 성공. warning은 기존 Starlette/httpx TestClient 사용 중단 예정 안내 |
| PRJ/ | 같은 격리 프로젝트 down --remove-orphans / ps -a | 통과 | 종료 코드 0. 테스트 DB 컨테이너·네트워크 제거. 남은 테스트 컨테이너 없음 |

## 결과·인계

- 완료 내용: 공통 MD와 역할별 상세 MD를 소스에 적용했고, 독립 호출·대상 고정·이전 버전·근거 제거·추가 코드 근거 회귀 57개를 통과했다. README·계약·개발 안내에 사용 경로와 버전 정책을 반영했다.
- 단계별 인계(검증): 새 검토는 review.v2+roles.v1 또는 review.source.v2+roles.v1이다. 완료된 기존 보고서는 유지하며 이전 검토 재개는 review.v1.md를 사용한다. 새 지침을 바꾸려면 버전 파일과 호출 조합을 함께 추가해야 한다.
- 미확인·남은 작업: 소스 변경·검증 완료. 서비스 배포는 실행하지 않았으므로 실행 중 API·worker에 반영하려면 같은 빌드의 코드·프롬프트를 배포해야 한다. 실제 모델의 평가 품질은 이번 mock/capture 회귀에서 확인하지 않았다.
- 실제 모델 호출: 없음. live 호출 경로의 프롬프트 조합 전달은 공급자 호출을 capture 함수로 바꿔 검증했다.
