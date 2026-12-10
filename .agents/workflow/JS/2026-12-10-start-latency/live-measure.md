# 업무 대화 시작 live 실측

- 2026-12-10 KST, JS. 목표: 동일 게시 업무·지식 인덱스에서 A 기준선과 B 변경의 요청부터 completed 최초 확인까지를 비교한다. 각 버전 3회, 각 회차의 첫 업무대화 job 완료 및 usage를 확인한다.
- A: `kosa_final-public-startlat-base`, `c70cb06`. B: `kosa_final-public-startlat`, `js/start-latency-2026-12-10`의 미커밋 변경. 기준선 뒤 API·worker만 새 이미지로 빌드해 재생성했고 DB·번들·인덱스 볼륨은 그대로 사용했다. 회차 사이 worker 재시작은 없었다.
- 별도 Compose `startlat-live`, API 8091, 공개 포트 없는 pgvector/pgvector:pg17 DB, worker 1개. `AUTH_MODE=mock`, `APP_ENV=local`, `AI_MODE=live`, OpenAI `gpt-6-luna`, `DRAFT_PREFETCH=false`, hybrid·LLM pick·rerank 기본 활성. `/health`에서 DB ready, live, OpenAI 모델 확인. Graphify `/opt/graphify/bin/graphify`, Ollama `host.docker.internal:11434`, `embeddinggemma`.
- 지정 dump를 공개 포트 없는 일회성 source DB에 복원하고 읽기 전용 SELECT로 게시 소스·snapshot·UI 준비·게시 행과 별도 할당을 격리 앱 DB에 준비했다. 복원은 기존 기록처럼 역할 부재 오류가 있어 전체 복원 성공은 아니다. 지정 번들에서 준비 행 `3b8643d3-0c74-41ce-bd91-76893f0759ac`를 가져왔고 `require_ready`가 해당 행을 반환했다. 다른 번들은 해당 DB 행이 없어 건너뛰었으므로 import 명령 전체 종료 코드는 1이다.
- `enable-source-knowledge` 후 기존 snapshot 분석 360개 파일을 제품 `build_graph`와 `save`로 구축했다. history는 실제 `source_history` 결과 빈 목록이다. Graphify 노드 2,670개, 임베딩 문서 832개, `git-text.v1.knowledge-v4`, `knowledge_status=ready`. 복원된 ready snapshot은 불변 트리거로 갱신이 거부되어 첫 구축 트랜잭션은 롤백됐다. 두 번째 구축에서는 **격리 DB에서만** 상태 갱신 트랜잭션 중 트리거를 잠시 비활성화하고 즉시 재활성화했다. 완료 후 트리거 활성 상태를 확인했다.
- 서비스 Compose 및 공용 DB에 접근하지 않았다. 제품 코드 수정, 승인, 초안 생성, 커밋, push 없음.

## 요청

각 문장은 두 버전에 동일하게 사용했다.

1. 생산계획등록 화면에서 품목별 생산완료예정일을 입력하고 생산계획 목록에서도 확인하고 싶습니다.
2. 작업지시 목록에서 생산 라인별 진행 상태를 확인하고 지연된 작업을 쉽게 찾아보고 싶습니다.
3. 품목 재고 현황에서 현재 수량과 안전재고를 함께 보고 부족한 품목을 확인하고 싶습니다.

프런트와 같은 UUID, idea, 빈 attachment_ids, source_id, code_snapshot_id, source_publication_id, start_mode, planning_intent를 POST했다. 응답 이후 A는 1.3초, B는 0.5초를 매 GET 응답 후 기다렸다. 실제 브라우저 클릭·렌더링은 제외한다.

## 시간표

각 값은 POST 직전 `t0`부터 경과 초. POST는 API 로그의 202, 임베딩·OpenAI·검색은 `docker logs --timestamps`, DB는 start 행 `updated_at`, t는 폴링 최초 completed 응답이다. 임베딩과 첫 OpenAI는 병렬이므로 순서를 합산할 수 없다. OpenAI 1은 선택, 2는 재정렬 응답이다. 두 번째 검색은 A에서만 기록된다.

| 회차 | t0 KST | POST 202 | embed | OpenAI 1 | 검색 1 | OpenAI 2 | 검색 2 | DB 완료 | 폴링 t |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A1 | 16:25:54.336 | 0.108 | 1.190 | 2.780 | 2.987 | 7.234 | 7.292 | 7.317 | 7.995 |
| A2 | 16:26:15.375 | 0.078 | 0.494 | 1.960 | 2.044 | 7.005 | 7.080 | 7.114 | 7.972 |
| A3 | 16:26:33.684 | 0.035 | 0.942 | 3.118 | 3.184 | 7.276 | 7.354 | 7.380 | 7.899 |
| B1 | 16:27:04.895 | 0.061 | 0.285 | 1.779 | 1.978 | 6.975 | 없음 | 7.023 | 7.290 |
| B2 | 16:27:20.438 | 0.057 | 0.367 | 2.970 | 3.020 | 7.450 | 없음 | 7.500 | 7.691 |
| B3 | 16:27:36.300 | 0.054 | 0.303 | 2.419 | 2.779 | 6.703 | 없음 | 6.740 | 7.254 |

A 평균 **7.956초**, B 평균 **7.411초**, 차이 **0.544초(약 6.8%)**. A의 재정렬 응답→두 번째 검색 로그는 0.059~0.078초였고 B에서 검색 로그가 없으며 `planning_content_rerank applied=True`는 0.003~0.010초 후 기록됐다. 이 로컬 DB에서는 검색 재계산의 차이가 작다. DB 완료→폴링 확인 평균은 A 약 0.685초, B 약 0.324초였다. 나머지 차이는 worker 대기·모델 응답 변동 등이 섞여 있어 각 원인의 독립 효과로 해석할 수 없다.

6회 모두 `retrieval=hybrid`, 재정렬 적용, 시작 completed와 첫 대화 job completed다. revision 0의 근거는 A 38/39/34개, B 38/38/37개다. 각 근거의 필수 문자열·라인 범위 발췌와 스냅샷 파일 SHA-256을 검사한 결과 불일치 0건이다. 이는 형식과 출처 일치 검사이며 근거의 업무 적합성에 대한 사람의 의미 평가는 아니다.

## 비용

첫 대화 job usage 기준 입력/출력 토큰 및 이전 실측에서 사용한 입력 $0.10/M, 출력 $0.50/M 정가 추정(캐시 할인 무시):

| 회차 | 입력 | 출력 | job 추정 USD | 누적 job USD |
| --- | ---: | ---: | ---: | ---: |
| A1 | 29,489 | 563 | 0.0032304 | 0.0032304 |
| A2 | 33,404 | 848 | 0.0037644 | 0.0069948 |
| A3 | 30,285 | 639 | 0.0033480 | 0.0103428 |
| B1 | 29,489 | 545 | 0.0032214 | 0.0135642 |
| B2 | 33,215 | 550 | 0.0035965 | 0.0171607 |
| B3 | 30,412 | 754 | 0.0034182 | 0.0205789 |

각 job 완료 후 usage를 확인했다. 선택·재정렬 12회는 `json_completion`이 usage를 버리므로 위 숫자에 포함되지 않는다. 같은 요금 가정에서 360개 파일명과 가장 긴 후보 30개의 skeleton으로 계산한 입력 UTF-8 바이트 상한은 6쌍 합계 약 336,096바이트, 출력은 호출당 최대 8,000토큰이다. 이를 각각 토큰 수 상한 근사로 적용하면 해당 12회는 약 $0.0816 이하의 보수 추정이며 job 포함 약 **$0.1022**다. 실제 청구액·캐시 쓰기 요금·미기록 usage는 확인하지 못했으므로 확정 비용이나 엄밀한 청구 상한은 아니다. 매 회차 job 비용과 위 전체 호출의 보수 추정을 함께 고려해 $0.8 중단 기준 아래에서 진행했다.

## 종료·재현·한계

`docker compose down`으로 이 프로젝트의 컨테이너와 네트워크만 제거했고 named volume은 보존했다. source DB는 tmpfs라 복원 사본은 컨테이너 종료 시 사라졌다. 측정 스크립트·override·정제되지 않은 실행 산출물은 `/private/tmp/startlat-live/`에 남아 있으며 영구 보존을 보장하지 않는다. 아래 명령은 보존된 DB·번들·인덱스를 다시 사용하는 환경 기동 예시다. 재측정에는 실제 모델 요금이 발생한다. B로 교체할 때는 BASE 경로를 `kosa_final-public-startlat/PRJ`로 바꾸고 동일 옵션으로 API·worker를 `--no-deps --build --force-recreate`한다.

```sh
BASE=/Users/jsheo/Desktop/vscode/prj/kosa_final-public-startlat-base/PRJ
STUDIO_COMPOSE_PROJECT=startlat-live docker compose -f "$BASE/compose.yaml" -f "$BASE/infra/native-ui.compose.yaml" -f /private/tmp/startlat-live/override.yaml up -d --build db api worker
python3 /private/tmp/startlat-live/measure.py A 1
STUDIO_COMPOSE_PROJECT=startlat-live docker compose -f "$BASE/compose.yaml" -f "$BASE/infra/native-ui.compose.yaml" -f /private/tmp/startlat-live/override.yaml down
```

세 쌍뿐이고 실제 모델 응답은 매번 달라 인과 효과나 일반적인 분포를 확정할 수 없다. 로컬 DB라 원격 Supabase 왕복 및 큰 snapshot 전송 지연이 없다. 프런트 JS와 렌더링은 실행하지 않았고 요청·폴링만 재현했다. 선택·재정렬 호출의 실제 token usage 및 청구액은 미확인이다.
