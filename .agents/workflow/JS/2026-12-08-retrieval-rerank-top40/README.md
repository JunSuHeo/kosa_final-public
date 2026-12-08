# 재정렬 후보 40개 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 완료(측정·기록). 반영 조건 미충족, 제품 기본값(30) 유지. 브랜치 `feat/retrieval-rerank-top40` 로컬 커밋까지, push·PR 없음
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 평가 전략 추가·사전 등록·유료 측정·기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행 [파일 내용 재정렬 측정](../2026-12-08-retrieval-content-rerank/README.md)
- 요청·목표: JS 요청 "재정렬 후보 40개로 늘린 것도 측정해줘". 현재 제품 기본값(내용 재정렬 후보 30개, `rerank_fill`, 확인용 MES recall 0.9712, precision 0.1851)과 비교해 후보 40개가 근거 묶음 recall·precision을 올리는지 잰다.
- 완료 조건: 사전 등록 커밋 → 476회 호출·저장 → 격리 DB에서 제품 경로로 측정 → 확인용 짝 비교·반영 조건 판정 → 결과 문서·기록, `uv run pytest ../scripts/tests -q` 통과, 제품 코드 한 줄 변경에 대한 `tests/test_source_knowledge.py` 격리 실행, 격리 DB 내림
- 변경 범위: `PRJ/backend/app/repositories.py`(동작 변경 없음, 후보 수 상수를 명시적으로 넘김), `PRJ/scripts/knowledge_retrieval/`, `PRJ/scripts/tests/`, `PRJ/docs/`, `PRJ/rules/backend.md`, 이 기록
- 비용: 유료 호출(OpenAI `gpt-6-luna`) 476회. JS 명시 요청과 2026-12-07 지표 평가 유료 호출 승인(상한 없음). 공개 저장소 파일 골격이 OpenAI로 전송된다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/backend.md, [선행 기록](../2026-12-08-retrieval-content-rerank/README.md)
- PRJ/docs/retrieval-content-rerank-{preregistration,results-2026-12-08,misses-2026-12-08}.md
- 소스: `PRJ/backend/app/repositories.py`(`rerank_candidates`·`skeleton`·`rerank_prompt`·`planning_rerank`·`hybrid_evidence`), `PRJ/scripts/knowledge_retrieval/content_rerank.py`·`evaluate.py`·`tune_report.py`

## 계획

1. 제품 `hybrid_evidence`가 `RERANK_CANDIDATES`를 명시적으로 넘기게 하고, `evaluate.py` `rerank_fill40`(호출 동안만 40), `content_rerank.py export --content40`, 테스트 → `pytest ../scripts/tests`
2. 후보 40개 dry-run(프롬프트 크기, 30개 후보와 앞부분 일치 확인) → 사전 등록 커밋
3. `content_rerank.py rerank --n 40 --confirm-live` 476회
4. 격리 pgvector로 `evaluate.py --strategies llm_vote_w2,rerank_fill,rerank_fill40` → `tune_report.py --prefix rerank_fill4 --default rerank_fill`, `content_rerank.py compare`
5. 결과 문서·기록, 격리 DB 내림

## 판단·진행 요약

- 제품 `rerank_candidates`는 이미 후보 수 인자(`n`, 기본 `RERANK_CANDIDATES` = 30)가 있다. 기본 인자는 정의 시점에 묶이므로 `hybrid_evidence`가 모듈 상수를 명시적으로 넘기게 해 평가가 호출 동안만 값을 바꿀 수 있게 했다. 제품 동작은 같다(기존 `LLM_PICK_WEIGHT` 바꿔 끼우기와 같은 방식).
- 호출 전 확인: 40개 후보 앞부분이 저장된 30개 후보와 476/476 일치, 평균 후보 38.7개(40개인 케이스 394개).
- 키는 이전처럼 서비스 `PRJ/.env`의 `OPENAI_API_KEY` 한 줄만 읽어 명령 환경에 넣었고 출력·기록하지 않았다.
- 첫 평가 실행은 mes-backend 인덱스의 임베딩 단계 실패로 199개가 `keyword` 대체(오류)였다. 결과를 버리고 격리 DB를 다시 만들어 전체를 다시 돌렸다(오류 0, 추가 유료 호출 0).
- 대안·남은 질문: 대상별 후보 수(예: Java 백엔드만 40), 30개 2회 호출 RRF와의 비교는 재지 않았다.

## 결과

- 확인용 MES recall 0.9712 → 0.9754, **+0.42%p (−0.74%p ~ +1.65%p) → 반영 조건 미충족**(아래 끝 ≤ 0). 구간 전체가 0 아래인 대상은 없음(mes-fe −0.52%p, −1.55 ~ 0.0; mes-backend +1.33%p, −0.72 ~ +3.52; realworld 0.0; mall-tiny +2.11%p, 0.0 ~ +5.26).
- 차이는 30개 응답 실행 간 변동(−0.04%p, −0.9 ~ +0.8) 범위 안이라 후보 수 효과와 구분되지 않는다.
- 고르기용 MES(참고) 0.9707 → 0.9776. 476개 전체 recall 0.9715 → 0.9781, MES 합산 +0.56%p(−0.28 ~ +1.47), mes-backend +1.58%p(+0.23 ~ +3.17).
- precision 확인용 MES 0.1851 → 0.1858(+0.07%p, −0.21 ~ +0.39). 묶음 파일 수 15.08 → 15.17.
- 호출 476회, 실패 0, 입력 3,857,905·출력 417,884(추론 111,788) 토큰, 금액 미확인. 1회 입력 평균 6,286 → 8,105토큰(+29%). 지연 평균 4.78 → 5.29초, 90번째 5.61 → 6.39초, 최대 7.99 → 8.94초, 15초 초과 0.
- 상세: [결과 문서](../../../../PRJ/docs/retrieval-rerank-top40-results-2026-12-08.md), [사전 등록](../../../../PRJ/docs/retrieval-rerank-top40-preregistration.md), [정제한 수치](logs/rerank-top40-report-2026-12-08.json)(수치만, 코드 원문 없음)

## 변경 파일

- `PRJ/backend/app/repositories.py`: `hybrid_evidence`가 `rerank_candidates(..., RERANK_CANDIDATES)`로 상수를 명시적으로 넘김(기본값 30, 동작 동일)
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: `product_rerank(source, n)`, `rerank_fill40`
- `PRJ/scripts/knowledge_retrieval/content_rerank.py`: `export --content40`
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 후보 수가 제품 후보 선택에 전달되고 끝나면 30으로 돌아오는지, 40개 후보가 저장 후보와 다르면 오류인지 확인
- `PRJ/docs/retrieval-rerank-top40-preregistration.md`, `retrieval-rerank-top40-results-2026-12-08.md`(새 파일)
- `PRJ/rules/backend.md`: 평가 스크립트 안내 한 줄
- 이 기록, `logs/`, `.agents/workflow/JS/README.md` 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 통과(98 passed) | 순수 단위 테스트(mock, DB·모델 호출 없음) |
| PRJ/ | `docker compose -p studio-rerank-top40-test --profile test run --build --rm test uv run --frozen pytest -q tests/test_source_knowledge.py` 후 `down -v` | 27 passed, 4 skipped(opt-in) | mock, 격리 `studio_test`. 제품 한 줄 변경 확인용. 백엔드 전체 테스트는 제품 동작이 바뀌지 않아 미실행 |
| PRJ/backend | `content_rerank.py rerank --n 40 --dry-run`, scratch 후보 비교 | 프롬프트 평균 32,365자·최대 49,264자, 30개 후보와 앞부분 476/476 일치 | 실제 실행, 유료 호출 0 |
| PRJ/backend | `content_rerank.py rerank --n 40 --confirm-live` | 종료 0, 476회, 실패 0, 약 5.8분 | 실제 유료 호출(OpenAI `gpt-6-luna`, low). 기록 `.research/retrieval-gv3/out/rr40-content/` |
| PRJ/backend | `evaluate.py --golden golden_v3_reviewed.json --strategies llm_vote_w2,rerank_fill,rerank_fill40`(1차) | mes-backend 199개 오류(임베딩 단계 실패로 keyword 대체) | 실제 실행. 결과 폐기 |
| PRJ/backend | 격리 DB 재생성 후 같은 명령(2차) | 종료 0, 케이스 오류 0. `rerank_fill`·`llm_vote_w2` 묶음이 이전 제품 재측정과 476/476 일치 | 실제 실행. 격리 pgvector `studio-rerank-top40` 127.0.0.1:54402(tmpfs), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma`, 저장 응답 |
| PRJ/backend | `tune_report.py` 함수(`--prefix rerank_fill4 --default rerank_fill`)·`content_rerank.py compare`·사용량 집계(scratch 스크립트) | `adopt: false`, 위 수치 | 실제 실행 |
| PRJ/scripts/knowledge_retrieval | `docker compose -p studio-rerank-top40 down -v` | 컨테이너·네트워크 제거 | 서비스 DB·`planning-studio-*` 컨테이너는 건드리지 않음, 재시작 없음 |

## 결과·인계

- 완료 내용: 사전 등록 → 유료 재정렬 476회 → 제품 경로 측정 → 판정. 반영 조건 미충족, 제품 기본값 30 유지.
- 큰 결과 파일(gitignore, `.research/retrieval-gv3/out/`): 호출 기록 `rr40-content/`(케이스별 JSON, 응답 원문 포함), 내보낸 순위 `rr40-reranks.json`, 평가 결과 `rr40-main2/`(1차 실패 실행 `rr40-main/`), 보고 `rr40-report.json`, 로그 `rr40-*.log`
- 남은 작업: 반영 여부 결정(JS, 측정상 근거 부족). 더 볼 후보는 mes-backend만 40개, 30개 2회 호출 RRF(저장 반복 응답 추정 +0.43%p), 정답 필수/참고 등급 점검. 비용 금액 확인. push·PR은 요청 시.
