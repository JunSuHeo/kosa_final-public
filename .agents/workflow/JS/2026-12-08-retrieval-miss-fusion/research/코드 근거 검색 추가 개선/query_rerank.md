# 한국어 요청 → 영어 코드 검색의 질의 측 기법과 재순위화 (Query-side & Reranking for Cross-lingual Code Retrieval)

> 조사일: 2026-12-08. 범위: 2023–2026 (일부 2022 기반 연구는 출처 연도를 명시). 각 수치는 모델 / 벤치마크 / 지표를 함께 적었다. 대부분 arXiv 본문(HTML)을 WebFetch로 확인했고, 초록만 본 항목은 "초록 기준"이라고 표시했다.

## 1. 질의 재작성·확장 (HyDE, multi-query, LLM 키워드/식별자 번역, query2doc)의 코드 검색 효과

### Takeaway
LLM으로 "예상 코드/식별자"를 생성해 질의에 붙이는 방식(GAR/HyDE 계열, generate-then-grep)은 **특히 BM25(키워드) 검색에서 크게** 효과가 있고, 이미 강한 dense 검색기에서는 이득이 작아진다. 저장소 단위 파일 위치 찾기에서도 "설명 + 식별자 + 코드 조각"으로 재구성한 질의가 BM25 Hit@10을 약 0.10 올렸고, "설명만" 재작성은 오히려 성능을 떨어뜨렸다.

### Cited Findings
- **ReCo / GAR (ACL 2024, arXiv 2401.04514)**: LLM(GPT-3.5)이 질의에 대한 예시 코드를 생성해 질의를 확장(GAR)하고, ReCo는 코드베이스 쪽 코드도 LLM으로 스타일 정규화. 지표 MRR(%), 벤치마크 CoNaLa/MBPP/APPS(Python), MBJP(Java). BM25 기준 Baseline / GAR / ReCo: CoNaLa 52.6 / 71.7 / 75.8, MBPP 12.6 / 35.1 / 70.8, MBJP 11.3 / 33.5 / 65.3. UniXcoder(zero-shot): CoNaLa 77.2 / 83.9 / 85.1, MBPP 69.3 / 85.0 / 92.4. 파인튜닝된 UniXcoder에서는 CoNaLa 84.8 / 85.9 / 87.1로 이득이 작음. CoSQA·CodeSearchNet은 평가하지 않음(대규모 코드베이스 재작성 비용 때문이라고 Limitations에 명시) — [arXiv 2401.04514v2](https://arxiv.org/html/2401.04514v2)
- 같은 논문: 생성 샘플 수 1→4개로 늘리면 BM25+GPT-3.5, CoNaLa GAR MRR 65.5→69.7→71.0→71.7로 **체감 이득**. 생성 코드들이 서로 비슷해 다양성이 낮다고 해석. Code Llama 7B–34B는 같은 설정에서 14.2–29.8로 GPT-3.5(75.8)보다 크게 낮음 — [arXiv 2401.04514v2](https://arxiv.org/html/2401.04514v2)
- **Reformulate, Retrieve, Localize (arXiv 2512.07022)**: Qwen3-30B(Ollama, temperature 0)로 버그 리포트에서 explanation/identifiers/code snippets/stack trace 등을 JSON으로 추출해 BM25 질의를 재구성. SWE-bench Lite 파일 위치 찾기, BM25: Baseline(원문 전체) Hit@1 0.400, Hit@5 0.640, Hit@10 0.753 → "explanation + identifiers + snippets" Hit@1 0.476, Hit@5 0.757, Hit@10 0.853. "explanation only"는 Hit@1 0.370으로 **악화**. 초록의 "+36% first-file"은 다른 데이터셋(LCA) 결과 — [arXiv 2512.07022](https://arxiv.org/html/2512.07022)
- **generate-then-grep (arXiv 2611.20455, 초록 기준)**: LLM이 관련 코드에 등장할 법한 식별자를 생성해 BM25 질의에 추가. 6개 언어, 91개 저장소의 파일 순위 벤치마크(Repo-Premium)에서 "dense retrieval보다 BM25에 훨씬 큰 이득", 모든 Python 풀에서 BM25가 dense와 동등해짐(LLM 공개 이후 PR 포함). 초록에는 수치 없음. 2차 요약(AGI Hunt)은 BM25 +0.11~+0.19, encoder +0.03~+0.07이라 보고하나 원문 미확인 — [arXiv 2611.20455](https://arxiv.org/abs/2611.20455); [AGI Hunt 요약](https://agihunt.info/en/papers/2611.20455)
- **query2doc (EMNLP 2023, 텍스트 검색)**: LLM 의사 문서를 질의에 붙임. BM25에서 MS MARCO/TREC DL 기준 3–15% 향상(초록). DPR-base MS MARCO dev MRR@10 33.7→35.1, 증류된 강한 dense 모델(SimLM/E5)은 +0.4~0.8로 작음. 지연 177ms→2000ms 이상 — [arXiv 2303.07678](https://arxiv.org/pdf/2303.07678); [ACL Anthology](https://aclanthology.org/2023.emnlp-main.585/)
- **HyDE**: 원 논문은 텍스트 검색(TREC DL19/20) 평가이며, 코드 검색에 대한 표준 벤치마크 결과는 찾지 못함. 소규모 개인 연구·PR 수준 보고만 있음(신뢰도 낮아 수치 인용 생략) — [HyDE 요약](https://finisky.github.io/en/hyde-paper-summary/); [HyDE-Cyclomatic-Complexity](https://github.com/rahmatfuadisyam/HyDE-Cyclomatic-Complexity)
- 실무 사례: 다국어 질의에서 LLM 프롬프트로 "영어 식별자 키워드"를 요구하고, LLM이 없을 때는 비영어 개념어→영어 식별자 어간 사전(85개 개념, ZH 등 포함)으로 대체 — [Graph-It-Live issue #557](https://github.com/magic5644/Graph-It-Live/issues/557)
- 생성 기반 다국어 질의 확장(arXiv 2511.19325, 초록 기준): 질의 길이가 최적 프롬프트를 좌우, 정교한 프롬프트는 추가 이득이 적음, 기준선이 약한 언어에서 이득이 가장 큼, **서로 다른 문자 체계(cross-script) 간 검색은 특히 약함** — [arXiv 2511.19325](https://arxiv.org/abs/2511.19325)

### Inferences
- 현재 시스템의 키워드 검색(가중치 0.5)은 한국어 요청으로는 영어 식별자와 거의 매칭되지 않을 가능성이 크다. "LLM 1회 호출로 영어 식별자·파일명 후보·짧은 설명을 생성 → 키워드 검색 질의로 사용"하는 방식은 위 문헌상 BM25 쪽에서 가장 이득이 큰 패턴이다(ReCo의 BM25 이득 > dense 이득, generate-then-grep, 2512.07022).
- "설명만"으로 재작성하면 악화된 결과(2512.07022)가 있으므로, 재작성 출력은 자연어 요약보다 **식별자/코드 조각 중심**이어야 한다.
- 이미 LLM file-pick 투표가 0.947을 만들고 있으므로, 질의 확장의 추가 이득은 주로 LLM pick이 놓친 파일(특히 분석 대상 목록에서 경로명만으로 드러나지 않는 파일)에서 나올 것이다. 이 효과는 직접 측정해야 한다.
- 소형 로컬 LLM(qwen3:4b) picker 실패는 ReCo의 Code Llama 결과(작은 모델의 생성 품질 저하)와 일관된 방향이다.

### Gaps
- CoSQA/CodeSearchNet/CoIR/CodeRAG-Bench 위에서 HyDE·multi-query를 직접 비교한 2023–2026 1차 연구는 찾지 못했다(ReCo는 CSN 제외, CoIR·CodeRAG-Bench 논문은 질의 확장 미평가).
- 한국어(비라틴 문자) 질의 → 영어 식별자 생성의 효과를 측정한 코드 검색 연구는 찾지 못했다.
- generate-then-grep(2611.20455)의 정확한 수치는 원문 본문 미확인.

## 2. LLM 재순위화(listwise/pointwise)와 cross-encoder 코드 reranker, 다국어 능력

### Takeaway
코드·이슈 위치 찾기에서 **강한 LLM의 listwise 재순위화는 일관되게 큰 이득**을 준다(SWE-bench Lite 파일 Acc@1 72.6→82~83). 반대로 **작은 범용 LLM의 zero-shot listwise 재순위화는 검색기보다 나빠질 수 있고**(Qwen2.5-Coder-7B: CSN 77.7→70.2), 범용 cross-encoder(BGE reranker)는 CodeRAG-Bench에서 혼재·악화 결과가 보고됐다.

### Cited Findings
- **SweRank (arXiv 2505.07849)**: 검색기(SweRankEmbed) + listwise LLM 재순위화. SWE-bench Lite, 지표 Acc@k(%). 파일 Acc@1: 검색기 72.63 → SweRankLLM-Large(32B) 83.21, SweRankLLM-Small(7B) 78.10, **GPT-4.1(재순위화, closed, 학습 없음) 82.12**, LocAgent(Claude-3.5 에이전트) 77.74. 파일 Acc@5: 94.16 → 95.99 / GPT-4.1 97.08. 함수 Acc@10: 82.12 → 88.69. LocBench 파일 Acc@5: 82.14 → 86.61. 비용(인스턴스당): LocAgent(Claude-3.5) 약 $0.66, GPT-4.1 재순위화 약 $0.16, SweRankLLM 7B 약 $0.011 — [arXiv 2505.07849v2](https://arxiv.org/html/2505.07849v2)
- **CoRNStack / CodeRankLLM (ICLR 2025, arXiv 2412.01007)**: Qwen2.5-Coder-7B 기반 listwise reranker, top-100을 window 10 / step 5로 재순위화. CodeSearchNet 평균 MRR@100: 검색기(CodeRankEmbed) 77.7 → CodeRankLLM 80.5, **Qwen-2.5-Coder-7B zero-shot 70.2(검색기보다 7.5 하락)**. AdvTest Python 56.9 → 69.1. SWE-bench Lite: 파일 Top-1 51.8 → 68.2, 함수 Top-10 59.1 → 73.7 — [arXiv 2412.01007](https://arxiv.org/html/2412.01007); [CodeRankLLM 모델카드](https://huggingface.co/cornstack/CodeRankLLM)
- **CodeRAG-Bench (arXiv 2406.14497)**: BGE-reranker-base로 OpenAI 임베딩 top-100을 재순위화한 end-to-end 결과가 혼재: RepoEval(StarCoder2) 51.2→53.9, SWE-bench(GPT-4o) 21.0→21.7, HumanEval(StarCoder2) 39.0→34.8로 하락. 200–800 토큰 청크 재순위화는 "greatly degrades". 검색만의 NDCG@10(평균): BM25 57.7, Jina-v2-code 65.4, Voyage-code 63.7, SFR-Mistral 67.0; SWE-bench-Lite는 29.1(Voyage-code)–62.7(SFR-Mistral)로 저장소 수준 검색이 여전히 병목 — [arXiv 2406.14497](https://arxiv.org/html/2406.14497)
- **RankGPT류 listwise 일반**: sliding window(기본 window 20, step 10)로 후보 목록 전체를 한 번에 보고 순열을 출력. RankLLM 패키지가 GPT/Gemini/vLLM 모델 지원 — [arXiv 2501.09186](https://arxiv.org/html/2501.09186); [RankLLM arXiv 2505.19284](https://arxiv.org/pdf/2505.19284)
- **LLM 관련성 판정(pointwise)의 한계 (arXiv 2510.00324)**: Nova-Lite, Gemini-2.0-Flash, GPT-4o-mini, Llama 4로 함수 단위 코드 검색 관련성 판정. 사람과의 Cohen's κ 최고 ≈0.36(C, BM25 + GPT-4o-mini), 다수는 0 근처·음수, Gemini-2.0-Flash는 대부분 무작위 수준. 사람 간 일치도도 49.85%–83.97% — [arXiv 2510.00324](https://arxiv.org/html/2510.00324)
- **jina-reranker-v2-base-multilingual**: 278M cross-encoder, 100+ 언어, 1,024 토큰. CodeSearchNet MRR@10 71.36(모델카드). 라이선스 CC-BY-NC 4.0(상업 제한) — [HF 모델카드](https://huggingface.co/jinaai/jina-reranker-v2-base-multilingual); [Jina 블로그](https://jina.ai/news/jina-reranker-v2-for-agentic-rag-ultra-fast-multilingual-function-calling-and-code-search/)
- **Voyage rerank-2.5 (2025-08, 벤더 자료)**: 9개 도메인(코드·다국어 포함) 평가, NDCG@10, 후보 100개 재순위화. 다국어 도메인(31개 언어 51개 데이터셋)에서 Cohere Rerank v3.5 대비 +3.26%, Qwen3-Reranker-8B 대비 +2.34%. 컨텍스트 32K 토큰, 자연어 지시문(instruction) 지원(사내 데이터셋 +8.13%). 코드 도메인 단독 수치는 차트로만 제공. 후속 rerank-3는 코드 데이터셋에서 rerank-2.5 대비 +2.17%(voyage-3-large 위) — [Voyage rerank-2.5](https://blog.voyageai.com/2025/08/11/rerank-2-5/); [Voyage rerank-3](https://blog.voyageai.com/2026/09/30/rerank-3/?amp=)
- **Cohere Rerank 3.5 (벤더 자료)**: 100+ 언어, Rerank 3 대비 cross-lingual 검색 +26.4%, 코드·표·JSON 같은 semi-structured 데이터에 강하다고 주장(구조화 데이터는 YAML 변환 권장). 단, Vercel 페이지는 "English-language text"로 기술해 서술이 상충 — [Cohere docs](https://docs.cohere.com/docs/rerank); [AWS Marketplace](https://aws.amazon.com/marketplace/pp/prodview-nhyphjamrbx36); [Vercel](https://vercel.com/ai-gateway/models/cohere/rerank-v3.5)
- **bge-reranker-v2-m3**: 코드 검색 전용 공개 벤치마크 수치는 찾지 못함. 은행 도메인 이중언어 RAG에서 하이브리드 Top-1 약 50%→79%(코드 아님) — [arXiv 2610.22652](https://arxiv.org/pdf/2610.22652)

### Inferences
- 현재의 "LLM file-pick(경로 목록만 보고 선택)"은 사실상 **경로 기반 listwise 선택**이다. 다음 단계로 "융합 후 상위 N개 후보(예: 30–50개)에 대해 경로 + 짧은 내용 발췌(시그니처·주석·상위 몇 줄)를 주고 LLM이 listwise로 재순위화"하는 1회 호출은 SweRank의 GPT-4.1 재순위화(학습 없이 Acc@1 +9.5p)와 같은 형태다. 내용을 보므로 경로명이 애매한 파일의 recall과 precision(노이즈 감소)을 함께 개선할 가능성이 있다.
- 단, 작은 로컬 모델 zero-shot 재순위화는 악화될 수 있다(CoRNStack 70.2 < 77.7). qwen3:4b picker 실패와 같은 방향이므로 재순위화는 상용 LLM 또는 코드 전용으로 학습된 reranker에 맡기는 편이 안전하다.
- cross-encoder(jina v2, bge-reranker-v2-m3, Cohere 3.5, Voyage 2.5)는 다국어 질의를 공식 지원하지만, **한국어 질의 ↔ 영어 코드** 조합의 코드 재순위화 성능 수치는 공개 자료에 없다. 사내 476개 케이스로 직접 측정해야 한다. 근거 묶음 상한이 약 15개 파일이므로 지표는 recall@15(bundle recall)와 함께 bundle precision을 봐야 한다.
- CodeRAG-Bench의 "짧은 청크 재순위화 악화" 결과를 보면, 스니펫 단위보다 **파일 단위 요약/헤더를 넣은 재순위화**가 더 안전할 수 있다(추정).

### Gaps
- 한국어 등 비영어 질의로 코드 reranker를 평가한 공개 벤치마크를 찾지 못했다.
- Voyage/Cohere의 코드 도메인 절대 수치(NDCG@10)는 블로그 본문에 없고 차트·스프레드시트에만 있어 확인하지 못했다.
- LLM listwise 재순위화의 실행 간 분산(run-to-run variance)에 대한 코드 검색 수치는 찾지 못했다.

## 3. 교차언어 코드 검색: 질의를 영어로 번역 vs 다국어 임베딩

### Takeaway
번역된 비영어 질의는 영어 질의보다 MRR이 대체로 0.02–0.09 낮다(CodeSearchNet, XLM-R). 일반 교차언어 검색에서는 BGE-M3 같은 강한 다국어 임베딩이 기계번역 + 영어 임베딩보다 나은 결과가 최근 보고됐지만, **코드 검색에서 "번역 vs 다국어 임베딩"을 직접 비교한 연구는 찾지 못했다.** 코드 쪽에서는 단순 번역보다 "영어 식별자 생성"이 BM25에 특히 유효하다는 방향의 근거가 더 많다.

### Cited Findings
- **Constructing Multilingual Code Search Dataset Using NMT (arXiv 2306.15604, 2023)**: CodeSearchNet·CoSQA 질의를 M2M-100으로 FR/JA/ZH로 번역, XLM-R, 지표 MRR. All-to-All 설정에서 영어 대비: CSN Python EN .848 → ZH .759(−.089), JA .778; CSN Java EN .786 → ZH .750; CoSQA EN .473 → ZH .418. M2M-100은 SetStatus 같은 식별자를 대체로 보존. 역번역 필터링 효과는 ±0.02 수준으로 "데이터 크기가 더 중요" — [arXiv 2306.15604](https://arxiv.org/html/2306.15604)
- **CoIR (arXiv 2407.02883)**: 모든 데이터셋의 질의가 영어("all datasets ... are currently English"). nDCG@10 평균: Voyage-Code-002 56.26, E5-Mistral 55.18, E5-base 50.90, BGE-M3 39.31, BM25 29.79. CoSQA: BGE-Base 32.76, BGE-M3 22.73 — [arXiv 2407.02883v3](https://arxiv.org/html/2407.02883v3)
- **Query Translation vs Cross-Lingual Embeddings (arXiv 2608.12820, 비코드)**: 싱할라어/타밀어 질의 각 500개 → 영어 문맥 1,699개, Recall@15: BGE-M3(번역 없음) 96.2/95.6, Google 번역 + 영어 임베딩 92.4/93.0, NLLB 87.0/89.0, 번역 없는 영어 임베딩 8.2/4.2. Recall@1(싱할라어)은 Google 번역 60.0%가 BGE-M3 59.4%보다 근소 우위 — [arXiv 2608.12820](https://arxiv.org/html/2608.12820)
- 2025 CLIR 서베이: 번역 기반에서 다국어 LLM 기반 임베딩 방식으로 이동 중이나 언어 간 표현 정렬은 여전히 어려움 — [arXiv 2510.00908](https://arxiv.org/pdf/2510.00908)
- 다국어 생성 질의 확장: cross-script 언어쌍(예: 한글↔라틴 문자)에서 검색 성능이 특히 낮음(초록 기준) — [arXiv 2511.19325](https://arxiv.org/abs/2511.19325)
- "Language Models are Universal Embedders": CodeSearchNet 텍스트를 GPT-3.5-turbo로 중국어 번역해 평가, 파인튜닝 전에는 임베딩이 언어별로 군집되고 영어만으로 파인튜닝해도 언어 간 정렬이 생김 — [arXiv 2310.08232](https://arxiv.org/pdf/2310.08232)
- 교차언어 버그 위치 찾기(CrosLocator, 산업 사례 2건): 비영어 버그 리포트의 자연어 부분을 기계번역한 뒤 영어 IR 위치 찾기 적용 — [arXiv 2310.01803](https://arxiv.org/pdf/2310.01803)
- 짧은 질의는 기계번역이 부정확하다는 지적(특허 문헌, 정성적) — [Query Translation for Cross-lingual Search](https://www.cs.upc.edu/~cristinae/CV/docs/mtsr18Clubs.pdf)

### Inferences
- 현재 dense 검색(embeddinggemma)은 한국어 질의를 그대로 영어/중국어 코드에 맞추는 교차언어·교차문자 설정이다. 위 결과들(번역 질의의 MRR 하락, cross-script 약점)을 보면 이 경로가 baseline hybrid 0.763의 주요 손실원일 수 있다. 임베딩 모델 교체(bge-m3, qwen3-embedding)가 실패했다는 사내 결과는 "임베딩 쪽 다국어 능력보다 질의 표현(언어·추상 수준)이 병목"이라는 해석과 맞는다(추정).
- 가장 싼 실험은 **질의 이중화**다: (a) 원문 한국어 질의, (b) LLM이 생성한 영어 재작성 질의 + 식별자 후보를 각각 dense/keyword로 검색한 뒤 RRF로 합친다(multi-query). 번역만 하는 것보다 식별자 생성까지 포함해야 BM25 이득을 기대할 수 있다(1절 근거).
- 비즈니스 요청은 도메인 용어(한국어 업무 용어)가 코드 식별자와 직접 대응하지 않는 경우가 많으므로, 번역 품질보다 "업무 용어 → 코드 개념/식별자" 매핑이 핵심일 가능성이 높다. 이는 LLM file-pick이 큰 이득을 낸 이유와도 일치한다(추정).

### Gaps
- 한국어 질의 → 코드 검색 벤치마크, 그리고 코드 검색에서 "질의 번역 vs 다국어 임베딩"을 직접 비교한 연구를 찾지 못했다.
- embeddinggemma의 교차언어 코드 검색 성능에 대한 공개 수치는 이번 조사에서 확인하지 못했다.

## 4. 융합 튜닝: weighted RRF vs 학습된 융합(convex combination), 점수 정규화

### Takeaway
Bruch et al.(ACM TOIS, arXiv 2210.11934)은 **점수 정규화 후 convex combination(CC)이 in-domain·out-of-domain 모두에서 RRF보다 낫고, RRF는 파라미터에 민감하며, CC는 적은 학습 예시로 가중치를 맞출 수 있다**고 보고한다. 라벨이 있는 질의셋(476개)이 있다면 RRF 가중치 고정보다 held-out 기준으로 가중치/정규화를 튜닝하는 것이 문헌상 합리적이다.

### Cited Findings
- **An Analysis of Fusion Functions for Hybrid Retrieval (Bruch, Gai, Ingber; arXiv 2210.11934, 2022 제출·2023 개정, DOI 10.1145/3596512)**: CC가 RRF보다 in-domain/out-of-domain 모두 우수, RRF는 파라미터(k 등)에 민감, CC 학습은 정규화 방식(min-max, z-score 등)에 거의 무관, 단일 파라미터라 소수 예시로 도메인 적응 가능(초록 기준) — [arXiv 2210.11934](https://arxiv.org/abs/2210.11934)
- 2차 자료: 라벨 없는 상황이면 RRF, 수십 개 라벨 질의가 있으면 held-out에서 정규화 CC와 RRF를 비교해 선택 권장. 학습셋의 5% 미만으로도 튜닝 가능하다는 Bruch 결과 인용. 다른 연구는 RRF가 더 안정적이라고 보고해 **결과가 상충** — [Mixpeek 가이드](https://mixpeek.com/guides/hybrid-search-fusion-rrf-score-normalization); [indexical.dev](https://indexical.dev/knowledge/reciprocal_rank_fusion_vs_weighted_sum_which_should_you_use_for_hybrid_search_ranking.php)
- RRF는 점수를 버리고 순위만 쓰므로 척도가 다른 검색기를 합치기 쉽지만 "어떤 문서도 관련 없음"을 표현하지 못함 — [Mixpeek 가이드](https://mixpeek.com/guides/hybrid-search-fusion-rrf-score-normalization)

### Inferences
- 현재 융합은 dense + keyword(0.5) + graph 확장 + LLM pick(2)의 weighted RRF다. LLM pick은 "선택/비선택" 이진 신호라 순위 정보가 약하고, graph 확장도 이웃 여부 신호라 CC보다 **RRF 가중치 + 신호별 cap**(예: LLM pick 파일은 bundle 상위 고정, 나머지 슬롯을 RRF로 채움) 같은 규칙형 결합이 더 자연스러울 수 있다(추정).
- 476개 케이스로 가중치(LLM pick 가중치, keyword 0.5, RRF k)를 grid search하되 train/held-out 분리를 유지해야 과적합을 피한다. LLM pick의 실행 간 분산이 미측정이므로, 같은 설정을 여러 번 돌려 가중치 최적점이 안정적인지 확인이 필요하다.
- 번들 상한(약 15파일)에서 precision을 함께 보려면, 융합 점수에 임계값을 두는 CC 방식이 "관련 없는 파일을 넣지 않는" 판단에 RRF보다 유리하다(위 RRF 한계 근거).

### Gaps
- 코드 검색에서 RRF vs CC를 비교한 1차 연구는 찾지 못했다(Bruch 연구는 텍스트 검색 BM25 + dense).
- LLM의 이진 선택 신호를 순위 융합에 넣는 방식(가중 RRF, 투표 등)을 비교한 연구는 찾지 못했다.
