# 골든셋 v4 JS 표본 검수 (30개)

- 무작위(시드 20261207): 최종 판정이 작성본을 바꾼 케이스(fix·exclude) 15개 + 그대로 둔 케이스(correct·keep) 15개.
- 각 케이스의 "JS 판정" 줄에 맞음 / 틀림(이유) / 모르겠음 을 적어 주세요. 기준: 최종 정답이 "이 요청을 구현할 때 고치거나 반드시 읽어야 하는 파일"인가, 제외가 타당한가.
- 코드: 각 저장소 고정 커밋(사전 등록 대상 표).

## 1. mall-a4 (feature)

요청: 발급된 쿠폰을 회원에게서 회수할 수 있게 해 주세요. 이미 사용된 쿠폰은 회수하지 못하게 막아 주세요.

- 최종: **exclude**
- 작성본 정답: `mall-admin/src/main/java/com/macro/mall/controller/SmsCouponHistoryController.java`, `mall-admin/src/main/java/com/macro/mall/service/SmsCouponHistoryService.java`, `mall-admin/src/main/java/com/macro/mall/service/impl/SmsCouponHistoryServiceImpl.java`
- Codex: fix — SmsCouponHistoryController.java:32–38와 서비스 계약·구현에는 목록만 있고, SmsCouponHistoryServiceImpl.java:21–36이 상태 조건을 사용하는 기존 진입점이다. 발급 때 재고와 수령 수량을 함께 변경하므로 UmsMemberCouponServiceImpl.java:64–79의 역연산에 SmsCouponMapper.java도 필요하다.
- 최종 판정 근거: 회수를 이력 삭제로 할지 상태 변경으로 할지(상태값 0/1/2뿐), 재고·수령 수량을 되돌릴지가 열려 있어 구현이 여러 갈래라 정답을 정할 수 없다.
- JS 판정: 

## 2. akaunting-d5 (policy)

요청: 회사, 고객, 고객 담당자, 직원, 고객 프로필 이메일을 입력할 때 메일 주소의 도메인이 실제로 있는지 확인하는 과정을 빼고 주소 형식만 보게 해 주세요. 해외 메일 주소가 저장되지 않는다는 문의가 있습니다.

- 최종: **correct**
- 작성본 정답: `app/Http/Requests/Common/Company.php`, `app/Http/Requests/Common/Contact.php`, `app/Http/Requests/Common/ContactPerson.php`, `app/Http/Requests/Auth/User.php`, `app/Http/Requests/Portal/Profile.php`
- 최종 정답: `app/Http/Requests/Common/Company.php`, `app/Http/Requests/Common/Contact.php`, `app/Http/Requests/Common/ContactPerson.php`, `app/Http/Requests/Auth/User.php`, `app/Http/Requests/Portal/Profile.php`
- Codex: correct — Company.php:29, Contact.php:53,83, ContactPerson.php:22, Auth/User.php:35, Portal/Profile.php:27에서 모두 email:rfc,dns 규칙으로 도메인 DNS까지 검사한다.
- JS 판정: 

## 3. pig-a2 (feature)

요청: 행정구역을 여러 개 골라서 한 번에 사용 또는 중지 상태로 바꿀 수 있게 해 주세요.

- 최종: **keep**
- 작성본 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysAreaController.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/SysAreaService.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysAreaServiceImpl.java`
- 최종 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysAreaController.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/SysAreaService.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysAreaServiceImpl.java`
- Codex: out_of_scope — SysAreaController.java:137-140과 SysAreaServiceImpl.java:201-215는 단건 상태 갱신이다. 다중 선택 화면은 별도 pig-ui에 있다.
- 최종 판정 근거: SysAreaController 137-140 and SysAreaServiceImpl 201-215 only update one area; bulk status needs controller, service and impl, all in manifest.
- JS 판정: 

## 4. kimai-c5 (bugfix)

요청: 주말 할증 설정을 같은 요일에 여러 줄로 넣었더니 할증률이 줄 수만큼 더해져서 금액이 과하게 나옵니다. 같은 요일 할증이 여러 개 있어도 한 번만 적용되도록 맞춰 주세요.

- 최종: **keep**
- 작성본 정답: `src/Timesheet/RateService.php`
- 최종 정답: `src/Timesheet/RateService.php`
- Codex: ambiguous — RateService.php:129–134는 같은 요일에 맞는 계수를 합산한다. 서로 다른 계수 두 개가 겹쳤을 때 첫 값, 마지막 값, 큰 값 중 무엇을 적용할지 요청과 구현에 기준이 없다.
- 최종 판정 근거: RateService.php getRateFactor(129-134)에서 같은 요일 계수를 += 로 합산하는 곳만 고치면 되고, 어느 값을 쓰든 수정 파일은 같다.
- JS 판정: 

## 5. bagisto-b2 (change)

요청: 관리자 화면에서 주문을 대신 만들 때 주문자 정보의 사업자 번호는 형식이 틀려도 그대로 저장되고 있어, 쇼핑몰 결제 화면처럼 나라에 맞는 형식 검사를 적용해 달라.

- 최종: **fix**
- 작성본 정답: `packages/Webkul/Admin/src/Http/Requests/CartAddressRequest.php`, `packages/Webkul/Admin/src/Http/Controllers/Sales/CartController.php`, `packages/Webkul/Checkout/src/Helpers/CartAddress.php`
- 최종 정답: `packages/Webkul/Admin/src/Http/Requests/CartAddressRequest.php`, `packages/Webkul/Customer/src/Rules/VatIdRule.php`
- Codex: fix — Admin/CartAddressRequest.php:56–69에 청구지 VAT 검증이 빠져 있다. Shop/CartAddressRequest.php:75와 같은 국가 전달 계약을 쓰려면 VatIdRule.php:27 이하를 확인해야 한다.
- 최종 판정 근거: Admin CartAddressRequest.php:56-69에 billing vat_id 규칙이 없고, Shop CartAddressRequest.php:75의 (new VatIdRule)->setCountry(billing.country)를 따라 추가하면 끝난다. CartController/CartAddress는 읽을 필요 없음.
- JS 판정: 

## 6. saleor-a4 (feature)

요청: 장바구니를 새로 만들 때 쿠폰 코드를 함께 보내면, 장바구니가 만들어지자마자 그 쿠폰이 적용되게 해 주세요. 쿠폰이 맞지 않으면 장바구니 만들기도 실패하게 해 주세요.

- 최종: **fix**
- 작성본 정답: `saleor/graphql/checkout/mutations/checkout_create.py`, `saleor/graphql/checkout/mutations/checkout_add_promo_code.py`, `saleor/checkout/utils.py`, `saleor/checkout/fetch.py`, `saleor/checkout/actions.py`
- 최종 정답: `saleor/graphql/checkout/mutations/checkout_create.py`, `saleor/checkout/utils.py`, `saleor/checkout/fetch.py`
- Codex: fix — checkout_create.py:137-150,472-481에 신규 입력과 원자적 저장 경계가 있다. checkout_add_promo_code.py:81-116의 체크아웃 정보 구성과 checkout/utils.py:723-758의 쿠폰 검증 흐름을 재사용할 수 있다.
- 최종 판정 근거: checkout_create.py 에 입력과 적용 단계를 넣고, 적용은 utils.py add_promo_code_to_checkout 에 fetch.py fetch_checkout_info 결과를 넘겨 호출하면 됨. checkout_add_promo_code.py 는 참고용, actions.py 는 이미 쓰는 이벤트 호출로 충분해 제외.
- JS 판정: 

## 7. pig-c5 (bugfix)

요청: 민감어 목록에서 기존 단어를 고칠 때 이미 등록된 다른 단어와 같은 말로 바꿔도 막히지 않아 같은 단어가 두 줄 생깁니다. 같은 민감어는 한 번만 등록되도록 막아 주세요.

- 최종: **fix**
- 작성본 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysSensitiveWordController.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysSensitiveWordServiceImpl.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/SysSensitiveWordService.java`, `pig-upms/pig-upms-api/src/main/java/com/pig4cloud/pig/admin/api/entity/SysSensitiveWordEntity.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/mapper/SysSensitiveWordMapper.java`
- 최종 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysSensitiveWordController.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysSensitiveWordServiceImpl.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/SysSensitiveWordService.java`
- Codex: fix — SysSensitiveWordController.java:107-113이 수정 시 바로 updateById를 호출하고 SysSensitiveWordServiceImpl.java:47-58에는 등록용 중복 조회만 있다. 수정에서 현재 행을 제외한 중복 검사가 필요하다.
- 최종 판정 근거: Controller updateById (107-108) calls updateById with no duplicate check; add check in service impl (+interface) and call from controller. Entity and mapper (empty) are not needed.
- JS 판정: 

## 8. usememos-d3 (policy)

요청: 링크 미리보기 정보는 로그인한 사용자에게만 보여 주세요. 지금은 로그인하지 않은 사람도 주소 정보를 받아 볼 수 있어요.

- 최종: **fix**
- 작성본 정답: `server/api/acl_config.go`, `server/api/memo_service_link_metadata.go`
- 최종 정답: `server/api/acl_config.go`
- Codex: fix — acl_config.go:37–38의 두 공개 등록이 익명 접근을 허용하고 authz.go:103 이하가 공개 등록 여부로 인증을 요구한다. 핸들러의 예산·미리보기 코드는 이 접근 정책 변경에 필요하지 않다.
- 최종 판정 근거: acl_config.go:37-38의 공개 등록 두 줄만 제거하면 익명 호출이 인증 단계에서 막힌다. 핸들러 파일은 수정 불필요.
- JS 판정: 

## 9. saleor-b4 (change)

요청: 결제 기록이 붙은 장바구니는 지금 삭제가 막혀 있는데, 결제 금액이 0원인 기록만 붙어 있으면 삭제를 허용해 주세요. 자동 정리 기준과 맞추면 됩니다.

- 최종: **correct**
- 작성본 정답: `saleor/graphql/checkout/mutations/checkout_delete.py`, `saleor/checkout/tasks.py`
- 최종 정답: `saleor/graphql/checkout/mutations/checkout_delete.py`, `saleor/checkout/tasks.py`
- Codex: correct — checkout_delete.py:48-53은 연결된 거래가 하나라도 있으면 거절한다. checkout/tasks.py:92-106은 거래의 양수 승인·청구 및 대기 금액으로 정리 제외를 판단한다.
- JS 판정: 

## 10. immich-a3 (feature)

요청: 앨범에 남긴 댓글에 오타가 있으면 글쓴이가 내용을 고칠 수 있게 해 주세요.

- 최종: **exclude**
- 작성본 정답: `server/src/controllers/activity.controller.ts`, `server/src/services/activity.service.ts`, `server/src/dtos/activity.dto.ts`, `server/src/repositories/activity.repository.ts`
- Codex: out_of_scope — activity.controller.ts:24–74와 activity.service.ts:38–82에는 댓글 생성·삭제만 있다. 글쓴이가 기존 댓글을 편집할 화면의 ActivityViewer.svelte:70–93,185 부근은 manifest 밖이다.
- 최종 판정 근거: 댓글 수정은 사용자 화면(ActivityViewer 등 웹)과 openapi/SDK가 필요한데 manifest 밖이라 manifest 안에서 구현이 끝나지 않는다.
- JS 판정: 

## 11. mealie-a5 (feature)

요청: 가구에서 만든 초대 링크를 잘못 만들었거나 필요 없어지면 취소할 수 있게 해 주세요. 지금은 이 화면에서 만든 링크를 지우는 경로가 없습니다.

- 최종: **fix**
- 작성본 정답: `mealie/routes/households/controller_invitations.py`, `mealie/db/models/household/invite_tokens.py`, `mealie/schema/household/invite_token.py`
- 최종 정답: `mealie/routes/households/controller_invitations.py`
- Codex: out_of_scope — controller_invitations.py:23–60에는 목록·발급이 있고 취소가 없다. 기존 발급 화면 UserInviteDialog.vue:113과 호출 래퍼 households.ts:51–52는 manifest 밖이며 취소 응답은 기존 InviteTokenOut 구조에 의존할 필요가 없다.
- 최종 판정 근거: 목록·발급만 있고 삭제 경로가 없어 컨트롤러에 취소 경로를 추가한다. 기존 저장소 delete와 SuccessResponse로 충분해 db 모델·스키마는 불필요.
- JS 판정: 

## 12. umami-d1 (policy)

요청: 사용자 아이디는 20자 이내로만 만들 수 있게 해 주세요. 계정 정보를 고칠 때도 같은 길이 기준이 적용되면 좋겠어요.

- 최종: **correct**
- 작성본 정답: `src/app/api/users/route.ts`, `src/app/api/users/[userId]/route.ts`
- 최종 정답: `src/app/api/users/route.ts`, `src/app/api/users/[userId]/route.ts`
- Codex: correct — users/route.ts:14와 users/[userId]/route.ts:29 모두 아이디 최대 길이를 255자로 설정해 생성·수정 유효성 검사를 맡는다.
- JS 판정: 

## 13. solidus-d2 (policy)

요청: 백오더를 허용한 상품이라도 재고가 모자라면 주문을 받지 말고, 재고 수량이 마이너스로 저장되지 않게 해 주세요.

- 최종: **keep**
- 작성본 정답: `core/app/models/spree/stock/quantifier.rb`, `core/app/models/spree/stock_item.rb`
- 최종 정답: `core/app/models/spree/stock/quantifier.rb`, `core/app/models/spree/stock_item.rb`
- Codex: fix — quantifier.rb:22-43의 주문 가능 조건은 백오더로 부족분을 허용하고 stock_item.rb:13,74-81은 음수 검증 예외와 백오더 수량을 정의한다. availability_validator.rb:24-35는 주문과 출고 위치별 공급 검증에서 그 조건을 사용한다.
- 최종 판정 근거: quantifier.rb can_supply? (backorderable? || ...) and stock_item.rb:13 negative-count validation are the changes; availability_validator.rb only calls can_supply?, so it needs no change.
- JS 판정: 

## 14. eladmin-a2 (feature)

요청: 사용자 관리 목록에서 각 계정이 마지막으로 접속한 시각을 바로 볼 수 있으면 좋겠어요.

- 최종: **exclude**
- 작성본 정답: `eladmin/eladmin-system/src/main/java/vip/eladmin/modules/system/domain/User.java`, `eladmin/eladmin-system/src/main/java/vip/eladmin/modules/system/service/dto/UserDto.java`, `eladmin/eladmin-system/src/main/java/vip/eladmin/modules/security/rest/AuthController.java`, `eladmin-web/src/views/system/user/index.vue`
- Codex: fix — AuthController.java:114-124의 성공 경로에서 접속 시각을 영속 기록해야 한다. UserRepository.java:61-62의 계정 필드 갱신 경로와 도메인·DTO, user/index.vue:309의 목록이 연결된다.
- 최종 판정 근거: 접속 시각 영속 기록 위치가 갈린다. AuthController에는 UserService/Repository 주입이 없어 UserRepository 직접 쿼리, UserService 메서드 추가, 이벤트 등 여러 구현이 가능하고 정답 파일 집합을 정할 수 없다. 컬럼 추가용 스키마도 필요하다.
- JS 판정: 

## 15. erpnext-a3 (feature)

요청: 문자 센터에서 문자 내용에 '{이름}'이라고 적으면, 받는 사람마다 이름이 바뀌어 각자에게 따로 나가게 해 주세요.

- 최종: **fix**
- 작성본 정답: `erpnext/selling/doctype/sms_center/sms_center.py`, `erpnext/selling/doctype/sms_center/sms_center.js`
- 최종 정답: `erpnext/selling/doctype/sms_center/sms_center.py`
- Codex: fix — sms_center.py:67-72에 이름과 번호가 함께 있으나 :164-185에서 번호만 파싱해 메시지 하나를 보낸다. 발송 단계에서 수신자별 치환과 전송이 가능하다.
- 최종 판정 근거: sms_center.py:164-185 send_sms가 번호만 모아 한 번에 보내므로 수신자별 치환 발송은 이 파일에서 끝남. js 안내 문구는 필수 아님.
- JS 판정: 

## 16. monica-c2 (bugfix)

요청: 두 사람을 하나로 합치고 나면, 한 사람의 가족이나 소개 항목이 합쳐진 뒤 남은 사람 자기 자신을 가리키게 됩니다. 자기 자신을 가리키는 항목이 생기지 않도록 해 주세요.

- 최종: **keep**
- 작성본 정답: `app/Actions/MergeContacts.php`, `app/Actions/PreviewContactMerge.php`
- 최종 정답: `app/Actions/MergeContacts.php`, `app/Actions/PreviewContactMerge.php`
- Codex: fix — MergeContacts.php:289–312에서는 옮겨진 값과 재지정한 대상이 같은 연락처가 될 수 있고 PreviewContactMerge.php:186–188은 모든 포인터를 집계한다. 자기 참조를 비우는 경우 UndoContactMerge.php:109–112의 병합 취소 원장도 기존 포인터를 되돌릴 수 있게 맞춰야 한다.
- 최종 판정 근거: MergeContacts.php takeThePointers(298-312)가 kept 소유 값까지 kept로 옮겨 자기 참조가 생기고, PreviewContactMerge.php relation_pointer 집계(186-188)도 같이 맞춰야 한다. 병합 취소 원장은 구현 방식에 따라 달라 필수는 아니다.
- JS 판정: 

## 17. usememos-d4 (policy)

요청: 지금은 스페이스를 모두 나간 뒤에야 계정을 지울 수 있는데, 스페이스에 속한 계정도 바로 삭제되게 해 주세요.

- 최종: **exclude**
- 작성본 정답: `server/api/user_service.go`, `store/user.go`, `store/db/mysql/user_delete.go`
- Codex: out_of_scope — user_service.go:516과 store/user.go:13–15가 소속 오류를 정의·변환한다. MySQL user_delete.go:43–51뿐 아니라 manifest 밖 PostgreSQL user_delete.go:43–51과 SQLite user_delete.go:41–49도 활성 소속을 거부하며, 마지막 스페이스 관리자 삭제 시의 처리도 정해야 한다.
- 최종 판정 근거: PostgreSQL·SQLite user_delete.go도 소속 계정 삭제를 거부하는데 SQLite가 manifest 밖이고, 마지막 관리자 처리 등 구현 갈래가 여럿이다.
- JS 판정: 

## 18. pig-b2 (change)

요청: 민감어를 새로 등록할 때 이미 있는 단어라면 분류만 바꾸지 말고, 이미 등록된 단어라고 알려 주도록 바꿔 줘.

- 최종: **fix**
- 작성본 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/SysSensitiveWordService.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysSensitiveWordServiceImpl.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysSensitiveWordController.java`
- 최종 정답: `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/service/impl/SysSensitiveWordServiceImpl.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysSensitiveWordController.java`
- Codex: fix — SysSensitiveWordServiceImpl.java:47-59의 중복 분기에서 기존 분류를 덮어쓴다. 시그니처를 유지하고 오류를 내거나, SysSensitiveWordController.java:94-95에서 실패를 응답으로 매핑할 수 있다.
- 최종 판정 근거: ServiceImpl.saveSensitive (47-59) overwrites type on duplicates; controller save (94-95) wraps result in R.ok. saveSensitive already returns Boolean so the interface need not change.
- JS 판정: 

## 19. calcom-b2 (change)

요청: 취소 사유 설정을 따로 고르지 않은 일정은 호스트뿐 아니라 참석자도 취소할 때 사유를 꼭 적게 바꿔 주세요.

- 최종: **exclude**
- 작성본 정답: `packages/features/bookings/lib/cancellationReason.ts`, `packages/features/bookings/lib/handleCancelBooking.ts`
- Codex: out_of_scope — cancellationReason.ts:7과 handleCancelBooking.ts:156-164에서 기본 규칙을 적용한다. 새 이벤트 타입에 저장되는 실제 기본값은 manifest 밖 packages/prisma/schema.prisma:287에 있다.
- 최종 판정 근거: cancellationReason.ts:7 폴백은 null일 때만 적용되고 새 이벤트 타입의 실제 기본값은 manifest 밖 schema.prisma:287(@default(MANDATORY_HOST_ONLY))이라 manifest 안에서 구현이 끝나지 않는다.
- JS 판정: 

## 20. monica-a3 (feature)

요청: 선택 목록에 새 항목을 넣을 때 색깔을 고르지 않으면, 목록 안에서 겹치지 않는 색깔이 자동으로 정해지게 해 주세요.

- 최종: **correct**
- 작성본 정답: `app/Actions/CreateValueListItem.php`
- 최종 정답: `app/Actions/CreateValueListItem.php`
- Codex: correct — CreateValueListItem.php:51–56에서 색이 빠지면 null로 정리하고 102–115행에서 그대로 신규 항목에 저장한다. 현재 목록의 색과 비교해 빈 값에만 색을 배정할 위치다.
- JS 판정: 

## 21. erpnext-c4 (bugfix)

요청: 품목 중 납품 예정일이 지난 것이 있어도 판매 주문 목록에는 '지연' 표시가 뜨지 않습니다. 품목 기준으로 지연 여부가 보이게 해 주세요.

- 최종: **exclude**
- 작성본 정답: `erpnext/selling/doctype/sales_order/sales_order_list.js`, `erpnext/selling/doctype/sales_order/sales_order.py`
- Codex: fix — sales_order_list.js:24-32는 주문 전체 미납 여부와 헤더 납품일만 비교한다. sales_order.py:464-476이 품목 날짜를 다루며 품목 스키마 :200,709에는 납품일과 납품 수량이 있다.
- 최종 판정 근거: 목록 지연 표시는 헤더 값만 보고(sales_order_list.js:24-32) 헤더는 품목 최대 납품일로 맞춰져 품목 단위 지연이 없음. 품목 기준 표시는 헤더에 새 필드가 필요한데 sales_order.json이 manifest 밖이고 구현 갈래도 여럿임.
- JS 판정: 

## 22. calcom-a1 (feature)

요청: 예약 상세 화면에서 참석자 이메일 옆에 복사 버튼을 달아 주세요. 누르면 이메일 주소가 클립보드에 복사되면 좋겠어요.

- 최종: **correct**
- 작성본 정답: `apps/web/modules/bookings/components/BookingDetailsSheet.tsx`
- 최종 정답: `apps/web/modules/bookings/components/BookingDetailsSheet.tsx`
- Codex: correct — BookingDetailsSheet.tsx:608-626이 참석자 이메일을 렌더링하므로 행에서 복사 동작을 추가할 수 있다.
- JS 판정: 

## 23. umami-b1 (change)

요청: 실시간 화면의 최근 활동 목록에 한 번에 나오는 기록이 너무 적으니, 더 많은 기록이 보이도록 개수를 늘려 주세요.

- 최종: **correct**
- 작성본 정답: `src/queries/sql/getRealtimeActivity.ts`
- 최종 정답: `src/queries/sql/getRealtimeActivity.ts`
- Codex: correct — getRealtimeActivity.ts:48·85의 관계형 및 ClickHouse 쿼리가 최신 행을 100개로 자르고 getRealtimeData.ts:28–67은 받은 행을 별도 상한 없이 로그로 변환한다.
- JS 판정: 

## 24. calcom-c2 (bugfix)

요청: 예약 횟수 제한이나 기간 제한에 걸려 예약이 막히면 지금은 인증 오류(401)로 응답되는데, 한도 초과 안내(403)로 응답되도록 고쳐 주세요.

- 최종: **correct**
- 작성본 정답: `packages/features/bookings/lib/checkDurationLimits.ts`, `packages/features/bookings/lib/checkBookingLimits.ts`
- 최종 정답: `packages/features/bookings/lib/checkDurationLimits.ts`, `packages/features/bookings/lib/checkBookingLimits.ts`
- Codex: correct — checkBookingLimits.ts:41-44와 checkDurationLimits.ts:30-33은 내부의 한도 초과 403(:103-105, :68-70)을 잡아 401로 바꾼다.
- JS 판정: 

## 25. usememos-d7 (policy)

요청: 메모 하나에 달린 리액션 종류가 열 가지를 넘으면, 그 뒤로는 메모에 없던 새 종류의 리액션을 누르지 못하게 해 주세요. 이미 메모에 있는 종류를 누르는 것은 그대로 허용해 주세요.

- 최종: **exclude**
- 작성본 정답: `store/reaction_policy.go`, `store/db/mysql/reaction_policy.go`, `store/db/postgres/reaction_policy.go`, `store/db/mysql/reaction.go`, `store/db/postgres/reaction.go`, `server/api/reaction_service.go`
- Codex: out_of_scope — reaction_service.go:84–92·159–166과 공통 reaction_policy.go가 오류·정책을 묶는다. 검사와 삽입을 한 트랜잭션에서 처리하는 SQLite reaction_policy.go:12와 reaction.go의 upsert가 manifest 밖에 있어 세 엔진에 안전한 상한을 적용하려면 해당 코드가 필요하다.
- 최종 판정 근거: 리액션 정책 검사와 삽입이 드라이버별 트랜잭션이라 SQLite reaction_policy.go/reaction.go(manifest 밖)에도 같은 상한을 넣어야 한다.
- JS 판정: 

## 26. immich-a5 (feature)

요청: 같은 뜻으로 따로 붙인 태그 두 개를 하나로 합치고 싶어요. 합친 뒤에는 사진마다 남은 태그가 하나만 보이게요.

- 최종: **correct**
- 작성본 정답: `server/src/controllers/tag.controller.ts`, `server/src/services/tag.service.ts`, `server/src/repositories/tag.repository.ts`, `server/src/dtos/tag.dto.ts`
- 최종 정답: `server/src/controllers/tag.controller.ts`, `server/src/services/tag.service.ts`, `server/src/repositories/tag.repository.ts`, `server/src/dtos/tag.dto.ts`
- Codex: correct — tag.controller.ts:112–135와 tag.service.ts:67–105에는 수정·삭제가 따로 있다. tag.dto.ts의 수정 입력과 tag.repository.ts:154–155,195–231의 태그 연결 갱신을 바탕으로 충돌 없는 병합 동작을 추가할 수 있다.
- JS 판정: 

## 27. pig-a3 (feature)

요청: 회원가입할 때 이용 약관에 동의해야만 가입이 되도록 해 주세요.

- 최종: **keep**
- 작성본 정답: `pig-upms/pig-upms-api/src/main/java/com/pig4cloud/pig/admin/api/dto/RegisterUserDTO.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysRegisterController.java`
- 최종 정답: `pig-upms/pig-upms-api/src/main/java/com/pig4cloud/pig/admin/api/dto/RegisterUserDTO.java`, `pig-upms/pig-upms-biz/src/main/java/com/pig4cloud/pig/admin/controller/SysRegisterController.java`
- Codex: out_of_scope — SysRegisterController.java:35-40의 외부 등록 요청에 동의 검사를 추가할 수 있다. RegisterUserDTO.java:17-37에 동의 필드가 없으며 이를 입력받아 보내는 가입 화면은 별도 pig-ui에 있다.
- 최종 판정 근거: RegisterUserDTO has no consent field and SysRegisterController.registerUser (35-40) has no check; both are in manifest and backend enforcement completes it.
- JS 판정: 

## 28. bagisto-a2 (feature)

요청: 로그인하지 않은 고객이 담아 둔 장바구니가 마지막으로 바뀐 뒤 30일이 지나도록 주문을 확정하지 않았다면, 그 장바구니가 자동으로 비워지도록 해 주세요.

- 최종: **keep**
- 작성본 정답: `packages/Webkul/Checkout/src/Models/Cart.php`, `packages/Webkul/Checkout/src/Repositories/CartRepository.php`, `packages/Webkul/Checkout/src/Providers/CheckoutServiceProvider.php`
- 최종 정답: `packages/Webkul/Checkout/src/Models/Cart.php`, `packages/Webkul/Checkout/src/Repositories/CartRepository.php`, `packages/Webkul/Checkout/src/Providers/CheckoutServiceProvider.php`
- Codex: fix — CheckoutServiceProvider.php:22 이하에 주기적 정리를 등록할 수 있다. Checkout/src/Cart.php:433–459에는 항목만 지우는 경로가 있어 CartItem 모델의 부모 수정 시각 전파도 확인해야 한다.
- 최종 판정 근거: CheckoutServiceProvider boot에 스케줄 등록, Cart 모델 is_guest/updated_at 범위, CartRepository 삭제 메서드로 구현 가능. CartItem은 수정 불필요(Cart 저장 시 updated_at 갱신).
- JS 판정: 

## 29. jeecgboot-c3 (bugfix)

요청: 온라인 사용자 목록 조회 응답에 담기는 전체 페이지 수가 페이지 크기와 상관없이 10개씩 나눈 값으로 계산돼요. 고르게 선택한 페이지 크기대로 계산되게 해 주세요.

- 최종: **exclude**
- 작성본 정답: `jeecg-boot/jeecg-module-system/jeecg-system-biz/src/main/java/org/jeecg/modules/system/controller/SysUserOnlineController.java`
- Codex: premise_error — SysUserOnlineController.java:95–99에 10을 하드코딩한 호출이 있다. 응답의 pages는 MyBatis-Plus Page의 getPages가 size와 total로 계산하고 setPages가 별도 값을 저장하지 않는다는 의존성 동작을 기준으로 판정했다.
- 최종 판정 근거: MyBatis-Plus 3.5.16 Page.setPages 는 값을 저장하지 않고 getPages 가 size/total 로 계산하므로 SysUserOnlineController.java:98 의 10 하드코딩은 응답에 영향이 없다(없는 버그).
- JS 판정: 

## 30. immich-c2 (bugfix)

요청: 휴지통에 없던 사진을 섞어 골라 복원하면, 복원 개수가 요청한 장수대로 표시돼요. 실제로 복원된 사진 수만 나오도록 고쳐 주세요.

- 최종: **correct**
- 작성본 정답: `server/src/services/trash.service.ts`, `server/src/repositories/trash.repository.ts`
- 최종 정답: `server/src/services/trash.service.ts`, `server/src/repositories/trash.repository.ts`
- Codex: correct — trash.repository.ts:39–51이 휴지통에서 실제 갱신한 건수를 반환한다. trash.service.ts:21–33은 이 값을 받아 놓고 요청 배열 길이를 응답과 로그에 쓴다.
- JS 판정: 
