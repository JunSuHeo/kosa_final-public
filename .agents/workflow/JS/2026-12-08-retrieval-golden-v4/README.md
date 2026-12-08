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
- 교차 판정: Orca `codex` 워커 4개(GPT-6.2 Sol, high, 읽기 전용, `orca agent launch`).
  - `worker-start`는 터미널이 끊긴 뒤 `no_active_sender_terminal`로 거부됐다.
  - 결과: correct 235 / fix 190 / out_of_scope 96 / ambiguous 10 / premise_error 9.
- 최종 판정: Claude Sonnet 에이전트 27개(저장소별)가 correct가 아닌 305개를 판정했다. keep 36 / fix 163 / exclude 106 → 검수본 434개.
- 사전 등록 커밋(`e9bb16a`) 뒤 유료 호출과 측정을 했다. 결과: [PRJ/docs/retrieval-golden-v4-results-2026-12-08.md](../../../../PRJ/docs/retrieval-golden-v4-results-2026-12-08.md).
  - 주 비교 `rerank_fill − llm_alone`: +0.079, 저장소 묶음 95% 구간 [+0.049, +0.111]로 성립했다.

## 판단 요약

- 작성자 대부분이 "읽기만 하는 파일"을 5개 이상 구간을 채우려고 넣었다고 보고했다. 교차 판정의 `extra`로 거른다.
- 유형별 분할 때문에 파일 중복이 많이 생겼다. 다음에는 작성자에게 같은 저장소의 다른 유형 결과를 보여 주거나 저장소 단위로 순차 작성한다.

## 검증

| 영역 | 명령 | 결과 | 구분 |
| --- | --- | --- | --- |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 100 passed | 실제 실행 |
| 골든 | `validate.py golden_v4.json` | OK 540 | 실제 실행 |
| PRJ/backend | `llm_file_pick.py pick --manifest ... --confirm-live` | 540회(검수본 434 + 제외분 106), 실패 0 | 실제 유료 호출(`gpt-6-luna`, low) |
| PRJ/backend | `content_rerank.py rerank --confirm-live` | 540회, 실패 0 | 실제 유료 호출 |
| PRJ/backend | `evaluate.py --strategies llm_vote_w2[,rerank_fill]` | 434·540개, 케이스 오류 0. 두 실행의 `llm_vote_w2` 묶음이 434개 일치 | 실제 실행. 격리 pgvector `studio-golden-v4` 127.0.0.1:54401(tmpfs) |
| PRJ/backend | `llm_file_pick.py score` + `cluster_bootstrap` | 결과 문서 수치 | 실제 실행 |

- 키는 서비스 `PRJ/.env`의 `OPENAI_API_KEY` 한 줄만 명령 환경으로 넘겼다. 출력하거나 기록하지 않았다.
- 서비스 DB와 서비스는 건드리지 않았다.

## 인계

- 결과 파일(결과 JSON, 호출 기록, 판정 파일)은 scratch `/private/tmp/claude-501/s/384156493456/scratchpad/gv4/`에만 있다. 보존되지 않을 수 있다.
- 남은 일:
  - JS 표본 검수: [js-sample.md](js-sample.md)에 30개를 표시하면 오류율을 결과 문서에 더한다.
  - 30개 저장소 합산 부록: v3 저장 결과가 없어 못 했다. 하려면 v3 재측정 유료 승인이 필요하다.
