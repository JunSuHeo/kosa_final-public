# 저장소 공통 원본 UI 활성화

- 담당: SY
- 상태: 완료
- 목표: admin(IT)의 업무 연결에서 웹 앱 선택 → AI 어댑터 초안 → 격리 검증 → 검토/승인·활성화를 서비스 안에서 수행한다. MES 원본 UI 품질·기존 번들/작업 버전을 보존한다.
- 완료 조건: 신규 연결의 공통 준비, 웹 앱 탐색/선택, 버전 고정 AI 어댑터 초안·관리자 검토, 별도 실행기 검증/실패/재시작/재시도, 미준비 게시·새 대화 차단, 원본 전체에 선언된 변경만 적용, API/DB/브라우저 격리 회귀·계약·안내 갱신.
- 계획: 1) 준비/앱/어댑터 계약과 권한·저장 구현 → PostgreSQL 경계 검사. 2) 원본 수집·AI 초안·키 없는 격리 실행/검증 구현 → 합성 저장소 실제 빌드. 3) IT 연결/검토 화면과 공통 기획 연결 → 브라우저 검사. 4) 문서/이전 호환/격리 전체 검사·인계.
- 기준: 로컬 MES 후속 브랜치 e727b5f에서 분기. GitHub push/PR/main 병합은 이번 요청에 포함하지 않는다. 모델·실제 사용자 데이터·인증을 변경하지 않는다.
- 도구/지침: root/PRJ AGENTS, rules 전 영역, studio-pr-check·supabase-postgres-best-practices·playwright를 적용한다. 하위 에이전트 없음.
- 결정: 일반 사용자와 기존 DEVELOPER 역할은 어댑터 승인자가 아니다. ADMINISTRATOR인 업무 소유자가 앱·코드·비교/검증을 확인하고 승인한다. 지원되지 않는 실행 환경·누락 화면은 준비 완료나 기본 시안으로 대체하지 않는다.


## 조사·구현 인계 (2026-12-07)

- 기존 MES 작업은 e727b5f까지 보존하고 feat/sy-repository-native-ui-activation에서 작업한다. 기존 운영 서비스는 아직 재시작하지 않았다.
- migration 015에 저장소 prepare_ui, 공통 studio_ui_setups 상태·고정 모델/프롬프트·앱/원본 목록·어댑터/검증 hash·검토 이력·개별 executor UID, 원본 UI 전용 capability 키를 추가했다. RLS/서버 권한과 소유권·검토 불변 trigger를 적용한다. 완료된 014 번들은 변경하지 않는다.
- 신규 서비스 연결 양식은 모든 저장소에 prepare_ui=true를 전송한다. 기존 non-MES 연결은 migration에서 공통 준비로 전환한다. 최종 live 서버는 prepare_ui 생략/false도 true로 강제한다. mock 검증의 구형 v1 fixture만 false 기본값을 유지하며, true로 등록/전환한 연결을 API로 다시 false로 바꾸는 경로는 없다. 기존 MES는 기존 완성된 원본을 유지한다. 신규 MES의 mes_fe 선택은 전용 어댑터를 재사용한다.
- 공통 단계: 원본 전체 고정 트리 수집·웹 앱 탐지 → IT 앱/원본 코드 전송 확인 → 현재 고정 모델의 ui.adapter.v1 초안 → 격리 실행·원본 비교 → 서비스에서 코드/명령/PNG 검토 → admin(IT) 승인 → 기존 게시 동의/새 기획. 일반 DEVELOPER 역할을 승인자로 확장하지 않는다.
- 모델 생성 코드가 실행되는 범위를 사용자 승인에 맞춰 새 어댑터 검증 경로에만 둔다. API/Studio 앱에서는 실행하지 않는다. 별도 offline 컨테이너의 작업별 UID·no_new_privs로 실행한다. 네트워크가 있는 의존성 수집기는 원본/어댑터를 읽을 수 없는 상태에서 package/lock만 받아 npm ci --ignore-scripts를 수행한다. source/adapter는 그 과정이 끝난 뒤 offline 자식에만 읽기를 허용한다. 실제 키·DB·PDF·Docker socket은 두 컨테이너에 전달하지 않는다.
- API/work volume은 소유자/IT 검토 자료용이고, 미검토 원본은 스크린샷으로만 확인한다. 새 런타임은 해당 준비 번들에만 유효한 최대 2시간 capability URL을 사용한다. 사용자 JWT는 원본 iframe에 보내지 않으며 private 원본의 UUID 직접 접근은 거부한다.
- 카탈로그·검증 스크립트는 모델 결과를 신뢰하지 않고 서버/전용 검사기가 만든다. 원본 파일 참조·발견한 Page/View/Dialog 등 누락, unique 요소, 원본 vs 무변경 DOM/PNG, 라벨 외 보존, 선언한 input→select의 배치/입력 연결을 검사한다. 실패/미지원은 활성화하지 않는다. 플랫폼 도구/잠금 파일이 없거나 원본 마운트가 불가능하면 구체적인 보완 이유를 남긴다.
- 새 native.source.v1 / review.native.source.v1을 추가해 일반 앱의 고정 원본과 변경 정의를 전달한다. 기존 MES/역할/기획 지침·revision·모델을 보존한다. 최초 짧은 초안·단일 AI 수정 흐름은 공통 원본에서도 유지한다.
- 초기 대상 DB 검사 26 passed (18.45초). 초기 IT 선택/코드 확인/승인/미지원 재시도+기존 게시/재분석 복구 E2E 4 passed (21.4초). 프런트엔드 재현 설치·빌드 진행 중/후속 결과 추가 예정.
- 실제 합성 HTML 저장소를 별도 Compose/DB/볼륨으로 원본 수집→앱 선택→모의 어댑터→offline 실행했다. 원본/무변경 DOM·PNG는 통과했고, 영어 라벨을 한국어 시험 문구로 바꾸며 글꼴 높이가 달라지는 오탐을 발견해 같은 언어의 시험 문구로 보완했다. 선언된 input 변경과 캐시/최종 실행을 후속 검증 중이다. 실제 모델 어댑터 생성 품질은 아직 검증하지 않았다.


## 최종 구현·검증 인계 (2026-12-07)

- 공통 준비/검토 API, migration 015, 안전한 전체 고정 원본 수집·웹 앱 선택, 현재 모델의 버전 고정 어댑터 초안, 분리된 npm 수집/네트워크 없는 작업별 UID 실행/검증, IT 코드·원본 PNG 검토/정확한 hash 승인, 원본 번들 capability, 게시/새 대화 차단을 구현했다. 신규 live 연결은 raw API의 prepare_ui=false로 준비 단계를 우회할 수 없다. 기존 DEVELOPER 역할과 승인 revision은 유지한다.
- 공통 원본은 모든 선언 요소/라벨, 고유 제목, 원본 vs 무변경 DOM·PNG와 라벨 외 배치를 검사한다. input 자체/하위 컴포넌트에 대한 label, 날짜/숫자/읽기 전용 입력의 선택 변환, 누락 build 파일과 원본 화면을 차단한다. 라벨은 원본 상자 크기를 유지한다. 변경 없는 PNG는 정확히 비교한다. 라벨 외 픽셀은 실제 관찰한 경계 반올림만 RGB 1단계·최대 16픽셀까지 허용하고, 그 이상/alpha 차이는 실패다.
- 원본 화면이 검증한 고유 제목의 다음 화면으로 이동하면 원본 상태를 유지해 계획 화면으로 연결한다. allow-scripts만 유지하면서 실제 외부 제출 없이 원본 폼 handler로 클릭/Enter를 전달한다. 원본의 preventDefault도 존중한다.
- 과거 non-MES 기획의 기존 렌더러는 유지한다. 새 대화는 원본 기준을 필수로 고정한다. 승인 번들 누락 시 기존 검토 결과는 불변으로 두고 새 준비를 재시도할 수 있다.

| 검사 | 실제 결과 |
| --- | --- |
| 전체 backend make test | 최초 628 passed / 4 failed / 4 skipped, 724.69초. 새 내부 인증 경로/OpenAPI 불일치 1건 수정. 나머지 3건은 변경하지 않은 route_limits fastapi-mounts/functions/lookups 10초 timeout. 이전 변경 전 기록에서도 재현됨. 전체 명령 실패를 보존한다. |
| 경로/transfer/활성화 | 수정 후 격리 106 passed, 46.69초 |
| 강화된 경계/경로/MES | 121 passed, 34.40초 |
| 최종 이전 화면 호환/활성화/MES/런타임 | 34 passed, 16.42초 |
| 전체 mock E2E | 153 passed, 17.0분 |
| 최종 IT 연결/검토/승인/미지원·MES 게시 복구 | 6 passed, 36.4초 |
| 실제 guard/bridge 폼 클릭·Enter·제출 취소·선택값·단일 쓰기·이동 | 2 passed, 2.9초 |
| frontend | 최종 npm ci 및 TypeScript/Vite 프로덕션 빌드 통과 |
| 정적 계약 | 생성 계약 4개·예시 4개, compileall, owned JavaScript 구문, git diff 공백 검사 통과 |

- 실제 합성 HTML 저장소: 수집/앱 선택/mock AI/원본 빌드/DOM·PNG/라벨/선택 입력을 검사했다. 실제 모델 검증과 구분한다.
- 실제 모델 openai/gpt-6-luna: 합성 React 앱으로 개발 중 8회 생성했다. npm 설정 경로 충돌·플러그인/환경 경로·누락 파일·잘못된 요소/미지원 날짜 입력·버튼 줄바꿈·미세 래스터 반올림을 잡아 보완했다. 최종 실제 생성 한 회는 13.74초, 원본 App·SessionProvider·CSS를 사용한 목록/등록/권한 상태 3/3, 라벨 14개, text→select 1개를 검증했다. 일반 실행에서 자동 8회 호출하지 않는다.
- 저장된 실제 AI 결과를 합성 체크포인트로 새 작업에 재구성해 AI 추가 0회로 최종 manifest에서도 3/3 검증했다. 이는 모델 호출 중 강제 종료가 아니라 모델 완료 체크포인트 복원 검사다. 같은 코드·앱·어댑터·검증의 승인 결과 재분석은 AI·빌드 0회로 review를 재사용했다.
- 실제 보호된 최종 원본 iframe에서 긴급 선택값이 원본 React state와 모의 저장 뒤 목록 행에 유지됐고 메모리 쓰기 1회, studio-navigate, runtime 오류 0을 확인했다. 임시 검증 호스트의 UTF-8 누락과 로컬 CLI 브라우저 경로 설정 오류는 검증 환경을 수정했다. 제품의 실제 사용자 데이터를 테스트하지 않았다.
- 실제 컨테이너: root archive·다른 작업 UID 디렉터리 읽기 실패, no_new_privs=1, 자식 환경에 DB/모델/GitHub 키 미전달, executor network_mode=none. 실제 nginx 무서명 UUID 403/서명 index·asset 200을 확인했다.

## 적용·남은 범위

- planning-studio-supabase만 이미지 갱신·migration 015·서비스 재시작했다. 다른 실행 서비스/DB/볼륨을 건드리지 않았다. 적용 직전 일반 job/review/code/api_spec 진행 수는 모두 0이었다.
- 적용 전후 프로젝트 37, revision 40, PDF 0, 연결 5개로 동일했다. 실제 웹 localhost:5178, API localhost:8014/health는 ready / Supabase / live / OpenAI gpt-6-luna를 유지했다. 기존 MES는 205/205, 원본 HTTP 200이고 이전 불변 번들도 보존된다.
- 실제 기존 non-MES 연결 4개는 앱 선택 대기 1, 분석 실패 2, 웹 앱 미탐지 1로 남는다. 실패 이유는 GitHub 분석 응답 상한, 기존 코드 분석 실패, 실행할 웹 앱 없음이다. 실제 연결의 앱/코드 전송 동의·어댑터 승인·업무 재게시는 사용자가 IT 화면에서 수행해야 하며 임의로 승인/게시하지 않았다. 앱 선택 전 외부 모델 호출을 시작하지 않는다.
- 모든 프레임워크/저장소를 자동 성공으로 검증하지 않았다. npm 고정 lock 또는 설치 없는 빌드 외의 실행 도구/워크스페이스/플랫폼은 미지원 사유와 재시도를 제공한다. 실제 원본 업무 전체의 의미 검증은 IT 검토를 포함한다.
- 이번 작업은 로컬 feat/sy-repository-native-ui-activation이다. GitHub push/PR/main 병합은 수행하지 않는다. 실제 API 키·JWT·환경 파일·사용자 원본·검증 이미지/임시 산출물을 Git에 넣지 않는다.


### 최종 확인

- live 연결의 prepare_ui 생략/false 우회 차단·admin 전용 생성·기존 기획/게시/배정 최종 격리 검사 **44 passed (42.30초)**. mock v1 fixture의 이전 계약과 실제 live 강제 준비를 구분했다.
- 최종 API/worker/coordinator·웹 안내를 실제 서비스에 반영하고 health/model/data/MES 원본을 다시 확인했다. 기존 데이터 수 37/40/0/5와 MES 205/205·원본 HTTP 200을 유지했다.
- 실제 연결은 검토/동의 대기·실패 상태만 표시하고 실제 사용자를 대신해 승인/게시하지 않았다. 분석 실패·미지원 3개 연결의 후속 조치는 소유자 IT의 분석 범위/웹 앱·실행 환경 확인이다.
- 격리 Compose 프로젝트/합성 DB·파일 볼륨과 검사 브라우저를 정리하고 임시 실제 모델 자격 파일을 제거했다. 기존 output/playwright 산출물과 실제 서비스 볼륨·환경 파일은 보존했다.
- 계약 4개/예시 4개 및 git diff 공백 최종 검사 통과. 최초 전체 backend 명령의 시간제한 실패 3건은 이번 범위 밖의 남은 검증 항목으로 인계한다.
