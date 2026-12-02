# API 명세 정적 경로 확인 문구 보정

- 날짜: 2026-12-02 (Asia/Seoul)
- 상태: 완료
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·검증). 프런트 문구와 해당 테스트만
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: 경로 확인 표시가 동적 등록이나 분석 누락까지 확인한 것처럼 읽히지 않게 문구를 바로잡는다. 추출 로직은 바꾸지 않는다.
- 완료 조건: 표시 문구 보강, 문구 기대값 테스트 통과, 타입체크·빌드 통과
- 변경 범위: `PRJ/frontend/src/ApiSpecView.tsx`, `PRJ/frontend/tests/shared-api-spec.spec.ts`

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, rules/frontend.md, rules/backend.md의 "API 경로 확인", PRJ/README.md 검증 명령
- `PRJ/backend/app/route_verification/` 는 선언 파일·경로·메서드 일치만 본다는 설명(backend.md)을 근거로 문구 결정

## 계획

1. 문구 수정 → 소스 diff 확인
2. 테스트 기대값 갱신 → 격리 E2E로 해당 spec 통과

## 판단·진행 요약

- 변경 문구
  - 뱃지 "코드에서 확인됨" → "분석된 코드의 정적 선언과 경로 일치"
  - 제목 "API 변경 없음" → "분석된 코드 기준 API 변경 없음"
  - 확인 안내에 "동적 등록(mount 접두사 등)·분석에서 빠진 파일·설정 접두사는 별도로 확인하세요." 추가. 기존 "실제 동작과 요청·응답은 확인하지 않았습니다." 유지
- 대안: 안내만 추가하고 뱃지는 유지. 뱃지가 단독으로 읽히므로 함께 바꿨다.

## 검증

실행함 (PRJ/frontend, PRJ/):
- `npx tsc -b` 종료 0
- `npm run build` 성공
- `sh scripts/e2e.sh tests/shared-api-spec.spec.ts` (격리 Compose·DB·Auth) 10 passed, 종료 0

실행하지 않음: 전체 E2E 스위트, 백엔드 pytest(백엔드 무변경), 실제 모델·서비스 DB 연결.
참고: 이 E2E 이미지는 작업 트리 전체로 빌드되어 다른 작업자의 RoleReview.tsx 변경도 포함된다.

## 인계

- 문서 갱신은 이번 범위 밖이라 하지 않았다. 제안은 최종 보고 참고: PRJ/rules/frontend.md의 API 명세 화면 설명과 PRJ/docs/spec의 "코드에서 확인됨" 표기가 있으면 새 문구와 맞출 것.
- 남은 일: 없음

## 후속 수정(리뷰 반영)

리뷰 지적: modify 엔드포인트의 확인 배지가 변경 후 경로까지 확인한 것처럼 읽힌다.

- 사실 확인: `route_verification/__init__.py`는 `action == "modify"`이면 `endpoint["current"]`(변경 전 메서드·경로)만 `match_route`로 검사한다. 변경 후 경로는 검사하지 않는다. 백엔드는 수정하지 않았다.
- 변경(`PRJ/frontend/src/ApiSpecView.tsx`): modify이고 confirmed이면 배지를 "현재 경로만 분석된 코드의 정적 선언과 일치"로, 안내를 "현재 경로(변경 전)에서 ... 변경 후 경로는 확인하지 않았습니다."로 바꿨다. reuse의 문구는 그대로다.
- 변경(`PRJ/frontend/tests/shared-api-spec.spec.ts`): 현재 경로만 confirmed인 modify 사례(api-d)를 추가해 배지·안내·코드 위치를 검증하고, 변경 건수 3개, `GET /old` 2건으로 기대값을 맞췄다.
- 검증(실행함): `npx tsc -b` 종료 0, `npm run build` 성공, `sh scripts/e2e.sh tests/shared-api-spec.spec.ts` 격리 Compose(실행마다 고유 프로젝트명·임의 포트) 통과 후 정리, 잔여 컨테이너 0.
- 미실행: 전체 E2E, 백엔드 pytest(백엔드 무변경), 실제 모델·서비스 DB.
