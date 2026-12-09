# MES 관리자 원본 UI 계약 v1

적용 대상은 `https://github.com/uzini-1412/standard-single-process-mes`의 `mes_fe`다. 다른 저장소와 MES 작업자·태블릿·대시보드 앱은 변경하지 않는다. 기준은 연결된 전체 고정 커밋이며 운영 버전과 다를 수 있다.

## 준비와 게시

연결 트랜잭션에서 `studio_ui_preparations`를 예약한다. 별도 `app.ui_build_worker`가 코드 기준 확정 → 일반 코드 분석 대기 → 개발자 어댑터 확인 → 빌드 → 전체 화면 검증 → 활성화를 처리한다. 일반 AI worker는 빌드하지 않는다. 단일 세션 advisory lock으로 동시 빌드 1개, 자식 프로세스 그룹 제한 15분이다. 재시작 시 미완료 작업을 다시 처리하고, 같은 source/snapshot/app/adapter/validation의 성공 번들은 모델 호출 없이 재사용한다. 준비된 행과 번들은 불변이다.

기존 저장소·분석본 응답의 `ui_preparation`은 `id,status,stage,error,retryable,total_screens,verified_screens`를 포함한다. 상태는 queued/resolving/analyzing/adapter_waiting/building/validating/ready/failed다. 번들이 사라지면 failed/artifact_unavailable로 표시한다. `POST /api/sources/{id}/ui-preparation/retry`는 소유자만 사용할 수 있고 다른 사용자/없는 ID는 404, 진행 중 중복 재시도는 409다. 어댑터가 없거나 고정 버전이 지원되지 않으면 개발자 구현 대기이며 AI를 호출하지 않는다.

MES 게시 및 새 대화는 준비되지 않으면 409다. 게시 fingerprint에는 UI 번들 hash·화면 목록 버전·어댑터·검증 버전을 포함하고 publication.ui_preparation_id를 고정한다. 새 전송 범위 `plan+stage_packs+native_ui.v1`은 기존 단계별 코드 발췌와 원본 화면 목록·요소 라벨·허용 변경을 포함한다. 기존 MES 게시본은 준비 후 재게시해야 새 대화를 시작할 수 있다. 새 준비 기준이 생기면 재게시가 필요하다. 기존 대화와 승인 revision의 열람·내보내기 및 진행 중 작업의 지침은 변경하지 않는다. MES의 직접 generate 시작으로 게시 동의를 우회할 수 없다.

## 원본과 선언된 변경

`mes.admin.v1` 어댑터는 원본 App·MainLayout·Sidebar·업무 화면·대화상자·CSS를 별도 Vite 번들로 빌드한다. 원본 저장소의 build/lifecycle/config 스크립트와 환경 파일은 실행하지 않는다. 잠금 의존성은 `npm ci --ignore-scripts`로 설치한다. 원본 인증·권한·API는 합성 fixture와 메모리 상태로 제공하며 운영 인증·데이터·저장 API를 사용하지 않는다. 원본이 사용하는 Noto Sans KR은 공식 google/fonts 고정 커밋·SHA-256으로 빌드 이미지에 보관하고 OFL 라이선스와 함께 번들에 포함한다. 원본 비교와 시안은 같은 로컬 글꼴을 쓰며 실행 중 외부 글꼴 요청은 하지 않는다.

카탈로그는 전체 Page/Dialog 파일·상위 화면 분기·복수 모드·인라인 팝업 상태를 목록화한다. 화면/요소 ID는 개발자 어댑터가 고정 소스 위치로 만든다. 모델은 원본 기준을 만들거나 어댑터 코드를 생성하지 않는다. 텍스트 라벨은 `label`, 생산계획 비고 입력 연결은 `control/options/required`를 지원한다. 추가·삭제는 선언된 연결이 없는 한 blocking이다. 지원하지 않는 요소·화면·변경은 성공으로 간주하지 않는다.

새 snapshot의 `native_ui`는 preparation_id/snapshot_id/app/adapter_version/validation_version/bundle_hash/catalog_version을 고정한다. 새 화면은 source_screen_id와 `native_changes[]`를 저장한다. 변경은 element_id와 operation(label/control/options/required/add/remove), 해당 값(label/control/options/required)이다. 서버 검토와 승인 재검증에서 원본 기준 보존·요소 존재·허용 작업·값·중복을 확인한다. 생략된 기존 필드·표·버튼·배치는 원본에서 보존된다. blocks는 설명/흐름 연결이며 원본 DOM을 재구성하지 않는다.

새 작업 partial.native_ui_protocol=`mes.native.v1`과 새 지침 파일을 고정한다. 기존 프롬프트 파일과 승인 revision을 수정하지 않는다. 문서·전체 질문/답변·원본 카탈로그를 생성/의미 검토/단일 수정에 전달한다. 상세 초안 이후 AI 수정 단일 호출(횟수 제한 없음)과 현재 모델을 유지한다.

## 표시와 실패

기존 프로토콜 v1은 유지한다. MES는 studio-screen.version=2와 native_changes를 사용한다. 원본 코드는 별도 origin의 `sandbox="allow-scripts"` opaque iframe에서만 실행한다. CSP connect-src none, 합성 transport, 메모리 storage를 사용하며 AI HTML/JS/CSS는 실행하지 않는다.

썸네일·상세·직접 편집·모의 테스트가 같은 원본 번들과 변경 정의를 사용한다. 지원된 라벨은 원본 요소 선택으로 직접 수정할 수 있다. 미지원 편집은 대화 수정을 안내한다. 번들 없음·요소 대응 오류·응답 시간 초과는 오류와 재시도를 표시하며 MES를 기본 WirePage로 대체하지 않는다. 과거의 원본 연결 없는 시안을 새 기준으로 복원하려면 별도 proposal과 기존 승인이 필요하다.

생산계획 등록의 `preview_inputs`에 생산완료예정일이 있으면 새 번들은 기존 생산계획일 다음 행에 날짜 입력란을 배치한다. 원본 폼의 날짜 입력 모양과 정렬을 따른다. 런타임은 `studio-ready.inlinePreviewInputs`로 직접 배치하는 화면 ID와 입력란 이름을 알린다. 웹과 PDF는 해당 입력란만 양식 바깥 목록에서 제외한다. 배치는 시안에만 적용되며 원본 저장·품목 추가 기능에 새 값을 연결하지 않는다. 새 번들은 검증 후 업무 게시에 사용하고, 기존 초안은 고정된 번들로 계속 표시한다.

### 생산계획의 비고 표시명

생산계획 전체의 명칭 변경을 요청하면 목록 표 열, 등록 입력 라벨과 품목 표 열, 상세의 읽기 전용 라벨, 수정 입력 라벨을 각 화면의 `label` 변경으로 저장한다. 품목 선택 팝업의 품목 속성은 생산계획 비고와 구분한다. 표 열과 상세 값의 키는 `remark`로 유지한다. 원본 보기에는 기존 제목을 표시한다.

저장소에서 배포한 기존 MES 번들 두 종류는 각 번들의 해시로 식별해 세 가지 표시 연결을 보완한다. 별도 origin의 시안과 PDF 캡처에서 같은 표시 변경을 적용한다. 새 준비는 MES 어댑터가 공유 열 정의를 사용하는 두 페이지와 상세 셀에서 연결을 생성하고 원본/변경 후 표시를 비교한다.

## 검증

빌드 후 같은 브라우저/1920×1080/한국어/Asia-Seoul/고정 시간의 opaque iframe에서 카탈로그 전체의 렌더·콘솔 오류·제목·팝업 열림을 검사한다. 원본 App의 실제 메뉴/등록 버튼으로 연 생산계획을 비교 기준으로 사용한다. 변경 없는 DOM·픽셀 일치, 비고→특이사항의 라벨 외 DOM·픽셀 보존, 선택 목록 변경 시 다른 필드·배치 보존과 controlled 값 갱신을 검사한다. 품목 선택·등록·저장·목록·선택한 행의 상세·삭제와 부모 화면 선택 왕복도 합성 데이터로 검사한다. 하나라도 실패하면 활성화하지 않는다. 실제 실행 결과는 작업 기록과 verification.md에 별도로 적는다.

빌드 조정과 코드 실행은 컨테이너도 분리한다. DB를 읽는 ui-builder는 source 코드를 실행하지 않고 영속 작업 볼륨으로 고정 요청을 전달한다. ui-executor에는 DB/모델/GitHub 키·Docker socket·서비스 환경 파일·PDF/번들 볼륨을 주지 않는다. source의 package/lock이 개발자가 검증한 hash와 다르거나 실행형 Tailwind config/plugin을 선언하면 어댑터 구현 대기로 처리한다. 실행기 결과도 전체 검증·비교 성공을 확인한 뒤 조정 worker가 불변 번들로 복사한다.


어댑터/검증의 버전에는 개발자 코드·잠금 파일·글꼴 manifest의 내용 해시를 포함한다. 다른 내용의 코드로 기존 성공 캐시를 재사용하지 않는다. 원본 App에 연결되지 않은 보조 컴포넌트·공통 팝업 템플릿은 source_only로 목록화·렌더 검사하되 모델의 업무 화면 후보에서는 제외한다. 실제 메뉴·동적 탭·등록/상세/수정·팝업은 원본 상위 App과 상태 연결을 사용한다. 화면 이동과 팝업 닫기는 연결된 기획 화면이 있을 때 부모 선택과 변경 정의도 함께 전환한다.

iframe은 모달 권한을 받지 않는다. 원본 업무 화면의 문자열 확인 요청은 MES에 이미 있는 showConfirm 컴포넌트를 기다리도록 연결하며, 합성 데이터의 저장·삭제만 수행한다. Studio의 기획 승인 절차에는 관여하지 않는다. 원본 UI 근거는 코드 발췌와 구분해 내보내고, 새 역할 검토는 review.native.v1을 고정해 같은 화면 카탈로그를 받는다. 기존 역할 검토 프롬프트와 작업 버전은 보존한다.
