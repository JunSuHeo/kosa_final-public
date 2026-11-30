# 구현 계획

| 순서 | 계획 | 결과 | 배포 |
| --- | --- | --- | --- |
| 1 | [역할·배정·기획 공유](01-project-sharing.md) | 배정된 USER/DEVELOPER가 기획을 읽기 전용으로 조회 | 먼저 배포 가능 |
| 2 | [API 명세](02-api-spec.md) | 확인본별 명세를 만들고 DEVELOPER에게만 제공. 기존 API는 모두 "경로 미확인" | 3과 함께 |
| 3 | [API 경로 확인](03-route-verification.md) | Spring MVC → Spring Boot → FastAPI 경로 확인 | 2와 함께 |

## 시작 조건

- 커밋된 `main`(`e36a829`)은 web 빌드가 실패한다. [Wireframes 병합 오류 수정](../../2026-11-30-wireframes-merge-fix/README.md)이 먼저 커밋돼야 한다. 이 변경을 기능 커밋에 섞거나 되돌리지 않는다.
- 설계와 계획도 커밋한 뒤, 위 수정이 포함된 커밋에서 기능 브랜치를 만든다. `main`에 직접 구현하지 않는다. 사용자가 실행 방법과 커밋을 승인한 뒤 시작한다.
- `PRJ/AGENTS.md`와 `PRJ/rules/`의 관련 문서를 다시 읽는다. 시작 전 전체 backend 테스트와 `npm run build`를 실행해 기존 실패를 기록한다.
- 새 migration 번호(009, 010)가 이미 쓰였으면 다음 번호로 바꾸고 계획의 파일명도 함께 고친다.

## 공통 명령

아래 약칭은 저장소 루트에서 실행하는 명령이다. 다른 체크아웃에서 동시에 테스트하면 프로젝트명을 다르게 한다.

`PYTEST <인자>`:

```bash
(cd PRJ && docker compose -p kosa-api-spec-test --env-file .env.example -f compose.yaml -f infra/test.compose.yaml --profile test run --build --rm test uv run --frozen pytest -q <인자>)
```

`E2E <파일>`: `(cd PRJ && sh scripts/e2e.sh <파일>)`. 격리된 DB·Auth와 mock AI를 쓴다.

`BUILD`: `(cd PRJ/frontend && npm ci && npm run build)`

`CONTRACT`: `(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python ../scripts/check_contracts.py)`

`OPENAPI`(API를 바꾼 작업에서 실행):

```bash
(cd PRJ/backend && APP_ENV=local AUTH_MODE=mock AI_MODE=mock uv run --frozen python -c 'import json; from pathlib import Path; from app.main import app; Path("../docs/spec/openapi.json").write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n")')
```

테스트가 끝나면 `(cd PRJ && docker compose -p kosa-api-spec-test --env-file .env.example -f compose.yaml -f infra/test.compose.yaml --profile test down)`으로 이 테스트 프로젝트만 정리한다. 기본 프로젝트의 컨테이너와 볼륨은 건드리지 않는다.

## 단계별 완료 확인

각 계획의 마지막 작업 뒤 `PYTEST`(인자 없음), `CONTRACT`, `BUILD`, `(cd PRJ && sh scripts/e2e.sh)`, `git diff --check`를 실행한다. 모두 종료 코드 0이어야 한다. 실행 결과와 미실행 항목은 [작업 기록](../README.md)에 구분해 적는다. live 모델 검증과 배포는 별도 요청 없이는 하지 않는다.
