# JS 표본 검수지 (골든셋 v3)

30개다. 앞 20개는 Codex가 정답에 이의를 낸 케이스에서, 뒤 10개는 Codex가 동의한 케이스에서 뽑았다(시드 20261207). 케이스마다 "JS 판정"에 `맞음` / `틀림`과 이유 한 줄을 적는다. 볼 것은 하나다: 이 요청을 구현하려면 이 파일들을 고치거나 반드시 읽어야 하는가.

"Claude 판정(참고)"은 Claude(Opus 5.5)가 고정 커밋 코드를 읽고 적은 의견이다. 케이스 작성자와 같은 회사 모델이라 사람 검수를 대신하지 않는다. JS는 동의하면 `맞음`·`틀림`만 옮겨 적고, 다르면 JS 판단을 적는다.

코드: MES `uzini-1412/standard-single-process-mes` `b6cf54b`, realworld `ee17e31`, mall-tiny `a81ec47`.

## 1. be-b-29 (mes-backend, feature, 그래프 필요: 아니오)

- 요청: 출하실적 현황을 거래처를 골라서도 조회할 수 있게 해 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/shipment/dto/ShipmentResultDto.java` — 검색 요청에 거래처 필드 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/shipment/service/ShipmentResultService.java` — 페이징·엑셀 조회에 거래처 조건 전달
  - `mes_backend/mes/src/main/java/com/mes/domain/shipment/repository/ShipmentResultRepository.java` — 페이징·내보내기 검색 쿼리에 거래처 조건 추가
- Codex 판정: `wrong_file`, 빼라: `ShipmentResultDto.java` — SearchReq에 customerSq가 이미 있습니다. 페이징·카운트·엑셀 쿼리에 이 키를 전달하면 거래처를 정확히 고를 수 있습니다.
- Claude 판정(참고): 맞음 — SearchReq에 customerSq가 이미 있어 DTO는 고치지 않지만, 그 필드를 확인하려면 열어야 한다. 페이징·카운트·엑셀 쿼리는 지금 customerName만 거르므로 저장소·서비스 수정은 필요하다. 근거 문구 "필드 추가"는 사실과 다르다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 2. be-a-23 (mes-backend, policy, 그래프 필요: 예)

- 요청: 같은 검사 유형 안에서는 기준번호가 중복 등록되지 않도록 막아 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/inspect/service/InspectStandardService.java` — save 에서 중복 기준번호 검증 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/inspect/repository/InspectStandardRepository.java` — findByInspectTypeAndStdNo 로 중복 확인
  - `mes_backend/mes/src/main/java/com/mes/global/exception/ErrorCode.java` — 중복 기준번호 오류 코드 추가
- Codex 판정: `wrong_file`, 빼라: `ErrorCode.java` — 같은 유형의 기준번호를 조회하는 메서드가 이미 있습니다. 신규·수정의 중복 검증에 전용 오류 코드 추가는 필수가 아닙니다.
- Claude 판정(참고): 맞음 — 저장소에 findByInspectTypeAndStdNo가 이미 있다. 오류를 던지려면 ErrorCode에서 코드를 골라야 하므로(기존 COMMON_INFO_DUPLICATE 재사용 가능) 읽기는 필요하다. 근거 문구 "추가"만 틀렸다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 3. rw-15 (realworld, policy, 그래프 필요: 아니오)

- 요청: 보안 점검에서 비밀번호가 너무 짧다는 지적을 받았으니, 가입할 때와 정보를 바꿀 때 모두 비밀번호를 8자 이상으로 요구해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/application/user/RegisterParam.java` — password 필드에 최소 길이 검증 추가
  - `src/main/java/io/spring/application/user/UpdateUserParam.java` — 변경 비밀번호에 최소 길이 검증 추가(빈 값 허용 유지)
- Codex 판정: `missing_file`, 넣어라: `UpdateUserCommand.java` — GraphQL은 수정 DTO를 직접 생성하므로 UpdateUserCommand에서 검증을 연쇄 적용해야 비밀번호 길이 제한이 양쪽에 적용된다.
- Claude 판정(참고): 틀림 — UpdateUserCommand의 param 필드에 @Valid가 없다. GraphQL 수정 경로(UserMutation)는 UpdateUserParam을 직접 만들어 넘기므로, 이 파일을 고치지 않으면 "정보를 바꿀 때" 검증이 한쪽에서 빠진다. Codex 의견이 맞다.
- JS 판정: 틀림 — UpdateUserCommand의 param 필드에 @Valid가 없다. GraphQL 수정 경로(UserMutation)는 UpdateUserParam을 직접 만들어 넘기므로, 이 파일을 고치지 않으면 "정보를 바꿀 때" 검증이 한쪽에서 빠진다. Codex 의견이 맞다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 4. rw-36 (realworld, feature, 그래프 필요: 예)

- 요청: 회원 프로필에 개인 홈페이지나 블로그 주소를 적을 수 있는 항목을 추가해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/core/user/User.java` — 주소 필드와 update 처리 추가
  - `src/main/java/io/spring/application/user/UpdateUserParam.java` — 수정 요청에 주소 항목 추가
  - `src/main/java/io/spring/application/user/UserService.java` — updateUser에서 주소 전달
  - `src/main/resources/mapper/UserMapper.xml` — insert·update·resultMap에 주소 컬럼 추가
  - `src/main/java/io/spring/graphql/UserMutation.java` — updateUser 입력에서 주소 전달
- Codex 판정: `missing_file`, 넣어라: `ProfileQueryService.java`, `ProfileDatafetcher.java` — 저장한 주소를 표시하려면 프로필 조회와 GraphQL 응답에도 연결해야 하며, DTO·스키마·신규 마이그레이션은 매니페스트 밖이다.
- Claude 판정(참고): 틀림 — 항목을 저장만 하고 보여 주지 않으면 요청이 끝나지 않는다. 분석 범위에 있는 ProfileQueryService·ProfileDatafetcher가 조회 경로라 빠지면 안 된다.
- JS 판정: 틀림 — 항목을 저장만 하고 보여 주지 않으면 요청이 끝나지 않는다. 분석 범위에 있는 ProfileQueryService·ProfileDatafetcher가 조회 경로라 빠지면 안 된다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 5. rw-25 (realworld, policy, 그래프 필요: 아니오)

- 요청: 새 방식 앱의 무한 스크롤에서 한 번에 너무 많은 글이나 댓글을 요청하는 경우가 있으니 최대 50건으로 제한하고 초과하면 거절해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/application/CursorPageParameter.java` — MAX_LIMIT 상한 값 변경
  - `src/main/java/io/spring/graphql/ArticleDatafetcher.java` — 글 목록 요청 개수 초과 시 거절
  - `src/main/java/io/spring/graphql/CommentDatafetcher.java` — 댓글 목록 요청 개수 초과 시 거절
- Codex 판정: `wrong_file`, 빼라: `ArticleDatafetcher.java`, `CommentDatafetcher.java` — 글·댓글 목록이 모두 CursorPageParameter를 생성하므로 공통 생성자에서 50건 초과를 거절하면 된다.
- Claude 판정(참고): 맞음 — CursorPageParameter 생성자 하나로 거절할 수 있어 데이터페처 수정은 필수가 아니다. 다만 limit이 first/last에서 오는 호출부라 구현할 때 열어 보게 되고, 진입점에서 검증하는 설계도 타당하다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 6. fe-b-13 (mes-fe, feature, 그래프 필요: 아니오)

- 요청: 비가동현황에서 특정 비가동 유형이 발생한 날만 골라 볼 수 있도록 검색 조건에 비가동유형 선택을 추가해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/production/non-operation/useDowntimeStatusBoard.ts` — 유형 선택 상태와 visibleRows 필터 조건 추가
  - `mes_fe/src/app/pages/production/non-operation/DowntimeStatusBoardPage.tsx` — 검색 영역에 비가동유형 선택 상자 추가
- Codex 판정: `missing_file`, 넣어라: `downtimeBoardHelpers.ts` — 집계기가 0분으로 기록된 비가동의 유형을 버리므로 발생 여부로 검색하려면 집계에서도 유형을 보존해야 합니다.
- Claude 판정(참고): 틀림 — 유형별 값(downtimeByType)은 downtimeBoardHelpers의 집계에서 만들어지고 0분 기록은 유형이 버려진다(116행). 유형으로 거르려면 이 파일을 읽고 고쳐야 한다.
- JS 판정: 틀림 — 유형별 값(downtimeByType)은 downtimeBoardHelpers의 집계에서 만들어지고 0분 기록은 유형이 버려진다(116행). 유형으로 거르려면 이 파일을 읽고 고쳐야 한다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 7. rw-35 (realworld, bugfix, 그래프 필요: 예)

- 요청: 새 방식 앱의 팔로우 피드에서 태그가 많이 붙은 글이 섞이면 한 번에 보이는 글 수가 줄고 다음 페이지가 있는지 표시도 틀리니 고쳐 주세요.
- 정답 파일:
  - `src/main/resources/mapper/ArticleReadService.xml` — findArticlesOfAuthorsWithCursor가 태그 조인 행 단위로 개수를 자르는 문제 수정
  - `src/main/java/io/spring/infrastructure/mybatis/readservice/ArticleReadService.java` — 피드용 글 식별자 조회 메서드 추가
  - `src/main/java/io/spring/application/ArticleQueryService.java` — findUserFeedWithCursor를 식별자 조회 후 본문 조회 방식으로 변경
  - `src/main/java/io/spring/application/CursorPager.java` — 다음·이전 페이지 여부 계산 확인
  - `src/main/java/io/spring/graphql/ArticleDatafetcher.java` — getFeed의 페이지 정보 구성 확인
- Codex 판정: `wrong_file`, 빼라: `ArticleReadService.java`, `ArticleQueryService.java` — 기존 SQL에서 글 행을 먼저 제한하고 태그를 조인하면 되므로 별도 ID 조회 메서드와 자바 서비스 재구성은 선택 사항이다.
- Claude 판정(참고): 맞음 — 태그 조인 행 단위로 limit이 걸리는 버그가 실제로 있다(XML 134~155행). XML만 고쳐도 되지만, 비커서 피드가 쓰는 "ID 조회 후 본문 조회" 패턴을 따르는 설계도 타당하다. CursorPager·데이터페처는 증상(다음 페이지 표시) 확인용 읽기다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 8. fe-c-12 (mes-fe, feature, 그래프 필요: 예)

- 요청: 자금관리 목록에서 수금일자뿐 아니라 거래처명으로도 찾을 수 있게 하고, 상세를 보고 돌아와도 입력한 거래처 조건이 남아 있게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/management/collection/ReceivablesListPage.tsx` — 검색 필터 영역에 거래처명 입력칸을 추가한다
  - `mes_fe/src/app/pages/management/collection/useReceivablesList.ts` — 거래처 조건 상태를 추가하고 조회 시 함께 넘긴다
  - `mes_fe/src/app/api/collectionApi.ts` — 목록 조회 함수의 검색조건 타입에 거래처 항목을 추가한다
  - `mes_fe/src/app/hooks/useSessionState.ts` — 화면 이동 후에도 조건을 보존하는 세션 저장 훅을 거래처 조건에 적용한다
  - `mes_fe/src/app/components/common/InputWithLabel.tsx` — 라벨 붙은 공통 입력칸 컴포넌트를 재사용한다
- Codex 판정: `wrong_file`, 빼라: `collectionApi.ts` — 날짜 범위의 전체 응답에 거래처명이 있어 목록 훅에서 페이지 분할 전에 거를 수 있다. 서버 검색 계약은 날짜 조건만 처리한다.
- Claude 판정(참고): 틀림 — 목록은 날짜 범위 전체를 받아 화면에서 페이지를 나눈다(useClientPagedList). 서버 계약은 날짜만 받으므로 collectionApi에 거래처 항목을 더해도 효과가 없다. 화면에서 거르는 것이 맞고, InputWithLabel도 재사용 선택지일 뿐 필수가 아니다.
- JS 판정: 틀림 — 목록은 날짜 범위 전체를 받아 화면에서 페이지를 나눈다(useClientPagedList). 서버 계약은 날짜만 받으므로 collectionApi에 거래처 항목을 더해도 효과가 없다. 화면에서 거르는 것이 맞고, InputWithLabel도 재사용 선택지일 뿐 필수가 아니다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 9. rw-18 (realworld, feature, 그래프 필요: 예)

- 요청: 팔로우 피드에서도 관심 있는 태그를 골라 그 태그가 붙은 글만 볼 수 있게 해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/api/ArticlesApi.java` — getFeed에 태그 조건 요청값 추가
  - `src/main/java/io/spring/application/ArticleQueryService.java` — findUserFeed에 태그 조건 전달
  - `src/main/java/io/spring/infrastructure/mybatis/readservice/ArticleReadService.java` — findArticlesOfAuthors·countFeedSize 파라미터 추가
  - `src/main/resources/mapper/ArticleReadService.xml` — 피드 조회·건수 쿼리에 태그 조건 추가
- Codex 판정: `missing_file`, 넣어라: `ArticleDatafetcher.java` — GraphQL 피드는 별도 커서 조회를 쓰므로 데이터페처와 매니페스트 밖 스키마에서도 태그 인자를 연결해야 한다.
- Claude 판정(참고): 맞음 — 다른 realworld 케이스는 GraphQL을 "새 방식 앱"으로 따로 부른다. 이 요청에는 그 말이 없어 기존 REST 피드로 읽는 것이 자연스럽다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 10. rw-33 (realworld, feature, 그래프 필요: 예)

- 요청: 댓글에 오타가 있어도 지우고 다시 써야 하는 불편이 있으니, 댓글 쓴 사람이 직접 내용을 고칠 수 있게 해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/api/CommentsApi.java` — 댓글 수정 요청 처리 추가
  - `src/main/java/io/spring/core/comment/Comment.java` — 본문 수정과 수정 시각 갱신 메서드 추가
  - `src/main/java/io/spring/core/comment/CommentRepository.java` — 수정 저장 메서드 추가
  - `src/main/java/io/spring/infrastructure/repository/MyBatisCommentRepository.java` — 수정 저장 구현
  - `src/main/java/io/spring/infrastructure/mybatis/mapper/CommentMapper.java` — update 매퍼 메서드 추가
  - `src/main/resources/mapper/CommentMapper.xml` — comments update 문 추가
  - `src/main/java/io/spring/core/service/AuthorizationService.java` — 댓글 수정은 작성자 본인만 가능하도록 규칙 추가
- Codex 판정: `missing_file`, 넣어라: `CommentMutation.java`, `CommentReadService.xml`, `TransferData.xml`, `CommentDatafetcher.java` — GraphQL 수정 진입점과 매니페스트 밖 스키마가 필요하며, 양쪽 조회 경로에서 작성 시각을 수정 시각으로 반환하는 매핑도 고쳐야 한다.
- Claude 판정(참고): 맞음 — 9번과 같은 이유로 REST 기준이면 충분하다. 수정 시각 표시는 요청에 없다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 11. rw-07 (realworld, bugfix, 그래프 필요: 아니오)

- 요청: 목록을 넘겨 볼 때 다음 페이지 위치값이 잘못된 형태로 들어오면 서버 오류가 나는데, 이런 경우엔 첫 페이지부터 보여 주도록 고쳐 주세요.
- 정답 파일:
  - `src/main/java/io/spring/application/DateTimeCursor.java` — parse에서 숫자 변환 실패 시 예외 대신 빈 값 반환
- Codex 판정: `missing_file`, 넣어라: `ArticleDatafetcher.java`, `CommentDatafetcher.java` — 잘못된 before를 null로 바꿔도 글·댓글 데이터페처는 PREV로 조회하므로 첫 페이지로 복귀하려면 방향도 보정해야 한다.
- Claude 판정(참고): 맞음 — 요청은 "다음 페이지 위치값", 즉 after만 말한다. after가 null이면 NEXT 방향 첫 페이지가 나오므로 DateTimeCursor 하나로 끝난다. Codex가 든 before 경로는 요청 범위 밖이다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 12. fe-a-09 (mes-fe, bugfix, 그래프 필요: 예)

- 요청: 입고현황 표에서만 입고량과 포장단위 숫자가 쉼표 없이 왼쪽 정렬로 나와 다른 화면과 다릅니다. 천 단위 쉼표와 오른쪽 정렬로 맞춰 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/receiving/receiptListColumns.ts` — RECEIPT_TABLE_COLUMNS 변환 시 수량 컬럼(passedQty·packingQty)에 숫자 포맷 지정
- Codex 판정: `wrong_file`, 빼라: `receiptListColumns.ts` — 파일 주석에서 두 열을 직접 찾을 수 있으며, 두 열 모두 이미 format:number로 설정되어 ListTable이 천 단위 쉼표와 우측 정렬을 적용합니다.
- Claude 판정(참고): 틀림 — 요청의 전제가 코드와 맞지 않는다. receiptListColumns가 이미 passedQty·packingQty에 format:"number"를 주고(7·13행), ListTable은 이 값에 천 단위 쉼표와 우측 정렬을 적용한다(23·147행). 고칠 것이 없는 케이스다.
- JS 판정: 틀림 — 요청의 전제가 코드와 맞지 않는다. receiptListColumns가 이미 passedQty·packingQty에 format:"number"를 주고(7·13행), ListTable은 이 값에 천 단위 쉼표와 우측 정렬을 적용한다(23·147행). 고칠 것이 없는 케이스다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 13. fe-a-20 (mes-fe, policy, 그래프 필요: 아니오)

- 요청: 가입고 수량을 감소로 조정할 때 현재 가입고된 수량보다 더 많이 줄이지 못하게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/pre-receiving/useIncomingPrepEntry.ts` — submitAdjust에서 감소 수량과 대상 inboundQty 비교 검증
  - `mes_fe/src/app/pages/material/pre-receiving/PrepAdjustDialog.tsx` — 감소 적용 버튼 비활성 조건과 안내 표시
- Codex 판정: `missing_file`, 넣어라: `IncomingPrepEntryPage.tsx` — 가입고 화면에 openAdjust 호출이 없으며, 감소 상한은 선택한 원본 가입고량에 같은 LOT의 기존 조정분을 반영해 확인해야 합니다.
- Claude 판정(참고): 맞음 — 감소 상한 검증은 submitAdjust와 대화상자에서 끝난다. 페이지는 대화상자를 띄우기만 한다. 참고로 openAdjust를 부르는 곳이 코드에 없어 조정 기능 자체가 화면에서 열리지 않는데, 이는 요청과 별개인 기존 결함이다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 14. be-c-23 (mes-backend, change, 그래프 필요: 예)

- 요청: 공지를 숨김 처리하거나 삭제해도 현장 모니터에 1분 가까이 남아 있습니다. 바로 사라지게 해 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/notice/service/NoticeService.java` — 등록·수정·삭제 후 현장 공지 캐시 삭제 호출
  - `mes_backend/mes/src/main/java/com/mes/domain/dashboard/service/DashboardSupport.java` — 캐시 키 삭제 도우미 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/dashboard/service/DashboardLogisticsService.java` — 현장 공지 캐시 키 이름 확인
- Codex 판정: `missing_file`, 넣어라: `NoticeBoard.tsx` — DashboardLogisticsService가 공지 캐시 키를 소유한다. NoticeBoard는 자동 재조회 값이 0이라 서버 캐시만 지우면 열린 화면에 공지가 남는다.
- Claude 판정(참고): 맞음 — 공지 캐시 키 dashboard:notices의 TTL이 60초다(DashboardLogisticsService 346행, DashboardSupport 34행). 키오스크 모드는 화면을 순환하며 다시 불러오므로 서버 캐시 삭제로 "1분"이 해소된다. 열려 있는 단일 화면의 자동 재조회는 요청 범위 밖으로 본다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 15. fe-b-45 (mes-fe, bugfix, 그래프 필요: 예)

- 요청: 생산계획을 골라 작업지시를 만들면 계획에 입력한 관리중량이 넘어오지 않아 매번 다시 입력해야 합니다.
- 정답 파일:
  - `mes_fe/src/app/pages/production/work-order/useWorkOrderEntryForm.ts` — 계획 행 선택 처리와 상세 품목 스냅샷에 관리중량 반영
  - `mes_fe/src/app/api/productionPlanApi.ts` — 계획 응답 변환의 중량 필드 확인
  - `mes_fe/src/types/production/plan.interface.ts` — 계획 모델의 관리중량 필드 확인
  - `mes_fe/src/app/pages/production/work-order/workOrderEntryHelpers.ts` — 등록 모드에서 스냅샷 우선으로 중량을 고르는 로직 보정
  - `mes_fe/src/app/pages/production/work-order/WorkOrderMasterForm.tsx` — 관리단위중량 입력 칸 표시 확인
- Codex 판정: `wrong_file`, 빼라: `workOrderEntryHelpers.ts` — 계획 선택 훅이 manageWeight를 폼에 넣으면 기존 입력 칸과 상세 스냅샷, 저장 헬퍼가 그 값을 사용합니다.
- Claude 판정(참고): 맞음 — 등록 모드에서 resolveMasterWeights가 스냅샷 값을 폼 값보다 먼저 쓴다(197행). 어느 값이 저장되는지 확인하려면 이 헬퍼를 읽어야 한다. 수정까지 필요한지는 구현 방식에 따라 다르다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 16. be-b-32 (mes-backend, policy, 그래프 필요: 예)

- 요청: 수금 전표를 저장할 때 수금액 합계가 매출 합계보다 크면 저장되지 않게 막아 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/collection/service/CollectionService.java` — 저장 전 수금액·매출액 비교 검증 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/collection/dto/CollectionDto.java` — 저장 요청의 합계·명세 금액 필드 사용
  - `mes_backend/mes/src/main/java/com/mes/global/exception/ErrorCode.java` — 수금 초과 오류 코드 추가
- Codex 판정: `wrong_file`, 빼라: `ErrorCode.java` — CollectionDto와 CollectionService에 수금·매출 합계가 드러나며 기존 COMMON_BAD_REQUEST로 신규·수정 저장을 모두 차단할 수 있습니다.
- Claude 판정(참고): 맞음 — 2번과 같다. 오류 코드를 고르려면 ErrorCode를 열어야 한다(기존 COMMON_BAD_REQUEST 재사용 가능). 근거 문구 "추가"만 틀렸다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 17. fe-a-41 (mes-fe, feature, 그래프 필요: 예)

- 요청: 자재재고현황에서 적정재고에 못 미치는 품목만 모아 볼 수 있는 선택 조건을 추가해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/inventory/MaterialStockListPage.tsx` — 부족 품목만 보기 선택 입력 추가
  - `mes_fe/src/app/pages/material/inventory/useStockList.ts` — 필터 상태와 composeBaseParams 조건 추가
  - `mes_fe/src/app/api/preReceivingApi.ts` — InventorySearchParams에 재고상태 조건 필드 추가
  - `mes_fe/src/app/pages/material/inventory/stockListColumns.tsx` — 재고상태(ENOUGH/SHORT) 판정 값 확인
  - `mes_fe/src/types/material/inventory.interface.ts` — MaterialInventoryData의 stockStatus 필드 참조
- Codex 판정: `wrong_file`, 빼라: `inventory.interface.ts` — 부족 판정은 서버가 페이징 전에 해야 하며, ENOUGH/SHORT 의미는 API와 매핑에서 확인되고 화면 행 타입은 문자열 선언만 갖습니다.
- Claude 판정(참고): 맞음 — 목록은 서버 페이징이라 화면에서만 거르면 현재 페이지만 걸러진다. 조회 파라미터(preReceivingApi)에 조건을 넣는 것이 맞다. 백엔드 수정은 대상(mes-fe) 밖이다. 타입 파일은 거를 필드를 확인하는 읽기로 본다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 18. fe-a-47 (mes-fe, change, 그래프 필요: 예)

- 요청: 원소재사용현황에서 분석 탭과 분석상세 탭을 오갈 때 고른 라인이 따로 놀지 않고 그대로 유지되게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/raw-material/RawMaterialConsumptionPage.tsx` — 공유 라인 선택 상태를 페이지에서 보유
  - `mes_fe/src/app/pages/material/raw-material/useLineMachineOptions.ts` — 라인 옵션과 기본값 제공
  - `mes_fe/src/app/pages/material/raw-material/useConsumptionAnalysis.ts` — 내부 lineCode 상태를 외부 주입으로 변경
  - `mes_fe/src/app/pages/material/raw-material/useConsumptionDetail.ts` — 내부 lineCode 상태를 외부 주입으로 변경
  - `mes_fe/src/app/pages/material/raw-material/ConsumptionAnalysisTab.tsx` — 라인 선택 변경 핸들러 연결
  - `mes_fe/src/app/pages/material/raw-material/ConsumptionDetailTab.tsx` — 라인 선택 변경 핸들러 연결
- Codex 판정: `wrong_file`, 빼라: `useLineMachineOptions.ts` — 라인 관련 파일은 각 탭과 화면 명칭으로 직접 찾을 수 있으며, 옵션 훅은 이미 공유되고 선택 기본값과 상태는 각 탭의 데이터 훅이 소유합니다.
- Claude 판정(참고): 맞음 — 페이지가 이미 useLineMachineOptions로 lineList를 받고, 두 훅이 그 파일의 LineOption 타입을 쓴다. 상태를 페이지로 올리고 기본 라인을 정하려면 함께 보게 된다. 경계선에 있는 판단이다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 19. be-a-42 (mes-backend, change, 그래프 필요: 예)

- 요청: 설비 신뢰성 대시보드에 월별 수리 비용과 연간 총 수리 비용도 함께 보여 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/dashboard/service/DashboardQualityService.java` — computeFacilityReliability 에 조치비용 합산 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/dashboard/dto/DashboardDto.java` — FacilityReliabilityRes/ReliabilityMonth 에 비용 필드 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/facility/entity/FacilityHistory.java` — actionCost 값을 제공
  - `mes_backend/mes/src/main/java/com/mes/domain/facility/repository/FacilityHistoryRepository.java` — findInPeriod 로 기간 이력 조회
  - `mes_backend/mes/src/main/java/com/mes/domain/dashboard/service/DashboardSupport.java` — withRedisCache 캐시 키·TTL 확인(응답 형태 변경 시 캐시 갱신)
- Codex 판정: `missing_file`, 넣어라: `FacilityReliabilityBoard.tsx`, `dashboardClient.ts` — 서버가 월별·연간 비용을 내려줘도 대시보드가 이를 렌더링하지 않습니다. 대시보드 화면과 응답 타입이 필요합니다.
- Claude 판정(참고): 틀림 — 요청은 "대시보드에 보여 주세요"다. 서버 응답만 늘리고 화면(FacilityReliabilityBoard.tsx)과 응답 타입(dashboardClient.ts)을 고치지 않으면 보이지 않는다. 두 파일 모두 이 대상의 분석 범위에 있다.
- JS 판정: 틀림 — 요청은 "대시보드에 보여 주세요"다. 서버 응답만 늘리고 화면(FacilityReliabilityBoard.tsx)과 응답 타입(dashboardClient.ts)을 고치지 않으면 보이지 않는다. 두 파일 모두 이 대상의 분석 범위에 있다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 20. fe-b-33 (mes-fe, policy, 그래프 필요: 예)

- 요청: 정기점검 수정 화면의 점검자 선택 목록에는 퇴사 처리된 직원이 나오지 않게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/equipment/periodic-inspection/PeriodicInspectionEditPage.tsx` — 직원 목록 적재 후 재직자만 선택지로 사용
  - `mes_fe/src/app/api/employeeApi.ts` — 직원 목록 조회 조건·응답 필드 확인
- Codex 판정: `wrong_file`, 빼라: `PeriodicInspectionEditPage.tsx`, `employeeApi.ts` — 수정 화면은 이미 직원 목록을 기본 조건으로 호출하며 서버가 기본값으로 퇴사일이 있는 직원을 제외합니다.
- Claude 판정(참고): 틀림 — 요청의 전제가 코드와 맞지 않는다. 직원 목록 API는 기본값으로 퇴사자를 뺀다(StaffRepository의 includeRetired 조건, 기본 false). 수정 화면은 기본 조건으로 부르므로 이미 퇴사자가 나오지 않는다.
- JS 판정: 틀림 — 요청의 전제가 코드와 맞지 않는다. 직원 목록 API는 기본값으로 퇴사자를 뺀다(StaffRepository의 includeRetired 조건, 기본 false). 수정 화면은 기본 조건으로 부르므로 이미 퇴사자가 나오지 않는다. (2026-12-07 JS가 Claude 판정에 전부 동의)

## 21. fe-a-40 (mes-fe, change, 그래프 필요: 아니오)

- 요청: 입고현황 자료가 많아져 느리니, 입고일자와 거래처 조건을 처음 조회할 때부터 적용해 필요한 것만 받아오게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/receiving/useReceiptList.ts` — fetchRows에서 검색 조건을 조회 파라미터로 전달
  - `mes_fe/src/app/pages/material/receiving/receiptListHelpers.ts` — applyReceiptFilters의 화면단 날짜·거래처 필터 축소
  - `mes_fe/src/app/api/preReceivingApi.ts` — loadInbounds의 dateFrom·dateTo·keyword 파라미터
  - `mes_fe/src/app/pages/material/receiving/MaterialReceiptListPage.tsx` — 검색 버튼(reload) 동작 연결
- Codex 판정: `agree` — 입고일 범위는 서버에서 처리할 수 있지만 현재 keyword는 LOT 번호만 검색하므로 거래처명 서버 조건을 별도로 연결해야 합니다.
- Claude 판정(참고): 맞음 — fetchRows가 loadInbounds({})로 전체를 받고 화면에서 거른다(34·50행). loadInbounds는 dateFrom·dateTo·customerSq를 이미 받으므로 네 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 22. rw-02 (realworld, policy, 그래프 필요: 아니오)

- 요청: 목록 화면에서 한 번에 가져올 수 있는 글 개수가 너무 많아 서버 부담이 크니, 한 번에 최대 50건까지만 보여 주도록 제한해 주세요.
- 정답 파일:
  - `src/main/java/io/spring/application/Page.java` — MAX_LIMIT 100 상한과 setLimit 보정 로직 변경
- Codex 판정: `agree` — REST 목록 상한으로 해석했으며, 일반 글 목록과 팔로우 피드가 모두 Page에서 요청 개수를 보정한다.
- Claude 판정(참고): 맞음 — REST 목록과 피드가 모두 Page의 MAX_LIMIT으로 보정된다. 상수 하나를 바꾸면 된다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 23. be-b-12 (mes-backend, feature, 그래프 필요: 예)

- 요청: 거래처 정보에 업태와 종목을 등록해 두고, 거래명세서를 만들 때 받는 쪽 업태와 종목이 자동으로 채워지게 해 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/customer/entity/Customer.java` — 거래처 엔티티에 업태·종목 컬럼과 수정 메서드 인자 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/customer/dto/CustomerDto.java` — 저장·수정 요청과 응답에 업태·종목 필드 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/customer/service/CustomerService.java` — 등록·수정 시 업태·종목 매핑
  - `mes_backend/mes/src/main/java/com/mes/domain/shipment/service/TradeStatementService.java` — 명세서 초기 데이터의 매입자 정보 채우기에서 업태·종목 설정
  - `mes_backend/mes/src/main/java/com/mes/domain/shipment/dto/TradeStatementDto.java` — 초기 응답의 매입자 업태·종목 필드 사용
- Codex 판정: `agree` — 거래처와 거래명세서가 요청에 직접 명시됩니다. InitRes에는 받는 쪽 업태·종목이 아직 없고 manifest 밖 TradeStatementView에도 초기값 매핑이 필요합니다.
- Claude 판정(참고): 맞음 — 거래처 엔티티·DTO·서비스와 명세서 초기값 채우기가 모두 필요하다. 화면 쪽 초기값 매핑은 분석 범위 밖이다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 24. mt-28 (mall-tiny, feature, 그래프 필요: 아니오)

- 요청: 역할 목록에서 사용 중인 역할과 사용 중지된 역할을 나누어 볼 수 있게 해 주세요.
- 정답 파일:
  - `src/main/java/com/macro/mall/tiny/modules/ums/controller/UmsRoleController.java` — 역할 목록 조회 요청에 상태 조건 받기
  - `src/main/java/com/macro/mall/tiny/modules/ums/service/UmsRoleService.java` — 역할 목록 조회 메서드 시그니처 변경
  - `src/main/java/com/macro/mall/tiny/modules/ums/service/impl/UmsRoleServiceImpl.java` — 역할 목록 조회 조건에 상태 필터 추가
- Codex 판정: `agree` — 역할 페이지 API에서 선택 상태를 받고 키워드 조회에 상태 조건을 추가할 수 있습니다.
- Claude 판정(참고): 맞음 — list(keyword, pageSize, pageNum)에 상태 조건이 없다(55~60행). 컨트롤러·서비스 인터페이스·구현 세 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 25. be-a-28 (mes-backend, bugfix, 그래프 필요: 아니오)

- 요청: 비가동 현황에서 라인이나 작업일자를 지정해도 조건이 무시되고 전체 기록이 다 나옵니다.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/production/service/DowntimeService.java` — getList 가 작업지시 외 검색 조건을 사용하지 않음
  - `mes_backend/mes/src/main/java/com/mes/domain/production/repository/DowntimeRepository.java` — 라인·작업일자 조건 조회 메서드가 없음
  - `mes_backend/mes/src/main/java/com/mes/domain/production/dto/DowntimeDto.java` — SearchReq 의 lineSq/workDate 필드 확인
- Codex 판정: `agree` — SearchReq에 라인·작업일이 있지만 서비스와 저장소가 이를 사용하지 않습니다. 0분 합성행에도 같은 조건이 적용돼야 합니다.
- Claude 판정(참고): 맞음 — SearchReq에 라인·작업일자가 있지만 서비스·저장소가 쓰지 않는다. 세 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 26. fe-a-46 (mes-fe, policy, 그래프 필요: 예)

- 요청: 원재료 중량 단위를 킬로그램에서 톤으로 바꿔, 자재재고현황과 로트 상세의 재고량과 투입량을 톤으로 보여 주세요.
- 정답 파일:
  - `mes_fe/src/app/utils/unitConvert.ts` — UNITS.weight 라벨과 무게 환산 함수
  - `mes_fe/src/app/constants/purchase.ts` — 현재재고 컬럼 라벨의 단위 표기
  - `mes_fe/src/app/pages/lot/traceDetailScreens.tsx` — 구매 로트 상세의 투입량·현재고 값 환산
  - `mes_fe/src/app/pages/material/inventory/stockListColumns.tsx` — toStockRow의 currentQty 환산
  - `mes_fe/src/app/pages/material/inventory/StockHistorySection.tsx` — 재고이력 수량 표시 환산
- Codex 판정: `agree` — 공통 kg 라벨은 다른 중량에도 쓰이고 currentQty 원값은 업무 로직에 전달되므로 대상 재고량과 투입량을 표시할 때 환산해야 합니다.
- Claude 판정(참고): 맞음 — UNITS.weight의 "kg"은 다른 중량에도 공용이라(unitConvert 14행) 라벨만 바꾸면 안 되고, 두 화면의 값을 각각 환산해야 한다. 다섯 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 27. be-c-15 (mes-backend, change, 그래프 필요: 아니오)

- 요청: 사용자 활동 이력 화면에서 접속한 아이피 주소로도 검색할 수 있게 해 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/activitylog/dto/UserActivityLogDto.java` — 검색 요청에 접속 주소 조건 필드 추가
  - `mes_backend/mes/src/main/java/com/mes/domain/activitylog/service/UserActivityLogService.java` — 페이지·전체 조회에서 새 조건 전달
  - `mes_backend/mes/src/main/java/com/mes/domain/activitylog/repository/UserActivityLogRepository.java` — 공통 검색 조건 쿼리에 접속 주소 필터 추가
- Codex 판정: `agree` — 활동 이력의 페이지 조회와 전체 내보내기가 검색 DTO와 공통 조건 쿼리를 공유한다.
- Claude 판정(참고): 맞음 — 검색 DTO에 접속 주소 조건이 없고, 페이지 조회와 내보내기가 같은 조건 쿼리를 쓴다. 세 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 28. be-a-09 (mes-backend, policy, 그래프 필요: 아니오)

- 요청: 설비 정기점검에서 실시일자가 계획일자보다 앞서는 경우에는 저장되지 않도록 해 주세요.
- 정답 파일:
  - `mes_backend/mes/src/main/java/com/mes/domain/facility/service/FacilityRegularCheckService.java` — guardCheckDates 에 계획일자 대비 실시일자 선후 검증을 추가
- Codex 판정: `agree` — 신규·수정이 같은 날짜 검증을 호출하지만 현재는 설비 등록일만 비교합니다. 계획일·실시일 비교는 등록일 유무와 무관합니다.
- Claude 판정(참고): 맞음 — guardCheckDates가 신규·수정 모두에서 불리고 계획일·실시일을 이미 인자로 받는다(61·71행). 한 파일로 충분하다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 29. fe-a-23 (mes-fe, bugfix, 그래프 필요: 예)

- 요청: 발주관리 엑셀을 받으면 단가와 금액이 글자로 들어가서 계산이 안 됩니다. 숫자로 저장되게 해 주세요.
- 정답 파일:
  - `mes_fe/src/app/pages/material/purchase-order/purchaseOrderBoardColumns.tsx` — exportPurchaseOrders에서 모든 값을 String으로 변환하는 부분 수정
  - `mes_fe/src/app/pages/material/purchase-order/purchaseOrderViewModel.ts` — CURRENCY_FIELD_KEYS·QUANTITY_FIELD_KEYS로 숫자 컬럼 판별
- Codex 판정: `agree` — 엑셀 변환의 String 처리가 원인이며 CURRENCY_FIELD_KEYS가 대상인 단가와 공급가액을 이미 구분합니다.
- Claude 판정(참고): 맞음 — exportPurchaseOrders가 모든 값을 String으로 바꾼다(41행). 숫자 컬럼 판별은 CURRENCY_FIELD_KEYS·QUANTITY_FIELD_KEYS로 한다. 두 파일이 맞다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)

## 30. fe-b-01 (mes-fe, change, 그래프 필요: 아니오)

- 요청: 설비가동현황 그래프에서 가동시간 선은 파란색, 비가동시간 선은 주황색으로 바꿔 주세요. 현장 모니터에서 빨강·초록 구분이 잘 안 된다는 의견이 있습니다.
- 정답 파일:
  - `mes_fe/src/app/pages/production/facility-operation/RunStatusTrendChart.tsx` — 가동/비가동 선 색상 상수(OPERATING_COLOR, DOWNTIME_COLOR) 변경
- Codex 판정: `agree` — 가동·비가동 두 선의 stroke가 각각 OPERATING_COLOR와 DOWNTIME_COLOR를 사용합니다.
- Claude 판정(참고): 맞음 — 두 선의 색이 OPERATING_COLOR·DOWNTIME_COLOR 상수다(14·15행). 한 파일로 충분하다.
- JS 판정: 맞음 (2026-12-07 JS가 Claude 판정에 전부 동의)
