# 검색 설정 실험과 LLM 파일 찾기 비교

- 담당: JS
- 날짜: 2026-12-07 (Asia/Seoul)
- 상태: 측정·제품 반영 완료. 커밋·PR은 JS 요청 시
- 선행 작업: [코드 검색 평가지표와 골든셋 v3](../2026-12-07-retrieval-golden-v3/README.md)

## 목표

골든셋 v3(고친 정답 476개)로 두 가지를 잰다.

1. 검색 설정값을 바꾸면 근거 묶음 recall이 오르는가(무료). 오르면 제품 기본값에 반영한다.
2. Studio 근거 묶음이 파일 목록만 받은 상용 LLM보다 정답 파일을 더 많이 담는가(유료).

## 완료 조건

- 측정 전에 사전 등록 문서를 쓴다.
- 설정 실험은 고르기용·확인용으로 나눠 고르고 확인한다. 반영 조건을 맞출 때만 제품을 바꾼다.
- LLM 비교는 같은 파일 수 예산으로 비교하고 호출 수·토큰을 기록한다.
- 스크립트 테스트와 백엔드 전체 테스트를 격리 DB로 통과한다.

## 결정과 근거

- JS 요청 "둘 다 해줘"(2026-12-07). 유료 호출은 2026-12-07 지표 평가 승인(상한 없음) 범위다.
- 설정 후보는 키워드 투표 비중(1, 0.5, 0), 그래프 비중(0.5, 1), 융합 깊이(20, 40)의 12개 조합. 380개 결과에서 키워드 투표가 MES에서 손해를 줬다는 관찰이 출발점이다.
- 과적합을 막으려고 케이스 id 해시로 반을 나눠 고르기용에서 고르고 확인용에서 판정했다.
- LLM은 서비스와 같은 `gpt-6-luna`다. 파일 내용은 주지 않았다. 예산 K는 케이스마다 Studio 근거 묶음의 코드 파일 수다.
- 제품 반영은 `hybrid` 경로에만 했다. 테스트가 `keyword_graph` 대체 경로의 순서가 바뀌는 것을 잡았고, 그 경로는 재지 않았으므로 이전 값(1)을 유지했다.

## 결과

- 설정 실험: `tune_kw0.5_gw0.5_d20` 선택. 확인용 MES 196개에서 +4.9%p(+1.9%p ~ +7.9%p). 반영 조건 충족 → `KEYWORD_WEIGHT = 0.5`. 476개 MES 근거 묶음 recall 0.724 → 0.754(고르기용 포함).
- LLM 비교: MES Studio 0.724 vs LLM 0.862, 차이 -13.8%p(-17.7%p ~ -9.9%p). Studio가 낮다. realworld만 차이 없음.
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-tuning-llm-compare-results-2026-12-07.md)

## 추가: LLM 투표 시뮬레이션 (2026-12-07 밤)

- JS 요청: 추천 1(LLM 파일 선택을 검색 투표로 더하기)을 시뮬레이션. 사전 등록 3절을 측정 전에 추가했다.
- 결과: `llm_vote_w2` 선택. 확인용 MES에서 현재 기본값보다 +15.5%p(+11.4%p ~ +19.8%p), LLM 혼자보다 +6.3%p(+3.6%p ~ +9.3%p). 새 호출 0.
- 변경: `evaluate.py` `LLM_VOTE` 전략, `tune_report.py` `--prefix`·`--default`, `llm_file_pick.py score --strategy`. 제품 코드는 바꾸지 않았다(JS 결정 대기). 브랜치 `feat/retrieval-llm-vote`.
- [보고 로그](logs/llm-vote-report-2026-12-07.json)

## 제품 반영: LLM 투표 (2026-12-08)

- JS 결정: `gpt-6-luna` 투표를 제품에 넣는다. 기능 카드·로컬 LLM·임베딩 교체는 효과가 없었다([기능 카드 기록](../2026-12-07-retrieval-feature-cards/README.md), [임베딩 기록](../2026-12-07-retrieval-embedding-models/README.md)).
- 구현(dev-opus): `repositories.planning_picks`가 미리보기에서 잠금 밖에서 한 번 부르고, 서버 메모리 캐시(스냅샷·요청 해시·공급자·모델, 256개)로 생성이 같은 선택을 다시 쓴다. 생성(generate)은 캐시만 읽고 없으면 선택 없이 계산해 기존 409 흐름으로 다시 확인받는다. live·`SOURCE_LLM_PICK`·벡터 후보가 있을 때만, 실패하면 선택 없이 진행(예외 종류만 로그). `source_context` 계약은 바꾸지 않았다.
- 동의: 요청과 분석 파일 경로 목록(코드 내용 제외)이 코드 전송 확인 전에 AI 공급자로 간다. 명세(`docs/spec/README.md`)와 확인 화면 문구(`frontend/src/Sources.tsx`)에 적었다.
- 재측정: 제품과 같은 파일 목록으로 확인용 MES 0.947(현재 기본값 +18.4%p, LLM 혼자 +7.4%p).
- 한계: 캐시는 API 프로세스 하나를 전제한다(현재 Dockerfile은 단일 uvicorn). 미리보기 1건마다 호출 1회(약 5~7천 토큰, 20초 제한).

## 변경 파일

- `PRJ/backend/app/repositories.py`: `KEYWORD_WEIGHT = 0.5`(벡터 후보가 있을 때만)
- `PRJ/backend/tests/test_source_knowledge.py`: 하이브리드에서 벡터 후보가 앞서는지 확인
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `tuned`, `TUNING` 전략 12개
- `PRJ/scripts/knowledge_retrieval/tune_report.py`, `llm_file_pick.py`(새 파일)
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 설정 격자·LLM 파싱·예산 점수·중복 호출 방지 테스트
- `PRJ/docs/retrieval-tuning-llm-compare-preregistration.md`, `retrieval-tuning-llm-compare-results-2026-12-07.md`(새 파일)
- `PRJ/docs/retrieval-golden-v3-results-2026-12-07.md`: 기본값이 바뀐 사실 안내
- `PRJ/rules/backend.md`: `KEYWORD_WEIGHT`, 새 스크립트

## 검증

| 위치 | 명령 | 결과 | 종류 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 85 passed | 순수 단위 테스트(mock) |
| PRJ | `docker compose -p studio-tuning-test --profile test run --build --rm test` | 666 passed, 4 skipped | 격리 `studio_test` DB, 실행 후 `down -v` |
| PRJ/backend | `evaluate.py` 설정 격자 13개 전략 × 476개 | 종료 코드 0, 케이스 오류 0 | 실제 실행, 격리 pgvector 127.0.0.1:54391, 유료 호출 0 |
| PRJ/backend | 제품 변경 뒤 `evaluate.py` 재측정 | `hybrid_tests` = 실험의 `tune_kw0.5_gw0.5_d20`, `tune_kw1_gw0.5_d20` = 이전 `hybrid_tests`(케이스마다 일치) | 실제 실행 |
| PRJ/backend | `llm_file_pick.py pick --confirm-live` | 476회, 실패 0, 입력 2,808,669·출력 101,851 토큰, 금액 미확인 | 실제 유료 호출(OpenAI) |

- 서비스 DB·서비스 재시작 없음. 측정 DB는 작업 뒤 내렸다.

## 로그

- [설정 실험 보고](logs/tune-report-2026-12-07.json)
- [LLM 선택과 점수](logs/llm-file-pick-2026-12-07.json)

## 인계

- 남은 작업: 서비스 재시작 뒤 적용(JS가 정한다). 실제 사용에서 지연·호출 실패율 확인.
- 주의: 골든셋 작성 방식(정답 파일을 먼저 정하고 요청을 씀)이 경로만 보는 LLM에 유리할 수 있다.
