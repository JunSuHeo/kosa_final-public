# 미리 생성 실제 모델 격리 측정

- 날짜: 2026-12-10 (Asia/Seoul). 담당: JS. 실행: Codex. 사용자 확인에 따라 실행 세션 모델은 GPT-6.1 Terra / medium으로 간주했다.
- 목표: 동일한 MES 요청에서 미리 생성 완료 후 클릭(A)과 질문 없는 턴 직후 클릭(B)을 각각 1회 측정한다. 승인하지 않는다.
- 계획: 격리 환경 및 코드 확인 → A와 비용 확인 → B와 비용 확인 → 격리 환경 정리.

## 환경과 확인

- 별도 Compose `prefetch1210-live`, API 8078, native UI 5301, 포트 공개 없는 전용 앱 DB와 임시 복원 DB. worker 1개, `AUTH_MODE=mock`, `APP_ENV=local`, `DRAFT_PREFETCH=true`. `/health`: DB ready, AI live, OpenAI `gpt-6-luna`. migration `026_draft_prefetch.sql` 적용 확인.
- 사용자 지정 dump를 포트 공개 없는 임시 DB에 복원하고 읽기 전용 SELECT로 게시 소스·고정 분석·준비·게시 행 4개를 격리 앱 DB에 복사했다. 별도 할당 행과 `native-ui-bundles.tgz`의 해당 번들을 격리 볼륨에 준비했다. 복원에서 `studio_runtime` 역할 부재로 정책 생성 34건이 실패했지만 필요한 4개 행은 읽고 복사했다. 이 역할 오류가 없는 완전한 복원은 아니다.
- 실행 중 API와 worktree SHA-256 일치: `draft_prefetch.py` `567041874065a5c8e28bbc0069d7e7d927d7f4901610943a1ccdb97eb216a759`, `worker.py` `7c4c73eb23b9db0f2ea33b54dee84fda5308ae8cea73045c56ae5b55311254dd`.
- 서비스 Compose `planning-studio-supabase` 및 DB·볼륨에는 연결하지 않았다. API 호출은 격리 API에만 보냈다. 제품 코드·설정 변경, 승인, 커밋, push는 하지 않았다.

## 시간표와 결과

시각은 KST. 초안 도착은 POST 시작부터 1.3초 간격 GET에서 proposal과 `waiting_review`가 함께 처음 확인될 때까지다. 브라우저 렌더링 시간은 포함하지 않는다.

| 항목 | A: 완료 후 클릭 | B: 질문 없는 턴 직후 클릭 |
| --- | --- | --- |
| 대화 | 첫 턴 `completed`, 질문 0, source blocker 없음 | 첫 턴 `completed`, 질문 0, source blocker 없음 |
| prefetch 생성 | 14:09:45.622 | 14:12:18.646 |
| 클릭 직전 상태 | `prefetch_ready`, 13회 호출 | `prefetch_queued`, `readiness`, 0회 호출 |
| prefetch 완료 | 14:11:59.188, 생성부터 133.566초 | 클릭 전 완료되지 않음 |
| t0 POST | 14:12:06.591 | 14:12:19.136 |
| t1 초안 | 14:12:08.077 | 14:14:25.574 |
| 클릭→초안 | **1.486초** | **126.437초** |
| 이어받은 호출 / 클릭 후 추가 | 13 / 0 | 0 / 13 |
| 버려진 실행 중 호출 | 0 | 0: worker 로그에 이 prefetch의 claim이 없고 클릭 직전 queued |
| proposal issues | blocking 7, warning 6 | blocking 1, warning 8 |
| semantic_validation | blocking 1 | blocking 1 |

A의 POST 응답에 13개 usage가 있었고 완료 job의 usage 전체가 미리 생성 usage와 일치했다. 이는 이어받기의 실행 증거다. `draft_prefetch_adopted` 로그는 API 로그에 출력되지 않아 로그 자체로는 확인하지 못했다. A는 존재하지 않는 코드 근거 ID 등의 차단이 있었고 semantic 차단은 선택 날짜를 비운 뒤 저장 시도 검증에 관한 것이다. 초안 표시와 승인 가능 여부는 다르며 승인하지 않았다.

B는 질문 없는 턴 후 즉시 클릭했지만 worker가 prefetch를 집기 전이었다. 따라서 **진행 중 모델 호출의 이어받기·폐기 경로는 검증하지 못했다**. 재실행하지 않았다. B의 13회는 사용자 생성 job에서 시작한 호출이다. B의 0회 이어받기가 일치 판정 성공을 증명하지는 않는다.

A prefetch 단계별 호출 시간(초): readiness 1.816, policy_extract 2.640, policy_check 5.962, prd 7.278, features 9.124, flow 5.625, wireframes 6.420, implementation 23.270, experience 10.212, semantic_review 3.626, repair 32.590, experience 18.785, semantic_review 4.297. 합계 **131.645초**는 미리 생성이 없었다면 클릭 후 모델 호출에 걸렸을 시간의 근사치일 뿐이며 대기와 모델 결과 차이를 포함하지 않는다. A의 클릭 대기 1.486초 및 B의 126.437초와 비교할 수 있으나 서로 다른 모델 실행이다. B 실제 단계별 호출 합은 123.668초다.

## 호출과 비용

입력 US$0.10/M, 출력 US$0.50/M. 캐시 입력도 정가로 계산했다. A의 13회는 prefetch와 이어받은 job에 중복 표시되므로 한 번만 계산했다.

| 구분 | 호출 | 입력 토큰 | 출력 토큰 | 추정 비용 USD |
| --- | ---: | ---: | ---: | ---: |
| A 대화 | 1 | 28,650 | 667 | 0.0031985 |
| A prefetch | 13 | 359,425 | 22,334 | 0.0471095 |
| A 클릭 후 추가 | 0 | 0 | 0 | 0 |
| B 대화 | 1 | 28,650 | 727 | 0.0032285 |
| B 클릭 후 생성 | 13 | 366,449 | 22,788 | 0.0480389 |
| B 폐기된 prefetch 호출 | 0 | 0 | 0 | 0 |
| 합계 | 28 | 783,174 | 46,516 | **0.1015754** |

각 턴 완료 후 기록된 usage로 추정했다. A 대화 및 prefetch 완료 후 각각 누적 비용을 확인하고 B를 시작했다. B 대화 직후에는 시나리오의 즉시 클릭을 위해 별도 집계 대기 없이 진행했고 두 job 완료 후 합산했다. 청구액과는 다를 수 있으며 US$4 중단 기준과 US$5 상한 미만이다.

## A 차단 원인 확인 (JS, 측정 후)

- 유지된 격리 볼륨 `prefetch1210-live_studio-data`를 포트 없는 임시 컨테이너로 열어 읽기 전용으로 조회했다.
- A의 코드 근거 차단 6건은 구현 작업 `evidence_ids`에 `policy-1`~`policy-7` 같은 정책 ID가 들어간 것이다. A·B 모두 candidate와 job partial에 `implementation_pack.v1` 묶음이 있었다. 따라서 이어받기에서 묶음이 빠진 것이 아니라 모델 출력 차이로 판단한다. 같은 원인의 재발 여부는 1회 관측이라 확인하지 못했다.
- `draft_prefetch_adopted`가 API 로그에 없던 이유는 확인하지 않았다. API 프로세스의 app 로거 INFO 출력 설정 때문일 수 있다(추정).

## 종료와 한계

- `docker compose down`으로 격리 컨테이너·네트워크 제거. 임시 복원 DB는 tmpfs였고 컨테이너와 함께 제거됐다. 격리 named volume은 유지했다.
- 프로젝트별 1회 관측이다. 일반적인 속도·품질·성공률을 보장하지 않는다. B의 진행 중 호출 폐기, 실제 브라우저 렌더링 및 사람의 의미 품질 평가는 미검증이다.
