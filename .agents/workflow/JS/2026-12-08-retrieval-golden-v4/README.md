# 골든셋 v4: 웹 저장소 27개로 코드 검색 비교 확장

- 담당: JS
- 날짜: 2026-12-08 (Asia/Seoul)
- 브랜치: `feat/retrieval-golden-v4` (worktree `.claude/worktrees/golden-v4`)
- 사전 등록: [PRJ/docs/retrieval-golden-v4-preregistration.md](../../../../PRJ/docs/retrieval-golden-v4-preregistration.md)

## 목표

v3 결론(Studio + LLM 투표·내용 재정렬이 파일 목록만 받은 LLM보다 정답 파일을 더 담는다)이 MES 밖 공개 웹 저장소 27개에서도 성립하는지 본다. JS 결정: 비교는 `llm_alone`·`llm_vote_w2`·`rerank_fill` 세 가지만, 저장소당 20개, 유료 호출(선택지 A) 승인.

## 완료 조건

1. 27개 저장소 제품 분석 성공, 저장소당 20개 케이스(형식 검사 통과) → 540개.
2. Codex 전수 교차 판정 + Claude 최종 판정 → `golden_v4_reviewed.json`.
3. 사전 등록 커밋 뒤 유료 호출·측정, 저장소 묶음 부트스트랩 결과 문서.

## 진행

- 대상 선정·분석: GitHub 트리로 제품 우선순위 규칙을 흉내 내 `analysis_paths`를 정했다. 격리 pgvector(`studio-golden-v4`, 54401), Graphify 0.9.124 scratch venv, Ollama `embeddinggemma`로 27개 모두 분석 성공. 교체 내역은 사전 등록 문서에 있다(formbricks·chatwoot 트리 상한 초과, firefly 민감 정보 제외로 9개 파일, memos 우선 경로 오타, PeerTube 첫 지식 단계 실패).
- 케이스 작성(Claude Haiku, JS 요청): 저장소 × 유형(feature·change·bugfix·policy)별 작성자 108명이 5개씩.
  - 근거 있는 결함을 5개 찾지 못한 bugfix 자리 26개는 다른 Haiku 작성자가 feature·change·policy로 채웠다(배분 목표에 최대한 맞춤).
  - 작성자 사이 중복(한 파일이 3개 이상 케이스 정답) 63+6개 케이스를 Haiku가 다시 썼다(`dedupe.py`가 최소 교체 집합 계산).
  - 결과: 540개, 형식 검사 OK. 유형 feature 144 / change 141 / bugfix 104 / policy 151, 정답 수 1개 111 / 2~4개 321 / 5개 이상 108, 그래프 필요 324(= 27 × 12).
- 코드 변경: `llm_file_pick.py pick --manifest`(제품 분석 manifest 목록을 LLM 후보로 사용) + 테스트(99 passed).
- 교차 판정: Orca `codex` 워커 4개(GPT-6.2 Sol, high, 읽기 전용) 진행 중.

## 판단 요약

- 작성자 대부분이 "읽기만 하는 파일"을 5개 이상 구간을 채우려고 넣었다고 보고했다. 교차 판정의 `extra`로 거른다.
- 유형별 분할 때문에 파일 중복이 많이 생겼다. 다음에는 작성자에게 같은 저장소의 다른 유형 결과를 보여 주거나 저장소 단위로 순차 작성한다.

## 남은 일

- 교차 판정 → 최종 판정 → JS 표본 30개 → 사전 등록 대상 표 채우고 커밋 → 유료 호출·측정 → 결과 문서 → 격리 DB 정리.
