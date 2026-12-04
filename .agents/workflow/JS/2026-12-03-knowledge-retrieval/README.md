# 저장소 지식 검색 평가 기반 (PR1)

- 날짜: 2026-12-03 (Asia/Seoul)
- 상태: 완료 (커밋만, push·PR 미생성)
- 담당 팀원: JS
- 참여 AI 에이전트·담당 범위: Claude(dev-opus) — 골든셋 초안, 오프라인 평가 스크립트, 기준선 측정, 기록
- 공동 작업의 대표 기록·관련 팀원 기록: 해당 없음. 선행 기록 [저장소 지식 인덱스](../2026-12-01-source-knowledge/README.md)
- 요청·목표: Graphify 지식 DB를 Studio 전 단계에 활용하기 전에, 현재 검색 방식의 품질을 같은 기준으로 잴 수 있는 골든셋과 오프라인 평가를 만들고 기준선을 측정한다.
- 완료 조건: 골든셋 20~30개(저장소 2개, needs_graph 표시), 제품 코드를 그대로 호출하는 평가 스크립트(케이스별·전체·needs_graph·저장소별 recall@5/@10·MRR, JSON+표), 격리 환경 실측 기준선 기록, 기존 백엔드 테스트 통과, 지표 단위 테스트.
- 변경 범위: `PRJ/scripts/knowledge_retrieval/`, `PRJ/scripts/tests/test_knowledge_retrieval.py`, `PRJ/rules/backend.md` 평가 절, 이 기록. 제품 코드(`PRJ/backend/app`, `PRJ/frontend`)는 수정하지 않았다.

## 전체 계획 (사용자와 확정, 기록용)

| PR | 내용 | 병합 기준 |
| --- | --- | --- |
| PR1 (이번) | 평가 기반: 골든셋, 오프라인 평가, 기준선 | 기준선 수치 기록, 기존 테스트 통과 |
| PR2 | Graphify 클러스터링(LLM 없음) + `analysis_version` 상향 + 하이브리드 검색(키워드+pgvector RRF) + 간선 종류 가중 2-hop 그래프 확장 + 클러스터 모듈 지도 | recall@10 +10%p, MRR 비하락 |
| PR3 | api_spec 단계별 evidence pack(`studio_api_specs` 새 컬럼, 최대 20개/`MAX_MODEL_BYTES` 50%, 검증 4곳 base∪pack) | route 검증 통과율 상승(실제 모델, 유료 호출 사용자 승인됨) |
| PR4 | implementation evidence pack(revision 키 `implementation_evidence`) | — |

공통: 지식 인덱스가 없으면 `keyword_graph` → `keyword` 순으로 fallback하고 사용한 retrieval 경로를 기록한다.

## 읽은 근거

- AGENTS.md, PRJ/AGENTS.md, PRJ/rules/project.md·backend.md·infra.md, .agents/workflow/README.md, JS/README.md, 2026-12-01-source-knowledge/README.md
- `PRJ/backend/app/repositories.py`(`planning_context`: 키워드 점수, 규칙 파일 +100, 그래프 이웃 -2 보정), `source_knowledge.py`(`search`: pgvector 상위 8 + `related_paths` 1-hop, 최대 16), `source_api.py`(preview·knowledge/search 호출 형태), `tests/test_source_knowledge.py`

## 계획

1. 골든셋 위치·저장소 선정 → 고정 커밋에서 정답 파일·심볼 존재 확인
2. 평가 스크립트(제품 함수 직접 호출) + 격리 pgvector Compose → 실측 실행
3. 지표 순수 함수 단위 테스트 + 백엔드 표준 테스트 → 통과 확인
4. 기록·안내 갱신 → 커밋

## 판단·진행 요약

- 위치: `PRJ/scripts/knowledge_retrieval/`. project.md가 `scripts/`를 "E2E, smoke, 평가·운영 검증"으로 정의하고, 기존 평가 하네스(`compare_baseline.py`)와 테스트(`scripts/tests`, `PRJ/backend`에서 `uv run pytest ../scripts/tests -q`)가 같은 방식이라 따랐다. `backend/eval/`는 새 관례가 되고 backend 이미지에 복사되므로 택하지 않았다.
- 저장소 (A) `studio`: 이 저장소 자체, main 병합 커밋 `a10cad247a490fcd3beb420cd8aca0f64432389f`, `analysis_paths=["PRJ"]`. 실제 분석 189개 파일 중에서만 정답을 골랐다. `main.py`·`App.tsx`는 40,000 bytes 상한, `config.py`·`generation.py`는 민감 내용 규칙으로 분석에서 빠져 정답에 넣지 않았다(정답이 분석 밖이면 모든 전략의 recall 상한이 낮아져 비교가 왜곡됨).
- 저장소 (B) `jpetstore`: 저장소 안에는 Spring+MyBatis fixture가 테스트 코드 안의 작은 인라인 문자열뿐이라, 공개 샘플 [mybatis/jpetstore-6](https://github.com/mybatis/jpetstore-6) 커밋 `20055b5b15e353bd8c91551589266136069993c3`(Apache-2.0)을 지정했다. MyBatis 공식 샘플이고 이 커밋은 Spring MVC 컨트롤러 → 서비스 → 매퍼 인터페이스 → 매퍼 XML → JSP 구조라 그래프 관계 케이스를 만들기 좋다. 86개 파일이 분석된다. 저장소에 벤더링하지 않고 스크립트가 `--repos-root`(scratch)에 클론한다.
- 골든셋: 28개(studio 16, jpetstore 12), needs_graph 18개(studio 9, jpetstore 9). 요청은 현업 기획 아이디어처럼 한국어로 썼고, 정답 경로(전부)와 `expected_symbols`(25개 케이스)는 고정 커밋의 실제 파일을 읽어 존재를 확인했다. needs_graph는 요청 어휘와 겹치지 않는 파일(매퍼 XML, 서비스, import 대상)을 관계로 따라가야 하는 경우다. 정답은 한 사람이 정한 초안이라 리뷰가 필요하다.
- 평가 스크립트: `repositories.process_analysis`로 실제 분석·Graphify·이력·임베딩 저장을 거친 뒤 `planning_context`(c 없음 = `keyword`, c 있음 = `keyword_graph`)와 `source_knowledge.search`(`vector_graph`)를 그대로 호출한다. 순위는 반환 경로의 중복 제거 순서다. 전략 추가는 `STRATEGIES`에 함수 하나를 등록한다.
- `:no_rules` 보조 지표: 첫 실행에서 `planning_context`가 규칙 파일(README, AGENTS.md, package.json, pom.xml…)의 첫 발췌를 +100으로 항상 맨 앞에 두어 키워드 계열 상위 10개가 요청과 무관하게 규칙 파일로 채워짐을 확인했다. 원래 순서(제품 그대로)와 규칙 파일을 뺀 순서를 함께 기록한다. PR2 비교는 두 지표를 모두 본다.
- 설정 격리: 스크립트는 `DATABASE_URL`이 루프백의 `studio_knowledge_eval`이 아니면 중단한다. Settings가 `../.env`를 읽으므로 실행 중 작업 디렉터리를 스크립트 폴더로 바꿔 서비스 `.env`를 읽지 않는다. 인증·AI는 mock, 외부 모델 호출 없음.

## 실행 환경 (실제 실행)

- DB: `PRJ/scripts/knowledge_retrieval/compose.yaml`, Compose 프로젝트 `studio-knowledge-eval`, `pgvector/pgvector:pg17`, 127.0.0.1:54341, tmpfs(볼륨 없음). 실행 중인 다른 Compose 프로젝트·서비스는 건드리지 않았다.
- Graphify: 호스트에 없어 scratch에 별도 venv를 만들고 `PRJ/backend/graphify-requirements.txt`(해시 고정)로 설치. `graphify --version` = `graphify 0.9.124`.
- 임베딩: 호스트 Ollama(127.0.0.1:11434) `embeddinggemma:latest`(768차원, digest 85462619…). 이미 설치돼 있었다.
- 두 저장소 모두 `status=ready`, `knowledge_status=ready`, 분석 버전 `git-text.v1.knowledge-v3`. 커밋 이력 문서 studio 16건, jpetstore 3건. 케이스 오류 0, 분석 밖 정답 0.

## 기준선 (2026-12-03, 실측, 골든셋 검수 반영 후 재측정)

JS 검수 반영: studio-10 `needs_graph=false`. studio-08에 `PRJ/docs/spec/snapshot.schema.json` 추가 요청은 반영하지 않았다. 블록 종류 enum(`heading…table`)이 실제로 그 파일에 정의돼 있지만 고정 커밋에서 40,913 bytes라 분석 상한(`MAX_FILE_BYTES` 40,000)으로 제외(`file_limit`)되기 때문이다. 같은 enum은 분석되는 `PRJ/backend/app/schema.py`에도 있다. 참고로 `table`은 이 커밋에 이미 있는 블록 종류라 studio-08 요청 문장은 "새로 추가"가 아니라 "개선"에 가깝다(문장 수정 여부는 검수자 판단). 첫 측정 대비 전체 수치는 같고 needs_graph/no_graph 하위집합만 바뀌었다. 첫 측정 원본은 Git 이력(커밋 4917f85)에 있다.

28개 케이스, 각 지표는 케이스 평균. 요약 JSON: [logs/baseline-2026-12-03.json](logs/baseline-2026-12-03.json)(요약 지표와 케이스별 recall@5·recall@10·MRR만). `logs/`의 측정 JSON은 모두 이 형식이며, 케이스별 상위 경로 순위를 포함한 원본은 Git 제외 경로 `PRJ/.research/knowledge-retrieval/raw/`에 같은 파일명으로 둔다(코드 원문 없음).

| 전략 | 범위 | n | recall@5 | recall@10 | MRR |
| --- | --- | --- | --- | --- | --- |
| keyword | all | 28 | 0.006 | 0.025 | 0.062 |
| keyword | needs_graph | 18 | 0.009 | 0.020 | 0.061 |
| keyword | no_graph | 10 | 0.000 | 0.033 | 0.063 |
| keyword | repo:studio | 16 | 0.000 | 0.000 | 0.047 |
| keyword | repo:jpetstore | 12 | 0.014 | 0.058 | 0.081 |
| keyword:no_rules | all | 28 | 0.164 | 0.230 | 0.204 |
| keyword:no_rules | needs_graph | 18 | 0.143 | 0.215 | 0.192 |
| keyword:no_rules | no_graph | 10 | 0.200 | 0.258 | 0.227 |
| keyword:no_rules | repo:studio | 16 | 0.255 | 0.344 | 0.289 |
| keyword:no_rules | repo:jpetstore | 12 | 0.042 | 0.079 | 0.091 |
| keyword_graph | all | 28 | 0.006 | 0.025 | 0.060 |
| keyword_graph | needs_graph | 18 | 0.009 | 0.020 | 0.065 |
| keyword_graph | no_graph | 10 | 0.000 | 0.033 | 0.051 |
| keyword_graph | repo:studio | 16 | 0.000 | 0.000 | 0.044 |
| keyword_graph | repo:jpetstore | 12 | 0.014 | 0.058 | 0.081 |
| keyword_graph:no_rules | all | 28 | 0.152 | 0.230 | 0.193 |
| keyword_graph:no_rules | needs_graph | 18 | 0.143 | 0.233 | 0.203 |
| keyword_graph:no_rules | no_graph | 10 | 0.167 | 0.225 | 0.176 |
| keyword_graph:no_rules | repo:studio | 16 | 0.234 | 0.344 | 0.270 |
| keyword_graph:no_rules | repo:jpetstore | 12 | 0.042 | 0.079 | 0.091 |
| vector_graph | all | 28 | 0.451 | 0.688 | 0.649 |
| vector_graph | needs_graph | 18 | 0.401 | 0.653 | 0.668 |
| vector_graph | no_graph | 10 | 0.542 | 0.750 | 0.617 |
| vector_graph | repo:studio | 16 | 0.557 | 0.724 | 0.650 |
| vector_graph | repo:jpetstore | 12 | 0.310 | 0.639 | 0.649 |
| vector_graph:no_rules | all | 28 | 0.502 | 0.699 | 0.693 |
| vector_graph:no_rules | needs_graph | 18 | 0.433 | 0.653 | 0.734 |
| vector_graph:no_rules | no_graph | 10 | 0.625 | 0.783 | 0.620 |
| vector_graph:no_rules | repo:studio | 16 | 0.615 | 0.745 | 0.724 |
| vector_graph:no_rules | repo:jpetstore | 12 | 0.351 | 0.639 | 0.652 |

해석:

- 제품 기획 근거 경로(`keyword_graph`)는 원래 순서로 recall@10 0.025다. 규칙 파일을 빼도 0.230이며, 한국어 요청과 영어 코드 사이 어휘가 거의 겹치지 않아 jpetstore는 0.079다.
- 그래프 -2 보정은 키워드 시드가 약해 거의 효과가 없다(`keyword:no_rules` 대비 recall@10 동일, MRR 0.204 → 0.193).
- 지식 검색 API 경로(`vector_graph`)는 recall@10 0.688, MRR 0.649다. needs_graph 하위집합의 recall@5는 0.401로 no_graph(0.542)보다 낮다. 매퍼 XML·서비스처럼 한 단계 넘게 떨어진 파일을 놓치는 경우(petstore-08/10/11/12, studio-06)가 PR2 2-hop 확장의 대상이다.
- 같은 고정 커밋으로 DB를 새로 만든 뒤 다시 색인·평가한 두 번째 실행의 케이스별 결과와 요약이 첫 실행과 완전히 같았다(Graphify·임베딩·검색 결정적).

케이스별 recall@10 / MRR:

| 케이스 | needs_graph | keyword_graph | keyword_graph:no_rules | vector_graph |
| --- | --- | --- | --- | --- |
| studio-01 | Y | 0.00 / 0.00 | 0.00 / 0.00 | 1.00 / 0.50 |
| studio-02 | N | 0.00 / 0.07 | 0.67 / 0.25 | 1.00 / 0.50 |
| studio-03 | Y | 0.00 / 0.08 | 0.25 / 0.50 | 0.50 / 1.00 |
| studio-04 | Y | 0.00 / 0.06 | 0.25 / 0.20 | 1.00 / 0.25 |
| studio-05 | Y | 0.00 / 0.07 | 1.00 / 0.33 | 1.00 / 1.00 |
| studio-06 | Y | 0.00 / 0.08 | 0.75 / 0.50 | 0.25 / 0.14 |
| studio-07 | N | 0.00 / 0.00 | 0.00 / 0.00 | 0.33 / 0.50 |
| studio-08 | N | 0.00 / 0.00 | 0.00 / 0.00 | 0.67 / 1.00 |
| studio-09 | Y | 0.00 / 0.00 | 0.00 / 0.00 | 0.67 / 1.00 |
| studio-10 | N | 0.00 / 0.06 | 0.33 / 0.17 | 1.00 / 0.50 |
| studio-11 | N | 0.00 / 0.08 | 0.67 / 1.00 | 0.33 / 0.50 |
| studio-12 | N | 0.00 / 0.00 | 0.00 / 0.00 | 1.00 / 1.00 |
| studio-13 | Y | 0.00 / 0.06 | 0.50 / 0.20 | 0.75 / 0.50 |
| studio-14 | N | 0.00 / 0.00 | 0.00 / 0.00 | 0.67 / 0.50 |
| studio-15 | Y | 0.00 / 0.08 | 0.75 / 1.00 | 0.75 / 1.00 |
| studio-16 | Y | 0.00 / 0.06 | 0.33 / 0.17 | 0.67 / 0.50 |
| petstore-01 | Y | 0.00 / 0.05 | 0.00 / 0.06 | 0.80 / 0.50 |
| petstore-02 | Y | 0.00 / 0.06 | 0.00 / 0.07 | 0.50 / 0.25 |
| petstore-03 | Y | 0.00 / 0.06 | 0.00 / 0.06 | 1.00 / 1.00 |
| petstore-04 | Y | 0.17 / 0.20 | 0.17 / 0.25 | 1.00 / 1.00 |
| petstore-05 | N | 0.00 / 0.04 | 0.00 / 0.04 | 0.50 / 0.17 |
| petstore-06 | Y | 0.00 / 0.05 | 0.00 / 0.05 | 0.75 / 1.00 |
| petstore-07 | N | 0.00 / 0.09 | 0.25 / 0.10 | 1.00 / 1.00 |
| petstore-08 | Y | 0.00 / 0.05 | 0.00 / 0.05 | 0.33 / 0.25 |
| petstore-09 | N | 0.33 / 0.17 | 0.33 / 0.20 | 1.00 / 0.50 |
| petstore-10 | Y | 0.20 / 0.10 | 0.20 / 0.11 | 0.20 / 1.00 |
| petstore-11 | Y | 0.00 / 0.05 | 0.00 / 0.05 | 0.25 / 1.00 |
| petstore-12 | Y | 0.00 / 0.06 | 0.00 / 0.07 | 0.33 / 0.13 |

## 변경 파일

- `PRJ/scripts/knowledge_retrieval/golden.json`: 골든셋(저장소 2개 고정 SHA, 28 케이스)
- `PRJ/scripts/knowledge_retrieval/evaluate.py`: 오프라인 평가(지표 순수 함수, 전략 등록, 격리 설정, JSON+표 출력. 기본 출력 `PRJ/.research/knowledge-retrieval/`, Git 제외)
- `PRJ/scripts/knowledge_retrieval/compose.yaml`: 평가 전용 pgvector DB
- `PRJ/scripts/tests/test_knowledge_retrieval.py`: 지표·요약·규칙 파일 제외·골든셋 검증 단위 테스트(6개)
- `PRJ/rules/backend.md`: 평가 절 추가
- 이 기록, `logs/baseline-2026-12-03.json`, `.agents/workflow/JS/README.md` 링크

## 검증

| 실행 위치 | 명령·확인 방법 | 결과 | 근거·한계 |
| --- | --- | --- | --- |
| PRJ/ | `docker compose -f scripts/knowledge_retrieval/compose.yaml up -d --wait` | 통과 | 격리 pgvector healthy |
| PRJ/backend | `uv run --frozen python ../scripts/knowledge_retrieval/evaluate.py --database-url …54341/studio_knowledge_eval --repos-root <scratch> --graphify <scratch venv>` | 통과(실측) | 2회(첫 실행, DB 재생성 후 재실행). 실제 Graphify·Ollama·pgvector. 결과 동일 |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 16 passed | 신규 6 + 기존 compare_baseline 10. DB·네트워크 없음 |
| PRJ/ | `docker compose -p studio-knowledge-eval-test --profile test run --build --rm test` | 413 passed, 1 skipped | skip은 opt-in `test_source_knowledge` 통합 테스트(제품 코드 미변경이라 별도 실행 안 함) |
| 저장소 | 정답 경로·심볼 존재 확인(`git cat-file -e <sha>:<path>`, 심볼 문자열 검색) | 통과 | 누락 0 |

## 결과·인계

- 완료 내용: 골든셋 28개, 평가 스크립트, 실측 기준선, 단위 테스트.
- PR2 인계: 같은 명령으로 `--strategies`에 새 전략(예: `hybrid_rrf`)을 추가해 비교한다. 병합 기준 "recall@10 +10%p"의 기준 전략은 명시가 필요하다(아래 질문). 분석 버전이 바뀌면 새 스냅샷이 생기므로 DB를 재생성하지 않아도 된다.
- 남은 질문:
  1. PR2 병합 기준의 비교 대상이 `keyword_graph`(기획 근거 경로)인지 `vector_graph`(지식 검색 API)인지, 원래 순서인지 `:no_rules`인지 정해야 한다. 원래 순서의 키워드 계열은 규칙 파일 때문에 recall@10이 거의 0이라 +10%p가 쉽게 달성된다.
  2. 골든셋 정답은 JS 1인 초안이다. 다른 팀원의 정답 리뷰가 필요하다. 케이스 수가 작아 1케이스 차이가 전체 recall에 약 2~4%p 영향을 준다.
- 미확인: 실제 업무 저장소·GitHub 소스 품질, 다른 임베딩 모델, 결과의 기획 품질 영향(PR3에서 확인).

### 2026-12-03 추가 결정 (JS 승인)

- ~~PR2 병합 기준은 `vector_graph`(원래 순서)와 비교한다. recall@10 0.788 이상, MRR 0.649 이상, needs_graph 케이스의 recall@5 0.401 초과(골든셋 검수 반영 재측정값 기준. 검수 전 수치는 0.415)를 모두 만족해야 한다.~~ (아래 Q26으로 대체)
- Q26 병합 기준 변경(JS 승인): (1) 기존 기획 근거 `keyword_graph`(recall@10 0.025, MRR 0.060) 대비 recall@10·MRR 모두 명확히 높음, (2) `vector_graph` 대비 MRR 높음(> 0.649), (3) `vector_graph` 대비 recall@10이 0.03 이상 낮지 않음(≥ 0.658). 사유: 하이브리드가 대체하는 것은 기획 근거 경로(`keyword_graph`)이고 지식 검색 API(`vector_graph`)는 그대로 남는다. 세 차례 측정에서 recall@10 +0.10은 순위 결합만으로 닿지 않았고(후보 합집합에는 정답 91% 포함), MRR·needs_graph recall@5는 꾸준히 vector_graph보다 높았다. 골든셋이 28개라 0.03은 정답 파일 수 기준 약 케이스 1개 차이 수준이므로 오차 범위로 본다.
- 기획 근거의 규칙 파일 +100점은 PR2에서 함께 고친다. 규칙 파일은 순위 경쟁에서 빼고 별도 몫(최대 3개)으로 넣는다.
- PR2는 골든셋 정답 검수(JS)가 끝난 뒤 시작한다.

## PR2: 하이브리드 검색 (브랜치 `feat/knowledge-retrieval-hybrid`, 2026-12-03)

- 상태: 구현·검증 완료. 처음 기준(recall@10 ≥0.788)은 미달이었고, Q26 기준 변경·Q27 구성 채택 후 통과해 **기본값 켜짐**(`SOURCE_HYBRID_RETRIEVAL=true`, 아래 Q27·Q26·Q25 절). 커밋만, push·PR 없음.
- 범위: 기획 근거(`repositories.planning_context`)에만 적용. 지식 검색 API(`source_knowledge.search`)는 바꾸지 않았다.

### 구현

- `source_knowledge.py`: 하이브리드를 켜면 Graphify를 `--no-cluster` 없이 실행한다(LLM 없음, `GRAPHIFY_BACKEND=none` 유지). 클러스터 결과는 `links` 키를 쓰므로 `parse_graph`가 `edges`/`links`를 모두 읽고 노드에 `community`를 남긴다. `vector_paths`(소스 청크 상위 40개 → 경로 순위와 최고 청크 위치), `expand`(간선 종류 가중 2-hop, 홉마다 0.5 감쇠, 시드별 최강 경로 합산), `module_map`(클러스터별 최다 연결 노드를 대표로 최대 10개)을 추가했다.
- `repositories.py`: `hybrid_evidence` — 키워드 경로 순위, 벡터 경로 순위, 그래프 확장 순위를 RRF(k=60)로 합친다. 규칙 파일은 순위 경쟁에서 빼고 최대 3개를 예산을 먼저 떼어 근거 끝에 붙인다. 예산(`MAX_MODEL_BYTES`, 40개, 파일당 3개)은 기존 함수를 그대로 쓴다. 인덱스 없음 → `keyword`, 임베딩·벡터 조회 실패 → `keyword_graph`. 꺼진 상태는 기존 순위 그대로이며 `retrieval`만 추가 기록한다.
- 분석 버전: 하이브리드를 켜면 `knowledge-v4`(클러스터 포함), 끄면 기존 `knowledge-v3`(`--no-cluster`). 처음에는 무조건 v4로 올렸는데, 클러스터 출력의 간선 순서가 달라져 기존 지식 검색 API(`related_paths`는 간선 순서대로 16개)의 recall@10이 0.688 → 0.669로 내려가는 것을 측정으로 확인했다. 기본값을 끄는 결정과 맞춰 꺼진 상태는 기존 분석을 그대로 쓰게 했다(재분석 불필요).
- 계약: `SourceContext`에 선택 필드 `retrieval`(hybrid/keyword_graph/keyword), `modules`(최대 10, 각 `name`·`path`·`paths`≤5·`files`) 추가. 기존 revision은 필드가 없어도 유효하다. `snapshot.schema.json`·`openapi.json`(SourceContext·SourceModule만 반영), `frontend/src/types.ts`, `.env.example`, `rules/backend.md`·`infra.md` 갱신.

### 병합 기준 대비 (실측, 28 케이스)

| 기준 (재측정 기준선) | 필요 | hybrid | 판정 |
| --- | --- | --- | --- |
| recall@10 (vector_graph 0.688 + 0.10) | ≥ 0.788 | 0.665 | 미달 |
| MRR (vector_graph) | ≥ 0.649 | 0.747 | 통과 |
| needs_graph recall@5 (vector_graph) | > 0.401 | 0.435 | 통과 |

vector_graph / hybrid 하위집합:

| 범위 | n | recall@5 | recall@10 | MRR |
| --- | --- | --- | --- | --- |
| all | 28 | 0.451 / 0.482 | 0.688 / 0.665 | 0.649 / 0.747 |
| needs_graph | 18 | 0.401 / 0.435 | 0.653 / 0.609 | 0.668 / 0.708 |
| no_graph | 10 | 0.542 / 0.567 | 0.750 / 0.767 | 0.617 / 0.817 |
| repo:studio | 16 | 0.557 / 0.531 | 0.724 / 0.667 | 0.650 / 0.724 |
| repo:jpetstore | 12 | 0.310 / 0.417 | 0.639 / 0.664 | 0.649 / 0.778 |

케이스별 recall@10 / MRR:

| 케이스 | needs_graph | vector_graph | hybrid |
| --- | --- | --- | --- |
| studio-01 | Y | 1.00 / 0.50 | 1.00 / 0.25 |
| studio-02 | N | 1.00 / 0.50 | 1.00 / 0.50 |
| studio-03 | Y | 0.50 / 1.00 | 0.75 / 0.50 |
| studio-04 | Y | 1.00 / 0.25 | 0.25 / 1.00 |
| studio-05 | Y | 1.00 / 1.00 | 1.00 / 1.00 |
| studio-06 | Y | 0.25 / 0.14 | 0.75 / 1.00 |
| studio-07 | N | 0.33 / 0.50 | 0.67 / 1.00 |
| studio-08 | N | 0.67 / 1.00 | 0.67 / 1.00 |
| studio-09 | Y | 0.67 / 1.00 | 0.33 / 0.33 |
| studio-10 | N | 1.00 / 0.50 | 0.67 / 0.33 |
| studio-11 | N | 0.33 / 0.50 | 0.67 / 1.00 |
| studio-12 | N | 1.00 / 1.00 | 0.33 / 1.00 |
| studio-13 | Y | 0.75 / 0.50 | 0.50 / 1.00 |
| studio-14 | N | 0.67 / 0.50 | 1.00 / 0.33 |
| studio-15 | Y | 0.75 / 1.00 | 0.75 / 1.00 |
| studio-16 | Y | 0.67 / 0.50 | 0.33 / 0.33 |
| petstore-01 | Y | 0.80 / 0.50 | 0.80 / 1.00 |
| petstore-02 | Y | 0.50 / 0.25 | 0.50 / 0.33 |
| petstore-03 | Y | 1.00 / 1.00 | 0.80 / 1.00 |
| petstore-04 | Y | 1.00 / 1.00 | 0.83 / 1.00 |
| petstore-05 | N | 0.50 / 0.17 | 1.00 / 1.00 |
| petstore-06 | Y | 0.75 / 1.00 | 0.75 / 0.50 |
| petstore-07 | N | 1.00 / 1.00 | 1.00 / 1.00 |
| petstore-08 | Y | 0.33 / 0.25 | 0.33 / 1.00 |
| petstore-09 | N | 1.00 / 0.50 | 0.67 / 1.00 |
| petstore-10 | Y | 0.20 / 1.00 | 0.20 / 0.25 |
| petstore-11 | Y | 0.25 / 1.00 | 0.75 / 1.00 |
| petstore-12 | Y | 0.33 / 0.13 | 0.33 / 0.25 |

요약: [logs/pr2-hybrid-2026-12-03.json](logs/pr2-hybrid-2026-12-03.json). DB를 새로 만든 재실행에서 케이스별 결과·요약이 같았다(클러스터링 포함 결정적).

### 가중치·설정 조정 기록 (총 3회, 골든셋 과적합 방지)

| 회차 | 변경 | recall@10 | MRR | needs_graph r@5 | 근거 |
| --- | --- | --- | --- | --- | --- |
| 1 | 사전 고정값: 간선 가중(mybatis 1.0, calls/implements 0.8, imports 0.6, references 0.5, 기타 0.3), 감쇠 0.5, RRF k=60, 세 목록 동일 가중, 전체 목록 투표 | 0.662 | 0.678 | 0.394 | 평가 전 결정 |
| 2 | 각 목록 상위 20개만 투표(`RRF_DEPTH`) | 0.677 | 0.673 | 0.424 | 키워드(56~117개)·그래프(20~80개) 긴 꼬리가 여러 목록에 걸친 하위 파일에 점수를 몰아줘 벡터 상위 단일 적중을 밀어냄(진단 확인) |
| 3 | 그래프 목록 RRF 가중 0.5(`GRAPH_WEIGHT`) | 0.665 | 0.747 | 0.435 | 그래프는 간접 근거라 직접 일치보다 약하게. 최종 채택 |

3회 이후 추가 조정은 하지 않았다. 표의 1·2회차 수치는 knowledge-v4 스냅샷 측정이며, 그때 vector_graph(v4)는 0.669였다.

### 미달 원인 (진단)

- 후보 생성이 아니라 순위 결합이 병목: 세 목록 상위 20개의 합집합이 정답의 91%를 포함하지만(벡터 상위 20개만은 79%) 최종 상위 10개는 67%다.
- 그래프에 없는 파일: Graphify는 JSP·XML을 분석하지 않는다. JSP 정답은 벡터에서만 오고, 매퍼 XML은 Java 매퍼에서 `mybatis_mapper` 한 간선뿐이라 Java 매퍼가 시드에 들지 않으면 2-hop 안에 닿지 않는다(petstore-06/10/11/12의 매퍼 XML 누락).
- 허브 도메인 클래스(Order.java, Account.java 등)와 테스트 파일이 상위 10개 중 평균 1.5개를 차지한다. 정답에는 테스트가 없다.
- studio에서 키워드 목록은 한국어 UI 문자열·문서와 넓게 일치해 잡음이 크다(studio-04, 09, 12, 16 하락). jpetstore는 키워드 일치가 없다.
- 효과가 있던 곳: MRR +0.10, needs_graph recall@5 +0.034, jpetstore recall@5 +0.107. 첫 근거의 정확도는 오른다.

### 검증

| 실행 위치 | 명령 | 결과 |
| --- | --- | --- |
| PRJ/ | `docker compose -p studio-knowledge-eval-test --profile test run --build --rm test` | 418 passed, 2 skipped(opt-in 2개) |
| PRJ/backend | opt-in: 격리 pgvector(`studio-knowledge-optin-test`, 127.0.0.1:54342, tmpfs, `studio_test`) + scratch Graphify, `STUDIO_TEST_GRAPHIFY=… uv run --frozen pytest -q tests/test_source_knowledge.py` | 10 passed(기존 opt-in + 신규 hybrid opt-in 포함, 임베딩은 fixture) |
| PRJ/backend | `uv run --frozen python ../scripts/check_contracts.py` | 4 contracts, 4 examples 통과 |
| PRJ/backend | `uv run --frozen pytest ../scripts/tests -q` | 16 passed |
| PRJ/frontend | `npm run build` | 통과 |
| PRJ/backend | 평가 스크립트 2회(격리 pgvector 54341, 실제 Graphify·Ollama) | 위 수치, 재현 동일 |

### PR2 남은 질문

1. 기준 미달 상태로 기본값 꺼짐을 유지할지, MRR·needs_graph 개선만 보고 켤지 결정 필요. → Q26·Q27로 해소(기본값 켜짐).
2. 개선 후보(이번에 적용하지 않음): JSP·매퍼 XML을 그래프에 넣는 추출 보강, 테스트 파일 감점(골든셋 정의와 겹쳐 과적합 위험), 청크 수준 재순위(cross-encoder 등).
3. 켜면 미리보기·기획 생성에서 질문 하나를 임베딩한다(제한 5초). `published_basis`는 업무 행 잠금 중에 호출된다. 미리보기와 생성 사이 임베딩 성공 여부가 바뀌면 코드 전송 확인 fingerprint가 달라 409가 날 수 있다.
4. `snapshot.schema.json`이 이전부터 40,000 bytes를 넘어(현재 더 커짐) 이 저장소 분석에서 제외된다.

### PR2b: 그래프 추출 보강·테스트 감점·키워드 제외 변형 (2026-12-03, JS 승인 Q22·Q24·Q25)

- 골든셋: studio-08 요청을 "와이어프레임 표 블록에 열 정렬과 페이지 표시를 추가하고 싶어요."로 바꿨다(정답 유지, `table`이 이미 있어 "새로 추가" 문장이 부정확했음).
- (a) 그래프 추출 보강(`source_knowledge.add_framework_links`, knowledge-v4 그래프에만 적용): MyBatis 매퍼 XML의 `select/insert/update/delete` id ↔ 이미 namespace로 연결된 Java 매퍼의 같은 이름 메서드 노드(정확히 하나일 때만, `mybatis_statement`). `@Controller` 파일의 `return "a/B";` 또는 `static final String X = "a/B";` 뷰 이름 ↔ `/a/B.jsp`로 끝나는 JSP(정확히 하나일 때만, `:` 포함 redirect/forward 제외, `view`). 기존 `add_mybatis_links` 원칙(정적·결정적·모호하면 미연결, 엔티티·구문 오류 XML 제외)을 따른다. jpetstore에서 statement 25개, view 18개가 연결됐다. 새 간선 가중치는 측정 전에 `mybatis_statement` 1.0, `view` 0.8로 정했다.
- (b) 테스트 파일 감점(`DEMOTE_TESTS`, 하이브리드 경로): 디렉터리 `test/tests/__tests__/spec/specs/e2e` 또는 파일명 `test_*.py`, `*_test.py|go`, `*.test|spec.(j|t)s(x)`, `*Test|Tests|IT.java`는 운영 코드 근거 뒤로 보낸다. 요청에 "테스트", "test(s)", "spec(s)"가 있으면 감점하지 않는다.
- (c) RRF에서 키워드 목록 제외 변형(`FUSE_KEYWORD=False`): 벡터·그래프 순위만 합치고 키워드 점수는 파일 안 발췌 순서에만 쓴다.
- 측정: 변형별 1회, 추가 가중치 조정 없음. 요약 [logs/pr2b-2026-12-03.json](logs/pr2b-2026-12-03.json). 케이스 오류 0.

| 전략 (28 케이스) | recall@10 (≥0.788) | MRR (≥0.649) | needs_graph r@5 (>0.401) | 판정 |
| --- | --- | --- | --- | --- |
| vector_graph | 0.688 | 0.649 | 0.401 | 기준선 |
| hybrid | 0.634 | 0.769 | 0.417 | 미달(recall@10) |
| hybrid_tests | 0.671 | 0.796 | 0.449 | 미달(recall@10) |
| hybrid_tests_nokw | 0.725 | 0.713 | 0.449 | 미달(recall@10) |

`hybrid` = PR2 설정 + (a), `hybrid_tests` = + (b), `hybrid_tests_nokw` = + (c).

하위집합 recall@10 / MRR:

| 범위 | vector_graph | hybrid | hybrid_tests | hybrid_tests_nokw |
| --- | --- | --- | --- | --- |
| no_graph | 0.750 / 0.617 | 0.750 / 0.817 | 0.833 / 0.833 | 0.900 / 0.658 |
| repo:studio | 0.724 / 0.650 | 0.667 / 0.724 | 0.688 / 0.771 | 0.781 / 0.625 |
| repo:jpetstore | 0.639 / 0.649 | 0.592 / 0.829 | 0.650 / 0.830 | 0.650 / 0.830 |

케이스별 recall@10:

| 케이스 | needs_graph | vector_graph | hybrid | hybrid_tests | hybrid_tests_nokw |
| --- | --- | --- | --- | --- | --- |
| studio-01 | Y | 1.00 | 1.00 | 1.00 | 0.67 |
| studio-02 | N | 1.00 | 1.00 | 1.00 | 1.00 |
| studio-03 | Y | 0.50 | 0.75 | 0.75 | 1.00 |
| studio-04 | Y | 1.00 | 0.25 | 0.25 | 0.25 |
| studio-05 | Y | 1.00 | 1.00 | 1.00 | 1.00 |
| studio-06 | Y | 0.25 | 0.75 | 0.75 | 1.00 |
| studio-07 | N | 0.33 | 0.67 | 0.67 | 0.67 |
| studio-08 | N | 0.67 | 0.67 | 0.67 | 0.67 |
| studio-09 | Y | 0.67 | 0.33 | 0.33 | 0.67 |
| studio-10 | N | 1.00 | 0.67 | 1.00 | 1.00 |
| studio-11 | N | 0.33 | 0.67 | 0.67 | 0.67 |
| studio-12 | N | 1.00 | 0.33 | 0.33 | 1.00 |
| studio-13 | Y | 0.75 | 0.50 | 0.50 | 0.50 |
| studio-14 | N | 0.67 | 1.00 | 1.00 | 1.00 |
| studio-15 | Y | 0.75 | 0.75 | 0.75 | 0.75 |
| studio-16 | Y | 0.67 | 0.33 | 0.33 | 0.67 |
| petstore-01 | Y | 0.80 | 0.60 | 0.80 | 0.80 |
| petstore-02 | Y | 0.50 | 0.25 | 0.25 | 0.25 |
| petstore-03 | Y | 1.00 | 0.80 | 0.80 | 0.80 |
| petstore-04 | Y | 1.00 | 0.83 | 0.83 | 0.83 |
| petstore-05 | N | 0.50 | 0.50 | 1.00 | 1.00 |
| petstore-06 | Y | 0.75 | 0.75 | 0.75 | 0.75 |
| petstore-07 | N | 1.00 | 1.00 | 1.00 | 1.00 |
| petstore-08 | Y | 0.33 | 0.33 | 0.33 | 0.33 |
| petstore-09 | N | 1.00 | 1.00 | 1.00 | 1.00 |
| petstore-10 | Y | 0.20 | 0.20 | 0.20 | 0.20 |
| petstore-11 | Y | 0.25 | 0.50 | 0.50 | 0.50 |
| petstore-12 | Y | 0.33 | 0.33 | 0.33 | 0.33 |

판정(당시 기준): 세 변형 모두 recall@10 기준 미달 → **기본값 꺼짐 유지**(이후 Q26·Q27에서 변경)(`SOURCE_HYBRID_RETRIEVAL=false`). 코드 기본값은 `DEMOTE_TESTS=True`, `FUSE_KEYWORD=True`로 둔다. `hybrid_tests_nokw`가 recall@10은 가장 높지만(0.725) MRR이 0.796 → 0.713으로 내려가고, 키워드를 빼면 임베딩 실패 시 `keyword_graph` fallback의 그래프 시드가 비어 동작 정의를 다시 해야 해서 기본값으로 바꾸지 않았다.

관찰:
- (a)는 jpetstore recall@10을 0.664 → 0.592로 낮췄다(MRR 0.778 → 0.829). JSP·XML이 그래프로 닿게 됐지만 상위 10개 안에서 다른 정답(서비스·매퍼 Java)과 자리를 다투고, 컨트롤러 하나가 뷰 여러 개와 연결돼 요청과 무관한 JSP도 함께 올라온다.
- (b)는 모든 지표를 올렸다(recall@10 +0.037, MRR +0.027).
- (c)는 studio recall@10을 0.688 → 0.781로 올렸지만 MRR을 0.771 → 0.625로 낮췄다. jpetstore는 키워드 일치가 없어 변화 없음.

### Q27·Q26·Q25 (2026-12-03, JS 승인)

- Q27: JSP 뷰 연결을 끄고 MyBatis statement 연결만 남긴 변형(테스트 감점·키워드 RRF 포함)을 1회 측정했다. 비교 규칙은 측정 전에 정했다: `hybrid_tests`(JSP+statement)보다 recall@10이 높고 MRR이 기준을 유지하면 채택. 측정은 같은 v4 그래프에서 `view` 간선만 확장에서 뺀 방식(JSP 노드는 그 간선으로만 닿으므로 순위상 그래프에서 제거한 것과 같다). 요약 [logs/q27-statement-2026-12-03.json](logs/q27-statement-2026-12-03.json).

| 전략 | recall@10 | MRR | needs_graph r@5 | jpetstore recall@10 |
| --- | --- | --- | --- | --- |
| keyword_graph (기존 기획 근거) | 0.025 | 0.060 | 0.009 | 0.058 |
| vector_graph | 0.688 | 0.649 | 0.401 | 0.639 |
| hybrid_tests (JSP+statement) | 0.671 | 0.796 | 0.449 | 0.650 |
| hybrid_tests + statement만 | 0.684 | 0.804 | 0.531 | 0.681 |

- 정정(Q43 리뷰): statement 간선은 이미 `mybatis_mapper` 간선이 잇는 같은 파일 쌍(Java 매퍼 ↔ XML)에 같은 가중치 1.0으로 겹쳐 경로 단위 확장(`path_links`)에서 합쳐지므로 점수에 영향이 없다. 아래 개선은 JSP 뷰 간선을 뺀 효과다. statement 연결 코드는 Q43에서 제거했다.
- 판정: statement만 남긴 구성이 모든 지표에서 나아 채택했다. 연결 없는 변형(조건부 측정)은 필요하지 않아 측정하지 않았다. 채택 구성은 Q26 기준 (1) 0.684/0.804 ≫ 0.025/0.060, (2) MRR 0.804 > 0.649, (3) recall@10 0.684 ≥ 0.658을 모두 통과한다. 구현을 빌드 시점 그래프(`add_framework_links`에서 JSP 연결 삭제)로 옮긴 뒤 같은 환경에서 다시 돌려 수치가 같음을 확인했다(동일성 확인용 1회, 조정 아님, [logs/adopted-hybrid-2026-12-03.json](logs/adopted-hybrid-2026-12-03.json)).
- 기본값: `SOURCE_HYBRID_RETRIEVAL=true`, `DEMOTE_TESTS=True`, `FUSE_KEYWORD=True`. 측정용 간선 제외 설정은 제거했다.
- Q25 적용: (1) 프로젝트 생성은 프로젝트 advisory lock·업무 행 잠금 전에 `repositories.planning_vector`로 질문을 임베딩하고, 잠금 안의 `ready_basis`/`published_basis`에는 미리 계산한 벡터(실패 시 None → `keyword_graph`)를 넘겨 잠금 중 임베딩 호출을 없앴다. (2) live 동의 확인에서 fingerprint가 다르고 생성 근거가 `hybrid`면 벡터 없이(`keyword_graph`) 다시 계산해 미리보기의 대체 근거와 맞으면 그대로 생성한다. 미리보기 `hybrid` → 생성 시 임베딩 실패는 확인한 근거를 재현할 수 없어 기존처럼 409다.
- 회귀 테스트(opt-in, 실제 pgvector·Graphify): 미리보기 `keyword_graph` 후 생성 시 임베딩 정상 → 201이고 근거가 미리보기와 같음, 미리보기 `hybrid` → 생성도 같은 근거, 두 경우 모두 생성 중 임베딩 1회이며 그 시점에 잡힌 advisory lock이 0개임을 다른 연결에서 확인. 표준 테스트: 미리 계산한 벡터/None 경로가 임베딩을 호출하지 않음.

### Q33: feat/ai-perf-retrieval 키워드 점수 비교 (2026-12-03, JS 승인)

- 비교 대상: 브랜치 `feat/ai-perf-retrieval`(커밋 `c52744d`)의 `app/retrieval.py` DEFAULT. 식별자 분리·불용어 제거, IDF 가중, 무점수 발췌 제외, 규칙 파일 +3, 무적중 시 코드 키워드 복구. 그 브랜치 작업 기록: 그 브랜치의 `.agents/workflow/JS/2026-12-03-ai-perf-retrieval/README.md`(이 브랜치에는 없는 파일, `git show feat/ai-perf-retrieval:.agents/workflow/JS/2026-12-03-ai-perf-retrieval/README.md`). 그 브랜치·worktree는 읽기만 했다.
- 옮긴 코드: `PRJ/scripts/knowledge_retrieval/ai_perf_keyword.py`(평가 전용, 제품은 import하지 않음). 원본 `retrieval.rank(DEFAULT)` + `drop_zero`와 같은 순서·시드를 내는지 PRJ 파일 178개·요청 30개(골든 28 + 코드 키워드·식별자 질의 2)로 대조해 불일치 0을 확인했다(scratch 대조, 커밋 안 함).
- 전략: `ai_perf_keyword` = 그 브랜치 `planning_context`(v3 그래프 이웃 +2 포함). `hybrid_aiperf` = 채택 구성(`hybrid_tests`, v4. 당시 statement 연결 포함이었으나 점수 영향 없음, Q43 정정)에서 키워드 목록과 파일 안 발췌 점수만 그 점수로 바꾼 것. 무점수 제외는 키워드 목록에만 적용(원래도 점수 0 경로는 목록에 없음), 벡터·그래프 후보는 그대로. 규칙 파일은 하이브리드에서 별도 몫이라 +3은 영향이 없다. `_fb_keyword`(인덱스 없음)·`_fb_keyword_graph`(질문 벡터 없음)는 각 구성의 fallback 경로를 강제한 것이다. 1회 측정, 조정 없음, 케이스 오류 0. 같은 실행의 `hybrid_tests`는 채택 기록과 같은 0.684 / 0.804. 요약 [logs/q33-ai-perf-2026-12-03.json](logs/q33-ai-perf-2026-12-03.json).

| 전략 (28 케이스) | recall@5 | recall@10 | MRR | needs_graph r@5 | studio r@10 / MRR | jpetstore r@10 / MRR |
| --- | --- | --- | --- | --- | --- | --- |
| keyword (꺼짐, 인덱스 없음) | 0.006 | 0.025 | 0.062 | 0.009 | 0.000 / 0.047 | 0.058 / 0.081 |
| keyword_graph (꺼짐) | 0.006 | 0.025 | 0.060 | 0.009 | 0.000 / 0.044 | 0.058 / 0.081 |
| ai_perf_keyword | 0.071 | 0.146 | 0.094 | 0.093 | 0.255 / 0.164 | 0.000 / 0.000 |
| vector_graph | 0.451 | 0.688 | 0.649 | 0.401 | 0.724 / 0.650 | 0.639 / 0.649 |
| **hybrid_tests (채택 구성)** | 0.556 | **0.684** | **0.804** | 0.531 | 0.688 / 0.771 | 0.681 / 0.847 |
| hybrid_aiperf | 0.526 | 0.649 | 0.717 | 0.485 | 0.625 / 0.620 | 0.681 / 0.847 |
| hybrid_tests_fb_keyword | 0.214 | 0.311 | 0.362 | 0.204 | 0.484 / 0.565 | 0.079 / 0.091 |
| hybrid_aiperf_fb_keyword | 0.113 | 0.156 | 0.204 | 0.102 | 0.213 / 0.288 | 0.079 / 0.091 |
| hybrid_tests_fb_keyword_graph | 0.176 | 0.311 | 0.244 | 0.143 | 0.484 / 0.358 | 0.079 / 0.091 |
| hybrid_aiperf_fb_keyword_graph | 0.143 | 0.198 | 0.222 | 0.148 | 0.286 / 0.320 | 0.079 / 0.091 |

- 판정: `hybrid_aiperf`가 채택 구성보다 recall@10(0.649 < 0.684)과 MRR(0.717 < 0.804) 모두 낮아 **제품 경로에 반영하지 않는다**. fallback 두 경로도 모두 낮다. 제품 코드·rules 문서는 바꾸지 않았다.
- 관찰: 차이는 studio에서만 났다(jpetstore는 한국어 요청이 영어 코드와 일치하지 않아 두 점수 모두 키워드 목록이 비어 같음). studio 9개 케이스가 달라졌고 recall@10은 studio-03만 올랐으며 studio-01·13·14가 내려갔다. MRR은 studio-10만 올랐고 studio-04·06·11·12·13·14가 내려갔다. IDF가 드문 한국어 UI 문자열·문서 단어에 큰 가중을 줘 키워드 1위가 정답이 아닌 파일로 바뀐 경우가 많았다. 단독 `ai_perf_keyword`는 규칙 파일 가산을 100에서 3으로 낮춘 효과로 기존 keyword_graph보다 높지만(0.146 / 0.094), 규칙 파일을 뺀 순위(`:no_rules`)는 0.158 / 0.128로 기존 `keyword_graph:no_rules` 0.230 / 0.193보다 낮다. jpetstore에서는 무점수 제외 때문에 근거가 README 1개만 남았다.
- `feat/ai-perf-retrieval` 닫기 권장: (1) 이 브랜치의 기본 경로는 `hybrid_evidence`이고 그 키워드 점수를 얹으면 recall@10·MRR이 함께 내려간다. (2) 인덱스·벡터가 없는 fallback에서도 기존 점수보다 낮다. (3) 그 브랜치의 지표(합성셋 file_recall@40 개선)는 이 골든셋의 recall@10·MRR로 옮겨지지 않았다. (4) 무점수 제외는 키워드 일치가 없는 저장소(jpetstore)에서 근거를 규칙 파일만 남겨 벡터·그래프가 없는 환경 품질을 낮춘다. 그 브랜치 자체는 삭제·수정하지 않았다. 닫기는 JS 결정으로 남긴다.

### Q43: 리뷰 지적 반영 (2026-12-03, JS 승인)

gpt-reviewer 리뷰 지적을 반영했다. 수정마다 회귀 테스트를 붙였다.

| 지적 | 수정 | 회귀 테스트 |
| --- | --- | --- |
| #2 생성 요청의 임베딩 순서 | `create_project`가 잠금 없는 읽기로 재요청·분기 원본·소유권 또는 배정·게시 스냅샷 연결을 확인한 뒤, 트랜잭션을 닫고 `planning_vector`를 호출한다. 잠금 트랜잭션은 모두 다시 검사한다. 재요청과 권한 없는 요청은 임베딩 0회 | 표준: 다른 사용자, 다른 스냅샷, 없는 분기 원본, 미배정 사용자, 게시 스냅샷 불일치에서 0회. 재요청·ID 재사용 409에서 추가 호출 없음. 호출 시점에 열린 트랜잭션 0 |
| #3 미리보기 임베딩 | `preview`가 접근 확인 연결을 닫은 뒤 임베딩하고, 새 연결에서 다시 확인하며 근거를 계산한다. `docs/spec/README.md`에 질문 텍스트가 임베딩 서버로 전달됨(생성 모델 호출 없음)을 명시했다 | 표준: 권한 없는 미리보기 0회, 정상 미리보기는 열린 트랜잭션 0에서 1회 |
| #4 대기 중 v3 분석 | `retry`에서 실패 스냅샷의 분석 버전이 현재와 다르면 같은 커밋으로 현재 버전 스냅샷을 예약하고 현재 스냅샷을 옮긴다 | 표준: v3 예약 → 기본값 전환 → 실패 → 재시도 시 v4 스냅샷 생성·처리 |
| #5 벡터 후보 | `vector_paths`가 규칙 파일을 상한 전에 빼고 파일별 최고 청크로 순위를 매긴다(최대 40개 파일). 코드 벡터 후보가 없으면 `hybrid` 대신 `keyword_graph`로 기록한다. 규칙 발췌는 첫 유효 창을 쓴다 | opt-in: 실제 pgvector에서 상한 2개일 때 규칙 파일 제외, 파일별 최고 청크 위치. 표준: 규칙 파일만 맞은 벡터 결과는 `keyword_graph`, 빈 첫 창 다음 창 사용 |
| #6 statement 간선 | 점수 영향이 없어 `add_framework_links`·`mapper_root`·`mybatis_statement` 가중치를 제거했다. 이 README·rules·PR 본문의 개선 서술을 JSP 간선 제거 효과로 정정했다 | 기존 statement 테스트 삭제 |
| #8 지식 검색 간선 순서 | v4도 `--no-cluster`로 추출하고 복사본에 `graphify cluster-only --no-viz --no-label`을 실행해 커뮤니티만 붙인다. jpetstore에서 `cluster-only` 커뮤니티가 클러스터 추출과 833개 노드 모두 같음을 scratch에서 확인했다 | 표준: 가짜 Graphify로 간선 순서 보존·커뮤니티 병합. 측정: `vector_graph_v4` = `vector_graph` |
| #1 평가 DB 대상 | `check_target`이 libpq와 같은 방식(`conninfo_to_dict`)으로 URL을 해석해 쿼리의 host/hostaddr/dbname/service 재정의, 다중 호스트, 포트 생략을 거부한다. `PGHOST` 등을 지우고, 연결 뒤 `c.info`의 host·port·DB를 다시 확인한다 | scripts: 재정의 URL 8종 거부, 실제 연결 정보 비교 |
| #9 재사용 인덱스 | 인덱스의 임베딩 모델·Graphify 버전이 실행 옵션과 다르면 중단한다. 보고서 `repos`에 `index_embedding_model`을 남긴다 | scripts: 모델·버전 불일치 중단 |

재측정(1회, 유료 호출 없음, 격리 DB 54341, 실제 Graphify·Ollama, 케이스 오류 0). 요약 [logs/q43-review-fixes-2026-12-03.json](logs/q43-review-fixes-2026-12-03.json).

| 전략 (28 케이스) | recall@5 | recall@10 | MRR | needs_graph r@5 |
| --- | --- | --- | --- | --- |
| keyword_graph | 0.006 | 0.025 | 0.060 | 0.009 |
| vector_graph (v3) | 0.451 | 0.688 | 0.649 | 0.401 |
| vector_graph_v4 | 0.451 | 0.688 | 0.649 | 0.401 |
| hybrid_tests (수정 전 채택 기록) | 0.556 | 0.684 | 0.804 | 0.531 |
| **hybrid_tests (수정 후)** | 0.538 | **0.679** | **0.779** | 0.522 |
| hybrid_tests_fb_keyword (인덱스 없음) | 0.202 | 0.311 | 0.361 | 0.185 |
| hybrid_tests_fb_keyword_graph (벡터 없음) | 0.173 | 0.299 | 0.243 | 0.139 |

- Q26 기준 유지: (1) 0.679 / 0.779로 keyword_graph 0.025 / 0.060보다 명확히 높다. (2) MRR 0.779 > 0.649. (3) recall@10 0.679 ≥ 0.658. 기본값은 그대로 켜 둔다.
- 수정 전 대비 recall@10 −0.005, MRR −0.025. 9개 케이스가 달라졌다. recall@10은 studio-04·06·08, petstore-08이 오르고 studio-03·07, petstore-02·11이 내려갔다. 벡터 후보가 청크 40개에서 파일 40개로 바뀌고 규칙 파일이 빠진 영향이다(가중치 조정 없음).
- `vector_graph_v4`가 v3와 같아 지식 검색 API의 v4 회귀(이전 측정 0.669)가 없어졌다.

#7 지연 측정(수정하지 않음, 위 격리 DB의 v4 스냅샷, 골든 요청별 1회씩, 로컬 macOS, 밀리초 중앙값 / p95):

| 저장소 | 그래프(노드/간선/JSON) | 인덱스 행 읽기 | 인접 목록 `path_links` | 2-hop `expand` | 모듈 지도 | 질문 임베딩 | 벡터 조회 | `planning_context`(벡터 제공) | 키워드만 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| studio (189 파일, 청크 706) | 1,473 / 3,401 / 655KB | 9.2 / 14.5 | 0.6 / 0.7 | 0.5 / 0.6 | 0.7 / 0.7 | 20.5 / 35.4 | 10.1 | 141.9 / 156.7 | 118.5 |
| jpetstore (86 파일, 청크 179) | 463 / 1,339 / 350KB | 4.1 / 4.9 | 0.3 / 0.4 | 0.3 / 0.3 | 0.2 / 0.3 | 33.0 / 40.7 | 4.2 | 38.3 / 44.8 | 22.9 |

- 그래프 로드·인접 목록·모듈 지도는 합쳐 studio 약 11ms로 작다. 지연은 대부분 전체 파일 키워드 채점(studio 118ms)이다. 큰 저장소에서는 인덱스 행(그래프 JSON)이 커지므로 후속에서 측정한다.

### PR2 남은 작업

- 기존 knowledge-v3 스냅샷은 계속 쓸 수 있지만 클러스터(모듈 지도)가 없다. 새 근거 품질을 쓰려면 다시 분석하고 업무를 다시 게시한다. API·worker의 `SOURCE_HYBRID_RETRIEVAL`을 같게 맞춘다.
- 미리보기 `hybrid` → 생성 시 임베딩 장애는 409로 남는다(재시도 필요).
- 골든셋 28개 기준이며 실제 업무 저장소 품질은 미확인.
