# 보기 모드 화면 속성 패널 제거

- 담당: JS
- 날짜: 2026-12-10

## 목표·완료 조건

초안 확인(보기 모드)의 화면 시안 상세에서 우측 화면 속성 패널과 톱니 버튼을 없앤다. 직접 편집 모드의 속성 편집은 유지한다.

## 결정

- 패널은 직접 편집의 유일한 시안 편집 UI라 완전 삭제 대신 보기 모드에서만 숨긴다(사용자 선택 1번).
- 보기 모드 요소 클릭 시 대화 태그 추가(onSelectItem)는 그대로 둔다.

## 변경

- `PRJ/frontend/src/Wireframes.tsx`: 톱니 버튼·`wire-inspector`를 `editing`일 때만 표시. 보기 모드 전용 안내 문구(`editing-hint`) 제거.
- `PRJ/frontend/src/styles.css`, `hplan.css`: 사용하지 않게 된 `.editing-hint` 스타일 제거.
- `PRJ/frontend/tests/studio.spec.ts`: 보기 모드에 속성 패널 버튼이 없음을 확인하도록 변경.
- `PRJ/frontend/tests/workspace-layout.spec.ts`: 속성 패널 레이아웃 테스트 2개가 직접 편집 진입 후 패널을 열도록 변경.

## 검증

- 실행: `npm run build` 통과.
- 실행(route mock, 별도 vite 5217 포트): `playwright test tests/workspace-layout.spec.ts` 7 passed.
- 미실행: `studio.spec.ts`(mock 백엔드·studio_test DB 필요).

## 인계

- 남은 작업: 격리 환경에서 `studio.spec.ts` 실행.
