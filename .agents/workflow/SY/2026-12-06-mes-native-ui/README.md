# MES 관리자 웹 원본 UI 준비·활성화

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 진행 중
- 담당: SY
- 참여 AI: Codex, 구현·검증. 하위 에이전트 없음.
- 기준: PDF [PR #72](https://github.com/JunSuHeo/kosa_final-public/pull/72)의 후속 브랜치 feat/sy-mes-native-ui-preparation. PDF PR과 main에는 이 변경을 넣지 않는다.
- 목표: StandardMES의 mes_fe 전체를 원본 화면으로 준비하고, 준비 전 게시·새 대화 생성을 차단한다.
- 완료 조건: 연결 자동 예약·재개·재시도, 개발자 어댑터, 전체 화면 목록/검증, 원본 보존+선언된 변경, 명확한 오류 표시, 소유권·기존 revision·현재 모델 보존, 격리 검증 후 MES 시범 적용.

## 계획

1. 준비 상태·불변 번들·API·게시/생성 gate 구현 → 격리 PostgreSQL 회귀.
2. 고정 커밋의 MES 원본 UI 어댑터·별도 빌드 worker 구현 → 관리자 화면 목록·렌더·원본 비교.
3. 원본 기준/변경 계약·생성 입력·시안/편집/모의 테스트 연결 → 원본 필드 보존·명시적 변경만 검사.
4. 문서·실행 구성·백업 안내 갱신, 격리 통합 및 실제 고정 커밋 검증 → MES만 적용.

## 조사 근거와 결정

- root/PRJ AGENTS, rules 전 영역, source-ui-runtime/repository-ui-wireframes 계약, source_api/worker/SourceSettings/Wireframes를 확인했다. caveman·studio-pr-check·supabase-postgres-best-practices·playwright 지침을 따른다.
- 대상 저장소 uzini-1412/standard-single-process-mes. 기존 MES 고정 기준 b6cf54b23959601d0f2523c141bbaeb02aefa1bc에는 원본 생산계획 목록·등록·상세·수정 화면이 있지만 제한된 코드 분석본에 빠져 있었다.
- 전체 원본을 고정 커밋으로 별도 빌드한다. AI 어댑터 생성은 하지 않으며 미지원은 개발자 구현 대기다. 다른 저장소와 MES의 다른 앱은 현재 흐름을 유지한다.
- 비교는 같은 커밋·브라우저·해상도·합성 데이터·고정 시간의 원본 화면을 기준으로 한다. 운영 API/데이터/인증은 사용하지 않는다.
- 기존 업무도 UI 준비와 재게시 후 새 대화를 허용한다. 기존 대화·확정본은 열람/내보내기를 유지하고 고정 revision·작업 지침을 수정하지 않는다.


## 구현 인계

- migration 014: 소유자/분석본 연결, 준비 큐·성공 불변 행·RLS·런타임 권한·게시본 UI 기준을 추가했다. 기존 revision과 프롬프트는 수정하지 않았다.
- 연결/기존 MES 자동 예약, 소유자 재시도, 미준비 게시·새 기획 409, 추가 UI 전송 동의·재게시 fingerprint를 서버/화면에 적용했다. 다른 저장소는 기존 동작을 유지한다.
- 별도 단일 DB 조정 worker와 서비스 비밀 없는 비루트 executor를 영속 작업 볼륨으로 분리했다. 원본 고정 커밋 전체를 받고 개발자 소유 빌드만 실행한다. 15분 제한, 재시작 재개, 내용 해시가 같은 성공 캐시 재사용과 이전 번들 보존을 구현했다.
- mes_fe 원본 App/MainLayout/Sidebar/페이지/CSS/팝업을 opaque iframe에서 실행한다. API·인증·권한·시간·글꼴은 고정 합성 자료이며 외부 통신을 막는다. 원본 package/lock·글꼴·검증 도구 해시를 고정한다.
- 원본 관리자 메뉴·상위 동적 모드·페이지·팝업·보조 템플릿 총 205개를 목록화했다. 다른 앱의 대시보드 이동은 별도 앱으로 표시한다. 보조 템플릿은 검증하되 모델 업무 후보에서 제외한다.
- 원본 요소 라벨과 생산계획 비고의 control/options/required를 선언했다. 미지원 추가/삭제는 검토 blocking이다. 썸네일·상세·직접 라벨 편집·모의 테스트는 같은 원본과 변경을 사용한다. 실패 시 기본 폼으로 대체하지 않는다.
- 새 mes.native.v1과 review.native.v1만 추가했다. 전체 문답·PDF·선택한 원본 근거를 상세 생성/의미 검토/단일 수정에 전달하고, 두 번째 AI 수정을 계속 차단한다. 문서/코드/UI 근거는 구분한다. 내보내기는 고정 DB 카탈로그를 사용한다.
- 원본 조작 중 선택한 행이 초기 fixture로 바뀌지 않도록 최초 진입 preset과 실제 이동을 구분했다. iframe 기본 confirm 대신 MES의 기존 showConfirm을 연결했다. 변경은 합성 상태에만 저장되며 Studio 승인과 무관하다.

## 검증 (최종 확인 중)

- 전체 격리 backend: 614 passed, 4 skipped, 2 failed (596.37초). 기존 route_limits functions/lookups의 10초 subprocess timeout이다. PDF 단계에서 원격 main에서도 재현한 항목이며 관련 분석 코드를 수정하지 않았다.
- 이후 최종 대상 회귀: 91 passed (84.99초). native 준비/소유권/승인/단일 수정/역할 검토/내보내기, PDF·기존 UI·업무·이전 호환을 포함한다.
- 전체 격리 E2E: 147 passed, 3 failed (19.8분). 기존 모바일 로그아웃 navigation race 1건과 신규 시안 테스트의 클릭 대상 2건이었다. 썸네일 중첩 재시도 버튼을 상세 재시도로 정리하고 테스트를 수정한 뒤 관련 4개 재검증이 통과했다. 최신 전체 재실행으로 표현하지 않는다.
- frontend npm ci·TypeScript/Vite build, 생성 계약 4개/예시 4개, git diff --check 통과.
- 실제 공개 고정 소스 b6cf54b23959601d0f2523c141bbaeb02aefa1bc를 사용하는 격리 컨테이너에서 205/205 렌더와 원본/라벨/선택 입력 비교를 통과했다. CPU 제한 환경에서 늦게 열리는 팝업/제목 대기를 보완했다. 최종 조작 검사를 포함한 새 버전은 재검증 중이다.
- 로컬 동일 소스 비교: 변경 없는 DOM/픽셀, 라벨 외 DOM/픽셀, 선택 입력 외 필드·배치, controlled 선택, 품목 선택→저장→목록→선택 행 상세→확인 후 삭제 모두 통과했다. 이 결과는 실제 원본 UI+합성 API이며 실제 모델 판독/운영 데이터 검사가 아니다.
- 검증 도중 ui-builder를 중단/재시작해 동일 preparation ID의 진행/결과 보존을 확인했다. 미완료 빌드는 전체 성공 전 활성화되지 않는다.
- 실제 서비스는 이 단계까지 재시작하지 않았다. 기존 로컬 실제 모델은 OpenAI gpt-6-luna/live, 인증은 Supabase다.


## 최종 격리 결과·로컬 적용

- 최종 컨테이너 preparation d4fcfbeb-f143-4602-94a9-5dbafd127bc3: 205/205, failures 0. 원본 픽셀/라벨 외 픽셀/다른 필드 보존/controlled 선택/원본 저장·상세·삭제/opaque origin 모두 true다.
- 성공 후 ui-builder와 ui-executor를 재시작했다. 새 작업 없이 동일 preparation ID와 ready 205/205를 유지했다.
- 최종 source-ui-runtime/login 브라우저 묶음 14 passed (1.1분). 레거시 원본 UI fallback과 MES fallback 금지·직접 편집 보존을 함께 확인했다.
- 실제 로컬 배포: 기존 API·worker·web을 중지한 뒤 관리 컨테이너에서 014를 명시 적용하고 새 API·worker·web·ui-builder·ui-executor·native-ui를 시작했다. 처음 관리 명령을 migrate만 전달해 실행 파일 없음으로 실패했고 DB에 접근하지 않았다. python -m app.manage migrate로 수정해 적용했다. 안내에도 정확한 호출을 반영했다.
- 배포 전후 projects 35/revisions 38/attachments 0/sources 4 유지. RLS 활성 확인. health는 Supabase 인증, OpenAI gpt-6-luna/live 그대로이며 웹 5178/API 8014 정상이다. 실제 MES 원본 준비가 자동 시작됐다. 실제 사용자 게시·승인·추가 모델 호출은 하지 않았다.
- GitHub 재확인 시 PR #72가 작업 도중 외부에서 이미 병합된 상태였다(merge commit 2078c65f05311f0e975920e51f43128f7dc3c8ea). 이 에이전트는 병합 요청을 실행하지 않았다. MES 코드는 별도 후속 브랜치에만 남긴다.

- 스테이징 검사: 69개 파일에 환경 파일·화면 캡처·원본 글꼴·임시 출력·키 패턴 없음. 원문 보존한 OFL.txt 21행의 후행 공백 1건만 전체 diff --check에서 보고된다. 이 라이선스 파일을 제외한 staged diff 검사는 통과했다. 앞선 unstaged diff 검사는 신규 파일을 포함하지 않았으므로 전체 신규 파일 검사 결과로 해석하지 않는다.
- 분리 검증의 네 Compose 프로젝트와 DB/번들/작업 볼륨을 정리했다. 실제 planning-studio-supabase와 다른 기존 앱·MySQL은 정리 대상에서 제외했다.

- 최종 검토에서 새 커밋의 미연결 Page가 source_only로 조용히 제외될 수 있음을 발견했다. 확인된 보조 화면 두 개만 허용하고 나머지는 개발자 화면 연결 오류로 준비를 실패시킨다. 고정 카탈로그에 가상의 미연결 Page를 추가한 검사로 실패를 확인했다. 기존 205개 화면 카탈로그는 동일하다.
- OFL 원문의 후행 공백만 정리해 전체 staged diff 검사도 통과하도록 했다. 라이선스 문구는 보존한다. 두 변경을 포함한 새 내용 버전은 기존 성공 캐시와 구분해 로컬에서 자동 재준비한다.
