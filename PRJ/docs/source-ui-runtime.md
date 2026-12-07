# 원본 UI 런타임 (화면 시안)

이 문서의 프로토콜 v1은 기존 연결/작업 호환 경로다. 새 서비스 연결은 [저장소 공통 원본 UI 활성화](spec/repository-native-ui.md)의 원본 준비·IT 검토·프로토콜 v2를 사용하며, 실패 시 기본 시안으로 대체하지 않는다.

기존 v1은 업무 연결된 저장소의 프런트엔드 자산으로 화면 시안을 표시한다. Studio가 만든 화면 JSON을 원본 저장소의 공통 셸·컴포넌트·테마로 렌더한다. 목록 썸네일과 상세 화면(직접 편집이 아닐 때)에 사용하고 공유 읽기 전용 화면도 같다. 번들이 없거나 실패하면 기존 JSON 렌더러(`WirePage`)를 표시한다.

## 구성

| 구성 | 위치 | 책임 |
| --- | --- | --- |
| 빌드 스크립트 | `ui-runtime/build.sh` | 저장소를 고정 커밋으로 받아 어댑터 빌드를 실행하고 `<out-root>/<snapshot-id>/`에 둔다 |
| 어댑터 | `ui-runtime/adapters/<name>/` | 대상 저장소 하나의 UI를 프로토콜 v1 정적 페이지로 만든다 |
| 런타임 서버 | `infra/ui-runtime.compose.yaml`, `infra/ui-runtime.nginx.conf.template` | out-root를 Studio와 다른 origin에서 정적으로 제공한다 |
| API | `backend/app/ui_runtime.py` | 프로젝트의 `code_snapshot_id` 번들이 있으면 `ui_runtime.url`을 응답한다 |
| 화면 | `frontend/src/SourceUiFrame.tsx`, `Wireframes.tsx` | sandbox iframe 표시, 메시지 송수신, 대체 표시 |

어댑터는 `catering`(React 18 + Mantine 7, 원본 컴포넌트 빌드), `nexacro`(`.xadl`·`.xfdl`·`.xcss` 기반 재현), `idempiere`(ZK breeze 테마 CSS 기반 재현) 세 가지다. v1의 저장소별 어댑터 자동 생성은 범위 밖이다. 공통 v2에서는 서비스에서 어댑터 초안을 작성하고 격리 검증·IT 검토를 거친다.

## 실행 규칙

- 대상 코드는 Studio 앱 번들에 넣지 않는다. 별도로 빌드한 정적 번들로만 실행하며, 다른 origin의 `sandbox="allow-scripts"` iframe(`allow-same-origin` 없음, opaque origin)에서 네트워크를 막은 채 실행한다.
- AI가 만든 HTML·JS·CSS는 여전히 실행하지 않는다. 프레임에 전달하는 것은 검증된 화면 JSON뿐이다.
- 런타임 서버 응답 헤더: `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'; form-action 'none'; frame-ancestors <Studio origin>`, `Access-Control-Allow-Origin: *`(opaque origin에서 `crossorigin` 모듈 스크립트·글꼴을 읽기 위해 필요), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, 디렉터리 목록·숨김 경로 404.
- 번들 안의 `fetch`·XHR·WebSocket·EventSource·`sendBeacon`은 어댑터의 net guard가 실패로 돌려준다. CSP `connect-src 'none'`이 두 번째 차단이다.
- 남은 위험: 브라우저는 sandbox iframe이 자기 문서를 다른 주소로 이동하는 것을 막지 못하고 CSP에도 이를 막는 지시어가 없다. 대상 저장소의 JS가 실행되는 어댑터(catering)는 받은 화면 JSON을 이동 주소에 실어 보낼 수 있다. 그래서 업무 소유자가 등록한 저장소의 고정 커밋만 빌드하며, 신뢰할 수 없는 저장소에는 쓰지 않는다. 대상 JS를 실행하지 않는 어댑터(nexacro·idempiere)는 Studio가 작성한 렌더러만 실행하므로 해당하지 않는다. 완전한 차단이 필요하면 네트워크가 없는 서버 측 브라우저에서 이미지로 렌더하는 방식이 대안이다.
- 응답에는 snapshot ID로 만든 URL만 있다. 커밋 SHA·경로·추출 힌트는 내보내지 않는다.

## 메시지 프로토콜 v1

타입 원본은 `frontend/src/types.ts`의 `StudioScreenMessage`·`SourceUiMessage`다.

| 방향 | 메시지 | 의미 |
| --- | --- | --- |
| Studio → 프레임 | `{type:"studio-screen", version:1, variant:"full"\|"content", screen, screens:[{id,title}]}` | 표시할 화면. full은 원본 셸 포함, content는 본문만(목록 썸네일) |
| 프레임 → Studio | `{type:"studio-ready"}` | 시작 완료. Studio는 이후 화면을 보낸다 |
| 프레임 → Studio | `{type:"studio-rendered", screenId}` | 렌더 완료 |
| 프레임 → Studio | `{type:"studio-navigate", screenId}` | `target_screen_id` 버튼이나 셸 메뉴로 다른 화면 요청 |
| 프레임 → Studio | `{type:"studio-error", message}` | 렌더 실패. Studio는 기존 렌더러로 대체한다 |

- Studio는 `event.source`가 해당 iframe의 `contentWindow`인 메시지만 받는다. 프레임은 opaque origin이라 targetOrigin `"*"`로 보내며 비밀값을 담지 않는다.
- `studio-ready`가 iframe을 붙인 뒤 8초 안에 오지 않거나 `studio-error`가 오면 `WirePage`를 표시한다. `studio-error`는 그 화면에만 적용하고 다른 화면은 다시 원본 UI로 시도한다.
- 스크린샷용으로 `index.html?variant=content&screen=<URL 인코딩한 Screen JSON>`도 받는다.

## 어댑터 계약

- `ui-runtime/adapters/<name>/build.sh <checked-out-repo-dir> <out-dir>`를 실행 파일로 둔다. 상위 `build.sh`가 고정 커밋을 임시 디렉터리에 받은 뒤 호출한다.
- 출력은 `<out-dir>/index.html`과 상대 경로 자산뿐이다. 소스맵·절대 URL·실행 중 네트워크 요청이 없어야 하며 opaque origin sandbox에서 동작해야 한다.
- 페이지는 위 프로토콜 v1을 구현한다. API·runtime 서버·`SourceUiFrame`은 이 계약 외에 어댑터 종류를 가정하지 않는다. React/Vite가 아닌 저장소(예: 서버 렌더 UI, `.xfdl`)는 Studio가 작성한 렌더러와 대상 CSS·테마 자산으로 같은 계약을 만족시킬 수 있다.

### catering 어댑터

- Studio 소유 진입점(`src/main.tsx`)이 대상의 `MainLayout`·`MainContentTemplate`·`ScreenToolbar`·`DataGrid`·`buildTheme`를 사용한다. 블록 유형 → 컴포넌트, 입력 형태 → 컴포넌트, 버튼 라벨 → 툴바 슬롯은 `src/blocks.tsx`의 표로 관리한다.
- 셸의 메뉴·사용자·탭은 대상 API 대신 스토어에 화면 목록으로 채운다. 버튼 권한 hook은 `src/stubs/`로 대체한다.
- 로그인 화면(배치 form이며 비밀번호 입력이 있거나 제목에 "로그인")은 full이어도 셸 없이 대상 로그인 화면 틀로 표시한다.
- 의존성은 `yarn install --frozen-lockfile --ignore-scripts`로 받는다. 빌드는 대상 저장소의 vite.config·postcss 설정·package scripts·`.env`·`public/`을 읽지 않고 어댑터의 `vite.config.mjs`로 실행한다. 설치와 빌드는 일회용 `node:24-bookworm-slim` 컨테이너에서 하며 빌드 단계는 `--network none`이다.


### nexacro 어댑터

- 대상 파일은 데이터로만 읽는다(`python3 -I`, 표준 라이브러리, DTD·엔티티가 있는 XML 거부, 프로젝트 밖 경로 거부). 대상 스크립트는 실행하지 않는다. 상용 Nexacro 런타임은 쓰지 않는다.
- 가장 얕은 `*.xprj`(없으면 `*.xadl`)로 프로젝트를 찾고 `typedefinition.xml`·`environment.xml`로 접두사와 테마를 확인한다. `.xadl` 프레임 배치, Top/Left 프레임 폼의 정적 요소, `.xfdl`에서 가장 많이 쓴 cssclass, `.xcss`를 CSS로 바꾼 규칙과 참조된 테마 이미지만 번들에 넣는다.
- 렌더러는 의존성 없는 JS이며 Nexacro 클래스 이름(`.Button`, `.Grid .head` 등)을 그대로 쓴다. 데이터셋 바인딩, 스크롤바·팝업·차트는 표시하지 않는다. 자세한 변환 범위는 `ui-runtime/adapters/nexacro/README.md`.

### idempiere 어댑터

- `org.idempiere.zk.*.theme`(breeze 우선)의 `theme.css.dsp` include를 순서대로 합치고 DSP/JSP 지시문을 제거한다. 해석할 수 없는 표현식은 해당 선언째 버리고 빌드 로그에 남긴다. 참조된 테마 이미지만 복사한다. Java/ZK 서버는 실행하지 않는다.
- 렌더러는 ZK와 같은 class 이름의 DOM(데스크톱 헤더·메뉴 트리·창 탭, AD 창 툴바·검색·그리드·상세)을 만든다. ZK 기본 위젯 CSS는 저장소에 없어 `runtime/zk-base.css`로 근사한다. 실제 AD 창 배치는 DB 딕셔너리에 있으므로 반영하지 않는다. 자세한 내용은 `ui-runtime/adapters/idempiere/README.md`.
- nexacro·idempiere 빌드는 대상 코드를 실행하지 않으므로 컨테이너 없이 호스트의 `python3`/`node`로 실행한다.

## 빌드와 실행

```sh
# 저장소 루트에서. GITHUB_TOKEN이 있으면 사용하고, 없으면 gh 로그인, 둘 다 없으면 익명으로 받는다.
PRJ/ui-runtime/build.sh catering https://github.com/junsuheo/hyundaicatering \
  f4471ad9fd67450b945bcbf9c2a506c68f56401d <code_snapshot_id> /절대경로/ui-runtime-out
```

- 토큰은 credential helper로만 전달하며 argv·원격 URL·`.git/config`·로그에 남기지 않는다. 완성된 번들은 기존 `<snapshot-id>/`를 한 번의 이름 변경으로 대체한다.
- `<code_snapshot_id>`는 기획의 기준 분석본 ID다. 같은 커밋의 다른 분석본에는 같은 번들을 다시 빌드하거나 복사한다.

```sh
# PRJ/에서. UI_RUNTIME_HOST_DIR는 위 out-root 절대 경로
UI_RUNTIME_HOST_DIR=/절대경로/ui-runtime-out \
  docker compose -f compose.yaml -f infra/ui-runtime.compose.yaml --profile ui-runtime up -d ui-runtime api
```

| 환경변수 | 용도 |
| --- | --- |
| `UI_RUNTIME_URL` | 브라우저가 여는 런타임 서버 기본 URL. Compose 기본 `http://127.0.0.1:5190` |
| `UI_RUNTIME_DIR` | API가 번들 존재를 확인하는 읽기 전용 경로. Compose는 `/var/lib/studio/ui-runtime` |
| `UI_RUNTIME_HOST_DIR` | 호스트 out-root 절대 경로(Compose 마운트) |
| `UI_RUNTIME_PORT` | 런타임 서버 루프백 포트. 기본 5190 |
| `UI_RUNTIME_FRAME_ANCESTORS` | 프레임을 넣을 수 있는 Studio origin 목록. 기본 `http://127.0.0.1:${STUDIO_WEB_PORT} http://localhost:${STUDIO_WEB_PORT}`(미지정 시 5174). 자동 할당 웹 포트를 쓰면 직접 지정한다 |

`make up`은 `UI_RUNTIME_HOST_DIR`(기본 `~/.local/share/studio-ui-runtime`) 폴더가 있으면 위 overlay와 프로필을 자동으로 더한다. `make ps`·`logs`·`down`도 같은 구성을 쓴다.

두 API 설정이 모두 비면 기존 렌더러만 사용한다. 하나만 있거나 URL이 HTTP(S)가 아니거나 인증정보·query를 포함하거나 디렉터리가 절대 경로가 아니면 시작을 거부한다.

## 화면 동작

- 목록 썸네일은 variant content를 1440×900으로 렌더한 뒤 기존 자동 맞춤으로 축소한다. 썸네일 안은 클릭을 받지 않는다.
- 상세 화면의 **원본 UI / 화면 시안** 전환으로 원본 UI(full)와 기존 렌더러를 고른다. 기본은 원본 UI다. 원본 UI에서는 요소 선택(대화 태그)과 미리보기 버튼이 없으므로 필요하면 화면 시안으로 바꾼다. 확대/축소와 이전·다음 화면은 유지한다.
- 직접 편집 중에는 항상 기존 렌더러를 사용해 블록 선택·편집이 바뀌지 않는다. `LOCAL_SCREEN_PREVIEWS`의 **기존 화면** 전환도 그대로 있다.

## 한계

- 어댑터는 catering·nexacro·idempiere 세 가지다. 어댑터가 없거나 번들을 빌드하지 않은 저장소는 기존 렌더러로 표시한다. nexacro·idempiere는 원본 런타임(상용 Nexacro 라이브러리, ZK 서버)을 쓰지 않는 재현이라 컴포넌트 모양은 근사값이다.
- 런타임 서버에는 인증이 없다. snapshot ID를 아는 사람은 번들을 받을 수 있으므로 루프백 또는 신뢰된 네트워크에만 바인딩한다.
- 번들에는 컴파일된 대상 프런트엔드 코드가 들어 있다. 배포·공유 범위는 원본 저장소 접근 권한과 같게 다룬다.
- 사용자가 원본 앱에서 저장한 테마 설정은 반영하지 않는다. 대상 기본 테마를 사용한다.
- 대상 API에 묶인 컴포넌트·hook은 stub이거나 빈 상태로 표시된다. 화면 JSON에 없는 실제 데이터·권한·공통 코드는 표시하지 않는다.

## 검증

- 백엔드: `backend/tests/test_ui_runtime.py`(번들 유무·설정 검증·소유자/공유 응답), `test_shared_projects.py`의 공유 응답 필드.
- 화면: `frontend/tests/source-ui-runtime.spec.ts`는 fixture 번들(`tests/fixtures/ui-runtime/`)과 mock API로 iframe 속성·썸네일·상세·이동·직접 편집·대체 표시(번들 없음·오류·무응답)를 확인한다. 실제 빌드는 필요 없다.

## MES 원본 전체 화면 준비

MES는 위의 opt-in v1 대체 표시와 분리된 [원본 UI 계약 v1](spec/native-ui.md)을 사용한다. `infra/native-ui.compose.yaml`의 영속 볼륨·별도 ui-builder·native-ui 서버를 항상 구성하며 특정 호스트 폴더의 존재로 기능을 켜고 끄지 않는다. MES 준비 전 게시·새 대화는 서버에서 차단하고, 실패 시 기본 시안을 표시하지 않는다. 기존 세 어댑터와 다른 저장소의 동작은 유지한다.

## 바닐라 JavaScript 원본 UI

공통 활성화 경로는 [저장소 원본 UI 계약](spec/repository-native-ui.md)을 따른다. 새 준비는 `ui.adapter.v2`를 고정한다. 원본 HTML shell·CSS·진입 모듈을 빌드하고, 소유한 `generic/browser.js`의 가상 location/history를 원본 소스의 빌드 치환으로 연결한다. 실제 iframe 주소·번들 서명은 바꾸지 않는다. 원본은 iframe당 한 번 초기화하고 이후 원본 popstate 라우터를 사용한다. 같은 화면의 시안 변경은 이벤트·타이머를 재설치하지 않는다. 해체 함수 부재만으로 미지원 처리하지 않으며 원본 라우팅으로 실행할 수 없는 앱은 구체적 이유를 남긴다.

메모리 저장소는 같은 iframe에서 유지하고 새 iframe·독립 검증에서는 초기 fixture로 시작한다. 화면 이동은 정확한 원본 경로/query를 우선하고 표시된 제목만 보조로 사용한다. 숨겨진 홈 제목과 중복 제목으로 임의 대응하지 않는다. 원본/무변경 비교는 같은 브라우저·해상도·합성 자료·고정 시간·reduced-motion·고정 Chromium 소프트웨어 렌더러·deviceScaleFactor=2로 수행한다. 기존 v1 작업·승인 번들·MES 전용 어댑터는 유지하며 새 helper를 포함한 실행 도구 내용 해시가 검증 버전을 구분한다.

원본/시안 PNG 바이트가 같으면 즉시 통과하며, 차이가 있을 때만 최대 16픽셀의 RGB 1단계 반올림(alpha 차이 0)을 확인한다. 2026-12-07 사용자 확인으로 무변경 비교에도 기존 라벨 검사와 같은 상한을 적용했다. DOM·배치와 그 이상의 차이는 계속 실패한다.

개발 실행 시 ui-builder는 API/worker와 같은 지식 분석 설정을 사용한다. 같은 고정 커밋의 분석본을 예약/재사용할 때 분석 버전이 달라 과거 실패본으로 되돌아가지 않도록 infra/dev.compose.yaml의 공통 knowledge 설정을 함께 적용한다.
