# 현재 최선 검색(hybrid + LLM 투표, 제품 경로 측정)이 아직 놓치는 정답 파일 분석

분석 범위: 저장된 평가 결과만 읽기 전용으로 다시 집계했다. 유료 호출·DB·Docker 실행 없음. 집계 스크립트는 세션 scratchpad(/private/tmp/claude-501/s/832470765279/scratchpad/miss.py, ana.py, insp2.py, insp3.py, cap.py, cap2.py, var.py)에 있다.

사용한 데이터:
- 골든셋 476개: [golden_v3_reviewed.json](../../../../../../PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json)
- LLM 선택(제품과 같은 manifest 목록, 2026-12-08 호출): [llm-vote-product-list-2026-12-08.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)
- LLM 선택(첫 호출, git 분석 경로 목록, 2026-12-07): [llm-file-pick-2026-12-07.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-file-pick-2026-12-07.json)
- 케이스별 evaluate 결과(제품 경로 재측정, hybrid_tests + llm_vote_w2): [/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json) — **저장소 밖, 이전 세션 scratchpad에만 있음(재부팅 시 사라질 수 있음)**
- 같은 인덱스의 keyword/vector 단독 결과: [/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/final/result-2026-12-07T120632+0000.json](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/final/result-2026-12-07T120632+0000.json) (scratchpad)
- 분석 manifest(대상별 360개 이하): [/private/tmp/claude-501/s/382839867221/scratchpad/gv3/manifest-files.json](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/manifest-files.json) (scratchpad), 고정 커밋 clone [/private/tmp/claude-501/s/382839867221/scratchpad/gv3/repos/mes](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/repos/mes)
- 제품 코드: [repositories.py](../../../../../../PRJ/backend/app/repositories.py) (\`inspect_tree\`, \`take_evidence\`, \`fuse\`, \`planning_picks\`, \`hybrid_evidence\`, \`planning_context\`), 평가 코드 [evaluate.py](../../../../../../PRJ/scripts/knowledge_retrieval/evaluate.py), [tune_report.py](../../../../../../PRJ/scripts/knowledge_retrieval/tune_report.py)

## 1. LLM 투표 전략이 놓친 정답 파일은 어떤 경우인가 (후보에 없었나, 예산에서 잘렸나)

### Takeaway
476개 케이스·정답 1,389개 중 llm_vote_w2 근거 묶음이 놓친 정답은 **72개 케이스의 105개 파일**이다(확인용 split은 35케이스 52파일). 놓친 파일 신원이 확정되는 83개 중 **44개(53%)는 어떤 검색기도 찾지 못한 파일(a)**, 9개는 LLM이 골랐지만 묶음 예산에서 잘린 파일(b), 16개는 기존 hybrid 묶음에는 있었는데 LLM 선택에 밀려난 파일(b의 변형, 회귀)이다. 즉 남은 손실의 절반 이상은 "후보 생성" 문제이고, 나머지는 "융합·예산" 문제다.

### Cited Findings
- 재집계가 제품 경로 측정을 그대로 재현한다: 확인용 MES 평균 recall@bundle 0.9467, 전체 0.944, hybrid_tests 0.763 — [gptmanifest 결과](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json); 같은 값이 [llm-vote-product-list analysis.check_mes](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)에 저장돼 있다. 저장 로그의 LLM 선택과 scratchpad의 선택(gptm-picks-by-request.json)은 476개 모두 일치한다.
- 놓친 파일: 105개 / 1,389개(7.6%), 72개 케이스. 케이스당 1개 43건, 2개 25건, 3개 4건 — [gptmanifest 결과](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json)
- **저장 데이터의 한계**: evaluate.py \`score()\`는 전략마다 \`ranked[:10]\`, \`bundle_files\`, \`recall@bundle\`만 저장한다 — [evaluate.py](../../../../../../PRJ/scripts/knowledge_retrieval/evaluate.py). 근거 묶음은 13~24개 파일(15개 180건, 16개 98건, 14개 97건)이라 11위 이후 묶음 구성이 저장되지 않는다. 그래서 정답별 포함 여부는 "상위 10 + 놓친 개수"로 추론했고, **83개는 확정, 37개 후보 중 22개가 놓친 파일이지만 어느 것인지 미확정**이다.
- 확정 83개의 분류(제품 LLM 선택 목록, hybrid_tests 묶음, final 결과의 vector/keyword 상위 10 기준):
  - (a) N: LLM도 고르지 않았고, hybrid 묶음에도 없고, vector·keyword 상위 10에도 없음 — **44개**(확인용 23개)
  - (b) P: LLM이 골랐지만 묶음에서 잘림 — **9개**. 이 파일들의 LLM 순위는 7·9·13·13·16·17·17·18·19위이고, 해당 케이스의 LLM 선택 수는 16~20개, 묶음은 14~15개 파일이었다.
  - (b') H: hybrid_tests 묶음에는 있었는데 LLM 투표 뒤 빠짐 — **16개**(13개 케이스에서 vote recall < hybrid recall). 예: be-a-36, be-b-27은 hybrid 1.0 → vote 0.0
  - H?: hybrid 묶음 포함 여부 자체가 미확정 — 11개
  - V: LLM은 안 골랐지만 vector/keyword 상위 10에는 있었음 — 3개
- 미확정 후보 37개(이 중 22개가 실제 손실)의 분류: H 13, P 11, H? 7, N 6. 따라서 105개 전체의 범위는 대략 N 44~50, P 9~20, H 16~29, H? 11~18, V 3.
- 융합 구조상 LLM 선택이 묶음을 거의 독점한다: RRF_K=60, LLM_PICK_WEIGHT=2, RRF_DEPTH=20이므로 LLM 20위(2/80=0.025)가 vector 1위(1/61≈0.016)보다 점수가 높다. 근거 묶음은 40개 청크/32KB, 파일당 최대 3청크다 — [repositories.py](../../../../../../PRJ/backend/app/repositories.py) (\`fuse\`, \`take_evidence\`, 상수 467~474행)
- LLM 선택 수 분포: 0개 5건(모두 놓침 없음), 3~10개가 대부분, 14개 이상 55건 — [llm-vote-product-list](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)
- 테스트 강등(DEMOTE_TESTS)과 분석 범위 밖은 원인이 아니다: 정답에 테스트 파일 0개, 테스트를 언급한 요청 0개, 정답 중 manifest 밖 파일(\`unanalyzed\`) 0개 — [gptmanifest 결과](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json). 골든셋 설명에도 "그 대상에서 실제 분석된 파일만 쓴다"고 적혀 있다 — [golden_v3_reviewed.json](../../../../../../PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json)
- LLM 호출 간 변동: 첫 호출(2026-12-07, git 목록)과 제품 목록 호출(2026-12-08)의 manifest 안 선택 Jaccard는 0.69~0.75다. 확정 손실 83개 중 26개는 첫 호출이 골랐고, 그중 18개는 두 번째 호출이 고르지 않았다(N 9, P 8, H? 5, H 3, V 1). 두 호출은 파일 목록이 달라 순수한 반복 변동은 아니다 — [llm-file-pick-2026-12-07.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-file-pick-2026-12-07.json), [llm-vote-product-list](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)

### Inferences
- 가장 큰 덩어리(N, 약 44~50개)는 순위 조정으로 회복할 수 없다. LLM 선택을 seed로 한 그래프 이웃 확장, 같은 도메인 entity/repository 보충, 공용 파일 보충처럼 후보를 늘리는 방법이 필요하다.
- P(9~20개)와 H(16~29개)는 합쳐 25~49개로, 후보에는 있었지만 융합·예산에서 진 경우다. 가중치 2의 LLM 투표가 선택 목록 앞 13~15개로 묶음을 채우면 하위 선택과 기존 hybrid 상위 후보가 함께 밀린다. 묶음 크기 조정, LLM 선택 수 상한(예: 12) 또는 순위 감쇠, hybrid 상위 몇 개 보장 슬롯이 후보다(측정 전 추정).
- 두 번 호출한 선택의 합집합이나 다수결은 손실 일부(최대 18개 확정)를 회복할 수 있다. 다만 비용이 두 배이고 노이즈도 늘어 precision 측정이 먼저 필요하다.

### Gaps
- 놓친 파일 22개는 어느 정답인지 확정할 수 없다. 저장된 결과에 11위 이후 묶음 순위가 없기 때문이다.
- vector·keyword·graph 각 검색기의 전체 순위(상위 10 밖)와 정답의 융합 점수가 저장되지 않아 "후보였지만 낮은 순위"와 "후보 아님"을 상위 10 밖에서는 구분할 수 없다. graph 단독 순위는 아예 저장되지 않는다.
- **무료 재실행으로 채우는 방법**: evaluate.py \`score()\`에 전체 \`ranked\`(묶음 전체 경로 순서)를 저장하고, \`hybrid_evidence\`의 voting/semantic/graph/pick 순위 목록을 케이스별로 기록하게 고친 뒤 \`KNOWLEDGE_EVAL_LLM_PICKS=.../gptm-picks-by-request.json\`으로 \`--strategies hybrid_tests,llm_vote_w2\`를 다시 돌린다. 저장된 LLM 선택을 재사용하므로 유료 호출은 0이다. 다만 격리 pgvector(compose.yaml)와 로컬 Ollama embeddinggemma가 필요해서 이번 분석에서는 실행하지 않았다.
- 같은 목록으로 LLM을 반복 호출한 데이터가 없어 순수 run-to-run 변동은 측정되지 않았다(유료).

## 2. 패턴: 대상별, 정답 파일 수별, 요청 유형별, 파일 유형별

### Takeaway
손실은 **정답 파일이 많은 케이스(5개 이상), needs_graph 케이스, mes-backend, 공용·교차 파일**(global/exception의 ErrorCode, FE constants/hooks/utils, 이웃 도메인의 entity/repository)에 몰린다. mes-backend에서는 분석 manifest에 섞인 다른 하위 프로젝트(mes_dashboard 등) 파일을 LLM이 고르면서 백엔드 정답이 밀리는 사례도 있다.

### Cited Findings
- 대상별(케이스 수, vote recall, hybrid recall, 놓친 케이스, 놓친 파일): mes-backend 199 / 0.919 / 0.735 / 37 / 61; mes-fe 200 / 0.963 / 0.774 / 25 / 31; mall-tiny 38 / 0.943 / 0.771 / 6 / 9; realworld 39 / 0.977 / 0.846 / 4 / 4 — [gptmanifest 결과](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json)
- 정답 파일 수별 vote recall(hybrid): 1개 0.990(0.949), 2개 0.962(0.846), 3개 0.932(0.707), 4개 0.942(0.637), 5개 0.917(0.626), 6개 이상 0.831(0.553). 정답 5개 이상인 84개 케이스가 놓친 파일 105개 중 57개를 차지한다 — 같은 출처
- needs_graph: true 284개 0.915(놓친 파일 99개), false 192개 0.987(6개) — 같은 출처
- 요청 유형별 vote recall: bugfix 0.934, policy 0.935, change 0.953, feature 0.952(놓친 파일 21/32/23/29) — 같은 출처, request_type은 [golden_v3_reviewed.json](../../../../../../PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json)
- 파일 유형(경로 규칙으로 분류, 확정 손실/전체 정답): fe-constants 6/20(30%), fe-component 3/33, java-other 12/120(주로 global/exception), entity/domain 11/145, service 15/250, repository 8/128, config 3/42, dto 5/86, fe-page 6/195(3%), fe-hook 4/121, fe-api 1/55. 미확정 후보 37개는 entity/domain 11, repository 9에 몰린다 — 같은 출처
- 공용 디렉토리(global/, common/, constants/, utils/, hooks/, config/, types/) 파일은 정답의 13%(185/1,389)인데 확정 손실의 34%(28/83)다. 손실률은 공용 15% 대 기능 디렉토리 4.6%다 — 같은 출처
- \`global/exception\`(ErrorCode, GlobalExceptionHandler)은 정답에 22번 나오고 9번 확정 손실, 1번 미확정이다. 대부분 "저장되지 않게 막아 주세요"류 policy 요청이다(be-b-13, be-c-37, be-d-07, be-d-09, be-d-26, be-e-27 등) — 같은 출처
- 놓친 파일의 도메인(확정 83개): LLM이 고른 파일과 같은 도메인 24개, 다른 도메인 21개, 도메인 없는 공용 경로 38개. 미확정 37개는 25개가 같은 도메인이다. — 같은 출처와 [llm-vote-product-list](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)
- 다른 도메인 손실 예(N 범주): 거래처명 변경 요청에서 ShipmentOrderDetailRepository(be-b-18), 자재 재고 매입처 표시에서 PurchaseOrderDetail/Repository(be-d-30), 공지 숨김의 현장 모니터 반영에서 DashboardSupport/DashboardLogisticsService(be-c-23), 불량 유형 필터에서 production WorkResult*(be-a-36) — [golden_v3_reviewed.json](../../../../../../PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json)
- mes-backend manifest 359개 중 67개는 mes_backend 밖(mes_dashboard 19개 src, mes_op 10개, mes_fe 8개, mes_tab 3개, 설정 파일)이다. 우선순위 경로 다음에 얕은 경로부터 채우기 때문이다 — [manifest-files.json](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/manifest-files.json), [repositories.py \`inspect_tree\`](../../../../../../PRJ/backend/app/repositories.py). LLM은 mes-backend 65개 케이스에서 mes_backend 밖 파일 141개를 골랐고(mes-fe는 0개), 백엔드 정답 중 mes_dashboard는 26개 파일·15개 케이스뿐이다. be-a-36과 be-b-27은 LLM이 대시보드 파일을 앞에 두면서 hybrid 1.0 → vote 0.0이 됐다 — [llm-vote-product-list](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-vote-product-list-2026-12-08.json)

### Inferences
- 우선순위 1: 정답 5개 이상·needs_graph 요청에서 LLM 선택 주변 확장이 필요하다. 같은 도메인의 entity/repository/dto, import·호출 그래프 1-hop이 후보다. 미확정 후보의 entity·repository 집중이 이를 뒷받침한다.
- 우선순위 2: 공용 파일 보충. policy(검증) 요청에는 ErrorCode/예외 처리기, FE 정책 변경에는 constants/utils/hooks를 넣는 규칙이나 프롬프트 힌트가 필요하다. 경로만 보는 LLM이 공용 파일의 필요성을 추론하지 못하는 것으로 보인다.
- 우선순위 3: LLM 목록에서 analysis_paths 밖 하위 프로젝트 파일을 구분해 표시하거나 가중치를 낮추면 be-a-36류 회귀를 줄일 수 있다. 다만 실제 정답에도 대시보드 파일이 있어(15케이스) 완전히 빼면 손해다.
- FE 페이지·API처럼 경로 이름이 요청 어휘와 잘 맞는 파일은 이미 거의 회복됐다(fe-page 손실 3%).

### Gaps
- 파일 유형 분류는 경로 규칙 기반 추정이다(예: java-other에 global/exception 외 파일도 섞임).
- 정답 작성 방식(정답 파일을 먼저 정하고 요청 작성)이 경로만 보는 LLM에 유리할 수 있다는 주의가 [작업 README](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/README.md)에 있다. 이 편향이 손실 패턴에 주는 영향은 측정되지 않았다.
- 묶음 노이즈(precision)는 저장 데이터로 측정할 수 없다(정답 밖 파일의 관련성 판정 없음).

## 3. 360개 분석 상한 밖 파일 중 관련 있을 만한 파일 수

### Takeaway
골든셋은 분석된 파일만 정답으로 쓰고 범위 밖에서만 구현할 수 있는 케이스를 뺐으므로 상한 밖 손실은 **recall 지표에 구조적으로 보이지 않는다**. 고정 커밋 트리를 직접 세면 mes-fe에서 mes_fe 파일 491개 중 138개(소스 130개, 전부 src/app/pages의 6~7단계 깊이)가 상한 때문에 빠진다. 약 25개 화면 디렉토리가 통째로 없다. mes-backend는 상한 손실이 사실상 없다. 대신 40KB를 넘는 핵심 서비스 3개가 파일 크기 제한으로 빠진다.

### Cited Findings
- 대상별 제외 수: mes-fe·mes-backend 모두 analysis_limit 575, file_limit 6, excluded_file_type 48. realworld와 mall-tiny는 analysis_limit 0 — [gptmanifest 결과 repos](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/out/gptmanifest/result-2026-12-07T235836+0000.json). 575개 대부분은 대상 밖 하위 프로젝트다(전체 트리 991개: mes_fe 491, mes_backend 307, mes_op 91, mes_tab 56, mes_dashboard 32 등) — 고정 커밋 \`git ls-tree\`([clone](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/repos/mes))
- mes-fe: mes_fe 491개 중 manifest 353개, 밖 138개(tsx 93, ts 37, 나머지는 Docker/설정). 밖 파일 깊이는 6단계 105개, 7단계 25개다. \`inspect_tree\`가 우선순위 경로 안에서 깊이가 얕은 순으로 360개를 채우기 때문이다 — [repositories.py](../../../../../../PRJ/backend/app/repositories.py), [manifest-files.json](/private/tmp/claude-501/s/382839867221/scratchpad/gv3/manifest-files.json)
- 빠진 화면 디렉토리(파일 수): shipping/shipping-order 12, standard-info/inspection-standard 11, standard-info/item-info 11, quality/non-conformance 9, sales/order 8, shipping/shipping-plan 7, quality/incoming-inspection 6, shipping/product-inventory 6, measuring-instrument/instrument-history-management 5, quality/self-inspection 5, shipping/shipping-performance 5, standard-info/unit-price-standard 5 외 13개 디렉토리 — 같은 출처
- 정답 파일과 같은 디렉토리에 있는 상한 밖 파일은 0개, 이런 디렉토리를 건드리는 mes-fe 케이스도 0/200이다. 빠진 화면은 골든셋에 아예 없다는 뜻이다 — [golden_v3_reviewed.json](../../../../../../PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json)
- 골든셋 검토에서 범위(scope) 문제로 판정된 케이스는 500개 중 3개다(kind 분포 ok 412, extra 38, missing 26, premise 18, unclear 3, scope 3) — [claude-verdicts-2026-12-07.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-golden-v3/logs/claude-verdicts-2026-12-07.json)
- 간접 신호: 분석 경로 전체 목록을 받은 첫 LLM 호출은 mes-fe 23/200 케이스에서 manifest 밖 파일 60개를 골랐다. 대부분 빠진 화면 디렉토리였다(shipping-order 17, inspection-standard 7, instrument-history-management 7, incoming-inspection 5, instrument-management 5...) — [llm-file-pick-2026-12-07.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-file-pick-2026-12-07.json)
- mes-backend: mes_backend 307개 중 manifest 밖은 15개이고, 소스는 3개다. LotTraceService.java(56,662B), ProductStockService.java(53,710B), MaterialInspectService.java(41,420B)이며 MAX_FILE_BYTES=40,000 때문에 빠졌다(file_limit). 첫 LLM 호출은 이 중 MaterialInspectService 3회, ProductStockService 3회, LotTraceService 1회를 골랐다 — 같은 출처, [repositories.py](../../../../../../PRJ/backend/app/repositories.py)
- realworld 첫 호출의 manifest 밖 선택 106개는 대부분 src/test 테스트 파일과 schema.graphqls(상한이 아니라 제외 규칙), mall-tiny 6개는 sql/mall_tiny.sql이다 — [llm-file-pick-2026-12-07.json](../../../../../../.agents/workflow/JS/2026-12-07-retrieval-tuning-llm-compare/logs/llm-file-pick-2026-12-07.json)

### Inferences
- 상한 밖 손실은 현재 0.947 recall에 포함되지 않은 별도의 커버리지 문제다. mes-fe 기준 화면 디렉토리 약 25개, 소스 130개가 보이지 않으며, 첫 LLM 호출 기준으로 요청의 약 12%(23/200)가 그쪽을 원했다. 이 비율은 정답이 아니라 LLM 판단이라 상한값이다.
- 깊이 우선 채우기 정책은 깊은 page 파일을 먼저 버린다. 우선순위를 깊이 대신 디렉토리 균형(디렉토리별 최소 N개)으로 바꾸거나, 경로 목록(내용 없음)만 LLM에 보내고 선택된 파일을 그때 읽는 "lazy fetch"를 쓰면 비용 대비 효과가 클 것으로 보인다. 측정은 하지 않았다.
- mes-backend는 상한보다 파일 크기 제한(40KB)으로 빠지는 큰 서비스 3개가 더 중요하다. 큰 파일을 청크 단위로 분석하면 회복된다.

### Gaps
- 상한 밖 파일이 정답인 케이스가 골든셋에 없어 실제 recall 영향은 측정할 수 없다. 측정하려면 빠진 화면 디렉토리를 대상으로 한 새 케이스(정답 작성 필요)를 만들고 manifest 상한을 바꿔 재분석해야 한다(유료 호출 없이 가능, 정답 작성 비용은 별도).
- 실제 서비스의 다른 연결 저장소에서 상한 손실 규모는 알 수 없다(평가 대상 4개만 확인).
