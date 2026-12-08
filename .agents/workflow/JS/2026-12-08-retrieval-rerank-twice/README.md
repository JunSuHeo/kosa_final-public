# 재정렬 2회 합치기 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 진행 중(사전 등록)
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
