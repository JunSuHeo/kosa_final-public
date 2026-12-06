# petstore-08 합격 테스트

요청: "주문 번호를 만드는 방식을 날짜가 포함된 번호로 바꾸고 싶어요."

## 공통

- 상태: SY 검토 대기 초안. 원래 SY 담당이며 2026-12-06 JS 세션의 에이전트가 썼다.
- 입력: `golden.json`의 요청 문장과 `mybatis/jpetstore-6` 커밋 `20055b5b`만 봤다. A군·B군 문서와 정답 경로 필드는 열지 않았다.
- 테스트 층: 실제 `src/main/webapp/WEB-INF/applicationContext.xml`(내장 HSQLDB, 서비스, 매퍼)을 띄우고 컨트롤러를 Spring이 만들게 한 뒤 MockMvc(standalone)로 URL을 호출한다. 메서드 시그니처·주입 방식이 바뀌어도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 만들어 DB를 초기화한다.
- 실행: 상위 [README](../README.md)의 명령.

## 확인하는 동작

| 테스트 | 확인 내용 |
| --- | --- |
| `newOrderNumberContainsTheOrderDate` | 주문 확정(`POST /order/new`, `confirmed=true`, 세션 주문) 뒤 주문 번호의 숫자에 주문 날짜 `yyMMdd`가 들어 있고(`yyyyMMdd`도 포함), 그 번호가 `orders` 행에 저장된다. |
| `ordersPlacedOnTheSameDayGetDifferentNumbers` | 같은 날 두 주문의 번호가 다르고 둘 다 저장된다. |

- 주문 번호: `Order`에서 이름이 `orderId/orderNo/orderNum/orderNumber`로 시작하는 읽기 속성 전부를 리플렉션으로 읽어 `String.valueOf`로 비교한다. id 타입을 int·long·String으로 바꾸거나 번호 속성을 따로 추가해도 컴파일·통과한다.
- 날짜: 시스템 시간대, UTC, Asia/Seoul의 오늘과 주문의 `orderDate` 중 하나면 된다. 숫자만 남겨 비교하므로 `2026-12-06-0001` 같은 문자열도 된다.
- 해석: 날짜 형식은 연-월-일 순서(`yyMMdd`·`yyyyMMdd`)만 인정한다. `ddMMyy` 같은 순서는 실패한다.
- 피할 수 없는 제약: 화면 표시용으로만 날짜를 붙이면(저장된 번호는 그대로) 통과하지 못한다.

## 원본 커밋 결과 (실측)

| 테스트 | 원본 | 정답 구현 A (int 유지, `yyMMdd*1000 + 순번`) | 정답 구현 B (long, `yyyyMMdd*10000 + 순번`, 스키마 bigint) |
| --- | --- | --- | --- |
| `newOrderNumberContainsTheOrderDate` | 실패 (번호 1000) | 통과 | 통과 |
| `ordersPlacedOnTheSameDayGetDifferentNumbers` | 통과 (기존 동작 보호) | 통과 | 통과 |
| 기존 테스트 98개 | 통과 | **1개 실패** | **1개 실패** |

## 기존 테스트와의 충돌

`OrderServiceTest.shouldCallTheMapperToInsert`는 주문 번호가 순번 그대로(100)라는 옛 동작을 고정한다. 요청을 구현하면 방식과 상관없이 깨진다(두 구현 모두 실패). "기존 테스트 회귀"로 셀지 JS·SY가 실행 전에 정해야 한다.
