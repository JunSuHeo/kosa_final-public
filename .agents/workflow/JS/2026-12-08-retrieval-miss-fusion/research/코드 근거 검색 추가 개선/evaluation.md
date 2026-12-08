# 코드 근거 검색 평가: recall 너머의 지표와 다운스트림 품질 연결

> 조사일 2026-12-08. 범위 2023–2026 문헌·도구 문서. 웹 검색에는 프로젝트 고유명사를 쓰지 않았다.
> 일부 출처(2026년 arXiv 프리프린트)는 동료 심사 전이다. 숫자는 각 원문 기준이며 설정이 다르면 직접 비교할 수 없다.

## Q1. Context precision / context relevance / noise 지표(RAGAS, ARES, TruLens, deepeval)와 코드 근거 적용 가능성

### Takeaway
주요 RAG 평가 도구의 context precision·relevance 지표는 대부분 LLM judge가 청크별 관련성을 판정하는 방식이다. 우리처럼 파일 단위 gold가 이미 있으면 RAGAS의 ID 기반 지표처럼 judge 없이 "번들 내 gold 파일 비율(precision)·순위 가중 precision"을 바로 계산할 수 있다. 이 방법이 가장 싸고 재현 가능하다. LLM judge 기반 relevance는 "gold 밖이지만 실제로 유용한 파일"을 찾는 보조 지표로만 쓰는 것이 적절하다.

### Cited Findings
- RAGAS Context Precision 변형: LLM 기반 with reference(`user_input, reference, retrieved_contexts`), LLM 기반 without reference(생성 응답과 비교), NonLLMContextPrecisionWithReference(문자열 유사도, rapidfuzz), **IDBasedContextPrecision**(`retrieved_context_ids` vs `reference_context_ids`, 내용 비교 없음)이 있다. 순위형 공식은 Σ_k(Precision@k × v_k) / (top K 안의 관련 항목 수)이고, ID 기반 공식은 "reference ID에 포함된 retrieved ID 수 / 전체 retrieved ID 수"다(예: 4개 중 2개 일치 → 0.5) — [Ragas docs: Context Precision](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_precision/)
- RAGAS Context Recall도 LLM 기반(reference 답을 claim으로 분해해 지지 여부 판정), NonLLMContextRecall, **IDBasedContextRecall**(reference ID 중 검색된 비율)을 제공한다. legacy LLM API는 0.4에서 deprecate, 1.0에서 제거 예정이다 — [Ragas docs: Context Recall](https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/context_recall/)
- RAGAS의 순위형 context precision은 마지막 관련 청크보다 아래 순위의 청크는 점수에 영향을 주지 않는다. 그래서 무관한 자료가 얼마나 들어왔는지(noise 양)를 잡지 못한다는 지적이 있다 — [ragR (arXiv 2604.23515)](https://arxiv.org/pdf/2604.23515)
- RAGAS의 reference-free 지표 이름(ContextUtilization vs ContextPrecision)이 문서·이슈 사이에서 엇갈린다. 버전별로 확인이 필요하다 — [ragas GitHub issue #2626](https://github.com/vibrantlabsai/ragas/issues/2626)
- deepeval Contextual Precision은 `input, actual_output, expected_output, retrieval_context`를 받는다. 기본(llm) 모드에서는 LLM이 각 node의 관련성을 expected_output 기준으로 판정하고, 관련 node가 앞에 올수록 높은 가중 누적 precision을 낸다. "높은 recall + 낮은 precision = 맞는 청크는 있으나 순위가 나쁨"으로 해석한다 — [deepeval docs](https://deepeval.com/docs/metrics-contextual-precision)
- TruLens RAG Triad는 context relevance(각 청크가 질의와 관련 있는가), groundedness(답의 claim이 context로 지지되는가), answer relevance로 구성되며 LLM이 점수를 매긴다 — [TruLens RAG Triad](https://www.trulens.org/getting_started/core_concepts/rag_triad/)
- ARES(NAACL 2024)는 합성 데이터로 경량 judge를 fine-tune해 context relevance·faithfulness·answer relevance를 평가한다. 수백 개의 사람 라벨(PPI)로 보정하며, 저자 주장으로는 context relevance 정확도가 RAGAS보다 평균 59.3%p 높다(KILT/SuperGLUE 6개 데이터셋, 독립 재현 미확인) — [ARES arXiv 2311.09476](https://arxiv.org/html/2311.09476v2); [ACL Anthology](https://aclanthology.org/2024.naacl-long.20/)
- 블로그 추정으로 RAGAS 3종(faithfulness, answer relevancy, context precision)을 gpt-4o-mini로 돌리면 1,000건당 약 $0.30–0.40이다. LLM context precision은 검색된 청크마다 judge 호출을 1회 한다(공식 문서 수치 아님) — [검색 결과 요약 내 2차 블로그들](https://pythondatabench.com/article/rag-evaluation-python-ragas-deepeval-trulens-2026)
- 코드 영역의 noise 영향: CodeRAG-Bench에서는 대부분 설정에서 top-5 문서가 최적이었다(StarCoder2/RepoEval은 8개에서 정점). 저자들은 "순위가 낮은 문서를 더 넣으면 noise가 된다"고 하며, 많은 모델이 추가 context에 쉽게 산만해져 context의 함수를 복사하거나 대상 함수를 덮어썼다고 보고한다 — [CodeRAG-Bench arXiv 2406.14497](https://arxiv.org/html/2406.14497v1)
- SWE-bench 원 논문: Claude 2에서 BM25 context를 13K→27K→50K 토큰으로 늘리면 oracle 파일 recall은 29.58%→44.41%→51.06%로 올랐지만 해결률은 1.96%→1.87%→1.22%로 떨어졌다(검색 요약 기반 수치, 원문 표 미직접 확인) — [SWE-bench arXiv 2310.06770](https://arxiv.org/pdf/2310.06770)
- 일반 텍스트 RAG에서 "무관 문서가 오히려 정확도를 올린다"(Power of Noise, 2024)는 결과는 후속 재현 연구에서 모델 의존적이고 최신 RAG 설정에서는 유지되지 않는다는 반박을 받았다 — [The Power of Noise 2401.14887](https://arxiv.org/html/2401.14887v3); 반박: [The Powerless Noise 2607.03615](https://arxiv.org/html/2607.03615)
- Repoformer: 저장소 단위 코드 완성에서 선택적 검색으로 대부분 retriever·task에서 검색 예산의 최대 60%만 써도 full-retrieval 성능에 도달했다 — [Repoformer arXiv 2403.10059](https://arxiv.org/pdf/2403.10059)
- 오래된(stale) 저장소 context는 모델을 구식 코드로 유도한다. 단순히 주의를 낭비하는 데 그치지 않는다 — [When Retrieval Hurts Code Completion 2605.14478](https://arxiv.org/html/2605.14478)

### Inferences
- 우리 환경에서 바로 추가할 수 있는 지표(무료·결정적): ① 파일 단위 precision = |번들 파일 ∩ gold| / |번들 파일|, ② 스니펫·바이트 단위 precision(32KB 중 gold 파일 바이트 비율, "noise 바이트"), ③ 순위형 precision(AP 또는 RAGAS 공식을 RRF 순위에 적용), ④ F1 또는 Fβ, ⑤ 첫 gold 파일 순위(MRR)와 번들 크기 분포. RAGAS `IDBasedContextPrecision/Recall`이나 ranx(Q2)로 구현 가능하고 LLM 비용은 0이다.
- 파일 gold는 "필요한 최소 집합"이라 gold 밖 파일이 모두 noise는 아니다(인접 설정 파일, 호출자 등). 그래서 precision은 하한으로 보고, gold 밖 파일 표본(예: 100건 × 상위 non-gold 3개)에 LLM judge 또는 사람 판정으로 "유용/중립/오도"를 붙여 보정하는 2단계가 현실적이다.
- 코드에서는 "관련은 있지만 틀린" 파일(구버전, 유사 이름 모듈)이 무관 파일보다 해로울 수 있다(stale context 연구, CodeRAG-Bench의 복사·덮어쓰기 현상). noise 판정 라벨에 "오도 가능(distractor)" 범주를 따로 두는 것이 좋다.
- recall 0.947 상태에서 번들 상한(15파일 정도)을 채우는지 확인해야 한다. LLM vote 가중치 2가 gold가 아닌 파일을 많이 밀어 넣으면 recall은 오르고 precision은 떨어질 수 있다. 같은 recall이면 번들을 더 줄이는 편이 다운스트림에 유리할 가능성이 크다(SWE-bench context 확대 역효과, CodeRAG-Bench top-5 최적).

### Gaps
- RAGAS·ARES·TruLens·deepeval을 코드 파일 근거(한국어 질의 + 영어/중국어 식별자)에 적용해 사람 판정과 일치도를 잰 연구는 찾지 못했다.
- 공식 문서에 나온 judge 비용 수치는 찾지 못했다(블로그 추정만 있음).

## Q2. LLM 기반 검색 구성요소의 run-to-run 분산 측정: 반복 횟수와 통계

### Takeaway
LLM 파일 선택은 temperature 0에서도 결정적이지 않으므로 반복 측정이 필요하다. 문헌 권고는 "최소 2–3회 반복 + 질문(케이스) 단위 paired 비교 + 군집 표준오차"다. 반복은 정밀도 향상보다 분산 성분 식별에 가치가 크다. 476건 규모에서는 케이스 수가 반복 수보다 정밀도에 더 중요하다.

### Cited Findings
- Miller (2024) "Adding Error Bars to Evals": SE = s/√n(이진 점수는 √(p̄(1−p̄)/n)), 95% CI = 평균 ± 1.96·SE. 관련 질문 묶음이 있으면 clustered SE를 쓴다(DROP에서 1.34 vs naive 0.44, 3배 이상). 질문당 K회 재샘플링하면 조건부 분산이 σ²/K로 줄지만 K×N을 합쳐 SE를 내지 말고 질문별 평균으로 계산해야 한다. 예시에서 K=2는 분산을 1/3, K=4는 1/2 줄이고 상한은 2/3다. 분산을 줄이려고 temperature를 낮추지 말라고 권한다(기대 점수가 바뀜). 두 모델 비교는 질문별 차이의 SE를 쓰는 paired 방식으로 하며, 상관 0.5일 때 분산이 1/3 감소한다. 검정력 공식은 n = (z_{α/2}+z_β)² (ω² + σ_A²/K_A + σ_B²/K_B) / δ²이고, 예시로 δ=3%p, 검정력 80%에 약 969문항이 필요하다. n=198에서 K를 1→10으로 늘리면 MDE가 13.2%→7.5%로 줄어든다 — [arXiv 2411.00640](https://arxiv.org/html/2411.00640v1)
- 16개 모델 × 99문제 × 5회 반복 코드 평가에서 반복으로 줄일 수 있는 분산의 상한(variance ceiling)은 중앙값 1.34배(1.05–1.71)였다. 즉 CI는 최대 23%, 중앙 모델 기준 약 14% 좁아진다. 반복 실행을 합친 pooled-binomial 구간은 새 문제로 일반화할 때 약 2배 너무 좁았다. 권고는 2–3회이며 반복의 주 가치는 분산 성분 식별이다(단일 벤치마크·단일 temperature 한정) — [How Much Can Repeated Running Buy? arXiv 2606.00920](https://arxiv.org/abs/2606.00920)
- 8개 모델을 3회씩 재실행한 결과, 단일 실행 순위는 12개 slice 중 10개(83%)에서 3회 다수결 대비 최소 한 쌍의 순위가 뒤집혔다. 2회 반복만으로 단일 실행 역전의 약 83%가 사라졌다. 권고는 확률적 디코딩에서 ≥2회 반복이다 — [Do Repetitions Matter? arXiv 2509.24086](https://arxiv.org/abs/2509.24086)
- temperature 0도 결정성을 보장하지 않는다. 부동소수점·배치 크기·MoE 라우팅 때문에 실행마다 달라질 수 있다(대부분 블로그 출처) — [검색 요약: LLM non-determinism](https://www.qanswer.ai/blog/llm-non-determinism-temperature-zero); 소형 모델 반복 일관성 연구 [arXiv 2509.09705](https://arxiv.org/pdf/2509.09705)
- 반복 실행 간 집합 안정성은 Jaccard로 측정하는 경우가 많다. temperature 0 정확 반복에서 gpt-4o-mini는 실행의 약 0.24에서 다른 출력을 냈고 평균 pairwise Jaccard는 0.89, llama3.1-8b는 약 0.09와 0.97이었다 — [Quantifying non-deterministic drift arXiv 2601.19934](https://arxiv.org/html/2601.19934v1). LangChain OpenEvals에는 검색된 chunk ID 간 Jaccard를 LLM 없이 계산하는 retrieval consistency evaluator PR이 있다 — [openevals PR #313](https://github.com/langchain-ai/openevals/pull/313)
- ranx는 Hits, Hit Rate, Precision, Recall, F1, r-Precision, MRR, MAP, NDCG 등을 TREC Eval과 대조 검증했다. 통계 검정은 paired Student's t-test(기본), Fisher's randomization test, Tukey's HSD를 지원하고 `compare(qrels, runs, metrics, max_p)`로 유의성 표를 만든다. RRF를 포함한 25종 fusion과 7종 정규화도 제공한다 — [ranx GitHub](https://github.com/AmenRa/ranx)
- IR 유의성 검정 대규모 비교(약 6천만 시스템 비교)에서 bootstrap, t-test, Wilcoxon이 permutation test보다 여러 최적성 기준에서 나았다는 보고가 있다(검색 요약 기반) — [ACM SIGIR 2019](https://dl.acm.org/doi/10.1145/3331184.3331259); 반대로 Wilcoxon 사용을 비판하는 최근 논문도 있다 — [Stop Using the Wilcoxon Test arXiv 2604.25349](https://arxiv.org/pdf/2604.25349)

### Inferences
- 권장 프로토콜: ① held-out 케이스 전체에 LLM pick을 R=3회 독립 실행(캐시 끔)한다. ② 케이스별로 (a) 실행 간 pick 집합 Jaccard 평균, (b) gold 파일별 선택 빈도(3/3, 2/3, 1/3, 0/3), (c) 최종 번들 recall의 실행 간 표준편차를 기록한다. ③ 전체 지표는 "케이스별 R회 평균"을 단위로 SE와 95% CI를 내고, 같은 저장소의 케이스는 cluster로 묶어 clustered SE를 함께 보고한다. ④ 구성 비교(hybrid vs hybrid+LLM)는 케이스 단위 paired 차이에 paired bootstrap(1만 회) 또는 randomization test를 쓴다(ranx 또는 scipy).
- 0.947과 0.872의 차이(7.5%p)는 n≈수백에서도 검출될 가능성이 높다. 하지만 이후 1–2%p 개선(예: graph 확장)을 주장하려면 위 검정력 공식상 수백~천 건 규모가 필요하다. 작은 차이는 반복보다 케이스 추가가 효과적이다(variance ceiling 결과).
- 비용: LLM pick 1회 비용 × 케이스 수 × R이다. 입력이 경로 목록뿐이라 호출당 토큰이 작으므로 R=3도 감당 가능한 수준일 것으로 추정한다(실측 단가는 팀 로그로 확인 필요).
- 운영 안정성을 위해 "self-consistency 투표"(R회 pick의 다수결 또는 빈도를 RRF 가중치로 사용)도 실험 후보다. 이는 분산 측정의 부산물로 바로 평가할 수 있다.

### Gaps
- LLM 기반 파일 선택(경로 목록만 입력)의 반복 안정성을 측정한 전용 연구는 찾지 못했다.
- ranx 공식 문서의 다중 비교 보정 기능은 확인하지 못했다(README에 미기재).

## Q3. 검색 recall과 다운스트림 과제 성공의 연결 근거, 그리고 싸게 측정하는 방법

### Takeaway
코드 영역에서 "localization 정확도 상승 → 해결률 상승"이라는 순위 동조는 여러 번 관찰됐다. 하지만 관계는 단조적이지 않다. context를 늘려 recall을 올리면 오히려 성능이 떨어진 사례가 있고, NDCG 1위 retriever가 생성 1위가 아닌 사례도 있다. 그래서 recall만으로 다운스트림 효과를 대리할 수 없다. 싼 측정 방법으로는 oracle context ablation, eRAG식 문서별 기여도, 인용 기반 지표가 문헌에 있다.

### Cited Findings
- SWE-bench Verified에서 6개 방법의 Loc Acc@5와 해결률이 같은 순서로 움직였다(CodeRankEmbed 54.3/26.8, Agentless 71.4/36.2, LocAgent 71.6/37.0, RepoMem Full 76.5/40.4). 저자는 "localization 성능이 최종 해결률과 강하게 상관"한다고 썼다. 다만 6개 점의 순서 일치이며 상관계수 측정은 아니다 — [RepoMem arXiv 2510.01003](https://arxiv.org/html/2510.01003)
- 반례: SHERLOC 실험 중 Qwen3-Coder-480B에서 localization 토큰을 66% 줄여도 해결률은 63.0%로 변하지 않았다(효율만 개선) — [SHERLOC arXiv 2606.24820](https://arxiv.org/html/2606.24820v1)
- 파일 hit만으로는 수리 성공을 설명하지 못한다. GREPO에서 파일 hit 중 45.0%만 top-1 수정 함수로 이어졌다. SWE-bench Lite 단일 함수 편집에서는 함수 정답 여부에 따라 통과율 차이가 +23.5~+25.0%p(95% CI 하한 11–14%p)였지만, 파일 전체 편집에서는 +14.0%p(CI −1.2~29.7)로 약해졌다. 관찰 비교이며 인과 추정이 아니다 — [What File-Level Hits Hide arXiv 2611.38872](https://arxiv.org/html/2611.38872v1)
- SWE-bench 원 논문에서 Claude 2는 BM25 검색으로 1.96%, oracle(정답 패치가 수정한 파일 제공)로 4.80%를 해결했다. BM25 context를 늘려 oracle 파일 recall을 29.6%→51.1%로 높여도 해결률은 1.96%→1.22%로 떨어졌다(검색 요약 기반, 원문 표 미직접 확인) — [SWE-bench arXiv 2310.06770](https://arxiv.org/pdf/2310.06770)
- CodeRAG-Bench: RepoEval에서 검색된 context가 canonical(gold) 문서보다 높은 경우가 많았다(GPT-3.5 gold 39.1 vs OpenAI emb+rerank 49.6). NDCG@10 최고 retriever(Voyage-code 94.3)가 생성 최고는 아니었다(StarCoder2 45.8 vs OpenAI 임베딩 51.2). SWE-bench-Lite에서는 gold와 검색 모두 0–2.7%로 거의 0이었다 — [CodeRAG-Bench arXiv 2406.14497](https://arxiv.org/html/2406.14497v1)
- 반대로 CodeRAG-Bench 결론은 "gold 문서가 주어지면 여러 시나리오에서 이득이 있으나, 현재 retriever는 정확한 문서 선택에 어려움을 겪는다"이다 — [CodeRAG-Bench ACL Anthology](https://aclanthology.org/2025.findings-naacl.176/)
- RepoCoder/RepoEval: 저장소 단위 코드 완성(line, API, function body)을 unit test로 평가한다. 생성 결과로 다음 검색 질의를 만드는 반복 검색-생성이 zero-shot 대비 10% 이상 개선됐다 — [RepoCoder arXiv 2303.12570](https://arxiv.org/html/2303.12570v3)
- eRAG(SIGIR 2024): 검색된 문서를 하나씩 LLM에 넣어 다운스트림 정답 대비 점수를 그 문서의 관련성 라벨로 쓴다. 이 방식은 end-to-end 성능과의 Kendall τ를 기존 방법 대비 0.168–0.494 높였고, end-to-end 평가보다 GPU 메모리를 최대 50배 덜 쓴다. 단 다운스트림 정답 라벨이 필요하다 — [eRAG arXiv 2404.13781](https://arxiv.org/abs/2404.13781)
- TruLens groundedness, RAGAS faithfulness처럼 "생성 결과의 claim을 context에 대조"하는 지표가 있다. 이를 응용하면 "생성 문서가 실제로 인용·사용한 근거 파일" 측정이 가능하다 — [TruLens RAG Triad](https://www.trulens.org/getting_started/core_concepts/rag_triad/)

### Inferences
- 싼 순서대로 제안하는 다운스트림 연결 프로토콜:
  1. **Oracle ablation(소규모)**: held-out에서 30–50건을 층화 추출한다. 같은 생성 모델로 기획 문서를 4조건(① baseline hybrid 번들, ② hybrid+LLM 번들, ③ gold 파일만, ④ gold + 무작위 non-gold noise)에서 생성한다. ③과 ①의 차이가 "검색 개선의 상한(headroom)"이고, ④는 noise 민감도다. 50건 × 4조건 = 200회 생성이다.
  2. **인용/사용률(citation rate)**: 생성 문서가 인용한 근거 파일 집합을 파싱해 (a) 인용된 파일 중 gold 비율(근거 precision), (b) gold 파일 중 인용된 비율, (c) 번들에 있었지만 인용되지 않은 파일 비율(사용되지 않은 noise)을 잰다. 생성 결과에 근거 표기가 있다면 LLM 호출이 추가로 들지 않는다.
  3. **Judge 기반 품질**: 기획 문서의 "코드 사실 정확성(존재하지 않는 파일·API 언급 여부)", "영향 범위 누락"을 루브릭으로 채점한다. Q4의 편향 때문에 retriever와 다른 계열 모델로 judge하고, 20–30건은 사람이 교차 채점해 일치도(Cohen's κ)를 보고한다.
  4. **eRAG 변형(선택)**: 문서를 파일 단위로 빼거나(leave-one-out) 넣어 품질 변화를 보면 파일별 기여도를 얻는다. 비용이 커서 소표본에만 쓴다.
- 분석에서는 케이스 단위로 "recall(또는 precision)과 문서 품질 점수의 Kendall τ / Spearman ρ"를 보고, 조건 간 차이는 paired 검정으로 본다. recall이 1인데 품질이 낮은 케이스는 noise나 생성 문제로 분류해 원인 분리 표본으로 쓴다.
- 문헌상 recall 개선이 다운스트림으로 반드시 이어지지는 않는다(SWE-bench context 확대, CodeRAG-Bench NDCG 역전). 그래서 0.763→0.947의 효과를 발표·의사결정에 쓰려면 최소한 1번(oracle ablation)과 2번(인용률) 측정이 필요하다.

### Gaps
- 자연어 업무 요청 → 기획 문서 생성처럼 "코드 수정이 아닌 문서 생성" 과제에서 검색 recall과 산출물 품질의 관계를 잰 연구는 찾지 못했다. 기존 근거는 모두 코드 완성·이슈 해결 과제다.
- 파일 단위 recall과 다운스트림 성공 사이의 정량 상관계수(τ, ρ)를 직접 보고한 코드 영역 연구는 찾지 못했다(순서 일치 관찰만 있음).

## Q4. 위험: LLM 작성 golden set과 LLM retriever의 편향 공유, held-out 저장소 평가, 오염

### Takeaway
LLM judge는 LLM 기반 ranker를 체계적으로 선호해 사람 판정 순위를 뒤집을 수 있다. LLM은 저장소 구조 없이 이슈 텍스트만으로 유명 저장소의 파일 경로를 맞힐 만큼 학습 데이터를 기억한다. 따라서 (a) gold 작성·검수에 LLM이 관여했는지, (b) 평가 저장소가 공개 유명 저장소인지에 따라 LLM pick 성능(0.872)이 과대평가될 수 있다. 완화책은 사람 검수 표본, 다른 계열 judge, 비공개·신규 저장소 held-out, 경로 난독화 대조 실험이다.

### Cited Findings
- "Rankers, Judges, and Assistants"(SIGIR 2025): TREC DL19/20에서 사람 판정 NDCG@10은 oracle 0.892 > Gemini ranker 0.747이었다. 그런데 LLM judge(Gemini 1.5 Pro)는 Gemini ranker 0.947 > oracle 0.864로 순서를 뒤집었다. LLM judge는 미세한 시스템 차이 구분도 약했다. 권고: 모든 시스템에 같은 judge 설정 사용, 모델·프롬프트 공개, 다른 계열의 다중 judge, 대표 표본에 대한 지속적 사람 검증 — [arXiv 2503.19092](https://arxiv.org/html/2503.19092v2)
- LLM이 생성한 질의·판정으로 만든 완전 합성 test collection은 검색 평가에 "신뢰성 있게" 쓸 수 있다고 하면서도, LLM 기반 모델 쪽으로 기울 수 있는 편향 위험을 분석했다(초록 기준이며 편향 크기 수치는 미확인) — [Synthetic Test Collections arXiv 2405.07767](https://arxiv.org/abs/2405.07767)
- "SWE-Bench Illusion": 저장소 구조 없이 이슈 설명만으로 버그 파일 경로를 맞히는 진단 과제에서 SWE-Bench Verified는 최대 76%, SWE-Bench에 없는 저장소는 최대 53%였다. 저자들은 이 차이를 오염·암기 가능성으로 해석한다 — [arXiv 2506.12286](https://arxiv.org/abs/2506.12286)
- SWE-bench-Live는 2024-01 이후 생성 이슈만 쓰고 월 단위로 갱신한다. SWE-bench 저장소 과제는 22.96%(744건), 비SWE-bench 저장소 과제는 18.89%(383건)였지만, 저자들은 새 저장소가 더 작고 단순하다고 설명해 오염 효과를 분리하지는 못했다. 파일 단위 localization 성공(생성 패치 수정 파일 = gold 패치 파일)은 해법이 여러 개일 수 있는 proxy라고 명시한다 — [SWE-bench Goes Live arXiv 2505.23419](https://arxiv.org/html/2505.23419v2)
- 다른 IR 문헌에서도 LLM 관련성 판정은 사람 판정을 대체하지 못하며 점수를 후하게 주는 경향이 보고됐다 — [LLM-based relevance assessment still can't replace human relevance assessment arXiv 2412.17156](https://arxiv.org/pdf/2412.17156)
- CodeRAG-Bench에서도 사람이 주석한 canonical 문서보다 검색 문서가 생성에 더 좋은 경우가 많았다. gold가 "유일한 정답"이 아니라는 근거다 — [CodeRAG-Bench arXiv 2406.14497](https://arxiv.org/html/2406.14497v1)

### Inferences
- **Gold 편향 점검**: 476건의 gold 작성 과정에 LLM 제안(또는 LLM 탐색 결과 검수)이 섞였는지 기록하고, 섞였다면 해당 케이스를 표시해 LLM pick recall을 "LLM 보조 gold"와 "순수 사람 gold"로 나눠 보고한다. 차이가 크면 순환 편향 신호다. 프롬프트상 "hand-made"이지만 작성 도구 이력 확인이 필요하다.
- **경로 이름 의존성 대조**: LLM pick은 경로 목록만 보므로 파일명 의미에 강하게 의존한다. 경로를 해시나 무의미 이름으로 바꾼 조건(디렉터리 구조 유지 / 제거)에서 성능이 얼마나 떨어지는지 재면 "이름 매칭" 의존도와 사전 기억 효과를 가늠할 수 있다. 비용은 LLM pick 1회분이다.
- **Held-out 일반화**: 현재 held-out이 케이스 단위 분할이라면 같은 저장소가 train/튜닝과 test에 걸쳐 있을 수 있다. 가중치(키워드 0.5, LLM 2)를 튜닝에 쓴 저장소와 겹치지 않는 저장소 단위 held-out(leave-one-repo-out)을 따로 보고하고, 가능하면 비공개 또는 최근 생성 저장소를 1–2개 포함한다(SWE-bench-Live식 시점 분리).
- **분석 상한 밖 파일**: gold 파일이 360 파일 분석 상한 밖에 있는 케이스는 어떤 retriever로도 recall이 0이다. 그래서 "상한 내 gold 비율(coverage ceiling)"을 별도 지표로 보고하고, recall을 "상한 내 gold 기준"과 "전체 gold 기준" 두 가지로 표기해야 혼동이 없다(이는 문헌이 아니라 파이프라인 구조에서 나온 추론이다).
- **Judge 편향 완화**: 다운스트림 judge는 picker와 다른 회사 모델로 하고, 가능하면 2개 계열을 쓴다. 사람 검수 20–30건으로 judge와의 κ를 보고한다(Rankers/Judges 권고).

### Gaps
- 한국어 질의 + 다국어 식별자 코드 검색에서 LLM judge 편향을 측정한 연구는 찾지 못했다.
- 비공개 사내 저장소에서 LLM 파일 경로 사전 기억 효과를 측정한 연구는 찾지 못했다. 공개 저장소(SWE-bench) 결과만 있다.
- 합성 test collection 논문(2405.07767)의 편향 크기 수치는 본문을 확인하지 못했다.
