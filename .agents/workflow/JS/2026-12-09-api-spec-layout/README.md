# API 명세 탭을 다른 기획 탭과 같은 문서 형태로 정리

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(PR로 main 병합)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(메인 세션) — 화면 수정, 격리 E2E 스크린샷·회귀 확인
- 요청·목표: API 명세 탭이 텍스트만 길게 나열돼 주변 화면과 어울리지 않는다. 다른 탭과 어울리게 바꾼다.
- 완료 조건: 기획 내용·IT 상세 검토와 같은 문서 페이지 구성. 기존 API 명세 회귀 테스트 통과.

## 확인한 사실

- 기획 내용·IT 상세 검토 탭은 `document-scroll > document-page` 안에 표지(`document-cover`)와 번호 카드(`prd-group`)를 쓴다. API 명세(`ApiSpecView.tsx`)는 `document-page` 없이 화면 전체 폭에 제목·문단·표를 그대로 나열했다.

## 변경

- `PRJ/frontend/src/ApiSpecView.tsx`: 표지(API 명세·기획 제목·확정본 버전), 01 변경 요약(판단 문구, 신규·변경·기존 수, 이유·요약·검색 경로), 02 API 목록(메서드 배지·경로·제목·확인 상태 태그 카드, 요청·응답 필드 표에 머리글), 가정·미결정 사항 카드. 생성 중·없음·실패 상태도 카드 안에 표시한다. 테스트가 확인하는 문구와 `details/summary` 구조는 유지했다.
- `PRJ/frontend/src/SharedProject.tsx`: 기획 제목을 `title`로 전달
- `PRJ/frontend/src/hplan.css`: API 명세 스타일 교체(IT 상세 검토와 같은 색·카드 규격, 700px 이하 여백)
- `PRJ/rules/frontend.md`: `ApiSpecView.tsx` 행 추가

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend | `npx tsc --noEmit -p .` | 실행, 통과 | |
| PRJ/ | `sh scripts/e2e.sh tests/shared-api-spec.spec.ts` + 임시 스크린샷 스펙 | 실행, 12 passed | mock AI·격리 Compose. 임시 스펙은 지웠다 |
| PRJ/ | 변경 전·후 1440px·390px 스크린샷 비교 | 실행 | 스크린샷은 Git 밖 작업 폴더에만 둠 |
| PRJ/ | 전체 E2E | 미실행 | 같은 날 전체 실행의 기존 실패는 [worker 기록](../2026-12-09-worker-replicas/README.md) 참고 |
