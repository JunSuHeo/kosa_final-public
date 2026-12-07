# 바닐라 JavaScript 공통 원본 UI와 그리팅 복구

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료 — 실제 그리팅 118/118, admin(IT) 검토 대기
- 담당: SY
- 참여 AI: Codex, 공통 가상 브라우저·일회 초기화·원본 라우팅·새 지침·검증·배포. 하위 에이전트 없음.
- 목표: 바닐라 앱도 원본을 보존해 4단계 준비를 수행하고 그리팅 고정 커밋 3bc3b957db60ba71332f2757fc3fd75e905ba683을 전체 검증 뒤 IT 검토 대기로 복구한다. 활성화·게시 승인은 사용자에게 남긴다.
- 완료 조건: 이벤트/타이머 초기화 1회, 경로/query/뒤로가기·합성 상태 보존, 모호/숨김 제목 오대응 방지, 원본/무변경 DOM·PNG 및 선언 변경 보존, 원래 모델·승인/격리 유지, 분리된 backend/E2E/계약·실모델 검증과 실제 준비 review.
- 근거: root/PRJ AGENTS, rules 전 영역, 원본 UI 계약/공통 실행기/기존 검증. studio-pr-check·playwright·supabase-postgres-best-practices를 적용한다.
- 범위: 연결 저장소는 수정하지 않는다. 기존 다운로드 제한 해제/로컬 기록·캡처는 보존한다. 공개 API/DB/프로토콜은 유지하고 새 준비에 ui.adapter.v2만 고정한다.

## 계획

1. 공통 browser helper와 원본 라우터 연결·숨김 제목 판정을 구현하고 합성 실제 iframe에서 반복/상태/보존을 검사한다.
2. 새 지침·신규 준비 버전과 계약을 갱신하고 이전 v1/MES·승인 경계를 격리 검사한다.
3. 그리팅 고정 원본의 전체 라우팅/주요 상태 카탈로그와 실제 모델 어댑터를 분리된 실행기에 검증한다.
4. 준비 worker 유휴 확인 후 새 버전 배포, 이전 실패를 보존해 같은 원본·앱·모델/동의 범위의 새 준비를 IT 검토 대기까지 진행한다.

## 초기 사실

- 실패 setup 0ad26e77-115c-4b9e-b718-faa88cd5d63e는 unsupported이며 AI가 teardown/reset API 부재를 이유로 빌드 전 중단했다. 실제 원본은 Vite+바닐라 JS, 16개 안전 파일이다.
- src/main.js가 원본 shell과 전역 이벤트/타이머를 한 번 설치하고 startShop을 호출한다. src/shop.js는 localStorage 합성 상태와 navigate/popstate 라우팅을 사용한다. 원본을 반복 import/초기화할 필요가 없다.
- DOM의 숨겨진 홈 h1과 현재 화면 h1이 함께 있으므로 원본 경로 및 표시된 제목만 이동 판단에 사용해야 한다.
- 새 helper는 실제 location/history·capability URL을 바꾸지 않고 원본 빌드에만 가상 연결을 적용한다. sandbox allow-scripts·네트워크 차단·외부 이동 금지·기존 비교/승인은 유지한다.


## 구현·검증 중간 인계

- 공통 browser helper: 원본에만 Vite define으로 가상 location/history를 연결한다. 실제 iframe URL·서명은 유지하며 외부 이동은 차단한다. 최초 load callback은 1회이며 같은 화면/시안 변경은 상태를 보존한다. 원본 popstate를 사용한다.
- bridge는 정확한 경로/query를 URL 정규화해 우선하고 표시된 제목으로만 보조 대응한다. 숨긴 홈 제목과 중복 제목은 임의 대응하지 않는다. 새 준비는 ui.adapter.v2를 명시하고 기존 v1 행/파일과 MES 어댑터는 유지한다.
- Chromium 로컬 라이브러리 경로 오류로 첫 E2E를 중단했다. 올바른 LD_LIBRARY_PATH로 재실행한 전체 E2E는 **157 passed / 19.2분**. 한글 query 정규화를 반영한 최종 bridge 4개는 **4 passed / 4.4초**.
- backend 전체: **636 passed, 4 failed, 4 skipped / 770.34초**. 실패는 업무 초안 상태 1개와 변경하지 않은 route_limits 3개(fastapi-mounts/functions/lookups의 10초 제한)다. 격리 재검사는 **21 passed, 3 failed / 59.57초**, 업무 초안은 통과하고 route_limits 3개는 계속 실패했다. 전체 통과로 기록하지 않는다.
- npm ci + frontend build 성공. mock 계약 **4개 생성 계약·4개 예시** 확인. 실제 서비스 DB로 테스트하지 않았다.
- 격리 모델 평가(OpenAI/gpt-6-luna): 첫 후보 41개는 불필요한 개발 도구 설치를 요청해 중단/실패 보존했다. 두 번째 45개는 20/45, textarea 연결·누락 fixture·렌더링 차이로 실패. 세 번째는 이미 렌더된 DOM이 없다는 이유로 unsupported여서 새 공통 지침에 후보 작성/후속 실행기 검증 역할을 구분했다. 네 번째는 99개를 작성했지만 허용되지 않는 README.adapter.txt·중복 상태/fixture/요소가 남았다. 해당 결과를 자동 성공으로 취급하지 않는다.
- 모델 후보를 개발자 검토로 보완했다. 키 없는 offline 실행기의 원래 작업 UID로 원본 순수 화면/데이터 함수를 읽어 실제 제목·경로·합성 상태를 대조했다. 연결 원본은 수정하지 않았다. 새 준비 usage는 developer_refinement 및 원래 모델 후보 ID를 명시한다.
- [고정 원본 범위](catalog-check.json): 16개 안전 파일, 홈 + 17개 원본 router 분기, 초기 116개 하위 화면/주요 상태·189개 요소(최종 118개·191개는 아래 재검증 기록). canonical route와 추가 fixture query를 구분하고 초기 seed는 세션당 한 번이다. source HTML/JS 원문·모델 코드·환경/키는 작업 기록에 넣지 않는다.
- 검증 중 원본 상태를 보존하는 바닐라 앱에서 첫 입력 검사의 값이 다음 독립 입력 검사에 남는 검사기 가정을 발견했다. 각 input 검사를 새 iframe fixture로 시작하도록 수정한다. 여러 원본 화면의 정확한 PNG 비교와 메뉴 그림자의 고정 렌더링 조건은 재검증 중이다. 비교 오차·승인 조건을 완화하지 않는다.
- 실제 서비스 준비 lane은 앞서 0건, 일반 작업도 0건으로 확인했지만 반영 직전 다시 확인한다. 실제 그리팅 실패 0ad26e77-115c-4b9e-b718-faa88cd5d63e 및 MES 205/205는 그대로 보존한다. 아직 실제 재준비·IT 활성화·게시는 수행하지 않았다.

## 극소 렌더링 차이 사용자 확인과 최종 재검증

- 116개 재검증은 110/116, 844.88초였다. 입력 상태·DOM 검사는 통과했고 무변경 PNG 6건에서 실패했다. 전체 성공으로 기록하지 않는다.
- 고정 Chromium·SwiftShader·deviceScaleFactor=2에서도 일부 SVG의 1픽셀 RGB 1단계 차이가 남았다. 기존 계획의 무완화 조건에 해당해 사용자에게 확인했고, “성능에 도움이 되는쪽으로해 그정도 차이는 중요하지않아”라는 답변을 받았다.
- 승인 범위는 무변경 비교에도 기존 라벨 검사와 같은 최대 16물리 픽셀·RGB 차이 1·alpha 차이 0만 허용하는 것이다. DOM·배치와 그 이상의 차이는 계속 실패한다. PNG 바이트가 같으면 디코딩 없이 즉시 통과한다.
- 실제 격리 이미지의 함수로 동일/16픽셀 허용/17픽셀 거부/RGB 2단계 거부/alpha 차이 거부 5개 경계를 확인했다.
- 원본에 명시된 cart/checkout의 normal query 경로를 추가해 최종 카탈로그는 118개 화면·191개 요소다. 최종 격리 준비 4318b6ad-8ab0-4eb6-8f61-09e3d74e7413에서 재검증 중이다.
- 별도 offline 브라우저 여정은 원본 홈·반복 마운트·라벨 변경·상품 추가 1회·장바구니·합성 주문·로그인/가입·고객센터·새 세션 초기화 등 9단계를 통과했다. 외부 요청과 페이지/bridge 오류는 0이었다. 이는 전체 원본 비교 결과와 구분한다.

- 승인된 반올림 기준의 첫 118개 전체 실행은 **116/118, 829.88초**로 실패했다. shop-stock-sort/event-low-sugar 라벨 외 가격 글자의 두 픽셀이 RGB 최대 10 차이여서 승인 범위를 넘었다. 허용 상한을 넓히지 않았다.
- 별도 복사본에서 기존 작업 UID·네트워크 차단을 유지해 `--disable-font-subpixel-positioning`으로 글꼴 위치를 고정하자 해당 두 화면의 원본·라벨 비교가 **2/2** 통과했다. 고정 Chromium의 렌더링 조건으로 반영하고 새 불변 작업에서 전체 재검증한다.

## 격리 전체 통과와 실제 적용 중간 인계

- 최종 격리 준비 add144a3-fd04-44c7-a8f3-e76b000a9aa3는 **118/118, 827.88초, review, failures=[]**다. 글꼴 위치 고정으로 두 라벨 비교가 전체 실행에서도 통과했다.
- 격리 통과 후 테스트 DB의 fixture만 승인하고, 서명된 별도 origin 번들을 Playwright CLI로 열었다. 원본 홈·메뉴·헤더·상품 목록을 확인하고 베스트 메뉴로 원본 이동을 확인했다. 콘솔 1건은 임시 호스트 favicon 404뿐이며 bridge/runtime 오류는 없었다. 원본 캡처는 output/playwright에 두고 PR 범위에서 제외한다. 실제 서비스 승인과 구분한다.
- 실제 준비 0건·MES 빌드 0건·일반 기획 작업 0건 확인 후 API/worker/ui-builder/ui-dependencies/ui-adapter-executor 5개만 갱신했다. DB·웹·MES 실행기는 재시작하지 않았다.
- 실제 복구 첫 안전 검사는 기존 실패 뒤 생긴 최신 준비 010a8061-af10-4c09-9896-2760f71f5a8c를 발견해 중단했다. 같은 커밋의 오래된 git-text.v2 분석본이 선택되어 실패한 상태였다. 원인은 infra/dev.compose.yaml에서 ui-builder만 API/worker의 knowledge 설정을 상속하지 않던 것이다.
- 개발 Compose에 ui-builder의 공통 knowledge 상속을 추가하고 민감 설정을 출력하지 않는 병합 검사로 세 서버의 설정 일치를 확인했다. 유휴 ui-builder 하나를 갱신했다. 모델·하이브리드 기본값은 유지했다. 준비 coordinator 인증의 별도 확인·정정은 아래에 기록한다. 정상 retry_analysis 함수가 같은 커밋의 기존 정상 knowledge-v4 분석본을 선택했다. 옛 실패 분석본·준비 행은 변경하지 않았다.
- 유휴 lane 잠금과 기존 앱(.)·현재 OpenAI/gpt-6-luna 동의를 확인해 새 실제 준비 d91c92d1-8f7b-4e45-96e8-8a4fa958c970를 만들었다. usage는 developer_refinement와 격리/원 모델 계보를 명시한다. 실제 worker가 118개 전체 검증을 새로 수행 중이며 아직 실제 IT 승인·게시는 하지 않았다.

- 실제 적용 후 설정 확인에서 수동 Compose 명령에 표준 Makefile DEV의 NATIVE_UI_AUTH_MODE=supabase 인자를 누락한 것을 발견했다. API·일반 worker의 Supabase 인증은 유지됐으나 외부 포트가 없는 준비 coordinator는 mock이었다. 실제 복구 소유자는 관리자임을 별도 확인했고, 승인/게시는 수행하지 않았다. 진행 중 검증의 고정 버전을 보존한 채 완료 후 유휴 coordinator를 표준 인증 설정으로 갱신한다. 수동 갱신 안내에도 인자를 명시한다.
- 격리 프로젝트의 컨테이너·전용 DB·볼륨을 정리했고 임시 모델 자격 파일과 서명된 브라우저 fixture도 삭제했다. Playwright CLI 세션과 임시 호스트 서버는 종료했다. 메타데이터 [격리 검증 결과](isolated-validation.json)만 작업 기록에 보존한다.

## 완료·최종 인계

- 실제 준비 d91c92d1-8f7b-4e45-96e8-8a4fa958c970가 **118/118, 라벨 154개·입력 37개, 774.65초, review, 실패 0**으로 완료됐다. [실제 결과 메타데이터](actual-validation.json). 상태는 admin(IT) 검토 필요이며 자동 승인·업무 게시는 하지 않았다.
- 유휴 준비 worker를 NATIVE_UI_AUTH_MODE=supabase로 갱신하고 실제 settings에서 Supabase/live/OpenAI/gpt-6-luna를 확인했다. API·worker·ui-builder의 개발 Compose 분석/인증 설정 일치도 확인했다. 준비 worker 재시작 뒤에도 원본·카탈로그·검증·미정 승인 상태가 유지됐다.
- 현재 분석은 같은 고정 커밋의 정상 knowledge-v4이며 원본 archive 해시와 소유자 관리자 여부를 확인했다. source/candidate/report/checkpoint hash·118개 영속 번들이 일치한다. 이전 unsupported/failed 행과 MES 205/205는 그대로다. 공개 API/DB migration/승인 프로토콜·기존 v1 지침/고정 번들은 변경하지 않았다.
- IT 승인 전 require_ready는 **409**, 미승인 번들의 직접 요청은 **403**이다. 실제 web 5178/API health 8014/기존 MES bundle 5191은 **200**이었다. 실제 서비스 DB를 회귀 테스트에 사용하지 않았으며 실제 DB 변경은 요청받은 그리팅 복구 절차뿐이다.
- 최종 정적/공백·링크/카탈로그 확인을 통과했다. 전체 E2E 157·bridge 4·빌드·계약 통과와 backend 전체 636/4/4, 재검사 21/3의 실패 구분은 위 기록과 같다. 남은 route_limits 3개 timeout은 수정 범위 밖이며 전체 backend 통과로 보고하지 않는다.
- 사용자 다음 작업: localhost:5178의 업무 연결 설정에서 그리팅 원본 비교·어댑터 코드·합성 데이터를 검토하고 **검토 승인하고 원본 UI 활성화**를 선택한 뒤 추가 전송 범위를 확인해 업무를 게시한다. 이 개발 작업에서는 GitHub main 병합·push·새 PR을 수행하지 않았다. 기존 다운로드 변경/다른 작업 기록·캡처를 보존했다.
