# 초안 먼저 표시·미리 생성 넘겨받기 실제 모델 격리 측정

- 날짜: 2026-12-10 (Asia/Seoul). 담당: JS. 실행: Claude(메인 세션). Codex 위임은 sandbox의 Docker 소켓 거부, full-access 실행의 auto mode 차단으로 진행하지 못해 직접 실행했다.
- 목표: 클릭부터 첫 초안 표시(t1)와 보완 완료(t2)까지 시간을 잰다. 시나리오마다 1회. 승인하지 않는다. 비용 상한 US$5(자체 설정).

## 환경

- 별도 Compose 프로젝트 `deferred1210-live`(`compose.yaml` + `infra/native-ui.compose.yaml`), 서비스 db·api·worker(1개)·native-ui·pdf-capture. API 8079, DB 127.0.0.1:54393, native UI 5302. `APP_ENV=local`, `AUTH_MODE=mock`, `AI_MODE=live`. OpenAI `gpt-6-luna`. 저장소 지식 설정(graphify 경로·임베딩)은 서비스 worker와 같은 값을 사용했다.
- 데이터: 이전 측정의 격리 볼륨 `prefetch1210-live_{studio-data,studio-native-ui,studio-adapter-work,studio-attachments}`를 새 `deferred1210-live_*` 볼륨으로 복사했다. 원본 볼륨은 바꾸지 않았다. migration 027은 시작할 때 적용됐다.
- 임시 `PRJ/.env`: 서비스 `.env`에서 GITHUB_·SUPABASE_·LOCAL_REPOSITORY_ROOT 줄을 빼고 만들었다. 측정 뒤 삭제했다. 서비스 Compose `planning-studio-supabase`와 그 DB·볼륨에는 접근하지 않았다(서비스 worker의 환경변수 이름과 값만 조회).
- 요청은 이전 측정과 같다: 생산계획등록 생산완료예정일 입력란·두 표 열 추가. 세 시나리오 모두 대화 첫 턴이 질문 0개, source blocker 없음이었다.
- 측정: 화면 버튼과 같은 `POST /api/projects/{id}/jobs`를 보낸 시각이 t0이다. 1.3초 간격 `GET /api/projects/{id}`에서 proposal이 처음 보인 시각이 t1, job이 `waiting_review`가 된 시각이 t2다. 브라우저 렌더링 시간은 포함하지 않는다.

## 결과

| 시나리오 | 대화 완료→클릭 | 클릭 시 미리 생성 | 응답 job | 클릭→초안(t1) | 클릭→보완 완료(t2) | t1 상태 | t2 검증 |
| --- | ---: | --- | --- | ---: | ---: | --- | --- |
| S1 `DRAFT_PREFETCH=false` | 약 0초 | 없음 | 요청 id, queued | **43.1초** | 148.4초 | running, validation running | ready, 이슈 6 |
| S2 미리 생성 on | 12.3초 | prefetch_running, policy_check, 호출 2 | 미리 생성 id, running, usage 2 | **29.4초** | 121.8초 | running, validation running | blocked, 이슈 12 |
| S3 미리 생성 on (수정 전) | 41.2초 | prefetch_running, implementation, 호출 7 | 미리 생성 id, running, usage 7 | **84.1초** | 84.1초 | 초안 먼저 표시 없음 | blocked, 이슈 11 |
| S3' 미리 생성 on (수정 후) | 42.2초 | prefetch_running, implementation, 호출 7 | 미리 생성 id, running, usage 7 | **10.6초** | 84.3초 | running, validation running | blocked, 이슈 13 |

- 넘겨받기: S2·S3·S3' 모두 응답 job id가 미리 생성 job id와 같았다. 각 job usage의 단계는 readiness부터 semantic_review까지 13개이고, readiness~implementation은 한 번씩만 있다. 진행 중 호출을 버리지 않았다.
- 초안 먼저 표시: S1·S2·S3'에서 t1과 t2 사이에 proposal id가 같았고, t1에는 job running·`validation.state=running`이었다.
- S3 결함: wireframes 뒤에 넘겨받은 job은 초안을 먼저 보여 주지 않았다. 구현 에이전트가 후처리 호출 직전마다 `show_draft`를 부르도록 고쳤고(mock 테스트 추가), S3'에서 10.6초를 확인했다.
- t1→t2 내용 변화(S3' 1건): 기능 5·화면 2·요구사항 4·PRD 절 6개 수와 기능·화면 이름은 같았다. prd·features·flow·screens의 세부 내용은 보정으로 달라졌다. t1에는 구현 계획이 없고 t2에 생겼다.
- t2 검증이 blocked인 것은 모델 출력 결과다. 이번 변경과의 관계는 확인하지 않았다. 1회 관측이다.

## 단계별 호출 시간(초)

| 단계 | S1 | S2 | S3 | S3' |
| --- | ---: | ---: | ---: | ---: |
| readiness | 1.8 | 2.4 | 1.7 | 2.5 |
| policy_extract | 6.1 | 3.7 | 4.9 | 3.7 |
| policy_check | 7.5 | 6.7 | 6.8 | 3.0 |
| prd | 5.3 | 7.5 | 6.1 | 6.5 |
| features | 8.6 | 9.3 | 8.0 | 11.4 |
| flow | 5.4 | 3.7 | 5.7 | 4.6 |
| wireframes | 5.9 | 6.4 | 6.2 | 4.9 |
| implementation | 25.4 | 25.0 | 15.9 | 14.1 |
| experience | 12.6 | 14.7 | 11.0 | 11.3 |
| semantic_review | 3.6 | 4.0 | 4.9 | 7.0 |
| repair | 39.4 | 29.1 | 31.9 | 36.9 |
| experience | 19.2 | 14.9 | 14.5 | 14.0 |
| semantic_review | 4.2 | 4.0 | 5.5 | 5.6 |

readiness~wireframes 호출 합은 S1 40.6초, S2 39.7초다. 클릭부터 초안까지는 이 합에서 클릭 전에 끝난 호출을 빼고, worker 대기와 초안 저장 시간을 더한 값이다.

## 비용

격리 DB에서 측정 시작(06:58 UTC) 뒤 생성된 job의 usage 합계: 호출 56회(대화 턴과 S3 수정 전후 포함), 입력 1,564,732, 출력 90,493 토큰. 입력 US$0.10/M, 출력 US$0.50/M로 **약 US$0.20**. 캐시 입력도 정가로 계산했다. 청구액과 다를 수 있다.

## 종료와 한계

- `docker compose down`(볼륨 유지): `deferred1210-live_{studio-data,studio-native-ui,studio-adapter-work,studio-attachments,studio-pdf,studio-question-feedback}`. 임시 `PRJ/.env` 삭제.
- 측정한 코드: worktree 미커밋 상태(`worker.py` sha256 앞 16자 `9667433ce2b3e0c6`, `draft_prefetch.py` `f3dc7e27878972cb`, S3' 기준).
- 시나리오마다 1회만 측정했다. 대화 직후 바로 클릭하면 사전 생성 효과가 없어 S1 수준(약 40초)이다. 20초 안에 들려면 클릭 전에 사전 생성이 대략 features까지 끝나 있어야 한다(대화 완료 후 약 25초). 화면 렌더링, 보완 중 표시, t1→t2 내용 교체에 대한 사람의 반응은 확인하지 않았다.

## 2차 측정: business.v15 (정책 단계 병렬화, 같은 날)

- 같은 격리 Compose `deferred1210-live`·같은 볼륨·같은 요청. `up -d --build`로 v15 코드를 반영했다(`worker.py` sha256 앞 16자 `b7a0208de1a164e2`, `planning_pipeline.py` `2fe03d015aac4209`, `draft_prefetch.py` `ba9efcdd6a4e169a`, `generation.py` `f161f1288fb525bd`). 세 job 모두 `prompt_version=business.v15`.

| 시나리오 | 대화 완료→클릭 | 클릭 시 미리 생성 | 클릭→초안(t1) | 클릭→보완 완료(t2) | t2 검증 | v14 대비 t1 |
| --- | ---: | --- | ---: | ---: | --- | --- |
| V1 `DRAFT_PREFETCH=false` | 1.1초 | 없음 | **34.0초** | 111.2초 | blocked, 이슈 9 | 43.1→34.0 |
| V2 미리 생성 on | 12.3초 | prefetch_running, prd, 호출 2 | **21.1초** | 107.7초 | blocked, 이슈 12 | 29.4→21.1 |
| V3 미리 생성 on | 42.4초 | prefetch_running, implementation, 호출 7 | **13.9초** | 80.1초 | ready, 이슈 7 | 10.6→13.9 |

- 세 경우 모두 넘겨받기와 초안 먼저 표시가 동작했다(응답 id = 미리 생성 id, t1~t2 같은 proposal id, t1에 running).
- usage 기록 순서는 완료 순서다(V1: readiness, policy_extract, prd, policy_check, …). 호출 수는 13회로 v14와 같다.
- V3가 v14 S3'(10.6초)보다 느린 것은 넘겨받을 때 진행 중이던 implementation 호출 길이 차이로 본다(1회 관측, 추정).
- V2는 목표 20초를 1.1초 넘었다. 1회 관측이라 분산은 확인하지 않았다.
- 비용: 07:25 UTC 뒤 생성된 job usage 기준 호출 42회, 입력 1,157,411, 출력 62,436 토큰, 약 US$0.15. 1차를 합치면 약 US$0.35.
- 종료: `docker compose down`(볼륨 유지), 임시 `PRJ/.env` 삭제.
