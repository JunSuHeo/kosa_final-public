# petstore-06 합격 테스트 (파일럿)

요청: "카테고리 화면에서 상품을 이름순으로 정렬해서 보여주세요."

## 공통

- 상태: SY 검토 대기 초안. 원래 SY 담당이며 2026-12-06 JS 세션의 에이전트가 썼다.
- 입력: `golden.json`의 요청 문장과 `mybatis/jpetstore-6` 커밋 `20055b5b`만 봤다. A군·B군 문서와 정답 경로 필드는 열지 않았다.
- 테스트 층: 실제 `src/main/webapp/WEB-INF/applicationContext.xml`(내장 HSQLDB, 서비스, 매퍼)을 띄우고 컨트롤러를 Spring이 만들게 한 뒤 MockMvc(standalone)로 URL을 호출한다. 메서드 시그니처·주입 방식이 바뀌어도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 만들어 DB를 초기화한다.
- 실행: 상위 [README](../README.md)의 명령.

## 확인하는 동작

| 테스트 | 확인 내용 |
| --- | --- |
| `categoryPageListsProductsInNameOrder` | `GET /catalog/viewCategory?categoryId=X`(5개 카테고리 전부)의 모델 상품 목록이 이름 오름차순(대소문자 무시)이다. |
| `categoryPageStillListsEveryProductOfTheCategory` | 정렬 뒤에도 그 카테고리의 상품이 빠지거나 늘지 않는다(DB 조회와 비교). |

- 상품 목록은 모델의 `productList`, 없으면 모델에서 `Product`만 담은 컬렉션을 찾는다.
- 허용 구현: SQL `ORDER BY`, 서비스 정렬, 컨트롤러 정렬 모두 통과한다.
- 해석: "이름순"은 오름차순으로 본다. 초기 데이터의 상품 이름은 모두 대문자로 시작해 대소문자 처리 차이는 결과에 영향이 없다.
- 피할 수 없는 제약: JSP에서만 정렬하면 모델 목록이 그대로라 통과하지 못한다.

## 원본 커밋 결과 (실측)

| 테스트 | 원본 | 정답 구현 A (매퍼 XML `ORDER BY NAME`) | 정답 구현 B (컨트롤러에서 복사 후 정렬) |
| --- | --- | --- | --- |
| `categoryPageListsProductsInNameOrder` | 실패 (FISH: Angelfish, Tiger Shark, Koi, Goldfish) | 통과 | 통과 |
| `categoryPageStillListsEveryProductOfTheCategory` | 통과 (기존 동작 보호) | 통과 | 통과 |
| 기존 테스트 98개 | 통과 | 통과 | 통과 |
