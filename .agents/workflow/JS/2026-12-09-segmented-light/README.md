# 원본 UI / 화면 시안 토글 색상 정리

- 날짜: 2026-12-09 (Asia/Seoul)
- 상태: 완료(미커밋)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code(Opus) — CSS 수정, 정적 캡처 확인
- 요청·목표: 화면 시안 상세 툴바의 원본 UI/화면 시안 토글이 보라색이라 주변과 어울리게 변경
- 완료 조건: 토글이 툴바의 다른 버튼과 같은 밝은 회색·파란 강조로 표시

## 판단·진행 요약

- 확인한 사실: `.segmented`는 예전 어두운 보라 테마(`styles.css`)에만 정의되고, 현재 밝은 테마(`hplan.css`)에서 덮어쓰지 않았다. 사용처는 `Wireframes.tsx`의 화면 보기 방식 토글 하나.
- 선택: `hplan.css`에 `.segmented` 덮어쓰기 추가. 배경 `--surface`, 테두리 `--line`, 글자 #475569, 활성은 흰 배경·#1d4ed8·약한 그림자, hover는 `.icon-button`과 같은 #eff3f9.

## 변경 파일

- `PRJ/frontend/src/hplan.css`

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| scratch | styles.css+hplan.css를 읽는 정적 툴바 마크업을 Playwright로 캡처 | 확인 | 실제 앱 화면이 아닌 동일 class 재현 |

## 추가: 기획 질문 평가 창 선택지

- 확인한 사실: 초안 생성 뒤 뜨는 `QuestionFeedback.tsx`의 "기획 질문 평가" 창은 라디오·체크박스를 브라우저 기본 모양으로 표시했다(사용성 테스트 캡처 `output/playwright/ux1209/P1/T5-dialog.png`). 대화 질문 카드의 선택 버튼은 이미 테마가 적용돼 있었다.
- 변경: `PRJ/frontend/src/journey.css`에서 선택지 label을 질문 카드 선택 버튼과 같은 테두리·배경·선택 강조(#eaf2ff, #2563eb)로 표시하고, 입력은 `accent-color`로 파란색, 기타 사유 textarea도 같은 테두리로 맞춤. 마크업·동작 변경 없음.
- 검증: 같은 class 마크업(미선택/선택+사유)을 styles.css·hplan.css·journey.css로 렌더해 Playwright 캡처 확인. 실제 앱 화면 미확인.
