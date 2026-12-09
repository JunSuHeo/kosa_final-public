# 원본 UI 화면 로딩 지연 개선

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(운영 중 native-ui 반영은 사용자 확인 대기)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(Opus) — 원인 측정, nginx 템플릿 수정, 격리 측정
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 원본 UI 렌더러(MES 등) 화면이 두세 박자 늦게 뜨는 문제 개선. 사용자가 1(인증 캐시)+2(자산 캐시)+3(gzip) 적용 승인.
- 완료 조건: 격리 nginx에서 기존/변경 템플릿의 iframe 표시 시간 비교, 보안 헤더·거부 응답 유지 확인
- 변경 범위: `PRJ/infra/native-ui.nginx.conf.template`, 문서 2개

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/infra.md, PRJ/docs/source-ui-runtime.md, PRJ/docs/spec/repository-native-ui.md
- `frontend/src/SourceUiFrame.tsx`, `ui-runtime/adapters/mes/runtime.tsx`, `backend/app/ui_activation.py`(authorize), `backend/app/db.py`

## 판단·진행 요약

- 확인한 사실: native-ui nginx는 번들 파일마다 `auth_request` → API `/api/ui-runtime/authorize`를 호출한다. API는 요청마다 원격 Supabase DB에 새 연결을 열어(풀 없음) 호출당 0.55~0.68초. index → 진입 JS/CSS → lazy chunk → 글꼴 순서의 직렬 로드에서 단계마다 이 지연이 쌓였다. gzip·Cache-Control도 없었다(JS 약 3.4MB, NotoSansKR.ttf 10.4MB).
- 선택: nginx만 변경. 허용(204) 결과 60초 `proxy_cache`(키 = 준비 ID + capability, `proxy_cache_lock`), `assets/` 해시 자산 `private, max-age=3600, immutable`, 그 외 `no-cache`, gzip(css/js/json/ttf/svg).
- 이유: 변경이 작고 API·DB를 건드리지 않는다. 번들 디렉터리는 준비 UUID별 불변이라 해시 자산 장기 캐시가 안전하다.
- 대가: 권한 회수가 최대 60초 늦게 반영된다. 이미 받은 자산은 브라우저 캐시에서 최대 1시간 재사용된다.
- 대안(미적용): API DB 연결 풀(근본 해결, 영향 범위 큼), 글꼴 woff2/서브셋(원본·시안 픽셀 비교 검증 영향).

## 변경 파일

- `PRJ/infra/native-ui.nginx.conf.template`: 인증 캐시·자산 Cache-Control·gzip
- `PRJ/docs/spec/repository-native-ui.md`, `PRJ/rules/infra.md`: 캐시 정책·권한 회수 지연·반영 방법

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | curl로 운영 native-ui(5191) 파일별 TTFB, authorize 단독 호출 | 측정 | 파일당 0.55초, authorize 0.55~0.68초 |
| scratch | 격리 네트워크에 기존/변경 템플릿 nginx 2개 + 0.55초 지연 204 가짜 authorize, 실제 MES 번들 사본 1개 | 통과 | 운영 DB·서비스 미사용 |
| scratch | Playwright(Chromium) 부모 페이지 → sandbox iframe → studio-ready 후 생산계획 화면 전송, 본문 표시·글꼴 완료까지 | 통과 | 기존: 첫 1.9~2.0초, 재방문 약 1.27초 / 변경: 첫 0.84초, 재방문 0.11~0.16초. 3회 로드당 authorize 33회 → 1회. 로컬 루프백이라 실제 네트워크에서는 gzip 효과가 더 큼 |
| scratch | curl 응답 헤더 | 통과 | CSP·CORS·nosniff·Referrer-Policy 유지, assets immutable, index no-cache, gzip, 미일치 경로 404 |
| scratch | 가짜 authorize를 403으로 바꾸고 3회 요청 | 통과 | 403 3회, authorize 3회 호출(거부 미캐시) |
| — | 운영 `planning-studio-supabase-native-ui-1` 반영 | 미실행 | 사용자 확인 후 컨테이너 재생성 필요 |

## 결과·인계

- 완료 내용: 위 변경과 격리 측정
- 미확인·남은 작업: 운영 native-ui 재생성 후 실제 화면 체감 확인. API DB 연결 풀 도입은 별도 작업 후보(모든 API 응답 지연에 영향).

## 추가 작업: 생산계획 그리드 시안의 기존 열 중복

- 요청: 생산계획 화면에 "등록자·등록자 이메일" 열 추가를 기획하면 변경 후 원본 화면에서 재고량·계획량·생산속도가 비고 뒤에 한 번 더 표시됨. 사용자가 1(화면 비교 보정)+2(서버 보정 범위 확대) 적용 승인.
- 확인한 사실: MES 열 이름 일부는 `withUnit`으로 단위가 붙는다(`재고량(m)`, `계획량(m)`, `생산속도(m/m)`). `예상소요시간(분)`은 소스 리터럴이다. AI가 단위 없이 `재고량`처럼 적으면 `mes-grid-preview.js`가 정확한 이름 비교에서 다른 열로 판단해 덧붙인다. 격리 nginx와 실제 MES 번들 사본에서 이 증상을 그대로 재현했다(단위 없는 열 목록 → `… 비고 / 재고량 / 계획량 / 생산속도 / 등록자 / 등록자 이메일`).
- 서버의 원본 열 보존(`preserve_headers`)은 `business.v12` 첫 상세 기획의 생산계획 등록 화면에만 적용되어 생산계획 목록(Board)·`business.v10`·AI 수정안이 빠져 있었다. 실제 문제 프로젝트의 데이터는 서비스 DB를 열지 않아 확인하지 않았다.
- 변경:
  - `PRJ/ui-runtime/mes-grid-preview.js`: 끝의 `(단위)`만 다른 이름은 같은 기존 열로 본다. 저장된 기존 기획에도 적용된다.
  - `PRJ/backend/app/mes_grid_preview.py`: `PLAN_BOARD`·`PLAN_GRIDS`, `align_headers` 추가.
  - `PRJ/backend/app/worker.py`: 원본 열 보존을 생산계획 목록과 `business.v10` 첫 기획까지 확대(`original_grid_columns` 모델 입력은 v12만 유지). 첫 기획이 아닌 경로(AI 수정·보정)는 `align_grid_headers`로 단위 없는 기존 열 이름을 원본 이름으로 바꾼다.
  - 테스트: `backend/tests/test_business_readiness.py`, `frontend/tests/mes-grid-preview.spec.ts`. 문서: `PRJ/rules/backend.md`, `PRJ/rules/frontend.md`.

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| scratch | 격리 nginx + 실제 MES 번들 사본, 정확한 열/단위 없는 열 두 경우 비교 | 재현 | 정확한 열은 정상, 단위 없는 열은 중복 |
| PRJ/frontend | `npx playwright test tests/mes-grid-preview.spec.ts` | 통과 (3) | 새 회귀 테스트 포함 |
| PRJ/ | `docker compose -p studio-gridfix-test --profile test run --rm test uv run --frozen pytest -q tests/test_business_readiness.py tests/test_draft_structure_recovery.py` | 통과 (20) | 별도 tmpfs test DB |
| PRJ/ | 같은 프로젝트로 백엔드 전체 pytest | 752 통과, 5 skip, 2 실패 | 실패 2건(`test_native_ui.py`의 `test_publication_fixes_bundle_and_old_publication_needs_republish`, `test_new_check_keeps_completed_bundle_but_blocks_until_republished`)은 main(43d568b) 별도 worktree에서도 동일하게 실패 — 기존 문제 |
| — | AI 수정 경로(`align_grid_headers`) 통합 테스트 | 미작성 | 순수 함수 `align_headers`만 단위 테스트 |
