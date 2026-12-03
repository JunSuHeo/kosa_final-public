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

28개 케이스, 각 지표는 케이스 평균. 원본 JSON: [logs/baseline-2026-12-03.json](logs/baseline-2026-12-03.json)(경로·지표만, 코드 원문 없음).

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

- PR2 병합 기준은 `vector_graph`(원래 순서)와 비교한다. recall@10 0.788 이상, MRR 0.649 이상, needs_graph 케이스의 recall@5 0.401 초과(골든셋 검수 반영 재측정값 기준. 검수 전 수치는 0.415)를 모두 만족해야 한다.
- 기획 근거의 규칙 파일 +100점은 PR2에서 함께 고친다. 규칙 파일은 순위 경쟁에서 빼고 별도 몫(최대 3개)으로 넣는다.
- PR2는 골든셋 정답 검수(JS)가 끝난 뒤 시작한다.
