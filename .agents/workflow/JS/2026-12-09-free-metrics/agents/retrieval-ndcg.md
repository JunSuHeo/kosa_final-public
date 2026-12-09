# 검색 nDCG·유의성 (retrieval-ndcg)

- 날짜: 2026-12-09 (Asia/Seoul)
- 담당 팀원: JS / 작성: Claude Sonnet 하위 작업자
- 목표: 저장된 검색 평가 순위로 recall@10·nDCG@10·MRR@10과 전략 간 쌍체 유의성 검정을 낸다. 유료 호출·서비스 DB·재실행 없음.

## 만든 파일

- `PRJ/scripts/knowledge_retrieval/retrieval_significance.py` (신규): 입력 `evaluate.py` result-*.json(`--result` 여러 개), 출력 Markdown·JSON.
- `PRJ/scripts/tests/test_retrieval_significance.py` (신규): mock 입력 테스트 3개.
- `PRJ/rules/backend.md`: 스크립트 한 줄 추가. 제품 코드·의존성 파일은 바꾸지 않았다.

## 입력 (실제로 있던 저장 순위, 재실행 없음)

케이스별 `bundle`(근거 묶음 전체 순서)와 `expected_paths`가 저장돼 있어 evaluate.py·pgvector를 다시 돌리지 않았다. 모두 Git 제외·읽기 전용.

- v3(476): `/private/tmp/claude-501/s/402221024752/scratchpad/overnight/retr-v3/result-2026-12-08T152337+0000.json`(12-09 야간 재현: llm_vote_w2, rerank_fill). 기본 전략 `hybrid_tests`는 `/Users/jsheo/Desktop/vscode/prj/kosa_final-public/.research/retrieval-gv3/out/missfusion-base/result-2026-12-08T005729+0000.json`에서 가져왔다. 두 파일의 `llm_vote_w2` 묶음은 476/476 동일해 같은 조건으로 본다.
- v4(434): `.../overnight/retr-v4b/result-2026-12-08T161632+0000.json`(`rerank_fill` KeyError를 고친 재실행). v4는 `hybrid_tests`가 담긴 저장 결과를 찾지 못해 기본 전략 비교는 **하지 못했다**(찾은 v4 결과는 llm_vote_w2·rerank_fill만 있음. 재실행은 Ollama 임베딩·Graphify가 필요해 하지 않았다).
- 산출물: `/Users/jsheo/Desktop/vscode/prj/kosa-free-metrics/PRJ/.research/free-metrics/significance-{v3,v4}.{md,json}`(Git 제외).

## 지표 값 (ranx 0.3.21 평균 / evaluate.py 저장 평균, 소수 4자리에서 일치)

| 셋 | n | 전략 | recall@10 | nDCG@10 | MRR@10 | recall(묶음 전체) |
| --- | --- | --- | --- | --- | --- | --- |
| v3 | 476 | hybrid_tests | 0.7238 | 0.5493 | 0.5736 | 0.7632 |
| v3 | 476 | llm_vote_w2 | 0.9170 | 0.7695 | 0.7869 | 0.9440 |
| v3 | 476 | rerank_fill | 0.9667 | 0.9186 | 0.9431 | 0.9715 |
| v4 | 434 | llm_vote_w2 | 0.9441 | 0.7864 | 0.7778 | 0.9677 |
| v4 | 434 | rerank_fill | 0.9718 | 0.9122 | 0.9230 | 0.9787 |

## 유의성 (ranx `compare`, `stat_test="fisher"`, 순열 10,000회, seed 20261209, 양측, 케이스 단위 쌍체)

ranx 0.3.21은 다중 비교 보정이 없다(코드 확인: Fisher·student는 쌍마다 p만 반환). 그래서 Bonferroni(쌍 × 지표 개수, v3 12개·v4 4개)를 스크립트에서 곱했다. p의 최소 분해능은 1/10,000이다.

- v3: llm_vote_w2 대 rerank_fill, hybrid_tests 대 두 전략 모두 4개 지표 전부 p < 0.0001(보정 후도 <0.0001). 예) llm_vote_w2→rerank_fill nDCG@10 +0.1491(rerank 우세 324, 동률 121, 열세 31), recall@10 +0.0496(우세 72, 동률 403, 열세 1).
- v4: llm_vote_w2 대 rerank_fill recall@10 +0.0278, nDCG@10 +0.1258, MRR@10 +0.1453은 p < 0.0001. 묶음 전체 recall +0.0110은 p 0.0049, Bonferroni 0.0196. 모두 보정 p ≤ 0.05.
- 전체 표(우세/동률/열세 포함)는 위 산출물 참조.

## 기존 값과의 대조

- 12-09 값 0.944/0.9715(v3), 0.9677/0.9787(v4)은 **recall@10이 아니라 묶음 전체 recall(`recall@bundle`)**이다. ranx `recall`(k 없음, `bundle` 전체)로 네 값 모두 재현됐다. 같은 전략의 recall@10은 v3 0.917/0.9667, v4 0.9441/0.9718이다.
- ranx recall@10·nDCG@10과 evaluate.py 저장 평균은 일치했다. MRR만 ranx MRR@10이 저장 mrr(상한 없음)보다 0.0004~0.0007 낮다(v3 hybrid_tests 0.5736 대 0.5749 등). 10위 밖 첫 정답을 ranx는 0으로 세기 때문이다.

## 실행한 명령과 결과

| 명령 | 결과 | 구분 |
| --- | --- | --- |
| `cd PRJ/backend && uv run --frozen --with ranx python ../scripts/knowledge_retrieval/retrieval_significance.py --result <retr-v3> --result <missfusion-base> --strategies hybrid_tests,llm_vote_w2,rerank_fill --label v3 --out-dir ../.research/free-metrics` | 위 표 | 실제 실행(저장 응답, 유료 0) |
| 같은 명령, `--result <retr-v4b> --strategies llm_vote_w2,rerank_fill --label v4` | 위 표 | 실제 실행 |
| `uv run --frozen --with ranx pytest ../scripts/tests -q` | 127 passed | 실제 실행, mock |
| `uv run --frozen pytest ../scripts/tests -q`(ranx 없음) | 126 passed, 1 skipped(ranx 테스트가 importorskip) | 실제 실행, mock |

## 한계

- v4 기본 전략(hybrid_tests) 비교 없음. 저장 순위가 없다.
- 케이스는 독립으로 보고 검정했다. 저장소·MES 묶음(군집) 효과는 반영하지 않아 p가 낙관적일 수 있다(evaluate.py의 cluster_bootstrap과 다름). 12-09 기록 지침대로 이 값은 "측정 결과가 있었다"는 기록이며 결론이 아니다.
- rerank_fill은 유료 listwise 재정렬의 저장 응답을 재생한 결과이며 호출마다 다를 수 있다. 재정렬 응답 자체의 변동은 이 검정에 없다.
- 지표는 이진 관련도다. hybrid_tests는 12-08 00:57 실행, 나머지는 12-08 15~16시 실행이다(동일 llm_vote_w2 묶음으로 일치 확인).
- ranx는 `uv run --with`로만 설치했고 pyproject·lock은 그대로다. 테스트 명령에 `--with ranx`가 없으면 ranx 테스트는 건너뛴다.
