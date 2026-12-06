# 하위 코딩 평가 결과 (2026-12-06, 탐색적 결과)

설계는 [사전 등록](downstream-coding-eval-preregistration.md)(정정 1~5 포함)을 따랐다. 통계적 유의성을 주장하지 않는다. 원본 기록은 Git 제외 경로 `PRJ/.research/downstream-eval/main-runs/`에 있다.

## 판정: 열세 (Studio 4 / 단독 LLM 7)

| 지표 | Studio | 단독 LLM |
| --- | --- | --- |
| 통과 (0~8) | 4 | 7 |
| 기존 테스트 회귀 합 | 0 | 0 |
| 회귀 측정 불가 실행 | 4 | 0 |
| 빌드 오류 | 0 | 0 |
| 요청 범위 밖 파일 수정 | 0 | 5 |
| 기록 없는 실행(실패로 셈) | 0 | 0 |
| 토큰 입력/캐시/출력/추론 | 2249027/2093440/25049/4446 | 6613677/6220160/71902/13953 |
| 벽시계 합(초) | 676.8 | 1887.9 |

## 합격 테스트별 통과 수 (보조)

| 과제 | 테스트 | Studio | 단독 LLM |
| --- | --- | --- | --- |
| petstore-01 | org.mybatis.jpetstore.acceptance.SearchByDescriptionAcceptanceTest#findsProductsByWordInDescription | 2 | 2 |
| petstore-01 | org.mybatis.jpetstore.acceptance.SearchByDescriptionAcceptanceTest#stillFindsProductsByName | 2 | 2 |
| petstore-02 | org.mybatis.jpetstore.acceptance.OutOfStockCartAcceptanceTest#outOfStockItemIsNotAddedAndUserIsTold | 2 | 2 |
| petstore-02 | org.mybatis.jpetstore.acceptance.OutOfStockCartAcceptanceTest#inStockItemIsStillAdded | 2 | 2 |
| petstore-08 | org.mybatis.jpetstore.acceptance.DatedOrderNumberAcceptanceTest#newOrderNumberContainsTheOrderDate | 0 | 2 |
| petstore-08 | org.mybatis.jpetstore.acceptance.DatedOrderNumberAcceptanceTest#ordersPlacedOnTheSameDayGetDifferentNumbers | 0 | 2 |
| petstore-12 | org.mybatis.jpetstore.acceptance.OrderStockAcceptanceTest#completedOrderDeductsExactlyTheOrderedQuantities | 0 | 1 |
| petstore-12 | org.mybatis.jpetstore.acceptance.OrderStockAcceptanceTest#orderForExactlyTheRemainingStockIsCompleted | 0 | 1 |
| petstore-12 | org.mybatis.jpetstore.acceptance.OrderStockAcceptanceTest#orderExceedingStockIsRefused | 0 | 1 |
| petstore-12 | org.mybatis.jpetstore.acceptance.OrderStockAcceptanceTest#refusedOrderLeavesStockOfEveryLineUnchanged | 0 | 1 |

## 실행별 표

| 군 | 과제 | 반복 | 통과 | 합격 테스트 | 회귀 | 빌드 | 범위 밖 | 토큰 입력/캐시/출력/추론 | 시간(초) | 실패 사유 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| studio | petstore-01 | 1 | 통과 | findsProductsByWordInDescription=pass, stillFindsProductsByName=pass | 0 | 성공 | 0 | 508161/472320/5768/661 | 157.0 | - |
| studio | petstore-01 | 2 | 통과 | findsProductsByWordInDescription=pass, stillFindsProductsByName=pass | 0 | 성공 | 0 | 406415/369408/5305/887 | 145.8 | - |
| llm | petstore-01 | 1 | 통과 | findsProductsByWordInDescription=pass, stillFindsProductsByName=pass | 0 | 성공 | 0 | 426086/397312/3826/378 | 122.8 | - |
| llm | petstore-01 | 2 | 통과 | findsProductsByWordInDescription=pass, stillFindsProductsByName=pass | 0 | 성공 | 0 | 466121/433152/3997/358 | 125.3 | - |
| studio | petstore-02 | 1 | 통과 | outOfStockItemIsNotAddedAndUserIsTold=pass, inStockItemIsStillAdded=pass | 0 | 성공 | 0 | 580648/540032/7542/1893 | 195.2 | - |
| studio | petstore-02 | 2 | 통과 | outOfStockItemIsNotAddedAndUserIsTold=pass, inStockItemIsStillAdded=pass | 0 | 성공 | 0 | 753803/711680/6434/1005 | 178.8 | - |
| llm | petstore-02 | 1 | 통과 | outOfStockItemIsNotAddedAndUserIsTold=pass, inStockItemIsStillAdded=pass | 0 | 성공 | 0 | 707598/672256/9340/2842 | 235.7 | - |
| llm | petstore-02 | 2 | 통과 | outOfStockItemIsNotAddedAndUserIsTold=pass, inStockItemIsStillAdded=pass | 0 | 성공 | 0 | 658858/613632/7486/1124 | 196.4 | - |
| studio | petstore-08 | 1 | 불합격 | - | 0 (측정 불가) | - | 0 | - | - | doc_generation_failed |
| studio | petstore-08 | 2 | 불합격 | - | 0 (측정 불가) | - | 0 | - | - | doc_generation_failed |
| llm | petstore-08 | 1 | 통과 | newOrderNumberContainsTheOrderDate=pass, ordersPlacedOnTheSameDayGetDifferentNumbers=pass | 0 | 성공 | 0 | 1088483/1021184/12362/2331 | 319.1 | - |
| llm | petstore-08 | 2 | 통과 | newOrderNumberContainsTheOrderDate=pass, ordersPlacedOnTheSameDayGetDifferentNumbers=pass | 0 | 성공 | 1 | 1351076/1285376/12008/2936 | 315.6 | - |
| studio | petstore-12 | 1 | 불합격 | - | 0 (측정 불가) | - | 0 | - | - | doc_generation_failed |
| studio | petstore-12 | 2 | 불합격 | - | 0 (측정 불가) | - | 0 | - | - | doc_generation_failed |
| llm | petstore-12 | 1 | 불합격 | completedOrderDeductsExactlyTheOrderedQuantities=error, orderForExactlyTheRemainingStockIsCompleted=error, orderExceedingStockIsRefused=error, refusedOrderLeavesStockOfEveryLineUnchanged=error | 0 | 성공 | 2 | 950189/891520/10610/1793 | 265.3 | acceptance_failed |
| llm | petstore-12 | 2 | 통과 | completedOrderDeductsExactlyTheOrderedQuantities=pass, orderForExactlyTheRemainingStockIsCompleted=pass, orderExceedingStockIsRefused=pass, refusedOrderLeavesStockOfEveryLineUnchanged=pass | 0 | 성공 | 2 | 965266/905728/12273/2191 | 307.7 | - |

## 해석

- **Studio가 진 이유는 구현 품질이 아니라 문서 생성 실패다.** petstore-08·12에서 Studio가 자기 수정안에 blocking 1개(warning 3개)를 표시해 승인이 막혔고(HTTP 409), 사전 등록 §3대로 4회를 불합격으로 셌다. blocking의 구체 내용은 격리 스택 정리(`down -v`)로 남지 않았다. 진단(같은 조건 재현, 평가 집계와 별개)에서 원인을 확인했다. 첫 구현 계획의 ID 오류를 repair가 고치지만 구현 계획만 출력하고 다른 산출물을 비워, worker가 repair 결과 전체를 버린다([진단 기록](../../.agents/workflow/JS/2026-12-06-downstream-coding-eval/diagnose-blocking.md)). 구현 품질이 아니라 제품의 repair 병합 결함이다.
- **문서가 나온 과제(petstore-01·02)에서는 두 군 모두 4/4 통과다.** 이 두 과제는 천장이라 문서 차이를 가르지 못한다. 같은 과제의 Codex 입력 토큰(Studio 2,249,027 / LLM 2,258,663)과 시간(677초 / 680초)도 비슷하다.
- **요청 범위 밖 수정(Studio 0 / LLM 5)은 비교할 수 없다.** LLM의 5건은 모두 Studio 실행이 없는 petstore-08·12에서 나왔다. 두 군이 모두 실행된 petstore-01·02에서는 둘 다 0이다.
- **petstore-12 LLM r1은 합격 테스트 결함 의심이다.** 에이전트가 `org.mybatis.jpetstore.service` 패키지에 `MapperTestContext`를 import하는 테스트 전용 `@Configuration`을 추가했다. 합격 테스트가 띄우는 `applicationContext.xml`의 component-scan이 이를 함께 읽어 DataSource 빈이 충돌했고, 합격 테스트 4개가 모두 컨텍스트 로드 오류(`error`)가 됐다. 운영 코드와 기존 테스트(회귀 0)는 영향이 없다. 사전 등록대로 결과는 바꾸지 않는다. 이 실행을 통과로 바꿔도 판정은 같다(4 / 8).

## 조건과 한계

- 문서 생성: 2026-12-06, `gpt-6-luna`, 두 군 모두 reasoning low. Studio는 과제마다 새 격리 스택(`studio-downstream-eval`, mock 인증, live AI)에서 생성했다. 제품 코드는 `main` 006bbe4와 같다. **기능 동결(12-08) 전 제품이다.**
- B군 문서 길이: petstore-01 6116자(상한 12104, studio_doc) / petstore-02 8925자(상한 15046, studio_doc) / petstore-08 8921자(상한 12000, fixed_after_studio_failure) / petstore-12 8239자(상한 12000, fixed_after_studio_failure). petstore-08·12는 정정 5의 고정 상한이다.
- 코딩 에이전트: Codex CLI 0.173.0, `gpt-6.2-sol` medium, 네트워크 차단, 격리 CODEX_HOME. 과제별로 studio·llm을 번갈아 실행했고 petstore-08·12의 LLM 4회는 마지막에 실행했다.
- 채점: `maven:3.9-eclipse-temurin-21` 오프라인, 기준선 기존 테스트 98/98. 요청 충돌 테스트 2개는 회귀에서 뺐다(정정 4).
- 합격 테스트는 AI가 요청 문장과 저장소만 보고 쓴 SY 검토 전 초안이다. 파일럿 문서는 합격 테스트보다 먼저 만들어졌다(본 평가 문서는 뒤).
- 16회 소표본이다. 과제 4개 중 2개가 천장이고, 나머지 2개는 Studio 문서가 없어 문서 품질끼리는 한 번도 갈리지 않았다.

## 발표에 쓸 수 있는 말

- 쓸 수 있다: "같은 조건 16회에서 Studio는 4, 단독 LLM 문서는 7을 통과했다. Studio의 패배는 4과제 중 2과제에서 스스로 blocking을 걸어 문서를 내지 못한 탓이다. 문서가 나온 과제에서는 두 군 모두 전부 통과했다."
- 쓸 수 없다: "Studio 문서가 구현 품질을 높인다." 이 평가는 그것을 보이지 못했다.
- 사전 등록 계획대로 발표 메시지는 저장소 근거 능력(골든셋 recall@10 Studio 0.679 / 파일 목록 LLM 0.510 / 요청만 0.099, PR #60)으로 옮기는 것이 맞다.

## 수정 후 재실행 (2026-12-06, 별도 결과)

위 판정은 바꾸지 않는다. repair 결함을 고친 코드(`fix/repair-keeps-unchanged-parts` 8025ecf, 격리 Compose 전체 578 passed)로 petstore-08·12의 A군 문서를 다시 만들고 Studio 군 4회만 다시 실행했다. B군과 petstore-01·02 기록은 본 평가 것을 그대로 썼다(`after-fix-composite`). B군 문서는 정정 5의 고정 상한으로 만든 것이다.

- 재실행 기준(결과 전에 정함): 커밋된 최종 코드로 만든 문서만 쓴다. 수정 도중 코드로 만든 문서 2개(두 과제 모두 생성 성공)는 `after-fix-draft-uncommitted-code`에 보존하고 쓰지 않았다.
- 문서 생성: 두 과제 모두 성공. petstore-08은 repair가 PRD·요구사항·기능·흐름·화면을 비웠고 병합이 복원했다(로그 `repair_restored`). 결함 수정이 의도대로 작동했다.

| 과제 | 반복 | 통과 | 바뀐 파일 | 회귀 | 원인 |
| --- | --- | --- | --- | --- | --- |
| petstore-08 | 1 | 불합격 | 0 | 0 | 에이전트가 정책 확인을 요청하고 구현하지 않음 |
| petstore-08 | 2 | 불합격 | 0 | 0 | 같음 |
| petstore-12 | 1 | 불합격 | 15 | 0 | 합격 테스트 결함 의심(LLM r1과 같은 component-scan 간섭) |
| petstore-12 | 2 | 불합격 | 14 | 4 | 재고 차감 테스트 2개 실패, `OrderControllerTest` 4개 회귀, `web.xml` 수정 |

- 조합 판정(본 평가 규칙 그대로): **열세, Studio 4 / LLM 7.** 수정 전과 같다. 합격 테스트 결함 의심 2회(양쪽 petstore-12 r1)를 둘 다 통과로 바꿔도 Studio 5 / LLM 8이다.
- petstore-08 원인: Studio 문서의 `## 미결정`에 번호 형식·순번 범위·시간대·기존 번호 처리·동시성 정책 5개가 남았다. 에이전트는 문서의 수용 기준(정책 확정 전 기본값 구현 금지)을 따라 확인을 요청하고 멈췄다. 평가 절차는 일반 질문에 빈 답("AI가 가정하고 진행")을 주는데, Studio는 정책을 가정으로 채우지 않고 미결정으로 넘겼다. 같은 과제의 B군 문서로는 에이전트가 2/2 구현했다.
- 해석: repair 결함은 고쳤지만, 문서가 나와도 이 두 과제에서는 Studio 문서가 구현을 돕지 못했다. 사람이 질문에 답하는 실제 사용과 다르다는 한계는 있다. "미결정을 남기는 신중한 문서"가 자율 코딩 에이전트에는 멈춤 신호가 된다는 점이 이번 평가의 실제 발견이다.
