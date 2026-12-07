# 원본 UI 번들 내보내기·가져오기

- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 완료(브랜치 `feat/native-ui-bundle-transfer`, PR 참조)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(구현·검증 전체)
- 요청·목표: 공유 Supabase DB를 쓰는 모든 팀원이 자기 Studio에서 게시된 greating·StandardMES 원본 UI를 다시 빌드하지 않고 연다. 번들은 각 기기의 `studio-native-ui` 볼륨에만 있으므로 검증된 번들을 파일로 전달한다.
- 완료 조건: 왕복·해시 불일치·재실행·경로 거부 테스트, 기존 백엔드 테스트 통과, PR.
- 변경 범위: `PRJ/backend/app/ui_bundles.py`(신규), `manage.py`, `tests/test_ui_bundles.py`(신규), 루트 `Makefile`, `PRJ/README.md`, `PRJ/rules/infra.md`, `PRJ/rules/backend.md`.

## 판단 요약

- 대상: `studio_sources.publication_id` → 게시본 `ui_preparation_id` → `studio_ui_preparations.status='ready'`이고 `index.html`이 있는 디렉터리.
- 가져오기는 DB 행(ready·같은 bundle_hash), 압축 해제 결과 해시가 맞을 때만 볼륨 안 임시 디렉터리에서 rename한다. 기존 디렉터리는 같으면 건너뛰고 다르면 거부한다. 경로 위반이 하나라도 있으면 전체 거부한다.
- 리뷰 반영(Codex P2): 내보내기는 게시본 ready 대상마다 로컬 번들이 없으면 `missing`, `bundle_digest`가 DB `bundle_hash`와 다르면 `invalid`로 stderr에 표시하고 archive에서 뺀다. 하나라도 있으면 exit 1이며 Makefile은 `FILE`을 만들지 않고 `FILE.part`를 남긴다고 안내한다.
- 관리 명령의 공통 오류 문구를 stderr로 옮겼다. 내보내기가 stdout을 archive로 쓰기 때문이다.

## 검증

- `make test`(격리 `studio_test`): 결과는 PR 본문 참조.
- 리뷰 반영 후 `make test`(격리 프로젝트 `kosa-test-*`): 657 passed, 4 skipped. 내보내기 missing·invalid·명령 exit 1 테스트 포함.
- 격리 테스트 컨테이너에서 `python -m app.manage export-ui-bundles`/`import-ui-bundles` 실행(빈 DB): export 0, import 0, 잘못된 입력 1과 `archive rejected`.
- 미실행: 실제 `planning-studio-supabase` 스택에서의 export·import(서비스 스택은 건드리지 않음).
