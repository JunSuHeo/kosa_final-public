# MES 하위 코딩 평가 합격 테스트

상태: 작성 완료, 사람 검토 전. 요청 문장과 고정 커밋만 사용한 블라인드 테스트다. 평가 문서 및 골든 정답 경로는 열지 않았다.

| 과제 | 요청 | 테스트 |
| --- | --- | --- |
| [be-d-13](be-d-13/README.md) | 작업별 원료 투입 기록을 조회할 때 등록된 순서대로 정렬되어 나오게 해 주세요. | `MaterialInputOrderAcceptanceTest` 2개 |
| [be-b-37](be-b-37/README.md) | 출하계획이 잡혀 있는 수주는 삭제할 수 없게 막아 주세요. | `ShipmentPlanOrderAcceptanceTest` 2개 |
| [be-c-12](be-c-12/README.md) | 신규 직원 사번이 일련번호만 붙는데, 입사 연도가 앞에 들어간 형식으로 자동 부여되게 바꿔 주세요. | `StaffNumberAcceptanceTest` 2개 |
| [be-b-24](be-b-24/README.md) | 적용 종료일이 지난 단가가 아직 현재 적용 단가 목록에 보입니다. 오늘 기준으로 끝난 단가는 빠지게 해 주세요. | `ActivePriceAcceptanceTest` 2개 |
| [be-e-24](be-e-24/README.md) | 공통정보에서 같은 항목 안에 이미 있는 세부항목 코드로 새로 등록해도 막히지 않아 같은 코드가 둘이 됩니다. 겹치는 코드는 저장되지 않게 막아 주세요. | `CommonCodeAcceptanceTest` 2개 |
| [be-d-07](be-d-07/README.md) | 출하성적서를 저장할 때 측정 기간의 시작일이 종료일보다 늦으면 저장되지 않게 막아 주세요. | `ShipmentReportAcceptanceTest` 2개 |
| [be-a-01](be-a-01/README.md) | 설비 목록을 검색할 때 설비명이나 관리번호뿐 아니라 모델명 일부만 입력해도 해당 설비가 나오게 해 주세요. | `FacilityModelAcceptanceTest` 2개 |

`be-d-13`은 파일럿이고 `be-d-07`, `be-a-01`은 예비다.

## 구조

- `<과제>/files/`: MES 저장소 루트 기준 오버레이. 테스트 패키지는 `com.mes.acceptance`이며 각 과제는 독립된 테스트 소스 하나를 포함한다.
- `<과제>/allowed_paths.txt`: 구현 변경을 허용할 저장소 상대 경로 glob. `**`는 하위 경로에 매칭된다.
- `<과제>/README.md`: 요청, 검증 사례, 허용 구현, 원본과 임시 정답 실측 결과.

## 실행 조건 (실측)

대상 `uzini-1412/standard-single-process-mes` 커밋 `b6cf54b23959601d0f2523c141bbaeb02aefa1bc`. 온라인 Docker 실행으로 테스트 의존성을 받은 뒤 다음 명령을 사용했다. `<checkout>`은 별도 복사본이며 테스트 파일을 오버레이한 경로다.

```sh
docker run --rm --network none -v dse-gradle-mes:/root/.gradle -v <checkout>:/ws -w /ws/mes_backend/mes eclipse-temurin:21-jdk bash -c "bash gradlew test --offline --no-daemon --tests 'com.mes.acceptance.*'"
```

원본 전체 조합은 14개 중 요청 동작 7개 실패, 기존 동작 7개 통과였다. 임시 정답을 적용한 복사본은 14개 모두 통과했다. 각 과제의 독립 컴파일 결과는 작업 기록을 따른다. 원본 빌드와 테스트 의존성 파일은 수정하지 않았다.

각 테스트는 `@SpringBootTest`, MockMvc와 저장소의 H2 테스트 설정을 사용한다. Redis 연결 팩토리는 모의하고 Redis reactive 자동 설정과 health를 테스트 속성으로 제외한다. MockMvc는 인증 필터를 적용하지 않는다. H2 타입 별칭과 정렬 확인용 인덱스는 각각 해당 테스트에서만 만든다. DB 트랜잭션으로 테스트 데이터를 정리한다.

이 결과는 H2와 테스트 사례에 한정된다. MySQL의 동시성, 운영 인증과 실제 서비스는 검증하지 않았다. 임시 정답 구현은 검사기 검증을 위한 최소 예시이며 배포 가능한 구현이라는 뜻이 아니다.
