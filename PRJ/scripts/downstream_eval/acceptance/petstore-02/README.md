# petstore-02 합격 테스트

요청: "장바구니에 상품을 담을 때 재고가 없으면 담지 못하게 하고 안내 문구를 보여주고 싶어요."

## 공통

- 상태: SY 검토 대기 초안. 원래 SY 담당이며 2026-12-06 JS 세션의 에이전트가 썼다.
- 입력: `golden.json`의 요청 문장과 `mybatis/jpetstore-6` 커밋 `20055b5b`만 봤다. A군·B군 문서와 정답 경로 필드는 열지 않았다.
- 테스트 층: 실제 `src/main/webapp/WEB-INF/applicationContext.xml`(내장 HSQLDB, 서비스, 매퍼)을 띄우고 컨트롤러를 Spring이 만들게 한 뒤 MockMvc(standalone)로 URL을 호출한다. 메서드 시그니처·주입 방식이 바뀌어도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 만들어 DB를 초기화한다.
- 실행: 상위 [README](../README.md)의 명령.

## 확인하는 동작

| 테스트 | 확인 내용 |
| --- | --- |
| `outOfStockItemIsNotAddedAndUserIsTold` | EST-1 재고를 0으로 둔 뒤 `GET /cart/addItem?workingItemId=EST-1`. 세션·모델의 장바구니에 EST-1이 없고, 사용자 안내가 어딘가에 있다. |
| `inStockItemIsStillAdded` | 재고 있는 EST-2는 그대로 담긴다. |

- 안내로 인정하는 것(하나면 충분): 모델·세션 값 중 비어 있지 않은 문자열(또는 문자열 컬렉션·맵), 모델·세션 객체의 `message/msg/notice/error/warn/alert`가 들어간 이름의 문자열 속성, flash attribute, 4xx·5xx 응답, 위 이름이 들어간 redirect 쿼리 파라미터, 컨트롤러 밖으로 나온 예외. 문구 내용은 검사하지 않는다.
- 허용 구현: 오류 화면에 메시지, 장바구니 화면에 메시지, 상품 화면으로 redirect + flash, 예외 모두 통과한다. 컨트롤러 시그니처를 바꿔도 된다(MockMvc 호출).
- 해석: "담을 때"는 장바구니에 없던 상품을 처음 담는 경우로 본다. 이미 담긴 상품의 수량 증가와 재고보다 많은 수량은 검사하지 않는다.
- 피할 수 없는 제약: JSP에서만 막거나 안내하면(서버는 여전히 담음) 통과하지 못한다. 재고는 `inventory.qty`로 본다.

## 원본 커밋 결과 (실측)

| 테스트 | 원본 | 정답 구현 A (컨트롤러가 `message`와 오류 화면 반환) | 정답 구현 B (redirect + flash, 시그니처 변경) |
| --- | --- | --- | --- |
| `outOfStockItemIsNotAddedAndUserIsTold` | 실패 (EST-1이 담김, 재고 없음 표시만) | 통과 | 통과 |
| `inStockItemIsStillAdded` | 통과 (기존 동작 보호) | 통과 | 통과 |
| 기존 테스트 98개 | 통과 | 통과 | 통과 (B는 `CartControllerTest` 호출부 인자를 함께 고침) |

변형 확인: 담지는 않지만 안내가 없는 구현은 `outOfStockItemIsNotAddedAndUserIsTold`가 안내 단언에서 실패했다(실측).
