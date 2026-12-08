# 파일 내용 재정렬 측정

- 날짜: 2026-12-08 (Asia/Seoul)
- 상태: 진행 중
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
