# 보안 역할 검토: 취약 유형 분류 + 개인정보 마스킹

- 담당: JS
- 날짜: 2026-12-10 (Asia/Seoul)
- 브랜치: js/security-review-pii-2026-12-10

## 목표
역할 검토의 보안 역할이 설계 단계 취약 가능성을 OWASP Top 10 유형으로 분류하고, 개인정보 마스킹(화면·목록·내보내기·로그·알림 노출, 마스킹 해제 권한·감사)을 확인하게 한다.

## 결정
- 실제 코드 취약점 판별(SAST·전체 코드 분석)은 범위 밖. 근거는 기존처럼 기획 항목·발췌 인용만 쓴다.
- 출력 스키마는 바꾸지 않는다. 유형은 지적 제목 앞 `[A01 접근 제어 실패]` 형식으로 표시한다.
- 프롬프트 파일은 덮어쓰지 않는다(backend.md 규칙): `review.security.v2.md` 추가, 조합 버전 `+roles.v1` → `+roles.v2`. 기존 roles.v1 검토는 v1 파일로 재개·재시도한다.

## 완료 조건
- 새 검토는 roles.v2 조합 버전으로 기록되고 보안 역할만 v2 지침을 받는다.
- 기존 roles.v1 검토 재개·재시도가 그대로 동작한다.
- `test_role_reviews.py`, `test_native_ui.py` 통과 (mock, 격리 DB).
- PRJ/rules/backend.md, project.md, README.md, docs/spec/README.md의 버전 표기 갱신.

## 변경
- 추가: `PRJ/prompts/review.security.v2.md` (v1 + OWASP 2021 유형 접두사, 개인정보 마스킹 점검 5항목·문제 조건 4개·예시)
- `PRJ/backend/app/role_reviews.py`: 조합 버전 `+roles.v2`, `LEGACY_ROLES_VERSIONS`(roles.v1 5개), `ROLE_FILE_VERSIONS={"security":"v2"}`, `pinned_version_allowed`로 run_agent·process_role 버전 검사 통합
- 테스트: `test_role_reviews.py`(security v2 파일 사용, roles.v1 재개 2건 추가), `test_native_ui.py` 기대 버전
- 문서: PRJ/rules/backend.md, project.md, README.md, docs/spec/README.md, docs/spec/repository-native-ui.md

## 검증 (mock, 격리 compose 프로젝트 `studio-sectest`, 서비스 DB·모델 키 미사용, Codex gpt-6.1-terra medium 워커 실행)
- test_role_reviews.py + test_native_ui.py + test_stage_evidence.py: 82 통과 / 3 실패
- backend 전체: 767 통과 / 4 실패 / 5 skip
- 실패 4건: test_native_ui.py:72·198·227(원본 UI 게시 준비 확인·수정 횟수 409), test_attachments.py:329(수정 409). 역할 검토와 무관한 기대값이며 이번 diff가 건드리지 않은 테스트. main에서도 실패하는지는 미확인.
- 미실행: 실제 모델 호출(지적 title 접두사 반영 여부)

## 인계
- 커밋·PR 미작성(요청 대기).
- 남은 일: 실패 4건이 main 기존 실패인지 확인, 필요 시 live 1회로 보안 역할 출력 형식 확인(유료).
