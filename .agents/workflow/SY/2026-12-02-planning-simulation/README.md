# 초안 생성 고도화와 모의 테스트 시안

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 구현 완료 (운영 반영·live 평가 미실행)
- 담당 팀원: SY
- 참여 AI: Codex 단독
- 목표: 합의 구조화·충돌 질문·정책 기반 생성·BDD·제한된 JSON 모의 실행·의미 검토.
- 완료 조건: 질문 대기·최초/수정안·승인·공유·export 호환과 격리 검증.
- 범위: PRJ 서버·프런트엔드·프롬프트·계약·테스트·안내. 운영 환경 변경 제외.
- 계획: 계약/실행기 → 생성/질문 API → 체험 UI → 격리 검증/문서.
- 결정: 체험은 메모리에만 유지, 수정 요청에만 맥락 저장. 중요 충돌 미해결은 대기.
- 근거: PRJ/AGENTS.md, rules/project·backend·frontend·infra.md, docs/spec와 관련 코드/테스트.

## 검증

아래 실제 검증 결과를 참고한다. 실제 모델 호출 없음.

## 구현 인계

- 상태: 구현 완료. 운영 반영·live 품질 평가는 미실행.
- 서버: planning_schema/planning/planning_pipeline/planning_mock 모듈, business.v3 프롬프트를 추가했다. 새 업무 대화의 생성·수정·보정 job에 적용한다. 저장된 대화를 cutoff까지 구간 처리하며 사용자/코드 근거와 이전 정책 ID 보존을 검사한다.
- 중요한 충돌은 회차별 질문으로 대기한다. 질문/답변은 각각 assistant/user 이력에 남기고 같은 회차 답변은 멱등 처리한다. 미정은 대기를 유지한다. 질문 대기에는 worker를 점유하지 않는다.
- PRD·기능·흐름·시안은 공통 정책을 읽는다. 정책 추적·BDD·제한된 JSON 모의 동작을 생성하고 별도 의미 검토와 최대 한 번 보정한다. 남은 차단은 승인할 수 없고 수동 편집으로 기존 의미 차단을 제거할 수 없다.
- Snapshot.planning은 선택 필드다. 기존 job/revision 계약은 유지한다. 승인·수동 편집·역할 검토의 정책/시나리오 근거·공유 응답 필터·Markdown/JSON export를 연결했다. 신규 DB 테이블/마이그레이션/의존성 변경은 없다.
- 프런트엔드: 시안 모의 테스트에서 추천 시나리오·자유 입력·선택 제한·가상 등록/상태 변경/이동·초기화·맥락 있는 수정 요청을 제공한다. 상태는 메모리에만 유지한다. 미정/미지원 사례는 성공 판정하지 않는다. 기대 표의 행도 비교한다.
- 문서: docs/planning-simulation.md, rules/project·backend·frontend, README, 생성 계약 JSON과 합성 예제를 갱신했다.

## 실제 검증

- 격리 PostgreSQL 최종 관련 검사: `test_planning_pipeline`, `test_business_planning`, `test_shared_projects`, `test_role_reviews` — **38 passed**. mock 모델 및 실제 DB/API 경계 검사. 긴 대화·재개·다중 질문 회차·의미 차단·수동 연결 파손·공유·승인·export 포함.
- 전체 `make test` 재실행 당시 **396 passed, 1 skipped, 3 failed**. 실패는 수정하지 않은 `test_route_limits`의 fastapi-mounts/functions/lookups 10초 제한이다. 최종 후속 경계 검사는 위 관련 테스트로 검증했다.
- 원인 구분: HEAD의 PRJ/backend를 /tmp로 추출하고 읽기 전용 마운트/PYTHONPATH로 원본 route_verification을 실행했다. 위 3개가 각각 10.05/10.06/10.08초 시간 초과로 동일 재현됐다. 해당 구현·시간 제한은 이번 범위에서 변경하지 않았다.
- 격리 실제 브라우저: 대화/초안/수정/공유/입력 복원/모의 체험 관련 **22 passed**. 최종 독립 모의 테스트도 **1 passed**, 모바일 산출물 화면에서 조작·수정 요청·새로고침 초기화 확인.
- `simulation.test.ts`: **6 passed**. 수량/필수값/guard/가상 등록·선택·갱신·초기화·미정/미지원·기대 표 판정.
- 계약 검사: **4 generated contracts and 4 examples verified**. 프런트엔드 빌드·Python compileall·git diff --check 통과.
- 브라우저 최초 실행은 libnspr4/libnss3/libasound2 누락으로 실패했다. sudo 권한이 없어 시스템에 설치하지 않고 /tmp에 패키지를 풀어 LD_LIBRARY_PATH로 재검증했다. 설치 실패와 실행 성공을 구분한다.
- 화면 근거: PRJ/.research/output/playwright/planning-simulation/mobile.png (합성 데이터, Git 제외).
- 모든 Compose 검증은 별도 프로젝트·DB·포트·볼륨을 사용하고 정리했다. 실제 서비스 설정/DB/모델/서비스 재시작·배포는 하지 않았다.

## 남은 검증과 한계

- 실제 모델 호출은 하지 않았다. live의 추출 정확도·반례/누락 탐지·시안 정합성·실제 시간/비용은 별도 서비스 테스트가 필요하다. mock fixture 통과를 live 품질 근거로 사용하지 않는다.
- 시안은 평면 가상 데이터와 제한된 비교·조건·동작만 지원한다. 복잡한 산식·외부 연계·동시성·실제 자동 테스트 실행은 지원하지 않는다.
- 전체 회귀의 기존 시간 제한 3건은 환경·기존 구현 성능을 별도로 조사할 항목이다.

## 로컬 확인 요청 후 상태 확인

- 사용자가 로컬 실행을 요청했다. `make ps`에서 planning-studio-supabase의 API/worker/web이 이미 실행 중임을 확인해 재시작하지 않았다.
- 웹 http://localhost:5178 HTTP200, API 8014 /health HTTP200·database ready·Supabase 인증·live OpenAI gpt-6.1-sol을 확인했다. 실제 모델 호출은 하지 않았다.
- 제공 중인 웹 번들에 모의 테스트 UI가 있고, 실행 API의 main/planning_pipeline/planning_schema 파일 해시가 현재 작업 파일과 일치한다.
- 이 확인에서 서비스 설정·데이터·모델을 변경하지 않았다. 사용자 브라우저의 실제 접속은 미확인이다.
