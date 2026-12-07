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

## 리뷰 반영 (2차)
- `refresh_source`: 현재 스냅샷의 `analysis_version`(`.retry-` 앞부분)이 `analysis_version(source)`와 다르면 바뀐 것으로 본다(일반 경로가 `schedule`로 새 스냅샷을 만드는 조건과 같음). resolve 성공 시 원본 UI 경로도 `last_error=NULL`·`working_tree_dirty`를 갱신한다. 테스트: 같은 커밋 `/check` 후 오류·dirty 해제, 분석 버전 변경 시 새 준비.
- `ui_bundles.py` 내보내기: `studio_source_publications` 전체가 가리키는 ready 준비를 담는다(프로젝트는 시작한 게시본에 고정되므로). 현재 게시본은 그대로 엄격(missing·invalid → exit 1). 지난 게시본은 `(past)`로 표시하고 missing은 통과(다른 컴퓨터에만 있을 수 있음), invalid는 exit 1(이 컴퓨터 볼륨의 파일이 검증 해시와 달라 손상이므로 조용히 빼면 팀원이 모름). README·infra.md·backend.md 문장 갱신.
- 커밋된 archive 재생성: 이미지 `planning-studio-supabase-ui-builder` 일회용 컨테이너에 브랜치의 `ui_bundles.py`·`manage.py`와 live 번들 볼륨을 읽기 전용으로 붙여 실행(실행 중 스택·공유 DB 쓰기 없음, env 파일은 실행 후 삭제). 결과: exported greating aba06843, StandardMES 3b8643d3, (past) StandardMES 1fde9c04. missing (past) greating cfa33d01, StandardMES 298cc76b. 1fde9c04와 3b8643d3은 bundle_hash가 같아 archive가 약 6.6MB→12.8MB로 커졌다.
- `make test`(분리 Compose DB): 663 passed, 4 skipped.

## 인계
- 이미 생긴 중복 준비(3b8643d3 등)와 게시본 정리는 이 PR 범위 밖. 배포 후 필요하면 재게시나 수동 정리.
- 바뀐 커밋 경로는 API와 빌더가 각각 resolve 한다(기존 동작 유지).
