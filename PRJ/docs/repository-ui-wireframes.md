# 저장소 업무 UI를 참고하는 화면 시안

연결된 저장소의 고정 코드 분석본을 참고해 새 초안·수정안의 화면 구성을 생성한다. 생성과 기존 렌더러는 저장소 코드를 실행하거나 실제 업무 API를 호출하지 않는다. 저장소 UI는 [원본 UI 런타임](source-ui-runtime.md)의 별도 빌드 번들로만, 다른 origin의 네트워크가 막힌 sandbox iframe에서 실행한다. AI가 만든 HTML·JS·CSS는 실행하지 않는다. 이전 확인본·게시 디자인 설정·원본 저장소는 변경하지 않는다.

## 생성과 표시

- worker는 저장소 기준이 있는 generate/revise/repair 작업에서 같은 `code_snapshot_id`의 분석본을 읽는다. `repository_ui.py`가 제한된 정적 힌트를 만들고 기존 job.partial의 `repository_ui`에 저장한다. 질문 답변·재시작 시 같은 힌트를 재사용하며 추가 모델 호출은 없다.
- React JSX/TSX의 `MainContentTemplate` 또는 form/table/DataGrid를 포함하는 화면을 확인한다. 화면 파일 ID, 리터럴 제목·입력 라벨·컬럼·숫자 너비, 공통 컴포넌트 존재를 추출한다. 대상 코드 import·빌드·실행은 하지 않는다.
- 최대 80개 화면 파일의 앞 200,000자를 확인하고 요청의 파일명·화면 ID·제목 일치 후보 6개를 전달한다. 각 컬럼 선언은 별도 table_groups로 전달한다. TSX 구문 분석은 실행 화면 검증이 아니며 동적 표현·외부 라이브러리 기본값은 불완전할 수 있다.
- 입력 라벨 후보는 검색/상세 영역이 섞여 있을 수 있다. 생성 지침은 실제 근거가 없는 영역·동작을 확정하지 않고, 여러 표의 컬럼을 하나로 합치지 않도록 한다. 화면 후보가 없으면 `common_layout_only`, 공통 UI도 없으면 `unavailable`로 전달한다.
- 모델은 관련 화면의 기존 구성과 합의된 변경을 함께 반영한다. 관련 없는 화면·블록·정책 ID는 유지한다. 원본을 찾지 못한 경우 기획 가정에 한계를 표시하도록 지시한다. 모델의 배치 선택·화면 대응 품질을 서버가 완전히 증명하는 기능은 아니다.

## JSON 계약과 호환성

- `Screen.layout`에 `workspace`(업무형), `master_detail`(본문/상세 분할)를 추가했다. 기존 form/list/detail/dashboard는 유지한다.
- `Block.region`에 `detail`을 추가했다. filters는 조회 조건, actions는 업무 버튼, content는 본문, detail은 상세 패널에 표시한다.
- `Block.column_widths`는 선택적 정수 배열이며 기본값은 빈 배열이다. 지정하면 columns와 길이가 같고 각 값은 40~800px이어야 한다. 표는 최대 40열이며 표 내부에서 가로 스크롤한다. 직접 열 제목을 바꾸면 너비 배열도 맞춘다.
- `ScreenLayout.tsx`의 `BusinessFrame`을 미리보기와 모의 테스트에서 공유한다. 업무 메뉴·활성 화면 탭·가로 조회 조건·업무 버튼·표·상세 영역을 제공한다. 메뉴는 JSON에 있는 링크만 표시하고 없으면 현재 화면 이름만 표시한다. 실제 메뉴·권한·로그인을 흉내 내는 것은 아니다.
- 직접 편집의 화면 속성에서 배치를, 요소 속성에서 영역을 변경할 수 있다. 모의 실행의 정책·데이터·입력·행 선택·행위 정의는 기존 interpreter를 사용하며 이 변경으로 업무 정책은 추가하지 않는다.
- 공유 응답에는 검증된 화면 JSON만 포함된다. 추출 힌트·코드 원문·내부 job.partial은 추가로 노출하지 않는다. JSON export는 새 필드를 포함하고 Markdown은 기존 화면 배치·표 출력을 유지한다.

## 사용과 검증

변경 코드가 실행되는 환경에서 저장소 기반 새 초안 또는 해당 화면을 대상으로 한 수정안을 생성한다. 기존 확인본은 자동 변환되지 않는다. 코드만 변경하고 기존 서비스를 재시작하지 않았다면 실행 중인 서비스에는 아직 반영되지 않는다.

캐터링의 저장된 분석본에서 MainLayout/AppSidebar/AppTabs/MainContentTemplate/ScreenToolbar/DataGrid/StandardModal, 프로그램관리 화면 ID·컬럼/너비 추출을 읽기 전용으로 확인했다. 마감실적 화면은 기존 분석본에서 찾지 못했다. 운영 화면과 픽셀 단위 비교나 실제 모델의 이번 지침 품질 평가는 수행하지 않았다. 공통 코드값·동적 메뉴·사용자 설정은 별도 실행 화면/자료가 필요하다.

검증은 서비스 DB와 분리된 `studio_test`, AUTH_MODE=mock, AI_MODE=mock에서 실행한다.

```sh
# PRJ/backend, DATABASE_URL은 별도로 구성한 studio_test만 지정
.venv/bin/pytest -q tests/test_repository_ui.py tests/test_source_planning.py tests/test_planning_pipeline.py tests/test_shared_projects.py tests/test_studio.py tests/test_auth_and_recovery.py
.venv/bin/python ../scripts/check_contracts.py
# 저장소 루트
node --experimental-strip-types PRJ/frontend/tests/simulation.test.ts
npm run build --prefix PRJ/frontend
```

브라우저는 격리된 합성 fixture로 같은 실제 React 미리보기·모의 테스트 컴포넌트를 마운트해 확인했다. 수량 초과, 단종 선택 비활성, 정상 등록, 승인, 초기화, 기존 form 렌더링, 390px 모바일 한 열 배치와 표 내부 스크롤을 확인한다. 전체 로그인·공유·편집 E2E의 재실행 및 실제 모델 생성 결과 비교는 별도 검증이다.

## 원본 구성·스타일 반영 v2

새 작업은 `repository-ui.v2`를 사용한다. TypeScript/TSX tree-sitter 문법으로 JSX 영역과 리터럴 상수, 분석본 안의 상대 경로·`@/` import 참조를 확인한다. 소스의 import나 함수는 실행하지 않는다. `createTheme`·`useMemo`의 정적 인자만 읽으며 동적 계산·메뉴·생성된 팔레트의 개별 색상은 미확인으로 남긴다. 테마에 지정된 팔레트 입력 색상은 기본 강조색으로 참고한다. 이미 시작한 v1 작업은 저장된 힌트를 그대로 재사용한다.

- 화면 ID·제목·요청·대화 요약·답변·선택 화면으로 후보를 순위화한 뒤 최대 80개를 구문 분석하고 상위 6개를 전달한다. 관련 화면의 공통 컴포넌트·테마·스타일은 같은 분석본 안에서만 읽는다. import 탐색은 24개, 파싱 캐시는 104개, 정적 값의 중첩은 32단계로 제한한다. 저장소 분석의 기존 파일/총량 상한은 유지한다.
- MainContentTemplate의 실제 JSX 범위에서 searchArea/filters, detailArea/detail/rightSection, actions/toolbar를 구분한다. 별도로 선언된 숨긴 모달 입력은 본문으로 합치지 않는다. DataGrid의 columns 참조별 열·너비를 분리한다. 여러 표를 포함한 컨테이너의 정적인 flexDirection으로 가로/세로 배치를 확인한다. ScreenToolbar는 실제 전달된 callback에 연결된 리터럴 버튼만 참고한다.
- 공통 셸·CSS 전역 토큰·정적 테마 팔레트·컴포넌트별 리터럴 스타일에서 허용된 값만 추출한다. CSS 변수는 분석본의 :root 선언에서 제한적으로 해석한다. Mantine 팔레트는 반환된 createTheme의 primaryColor·colors 연결과 generateColors에 전달된 리터럴 인자를 확인해 기본 강조색만 참고한다. 생성된 단계별 색상·사용자 설정·라이브러리 기본값은 임의 계산하지 않는다.
- 화면의 선택적 source_screen_id와 요소의 source_element_id는 모델이 근거 목록에서 선택한다. 서버는 화면별 참조와 요소 유형을 확인하고 presentation을 원본 힌트로 대체한다. 임의 참조는 생성 실패로 처리한다. 직접 편집은 서버가 고정한 참조·표시 설정을 바꿀 수 없다. 레이블·배치·영역·열 등 기존 편집은 유지한다.
- Screen.presentation에는 근거 범위, 셸/탭, 표·상세 영역의 배치, 조회조건 열 수, 허용된 색상·글꼴 계열·간격·크기가 들어간다. Block.presentation에는 입력 형태·폭·버튼 강조·정적 선택 항목이 들어간다. CSS 원문·HTML·JS·외부 자산 URL은 받지 않는다.
- 미리보기와 모의 테스트는 같은 저장된 presentation을 사용한다. 확인된 소스 값이 우선이고 없는 값은 고정 design_profile 및 기존 렌더러 기본값으로 보완한다. design_profile 자체는 변경하지 않는다. 모의 동작·선택 항목의 업무 제약은 기존 planning 정의를 사용한다.
- 기존 확인본은 재작성하지 않는다. 새 초안부터 적용하며 기존 기획은 관련 화면의 UI 개선 수정안을 생성해 검토·저장한다. presentation이 없는 과거 시안은 기존 모습이다. 공유에는 표시 설정만 전달하고 원본 화면/요소 참조, 코드 경로·추출 힌트는 전달하지 않는다. 소유자의 JSON export는 고정된 표시 설정을 포함한다.

새 구현에서 캐터링 분석본을 읽기 전용으로 대조한 결과 CGSYS0001은 27열 단일 표와 두 조회조건, CGSYS0004는 4열·20열의 두 표와 가로 배치를 확인했다. 공통 셸은 확장 메뉴 너비 260px, 헤더 48px, 탭 38px, 고딕 계열 글꼴을 확인했다. 테마 기본 입력 색상 #1e3a5f를 확인해 강조색으로 참고한다. 단계별 팔레트와 사용자 설정에 따른 실행 색상을 확인했다고 주장하지 않는다. 픽셀 단위 일치와 실제 모델의 화면 대응 품질은 별도 검증이다.

원본 요소의 유형을 직접 변경하면 해당 요소의 원본 참조·표시 설정을 해제하고 사용자 편집 요소로 표시한다. 유형을 바꾸면서 이전 원본 참조를 유지하거나 새 참조를 임의 지정하면 422다. 원본 화면 배치를 form/list/detail 등으로 직접 바꾸는 기존 편집도 유지한다.

2026-12-04 v2 검증에서는 합성 소스와 현재 설정된 OpenAI gpt-6-luna의 wireframes 단계 1회 호출을 사용했다. 원본 화면 1개·요소 5개 참조 선택, 서버 스타일 적용과 화면 구조 검증을 확인했다. 정책·모의 정의를 새로 만드는 전체 live 파이프라인이나 실제 캐터링 실행 화면의 픽셀 비교를 검증한 것은 아니다. 상세 실행·회귀 결과는 SY 작업 기록에 남긴다.
