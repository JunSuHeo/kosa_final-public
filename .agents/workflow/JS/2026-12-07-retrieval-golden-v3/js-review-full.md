# 골든셋 v3 전수 판정 (500개)

- 날짜: 2026-12-07 (Asia/Seoul)
- 방법: 1차 Codex(`gpt-6.2-sol` high)가 500개 전부를 판정했다. 이어서 Claude(Opus 5.5)가 Codex 의견을 코드로 다시 확인해 최종 판정을 적었다. JS가 최종 판정을 Claude에 위임했으므로 아래 "JS 판정"은 Claude가 쓴 값이다. 단, 앞서 JS가 직접 동의한 표본 30개는 그 판정을 그대로 썼다(`js-review-sample.md`).
- 기준: 정답은 구현에 고쳐야 하거나 반드시 열어 봐야 하는 기존 파일이다.
- 결과: 맞음 412, 틀림 88. 고친 정답은 `PRJ/scripts/knowledge_retrieval/golden_v3_reviewed.json`에 있다. 요청 전제가 틀리거나, 모호하거나, 대상 범위 밖에서만 구현되는 케이스는 그 파일에서 뺐다.
- 한계: 케이스 작성자와 최종 판정자가 같은 회사 모델이다. 사람이 직접 확인한 것은 표본 30개뿐이다.

## mes-fe

### fe-a-01

- 요청: 부품식별표 라벨 용지가 가로 80밀리, 세로 50밀리 규격으로 바뀌었으니 인쇄되는 라벨 크기를 새 용지에 맞춰 주세요.
- 정답: `LabelPrintDialog.tsx`
- Codex 판정: 동의 — 인쇄 iframe의 @page와 카드 크기가 현재 100×60mm 용지 기준이며, 50mm QR도 새 용지의 인쇄 가능 높이에 맞춰야 합니다.
- JS 판정: 맞음 — LabelPrintDialog.tsx 59-79행 @page 100mm×60mm·카드 96×56mm·QR 50mm가 인쇄 크기를 정함

### fe-a-02

- 요청: 가입고 등록 때 발주수량보다 최대 5%까지는 더 들어와도 등록되도록 허용하고, 그 이상만 지금처럼 막아 주세요.
- 정답: `incomingPrepHelpers.ts`
- Codex 판정: 동의 — 입력과 저장이 모두 validateInboundQty를 호출하며, 105% 한도를 계산할 기존 누계는 검사 자식 LOT으로 펼쳐진 가입고를 중복 집계하지 않아야 합니다.
- JS 판정: 맞음 — incomingPrepHelpers.ts 68행 validateInboundQty의 existingTotal+inboundQty>orderQty 판정만 바꾸면 입력·저장(useIncomingPrepEntry 108·154행) 모두 반영

### fe-a-03

- 요청: 발주 품목 금액을 계산할 때 원 단위 올림 대신 반올림으로 처리하도록 바꿔 주세요.
- 정답: `purchaseOrderEntryCalc.ts`
- Codex 판정: 동의 — 화면은 recomputeLineAmounts에서 올림하며 manifest 밖 PurchaseOrderService도 저장 시 금액을 올림으로 다시 계산합니다.
- JS 판정: 맞음 — purchaseOrderEntryCalc.ts 27행 recomputeLineAmounts가 ceilMoney(올림)로 공급가액 계산

### fe-a-04

- 요청: 출하 로트로 검색해 엑셀을 받으면 화면 아래에 보이는 수주 역참조 정보가 파일에는 빠져 있습니다. 엑셀에도 별도 시트로 담기게 해 주세요.
- 정답: `LotTracePage.tsx`
- Codex 판정: 동의 — handleExcel에서 현재 출하 검색의 salesRefs를 별도 시트로 추가할 수 있으며 추적 본표가 비었을 때의 조기 반환도 확인해야 합니다.
- JS 판정: 맞음 — LotTracePage.tsx 146-193행 handleExcel이 LOT추적 시트만 만들고 state salesRefs(101행)는 미포함

### fe-a-05

- 요청: 로트 상세 화면에서 과투입율이 2% 이하로 조금 넘는 경우는 빨간색이 아니라 정상 색으로 보여 주세요.
- 정답: `traceUi.tsx`
- Codex 판정: 동의 — 구매와 제조 상세가 공통 DeviationText를 사용하며 이 컴포넌트의 양수 색상 기준이 현재 0%입니다.
- JS 판정: 맞음 — traceUi.tsx 129-133행 DeviationText가 v>0이면 빨간색, 구매·제조 상세가 공통 사용

### fe-a-06

- 요청: 재고수정 팝업의 입고 내역에서 가입고수량만 쉼표 없이 길게 나와 다른 화면과 표기가 다릅니다. 천 단위 구분이 되게 고쳐 주세요.
- 정답: `StockAdjustDialog.tsx`
- Codex 판정: 빠진 파일 (넣어라 MaterialStockListPage.tsx) — 팝업의 inboundQty는 서식 없이 렌더링되며, 재고현황 화면에 adjust.openDialog 호출이 없어 팝업 진입점도 연결해야 합니다.
- JS 판정: 맞음 — StockAdjustDialog.tsx 114행 {ib.inboundQty}만 포맷 없이 출력(진입 호출 부재는 별개 결함)

### fe-a-07

- 요청: 자재불량현황 표에서 검사번호와 검사자 열은 머리글을 눌러도 정렬이 되지 않습니다. 다른 열처럼 정렬되게 고쳐 주세요.
- 정답: `defectBoardHelpers.tsx`
- Codex 판정: 동의 — SORTABLE_FIELD_KEYS가 클릭 가능 여부를 정하며 manifest 밖 서버 정렬도 검사번호와 검사자를 받으면 검사일자로 대체합니다.
- JS 판정: 맞음 — defectBoardHelpers.tsx 11-18행 SORTABLE_FIELD_KEYS에 inspectNo·inspectorName 없음

### fe-a-08

- 요청: 원소재투입현황의 연도 선택 범위를 최근 5년에서 10년으로 늘려 주세요.
- 정답: `useConsumptionMatrix.ts`
- Codex 판정: 동의 — 연도 선택 목록은 yearChoices가 만들며 manifest 밖 서버 집계는 현재와 직전 달만 읽어 과거 연도 실적 조회는 별도 범위입니다.
- JS 판정: 맞음 — useConsumptionMatrix.ts 51행 yearChoices length 5

### fe-a-09

- 요청: 입고현황 표에서만 입고량과 포장단위 숫자가 쉼표 없이 왼쪽 정렬로 나와 다른 화면과 다릅니다. 천 단위 쉼표와 오른쪽 정렬로 맞춰 주세요.
- 정답: `receiptListColumns.ts`
- Codex 판정: 불필요 파일 (빼라 receiptListColumns.ts) — 파일 주석에서 두 열을 직접 찾을 수 있으며, 두 열 모두 이미 format:number로 설정되어 ListTable이 천 단위 쉼표와 우측 정렬을 적용합니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — receiptListColumns.ts 7·13행이 packingQty·passedQty에 format:"number"를 이미 지정하고 ListTable.tsx 147·355행이 콤마+우측정렬 적용 [JS 직접 동의한 표본]

### fe-a-10

- 요청: 자재재고현황 아래쪽 재고이력은 처음 열 때 20건씩만 보이도록 기본 표시 건수를 바꿔 주세요.
- 정답: `useStockHistory.ts`
- Codex 판정: 빠진 파일 (넣어라 StockHistorySection.tsx) — historySize 초기값과 함께 StockHistorySection의 페이지당 건수 선택에 20을 제공해야 현재 선택값이 실제 조회 건수와 일치합니다.
- JS 판정: 틀림 (빠진 파일) — useStockHistory.ts 11행 초기값 50 변경 시 ServerPagination 기본 옵션[50,100,200,300](23행)에 20이 없어 StockHistorySection.tsx 114행에서 sizeOptions 전달 필요
- 고친 정답: `useStockHistory.ts`, `StockHistorySection.tsx`

### fe-a-11

- 요청: 자재불량현황을 엑셀로 받으면 입고수량과 불량수량이 글자로 저장돼 합계를 낼 수 없습니다. 숫자로 저장되게 고쳐 주세요.
- 정답: `defectBoardExcel.ts`, `defectBoardHelpers.tsx`, `defect.interface.ts`
- Codex 판정: 동의 — 엑셀의 String 변환이 두 열을 텍스트로 저장하며, 행 모델에서 입고수량은 숫자이고 불량수량은 문자열입니다.
- JS 판정: 맞음 — defectBoardExcel.ts 14행 String() 변환, mapDefectRow(defectBoardHelpers 51행)가 defectQty를 문자열로 만들고 타입(defect.interface 13행)도 string

### fe-a-12

- 요청: 자재불량현황에서 검사일자 기간으로도 조회할 수 있도록 검색 조건을 추가해 주세요.
- 정답: `MaterialDefectBoardPage.tsx`, `useDefectBoard.ts`, `defectBoardHelpers.tsx`, `incomingInspectionApi.ts`
- Codex 판정: 동의 — 대상 파일은 자재불량현황 문구로 직접 찾을 수 있으며, API에 기간 필드가 이미 있지만 서버는 검사일자 대신 가입고일자로 조회합니다.
- JS 판정: 맞음 — 화면 입력(Page)·확정조건(useDefectBoard 66행)·composeSearchParams(helpers 60행) 연결, DefectListSearchParams에 dateFrom/dateTo 기존재(api 166행)

### fe-a-13

- 요청: 자재불량현황 목록에 해당 자재를 납품한 거래처명도 함께 보여 주세요.
- 정답: `purchase.ts`, `defect.interface.ts`, `defectBoardHelpers.tsx`, `incomingInspectionApi.ts`
- Codex 판정: 동의 — 응답과 화면 행에 거래처명이 없고 공용 컬럼이 표를 구성하므로 공급처 응답부터 화면까지 연결해야 합니다.
- JS 판정: 맞음 — DefectListItem(api 148행)·MaterialDefectData·mapDefectRow·MATERIAL_DEFECT_COLUMNS 모두 거래처명 없음

### fe-a-14

- 요청: 자재재고현황 표에 적정재고 대비 부족한 수량을 별도 열로 보여 주세요.
- 정답: `purchase.ts`, `stockListColumns.tsx`, `inventory.interface.ts`
- Codex 판정: 동의 — 컬럼·행 변환·행 타입이 부족수량 표시를 담당하며, 적정재고와 현재재고에 표시된 단위가 달라 계산 기준을 확인해야 합니다.
- JS 판정: 맞음 — MATERIAL_INVENTORY_COLUMNS(purchase.ts 66행)·toStockRow(stockListColumns 48행)·MaterialInventoryData에 부족수량 추가 필요

### fe-a-15

- 요청: 자재재고현황에서 원재료만 또는 부자재만 골라 볼 수 있게 계정구분 선택 조건을 넣어 주세요.
- 정답: `MaterialStockListPage.tsx`, `useStockList.ts`, `useAccountTypes.ts`
- Codex 판정: 동의 — 검색 UI와 조회 훅에서 기존 계정구분 분류와 excludeAccountTypes를 사용하면 서버 페이징 전에 대상 품목을 추릴 수 있습니다.
- JS 판정: 맞음 — 검색 UI(Page 49행)·composeBaseParams(useStockList 35행)·useAccountTypes matchRaw/matchSub(19-20행) 사용

### fe-a-16

- 요청: 자재재고현황에서 재고수정을 저장해도 아래 재고이력에 방금 조정한 내역이 바로 나타나지 않습니다.
- 정답: `MaterialStockListPage.tsx`, `useStockAdjust.ts`, `useStockHistory.ts`
- Codex 판정: 동의 — 세 파일은 재고수정과 재고이력 문구로 직접 찾을 수 있으며, 팝업 진입 호출이 없고 동일 품목과 첫 페이지를 다시 지정해도 이력이 갱신되지 않습니다.
- JS 판정: 맞음 — onRefreshHistory(Page 27행)가 같은 selectedItem·page 0으로 재설정해 useStockHistory 51행 의존성이 바뀌지 않아 재조회 안 됨

### fe-a-17

- 요청: 재고수정에서 감소로 조정할 때 현재 재고보다 많은 양은 줄일 수 없게 막아 주세요.
- 정답: `useStockAdjust.ts`, `StockAdjustDialog.tsx`, `inventory.interface.ts`
- Codex 판정: 빠진 파일 (넣어라 MaterialStockListPage.tsx) — 저장 시 현재 재고와 감소량을 비교해야 하며, 자재재고현황 화면에는 adjust.openDialog 호출이 없어 팝업 진입점도 필요합니다.
- JS 판정: 맞음 — useStockAdjust.ts save(48행)에 currentQty 비교, StockAdjustDialog 161행 비활성 조건이 기존 이중 검증 패턴, currentQty는 inventory.interface 13행

### fe-a-18

- 요청: 자재재고현황의 재고이력을 이동일자 기간으로 걸러 볼 수 있게 해 주세요.
- 정답: `StockHistorySection.tsx`, `useStockHistory.ts`, `preReceivingApi.ts`
- Codex 판정: 빠진 파일 (넣어라 MaterialStockListPage.tsx) — 부모 페이지가 이력 훅과 StockHistorySection을 연결하므로 기간 입력과 조회 상태도 전달해야 하며, 서버는 잔량 계산 후 기간을 적용해야 합니다.
- JS 판정: 틀림 (빠진 파일) — 재고이력 상태는 useStockHistory를 호출하는 MaterialStockListPage(23·83-96행)가 StockHistorySection에 props로 전달하므로 페이지 수정 필수
- 고친 정답: `StockHistorySection.tsx`, `useStockHistory.ts`, `preReceivingApi.ts`, `MaterialStockListPage.tsx`

### fe-a-19

- 요청: 가입고관리에서 발주일자뿐 아니라 거래처로도 대상 발주를 찾아볼 수 있게 해 주세요.
- 정답: `IncomingPrepEntryPage.tsx`, `useIncomingPrepEntry.ts`, `purchaseOrderApi.ts`
- Codex 판정: 동의 — 검색 입력을 후보 발주 조회에 연결하고 기존 customerSq를 사용할 수 있으며, 서버의 keyword는 발주번호 검색용입니다.
- JS 판정: 맞음 — IncomingPrepEntryPage 78-85행 검색영역, reloadOrders(useIncomingPrepEntry 51행), loadPurchaseOrders customerSq 파라미터(purchaseOrderApi 9행)

### fe-a-20

- 요청: 가입고 수량을 감소로 조정할 때 현재 가입고된 수량보다 더 많이 줄이지 못하게 해 주세요.
- 정답: `useIncomingPrepEntry.ts`, `PrepAdjustDialog.tsx`
- Codex 판정: 빠진 파일 (넣어라 IncomingPrepEntryPage.tsx) — 가입고 화면에 openAdjust 호출이 없으며, 감소 상한은 선택한 원본 가입고량에 같은 LOT의 기존 조정분을 반영해 확인해야 합니다.
- JS 판정: 맞음 — useIncomingPrepEntry.ts submitAdjust(205행)에서 adjustTarget.inboundQty 비교, PrepAdjustDialog 82행 비활성 조건 동반 [JS 직접 동의한 표본]

### fe-a-21

- 요청: 가입고관리 발주 목록에서 입고요청일이 이미 지난 발주는 눈에 띄게 표시해 주세요.
- 정답: `IncomingPrepEntryPage.tsx`, `incomingPrepHelpers.ts`, `prereceive.interface.ts`
- Codex 판정: 동의 — 목록은 헤더의 inReqDate를 후보 행에 매핑해 표시하므로 날짜가 있는 행을 기준으로 지연 강조를 적용할 수 있습니다.
- JS 판정: 맞음 — IncomingPrepEntryPage 140행이 row.inReqDate 표시, 값은 buildAvailableOrders 42행·AvailableOrderItem 18행

### fe-a-22

- 요청: 발주관리 목록에서 품번이나 품명으로도 검색할 수 있게 해 주세요.
- 정답: `PurchaseOrderBoardPage.tsx`, `usePurchaseOrderBoard.ts`
- Codex 판정: 동의 — 목록이 이미 품목 단위로 펼쳐져 있어 화면 입력과 세션 상태 및 filteredRows에 품번과 품명을 연결하면 됩니다.
- JS 판정: 맞음 — usePurchaseOrderBoard.ts 39-46행 filteredRows와 세션 검색 상태, Page 102-104행 입력

### fe-a-23

- 요청: 발주관리 엑셀을 받으면 단가와 금액이 글자로 들어가서 계산이 안 됩니다. 숫자로 저장되게 해 주세요.
- 정답: `purchaseOrderBoardColumns.tsx`, `purchaseOrderViewModel.ts`
- Codex 판정: 동의 — 엑셀 변환의 String 처리가 원인이며 CURRENCY_FIELD_KEYS가 대상인 단가와 공급가액을 이미 구분합니다.
- JS 판정: 맞음 — purchaseOrderBoardColumns.tsx 41행 String() 변환, 숫자 컬럼은 purchaseOrderViewModel 5-7행 상수 [JS 직접 동의한 표본]

### fe-a-24

- 요청: 발주 금액에 부가세 10%를 적용하는 방침으로 바꾸려 합니다. 발주 등록 때 적용 여부를 고를 수 있게 하고, 품목별 부가세와 합계 금액이 계산되게 해 주세요.
- 정답: `PurchaseOrderEntryPage.tsx`, `usePurchaseOrderEntryForm.ts`, `purchaseOrderEntryCalc.ts`, `purchaseorder.intergace.ts`
- Codex 판정: 동의 — 등록 화면·폼 상태·품목 계산을 연결하면 기존 vatAmt와 totalAmt를 사용하고 서버가 저장 시 적용 여부와 세율로 금액을 재계산합니다.
- JS 판정: 맞음 — usePurchaseOrderEntryForm 230-231행 taxApplyYn:false·taxRate:0 고정, recomputeLineAmounts 31행 vatAmt "0", Page에 선택 UI 없음

### fe-a-25

- 요청: 발주 상세 화면에서 품목별로 지금까지 가입고된 수량과 남은 수량을 함께 보고 싶습니다.
- 정답: `PurchaseOrderViewPage.tsx`, `purchaseOrderViewModel.ts`, `usePurchaseOrderRecord.ts`, `preReceivingApi.ts`
- Codex 판정: 동의 — 상세 조회에서 orderDtlSq로 가입고를 연결하고, 검사 자식 LOT으로 펼쳐진 응답은 inboundSq로 중복 제거해야 누계가 맞습니다.
- JS 판정: 맞음 — ViewPage 194-228행 품목표, toDetailRows(viewModel 27행), usePurchaseOrderRecord가 상세만 조회, loadInbounds(preReceivingApi 55행)의 orderDtlSq·inboundQty 사용

### fe-a-26

- 요청: 발주관리 목록에 입고요청일도 열로 보여 주세요.
- 정답: `purchase.ts`, `purchaseOrderViewModel.ts`, `purchaseorder.intergace.ts`
- Codex 판정: 동의 — 헤더의 inReqDate를 목록 행 모델에 내려 공용 발주 목록 컬럼에 연결하는 경로가 맞습니다.
- JS 판정: 맞음 — purchaseOrderListColumns(purchase.ts 6행)·flattenOrderToListRows baseFields(viewModel 47행)·PurchaseOrderListItem(타입 52행)에 inReqDate 없음

### fe-a-27

- 요청: 발주 품목을 고를 때 원재료와 부자재 외에 상품 계정 품목도 선택할 수 있게 해 주세요.
- 정답: `PurchaseOrderEntryPage.tsx`, `useAccountTypes.ts`
- Codex 판정: 동의 — 발주 화면이 자재 선택창에 계정구분 조건을 넘기며 공용 분류 훅에는 현재 원재료·부자재·제품 판별만 있습니다.
- JS 판정: 맞음 — PurchaseOrderEntryPage 327행 filterAccountType=matchRaw||matchSub, useAccountTypes 7-11행에 상품 분류 없음

### fe-a-28

- 요청: 원소재투입현황에서 품번을 입력해 특정 원소재만 조회할 수 있게 해 주세요.
- 정답: `ConsumptionMatrixTab.tsx`, `useConsumptionMatrix.ts`, `plcRawApi.ts`
- Codex 판정: 동의 — 탭·훅·API 모두 원소재투입현황 문구로 찾을 수 있으며, API와 서버에 이미 itemCode 조건이 있어 탭에서 전달하면 됩니다.
- JS 판정: 맞음 — ConsumptionMatrixTab 입력·useConsumptionMatrix 60행 loadUsageMatrix 호출, UsageStatusReq.itemCode 기존재(plcRawApi 30행)

### fe-a-29

- 요청: 원소재투입분석상세의 과투입율을 회차 안의 비중이 아니라 표준 투입량 대비 초과 비율로 계산해 주세요.
- 정답: `useConsumptionDetail.ts`, `ConsumptionDetailTab.tsx`
- Codex 판정: 동의 — 훅의 소재별 _rate는 회차 내 비중을 구하며 탭은 그 값과 평균을 그대로 표시하므로 회차별 표준량을 분모로 삼아야 합니다.
- JS 판정: 맞음 — useConsumptionDetail.ts 165행 _rate=회차 내 비중, 182행 평균, ConsumptionDetailTab 229·246행이 표시

### fe-a-30

- 요청: 자정을 넘겨 끝난 야간 작업은 원소재투입분석상세에서 다음날 투입 기록이 빠져 보입니다.
- 정답: `useConsumptionDetail.ts`, `plcRawApi.ts`, `workOrderApi.ts`
- Codex 판정: 동의 — 작업지시 시작·종료 시각은 이미 응답에 있고 PLC API도 기간을 지원하므로 선택 LOT의 날짜 범위로 조회할 수 있습니다.
- JS 판정: 맞음 — useConsumptionDetail.ts 81-85행 PLC 조회를 targetDate 하루로 고정, workStartTime/workEndTime(WorkOrderRes)·dateFrom/dateTo(plcRawApi 6-7행)

### fe-a-31

- 요청: 원소재투입분석 화면에서도 조회한 호기별 측정값을 엑셀로 내려받을 수 있게 해 주세요.
- 정답: `ConsumptionAnalysisTab.tsx`, `useConsumptionAnalysis.ts`, `excelDownload.ts`
- Codex 판정: 동의 — 조회 버튼이 있는 탭과 기존 호기별 행·열을 만드는 훅이 출력 기능을 맡고 공용 엑셀 유틸이 파일명을 제공합니다.
- JS 판정: 맞음 — ConsumptionAnalysisTab 78행 조회 버튼 옆 엑셀 버튼, analysisRows/Columns(useConsumptionAnalysis 69-92행), buildExcelFileName 표준(excelDownload 57행)

### fe-a-32

- 요청: 입고현황에서 창고구분으로도 걸러 볼 수 있게 검색 조건을 추가해 주세요.
- 정답: `MaterialReceiptListPage.tsx`, `useReceiptList.ts`, `receiptListHelpers.ts`
- Codex 판정: 동의 — 표 행에 warehouseLocation이 이미 있고 페이지 입력·검색 상태·applyReceiptFilters를 연결하면 창고구분으로 거를 수 있습니다.
- JS 판정: 맞음 — MaterialReceiptListPage 45-57행 검색 필드, useReceiptList 24-57행 상태, applyReceiptFilters(helpers 63행)에 창고 조건 추가

### fe-a-33

- 요청: 입고현황에서 검색으로 걸러낸 뒤 항목을 체크하고 라벨을 출력하면 엉뚱한 자재의 라벨이 나옵니다.
- 정답: `useReceiptList.ts`, `receiptListHelpers.ts`, `MaterialReceiptListPage.tsx`
- Codex 판정: 동의 — 필터 뒤 번호를 다시 매겨 체크하는 반면 라벨은 원본 번호로 조회하므로 같은 행 식별자를 표와 라벨에 사용해야 합니다.
- JS 판정: 맞음 — useReceiptList 60행 tableRows no를 필터 후 재부여하는데 95행 selectedRows는 allRows(toReceiptRow 35행 원본 번호)로 조회, Page 66행 rowKey=row.no

### fe-a-34

- 요청: 부품식별표 라벨에 입고일자와 입고 수량도 함께 찍히게 해 주세요.
- 정답: `LabelPrintDialog.tsx`, `receiptListHelpers.ts`, `receiving.interface.ts`
- Codex 판정: 동의 — 실제 인쇄 HTML은 QR 이미지만 복사하며 구매 LOT 중복 제거 시 첫 검사 자식 행의 수량을 전체 입고량으로 쓰지 않도록 해야 합니다.
- JS 판정: 맞음 — LabelItem(LabelPrintDialog 12행)·표시/QR(114-123행), buildLabelTargets(helpers 101행), ReceivingData inboundDate·passedQty

### fe-a-35

- 요청: 로트 추적 검색에 거래처명과 기간 조건을 추가해서 범위를 좁혀 조회하고 싶습니다.
- 정답: `LotTracePage.tsx`, `lot-trace.interface.ts`, `lotTraceApi.ts`
- Codex 판정: 동의 — 기존 검색 타입과 API는 기간·거래처 필드를 전달할 수 있지만 manifest 밖 서버 검색이 customerName을 사용하지 않습니다.
- JS 판정: 맞음 — LotTracePage buildParams(54행)·검색표(270-309행), LotTraceSearchReq에 customerName·dateFrom·dateTo 기존재, lotTraceApi로 전달

### fe-a-36

- 요청: 구매 로트 상세의 기본 정보에 입고검사 로트 번호도 함께 표시해 주세요.
- 정답: `traceDetailScreens.tsx`, `lot-trace.interface.ts`
- Codex 판정: 동의 — 구매 LOT 상세 문구로 화면과 타입을 직접 찾을 수 있으며, 서버 응답의 검사번호는 입고검사 LOT 번호와 다른 필드입니다.
- JS 판정: 맞음 — PurchaseLotDetail info(traceDetailScreens 74행)와 PurchaseLotDetailRes(타입 69행)에 입고검사 LOT 필드 없음

### fe-a-37

- 요청: 입고검사 결과가 아직 나오지 않은 대기 건도 입고현황에 보이게 하고, 검사 상태를 함께 표시해 주세요.
- 정답: `receiptListHelpers.ts`, `receiving.interface.ts`, `purchase.ts`
- Codex 판정: 동의 — WAIT 행을 제외하는 가시성 조건과 행 매핑을 고치고 기존 응답의 검사 상태를 화면 타입과 공용 컬럼에 연결해야 합니다.
- JS 판정: 맞음 — selectVisibleInbounds(helpers 24-28행)가 PASS·null만 남김, ReceivingData·RECEIVING_LIST_COLUMNS에 검사상태 없음

### fe-a-38

- 요청: 재고수정, 가입고 등록과 조정, 발주 저장 기록의 작성자가 모두 관리자 계정으로만 남습니다. 실제 로그인한 사람이 기록되게 해 주세요.
- 정답: `useStockAdjust.ts`, `useIncomingPrepEntry.ts`, `usePurchaseOrderEntryForm.ts`, `UserContext.tsx`
- Codex 판정: 동의 — 세 저장 훅의 admin과 로그인 컨텍스트가 프런트 경로이며, 가입고·재고조정 서버는 writerId를 무시하고 발주 신규 생성도 이 값을 저장하지 않습니다.
- JS 판정: 맞음 — writerId "admin" 고정: useStockAdjust 70행, useIncomingPrepEntry 179·223행, usePurchaseOrderEntryForm 232행, UserContext 3-9·44행 userInfo

### fe-a-39

- 요청: 가입고 수량을 정수뿐 아니라 소수점 셋째 자리까지 입력할 수 있게 해 주세요.
- 정답: `useIncomingPrepEntry.ts`, `incomingPrepHelpers.ts`, `IncomingPrepEntryPage.tsx`, `PrepAdjustDialog.tsx`
- Codex 판정: 동의 — 두 입력의 step과 검증·저장 파싱이 정수 기준이며, 가입고 화면에는 현재 조정 팝업을 여는 호출도 없습니다.
- JS 판정: 맞음 — parseInt: useIncomingPrepEntry 177·207행, validateInboundQty 61-63행, step="1": IncomingPrepEntryPage 148행, PrepAdjustDialog 63·82행

### fe-a-40

- 요청: 입고현황 자료가 많아져 느리니, 입고일자와 거래처 조건을 처음 조회할 때부터 적용해 필요한 것만 받아오게 해 주세요.
- 정답: `useReceiptList.ts`, `receiptListHelpers.ts`, `preReceivingApi.ts`, `MaterialReceiptListPage.tsx`
- Codex 판정: 동의 — 입고일 범위는 서버에서 처리할 수 있지만 현재 keyword는 LOT 번호만 검색하므로 거래처명 서버 조건을 별도로 연결해야 합니다.
- JS 판정: 맞음 — useReceiptList 34행 loadInbounds({}) 전체 조회, loadInbounds dateFrom/dateTo/keyword(preReceivingApi 55-60행), 화면 필터 applyReceiptFilters, 검색은 Page 45행 reload [JS 직접 동의한 표본]

### fe-a-41

- 요청: 자재재고현황에서 적정재고에 못 미치는 품목만 모아 볼 수 있는 선택 조건을 추가해 주세요.
- 정답: `MaterialStockListPage.tsx`, `useStockList.ts`, `preReceivingApi.ts`, `stockListColumns.tsx`, `inventory.interface.ts`
- Codex 판정: 불필요 파일 (빼라 inventory.interface.ts) — 부족 판정은 서버가 페이징 전에 해야 하며, ENOUGH/SHORT 의미는 API와 매핑에서 확인되고 화면 행 타입은 문자열 선언만 갖습니다.
- JS 판정: 맞음 — Page 검색영역·composeBaseParams(useStockList 35행)·InventorySearchParams(api 113행), 상태값 ENOUGH/SHORT는 stockListColumns 15행·MaterialInventoryData.stockStatus [JS 직접 동의한 표본]

### fe-a-42

- 요청: 가입고 등록이 끝나면 새로 부여된 구매 로트의 부품식별표를 그 자리에서 바로 출력할 수 있게 해 주세요.
- 정답: `IncomingPrepEntryPage.tsx`, `useIncomingPrepEntry.ts`, `LabelPrintDialog.tsx`, `preReceivingApi.ts`, `prereceive.interface.ts`
- Codex 판정: 불필요 파일 (빼라 prereceive.interface.ts) — purchaseLotNoPreview는 사전 채번값이라 저장된 LOT의 근거가 될 수 없으며, 현재 persistInbounds는 실제 채번값을 반환하지 않습니다.
- JS 판정: 맞음 — submit(useIncomingPrepEntry 143행) 후 라벨 다이얼로그, LabelItem(LabelPrintDialog 12행) 입력, InboundRes purchaseLotNo·storageLocation, PreReceivingTableItem.purchaseLotNoPreview

### fe-a-43

- 요청: 발주 목록, 발주 상세, 발주 등록 화면의 금액 표시 방식이 제각각이니 모두 같은 원 단위 표기로 통일해 주세요.
- 정답: `PurchaseOrderViewPage.tsx`, `purchaseOrderBoardColumns.tsx`, `purchaseOrderEntryCalc.ts`, `numberFormat.ts`, `PurchaseOrderEntryPage.tsx`
- Codex 판정: 동의 — 목록·상세는 formatCurrency를, 등록 화면은 별도의 toCurrencyLabel을 써 원 단위 표시를 통일하려면 세 경로를 대조해야 합니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 목록(purchaseOrderBoardColumns 22행)·상세(ViewPage 66행)는 formatCurrency="₩ "+toLocaleString(numberFormat 43-46행), 등록은 toCurrencyLabel="₩ "+toLocaleString(EntryCalc 6-10행)으로 이미 같은 표기

### fe-a-44

- 요청: 발주 품목마다 입고 요청일을 따로 지정할 수 있게 해 주세요. 발주 상세 화면에서도 품목별 요청일이 보여야 합니다.
- 정답: `PurchaseOrderEntryPage.tsx`, `usePurchaseOrderEntryForm.ts`, `purchaseorder.intergace.ts`, `purchaseOrderApi.ts`, `purchaseOrderEntryCalc.ts`, `purchaseOrderViewModel.ts`, `PurchaseOrderViewPage.tsx`
- Codex 판정: 빠진 파일 (넣어라 purchase.ts) — 등록과 상세가 purchase.ts의 purchaseOrderItemColumns를 함께 순회하므로 품목별 요청일 열 정의와 저장·복원 매핑이 모두 필요합니다.
- JS 판정: 틀림 (빠진 파일) — 등록(EntryPage 243·275행)·상세(ViewPage 194·218행)가 purchase.ts 22행 purchaseOrderItemColumns를 함께 순회하므로 요청일 열 정의 추가 필요
- 고친 정답: `PurchaseOrderEntryPage.tsx`, `usePurchaseOrderEntryForm.ts`, `purchaseorder.intergace.ts`, `purchaseOrderApi.ts`, `purchaseOrderEntryCalc.ts`, `purchaseOrderViewModel.ts`, `PurchaseOrderViewPage.tsx`, `purchase.ts`

### fe-a-45

- 요청: 로트 추적 결과에서 출하 행의 상세 버튼을 눌러도 아무 화면도 열리지 않습니다. 출하 정보, 출하 검사, 연계 제조 로트를 담은 출하 상세가 열리게 해 주세요.
- 정답: `LotTracePage.tsx`, `traceDetailScreens.tsx`, `traceUi.tsx`, `lotTraceApi.ts`, `lot-trace.interface.ts`
- Codex 판정: 동의 — 출하 버튼에는 상세 분기가 없고 로트 API에도 출하 상세가 없어 화면 전환·상세 컴포넌트·조회 계약을 연결해야 합니다.
- JS 판정: 틀림 (불필요 파일) — openDetail(LotTracePage 217-220행)에 ship 분기 없음, 상세 컴포넌트·API·타입 필요; traceUi는 기존 상세 화면이 이미 쓰는 재사용 컴포넌트라 불필요
- 고친 정답: `LotTracePage.tsx`, `traceDetailScreens.tsx`, `lotTraceApi.ts`, `lot-trace.interface.ts`

### fe-a-46

- 요청: 원재료 중량 단위를 킬로그램에서 톤으로 바꿔, 자재재고현황과 로트 상세의 재고량과 투입량을 톤으로 보여 주세요.
- 정답: `unitConvert.ts`, `purchase.ts`, `traceDetailScreens.tsx`, `stockListColumns.tsx`, `StockHistorySection.tsx`
- Codex 판정: 동의 — 공통 kg 라벨은 다른 중량에도 쓰이고 currentQty 원값은 업무 로직에 전달되므로 대상 재고량과 투입량을 표시할 때 환산해야 합니다.
- JS 판정: 맞음 — UNITS.weight(unitConvert 14행), 현재재고 라벨(purchase.ts 74행), traceDetailScreens 107·127·267행 투입량·현재고, toStockRow currentQty, StockHistorySection 수량 [JS 직접 동의한 표본]

### fe-a-47

- 요청: 원소재사용현황에서 분석 탭과 분석상세 탭을 오갈 때 고른 라인이 따로 놀지 않고 그대로 유지되게 해 주세요.
- 정답: `RawMaterialConsumptionPage.tsx`, `useLineMachineOptions.ts`, `useConsumptionAnalysis.ts`, `useConsumptionDetail.ts`, `ConsumptionAnalysisTab.tsx`, `ConsumptionDetailTab.tsx`
- Codex 판정: 불필요 파일 (빼라 useLineMachineOptions.ts) — 라인 관련 파일은 각 탭과 화면 명칭으로 직접 찾을 수 있으며, 옵션 훅은 이미 공유되고 선택 기본값과 상태는 각 탭의 데이터 훅이 소유합니다.
- JS 판정: 맞음 — JS 표본 판정: 페이지가 이미 옵션 훅을 쓰고 두 훅이 그 타입을 쓴다. 경계선 판단. [JS 직접 동의한 표본]

### fe-a-48

- 요청: 자재불량현황에서 불합격 건을 누르면 해당 로트의 추적 화면으로 바로 넘어가게 해 주세요.
- 정답: `MaterialDefectBoardPage.tsx`, `defectBoardHelpers.tsx`, `defect.interface.ts`, `LotTracePage.tsx`, `App.tsx`
- Codex 판정: 동의 — 불합격 행의 LOT는 보통 검사 LOT이며 기존 접두어 판별은 이를 제조로 보내므로 구매 상세로 연결할 때 LOT 종류를 명시해야 합니다.
- JS 판정: 맞음 — Page ListTable(76행) 행 클릭, mapDefectRow lotNo(helpers 55행), App.tsx 493행 LotTracePage 무props, LotTracePage 368행 초기 검색 없음

### fe-a-49

- 요청: 발주 품목을 고를 때 선택한 거래처에 매입 단가가 없는 품목도 고를 수 있게 하되, 단가가 비어 있으면 저장 전에 알려 주세요.
- 정답: `PurchaseOrderEntryPage.tsx`, `MaterialSelectDialog.tsx`, `unitPriceStandardApi.ts`, `purchaseOrderEntryCalc.ts`, `usePurchaseOrderEntryForm.ts`
- Codex 판정: 동의 — 선택창은 활성 매입 단가가 있는 품목만 남기고 누락을 0으로 채우며, 등록 화면에서 단가를 편집할 수 없어 저장 전 안내 흐름도 확인해야 합니다.
- JS 판정: 맞음 — MaterialSelectDialog 86-88행 단가 등록 품목만 남김, Page 320-328행 호출, materialsToOrderItems 58행 단가 기본값, validate(usePurchaseOrderEntryForm 208행)

### fe-a-50

- 요청: 입고현황, 발주관리, 원소재투입현황에서 엑셀을 받을 때 파일 이름에 조회한 기간이나 연도가 들어가게 해 주세요.
- 정답: `excelDownload.ts`, `useReceiptList.ts`, `useConsumptionMatrix.ts`, `purchaseOrderBoardColumns.tsx`, `PurchaseOrderBoardPage.tsx`
- Codex 판정: 동의 — 각 메뉴의 엑셀 경로와 파일명 유틸은 문구로 직접 찾을 수 있으며, 기존 conditions 인자에 조회 기간이나 선택 연도를 전달하면 됩니다.
- JS 판정: 맞음 — buildExcelFileName이 conditions 인자를 이미 지원(excelDownload 57-60행), 호출부 useReceiptList 84행·useConsumptionMatrix 113행·exportPurchaseOrders 52행·BoardPage 77행

### fe-b-01

- 요청: 설비가동현황 그래프에서 가동시간 선은 파란색, 비가동시간 선은 주황색으로 바꿔 주세요. 현장 모니터에서 빨강·초록 구분이 잘 안 된다는 의견이 있습니다.
- 정답: `RunStatusTrendChart.tsx`
- Codex 판정: 동의 — 가동·비가동 두 선의 stroke가 각각 OPERATING_COLOR와 DOWNTIME_COLOR를 사용합니다.
- JS 판정: 맞음 — RunStatusTrendChart.tsx:14-15 OPERATING_COLOR/DOWNTIME_COLOR 상수가 두 선 stroke(56,65행)를 결정 [JS 직접 동의한 표본]

### fe-b-02

- 요청: 예전에 라인 이름을 하이픈을 섞어 입력해 둔 생산실적이 생산추이 화면의 라인별 합계에서 빠지고 있습니다. 표기가 조금 달라도 같은 라인으로 합산되게 고쳐 주세요.
- 정답: `trendChartHelpers.ts`
- Codex 판정: 동의 — buildTrendMatrix가 실적과 카탈로그 양쪽에 toCanonicalLineKey를 적용하므로 여기서 하이픈을 정규화하면 됩니다.
- JS 판정: 맞음 — trendChartHelpers.ts:24-29 toCanonicalLineKey가 괄호·대소문자만 정규화하고 buildTrendMatrix(64,71행)가 양쪽에 적용

### fe-b-03

- 요청: 작업지시 목록의 작업상태에서 중지된 지시는 '작업중지' 대신 '보류'로 표시해 주세요.
- 정답: `workOrderBoardHelpers.ts`
- Codex 판정: 동의 — 목록의 작업상태 문구는 describeWorkStatus가 STOPPED를 작업중지로 바꾸는 분기에서 나옵니다.
- JS 판정: 맞음 — workOrderBoardHelpers.ts:27-28 describeWorkStatus의 STOPPED→"작업중지" 분기만 바꾸면 됨

### fe-b-04

- 요청: 생산계획의 예상소요시간은 앞으로 소수점 없이 분 단위로 올림한 값으로 계산하는 것으로 기준을 바꾸겠습니다.
- 정답: `usePlanForm.ts`
- Codex 판정: 동의 — 등록·수정이 공유하는 deriveEstimatedTime이 계획량을 생산속도로 나누고 소수점 두 자리 문자열을 반환합니다.
- JS 판정: 맞음 — usePlanForm.ts:7-12 deriveEstimatedTime가 toFixed(2) 반환, 등록·수정 공용

### fe-b-05

- 요청: 작업지시 생산 로트번호의 순번을 두 자리에서 세 자리로 늘려 주세요. 한 달에 한 라인에서 백 건 가까이 지시가 나가고 있습니다.
- 정답: `workOrderEntryHelpers.ts`
- Codex 판정: 빠진 파일 (넣어라 useWorkOrderEntryForm.ts) — 조회 실패 시 훅이 composeLotNo를 건너뛰고 01을 붙이며, 매니페스트 밖 서버 중복 채번에도 %02d가 남아 있습니다.
- JS 판정: 틀림 (빠진 파일) — workOrderEntryHelpers.ts:43 composeLotNo padStart(2) 외에 useWorkOrderEntryForm.ts:72 조회 실패 폴백이 buildLotPrefix+"01"로 2자리 순번을 직접 만들어 함께 바꿔야 함
- 고친 정답: `workOrderEntryHelpers.ts`, `useWorkOrderEntryForm.ts`

### fe-b-06

- 요청: 생산계획 목록 검색 영역의 품명 칸에 글자를 입력해도 아무 것도 써지지 않습니다.
- 정답: `ProductionPlanBoardPage.tsx`
- Codex 판정: 동의 — 품명 입력값이 빈 문자열로 고정되고 onChange가 비어 있어 목록 페이지의 입력 상태 연결이 필요합니다.
- JS 판정: 맞음 — ProductionPlanBoardPage.tsx:129 품명 입력이 value=""·빈 onChange로 고정

### fe-b-07

- 요청: 설비 이력카드 표의 머리글 중 '조치내용 & 특기사항'을 '조치 및 특이사항'으로, '조치자'를 '조치담당자'로 바꿔 주세요.
- 정답: `eqipment.ts`
- Codex 판정: 동의 — 이력카드 화면 표의 두 머리글은 eqipment.ts의 HISTORY_CARD_COLUMNS에서 렌더링합니다.
- JS 판정: 맞음 — eqipment.ts:178-184 HISTORY_CARD_COLUMNS가 화면 표 머리글(EquipmentHistoryCardPage.tsx:316) 정의; 인쇄 HTML(79-81행)은 요청 범위 밖

### fe-b-08

- 요청: 생산분석 메뉴에 들어가면 불량현황 대신 생산추이 탭이 먼저 보이도록 하고, 탭 순서도 생산추이를 맨 앞으로 옮겨 주세요.
- 정답: `ProductionAnalysisPage.tsx`
- Codex 판정: 동의 — ProductionAnalysisPage가 탭 배열의 순서와 기본 선택값 defect를 함께 정의합니다.
- JS 판정: 맞음 — ProductionAnalysisPage.tsx:9-16 TABS 순서와 useState("defect") 기본값

### fe-b-09

- 요청: 점검항목 정의서에서 점검방법이 육안뿐 아니라 촉감이나 청음인 항목도 수치 범위 검사를 하지 않는 것으로 기준을 정하겠습니다.
- 정답: `DailyInspectionPage.tsx`
- Codex 판정: 동의 — 정의서의 선택지와 수치 검증을 바꿔야 하며 매니페스트 밖 FacilityInspectionRegisterPage에도 별도 선택지와 검증이 있습니다.
- JS 판정: 맞음 — DailyInspectionPage.tsx:19,35 isVisualMethod가 범위 검증 생략을 결정(등록 화면 FacilityInspectionRegisterPage는 매니페스트 밖)

### fe-b-10

- 요청: 예비품 목록에서 보관위치로도 검색할 수 있게 검색 조건을 하나 추가해 주세요.
- 정답: `SparePartsPage.tsx`
- Codex 판정: 동의 — 예비품 목록이 이미 storageLoc을 받고 페이지에서 페이징 전에 검색 조건을 적용합니다.
- JS 판정: 맞음 — SparePartsPage.tsx:67-73 클라이언트 필터에 조건 추가, storageLoc은 spare.interface.ts:30에 이미 존재

### fe-b-11

- 요청: 설비가동현황 그래프에 일자별 가동·비가동 시간 외에 비가동이 몇 번 발생했는지도 함께 보여 주세요.
- 정답: `runStatusHelpers.ts`, `RunStatusTrendChart.tsx`
- Codex 판정: 동의 — summarizeByDate에서 실제 비가동 구간을 세고 RunStatusTrendChart에서 건수 계열과 툴팁 단위를 표시하면 됩니다.
- JS 판정: 맞음 — runStatusHelpers.ts:204-223 summarizeByDate 일자 집계에 건수 추가, RunStatusTrendChart.tsx:52-69에 계열 추가

### fe-b-12

- 요청: 현장 단말에서 비가동 사유를 '공압'으로 줄여 입력하면 설비가동현황과 비가동현황 모두 원래 이름인 '공압문제'가 아니라 줄임말 그대로 나옵니다.
- 정답: `runStatusHelpers.ts`, `downtimeBoardHelpers.ts`
- Codex 판정: 동의 — 두 화면이 각각 별칭표를 사용하며 비가동현황은 공통정보 조회 실패 시 별도 기본 유형 목록으로 열을 구성합니다.
- JS 판정: 맞음 — runStatusHelpers.ts:8-18, downtimeBoardHelpers.ts:9-25 두 별칭표·기본유형에 "공압" 없음; 각 화면이 별도 표 사용

### fe-b-13

- 요청: 비가동현황에서 특정 비가동 유형이 발생한 날만 골라 볼 수 있도록 검색 조건에 비가동유형 선택을 추가해 주세요.
- 정답: `useDowntimeStatusBoard.ts`, `DowntimeStatusBoardPage.tsx`
- Codex 판정: 빠진 파일 (넣어라 downtimeBoardHelpers.ts) — 집계기가 0분으로 기록된 비가동의 유형을 버리므로 발생 여부로 검색하려면 집계에서도 유형을 보존해야 합니다.
- JS 판정: 틀림 (빠진 파일) — JS 표본 판정: 유형별 값은 downtimeBoardHelpers 집계(116행)에서 만들어지고 0분 기록은 유형이 버려진다. [JS 직접 동의한 표본]
- 고친 정답: `useDowntimeStatusBoard.ts`, `DowntimeStatusBoardPage.tsx`, `downtimeBoardHelpers.ts`

### fe-b-14

- 요청: 생산추이 표와 엑셀에 라인별 월평균 생산길이 열을 추가해 주세요.
- 정답: `useProductionTrend.ts`, `TrendDataTable.tsx`, `trendChartExport.ts`
- Codex 판정: 빠진 파일 (넣어라 ProductionTrendChartPage.tsx) — 훅에서 월평균을 계산하면 ProductionTrendChartPage가 그 값을 표와 엑셀 함수 양쪽에 전달해야 합니다.
- JS 판정: 틀림 (빠진 파일) — useProductionTrend.ts에서 월평균을 계산하면 ProductionTrendChartPage.tsx:14-39,76-82가 훅 반환값을 표·엑셀에 직접 전달하므로 페이지도 수정 필요
- 고친 정답: `useProductionTrend.ts`, `TrendDataTable.tsx`, `trendChartExport.ts`, `ProductionTrendChartPage.tsx`

### fe-b-15

- 요청: 생산추이 그래프에 라인이 아홉 개 이상 표시되면 앞 라인과 같은 색이 반복되어 구분이 안 됩니다.
- 정답: `trendChartHelpers.ts`, `TrendLineChart.tsx`
- Codex 판정: 동의 — 헬퍼의 팔레트는 8색이고 TrendLineChart의 인덱스 나머지 연산에서 아홉 번째 라인부터 색이 반복됩니다.
- JS 판정: 맞음 — trendChartHelpers.ts:10 SERIES_PALETTE 8색, TrendLineChart.tsx:66 idx % length 순환이 반복을 결정

### fe-b-16

- 요청: 생산분석의 생산추이 탭 제목과 내려받은 엑셀 시트 이름이 '생산분석'으로 나옵니다. 둘 다 '생산추이'로 맞춰 주세요.
- 정답: `ProductionTrendChartPage.tsx`, `trendChartExport.ts`
- Codex 판정: 동의 — 탭 버튼은 이미 생산추이이며 하위 화면 제목과 엑셀 시트명에 생산분석이 각각 남아 있습니다.
- JS 판정: 맞음 — ProductionTrendChartPage.tsx:46 title="생산분석", trendChartExport.ts:7 SHEET_TITLE="생산분석"

### fe-b-17

- 요청: 생산계획은 등록할 때도 라인을 반드시 고르게 하고, 등록·수정 모두 계획량이 0이면 저장되지 않게 해 주세요.
- 정답: `ProductionPlanEntryPage.tsx`, `ProductionPlanUpdatePage.tsx`
- Codex 판정: 동의 — 등록은 임시 행 추가 전에 라인과 수량을 검증해야 하며 수정은 기존 라인 검사에 수량 검사를 더해야 합니다.
- JS 판정: 맞음 — ProductionPlanEntryPage.tsx:82-91 stageCurrentForm 가드에 라인·수량 없음, ProductionPlanUpdatePage.tsx:116 라인만 검사

### fe-b-18

- 요청: 작업지시를 저장할 때 관리단위중량이 기준단위중량보다 20% 넘게 크면 확인 경고를 띄워 주세요.
- 정답: `workOrderEntryHelpers.ts`, `useWorkOrderEntryForm.ts`
- Codex 판정: 동의 — 중량 비교는 검증 헬퍼가 담당하고 저장 훅은 현재 경고가 뜨면 즉시 반환하므로 확인 후 진행 여부도 여기서 결정합니다.
- JS 판정: 맞음 — workOrderEntryHelpers.ts:154-177 validateMasterWeights에 비율 검사 추가, useWorkOrderEntryForm.ts:402-406 경고 시 즉시 return이라 확인 후 진행 처리 필요

### fe-b-19

- 요청: 예비품 등록·수정 때 안전재고량과 현재고량은 음수를 넣을 수 없고, 구입일자는 오늘 이후로 입력할 수 없게 해 주세요.
- 정답: `SparePartsRegisterPage.tsx`, `SparePartsEditPage.tsx`
- Codex 판정: 동의 — 등록은 임시 행을 적재한 뒤 저장하고 수정은 별도 폼에서 저장하므로 두 입력 경로에 수량·날짜 검증이 필요합니다.
- JS 판정: 맞음 — SparePartsRegisterPage.tsx·SparePartsEditPage.tsx:69-70 저장 전 검증에 수량·구입일자 검사 없음

### fe-b-20

- 요청: 설비 관련 묶음 화면에서 처음 열리는 탭을 설비정보/이력 쪽은 이력관리로, 설비점검 쪽은 일상점검현황으로 바꿔 주세요.
- 정답: `EquipmentHistoryTabsPage.tsx`, `EquipmentInspectionTabsPage.tsx`
- Codex 판정: 동의 — 각 탭 컨테이너에 최초 선택값 info와 definition이 따로 지정되어 있습니다.
- JS 판정: 맞음 — EquipmentHistoryTabsPage.tsx:16 useState("info"), EquipmentInspectionTabsPage.tsx:20 useState("definition")

### fe-b-21

- 요청: 기간별 비가동현황에 투입시간 대비 비가동시간 비율을 퍼센트로 보여 주는 열을 추가하고 엑셀에도 넣어 주세요.
- 정답: `downtimeBoardHelpers.ts`, `nonoperation.interface.ts`, `DowntimeStatusBoardPage.tsx`
- Codex 판정: 동의 — 집계기는 투입시간과 비가동 합계를 이미 계산하며 행 타입과 화면 페이지가 새 비율을 표와 엑셀로 전달할 수 있습니다.
- JS 판정: 맞음 — downtimeBoardHelpers.ts:123-130 투입·비가동 합계 보유, nonoperation.interface.ts:9-22 행 타입, DowntimeStatusBoardPage.tsx:17-41,65-79 컬럼·엑셀

### fe-b-22

- 요청: 설비가동현황을 열 때 전체 기록을 다 받아온 뒤 거르지 말고, 선택한 기간과 라인에 해당하는 기록만 불러오도록 바꿔 주세요. 데이터가 쌓이면서 화면이 느립니다.
- 정답: `useFacilityRunStatus.ts`, `workResultApi.ts`, `workResult.interface.ts`
- Codex 판정: 동의 — 훅에서 조회 조건을 보내고 API 타입을 맞춰야 하며 매니페스트 밖 DowntimeService도 현재 작업지시 키만 적용하므로 수정이 필요합니다.
- JS 판정: 맞음 — useFacilityRunStatus.ts:51 조건 없이 조회, workResult.interface.ts:68-72 DowntimeSearchParams에 기간·라인명 없음, workResultApi.ts:43-44가 params를 그대로 전송

### fe-b-23

- 요청: 불량현황에서 라인을 골라 검색하면 라인 조건도 처음부터 서버 조회에 포함되도록 해 주세요. 지금은 다 불러온 뒤 화면에서만 걸러집니다.
- 정답: `useDefectBoard.ts`, `workResult.interface.ts`
- Codex 판정: 동의 — 검색 훅이 lineName만 누락하며 검색 타입과 서버 불량 집계는 이미 라인명 조건을 처리합니다.
- JS 판정: 맞음 — useDefectBoard.ts:37-42 lineName 누락, workResult.interface.ts:15 lineName 필드 확인

### fe-b-24

- 요청: 불량현황에 생산량 대비 불량수량 비율(불량률)을 열로 추가하고 엑셀에도 포함해 주세요.
- 정답: `defectBoardHelpers.ts`, `defect.interface.ts`, `defectBoardExport.ts`
- Codex 판정: 동의 — 행 변환기가 생산량·불량수량을 보유하며 defectBoardExport가 화면 컬럼과 엑셀 행을 함께 정의합니다.
- JS 판정: 맞음 — defectBoardHelpers.ts:29 mapSummaryRowToDefectData, defect.interface.ts:9-24 행 모델, defectBoardExport.ts:15,49 컬럼·엑셀 정의

### fe-b-25

- 요청: 공통정보의 라인 구분을 불러오지 못하면 생산추이가 계속 '데이터가 없습니다'로만 나옵니다. 이때는 실적에 기록된 라인 이름 그대로라도 보여 주세요.
- 정답: `useProductionTrend.ts`, `trendChartHelpers.ts`, `workResultApi.ts`
- Codex 판정: 동의 — 카탈로그가 비면 조회 가드와 표시 라인 산출이 모두 막히며 생산추이 API의 lineName으로 원본 표기를 복원할 수 있습니다.
- JS 판정: 맞음 — useProductionTrend.ts:41 카탈로그 빈 경우 조회 중단·68-75 activeLines 카탈로그 기준, trendChartHelpers.ts:72-73 카탈로그 외 라인 버림, workResultApi.ts:53 응답 형태

### fe-b-26

- 요청: 생산계획 목록에서 일자나 품번을 넣고 검색을 눌러도 목록이 전혀 바뀌지 않습니다.
- 정답: `ProductionPlanBoardPage.tsx`, `usePlanBoard.ts`, `productionPlanApi.ts`
- Codex 판정: 불필요 파일 (빼라 productionPlanApi.ts) — 조회 응답에 계획일과 품번이 이미 있어 검색 버튼에서 조건을 확정하고 훅에서 페이징 전에 필터링하면 됩니다.
- JS 판정: 틀림 (불필요 파일) — usePlanBoard.ts:15 조건 없이 조회·29 클라이언트 페이징이므로 훅에서 필터하면 됨; 서버 PlanSearchReq(ProductionDto.java:27-31)는 품번·품명을 받지 않아 productionPlanApi.ts 타입 추가는 무의미
- 고친 정답: `ProductionPlanBoardPage.tsx`, `usePlanBoard.ts`

### fe-b-27

- 요청: 생산계획 상세 화면에 단위중량·폭·길이·관리중량이 보이지 않습니다. 불러온 값은 있는데 화면에 칸이 없습니다.
- 정답: `ProductionPlanViewPage.tsx`, `unitConvert.ts`
- Codex 판정: 동의 — 상세 상태에 네 값이 이미 있으며 공용 단위 유틸에서 폭·길이·평량·관리중량 라벨의 단위를 확인할 수 있습니다.
- JS 판정: 맞음 — ProductionPlanViewPage.tsx:52-58 값 적재·131-132 표 행, unitConvert.ts:10,28 UNITS·withUnit 라벨 키 확인 필요

### fe-b-28

- 요청: 생산계획 등록에서 품목을 고르면 선택한 규격의 폭·평량·길이가 지워져 버려 계획에 규격 정보가 남지 않습니다.
- 정답: `ProductionPlanEntryPage.tsx`, `ProductionItemSelectDialogForPlan.tsx`, `ItemSpecSelectDialog.tsx`
- Codex 판정: 빠진 파일 (넣어라 productionPlanApi.ts) — 선택값을 폼에 복원해도 저장 API가 규격 식별자와 치수를 보내지 않고 서버는 조회 시 품목 마스터 치수를 채우므로 저장 계약도 바꿔야 합니다.
- JS 판정: 틀림 (빠진 파일) — ProductionPlanEntryPage.tsx:69-72가 규격값을 비우고, 고쳐도 productionPlanApi.ts:116-133 mapToServer가 폭·길이·평량을 보내지 않아 계획에 남지 않음; ItemSpecSelectDialog는 ForPlan 다이얼로그(36-47행)가 이미 매핑해 읽을 필요 없음
- 고친 정답: `ProductionPlanEntryPage.tsx`, `ProductionItemSelectDialogForPlan.tsx`, `productionPlanApi.ts`

### fe-b-29

- 요청: 작업지시 목록에서 작업대기·진행중·완료 같은 작업상태로도 검색할 수 있게 해 주세요.
- 정답: `WorkOrderBoardPage.tsx`, `useWorkOrderBoard.ts`, `workOrderApi.ts`, `workOrderBoardHelpers.ts`
- Codex 판정: 동의 — 목록의 서버 페이징 조건에 상태를 추가하고 describeWorkStatus의 상태 코드와 한글 라벨을 선택지에 사용할 수 있습니다.
- JS 판정: 맞음 — useWorkOrderBoard.ts:56-64 서버 페이징 조건, workOrderApi.ts:13-20 검색 타입에 상태 없음, workOrderBoardHelpers.ts:18-32 상태 코드·라벨

### fe-b-30

- 요청: 작업지시를 등록할 때 보이는 생산계획 선택 목록을 최근 계획일 순으로 정렬하고, 이미 지난 날짜의 계획은 숨겨 주세요.
- 정답: `useWorkOrderEntryForm.ts`, `ProductionPlanPicker.tsx`, `productionPlanApi.ts`
- Codex 판정: 동의 — 생산계획 API의 planDate로 필터링·정렬한 뒤 번호를 매기면 선택 표가 받은 행 순서와 번호를 그대로 표시합니다.
- JS 판정: 틀림 (불필요 파일) — useWorkOrderEntryForm.ts:152-161 loadPlanRows에서 정렬·필터 후 no 부여하면 됨; ProductionPlanPicker.tsx:71-85는 받은 행을 그대로 렌더해 수정·확인 불필요
- 고친 정답: `useWorkOrderEntryForm.ts`, `productionPlanApi.ts`

### fe-b-31

- 요청: 일상점검현황에서 같은 날 같은 항목을 두 번 점검하면 마지막 점검 결과가 아니라 앞선 결과가 표시될 때가 있습니다.
- 정답: `DailyInspectionResultPage.tsx`, `facilityDailyCheckApi.ts`
- Codex 판정: 동의 — 일상점검 API가 checkTime을 이미 제공하며 현황의 최신 결과 선택과 월별 셀 집계 모두 같은 날의 시각을 비교해야 합니다.
- JS 판정: 맞음 — DailyInspectionResultPage.tsx:93 checkDate만 비교, facilityDailyCheckApi.ts:19 checkTime 제공

### fe-b-32

- 요청: 점검항목 정의서 목록에 점검주기(일·주·월) 열을 추가해 주세요.
- 정답: `DailyInspectionPage.tsx`, `facilityCheckItemApi.ts`, `dailyinspection.interface.ts`, `eqipment.ts`
- Codex 판정: 동의 — 점검항목 응답에 checkCycle이 있으며 화면 행 변환·타입·헤더·본문 셀에 이어야 합니다.
- JS 판정: 맞음 — facilityCheckItemApi.ts:33 checkCycle 응답, DailyInspectionPage.tsx:46-62 변환·346 렌더, eqipment.ts:20 DAILY_INSPECTION_COLUMNS, dailyinspection.interface 타입

### fe-b-33

- 요청: 정기점검 수정 화면의 점검자 선택 목록에는 퇴사 처리된 직원이 나오지 않게 해 주세요.
- 정답: `PeriodicInspectionEditPage.tsx`, `employeeApi.ts`
- Codex 판정: 불필요 파일 (빼라 PeriodicInspectionEditPage.tsx, employeeApi.ts) — 수정 화면은 이미 직원 목록을 기본 조건으로 호출하며 서버가 기본값으로 퇴사일이 있는 직원을 제외합니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — PeriodicInspectionEditPage.tsx:55 fetchEmployeeList() 기본 조건 호출, StaffService.java:45-46·StaffRepository.java:42가 includeRetired 기본 false로 퇴사자 제외 [JS 직접 동의한 표본]

### fe-b-34

- 요청: 정기점검 수정에서 설비 사진을 지우고 저장해도 설비 사진이 그대로 남아 있습니다.
- 정답: `PeriodicInspectionPage.tsx`, `facilityApi.ts`, `PeriodicInspectionEditPage.tsx`
- Codex 판정: 동의 — 수정 폼은 삭제를 null로 전달하고 목록 페이지가 별도 설비 저장을 호출하며 서버는 누락된 imgPaths도 덮어써 사진 잔존은 정적으로 재현되지 않습니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — PeriodicInspectionPage.tsx:108-114가 삭제(null) 시 saveFacilities를 호출하고 FacilityService.applyUpdate→Facility.java:139가 imgPaths를 null로 무조건 덮어써 사진이 지워짐

### fe-b-35

- 요청: 설비이력 목록은 기본적으로 최근 1년 안에 발생한 이력만 조회하는 것으로 정하겠습니다.
- 정답: `EquipmentHistoryPage.tsx`, `facilityHistoryApi.ts`
- Codex 판정: 동의 — 설비이력 API가 발생일 기준 dateFrom·dateTo를 지원하고 목록의 fetchData가 현재 빈 조건으로 호출합니다.
- JS 판정: 맞음 — EquipmentHistoryPage.tsx:50 fetchHistoryList() 조건 없음, facilityHistoryApi.ts:5-10 dateFrom·dateTo 지원

### fe-b-36

- 요청: 설비이력 등록과 수정에서 발생일자와 조치일자는 오늘 이후 날짜로 입력할 수 없게 해 주세요.
- 정답: `EquipmentHistoryRegisterPage.tsx`, `EquipmentHistoryEditPage.tsx`, `dateGuard.ts`, `dateToday.ts`
- Codex 판정: 불필요 파일 (빼라 dateGuard.ts) — 미래일 제한은 등록·수정 화면에서 todayYmd와 비교하면 되며, dateGuard의 기존 경고는 기준일 이전 입력에 쓰입니다.
- JS 판정: 틀림 (불필요 파일) — 미래일 검사는 Register/Edit 페이지에서 todayYmd(dateToday.ts:26)와 비교하면 됨; dateGuard.ts:17-31 ensureDateOrder는 날짜 간 순서 메시지라 필요 없음
- 고친 정답: `EquipmentHistoryRegisterPage.tsx`, `EquipmentHistoryEditPage.tsx`, `dateToday.ts`

### fe-b-37

- 요청: 설비 이력카드 하단에 조치비용의 총합계 행을 추가하고 인쇄물에도 나오게 해 주세요.
- 정답: `EquipmentHistoryCardPage.tsx`, `numberFormat.ts`
- Codex 판정: 동의 — 화면 표와 별도 인쇄 HTML이 한 페이지에 있고 둘 다 formatCurrency로 조치비용을 표시합니다.
- JS 판정: 틀림 (불필요 파일) — EquipmentHistoryCardPage.tsx:11,37,346이 이미 formatCurrency를 import·사용해 합계 행도 같은 호출로 표시; numberFormat.ts는 열 필요 없음
- 고친 정답: `EquipmentHistoryCardPage.tsx`

### fe-b-38

- 요청: 설비를 등록하거나 수정할 때 제품구분을 먼저 고르지 않으면 라인을 선택할 수 없게 해 주세요.
- 정답: `useFacilityCommonInfo.ts`, `EquipmentInfoRegisterPage.tsx`, `EquipmentInfoEditPage.tsx`
- Codex 판정: 동의 — 제품구분·라인구분 공용 훅의 미지정 응답과 등록 폼·임시 행·수정 폼의 라인 선택을 함께 확인해야 합니다.
- JS 판정: 맞음 — useFacilityCommonInfo.ts:63-68 linesForType 미지정 시 전체 라인 반환, Register/Edit 페이지 52-53·186·217행 라인 선택 사용처

### fe-b-39

- 요청: 이미 고장·수리 이력이 등록된 설비는 설비정보에서 삭제할 수 없게 해 주세요.
- 정답: `EquipmentInfoDetailPage.tsx`, `facilityHistoryApi.ts`
- Codex 판정: 동의 — 설비 상세가 삭제를 호출하고 이력 API에 facilitySq 조회가 있으며, 서버에서도 삭제를 강제 차단하려면 매니페스트 밖 FacilityService가 관련됩니다.
- JS 판정: 맞음 — EquipmentInfoDetailPage.tsx:48 유일한 삭제 호출, facilityHistoryApi.ts:6 facilitySq 조회 조건

### fe-b-40

- 요청: 예비품 목록을 현재 검색 조건 그대로 엑셀로 내려받을 수 있게 해 주세요.
- 정답: `SparePartsPage.tsx`, `excelDownload.ts`, `eqipment.ts`
- Codex 판정: 동의 — 현재 조건 전체에 맞는 filteredData를 내보내고 예비품 컬럼 정의와 표준 엑셀 파일명을 재사용할 수 있습니다.
- JS 판정: 맞음 — SparePartsPage.tsx:67-73 filteredData, excelDownload.ts:57 buildExcelFileName, eqipment.ts:187-199 SPARE_PARTS_COLUMNS 머리글

### fe-b-41

- 요청: 생산계획 목록과 작업지시 등록의 계획 선택 목록에 계획 상태와 등록일시 열을 추가해 주세요.
- 정답: `productionPlanApi.ts`, `plan.interface.ts`, `planBoardHelpers.ts`, `production.ts`, `ProductionPlanBoardPage.tsx`
- Codex 판정: 불필요 파일 (빼라 ProductionPlanBoardPage.tsx) — 계획 목록과 선택 표가 공용 컬럼의 키를 그대로 렌더링하므로 상태 매핑과 공용 컬럼을 추가하면 두 화면에 표시됩니다.
- JS 판정: 틀림 (불필요 파일) — productionPlanApi.ts:89-112 mapToClient에 planStatus 누락·planBoardHelpers.ts:12-34 정규화, production.ts:35 공용 컬럼을 Board(28-37행)와 Picker(79-85행)가 키로 그대로 렌더하므로 BoardPage 수정 불필요
- 고친 정답: `productionPlanApi.ts`, `plan.interface.ts`, `planBoardHelpers.ts`, `production.ts`

### fe-b-42

- 요청: 작업지시 상세 품목마다 비고를 입력하고 저장할 수 있게 해 주세요. 수정할 때도 기존 비고가 다시 보여야 합니다.
- 정답: `workOrder.interface.ts`, `WorkOrderDetailTable.tsx`, `production.ts`, `workOrderEntryHelpers.ts`, `workOrderBoardHelpers.ts`, `workOrderApi.ts`
- Codex 판정: 동의 — 상세 행의 입력·저장·재조회에 모두 비고 연결이 필요하고 매니페스트 밖 서버 상세 응답도 현재 비고를 반환하지 않습니다.
- JS 판정: 맞음 — WorkOrderDetailTable.tsx:4,20 컬럼·입력, workOrderEntryHelpers.ts:114-124 buildDetailReqs, workOrderBoardHelpers.ts:81-96 toEditSubItems, workOrderApi.ts:49-59,88-95 상세 타입

### fe-b-43

- 요청: 불량현황·비가동현황·설비가동현황의 라인 선택 목록을 공통정보가 아니라 설비정보에 실제 등록된 라인 기준으로 보여 주세요.
- 정답: `useDefectBoard.ts`, `useDowntimeStatusBoard.ts`, `useFacilityRunStatus.ts`, `facilityApi.ts`, `info.interface.ts`
- Codex 판정: 동의 — 세 훅이 각각 공통정보에서 라인을 읽으며 설비 목록 응답의 lineNm을 실제 등록 라인 선택지로 쓸 수 있습니다.
- JS 판정: 맞음 — useDefectBoard.ts:57, useDowntimeStatusBoard.ts:34, useFacilityRunStatus.ts:32가 공통정보 라인구분 사용; facilityApi.ts:33 설비 목록, info.interface lineNm

### fe-b-44

- 요청: 작업지시 상세 화면에서 실제 작업이 시작되고 끝난 시각도 함께 보여 주세요.
- 정답: `workOrderApi.ts`, `workOrderBoardHelpers.ts`, `workOrder.interface.ts`, `WorkOrderMasterForm.tsx`, `workOrderEntryHelpers.ts`
- Codex 판정: 동의 — API의 workStartTime·workEndTime을 보드 초기값과 폼 정규화에 보존하고 상세 마스터 폼에 표시해야 합니다.
- JS 판정: 맞음 — workOrderApi.ts:82-83 workStartTime/EndTime, workOrderBoardHelpers.ts:99 toEntryInitialData, workOrderEntryHelpers.ts:73-97 normalizeInitialForm가 필드를 명시 선택, WorkOrderMasterForm 상세 표시

### fe-b-45

- 요청: 생산계획을 골라 작업지시를 만들면 계획에 입력한 관리중량이 넘어오지 않아 매번 다시 입력해야 합니다.
- 정답: `useWorkOrderEntryForm.ts`, `productionPlanApi.ts`, `plan.interface.ts`, `workOrderEntryHelpers.ts`, `WorkOrderMasterForm.tsx`
- Codex 판정: 불필요 파일 (빼라 workOrderEntryHelpers.ts) — 계획 선택 훅이 manageWeight를 폼에 넣으면 기존 입력 칸과 상세 스냅샷, 저장 헬퍼가 그 값을 사용합니다.
- JS 판정: 맞음 — useWorkOrderEntryForm.ts:237-250 계획 선택 시 manageWeight 미설정, productionPlanApi.ts:104 manageWeight 매핑, workOrderEntryHelpers.ts:195-197 스냅샷 우선 중량 결정, WorkOrderMasterForm.tsx:236-241 입력칸 [JS 직접 동의한 표본]

### fe-b-46

- 요청: 설비와 예비품 사진은 한 장에 5메가바이트를 넘으면 올릴 수 없게 해 주세요.
- 정답: `ImageUploadBox.tsx`, `imageUploadApi.ts`, `EquipmentInfoRegisterPage.tsx`, `SparePartsRegisterPage.tsx`, `SparePartsEditPage.tsx`
- Codex 판정: 동의 — 공용 입력이 파일 선택을 맡고 이미지 API의 facility·spare-part 도메인에서 설비 수정까지 동일한 용량 제한을 적용할 수 있습니다.
- JS 판정: 틀림 (빠진 파일) — ImageUploadBox.tsx:126-131 파일 선택 검사는 공용이라 설비·예비품 사용처에서만 제한을 넘겨야 하는데 설비사진을 올리는 EquipmentInfoEditPage.tsx:260·PeriodicInspectionEditPage.tsx:126이 빠짐; imageUploadApi는 선택 단계 검사에 불필요
- 고친 정답: `ImageUploadBox.tsx`, `EquipmentInfoRegisterPage.tsx`, `EquipmentInfoEditPage.tsx`, `SparePartsRegisterPage.tsx`, `SparePartsEditPage.tsx`, `PeriodicInspectionEditPage.tsx`

### fe-b-47

- 요청: 설비이력 목록과 정기점검현황 목록에도 라인구분으로 검색하는 조건을 추가해 주세요.
- 정답: `EquipmentHistoryPage.tsx`, `PeriodicInspectionPage.tsx`, `facilityApi.ts`, `history.interface.ts`, `periodic.interface.ts`
- Codex 판정: 동의 — 이력 행에는 lineNm이 있고 정기점검 행은 facilitySq로 설비 목록의 라인명과 연결할 수 있습니다.
- JS 판정: 맞음 — history.interface.ts:9 lineNm 존재, periodic.interface.ts:46-50 행에 라인 없음→facilitySq로 facilityApi 설비 목록 연결, 두 페이지 filteredData에 조건 추가

### fe-b-48

- 요청: 폐기일자가 지난 설비는 설비이력 등록의 설비 선택, 이력카드 설비 검색, 일상점검현황에서 보이지 않게 해 주세요.
- 정답: `EquipmentHistoryRegisterPage.tsx`, `EquipmentHistoryCardPage.tsx`, `DailyInspectionResultPage.tsx`, `facilityApi.ts`, `info.interface.ts`
- Codex 판정: 동의 — 설비 응답의 disposeDate로 세 화면을 필터링하고 이력카드는 직접 입력 검색에도 같은 제외 조건을 적용해야 합니다.
- JS 판정: 맞음 — info.interface.ts:31 disposeDate, EquipmentHistoryRegisterPage.tsx:87·EquipmentHistoryCardPage.tsx:122·DailyInspectionResultPage.tsx:76이 fetchFacilityList 사용

### fe-b-49

- 요청: 설비 구입금액은 목록·상세·등록·수정 화면 모두 원화 기호 없이 천 단위 쉼표만 붙여 표시해 주세요.
- 정답: `EquipmentInfoDetailPage.tsx`, `EquipmentInfoEditPage.tsx`, `EquipmentInfoRegisterPage.tsx`, `EquipmentInfoPage.tsx`, `numberFormat.ts`
- Codex 판정: 불필요 파일 (빼라 EquipmentInfoDetailPage.tsx, EquipmentInfoEditPage.tsx, EquipmentInfoRegisterPage.tsx) — 상세·등록·수정은 이미 구입금액에 쉼표만 붙이며, 원화 기호는 목록이 호출하는 공용 formatCurrency에서 붙습니다.
- JS 판정: 틀림 (불필요 파일) — Detail(14-17)·Edit(19-22)·Register(21-24)의 자체 formatCurrency는 이미 쉼표만 표시; 원화 기호는 EquipmentInfoPage.tsx:31이 쓰는 numberFormat.ts:43-46 formatCurrency에서만 붙음
- 고친 정답: `EquipmentInfoPage.tsx`, `numberFormat.ts`

### fe-b-50

- 요청: 정기점검에서 올리는 사진은 설비 대표 사진을 바꾸지 말고 점검 건별 사진으로 따로 저장되게 해 주세요.
- 정답: `PeriodicInspectionPage.tsx`, `PeriodicInspectionEditPage.tsx`, `PeriodicInspectionDetailPage.tsx`, `facilityRegularCheckApi.ts`, `periodic.interface.ts`
- Codex 판정: 동의 — 현재 사진은 설비 마스터에서 오며 점검 건별 저장에는 매니페스트 밖 신규 등록 화면과 서버 저장·조회 계약도 필요합니다.
- JS 판정: 맞음 — PeriodicInspectionPage.tsx:101-115 수정 시 설비 사진 저장, Edit·Detail 페이지 imgPaths 사용, facilityRegularCheckApi 저장 요청과 periodic.interface.ts:8 사진 필드

### fe-c-01

- 요청: 생산사무실에서 화면을 오래 띄워 두고 일하는 경우가 많으니, 아무 조작이 없을 때 자동으로 접속이 끊기는 시간을 30분에서 60분으로 늘려 주세요.
- 정답: `useSessionTimeout.ts`
- Codex 판정: 빠진 파일 (넣어라 App.tsx) — 타임아웃 훅의 30분 상수와 App의 30분 자동 로그아웃 안내를 함께 맞춰야 한다.
- JS 판정: 틀림 (빠진 파일) — useSessionTimeout.ts:3 상수만 바꾸면 App.tsx:233 자동 로그아웃 안내 "30분간 활동이 없어…"가 틀린 값으로 남아 App도 고쳐야 함
- 고친 정답: `useSessionTimeout.ts`, `App.tsx`

### fe-c-02

- 요청: 로그인 화면 아래쪽의 상급자 승인 안내 문구를 "계정 발급은 정보보안 담당자에게 문의하세요"로 바꿔 주세요.
- 정답: `LoginPage.tsx`
- Codex 판정: 동의 — 로그인 카드 하단의 두 줄이 상급자 승인 안내를 직접 렌더링한다.
- JS 판정: 맞음 — LoginPage.tsx:189-190 하단 안내 두 줄이 직접 렌더링됨

### fe-c-03

- 요청: 계측기 이력카드를 출력할 때 세로 용지 대신 가로 용지로 인쇄되도록 바꿔 주세요.
- 정답: `calibrationCardPrint.ts`
- Codex 판정: 동의 — 인쇄용 문서의 @page 규칙이 용지 방향을 portrait로 지정한다.
- JS 판정: 맞음 — calibrationCardPrint.ts:49 @page { size: portrait } 지정

### fe-c-04

- 요청: 계측기 이력카드를 화면에서 보면 최신 이력이 위에 오는데, 출력하면 순서가 뒤섞여 나옵니다. 출력물도 화면과 같은 순서로 나오게 고쳐 주세요.
- 정답: `calibrationCardPrint.ts`
- Codex 판정: 동의 — 인쇄는 서버 행 순서를 그대로 쓰며 화면이 쓰는 정렬 함수는 인쇄 모듈에 이미 있다.
- JS 판정: 맞음 — calibrationCardPrint.ts:30 buildHistoryRows가 historyList를 정렬 없이 쓰고 같은 파일 113행 sortHistoryDescending은 화면(CalibrationCardView.tsx:118)만 사용

### fe-c-05

- 요청: 계측기 이력을 등록할 때 이력 구분에 교정·수리·점검 외에 폐기도 고를 수 있게 해 주세요.
- 정답: `measuring.ts`
- Codex 판정: 동의 — 공용 입력 폼은 HISTORY_TYPE_OPTIONS를 그대로 렌더링하고 서버는 이력구분 문자열을 저장한다.
- JS 판정: 맞음 — measuring.ts:40-44 HISTORY_TYPE_OPTIONS를 등록 폼이 그대로 렌더링

### fe-c-06

- 요청: 왼쪽 메뉴 아래 사용자 정보 칸에 로그인 아이디 대신 사번이 보이도록 바꿔 주세요.
- 정답: `Sidebar.tsx`
- Codex 판정: 동의 — 사이드바는 현재 userId를 표시하고 같은 사용자 객체에 로그인에서 채운 staffNo가 있다.
- JS 판정: 맞음 — Sidebar.tsx:213 userId 표시, UserContext의 staffNo는 LoginPage.tsx:76에서 채워짐

### fe-c-07

- 요청: 매입 추이 아래 월별 표에서 한 번에 볼 개월 수를 고를 때 60개월도 선택할 수 있게 해 주세요.
- 정답: `PurchaseTrendTable.tsx`
- Codex 판정: 동의 — 월별 표가 페이지 크기 선택지를 직접 넘기며 훅은 선택값으로 월별 배열을 나눈다.
- JS 판정: 맞음 — PurchaseTrendTable.tsx:72 sizeOptions=[6,12,24,36], usePurchaseTrend는 임의 크기 처리

### fe-c-08

- 요청: 모든 엑셀 다운로드 파일 이름에서 맨 뒤 메뉴명 바로 앞에 우리 회사 약칭이 들어가도록 파일명 규칙을 통일해 주세요.
- 정답: `excelDownload.ts`
- Codex 판정: 동의 — 프런트의 엑셀 생성 및 서버 응답 다운로드 경로가 공통 파일명 빌더를 사용하며 메뉴명을 마지막 구간에 둔다.
- JS 판정: 맞음 — excelDownload.ts:57-67 buildExcelFileName이 메뉴명을 마지막 구간으로 조립하며 모든 다운로드가 이 빌더 사용

### fe-c-09

- 요청: 화면 맨 위 머리줄의 메뉴 경로 옆에 오늘 날짜를 함께 표시해 주세요.
- 정답: `MainLayout.tsx`
- Codex 판정: 동의 — 상단 메뉴 경로와 날짜를 붙일 위치가 MainLayout의 헤더에 있다.
- JS 판정: 맞음 — MainLayout.tsx:80-96 헤더의 breadcrumb 영역

### fe-c-10

- 요청: 자금관리에서 매출 합계로부터 공급가액을 거꾸로 계산할 때 원 단위 올림 대신 반올림을 적용해 주세요.
- 정답: `receivablesCalc.ts`
- Codex 판정: 동의 — applyReceivableTotals가 매출 누계를 1.1로 나눈 뒤 Math.ceil을 적용해 공급가액을 구한다.
- JS 판정: 맞음 — receivablesCalc.ts:21 Math.ceil(runningSales / 1.1)

### fe-c-11

- 요청: 매출현황에서 지금 검색한 기간과 거래처 조건의 품목별 매출 내역 전체를 엑셀로 내려받을 수 있게 해 주세요.
- 정답: `SalesLedgerListPage.tsx`, `useSalesLedgerList.ts`, `salesStatusApi.ts`, `excelDownload.ts`, `sales.interface.ts`
- Codex 판정: 동의 — 확정 검색조건을 구성하는 훅과 전체 품목 행 API를 연결하면 현재 페이지와 무관하게 다운로드할 수 있다.
- JS 판정: 맞음 — salesStatusApi.ts:26 fetchSalesRecordsFlat + useSalesLedgerList.ts composeBaseParams + excelDownload 빌더 + sales.interface 행 필드로 구현, 페이지에 버튼 추가

### fe-c-12

- 요청: 자금관리 목록에서 수금일자뿐 아니라 거래처명으로도 찾을 수 있게 하고, 상세를 보고 돌아와도 입력한 거래처 조건이 남아 있게 해 주세요.
- 정답: `ReceivablesListPage.tsx`, `useReceivablesList.ts`, `collectionApi.ts`, `useSessionState.ts`, `InputWithLabel.tsx`
- Codex 판정: 불필요 파일 (빼라 collectionApi.ts) — 날짜 범위의 전체 응답에 거래처명이 있어 목록 훅에서 페이지 분할 전에 거를 수 있다. 서버 검색 계약은 날짜 조건만 처리한다.
- JS 판정: 틀림 (불필요 파일) — 서버 CollectionService.getList(49행)가 날짜만 써서 거래처 조건을 무시하므로 collectionApi.ts 검색 타입 변경은 효과 없음, useReceivablesList에서 거래처명으로 걸러야 함 [JS 직접 동의한 표본]
- 고친 정답: `ReceivablesListPage.tsx`, `useReceivablesList.ts`, `useSessionState.ts`, `InputWithLabel.tsx`

### fe-c-13

- 요청: 계측기 검교정 이력 목록을 조치 기간으로도 조회할 수 있게 하고, 처음 들어오면 최근 1년이 기본으로 잡히게 해 주세요.
- 정답: `useCalibrationLogWorkspace.ts`, `InstrumentCalibrationLogPage.tsx`, `instrumentApi.ts`, `DateRangePickerWithLabel.tsx`, `dateToday.ts`
- Codex 판정: 동의 — 조회 API는 조치일 기간을 이미 지원한다. 기본값과 요청 연결은 훅이 맡으며 실제 필터 UI를 소유한 CalibrationLogFilterBar는 manifest 밖이다.
- JS 판정: 맞음 — useCalibrationLogWorkspace.ts:57-61 조회 파라미터에 기간 없음, instrumentApi.ts:53 HistorySearchParams.dateFrom/dateTo를 서버가 occurDate로 필터, dateToday.daysAgoYmd 사용

### fe-c-14

- 요청: 계측기 검교정 이력을 등록할 때 실제 조치한 담당자 이름을 입력하고, 상세 화면과 목록에서도 볼 수 있게 해 주세요.
- 정답: `calibrationForm.helpers.ts`, `useCalibrationEntryForm.ts`, `history.interface.ts`, `instrumentApi.ts`, `InstrumentCalibrationLogViewPage.tsx`, `measuring.ts`
- Codex 판정: 불필요 파일 (빼라 useCalibrationEntryForm.ts) — 등록 훅의 공용 변경 처리기는 필드 타입 확장을 그대로 받는다. 담당자 입력칸을 실제 렌더링하는 CalibrationDetailForm은 manifest 밖이다.
- JS 판정: 맞음 — calibrationForm.helpers.ts 폼 상태·assembleDraftRow·toSaveDataList에 workerNm 없음, history.interface HistoryFormRecord에 미포함, ViewPage·measuring.ts 목록 컬럼에 담당자 없음, 등록 훅 handleFormFieldChange 경로 확인

### fe-c-15

- 요청: 계측기에 교정 이력을 저장하면 그 계측기의 최근 교정일과 다음 교정 예정일도 자동으로 갱신되도록 해 주세요. 수리나 점검 이력은 해당되지 않습니다.
- 정답: `useCalibrationEntryForm.ts`, `instrumentApi.ts`, `instrumentFormModel.utils.ts`, `measuring.ts`, `calibrationForm.helpers.ts`
- Codex 판정: 불필요 파일 (빼라 useCalibrationEntryForm.ts, instrumentApi.ts, instrumentFormModel.utils.ts, measuring.ts) — 서버가 이미 교정 이력만 골라 더 최신인 조치일과 차기 교정일을 같은 트랜잭션에서 갱신한다. 저장 변환 함수에서 서버가 읽는 이력구분과 조치일자를 확인할 수 있다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 서버 InstrumentHistoryService.saveHistories(172-181행)가 "교정" 이력만 모아 syncCalibToMaster로 최근 교정일·차기 교정일을 이미 갱신함

### fe-c-16

- 요청: 사용자 활동이력 화면에서 특정 메뉴에서 일어난 활동만 골라 볼 수 있게 메뉴 선택 조건을 추가해 주세요.
- 정답: `UserActivityAuditPage.tsx`, `useActivityLogFeed.ts`, `activityLogApi.ts`, `menu-structure.ts`, `SelectWithLabel.tsx`
- Codex 판정: 동의 — 메뉴 구조와 기존 셀렉트를 재사용하고 menuCode를 목록·자동 갱신·엑셀 요청에 전달할 수 있다.
- JS 판정: 맞음 — activityLogApi.ts:9 menuCode 검색 필드와 서버 SearchReq.menuCode 존재, useActivityLogFeed 필터·엑셀 요청에 미전달, 페이지 필터에 선택칸 없음

### fe-c-17

- 요청: 환경설정 화면에서 관리자가 자동 로그아웃까지의 비활동 시간을 직접 정할 수 있게 해 주세요.
- 정답: `SystemConfigPage.tsx`, `SystemConfigContext.tsx`, `useSessionTimeout.ts`, `App.tsx`, `systemConfigApi.ts`
- Codex 판정: 동의 — 설정 화면에서 타이머까지 값을 전달하는 파일은 맞다. 실제 저장에는 알 수 없는 키를 무시하는 manifest 밖 SystemConfigService의 허용 목록 변경도 필요하다.
- JS 판정: 맞음 — useSessionTimeout.ts:3 고정 상수, App.tsx:237 호출부, SystemConfigContext 기본값·SystemConfigPage CATALOG에 키 추가, systemConfigApi.ts:13 화이트리스트 무시 동작 확인

### fe-c-18

- 요청: 왼쪽 메뉴의 로그아웃 버튼을 누르면 바로 나가지 말고 한 번 더 확인을 받은 뒤 나가도록 해 주세요.
- 정답: `Sidebar.tsx`, `MainLayout.tsx`, `App.tsx`, `confirm.tsx`, `activityLogApi.ts`
- Codex 판정: 불필요 파일 (빼라 activityLogApi.ts) — 사이드바에서 시작하는 수동 로그아웃 콜백에 확인을 넣으면 된다. 감사 기록과 토큰 정리의 순서는 App이 제어한다.
- JS 판정: 틀림 (불필요 파일) — 확인은 Sidebar.tsx:217 onLogout 또는 App.tsx:297 handleLogout 앞에 넣으면 되고 activityLogApi.logout 호출 순서는 바뀌지 않아 읽을 필요 없음
- 고친 정답: `Sidebar.tsx`, `MainLayout.tsx`, `App.tsx`, `confirm.tsx`

### fe-c-19

- 요청: 매출현황, 매입현황, 자금관리 화면의 금액 앞에 붙는 원화 기호를 없애고 금액 뒤에 "원"을 붙이는 표기로 통일해 주세요.
- 정답: `salesLedgerHelpers.ts`, `purchaseLedgerHelpers.ts`, `receivablesFormat.ts`, `numberFormat.ts`, `SalesTrendTable.tsx`, `PurchaseTrendTable.tsx`
- Codex 판정: 둘 다 (빼라 numberFormat.ts / 넣어라 SalesTrendChart.tsx, PurchaseTrendChart.tsx) — 매출·매입 추이 차트의 합계와 툴팁에도 원화 기호가 하드코딩돼 있다. 전역 포매터의 기존 표기를 바꾸면 계측기 등 요청 밖 화면에도 적용된다.
- JS 판정: 틀림 (빠진 파일) — SalesTrendChart.tsx:32,55·PurchaseTrendChart.tsx:49,71에도 "₩" 하드코딩이 있어 빠짐, 반면 numberFormat.formatCurrency는 관리 화면에서 쓰이지 않아 바꾸면 계측기 등 요청 밖 화면만 바뀜
- 고친 정답: `salesLedgerHelpers.ts`, `purchaseLedgerHelpers.ts`, `receivablesFormat.ts`, `SalesTrendTable.tsx`, `PurchaseTrendTable.tsx`, `SalesTrendChart.tsx`, `PurchaseTrendChart.tsx`

### fe-c-20

- 요청: 매출현황의 상세내역 팝업 안에서 바로 그 건의 거래명세서를 발행할 수 있는 버튼을 넣어 주세요.
- 정답: `SalesDetailDialog.tsx`, `SalesLedgerListPage.tsx`, `salesLedgerHelpers.ts`, `useSalesDetailPopup.ts`, `useSalesLedgerList.ts`
- Codex 판정: 불필요 파일 (빼라 useSalesLedgerList.ts) — 팝업이 그룹과 품목을 이미 제공하므로 목록 페이지에서 권한을 확인하고 그 데이터로 발행 화면에 진입할 수 있다.
- JS 판정: 맞음 — SalesDetailDialog.tsx:7-11 onClose만 있음, SalesLedgerListPage 인쇄 단계가 ledger.pickedGroup/pickedItems(useSalesLedgerList)에 묶여 있고 팝업 데이터는 useSalesDetailPopup이 보유, composeTradeStatementDraft 재사용

### fe-c-21

- 요청: 계측기 화면의 검교정이력 탭에서 물음표 도움말을 누르면 계측기 등록 설명이 나옵니다. 검교정이력 설명이 나오도록 고쳐 주세요.
- 정답: `InstrumentCalibrationLogPage.tsx`, `PageHeader.tsx`, `HelpButton.tsx`, `help-content.part2.ts`
- Codex 판정: 동의 — 탭 머리글의 helpKey가 비어 상위 화면 키를 물려받는다. 검교정이력 도움말은 이미 등록돼 있다.
- JS 판정: 맞음 — InstrumentCalibrationLogPage.tsx PageHeader에 helpKey 없음, HelpButton은 pageKey 없으면 문맥 키 사용, help-content.part2.ts:203 instrument-history-management 항목 존재

### fe-c-22

- 요청: 자금관리 등록에서 거래처를 고르면 결제조건이 항상 비어 저장됩니다. 거래처에 등록된 결제조건이 따라오도록 고쳐 주세요.
- 정답: `ClientSelectDialog.tsx`, `clientApi.ts`, `useReceivableForm.ts`
- Codex 판정: 동의 — 선택창 행 매핑과 응답 타입이 결제조건을 빠뜨리며 폼은 이미 값을 받는다. manifest 밖 거래처 서버 모델에도 결제조건 필드가 없어 원천 데이터 계약이 필요하다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 거래처에는 결제조건이 없음: Customer 엔티티(31-95행)·스키마 거래처 테이블·ClientRes 모두 결제조건 필드가 없어 "거래처에 등록된 결제조건"이 존재하지 않음

### fe-c-23

- 요청: 자금관리 등록에서 출하실적 선택 창을 끌어서 옮긴 뒤 닫았다가 다시 열면 화면 가운데가 아니라 옮겨 둔 자리에서 열립니다.
- 정답: `ReceivablesFormPage.tsx`, `useDraggableModal.ts`
- Codex 판정: 동의 — 폼이 드래그 위치를 들고 있으므로 팝업을 다시 열 때 기존 reset을 호출하면 된다.
- JS 판정: 맞음 — ReceivablesFormPage.tsx:37 useDraggableModal의 reset을 꺼내지 않고 151행 openShipPicker만 호출, useDraggableModal.ts reset 제공

### fe-c-24

- 요청: 매입현황 목록에서 같은 제목 칸을 다시 눌러도 오름차순·내림차순이 바뀌지 않습니다.
- 정답: `usePurchaseLedger.ts`, `ListTable.tsx`
- Codex 판정: 동의 — ListTable은 클릭당 콜백 하나를 호출하며 매입 훅은 정렬 필드 갱신 함수 안에서 방향 상태도 갱신한다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — main.tsx에 StrictMode가 없고 React 18.3에서 usePurchaseLedger.ts toggleOrder의 setOrderField 갱신 함수는 한 번만 실행돼 같은 칸 재클릭 시 방향이 정상 토글됨

### fe-c-25

- 요청: 계측기 신규 등록에서는 관리번호나 기기명을 비워도 목록에 추가되고 저장까지 됩니다. 수정 화면처럼 필수로 막아 주세요.
- 정답: `useInstrumentEntryForm.ts`, `InstrumentRegistryUpdatePage.tsx`
- Codex 판정: 동의 — 신규 훅의 행 추가 경로에 두 필수값 검사가 없으며 수정 화면에 기준이 되는 경고 규칙이 있다.
- JS 판정: 맞음 — useInstrumentEntryForm.ts:94 handleAddRow에 필수 검사 없음, InstrumentRegistryUpdatePage.tsx:101-102 경고 규칙

### fe-c-26

- 요청: 계측기 이력카드에서 기기번호 일부만 입력하고 검색을 누르면 아무 반응이 없습니다. 일치하는 계측기가 하나면 바로 보여 주고, 없으면 안내해 주세요.
- 정답: `useInstrumentCardSearch.ts`, `instrumentApi.ts`
- Codex 판정: 동의 — 훅이 부분일치 응답에서 기기번호 완전 일치만 취한다. 훅과 API 모두 코드에 이력카드 검색이라는 직접 단서가 있다.
- JS 판정: 맞음 — useInstrumentCardSearch.ts loadCard가 result.find(instrumentNo === no) 완전일치만 취하고 실패 안내 없음, 카드 API keyword 동작 확인

### fe-c-27

- 요청: 매입현황에서 한 줄을 선택한 뒤 다른 페이지로 넘기거나 정렬을 바꿔도 이전 선택이 남아, 보이지 않는 건으로 거래명세서가 발행됩니다.
- 정답: `usePurchaseLedger.ts`, `PurchaseLedgerListPage.tsx`
- Codex 판정: 동의 — 훅은 검색 때만 선택을 비우며 페이지와 정렬 변경 후에도 발행 화면이 기존 선택을 사용한다.
- JS 판정: 맞음 — usePurchaseLedger.ts setPageIndex·toggleOrder가 activeGroup을 비우지 않음, PurchaseLedgerListPage.tsx:78-82 activeGroup으로 발행

### fe-c-28

- 요청: 계측기 이력카드와 검교정 이력 목록이 실제 조치한 날짜가 아니라 입력한 날짜 순서로 정렬됩니다. 조치일자 최신순으로 보이게 고쳐 주세요.
- 정답: `calibrationCardPrint.ts`, `CalibrationCardView.tsx`, `useCalibrationLogWorkspace.ts`
- Codex 판정: 동의 — 카드 화면은 인쇄 모듈에서 정렬 함수를 가져오며 이력 목록은 별도로 정렬한다. 두 비교식 모두 등록일을 먼저 사용한다.
- JS 판정: 맞음 — calibrationCardPrint.ts:116-117·useCalibrationLogWorkspace.ts:63-66 모두 regDt 우선 비교, CalibrationCardView.tsx:118이 같은 함수 사용

### fe-c-29

- 요청: 환경설정에서 계측기관리 모듈을 끄고 저장해도, 지금 열려 있는 계측기 화면은 그대로 계속 쓸 수 있습니다. 꺼진 모듈 화면은 바로 닫히게 해 주세요.
- 정답: `App.tsx`, `SystemConfigContext.tsx`, `Sidebar.tsx`
- Codex 판정: 동의 — 설정 갱신은 사이드바 메뉴에 반영되지만 App의 계측기 화면 진입점은 모듈 상태를 검사하지 않는다.
- JS 판정: 맞음 — App.tsx:496 instrument-management 렌더에 모듈 확인 없음, SystemConfigContext.isModuleEnabled, Sidebar.tsx:16-19 그룹-플래그 대응

### fe-c-30

- 요청: 매출현황에서 거래처를 고른 상태로 기간을 바꿔 검색하면, 그 기간에 거래가 없는 거래처가 선택된 채로 남아 결과가 비어 나옵니다.
- 정답: `useSalesLedgerList.ts`, `SalesSearchBar.tsx`
- Codex 판정: 동의 — 검색 훅은 새 기간의 옵션을 받아도 입력값과 확정 거래처 조건을 정리하지 않는다. 검색창은 입력값을 그대로 받는다.
- JS 판정: 맞음 — useSalesLedgerList.ts 옵션 재조회 effect가 draftCustomer/activeFilter.customerCode를 정리하지 않음, SalesSearchBar가 값 그대로 표시

### fe-c-31

- 요청: 매출처와 매입처를 겸하는 거래처가 자금관리 등록의 거래처 선택 창에 나오지 않습니다.
- 정답: `ClientSelectDialog.tsx`, `ReceivablesFormPage.tsx`, `clientApi.ts`
- Codex 판정: 동의 — 자금관리 폼은 고객사만 요청하고 선택창은 유형을 완전 일치로 거른다. 거래처 API는 단일 문자열을 반환하며 겸업 전용 값은 정의돼 있지 않다.
- JS 판정: 틀림 (요청 모호) — 거래처구분은 단일값(options.ts:4-8 고객사/공급사/기타)이고 서버도 partnerKind 완전일치라 "겸업 거래처"가 어떤 값으로 저장되는지 코드로 정할 수 없음

### fe-c-32

- 요청: 계측기 이력카드 화면에도 다른 화면처럼 물음표 도움말 버튼을 달고, 이력 표를 보는 방법까지 안내해 주세요.
- 정답: `InstrumentCalibrationCardPage.tsx`, `HelpButton.tsx`, `help-content.part2.ts`, `CalibrationCardView.tsx`
- Codex 판정: 동의 — 카드 제목에 기존 도움말 버튼을 연결하고 도움말 항목에 카드 표의 기존 앵커를 사용하는 단계를 추가할 수 있다.
- JS 판정: 맞음 — InstrumentCalibrationCardPage.tsx 제목 h1에 도움말 버튼 없음, help-content.part2.ts:214 항목에 표 단계 없음, CalibrationCardView.tsx:128 data-help="instrument-history-card-table" 앵커

### fe-c-33

- 요청: 자금관리 목록에 거래처별 남은 미수 잔액도 한 열로 보여 주세요.
- 정답: `management.ts`, `receivablesColumns.tsx`, `collection.interface.ts`, `receivablesFormat.ts`
- Codex 판정: 동의 — 목록 행의 balance를 기존 금액 포매터로 표시할 수 있다. 이 값의 집계 단위는 개별 수금 건이다.
- JS 판정: 맞음 — management.ts:4-12 COLLECTION_LIST_COLUMNS에 잔액 없음, collection.interface balance 필드, receivablesColumns 원화 렌더 분기 추가

### fe-c-34

- 요청: 계측기 이력카드에서 기기번호가 없는 계측기도 찾을 수 있도록 관리번호로도 검색되게 해 주세요.
- 정답: `useInstrumentCardSearch.ts`, `InstrumentNoSearchBar.tsx`, `instrumentApi.ts`, `instrumentManager.interface.ts`
- Codex 판정: 동의 — 검색 훅의 후보와 선택 판정에 관리번호를 포함하고 입력 안내를 고쳐야 한다. 카드 API는 별도 manageNo 인자 대신 keyword에서 관리번호를 매칭한다.
- JS 판정: 맞음 — useInstrumentCardSearch.ts 후보 풀과 find가 instrumentNo만 사용, InstrumentNoSearchBar 라벨 "계측기번호", 카드 응답·계측기 타입의 manageNo 확인

### fe-c-35

- 요청: 로그인 화면에 아이디 저장 선택을 두어, 체크해 두면 다음 접속 때 아이디가 미리 채워져 있게 해 주세요.
- 정답: `LoginPage.tsx`, `usePersistedState.ts`
- Codex 판정: 동의 — 로그인 페이지가 아이디 입력을 소유하며 usePersistedState로 저장 선택과 아이디를 브라우저에 보존할 수 있다.
- JS 판정: 맞음 — LoginPage.tsx 아이디 상태 초기값과 체크 영역 추가, usePersistedState로 로컬 저장

### fe-c-36

- 요청: 품목을 찾는 검색 창에서 품번·품명뿐 아니라 규격으로도 검색할 수 있게 해 주세요.
- 정답: `useItemSearch.ts`, `ItemSearchModal.tsx`, `MaterialSearchModal.tsx`, `item.interface.ts`
- Codex 판정: 동의 — 품목 검색과 소재 품목 검색은 같은 훅을 쓰며 두 선택지에 규격이 없다. 응답 타입에는 spec이 이미 있다.
- JS 판정: 맞음 — useItemSearch.ts:5,79-82 검색 필드가 itemCode/itemName뿐, 두 모달 SelectItem에 규격 없음, item.interface.ts:12 spec

### fe-c-37

- 요청: 매출현황에 처음 들어가면 전체 기간이 아니라 이번 달 1일부터 오늘까지가 기본 조회되도록 바꿔 주세요.
- 정답: `useSalesLedgerList.ts`, `dateToday.ts`
- Codex 판정: 동의 — 검색 입력값과 최초 조회에 적용되는 날짜가 모두 빈 값이다. 날짜 유틸로 월초와 오늘을 구성해 함께 초기화할 수 있다.
- JS 판정: 맞음 — useSalesLedgerList.ts:26-31 draft와 EMPTY_FILTER 날짜가 빈 값, dateToday 유틸로 월초·오늘 계산

### fe-c-38

- 요청: 계측기 정보나 검교정 이력을 삭제할 때 뜨는 확인창이 다른 화면과 모양이 다릅니다. 시스템 공통 확인창으로 맞춰 주세요.
- 정답: `useInstrumentRegistry.ts`, `useCalibrationLogWorkspace.ts`, `confirm.tsx`
- Codex 판정: 동의 — 두 삭제 훅은 브라우저 confirm을 쓰며 시스템의 비동기 showConfirm으로 같은 확인 흐름을 적용할 수 있다.
- JS 판정: 맞음 — useInstrumentRegistry.ts:143·useCalibrationLogWorkspace.ts:148 window confirm 사용, confirm.tsx showConfirm

### fe-c-39

- 요청: 검교정 이력 상세 화면의 조치금액과 구입금액에 다른 화면처럼 원화 기호를 붙여 보여 주세요.
- 정답: `InstrumentCalibrationLogViewPage.tsx`, `numberFormat.ts`, `calibrationForm.helpers.ts`
- Codex 판정: 동의 — 상세의 구입금액과 조치금액 두 칸이 기존 천 단위 헬퍼를 쓰므로 입력값 처리 방식을 확인하고 공통 원화 포매터를 적용할 수 있다.
- JS 판정: 맞음 — InstrumentCalibrationLogViewPage.tsx:112,132 withThousandSeparators(helpers) 사용, numberFormat.formatCurrency로 대체

### fe-c-40

- 요청: 사용자 활동이력을 엑셀로 내려받을 때 파일 이름에 조회한 기간이 들어가도록 해 주세요.
- 정답: `activityLogExcel.ts`, `useActivityLogFeed.ts`, `excelDownload.ts`
- Codex 판정: 동의 — 다운로드 훅이 실제 엑셀 조회에 사용한 기간을 파일 생성 함수에 넘기고 빌더의 조건 인자로 넣으면 된다.
- JS 판정: 맞음 — activityLogExcel.ts:36 buildExcelFileName에 조건 없음, useActivityLogFeed.ts:113 호출에 기간 미전달

### fe-c-41

- 요청: 사용자 활동이력 화면의 자동 새로고침이 너무 잦으니 30초 간격으로 바꾸고 화면 표시도 맞춰 주세요.
- 정답: `useActivityLogFeed.ts`, `UserActivityAuditPage.tsx`
- Codex 판정: 동의 — 자동 갱신의 5초 상수와 체크박스의 5초 문구가 각각 훅과 페이지에 있다.
- JS 판정: 맞음 — useActivityLogFeed.ts:8 AUTO_REFRESH_MS=5000, UserActivityAuditPage.tsx:72 "(5초)" 문구

### fe-c-42

- 요청: 환경설정 저장 결과가 브라우저 경고창으로 떠서 흐름이 끊깁니다. 다른 화면처럼 화면 구석의 알림으로 보여 주세요.
- 정답: `SystemConfigPage.tsx`, `toast.ts`
- Codex 판정: 동의 — 환경설정 저장의 성공·실패 alert를 공용 토스트 함수로 바꿀 수 있다.
- JS 판정: 맞음 — SystemConfigPage.tsx:145,147 alert 사용, utils/toast.ts 공통 알림

### fe-c-43

- 요청: 화면 위쪽 자동 로그아웃 남은 시간이 5분 이하로 줄어들면 빨간색으로 강조해 주세요.
- 정답: `MainLayout.tsx`, `useSessionTimeout.ts`, `App.tsx`
- Codex 판정: 동의 — 헤더에는 내림 처리된 표시 문자열만 전달된다. 정확한 5분 경계를 적용하려면 App을 거쳐 훅의 remainingMs 전달 경로를 따라가야 한다.
- JS 판정: 맞음 — MainLayout은 sessionTimer 문자열만 받고 App.tsx:237이 displayTime만 전달, useSessionTimeout이 remainingMs 반환

### fe-c-44

- 요청: 자금관리 목록은 처음 들어올 때 기간이 비어 전체가 조회됩니다. 기본으로 이번 달이 잡히게 하고, 다른 화면에 다녀와도 그 조건이 유지되게 해 주세요.
- 정답: `useReceivablesList.ts`, `useSessionState.ts`, `dateToday.ts`
- Codex 판정: 동의 — 목록 훅에서 월 기본값을 넘기고 세션 저장값 우선 동작을 확인해야 한다. 기존에 저장된 빈 문자열도 저장값으로 읽힌다.
- JS 판정: 맞음 — useReceivablesList.ts:12-13 useSessionState 기본값 "", useSessionState 저장값 우선 동작 확인, dateToday로 월초 계산

### fe-c-45

- 요청: 자금관리에서 각 출하 건에 입력하는 수금액이 그때까지의 매출 누계를 넘으면 저장되지 않게 막아 주세요.
- 정답: `useReceivableForm.ts`, `receivablesCalc.ts`, `useCrudForm.ts`
- Codex 판정: 동의 — 출하 행의 매출 누계를 계산하는 유틸과 검증 실패 시 저장을 중단하는 useCrudForm을 연결할 수 있다.
- JS 판정: 맞음 — useReceivableForm.ts submit validate가 거래처만 검사, receivablesCalc가 행별 salesAccum/collectionAccum 계산, useCrudForm.ts:43-45 검증 실패 경고 흐름

### fe-c-46

- 요청: 자금관리 등록이나 수정 중에 목록 버튼을 누르면 입력한 내용이 사라질 수 있다고 한 번 확인한 뒤 돌아가게 해 주세요.
- 정답: `ReceivablesFormPage.tsx`, `useReceivableForm.ts`, `confirm.tsx`
- Codex 판정: 불필요 파일 (빼라 useReceivableForm.ts) — 등록·수정의 목록 버튼이 onBack을 직접 호출하므로 해당 버튼에 공통 확인을 연결하면 된다.
- JS 판정: 틀림 (불필요 파일) — ReceivablesFormPage.tsx:60,65 목록 버튼이 onBack을 직접 호출하므로 여기서 showConfirm만 걸면 되고 요청은 변경 여부 판단을 요구하지 않아 useReceivableForm은 불필요
- 고친 정답: `ReceivablesFormPage.tsx`, `confirm.tsx`

### fe-c-47

- 요청: 매출현황과 매입현황에서 거래명세서를 발행할 때 부가세는 원 단위 올림이 아니라 절사로 계산해 주세요.
- 정답: `salesLedgerHelpers.ts`, `purchaseLedgerHelpers.ts`, `numberFormat.ts`
- Codex 판정: 불필요 파일 (빼라 numberFormat.ts) — 두 초안의 세액 계산과 manifest 밖 TradeStatementView의 수정 시 기본 계산 모드에 절사를 적용해야 한다. 거래명세서 전용 절사 함수가 이미 있다.
- JS 판정: 틀림 (불필요 파일) — salesLedgerHelpers.ts:32·purchaseLedgerHelpers.ts:44의 ceilMoney(supply*0.1)를 절사로 바꾸면 되며 numberFormat.ts:7 주석대로 거래명세서 세액 정책은 이 파일 범위 밖이라 수정·참조 불필요
- 고친 정답: `salesLedgerHelpers.ts`, `purchaseLedgerHelpers.ts`

### fe-c-48

- 요청: 검교정 성적서 첨부는 보안상 허용된 문서·이미지 형식만 올라가도록 막아 주세요. 등록과 수정 모두 같은 기준이어야 합니다.
- 정답: `useCalibrationEntryForm.ts`, `InstrumentCalibrationLogUpdatePage.tsx`, `fileUpload.ts`
- Codex 판정: 동의 — 등록·수정은 각각 파일을 읽기 전에 공통 확장자 검증을 적용할 수 있다. 업로드 형식의 보안 보장에는 manifest 밖 이력 저장 API의 검증도 필요하다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 등록·수정 화면이 공용으로 쓰는 CalibrationDetailForm.tsx:47이 이미 validateUploadFile(picked, ALLOWED_EXTENSIONS.DOCUMENT)로 확장자를 검사한 뒤에만 업로드 콜백을 호출함

### fe-c-49

- 요청: 환경설정에서 외부 연동을 고른 경우에는 연결 주소를 입력하지 않으면 저장할 수 없게 해 주세요.
- 정답: `SystemConfigPage.tsx`, `Sidebar.tsx`
- Codex 판정: 동의 — 저장 핸들러에서 외부 연동 모드의 공백 주소를 검사할 수 있으며 사이드바에서 미설정 주소의 기존 처리 방식을 확인할 수 있다.
- JS 판정: 틀림 (불필요 파일) — SystemConfigPage.tsx:137 handleSave에서 module.erp=EXTERNAL이고 erp.external.url이 비면 막으면 되며 Sidebar.tsx:165-170 메뉴 경고는 결과에 영향 없음
- 고친 정답: `SystemConfigPage.tsx`

### fe-c-50

- 요청: 목록에 없는 값을 그 자리에서 공통 코드로 새로 등록하는 기능은 관리자만 쓸 수 있게 제한해 주세요.
- 정답: `CommonCodeCombobox.tsx`, `UserContext.tsx`
- Codex 판정: 동의 — 콤보박스의 신규 등록 분기에 isAdmin을 적용할 수 있다. 실제 권한 제한에는 현재 로그인만 요구하는 manifest 밖 등록 엔드포인트의 관리자 검사도 필요하다.
- JS 판정: 맞음 — CommonCodeCombobox.tsx:58,105-110 신규 등록 분기에 권한 조건 없음, UserContext.tsx:33 isAdmin 제공

### fe-d-01

- 요청: 예비품 정보 상세 화면에서 구입금액은 쉼표가 찍히는데 안전재고량과 현재고량만 쉼표 없이 나옵니다. 천 단위 쉼표로 맞춰 주세요.
- 정답: `SparePartsDetailPage.tsx`
- Codex 판정: 동의 — 상세 표의 구입금액에만 쉼표 함수가 적용돼 있어 안전재고량과 현재고량을 같은 곳에서 맞출 수 있다.
- JS 판정: 맞음 — SparePartsDetailPage.tsx:19-20 구입금액만 withComma, 안전재고량·현재고량은 원값이라 이 파일만 고치면 됨

### fe-d-02

- 요청: 작업지시 목록에 우선순위도 열로 함께 보여 주세요.
- 정답: `production.ts`
- Codex 판정: 동의 — 목록 행에 priority가 이미 있고 표가 workOrderColumns를 사용하므로 컬럼 정의를 추가하면 된다.
- JS 판정: 맞음 — constants/production.ts:50 workOrderColumns에 열 추가로 충분, 행 변환(workOrderBoardHelpers.ts:50)은 이미 priority를 채움

### fe-d-03

- 요청: 생산계획 수정 화면의 품번 칸에는 품명 검색으로 자동입력된다고 나오는데 품목을 다시 고를 수 있는 버튼이 없어 품목을 바꿀 수 없습니다.
- 정답: `ProductionPlanUpdatePage.tsx`
- Codex 판정: 동의 — FE에서 선택 버튼을 연결해도 manifest 밖의 ProductionService.updatePlan과 ProductionPlan.updateInfo가 itemSq를 갱신하지 않아 재조회하면 기존 품목이 나온다.
- JS 판정: 틀림 (요청 모호) — UpdatePage.tsx:264 대화상자는 있으나 버튼만 없음. 그러나 BE ProductionService.java:415-420·ProductionPlan.updateInfo(126)가 itemSq를 갱신하지 않아 manifest 밖 백엔드 수정 없이는 품목 변경이 저장되지 않음

### fe-d-04

- 요청: 가입고가 이미 진행된 발주는 상세 화면에서 수정 버튼도 보이지 않게 해 주세요. 지금은 삭제만 막혀 있습니다.
- 정답: `PurchaseOrderViewPage.tsx`
- Codex 판정: 동의 — 상세 응답의 hasInbound는 삭제 버튼에만 적용되므로 같은 조건을 수정 버튼 노출에도 적용하면 된다.
- JS 판정: 맞음 — PurchaseOrderViewPage.tsx:109-110 canDelete만 hasInbound 조건, canEdit에 같은 조건 추가

### fe-d-05

- 요청: 원소재사용현황 메뉴에 들어가면 투입분석 대신 원소재투입현황 탭이 먼저 열리도록 바꿔 주세요.
- 정답: `RawMaterialConsumptionPage.tsx`
- Codex 판정: 동의 — 초기 탭은 input-analysis이고 기존 input-status 탭과 조회 훅이 해당 탭 값으로 동작한다.
- JS 판정: 맞음 — RawMaterialConsumptionPage.tsx:20 useState 초기값 input-analysis를 input-status로 변경

### fe-d-06

- 요청: 작업지시를 저장할 때 상세 품목들의 지시량을 모두 더한 값이 처음 정한 작업지시량과 다르면 저장되지 않게 막아 주세요.
- 정답: `useWorkOrderEntryForm.ts`
- Codex 판정: 동의 — 저장 본문은 현재 상세 합으로 마스터 수량을 덮어쓰므로 본문 생성 전에 등록 스냅샷 또는 수정 폼의 수량과 비교해야 한다.
- JS 판정: 맞음 — useWorkOrderEntryForm.ts:368 handleSave에 검증 추가; 상세 지시량은 WorkOrderDetailTable.tsx:92에서 편집 가능해 합계 불일치가 실제로 생김

### fe-d-07

- 요청: 설비가동현황 목록과 엑셀에 비가동 구간마다 고장설비와 조치내용도 함께 보여 주세요.
- 정답: `runStatusHelpers.ts`, `FacilityRunStatusPage.tsx`
- Codex 판정: 동의 — 비가동 응답에 faultEquipment와 actionContent가 이미 있으므로 구간 행 변환과 목록·엑셀 출력에 연결하면 된다.
- JS 판정: 맞음 — runStatusHelpers.ts:21 RunSegmentRow·92 composeSegmentRows에 DowntimeRes 필드를 싣고 FacilityRunStatusPage.tsx:24·64 컬럼·엑셀에 추가

### fe-d-08

- 요청: 예비품 정보 상세 화면에 그 예비품이 처음 등록된 날짜도 함께 보여 주세요.
- 정답: `SparePartsDetailPage.tsx`, `spare.interface.ts`
- Codex 판정: 동의 — 목록 응답과 SparePartsData에 regDt가 있고 상세 표에 날짜를 넣을 빈 셀이 있다.
- JS 판정: 맞음 — SparePartsDetailPage.tsx:21 빈 칸에 등록일 추가, spare.interface.ts:38 SparePartsData.regDt 확인 필요

### fe-d-09

- 요청: 설비이력 상세 화면에서만 조치비용이 쉼표도 원 표시도 없이 숫자 그대로 나옵니다. 목록과 같은 금액 표기로 맞춰 주세요.
- 정답: `EquipmentHistoryDetailPage.tsx`, `numberFormat.ts`
- Codex 판정: 동의 — 상세는 actionCost 원본을 표시하고 목록은 공통 formatCurrency를 쓰므로 상세에 같은 포매터를 적용하면 된다.
- JS 판정: 맞음 — EquipmentHistoryDetailPage.tsx:19 actionCost 원값 표시, 목록(EquipmentHistoryPage.tsx:28)과 같은 numberFormat.ts:43 formatCurrency(₩ 포함) 적용

### fe-d-10

- 요청: 설비정보 목록에서는 폐기일자가 지난 설비를 기본으로 숨기고, 필요할 때만 함께 볼 수 있는 선택 조건을 두는 것으로 하겠습니다.
- 정답: `EquipmentInfoPage.tsx`, `info.interface.ts`
- Codex 판정: 동의 — 설비정보의 로컬 필터에 기본 제외 조건을 추가할 수 있고 EquipmentData의 disposeDate 선언은 폐기일 필드 검색으로 찾을 수 있다.
- JS 판정: 맞음 — EquipmentInfoPage.tsx:126 로컬 filteredData에 폐기 제외·포함 조건 추가, info.interface.ts:31 disposeDate 형태 확인

### fe-d-11

- 요청: 생산계획 상세에서 삭제를 누르면 브라우저 기본 확인창이 뜹니다. 다른 화면과 같은 확인창으로 바꿔 주세요.
- 정답: `ProductionPlanViewPage.tsx`, `confirm.tsx`
- Codex 판정: 동의 — 삭제 핸들러가 네이티브 confirm을 호출하므로 공통 showConfirm의 비동기 결과를 기다리도록 바꾸면 된다.
- JS 판정: 맞음 — ProductionPlanViewPage.tsx:78 네이티브 confirm을 confirm.tsx:77 showConfirm(Promise<boolean>)으로 교체

### fe-d-12

- 요청: 작업지시 화면에서 생산계획 선택 표의 재고량·계획량, 상세 품목의 지시량, 기본정보의 지시량·총중량이 천 단위 쉼표 없이 나옵니다. 목록과 같은 숫자 표기로 맞춰 주세요.
- 정답: `ProductionPlanPicker.tsx`, `WorkOrderDetailTable.tsx`, `WorkOrderMasterForm.tsx`, `numberFormat.ts`
- Codex 판정: 동의 — 계획 선택 표, 상세 품목 표, 기본정보가 각각 수량을 원본 그대로 렌더하며 공통 formatNumber를 재사용할 수 있다.
- JS 판정: 맞음 — ProductionPlanPicker.tsx 셀이 plan[col.key] 원값, WorkOrderDetailTable.tsx:88·WorkOrderMasterForm.tsx:268,348 원값 표시 → numberFormat.formatNumber 적용

### fe-d-13

- 요청: 생산계획 목록에 관리중량도 열로 보여 주세요.
- 정답: `production.ts`, `planBoardHelpers.ts`
- Codex 판정: 동의 — 생산계획 컬럼과 숫자 키는 직접 찾을 수 있고, API가 같은 weight를 manageWeight로 매핑하므로 기존 값 매핑이 잘못됐다는 근거는 없다.
- JS 판정: 맞음 — production.ts:35 productionPlanColumns에 열 추가, planBoardHelpers.ts:4 수량 키·normalizePlanRow(manageWeight 매핑)를 읽어야 함(매핑 자체는 API와 같아 버그는 아님)

### fe-d-14

- 요청: 원소재투입현황 표 맨 아래에 월별 합계 행을 넣고, 엑셀에도 같은 합계 행이 들어가게 해 주세요.
- 정답: `useConsumptionMatrix.ts`, `ConsumptionMatrixTab.tsx`
- Codex 판정: 동의 — 훅이 전체 행과 엑셀을 관리하고 탭은 페이지를 잘라 렌더하므로 전체 월별 합계를 공유해 표와 엑셀 끝에 붙이면 된다.
- JS 판정: 맞음 — useConsumptionMatrix.ts:98 downloadMatrixExcel에 합계 행, ConsumptionMatrixTab.tsx:104 tbody 끝에 합계 행

### fe-d-15

- 요청: 원소재투입분석에서 측정일을 하루만 고르는 대신 시작일과 종료일로 기간을 정해 조회할 수 있게 바꿔 주세요.
- 정답: `useConsumptionAnalysis.ts`, `ConsumptionAnalysisTab.tsx`, `plcRawApi.ts`
- Codex 판정: 동의 — API는 이미 양쪽 날짜를 받고 훅이 같은 측정일을 두 인자에 넘기므로 상태와 입력을 시작일·종료일로 나누면 된다.
- JS 판정: 맞음 — useConsumptionAnalysis.ts:14,33-34 단일 measureDate를 시작·종료로 분리, ConsumptionAnalysisTab.tsx:70 입력 변경, plcRawApi.ts:4 PlcRawSearchReq 확인

### fe-d-16

- 요청: 발주 상세 화면의 품목 표 아래에 발주 수량과 공급가액 합계를 보여 주세요.
- 정답: `PurchaseOrderViewPage.tsx`, `purchaseOrderViewModel.ts`
- Codex 판정: 동의 — 상세 표와 뷰 모델에서 발주 수량과 공급가액의 표시·변환 지점을 직접 찾을 수 있고 같은 품목 행을 합산하면 된다.
- JS 판정: 맞음 — PurchaseOrderViewPage.tsx:108 itemRows=toDetailRows 기반 표 하단 합계, purchaseOrderViewModel.ts:25 행 구성 확인·합계 계산

### fe-d-17

- 요청: 로트 추적 결과가 많을 때 엑셀로 받으면 2천 건까지만 담기고 나머지가 빠집니다. 조회된 전체가 엑셀에 담기게 고쳐 주세요.
- 정답: `LotTracePage.tsx`, `lotTraceApi.ts`
- Codex 판정: 동의 — 로트 추적 페이지에서 확정 검색 조건을 재사용하는지 확인하고, 같은 업무명으로 찾을 수 있는 API에서 크기 2000의 첫 페이지만 받는 제한을 고치면 된다.
- JS 판정: 맞음 — lotTraceApi.ts:23-28 fetchLotTraceSearch가 size 2000 한 페이지만 받음, LotTracePage.tsx:146-153 handleExcel이 이를 호출

### fe-d-18

- 요청: 불량현황, 비가동현황, 설비가동현황 엑셀에서 수량과 시간 칸이 글자로 저장돼 합계를 낼 수 없습니다. 숫자로 저장되게 고쳐 주세요.
- 정답: `defectBoardExport.ts`, `DowntimeStatusBoardPage.tsx`, `FacilityRunStatusPage.tsx`
- Codex 판정: 동의 — 세 내보내기 경로가 수량과 경과 분을 문자열 셀로 쓰므로 엑셀 행 생성 시 숫자로 넘기면 된다.
- JS 판정: 맞음 — defectBoardExport.ts:53 Record<string,string>, DowntimeStatusBoardPage.tsx:66, FacilityRunStatusPage.tsx:69-78 모두 문자열 셀

### fe-d-19

- 요청: 불량현황 엑셀 파일 이름에도 다른 화면처럼 조회한 기간과 라인이 들어가게 해 주세요.
- 정답: `defectBoardExport.ts`, `ProductionDefectBoardPage.tsx`, `excelDownload.ts`
- Codex 판정: 동의 — 불량현황 페이지는 검색 조건을 보유하지만 내보내기는 메뉴명만 파일명 빌더에 넘기므로 기간과 라인을 전달하면 된다.
- JS 판정: 맞음 — defectBoardExport.ts buildExcelFileName(SHEET_TITLE)만 사용, ProductionDefectBoardPage.tsx:40 search 전달 필요, excelDownload.ts:57 조건 배열 규칙

### fe-d-20

- 요청: 설비 이력카드 표와 인쇄물에 조치구분과 조치시간 열을 추가해 주세요.
- 정답: `EquipmentHistoryCardPage.tsx`, `eqipment.ts`, `facilityHistoryApi.ts`
- Codex 판정: 동의 — 이력카드 명칭으로 화면과 컬럼 상수 및 API를 직접 찾을 수 있고 응답에 이미 있는 조치구분과 조치시간을 화면과 인쇄에 추가하면 된다.
- JS 판정: 맞음 — EquipmentHistoryCardPage.tsx:31-39 인쇄·342-348 표, eqipment.ts:178 HISTORY_CARD_COLUMNS, facilityHistoryApi.ts:28 HistoryCardRes.historyList 타입 확인

### fe-d-21

- 요청: 설비정보 상세 화면 아래에 그 설비의 고장·수리 이력 목록을 함께 보여 주세요.
- 정답: `EquipmentInfoDetailPage.tsx`, `facilityHistoryApi.ts`, `history.interface.ts`
- Codex 판정: 동의 — 설비 상세의 식별자로 fetchHistoryList의 facilitySq 조건을 지정할 수 있고 기존 이력 행 타입에 표에 필요한 필드가 있다.
- JS 판정: 맞음 — EquipmentInfoDetailPage.tsx 상세 하단에 fetchHistoryList(facilityHistoryApi.ts:38, facilitySq 조건 BE 지원) 호출, history.interface.ts:33 행 필드

### fe-d-22

- 요청: 설비정보, 설비이력, 정기점검, 예비품 목록은 검색어를 입력하는 동안 목록이 계속 바뀝니다. 검색 버튼이나 엔터를 눌렀을 때만 조건이 반영되는 것으로 통일해 주세요.
- 정답: `EquipmentInfoPage.tsx`, `EquipmentHistoryPage.tsx`, `PeriodicInspectionPage.tsx`, `SparePartsPage.tsx`
- Codex 판정: 동의 — 네 목록이 입력 상태로 즉시 필터링하며 공통 ListSearchFilter는 검색 버튼과 Enter를 이미 onSearch로 연결한다.
- JS 판정: 맞음 — 네 목록 모두 data.filter가 입력 상태로 즉시 필터(EquipmentInfoPage.tsx:126 등), ListSearchFilter는 Enter·버튼을 onSearch로 이미 연결

### fe-d-23

- 요청: 생산추이 그래프에서 전체 합계를 나타내는 종합 선을 필요할 때 끄고 켤 수 있게 해 주세요.
- 정답: `TrendLineChart.tsx`, `ProductionTrendChartPage.tsx`
- Codex 판정: 불필요 파일 (빼라 ProductionTrendChartPage.tsx) — TrendLineChart가 범례와 종합 선을 모두 렌더하므로 토글과 상태를 차트 안에서 처리할 수 있다.
- JS 판정: 틀림 (불필요 파일) — TrendLineChart.tsx:62-82가 범례와 종합 Line을 직접 렌더해 토글 상태를 차트 안에 둘 수 있음; ProductionTrendChartPage.tsx:68은 수정·열람 불필요
- 고친 정답: `TrendLineChart.tsx`

### fe-d-24

- 요청: 작업지시 상세 화면의 품목 표에 각 품목의 로트번호도 열로 보여 주세요.
- 정답: `production.ts`, `WorkOrderDetailTable.tsx`
- Codex 판정: 동의 — 상세 품목 표와 컬럼 상수는 작업지시 상세 품목 문구로 찾을 수 있고 행에는 이미 lotNo가 있다.
- JS 판정: 맞음 — production.ts:62 workOrderSubItemColumns 헤더와 WorkOrderDetailTable.tsx:43-86 직접 나열 셀에 추가; 상세 행에 lotNo 있음(workOrderBoardHelpers.ts:75)

### fe-d-25

- 요청: 생산추이 표 맨 아래에 작년 같은 달의 전체 생산길이를 비교용 행으로 함께 보여 주세요.
- 정답: `useProductionTrend.ts`, `trendChartHelpers.ts`, `workResultApi.ts`, `TrendDataTable.tsx`, `ProductionTrendChartPage.tsx`
- Codex 판정: 동의 — 기존 월별 집계 API와 정규화 함수를 전년 범위에도 쓸 수 있고 훅에서 계산한 합계를 페이지가 비교 행으로 전달하면 된다.
- JS 판정: 맞음 — useProductionTrend.ts:49 연도 범위 조회를 전년에도, trendChartHelpers buildTrendMatrix 재사용, workResultApi.ts:53 기간 인자, TrendDataTable 행 추가, Page:76 전달

### fe-d-26

- 요청: 생산계획 상세 화면에서 버튼 하나로 그 계획을 고른 상태의 작업지시 등록 화면으로 바로 넘어가게 해 주세요.
- 정답: `ProductionPlanViewPage.tsx`, `ProductionPlanBoardPage.tsx`, `App.tsx`, `WorkOrderBoardPage.tsx`, `useWorkOrderBoard.ts`, `WorkOrderEntryPage.tsx`, `useWorkOrderEntryForm.ts`
- Codex 판정: 동의 — 상세의 planSq를 App의 화면 전환과 작업지시 등록 모드로 전달하면 폼 훅이 목록 적재 후 기존 계획 선택 로직을 실행할 수 있다.
- JS 판정: 맞음 — App.tsx:406-407 화면 전환에 planSq 전달, WorkOrderBoardPage·useWorkOrderBoard.ts:12 초기 모드, WorkOrderEntryPage:38→useWorkOrderEntryForm.ts:152,219 자동 선택, 계획 상세·보드 콜백

### fe-d-27

- 요청: 설비이력 상세와 설비정보 상세 화면에서 버튼으로 그 설비의 이력카드를 바로 열 수 있게 해 주세요.
- 정답: `EquipmentHistoryDetailPage.tsx`, `history.interface.ts`, `EquipmentHistoryPage.tsx`, `EquipmentHistoryCardPage.tsx`, `EquipmentInfoDetailPage.tsx`, `info.interface.ts`, `EquipmentInfoPage.tsx`
- Codex 판정: 동의 — 두 상세의 콜백 타입과 부모 화면 전환을 연결하고 카드 진입 시 기존 설비번호 조회를 실행하는 경로가 타당하다.
- JS 판정: 맞음 — EquipmentHistoryPage.tsx:169-171 카드 뷰에 설비번호 미전달, EquipmentHistoryCardPage.tsx:99 props에 초기값·151 searchByManageNo, 두 상세·Props 타입, EquipmentInfoPage에 카드 뷰 추가

### fe-d-28

- 요청: 설비가동현황, 비가동현황, 불량현황은 처음 열 때 기간이 비어 있어 전체 기록이 나옵니다. 앞으로는 최근 한 달을 기본 기간으로 채워 보여 주는 것으로 하겠습니다.
- 정답: `useFacilityRunStatus.ts`, `useDowntimeStatusBoard.ts`, `defectBoardHelpers.ts`, `useDefectBoard.ts`, `dateToday.ts`
- Codex 판정: 동의 — 가동·비가동 훅은 빈 날짜로 로컬 필터를 시작하고 불량 훅은 빈 검색 상수를 최초 API 호출에도 사용한다.
- JS 판정: 맞음 — useFacilityRunStatus.ts:17-18, useDowntimeStatusBoard.ts:18-19 빈 초기값, defectBoardHelpers.ts:17 EMPTY_DEFECT_SEARCH·useDefectBoard.ts:21, dateToday.ts daysAgoYmd

### fe-d-29

- 요청: 설비정보, 설비이력, 정기점검현황 목록도 지금 보이는 조건 그대로 엑셀로 내려받을 수 있게 해 주세요.
- 정답: `EquipmentInfoPage.tsx`, `EquipmentHistoryPage.tsx`, `PeriodicInspectionPage.tsx`, `excelDownload.ts`, `eqipment.ts`
- Codex 판정: 동의 — 세 목록이 페이지 분할 전 필터 결과를 이미 갖고 있어 기존 컬럼 정의와 파일명 빌더로 내보낼 수 있다.
- JS 판정: 맞음 — 세 목록 페이지에 엑셀 버튼·내보내기 추가, eqipment.ts 컬럼 라벨, excelDownload.ts:57 buildExcelFileName

### fe-d-30

- 요청: 생산계획과 작업지시는 등록하거나 수정할 때 계획일과 작업지시일을 오늘보다 이전 날짜로 저장할 수 없게 하겠습니다.
- 정답: `ProductionPlanEntryPage.tsx`, `ProductionPlanUpdatePage.tsx`, `useWorkOrderEntryForm.ts`, `dateGuard.ts`, `dateToday.ts`
- Codex 판정: 동의 — 생산계획은 저장 시 선택된 적재 행의 날짜를, 작업지시는 등록 시 첫 품목 스냅샷과 수정 시 폼의 날짜를 검사해야 한다.
- JS 판정: 맞음 — ProductionPlanEntryPage.tsx:82 stage/125 submit, UpdatePage.tsx:106 submit, useWorkOrderEntryForm.ts handleSave에 검사; dateGuard.ensureDateOrder·dateToday.todayYmd 사용

### fe-e-01

- 요청: 매입현황 상세내역 팝업의 합계 줄에 금액 합계만 나오고 수량 합계는 비어 있습니다. 품목 수량의 합계도 함께 보여 주세요.
- 정답: `PurchaseGroupDetailDialog.tsx`
- Codex 판정: 동의 — 상세 팝업이 각 행의 qty를 이미 표시하므로 같은 파일에서 수량을 합산하고 푸터의 다섯 칸 병합을 조정하면 됩니다.
- JS 판정: 맞음 — PurchaseGroupDetailDialog.tsx 82행 합계 줄이 colSpan=5로 수량 칸까지 묶고 수량 합계 계산이 없음(20-22행) — 이 파일만 고치면 됨

### fe-e-02

- 요청: 계측기 상세 화면에서 차기 교정일 옆에 교정까지 남은 일수를 보여 주고, 이미 날짜가 지난 계측기는 빨간색으로 교정 지연이라고 표시해 주세요.
- 정답: `InstrumentRegistryViewPage.tsx`
- Codex 판정: 동의 — 상세 화면이 remainingDays를 포함한 데이터를 받지만 차기교정일자만 그리므로 표시 변경은 이 파일에 있습니다.
- JS 판정: 맞음 — InstrumentRegistryViewPage.tsx 110행은 nextCalibDate만 표시; 상세 data는 목록 행(InstrumentData.remainingDays, interface 18행)이라 이 파일에서 표시만 추가하면 됨

### fe-e-03

- 요청: 사용자 활동이력에서 조건만 바꾸고 검색을 누르지 않았는데 자동 새로고침이 되면 목록이 바뀐 조건으로 조회되어 버립니다. 검색을 눌러 적용한 조건으로만 새로고침되게 고쳐 주세요.
- 정답: `useActivityLogFeed.ts`
- Codex 판정: 동의 — 자동 갱신의 loadPage가 입력 조건을 매 렌더링마다 복사한 ref에서 읽으므로 훅에서 검색 확정 조건을 별도로 보관해야 합니다.
- JS 판정: 맞음 — useActivityLogFeed.ts 43행 latestFilter가 매 렌더 입력값으로 갱신되고 86행 자동 갱신이 이를 사용 — 확정 조건 보관은 이 훅에서만 필요

### fe-e-04

- 요청: 권한을 부여할 직원을 고르는 창에는 로그인 사용 안 함으로 처리된 직원이 나오지 않도록 기준을 정하겠습니다.
- 정답: `EmployeeSelectDialog.tsx`
- Codex 판정: 동의 — 직원 선택 창에서 명시적 useGb=false를 이미 구분하므로 행을 만들기 전에 해당 직원만 제외할 수 있습니다.
- JS 판정: 맞음 — EmployeeSelectDialog.tsx 69-77행 fetchRows가 useGb=false 직원도 행으로 만듦 — 여기서 제외 필터 추가

### fe-e-05

- 요청: 여러 건을 고르는 선택 창에서 머리줄의 전체 선택을 누르면 지금 보이는 쪽뿐 아니라 다른 쪽의 항목까지 모두 선택되어 원하지 않는 품목이 담깁니다. 보이는 쪽 항목만 선택되게 고쳐 주세요.
- 정답: `MultiEntitySelectDialog.tsx`
- Codex 판정: 동의 — 공통 표의 머리 체크박스는 현재 쪽으로 판정하지만 선택 창의 toggleAll은 검색 결과 전체를 순회합니다.
- JS 판정: 맞음 — MultiEntitySelectDialog.tsx 111행 toggleAll이 filtered 전체를 순회(ListTable 154-156행 머리 체크는 현재 쪽 rows 기준) — pagedRows로 바꾸면 됨

### fe-e-06

- 요청: 출하 로트를 배정할 때 수주 잔량을 넘는 수량은 확인 후 등록하던 방식을 없애고, 아예 확정할 수 없게 막아 주세요.
- 정답: `LotSelectModal.tsx`
- Codex 판정: 동의 — 신규 배정과 재배분 모두 공용 모달을 쓰므로 isOver 분기에서 화면 확정을 막을 수 있습니다. 서버의 force 처리 경로는 매니페스트 범위 밖입니다.
- JS 판정: 맞음 — LotSelectModal.tsx 126-129행 isOver 시 확인 모달, 307행 finalizeConfirm(true)로 강제 확정 — 이 분기만 막으면 호출측 force는 항상 false

### fe-e-07

- 요청: 거래처나 품목을 고르는 선택 창에서 뒤쪽 쪽을 보다가 검색어나 검색 구분을 바꾸면 첫 쪽으로 돌아가지 않아, 결과가 있는데도 비어 보이거나 마지막 쪽이 먼저 보입니다.
- 정답: `useClientPagedList.ts`, `ItemSpecSelectDialog.tsx`
- Codex 판정: 둘 다 (빼라 useClientPagedList.ts / 넣어라 EntitySelectDialog.tsx, MultiEntitySelectDialog.tsx) — 단건·다건 선택 창에서 검색어와 구분 변경 시 기존 onPageChange(0)를 호출하고, 자체 페이징을 쓰는 ItemSpecSelectDialog에서는 구분 변경도 초기화해야 합니다.
- JS 판정: 틀림 (빠진 파일) — EntitySelectDialog.tsx 147/151행·MultiEntitySelectDialog.tsx 160/164행 검색어 적용·구분 변경 시 쪽 초기화가 없어 useClientPagedList.ts 33행 safePage가 마지막 쪽으로 잘림; 훅 자체 수정은 25개 목록 화면 동작을 바꾸므로 두 선택 창 수정이 필요(훅은 onPageChange 확인용 열람), ItemSpecSelectDialog.tsx 178행 구분 변경도 초기화 필요
- 고친 정답: `useClientPagedList.ts`, `ItemSpecSelectDialog.tsx`, `EntitySelectDialog.tsx`, `MultiEntitySelectDialog.tsx`

### fe-e-08

- 요청: 매출 추이 아래 월별 표에 전월과 비교한 매출 증감액과 증감률 열을 추가해 주세요.
- 정답: `useSalesTrend.ts`, `SalesTrendTable.tsx`
- Codex 판정: 동의 — 훅에서 페이지 분할 전에 전월 대비 값을 만들고 표에 두 열을 추가하면 되며 거래가 없는 달은 계열에서 빠질 수 있습니다.
- JS 판정: 맞음 — SalesTrendTable.tsx는 pagedRows만 받아(5행) 쪽 첫 달의 전월을 모름 — useSalesTrend.ts 95-98행 쪽 자르기 전 계열에서 증감 계산 후 표에 열 추가

### fe-e-09

- 요청: 매입 추이 그래프 위쪽의 기간 합계 옆에 월평균 매입액도 함께 보여 주세요.
- 정답: `usePurchaseTrend.ts`, `PurchaseTrendChart.tsx`, `PurchaseTrendChartPage.tsx`
- Codex 판정: 불필요 파일 (빼라 usePurchaseTrend.ts, PurchaseTrendChartPage.tsx) — PurchaseTrendChart가 이미 전체 월별 계열과 기간 합계를 받아 표시하므로 조회된 월의 평균도 같은 파일에서 계산할 수 있습니다.
- JS 판정: 틀림 (불필요 파일) — PurchaseTrendChart.tsx가 이미 series와 totalAmount를 받아(18-20행) 71행 기간 합계 옆에 totalAmount/series.length로 월평균 표시 가능 — 훅·페이지 수정 불필요
- 고친 정답: `PurchaseTrendChart.tsx`

### fe-e-10

- 요청: 매출현황, 매입현황, 계측기 화면에서 다른 탭을 보다가 다른 메뉴에 다녀오면 항상 첫 탭으로 돌아갑니다. 마지막에 보던 탭이 그대로 열리게 해 주세요.
- 정답: `PurchaseLedgerPage.tsx`, `SalesLedgerPage.tsx`, `InstrumentTabsPage.tsx`, `useSessionState.ts`
- Codex 판정: 동의 — 세 화면이 탭을 로컬 상태에 두므로 각 화면에서 마지막 값을 복원하려면 기존 세션 상태 훅의 계약을 확인해야 합니다.
- JS 판정: 맞음 — 세 탭 화면이 useState로 탭 보관(PurchaseLedgerPage 14행, SalesLedgerPage 14행, InstrumentTabsPage 16행); useSessionState.ts 15-28행 기존 세션 보존 훅의 문자열 시그니처 확인 필요

### fe-e-11

- 요청: 목록 화면의 컬럼 설정에서 숨긴 열이 많아졌을 때 한 번에 처음 상태로 되돌릴 수 있는 버튼을 넣어 주세요.
- 정답: `ListTable.tsx`, `usePersistedState.ts`
- Codex 판정: 동의 — ListTable에 초기화 버튼을 연결하고 컬럼 표시 영속화로 직접 검색되는 훅의 기존 reset을 쓰면 됩니다.
- JS 판정: 맞음 — ListTable.tsx 135행 usePersistedState의 3번째 반환값 reset을 버리고 있어 팝오버(242-262행)에 초기화 버튼 추가; usePersistedState.ts 56-66행 reset 동작 확인

### fe-e-12

- 요청: 사용자 활동이력 표와 엑셀에서 요청 주소 열은 빼고, 그 자리에 접속한 브라우저 정보를 보여 주도록 바꿔 주세요.
- 정답: `UserActivityAuditPage.tsx`, `activityLogExcel.ts`, `activityLogApi.ts`
- Codex 판정: 동의 — 목록과 엑셀의 요청 URL 열은 별도 정의이며 두 API 응답 모두 userAgent를 제공합니다.
- JS 판정: 맞음 — UserActivityAuditPage.tsx 42행 요청 URL 열, activityLogExcel.ts 24행 요청 URL 항목 교체; activityLogApi.ts 36행 userAgent 필드 존재 확인

### fe-e-13

- 요청: 거래처를 고르는 선택 창에 사업자등록번호를 함께 보여 주고, 사업자등록번호로도 찾을 수 있게 해 주세요.
- 정답: `ClientSelectDialog.tsx`, `ClientSelectDialogForUnitPrice.tsx`, `clientApi.ts`
- Codex 판정: 동의 — 일반용과 단가용 거래처 선택 창이 같은 API의 businessNo를 행 매핑에서 생략하므로 각각 열과 검색을 연결해야 합니다.
- JS 판정: 맞음 — ClientSelectDialog.tsx 31-36행·ClientSelectDialogForUnitPrice.tsx 37-42행이 businessNo를 매핑하지 않음; clientApi.ts 30행 ClientRes.businessNo 확인

### fe-e-14

- 요청: 환경설정에서 설비관리나 계측기관리 모듈을 끄고 저장할 때는 관련 메뉴가 모두 숨겨진다는 확인을 한 번 더 받도록 해 주세요.
- 정답: `SystemConfigPage.tsx`, `confirm.tsx`
- Codex 판정: 동의 — 설정 페이지가 저장된 config와 편집 중인 draft를 함께 보유하므로 모듈을 끌 때만 공용 확인 창을 거치게 할 수 있습니다.
- JS 판정: 맞음 — SystemConfigPage.tsx 137-151행 handleSave에 config 대비 module.equipment/instrument Y→N 비교 후 확인 추가; confirm.tsx 77행 showConfirm 사용법 확인

### fe-e-15

- 요청: 사용자 활동이력의 자동 새로고침을 끄더라도 다시 들어오면 항상 켜져 있습니다. 마지막으로 고른 켜기·끄기 상태를 기억해 주세요.
- 정답: `useActivityLogFeed.ts`, `usePersistedState.ts`
- Codex 판정: 동의 — 자동 갱신은 훅이 열릴 때마다 true로 시작하며 기존 영속 상태 훅은 불리언 설정을 저장할 수 있습니다.
- JS 판정: 맞음 — useActivityLogFeed.ts 32행 autoSync가 useState(true)로 시작; usePersistedState.ts 34-67행 기존 영속 훅으로 교체

### fe-e-16

- 요청: 거래처·품목·직원을 고르는 선택 창에서 엔터나 돋보기를 누르지 않아도 입력하는 대로 바로 목록이 걸러지게 해 주세요.
- 정답: `EntitySelectDialog.tsx`, `MultiEntitySelectDialog.tsx`, `useDebouncedValue.ts`
- Codex 판정: 동의 — 공통 단건·다건 창은 엔터나 버튼으로 검색어를 적용하고 품목 규격 창은 이미 같은 디바운스 훅으로 입력 중 검색합니다.
- JS 판정: 맞음 — EntitySelectDialog.tsx 146-151행·MultiEntitySelectDialog.tsx 159-164행이 Enter/버튼으로만 applied 갱신(품목 규격 창은 이미 디바운스); useDebouncedValue.ts 17행 재사용

### fe-e-17

- 요청: 검교정 이력이 하나라도 등록된 계측기는 계측기 정보에서 삭제할 수 없게 막아 주세요.
- 정답: `useInstrumentRegistry.ts`, `instrumentApi.ts`
- Codex 판정: 동의 — 삭제 훅에서 instrumentSq로 이력을 조회할 수 있고 API도 계측기 이력으로 직접 검색됩니다. 서버의 삭제 제한은 매니페스트 범위 밖입니다.
- JS 판정: 맞음 — useInstrumentRegistry.ts 137-157행 handleDelete에 이력 조회 선검사 추가; instrumentApi.ts 47-74행 fetchInstrumentHistories({instrumentSq}) 확인

### fe-e-18

- 요청: 매출현황과 매입현황의 검색 영역에서도 날짜나 거래처를 고른 뒤 엔터를 누르면 바로 검색되게 해 주세요.
- 정답: `PurchaseLedgerFilterBar.tsx`, `SalesSearchBar.tsx`
- Codex 판정: 동의 — 매출·매입 검색바가 날짜와 거래처 입력을 감싸고 각각 기존 onSearch를 받아 엔터 처리를 연결할 수 있습니다.
- JS 판정: 맞음 — PurchaseLedgerFilterBar.tsx·SalesSearchBar.tsx 모두 31-60행에 키 처리 없이 검색 버튼 onClick만 있음 — 각 검색바에 Enter 처리 추가

### fe-e-19

- 요청: 자금관리 등록에서 출하실적을 날짜 순서와 다르게 추가하면 매출누계와 수금누계, 잔액이 날짜 흐름대로 쌓이지 않습니다.
- 정답: `useReceivableForm.ts`, `receivablesCalc.ts`
- Codex 판정: 동의 — 폼 훅이 출하실적을 선택 순서로 붙이고 계산 함수는 받은 순서대로 누계를 쌓으므로 출하일 정렬이 먼저 필요합니다.
- JS 판정: 맞음 — useReceivableForm.ts 104행 선택 순서대로 details에 붙이고 receivablesCalc.ts 13-19행이 받은 순서로 누계 — 출하일 정렬 위치 결정에 두 파일 필요

### fe-e-20

- 요청: 자금관리 등록의 출하실적 선택 창에서 한 건씩 고를 때마다 창이 닫혀 불편합니다. 여러 건을 체크해 한 번에 담을 수 있게 해 주세요.
- 정답: `ShipResultPickerModal.tsx`, `useReceivableForm.ts`, `ReceivablesFormPage.tsx`
- Codex 판정: 동의 — 선택 창의 단건 콜백이 페이지를 거쳐 폼 훅으로 연결되므로 세 곳에서 다건 선택과 일괄 추가 흐름을 맞춰야 합니다.
- JS 판정: 맞음 — ShipResultPickerModal.tsx 15/67행 단건 onPick, useReceivableForm.ts 99-107행 단건 추가 후 창 닫기, ReceivablesFormPage.tsx 233행 onPick 연결 — 세 곳 모두 변경

### fe-e-21

- 요청: 계측기 교정주기는 최대 5년까지만 입력할 수 있도록 기준을 정하겠습니다. 신규 등록과 수정 모두 같은 기준을 적용해 주세요.
- 정답: `useInstrumentEntryForm.ts`, `InstrumentRegistryUpdatePage.tsx`, `instrumentFormModel.utils.ts`
- Codex 판정: 동의 — 신규 행 추가와 수정 저장에 같은 상한 검증이 필요하며 세 파일 모두 교정주기 코드로 직접 찾을 수 있습니다.
- JS 판정: 맞음 — 신규 useInstrumentEntryForm.ts 94-125행 handleAddRow, 수정 InstrumentRegistryUpdatePage.tsx 99-115행 handleSave에 검증 추가; 단위(일/주/달/년)는 instrumentFormModel.utils.ts 5행 — 공통 환산 판정 위치

### fe-e-22

- 요청: 매출현황, 매입현황, 자금관리 목록은 한 쪽에 처음부터 100건씩 보이도록 기준을 바꿔 주세요.
- 정답: `useSalesLedgerList.ts`, `usePurchaseLedger.ts`, `useReceivablesList.ts`, `useClientPagedList.ts`
- Codex 판정: 동의 — 매출·매입 훅은 초기값 50을 직접 지정하고 자금관리는 공용 페이징 훅의 초기 크기 인자로 100을 지정할 수 있습니다.
- JS 판정: 맞음 — useSalesLedgerList.ts 39행·usePurchaseLedger.ts 38행 useState(50), useReceivablesList.ts 34행 useClientPagedList(rows) 기본 50(useClientPagedList.ts 26행) — 초기 크기 인자 확인 필요

### fe-e-23

- 요청: 매출현황에서 줄을 누르자마자 거래명세서 발행을 누르거나 품목을 불러오지 못한 경우, 품목이 하나도 없는 빈 거래명세서가 열립니다. 품목이 준비된 뒤에만 발행되게 해 주세요.
- 정답: `useSalesLedgerList.ts`, `SalesLedgerListPage.tsx`
- Codex 판정: 동의 — 훅은 품목 응답 전에 선택 그룹을 바꾸고 이전 품목도 남길 수 있으므로 현재 그룹의 조회 성공을 발행 조건으로 삼아야 합니다.
- JS 판정: 맞음 — useSalesLedgerList.ts 135-147행 pickedGroup 먼저 설정·실패 시 [] , SalesLedgerListPage.tsx 26행 발행은 pickedGroup만 확인 — 두 파일 수정

### fe-e-24

- 요청: 매출현황과 매입현황의 상세내역 팝업도 자금관리 출하실적 선택 창처럼 제목줄을 잡고 끌어서 옮길 수 있게 해 주세요.
- 정답: `PurchaseGroupDetailDialog.tsx`, `SalesDetailDialog.tsx`, `useDraggableModal.ts`
- Codex 판정: 동의 — 두 상세 팝업에 드래그를 연결하면 되며 공용 훅은 모달을 끌어 옮기는 동작으로 직접 검색됩니다.
- JS 판정: 맞음 — PurchaseGroupDetailDialog.tsx 25행·SalesDetailDialog.tsx 32행이 가운데 고정 배치; useDraggableModal.ts 반환값(offset/beginDrag 등, LotSelectModal 60행 사용례) 확인

### fe-e-25

- 요청: 계측기 등록·수정·삭제나 검교정 이력 저장·수정·삭제가 실패하면 항상 같은 오류 문구만 나와 이유를 알 수 없습니다. 서버가 알려준 실패 사유를 보여 주세요.
- 정답: `useInstrumentRegistry.ts`, `useCalibrationLogWorkspace.ts`, `useInstrumentEntryForm.ts`, `useCalibrationEntryForm.ts`, `apiError.ts`
- Codex 판정: 빠진 파일 (넣어라 InstrumentRegistryUpdatePage.tsx) — 수정 저장 중 사진 업로드 API가 실패하면 수정 페이지의 별도 catch가 서버 메시지를 고정 문구로 바꿉니다.
- JS 판정: 맞음 — 고정 문구 catch: useInstrumentRegistry.ts 133/155행, useInstrumentEntryForm.ts 193행, useCalibrationLogWorkspace.ts 138/160행, useCalibrationEntryForm.ts 179행; apiError.ts 58행 showApiError. InstrumentRegistryUpdatePage.tsx 113행은 이미지 업로드 전용 별도 문구라 필수 아님

### fe-e-26

- 요청: 매출 추이와 매입 추이 화면에서도 지금 조회한 월별 금액을 엑셀로 내려받을 수 있게 해 주세요. 파일 이름에는 조회 기간이 들어가야 합니다.
- 정답: `SalesTrendChartPage.tsx`, `PurchaseTrendChartPage.tsx`, `useSalesTrend.ts`, `usePurchaseTrend.ts`, `excelDownload.ts`
- Codex 판정: 동의 — 두 화면의 다운로드 버튼과 두 훅의 확정 조건이 필요하며 공용 빌더는 엑셀 파일명으로 직접 검색됩니다.
- JS 판정: 맞음 — 두 추이 화면에 버튼 없음; 확정 조건(activeFilter/committedFilter)은 훅 밖으로 반환되지 않아(useSalesTrend 110-129행, usePurchaseTrend 111-130행) 훅 수정 필요; excelDownload.ts 57행 buildExcelFileName 조건 인자

### fe-e-27

- 요청: 매입현황의 목록과 추이 화면 검색 영역에 조건 초기화 버튼을 넣어, 누르면 날짜와 거래처가 비워지고 전체 조건으로 다시 조회되게 해 주세요.
- 정답: `PurchaseLedgerFilterBar.tsx`, `usePurchaseLedger.ts`, `usePurchaseTrend.ts`, `PurchaseLedgerListPage.tsx`, `PurchaseTrendChartPage.tsx`
- Codex 판정: 동의 — 공통 검색바와 두 화면에 초기화 동작을 연결하고 각 훅에서 입력 조건과 확정 조건을 비워 다시 조회해야 합니다.
- JS 판정: 맞음 — PurchaseLedgerFilterBar.tsx에 초기화 버튼·콜백 없음; usePurchaseLedger.ts 103-112행·usePurchaseTrend.ts 73-79행에 초기화 함수 추가, PurchaseLedgerListPage·PurchaseTrendChartPage(20-29행)에서 연결

### fe-e-28

- 요청: 매출현황과 매입현황은 목록과 추이 모두 처음 들어가면 전체 기간이 아니라 최근 1년이 기본으로 조회되도록 기준을 바꿔 주세요.
- 정답: `useSalesLedgerList.ts`, `usePurchaseLedger.ts`, `useSalesTrend.ts`, `usePurchaseTrend.ts`, `dateToday.ts`
- Codex 판정: 동의 — 목록·추이 네 훅이 날짜 입력과 확정 조건을 각각 빈 값으로 시작하므로 공용 날짜 포맷으로 계산한 기간을 양쪽에 적용해야 합니다.
- JS 판정: 맞음 — 네 훅 모두 draft·확정 기간을 빈 값으로 시작(useSalesLedgerList 22-31행, usePurchaseLedger 21-30행, useSalesTrend 15-25행, usePurchaseTrend 17-25행); dateToday.ts 36행 daysAgoYmd로 기간 계산

### fe-e-29

- 요청: 거래처·직원 선택 창, 매출·매입 상세내역 팝업, 자금관리 출하실적 선택 창이 자료를 불러오지 못해도 '데이터가 없습니다'로만 보여 실제로 없는 건지 알 수 없습니다. 실패하면 오류 안내를 띄워 주세요.
- 정답: `EntitySelectDialog.tsx`, `MultiEntitySelectDialog.tsx`, `usePurchaseGroupDetail.ts`, `useSalesDetailPopup.ts`, `useReceivableForm.ts`
- Codex 판정: 불필요 파일 (빼라 MultiEntitySelectDialog.tsx) — 거래처·직원 선택 창은 모두 EntitySelectDialog를 쓰며 MultiEntitySelectDialog는 요청에 나온 창의 조회를 처리하지 않습니다.
- JS 판정: 틀림 (불필요 파일) — 거래처·직원 선택 창(ClientSelectDialog 40행, ClientSelectDialogForUnitPrice 46행, EmployeeSelectDialog 81행)은 모두 EntitySelectDialog(84-85행 console만) 사용; MultiEntitySelectDialog는 품목·자재 다건 창에만 쓰여 요청 범위 밖
- 고친 정답: `EntitySelectDialog.tsx`, `usePurchaseGroupDetail.ts`, `useSalesDetailPopup.ts`, `useReceivableForm.ts`

### fe-e-30

- 요청: 매출 추이와 매입 추이의 그래프와 표 금액은 원 미만을 반올림하지 말고 버리는 것으로 기준을 통일해 주세요.
- 정답: `SalesTrendChart.tsx`, `SalesTrendTable.tsx`, `PurchaseTrendChart.tsx`, `PurchaseTrendTable.tsx`, `numberFormat.ts`
- Codex 판정: 불필요 파일 (빼라 numberFormat.ts) — 두 그래프와 두 표의 반올림 지점에 Math.trunc를 적용하면 절사 기준이 통일되며 네 파일은 매출·매입 추이 검색으로 찾을 수 있습니다.
- JS 판정: 틀림 (불필요 파일) — 반올림 지점은 SalesTrendChart.tsx 32/55행, SalesTrendTable.tsx 48/59행, PurchaseTrendChart.tsx 49/71행, PurchaseTrendTable.tsx 48/59행의 Math.round뿐 — Math.trunc로 바꾸면 되고 numberFormat.ts 수정·열람 불필요
- 고친 정답: `SalesTrendChart.tsx`, `SalesTrendTable.tsx`, `PurchaseTrendChart.tsx`, `PurchaseTrendTable.tsx`

## mes-backend

### be-a-01

- 요청: 설비 목록을 검색할 때 설비명이나 관리번호뿐 아니라 모델명 일부만 입력해도 해당 설비가 나오게 해 주세요.
- 정답: `FacilityRepository.java`
- Codex 판정: 동의 — 설비 검색 SQL이 관리번호와 설비명만 부분일치시킵니다. 같은 키워드 조건에 model_nm을 추가하면 됩니다.
- JS 판정: 맞음 — FacilityRepository.java:35-37 키워드 조건이 manage_no·facility_name만 LIKE 비교하므로 같은 조건에 모델명 부분일치를 추가하면 됨

### be-a-02

- 요청: 설비 점검항목을 등록할 때 숫자 기준의 하한치와 상한치가 같은 값으로 입력되면 저장되지 않도록 막아 주세요.
- 정답: `FacilityCheckItemService.java`
- Codex 판정: 동의 — assertRangeValid의 min > max 비교가 하한과 상한이 같은 숫자를 통과시킵니다.
- JS 판정: 맞음 — FacilityCheckItemService.java:96 minOverMax가 min > max라 같은 값을 통과시킴. 비교식 수정으로 해결

### be-a-03

- 요청: 교정주기를 "6개월"처럼 적어 둔 계측기는 교정 이력을 등록해도 다음 교정 예정일이 바뀌지 않습니다.
- 정답: `InstrumentHistoryService.java`
- Codex 판정: 동의 — CYCLE_TOKEN과 단위 분기 모두 개월을 지원하지 않아 기존 차기교정일이 유지됩니다.
- JS 판정: 맞음 — InstrumentHistoryService.java:40 CYCLE_TOKEN이 일|주|달|년만 받아 "6개월"이 해석되지 않고 255행에서 기존 차기교정일이 유지됨

### be-a-04

- 요청: 계측기 목록에서 교정 예정일이 이미 지난 장비는 남은 일수가 음수로 나오는데, 0으로 표시하고 지연 여부를 알 수 있게 바꿔 주세요.
- 정답: `MeasuringInstrumentService.java`
- Codex 판정: 동의 — 서비스가 음수 잔여일을 만들고 manifest 밖 목록 화면이 그 부호로 지연을 표시합니다. 0일 표시와 지연 판정을 분리해야 합니다.
- JS 판정: 틀림 (빠진 파일) — MeasuringInstrumentService.java:135-140이 음수 잔여일을 만듦. 0으로 고정하면 부호로 지연을 알 수 없으므로 MeasuringInstrumentDto.java:113 Res에 지연 여부 필드 추가가 필요함
- 고친 정답: `MeasuringInstrumentService.java`, `MeasuringInstrumentDto.java`

### be-a-05

- 요청: 부적합 현황을 기간 없이 열면 지금은 1년 치가 나오는데, 기본 조회 기간을 최근 3개월로 줄여 주세요.
- 정답: `QualityService.java`
- Codex 판정: 동의 — getNcrList가 미지정 기간에 1년 전부터 1개월 후까지를 적용합니다. 기본 범위는 여기서 정합니다.
- JS 판정: 맞음 — QualityService.java:87 getNcrList의 기간 미지정 기본값이 minusYears(1)이라 여기서 3개월로 바꾸면 됨

### be-a-06

- 요청: 진행 중이던 작업을 대기로 되돌리더라도 이미 부여된 생산 번호는 지우지 말고 그대로 유지해 주세요.
- 정답: `WorkOrder.java`
- Codex 판정: 동의 — WorkOrder.resetToPending이 생산 LOT를 비웁니다. 이 메서드 주석에 대기 전환과 생산 LOT가 함께 나옵니다.
- JS 판정: 맞음 — WorkOrder.java:207-212 resetToPending이 productionLotNo를 null로 비움. WorkOrderService.java:373은 LOT가 있으면 재채번하지 않음

### be-a-07

- 요청: 가동·비가동 화면에서 특정 작업 하나만 골라 조회해도 비가동 기록이 없으면 0분짜리 행으로 보이게 해 주세요.
- 정답: `DowntimeService.java`
- Codex 판정: 동의 — 작업지시 단건 조회가 0분 합성행 생성을 건너뜁니다. 합성행도 요청한 작업지시로 제한해야 합니다.
- JS 판정: 맞음 — DowntimeService.java:129-132 작업지시 단건 조회에서는 appendSyntheticRows를 건너뛰므로 같은 서비스에서 해당 작업지시용 0분 행을 만들면 됨

### be-a-08

- 요청: 설비 점검 기준치를 잘못 입력했을 때 뜨는 안내 문구가 어려우니 현장 작업자가 바로 이해할 수 있는 말로 바꿔 주세요.
- 정답: `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 등록·수정 화면이 API 호출 전에 자체 문구를 띄웁니다. 화면 파일은 manifest 밖이며 FAC-001은 오류 문구로 직접 찾을 수 있습니다.
- JS 판정: 맞음 — ErrorCode.java:38 FAC-001 문구가 서버 측 안내 문구임. 화면(manifest 밖)에도 같은 문구가 있으나 manifest 안에서는 이 파일이 수정 대상

### be-a-09

- 요청: 설비 정기점검에서 실시일자가 계획일자보다 앞서는 경우에는 저장되지 않도록 해 주세요.
- 정답: `FacilityRegularCheckService.java`
- Codex 판정: 동의 — 신규·수정이 같은 날짜 검증을 호출하지만 현재는 설비 등록일만 비교합니다. 계획일·실시일 비교는 등록일 유무와 무관합니다.
- JS 판정: 맞음 — FacilityRegularCheckService.java:95-113 guardCheckDates가 설비 등록일만 비교하므로 신규·수정이 함께 쓰는 이 검증에 계획일·실시일 비교를 추가하면 됨 [JS 직접 동의한 표본]

### be-a-10

- 요청: 출하검사에서 불합격을 받은 출하 건은 재검사를 하려고 해도 등록 대상 목록에 다시 나오지 않습니다.
- 정답: `ShipmentOrderDetailRepository.java`
- Codex 판정: 동의 — findInspectionTargets가 판정과 관계없이 모든 검사 이력을 제외합니다. 저장소 주석에 출하검사 대상 조건이 명시돼 있습니다.
- JS 판정: 맞음 — ShipmentOrderDetailRepository.java:43-44가 판정과 무관하게 검사 이력이 있으면 제외함. 같은 파일 79행에 judgeCode NG 비교 예시가 있음

### be-a-11

- 요청: 하루에 출하검사를 100건 넘게 하면 그다음 검사 번호가 이미 쓴 번호와 겹쳐서 저장이 꼬입니다.
- 정답: `ShipmentInspectRepository.java`, `QualityService.java`
- Codex 판정: 동의 — 문자열 MAX가 100 발급 후에도 99를 선택합니다. 저장소의 정렬 기준과 서비스의 접미사 해석을 함께 확인해야 합니다.
- JS 판정: 맞음 — ShipmentInspectRepository.java:42 문자열 MAX(lotNo)와 QualityService.java:661-668 %02d 접미사 해석이 함께 100번 이후 채번을 결정함

### be-a-12

- 요청: 설비 이력 카드 상단에 설비 구분과 설치 라인도 함께 보여 주세요.
- 정답: `FacilityHistoryService.java`, `FacilityHistoryDto.java`, `Facility.java`
- Codex 판정: 동의 — CardRes 상단에 구분·라인이 빠져 있습니다. Facility의 두 값은 설비 구분과 라인 어휘로 직접 찾을 수 있습니다.
- JS 판정: 맞음 — FacilityHistoryDto.java:56-66 CardRes에 구분·라인이 없고 FacilityHistoryService.java:127-136 buildCard에서 채워야 함. 설치 라인이 lineNm인지 installPlace인지 Facility.java:61-66에서 확인해야 함

### be-a-13

- 요청: 설비 정기점검 목록에 점검 대상 설비가 설치된 라인과 공정도 같이 나오게 해 주세요.
- 정답: `FacilityRegularCheckService.java`, `FacilityRegularCheckDto.java`, `Facility.java`
- Codex 판정: 동의 — 정기점검 응답 매핑은 설비 마스터를 이미 읽습니다. 설치 라인·공정 필드는 설비 엔티티에서 직접 찾을 수 있습니다.
- JS 판정: 맞음 — FacilityRegularCheckService.java:151-156은 설비 마스터에서 관리번호·이름만 매핑함. 라인·공정 필드는 Facility.java:64-65에서 확인하고 Dto Res에 추가해야 함

### be-a-14

- 요청: 사용 중지 처리한 설비의 점검항목이 점검항목 관리 화면에 계속 남아 있습니다.
- 정답: `FacilityCheckItemService.java`, `FacilityCheckItemRepository.java`, `Facility.java`
- Codex 판정: 동의 — 점검항목 쿼리는 항목 useYn만 검사합니다. 설비 사용 중지와 점검항목 검색 양쪽에 직접 찾을 수 있는 주석이 있습니다.
- JS 판정: 맞음 — FacilityCheckItemRepository.java:20-26 쿼리가 항목 useYn만 봄. Facility.java:81·94 useYn/markAsUnused를 확인해 서비스 조회 경로(FacilityCheckItemService.java:40)나 쿼리에서 걸러야 함

### be-a-15

- 요청: 폐기일이 지정된 설비에는 새 정기점검 계획을 등록할 수 없게 막아 주세요.
- 정답: `FacilityRegularCheckService.java`, `Facility.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 신규 분기에서 Facility.isDisposed를 검사하고 같은 서비스의 COMMON_INVALID_PARAMETER 상세 메시지 방식을 재사용할 수 있습니다.
- JS 판정: 틀림 (불필요 파일) — FacilityRegularCheckService.java:108-112가 이미 COMMON_INVALID_PARAMETER와 상세 메시지로 날짜 규칙을 거부함. 같은 방식으로 Facility.isDisposed(89행)를 검사하면 되므로 ErrorCode.java는 불필요
- 고친 정답: `FacilityRegularCheckService.java`, `Facility.java`

### be-a-16

- 요청: 설비 예비품 목록에서 현재 재고가 안전재고보다 적은 부품만 골라 볼 수 있는 조건을 추가해 주세요.
- 정답: `FacilitySparePartService.java`, `FacilitySparePartDto.java`, `FacilitySparePartRepository.java`, `FacilitySparePart.java`
- Codex 판정: 동의 — 검색 DTO·서비스·쿼리가 필터를 연결하고 엔티티의 isBelowSafetyStock이 미달과 null의 처리 기준을 정의합니다.
- JS 판정: 맞음 — FacilitySparePartRepository.java:27-42 검색 쿼리와 Dto SearchReq(73-79행)에 재고 조건이 없음. FacilitySparePart.java:107-111 isBelowSafetyStock이 기준을 정의함

### be-a-17

- 요청: 설비 정보를 저장한 뒤 다시 열면 관리 담당자 전화번호와 구매 담당자, 외부 수리 담당자 이름이 비어서 나옵니다.
- 정답: `FacilityService.java`, `FacilityDto.java`
- Codex 판정: 동의 — 등록·수정은 연락처를 저장합니다. 다시 열 때 사용하는 응답 DTO와 toResponse에서 요청한 담당자 필드가 빠집니다.
- JS 판정: 맞음 — FacilityDto.java Res(25행~)에 managerTel·purchaseManager·asManager가 없고 SaveReq(86-93행)에만 있음. FacilityService 응답 매핑에 추가해야 함

### be-a-18

- 요청: 계측기 교정 이력을 잘못 등록했다가 지워도 계측기의 최근 교정일과 다음 교정 예정일이 원래대로 돌아오지 않습니다.
- 정답: `InstrumentHistoryService.java`, `InstrumentHistoryRepository.java`, `MeasuringInstrument.java`
- Codex 판정: 동의 — 삭제 후 남은 교정 이력으로 마스터 날짜를 다시 쓸 수 있습니다. 이력에 남지 않은 원래 수동 날짜는 현재 데이터만으로 복구할 수 없습니다.
- JS 판정: 맞음 — InstrumentHistoryService.java:227-232 deleteHistories가 이력만 지우고 마스터를 재계산하지 않음. 남은 교정 이력 조회(Repository)와 MeasuringInstrument.java:124 recordCalibration이 필요함

### be-a-19

- 요청: 계측기 목록에서 다음 교정 예정일이 30일 안으로 다가온 장비만 따로 볼 수 있게 해 주세요.
- 정답: `MeasuringInstrumentService.java`, `MeasuringInstrumentDto.java`, `MeasuringInstrumentRepository.java`
- Codex 판정: 동의 — 계측기 검색 조건에 차기교정일이 없습니다. DTO와 서비스에서 옵션을 전달하고 쿼리에 오늘부터 30일 범위를 적용할 수 있습니다.
- JS 판정: 맞음 — MeasuringInstrumentRepository.java:41-52 검색 쿼리와 Dto SearchReq에 차기교정일 조건이 없어 세 파일에 조건을 연결해야 함

### be-a-20

- 요청: 계측기 이력 조회에서 교정, 수리 같은 이력 구분별로 골라 볼 수 있게 해 주세요.
- 정답: `InstrumentHistoryService.java`, `InstrumentHistoryDto.java`, `InstrumentHistoryRepository.java`
- Codex 판정: 동의 — 이력 조회의 요청·서비스·쿼리에 historyType 조건이 없습니다. 현재 응답에는 이미 이력 구분이 있습니다.
- JS 판정: 맞음 — InstrumentHistoryDto.java:72-84 SearchReq에 historyType이 없고 InstrumentHistoryService.java:53 → InstrumentHistoryRepository.findBySearchCondition에 조건을 추가하는 것이 자연스러운 경로

### be-a-21

- 요청: 교정 이력을 등록할 때 교정 기관을 비워 두면 해당 계측기에 등록된 기본 교정 기관으로 자동 채워 주세요.
- 정답: `InstrumentHistoryService.java`, `MeasuringInstrument.java`, `MeasuringInstrumentRepository.java`
- Codex 판정: 불필요 파일 (빼라 MeasuringInstrumentRepository.java) — 이력 서비스가 이미 같은 저장소의 상속된 findById를 호출합니다. 기본값 필드 확인과 교정 이력 등록 분기의 변경이 필요합니다.
- JS 판정: 틀림 (불필요 파일) — InstrumentHistoryService.java:125·244가 이미 상속 메서드 instrumentRepository.findById를 사용함. MeasuringInstrumentRepository.java에는 수정·확인할 메서드가 없음
- 고친 정답: `InstrumentHistoryService.java`, `MeasuringInstrument.java`

### be-a-22

- 요청: 검사기준 목록에서 기준번호뿐 아니라 품번이나 품명으로도 검색되게 해 주세요.
- 정답: `InspectStandardService.java`, `InspectStandardRepository.java`, `ItemRepository.java`
- Codex 판정: 불필요 파일 (빼라 ItemRepository.java) — 검사기준 쿼리에서 Item의 코드·이름을 조인하거나 기존 일괄 적재 결과를 사용할 수 있습니다. 별도 품목 검색은 선택입니다.
- JS 판정: 틀림 (불필요 파일) — InspectStandardRepository.java:35-46 쿼리에 Item 조인 조건을 넣거나 InspectStandardService.java:50-61의 기존 itemsBySq로 거르면 됨. ItemRepository.java는 수정·확인 불필요
- 고친 정답: `InspectStandardService.java`, `InspectStandardRepository.java`

### be-a-23

- 요청: 같은 검사 유형 안에서는 기준번호가 중복 등록되지 않도록 막아 주세요.
- 정답: `InspectStandardService.java`, `InspectStandardRepository.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 같은 유형의 기준번호를 조회하는 메서드가 이미 있습니다. 신규·수정의 중복 검증에 전용 오류 코드 추가는 필수가 아닙니다.
- JS 판정: 맞음 — InspectStandardService.java:88-121 save에 중복 검사가 없고 InspectStandardRepository.java:27 findByInspectTypeAndStdNo가 있음. 서비스에 중복 오류 코드 사용 예가 없어 ErrorCode.java:29 COMMON_INFO_DUPLICATE 등을 골라야 함 [JS 직접 동의한 표본]

### be-a-24

- 요청: 공정 자주검사 진척 현황을 작업 지시일 기간과 라인으로 걸러서 볼 수 있게 해 주세요.
- 정답: `ProcessInspectResultService.java`, `ProcessInspectResultController.java`, `ProcessInspectProgressDto.java`, `ProductionWorkOrderRepository.java`
- Codex 판정: 동의 — 진척 조회에 요청 조건을 받고 작업지시의 기존 기간·라인 쿼리를 호출하면 됩니다. 해당 쿼리는 주석에서 직접 찾을 수 있습니다.
- JS 판정: 맞음 — ProcessInspectResultController.java:32 getProgressList가 요청 본문을 받지 않고 서비스 46행이 전체 작업지시를 조회함. ProductionWorkOrderRepository.java:35-49 기간·라인 쿼리를 사용해야 함

### be-a-25

- 요청: 공정 자주검사 진척 현황에 각 작업이 진행 중인지 완료됐는지 작업 상태도 함께 보여 주세요.
- 정답: `ProcessInspectResultService.java`, `ProcessInspectProgressDto.java`, `WorkOrder.java`
- Codex 판정: 동의 — progressStatus는 검사 진척입니다. 별도 작업 상태의 출처인 WorkOrder는 작업의 진행·완료 어휘로 직접 찾을 수 있습니다.
- JS 판정: 맞음 — ProcessInspectProgressDto.java:27-36 HeaderRes의 progressStatus는 검사 진척이며 작업 상태 필드가 없음. WorkOrder.java:39-41·113 workStatus를 매핑해야 함

### be-a-26

- 요청: 부적합 건에 조치 내용을 입력할 때 조치 담당자가 비어 있으면 저장되지 않게 해 주세요.
- 정답: `QualityService.java`, `Ncr.java`
- Codex 판정: 동의 — 신규 조치 입력과 수정 모두 담당자 없이 완료가 될 수 있습니다. Ncr.updateAction이 수정 시 DONE 전환을 담당합니다.
- JS 판정: 맞음 — QualityService.java:196·230-233 조치 입력 시 담당자 검증 없이 DONE 처리됨. Ncr.java:88-93 updateAction이 담당자 덮어쓰기와 DONE 전환을 결정함

### be-a-27

- 요청: 부적합 현황에서 아직 조치하지 않은 건만 골라서 볼 수 있게 해 주세요.
- 정답: `QualityDto.java`, `QualityService.java`, `NcrRepository.java`, `NcrActionStatus.java`
- Codex 판정: 동의 — 검색 입력부터 부적합 조회까지 미조치 조건을 전달해야 합니다. NcrActionStatus가 아직 조치하지 않은 건을 WAIT로 명시합니다.
- JS 판정: 맞음 — QualityDto NcrSearchReq·QualityService.java:86-88·NcrRepository.java:37-47에 조치상태 조건이 없음. NcrActionStatus.java가 미조치를 WAIT로 정의함

### be-a-28

- 요청: 비가동 현황에서 라인이나 작업일자를 지정해도 조건이 무시되고 전체 기록이 다 나옵니다.
- 정답: `DowntimeService.java`, `DowntimeRepository.java`, `DowntimeDto.java`
- Codex 판정: 동의 — SearchReq에 라인·작업일이 있지만 서비스와 저장소가 이를 사용하지 않습니다. 0분 합성행에도 같은 조건이 적용돼야 합니다.
- JS 판정: 맞음 — DowntimeDto.java:21-24 SearchReq에 lineSq·workDate가 있으나 DowntimeService.java:112-114는 workOrderSq만 쓰고 DowntimeRepository.java에는 해당 조회가 없음 [JS 직접 동의한 표본]

### be-a-29

- 요청: 비가동을 종료 처리할 때 비고를 따로 적지 않으면 앞서 적어 둔 비고가 지워집니다.
- 정답: `Downtime.java`, `DowntimeService.java`
- Codex 판정: 동의 — updateDetails는 null 비고를 건너뛰지만 서비스가 이어서 호출하는 endDowntime이 기존 비고를 null로 덮습니다.
- JS 판정: 맞음 — Downtime.java:104는 null 비고를 건너뛰지만 111-113 endDowntime이 remark를 그대로 덮고 DowntimeService.java:88-90이 req.getRemark()를 넘김

### be-a-30

- 요청: 대기 상태가 아닌 작업지시는 삭제할 수 없도록 막아 주세요.
- 정답: `WorkOrderService.java`, `WorkOrder.java`, `ErrorCode.java`
- Codex 판정: 동의 — delete가 상태 확인 없이 일괄 삭제합니다. WorkOrder의 PENDING과 공통 상태 오류 규약을 사용할 수 있습니다.
- JS 판정: 틀림 (불필요 파일) — WorkOrderService.java:400-406 delete만 고치면 됨. 같은 파일 266-267에 "PENDING" 비교와 COMMON_BAD_REQUEST 상세 메시지 예가 있어 WorkOrder.java·ErrorCode.java는 불필요
- 고친 정답: `WorkOrderService.java`

### be-a-31

- 요청: 작업지시 상세의 로트 번호가 이미 있는 번호와 겹쳐 새로 매겨지면 번호 자리수가 다른 번호들과 달라집니다.
- 정답: `WorkOrderService.java`, `ProductionWorkOrderDetailRepository.java`
- Codex 판정: 동의 — 충돌 회피만 %02d를 쓰고 일반 채번은 %03d입니다. 상세 저장소에 작업지시 상세 LOT 존재 확인과 채번 기준이 명시돼 있습니다.
- JS 판정: 틀림 (불필요 파일) — WorkOrderService.java:348 충돌 회피만 %02d이고 339행 일반 채번은 %03d임. 서비스 한 줄 수정이며 existsByLotNo(343행)는 그대로 쓰므로 ProductionWorkOrderDetailRepository.java는 불필요
- 고친 정답: `WorkOrderService.java`

### be-a-32

- 요청: 생산계획 목록을 품목과 계획 상태로도 걸러서 볼 수 있게 해 주세요.
- 정답: `ProductionService.java`, `ProductionDto.java`, `ProductionPlanRepository.java`
- Codex 판정: 동의 — 계획 목록의 기존 날짜·라인 조건에 품목과 planStatus를 추가할 수 있습니다. 두 값은 이미 계획에 저장됩니다.
- JS 판정: 맞음 — ProductionDto.java:27-31 PlanSearchReq와 ProductionPlanRepository.java:57-67 쿼리에 품목·상태 조건이 없음. ProductionService.java:279-281에서 연결해야 함

### be-a-33

- 요청: 생산 소요량 계산에 쓰는 예상 출하량을 지금의 최근 3개월 평균 대신 최근 6개월 평균으로 바꿔 주세요.
- 정답: `ProductionService.java`, `ShipmentResultRepository.java`
- Codex 판정: 동의 — 직전 3개월의 시작점과 평균 분모를 바꾸면 됩니다. 출하 저장소가 출하예정량 산출용 기간 합계라고 명시합니다.
- JS 판정: 틀림 (불필요 파일) — ProductionService.java:243 minusMonths(3)과 259행 /3.0만 바꾸면 됨. sumShippedQtyGroupByItem(268행)은 from/to를 받는 범용 합계라 ShipmentResultRepository.java는 불필요
- 고친 정답: `ProductionService.java`

### be-a-34

- 요청: 작업지시가 완료 상태로 넘어가기 전에는 생산 실적을 등록할 수 없게 막아 주세요.
- 정답: `WorkResultService.java`, `WorkOrder.java`, `ProductionWorkOrderRepository.java`
- Codex 판정: 불필요 파일 (빼라 ProductionWorkOrderRepository.java) — 서비스가 이미 findById를 사용합니다. 작업자 완료 화면은 실적 저장 후 COMPLETED로 전환하므로 manifest 밖 호출 순서도 검토해야 합니다.
- JS 판정: 틀림 (불필요 파일) — WorkResultService.java:157·246이 이미 workOrderRepo.findById를 사용하고 WorkOrder.java:237 isCompleted로 판정하면 됨. ProductionWorkOrderRepository.java는 수정·확인 불필요
- 고친 정답: `WorkResultService.java`, `WorkOrder.java`

### be-a-35

- 요청: 롤별로 생산 실적을 입력했는데 생산수량이 입력한 롤 길이 합이 아니라 작업 목표량으로 저장됩니다.
- 정답: `WorkResultService.java`, `WorkResultDto.java`
- Codex 판정: 동의 — 수동 수량이 없으면 applyQtySummary가 롤 길이 합계보다 목표량을 우선합니다. DTO에서 수동 수량과 롤 길이를 구분할 수 있습니다.
- JS 판정: 틀림 (불필요 파일) — WorkResultService.java:155-159가 수동 입력이 없을 때 목표수량을 롤 길이 합보다 우선함. 서비스만 고치면 되고 WorkResultDto.java는 수정·확인 불필요
- 고친 정답: `WorkResultService.java`

### be-a-36

- 요청: 기간별 불량 현황에서 외관 불량, 치수 불량 같은 불량 유형으로 걸러 볼 수 있게 해 주세요.
- 정답: `WorkResultService.java`, `WorkResultDto.java`, `ProductionWorkResultRepository.java`
- Codex 판정: 동의 — 불량현황 쿼리는 양수 불량수량만 검사합니다. 기존 외관·치수 불량 값을 필터로 연결할 수 있습니다.
- JS 판정: 맞음 — WorkResultController.java:74-80 기간별 불량현황은 WorkResultService.java:519-523 → ProductionWorkResultRepository.java:111-129 경로이며 SearchReq(WorkResultDto.java:29-48)에 불량유형 조건이 없음

### be-a-37

- 요청: 라인별 월간 생산 추이 차트는 불량 판정된 롤을 빼고 양품 길이만 합산하도록 바꿔 주세요.
- 정답: `WorkResultService.java`, `ProductionWorkResultRepository.java`
- Codex 판정: 동의 — 생산추이도 길이 쿼리는 판정 조건 없이 롤 길이를 합산합니다. 대시보드의 양품 면적 차트는 별도 경로입니다.
- JS 판정: 맞음 — ProductionWorkResultRepository.java:498-516 sumProdLengthGroupByLineAndMonth가 판정 조건 없이 합산함. WorkResultService.java:503-504가 호출 경로

### be-a-38

- 요청: 작업 완료 후 원료가 자동 차감될 때 재고가 모자라면 모자란 양을 투입 기록에 따로 남겨 주세요.
- 정답: `ProductionMaterialInputService.java`, `MaterialInputRecord.java`, `MaterialInputDto.java`
- Codex 판정: 불필요 파일 (빼라 MaterialInputDto.java) — PLC FIFO가 계산한 remaining을 투입 기록에 저장하는 요청입니다. 응답 노출은 선택이며 새 컬럼에 필요한 스키마는 manifest 밖입니다.
- JS 판정: 틀림 (불필요 파일) — ProductionMaterialInputService.java:278·327 remaining을 MaterialInputRecord(330-343행)에 저장하면 됨. 응답 노출은 요청 범위가 아니라 production/dto/MaterialInputDto.java는 불필요
- 고친 정답: `ProductionMaterialInputService.java`, `MaterialInputRecord.java`

### be-a-39

- 요청: 설비 신뢰성 대시보드의 고장 건수에서 정기점검으로 남긴 이력은 빼고 계산해 주세요.
- 정답: `DashboardQualityService.java`, `FacilityHistoryRepository.java`
- Codex 판정: 동의 — 서비스가 기간 이력 전체를 고장으로 셉니다. 전용 저장소 쿼리는 신뢰성 어휘로 직접 찾을 수 있으며 정기점검 조치구분 값은 코드에 고정돼 있지 않습니다.
- JS 판정: 맞음 — DashboardQualityService.java:56-57이 findInPeriod 결과 전체를 고장으로 셈. FacilityHistoryRepository.java:43-55 기간 쿼리나 서비스 루프에서 정기점검 이력을 제외해야 함

### be-a-40

- 요청: 같은 날 같은 점검항목의 일상점검 결과를 다른 사람이 다시 저장해도 점검자가 처음 입력한 사람으로 남아 있습니다.
- 정답: `FacilityDailyCheckService.java`, `FacilityDailyCheck.java`
- Codex 판정: 동의 — 신규 저장은 writerId를 checkerId에 넣지만 기존 결과 갱신 호출과 엔티티 메서드에는 점검자가 빠져 있습니다.
- JS 판정: 맞음 — FacilityDailyCheckService.java:71-73 기존행 갱신에 writerId가 빠지고 FacilityDailyCheck.java:78-85 updateResult에 checkerId 인자가 없음

### be-a-41

- 요청: 설비 일상점검에서 불합격 판정이 나오면 해당 설비의 이력에 고장 내용이 자동으로 기록되게 해 주세요.
- 정답: `FacilityDailyCheckService.java`, `FacilityHistoryRepository.java`, `FacilityHistory.java`, `FacilityDailyCheckDto.java`, `FacilityCheckItemRepository.java`, `InspectionResult.java`
- Codex 판정: 불필요 파일 (빼라 FacilityHistoryRepository.java, FacilityCheckItemRepository.java) — 이력 저장은 기존 saveHistories, 항목명 조회는 일상점검 서비스의 기존 조회 방식으로 처리할 수 있습니다. 두 인터페이스에 필요한 전용 메서드는 없습니다.
- JS 판정: 틀림 (불필요 파일) — FacilityDailyCheckService.java:61-74에서 NG면 FacilityHistory를 만들어 저장하면 됨. 항목명은 이미 쓰는 checkItemRepo(94행)로, NG 판정은 이미 쓰는 InspectionResult(80-85행)로 처리되어 Dto·CheckItemRepository·InspectionResult는 불필요
- 고친 정답: `FacilityDailyCheckService.java`, `FacilityHistoryRepository.java`, `FacilityHistory.java`

### be-a-42

- 요청: 설비 신뢰성 대시보드에 월별 수리 비용과 연간 총 수리 비용도 함께 보여 주세요.
- 정답: `DashboardQualityService.java`, `DashboardDto.java`, `FacilityHistory.java`, `FacilityHistoryRepository.java`, `DashboardSupport.java`
- Codex 판정: 빠진 파일 (넣어라 FacilityReliabilityBoard.tsx, dashboardClient.ts) — 서버가 월별·연간 비용을 내려줘도 대시보드가 이를 렌더링하지 않습니다. 대시보드 화면과 응답 타입이 필요합니다.
- JS 판정: 틀림 (빠진 파일) — DashboardQualityService.java:52-160에 비용 집계가 없음. 비용을 내려도 mes_dashboard FacilityReliabilityBoard.tsx·dashboardClient.ts:135 타입이 그리지 않음. findInPeriod는 그대로 쓰므로 FacilityHistoryRepository·DashboardSupport는 불필요 [JS 직접 동의한 표본]
- 고친 정답: `DashboardQualityService.java`, `DashboardDto.java`, `FacilityHistory.java`, `FacilityReliabilityBoard.tsx`, `dashboardClient.ts`

### be-a-43

- 요청: 공정 자주검사에서 마지막 제품 검사가 불합격이면 공정 부적합 건이 자동으로 등록되게 해 주세요.
- 정답: `ProcessInspectResultService.java`, `ProcessInspectResultDto.java`, `Ncr.java`, `NcrActionStatus.java`, `NcrRepository.java`, `ProductionWorkOrderRepository.java`, `WorkOrder.java`
- Codex 판정: 불필요 파일 (빼라 NcrActionStatus.java) — 종품 저장에서 불합격을 판별하고 작업지시의 품목·생산로트로 NCR을 만들 수 있습니다. 초기 WAIT는 Ncr 빌더가 설정합니다.
- JS 판정: 틀림 (불필요 파일) — ProcessInspectResultService.java:266-274 종품 저장에서 NCR을 만들면 됨. Ncr.java:59-62가 WAIT를 기본값으로 두고 서비스 126행이 이미 workOrderRepository.findById를 써서 NcrActionStatus·ProductionWorkOrderRepository는 불필요
- 고친 정답: `ProcessInspectResultService.java`, `ProcessInspectResultDto.java`, `Ncr.java`, `NcrRepository.java`, `WorkOrder.java`

### be-a-44

- 요청: 생산 실적에서 롤이 불량 판정을 받으면 그 롤 번호로 공정 부적합 건이 자동 등록되도록 해 주세요.
- 정답: `WorkResultService.java`, `WorkResultDto.java`, `Ncr.java`, `NcrRepository.java`, `NcrActionStatus.java`, `InspectionResult.java`
- Codex 판정: 불필요 파일 (빼라 NcrActionStatus.java) — 실적 상세의 NG·롤 번호를 사용하고 재저장을 처리해야 합니다. 초기 WAIT는 Ncr 빌더가 설정합니다.
- JS 판정: 틀림 (불필요 파일) — WorkResultService.java:105-118이 이미 "NG" 문자열로 롤 판정을 처리함. Ncr.java:59-62가 WAIT 기본값을 두므로 NcrActionStatus·InspectionResult는 불필요
- 고친 정답: `WorkResultService.java`, `WorkResultDto.java`, `Ncr.java`, `NcrRepository.java`

### be-a-45

- 요청: 설비를 사용 중지하면 그 설비에 딸린 점검항목과 정기점검 계획도 함께 사용 중지되게 해 주세요.
- 정답: `FacilityService.java`, `FacilityCheckItemRepository.java`, `FacilityRegularCheckRepository.java`, `FacilityCheckItem.java`, `FacilityRegularCheck.java`
- Codex 판정: 동의 — 설비 중지는 현재 마스터 useYn만 내립니다. 두 하위 엔티티와 활성 목록 쿼리는 점검항목·정기점검 어휘로 직접 찾을 수 있습니다.
- JS 판정: 맞음 — FacilityService.java:68-76 deleteFacilities가 설비 useYn만 내림. 두 하위 엔티티(useYn 68·85행)와 저장소에 설비 기준 일괄 중지가 필요함

### be-a-46

- 요청: 출하검사를 저장할 때 측정값이 상한·하한을 벗어나면 화면에서 합격으로 골랐더라도 불합격으로 처리하고 부적합도 자동 등록해 주세요.
- 정답: `QualityService.java`, `QualityDto.java`, `ShipmentInspect.java`, `InspectionResult.java`, `Ncr.java`
- Codex 판정: 불필요 파일 (빼라 Ncr.java) — 측정값으로 확정한 판정을 검사 저장과 기존 syncNcrForInspect에 함께 넘기면 됩니다. NCR 생성 규칙은 서비스에 이미 있습니다.
- JS 판정: 틀림 (불필요 파일) — QualityService.java:525-529에서 x1과 상·하한(630-639행 판정식)으로 판정을 확정해 저장과 syncNcrForInspect(579-614행)에 넘기면 됨. ShipmentInspect·InspectionResult·Ncr은 수정·확인 불필요
- 고친 정답: `QualityService.java`, `QualityDto.java`

### be-a-47

- 요청: 작업 중 비가동을 종료할 때 고장 설비가 지정돼 있으면 그 설비의 이력에 고장 내용과 조치 내용이 자동으로 남게 해 주세요.
- 정답: `DowntimeService.java`, `DowntimeDto.java`, `Downtime.java`, `FacilityRepository.java`, `FacilityHistoryRepository.java`, `FacilityHistory.java`
- Codex 판정: 불필요 파일 (빼라 FacilityHistoryRepository.java) — 이력 저장과 캐시 무효화는 기존 saveHistories로 처리할 수 있습니다. 고장설비는 자유 입력값이라 관리번호로 단정할 수 없습니다.
- JS 판정: 맞음 — DowntimeService.java:69-71·88-90 종료 경로에 이력 생성이 없음. faultEquipment(Downtime.java:56-57)로 FacilityRepository.java:55 findByManageNo 조회 후 FacilityHistory 저장이 필요함

### be-a-48

- 요청: 이미 자주검사 결과나 비가동, 생산 실적이 입력된 작업은 대기 상태로 되돌리지 못하게 막아 주세요.
- 정답: `WorkOrderService.java`, `ProcessInspectResultRepository.java`, `DowntimeRepository.java`, `ProductionWorkResultRepository.java`, `ErrorCode.java`
- Codex 판정: 동의 — PENDING 분기가 기록 확인 없이 초기화합니다. 세 저장소의 작업지시 기준 조회와 공통 상태 오류 규약이 검증에 필요합니다.
- JS 판정: 틀림 (불필요 파일) — WorkOrderService.java:367-370 PENDING 분기에 세 저장소의 작업지시 기준 조회로 검사를 넣으면 됨. 같은 파일 266-267에 COMMON_BAD_REQUEST 상세 메시지 예가 있어 ErrorCode.java는 불필요
- 고친 정답: `WorkOrderService.java`, `ProcessInspectResultRepository.java`, `DowntimeRepository.java`, `ProductionWorkResultRepository.java`

### be-a-49

- 요청: 검사기준서를 수정할 때 이미 공정 자주검사 결과가 남아 있는 검사항목은 지우지 말고 그대로 유지되게 해 주세요.
- 정답: `InspectStandardService.java`, `InspectStandard.java`, `InspectItem.java`, `InspectStandardDto.java`, `ProcessInspectResultRepository.java`
- Codex 판정: 동의 — 수정 시 orphanRemoval로 항목을 전부 지웁니다. DTO에 이미 itemDtlSq가 있고 자주검사 저장소의 결과도 이 키를 사용합니다.
- JS 판정: 맞음 — InspectStandardService.java:99-102가 항목을 모두 clear하고 orphanRemoval로 지움. InspectStandard·InspectItem·Dto의 itemDtlSq와 ProcessInspectResultRepository 결과 확인이 필요함

### be-a-50

- 요청: 설비 이력 카드에서 그 설비의 최근 정기점검 결과와 최근 일상점검 결과도 함께 확인할 수 있게 해 주세요.
- 정답: `FacilityHistoryService.java`, `FacilityHistoryDto.java`, `FacilityRegularCheckRepository.java`, `FacilityDailyCheckRepository.java`, `FacilityRegularCheck.java`, `FacilityDailyCheck.java`
- Codex 판정: 동의 — 이력 카드에 두 점검 조회를 연결해야 합니다. 각 저장소와 엔티티는 정기·일상점검 어휘로 찾을 수 있고 정기점검 결과의 최신 기준은 실시일입니다.
- JS 판정: 맞음 — FacilityHistoryService.java:127-145 buildCard에 점검 조회가 없음. 정기·일상점검 저장소와 엔티티로 최근 결과를 조회해 FacilityHistoryDto CardRes에 담아야 함

### be-b-01

- 요청: 거래처를 찾을 때 상호나 사업자번호뿐 아니라 담당자 이름이나 전화번호로도 검색되게 해 주세요.
- 정답: `CustomerRepository.java`
- Codex 판정: 동의 — findBySearchCondition이 공통 검색어를 이미 받습니다. 기존 부분일치 조건에 Customer.chargerName과 phoneNo를 포함할 수 있습니다.
- JS 판정: 틀림 (빠진 파일) — CustomerRepository.java:25 검색 JPQL에 담당자·전화 필드명(chargerName·phoneNo)을 쓰려면 Customer.java:59,63 필드를 열어 확인해야 함
- 고친 정답: `CustomerRepository.java`, `Customer.java`

### be-b-02

- 요청: 수주번호 뒤 일련번호가 월 세 자리라 한 달 주문이 천 건을 넘으면 꼬이니 네 자리로 늘려 주세요.
- 정답: `SalesOrderService.java`
- Codex 판정: 빠진 파일 (넣어라 SalesOrderRepository.java) — findMaxOrderNo의 문자열 MAX는 같은 달에 999와 1000이 섞이면 999를 선택합니다. 기존 번호를 이어가려면 숫자 접미사 기준으로 최대값을 골라야 합니다.
- JS 판정: 맞음 — SalesOrderService.java:81,83 채번 파싱(끝 3자리)·%03d 포맷만 바꾸면 됨. 배포 월 3/4자리 혼재 시 SalesOrderRepository:58 문자열 MAX 문제는 과도기 한정

### be-b-03

- 요청: 단가 이력 목록을 품목 순서가 아니라 단가가 바뀐 날짜가 최근인 것부터 보이게 정렬을 바꿔 주세요.
- 정답: `UnitPriceRepository.java`
- Codex 판정: 불필요 파일 (빼라 UnitPriceRepository.java) — UnitPriceHistoryPage가 조회 결과를 이미 changeDate 내림차순으로 다시 정렬합니다. 저장소의 startDate 정렬을 바꿔도 이 화면의 순서는 그대로입니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — UnitPriceHistoryPage.tsx:73-75,93 단가 이력 화면이 이미 changeDate 내림차순(byNewest)으로 정렬해 표시함; 저장소 정렬(UnitPriceRepository:44)은 화면 순서에 영향 없음

### be-b-04

- 요청: 제품 출하 때 바코드로 읽은 롤 폭과 지시 폭의 허용 차이를 1밀리에서 2밀리로 넓혀 주세요.
- 정답: `ShipmentResultService.java`
- Codex 판정: 동의 — 서버 차단은 WIDTH_TOLERANCE가 담당합니다. manifest 밖 태블릿 ShipmentPage도 스캔 단계에서 1mm로 별도 차단합니다.
- JS 판정: 맞음 — ShipmentResultService.java:59 WIDTH_TOLERANCE=1.0, :209 검증에서 사용 — 상수 변경으로 충분(태블릿 화면은 manifest 밖)

### be-b-05

- 요청: 수입검사 없이 바로 입고되는 자재는 매입현황 집계에서 통째로 빠지고 있습니다. 검사 없는 입고분도 매입으로 잡히게 고쳐 주세요.
- 정답: `PurchaseStatusService.java`
- Codex 판정: 빠진 파일 (넣어라 MaterialInboundRepository.java) — 서비스의 행·그룹 집계 외에 거래처 선택 쿼리도 PASS와 passedQty 양수를 요구합니다. 무검사 입고만 있는 거래처도 선택할 수 있어야 합니다.
- JS 판정: 맞음 — PurchaseStatusService.java:226-227 isAccepted와 :247 네이티브 SQL 조건이 PASS만 집계 — 같은 파일에서 무검사(inspectStatus null) 포함으로 수정

### be-b-06

- 요청: 검사 대상이 아닌 자재로 들어온 입고 건도 입고일과 수량을 수정할 수 있게 해 주세요. 지금은 검사 대기 건만 고칠 수 있습니다.
- 정답: `MaterialInboundService.java`
- Codex 판정: 동의 — 무검사 입고는 inspectStatus가 null이며 updateInbound가 WAIT만 허용합니다. 날짜와 수량을 갱신하는 엔티티 메서드는 이미 있습니다.
- JS 판정: 맞음 — MaterialInboundService.java:259 updateInbound가 WAIT만 허용; 무검사는 :247 inspectStatus null — 같은 파일 조건 수정

### be-b-07

- 요청: 자재재고현황 엑셀을 내려받을 때 적정재고 대비 부족한 수량 칸도 하나 더 넣어 주세요.
- 정답: `MaterialInboundService.java`
- Codex 판정: 동의 — streamInventoryExcel이 사용 중인 행에 적정재고와 현재고가 모두 있습니다. 같은 컬럼 목록에서 부족량을 계산할 수 있습니다.
- JS 판정: 맞음 — MaterialInboundService.java:133-145 엑셀 컬럼 목록에 getOptimalStock·getCurrentQty가 이미 있어 부족수량 컬럼 추가 가능

### be-b-08

- 요청: 거래처 목록을 열면 사용 중지한 거래처까지 기본으로 함께 보이도록 바꿔 주세요.
- 정답: `CustomerService.java`
- Codex 판정: 동의 — 거래처 화면은 useYn을 생략하고 CustomerService가 이를 true로 바꿉니다. 저장소는 null을 받으면 상태 조건을 건너뜁니다.
- JS 판정: 맞음 — CustomerService.java:32 useYn 미지정 시 TRUE로 바꾸는 기본값을 전체(null)로 변경

### be-b-09

- 요청: 거래명세서 품명 옆에 붙는 규격 대신 실제 출하한 폭과 길이가 표시되게 해 주세요.
- 정답: `TradeStatementService.java`
- Codex 판정: 동의 — composeProductName이 품목 마스터 spec을 붙입니다. 실제 출하 규격을 표시하려면 출하지시의 예정 규격과 실적 LOT의 규격을 구분해야 합니다.
- JS 판정: 틀림 (빠진 파일) — TradeStatementService.java:192-202 composeProductName이 품목 spec 사용; 출하 폭·길이는 ShipmentOrderDetail.java:60-61 필드로 서비스에서 미참조라 엔티티 확인 필요
- 고친 정답: `TradeStatementService.java`, `ShipmentOrderDetail.java`

### be-b-10

- 요청: 발주 금액을 계산할 때 공급가액 소수점을 무조건 올리지 말고 반올림으로 처리해 주세요.
- 정답: `PurchaseOrderService.java`
- Codex 판정: 동의 — attachLines가 공급가액과 세액의 올림을 별도로 적용합니다. 요청은 공급가액 반올림이며 manifest 밖 발주 입력 화면의 미리보기도 공급가를 올림합니다.
- JS 판정: 맞음 — PurchaseOrderService.java:159 공급가 setScale(0, CEILING)을 HALF_UP으로 변경

### be-b-11

- 요청: 수금 등록 화면에서 수주 단가가 비어 있는 출하 건은 매출액이 0원으로 나옵니다. 매출현황처럼 판매 단가표 금액으로 채워 주세요.
- 정답: `CollectionService.java`, `UnitPriceRepository.java`, `UnitPrice.java`, `PriceType.java`, `SalesStatusService.java`
- Codex 판정: 동의 — 수금 후보와 매출현황 대체단가 코드가 직접 검색되며 PriceType에도 판매 단가 설명이 있습니다. 규격 일치와 출하일 유효기간 우선순위를 맞춰야 합니다.
- JS 판정: 맞음 — CollectionService.java:182-185 수주단가 없으면 0원; SalesStatusService.java:306,371,384 대체단가 규칙을 UnitPriceRepository·UnitPrice·PriceType으로 맞춰야 함

### be-b-12

- 요청: 거래처 정보에 업태와 종목을 등록해 두고, 거래명세서를 만들 때 받는 쪽 업태와 종목이 자동으로 채워지게 해 주세요.
- 정답: `Customer.java`, `CustomerDto.java`, `CustomerService.java`, `TradeStatementService.java`, `TradeStatementDto.java`
- Codex 판정: 동의 — 거래처와 거래명세서가 요청에 직접 명시됩니다. InitRes에는 받는 쪽 업태·종목이 아직 없고 manifest 밖 TradeStatementView에도 초기값 매핑이 필요합니다.
- JS 판정: 맞음 — Customer에 업태·종목 없음(Customer.java 필드), TradeStatementService.java:142-150 fillBuyer와 TradeStatementDto InitRes(:133-138)에 buyerBizType·buyerBizItem 없음 — 5개 파일 모두 수정 [JS 직접 동의한 표본]

### be-b-13

- 요청: 수주를 등록할 때 단가표에 등록된 판매 단가와 다른 금액을 입력하면 저장되지 않게 막아 주세요.
- 정답: `SalesOrderService.java`, `SalesOrderDto.java`, `UnitPriceRepository.java`, `PriceType.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 수주 저장에서 거래처·품목·규격에 해당하는 판매단가를 검증해야 합니다. 불일치는 기존 COMMON_INVALID_PARAMETER와 구체적인 메시지로 반환할 수 있습니다.
- JS 판정: 틀림 (빠진 파일) — SalesOrderService.java:164 상세 단가 검증에 UnitPriceRepository:25 결과의 price·width·length를 비교해야 하나 서비스가 UnitPrice를 쓰지 않아 UnitPrice.java:39-60 확인 필요; ErrorCode는 코드 선택용으로 유효
- 고친 정답: `SalesOrderService.java`, `SalesOrderDto.java`, `UnitPriceRepository.java`, `PriceType.java`, `ErrorCode.java`, `UnitPrice.java`

### be-b-14

- 요청: 자재 흐름 현황판에 월별로 불합격 처리된 입고량도 함께 보여 주세요.
- 정답: `MaterialFlowBoard.tsx`, `dashboardClient.ts`, `DashboardLogisticsService.java`, `DashboardDto.java`, `MaterialInboundRepository.java`
- Codex 판정: 동의 — 자재 월별 집계는 합격·무검사 입고량만 내려줍니다. 불합격 수량을 별도로 집계해 응답과 화면 계열에 연결해야 합니다.
- JS 판정: 맞음 — DashboardLogisticsService.java:101-135 월별 자재 집계에 불합격 계열 없음; MaterialInboundRepository 쿼리·DashboardDto·dashboardClient·MaterialFlowBoard까지 연결 필요

### be-b-15

- 요청: 재고 회전 현황판에 품목별 재고 금액도 함께 보여 주세요. 금액은 판매 단가 기준이면 됩니다.
- 정답: `StockTurnoverBoard.tsx`, `dashboardClient.ts`, `DashboardLogisticsService.java`, `DashboardDto.java`, `UnitPriceRepository.java`, `ProductStockRepository.java`
- Codex 판정: 동의 — 회전율 조회가 품목별 현재고를 이미 집계합니다. 판매단가와 현재고의 수량 단위를 맞춰 품목별 금액을 내려주면 됩니다.
- JS 판정: 틀림 (빠진 파일) — DashboardLogisticsService.java:186 품목별 재고(m)에 판매단가를 곱하려면 UnitPriceRepository가 돌려주는 UnitPrice의 price·priceUnit·폭(UnitPrice.java:39-53)과 PriceType.SALE을 확인해야 함 — 대시보드는 단가 도메인을 미참조
- 고친 정답: `StockTurnoverBoard.tsx`, `dashboardClient.ts`, `DashboardLogisticsService.java`, `DashboardDto.java`, `UnitPriceRepository.java`, `ProductStockRepository.java`, `UnitPrice.java`, `PriceType.java`

### be-b-16

- 요청: 출하 현황판을 수량 기준뿐 아니라 금액 기준으로도 볼 수 있게 해 주세요.
- 정답: `ShipmentBoard.tsx`, `dashboardClient.ts`, `DashboardLogisticsService.java`, `DashboardDto.java`, `ShipmentResultRepository.java`
- Codex 판정: 동의 — 현황판의 월별 수량은 계획과 실적에서 각각 옵니다. 금액도 두 기준이 필요하며 계획은 기존 기간 조회로 원본 행을 가져올 수 있습니다.
- JS 판정: 틀림 (빠진 파일) — DashboardLogisticsService.java:58-81 현황판은 계획·실적 두 계열(달성률)인데 계획 금액은 ShipmentPlanRepository:41 경로와 수주상세 단가(SalesOrderDetail)가 필요 — 실적 저장소만으로는 금액 기준 계획이 안 나옴
- 고친 정답: `ShipmentBoard.tsx`, `dashboardClient.ts`, `DashboardLogisticsService.java`, `DashboardDto.java`, `ShipmentResultRepository.java`, `ShipmentPlanRepository.java`, `SalesOrderDetail.java`

### be-b-17

- 요청: 잘못 등록한 출하실적을 취소할 수 있게 하고, 취소하면 빠졌던 제품 재고가 다시 돌아오고 지시도 출하 전 상태로 돌아가게 해 주세요.
- 정답: `ShipmentResultController.java`, `ShipmentResultService.java`, `ShipmentResultRepository.java`, `ProductStockHistoryRepository.java`, `ProductStockRepository.java`, `ProductStock.java`, `ShipmentOrderDetail.java`, `ShipmentStatus.java`
- Codex 판정: 동의 — 실적 저장이 SHIPMENT_RESULT 참조로 LOT별 실차감량을 기록합니다. 취소는 그 이력으로 재고를 복원하고 같은 상세에 남은 실적을 확인해야 합니다.
- JS 판정: 맞음 — ShipmentResultService.java:304-319 SHIPMENT_RESULT refSq로 LOT별 실차감 이력 기록 → ProductStockHistoryRepository 조회 추가, ProductStockRepository 잠금·ProductStock.updateStock 복원, ShipmentOrderDetail.updateShipStatus(WAIT)

### be-b-18

- 요청: 거래처 이름을 바꾸면 이미 잡혀 있는 출하계획과 출하지시에 적힌 거래처명도 같이 바뀌게 해 주세요.
- 정답: `CustomerService.java`, `Customer.java`, `ShipmentPlan.java`, `ShipmentPlanRepository.java`, `ShipmentOrderDetail.java`, `ShipmentOrderDetailRepository.java`
- Codex 판정: 동의 — 출하계획과 지시상세 모두 거래처명 스냅샷을 저장합니다. 갱신 대상을 고를 때 계획과 지시 헤더에 저장된 customerSq를 사용할 수 있습니다.
- JS 판정: 맞음 — ShipmentPlan.java:64·ShipmentOrderDetail.java:56 거래처명 스냅샷; ShipmentPlanRepository에 거래처별 조회 없음(:41-69) — 6개 파일 필요

### be-b-19

- 요청: 거래처별로 지금까지 수금하지 못한 잔액이 얼마인지 한눈에 보는 목록을 만들어 주세요.
- 정답: `CollectionController.java`, `CollectionService.java`, `CollectionRepository.java`, `CollectionDto.java`, `CustomerRepository.java`
- Codex 판정: 동의 — 거래처별 목록에 필요한 API·집계·응답 파일입니다. 수금 전표 없이 출하된 매출도 잔액에 포함해야 합니다.
- JS 판정: 틀림 (불필요 파일) — Collection.java:38-64에 partnerCode·partnerName·outstanding이 있어 CollectionService.java:249-273처럼 거래처명 표시 가능 — 이력 없는 거래처 표시는 요청 밖이라 CustomerRepository 불필요
- 고친 정답: `CollectionController.java`, `CollectionService.java`, `CollectionRepository.java`, `CollectionDto.java`

### be-b-20

- 요청: 자재 입고를 등록할 때 발주한 품목과 다른 품목으로 입고되면 저장되지 않게 막아 주세요.
- 정답: `MaterialInboundService.java`, `PurchaseOrderDetailRepository.java`, `PurchaseOrderDetail.java`, `MaterialInboundDto.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 입고 요청의 itemSq를 발주상세의 itemSq와 비교하면 됩니다. 기존 COMMON_INVALID_PARAMETER에 품목 불일치 메시지를 붙일 수 있습니다.
- JS 판정: 맞음 — MaterialInboundService.java:217 createInbound에 orderDtlRepo(:59)로 발주상세 조회 후 PurchaseOrderDetail.java:44 itemSq 비교; ErrorCode는 오류코드 선택용 must-read

### be-b-21

- 요청: 수금을 등록할 때 이미 수금 처리한 출하 건이 후보 목록에 다시 나와서 같은 매출을 두 번 수금하게 됩니다.
- 정답: `CollectionService.java`, `CollectionDetailRepository.java`, `CollectionDetail.java`
- Codex 판정: 동의 — 후보 제외와 저장 검증 모두 CollectionDetail.shipmentResultSeq를 사용해야 합니다. 이 연결은 수금 전표의 명세 매핑을 따라가야 드러납니다.
- JS 판정: 맞음 — CollectionService.java:108-125 후보가 전체 실적을 반환; CollectionDetail.java:31 shipmentResultSeq로 CollectionDetailRepository 조회 추가해 제외

### be-b-22

- 요청: 출하지시가 이미 나간 출하계획은 삭제할 수 없게 막아 주세요.
- 정답: `ShipmentService.java`, `ShipmentOrderDetailRepository.java`
- Codex 판정: 동의 — deletePlan과 출하계획에서 파생된 지시 상세를 찾는 findByPlanSq가 요청의 두 업무 용어로 직접 검색됩니다.
- JS 판정: 맞음 — ShipmentService.java:307-309 deletePlan 검사 없음; ShipmentOrderDetailRepository.java:18 findByPlanSq 사용. 서비스는 IllegalStateException 관례(:224)라 ErrorCode 불요

### be-b-23

- 요청: 사업자등록번호가 같은 거래처는 중복으로 등록되지 않게 해 주세요.
- 정답: `CustomerService.java`, `CustomerRepository.java`
- Codex 판정: 동의 — 등록은 거래처 코드만 중복 검사합니다. 기존 사업자번호 필드를 기준으로 저장 검증과 조회를 추가할 위치가 맞습니다.
- JS 판정: 맞음 — CustomerService.java:85-86 코드 중복만 검사(COMMON_INFO_DUPLICATE 재사용 가능); CustomerRepository에 사업자번호 exists 추가

### be-b-24

- 요청: 적용 종료일이 지난 단가가 아직 현재 적용 단가 목록에 보입니다. 오늘 기준으로 끝난 단가는 빠지게 해 주세요.
- 정답: `UnitPriceService.java`, `UnitPriceDto.java`
- Codex 판정: 동의 — getActiveList는 오늘 이후 시작하는 행을 제외합니다. 이미 DTO에 있는 endDate로 오늘 전에 종료된 행도 걸러낼 수 있습니다.
- JS 판정: 맞음 — UnitPriceService.java:75-94 getActiveList가 시작일만 거름; UnitPriceDto Res의 endDate로 종료 행 제외

### be-b-25

- 요청: 같은 거래처와 품목에 새 단가를 등록하면 이전 단가의 적용 종료일이 새 단가 시작 전날로 자동 마감되게 해 주세요.
- 정답: `UnitPriceService.java`, `UnitPriceRepository.java`, `UnitPrice.java`
- Codex 판정: 동의 — 신규 저장은 이전 행의 기간을 조정하지 않습니다. 기존 묶음 조회에서 규격과 단가 구분까지 맞는 선행 행을 골라 종료일을 갱신해야 합니다.
- JS 판정: 맞음 — UnitPriceService.java:153-156 신규 저장 시 이전 단가 미조정; UnitPriceRepository.java:31 묶음 조회, UnitPrice.java:89 updateInfo 외 종료일 변경 메서드 필요

### be-b-26

- 요청: 수주 목록을 주문일뿐 아니라 납기 요청일 기간으로도 조회할 수 있게 해 주세요.
- 정답: `SalesOrderDto.java`, `SalesOrderService.java`, `SalesOrderRepository.java`
- Codex 판정: 동의 — 납기요청일은 수주에 이미 저장됩니다. 검색 DTO와 서비스, 목록·페이지·카운트 쿼리에 범위 조건이 필요합니다.
- JS 판정: 맞음 — SalesOrder.deliveryReqDate 존재(SalesOrder.java:61); SalesOrderDto 검색요청·SalesOrderService·SalesOrderRepository(:22-50) 목록·카운트 쿼리에 범위 조건 추가

### be-b-27

- 요청: 매출 추이를 월별뿐 아니라 분기별로도 볼 수 있게 해 주세요.
- 정답: `SalesStatusService.java`, `SalesStatusDto.java`
- Codex 판정: 동의 — getSalesTrend가 월 키를 만들어 합산합니다. 요청의 집계 단위와 응답의 기간 표기를 이 경로에서 처리할 수 있습니다.
- JS 판정: 맞음 — SalesStatusService.java:114-140 getSalesTrend가 monthKey로만 합산; SalesStatusDto SearchReq·TrendRes(yearMonth)에 단위·기간 표기 필요

### be-b-28

- 요청: 자재 재고 목록을 창고 위치별로 골라서 볼 수 있게 해 주세요.
- 정답: `MaterialStockDto.java`, `MaterialStockService.java`, `MaterialStockRepository.java`
- Codex 판정: 둘 다 (빼라 MaterialStockDto.java, MaterialStockService.java, MaterialStockRepository.java / 넣어라 MaterialInboundDto.java, MaterialInboundService.java) — 자재재고현황 화면의 호출을 따라가면 /material/inbound/inventory-list-paged에 도달합니다. 창고 값은 MaterialInboundService가 ItemSpec에서 구성합니다.
- JS 판정: 틀림 (요청 모호) — "자재 재고 목록"이 mes_fe 자재재고현황(preReceivingApi.ts:129 → /material/inbound/inventory-list-paged, MaterialInboundService.java:402-419 창고 구성)인지 MaterialStock 목록(/material/stock/list, mes_op api.ts:225 LOT 선택)인지 요청만으로 정해지지 않음

### be-b-29

- 요청: 출하실적 현황을 거래처를 골라서도 조회할 수 있게 해 주세요.
- 정답: `ShipmentResultDto.java`, `ShipmentResultService.java`, `ShipmentResultRepository.java`
- Codex 판정: 불필요 파일 (빼라 ShipmentResultDto.java) — SearchReq에 customerSq가 이미 있습니다. 페이징·카운트·엑셀 쿼리에 이 키를 전달하면 거래처를 정확히 고를 수 있습니다.
- JS 판정: 맞음 — JS 표본 판정: customerSq로 고르려면 저장소·서비스 수정이 필요하고 DTO는 읽어야 한다. [JS 직접 동의한 표본]

### be-b-30

- 요청: 거래명세서 수량이 소수점 아래를 버리고 찍혀서 금액과 맞지 않습니다. 소수점 수량도 그대로 나오게 해 주세요.
- 정답: `TradeStatementService.java`, `TradeStatementDto.java`, `TradeStatementItem.java`
- Codex 판정: 동의 — 초기값의 intValue 절삭, DTO의 Integer, 저장 엔티티의 Integer가 모두 소수 수량을 막습니다. manifest 밖 DB 스키마에도 정수 컬럼이 있습니다.
- JS 판정: 맞음 — TradeStatementService.java:179 intValue 절삭, TradeStatementDto.java:72,122,148 Integer, TradeStatementItem.java:55 Integer — 3개 파일 모두 수정

### be-b-31

- 요청: 수금 등록 때 고르는 출하 건 후보를 전체 기간이 아니라 내가 지정한 기간 안의 것만 보이게 해 주세요.
- 정답: `CollectionController.java`, `CollectionService.java`, `ShipmentResultRepository.java`
- Codex 판정: 동의 — 수금 후보 엔드포인트와 기간 기반 출하실적 쿼리를 요청의 업무 용어로 찾을 수 있습니다. 기존 쿼리가 날짜 범위를 받습니다.
- JS 판정: 맞음 — CollectionController.java:39-41 후보 API에 기간 없음, CollectionService.java:109-110 고정 기간; ShipmentResultRepository.java:56 findBySearchCondition(from,to) 사용

### be-b-32

- 요청: 수금 전표를 저장할 때 수금액 합계가 매출 합계보다 크면 저장되지 않게 막아 주세요.
- 정답: `CollectionService.java`, `CollectionDto.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — CollectionDto와 CollectionService에 수금·매출 합계가 드러나며 기존 COMMON_BAD_REQUEST로 신규·수정 저장을 모두 차단할 수 있습니다.
- JS 판정: 맞음 — CollectionService.java:64-70 save에 합계 검증 없음; CollectionDto 저장요청 금액 필드 사용, ErrorCode는 서비스가 ENTITY_NOT_FOUND만 써서 코드 선택용 must-read [JS 직접 동의한 표본]

### be-b-33

- 요청: 아직 진행 중인 수주나 발주가 남아 있는 거래처는 삭제되지 않도록 막아 주세요.
- 정답: `CustomerService.java`, `SalesOrderRepository.java`, `PurchaseOrderRepository.java`
- Codex 판정: 동의 — 거래처 삭제와 수주·발주 저장소는 요청에 직접 드러납니다. 두 주문의 저장 경로가 ORDERED로 시작하므로 진행 중 판정에는 실제 완료 기준이 필요합니다.
- JS 판정: 틀림 (빠진 파일) — CustomerService.java:69-74 삭제 검사 추가 시 사용중 코드(COMMON_INFO_IN_USE)는 서비스 미사용이라 ErrorCode 확인 필요, 진행중 판정은 SalesOrder.java:80-82·PurchaseOrder.java:48 orderStatus 필드 확인 필요
- 고친 정답: `CustomerService.java`, `SalesOrderRepository.java`, `PurchaseOrderRepository.java`, `ErrorCode.java`, `SalesOrder.java`, `PurchaseOrder.java`

### be-b-34

- 요청: 거래처 코드를 다른 곳에 다시 쓴 경우 거래명세서의 받는 쪽 정보가 엉뚱한 거래처로 채워집니다.
- 정답: `TradeStatementService.java`, `ShipmentOrder.java`, `ShipmentOrderDetail.java`, `CustomerRepository.java`
- Codex 판정: 동의 — fillBuyer는 상세의 거래처 코드로 조회합니다. 상세에서 헤더를 따라가면 기존 거래처 PK를 얻을 수 있습니다.
- JS 판정: 맞음 — TradeStatementService.java:142-150 fillBuyer가 customerCode로 조회; 상세→ShipmentOrder(customerSq, ShipmentOrder.java:50)→CustomerRepository 식별자 조회로 변경

### be-b-35

- 요청: 수주 등록 때 거래처별 판매 가능 품목을 띄우면 각 품목의 현재 재고량도 같이 보여 주세요.
- 정답: `UnitPriceService.java`, `UnitPriceDto.java`, `ProductStockRepository.java`
- Codex 판정: 동의 — 판매가능 품목 서비스와 DTO는 같은 명칭으로 검색되고, 완제품 현재고는 ProductStockRepository의 품목 일괄 조회로 구할 수 있습니다.
- JS 판정: 맞음 — UnitPriceService.java:101-131 판매가능 품목 생성; ProductStockRepository.java:32 findByItemSqIn·:87 품목별 집계로 재고 합산, UnitPriceDto SalableItemRes 필드 추가

### be-b-36

- 요청: 부가세를 적용하지 않기로 한 수주의 출하 매출이 매출현황에는 부가세가 붙어서 나옵니다.
- 정답: `SalesStatusService.java`, `SalesOrder.java`, `SalesOrderDetail.java`
- Codex 판정: 동의 — 매출 상세와 그룹 쿼리 모두 고정 10%를 씁니다. 수주상세를 거쳐 헤더의 taxApplyYn과 taxRate를 적용해야 합니다.
- JS 판정: 맞음 — SalesStatusService.java:45 VAT_RATE·:202 고정 0.1; 수주 헤더 taxApplyYn·taxRate(SalesOrder) 컬럼과 SalesOrderDetail 헤더 참조로 조인 필요

### be-b-37

- 요청: 출하계획이 잡혀 있는 수주는 삭제할 수 없게 막아 주세요.
- 정답: `SalesOrderService.java`, `ShipmentPlanRepository.java`, `ErrorCode.java`
- Codex 판정: 동의 — 수주 삭제는 연결 계획을 확인하지 않습니다. 수량 합계가 0인 계획도 존재할 수 있으므로 ShipmentPlanRepository에서 계획 존재 여부를 확인해야 합니다.
- JS 판정: 맞음 — SalesOrderService 삭제에 계획 검사 없음; ShipmentPlanRepository.java:31-32 수주상세별 조회 활용, 서비스는 ENTITY_NOT_FOUND만 써서 ErrorCode(COMMON_INFO_IN_USE) 확인 필요

### be-b-38

- 요청: 수주 상세 화면에 품목별로 지금까지 실제 출하된 수량과 남은 수량도 보여 주세요.
- 정답: `SalesOrderService.java`, `SalesOrderDto.java`, `ShipmentResultRepository.java`, `ShipmentPlanRepository.java`
- Codex 판정: 불필요 파일 (빼라 ShipmentPlanRepository.java) — 기존 plannedQty는 계획량입니다. 요청한 잔량은 수주상세의 주문량에서 연결된 출하실적 합계를 뺀 값입니다.
- JS 판정: 틀림 (불필요 파일) — 잔량=주문량−출하실적 합계라 SalesOrderService.java:287 plannedQty(ShipmentPlanRepository:31)는 이미 쓰이고 새 계산에 불필요 — 서비스·DTO·ShipmentResultRepository로 충분
- 고친 정답: `SalesOrderService.java`, `SalesOrderDto.java`, `ShipmentResultRepository.java`

### be-b-39

- 요청: 매출현황을 품목별로 골라서 볼 수 있게 품목 조건을 추가해 주세요.
- 정답: `SalesStatusDto.java`, `SalesStatusService.java`
- Codex 판정: 동의 — 검색 DTO와 SalesStatusService의 행·그룹·카운트 경로가 품목 조건의 적용 지점입니다.
- JS 판정: 맞음 — SalesStatusDto.java:33-46 SearchReq에 품목 조건 없음; SalesStatusService 행·그룹·카운트 쿼리에 반영

### be-b-40

- 요청: 부가세 없이 발주한 건인데 매입현황에는 부가세가 붙어 집계됩니다.
- 정답: `PurchaseStatusService.java`, `PurchaseOrder.java`, `PurchaseOrderDetail.java`
- Codex 판정: 동의 — 매입 상세와 그룹 쿼리가 고정 10%를 적용합니다. 기존 발주상세에서 헤더의 과세 여부와 세율을 읽을 수 있습니다.
- JS 판정: 맞음 — PurchaseStatusService.java:41 VAT_RATE·:263 고정 0.1; PurchaseOrder.java:68-73 taxApplyYn·taxRate, 상세→헤더 참조로 적용

### be-b-41

- 요청: 발주 목록에서 품목별로 지금까지 입고된 수량과 아직 안 들어온 수량을 보여 주세요.
- 정답: `PurchaseOrderService.java`, `PurchaseOrderDto.java`, `MaterialInboundRepository.java`
- Codex 판정: 동의 — 발주 응답의 상세에서 주문량을 읽고 MaterialInbound.orderDtlSq로 실제 입고를 집계하면 품목별 미입고량을 계산할 수 있습니다.
- JS 판정: 맞음 — PurchaseOrderService 응답 매핑에 입고량 없음; MaterialInboundRepository에 orderDtlSq별 합계 추가, PurchaseOrderDto 상세 필드 추가

### be-b-42

- 요청: 입고가 이미 들어온 발주를 수정 저장하면 품목이 새로 만들어지면서 입고 내역과 발주 연결이 끊어집니다. 입고된 발주는 수정을 막아 주세요.
- 정답: `PurchaseOrderService.java`, `MaterialInboundRepository.java`
- Codex 판정: 동의 — usedByInbound는 상세 조회에서 이미 쓰입니다. refreshMaster가 기존 상세를 지우기 전에 같은 입고 존재 검사를 적용할 수 있습니다.
- JS 판정: 맞음 — PurchaseOrderService.java:132-145 refreshMaster가 검사 없이 상세 clear; :188-193 usedByInbound·MaterialInboundRepository.java:33 existsByOrderDtlSqIn 재사용

### be-b-43

- 요청: 검사가 이미 끝났거나 분할된 자재 입고 건은 삭제되지 않게 막아 주세요.
- 정답: `MaterialInboundService.java`, `MaterialInspectLotRepository.java`, `MaterialInbound.java`
- Codex 판정: 동의 — 입고 삭제, 검사상태, 분할 LOT을 코드에서 각각 직접 찾을 수 있습니다. 삭제 전에 완료 상태와 자식 LOT을 확인해야 합니다.
- JS 판정: 맞음 — MaterialInboundService.java:266-270 삭제 검사 없음; MaterialInspectLotRepository.java:23,32 분할 LOT 조회, MaterialInbound.inspectStatus 확인

### be-b-44

- 요청: 자재 재고 이력에 입고 건마다 어느 매입처에서 어떤 발주로 들어왔는지도 표시해 주세요.
- 정답: `MaterialInboundService.java`, `MaterialInboundDto.java`, `PurchaseOrderDetailRepository.java`, `CustomerRepository.java`
- Codex 판정: 동의 — 재고 이력은 MaterialInboundService가 구성합니다. 기존 가입고 목록의 발주상세·거래처 일괄 조회를 이용해 발주번호와 매입처명을 채울 수 있습니다.
- JS 판정: 맞음 — MaterialInboundService.java:157-169 재고 이력 생성; :520-528 발주상세·거래처 일괄 조회 패턴(PurchaseOrderDetailRepository·CustomerRepository) 재사용, MaterialInboundDto 이력 응답 필드 추가

### be-b-45

- 요청: 원소재 투입 분석 화면에서 설비 토출 기록을 라인 하나씩이 아니라 여러 라인을 한 번에 골라 조회할 수 있게 해 주세요.
- 정답: `MaterialInputDto.java`, `MaterialInputService.java`, `PlcRawLogRepository.java`
- Codex 판정: 동의 — PlcRawLogRepository가 원소재투입분석용 라인별 토출 조회를 직접 명시합니다. DTO·서비스·쿼리의 단일 라인 조건이 변경 대상입니다.
- JS 판정: 맞음 — PlcRawLogRepository.java:35-38 단일 lineCode 조건; MaterialInputDto 요청·MaterialInputService 조회를 라인 목록으로 변경

### be-b-46

- 요청: 작업을 완료할 때 원료 재고가 모자라면 조용히 넘어가지 말고 어떤 자재가 부족한지 알려 주고 완료를 막아 주세요.
- 정답: `ProductionMaterialInputService.java`, `MaterialStockRepository.java`, `MaterialStock.java`, `ErrorCode.java`
- Codex 판정: 둘 다 (빼라 ErrorCode.java / 넣어라 WorkOrderService.java, WorkResultService.java) — PLC 차감의 부족 예외를 두 완료 경로의 catch에서 호출자에게 전달해야 자재명이 표시됩니다. 기존 STOCK_INSUFFICIENT에 자재명 메시지를 넣을 수 있습니다.
- JS 판정: 틀림 (빠진 파일) — ProductionMaterialInputService.java:327 부족분을 조용히 두는 곳에서 예외를 던져도 WorkOrderService.java:384-391·WorkResultService.java:352-363이 catch로 삼켜 완료가 막히지 않음 — 두 호출부 수정 필요. 부족 판정은 서비스 내 remaining으로 가능해 MaterialStockRepository·MaterialStock은 불필요
- 고친 정답: `ProductionMaterialInputService.java`, `ErrorCode.java`, `WorkOrderService.java`, `WorkResultService.java`

### be-b-47

- 요청: 출하지시를 삭제했는데 해당 출하계획이 계속 지시 완료로 남아 있어 다시 지시를 낼 수 없습니다.
- 정답: `ShipmentService.java`, `ShipmentPlan.java`, `ShipmentOrderDetailRepository.java`
- Codex 판정: 동의 — 출하지시 삭제와 계획별 지시 상세는 요청의 용어로 직접 찾을 수 있습니다. 같은 계획에 지시가 남아 있는지 확인한 뒤 WAIT 복원을 판단해야 합니다.
- JS 판정: 맞음 — ShipmentService.java:615-617 deleteOrder가 계획 상태 미복원; ShipmentPlan.java:121-128에 WAIT 복원 메서드 없음, ShipmentOrderDetailRepository.java:18,24로 지시상세·잔여 확인

### be-b-48

- 요청: 한 출하지시에 묶인 품목이 모두 출하되면 출하지시 상태도 자동으로 출하 완료로 바뀌게 해 주세요.
- 정답: `ShipmentResultService.java`, `ShipmentOrder.java`, `ShipmentOrderStatus.java`, `ShipmentOrderDetail.java`
- Codex 판정: 동의 — 출하지시 헤더 상태, 상세의 출하 판정, 실적 저장 경로를 요청의 용어로 찾을 수 있습니다. 부분 출하가 헤더 완료로 이어지지 않도록 상세 판정을 확인해야 합니다.
- JS 판정: 맞음 — ShipmentResultService.java:105,114 상세만 SHIPPED; ShipmentOrder에 상태 변경 메서드 없음, ShipmentOrderStatus.COMPLETED 존재, ShipmentOrderDetail.isShipped(:102) 사용

### be-b-49

- 요청: 거래명세서의 공급가액과 세액이 이번에 출하한 수량이 아니라 수주 전체 금액으로 찍힙니다.
- 정답: `TradeStatementService.java`, `SalesOrderDetail.java`, `SalesOrder.java`
- Codex 판정: 동의 — applyPricing이 수주상세의 공급가액과 세액을 복사합니다. 실제 실적 수량으로 계산해야 하며 manifest 밖 TradeStatementView는 초기 세액을 10%로 다시 계산합니다.
- JS 판정: 맞음 — TradeStatementService.java:205-217 applyPricing이 수주상세 금액 복사; SalesOrderDetail 단가·SalesOrder 과세여부·세율로 출하수량 기준 재계산

### be-b-50

- 요청: 출하검사에서 합격하지 않은 제품 롤은 출하 스캔 단계에서 출하되지 않게 막아 주세요.
- 정답: `ShipmentResultService.java`, `ShipmentInspectRepository.java`, `ShipmentInspect.java`
- Codex 판정: 동의 — 출하검사 엔티티와 LOT 조회, 스캔 서비스가 요청의 용어로 직접 검색됩니다. scanLot과 실적 저장 양쪽에서 검사 판정을 확인해야 합니다.
- JS 판정: 틀림 (빠진 파일) — ShipmentResultService.java:188-212 스캔 검증에 ShipmentInspectRepository.java:31 findByLotNo 결과의 judgeCode(ShipmentInspect.java:42)가 InspectionResult enum이라 합격 상수 확인에 InspectionResult.java 필요
- 고친 정답: `ShipmentResultService.java`, `ShipmentInspectRepository.java`, `ShipmentInspect.java`, `InspectionResult.java`

### be-c-01

- 요청: 한 번 로그인하면 거의 하루 종일 다시 로그인하지 않아도 되는데, 보안 점검 권고에 따라 로그인 유지 시간을 12시간으로 줄여 주세요.
- 정답: `JwtTokenProvider.java`
- Codex 판정: 동의 — JwtTokenProvider의 TOKEN_TTL_MS가 발급 토큰의 만료 시각을 20시간으로 정한다.
- JS 판정: 맞음 — JwtTokenProvider.java:37 TOKEN_TTL_MS가 20시간이며 발급 만료(65행)를 결정한다. 상수만 바꾸면 된다.

### be-c-02

- 요청: 검사 성적서나 교정 성적서 같은 문서 첨부에 한글 문서 파일도 올릴 수 있게 허용해 주세요.
- 정답: `UploadFileValidator.java`
- Codex 판정: 동의 — 검사 성적서 API는 DOCUMENT를 사용한다. 교정 성적서가 사용하는 화면 공통 허용 목록은 manifest 밖이다.
- JS 판정: 맞음 — UploadFileValidator.java:33-34 DOCUMENT 목록에 hwp를 추가하면 Quality/MaterialInspect/PurchaseOrder 업로드에 적용된다. 교정성적서 FE 검증은 manifest 밖이다.

### be-c-03

- 요청: 시스템 설정에 품질 관리 모듈 사용 여부 항목을 새로 두어서 관리자가 켜고 끌 수 있게 해 주세요.
- 정답: `SystemConfigService.java`
- Codex 판정: 동의 — DEFAULTS가 기본값과 관리자 저장 허용 키를 겸한다. 설정 화면의 고정 항목 목록은 manifest 밖이다.
- JS 판정: 맞음 — SystemConfigService.java:21-34 DEFAULTS가 기본값과 저장 허용 키(isKnownKey)를 겸한다. 설정 화면(SystemConfigPage)은 manifest 밖이다.

### be-c-04

- 요청: 관리자가 목록 전체를 한꺼번에 내려받은 행위도 사용자 활동 이력에 조회 기록으로 남도록 해 주세요.
- 정답: `ActivityLoggingAspect.java`
- Codex 판정: 동의 — ActivityLoggingAspect에서 목록 전체 내보내기 경로를 조회 행위로 분류할 수 있다.
- JS 판정: 맞음 — ActivityLoggingAspect.java:92-122 classify가 POST .../list-all 등 전체 조회를 null로 버린다(활동이력 경로는 38-44행에서 제외). 이 파일만 수정하면 된다.

### be-c-05

- 요청: 제품 이력 추적 화면에서 한 작업이 활동 이력에 품목 정보 메뉴로 잘못 찍힙니다. 이력 추적 메뉴로 따로 기록되게 고쳐 주세요.
- 정답: `UrlMenuRegistry.java`
- Codex 판정: 빠진 파일 (넣어라 ActivityLoggingAspect.java) — LOT 추적 POST 경로의 purchase-detail과 mfg-detail은 현재 상세조회 분류를 통과하지 않아 메뉴 매핑만 추가하면 기록이 생성되지 않는다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — LOT 추적 호출(/api/item/lot-trace/*, lotTraceApi.ts)은 ActivityLoggingAspect.java:101-115 classify에서 어떤 접미어에도 맞지 않아 아예 기록되지 않는다. 품목정보 메뉴로 잘못 찍히는 현상이 이 코드에서 발생하지 않는다.

### be-c-06

- 요청: 직원 목록의 근속연수가 년 단위로만 나오는데, 몇 년 몇 개월까지 보이도록 바꿔 주세요.
- 정답: `StaffDto.java`
- Codex 판정: 동의 — StaffDto.Res가 입사일에서 근속연수를 계산하며 현재 ChronoUnit.YEARS만 사용한다.
- JS 판정: 맞음 — StaffDto.java:169-172 yearsOfServiceOf가 ChronoUnit.YEARS만 써서 "N년"을 만든다. 이 함수만 바꾸면 된다.

### be-c-07

- 요청: 퇴사일을 오늘로 입력하면 당일부터 로그인이 막히는데, 퇴사 당일까지는 접속할 수 있고 다음 날부터 막히도록 해 주세요.
- 정답: `AuthService.java`
- Codex 판정: 동의 — AuthService의 loginBlockReason에서 퇴사일 당일을 차단하며 날짜 비교 변경으로 해결할 수 있다.
- JS 판정: 맞음 — AuthService.java:79-81 !leaveDate.isAfter(today)로 퇴사 당일을 차단한다. 퇴사일 검사는 이곳에만 있다.

### be-c-08

- 요청: 공지사항 관리 목록이 등록 순서와 상관없이 섞여 나옵니다. 최근 등록한 공지가 맨 위에 오도록 고쳐 주세요.
- 정답: `NoticeService.java`
- Codex 판정: 동의 — NoticeService의 findAll 호출에 등록일과 공지 식별자 역순을 지정할 수 있다. 등록일은 날짜 단위다.
- JS 판정: 맞음 — NoticeService.java:50-54 getList가 정렬 없이 findAll()을 호출한다. Sort를 지정하면 된다.

### be-c-09

- 요청: 현장 모니터의 라인 가동 현황이 실제보다 30초쯤 늦게 바뀝니다. 10초 안에 반영되도록 갱신 주기를 줄여 주세요.
- 정답: `DashboardSupport.java`
- Codex 판정: 빠진 파일 (넣어라 LineStatusBoard.tsx) — 서버 TTL과 화면 재조회 주기가 각각 30초다. DashboardSupport 주석에 라인 상태와 30초가 직접 나온다.
- JS 판정: 틀림 (빠진 파일) — 서버 캐시 TTL_REALTIME 30초(DashboardSupport.java:33)뿐 아니라 LineStatusBoard.tsx:21 POLL_PERIOD_MS=30_000도 있다. 화면 재조회 주기를 줄이지 않으면 10초 안에 반영되지 않는다.
- 고친 정답: `DashboardSupport.java`, `LineStatusBoard.tsx`

### be-c-10

- 요청: 공통정보 세부 내용을 수정할 때 띄어쓰기나 영문 대소문자만 다른 값이 중복으로 저장됩니다. 같은 값으로 보고 막아 주세요.
- 정답: `CommonInfoService.java`
- Codex 판정: 동의 — 수정 시 중복 검사는 trim만 적용한다. 같은 서비스에 공백과 대소문자를 정규화하는 함수가 있다.
- JS 판정: 맞음 — CommonInfoService.java:286-297 assertNoDuplicateContent가 trim만 비교한다. 같은 파일 122-124행의 normalize를 쓰면 된다.

### be-c-11

- 요청: 공지사항 관리 화면에서 제목 검색어나 게시 여부를 지정해 조회해도 걸러지지 않고 전체가 그대로 나옵니다.
- 정답: `NoticeService.java`, `NoticeRepository.java`, `NoticeDto.java`
- Codex 판정: 동의 — SearchReq에 키워드와 게시 상태가 이미 있고 NoticeService의 목록 조회가 두 조건을 사용하지 않는다.
- JS 판정: 맞음 — NoticeService.java:50-54가 SearchReq(NoticeDto.java:29-35 keyword·noticeStatus)를 무시하고 findAll한다. 조건 조회는 NoticeRepository에 추가하는 것이 자연스럽다.

### be-c-12

- 요청: 신규 직원 사번이 일련번호만 붙는데, 입사 연도가 앞에 들어간 형식으로 자동 부여되게 바꿔 주세요.
- 정답: `StaffService.java`, `StaffRepository.java`
- Codex 판정: 동의 — StaffService와 StaffRepository가 기존 SW 채번 규칙을 가진다. 실제 저장에도 요청의 joinDate 연도를 반영해야 한다.
- JS 판정: 맞음 — StaffService.java:24-41 getNextStaffNo와 sequenceOf가 "SW-%03d"로 채번하고, StaffRepository.java:58-60 findAllSwStaffNos가 SW-% 패턴으로 조회한다. 두 파일을 함께 바꿔야 한다.

### be-c-13

- 요청: 현장 모니터 고객 클레임 현황의 고객별 순위가 실제 거래처가 아니라 발생 장소 기준으로 묶여 나옵니다. 거래처 기준으로 집계해 주세요.
- 정답: `DashboardQualityService.java`, `Item.java`, `ItemRepository.java`
- Codex 판정: 동의 — Ncr은 발생 장소와 품목을 저장하며 품목에 거래처 ID와 명칭이 있다. 집계에는 최근 10건을 넘어 전체 대상 품목이 필요하다.
- JS 판정: 맞음 — DashboardQualityService.java:379-380이 occurPlace로 고객을 묶는다. Ncr에는 itemSq만 있고 거래처는 Item.customerName(Item.java:55-60)에 있다. 품목 일괄 조회에는 ItemRepository를 쓴다(422-423행).

### be-c-14

- 요청: 다른 제품의 구성품으로 쓰이고 있거나 자체 구성표가 있는 품목은 삭제되지 않게 막고, 사용 중이라는 안내를 보여 주세요.
- 정답: `ItemService.java`, `BomLineRepository.java`, `BomHeaderRepository.java`, `ErrorCode.java`
- Codex 판정: 동의 — 품목 비활성화 전에 구성표 헤더와 구성품 참조를 모두 확인하고 기존 사용 중 오류를 반환할 수 있다.
- JS 판정: 맞음 — ItemService.java:158-165 deleteItemList에 검사가 없다. BomHeaderRepository.existsByProductItemSq(17행)를 쓰고 BomLineRepository에 구성품 존재 조회를 추가한다. 오류 코드는 ErrorCode.COMMON_INFO_IN_USE(29행)를 쓴다.

### be-c-15

- 요청: 사용자 활동 이력 화면에서 접속한 아이피 주소로도 검색할 수 있게 해 주세요.
- 정답: `UserActivityLogDto.java`, `UserActivityLogService.java`, `UserActivityLogRepository.java`
- Codex 판정: 동의 — 활동 이력의 페이지 조회와 전체 내보내기가 검색 DTO와 공통 조건 쿼리를 공유한다.
- JS 판정: 맞음 — UserActivityLogDto SearchReq(25-41행)에 IP 필드가 없다. UserActivityLogService.search/searchAll(134-160행)이 UserActivityLogRepository FILTER(17-25행)로 넘기므로 세 파일 모두 바꿔야 한다. [JS 직접 동의한 표본]

### be-c-16

- 요청: 사용하지 않기로 한 메뉴가 사용자 권한 설정 화면에 계속 나와서 헷갈립니다. 사용 중인 메뉴만 보이게 해 주세요.
- 정답: `UserAuthService.java`, `MenuRepository.java`, `Menu.java`, `UrlMenuRegistry.java`
- Codex 판정: 불필요 파일 (빼라 UrlMenuRegistry.java) — 권한 상세용 조회에 Menu.useYn 조건을 적용하면 된다. 활동 이력의 메뉴 캐시는 별도 호출이다.
- JS 판정: 틀림 (불필요 파일) — 권한 상세(UserAuthService.java:73)에서 Menu.useYn(Menu.java:41-42) 조건으로 조회하면 된다. UrlMenuRegistry(109행)는 별도 활동이력 캐시라 수정하거나 볼 필요가 없다.
- 고친 정답: `UserAuthService.java`, `MenuRepository.java`, `Menu.java`

### be-c-17

- 요청: 품목 목록을 거래처별로 걸러서 볼 수 있게 조회 조건에 거래처를 추가해 주세요.
- 정답: `ItemDto.java`, `ItemService.java`, `ItemRepository.java`
- Codex 판정: 동의 — ItemDto 검색 조건을 ItemService가 전달하고 ItemRepository 쿼리가 처리한다. 품목에 거래처 ID가 이미 있다.
- JS 판정: 맞음 — ItemDto SearchReq(179-194행)·ItemService.getList(52-60행)·ItemRepository.findBySearchCondition(30-43행)에 거래처 조건을 추가해야 한다. Item.customerSq는 이미 있다.

### be-c-18

- 요청: 구성표 번호 앞자리를 제품구분 대신 품목의 계정구분에 따라 붙이도록 규칙을 바꿔 주세요.
- 정답: `BomService.java`, `Item.java`
- Codex 판정: 동의 — BomService는 itemTypeCode를 접두어로 쓴다. 요청에 품목과 계정구분이 명시되어 Item.accountType을 직접 찾을 수 있다.
- JS 판정: 맞음 — BomService.java:97-116 generateBomNo가 itemTypeCode를 접두어로 쓴다. 계정구분은 Item.accountType(Item.java:52-53)이다.

### be-c-19

- 요청: 구성표에서 기존 줄의 구성품을 바꿀 때 이미 들어 있는 구성품으로 바꿔도 막히지 않아 같은 자재가 두 줄로 생깁니다.
- 정답: `BomService.java`, `BomLineRepository.java`
- Codex 판정: 동의 — 신규 구성품만 중복을 검사한다. 수정 경로에는 현재 줄을 제외한 같은 구성표 내 중복 검사가 필요하다.
- JS 판정: 맞음 — BomService.java:70-76 기존 줄 수정 경로에 중복 검사가 없다(신규만 55행). BomLineRepository에 자기 줄을 제외한 존재 조회가 필요하다.

### be-c-20

- 요청: 구성표 조회 화면에서 각 구성품이 원재료인지 부자재인지 계정구분도 함께 보여 주세요.
- 정답: `BomDto.java`, `BomLineRepository.java`, `Item.java`
- Codex 판정: 동의 — 구성품 Item의 accountType을 기존 JPQL 생성자 조회와 BomDto에 추가하면 된다. 계정구분은 코드에 직접 표기돼 있다.
- JS 판정: 맞음 — BomLineRepository.java:21-33 JPQL 생성자 조회와 BomDto.Res에 m.accountType을 추가해야 한다. 필드는 Item.java:52-53에 있다.

### be-c-21

- 요청: 공통정보를 삭제하려다 막힐 때 어떤 항목이 다른 화면에서 쓰이고 있어서 안 되는지 이름을 알려 주세요.
- 정답: `CommonInfoService.java`, `ErrorCode.java`, `GlobalExceptionHandler.java`
- Codex 판정: 동의 — 서비스가 참조 무결성 오류를 항목 단위로 식별하고 항목명을 전달해야 한다. 기존 사용 중 오류와 예외 응답을 재사용할 수 있다.
- JS 판정: 맞음 — CommonInfoService.java:185-191 deleteAllById 이후 FK 위반은 커밋 시점에 GlobalExceptionHandler.java:150-155에서 COMMON_INFO_IN_USE 고정 문구로 응답된다. 항목별로 삭제·flush하고 이름을 담아야 하므로 세 파일이 모두 필요하다.

### be-c-22

- 요청: 공통정보에서 라인구분의 표시 묶음을 바꾸면 현장 모니터 카드에 바로 반영되지 않고 한참 뒤에 바뀝니다. 저장하는 즉시 반영되게 해 주세요.
- 정답: `CommonInfoService.java`, `DashboardSupport.java`
- Codex 판정: 빠진 파일 (넣어라 LineStatusBoard.tsx) — 라인구분과 표시그룹은 DashboardSupport에 직접 나온다. 저장 직후 반영하려면 메모리·Redis 캐시와 화면의 30초 재조회 경로를 함께 처리해야 한다.
- JS 판정: 틀림 (빠진 파일) — 메모리 캐시(DashboardSupport.java:103-110)만 비워도 dashboard:processStatus Redis 캐시(DashboardFactoryService.java:46, 30초)와 LineStatusBoard.tsx:21의 30초 폴링이 남는다. 즉시 반영하려면 두 파일도 바꿔야 한다.
- 고친 정답: `CommonInfoService.java`, `DashboardSupport.java`, `DashboardFactoryService.java`, `LineStatusBoard.tsx`

### be-c-23

- 요청: 공지를 숨김 처리하거나 삭제해도 현장 모니터에 1분 가까이 남아 있습니다. 바로 사라지게 해 주세요.
- 정답: `NoticeService.java`, `DashboardSupport.java`, `DashboardLogisticsService.java`
- Codex 판정: 빠진 파일 (넣어라 NoticeBoard.tsx) — DashboardLogisticsService가 공지 캐시 키를 소유한다. NoticeBoard는 자동 재조회 값이 0이라 서버 캐시만 지우면 열린 화면에 공지가 남는다.
- JS 판정: 맞음 — JS 표본 판정: 공지 캐시 TTL 60초가 원인이고 키오스크 순환이 다시 불러오므로 서버 캐시 삭제로 해소된다. [JS 직접 동의한 표본]

### be-c-24

- 요청: 직원 정보 조회에서 국적으로도 걸러 볼 수 있게 해 주세요. 외국인 근로자 관리에 필요합니다.
- 정답: `StaffDto.java`, `StaffService.java`, `StaffRepository.java`, `UserAuthService.java`
- Codex 판정: 동의 — 국적 조건을 직원 검색에 전달해야 한다. 사용자 권한 서비스도 같은 저장소 검색 메서드를 호출한다.
- JS 판정: 맞음 — 국적 조건을 StaffDto SearchReq·StaffService.getList(44-54행)·StaffRepository.findBySearchCondition(37-56행)에 추가해야 한다. UserAuthService.java:43이 같은 메서드를 위치 인자로 호출하므로 함께 바꿔야 한다.

### be-c-25

- 요청: 로그인에 실패하면 아이디가 없는지 비밀번호가 틀렸는지 구분해서 알려 주고 있는데, 보안 지적에 따라 같은 안내 문구로 통일해 주세요.
- 정답: `AuthService.java`, `GlobalExceptionHandler.java`
- Codex 판정: 동의 — 두 실패가 같은 오류 코드를 쓰지만 상세 문구가 다르고 GlobalExceptionHandler가 그 문구를 응답에 담는다.
- JS 판정: 맞음 — AuthService.java:38,44가 같은 AUTH_UNAUTHORIZED에 서로 다른 상세 문구를 넣고, GlobalExceptionHandler.java:43-52가 detailMessage를 응답에 싣는다.

### be-c-26

- 요청: 다른 기기에서 같은 계정으로 접속해 밀려난 경우도 로그아웃 이력에 별도 사유로 남겨 주세요.
- 정답: `AuthDto.java`, `AuthService.java`, `ActivityActionType.java`
- Codex 판정: 요청 모호 — 로그아웃 요청 사유와 이력 코드는 직접 검색된다. 현재 JWT에는 다른 기기 로그인으로 기존 접속을 종료하는 경로가 없어 사유의 발생 주체가 불명확하다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — JWT가 stateless라 다른 기기 로그인으로 기존 세션을 끊는 경로가 없다(AuthService.java:96-120). 로그아웃 사유도 MANUAL/SESSION_TIMEOUT/TOKEN_EXPIRED뿐이다(AuthDto.java:37). 밀려나는 상황 자체가 발생하지 않는다.

### be-c-27

- 요청: 검사 기준서 사진 등록 칸에는 이미지와 피디에프 외에 엑셀·워드 문서도 올릴 수 있게 해 주세요.
- 정답: `ImageUploadController.java`, `UploadFileValidator.java`
- Codex 판정: 동의 — inspect-std 업로드는 IMAGE_PDF를 고정 사용하며 DOCUMENT에 엑셀·워드가 있다. 화면의 파일 선택과 MIME 변환 코드는 manifest 밖이다.
- JS 판정: 맞음 — ImageUploadController.java:57이 모든 도메인(inspect-std 포함)에 IMAGE_PDF를 적용한다. 엑셀·워드가 있는 UploadFileValidator.DOCUMENT(33-34행)를 도메인별로 골라야 한다.

### be-c-28

- 요청: 첨부 사진 삭제나 내려받기 때 경로를 조작하면 업로드 폴더 밖의 파일까지 접근될 수 있다는 점검 결과가 나왔습니다. 업로드 폴더 안의 파일만 다루도록 막아 주세요.
- 정답: `ImageUploadController.java`, `WebMvcConfig.java`
- Codex 판정: 불필요 파일 (빼라 WebMvcConfig.java) — 삭제와 다운로드의 경로 검증은 ImageUploadController가 소유한다. WebMvcConfig는 별도 정적 리소스 매핑을 구성한다.
- JS 판정: 틀림 (불필요 파일) — 취약점은 ImageUploadController.java:81-85,98-101에 있다. ".."만 검사하고 resolve한 절대경로를 막지 않는다. WebMvcConfig는 /files 정적 매핑이라 수정하거나 볼 필요가 없다.
- 고친 정답: `ImageUploadController.java`

### be-c-29

- 요청: 사진 경로 복구 작업을 실행하면 끝났다는 말만 나오는데, 분야별로 몇 건이 복구됐는지 결과를 함께 보여 주세요.
- 정답: `AdminMigrationController.java`, `UploadReconcileService.java`
- Codex 판정: 동의 — 서비스가 도메인별 갱신 행 수를 계산하며 컨트롤러는 완료 문구만 반환한다.
- JS 판정: 맞음 — AdminMigrationController.java:34-38이 완료 문구만 반환한다. UploadReconcileService.reconcileAll(74-96행)은 도메인별 갱신 수를 합산만 하고 void로 반환한다.

### be-c-30

- 요청: 공장현황 모니터에서 최근 30일 안에 작업지시가 없으면 작업 없음으로 표시하는데, 기준을 최근 7일로 줄여 주세요.
- 정답: `DashboardFactoryService.java`, `LineStatusBoard.tsx`
- Codex 판정: 동의 — 서버가 30일 전을 작업지시 조회 시작일로 쓰고 LineStatusBoard에도 30일 안내가 있다.
- JS 판정: 맞음 — DashboardFactoryService.java:53 to.minusDays(30)이 기간을 정하고 LineStatusBoard.tsx:83에 "최근 30일" 안내가 있다.

### be-c-31

- 요청: 자재 입고 추이 집계에 포함할 계정구분을 프로그램에 고정하지 말고 공통정보에서 지정한 값을 따르도록 바꿔 주세요.
- 정답: `DashboardLogisticsService.java`, `CommonDetailRepository.java`, `ItemRepository.java`
- Codex 판정: 동의 — 자재 집계, 공통정보 조회, 품목 계정구분 검색 모두 요청의 용어로 직접 찾을 수 있다.
- JS 판정: 맞음 — DashboardLogisticsService.java:106이 고정 MATERIAL_ACCOUNT_TYPES로 ItemRepository.findItemSqsByAccountTypes(62-63행)를 호출한다. 공통정보는 CommonDetailRepository로 읽어야 한다.

### be-c-32

- 요청: 설비 신뢰성 현황의 전체 설비 수에 이미 폐기한 설비까지 포함되어 지표가 낮게 나옵니다.
- 정답: `DashboardQualityService.java`, `FacilityRepository.java`, `Facility.java`
- Codex 판정: 동의 — 신뢰성 집계는 전체 행을 센다. Facility와 FacilityRepository에 폐기 관련 필드와 검색 기준이 직접 드러난다.
- JS 판정: 맞음 — DashboardQualityService.java:58이 facilityRepository.count()로 폐기 설비까지 센다. 폐기 판정은 Facility.disposeDate·isDisposed(Facility.java:70,88-90)이고 건수 조회는 FacilityRepository에 추가한다.

### be-c-33

- 요청: 사용자 계정의 사용 여부를 켜고 끈 기록이 활동 이력에 남지 않습니다.
- 정답: `ActivityLoggingAspect.java`, `UserAuthController.java`
- Codex 판정: 동의 — UserAuthController의 POST /use-status는 현재 분류 규칙에 없으므로 수정 행위로 지정해야 한다.
- JS 판정: 맞음 — UserAuthController.java:58 POST /use-status가 ActivityLoggingAspect.java:101-115 규칙에 맞지 않아 기록되지 않는다. 경로 확인과 규칙 추가가 필요하다.

### be-c-34

- 요청: 직원 등록 중에 공통정보에 없는 값을 즉석으로 입력하면 바로 쓰이는데, 관리자가 승인하기 전까지는 사용 안 함 상태로 들어가게 해 주세요.
- 정답: `CommonInfoService.java`, `CommonValue.java`, `CommonInfoDto.java`, `CommonDetailRepository.java`
- Codex 판정: 동의 — 현재 사용 여부는 세부항목 단위다. 값 단위 승인 상태를 관리 조회와 선택용 조회에 반영해야 하며 즉석 선택 UI는 manifest 밖이다.
- JS 판정: 맞음 — findOrCreateValue(CommonInfoService.java:83-119)가 즉시 사용 가능한 값을 만든다. 사용 여부는 CommonDetail 단위뿐이라 CommonValue·CommonInfoDto·목록 조회(CommonDetailRepository)에 값 단위 사용 여부를 추가해야 한다.

### be-c-35

- 요청: 품번을 바꾼 품목은 서버를 다시 켜고 나면 등록해 둔 품목 사진이 사라집니다.
- 정답: `ItemService.java`, `UploadReconcileService.java`, `ItemRepository.java`, `ImageUploadController.java`
- Codex 판정: 불필요 파일 (빼라 ItemRepository.java) — ItemService가 품번과 이미지 JSON을 같은 엔티티에서 수정한다. 기동 복구는 새 품번으로 옛 폴더를 찾지 못하며 유효한 이미지 JSON을 지우지는 않는다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 품번을 바꿔도 img_paths JSON은 옛 폴더의 유효한 경로를 그대로 가진다. 기동 복구는 needsRewrite(UploadReconcileService.java:175-189)가 유효한 JSON을 덮어쓰지 않고 옛 폴더는 매칭되지 않아 건너뛴다(149-152행). 사진이 사라지지 않는다.

### be-c-36

- 요청: 품목 등록·수정 때 적정재고와 별도로 최적 재고 수량도 입력해서 저장할 수 있게 해 주세요.
- 정답: `ItemDto.java`, `ItemService.java`, `Item.java`
- Codex 판정: 동의 — 최적재고는 엔티티와 응답에 이미 있다. 저장 요청과 신규·수정 경로에 값을 연결해야 한다.
- JS 판정: 맞음 — optimalStock은 Item.java:94-95·ItemDto.Res에 있다. SaveReq(237-303행), ItemService.toEntity(97-121행)·updateInfo 호출(141-146행), Item.updateInfo(128-153행)에는 없어 세 파일을 바꿔야 한다.

### be-c-37

- 요청: 직원 연락처가 형식이 제각각으로 저장되니 휴대전화 번호 형식이 아니면 저장되지 않게 해 주세요.
- 정답: `StaffDto.java`, `GlobalExceptionHandler.java`
- Codex 판정: 동의 — SaveReq의 연락처 패턴은 숫자와 하이픈만 검사하고 UpdateReq도 이를 상속한다. 기존 예외 처리기가 일괄 검증 결과를 반환한다.
- JS 판정: 맞음 — StaffDto.java:70 @Pattern이 숫자·하이픈만 검사하고 UpdateReq가 이를 상속한다. 검증 실패는 GlobalExceptionHandler.java:82-93이 응답한다.

### be-c-38

- 요청: 사용자 활동 이력 화면에서 페이지를 넘길 때마다 느립니다. 전체 건수 계산은 잠시 재사용하고 목록과 동시에 조회하게 해 주세요.
- 정답: `UserActivityLogService.java`, `PagedQueryExecutor.java`, `UserActivityLogRepository.java`
- Codex 판정: 동의 — PagedQueryExecutor에 목록·건수 병렬 실행과 Redis 건수 캐시가 직접 표기돼 있다. 이력 조회에서 행과 건수 쿼리를 분리해야 한다.
- JS 판정: 맞음 — UserActivityLogService.search(134-149행)가 Page 쿼리로 count를 매번 순차 실행한다. PagedQueryExecutor(50-71행)의 병렬·건수 캐시를 쓰려면 Repository에 count 쿼리를 분리해야 한다.

### be-c-39

- 요청: 관제 모니터 여러 대가 동시에 켜지면 화면이 늦게 뜹니다. 집계 작업을 동시에 더 많이 처리할 수 있게 늘려 주세요.
- 정답: `AsyncConfig.java`, `DashboardFactoryService.java`, `DashboardLogisticsService.java`
- Codex 판정: 동의 — AsyncConfig가 집계 전용 풀을 설정하며 공장·물류 서비스에서 해당 실행기를 소비하는 집계를 확인할 수 있다.
- JS 판정: 틀림 (불필요 파일) — 집계 동시성은 AsyncConfig.java:20-31의 dashboardQueryExecutor 풀 크기가 정한다. Factory·Logistics 서비스는 주입받아 쓰기만 하므로 수정하거나 볼 필요가 없다.
- 고친 정답: `AsyncConfig.java`

### be-c-40

- 요청: 처음 설치할 때 만들어지는 기본 관리자 계정에 모든 메뉴의 등록·조회·수정·삭제 권한이 미리 부여되게 해 주세요.
- 정답: `DataInitializer.java`, `MenuRepository.java`, `StaffMenuAuthRepository.java`, `StaffMenuAuth.java`
- Codex 판정: 동의 — 기본 관리자 시드와 메뉴별 CRUD 권한 엔티티·저장소는 요청의 용어로 직접 찾을 수 있다.
- JS 판정: 맞음 — DataInitializer.java:30-39가 관리자만 시딩한다. 전체 메뉴(MenuRepository)로 StaffMenuAuth 행을 만들어 StaffMenuAuthRepository로 저장해야 한다.

### be-c-41

- 요청: 로그인 비밀번호를 다섯 번 연속 틀리면 계정을 잠그고, 관리자가 사용 여부를 다시 켜면 잠금이 풀리게 해 주세요.
- 정답: `AuthService.java`, `Staff.java`, `ErrorCode.java`, `UserAuthService.java`, `UserActivityLogService.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 기존 계정 비활성 오류를 쓸 수 있다. 실패 횟수와 잠금 상태는 인증 실패 예외에도 커밋돼야 한다.
- JS 판정: 맞음 — AuthService.login(31-67행)에 실패 횟수가 없고 Staff에 필드가 없다(Staff.java:82-94). 재활성화는 UserAuthService.updateUseStatus(186-191행)에서 처리한다. 잠금 오류는 ErrorCode에서 고르고(35행), 실패 기록은 UserActivityLogService 트랜잭션 방식을 확인한다.

### be-c-42

- 요청: 일반 사용자가 관리자에게 요청하지 않고도 자기 비밀번호를 현재 비밀번호 확인 후 직접 바꿀 수 있게 해 주세요.
- 정답: `UserAuthController.java`, `UserAuthDto.java`, `UserAuthService.java`, `Staff.java`, `StaffRepository.java`, `SecurityConfig.java`
- Codex 판정: 동의 — 사용자 서비스가 인증 주체 확인과 비밀번호 인코더를 이미 사용한다. 본인 변경 진입점에서 현재 비밀번호를 검증해야 한다.
- JS 판정: 맞음 — UserAuthController의 /save는 ADMIN 전용이라(47-54행) 본인용 진입점·DTO·서비스가 필요하다. Staff.updateAccount(126-130행), StaffRepository.findFirstByUserId(29행)를 쓰고 SecurityConfig.java:53-70에서 인코더와 접근 규칙을 확인한다.

### be-c-43

- 요청: 중요 공지를 따로 지정할 수 있게 하고, 현장 모니터 공지 화면에서는 중요 공지가 항상 맨 위에 강조되어 보이게 해 주세요.
- 정답: `Notice.java`, `NoticeDto.java`, `NoticeService.java`, `NoticeRepository.java`, `DashboardLogisticsService.java`, `DashboardDto.java`, `dashboardClient.ts`, `NoticeBoard.tsx`
- Codex 판정: 동의 — 중요 여부의 저장, 게시 공지 우선 정렬, 모니터 응답과 강조 표시에 필요한 파일을 공지 용어로 직접 찾을 수 있다.
- JS 판정: 맞음 — Notice 엔티티·DTO·서비스에 중요 여부가 없다. 모니터 공지는 NoticeRepository 정렬(16행)→DashboardLogisticsService.computeActiveNotices(349-355행)→DashboardDto→dashboardClient.ts→NoticeBoard.tsx로 흐르므로 모두 바꿔야 한다.

### be-c-44

- 요청: 공장현황 모니터의 라인 카드에 지금 작업 중인 지시의 목표 수량과 달성률도 함께 보여 주세요.
- 정답: `DashboardFactoryService.java`, `DashboardDto.java`, `WorkOrder.java`, `dashboardClient.ts`, `LineStatusBoard.tsx`
- Codex 판정: 동의 — WorkOrder.targetQty와 라인 현황의 양품 수량이 이미 있다. 목표 수량과 달성률 표기도 직접 검색된다.
- JS 판정: 맞음 — 라인 카드는 DashboardFactoryService.computeProcessStatus(49-130행)→ProcessStatusRes→dashboardClient.ts→LineStatusBoard.tsx(95-124행)로 그려진다. 목표 수량은 WorkOrder.targetQty다.

### be-c-45

- 요청: 직원 정보에서 퇴사일이 지난 직원은 로그인 계정 사용을 자동으로 끄고 메뉴 권한도 회수되게 해 주세요.
- 정답: `StaffService.java`, `Staff.java`, `StaffMenuAuthRepository.java`, `AuthService.java`, `StaffDto.java`
- Codex 판정: 동의 — 퇴사일·계정 사용·권한 삭제 경로는 직접 찾을 수 있다. 직원 수정 시점 외에 미리 등록한 퇴사일이 경과하는 시점도 처리해야 한다.
- JS 판정: 맞음 — 퇴사 판정은 AuthService.java:79-81이고 계정 사용은 Staff.updateUseGb(133-135행), 권한 일괄 삭제는 StaffMenuAuthRepository.deleteByStaffSqIn(20행)이다. 처리 진입점은 StaffService다(퇴사일 경과 시점 처리는 새 스케줄러가 필요할 수 있다).

### be-c-46

- 요청: 공통정보에서 제품구분 명칭을 고치면 기존 품목에는 옛 이름이 남아, 그 품목으로 새 구성표를 만들면 번호 앞자리가 기타로 붙습니다.
- 정답: `CommonInfoService.java`, `CommonDetail.java`, `ItemRepository.java`, `Item.java`, `ItemService.java`, `BomService.java`
- Codex 판정: 동의 — BOM은 저장된 itemTypeCode를 사용한다. 공통정보 이름 변경에 따른 품목명 동기화와 기존 누락 코드 보정을 확인해야 한다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — BOM 접두어는 품목에 저장된 itemTypeCode를 쓴다(BomService.java:101). 공통정보 명칭을 바꿔도 detailCode와 품목의 itemTypeCode는 그대로라 기타(ETC)가 붙지 않는다.

### be-c-47

- 요청: 현장 모니터의 고객 클레임 현황을 연간 전체뿐 아니라 특정 월만 골라서 볼 수 있게 해 주세요.
- 정답: `DashboardController.java`, `DashboardService.java`, `DashboardQualityService.java`, `dashboardClient.ts`, `MiscBoards.tsx`
- Codex 판정: 동의 — 고객 클레임 조회가 연도만 받는 지점과 화면 호출부를 직접 찾을 수 있다. 월 조건을 조회 범위와 캐시 키에 반영해야 한다.
- JS 판정: 맞음 — 고객 클레임은 연도만 받는다: DashboardController.java:102-106→DashboardService.java:54-55→DashboardQualityService.java:352-359(캐시 키 포함), dashboardClient.ts:417, MiscBoards.tsx:359-360. 모두 바꿔야 한다.

### be-c-48

- 요청: 중량 편차 허용 기준과 로스율 이상 기준을 화면 주소에 매번 넣지 말고 관리자 시스템 설정에서 정해 두면 그 값이 기본으로 쓰이게 해 주세요.
- 정답: `DashboardQualityService.java`, `DashboardKpiService.java`, `SystemConfigService.java`, `DashboardController.java`, `SystemConfigController.java`
- Codex 판정: 빠진 파일 (넣어라 WeightDeviationBoard.tsx, ThroughputBoard.tsx) — 중량 편차와 로스율 화면이 초기 임계값을 명시해 전송한다. 기본 조회에서 두 값의 전송을 생략해야 시스템 설정값이 적용된다.
- JS 판정: 틀림 (빠진 파일) — WeightDeviationBoard.tsx:34-39와 ThroughputBoard.tsx:88,116-117이 임계값을 항상 보내므로 서버 기본값이 쓰이지 않는다. 두 화면도 바꿔야 한다. SystemConfigController는 서비스 화이트리스트를 그대로 쓰므로 필요 없다.
- 고친 정답: `DashboardQualityService.java`, `DashboardKpiService.java`, `SystemConfigService.java`, `DashboardController.java`, `WeightDeviationBoard.tsx`, `ThroughputBoard.tsx`

### be-c-49

- 요청: 직원 정보 목록을 지금 걸어 둔 조회 조건 그대로 엑셀 파일로 내려받을 수 있게 해 주세요.
- 정답: `StaffController.java`, `StaffService.java`, `StaffDto.java`, `StaffRepository.java`, `ExcelStreamWriter.java`, `ExcelColumn.java`
- Codex 판정: 동의 — 직원 조건 조회 결과를 재사용하고 기존 엑셀 작성기와 열 정의를 연결하면 된다. 두 유틸리티는 엑셀 용어로 직접 검색된다.
- JS 판정: 맞음 — StaffController(35-39행)·StaffService.getList(44-54행)의 조건 조회를 재사용하고 ExcelStreamWriter·ExcelColumn으로 엑셀을 쓰는 진입점을 추가한다. 열은 StaffDto.Res 필드다.

### be-c-50

- 요청: 사용자 권한 설정에서 상위 메뉴에 권한을 주면 그 아래 하위 메뉴들에도 같은 권한이 한꺼번에 적용되게 해 주세요.
- 정답: `UserAuthService.java`, `Menu.java`, `MenuRepository.java`, `StaffMenuAuth.java`, `StaffMenuAuthRepository.java`, `UserAuthDto.java`
- Codex 판정: 불필요 파일 (빼라 UserAuthDto.java) — 기존 권한 목록과 메뉴의 parentMenuSq로 자동 전파할 수 있다. 요청에 하위 적용을 선택하는 별도 옵션은 없다.
- JS 판정: 틀림 (불필요 파일) — 전파는 UserAuthService.saveUserAuth(147-180행)에서 Menu.parentMenuSq(Menu.java:34-35)로 처리한다. 요청에 하위 적용 옵션이 없으므로 UserAuthDto는 바꿀 필요가 없다.
- 고친 정답: `UserAuthService.java`, `Menu.java`, `MenuRepository.java`, `StaffMenuAuth.java`, `StaffMenuAuthRepository.java`

### be-d-01

- 요청: 출하성적서를 다시 불러올 때 롤마다 좌·중·우 세 곳에서 잰 중량의 평균값도 함께 보여 주세요.
- 정답: `ShipmentReportService.java`, `ShipmentReportDto.java`, `ShipmentReportItem.java`
- Codex 판정: 동의 — 행 응답은 세 원값만 내려주며, ShipmentReportItem에 요청과 같은 좌·중·우 평균 계산이 있다.
- JS 판정: 맞음 — ShipmentReportService.toItemRes(273-285)가 좌·중·우 원값만 채우고 ItemRes(ShipmentReportDto 101-112)에 평균 칸이 없으며, ShipmentReportItem.getWeightAverage(95-105)를 재사용해야 함

### be-d-02

- 요청: 출하성적서를 새로 작성할 때 출하지시의 거래처명이 미리 채워지고, 저장한 뒤 다시 열어도 거래처명이 그대로 남게 해 주세요.
- 정답: `ShipmentReportService.java`, `ShipmentReportDto.java`, `ShipmentReport.java`, `ShipmentOrderDetail.java`
- Codex 판정: 동의 — 출하지시 상세의 customerName을 초기화·저장·조회에 연결해야 하며, 컬럼 추가에 필요한 mes_db/schema.sql은 manifest 밖에 있다.
- JS 판정: 맞음 — getInitData/applyHeader(ShipmentReportService 136-172)와 toEntity/toRes에 거래처명이 없고, ShipmentReport 헤더 컬럼 추가 필요, 원천은 ShipmentOrderDetail.customerName(56)

### be-d-03

- 요청: 거래명세서를 새로 작성할 때 인수자 칸에 해당 거래처의 담당자 이름이 기본으로 채워지게 해 주세요.
- 정답: `TradeStatementService.java`, `TradeStatementDto.java`, `Customer.java`
- Codex 판정: 동의 — fillBuyer가 이미 거래처를 읽으며, Customer의 담당자명 chargerName을 초기 응답의 receiverName에 채우면 된다.
- JS 판정: 맞음 — TradeStatementService.fillBuyer(158-168)가 거래처를 이미 읽으나 InitRes(TradeStatementDto 135-143)에 인수자 칸이 없고 담당자명은 Customer.chargerName(58-59)

### be-d-04

- 요청: 종품까지 끝난 자주검사에서 초품 값을 고쳐 다시 저장하면 진행 상태가 초품 단계로 되돌아가 완료 표시가 사라집니다.
- 정답: `ProcessInspectResultService.java`
- Codex 판정: 동의 — rebuildWithFirstVal이 종품 값과 판정을 복사하면서 inspectPhase를 FIRST로 덮어쓴다.
- JS 판정: 맞음 — ProcessInspectResultService.rebuildWithFirstVal(297-319)이 종품값을 복사하면서 inspectPhase를 PHASE_FIRST로 덮어써 완료 상태가 사라짐

### be-d-05

- 요청: 생산계획을 확정 처리할 수 있게 하고, 확정된 계획은 더 이상 수정하거나 삭제할 수 없게 해 주세요.
- 정답: `ProductionController.java`, `ProductionService.java`, `ProductionDto.java`, `ProductionPlan.java`, `ErrorCode.java`
- Codex 판정: 동의 — ProductionPlan에는 확정 여부 조회가 있으며, 확정 진입점과 상태 전이, 수정·삭제 가드가 필요하다.
- JS 판정: 맞음 — ProductionController에 확정 진입점이 없고 ProductionService.updatePlan/deletePlanList(413-447)에 확정 검사가 없음, ProductionPlan.isConfirmed(147)만 있고 확정 전이 메서드 없음, 거부 코드는 ErrorCode에서 선택

### be-d-06

- 요청: 작업지시 상세 로트 줄마다 적어 둔 비고가 저장 후 다시 조회하면 보이지 않습니다.
- 정답: `WorkOrderService.java`, `WorkOrderDto.java`
- Codex 판정: 동의 — 작업지시 상세의 remark는 저장되며, DetailRes와 toDetailRes에 해당 필드와 매핑이 빠져 있다.
- JS 판정: 맞음 — rebuildDetails가 상세 remark를 저장(WorkOrderService 268-276)하나 toDetailRes(180-195)와 WorkOrderDto.DetailRes(73-84)에 비고가 없음

### be-d-07

- 요청: 출하성적서를 저장할 때 측정 기간의 시작일이 종료일보다 늦으면 저장되지 않게 막아 주세요.
- 정답: `ShipmentReportService.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — ShipmentReportService.save의 날짜 비교로 막을 수 있으며, 기존 전역 처리기가 IllegalArgumentException을 400으로 변환한다.
- JS 판정: 맞음 — ShipmentReportService.save(83-94)에 기간 검증이 없고 이 서비스는 ErrorCode를 쓰지 않아 COMMON_INVALID_PARAMETER 등 코드 선택에 ErrorCode 열람 필요

### be-d-08

- 요청: 태블릿 재고실사 목록을 페이지로 넘겨 볼 때 품번 순서 대신 창고 위치 순서대로 나오게 해 주세요.
- 정답: `InventoryAuditTargetQueryRepository.java`
- Codex 판정: 동의 — 태블릿 페이지 쿼리는 LIMIT 전에 품번으로 정렬하며, 같은 쿼리에 창고·보관 위치 컬럼이 있다.
- JS 판정: 맞음 — 태블릿 페이징 쿼리 정렬이 InventoryAuditTargetQueryRepository 75행 ORDER BY item_code 이며 같은 쿼리에 warehouse_loc/storage_loc 컬럼이 있음

### be-d-09

- 요청: 생산계획을 골라 작업지시를 내면 그 계획이 확정 상태로 바뀌고, 이미 확정된 계획으로는 작업지시를 다시 낼 수 없게 해 주세요.
- 정답: `WorkOrderDto.java`, `WorkOrderService.java`, `ProductionPlanRepository.java`, `ProductionPlan.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 작업지시 저장에 계획 확정과 중복 방지를 원자적으로 적용해야 하며, 거부 응답은 같은 서비스의 COMMON_BAD_REQUEST 패턴을 재사용할 수 있다.
- JS 판정: 맞음 — WorkOrderService.createWorkOrder(232-254)에 계획 연결·확정 처리가 없고 SaveReq에 planSq 없음, ProductionPlanRepository 주입과 ProductionPlan 확정 전이(isConfirmed 147) 필요, 거부 코드는 ErrorCode에서 선택

### be-d-10

- 요청: 작업지시 목록에서 지시마다 지금까지 등록된 생산·양품·불량 수량과 자주검사가 끝났는지 여부를 함께 보여 주세요.
- 정답: `WorkOrderService.java`, `WorkOrderDto.java`, `ProductionWorkResultRepository.java`, `WorkResult.java`, `ProcessInspectResultRepository.java`, `ProcessInspectResult.java`
- Codex 판정: 동의 — 두 저장소의 작업지시 PK 일괄 조회로 실적과 검사 상태를 조립할 수 있으며, 캐시된 목록에서도 최신값을 보장해야 한다.
- JS 판정: 맞음 — WorkOrderService.toRes(131-178)에 실적·검사 정보가 없음, ProductionWorkResultRepository.findByWorkOrderSqIn·WorkResult.total*Qty(70-77)·ProcessInspectResultRepository.findByWorkOrderSqIn·ProcessInspectResult.isCompleted 사용

### be-d-11

- 요청: 롤 단위 제품 불량 현황에서 품번이나 품명을 넣고 조회해도 해당 품목으로 걸러지지 않고 전체가 나옵니다.
- 정답: `WorkResultService.java`, `ProductionWorkResultDetailRepository.java`
- Codex 판정: 동의 — 검색 DTO에 품번·품명이 있으며, 제품 불량 서비스의 findDefects 호출과 저장소 쿼리에 두 조건이 빠져 있다.
- JS 판정: 맞음 — WorkResultService.getDefectStatus(686-690)가 품번·품명을 넘기지 않고 ProductionWorkResultDetailRepository.findDefects(96-110)에 품목 조건이 없음(SearchReq에는 itemCode/itemName 존재)

### be-d-12

- 요청: 롤 단위 제품 불량 현황에 각 롤이 생산된 작업일자와 라인도 함께 보여 주세요.
- 정답: `WorkResultService.java`, `WorkResultDto.java`, `WorkResultDetail.java`, `WorkResult.java`
- Codex 판정: 동의 — 롤 상세가 참조하는 WorkResult 헤더에 작업일자와 라인명이 있으며, DetailRes와 응답 변환에 추가해야 한다.
- JS 판정: 맞음 — mapToDetailRes(WorkResultService 771-787)와 WorkResultDto.DetailRes에 작업일자·라인이 없고 WorkResultDetail.workResult(43-45)→WorkResult workDate/lineName 경유 필요

### be-d-13

- 요청: 작업별 원료 투입 기록을 조회할 때 등록된 순서대로 정렬되어 나오게 해 주세요.
- 정답: `MaterialInputRecordRepository.java`
- Codex 판정: 동의 — 원료투입 목록은 findByWorkOrderSq의 순서를 그대로 쓰며, 이 쿼리에 등록 순 정렬이 없다.
- JS 판정: 맞음 — 원료투입 조회 getInputRecords가 MaterialInputRecordRepository.findByWorkOrderSq(33-38) 순서를 그대로 쓰며 ORDER BY가 없음

### be-d-14

- 요청: 원소재 투입 실적을 저장해도 실측 총중량과 목표 대비 오차율이 비어 있습니다. 시간대별 사용량 합계로 채우고 목록에도 오차율이 나오게 해 주세요.
- 정답: `MaterialInputService.java`, `MaterialInputDto.java`, `MaterialInputDetail.java`, `MaterialInput.java`
- Codex 판정: 동의 — saveData는 상세별 사용량 합계를 만들고 헤더의 총실측중량·오차율을 비워 두며, RawRes에도 오차율이 없다.
- JS 판정: 맞음 — MaterialInputService.saveData(459-475)가 totalActualWeight/errorRate를 비워 두고 RawRes(MaterialInputDto 164-177)에 오차율 없음, MaterialInputDetail.sumUsage(66)·MaterialInput.errorRate(70) 사용

### be-d-15

- 요청: 자재 재고 행을 삭제할 때도 입출고 이력에 삭제 기록이 남도록 해 주세요.
- 정답: `MaterialStockService.java`, `MaterialStockHistory.java`
- Codex 판정: 동의 — 삭제는 deleteAllById만 호출하며, 기존 수불 이력 빌더로 삭제 전 수량과 차감량, 삭제 후 0을 기록할 수 있다.
- JS 판정: 맞음 — MaterialStockService.deleteStockList(145-152)가 deleteAllById만 호출해 이력이 없음, MaterialStockHistory 빌더 필드로 삭제 이력 기록

### be-d-16

- 요청: 자재 재고 현황의 부족 여부를 현재고가 아니라 예약분을 뺀 가용 수량 기준으로 판정해 주세요.
- 정답: `MaterialStockService.java`
- Codex 판정: 둘 다 (빼라 MaterialStockService.java / 넣어라 MaterialInboundService.java) — 자재재고현황 화면은 /inventory-list-paged를 호출하므로 MaterialInboundService의 품목별 부족 판정에 예약량을 반영해야 한다.
- JS 판정: 맞음 — StockController /list("자재 재고 현황 목록 조회")→MaterialStockService.mapToRes 208행이 currentQty로 SHORT 판정, 같은 곳에 availableQty(182) 있음

### be-d-17

- 요청: 자재 재고의 입출고 이력을 시작일과 종료일을 정해서 그 기간 것만 볼 수 있게 해 주세요.
- 정답: `StockController.java`, `MaterialStockDto.java`, `MaterialStockService.java`, `MaterialStockHistoryRepository.java`, `MaterialStockHistory.java`
- Codex 판정: 둘 다 (빼라 StockController.java, MaterialStockDto.java, MaterialStockService.java, MaterialStockHistoryRepository.java, MaterialStockHistory.java / 넣어라 MaterialInboundDto.java, MaterialInboundService.java) — 현재 화면의 입출고 이력은 품목별 /inventory-history-paged를 쓰며, 기간 필터는 누적잔량 계산 후 페이징 전에 적용해야 한다.
- JS 판정: 맞음 — StockController /history/list(48-53)가 stockSq만 넘기고 MaterialStockHistoryRepository.findByStockSqOrderByRegDtDesc(17)에 기간 조건이 없음, SearchReq에 기간 칸 없음, regDt는 MaterialStockHistory 필드

### be-d-18

- 요청: 재고실사 차이 목록에서 측정값과 시스템 재고 차이가 0.01 미만인 건은 차이가 없는 것으로 보고 빼 주세요.
- 정답: `InventoryAuditRepository.java`
- Codex 판정: 동의 — findAllWithDiff는 0만 제외하므로 차이 절댓값이 0.01 이상인 행을 남기는 조건이 필요하다.
- JS 판정: 맞음 — InventoryAuditRepository.findAllWithDiff(30-39)가 diffQty <> 0 조건만 있어 0.01 미만 차이도 포함됨

### be-d-19

- 요청: 검사기준서에 개정 이력을 새로 추가할 때 차수를 비워 두면 마지막 차수 다음 번호가 자동으로 붙게 해 주세요.
- 정답: `InspectStandardService.java`, `InspectRevision.java`, `InspectStandard.java`
- Codex 판정: 동의 — buildRevision이 누락된 차수를 그대로 저장하며, 같은 검사기준서의 개정 이력에서 최대 차수를 구할 수 있다.
- JS 판정: 맞음 — InspectStandardService.buildRevision(189-198)이 revNo를 그대로 저장해 빈 차수가 null로 남음, InspectStandard.revisions(83-85)·InspectRevision.revNo(41)로 최대 차수 계산

### be-d-20

- 요청: 검사기준서 상세의 개정 이력이 최신 차수부터 위에 나오도록 순서를 바꿔 주세요.
- 정답: `InspectStandard.java`
- Codex 판정: 동의 — API의 개정 이력은 revNo 오름차순이며, 화면에 적용하려면 manifest 밖 상세 화면의 개정일 기준 재정렬도 맞춰야 한다.
- JS 판정: 맞음 — InspectStandard.revisions의 @OrderBy("revNo ASC")(83)가 상세 응답 순서를 결정함

### be-d-21

- 요청: 검사기준 목록 각 줄에 가장 최근 개정일도 함께 보여 주세요.
- 정답: `InspectStandardDto.java`, `InspectRevision.java`
- Codex 판정: 동의 — InspectStandardDto.Res.from이 개정 이력을 이미 읽으므로 revDate 최댓값을 목록 응답에 추가할 수 있다.
- JS 판정: 맞음 — InspectStandardDto.Res.from(60-83)에 최근 개정일 칸이 없음, InspectRevision.revDate(44)의 최댓값 계산

### be-d-22

- 요청: 자주검사에서 종품 결과를 다른 검사자가 다른 날 입력해도 검사자와 검사일이 초품 입력 때 값으로 그대로 남습니다.
- 정답: `ProcessInspectResultService.java`, `ProcessInspectResult.java`
- Codex 판정: 동의 — 종품 요청에는 검사자와 검사일이 있으며, updateLastVal 호출과 엔티티 갱신에서 두 값이 빠져 있다.
- JS 판정: 맞음 — 종품 저장 시 ProcessInspectResultService.save(270-273)가 updateLastVal(lastVal, passFail)만 호출하고 ProcessInspectResult.updateLastVal(115-119)이 검사자·검사일을 갱신하지 않음

### be-d-23

- 요청: 자주검사 결과를 조회하면 검사 당시 저장해 둔 검사항목명과 기준값, 상한·하한이 나오지 않습니다.
- 정답: `ProcessInspectResultDto.java`, `ProcessInspectResult.java`
- Codex 판정: 동의 — 자주검사 /list는 저장 스냅샷 필드를 누락하며, 별도 /detail은 이미 항목명과 기준값·상한·하한을 반환한다.
- JS 판정: 맞음 — /list(getList 235-241)가 쓰는 ProcessInspectResultDto.Res(74-117)에 스냅샷 항목명·기준값·상한·하한이 없음, 값은 ProcessInspectResult 스냅샷 필드(78-104)에 저장돼 있음

### be-d-24

- 요청: 계측기 이력 카드 상단에 최근 교정일, 다음 교정 예정일, 교정 주기도 함께 보여 주세요.
- 정답: `InstrumentHistoryService.java`, `InstrumentHistoryDto.java`, `MeasuringInstrument.java`
- Codex 판정: 동의 — 카드 조립에 이미 쓰는 계측기 마스터에 최근·차기 교정일과 교정 주기가 있으며, CardRes에 해당 필드가 없다.
- JS 판정: 맞음 — InstrumentHistoryService.assembleCard(139-155)가 교정 정보를 안 채우고 CardRes에 칸 없음, MeasuringInstrument.calibCycle/lastCalibDate/nextCalibDate(66-76)

### be-d-25

- 요청: 계측기 이력을 삭제해도 실제로 지우지 말고 사용 안 함으로 바꿔서 기록이 남게 해 주세요.
- 정답: `InstrumentHistoryService.java`, `InstrumentHistory.java`
- Codex 판정: 동의 — 서비스는 deleteAllById로 물리 삭제하며, 기존 이력 조회는 이미 useYn=true만 반환한다.
- JS 판정: 맞음 — InstrumentHistoryService.deleteHistories(227-232)가 deleteAllById로 물리 삭제, InstrumentHistory에는 useYn(70)만 있고 끄는 메서드 없음

### be-d-26

- 요청: 자재 입고를 등록할 때 같은 발주 품목으로 이미 들어온 수량과 합쳐 발주 수량을 넘으면 저장되지 않게 막아 주세요.
- 정답: `MaterialInboundService.java`, `MaterialInboundRepository.java`, `MaterialInbound.java`, `PurchaseOrderDetail.java`, `ErrorCode.java`
- Codex 판정: 불필요 파일 (빼라 ErrorCode.java) — 발주 상세별 누적 입고량 검증이 필요하며, 거부 응답은 MaterialInboundService의 기존 COMMON_BAD_REQUEST 패턴으로 처리할 수 있다.
- JS 판정: 맞음 — MaterialInboundService.createInbound에 누적 입고량 검증 없음, MaterialInboundRepository 합계 조회 추가, MaterialInbound.orderDtlSq(50)·inspectStatus, PurchaseOrderDetail.orderQty(47), 거부 코드는 ErrorCode에서 선택

### be-d-27

- 요청: 출하지시 목록에서 지시마다 거래명세서와 출하성적서를 이미 발행했는지 바로 알 수 있게 해 주세요.
- 정답: `ShipmentService.java`, `ShipmentDto.java`, `TradeStatementRepository.java`, `ShipmentReportRepository.java`
- Codex 판정: 동의 — 목록에 두 문서의 발행 상태를 채워야 하며, 출하실적 출처로 저장된 성적서도 해당 출하지시에 귀속시켜야 한다.
- JS 판정: 맞음 — ShipmentService.getOrderList(321-360)에 발행 여부가 없고 TradeStatementRepository·ShipmentReportRepository에 단건 findByShipOrderSq만 있어 묶음 조회 추가 필요, OrderListItemRes에 칸 추가

### be-d-28

- 요청: 출하지시 목록을 출하예정일뿐 아니라 거래처명으로도 걸러서 볼 수 있게 해 주세요.
- 정답: `ShipmentDto.java`, `ShipmentService.java`, `ShipmentOrderRepository.java`
- Codex 판정: 동의 — 출하지시 목록은 예정일만 검색하며, 응답에 쓰는 상세 행의 customerName을 조건으로 추가할 수 있다.
- JS 판정: 맞음 — ShipmentOrderRepository.findBySearchCondition(23-34)이 예정일만 조건으로 쓰고 OrderSearchReq에 거래처명이 없으며 ShipmentService.getOrderList(322-323)가 날짜만 전달

### be-d-29

- 요청: 이미 자주검사 결과가 남아 있는 검사기준서는 삭제를 눌러도 지우지 말고 사용 안 함으로 바꿔 주세요.
- 정답: `InspectStandardService.java`, `InspectStandard.java`, `ProcessInspectResultRepository.java`, `ProcessInspectResult.java`
- Codex 판정: 동의 — 검사기준서 삭제는 현재 일괄 물리 삭제이며, 결과의 inspectStdSq로 참조 여부를 확인해 비활성화로 분기해야 한다.
- JS 판정: 맞음 — InspectStandardService.delete(200-207)가 무조건 deleteAllById, ProcessInspectResultRepository에 기준서별 존재 조회 없음, ProcessInspectResult.inspectStdSq(52) 기준, InspectStandard.updateInfo(126)/useYn

### be-d-30

- 요청: 자재 재고 현황에서 매입처 칸이 항상 비어 있습니다. 각 로트가 들어온 매입처 이름이 나오게 해 주세요.
- 정답: `MaterialStockService.java`, `MaterialInboundRepository.java`, `MaterialInbound.java`, `PurchaseOrderDetailRepository.java`, `PurchaseOrderDetail.java`, `PurchaseOrder.java`
- Codex 판정: 동의 — 로트별 재고 API의 customerName 매핑이 비어 있으며, 구매 LOT 또는 원본 LOT에서 입고·발주 상세·발주 헤더를 거쳐 매입처를 찾을 수 있다.
- JS 판정: 맞음 — MaterialStockService.mapToRes(178-211)가 MaterialStockDto.Res.customerName을 채우지 않음, MaterialInbound.purchaseLotNo/orderDtlSq→PurchaseOrderDetail.purchaseOrder(37-40)→PurchaseOrder.customerSq(52) 경로 필요

### be-e-01

- 요청: 수주 목록 검색창에 품명을 넣으면 해당 품목이 들어간 수주가 하나도 나오지 않습니다. 수주번호뿐 아니라 품명으로도 찾아지게 고쳐 주세요.
- 정답: `SalesOrderRepository.java`
- Codex 판정: 불필요 파일 (빼라 SalesOrderRepository.java) — 수주 화면은 서버 keyword를 보내지 않고 거래처명만 화면에서 필터링하며, 응답에는 이미 수주번호와 모든 품목명이 들어 있다.
- JS 판정: 틀림 (구현이 대상 범위 밖) — 수주정보 화면은 keyword를 보내지 않고 응답 전체를 받아 거래처명만 화면에서 거른다(mes_fe SalesOrderBoardPage.tsx:84-91, orderListSummary filterByCustomerName). 응답에 품목명(details)이 이미 있어 화면 수정만으로 해결되며 SalesOrderRepository.java:25,47의 keyword 쿼리는 수정·열람이 필요 없다

### be-e-02

- 요청: 매출현황 상단 표의 금액이 그 줄을 눌러 본 상세 금액 합계와 다르게 나옵니다. 단가가 중간에 바뀐 거래처는 상단 표도 출하일 당시 단가로 계산되게 맞춰 주세요.
- 정답: `SalesStatusService.java`
- Codex 판정: 동의 — SalesStatusService의 그룹 SQL은 규격별 최신 단가를 고르고 상세는 출하일에 유효한 단가를 우선하므로 같은 서비스에서 계산을 맞출 수 있다.
- JS 판정: 맞음 — SalesStatusService.java:174-181 그룹 SQL 대체단가가 start_date DESC 최신분을 고르고 상세(262-309 resolveFallbackPrice)는 출하일 기준 단가를 써서 같은 서비스 한 파일 수정으로 맞출 수 있다

### be-e-03

- 요청: 품목 구성표에 제품 자기 자신을 구성품으로 넣어도 저장됩니다. 같은 품목은 자기 구성품으로 등록되지 않게 막아 주세요.
- 정답: `BomService.java`
- Codex 판정: 동의 — BomService의 신규 등록은 중복 구성품만 검사하고 기존 행 갱신도 제품과 구성품의 동일 여부를 검사하지 않는다.
- JS 판정: 맞음 — BomService.java:53-75 신규는 중복 구성품만, 수정은 검사 없이 updateInfo하므로 제품=구성품 차단을 이 서비스에 넣으면 된다

### be-e-04

- 요청: 설비 신뢰성 현황판에 평균 수리 소요 시간을 카드로 보여 주고, 최근 고장 이력 표에도 건별 수리에 걸린 시간을 함께 보여 주세요.
- 정답: `FacilityReliabilityBoard.tsx`
- Codex 판정: 동의 — 응답과 클라이언트 타입에 avgMttrHours와 durationHours가 이미 있으므로 화면 카드와 이력 표만 수정하면 된다.
- JS 판정: 맞음 — dashboardClient.ts:132,138에 durationHours·avgMttrHours가 이미 있고 FacilityReliabilityBoard.tsx:51-90 카드·최근 이력 행이 이를 쓰지 않아 화면 한 파일만 수정

### be-e-05

- 요청: 발주에 첨부한 서류를 내려받을 때 주소를 조작하면 첨부 폴더 밖의 파일까지 받아질 수 있다는 점검 결과가 나왔습니다. 발주 첨부 폴더 안의 파일만 내려받게 막아 주세요.
- 정답: `PurchaseOrderController.java`
- Codex 판정: 동의 — 발주 다운로드 컨트롤러에 실제 파일이 발주 첨부 전용 디렉터리 안에 있는지 확인하는 검사가 필요하다.
- JS 판정: 맞음 — PurchaseOrderController.java:106-117 download가 Paths.get(uploadBaseDir).resolve(filePath)로 정규화·범위 검사 없이 파일을 내주므로 이 컨트롤러 수정으로 충분

### be-e-06

- 요청: 관리자가 사용자 계정 비밀번호를 정할 때 아무 값이나 저장됩니다. 8자 이상에 영문과 숫자를 함께 넣지 않으면 저장되지 않게 해 주세요.
- 정답: `UserAuthDto.java`
- Codex 판정: 동의 — UserAuthController가 SaveReq를 이미 검증하므로 DTO에서 미입력은 허용하고 제공된 비밀번호의 길이와 문자 조합을 검사할 수 있다.
- JS 판정: 맞음 — UserAuthController.java:50이 @Valid로 SaveReq를 검증하고 UserAuthDto.java:48 password에 규칙이 없으므로 DTO에 조건부 패턴 검증을 걸면 된다

### be-e-07

- 요청: 생산계획 대비 실적 현황판에서 연도뿐 아니라 월도 골라, 그 달의 라인별 계획과 실적만 볼 수 있게 해 주세요.
- 정답: `DashboardController.java`, `DashboardService.java`, `DashboardFactoryService.java`, `dashboardClient.ts`, `PlanActualBoard.tsx`
- Codex 판정: 동의 — 선택 월을 화면·클라이언트·컨트롤러·위임 서비스로 전달하고 공장 서비스의 날짜 범위와 캐시 키에 반영하면 기존 기간 집계 쿼리를 재사용할 수 있다.
- JS 판정: 맞음 — DashboardController.java:56-58→DashboardService.java:34-35→DashboardFactoryService.java:299-304(캐시키·연 단위 집계)로 year만 전달되고 dashboardClient.ts:385-386, PlanActualBoard.tsx:36-45도 연도만 사용하므로 다섯 파일 모두 수정 필요

### be-e-08

- 요청: 단가 관리 화면에서 지금 걸어 둔 조회 조건 그대로 단가 이력을 엑셀 파일로 내려받을 수 있게 해 주세요.
- 정답: `UnitPriceController.java`, `UnitPriceService.java`, `UnitPriceDto.java`, `ExcelStreamWriter.java`, `ExcelColumn.java`
- Codex 판정: 불필요 파일 (빼라 UnitPriceController.java, UnitPriceService.java, UnitPriceDto.java, ExcelStreamWriter.java, ExcelColumn.java) — 단가 이력 화면이 폭·길이까지 적용한 전체 historyData를 보유하므로 기존 화면의 XLSX 방식으로 같은 결과를 곧바로 내보낼 수 있다.
- JS 판정: 틀림 (구현이 대상 범위 밖) — 단가 이력 화면은 fetchUnitPriceList()로 전체를 받아 폭·길이·구분 조건을 화면에서 거른 historyData를 갖고 있다(mes_fe UnitPriceHistoryPage.tsx:59-97). 서버 SearchReq(UnitPriceDto.java:24-39)에는 폭·길이 조건도 없어, 같은 조건 그대로의 엑셀은 화면 XLSX 출력으로 해결되며 백엔드 5개 파일은 필요하지 않다

### be-e-09

- 요청: 로그인해 있는 동안 관리자가 계정을 사용 중지하거나 퇴사 처리해도 그 사람은 다음 날까지 계속 작업할 수 있습니다. 막힌 계정은 다음 요청부터 바로 쓸 수 없게 해 주세요.
- 정답: `JwtAuthenticationFilter.java`, `SecurityConfig.java`, `JwtTokenProvider.java`, `StaffRepository.java`, `Staff.java`
- Codex 판정: 동의 — JWT 필터는 토큰만 확인하므로 기존 직원 조회와 로그인에 쓰는 useGb·leaveDate 기준을 요청 시점 인증에 연결해야 한다.
- JS 판정: 맞음 — JwtAuthenticationFilter.java:31-34가 토큰 유효성만 보고 인증을 채우고 SecurityConfig.java:71에서 직접 생성하므로 두 파일 수정, StaffRepository.java:29 조회·Staff.java:77,84 useGb·leaveDate·JwtTokenProvider.java:71 주체 확인이 필요

### be-e-10

- 요청: 거래처원장(매입현황) 화면의 조회 결과를 지정한 기간과 거래처 조건 그대로 엑셀 파일로 내려받을 수 있게 해 주세요.
- 정답: `PurchaseStatusController.java`, `PurchaseStatusService.java`, `PurchaseStatusDto.java`, `ExcelStreamWriter.java`, `ExcelColumn.java`
- Codex 판정: 동의 — 매입현황의 서버 페이징 결과를 내려받으려면 같은 기간·거래처 기준의 그룹 결과를 서비스에서 만들고 기존 엑셀 작성기로 출력할 수 있다.
- JS 판정: 맞음 — 거래처원장은 서버 그룹 페이징(PurchaseStatusController.java:29, PurchaseStatusService.java:232-291)이라 서버 엑셀 출력이 자연스럽고 ExcelStreamWriter·ExcelColumn 공용 패턴과 DTO 항목 확인이 필요

### be-e-11

- 요청: 공지사항을 지금은 직접 숨김 처리해야 내려가는데, 게시 시작일과 종료일을 정해 두면 그 기간에만 현장 모니터와 목록에 노출되도록 바꿔 주세요.
- 정답: `Notice.java`, `NoticeDto.java`, `NoticeService.java`, `NoticeRepository.java`, `DashboardLogisticsService.java`
- Codex 판정: 빠진 파일 (넣어라 NoticeBoard.tsx) — 공지 조회 두 경로의 기간 조건과 함께, 갱신 주기가 0인 NoticeBoard가 열린 상태에서도 게시 기간 변경을 반영하도록 수정해야 한다.
- JS 판정: 맞음 — Notice·NoticeDto에 기간 필드가 없고 NoticeService.java:36-39 update, NoticeRepository.java:16 게시 조회, DashboardLogisticsService.java:349-350 모니터 공지가 상태만 본다. NoticeBoard 갱신 주기 0은 기존 숨김 처리도 같아 요청 범위 밖

### be-e-12

- 요청: 사용 중지한 거래처나 품목을 골라도 수주와 발주가 그대로 저장됩니다. 사용 중지된 거래처나 품목이 들어간 수주·발주는 저장되지 않게 막아 주세요.
- 정답: `SalesOrderService.java`, `PurchaseOrderService.java`, `Customer.java`, `Item.java`, `ErrorCode.java`
- Codex 판정: 동의 — 수주·발주 저장 서비스가 거래처·품목의 useYn을 확인하지 않아 두 경로에 검사와 기존 입력 오류 코드를 적용할 수 있다.
- JS 판정: 맞음 — SalesOrderService·PurchaseOrderService 저장이 거래처·품목 사용 여부를 보지 않으며 Customer.java:86 use_yn, Item.java:108 useYn 확인과 ErrorCode 선택이 필요

### be-e-13

- 요청: 시간당 생산량·로스율 현황판의 라인별 카드에, 그 라인에서 로스율 기준을 넘은 작업 건수도 함께 보여 주세요.
- 정답: `DashboardKpiService.java`, `DashboardDto.java`, `dashboardClient.ts`, `ThroughputBoard.tsx`
- Codex 판정: 동의 — KPI 서비스가 작업별 초과 여부를 계산하지만 전체 건수만 반환하므로 라인별 집계와 양쪽 응답 타입, 카드 표시가 필요하다.
- JS 판정: 맞음 — DashboardKpiService.java:106,133은 전체 outlierCount만 세고 KpiByLine(146-157)에 건수가 없어 서비스·DTO·클라이언트 타입·ThroughputBoard 카드(258-262) 모두 수정

### be-e-14

- 요청: 현장 모니터 자동 순환이 모든 화면에 같은 시간만 머무는데, 화면마다 머무는 시간을 따로 정할 수 있게 바꿔 주세요.
- 정답: `KioskConfigDialog.tsx`, `App.tsx`
- Codex 판정: 동의 — 설정 대화상자가 단일 intervalSec을 저장하고 App이 같은 값으로 순환하므로 설정 입력과 저장값 처리 및 타이머를 함께 변경해야 한다.
- JS 판정: 맞음 — KioskConfigDialog.tsx:6-9,103,139가 단일 intervalSec을 저장하고 App.tsx:86-93,180이 같은 간격으로 순환하므로 두 파일 수정

### be-e-15

- 요청: 공지사항을 제목 없이 저장하면 그대로 저장되거나 다른 메뉴에서 사용 중이라는 엉뚱한 안내가 나옵니다. 제목을 입력하라는 안내가 나오게 고쳐 주세요.
- 정답: `NoticeController.java`, `NoticeDto.java`
- Codex 판정: 전제 틀림 — 공지 등록·수정 화면은 빈 제목을 제출 전에 차단해 제목과 내용 입력을 안내하며, @Valid 누락은 직접 API 호출에 해당한다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 공지 등록·수정 화면이 저장 전에 빈 제목을 막고 "제목과 내용을 입력해주세요."를 띄운다(mes_fe NoticeRegisterPage.tsx:58-59). 설명된 저장·엉뚱한 안내는 화면에서 일어나지 않고 @Valid 누락(NoticeController.java:38,44)은 직접 API 호출에서만 드러난다

### be-e-16

- 요청: 아이디나 비밀번호를 비운 채 로그인을 누르면 가입되지 않은 아이디라고 나오고 실패 이력까지 쌓입니다. 입력하라는 안내만 띄우고 이력은 남기지 않게 해 주세요.
- 정답: `AuthController.java`, `AuthDto.java`
- Codex 판정: 동의 — LoginReq의 필수 규칙을 컨트롤러에서 활성화하면 실패 이력 전에 차단되며, 입력 안내를 표시하려면 매니페스트 밖 LoginPage의 오류 처리도 반영해야 한다.
- JS 판정: 맞음 — AuthController.java:21 login에 @Valid가 없어 AuthDto.java:18,22의 @NotBlank가 동작하지 않으며 mes_fe LoginPage는 빈 값을 막지 않아 실패 이력이 쌓인다. 컨트롤러 수정·DTO 확인으로 충분

### be-e-17

- 요청: 거래처원장(매입현황) 상단 표와 매입 추이를 원재료, 부자재 같은 계정과목별로 골라서 볼 수 있게 해 주세요.
- 정답: `PurchaseStatusDto.java`, `PurchaseStatusService.java`
- Codex 판정: 동의 — 매입 그룹 SQL의 본문·건수와 추이가 사용하는 목록 조회에 같은 계정과목 조건이 필요하며, 기존 groupAccountType은 팝업 전용이다.
- JS 판정: 맞음 — PurchaseStatusDto.java:20-36 SearchReq에 상단 표용 계정과목 조건이 없고(groupAccountType은 팝업용) PurchaseStatusService의 그룹 SQL(254-268)·건수·추이(318) 경로에 조건을 넣어야 한다

### be-e-18

- 요청: 단가 이력을 수정하면서 폭을 바꿔 저장해도 폭이 예전 값 그대로 남습니다. 수정한 폭이 반영되게 고쳐 주세요.
- 정답: `UnitPrice.java`, `UnitPriceService.java`
- Codex 판정: 전제 틀림 — 화면 수정은 기존 PK 없이 폭을 포함한 새 이력을 만들고 서비스도 새 행의 폭을 저장하며, 폭을 무시하는 기존 PK 갱신 분기는 화면에서 호출하지 않는다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 화면 수정은 기존 PK 없이 폭을 포함한 새 이력을 만든다(mes_fe UnitPriceStandardRegisterPage.tsx:158-174, "새 이력이 추가되었습니다"). 서비스 신규 분기(UnitPriceService.java:155-156, buildNew 185)가 폭을 저장하므로 폭이 반영되지 않는 일은 생기지 않고, 폭을 무시하는 PK 갱신 분기(158-163)는 화면이 호출하지 않는다

### be-e-19

- 요청: 수주 등록 때 거래처별 판매 가능 품목을 불러오면 사용 중지한 품목까지 계속 나옵니다. 사용 중인 품목만 나오게 고쳐 주세요.
- 정답: `UnitPriceService.java`, `Item.java`
- Codex 판정: 동의 — 판매 가능 품목 조회는 단가의 사용 여부만 필터링하고 품목은 존재 여부만 확인하므로 Item.useYn을 조립 단계에서 반영해야 한다.
- JS 판정: 맞음 — UnitPriceService.java:111-143 판매가능 품목 조립이 단가 use_yn만 거르고 품목은 존재 여부만 보므로 Item.useYn(Item.java:108) 확인 후 제외하면 된다. ProductSelectDialog가 이 API를 쓴다

### be-e-20

- 요청: 거래처번호를 잘못 넣어 등록한 경우 지금은 고칠 방법이 없습니다. 수정 화면에서 거래처번호도 바꿀 수 있게 하되 다른 거래처와 겹치면 막아 주세요.
- 정답: `CustomerService.java`, `Customer.java`, `CustomerRepository.java`
- Codex 판정: 동의 — 수정 화면과 UpdateReq는 거래처번호를 이미 보내고 받으므로 서비스에서 중복을 확인하고 엔티티에 새 번호를 적용해야 한다.
- JS 판정: 맞음 — CustomerService.java:55-63 수정이 코드를 넘기지 않고 Customer.java:100 updateInfo에 코드 인자가 없으며, 중복 검사는 CustomerRepository.java:15,17 조회로 판단한다. UpdateReq는 SaveReq의 customerCode를 이미 상속

### be-e-21

- 요청: 자금관리 목록을 수금일자 기간뿐 아니라 거래처로도 걸러서 볼 수 있게 해 주세요.
- 정답: `CollectionDto.java`, `CollectionService.java`, `CollectionRepository.java`
- Codex 판정: 불필요 파일 (빼라 CollectionDto.java, CollectionService.java, CollectionRepository.java) — 수금 목록은 기간 내 전체 행을 거래처 코드·명칭과 함께 받아 화면에서 페이지를 나누므로 거래처 필터도 페이지 분할 전에 적용할 수 있다.
- JS 판정: 틀림 (구현이 대상 범위 밖) — 자금관리 목록은 기간 내 전체 행을 거래처 코드·명칭과 함께 받아 화면에서 페이지를 나눈다(mes_fe useReceivablesList.ts:19-34, CollectionDto.java:74-77 ListRes). 거래처 필터는 화면 수정만으로 되며 DTO·서비스·저장소 변경은 필요 없다

### be-e-22

- 요청: 부가세를 적용하지 않기로 한 수주의 출하 건인데, 수금 등록 때 고르는 출하 후보 매출액에는 부가세가 붙어서 나옵니다.
- 정답: `CollectionService.java`, `SalesOrderDetail.java`, `SalesOrder.java`
- Codex 판정: 동의 — 출하 후보 금액의 grossOf는 고정 10%를 더하므로 조회한 수주상세의 상위 수주에서 과세 여부와 세율을 읽어 계산해야 한다.
- JS 판정: 맞음 — CollectionService.java:36 VAT_RATE 0.1 고정으로 후보 금액을 계산하며 SalesOrderDetail.java:40-42 상위 수주 연관과 SalesOrder.java:70-71 tax_apply_yn·세율 확인이 필요

### be-e-23

- 요청: 출하계획까지 잡아 둔 수주의 납기나 비고만 고쳐 저장해도 품목 줄이 새로 만들어져 출하계획과의 연결이 깨집니다. 수정해도 기존 품목 줄은 그대로 유지되게 고쳐 주세요.
- 정답: `SalesOrderService.java`, `SalesOrderDetail.java`, `SalesOrderDto.java`, `SalesOrder.java`
- Codex 판정: 동의 — 수주 저장이 고아 삭제로 기존 행을 교체하므로 행 ID를 유지해야 하며, 매니페스트 밖 수정 폼은 DTO가 받는 orderDtlSq를 현재 보내지 않는다.
- JS 판정: 맞음 — SalesOrderService.java:144-150이 기존 줄을 clear하고 appendDetails로 새로 만들며 SalesOrder.java:99 orphanRemoval이라 행 ID가 바뀐다. SalesOrderDetail 갱신 메서드 추가와 SalesOrderDto.java:89 orderDtlSq 확인이 필요

### be-e-24

- 요청: 공통정보에서 같은 항목 안에 이미 있는 세부항목 코드로 새로 등록해도 막히지 않아 같은 코드가 둘이 됩니다. 겹치는 코드는 저장되지 않게 막아 주세요.
- 정답: `CommonInfoService.java`, `CommonDetailRepository.java`, `ErrorCode.java`
- Codex 판정: 동의 — 공통정보 일괄 등록은 분류만 찾고 세부 코드를 바로 저장하므로 같은 분류의 기존 행과 요청 내 중복을 모두 검사해야 한다.
- JS 판정: 맞음 — CommonInfoService.java:61-75 일괄 등록이 세부코드 중복을 검사하지 않고 CommonDetailRepository에 분류+코드 존재 조회가 없으며 중복 오류 코드(ErrorCode.java:28) 선택이 필요

### be-e-25

- 요청: 공통정보의 항목 이름은 처음 등록한 뒤로 바꿀 수가 없습니다. 세부항목을 수정할 때 항목 이름도 함께 고칠 수 있게 바꿔 주세요.
- 정답: `CommonInfoService.java`, `CommonGroup.java`, `CommonInfoDto.java`
- Codex 판정: 동의 — 일괄 수정 DTO와 서비스가 분류명을 받도록 바꾸고 CommonGroup에 반영하되, 라인·품목 기능의 기존 이름 기반 조회는 유지할 필요가 있다.
- JS 판정: 맞음 — CommonInfoDto.java:70-85 UpdateReq에 항목명이 없고 CommonInfoService.java:160-170 수정이 세부항목만 갱신하며 CommonGroup.java:29 groupName 변경 메서드가 없어 세 파일 수정

### be-e-26

- 요청: 배합형 구성표에서 한 제품의 구성품 비중 합계가 100%를 넘어도 저장됩니다. 합계가 100%를 넘으면 저장되지 않게 막아 주세요.
- 정답: `BomService.java`, `BomLineRepository.java`, `BomLine.java`, `ErrorCode.java`
- Codex 판정: 동의 — 제품의 저장 후 비중 합계는 기존 행과 수정·추가 행을 대조해야 하며, 매니페스트 밖 화면이 저장에 앞서 별도 삭제 요청을 보내는 점도 고려해야 한다.
- JS 판정: 맞음 — BomService.java:43-83 저장에 비중 합계 검사가 없어 BomLineRepository.java:16 기존 줄 조회, BomLine.java:51-52 ratio, ErrorCode 입력값 오류 코드를 사용해야 한다

### be-e-27

- 요청: 직원 정보에 퇴사일을 입사일보다 앞선 날짜로 넣어도 저장됩니다. 이런 경우 저장되지 않게 막아 주세요.
- 정답: `StaffService.java`, `ErrorCode.java`
- Codex 판정: 동의 — StaffService의 등록·수정에서 두 날짜를 직접 비교하면 되며, 기존 ErrorCode 재사용에 별도 관계 추적이 필요하지 않다.
- JS 판정: 맞음 — 퇴사일을 저장하는 경로는 StaffService.java:86,105 등록·수정뿐이며 선후 검사가 없어 서비스 수정과 ErrorCode 선택으로 충분

### be-e-28

- 요청: 발주를 등록할 때 품목 단가를 비워 두면 0원으로 저장되는데, 이 경우 그 매입처의 구매 단가표에서 발주일 기준 단가를 자동으로 채우도록 바꿔 주세요.
- 정답: `PurchaseOrderService.java`, `UnitPriceRepository.java`, `UnitPrice.java`, `PriceType.java`
- Codex 판정: 동의 — 발주 서비스는 null을 0원으로 저장하고 단가 저장소에는 기준일 BUY 조회가 있으며, 화면은 빈 단가를 0으로 보내므로 미입력 구분도 필요하다.
- JS 판정: 맞음 — PurchaseOrderService.java:157이 단가 null을 0으로 저장하며 UnitPriceRepository.java:45 findBySearchCondition(baseDate) 기준일 조회, UnitPrice 금액·시작일, PriceType.BUY 확인이 필요

### be-e-29

- 요청: 관리자가 시스템 설정을 바꾸면 어떤 항목을 어떤 값에서 어떤 값으로 바꿨는지 사용자 활동 이력에 남게 해 주세요.
- 정답: `SystemConfigService.java`, `UserActivityLogService.java`, `ActivityActionType.java`, `ActivityLoggingAspect.java`
- Codex 판정: 동의 — 설정 upsert 서비스만 이전값과 반영값을 함께 알며, 활동 로그 기록 API와 PUT 요청의 자동 UPDATE 적재를 확인해야 한다.
- JS 판정: 틀림 (불필요 파일) — 변경 전후 값은 SystemConfigService.java:60 updateConfigs만 알므로 여기서 UserActivityLogService(recordCurrent/recordAuto)와 ActivityActionType.UPDATE로 남기면 된다. ActivityLoggingAspect.java의 PUT→UPDATE 자동 적재(SystemConfigController.java:40)는 그대로 두어도 요청이 충족되어 중복 제거용 수정은 요청 범위 밖
- 고친 정답: `SystemConfigService.java`, `UserActivityLogService.java`, `ActivityActionType.java`

### be-e-30

- 요청: 발주에 첨부된 성적서나 거래명세서를 누가 언제 내려받았는지도 사용자 활동 이력에 남도록 바꿔 주세요.
- 정답: `ActivityLoggingAspect.java`, `ActivityActionType.java`, `PurchaseOrderController.java`
- Codex 판정: 동의 — 첨부 API의 성공 다운로드를 별도 행위로 기록해야 하며, 공용 정적 파일 경로는 컨트롤러 로그를 거치지 않는다.
- JS 판정: 맞음 — 다운로드는 GET /api/purchase-order/download(PurchaseOrderController.java:106-108)인데 ActivityLoggingAspect classify가 GET은 숫자 단건만 READ_DETAIL로 남겨 기록되지 않으므로 Aspect 분류와 ActivityActionType 행위 코드 추가가 필요

## realworld

### rw-01

- 요청: 글 제목에 한글이나 따옴표 같은 특수문자가 섞이면 글 주소가 이상하게 만들어지니, 주소용 이름을 만드는 규칙을 한글은 살리고 특수문자는 빼는 방식으로 바꿔 주세요.
- 정답: `Article.java`
- Codex 판정: 동의 — 글 생성과 제목 수정이 같은 Article.toSlug 규칙을 사용한다.
- JS 판정: 맞음 — Article.java:67-69 toSlug 정규식이 생성(41행)·수정(54행) 모두의 주소 규칙을 정하며, 한글(AC00-D7A3)은 이미 보존되지만 ASCII 따옴표 등은 제거되지 않아 이 정규식만 고치면 된다.

### rw-02

- 요청: 목록 화면에서 한 번에 가져올 수 있는 글 개수가 너무 많아 서버 부담이 크니, 한 번에 최대 50건까지만 보여 주도록 제한해 주세요.
- 정답: `Page.java`
- Codex 판정: 동의 — REST 목록 상한으로 해석했으며, 일반 글 목록과 팔로우 피드가 모두 Page에서 요청 개수를 보정한다.
- JS 판정: 맞음 — Page.java:9 MAX_LIMIT=100과 setLimit(24-30)이 ArticlesApi.java:45,58의 목록·피드 limit을 보정하므로 Page만 바꾸면 된다. [JS 직접 동의한 표본]

### rw-03

- 요청: 로그인 유지 기간이 끝나는 기준을 발급 시각부터 계산된 고정 기간 대신 하루 단위로 바꾸고, 인증값에 발급 시각도 함께 기록해 주세요.
- 정답: `DefaultJwtService.java`
- Codex 판정: 동의 — DefaultJwtService가 발급 시 만료 시각과 클레임을 결정하며, 하루 경계의 시간대는 요청에 명시되지 않았다.
- JS 판정: 맞음 — DefaultJwtService.java:32-38 toToken과 51-53 expireTimeFromNow가 만료 시각·클레임을 결정한다.

### rw-04

- 요청: 지금은 어느 웹사이트에서든 우리 서비스를 호출할 수 있는데, 우리 회사 웹 주소에서 오는 요청만 허용하도록 막아 주세요.
- 정답: `WebSecurityConfig.java`
- Codex 판정: 동의 — WebSecurityConfig가 모든 경로에 적용하는 CORS 허용 출처를 와일드카드로 설정한다.
- JS 판정: 맞음 — WebSecurityConfig.java:70 setAllowedOrigins("*")가 전 경로(80행) CORS 출처를 연다.

### rw-05

- 요청: 남의 글에 달린 댓글을 글 작성자가 마음대로 지울 수 있는 것은 문제가 되니, 댓글은 댓글을 쓴 본인만 지울 수 있게 정책을 바꿔 주세요.
- 정답: `AuthorizationService.java`
- Codex 판정: 동의 — REST와 GraphQL의 댓글 삭제가 모두 AuthorizationService.canWriteComment를 사용한다.
- JS 판정: 맞음 — AuthorizationService.java:13 canWriteComment가 글 작성자도 허용하며 CommentsApi.java:78이 이를 사용한다.

### rw-06

- 요청: 로그인에 실패했을 때 나오는 안내 문구가 영어라서 고객이 이해하기 어려우니, 이메일 또는 비밀번호가 틀렸다는 한국어 문구로 바꿔 주세요.
- 정답: `InvalidAuthenticationException.java`
- Codex 판정: 동의 — REST와 GraphQL 로그인 실패 처리기가 같은 예외의 메시지를 클라이언트에 전달한다.
- JS 판정: 맞음 — InvalidAuthenticationException.java:6 메시지를 CustomizeExceptionHandler.java:57이 그대로 응답하므로 생성자 문자열만 바꾸면 된다.

### rw-07

- 요청: 목록을 넘겨 볼 때 다음 페이지 위치값이 잘못된 형태로 들어오면 서버 오류가 나는데, 이런 경우엔 첫 페이지부터 보여 주도록 고쳐 주세요.
- 정답: `DateTimeCursor.java`
- Codex 판정: 빠진 파일 (넣어라 ArticleDatafetcher.java, CommentDatafetcher.java) — 잘못된 before를 null로 바꿔도 글·댓글 데이터페처는 PREV로 조회하므로 첫 페이지로 복귀하려면 방향도 보정해야 한다.
- JS 판정: 맞음 — DateTimeCursor.java:21 Long.parseLong 실패가 그대로 전파된다; "다음 페이지"는 after(NEXT) 커서뿐이라 parse가 null을 돌려주면 첫 페이지 조회가 되므로 before 방향 보정은 요청 밖이다. [JS 직접 동의한 표본]

### rw-08

- 요청: 팔로우한 사람들의 글을 모아 보는 피드가 최신 글 순서가 아니라 뒤죽박죽으로 나오니 최신순으로 정렬되게 고쳐 주세요.
- 정답: `ArticleReadService.xml`
- Codex 판정: 동의 — REST 피드 SQL에는 정렬이 빠져 있고, GraphQL 피드의 첫 페이지는 이미 작성일 내림차순이다.
- JS 판정: 맞음 — ArticleReadService.xml:93-100 findArticlesOfAuthors(REST 피드, ArticleQueryService.java:118)에 order by가 없다.

### rw-09

- 요청: 화면과 저장소에 남는 날짜·시간이 모두 세계 표준시 기준이라 헷갈리니, 한국 시간 기준으로 표시되고 저장되도록 바꿔 주세요.
- 정답: `JacksonCustomizations.java`, `DateTimeHandler.java`
- Codex 판정: 빠진 파일 (넣어라 ArticleDatafetcher.java, CommentDatafetcher.java) — GraphQL 글·댓글의 날짜 문자열은 Jackson을 거치지 않고 각 데이터페처에서 UTC로 포맷된다.
- JS 판정: 맞음 — JacksonCustomizations.java:40 withZoneUTC 출력과 DateTimeHandler.java:18 UTC_CALENDAR 저장·조회가 REST 표시·저장 시간대를 정한다; "새 방식 앱" 언급이 없어 GraphQL 데이터페처는 필요 없다.

### rw-10

- 요청: 태그 목록을 보여 줄 때 글이 많이 달린 인기 태그가 먼저 나오도록 정렬해 주세요.
- 정답: `TagReadService.xml`, `TagReadService.java`, `TagsQueryService.java`
- Codex 판정: 동의 — 태그 SQL이 순서를 결정하며, 조회 인터페이스와 서비스는 문자열 목록을 재정렬 없이 전달한다.
- JS 판정: 맞음 — TagReadService.xml:4-6 all 쿼리에 정렬이 없고, TagReadService.java:8·TagsQueryService.java:13-15가 결과를 그대로 전달하는지 확인하는 조회 경로다.

### rw-11

- 요청: 회원가입 때 운영자나 관리자처럼 공식 계정으로 오해할 수 있는 이름은 쓰지 못하게 막아 주세요.
- 정답: `RegisterParam.java`, `DuplicatedUsernameValidator.java`, `DuplicatedUsernameConstraint.java`
- Codex 판정: 불필요 파일 (빼라 DuplicatedUsernameConstraint.java) — 예약 이름은 가입 검증기에서 별도 메시지로 거절할 수 있어 중복 이름의 기본 메시지를 바꿀 필요가 없다.
- JS 판정: 맞음 — RegisterParam.java:20-22 username 제약 확인, DuplicatedUsernameValidator.java:14-16 isValid에 금지어 검사 추가, DuplicatedUsernameConstraint.java:11 기본 메시지("duplicated username")를 보고 별도 메시지 여부를 정해야 한다.

### rw-12

- 요청: 글을 수정해도 목록이나 상세 화면의 최종 수정 시각이 처음 작성한 시각 그대로 남아 있으니 고쳐 주세요.
- 정답: `ArticleMapper.xml`, `Article.java`
- Codex 판정: 동의 — 두 파일은 글의 수정 시각으로 직접 찾을 수 있으며, 저장을 고치면 매니페스트 밖 ArticleData의 커서 기준도 SQL 작성 시각과 맞춰야 한다.
- JS 판정: 맞음 — ArticleMapper.xml:22-31 update가 updated_at을 갱신하지 않으며 Article.java:51-65 update가 updatedAt을 이미 설정하는지 확인해야 한다.

### rw-13

- 요청: 작성자 프로필 화면에 그 사람을 팔로우하는 사람 수를 함께 보여 주세요.
- 정답: `ProfileQueryService.java`, `UserRelationshipQueryService.java`, `UserRelationshipQueryService.xml`
- Codex 판정: 빠진 파일 (넣어라 ProfileDatafetcher.java) — 팔로워 수 집계를 추가해도 GraphQL 프로필 응답에는 별도 필드 매핑이 필요하며, DTO와 스키마는 매니페스트 밖이다.
- JS 판정: 맞음 — ProfileQueryService.java:18-34가 ProfileData를 조립하고 UserRelationshipQueryService.java/.xml(follows 조회)에 팔로워 수 집계를 추가하면 REST 프로필에 노출된다; GraphQL은 요청 밖이다.

### rw-14

- 요청: 본인이 쓴 글에 스스로 좋아요를 눌러 인기 순위를 올리는 일이 있으니, 자기 글에는 좋아요를 누를 수 없게 해 주세요.
- 정답: `ArticleFavoriteApi.java`, `ArticleMutation.java`, `AuthorizationService.java`
- Codex 판정: 동의 — REST와 GraphQL 모두 좋아요를 직접 저장하므로 두 진입점에 공통 작성자 검사 규칙을 적용할 수 있다.
- JS 판정: 맞음 — ArticleFavoriteApi.java:30-36과 ArticleMutation.java:73-83이 작성자 검사 없이 좋아요를 저장하며, 권한 규칙은 AuthorizationService.java:8-14에 모여 있다.

### rw-15

- 요청: 보안 점검에서 비밀번호가 너무 짧다는 지적을 받았으니, 가입할 때와 정보를 바꿀 때 모두 비밀번호를 8자 이상으로 요구해 주세요.
- 정답: `RegisterParam.java`, `UpdateUserParam.java`
- Codex 판정: 빠진 파일 (넣어라 UpdateUserCommand.java) — GraphQL은 수정 DTO를 직접 생성하므로 UpdateUserCommand에서 검증을 연쇄 적용해야 비밀번호 길이 제한이 양쪽에 적용된다.
- JS 판정: 틀림 (빠진 파일) — JS 표본 판정: GraphQL 수정 경로가 UpdateUserParam을 직접 만들고, UpdateUserCommand의 param에 @Valid가 없어 검증이 빠진다. [JS 직접 동의한 표본]
- 고친 정답: `RegisterParam.java`, `UpdateUserParam.java`, `UpdateUserCommand.java`

### rw-16

- 요청: 새 방식 앱에서 회원정보를 수정할 때 이미 쓰고 있는 이메일이나 이름으로 바꾸면 어떤 항목이 문제인지 안내가 안 나오고 일반 오류만 보이니 고쳐 주세요.
- 정답: `UserMutation.java`, `GraphQLCustomizeExceptionHandler.java`, `UserService.java`
- Codex 판정: 동의 — 서비스는 이미 항목별 중복 오류를 만들며, 이를 응답 데이터로 돌려주려면 매니페스트 밖 GraphQL 반환 스키마도 바꿔야 한다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — UserService.java:90-101이 email/username 항목별 위반을 만들고, GraphQL 처리기 GraphQLCustomizeExceptionHandler.java:41-64가 ConstraintViolationException을 BAD_REQUEST와 항목별 extensions(getParam→"email")로 이미 반환하므로 일반 오류만 보이는 현상이 생기지 않는다.

### rw-17

- 요청: 이메일을 기억하지 못하는 고객이 많으니 로그인할 때 이메일 대신 사용자 이름으로도 들어올 수 있게 바꿔 주세요.
- 정답: `UsersApi.java`, `UserMutation.java`, `UserRepository.java`
- Codex 판정: 동의 — login과 findByUsername으로 세 파일을 직접 찾을 수 있으며, GraphQL 인자를 바꾸는 경우 스키마는 매니페스트 밖이다.
- JS 판정: 맞음 — UsersApi.java:49 findByEmail과 LoginParam(73-75 @Email), UserMutation.java:58 findByEmail을 바꿔야 하며 UserRepository.java:12 findByUsername을 재사용한다.

### rw-18

- 요청: 팔로우 피드에서도 관심 있는 태그를 골라 그 태그가 붙은 글만 볼 수 있게 해 주세요.
- 정답: `ArticlesApi.java`, `ArticleQueryService.java`, `ArticleReadService.java`, `ArticleReadService.xml`
- Codex 판정: 빠진 파일 (넣어라 ArticleDatafetcher.java) — GraphQL 피드는 별도 커서 조회를 쓰므로 데이터페처와 매니페스트 밖 스키마에서도 태그 인자를 연결해야 한다.
- JS 판정: 맞음 — ArticlesApi.java:40-46 getFeed → ArticleQueryService.java:113-123 findUserFeed → ArticleReadService.java:29-35 → ArticleReadService.xml:93-106 피드·건수 쿼리에 태그 조건을 연결해야 한다; GraphQL은 요청 밖이다. [JS 직접 동의한 표본]

### rw-19

- 요청: 글 상세의 댓글이 작성된 순서대로 나오지 않고 가끔 섞여서 보이니 오래된 댓글부터 차례대로 나오게 고쳐 주세요.
- 정답: `CommentReadService.xml`, `CommentQueryService.java`
- Codex 판정: 동의 — 댓글 조회 파일은 이름으로 직접 찾을 수 있으며, GraphQL에도 오래된 순을 적용하려면 같은 매퍼의 커서 비교 방향을 함께 맞춰야 한다.
- JS 판정: 맞음 — CommentReadService.xml:20-23 findByArticleId에 정렬이 없고 CommentQueryService.java:37-54가 REST 댓글 목록 순서를 유지하는지 확인해야 한다.

### rw-20

- 요청: 개인정보 보호를 위해 로그인하지 않은 방문자는 회원 프로필을 볼 수 없게 해 주세요.
- 정답: `WebSecurityConfig.java`, `ProfileDatafetcher.java`, `SecurityUtil.java`, `AuthenticationException.java`
- Codex 판정: 동의 — 프로필 화면의 조회 진입점 기준으로 REST 공개 경로와 GraphQL 프로필 조회에 각각 인증 검사가 필요하다.
- JS 판정: 맞음 — WebSecurityConfig.java:59 GET /profiles/** permitAll, GraphQL은 /graphql permitAll(53행)이라 ProfileDatafetcher.java:51-70에서 SecurityUtil.java:10-18·AuthenticationException.java로 비로그인 거부가 필요하다.

### rw-21

- 요청: 새로 가입한 회원이 첫 화면에서 볼 글이 없어 이탈하니, 가입하면 공식 안내 계정을 자동으로 팔로우하게 해 주세요.
- 정답: `UserService.java`, `UserRepository.java`, `FollowRelation.java`
- Codex 판정: 동의 — 두 가입 경로가 공통 UserService를 사용하며, 기존 사용자 조회와 FollowRelation 저장을 재사용할 수 있다.
- JS 판정: 맞음 — UserService.java:34-44 createUser에서 UserRepository.java:12,16 findByUsername·saveRelation과 FollowRelation.java:12 생성자를 사용한다.

### rw-22

- 요청: 글 목록의 각 글에 댓글이 몇 개 달렸는지도 함께 보여 주세요.
- 정답: `ArticleQueryService.java`, `CommentReadService.java`, `CommentReadService.xml`
- Codex 판정: 빠진 파일 (넣어라 ArticleDatafetcher.java) — GraphQL 글 목록은 응답 필드를 직접 조립하므로 댓글 수를 매핑해야 하며, DTO와 스키마는 매니페스트 밖이다.
- JS 판정: 맞음 — ArticleQueryService.java:125-131 fillExtraInfo에 글별 댓글 수를 채우고 CommentReadService.java/.xml에 집계 쿼리를 추가해야 한다; GraphQL은 요청 밖이다.

### rw-23

- 요청: 팔로우하지 않은 사람을 팔로우 취소하면 찾을 수 없다는 오류가 나는데, 이때도 오류 없이 현재 프로필 상태를 그대로 돌려주세요.
- 정답: `ProfileApi.java`, `RelationMutation.java`
- Codex 판정: 동의 — 두 취소 경로가 관계 부재를 404로 처리하므로 대상 회원이 존재할 때 프로필을 반환하도록 바꿔야 한다.
- JS 판정: 맞음 — ProfileApi.java:57-64와 RelationMutation.java:45-53이 관계가 없을 때 ResourceNotFoundException을 던진다.

### rw-24

- 요청: 새 방식 앱에서 목록 개수를 지정하지 않고 요청하면 중국어 안내 문구가 나오니 한국어 안내로 바꿔 주세요.
- 정답: `ArticleDatafetcher.java`, `CommentDatafetcher.java`
- Codex 판정: 동의 — GraphQL 글·댓글 데이터페처 양쪽에 개수 미지정 시 던지는 중국어 문구가 들어 있다.
- JS 판정: 맞음 — ArticleDatafetcher.java:50,96,146,200,256과 CommentDatafetcher.java:59에 중국어 예외 문구가 있다.

### rw-25

- 요청: 새 방식 앱의 무한 스크롤에서 한 번에 너무 많은 글이나 댓글을 요청하는 경우가 있으니 최대 50건으로 제한하고 초과하면 거절해 주세요.
- 정답: `CursorPageParameter.java`, `ArticleDatafetcher.java`, `CommentDatafetcher.java`
- Codex 판정: 불필요 파일 (빼라 ArticleDatafetcher.java, CommentDatafetcher.java) — 글·댓글 목록이 모두 CursorPageParameter를 생성하므로 공통 생성자에서 50건 초과를 거절하면 된다.
- JS 판정: 맞음 — CursorPageParameter.java:10 MAX_LIMIT=1000은 보정만 하고 거절하지 않으며, 개수 검증·거절은 ArticleDatafetcher.java:49-51 등·CommentDatafetcher.java:58-60에서 이뤄지므로 세 파일을 보고 고쳐야 한다. [JS 직접 동의한 표본]

### rw-26

- 요청: 글 제목을 수정할 때는 이미 있는 다른 글과 같은 제목으로 바꿀 수 있어 글 주소가 겹치는 문제가 생기니 막아 주세요.
- 정답: `UpdateArticleParam.java`, `DuplicatedArticleConstraint.java`, `DuplicatedArticleValidator.java`, `ArticleCommandService.java`
- Codex 판정: 동의 — 기존 제약은 생성용이므로 수정에 재사용하려면 제목 생략과 현재 글의 기존 주소를 허용해야 한다.
- JS 판정: 맞음 — UpdateArticleParam.java:13 title에 검증이 없고, DuplicatedArticleConstraint.java:13·DuplicatedArticleValidator.java:15-17(null·자기 글 처리)과 ArticleCommandService.java:30 @Valid 진입점을 함께 봐야 한다.

### rw-27

- 요청: 같은 태그가 대소문자나 앞뒤 공백 차이로 여러 개 생기고 있으니, 글을 쓸 때 태그 이름을 정리해서 같은 태그로 묶이게 바꿔 주세요.
- 정답: `Tag.java`, `Article.java`, `MyBatisArticleRepository.java`
- Codex 판정: 빠진 파일 (넣어라 ArticleMapper.xml) — 새 입력을 정규화해도 findTag의 정확 일치 쿼리로는 기존 대소문자·공백 변형을 재사용할 수 없다.
- JS 판정: 맞음 — Tag.java:15-18 이름 정규화, Article.java:45 HashSet 중복 제거가 정규화 전 문자열 기준이라 변경 필요, MyBatisArticleRepository.java:29-41 createNew의 findTag 기준 확인이 필요하다; 기존 데이터 정리는 요청 밖이다.

### rw-28

- 요청: 로그인 인증값을 보낼 때 정해진 접두어 형식이 아니면 받아들이지 않도록 기준을 통일해 주세요.
- 정답: `JwtTokenFilter.java`, `CurrentUserApi.java`, `MeDatafetcher.java`
- Codex 판정: 동의 — JWT 필터가 접두어를 검증할 지점이며, REST와 GraphQL의 현재 회원 응답도 헤더를 별도로 파싱해 확인이 필요하다.
- JS 판정: 맞음 — JwtTokenFilter.java:50-61 getTokenString이 접두어를 검사하지 않고, CurrentUserApi.java:37·MeDatafetcher.java:39가 헤더를 split(" ")[1]로 따로 파싱해 통일 대상이다.

### rw-29

- 요청: 회원정보를 수정하면 로그인 유지 기간이 새로 시작되도록, 수정 결과와 함께 새 인증값을 내려 주세요.
- 정답: `CurrentUserApi.java`, `JwtService.java`
- Codex 판정: 동의 — REST 수정 응답은 받은 토큰을 그대로 돌려주고, GraphQL 수정 응답은 이미 JwtService로 토큰을 발급한다.
- JS 판정: 맞음 — CurrentUserApi.java:48이 받은 토큰을 그대로 돌려주므로 JwtService.java:9 toToken으로 새 토큰을 발급해야 한다.

### rw-30

- 요청: 입력값 오류가 났을 때 항목별 안내 문구만 오는데, 화면에서 구분할 수 있도록 오류 종류도 함께 내려 주세요.
- 정답: `ErrorResourceSerializer.java`, `FieldErrorResource.java`, `ErrorResource.java`
- Codex 판정: 빠진 파일 (넣어라 GraphQLCustomizeExceptionHandler.java) — GraphQL 오류 변환기도 항목별 코드를 버리고 메시지만 내보내므로 같은 응답 요구를 적용하려면 수정해야 한다.
- JS 판정: 맞음 — ErrorResourceSerializer.java:20-25가 message만 출력하고, FieldErrorResource.java:13 code와 ErrorResource.java:13 구조를 확인해야 한다; CustomizeExceptionHandler는 이미 code를 채운다(38,93행).

### rw-31

- 요청: 다른 사람 글이나 댓글을 수정·삭제하려 할 때 권한이 없다는 안내 문구가 없이 거절만 되니, 일반 앱과 새 방식 앱 모두에서 안내를 보여 주세요.
- 정답: `NoAuthorizationException.java`, `CustomizeExceptionHandler.java`, `GraphQLCustomizeExceptionHandler.java`
- Codex 판정: 동의 — 기존 글 수정·삭제와 댓글 삭제가 공통 권한 예외를 던지며, 두 응답 처리기에서 사용자 메시지를 전달할 수 있다.
- JS 판정: 맞음 — NoAuthorizationException.java:6-7은 메시지 없는 403이고, CustomizeExceptionHandler.java에 처리기가 없으며 GraphQLCustomizeExceptionHandler.java:33-67도 매핑하지 않아 세 파일 수정이 필요하다.

### rw-32

- 요청: 회원 프로필 화면에서 그 사람이 팔로우하고 있는 회원 목록을 볼 수 있게 해 주세요.
- 정답: `ProfileApi.java`, `ProfileQueryService.java`, `UserRelationshipQueryService.java`, `UserRelationshipQueryService.xml`
- Codex 판정: 빠진 파일 (넣어라 ProfileDatafetcher.java) — 프로필의 팔로잉 목록을 GraphQL에서도 볼 수 있도록 프로필 조회 경로와 매니페스트 밖 스키마에 연결해야 한다.
- JS 판정: 맞음 — ProfileApi.java에 팔로잉 목록 경로를 추가하고 ProfileQueryService.java·UserRelationshipQueryService.java:15/.xml:15-17 followedUsers를 활용해 프로필 목록을 조립한다.

### rw-33

- 요청: 댓글에 오타가 있어도 지우고 다시 써야 하는 불편이 있으니, 댓글 쓴 사람이 직접 내용을 고칠 수 있게 해 주세요.
- 정답: `CommentsApi.java`, `Comment.java`, `CommentRepository.java`, `MyBatisCommentRepository.java`, `CommentMapper.java`, `CommentMapper.xml`, `AuthorizationService.java`
- Codex 판정: 빠진 파일 (넣어라 CommentMutation.java, CommentReadService.xml, TransferData.xml, CommentDatafetcher.java) — GraphQL 수정 진입점과 매니페스트 밖 스키마가 필요하며, 양쪽 조회 경로에서 작성 시각을 수정 시각으로 반환하는 매핑도 고쳐야 한다.
- JS 판정: 맞음 — Comment.java:12-25에 본문 수정 메서드가 없고 CommentRepository.java·MyBatisCommentRepository.java:20-22(insert만)·CommentMapper.java/.xml에 update가 없으며, AuthorizationService.java:12-14 canWriteComment는 글 작성자도 허용해 수정 규칙을 따로 봐야 한다; CommentsApi.java에 수정 경로 추가. [JS 직접 동의한 표본]

### rw-34

- 요청: 글 목록에서 태그를 하나만 고를 수 있어 불편하니, 여러 태그를 골라 그중 하나라도 붙은 글을 모두 볼 수 있게 해 주세요.
- 정답: `ArticlesApi.java`, `ArticleQueryService.java`, `ArticleReadService.java`, `ArticleReadService.xml`, `ArticleDatafetcher.java`
- Codex 판정: 동의 — 각 계층의 tag·withTag 인자와 태그 SQL로 파일을 직접 찾을 수 있으며, GraphQL 스키마는 매니페스트 밖이다.
- JS 판정: 맞음 — ArticlesApi.java:52 tag, ArticleQueryService.java:54-111, ArticleReadService.java:16-41, ArticleReadService.xml:50-51,110-111 태그 조건, ArticleDatafetcher.java:253 withTag가 각 계층의 단일 태그 경로다.

### rw-35

- 요청: 새 방식 앱의 팔로우 피드에서 태그가 많이 붙은 글이 섞이면 한 번에 보이는 글 수가 줄고 다음 페이지가 있는지 표시도 틀리니 고쳐 주세요.
- 정답: `ArticleReadService.xml`, `ArticleReadService.java`, `ArticleQueryService.java`, `CursorPager.java`, `ArticleDatafetcher.java`
- Codex 판정: 불필요 파일 (빼라 ArticleReadService.java, ArticleQueryService.java) — 기존 SQL에서 글 행을 먼저 제한하고 태그를 조인하면 되므로 별도 ID 조회 메서드와 자바 서비스 재구성은 선택 사항이다.
- JS 판정: 맞음 — ArticleReadService.xml:134-155가 태그 조인 행 단위로 limit하고, ArticleQueryService.java:86-96 hasExtra·CursorPager.java:12-22·ArticleDatafetcher.java:359-369가 다음 페이지 표시를 결정하며 ArticleReadService.java:32-33 조회 계약을 함께 본다. [JS 직접 동의한 표본]

### rw-36

- 요청: 회원 프로필에 개인 홈페이지나 블로그 주소를 적을 수 있는 항목을 추가해 주세요.
- 정답: `User.java`, `UpdateUserParam.java`, `UserService.java`, `UserMapper.xml`, `UserMutation.java`
- Codex 판정: 빠진 파일 (넣어라 ProfileQueryService.java, ProfileDatafetcher.java) — 저장한 주소를 표시하려면 프로필 조회와 GraphQL 응답에도 연결해야 하며, DTO·스키마·신규 마이그레이션은 매니페스트 밖이다.
- JS 판정: 틀림 (빠진 파일) — User.java·UpdateUserParam.java·UserService.java:46-56·UserMapper.xml·UserMutation.java:78-85로 저장은 되지만, 프로필 응답은 ProfileQueryService.java:23-31이 ProfileData를 필드별로 조립해 새 주소가 프로필에 나오지 않으므로 이 파일도 바꿔야 한다. [JS 직접 동의한 표본]
- 고친 정답: `User.java`, `UpdateUserParam.java`, `UserService.java`, `UserMapper.xml`, `UserMutation.java`, `ProfileQueryService.java`

### rw-37

- 요청: 글을 지워도 그 글의 댓글·좋아요·태그 연결 기록이 저장소에 그대로 남아 쌓이니, 글 삭제 시 함께 정리되게 고쳐 주세요.
- 정답: `ArticleApi.java`, `ArticleMutation.java`, `ArticleRepository.java`, `MyBatisArticleRepository.java`, `ArticleMapper.java`, `ArticleMapper.xml`
- Codex 판정: 동의 — 두 삭제 진입점이 같은 저장소 메서드를 호출하며, 현재 SQL은 글 행만 삭제하므로 연관 행 정리를 그 경로에 넣을 수 있다.
- JS 판정: 맞음 — ArticleApi.java:75·ArticleMutation.java:112가 ArticleRepository.remove를 호출하고 MyBatisArticleRepository.java:54-56·ArticleMapper.xml:32-34가 articles 행만 지운다(V1 스키마에 FK·cascade 없음).

### rw-38

- 요청: 새 방식 앱에서 글의 댓글을 몇 개씩 나눠 보려 해도 댓글이 한꺼번에 다 나오고 다음 페이지가 있다고 잘못 표시되니 고쳐 주세요.
- 정답: `CommentReadService.xml`, `CommentReadService.java`, `CommentQueryService.java`, `CursorPageParameter.java`, `CommentDatafetcher.java`
- Codex 판정: 동의 — 커서 쿼리에서 요청 수보다 한 건 더 조회하도록 제한하면 서비스의 초과분 제거와 다음 페이지 계산이 맞아진다.
- JS 판정: 맞음 — CommentReadService.xml:24-41 findByArticleIdWithCursor에 limit이 없어 CommentQueryService.java:76-79가 한 건만 제거하고 hasNext=true가 되며, CursorPageParameter.java:25 getQueryLimit 사용과 CommentDatafetcher.java:102-112 페이지 정보를 확인한다.

### rw-39

- 요청: 회원 프로필 화면에서 그 사람이 지금까지 남긴 댓글을 최신순으로 모아 볼 수 있게 해 주세요.
- 정답: `ProfileApi.java`, `CommentQueryService.java`, `CommentReadService.java`, `CommentReadService.xml`, `UserRepository.java`, `Page.java`
- Codex 판정: 빠진 파일 (넣어라 CommentDatafetcher.java) — GraphQL에서도 프로필 작성 댓글을 조회하려면 댓글 데이터페처와 매니페스트 밖 스키마에 조회 필드를 추가해야 한다.
- JS 판정: 틀림 (불필요 파일) — ProfileApi·CommentQueryService·CommentReadService.java/.xml·UserRepository.findByUsername으로 작성자 댓글 최신순 조회가 가능하며, 요청에 페이지 나누기가 없어 Page.java는 수정·참조가 필요 없는 선택 구성요소다.
- 고친 정답: `ProfileApi.java`, `CommentQueryService.java`, `CommentReadService.java`, `CommentReadService.xml`, `UserRepository.java`

### rw-40

- 요청: 새 방식 앱에서 로그인하지 않은 채 글쓰기·댓글·팔로우를 하면 로그인하라는 안내 대신 서버 내부 오류처럼 보이니 고쳐 주세요.
- 정답: `GraphQLCustomizeExceptionHandler.java`, `AuthenticationException.java`, `ArticleMutation.java`, `CommentMutation.java`, `RelationMutation.java`, `SecurityUtil.java`
- Codex 판정: 동의 — 글쓰기·댓글·팔로우가 공통 인증 예외를 던지지만 GraphQL 처리기에 해당 예외의 매핑이 없다.
- JS 판정: 맞음 — ArticleMutation.java:38 등·CommentMutation.java:34,52·RelationMutation.java:27,42가 SecurityUtil.getCurrentUser 실패 시 메시지 없는 AuthenticationException을 던지고 GraphQLCustomizeExceptionHandler.java:33-67에 매핑이 없어 기본(내부 오류) 처리된다.

## mall-tiny

### mt-01

- 요청: 로그인 연장을 요청했을 때 최근 30분 안에 이미 연장된 경우 기존 것을 그대로 돌려주는데, 이 기준을 10분으로 줄여 주세요.
- 정답: `JwtTokenUtil.java`
- Codex 판정: 동의 — refreshHeadToken이 기존 토큰을 반환할 기준으로 30분을 직접 전달합니다.
- JS 판정: 맞음 — JwtTokenUtil.java:147 refreshHeadToken이 tokenRefreshJustBefore(token,30*60)로 30분 기준을 직접 넘김; 이 값만 바꾸면 됨

### mt-02

- 요청: 목록 화면에서 전체 건수가 한 페이지 크기로 딱 나누어떨어질 때 빈 마지막 페이지가 하나 더 있는 것처럼 표시되는 문제를 고쳐 주세요.
- 정답: `CommonPage.java`
- Codex 판정: 동의 — CommonPage의 총건수 나누기 페이지 크기 계산에 항상 1을 더해 정확히 나누어떨어질 때 빈 페이지를 만듭니다.
- JS 판정: 맞음 — CommonPage.java:27 totalPage=total/size+1 계산이 원인이며 이 파일만 수정

### mt-03

- 요청: 입력값 검증에 실패했을 때 응답 코드가 찾을 수 없음을 뜻하는 404로 나가고 있는데, 잘못된 요청을 뜻하는 400으로 바꿔 주세요.
- 정답: `ResultCode.java`
- Codex 판정: 동의 — 응답 본문의 검증 실패 코드는 ResultCode.VALIDATE_FAILED의 404에서 나옵니다.
- JS 판정: 맞음 — ResultCode.java:10 VALIDATE_FAILED(404,...)를 CommonResult.validateFailed가 사용; 코드 값만 400으로 변경

### mt-04

- 요청: 아무 외부 사이트에서나 우리 관리 시스템을 호출할 수 있는 상태인데, 회사가 운영하는 도메인에서 온 요청만 허용되도록 제한해 주세요.
- 정답: `GlobalCorsConfig.java`
- Codex 판정: 빠진 파일 (넣어라 RestAuthenticationEntryPoint.java, RestfulAccessDeniedHandler.java) — 인증 실패와 권한 거부 응답도 각각 출처에 *를 설정합니다. 전역 허용 목록을 적용할 때 두 응답 경로도 수정해야 합니다. [필터 등록 순서](https://github.com/spring-projects/spring-boot/blob/v2.7.5/spring-boot-project/spring-boot/src/main/java/org/springframework/boot/web/servlet/ServletContextInitializerBeans.java#L155-L185)
- JS 판정: 맞음 — GlobalCorsConfig.java:23 addAllowedOriginPattern("*")가 허용 출처를 정함; 거부·미인증 핸들러의 ACAO:*(RestAuthenticationEntryPoint.java:20 등)는 오류 본문만 노출하고 정상 호출은 CorsFilter에서 차단되므로 필수 수정 아님

### mt-05

- 요청: 메뉴 전체를 계층 구조로 보여줄 때 같은 단계의 메뉴들이 정렬 순서 값에 따라 위에서부터 차례대로 나오게 해 주세요.
- 정답: `UmsMenuServiceImpl.java`
- Codex 판정: 동의 — 트리의 루트와 자식이 같은 원본 목록을 쓰므로 해당 목록에 메뉴 관리의 sort 순서를 적용할 수 있습니다.
- JS 판정: 맞음 — UmsMenuServiceImpl.java:67-90 treeList가 정렬 없는 list()로 루트·자식을 만듦; 여기에 sort 정렬 추가

### mt-06

- 요청: 신규 관리자 계정을 등록할 때 비밀번호는 최소 8자 이상이어야 한다는 규칙을 적용해 주세요.
- 정답: `UmsAdminParam.java`
- Codex 판정: 동의 — 등록 API가 UmsAdminParam을 검증하므로 기존 필수 검사에 최소 길이 8자를 추가할 수 있습니다.
- JS 판정: 맞음 — UmsAdminController.java:51 register가 @Validated UmsAdminParam을 받음; UmsAdminParam.java:20-22 password에 길이 제약 추가

### mt-07

- 요청: 기능 분류 전체 목록에서 정렬 순서가 같은 분류끼리는 최근에 만든 분류가 먼저 보이도록 해 주세요.
- 정답: `UmsResourceCategoryServiceImpl.java`
- Codex 판정: 동의 — 분류 listAll의 sort 내림차순 뒤에 createTime 내림차순을 추가하면 됩니다.
- JS 판정: 맞음 — UmsResourceCategoryServiceImpl.java:21-24 listAll이 sort 내림차순만 적용; createTime 보조 정렬 추가

### mt-08

- 요청: 목록을 한 번에 너무 많이 요청하면 시스템이 느려지니 어떤 목록이든 한 페이지에 최대 100건까지만 조회되도록 제한해 주세요.
- 정답: `MyBatisConfig.java`
- Codex 판정: 동의 — 페이지 조회는 공통 PaginationInnerInterceptor를 사용합니다. maxLimit은 음수 크기와 상한 초과 크기에 적용됩니다. [MyBatis-Plus 상한 처리](https://github.com/baomidou/mybatis-plus/blob/v3.5.1/mybatis-plus-extension/src/main/java/com/baomidou/mybatisplus/extension/plugins/inner/PaginationInnerInterceptor.java#L420-L429)
- JS 판정: 맞음 — MyBatisConfig.java:23 모든 Page 조회가 공통 PaginationInnerInterceptor를 거침(mybatis-plus 3.5.1); maxLimit 지정으로 해결

### mt-09

- 요청: 관리자가 자신의 최근 로그인 이력(접속 시각, 접속 위치)을 페이지 단위로 확인할 수 있는 기능을 추가해 주세요.
- 정답: `UmsAdminController.java`, `UmsAdminService.java`, `UmsAdminServiceImpl.java`, `UmsAdminLoginLogMapper.java`, `UmsAdminLoginLog.java`, `CommonPage.java`
- Codex 판정: 동의 — 관리자·로그인 이력·페이지 어휘로 파일을 찾을 수 있습니다. 기존 기록은 IP를 저장하고 address는 채우지 않습니다.
- JS 판정: 맞음 — UmsAdminServiceImpl.java:125-134 로그인 이력 저장(loginLogMapper)과 UmsAdminLoginLog 필드(adminId·createTime·ip·address)를 보고 컨트롤러·서비스에 페이지 조회와 CommonPage 변환을 추가

### mt-10

- 요청: 관리자 계정을 사용 중지로 바꿔도 이미 로그인해 있던 사람은 계속 시스템을 쓸 수 있는데, 중지되는 즉시 모든 요청이 막히도록 고쳐 주세요.
- 정답: `JwtAuthenticationTokenFilter.java`, `AdminUserDetails.java`, `UmsAdminController.java`, `UmsAdminServiceImpl.java`, `UmsAdminCacheServiceImpl.java`
- Codex 판정: 동의 — JWT 필터는 요청마다 사용자 정보를 읽습니다. 상태 변경 후 관리자 캐시를 지우므로 인증을 설정하기 전에 isEnabled()를 확인할 수 있습니다.
- JS 판정: 맞음 — JwtAuthenticationTokenFilter.java:47-52가 isEnabled 확인 없이 인증 설정; AdminUserDetails.java:59 isEnabled, 상태 변경 경로 UmsAdminController.java:177→UmsAdminServiceImpl.update:181 delAdmin→UmsAdminCacheServiceImpl.java:44가 즉시 반영 여부를 결정

### mt-11

- 요청: 권한 대상 기능의 주소를 바꾸거나 기능을 삭제했을 때, 이미 로그인해 있는 관리자들의 접근 허용 여부에도 곧바로 반영되도록 보장해 주세요.
- 정답: `UmsResourceController.java`, `UmsResourceServiceImpl.java`, `DynamicSecurityMetadataSource.java`, `UmsAdminCacheServiceImpl.java`, `UmsAdminMapper.java`, `UmsAdminMapper.xml`, `MallSecurityConfig.java`
- Codex 판정: 동의 — 기능 변경은 경로 규칙과 관리자 권한 캐시 양쪽에 반영됩니다. 삭제로 규칙이 사라진 경로에는 현재 미등록 경로 정책이 적용됩니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 이미 구현됨: UmsResourceController.java:52,73에서 수정·삭제 후 clearDataSource, UmsResourceServiceImpl.java:35,42에서 delResourceListByResource로 관련 관리자 권한 캐시 삭제, 필터는 요청마다 권한을 다시 읽음

### mt-12

- 요청: 역할을 삭제해도 그 역할에 걸려 있던 메뉴·기능 권한 배정과 관리자 배정 정보가 그대로 남아 데이터가 꼬이니, 역할 삭제 시 함께 정리되게 해 주세요.
- 정답: `UmsRoleServiceImpl.java`, `UmsRoleMenuRelationService.java`, `UmsRoleResourceRelationService.java`, `UmsAdminRoleRelationService.java`, `UmsAdminCacheServiceImpl.java`, `UmsRoleMenuRelation.java`, `UmsRoleResourceRelation.java`, `UmsAdminRoleRelation.java`
- Codex 판정: 동의 — 역할 삭제에 세 연결의 정리가 필요합니다. 캐시 구현은 관리자-역할 연결로 대상을 찾으므로 연결 삭제 순서가 중요합니다.
- JS 판정: 맞음 — UmsRoleServiceImpl.java:48-51 delete가 역할만 지우고 캐시 삭제(UmsAdminCacheServiceImpl.java:71-79는 관리자-역할 연결로 대상 조회)를 함; 세 연결 서비스·모델로 역할 번호 기준 정리 추가(캐시 삭제 후)

### mt-13

- 요청: 역할을 사용 중지로 바꾸면 그 역할을 가진 관리자에게서 해당 역할의 메뉴와 기능 권한이 즉시 빠지도록 해 주세요.
- 정답: `UmsRoleController.java`, `UmsAdminCacheService.java`, `UmsResourceMapper.xml`, `UmsMenuMapper.xml`, `UmsRole.java`
- Codex 판정: 동의 — 두 관리자별 권한 쿼리 모두 역할 상태를 확인해야 합니다. 전용 상태 API와 일반 수정 API 모두 기능 권한 캐시를 무효화해야 합니다.
- JS 판정: 맞음 — UmsRoleController.java:87-91 상태 변경이 updateById만 호출하고 캐시 무효화 없음; UmsResourceMapper.xml:15-33·UmsMenuMapper.xml:18-39 관리자별 쿼리에 r.status 조건 없음; UmsAdminCacheService.delResourceListByRole 사용

### mt-14

- 요청: 아래에 하위 메뉴가 남아 있는 메뉴는 삭제할 수 없게 막고, 삭제되는 메뉴는 모든 역할의 메뉴 배정에서도 함께 빠지게 해 주세요.
- 정답: `UmsMenuController.java`, `UmsMenuService.java`, `UmsMenuServiceImpl.java`, `UmsRoleMenuRelationService.java`, `UmsRoleMenuRelation.java`, `Asserts.java`
- Codex 판정: 동의 — 현재 삭제는 removeById를 바로 호출합니다. 서비스 삭제 경로에서 자식 메뉴를 검사하고 역할 배정을 함께 정리할 수 있습니다.
- JS 판정: 맞음 — UmsMenuController.java:68 delete가 removeById 직접 호출; 서비스에 하위 메뉴 검사(Asserts)와 UmsRoleMenuRelation menuId 기준 연결 삭제 구현 필요

### mt-15

- 요청: 로그인한 관리자 화면의 메뉴 목록에 숨김 처리한 메뉴까지 나오고 있는데, 숨김 메뉴는 빠지도록 바꿔 주세요.
- 정답: `UmsAdminController.java`, `UmsRoleService.java`, `UmsRoleServiceImpl.java`, `UmsMenuMapper.java`, `UmsMenuMapper.xml`, `UmsMenu.java`
- Codex 판정: 동의 — 로그인 정보의 메뉴는 역할 서비스를 거쳐 관리자별 getMenuList 쿼리에서 가져옵니다. 숨김 조건을 그 쿼리에 적용할 수 있습니다.
- JS 판정: 맞음 — UmsAdminController.java:99 menus는 UmsRoleServiceImpl.java:66-68→UmsMenuMapper.getMenuList→UmsMenuMapper.xml:18-39(hidden 조건 없음); UmsMenu.hidden 의미 확인

### mt-16

- 요청: 기능 분류 안에 등록된 기능이 남아 있으면 그 분류를 삭제하지 못하게 막고, 왜 삭제되지 않는지 안내해 주세요.
- 정답: `UmsResourceCategoryController.java`, `UmsResourceCategoryService.java`, `UmsResourceCategoryServiceImpl.java`, `UmsResourceMapper.java`, `UmsResource.java`, `Asserts.java`
- Codex 판정: 동의 — 분류 삭제 전에 UmsResource.categoryId로 소속 기능을 확인하고 Asserts로 거부 사유를 전달할 수 있습니다.
- JS 판정: 맞음 — UmsResourceCategoryController.java:65 removeById 직접 호출; 서비스에 UmsResource.categoryId 기준 소속 기능 수 확인 후 Asserts로 거부

### mt-17

- 요청: 캐시 서버가 잠시 끊겨도 관리자 로그인과 권한 확인이 멈추지 않도록, 원래 의도된 캐시 장애 무시 처리가 실제로 적용되게 고쳐 주세요.
- 정답: `RedisCacheAspect.java`, `UmsAdminCacheService.java`
- Codex 판정: 동의 — RedisCacheAspect와 UmsAdminCacheService는 캐시 장애와 관리자 캐시 어휘로 찾을 수 있습니다. 포인트컷은 현재 서비스 패키지와 다릅니다.
- JS 판정: 맞음 — RedisCacheAspect.java:27 포인트컷이 com.macro.mall.tiny.service.*CacheService로 실제 위치(modules.ums.service.UmsAdminCacheService)와 달라 미적용; aop 스타터는 pom.xml:46에 있음

### mt-18

- 요청: 접근 권한이 없어 거절될 때 응답에 어떤 주소에 대한 접근이 거절되었는지도 함께 알려 주세요.
- 정답: `RestfulAccessDeniedHandler.java`, `CommonResult.java`
- Codex 판정: 동의 — 권한 거부 핸들러가 요청 객체를 받으며 CommonResult.forbidden이 추가 응답 데이터를 받을 수 있습니다.
- JS 판정: 맞음 — RestfulAccessDeniedHandler.java:26 forbidden(e.getMessage())만 반환; CommonResult.java:97 forbidden(T data)로 요청 주소를 data에 담음

### mt-19

- 요청: 메뉴 관리 목록에서 숨김 메뉴만 또는 표시 중인 메뉴만 골라서 볼 수 있게 해 주세요.
- 정답: `UmsMenuController.java`, `UmsMenuService.java`, `UmsMenuServiceImpl.java`
- Codex 판정: 동의 — 메뉴 페이지 API가 숨김 조건을 받아 서비스의 상위 메뉴 조회 조건에 전달할 수 있습니다.
- JS 판정: 맞음 — UmsMenuController.java:79-83 list(parentId,...)와 UmsMenuServiceImpl.java:57-62 조회 조건에 hidden 필터 추가, 서비스 인터페이스 시그니처 변경

### mt-20

- 요청: 기능 권한 전체 목록을 분류별로 묶어서 한눈에 볼 수 있게 해 주세요.
- 정답: `UmsResourceController.java`, `UmsResourceService.java`, `UmsResourceServiceImpl.java`, `UmsResourceCategoryService.java`
- Codex 판정: 동의 — 기능과 분류 어휘로 두 서비스와 기능 목록 진입점을 찾을 수 있습니다. 분류 서비스가 이름과 표시 순서를 제공합니다.
- JS 판정: 맞음 — UmsResourceController.java:93-99 listAll이 평면 목록; UmsResourceServiceImpl에 categoryId별 묶음 구현, 분류 이름·순서는 UmsResourceCategoryService.listAll 사용

### mt-21

- 요청: 관리자 계정을 삭제해도 그 사람에게 배정되어 있던 역할 정보가 그대로 남으니 계정 삭제 시 함께 지워지게 해 주세요.
- 정답: `UmsAdminServiceImpl.java`, `UmsAdminRoleRelationService.java`, `UmsAdminRoleRelation.java`
- Codex 판정: 동의 — 관리자와 역할 배정 어휘가 삭제 서비스 및 연결 타입과 일치합니다. 기존 updateRole에 관리자 ID 기준 연결 삭제가 있습니다.
- JS 판정: 맞음 — UmsAdminServiceImpl.java:185-191 delete가 연결을 지우지 않음; updateRole(197-199)과 같은 UmsAdminRoleRelation adminId 조건으로 adminRoleRelationService.remove 추가

### mt-22

- 요청: 비밀번호 변경 시 새 비밀번호를 한 번 더 입력받아 두 값이 다르면 변경을 거절하고 안내 문구를 보여 주세요.
- 정답: `UpdateAdminPasswordParam.java`, `UmsAdminController.java`
- Codex 판정: 동의 — 비밀번호 변경 DTO에 확인 값을 추가하고 컨트롤러에서 서비스 호출 전에 두 값을 검증할 수 있습니다.
- JS 판정: 맞음 — UpdateAdminPasswordParam.java:15-24에 확인 필드 추가, UmsAdminController.java:148-160 updatePassword에서 불일치 시 failed 반환

### mt-23

- 요청: 권한이 없어 기능 접근이 막힐 때 어떤 관리자가 어떤 기능에 접근하려다 막혔는지 운영 기록에 남겨 주세요.
- 정답: `DynamicAccessDecisionManager.java`, `AdminUserDetails.java`
- Codex 판정: 불필요 파일 (빼라 AdminUserDetails.java) — 거부 지점에서 Authentication.getName()과 요청 경로로 감사 기록을 남길 수 있습니다.
- JS 판정: 맞음 — DynamicAccessDecisionManager.java:38 거부 직전에 authentication 사용자와 needAuthority를 기록; 사용자·권한 표기는 AdminUserDetails.java:26-41에서 정해짐

### mt-24

- 요청: 최고 관리자 역할을 가진 사람은 기능 권한 배정과 상관없이 모든 기능에 접근할 수 있게 해 주세요.
- 정답: `DynamicAccessDecisionManager.java`, `AdminUserDetails.java`, `UmsAdminServiceImpl.java`, `UmsRoleMapper.java`
- Codex 판정: 동의 — 최고 관리자 역할을 기존 관리자별 역할 조회로 확인하고, 요청 인증에 실어 최종 접근 판단에서 사용할 수 있습니다.
- JS 판정: 맞음 — 현재 권한은 AdminUserDetails.java:26-30 기능 목록뿐; UmsAdminServiceImpl.java:257-262 loadUserByUsername에서 UmsRoleMapper.getRoleList로 역할을 실어 DynamicAccessDecisionManager.java:21-38에서 허용 판단

### mt-25

- 요청: 관리자 정보 조회 결과에 암호화된 비밀번호 값이 그대로 노출되는데, 화면 응답에서는 빠지되 로그인 확인은 계속 정상 동작하게 해 주세요.
- 정답: `UmsAdmin.java`, `BaseRedisConfig.java`, `UmsAdminCacheServiceImpl.java`
- Codex 판정: 동의 — 응답과 Redis 모두 UmsAdmin을 직렬화합니다. 캐시 구현은 관리자 객체를 저장하고 로그인 서비스는 그 객체의 비밀번호를 검증합니다.
- JS 판정: 맞음 — UmsAdmin.java:34 password가 응답에 직렬화; BaseRedisConfig.java:42-50 캐시 직렬화기도 같은 Jackson 주석을 따르고 UmsAdminCacheServiceImpl.java:93-101 캐시된 UmsAdmin으로 로그인 비교(UmsAdminServiceImpl.java:104)하므로 함께 조정 필요

### mt-26

- 요청: 상위 메뉴를 다른 메뉴 아래로 옮기면 그 아래 하위 메뉴들의 단계 정보가 예전 값으로 남는 문제를 고쳐 주세요.
- 정답: `UmsMenuServiceImpl.java`, `UmsMenu.java`
- Codex 판정: 동의 — 메뉴 수정은 옮긴 노드의 level만 다시 계산합니다. parentId로 자손을 찾아 단계도 함께 갱신해야 합니다.
- JS 판정: 맞음 — UmsMenuServiceImpl.java:49-54 update가 해당 메뉴 level만 재계산; UmsMenu.parentId/level로 하위 메뉴 연쇄 갱신

### mt-27

- 요청: 같은 이름의 역할이 중복으로 만들어지거나 수정되지 않도록 막고 이미 있는 이름이라고 안내해 주세요.
- 정답: `UmsRoleController.java`, `UmsRoleServiceImpl.java`, `Asserts.java`, `GlobalExceptionHandler.java`
- Codex 판정: 동의 — 역할 생성은 서비스, 수정은 컨트롤러의 updateById를 거칩니다. 수정 시 자기 ID를 제외하고 중복을 검사해야 합니다.
- JS 판정: 맞음 — UmsRoleServiceImpl.java:40-45 create와 UmsRoleController.java:45-47 update(updateById 직접)에 중복 검사 추가, Asserts.fail→GlobalExceptionHandler.java:20-26 응답 변환

### mt-28

- 요청: 역할 목록에서 사용 중인 역할과 사용 중지된 역할을 나누어 볼 수 있게 해 주세요.
- 정답: `UmsRoleController.java`, `UmsRoleService.java`, `UmsRoleServiceImpl.java`
- Codex 판정: 동의 — 역할 페이지 API에서 선택 상태를 받고 키워드 조회에 상태 조건을 추가할 수 있습니다.
- JS 판정: 맞음 — UmsRoleController.java:77-81 list와 UmsRoleServiceImpl.java:55-63 조회 조건에 status 필터 추가, 인터페이스 시그니처 변경 [JS 직접 동의한 표본]

### mt-29

- 요청: 로그인하지 않았거나 인증이 만료된 상태로 요청하면 다시 로그인하라는 한국어 안내 문구가 나가도록 바꿔 주세요.
- 정답: `RestAuthenticationEntryPoint.java`, `CommonResult.java`, `ResultCode.java`
- Codex 판정: 동의 — 미인증 진입점은 예외 문구를 data에 넣고 CommonResult는 ResultCode.UNAUTHORIZED에서 안내 문구를 가져옵니다.
- JS 판정: 맞음 — RestAuthenticationEntryPoint.java:24 CommonResult.unauthorized(…)는 CommonResult.java:90-92에서 ResultCode.UNAUTHORIZED 문구(ResultCode.java:11)를 사용; 진입점 data에는 예외 원문이 들어감

### mt-30

- 요청: 기능 권한을 수정하는 순간 다른 관리자의 요청이 간헐적으로 오류가 나는 문제를 고쳐 주세요.
- 정답: `DynamicSecurityMetadataSource.java`, `UmsResourceController.java`
- Codex 판정: 동의 — 기능 변경 중 공유 권한 맵을 비우고 null로 바꿉니다. 요청이 읽는 맵을 통째로 교체하면 이 경쟁을 피할 수 있습니다.
- JS 판정: 맞음 — DynamicSecurityMetadataSource.java:29-31 clearDataSource가 맵을 비우고 null로 만들어 36-47행 조회와 경쟁; 호출 지점 UmsResourceController.java:38,52,73

### mt-31

- 요청: 서비스를 하위 경로에 배포하면 로그인 없이 열어 둔 주소도 권한 검사에 걸려 막히는 문제를 고쳐 주세요.
- 정답: `DynamicSecurityFilter.java`, `IgnoreUrlsConfig.java`, `DynamicSecurityMetadataSource.java`
- Codex 판정: 동의 — 허용 목록 필터의 getRequestURI()에는 배포 경로가 포함됩니다. 권한 메타데이터의 getRequestUrl()은 배포 경로를 제외합니다. [Spring Security 요청 경로](https://github.com/spring-projects/spring-security/blob/5.7.4/web/src/main/java/org/springframework/security/web/FilterInvocation.java#L120-L126)
- JS 판정: 맞음 — DynamicSecurityFilter.java:51 getRequestURI()는 컨텍스트 경로 포함, DynamicSecurityMetadataSource.java:39 getRequestUrl()은 제외; IgnoreUrlsConfig 목록과 비교 방식 맞춤

### mt-32

- 요청: 권한 대상으로 등록되지 않은 기능은 지금처럼 누구나 쓸 수 있게 두지 말고, 기본적으로 접근이 막히도록 바꿔 주세요.
- 정답: `DynamicAccessDecisionManager.java`, `DynamicSecurityMetadataSource.java`
- Codex 판정: 불필요 파일 (빼라 DynamicAccessDecisionManager.java) — 권한 속성이 비어 있으면 Spring이 decide를 건너뜁니다. 등록 규칙이 없는 경로는 메타데이터 조회 단계에서 거부할 수 있습니다. [Spring Security 인터셉터](https://github.com/spring-projects/spring-security/blob/5.7.4/core/src/main/java/org/springframework/security/access/intercept/AbstractSecurityInterceptor.java#L170-L199)
- JS 판정: 맞음 — 빈 속성이면 AbstractSecurityInterceptor가 decide를 호출하지 않으므로 DynamicSecurityMetadataSource.java:50-51에서 거부 속성을 돌려주고, 그 속성이 거부되는지 DynamicAccessDecisionManager.java:24-38 판단 로직을 읽어야 함(집합은 맞음)

### mt-33

- 요청: 기능 분류를 새로 만들 때 정렬 순서를 비워 두면 기존 분류들 가운데 가장 뒤에 오도록 값이 자동으로 정해지게 해 주세요.
- 정답: `UmsResourceCategoryServiceImpl.java`, `UmsResourceCategory.java`
- Codex 판정: 동의 — 분류는 sort 내림차순으로 표시됩니다. 생성 시 값이 비어 있으면 기존 최솟값보다 작은 값을 정할 수 있습니다.
- JS 판정: 맞음 — UmsResourceCategoryServiceImpl.java:28-31 create에 sort 자동 지정 추가; 목록은 sort 내림차순(23행)이라 기존 최솟값 기준, UmsResourceCategory.sort 확인

### mt-34

- 요청: 개발자용 기능 설명 문서 화면의 제목과 담당자 정보를 우리 회사 정보로 바꾸고 담당자 이메일도 표시되게 해 주세요.
- 정답: `SwaggerConfig.java`, `SwaggerProperties.java`, `BaseSwaggerConfig.java`
- Codex 판정: 동의 — Swagger와 연락처 이메일로 설정·속성·공통 구성을 찾을 수 있습니다. 공통 구성은 이미 contactEmail을 전달합니다.
- JS 판정: 맞음 — SwaggerConfig.java:29-36 값 변경, SwaggerProperties.java:46 contactEmail 존재, BaseSwaggerConfig.java:41에서 Contact에 전달

### mt-35

- 요청: 역할별 기능 권한 확인 화면에서 기능들이 분류별로 모여서 정렬되어 나오게 해 주세요.
- 정답: `UmsResourceMapper.java`, `UmsResourceMapper.xml`
- Codex 판정: 동의 — 역할별 기능을 뜻하는 getResourceListByRoleId가 Java 매퍼와 XML 양쪽에 나타납니다. 해당 쿼리에서 분류 순서를 지정할 수 있습니다.
- JS 판정: 맞음 — UmsRoleServiceImpl.java:76-78 listResource→UmsResourceMapper.getResourceListByRoleId→UmsResourceMapper.xml:35-51(ORDER BY 없음)에 분류 기준 정렬 추가

### mt-36

- 요청: 로그인한 관리자에게 보이는 메뉴 순서가 메뉴 관리에서 정한 정렬 순서와 다르게 나오는 문제를 고쳐 주세요.
- 정답: `UmsMenuMapper.java`, `UmsMenuMapper.xml`
- Codex 판정: 동의 — 메뉴 매퍼에서 관리자 ID로 조회하는 getMenuList 쿼리를 찾을 수 있습니다. sort를 반환하지만 정렬에는 사용하지 않습니다.
- JS 판정: 맞음 — UmsMenuMapper.getMenuList→UmsMenuMapper.xml:18-39가 sort를 조회만 하고 정렬하지 않음; 메뉴 관리는 sort 내림차순(UmsMenuServiceImpl.java:61)

### mt-37

- 요청: 기능 권한의 이름만 바꿨는데도 이미 로그인해 있던 관리자들이 그 기능에 접근하지 못하게 되는 문제를 고쳐 주세요.
- 정답: `AdminUserDetails.java`, `MallSecurityConfig.java`, `DynamicAccessDecisionManager.java`
- Codex 판정: 동의 — 요청에 필요한 권한과 관리자 보유 권한 모두 ID와 이름을 결합합니다. 양쪽 표기를 같은 ID 기준으로 바꾸면 이름 변경의 영향을 없앨 수 있습니다.
- JS 판정: 틀림 (요청 전제가 코드와 맞지 않음) — 문제가 발생하지 않음: 권한은 JWT가 아니라 요청마다 계산(JwtAuthenticationTokenFilter.java:47), 이름 수정 시 UmsResourceServiceImpl.java:35가 관련 관리자 캐시를 지우고 UmsResourceController.java:52가 규칙 맵을 재적재해 양쪽 모두 새 id:name(AdminUserDetails.java:29, MallSecurityConfig.java:47)으로 일치

### mt-38

- 요청: 기능 권한을 등록하거나 수정할 때 존재하지 않는 분류를 고르면 저장되지 않게 막아 주세요.
- 정답: `UmsResourceServiceImpl.java`, `UmsResourceCategoryMapper.java`, `UmsResourceCategory.java`, `Asserts.java`
- Codex 판정: 동의 — 기능 생성·수정 서비스에서 입력 분류 ID의 존재를 확인하고 저장 전에 실패를 반환할 수 있습니다.
- JS 판정: 맞음 — UmsResourceServiceImpl.java:26-37 create/update에 분류 존재 검사 추가(UmsResourceCategoryMapper 조회, 실패 시 Asserts)

### mt-39

- 요청: 예상하지 못한 오류가 나면 내부 오류 내용이 그대로 보이는데, 공통 실패 형식과 안내 문구로 응답되게 바꿔 주세요.
- 정답: `GlobalExceptionHandler.java`, `CommonResult.java`, `ResultCode.java`
- Codex 판정: 동의 — MVC 전역 처리기에 일반 예외용 처리를 추가하고 CommonResult.failed()로 내부 메시지 없이 응답할 수 있습니다.
- JS 판정: 맞음 — GlobalExceptionHandler.java:16-55에 일반 Exception 처리기 없음; CommonResult.failed/ResultCode.FAILED로 공통 형식 응답

### mt-40

- 요청: 로그인할 때 아이디나 비밀번호가 비어 있으면 어떤 항목이 빠졌는지 한국어로 알려 주세요.
- 정답: `UmsAdminLoginParam.java`, `GlobalExceptionHandler.java`
- Codex 판정: 동의 — 로그인 DTO의 필수 검증 문구와 함께 전역 처리기의 영어 필드명 접두 및 첫 오류 선택 방식도 확인해야 합니다.
- JS 판정: 맞음 — UmsAdminLoginParam.java:16-21 @NotEmpty에 한국어 message 지정, GlobalExceptionHandler.java:36 필드명+기본 문구 결합을 함께 수정
