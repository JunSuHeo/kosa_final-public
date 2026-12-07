# 같은 커밋 새로고침이 원본 UI 준비를 새로 만들지 않게 수정

## 목표
admin이 홈을 열 때 `/check`→`refresh_source`가 커밋이 그대로여도 MES 준비(studio_ui_preparations)나 `prepare_ui` 설정(studio_ui_setups)을 새로 만들어, 다른 머신에서 번들 없음·재게시 필요·업무 연결 준비 상태가 되는 문제를 막는다.

## 확인한 사실
- 원인: `refresh_source`가 `native_ui.applies(source)`이면 커밋 확인 없이 `enqueue(resolve_new=True)`로 항상 새 행을 만들었다. 빌더는 같은 커밋의 캐시 번들을 복사해 새 행을 ready로 만들고, 게시본은 예전 preparation id를 가리킨다.
- 관찰(사용자 보고): 2026-12-07 14:50 KST MES 새 준비 3b8643d3이 게시본 1fde9c04와 같은 bundle_hash로 생성.

## 변경
- `PRJ/backend/app/source_api.py`: 원본 UI 대상도 먼저 `resolve(source)`(같은 오류 처리). 커밋이 현재 스냅샷과 같고 dirty가 아니면 `enqueue(c, source)`(버전이 같으면 no-op), 바뀌면 기존 `resolve_new=True`. 응답 형태는 그대로.
- 테스트: `test_native_ui.py` 같은 커밋 `/check` 후 준비 1개·게시 기준 유지, 기존 `/analyze` 테스트는 바뀐 커밋으로 resolve mock. `test_ui_activation.py` 같은/바뀐 커밋 parametrize.
- `PRJ/docs/spec/README.md` /check 항목에 규칙 한 줄 추가.

## 검증
- `make test`(분리 Compose DB): 660 passed, 4 skipped.
- 수정 전 코드로 같은 테스트 실행: 같은 커밋 두 테스트만 실패(2 == 1). 실행 서비스·공유 DB는 건드리지 않음.

## 인계
- 이미 생긴 중복 준비(3b8643d3 등)와 게시본 정리는 이 PR 범위 밖. 배포 후 필요하면 재게시나 수동 정리.
- 바뀐 커밋 경로는 API와 빌더가 각각 resolve 한다(기존 동작 유지).
