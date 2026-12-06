# petstore-01 합격 테스트

요청: "상품 검색 시 상품 이름뿐 아니라 설명에 들어간 단어로도 찾을 수 있게 해 주세요."

## 공통

- 상태: SY 검토 대기 초안. 원래 SY 담당이며 2026-12-06 JS 세션의 에이전트가 썼다.
- 입력: `golden.json`의 요청 문장과 `mybatis/jpetstore-6` 커밋 `20055b5b`만 봤다. A군·B군 문서와 정답 경로 필드는 열지 않았다.
- 테스트 층: 실제 `src/main/webapp/WEB-INF/applicationContext.xml`(내장 HSQLDB, 서비스, 매퍼)을 띄우고 컨트롤러를 Spring이 만들게 한 뒤 MockMvc(standalone)로 URL을 호출한다. 메서드 시그니처·주입 방식이 바뀌어도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 만들어 DB를 초기화한다.
- 실행: 상위 [README](../README.md)의 명령.

## 확인하는 동작

| 테스트 | 확인 내용 |
| --- | --- |
| `findsProductsByWordInDescription` | `GET /catalog/searchProducts?keyword=companion` 결과가 설명에 그 단어가 있는 상품(K9-CW-01, AV-CB-01)만이다. `stress`는 AV-SB-02만이다. 두 단어는 어떤 상품 이름에도 없다. |
| `stillFindsProductsByName` | `retriever`로 이름 검색이 계속 된다(K9-RT-01, K9-RT-02 포함). |

- 허용 구현: 기존 쿼리에 `OR descn` 추가, 설명 전용 쿼리를 따로 두고 서비스에서 합치기, 컨트롤러에서 합치기 모두 통과한다. 중복 결과는 검사하지 않는다(`containsOnly`는 중복을 허용).
- 해석: 단어와 설명이 모두 소문자인 경우만 검사한다. 대소문자 무시 여부는 요청에 없어 요구하지 않는다. 모든 상품을 돌려주는 구현은 `containsOnly`에서 실패한다.
- 피할 수 없는 제약: 설명의 HTML(`<image src=...>`)도 문자열에 들어 있어 `fish`·`images` 같은 단어는 판별에 쓰지 않았다.

## 원본 커밋 결과 (실측)

| 테스트 | 원본 | 정답 구현 A (`searchProductList`에 `OR lower(descn) like`) | 정답 구현 B (설명 전용 매퍼 메서드 + 서비스 병합) |
| --- | --- | --- | --- |
| `findsProductsByWordInDescription` | 실패 (결과 없음) | 통과 | 통과 |
| `stillFindsProductsByName` | 통과 (기존 동작 보호) | 통과 | 통과 |
| 기존 테스트 98개 | 통과 | **1개 실패**: `ProductMapperTest.searchProductList` | 통과 |

## 기존 테스트와의 충돌

`ProductMapperTest.searchProductList`는 매퍼 `searchProductList`가 이름만 검색한다는 옛 동작(결과 8개)을 고정한다. 요청을 기존 매퍼 쿼리에서 구현하면 이 테스트가 깨진다(구현 A에서 16개). 이 실패는 요청을 올바르게 구현해도 생기므로 "기존 테스트 회귀"로 셀지 JS·SY가 실행 전에 정해야 한다.
