# 코드 검색 평가 사전 등록 (골든셋 v4: 웹 저장소 27개)

- 작성: 2026-12-08 (Asia/Seoul), 케이스 작성·모델 호출·측정 전. 이 문서를 고친 뒤 잰 값은 고친 사실과 함께 보고한다.
- 기록: `.agents/workflow/JS/2026-12-08-retrieval-golden-v4/README.md`
- 선행: [골든셋 v3 사전 등록](retrieval-golden-v3-preregistration.md)(지표·작성 규칙), [LLM 비교](retrieval-tuning-llm-compare-results-2026-12-07.md), [내용 재정렬](retrieval-content-rerank-results-2026-12-08.md)

## 질문

v3까지의 결론(Studio + LLM 파일 선택 투표, 그리고 파일 내용 재정렬이 파일 목록만 받은 LLM보다 정답 파일을 더 많이 담는다)은 사실상 MES 한 저장소에서 나왔다. **다른 공개 웹 저장소 27개에서도 같은 결론이 나오는가.**

## 비교 (JS 결정, 2026-12-08: 세 가지만)

| 이름 | 뜻 |
| --- | --- |
| `llm_alone` | `gpt-6-luna`가 요청과 대상의 제품 분석 manifest 경로 목록(정렬)만 보고 최대 20개 파일을 고른다(제품 `planning_picks`와 같은 프롬프트·목록). 케이스마다 비교 상대 Studio 근거 묶음의 코드 파일 수(규칙 파일 제외) K개만큼 앞에서 자른다 |
| `llm_vote_w2` | Studio 하이브리드(키워드 0.5 + 임베딩 + 그래프 0.5) + 위 LLM 선택을 가중치 2 투표로 더한 것. 2026-12-08 main 제품 기본값과 같다 |
| `rerank_fill` | `llm_vote_w2` 마지막 융합 상위 30개 후보를 경로 + 파일 골격으로 `gpt-6-luna`에 보여 주고 다시 매긴 순서로 근거 묶음을 채운다. 규칙은 [내용 재정렬 사전 등록](retrieval-content-rerank-preregistration.md)과 같다(N = 30, 골격 1,200자, 재시도 없음, 실패는 `llm_vote_w2` 순서) |

- LLM 선택은 케이스마다 1회 호출하고, `llm_alone`과 `llm_vote_w2`·`rerank_fill`이 **같은 선택**을 쓴다. 재정렬도 케이스마다 1회. 예상 호출 약 1,080회(540 + 540). 검수 후 434개라 실제는 약 870회(434 + 434). 모델 `gpt-6-luna`, reasoning low.
- 키워드만·임베딩만·하이브리드만(투표 없음)은 측정하지 않는다(`llm_vote_w2` 결과에 검색기별 순위는 저장된다).

## 지표

- 주 지표: 근거 묶음 recall(v3와 같다). `llm_alone`은 앞 K개 안의 정답 비율.
- 부록: recall@5, recall@10, MRR, nDCG@10, precision@bundle, 묶음 파일 수. 호출 수·토큰·지연·실패.

## 판정

- 주 비교: `rerank_fill − llm_alone`. 부 비교: `llm_vote_w2 − llm_alone`, `rerank_fill − llm_vote_w2`. 각 비교의 K는 왼쪽 Studio 전략의 묶음 코드 파일 수다.
- 구간 두 가지(시드 20261207, 10,000회, 95% 백분위):
  1. **저장소 묶음 부트스트랩(주 판정)**: 저장소 27개를 복원 추출하고 뽑힌 저장소의 케이스를 모두 넣는다. 저장소 간 차이를 반영한다.
  2. 케이스 단위 짝지은 부트스트랩(v3와 같은 방식, 참고).
- "다른 저장소에서도 성립한다": 주 비교의 저장소 묶음 구간 아래 끝 > 0. 저장소별 평균 차이가 양수/0/음수인 저장소 수도 보고한다.
- 고르기·조정 단계는 없다. v4 결과를 보고 설정을 바꾸지 않는다. 불리한 결과도 그대로 보고한다.

## 대상

- 공개 GitHub 웹 애플리케이션 27개. 고른 기준: 업무형 웹 앱(쇼핑몰·관리자·ERP·예약·협업 등), 라이브러리·프레임워크·아카이브 제외, 제품 분석 대상 언어. 커밋은 2026-12-08 기본 브랜치 HEAD로 고정한다.
- 큰 저장소는 MES처럼 `analysis_paths`(분석 우선 경로)로 업무 모듈 하나를 지정해 제품 상한(360개·2.4MB) 안에 넣는다. 우선 경로는 케이스 작성 전에 정하고 바꾸지 않는다. 경로를 정할 때 GitHub 트리에서 제품 우선순위 규칙을 흉내 낸 시뮬레이션만 봤다(검색 결과는 보지 않았다).
- 사전 검토에서 뺀 후보: `medusajs/medusa`(규칙 파일 package.json·README가 상한 360개를 다 차지해 코드 0개), `mattermost/mattermost`(크기 상한에 걸려 코드 약 100개). 대신 `umami-software/umami`, `firefly-iii/firefly-iii`.
- 케이스 작성 전 분석 단계에서 바꾼 대상(검색 결과는 보지 않았다):
  - `formbricks/formbricks`, `chatwoot/chatwoot`: Git 트리 응답이 제품 상한(1MB)을 넘어 분석이 실패했다. `monicahq/monica`, `Chocobozzz/PeerTube`로 바꿨다.
  - `firefly-iii/firefly-iii`: 파일 머리말의 이메일 때문에 민감 정보 제외가 351개 나와 분석 파일이 9개뿐이었다. `saleor/saleor-dashboard`로 바꿨다.
  - `usememos/memos`: 처음 정한 우선 경로 `server/router`가 고정 커밋에 없었다. `server/api`로 고쳐 다시 분석했고 그 전에 쓴 케이스는 버렸다.
  - PeerTube: 첫 분석의 지식 단계가 `embedding_or_storage`로 실패해 같은 설정으로 다시 분석했다(`peertube2`).
- 저장소 표(커밋·우선 경로·실측 분석 파일 수)는 아래 [대상 표](#대상-표)에 측정 전 채운다.

## 케이스 작성 규칙

v3 규칙과 v3 확장 때 더한 규칙을 그대로 쓴다.

- 대상마다 20개, 합계 540개. 작성자는 AI(**Claude Haiku**, JS 요청 2026-12-08)다. 대상 하나를 요청 유형별 작성자 4명이 5개씩 나눠 쓴다(feature·change·bugfix·policy). v3(Opus)보다 작은 모델이라 정답 오류가 더 많을 수 있고, 아래 전수 교차 판정으로 고친다. 고정 커밋 코드를 읽고 정답 파일 → 파일별 근거 한 줄 → 요청 문장 순서로 쓴다. 작성 중 Studio 검색·평가 스크립트·LLM 선택을 실행하거나 보지 않는다.
- 정답은 "이 요청을 구현할 때 고치거나 반드시 읽어야 하는 기존 파일"이다. 그 대상의 실측 분석 manifest 안 파일만 쓴다. 문서·설정·잠금 파일과 규칙 파일, 테스트 파일은 정답에 넣지 않는다.
- 요청은 현업 기획자 말투의 한국어 한두 문장. 파일·클래스·함수·변수 이름과 코드 식별자, 영문 단어를 쓰지 않는다(제품명·일반 외래어 한글 표기는 허용). 자동 검사.
- 요청한 동작이 이미 있는지 확인한다. 대상 분석 범위 안에서 구현이 끝나야 한다. 근거에 사실과 다른 "추가"를 쓰지 않는다.
- 배분(대상별 20개): 그래프 필요 12 / 불필요 8. 정답 1개 4 / 2~4개 12 / 5개 이상 4. 요청 유형 feature·change·bugfix·policy 각 5. 작성자 한 명(5개)은 한 유형만 쓰고 그래프 필요 3 / 불필요 2, 정답 1개 1 / 2~4개 3 / 5개 이상 1을 지킨다.
- 유형별 작성자가 manifest 안에서 근거 있는 결함을 5개 찾지 못한 bugfix 자리는 억지로 채우지 않는다. 그 대상의 빈자리는 다른 Haiku 작성자가 feature·change·policy 케이스로 채우고, 그래프 필요·정답 수 배분은 대상 20개 목표에 가장 가깝게 맞춘다. 그래서 대상별 유형 수와 정답 수 배분은 목표와 다를 수 있으며, 실제 배분을 대상 표에 적는다. 병합 검사의 필수 조건은 대상별 20개, 그래프 필요 12개, 중복 제한이다.
- 중복 제한(대상별): 정답 묶음이 같은 케이스 최대 2개. 한 파일이 정답에 드는 케이스 최대 2개(10%). 작성자 사이에서 생긴 위반은 병합 때 형식 오류로 보고 측정 전에 고친다(해당 케이스를 다시 쓴다).

## 검수와 제외

- 측정 전 고칠 수 있는 것: 형식 오류(없는 경로, manifest 밖 파일, 식별자 누출, 배분·중복 위반).
- 전수 교차 판정: 다른 회사 모델(Codex)이 케이스마다 정답을 판정한다(맞음/틀림, 빠진 파일·불필요한 파일, 전제 오류·모호·범위 밖). 불일치는 Claude가 코드를 다시 읽어 최종 판정한다.
- JS 표본 검수: 무작위 30개(최종 판정이 바뀐 케이스 우선 절반). 오류율을 보고한다.
- 최종 판정으로 정답을 고친 `golden_v4_reviewed.json`이 주 수치다. 전제 오류·모호·범위 밖 케이스는 뺀다. 작성본 `golden_v4.json` 값도 함께 보고한다.
- 판정은 모델 호출·측정 전에 끝낸다. 결과를 본 뒤 점수를 이유로 케이스를 빼거나 고치지 않는다.

## 부록: 30개 저장소 합산

- v3의 MES·realworld·mall-tiny(476개)는 다시 재지 않는다. 2026-12-08 저장 결과(`llm_vote_w2`·`rerank_fill`, 저장 LLM 선택)로 같은 세 비교를 계산해 v4와 합친 30개 저장소 수치를 부록으로 보고한다(MES는 저장소 하나로 센다).

## 환경

- 격리 pgvector(Compose 프로젝트 `studio-golden-v4`, 127.0.0.1:54401, tmpfs), Graphify 0.9.124(`backend/graphify-requirements.txt`로 만든 scratch venv), 로컬 Ollama `embeddinggemma`. 서비스 DB는 쓰지 않는다.
- 클론은 고정 커밋 기준 `--depth 200` 얕은 가져오기다. 제품 분석은 트리·파일과 최근 커밋 20개만 읽으므로 결과는 전체 클론과 같아야 한다(경로 필터 `git log`가 200개 밖을 찾는 경우만 다를 수 있다).
- 파일 골격과 경로 목록이 OpenAI로 전송된다. 대상은 모두 공개 저장소다. 유료 호출은 JS 승인(2026-12-08, 선택지 A).

## 한계

- 정답은 실제 변경 이력이 아니라 AI가 코드를 읽고 정했다. 내용을 보고 정한 정답은 내용을 보는 재정렬에 유리할 수 있다.
- 제품 분석 상한 때문에 큰 저장소는 지정한 모듈 위주로만 평가된다. 저장소 전체를 대표하지 않는다.
- LLM 선택과 재정렬은 케이스당 1회다. 호출 간 변동은 v3 진단(확인용 MES 4/196 케이스 변동)으로 대신한다.
- 요청은 한국어, 코드는 영어다(일부 중국어 주석). 키워드 투표는 거의 작동하지 않는다.

## 대상 표

2026-12-08 측정 전 기록. 분석 파일은 제품 분석 manifest 수(상한 360), 검수 후는 `golden_v4_reviewed.json` 케이스 수다.

| id | 저장소 | 커밋 | 우선 경로 | 분석 파일 | 작성 | 검수 후 |
| --- | --- | --- | --- | ---: | ---: | ---: |
| mall | macrozheng/mall | dcaa93b315 | `mall-admin/src/main` | 358 | 20 | 17 |
| eladmin | elunez/eladmin | 99167bd037 | `eladmin/eladmin-system/src/main`, `eladmin-web/src/views`, `eladmin-web/src/api` | 356 | 20 | 19 |
| ruoyi | yangzongzhuan/RuoYi | b37ca7ad2f | `ruoyi-admin/src/main/java`, `ruoyi-system/src/main`, `ruoyi-admin/src/main/resources/templates/system` | 353 | 20 | 20 |
| litemall | linlinjava/litemall | a1ef964a71 | `litemall-admin-api/src/main`, `litemall-admin/src/views`, `litemall-admin/src/api`, `litemall-db/src/main/java` | 350 | 20 | 20 |
| shopizer | shopizer-ecommerce/shopizer | 6a4a0a65a3 | `sm-shop/src/main/java` | 348 | 20 | 19 |
| pig | pig-mesh/pig | 0d57d08ff0 | `pig-upms`, `pig-auth` | 167 | 20 | 19 |
| jeecgboot | jeecgboot/JeecgBoot | 909c804309 | `jeecg-boot/jeecg-module-system/jeecg-system-biz/src/main/java/org/jeecg/modules/system`, `jeecgboot-vue3/src/views/system` | 354 | 20 | 18 |
| halo | halo-dev/halo | 9a17b28fce | `application/src/main/java/run/halo/app/core`, `application/src/main/java/run/halo/app/content`, `ui/console-src/modules/contents` | 349 | 20 | 18 |
| usememos | usememos/memos | a8689b759a | `server/api`, `store`, `web/src/components` | 301 | 20 | 14 |
| calcom | calcom/cal.com | ae027bb70e | `packages/features/bookings`, `apps/web/modules/bookings` | 344 | 20 | 15 |
| documenso | documenso/documenso | 17e302a100 | `packages/trpc/server/document-router`, `packages/trpc/server/envelope-router`, `packages/lib/server-only/document`, `packages/lib/server-only/envelope`, `apps/remix/app/routes/_authenticated+` | 353 | 20 | 15 |
| immich | immich-app/immich | b3039cc2d0 | `server/src/services`, `server/src/controllers`, `server/src/dtos`, `server/src/repositories` | 329 | 20 | 16 |
| umami | umami-software/umami | 71b7be5424 | `src/app/api`, `src/queries`, `src/app/(main)/websites` | 347 | 20 | 18 |
| saleor | saleor/saleor | f2f4d44476 | `saleor/checkout`, `saleor/graphql/checkout`, `saleor/payment` | 347 | 20 | 16 |
| netbox | netbox-community/netbox | 5c266f71b9 | `netbox/dcim`, `netbox/ipam` | 351 | 20 | 19 |
| oscar | django-oscar/django-oscar | 9d1f73c00b | `src/oscar/apps` | 359 | 20 | 14 |
| mealie | mealie-recipes/mealie | 40e90111cf | `mealie/routes`, `mealie/services`, `mealie/schema`, `mealie/repos`, `mealie/db/models` | 355 | 20 | 16 |
| erpnext | frappe/erpnext | 2025975504 | `erpnext/selling`, `erpnext/stock/doctype` | 348 | 20 | 16 |
| bagisto | bagisto/bagisto | d1486e0f3f | `packages/Webkul/Sales`, `packages/Webkul/Checkout`, `packages/Webkul/Customer`, `packages/Webkul/Admin/src/Http` | 356 | 20 | 14 |
| akaunting | akaunting/akaunting | 982562d2b2 | `app/Http`, `app/Models`, `app/Jobs`, `app/Listeners` | 358 | 20 | 10 |
| kimai | kimai/kimai | 0d6c7a38d5 | `src/Controller`, `src/Entity`, `src/Repository`, `src/Timesheet`, `src/Invoice`, `src/Form` | 360 | 20 | 13 |
| solidus | solidusio/solidus | 92907db2d0 | `core/app/models`, `admin/app`, `api/app` | 359 | 20 | 17 |
| answer | apache/incubator-answer | 9e6ca4a01d | `internal/controller`, `internal/service`, `internal/repo`, `internal/schema`, `internal/entity`, `ui/src/pages` | 351 | 20 | 13 |
| gitea | go-gitea/gitea | b96167e6c7 | `routers/web/repo`, `services/issue`, `services/pull`, `models/issues` | 345 | 20 | 16 |
| monica | monicahq/monica | 0a44303b74 | `app/Http/Controllers/App/Vaults`, `app/ViewModels/Vaults`, `app/Models`, `app/Actions` | 359 | 20 | 12 |
| saleordash | saleor/saleor-dashboard | 70ce24d138 | `src/orders`, `src/discounts` | 354 | 20 | 14 |
| peertube2 | Chocobozzz/PeerTube | 7308ac244b | `server/core/controllers/api`, `server/core/models/video`, `client/src/app/+admin` | 352 | 20 | 16 |

## 작성·검수 기록 (측정 전)

- 작성본 540개(`golden_v4.json`, 형식 검사 OK): feature 144 / change 141 / bugfix 104 / policy 151, 정답 1개 111 / 2~4개 321 / 5개 이상 108, 그래프 필요 324.
  - bugfix 자리 26개는 근거 있는 결함을 찾지 못해 다른 유형으로 채웠다.
  - 작성자 사이 파일 중복 위반 69개 케이스는 측정 전에 다시 썼다.
- Codex 교차 판정(GPT-6.2 Sol, high, 읽기 전용, 워커 4개): correct 235 / fix 190 / out_of_scope 96 / ambiguous 10 / premise_error 9.
- 최종 판정(Claude Sonnet, 저장소별 에이전트 27개, correct가 아닌 305개): keep 36 / fix 163 / exclude 106.
  - fix 정답 중 manifest 밖 경로 2개(eladmin-b5, netbox-a4)는 기계적으로 뺐다.
- 주 수치 `golden_v4_reviewed.json`: 434개, 저장소당 10~20개.
  - 제외는 대부분 "화면·스키마·라우트 등 핵심 파일이 manifest 밖"이다. 이 때문에 akaunting·monica·kimai는 10~13개로 줄었다.
  - 저장소 묶음 부트스트랩은 저장소 단위로 뽑으므로 저장소별 케이스 수 차이를 그대로 둔다.
