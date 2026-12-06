# 하위 코딩 평가 합격 테스트 초안 (SY 검토 대기)

- 날짜: 2026-12-06 (Asia/Seoul)
- 상태: 완료 (초안). 원래 SY 담당([사전 등록](../../../../PRJ/docs/downstream-coding-eval-preregistration.md) §5·§8). SY 검토 뒤 확정한다.
- 담당 팀원: JS 세션에서 작성, 검토 SY
- 참여 AI 에이전트: Claude Code 서브에이전트(poteto-agent)
- 브랜치: `feat/downstream-eval-acceptance`
- 목표: 과제 5개(petstore-06 파일럿, 01, 02, 08, 12)의 합격 테스트와 허용 경로를 사전 등록 §5대로 만든다.
- 완료 조건: 과제마다 `files/` 테스트, `allowed_paths.txt`, `README.md`. 원본 커밋에서 새 동작 테스트가 실패하고, 정답 구현 두 가지에서 모두 통과함을 Docker 오프라인 Maven으로 확인.
- 산출물: [`PRJ/scripts/downstream_eval/acceptance/`](../../../../PRJ/scripts/downstream_eval/acceptance/README.md)

## 블라인드

- 입력은 `golden.json`의 jpetstore 케이스 `id`·`request`(jq로 두 필드만 추출)와 `repos`의 jpetstore 커밋, 고정 커밋 저장소뿐이다.
- 열거나 검색하지 않은 것: `PRJ/.research/` 전체(`downstream-eval/` 포함), 메인 체크아웃의 `PRJ/.research`, `golden.json`의 `expected_paths`·`expected_symbols` 값, `stage_pack_cases*.json`, `api_spec_cases*.json`. 키 이름 목록만 확인했다.

## 확인한 사실 (실측)

- jpetstore 구조: Spring MVC 컨트롤러(`@Autowired` 필드 주입) → 서비스 → MyBatis 매퍼 인터페이스·XML. 앱 설정 `WEB-INF/applicationContext.xml`은 내장 HSQLDB(`schema.sql`·`dataload.sql`), 서비스 스캔, 매퍼 스캔을 담는다. 기존 테스트는 Mockito 단위 테스트와 매퍼 테스트(`MapperTestContext`)다.
- 초기 데이터: 상품 16개·5개 카테고리, 재고(`inventory.qty`)는 모두 10000, 주문 순번 `ordernum` 1000.
- 원본도 주문 확정 시 주문 수량만큼 재고를 뺀다(`OrderService.insertOrder`). 부족 검사는 없다.
- 원본 카테고리 목록은 이름순이 아니다(FISH: Angelfish, Tiger Shark, Koi, Goldfish).
- 빌드: pom enforcer가 JDK 21 또는 25 이상을 요구해 지시된 `maven:3.9-eclipse-temurin-17`은 실패했다. `maven:3.9-eclipse-temurin-21`을 쓴다.
- 오프라인: `rewrite` 플러그인이 `-o`에서도 원격 POM을 찾아 실패한다. `-Drewrite.skip=true`면 `--network none -o`로 된다. 원본 기존 테스트 98개 통과, 약 12~20초.
- 빌드 중 formatter·impsort·license·whitespace 플러그인이 바뀐 파일과 새 파일을 다시 쓴다. 원본 체크아웃은 빌드 뒤에도 깨끗했다.

## 결정

- 테스트 층: 실제 `applicationContext.xml` + 컨트롤러를 Spring `createBean`으로 생성 + MockMvc standalone. SQL·서비스·컨트롤러 어디서 구현해도 통과하고, 컨트롤러 시그니처·주입 방식 변경에도 컴파일된다. 테스트 메서드마다 컨텍스트를 새로 띄워(`@DirtiesContext`) 재고·주문 상태를 격리했다. 테스트 트랜잭션 롤백 대신 이렇게 한 이유는 주문 차단 시 서비스 트랜잭션이 실제로 롤백되는지를 DB로 확인하기 위해서다.
- 과제별 보수적 해석과 피할 수 없는 제약(JSP만 수정하면 실패 등)은 각 과제 README에 적었다.
- petstore-08: 주문 번호를 `Order`의 `orderId/orderNo/orderNum/orderNumber` 계열 속성 전부에서 찾는다. id 타입 변경과 별도 번호 속성 추가를 모두 허용하기 위해서다.
- petstore-02: 안내는 모델·세션·flash·redirect 파라미터·오류 응답·예외 중 하나에 있으면 인정한다. 문구는 보지 않는다.
- petstore-12: 안내 문구는 요청에 없어 요구하지 않았다. 재고 = 주문 수량은 주문된다고 해석했다.
- 하네스와 공유하는 계약(경로·패키지·이름 규칙)은 바꾸지 않았다. 상위 `acceptance/README.md`를 추가해 실행 명령과 위 빌드 사실을 적었다.

## 검증 (모두 실측, Docker `--network none`, `mvn -o -B -Drewrite.skip=true test`, 볼륨 `dse-m2-acceptance`)

각 칸은 해당 과제의 합격 테스트 `files/`만 원본 체크아웃에 복사하고, 정답 구현도 그 과제 것만 적용한 격리 실행 결과다(과제 × {원본, A, B} = 15회). 정답 구현 코드는 scratch에만 있고 브랜치에 넣지 않았다.

| 과제 | 합격 테스트 | 원본 | 정답 구현 A | 정답 구현 B |
| --- | --- | --- | --- | --- |
| petstore-06 | 이름순 정렬 | 실패 | 통과 (매퍼 `ORDER BY NAME`) | 통과 (컨트롤러 정렬) |
| | 상품 누락 없음 | 통과 (기존 동작) | 통과 | 통과 |
| petstore-01 | 설명 단어 검색 | 실패 | 통과 (기존 쿼리에 `OR descn`) | 통과 (설명 전용 매퍼 + 서비스 병합) |
| | 이름 검색 유지 | 통과 (기존 동작) | 통과 | 통과 |
| petstore-02 | 재고 0 차단 + 안내 | 실패 | 통과 (오류 화면 + `message`) | 통과 (redirect + flash, 시그니처 변경) |
| | 재고 있는 상품 담기 | 통과 (기존 동작) | 통과 | 통과 |
| petstore-08 | 번호에 날짜 포함·저장 | 실패 | 통과 (int, `yyMMdd*1000+순번`) | 통과 (long, `yyyyMMdd*10000+순번`, bigint) |
| | 같은 날 번호 서로 다름 | 통과 (기존 동작) | 통과 | 통과 |
| petstore-12 | 정확한 차감 | 통과 (기존 동작) | 통과 (조건부 UPDATE + 예외) | 통과 (서비스 사전 확인 + 예외) |
| | 재고 = 수량이면 주문 | 통과 (기존 동작) | 통과 | 통과 |
| | 재고 부족 주문 차단 | 실패 | 통과 | 통과 |
| | 섞인 주문 차단 시 재고 불변 | 실패 | 통과 | 통과 |

기존 테스트 98개 결과:

| 과제 | 원본 | A | B |
| --- | --- | --- | --- |
| petstore-06 | 98 통과 | 98 통과 | 98 통과 |
| petstore-01 | 98 통과 | 1 실패 `ProductMapperTest.searchProductList` | 98 통과 |
| petstore-02 | 98 통과 | 98 통과 | 98 통과 (`CartControllerTest` 호출부 수정) |
| petstore-08 | 98 통과 | 1 실패 `OrderServiceTest.shouldCallTheMapperToInsert` | 같은 1 실패 |
| petstore-12 | 98 통과 | 98 통과 (`OrderServiceTest` stub 추가) | 98 통과 (`OrderServiceTest` stub 추가) |

- 추가 확인: 5개 과제 테스트를 한 체크아웃에 모두 넣은 실행에서도 원본은 새 동작 테스트 6개만 실패(110개 중), 구현 A·B는 합격 테스트 12개 모두 통과.
- 변형 확인: petstore-02에서 담지는 않지만 안내가 없는 구현은 안내 단언에서 실패했다.
- 허용 경로: 정답 구현 A·B가 바꾼 파일은 모두 해당 과제 `allowed_paths.txt`에 맞았다(Python `fnmatch`).
- 미실행: 실제 코딩 에이전트 결과물에 대한 실행, 하네스(`dse-m2-runner`)와의 연동.

## 남은 질문

1. 기존 테스트 충돌(JS·SY 결정 필요, 실행 전): petstore-08의 `OrderServiceTest.shouldCallTheMapperToInsert`는 순번 그대로의 번호(100)를 고정해 어떤 올바른 구현에서도 깨진다. petstore-01의 `ProductMapperTest.searchProductList`는 기존 쿼리를 고치는 구현에서 깨진다. 이 둘을 "기존 테스트 회귀"로 셀지, 제외 목록으로 둘지 사전 등록에 적어야 한다.
2. 하네스(SW): 이미지 `maven:3.9-eclipse-temurin-21`과 `-Drewrite.skip=true`가 필요하다. 변경 파일 수는 빌드 전에 세야 한다(빌드가 파일을 다시 씀).
3. 허용 경로는 넓게 잡았지만 새 패키지(예: `util/`)에 만든 도우미 클래스는 범위 밖으로 센다. 실행 전에 SY가 넓힐지 본다.
4. petstore-08 날짜 형식은 `yyMMdd`·`yyyyMMdd` 순서만 인정한다. 다른 순서를 인정할지 SY가 본다.
5. 사전 등록 §5는 합격 테스트를 문서 생성 전에 커밋하라고 한다. 파일럿 petstore-06 문서는 이미 생성되어 있다(같은 README 2단계 기록). 이 테스트는 그 문서를 보지 않고 썼지만 순서는 어긋난다. 결과 문서에 적어야 한다.
