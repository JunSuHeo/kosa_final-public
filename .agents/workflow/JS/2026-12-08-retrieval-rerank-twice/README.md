# 재정렬 2회 합치기 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 완료(측정·기록). 반영 조건 미충족, 제품 변경 없음. 브랜치 `feat/retrieval-rerank-twice` 로컬 커밋까지, push·PR 없음
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 평가 전략 추가·사전 등록·유료 측정·기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행 [파일 내용 재정렬 측정](../2026-12-08-retrieval-content-rerank/README.md), [재정렬 후보 40개 측정](../2026-12-08-retrieval-rerank-top40/README.md)
- 요청·목표: JS 요청 "30개로 두 번 호출해서 합치는 것도 측정해줘". 현재 제품 기본값(후보 30개 재정렬 1회, `rerank_fill`, 확인용 MES recall 0.9712, precision 0.1851)과 비교해 같은 후보로 재정렬을 2회 받아 합치면 근거 묶음 recall·precision이 오르는지 잰다.
- 완료 조건: 사전 등록 커밋 → 고르기용 240회 호출·저장(확인용은 저장 반복 응답 재사용) → 격리 DB에서 제품 경로로 측정 → 고르기·확인용 짝 비교·반영 조건 판정 → 결과 문서·기록, `uv run pytest ../scripts/tests -q` 통과, 격리 DB 내림
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`(평가 전용), `PRJ/scripts/tests/`, `PRJ/docs/`, `PRJ/rules/backend.md`, 이 기록. 제품 코드(`PRJ/backend/app`)는 바꾸지 않는다.
- 비용: 유료 호출(OpenAI `gpt-6-luna`) 예상 240회. JS 명시 요청과 2026-12-07 지표 평가 유료 호출 승인(상한 없음). 공개 저장소 파일 골격이 OpenAI로 전송된다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/backend.md, 선행 기록 2개
- PRJ/docs/retrieval-content-rerank-{results-2026-12-08,misses-2026-12-08}.md, retrieval-rerank-top40-{preregistration,results-2026-12-08}.md
- 소스: `PRJ/backend/app/repositories.py`(`planning_rerank`·`full_ranking`·`RRF_K`), `PRJ/scripts/knowledge_retrieval/content_rerank.py`·`evaluate.py`·`tune_report.py`

## 계획

1. `evaluate.py` `merge_rankings`·`rerank_twice_{rrf,mean,union}`, `content_rerank.py` `--split pick`·`export --second`, 테스트 → `pytest ../scripts/tests`
2. 확인용 반복 응답 재사용 조건 확인, 고르기용 dry-run → 사전 등록 커밋
3. `content_rerank.py rerank --split pick --confirm-live` 240회
4. 격리 pgvector로 `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_twice_*` → `tune_report.py --prefix rerank_twice_ --default rerank_fill`, `content_rerank.py compare`
5. 결과 문서·기록, 격리 DB 내림

## 판단·진행 요약

- 두 번째 응답: 확인용 236개는 이전 반복 호출(`out/rr-repeat/`)을 재사용했다. 후보·프롬프트 길이·모델·추론 강도·모드 236/236 일치를 호출 전에 확인했다. 고르기용 240개는 새로 호출했고 후보가 첫 응답과 240/240 같음을 호출 전후로 확인했다.
- 합치기는 제품 코드를 바꾸지 않고 평가 쪽에서 한다. `product_rerank`에 `second`·`rule` 인자를 더해 제품 `planning_rerank`의 첫 순서를 받은 뒤 두 번째 저장 순서와 `merge_rankings`(rrf·mean·union)로 합친다. 두 번째 응답의 후보나 프롬프트 길이가 다르면 오류로 기록한다.
- 키는 이전처럼 서비스 `PRJ/.env`의 `OPENAI_API_KEY` 한 줄만 읽어 명령 환경에 넣었고 출력·기록하지 않았다.
- 평가 실행은 한 번에 끝났다(네 인덱스 `ready`, 케이스 오류 0, 재실행 없음).
- 대안·남은 질문: 3회 이상 투표, 서로 다른 후보 순서(셔플)로 두 번 받기, 확인용 두 번째 응답을 새로 받아 다시 재는 것은 하지 않았다.

## 결과

- 선택: `rerank_twice_mean`(고르기용 MES 0.9707, `rrf`와 동률·이름 순서, `rerank_fill`도 0.9707). 고르기용 정답 되살림·잃음 0.
- 확인용 MES recall 0.9712 → 0.9755, **+0.43%p (0.0 ~ +1.11%p) → 반영 조건 미충족**(아래 끝 ≤ 0). 구간 전체가 0 아래인 대상 없음(mes-fe +0.52%p, mes-backend +0.34%p, realworld 0.0, mall-tiny +2.11%p, 모두 아래 끝 0.0).
- 확인용 이득은 놓친 정답 분석의 탐색 추정과 같은 자료에서 나왔고 실행 간 변동(−0.04%p, −0.9 ~ +0.8) 범위 안이다. 476개 전체 MES +0.21%p(0.0 ~ +0.54).
- precision 확인용 MES 0.1851 → 0.1857(+0.07%p, −0.07 ~ +0.22). 묶음 파일 수 15.08 → 15.10.
- 새 호출 240회, 실패 0, 입력 1,498,210·출력 175,752(추론 55,110) 토큰, 금액 미확인. 요청당 입력 6,286 → 12,572토큰. 지연(476개) 1회 평균 4.78초 → 2회 병렬 5.14초(90번째 6.07, 최대 9.31) / 순차 9.67초(90번째 11.24, 최대 17.30, 15초 초과 1).
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-rerank-twice-results-2026-12-08.md), [사전 등록](../../../../PRJ/docs/retrieval-rerank-twice-preregistration.md), [정제한 수치](logs/rerank-twice-report-2026-12-08.json)(수치만, 코드 원문 없음)

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `merge_rankings`·`TWICE_UNION_K`, `product_rerank(..., second, rule)`, `rerank_twice_{rrf,mean,union}`
- `PRJ/scripts/knowledge_retrieval/content_rerank.py`: `rerank --split pick`, `export --second DIR...`(여러 디렉토리)
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 합치기 규칙 단위 테스트, 제품 경로 합치기·한쪽 실패·두 번째 응답 불일치 오류, 여러 디렉토리 내보내기
- `PRJ/docs/retrieval-rerank-twice-preregistration.md`, `retrieval-rerank-twice-results-2026-12-08.md`(새 파일)
- `PRJ/rules/backend.md`: 평가 스크립트 안내 한 줄
- 이 기록, `logs/`, `.agents/workflow/JS/README.md` 링크
- 제품 코드(`PRJ/backend/app`) 변경 없음

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 통과(99 passed) | 순수 단위 테스트(mock, DB·모델 호출 없음) |
| PRJ/backend | scratch 스크립트로 `rr-repeat`·`rr-content` 대조, `content_rerank.py rerank --split pick --dry-run` | 재사용 조건 236/236 일치, 고르기용 240개 후보 일치, 프롬프트 평균 24,825자·최대 36,714자 | 실제 실행, 유료 호출 0 |
| PRJ/backend | `content_rerank.py rerank --split pick --confirm-live` | 종료 0, 240회, 실패 0, 약 2.6분 | 실제 유료 호출(OpenAI `gpt-6-luna`, low). 기록 `.research/retrieval-gv3/out/rr2-pick/` |
| PRJ/backend | `content_rerank.py export --content rr-content --second rr-repeat rr2-pick` | content 476, second 476 | 실제 실행 |
| PRJ/backend | `evaluate.py --golden golden_v3_reviewed.json --strategies llm_vote_w2,rerank_fill,rerank_twice_rrf,rerank_twice_mean,rerank_twice_union` | 종료 0, 약 5분, 케이스 오류 0, 네 인덱스 `ready`. `rerank_fill`·`llm_vote_w2` 묶음이 직전 측정과 476/476 일치 | 실제 실행. 격리 pgvector `studio-rerank-twice` 127.0.0.1:54403(tmpfs), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma`, 저장 응답 |
| PRJ/backend | `tune_report.report(prefix rerank_twice_, default rerank_fill)`·`content_rerank.compare`·사용량·지연 집계(scratch 스크립트) | `rerank_twice_mean` 선택, `adopt: false`, 위 수치 | 실제 실행 |
| PRJ/scripts/knowledge_retrieval | `docker compose -p studio-rerank-twice down -v` | 컨테이너·네트워크 제거 확인 | 서비스 DB·`planning-studio-*`·다른 평가 컨테이너는 건드리지 않음, 재시작 없음 |
| PRJ | `tests/test_source_knowledge.py` 격리 실행 | 미실행 | 제품 파일 변경 없음 |

## 결과·인계

- 완료 내용: 사전 등록 → 유료 재정렬 240회 → 제품 경로 측정 → 판정. 반영 조건 미충족, 제품 변경 없음.
- 큰 결과 파일(gitignore, `.research/retrieval-gv3/out/`): 호출 기록 `rr2-pick/`(케이스별 JSON, 응답 원문 포함), 내보낸 순위 `rr2-reranks.json`, 평가 결과 `rr2-main/`, 보고 `rr2-report.json`, 로그 `rr2-*.log`
- 남은 작업: 반영 여부 결정(JS, 측정상 근거 부족). 비용 금액 확인. push·PR은 요청 시. 이번 측정과 후보 40개 측정 모두 확인용 이득이 +0.4%p 근처이고 실행 간 변동 안이라, 재정렬 단계의 추가 유료 변경보다 정답 필수/참고 등급 점검이나 후보 밖 정답(검색기 단계)을 먼저 보는 편이 낫다.
