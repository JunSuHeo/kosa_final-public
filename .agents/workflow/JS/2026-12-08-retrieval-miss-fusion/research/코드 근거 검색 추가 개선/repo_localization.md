# 저장소 수준 코드 검색·파일 국소화(file localization) 최신 기법 조사 (2023–2026)

> 범위: LLM + 검색 + 코드 그래프를 결합한 파일 수준 국소화 기법. 수치는 모두 원 논문/공식 저장소에서 WebFetch로 확인한 값이며, 벤치마크·모델을 함께 적었다. 확인하지 못한 2차 요약 수치는 Gaps에 따로 두었다.
> 공통 주의: (1) SWE-bench Lite는 대부분 정답 파일이 1개라 file-level Acc@k ≈ recall@k다(GraphLocator 논문도 Lite에서 SL=REC라고 명시). 여러 정답 파일이 있는 우리 평가(번들 recall)와 직접 비교하면 안 된다. (2) 같은 시스템도 논문마다 재현 수치가 크게 다르다(예: Agentless file Acc@1이 논문에 따라 67.15%~80%). (3) 모든 벤치마크는 영어 이슈 + Python 위주다. 한국어 요청에 대한 근거는 찾지 못했다.

## 1. 주요 시스템은 파일을 어떻게 국소화하며, 어느 단계가 recall을 가장 많이 올렸나

### Takeaway
"LLM이 경로 목록/트리를 보고 고르기"만으로도 강력하지만(Agentless 78.67%), 가장 일관된 추가 이득은 (a) LLM 선택 + 임베딩 검색의 결합(+3pp), (b) LLM 선택 파일에서 import 그래프 1-hop 확장 후 LLM 재선택(CoSIL, 제거 시 file Top-1 -7.3pp), (c) 검색 후보를 LLM이 내용까지 보고 재정렬(SweRank류 reranker, GPT-4.1 reranker Acc@5 97.08%), (d) 키워드/엔티티 검색 도구 자체(LocAgent에서 SearchEntity 제거 시 Acc@5 -19.34pp)였다. 그래프 순회 도구만의 기여는 작았다(LocAgent에서 -2.19pp).

### Cited Findings
**Agentless (2024, 비에이전트 계층형)**
- 단계: 저장소를 트리 형태 "repository structure format"으로 LLM에 주고 의심 파일 top-N 선택 → 별도로 LLM이 "무관한 폴더"를 나열해 제거한 뒤 나머지를 청크 임베딩(text-embedding-3-small, 512 chunk) 검색 → 두 결과를 결합해 top 3 파일. GPT-4o(2024-05-13), greedy. — [Agentless](https://arxiv.org/html/2407.01489)
- SWE-bench Lite 정답 파일 포함률(Table 2): prompting 단독 78.67%($0.02), 임베딩(폴더 필터 없음) 67.67%($0.05), 임베딩(폴더 필터) 70.33%($0.04), 결합 81.67%($0.06). 저자: 두 방식이 "서로 다른 관련 파일을 찾아 보완". — [Agentless](https://arxiv.org/html/2407.01489)
- 공식 스크립트: `combine.py --top_n 3`로 LLM 예측과 검색 결과를 병합; 파일 단계에는 `--num_samples` 없음(샘플링은 라인 단계에서 `--temperature 0.8 --num_samples 4`). — [Agentless README_swebench](https://github.com/OpenAutoCoder/Agentless/blob/main/README_swebench.md)

**LocAgent (ACL 2025, 그래프 기반 에이전트)**
- SWE-Bench-Lite(274건) file Acc@1/3/5: LocAgent Claude-3.5 77.74/91.97/94.16, LocAgent Qwen2.5-32B(ft) 75.91/90.51/92.70, Agentless Claude-3.5 72.63/79.20/79.56, MoatlessTools Claude-3.5 72.63/85.77/86.13, SWE-agent Claude-3.5 77.37/87.23/90.15, OpenHands Claude-3.5 76.28/89.78/90.15, CodeRankEmbed(임베딩 단독) 52.55/77.74/84.67, BM25 38.69/51.82/61.68. — [LocAgent](https://arxiv.org/html/2503.09089)
- Loc-Bench file Acc@5/@10: LocAgent Claude-3.5 83.39/86.07, CodeRankEmbed 74.29/80.89, Agentless Claude-3.5 67.50/67.50. — [LocAgent](https://arxiv.org/html/2503.09089)
- 절제(Qwen2.5-7B ft, Lite file Acc@5, 전체 88.32): w/o SearchEntity 68.98(-19.34), w/o BM25 index 75.18, w/o TraverseGraph 86.13, contain 관계만 86.50, 1-hop만 86.86, w/o RetrieveEntity 87.59. — [LocAgent](https://arxiv.org/html/2503.09089)
- 비용/건: LocAgent Claude-3.5 $0.66(7 rounds), Qwen2.5-7B(ft) $0.05, MoatlessTools $0.46, OpenHands ~$0.8. — [LocAgent](https://arxiv.org/html/2503.09089)

**CoSIL (2025, 학습 없는 LLM 주도 그래프 탐색)**
- LLM이 먼저 고른 파일들의 import 문을 파싱해 1차 module 부분그래프를 만들고, LLM이 이 부분그래프 + 저장소 트리를 보고 파일을 재선택·재정렬. 함수 단계에서는 pruner agent가 후보별 boolean으로 거르고 거부된 노드는 이웃 확장 안 함. — [CoSIL](https://arxiv.org/html/2503.22424v2)
- file Top-1/Top-5(Qwen2.5-Coder-32B): Lite 0.613/0.837, Verified 0.640/0.864. 동일 32B에서 LocAgent가 Top-1은 더 높음(Lite 0.647, Verified 0.686), CoSIL은 6개 설정 모두에서 Top-5 최고. — [CoSIL](https://arxiv.org/html/2503.22424v2)
- 절제(32B, Lite): module call graph 제거 시 file Top-1 0.613→0.540, reflective alignment 제거 시 0.577. — [CoSIL](https://arxiv.org/html/2503.22424v2)
- 비용(50건 mini subset): DeepSeek-v3 0.07M 토큰 $0.022, GPT-4o 0.14M 토큰 $0.341. — [CoSIL](https://arxiv.org/html/2503.22424v2)

**OrcaLoca (ICML 2025)**
- 우선순위 스케줄링, action decomposition + relevance scoring, distance-aware context pruning. SWE-bench Lite file match 83.33%, function match 65.33% (Claude-3.5-Sonnet, temp 0.1). 비교: Agentless-1.5 78.67%, RepoGraph(GPT-4o) 70.33%, SWE-agent 71.67%. 검색 비용 ~$0.87/건. 절제(SWE-bench Common 93건, function match)에서 각 구성요소 제거 시 3.22~5.37pp 하락. — [OrcaLoca](https://arxiv.org/html/2502.00350)

**RepoGraph (ICLR 2025)**
- 라인 수준 def/ref 그래프에서 검색어(핵심 함수/클래스) 중심 k-hop ego-graph(k=1,2)를 텍스트로 평탄화해 Agentless 각 단계 프롬프트에 삽입. Lite(GPT-4o): file-level 68.7→74.3(+5.6), 해결률 27.33→29.67, 비용 $0.34→$0.39. — [RepoGraph](https://arxiv.org/html/2410.14684v1)

**SWE-Fixer (ACL Findings 2025)**
- BM25 top-30 → 파인튜닝 7B가 파일 skeleton(메서드 시그니처 + 함수 처음/마지막 5줄)을 보고 선택. Lite에서 BM25 top-3 recall 56.7, top-30 recall 86.7; 파인튜닝 retriever P/R 69.4/69.7. — [SWE-Fixer](https://arxiv.org/html/2501.05040v2)

**CodeMonkeys (2025)**
- Qwen2.5-Coder-32B가 모든 비테스트 Python 파일을 읽고 관련성+요약 → Claude 3.5 Sonnet이 파일명·요약·토큰 수만 보고 순위; 3개 completion의 순위를 평균. 128k 컨텍스트에서 92.6% 인스턴스가 정답 파일 포함, 평균 74,570 토큰(50.5배 축소). 관련성 스캔 비용 $334.02(전체의 14.6%), 랭킹 $19.92(0.9%). — [CodeMonkeys](https://arxiv.org/html/2501.14723v2)

**SweRank (2025, 검색기+LLM 재정렬)**
- Lite file Acc@1/3/5: SweRankEmbed-Large(검색기 단독) 72.63/91.24/94.16, SweRankLLM-Large(32B reranker) 83.21/94.89/95.99, GPT-4.1 reranker 82.12/95.62/97.08. LocBench Acc@5/10: SweRankLLM-Large 86.61/89.82, GPT-4.1 85.89/88.75, LocAgent Claude-3.5 83.39/86.07. 비용: SweRankLLM 7B $0.011, 32B $0.015 vs LocAgent $0.66. — [SweRank](https://arxiv.org/html/2505.07849)

**BugCerberus (2025)**
- file/function/statement 3단계 각각 맞춤 LLM(파인튜닝)으로 계층 탐색. 초록에는 statement-level Top-N 개선(16.5%/5.4%/10.2%/23.1%)과 Agentless 수정률 17.4% 향상만 있고 file-level 수치는 없음. — [BugCerberus abstract](https://arxiv.org/abs/2502.15292)

**최근(2025H2–2026) 시스템**
- GraphLocator(Claude-3.5): 증상 정점 검색(최대 5회) → 우선순위 큐로 인과 그래프 확장(최대 20턴). file-level REC/PRE/F1 Lite 89.33/45.81/55.17 vs Agentless 80.00/26.67/40.00, LocAgent 84.33/29.79/41.15, CoSIL 82.33/16.91/28.03. 비용(Claude-3.5) GraphLocator $0.57, Agentless $0.19, CoSIL $0.06, LocAgent $0.74. — [GraphLocator](https://arxiv.org/html/2512.22469v1)
- LARGER(GPT-5.2): 에이전트의 lexical 검색 매치를 그래프 노드에 정렬한 앵커에서만 확장(edge confidence ≥ θ=0.5, 앵커당 최대 k=10). file Acc@5 LocBench 87.0~89.1 vs Codex 74.1, Agentless 68.9, CoSIL 68.2, LocAgent 65.3. 건당 60~100초, $0.44~0.56. — [LARGER](https://arxiv.org/html/2605.16352)
- RepoNav: 동일 dense 검색 결과(CodeRankEmbed 80청크)를 파일 단위로 집계해 상위 5개 파일 scaffold 제공. LocBench file Acc@5 7개 모델 평균 0.774 vs snippet 0.753; 토큰 62.4k vs 31.7k, 25.3s vs 15.5s. — [RepoNav](https://arxiv.org/html/2609.08355)
- SHERLOC: ~30B 추론 LLM + 소형 도구, Lite accuracy@1 84.33%, Verified recall@1 81.27%(초록 기준, file-level 여부 초록에 미명시). — [SHERLOC](https://arxiv.org/abs/2606.24820)

### Inferences
- 우리 구조(LLM pick + 벡터/키워드/그래프 RRF)는 이미 Agentless의 "prompt + embedding 결합"과 같은 계열이며, 우리 측정(LLM 단독 0.872 → 결합 0.947)도 Agentless(78.67 → 81.67)와 같은 방향의 보완 효과다.
- 공개 결과에서 큰 추가 이득은 "LLM이 후보의 내용/요약/skeleton을 보고 재판단"하는 단계(SweRank reranker, SWE-Fixer skeleton, CodeMonkeys 요약 랭킹, CoSIL 재선택)에서 나왔다. 경로만 보는 1회 선택 이후의 다음 레버는 "상위 후보의 skeleton을 보여주고 재정렬/추가 선택"일 가능성이 높다.
- 그래프 순회 자체는 키워드/엔티티 검색보다 기여가 작았다(LocAgent 절제). 그래프는 "시드에서 짧게 확장 + LLM 필터"로 쓸 때 효과가 보고됐다(CoSIL, LARGER).

### Gaps
- BugCerberus의 file-level 수치, 모델, 비용은 초록에서 확인 불가(본문 미확인).
- 검색 스니펫에만 있던 수치(GenLoc Acc@1 60.67 vs CoSIL 52.67 vs LocAgent 28.33, BLAgent 표의 Agentless 0.715 등)는 원문 미확인이라 결론에 쓰지 않음.
- CodeRAG(2504.10046)는 코드 생성(DevEval)용 bigraph 검색이며 파일 국소화 recall 수치는 확인하지 못함.

## 2. LLM이 고른 시드 파일을 의존성/호출 그래프 이웃으로 확장하는 근거와 노이즈 제어

### Takeaway
근거는 있다. CoSIL은 "LLM 선택 파일의 import 1-hop 부분그래프를 LLM에게 다시 보여주고 재선택"하는 방식으로 file Top-1을 0.540→0.613(Qwen2.5-Coder-32B, Lite)으로 올렸다. 다만 이웃을 그대로 번들에 넣은 사례는 없고, 모든 성공 사례가 LLM 필터·신뢰도 임계·hop 제한 중 하나로 노이즈를 통제했다. 무제한 확장은 precision을 크게 떨어뜨린다(CoSIL file precision 16.91% vs GraphLocator 45.81%).

### Cited Findings
- CoSIL: LLM이 먼저 고른 파일 → import 파싱 1차 module 부분그래프 → LLM이 재선택·재정렬. 제거 시 file Top-1 0.613→0.540(-11.9% 상대). 함수 단계 pruner agent는 거부 노드의 이웃을 확장하지 않음(제거 시 function Top-1 0.433→0.413). — [CoSIL](https://arxiv.org/html/2503.22424v2)
- LocAgent: 그래프 순회 hop을 1로 제한해도 Acc@5 88.32→86.86, 순회 도구 제거 시 86.13 — 다중 hop 순회의 한계 이득은 작음. — [LocAgent](https://arxiv.org/html/2503.09089)
- RepoGraph: 검색어 중심 1~2 hop ego-graph를 컨텍스트로 추가해 file-level 68.7→74.3(GPT-4o, Lite), 토큰 42,376→47,323. — [RepoGraph](https://arxiv.org/html/2410.14684v1)
- LARGER: 고정밀 lexical 매치를 앵커로, edge confidence θ=0.5 이상, 앵커당 최대 10개 이웃만 유지("confidence-filtered local neighborhoods"). — [LARGER](https://arxiv.org/html/2605.16352)
- GraphLocator: 우선순위 큐 + 방문 집합 + 현재 인과 그래프를 LLM에 보여 "인과적으로 그럴듯한" 이웃만 추가. 절제(function F1, Claude-3.5): 전체 30.91, 우선순위 큐 제거 29.54, CIG 안내 제거 21.50. file-level precision: GraphLocator 45.81% vs CoSIL 16.91%, Agentless 26.67% (Lite). — [GraphLocator](https://arxiv.org/html/2512.22469v1)
- OrcaLoca: distance-aware context pruning 제거 시 function match 76.34→72.04 (SWE-bench Common 93건). — [OrcaLoca](https://arxiv.org/html/2502.00350)

### Inferences
- 우리 번들(약 15파일 상한)에 적용할 때 가장 근거가 강한 형태는 "LLM pick 상위 파일의 import/호출 1-hop 이웃을 후보로 만들고, 이를 그대로 넣지 말고 (a) 낮은 RRF 가중치로 투표하거나 (b) 같은 LLM 호출 안에서 재선택"하는 방식이다.
- 번들 용량이 고정이므로 이웃 확장은 recall을 올리는 동시에 다른 정답 파일을 밀어낼 수 있다. precision/노이즈를 함께 측정해야 한다(현재 미측정 항목과 일치).
- 연결도가 높은 공용 파일(utils, config, base 클래스)이 이웃으로 과다 유입될 위험이 있다. 공개 논문들이 hop 1, 앵커당 상한, LLM 필터를 쓰는 이유와 같다(이 부분은 추론).

### Gaps
- "LLM 시드 → 그래프 이웃 확장"을 경로 목록만 보는 LLM pick에 붙여 측정한 연구는 찾지 못함(CoSIL은 LLM이 트리를 보고 고른 파일에서 시작).
- 확장으로 인한 번들 precision 변화를 고정 예산(top-15 등)에서 보고한 사례 없음.

## 3. 다중 샘플 / self-consistency / 앙상블의 이득과 분산

### Takeaway
파일 국소화에서 self-consistency 투표를 정면으로 평가한 논문은 찾지 못했다. 확인된 사실은 (a) 샘플 union은 match rate를 올리고 precision을 내린다(OrcaLoca의 Agentless-1.5 분석), (b) CodeMonkeys는 랭킹에 3개 completion의 순위 평균을 쓴다, (c) 실행 간 분산은 방법에 따라 매우 크다(±0.026 ~ ±0.202 F1).

### Cited Findings
- Agentless-1.5 다중 샘플 집계: Union of Locs function match rate 58.67% / precision 29.01%, Mean of Locs 47.33% / 33.72%(표 일부 판독 불확실). — [OrcaLoca](https://arxiv.org/html/2502.00350)
- Agentless 공식 파이프라인은 파일 단계에서 샘플링하지 않고, 라인 단계에서만 temp 0.8, 4 샘플. — [Agentless README](https://github.com/OpenAutoCoder/Agentless/blob/main/README_swebench.md)
- CodeMonkeys: Claude 3.5 Sonnet 랭킹 3회 생성 후 파일별 순위 평균. 랭킹 단계 비용은 전체의 0.9%($19.92). 샘플 수별 절제는 확인하지 못함. — [CodeMonkeys](https://arxiv.org/html/2501.14723v2)
- 다중 파일 국소화(SWE-bench Pro Ansible, 19건): union은 recall↑ precision↓, intersection은 precision 최고·recall 낮음. 실행 간 분산: 도메인 에이전트(Haiku) micro-F1 0.447 ± 0.026(n=5), Sonnet plain LLM 0.467 ± 0.028(n=3), Haiku hinted RLM 0.151 ± 0.202(n=3) (95% t-CI). Sonnet plain LLM은 F1 최고지만 파일을 적게 예측해 전체 정답 회수는 19건 중 4건. 투표/temperature 샘플링은 평가 안 함. — [Exploration Structure](https://arxiv.org/html/2606.11976v1)
- 경로 전용 7B 국소화기(코드 없음) 3 seed: Lite Recall@1 53.00 ± 0.88. — [What File-Level Hits Hide](https://arxiv.org/html/2611.38872)

### Inferences
- 우리 시스템은 번들 recall(상한 내 포함 여부)이 지표이므로 union/빈도 가중 투표가 맞는 집계다. 2~3회 샘플의 등장 빈도를 RRF 가중치로 쓰면 recall↑, 1회 등장 파일은 낮은 가중으로 노이즈 억제가 가능하다(추론).
- 실행 간 분산이 큰 방법과 작은 방법이 공존하므로, 현재 LLM pick 0.947의 분산은 직접 측정해야 한다(같은 split, 3~5회 반복).

### Gaps
- 파일 수준 self-consistency(k샘플 다수결)의 recall 향상폭과 비용을 SWE-bench에서 정량화한 1차 출처 없음.
- 상업 LLM의 temperature 0 반복 호출 비결정성 수치는 이번 조사에서 확인하지 못함.

## 4. 단일 호출·저지연(≤20s)·추가 호출 1회 예산에 맞는 기법

### Takeaway
에이전트형(LocAgent, OrcaLoca, LARGER, GraphLocator)은 건당 수십~수백 초, $0.4~1이라 예산 밖이다. 예산 안에 드는 것은 (1) 검색/LLM 결합(Agentless 결합, $0.06), (2) 그래프 1-hop 이웃 + LLM 1회 재선택(CoSIL 파일 단계와 유사), (3) 상위 후보의 skeleton/짧은 미리보기를 보고 하는 LLM 1회 재정렬(SweRank/SACL 계열), (4) 경로 의존 위험을 줄이는 코드 미리보기 제공이다.

### Cited Findings
- 지연·비용: Agentless 39.3~48.5s, 17.8~26.3K 토큰; CoSIL 109.7~151.9s; LocAgent 263.4~623.6s; LARGER 60~100s (GPT-5.2, LocBench/MuLocBench). — [LARGER](https://arxiv.org/html/2605.16352)
- SweRank 재정렬: SweRankLLM-Small(A100 1장) 12.5s, LocAgent GPT-4o 85.3s, SweRank GPT-4o 30.2s(50건 Lite 측정; 건당인지 합계인지 원문 확인 필요). GPT-4.1을 reranker로 쓰면 Lite Acc@5 97.08. — [SweRank](https://arxiv.org/html/2505.07849)
- SACL: 검색 후보마다 LLM이 100단어 이내 기능 설명을 만들고 코드 점수와 설명 점수를 α=0.7로 혼합해 재정렬. Agentless 파일 국소화 Lite: GPT-4o-mini 70.0→78.0, GPT-4o 79.0→86.0. 리트리버가 식별자·docstring에 과의존(이름 정규화 시 GIST-large MBPP Recall@1 98.6%→9.0%). — [SACL](https://arxiv.org/html/2506.20081v1)
- 경로 전용 국소화의 취약성: Agentless(GPT-4o, 경로 우선) 첫 파일 적중 135/193→0/193(불투명 경로), 경로 전용 Qwen2.5-14B reranker Recall@1 55.67%→0.33%(PathSwap), 코드 미리보기 버전은 57.00%→39.67%, Moatless(반복 코드 검색) 143→131(-6.2pp). — [What File-Level Hits Hide](https://arxiv.org/html/2611.38872)
- skeleton 입력: SWE-Fixer는 메서드 시그니처 + 함수 처음/마지막 5줄로 컨텍스트를 줄여 7B가 BM25 30개 중 선택. — [SWE-Fixer](https://arxiv.org/html/2501.05040v2)
- 요약 기반 랭킹: CodeMonkeys는 파일명+요약+토큰 수로 랭킹(요약 생성은 로컬 32B 전수 스캔, 전체 비용의 14.6%). — [CodeMonkeys](https://arxiv.org/html/2501.14723v2)
- 파일 중심 scaffold(RepoNav): 같은 dense 검색 결과를 파일 단위로 묶어 file Acc@5 평균 +2.1pp, 대신 지연 15.5s→25.3s. — [RepoNav](https://arxiv.org/html/2609.08355)

### Inferences
- 현재 LLM pick은 경로만 보므로 "경로 이름이 의미를 드러내지 않는 파일"에 약할 가능성이 크다(위 PathSwap 결과). 추가 호출 1회를 쓴다면 "1차 RRF 상위 N(예: 30) 파일의 skeleton(시그니처 위주) + LLM pick 결과 + 그 1-hop import 이웃"을 한 프롬프트로 주고 최종 선택/재정렬하게 하는 형태가 근거(SweRank, SWE-Fixer, CoSIL)와 예산 둘 다에 가장 잘 맞는다.
- 우리가 실패한 "feature card를 별도 투표로 추가"는 SACL/CodeMonkeys와 다르다: 공개 사례는 요약을 독립 투표가 아니라 재정렬 입력이나 원 점수와의 혼합(α=0.7)으로 썼다. 같은 요약을 reranker 입력으로 다시 쓰는 방안은 별도로 검증할 가치가 있다(추론).
- 분석 상한(360 파일) 밖의 파일은 어떤 재정렬로도 회수되지 않는다. Agentless의 "LLM이 무관 폴더를 먼저 제외" 단계(임베딩 70.33 vs 67.67, 비용도 감소)는 상한을 줄이는 것이 아니라 상한 안을 채우는 기준으로 쓸 수 있다(추론).
- 다중 샘플은 호출 수를 늘리므로 "추가 1회" 예산에서는 같은 호출에서 순위 목록을 받아 순위를 가중치로 쓰는 편이 현실적이다.

### Gaps
- 한국어(비영어) 요청 → 영어/중국어 식별자 코드 국소화에 대한 공개 평가는 찾지 못함. "Small Agents with Semantic Search: Efficient Multilingual Code Localization"의 multilingual은 프로그래밍 언어를 뜻함. — [arXiv 2610.05099](https://arxiv.org/abs/2610.05099)
- 이 기법들이 다운스트림 문서(기획서) 품질에 미치는 영향을 측정한 연구는 없음. 대부분 resolve rate로만 다운스트림을 측정(RepoGraph +2.34pp, OrcaLoca +6.33pp 등).
- 상업 LLM 1회 재정렬 호출의 지연 시간을 ≤20s 기준으로 보고한 1차 수치는 SweRank 외에는 확인하지 못함.
