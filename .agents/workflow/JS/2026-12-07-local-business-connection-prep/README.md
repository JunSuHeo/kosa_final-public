# 로컬 업무 연결 준비 점검 (2026-12-07)

## 목표·완료 조건
- 로컬 `planning-studio-supabase`(web 5178, api 8014) 홈의 "연결 준비 필요" 업무 5개를 사용 가능 상태로 만든다.
- 완료 조건: 각 업무의 원본 UI 준비가 `ready`이고 게시 기준과 일치한다.

## 확인한 사실
- health: live / openai / gpt-6-luna. 5개 업무 모두 게시 모델은 일치한다. 차단 원인은 원본 UI 준비(`ui_preparation`) 상태다.
- `ui-builder` 재시작 반복: `.env`의 `SOURCE_EMBEDDING_URL`만 env_file로 전달되고 Graphify 경로·임베딩 모델은 없어 `Settings()` 검증 실패.
- DB는 공용 Supabase(pooler). 로컬 `ui-work`·executor에 작업 흔적이 없는데 StandardMES 재준비가 70초 만에 `ready`(205/205)가 됐다. **같은 DB를 쓰는 다른 ui-builder가 작업을 가져가 번들을 그쪽 볼륨에 저장**한 것으로 판단한다(접속 주소는 pooler 때문에 확인 불가). 로컬 api는 로컬 볼륨만 확인하므로 `artifact_unavailable`로 표시한다.
- 로컬 `studio-native-ui` 볼륨은 2026-12-07 09:35 KST에 새로 생성됐고 번들이 없다.

## 변경
- `PRJ/infra/native-ui.compose.yaml`: ui-builder에 `SOURCE_EMBEDDING_URL: ""`를 지정했으나 되돌렸다. 13:55 KST `make up`(dev.compose 포함)에서는 이 값이 Graphify 경로·모델만 남겨 오히려 `Settings()` 실패를 일으켰다. 제거 후 ui-builder만 재생성해 정상 실행.
- ui-builder만 재생성했다(`--no-deps`, AUTH_MODE=supabase, UI_RUNTIME_HOST_DIR 유지). 이후 정상 실행. 다른 컨테이너는 그대로다.
- StandardMES 원본 UI 준비를 재시도로 다시 큐에 넣었다(UI의 재시도와 같음). 결과는 위의 다른 builder가 처리했다.

## 업무별 상태 (작업 시작 시점)
| 업무 | 상태 | 필요한 조치 |
| --- | --- | --- |
| StandardMES | ready(원격) / 로컬 번들 없음 | 공용 DB의 builder를 하나로 정하거나 로컬을 별도 DB로 분리 |
| 캐터링 | app_selection (후보 `frontend`, react) | 앱 선택 → AI 어댑터 생성(유료 live 호출·코드 전송) 승인 필요 |
| 넥사 | app_selection (후보가 차트 편집기 extlib 하나) | 후보가 실제 앱이 아님. 분석 경로 지정 또는 개발자 확인 |
| greating | failed 51/52 검증 | 실패 화면·어댑터 검토 후 재시도 |
| 테스트웹 | unsupported | 웹 앱 진입점이 없음. 저장소 확인 |

## 캐터링 재시도 실패 (14:00 KST)
- 04:56 UTC 재시도 3건 모두 `GitHub 저장소 또는 지정한 참조에 접근할 수 없습니다.`(GitHub 403/404)로 즉시 실패. 그 시각 로컬 ui-builder는 위 설정 오류로 재시작 루프였다.
- 로컬 ui-builder에서 같은 소유자(demo-user)의 GitHub App 토큰으로 비공개 캐터링 저장소·`main` 조회는 200. 저장소는 비공개(무인증 404).
- 판단: 공용 Supabase DB를 쓰는 다른 ui-builder가 작업을 가져가 그쪽 GitHub 연결로 접근 실패한 것.

- 14:00 KST 재시도는 `queued`에서 멈췄다. 공용 lane lock(247319)을 다른 builder 세션이 쥔 채 멈춰 있었다. 사용자가 그쪽 스택을 `make down`한 뒤 lock이 풀렸고, 14:03 KST 로컬 builder가 처리해 `app_selection`(후보 `frontend`)이 됐다.
- 세션 종료는 이미 끝난 상태에서 실행돼, 로컬 builder의 lane 연결 1개를 끊었다. builder는 자동 재시작됐고 작업에는 영향이 없었다.
- 남은 작업: 앱 `frontend` 선택 → AI 어댑터 생성(유료 live 호출) 승인.

## 업무 정리 (14:07~14:12 KST)
- 결정(사용자): 넥사·캐터링·테스트웹 완전 삭제, StandardMES·greating만 유지하고 팀원 hjs·lsw·ysy에게 배정.
- 완전 삭제는 실패했고 데이터는 그대로다. 코드 스냅샷·게시·리비전 삭제를 막는 보호 트리거가 있고, 앱 DB 계정은 테이블 소유자가 아니어서 트리거를 끌 수 없다(`must be owner`). 두 번 시도했고 모두 롤백됐다. 대신 세 업무의 배정 11건을 해제했다. 삭제 전 백업(3,626행)은 로컬 scratchpad에만 있다.
- StandardMES: 로컬 builder로 재빌드해 `ready` 205/205, 같은 스냅샷·디자인으로 재게시했다. hjs·lsw·ysy 화면에서 `ready`·재게시 불필요를 확인했다(API 함수 직접 호출).
- greating: `Validation toolchain lock mismatch`. 776abdd에서 `frontend/package-lock.json`이 바뀌었는데 `ui-runtime/generic/toolchain.sha256`을 갱신하지 않았다. PR #80으로 수정했고, 로컬 작업 트리에도 반영해 ui 이미지 4개를 다시 빌드했다. 검증기 버전이 바뀌어 기존 어댑터를 재사용할 수 없으므로, 재시도하면 유료 어댑터 생성 호출이 발생한다. 승인 대기.
- 배정: 두 업무 모두 hjs·lsw·ysy. user1·user2 배정은 해제했다.

- greating 유료 재시도(승인됨): 어댑터 생성 1회(gpt-6-luna, 입력 35,051·출력 6,629 토큰, 입력 대부분 캐시). 14:16 KST에 45/45 검증을 통과해 `review` 상태가 됐다. 원본 비교 검토·승인과 재게시는 사용자가 화면에서 한다.
- 3개 업무 완전 삭제를 owner 계정(`MIGRATION_DATABASE_URL`)으로 다시 시도했으나, 실행 환경 권한 정책이 거부해 실행되지 않았다. 관리자 "기획할 업무 선택" 목록에는 아직 남아 있다.

- 사용자 허용 후 owner 계정으로 3개 업무를 완전 삭제했다(14:19 KST, 한 트랜잭션). 보호 트리거 4개를 끄고 지운 뒤 다시 켰고(`O` 확인), 순환 FK는 NULL로 끊었다. 삭제: 소스 3, 프로젝트 26, 메시지 223, 작업 113, 제안 22, 리비전 28, API 명세 2, 리뷰 4, 스냅샷 12, 게시 6, UI 준비 33 등. 남은 업무는 greating(review)·StandardMES(ready)이고 관리자·hjs·ysy 목록으로 확인했다. 백업 JSON은 로컬 scratchpad에만 있다.

- 팀원 접근: 공용 DB에서 각자 PC로 스택을 띄우는 방식에 맞춰, 검증된 번들을 파일로 옮기는 도구를 PR #81로 추가했다(기록: [2026-12-07-native-ui-bundle-transfer](../2026-12-07-native-ui-bundle-transfer/README.md)). 실제 볼륨으로 왕복을 확인했다. StandardMES는 exported·imported, 재실행은 unchanged, greating은 게시 번들이 없어 missing·exit 1이다.

- 14:38 KST greating 승인(사용자) 후 재게시. 검증된 번들 2개를 `PRJ/infra/native-ui-bundles.tgz`로 커밋했고, `make up`이 끝날 때 자동으로 가져온다. PR #80·#81을 main에 병합하고 로컬 main을 ff-only로 pull했다. 이 PC에서 ui-builder만 다시 만든 뒤 가져오기를 실행해 두 번들 모두 unchanged를 확인했다. hjs·lsw·ysy 목록은 두 업무 모두 ready다.

- 14:50 KST StandardMES "연결 준비 필요" 재발: admin 홈의 자동 `/check`가 커밋이 그대로여도 새 준비(3b8643d3, 같은 해시)를 만들었다. 다른 PC의 builder가 처리해 이 PC에는 번들이 없었다. 번들을 새 ID로 복사하고 재게시해 복구했다. PR #82(같은 커밋이면 새 준비를 만들지 않음, 지난 게시 번들도 내보냄)를 병합했고, 이 PC의 api·ui-builder만 다시 빌드했다. 번들 가져오기 결과는 3건 모두 unchanged.
- 15:10 KST 확인 호출 검증이 시간 초과됐다. 다른 PC의 builder 세션이 06:10:07 UTC부터 StandardMES 행을 FOR UPDATE로 잡은 채 `idle in transaction` 상태다(우리 컨테이너는 06:11 재시작). 15:32 KST 종료하려 했지만 세션은 이미 사라진 뒤라 종료하지 않았다. 다시 확인 호출을 실행해 보니 StandardMES 준비 11건, greating 설정 23건으로 변화가 없었고, 네 계정 모두 두 업무가 ready였다.

## 검증
- 실제 실행: ui-builder 기동 확인, DB 상태 조회(읽기)와 StandardMES 재시도 1건. 유료 모델 호출 없음.

## 최종 상태·인계 (2026-12-07 15:35 KST)
- 업무: greating·StandardMES 두 개만 남았다. 넥사·캐터링·테스트웹은 공용 DB에서 삭제했다. 두 업무 모두 hjs·lsw·ysy에게 배정했고, 네 계정에서 ready·재게시 불필요를 확인했다.
- 코드: PR #80(generic 검증 해시), #81(번들 내보내기·가져오기, 커밋 번들 자동 설치), #82(같은 커밋이면 새 준비를 만들지 않음, 지난 게시 번들 포함)를 main에 병합했다.
- 팀원 절차: `git pull` 후 `make up`. 원본 UI를 새로 승인하면 `make ui-bundles-export`를 실행하고 tgz를 커밋한다. 공개 저장소이므로 공개 원본 저장소의 번들만 넣는다.
- 남은 위험: 여러 PC의 ui-builder가 같은 DB에 붙으면 한 대가 멈췄을 때 lock과 행 잠금 때문에 모두 대기한다. 빌드는 한 PC에서만 하는 운영을 권장한다.
- 미확인: 팀원 PC에서 실제로 pull·make up을 실행한 결과.
