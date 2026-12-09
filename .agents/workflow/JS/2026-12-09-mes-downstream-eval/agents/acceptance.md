# MES 합격 테스트 작업

- 목표: 고정 커밋과 요청만으로 7개 과제의 블라인드 합격 테스트 작성.
- 완료 조건: 과제별 독립 컴파일, 원본 실패·임시 정답 통과, 전체 조합 오프라인 실행을 실측한다.
- 계획: API와 H2 환경 조사 → 테스트와 임시 정답 작성 → Docker 온라인 의존성 확보 및 오프라인 검증 → 결과 기록.
- 범위: acceptance_mes와 이 기록. 원본 및 서비스는 수정하지 않는다.

## 진행 기록

- 입력은 요청 문장과 MES `b6cf54b`만 사용했다. 금지된 골든 경로와 평가 문서는 열지 않았다.
- 원본을 `/private/tmp/mes-acceptance-ffyPaUjk`에 `git archive`로 복사했다. 원본 체크아웃은 수정하지 않았다.
- 온라인 Docker에서 테스트 의존성을 받았고 테스트 코드 컴파일을 확인했다. 첫 컨텍스트 실행은 Redis health contributor 오류로 실패했다.
- Redis health 비활성화 후 오프라인 재실행은 reactive Redis 자동 설정과 모의 `RedisConnectionFactory` 타입 충돌로 컨텍스트가 실패했다. 이 실패는 업무 동작에 대한 검증 결과가 아니다.
- reactive 자동 설정을 추가로 제외하고 재검증 중이다. 현재 초안은 임시 복사본에만 있으며 합격 테스트로 채택하지 않았다.
- 공유 볼륨 `dse-gradle-mes` 잠금 충돌로 한 번 실패했다. 원본 캐시를 읽기 전용으로 복사한 `dse-gradle-mes-acceptance-js` 별도 볼륨으로 오프라인 실행했다.
- 네 과제 초안의 원본 오프라인 결과: be-b-24, be-e-24, be-b-37, be-d-07 각각 요청 검증 1개 실패·기존 동작 1개 통과. 정답 구현은 아직 검증 전이다.

## 완료: 테스트와 실측 결과

- 요청 문장과 고정 커밋만 사용했다. 금지된 golden 파일, `PRJ/.research`, 다른 worktree의 평가 문서·결과는 열지 않았다.
- 일곱 과제의 `files/`, `allowed_paths.txt`, `README.md`와 [공통 안내](../../../../../PRJ/scripts/downstream_eval/acceptance_mes/README.md)를 작성했다. 테스트는 과제마다 독립 Java 파일 1개와 테스트 메서드 2개다.
- 오프라인 원본 전체 조합은 14개 중 요청 검증 7개 실패, 유지 검증 7개 통과. 임시 정답 전체 조합은 14개 모두 통과했다. 아래 표의 원본/정답은 각 행에 적은 순서의 두 메서드 결과다.

| 과제 | 테스트 클래스 | 확인 동작 | 원본 | 임시 정답 |
| --- | --- | --- | --- | --- |
| be-d-13 | `MaterialInputOrderAcceptanceTest` | `listsRecordsInRegistrationOrder`: 등록 순서; `filtersByWorkOrder`: 다른 작업 제외 | 실패 / 통과 | 통과 / 통과 |
| be-b-37 | `ShipmentPlanOrderAcceptanceTest` | `cannotDeleteOrderWithShipmentPlan`: 계획 있는 수주 보존; `canDeleteOrderWithoutShipmentPlan`: 계획 없는 수주 삭제 | 실패 / 통과 | 통과 / 통과 |
| be-c-12 | `StaffNumberAcceptanceTest` | `generatedNumberStartsWithJoinYear`: 입사 연도; `twoNewStaffGetDistinctNumbers`: 사번 고유성 | 실패 / 통과 | 통과 / 통과 |
| be-b-24 | `ActivePriceAcceptanceTest` | `excludesExpiredPrice`: 어제 종료 단가 제외; `includesPriceEndingToday`: 오늘 종료 단가 유지 | 실패 / 통과 | 통과 / 통과 |
| be-e-24 | `CommonCodeAcceptanceTest` | `duplicateExistingCodeIsNotSaved`: 같은 항목의 코드 중복 방지; `sameCodeInDifferentGroupsIsAllowed`: 다른 항목의 동일 코드 허용 | 실패 / 통과 | 통과 / 통과 |
| be-d-07 | `ShipmentReportAcceptanceTest` | `rejectsReversedDates`: 역전 기간 저장 방지; `acceptsEqualDates`: 같은 날짜 저장 | 실패 / 통과 | 통과 / 통과 |
| be-a-01 | `FacilityModelAcceptanceTest` | `findsPartialModel`: 모델명 부분 검색; `stillFindsByName`: 설비명 검색 유지 | 실패 / 통과 | 통과 / 통과 |

- 일곱 테스트 소스를 모두 넣은 상태로 아래 명령을 원본과 임시 정답에 각각 실행했다. 두 실행 모두 별도 컨테이너·H2 메모리 DB와 `--network none`을 사용했다.

```sh
docker run --rm --network none -v dse-gradle-mes:/root/.gradle -v <checkout>:/ws -w /ws/mes_backend/mes eclipse-temurin:21-jdk bash -c "bash gradlew test --offline --no-daemon --tests 'com.mes.acceptance.*'"
```

- 각 테스트 파일만 별도로 넣고 `bash gradlew compileTestJava --offline --no-daemon`을 Docker 네트워크 차단 상태에서 실행했다. 7개 모두 컴파일 통과했다. 이는 개별 과제의 실행 결과가 아니라 개별 컴파일 검증이다.
- 온라인 최초 테스트 실행에서 의존성을 다운로드하고 컴파일을 확인했다. 초기 컨텍스트 오류는 Redis health 및 reactive 설정 문제였으며 테스트 전용 속성과 모의 연결로 해결했다. 공유 캐시 잠금에 의한 한 번의 실행 실패는 별도 캐시 복사본으로 진단했으며, 최종 원본·정답 검증은 하네스와 같은 `dse-gradle-mes` 볼륨으로 실행했다.
- H2 호환을 위해 설비 테스트가 `UNSIGNED` 도메인을 생성한다. 투입 순서 테스트는 역순 인덱스로 정렬 없는 결과를 드러낸다. 테스트 데이터는 트랜잭션 롤백으로 정리하며 전체 조합 실행을 확인했다.
- 검증하지 못한 과제: 없음. 다만 MySQL, 동시 요청, 실제 인증·서비스 동작은 검증하지 않았으며 테스트는 각 README에 적은 사례로 제한된다. 사번은 2024년 입사와 동일 연도 두 직원만 다룬다.
- 임시 정답은 `/private/tmp/mes-acceptance-ffyPaUjk`에만 작성했다. 제품 코드·의존성 파일을 바꾸지 않았고, 유료 모델 호출·커밋·push를 하지 않았다. 사전 등록에 명시된 테스트 작성자 모델·추론 설정과 현재 세션 설정의 일치 여부는 확인하지 못했다.

## 인계

- 결과는 사람 검토 전이며 평가 문서 생성과 채점 실행은 하지 않았다. 하네스가 클래스·메서드 이름으로 결과를 맞추므로 이름을 바꾸면 연결을 함께 확인해야 한다.
- 초기 H2 실행 실패, Gradle 캐시 잠금, 잘못된 직원 테스트 SQL은 각각 수정 후 재실행했으며 최종 결과에 섞지 않았다.
