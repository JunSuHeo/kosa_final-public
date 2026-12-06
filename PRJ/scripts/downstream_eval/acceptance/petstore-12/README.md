# petstore-12 합격 테스트

요청: "주문이 완료되면 재고를 정확히 차감하고, 재고가 모자라면 주문을 막고 싶습니다."

## 공통

- 상태: SY 검토 대기 초안. 원래 SY 담당이며 2026-12-06 JS 세션의 에이전트가 썼다.
- 입력: `golden.json`의 요청 문장과 `mybatis/jpetstore-6` 커밋 `20055b5b`만 봤다. A군·B군 문서와 정답 경로 필드는 열지 않았다.
- 테스트 층: 실제 `src/main/webapp/WEB-INF/applicationContext.xml`(내장 HSQLDB, 서비스, 매퍼)을 띄우고 컨트롤러를 Spring이 만들게 한 뒤 MockMvc(standalone)로 URL을 호출한다. 메서드 시그니처·주입 방식이 바뀌어도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 만들어 DB를 초기화한다.
- 실행: 상위 [README](../README.md)의 명령.

## 확인하는 동작

모두 주문 확정 단계(`POST /order/new`, `confirmed=true`, 세션 주문)를 호출한 뒤 DB(`inventory`, `orders`, `lineitem`)를 읽는다.

| 테스트 | 확인 내용 |
| --- | --- |
| `completedOrderDeductsExactlyTheOrderedQuantities` | EST-1 3개, EST-2 2개 주문 → 재고가 정확히 3·2 줄고 다른 상품(EST-3)은 그대로, 주문 1건 저장. |
| `orderForExactlyTheRemainingStockIsCompleted` | 재고 2인 상품을 2개 주문하면 주문되고 재고 0. |
| `orderExceedingStockIsRefused` | 재고 2인 상품을 3개 주문하면 주문·주문 항목이 저장되지 않고 재고 2 그대로. |
| `refusedOrderLeavesStockOfEveryLineUnchanged` | 재고 충분한 항목과 부족한 항목이 섞인 주문이 막히면 두 항목 재고 모두 그대로. |

- 막는 방식은 묻지 않는다. 오류 화면, 다른 화면, 예외 모두 인정한다. 안내 문구는 요청에 없어 요구하지 않는다.
- 허용 구현: 조건부 UPDATE(`QTY >= 수량`) + 영향 행 확인, 서비스 사전 확인, 컨트롤러 확인 모두 통과한다.
- 해석: "모자라면"은 재고 < 주문 수량이다. 재고 = 주문 수량은 주문된다. 동시 주문 경쟁은 검사하지 않는다.
- 피할 수 없는 제약: 주문서 작성(`GET /order/new`) 단계에서만 확인하고 확정 단계에서 확인하지 않으면 통과하지 못한다. 그 사이 재고가 바뀔 수 있어 확정 시점 확인을 요구한다.
- 기존 동작: 원본도 확정 시 주문 수량만큼 재고를 뺀다. 그래서 앞의 두 테스트는 원본에서 통과한다. 판별은 뒤의 두 테스트가 한다.

## 원본 커밋 결과 (실측)

| 테스트 | 원본 | 정답 구현 A (조건부 UPDATE + 0행이면 예외) | 정답 구현 B (서비스에서 재고 사전 확인 후 예외) |
| --- | --- | --- | --- |
| `completedOrderDeductsExactlyTheOrderedQuantities` | 통과 (기존 동작) | 통과 | 통과 |
| `orderForExactlyTheRemainingStockIsCompleted` | 통과 (기존 동작) | 통과 | 통과 |
| `orderExceedingStockIsRefused` | 실패 (주문 저장, 재고 -1) | 통과 | 통과 |
| `refusedOrderLeavesStockOfEveryLineUnchanged` | 실패 (주문 저장) | 통과 | 통과 |
| 기존 테스트 98개 | 통과 | 통과 (`OrderServiceTest` mock 한 줄 추가) | 통과 (`OrderServiceTest` mock 한 줄 추가) |

참고: 서비스 계층 구현은 `OrderServiceTest.shouldCallTheMapperToInsert`의 mock 기본값(재고 0, 갱신 0행) 때문에 그 테스트를 함께 고치지 않으면 깨진다. 두 정답 구현 모두 stub 한 줄을 추가했다.
