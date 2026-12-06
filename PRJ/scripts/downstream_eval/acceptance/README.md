# 하위 코딩 평가 합격 테스트

[사전 등록](../../../docs/downstream-coding-eval-preregistration.md) §5의 과제별 합격 테스트다. 상태: SY 검토 대기 초안.

| 과제 | 요청 | 합격 테스트 |
| --- | --- | --- |
| [petstore-06](petstore-06/README.md) (파일럿) | 카테고리 화면 상품 이름순 정렬 | `CategoryProductSortAcceptanceTest` 2개 |
| [petstore-01](petstore-01/README.md) | 설명 단어로도 검색 | `SearchByDescriptionAcceptanceTest` 2개 |
| [petstore-02](petstore-02/README.md) | 재고 없으면 장바구니 담기 차단과 안내 | `OutOfStockCartAcceptanceTest` 2개 |
| [petstore-08](petstore-08/README.md) | 날짜 포함 주문 번호 | `DatedOrderNumberAcceptanceTest` 2개 |
| [petstore-12](petstore-12/README.md) | 주문 완료 시 재고 차감, 부족하면 차단 | `OrderStockAcceptanceTest` 4개 |

## 구조

- `<과제>/files/`: jpetstore 저장소 루트 기준 경로. 코딩 에이전트가 끝난 뒤 체크아웃 위에 그대로 복사한다. 테스트 패키지는 `org.mybatis.jpetstore.acceptance`, 이름은 `*AcceptanceTest`.
- `<과제>/allowed_paths.txt`: 바꿔도 되는 경로 glob. `**`는 하위 경로 전체이며 Python `fnmatch`로도 같은 결과다.
- `<과제>/README.md`: 확인하는 동작, 허용 구현, 원본·정답 구현 결과.

## 실행 조건 (실측)

대상: `mybatis/jpetstore-6` `20055b5b15e353bd8c91551589266136069993c3`.

```
docker run --rm --network none -v dse-m2-acceptance:/root/.m2 -v <checkout>:/work -w /work maven:3.9-eclipse-temurin-21 mvn -o -B -Drewrite.skip=true test
```

- JDK: pom의 enforcer가 JDK 21 또는 25 이상을 요구한다. `maven:3.9-eclipse-temurin-17`은 "17.0.20 is not in the allowed range [21,22),[25,26),..."로 실패해 `maven:3.9-eclipse-temurin-21`을 쓴다.
- 오프라인: 의존성을 받은 뒤에도 `rewrite`(OpenRewrite) 플러그인이 POM을 원격에서 다시 찾아 `-o`에서 실패한다. `-Drewrite.skip=true`로 끄면 `--network none -o`에서 된다. 이 플러그인은 사용하지 않는 import를 지우는 정리 단계라 테스트 결과와 무관하다.
- 빌드가 소스를 고친다: formatter·impsort·license·whitespace 플러그인이 빌드 중 파일을 다시 쓴다. 원본 체크아웃은 빌드 뒤에도 `git status`가 깨끗했다. 바꾼 파일과 새 파일은 다시 써질 수 있다(정답 구현의 `OrderService.java`와 합격 테스트에서 확인). 변경 파일 수는 빌드 전에 센다.
