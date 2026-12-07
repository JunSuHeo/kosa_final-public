# GitHub 응답 다운로드 크기 제한 해제

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI: Codex, 응답 크기 제한 제거·회귀 검사·안내 갱신. 하위 에이전트 없음.
- 요청: GitHub 응답이 분석 상한을 초과하는 다운로드 크기 제한을 해제한다.
- 완료 조건: GitHub 메타데이터/트리/커밋 이력/원문 응답이 과거 바이트 제한으로 중단되지 않고 기존 코드 선택·모델 전송·권한/무결성/시간 제한이 유지된다.
- 범위: repositories.github_get과 호출부, 관련 mock 회귀와 backend/실행 안내. 로컬 Git/원본 UI archive/분석 파일/모델 입력량 상한은 유지한다. 공개 API·DB·모델·프롬프트 버전은 변경하지 않는다.
- 근거: root/PRJ AGENTS, rules project/backend/infra, PRJ/README와 repositories.py·ui_sources.py·GitHub/저장소 검사. studio-pr-check를 적용한다.
- 기준: main 2790eea에서 fix/sy-github-response-download-limit 분기. 기존 미커밋 main 재시작 기록·SY 인덱스와 output/playwright 산출물은 보존한다.

## 계획

1. 큰 GitHub 응답이 과거 크기 상한에서 실패하는 합성 회귀를 추가하고 격리 PostgreSQL에서 재현한다.
2. 공통 응답 reader의 바이트 한도와 호출부 크기 인자를 제거한다. 요청 timeout/deadline·접근 권한·rate limit·blob 해시 검증은 유지한다.
3. 격리 backend·계약·공백 검사와 문서를 갱신한다. 실행하지 않은 서비스 반영/실모델 검사를 구분한다.

## 판단

- 오류의 직접 원인은 github_get의 응답 누적 바이트 제한이다. GitHub API 자체 요청 횟수 한도와는 별개다.
- 파일 선택 40KB/360개/총 2.4MB, 기획 발췌 32KB, 어댑터 코드 선택 160KB는 그대로다. 모든 원본을 모델에 전달하는 변경이 아니다.
- 다운로드 제한만 변경하며 분석 결과 형식/선택 규칙은 같으므로 기존 분석 버전을 올려 정상 스냅샷을 무효화하지 않는다. 실패한 분석은 기존 재시도 기능을 사용한다.
- 큰 응답은 여전히 메모리에 누적하므로 메모리/다운로드 시간이 늘 수 있다. 새 임의 상한은 도입하지 않는다. 기존 UI archive 250MB/파일 수·시간 제한 해제는 이번 요청 범위에 없다.

## 검증·인계

- 수정 전: 분리된 kosa-gh-download-red-1207 DB/Compose에서 새 회귀 2개 모두 과거 GitHub 응답 상한으로 실패(0.71초). 임시 컨테이너/DB 정리 완료.
- 수정 후: 분리된 kosa-gh-download-green-1207에서 GitHub 연결/저장소 회귀 12 passed(9.08초). 50KB 초과 branch/commit metadata·8MB 초과 tree·1MB 초과 history·원문 응답을 허용하고, 40KB 초과 코드 파일은 계속 제외한다. 기존 소유권·토큰·blob 해시·deadline·재시도 검사도 포함한다. 임시 컨테이너/DB 정리 완료.
- mock 계약: 생성 계약 4개·예시 4개 통과. 코드/공개 API schema·저장된 계약은 변하지 않았다.
- 전체 make test: 635 passed / 4 failed / 4 skipped(486.71초), 명령 종료 코드 2. 실패는 route_limits functions/lookups 10초 timeout 2건과 API 명세 prompt 오류 후 수정 상태/긴 대화 체크포인트 기대 상태 불일치 2건이다. 후자 2건은 별도 kosa-gh-download-diagnostics-1207 격리 DB 재실행에서 2 passed(5.89초)였으나 전체 실패를 통과로 바꾸지 않는다. 간헐 실패 원인은 미확정이며 기획/경로 분석 코드는 변경하지 않았다.
- 서버 API/worker/ui-builder 이미지 빌드 후 이 3개 서버만 up --no-build --no-deps --detach --wait --wait-timeout 120으로 실제 로컬에 반영했다. 요청한 다운로드 제한 해제를 적용하기 위한 재생성이며 DB migration/환경/모델/다른 서비스는 변경하지 않았다.
- 실제 3개 서버의 github_get 함수 정의에 limit 인자가 없음을 확인했다. 웹/API health ok/database ready/Supabase/live/OpenAI gpt-6-luna, 웹 5178·기존 MES 원본 5191 HTTP 200이다. 8개 서비스 영속 볼륨 이름/연결이 전후 동일했다.
- 모든 검사는 임시 DB/Compose/포트/파일로 분리했으며 임시 프로젝트·DB/이미지 정리를 확인했다. 실제 서비스 DB를 테스트에 연결하거나 실제 모델·실제 사용자 저장소를 재분석하지 않았다.
- 기존 미커밋 main-service-restart 기록과 output/playwright 자료는 보존했다.

## 변경·최종 인계

- PRJ/backend/app/repositories.py: 공통 GitHub 응답의 다운로드 바이트 제한과 호출부 limit 인자만 제거했다. 권한/rate-limit/timeout/deadline·blob 해시와 분석/AI 입력량 규칙은 유지한다.
- PRJ/backend/tests/test_github_connection.py: 큰 응답의 resolve→분석→이력 흐름과 원문 수신 회귀 2개를 추가했다.
- PRJ/README.md·rules/backend.md·docs/verification.md: 다운로드/분석 상한 구분, 메모리 사용, 재시도와 실제 검사 결과를 기록했다.
- 사용자는 실패한 연결에서 같은 커밋 재분석 또는 원본 준비 재시도를 진행한다. 이미 성공한 스냅샷/승인본은 자동 무효화하거나 덮어쓰지 않는다.
- 작업 브랜치 fix/sy-github-response-download-limit. 이번 요청에서 commit/push/PR/main 병합은 수행하지 않았다. 기존 로컬 재시작 기록과 output/playwright 산출물은 보존한다.
- 미확인: 실제 사용자 저장소가 가진 다른 접근/실행 환경 오류까지 해소됐는지는 재시도 후 확인해야 한다. 전체 검사의 시간제한/간헐 실패 4건은 남은 검증 항목이다.
