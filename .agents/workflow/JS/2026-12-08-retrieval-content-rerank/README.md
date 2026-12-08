# 파일 내용 재정렬 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 완료(측정·기록). 제품 반영 없음(반영 조건은 충족, 결정은 JS). 브랜치 `feat/retrieval-content-rerank` 로컬 커밋까지, push·PR 없음
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 평가 스크립트 추가·유료 측정·기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음
- 요청·목표: JS 요청 "파일 내용 보고 재정렬하는 것도 측정해줘". 현재 기본값(`llm_vote_w2`) 융합 상위 30개 후보를 경로 + 파일 골격으로 `gpt-6-luna`에 보여 주고 listwise로 다시 순위를 매기게 해, 같은 근거 예산에서 recall·precision이 오르는지 잰다.
- 완료 조건: 사전 등록 커밋 → 재정렬 호출·저장 → 격리 DB에서 제품 경로로 측정 → 고르기용/확인용 판정, 내용 효과·실행 간 변동 진단 → 결과 문서·기록, `uv run pytest ../scripts/tests -q` 통과, 격리 DB 내림
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`(평가 전용), `PRJ/scripts/tests/`, `PRJ/docs/`, `PRJ/rules/backend.md`, 이 기록. 제품 코드(`PRJ/backend/app`)는 바꾸지 않는다.
- 비용: 유료 호출(OpenAI `gpt-6-luna`). 2026-12-07 JS의 지표 평가 유료 호출 승인(상한 없음)과 이번 명시 요청. 예상 948회. 공개 저장소 파일 골격이 OpenAI로 전송된다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md, PRJ/rules/backend.md, .agents/workflow/README.md
- 직전 기록 [놓친 정답 원인 확정과 융합 규칙 조정](../2026-12-08-retrieval-miss-fusion/README.md), [결과 문서](../../../../PRJ/docs/retrieval-miss-fusion-results-2026-12-08.md), 조사 보고서 `research/코드 근거 검색 추가 개선/repo_localization.md`·`query_rerank.md`(SweRank·SWE-Fixer 골격·CodeMonkeys 계열 재정렬 근거)
- 소스: `PRJ/backend/app/repositories.py`(`fuse`, `hybrid_evidence`, `take_evidence`), `PRJ/scripts/knowledge_retrieval/evaluate.py`, `llm_file_pick.py`, `tune_report.py`

## 계획

1. `content_rerank.py`(후보·골격·호출·저장·내보내기·비교)와 `evaluate.py` `RERANK` 전략 → 순수 테스트
2. 재정렬 상한 무료 계산, 저장 순서 그대로의 재정렬로 제품 경로 재현 확인 → 사전 등록 커밋
3. 유료 호출(내용 476, 경로만 확인용 236, 반복 확인용 236) → 사용량 기록
4. 격리 pgvector로 `evaluate.py` 두 번(전체: 반영 후보, 확인용: 진단) → `tune_report.py --prefix rerank_`, `content_rerank.py compare`
5. 결과 문서·기록, 격리 DB 내림

## 판단·진행 요약

- 후보는 저장된 `llm_vote_w2` 결과의 마지막 융합 입력을 제품 `fuse`로 다시 합쳐 만들고(무료), 평가 때 실제 융합에서 다시 계산한 후보와 같은지 케이스마다 확인한다. 저장 순서를 그대로 돌려주는 재정렬로 476개 모두 불일치 0, 묶음이 기본값과 같음을 호출 전에 확인했다.
- 경로만 재정렬과 반복 호출은 비용을 줄이려고 확인용 236개에만 했다(사전 등록). N = 40은 상한만 계산했다.
- 키는 `llm_file_pick.py`처럼 `OPENAI_API_KEY` 환경변수로 넘겼다. 값은 서비스 `PRJ/.env`에서 그 한 줄만 읽어 명령 환경에 넣었고 출력·기록하지 않았다.
- 호출은 재시도 없이 948회 모두 성공했다. 반복 호출은 같은 프롬프트라 공급자 캐시가 입력 대부분을 처리했다.
- 대안·남은 질문: 제품 반영 시 지연(+약 5초), 결과 캐시, 외부 전송 범위 확인 문구가 필요하다. 다른 골격 규칙·N·더 싼 모델, 파일 선택과 재정렬을 한 호출로 합치는 방안은 재지 않았다.

## 결과

- 재정렬 상한(후보 30개 안 정답 비율): 확인용 MES 0.976(현재 0.947), N = 40은 0.985.
- 선택: `rerank_fill`(고르기용 MES 0.9707, 기본값 0.9352). 확인용 MES recall 0.947 → **0.971, +2.5%p (+1.2%p ~ +4.0%p)** → **반영 조건 충족**. mes-backend +4.2%p, mes-fe +0.7%p, realworld +2.5%p, mall-tiny +2.9%p(구간 모두 0 아래 아님). precision 0.180 → 0.185(+0.5%p, +0.1%p ~ +0.9%p).
- `rerank_vote_w2`·`rerank_vote_w4`: 확인용 MES 0.955·0.959.
- 내용 효과: 경로만 재정렬은 기본값 −0.8%p(−2.2%p ~ +0.6%p), 내용 − 경로만 +3.2%p(+1.5%p ~ +5.2%p).
- 실행 간 변동: 1회차 − 2회차 −0.04%p(−0.9%p ~ +0.8%p), recall이 달라진 MES 케이스 4/196, 묶음 코드 파일 Jaccard 0.84.
- 호출 948회(내용 476, 경로만 236, 반복 236), 실패 0, 입력 4,658,034·출력 703,888(추론 226,076) 토큰, 금액 미확인. 내용 재정렬 지연 평균 4.78초(중앙값 4.78, 90번째 5.61).
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-content-rerank-results-2026-12-08.md), [사전 등록](../../../../PRJ/docs/retrieval-content-rerank-preregistration.md), [정제한 수치](logs/content-rerank-report-2026-12-08.json)(코드 원문 없음)

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/content_rerank.py`(새 파일): 상한 계산, 후보·골격, 재정렬 호출·저장, 내보내기, 사용량, 짝 비교
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `rerank`·`RERANK` 전략 5개
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 새 테스트 4개(골격, 후보·파싱·전체 순서, 호출 기록 재사용·실패·내보내기, 제품 경로 전략)
- `PRJ/docs/retrieval-content-rerank-preregistration.md`, `retrieval-content-rerank-results-2026-12-08.md`(새 파일)
- `PRJ/rules/backend.md`: 평가 스크립트 안내 한 줄
- 이 기록, `logs/`, `.agents/workflow/JS/README.md` 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run pytest ../scripts/tests -q` | 통과(98 passed) | 순수 단위 테스트(mock, DB·모델 호출 없음) |
| PRJ/backend | `content_rerank.py ceiling` | 상한 표 | 실제 실행, 저장 결과로 계산, 유료 호출 0 |
| PRJ/backend | 저장 순서 그대로의 재정렬로 `evaluate.py --strategies llm_vote_w2,rerank_fill` | 종료 코드 0, 오류 0, 476개 묶음 일치, `llm_vote_w2`도 이전 실행과 476개 일치 | 실제 실행. 격리 pgvector `studio-content-rerank` 127.0.0.1:54398(tmpfs), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma` |
| PRJ/backend | `content_rerank.py rerank --confirm-live`(내용 전체, 경로만 확인용, 반복 확인용) | 종료 코드 0, 948회, 실패 0, 약 7.6분 | 실제 유료 호출(OpenAI `gpt-6-luna`, low). 시험 2회는 전체 실행에서 재사용 |
| PRJ/backend | `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_vote_w2,rerank_vote_w4`(476) | 종료 코드 0, 케이스 오류 0 | 실제 실행, 저장 재정렬 사용(추가 호출 0) |
| PRJ/backend | 확인용 골든(236)으로 `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_path_fill,rerank_fill_repeat` | 종료 코드 0, 오류 0. `rerank_fill`·`llm_vote_w2` 묶음이 전체 실행과 236개 일치 | 실제 실행 |
| PRJ/backend | `tune_report.py --prefix rerank_ --default llm_vote_w2` | `rerank_fill` 선택, `adopt: true` | 실제 실행 |
| PRJ/backend | `content_rerank.py compare` 3회 | 위 진단 수치 | 실제 실행 |
| PRJ/scripts/knowledge_retrieval | `docker compose -p studio-content-rerank down -v` | 컨테이너·네트워크 제거 확인 | 서비스 컨테이너(`planning-studio-*`)·서비스 DB는 건드리지 않음 |
| PRJ | 백엔드 전체 테스트(`--profile test`) | 미실행 | 제품 코드 변경 없음 |

## 결과·인계

- 완료 내용: 사전 등록 → 유료 재정렬 948회 → 제품 경로 측정 → 판정·진단. 반영 조건 충족, 제품 변경 없음.
- 큰 결과 파일(gitignore, `.research/retrieval-gv3/`): 호출 기록 `out/rr-content/`·`out/rr-path/`·`out/rr-repeat/`(케이스별 JSON, 응답 원문 포함), 내보낸 순위 `out/rr-reranks.json`, 평가 결과 `out/rr-main/`·`out/rr-check/`, 보고 `out/rr-report.json`, 로그 `out/rr-*.log`, 확인용 골든 `golden_v3_reviewed_check.json`, 호출 전 확인 `out/rr-identity*`
- 남은 작업: 제품 반영 여부 결정(JS). 반영한다면 `planning_context`에 재정렬 호출·캐시·실패 대체·전송 확인 범위를 설계하고 지연을 실제 미리보기에서 다시 잰다. 비용 금액 확인. 다른 골격·N·모델 비교는 미실행.
