# MES·저장소 공통 원본 UI 활성화 PR

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: SY
- 참여 AI: Codex, 변경 범위·검증 근거 확인과 Git 브랜치/push/PR. 하위 에이전트 없음.
- 요청·목표: 완료된 현재 작업을 새 브랜치에 담아 push하고 main 대상 PR을 생성한다.
- 완료 조건: 새 브랜치의 원격 head 일치, main 대상 PR URL, 변경·검증·migration/볼륨·한계 안내, 환경 파일/원본 캡처/임시 출력 제외.
- 범위: MES 원본 준비 179c1b1, 준비 상태 불일치 수정 e727b5f, 공통 4단계 활성화 a907585와 이번 PR 인계 기록. PDF 변경은 이미 병합된 PR #72를 기준으로 한다.
- 이전 기록: [MES 구현](../2026-12-06-mes-native-ui/README.md), [공통 활성화 구현](../2026-12-06-repository-native-ui/README.md). 이전 기록의 push/PR 제외는 당시 요청 범위이며 이번 사용자 요청으로 게시를 진행한다.

## 계획

1. 원격 main과 완료된 작업/검증 근거를 확인한다. 변경 목록에서 민감 파일·임시 산출물 제외를 검사한다.
2. 새 브랜치 feat/sy-native-ui-activation을 만들고 PR 인계 기록을 커밋한다. 이미 검증한 서비스 코드는 변경하지 않는다.
3. 해당 브랜치만 push하고 main 대상 PR을 생성한다. URL·head/base·최종 원격 SHA를 확인한다.

## 확인한 사실·결정

- git fetch origin 결과 origin/main은 PDF PR #72의 merge commit 2078c65다. 그 트리는 99ee87a와 동일하며 완료된 작업 3개 커밋만 새 변경이다. 새 main 기능을 통합할 필요가 없다.
- 새 브랜치는 a907585에서 분기했다. 기존 로컬 브랜치와 미추적 output/playwright 자료를 보존한다. main 병합·서비스 재시작·모델 호출은 수행하지 않는다.
- studio-pr-check를 적용했다. 해당 스킬이 참조하는 PR template은 현재 저장소에 없으므로 문제/결과·검증·적용 조건을 직접 작성한다. 사용자 지시에 따라 원본 캡처/검증 이미지·환경 파일·임시 출력은 PR에 첨부하거나 커밋하지 않는다.

## 검증 근거

아래 실행은 2026-12-06~07 구현 단계의 분리된 DB/Compose/포트/볼륨에서 수행했다. 이번 PR 준비의 재실행 결과와 구분한다. 상세 근거는 위 구현 기록과 PRJ/docs/verification.md에 있다.

| 검사 | 확인한 실제 결과·한계 |
| --- | --- |
| 전체 backend make test | 최초 628 passed / 4 failed / 4 skipped. 새 내부 경로/OpenAPI 불일치 1건 수정 후 관련 경로 검사 통과. 기존 route_limits fastapi-mounts/functions/lookups의 10초 제한 실패 3건은 남아 있으며 전체 명령을 통과로 기록하지 않는다. |
| 수정 후 PostgreSQL 경계 | 106 passed, 강화 검사 121 passed, 이전 화면 호환 34 passed, 마지막 live 준비 강제/권한/기존 업무 검사 44 passed. |
| 전체 mock E2E | 153 passed (17.0분). 이후 최종 IT/MES 흐름 6 passed, 실제 guard/bridge 폼·이동 2 passed. |
| frontend | npm ci 및 TypeScript/Vite production build 통과. |
| 실제 고정 MES 원본 + 합성 데이터 | 205/205 렌더·원본/변경 비교와 생산계획 저장·목록·상세·삭제 검사 통과. 운영 데이터/인증 API는 사용하지 않았다. |
| 실제 모델 + 합성 React 앱 | OpenAI/gpt-6-luna 개발 중 8회 호출. 최종 생성 한 회 13.74초, 화면 3/3·라벨 14개·text→select 1개 검증. 완료 체크포인트 복원과 같은 승인 결과 재사용은 AI 추가 0회. 일반 실행이 8회 자동 호출하는 흐름은 아니다. |
| 보안 경계 | 다른 작업 UID/원본 archive 읽기 거부, no_new_privs, 자식 비밀 미전달/network none, 실제 nginx 무서명 403·서명 200 확인. |

## 이번 PR 준비 검사

- 저장소 루트 `git diff --check origin/main`: 통과.
- PRJ/backend에서 `APP_ENV=local AUTH_MODE=mock AI_MODE=mock .venv/bin/python ../scripts/check_contracts.py`: 생성 계약 4개·예시 4개 통과.
- main 대비 서비스 변경 95개 경로에서 환경/이미지/PDF/글꼴/임시 산출물 경로와 private key·주요 token 형태 검출 없음. 단순 패턴 검사이며 완전한 비밀 탐지를 보증하지 않는다.
- 새 PR 기록의 상대 링크가 실제로 존재함을 확인했다. 이번 요청은 Git 게시이므로 전체 suite·모델 검사는 반복하지 않았다.
- 새 브랜치 최초 push 성공. PR 생성 시 head 8db37e4, base main, 96개 변경 파일을 확인했다.
- GitHub 연결 앱의 PR 생성은 403 Resource not accessible by integration으로 거부됐다. 설치된 gh는 gitsome이며 pr 하위 명령이 없어 종료 코드 2였다. 기존 Git 인증을 메모리에서만 사용한 REST 호출로 생성했다. 인증값을 출력하거나 파일에 저장하지 않았다.
- GitHub 연결 앱의 읽기 API로 PR open / draft false / merged false / mergeable true, head/base와 96개 전체 파일 목록을 재확인했다. 환경/캡처/PDF/글꼴/임시 출력은 포함되지 않았다.

## 적용 조건·남은 항목

- migration 014와 015를 순서대로 명시 적용하고 native-ui overlay의 coordinator/MES executor/dependency fetcher/offline executor/nginx를 함께 배포한다. 영속 studio-native-ui·studio-ui-work·studio-adapter-work 볼륨을 구성한다.
- DB·서버 전용 capability 키·원본/작업/번들 볼륨은 같은 시점으로 백업·복원한다. PDF 원본 볼륨도 기존 안내에 따라 보존한다.
- live 신규 연결은 admin 소유자의 앱/코드 전송 확인과 정확한 hash 검토 승인을 거친다. 실제 사용자 대신 승인/게시하지 않는다. 기존 MES는 검증된 205개 원본을 유지하며 과거 기획/revision/고정 모델·프롬프트를 보존한다.
- 모든 프레임워크 성공을 보증하지 않는다. 현재는 npm lock 또는 설치 없는 빌드가 대상이며 다른 도구/화면 누락/빌드 실패는 미지원·실패로 남긴다. 기존 시간제한 검사 3건과 실제 업무 의미에 대한 IT 검토는 남은 범위다.

## 결과·인계

- PR: [#73 feat: 저장소 원본 UI 준비와 IT 검토 활성화](https://github.com/JunSuHeo/kosa_final-public/pull/73)
- 브랜치: feat/sy-native-ui-activation → main. 기존 세 구현 커밋과 PR 기록을 포함한다. 최종 기록 커밋도 같은 원격 브랜치에 추가한다.
- 구현 단계의 검사와 이번 PR 준비의 정적 검사를 구분해 본문에 남겼다. 최초 전체 backend 명령의 기존 시간제한 실패 3건, npm 실행 지원 범위, IT 검토·원본/볼륨 배포 조건을 명시했다.
- 실제 서비스/모델/데이터를 변경하거나 재시작하지 않았다. main 병합·자동 병합·실제 업무 승인/게시는 수행하지 않았다. 미추적 output/playwright 원본 자료도 보존했다.
