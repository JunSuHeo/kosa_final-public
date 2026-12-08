# 대형 저장소 커버리지와 근거 패킹: 고정 파일 상한(360)과 고정 근거 예산(40 snippets / 32KB) 완화 방안

조사일: 2026-12-08. 범위: 2023–2026 논문(arXiv/ACL), 공식 엔지니어링 블로그·문서. 벤더 블로그 수치는 자체 보고(검증 안 됨)로 표시한다.

## 1. 2단계 설계: 저렴한 전체 저장소 인덱스 + 선택 파일만 고비용 분석 (repo map/skeleton, ctags/tree-sitter)

### Takeaway
"전체 저장소의 값싼 구조 뷰(경로 트리, 심볼 시그니처)를 LLM에 보여 주고 파일을 고르게 한 뒤, 고른 파일만 깊게 읽는" 구조가 문서화된 표준 패턴이다. Agentless에서는 경로 트리 기반 LLM 선택(78.67%)이 임베딩 검색(70.33%)보다 파일 단위 정답 포함률이 높았고, 둘을 합치면 81.67%였다(파일 단계 비용 약 $0.02–0.06/이슈). 현재 시스템의 "LLM file-pick(경로만 보고 선택) + hybrid 융합" 결과(0.872 / 0.947)와 같은 방향이다. 다만 현재 LLM이 보는 목록은 분석된 360개 파일로 제한된다. 저렴한 경로·심볼 인덱스를 저장소 전체로 넓히면 커버리지 상한을 분석 예산과 분리할 수 있다.

### Cited Findings
- Agentless는 저장소를 Linux `tree`와 비슷한 구조 트리로 바꿔 이슈 설명과 함께 LLM에 주고, LLM이 상위 N개(실험은 N=3) 의심 파일을 고르게 한다. 이와 별도로 LLM이 무관한 폴더를 먼저 지목해 제외한 뒤, 나머지 파일을 512-token 청크로 나눠 text-embedding-3-small로 검색한다. 두 방법이 공통으로 많이 고른 파일을 최종 목록으로 쓴다. — [Agentless (arXiv 2407.01489v2)](https://arxiv.org/html/2407.01489v2)
- Agentless Table 2(SWE-bench Lite, 정답 위치 포함률 / 평균 LoC / 평균 $): 파일 단계 Prompting-based 78.67% / 3,221 / $0.02, Embedding(폴더 필터 없음) 67.67% / $0.05, Embedding(폴더 필터 있음) 70.33% / $0.04, Combined(기본값) 81.67% / 3,424 / $0.06. 관련 요소 단계는 전체 파일을 줄 때 53.67%(778 LoC, $0.15), skeleton(클래스·함수 헤더, 시그니처, 주석)을 줄 때 58.33%(698 LoC, $0.02)였다. 즉 skeleton이 더 싸면서 더 정확했다. — [Agentless](https://arxiv.org/html/2407.01489v2)
- Agentless 전체 평균 비용은 SWE-bench Lite에서 $0.70/이슈, 해결률은 32.00%(96건)이다. — [Agentless 초록](https://arxiv.org/abs/2407.01489); [Agentless HTML Table 1](https://arxiv.org/html/2407.01489v2)
- Aider repo map은 tree-sitter로 정의·참조 태그를 뽑고, 파일을 노드, 의존을 엣지로 하는 그래프에서 랭킹해 가장 많이 참조되는 식별자를 token budget(`--map-tokens`, 기본 1k tokens) 안에 담는다. 채팅에 추가된 파일이 없을 때처럼 상황에 따라 맵 크기를 동적으로 늘린다. LLM은 맵을 보고 필요한 파일 열람을 요청한다. 공식 글에는 정확도 벤치마크 수치가 없다. — [aider docs: repomap](https://aider.chat/docs/repomap.html); [aider blog 2023-10-22](https://aider.chat/2023/10/22/repomap.html)
- LocAgent는 저장소를 파일·클래스·함수 노드와 import·호출·상속 엣지로 된 이종 그래프로 색인하고, 에이전트가 다중 hop 탐색으로 위치를 찾는다. 파일 단위 Acc@5(SWE-bench Lite)는 BM25 61.68, CodeRankEmbed 84.67, Agentless(Claude-3.5) 79.56, LocAgent(Claude-3.5) 94.16, LocAgent(Qwen2.5-7B fine-tuned) 88.32였다. Loc-Bench Acc@5는 CodeRankEmbed 74.29, LocAgent(Claude-3.5) 83.39였다. 인스턴스당 비용은 Claude-3.5 $0.66, Qwen2.5-7B ft $0.05였다. — [LocAgent (arXiv 2503.09089)](https://arxiv.org/html/2503.09089)
- SWE-bench 원 논문의 BM25 파일 검색에서 oracle 파일을 모두 회수한 비율은 13k 26.09%, 27k 39.83%, 50k 45.90%였다. 그런데 Claude 2 해결률은 1.96 → 1.87 → 1.22로 오히려 떨어졌다("models perform best on the shortest context window"). oracle 검색에서는 4.8%였다. — [SWE-bench (arXiv 2310.06770)](https://arxiv.org/html/2310.06770)
- SweRank는 bi-encoder 검색 후 LLM listwise rerank를 하는 retrieve-and-rerank 구조로 SWE-Bench-Lite와 LocBench에서 SOTA라고 보고한다(ICLR 2026). 세부 수치는 직접 확인하지 못했다. — [SweRank (arXiv 2505.07849)](https://arxiv.org/html/2505.07849v2)
- 2차 요약(원문 미확인)에 따르면, SACL은 저장소 구조에 파일별 짧은 설명을 붙였을 때 파일 localization 정확도가 4o-mini/GPT-4o에서 8.0%/7.0% 올랐다고 한다. PDF 본문을 읽지 못해 검증하지 못했다. — [SACL (EMNLP 2025 Findings)](https://aclanthology.org/2025.findings-emnlp.1365.pdf)

### Inferences
- 현재 시스템에서 recall을 가장 크게 올린 요소는 경로 목록만 보는 LLM pick이다. 이 신호는 파일 내용 분석이 필요 없다. 따라서 "분석 cap 360"과 "LLM이 보는 후보 목록"을 분리할 수 있다. 저장소 전체 경로와 tree-sitter/ctags 심볼 시그니처를 저렴하게 인덱싱하고, LLM pick이 cap 밖 파일을 고르면 그 파일을 그때 분석(lazy)하는 2단계가 Agentless/aider 패턴과 직접 대응한다.
- Agentless에서 전체 파일 대신 skeleton을 줬을 때 정확도와 비용이 모두 좋아진 결과는, LLM pick 입력을 "경로만"에서 "경로 + 상위 심볼명/시그니처"로 확장하는 실험의 근거가 될 수 있다. 다만 현재 시스템에서 feature card(요약) 추가 투표는 실패했으므로, 요약문보다 원문 식별자(심볼명)를 주는 편이 나은지 따로 측정해야 한다. 이는 추정이다.
- 파일이 수천 개 이상이면 경로 목록이 LLM 입력 한도를 넘을 수 있다. 이때는 Agentless처럼 LLM이 무관한 디렉터리를 먼저 제외하는 계층 선택이나, aider처럼 그래프 랭크로 예산 안에 자르는 방식이 대안이다.

### Gaps
- 경로 목록 기반 LLM 선택이 파일 수(수백 → 수만)에 따라 recall이 어떻게 변하는지 정량화한 1차 자료는 찾지 못했다.
- aider repo map 자체의 검색 recall 벤치마크는 공식 자료에 없다.
- LLM 파일 선택의 run-to-run 분산을 직접 측정한 자료는 거의 없다. Agentless는 편집 위치 단계에서 4회 샘플링하고 병합(merged 56.33% vs 단일 49.67%)해 분산을 이용했지만, 파일 단계 분산은 보고하지 않았다.

## 2. 요청 기반 lazy 분석과 계층 요약 (디렉터리/모듈 요약, RAPTOR, DeepWiki/CodeWiki)

### Takeaway
계층 요약(RAPTOR, CodeWiki)은 긴 문서 QA와 저장소 문서화에서 효과가 보고되었다. 그러나 코드 파일 검색 recall을 직접 올린다는 증거는 약하고, 구축 비용이 저장소 크기에 비례한다. 현재 시스템에서 이미 요약 투표(feature cards)가 실패했다는 점과 함께 보면, 우선순위는 계층 요약보다 "cheap 인덱스 + 요청 시 lazy 분석"이 높다.

### Cited Findings
- RAPTOR는 청크를 임베딩·클러스터링·요약하는 과정을 재귀로 반복해 트리를 만들고, 모든 층 노드를 한꺼번에 검색하는 collapsed tree 방식이 층별 traversal보다 일관되게 좋았다고 보고한다. collapsed tree 예산은 2,000 tokens(약 상위 20 노드)이다. QASPER F1(GPT-4)은 BM25 50.2, DPR 53.0, RAPTOR 55.7이었다. 요약 노드 150개를 표본으로 본 결과 4%에 경미한 환각이 있었다. 구축 비용과 시간은 문서 길이에 선형 비례한다. — [RAPTOR (arXiv 2401.18059)](https://arxiv.org/html/2401.18059)
- RAPTOR는 QuALITY에서 GPT-4와 결합했을 때 최고 성능을 절대 정확도 20% 개선했다고 보고한다. — [RAPTOR 초록](https://arxiv.org/abs/2401.18059)
- CodeWiki는 tree-sitter로 의존 그래프를 만들고, 진입점을 위상 정렬로 찾은 뒤, feature 중심 모듈 트리로 재귀 분할한다. 리프 모듈이 32,768 tokens를 넘으면 더 쪼개고 위임 깊이는 최대 3단계이다. 부모 모듈 문서는 자식 문서를 LLM이 합성해 만든다. 86K–1.45M LOC 저장소 7개에서 평균 68.79 vs DeepWiki 64.06으로, 5/7개 저장소에서 앞섰다. 가장 큰 C 저장소(1.45M LOC)와 C++ 저장소에서는 DeepWiki보다 낮았다. 규모별 실행 시간과 토큰 비용은 보고하지 않았다. — [CodeWiki (arXiv 2510.24428v6)](https://arxiv.org/html/2510.24428v6)
- Hierarchical Context Pruning(HCP)은 저장소를 함수 단위로 모델링하고, 파일 간 의존 구조는 유지하면서 무관한 코드를 제거한다. 예비 실험(Repo-Code LLM 6종)에서 의존 파일의 함수 구현을 지워도 정확도가 유의하게 떨어지지 않았고, 파일 의존 구조와 더 많은 파일 내용을 넣으면 정확도가 올랐다. 2차 요약에 따르면 입력은 약 50k에서 8k tokens로 줄었다(원문 수치 미확인). — [HCP (arXiv 2406.18294)](https://arxiv.org/abs/2406.18294); [AAAI 버전](https://ojs.aaai.org/index.php/AAAI/article/view/34782)
- Copilot(VS Code) 문서는 작은 프로젝트에서는 워크스페이스 전체를 컨텍스트로 읽고, 큰 프로젝트에서는 크기와 자원에 따라 검색 전략(semantic `#codebase`, grep/text search, 파일명 검색, usages, list directory/read file)을 에이전트가 고른다고 설명한다. 모든 관련 파일을 찾는다고 보장하지 않으며, 중요한 파일은 명시적으로 참조하라고 권한다. — [VS Code: workspace context](https://code.visualstudio.com/docs/agents/reference/workspace-context)

### Inferences
- "필요할 때만 분석(lazy)"은 1절의 2단계 구조와 같은 해법이다. 저렴한 인덱스가 저장소 전체를 덮고, 요청이 들어와 LLM pick·키워드·그래프가 cap 밖 파일을 가리키면 그때 그 파일만 임베딩하거나 분석한다. 근거 기반 정당화는 Agentless의 단계별 비용표이다. 파일 선택 단계는 비싸지 않고, 비싼 건 내용 단계이다.
- RAPTOR/CodeWiki류 계층 요약은 "기획서" 생성처럼 모듈 단위 설명이 필요한 다운스트림에는 도움이 될 수 있다. 그러나 이번 지표(gold 파일 recall)에 대한 근거는 없고, 요약 투표가 이미 실패했으므로 recall 개선 수단으로는 후순위가 맞다(추정).
- 디렉터리 요약을 LLM pick 입력에 넣어 계층 선택(디렉터리 선택 → 그 아래 경로만 노출)을 하는 방식은 수천 파일 이상 저장소에서 입력 크기를 줄이는 용도로 의미가 있다.

### Gaps
- DeepWiki(상용)의 내부 인덱싱 방식에 대한 1차 기술 문서는 찾지 못했다. CodeWiki 논문의 비교 결과만 있다.
- 계층 요약이 코드 파일 단위 검색 recall에 미치는 효과를 측정한 논문은 찾지 못했다.

## 3. 컨텍스트 패킹: 청크 단위, 중복 제거, 순서(lost in the middle), 적응형 예산, 노이즈가 생성에 주는 해

### Takeaway
근거는 일관되다. (a) 관련 없는 근거, 특히 그럴듯한 hard negative가 늘면 생성 품질이 떨어진다. (b) recall을 올리려고 컨텍스트를 키우면 다운스트림 성능이 떨어진 사례가 있다(SWE-bench BM25). (c) 고정 top-k보다 점수 분포에 따라 k를 정하는 적응형 예산이 토큰을 크게 줄이면서 정확도를 비슷하게 유지할 수 있다. (d) 청크는 고정 크기보다 AST 기반이 retrieval과 생성 모두에서 약간 낫다. 따라서 "40 snippets / 32KB 고정"을 단순히 늘리는 것은 위험하다. recall 0.947 상태에서는 다음 병목이 precision일 가능성이 높으므로 bundle precision부터 측정해야 한다.

### Cited Findings
- 위치 효과: 관련 정보가 입력의 처음이나 끝에 있을 때 성능이 가장 높고, 중간에 있으면 크게 떨어진다(U자형). 긴 컨텍스트 전용 모델에서도 나타난다. 다문서 QA와 key-value retrieval로 실험했다. — [Lost in the Middle (arXiv 2307.03172 / TACL 2024)](https://arxiv.org/abs/2307.03172)
- Long-context LLM에 검색 passage 수를 늘리면 처음에는 품질이 오르다가 이후 떨어진다. 주요 원인은 retrieved "hard negatives"이다. 강한 retriever(e5)가 만든 negative가 BM25나 random negative보다 더 해롭다. 높은 점수의 passage를 앞과 뒤에 배치하는 retrieval reordering은 학습 없이 적용할 수 있다. 검색 수가 많을 때 일관된 이득이 있고, 적을 때는 거의 없다. 정확한 값은 그림으로만 제시된다. — [Long-Context LLMs Meet RAG (arXiv 2410.05983, ICLR 2025)](https://arxiv.org/html/2410.05983v1)
- Chroma "Context Rot"(2025-07, 18개 모델, 194,480 호출): 모든 실험에서 입력이 길어질수록 성능이 떨어졌다. distractor는 1개만 있어도 성능을 낮추고 4개면 더 낮췄다. 질문과 needle의 유사도가 낮을수록 길이에 따른 저하가 빨랐다. LongMemEval에서 focused prompt(약 300 tokens)가 full prompt(약 113k tokens)보다 모든 모델에서 유의하게 좋았다. 이 실험에서는 needle 위치에 따른 차이가 크지 않았다(Lost in the Middle과 다른 관찰). — [Chroma Research: Context Rot](https://www.trychroma.com/research/context-rot)
- CodeRAG-Bench: 대부분의 설정에서 상위 5개 문서가 가장 좋았고(StarCoder2/RepoEval은 8개), "adding more low-ranked documents may introduce noise and deteriorate generation." 사례로 DeepSeekCoder-7B HumanEval은 검색 없음 70.1, BM25 68.9, OpenAI reranking 53.0이었다. gold 문서를 주면 RepoEval에서 모든 모델이 7.5–17.2점 올랐고, SWE-bench-Lite GPT-4o는 2.3 → 30.7이었다. 문서 청킹에서는 대부분의 소스에서 앞쪽 800 tokens 정도가 가장 좋았고, 문서 전체(full text)를 넣으면 크게 나빠졌다(HumanEval GitHub 소스: full 3.7 vs first chunk 30.5). — [CodeRAG-Bench (arXiv 2406.14497v2)](https://arxiv.org/html/2406.14497v2)
- SWE-bench BM25: 컨텍스트를 13k → 50k로 늘리자 oracle 파일 recall(all)은 26.09 → 45.90으로 올랐지만 해결률은 떨어졌다(Claude 2: 1.96 → 1.22). 즉 recall 증가가 다운스트림 개선으로 이어지지 않은 1차 사례이다. — [SWE-bench (arXiv 2310.06770)](https://arxiv.org/html/2310.06770)
- 청크 단위: cAST(AST 기반 분할·병합)는 고정 크기 청크 대비 RepoEval Recall@5를 +1.8–4.3점, Pass@1을 +4.0–6.7점 올렸다. SWE-bench Lite에서는 Recall@5 +0.7–1.1, Pass@1 −1.3–+2.7로 효과가 작고 섞여 있었다. — [cAST (arXiv 2506.15655, EMNLP 2025 Findings)](https://arxiv.org/html/2506.15655v1)
- 적응형 예산: Adaptive-k는 정렬된 유사도 점수에서 가장 큰 낙차 지점을 k로 정한다(+5 buffer). HELMET factoid QA(GPT-4o)에서 평균 73.33으로 full context(50.33)보다 높았고 입력 토큰은 99.25% 적었다(약 934 vs 110,336). 그러나 사후에 고른 best fixed-k(78.00)보다는 낮았다. HoloBench에서도 best fixed-k보다 낮았다. — [Adaptive-k (arXiv 2506.08479, EMNLP 2025)](https://arxiv.org/html/2506.08479)
- Cluster-based Adaptive Retrieval(CAR)은 유사도 분포의 전이점으로 문서 수를 정하며, 토큰 60% 감소, 지연 22% 감소, 환각 10% 감소를 자체 보고한다(검증 안 됨). — [CAR (arXiv 2511.14769)](https://arxiv.org/abs/2511.14769)
- Sourcegraph는 컨텍스트 엔진을 recall 지향 retrieval(키워드 Zoekt, 임베딩, 그래프 의존 탐색, 로컬 컨텍스트)과 precision 지향 ranking(transformer encoder pointwise 점수)의 2단계로 설명한다. 최종 선택은 토큰 예산 안의 knapsack 문제로 보며 "ordering matters less than selection"이라고 정리한다. 평가는 context 선택 품질과 최종 응답 품질을 분리해 측정하라고 권한다. — [Sourcegraph: Lessons from building AI coding assistants](https://sourcegraph.com/blog/lessons-from-building-ai-coding-assistants-context-retrieval-and-evaluation)
- Cody는 상위 랭크 snippet을 N에 도달할 때까지 순서대로 채우며, N은 고정이 아니라 "a function of the length of each snippet"이다. — [Sourcegraph: How Cody understands your codebase](https://sourcegraph.com/blog/how-cody-understands-your-codebase)
- Continue는 vector DB에서 큰 후보 풀(`nRetrieve`)을 가져온 뒤 reranker로 최종 `nFinal`개를 고르는 2단계를 권장한다. — [Continue docs: Rerank role](https://docs.continue.dev/customize/model-roles/reranking); [Continue: custom code RAG](https://docs.continue.dev/guides/custom-code-rag)

### Inferences
- recall이 0.947인 현재 상태에서 bundle을 더 키우면 SWE-bench(13k→50k)나 Long-Context-meets-RAG처럼 hard negative가 늘어 기획서 품질이 떨어질 위험이 있다. 순서는 이렇게 권한다. (1) bundle precision과 gold 파일당 차지 바이트를 측정한다. (2) 고정 40/32KB 대신 RRF 점수 낙차 기반 적응형 컷(Adaptive-k류)으로 바꿔 "관련 파일이 적으면 작게, 많으면 크게" 구성한다. 상한은 유지한다. (3) 다운스트림 기획서 품질과 함께 비교한다.
- 32KB 예산 안에서 커버 파일 수를 늘리는 저비용 수단은 이렇다. 한 파일의 여러 snippet을 병합·중복 제거한다. 파일당 snippet 수를 제한한다. LLM pick으로 들어온 파일은 본문 대신 skeleton(시그니처) 형태로 넣는다(Agentless에서 skeleton이 전체 파일보다 나았다는 결과를 근거로 한 추정).
- 순서 효과: 최고 점수 근거를 앞과 끝에 두는 reordering은 비용이 거의 없다. Long-Context-meets-RAG에서는 passage가 많을 때만 이득이 있었고, Chroma에서는 위치 효과가 약했다. 따라서 기대 효과는 작고 실험으로 확인해야 한다.

### Gaps
- 기획 문서(자연어 설계 문서) 생성에서 코드 근거의 precision/노이즈 효과를 측정한 연구는 찾지 못했다. 근거는 코드 생성·QA 과제에서 외삽한 것이다.
- Lost in the Middle의 정확한 수치(20 문서에서 위치별 정확도, closed-book 비교)는 PDF 본문을 읽지 못해 확인하지 못했다.
- 한국어 요청 → 영어/중국어 식별자 코드 검색에서 노이즈가 미치는 영향에 대한 자료는 찾지 못했다.

## 4. 제품별 대형 저장소 인덱싱 방식(공개 문서 기준)

### Takeaway
상용 도구는 모두 "전체 저장소를 값싸게 색인하고(파일 수 cap을 두지 않음), 요청 시 검색으로 소수 근거를 고르는" 구조이다. 색인 방식은 다르다. Cursor와 Augment는 임베딩, Sourcegraph는 키워드 검색 엔진(BM25 변형, 임베딩 폐기), Greptile은 코드 그래프, Copilot은 원격 인덱스 + grep 계열 도구를 쓴다. 공통 추세는 에이전트가 grep·파일명·심볼 도구로 여러 번 탐색하는 방향이며, 임베딩 검색의 추가 가치는 축소되거나 논쟁 중이다. 제시된 수치 대부분은 벤더 자체 보고이다.

### Cited Findings
- Cursor(공식 블로그): 파일·폴더 해시로 Merkle tree를 만들어 변경된 가지만 동기화한다. 50,000 파일 워크스페이스에서 파일명과 SHA-256 해시만으로 약 3.2MB이다. 변경 파일은 syntactic chunk로 나눠 임베딩하고 chunk 내용 기준으로 캐시한다. 같은 조직 내 클론은 평균 92% 유사해서 팀원 인덱스를 simhash로 찾아 재사용한다. 수만 파일 저장소의 인덱싱은 몇 시간이 걸릴 수 있고, 약 80%가 끝나야 semantic search를 쓸 수 있었다. 재사용 후 time-to-first-query는 중앙값 7.87s → 525ms, p99 4.03h → 21s였다(자체 보고). — [Cursor: Securely indexing large codebases](https://cursor.com/blog/secure-codebase-indexing)
- Cursor(2025-11, 자체 평가): grep에 semantic search를 더하면 Cursor Context Bench 정답률이 평균 12.5%(모델별 6.5–23.5%) 올랐다. 온라인 A/B에서 code retention은 전체 +0.3%, 1,000+ 파일 코드베이스 +2.6%였다. semantic search가 없을 때 불만족 후속 요청이 2.2% 많았다. grep과 함께 쓰는 것이 최선이라고 권한다. — [Cursor: Improving agent with semantic search](https://cursor.com/blog/semsearch)
- 반대 증거(제3자, 미검증): 한 개인 블로그는 Cursor가 2026-08에 semantic search 경로를 제거했다고 주장한다. 근거는 Cursor 직원의 커뮤니티 포럼 글("models got very good at grep / indexed search")이다. 저자 자체 실험(32 과제, 214 run, Claude Opus 5)에서는 grep과 코드 인덱스의 차이가 나오지 않았다고 한다. Cursor 공식 문서로는 확인하지 못했다. — [dikrana.dev: Is Your Code Context Good?](https://dikrana.dev/blog/code-context-benchmarks-cant-tell/)
- Sourcegraph Cody(공식 블로그): 이전에는 OpenAI ada-002 임베딩을 썼지만 제3자 전송, 관리 부담, 10만+ 저장소 규모에서의 비용 때문에 Sourcegraph 자체 검색으로 바꿨다. 질의를 토큰화하고 BM25 변형과 기타 신호로 순위를 매긴 뒤 모든 provider 결과를 하나의 전역 순위로 합친다. 요청당 최대 10개 저장소를 선택한다. — [Sourcegraph: How Cody understands your codebase](https://sourcegraph.com/blog/how-cody-understands-your-codebase); [Sourcegraph: remote repository context](https://sourcegraph.com/blog/how-cody-provides-remote-repository-context)
- GitHub Copilot(공식 문서): GitHub.com / GHE Cloud 저장소는 원격 인덱스를 쓴다. 수십만 파일 저장소는 인덱싱에 시간이 걸릴 수 있다. 그 밖의 워크스페이스는 external ingest를 쓴다. 인덱스가 없어도 grep, 파일 검색, usages 같은 도구로 동작한다. 2025-03 changelog는 인덱싱이 약 5분에서 보통 수 초(최대 60초)로 줄었다고 밝힌다. 2,500 파일 초과 시 local basic index를 쓴다는 설명은 이전 문서와 2차 자료에만 있고 현재 공식 페이지에서는 확인되지 않는다. — [VS Code: workspace context](https://code.visualstudio.com/docs/agents/reference/workspace-context); [GitHub Changelog 2025-03-12](https://blog.github.com/changelog/2025-03-12-instant-semantic-code-search-indexing-now-generally-available-for-github-copilot/)
- Augment(공식 블로그, 대부분 자체 주장): 사용자별 실시간 인덱스(변경 후 수 초 내 반영이 목표), 초당 수천 파일 인덱싱, 100k+ 파일 대량 업로드, 대형 코드베이스 임베딩 약 10GB, 범용 임베딩 대신 "helpfulness" 기준으로 학습한 자체 context model. 독립 벤치마크는 없다. — [Augment: A real-time index for your codebase](https://www.augmentcode.com/blog/a-real-time-index-for-your-codebase-secure-personal-scalable)
- Greptile(공식 문서): 모든 파일을 파싱해 디렉터리·파일·함수·클래스·변수 엔티티와 호출·import·변수 사용 관계로 저장소 전체 그래프를 만든다. 리뷰 시 변경 함수의 호출 대상, 호출자, 유사 함수를 질의한다. 규모, 시간, 정확도 수치는 공개하지 않았다. — [Greptile docs: Graph-based codebase context](https://www.greptile.com/docs/how-greptile-works/graph-based-codebase-context)
- Continue: `@Codebase`(임베딩 + rerank, `nRetrieve`/`nFinal`)는 deprecated로 표시되어 있다. — [Continue docs: @Codebase (Deprecated)](https://docs.continue.dev/reference/deprecated-codebase)
- Aider: 저장소 전체 tree-sitter repo map(기본 1k tokens)을 매 요청에 보내고, LLM이 필요한 파일을 요청하게 한다. 파일 수 cap 대신 token budget으로 자른다. — [aider docs: repomap](https://aider.chat/docs/repomap.html)

### Inferences
- 공개 자료가 있는 제품 가운데 고정 파일 수 cap으로 저장소 일부를 아예 버리는 사례는 없다. 모두 "전체를 값싸게 색인하고, 비싼 처리는 질의 시 소수에만" 하는 구조이다. 현재 시스템의 360 cap은 비싼 분석(임베딩 + 그래프 + 분석) 비용 문제이므로, 저렴한 층(경로·심볼·키워드 인덱스)을 저장소 전체로 넓히는 것이 업계 관행과 맞다.
- 임베딩 증분 갱신 비용이 문제라면 Cursor식 content-hash 캐시(Merkle/chunk hash)가 재분석 비용을 줄이는 표준 기법이다.
- 벤더 간에 임베딩 검색의 가치가 엇갈린다(Cursor +12.5% vs Sourcegraph 폐기, 제거설). 이는 현재 시스템에서 임베딩 모델 교체가 효과 없었다는 관찰과도 맞는다. 투자 우선순위는 임베딩보다 키워드/심볼 + LLM 선택 쪽이 근거가 있다(추정).

### Gaps
- Cursor의 semantic search 제거 여부는 공식 문서로 확인하지 못했다.
- 제품별 검색 recall과 precision을 동일 조건에서 비교한 독립 벤치마크는 찾지 못했다. 수치 대부분이 자체 보고이다.
- Copilot의 "2,500 파일 초과 시 local basic index" 같은 파일 수 기준은 현재 공식 문서에서 확인하지 못했다.
