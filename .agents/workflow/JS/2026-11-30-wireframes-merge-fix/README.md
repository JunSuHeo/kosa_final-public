# Wireframes 병합 오류 수정

- 날짜: 2026-11-30 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude Code — 조사·수정·검증
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: `make up`의 web 빌드 오류(TS17002, `Wireframes.tsx:634`) 수정
- 완료 조건: 프런트엔드 빌드 성공. 병합된 양쪽 기능(시안 중앙 배치, 모바일 폭 맞춤) 유지
- 변경 범위: 상세 시안의 배율·배치 코드와 해당 안내

## 계획

1. 병합 커밋과 양쪽 부모 비교 → 잘못 합쳐진 구간 확인
2. 두 기능을 함께 유지하도록 수정 → `npm run build`
3. 격리 E2E에서 배치·모바일 흐름 확인

## 판단·진행 요약

- 확인한 사실: 병합 커밋 `08643e5`의 `Wireframes.tsx` 충돌 해결에서 여는 부분은 main(`deab0a2`)의 `<div className="wire-sheet">`, 닫는 부분은 기능 브랜치(`2d25d5d`)의 `</WireSheet>`가 남았다. `tsc -b`로 같은 오류를 재현했다.
- 선택과 이유: `WireSheet` 래퍼를 복원하고 모바일 배율도 함께 전달했다. CSS `--wire-scale` 하나로 래퍼 크기와 시안 transform을 계산하며 700px 이하에서는 모바일 배율을 사용한다.
- 대안: 닫는 태그만 `</div>`로 바꾸면 빌드 오류는 해소되지만 `WireSheet`가 쓰이지 않는다. `.wire-sheet`는 absolute 배치이므로 중앙 배치와 스크롤 영역도 유지되지 않는다. 모바일의 기존 `zoom`/`transform: none`만 유지하면 래퍼 크기와 시안 크기가 달라진다.
- 기존 `paddingBottom` 인라인 값은 기능 브랜치에서 래퍼 크기로 대체한 코드이므로 제거했다.

## 변경 파일

- `PRJ/frontend/src/Wireframes.tsx`: `WireSheet` 복원, 모바일 배율·측정 ref 연결
- `PRJ/frontend/src/hplan.css`, `journey.css`: 래퍼와 시안에 같은 배율 적용
- `PRJ/rules/frontend.md`: 모바일 배율 적용 방식 안내

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/frontend/ | `npx tsc -b` (수정 전) | 실패 | TS17002 재현 |
| PRJ/frontend/ | `npm run build` (수정 후) | 통과 | 종료 코드 0 |
| PRJ/ | `sh scripts/e2e.sh tests/workspace-layout.spec.ts tests/business-journey.spec.ts tests/visual-fit.spec.ts tests/workspace-width.spec.ts` | 통과 | 15 passed. Docker web 빌드 포함. 격리 DB/Auth·mock AI 사용, 종료 후 테스트 환경 정리 |

## 결과·인계

- 완료 내용: 빌드 오류 수정, 시안 중앙 배치와 모바일 폭 맞춤 유지
- 미확인·남은 작업: 실제 Supabase를 사용하는 `make up`과 나머지 E2E는 실행하지 않음. 커밋하지 않음
- 다른 에이전트 기록·정제한 로그 링크: 해당 없음
