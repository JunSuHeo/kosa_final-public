import { expect, test } from "@playwright/test";
import { resolve } from "node:path";

for (const target of ["Board", "Entry"]) {
  test(`생산계획 ${target} 원본 표에만 새 열을 한 번 추가한다`, async ({ page }) => {
    const table = '<table><thead><tr><th>생산계획일</th><th>비고</th></tr></thead><tbody><tr><td colspan="2">자료 없음</td></tr></tbody></table>';
    await page.setContent(`<section data-help="production-plan-table">${table}</section><section>${table}</section>`);
    const sourcePath = `app/pages/production/plan/ProductionPlan${target}Page.tsx`;
    await page.evaluate(path => {
      Object.assign(window, { __studioPlannedPath: path, __studioCatalog: { screens: [{id: "plan", path: "mes_fe/src/" + path}] } });
    }, sourcePath);
    await page.addScriptTag({ path: resolve("../ui-runtime/mes-grid-preview.js") });
    const screen = { source_screen_id: "plan", grid_preview_block_id: "grid",
      blocks: [{id: "grid", type: "table", columns: ["비고", "생산완료예정일"]}] };
    const selected = page.locator("table").nth(target === "Board" ? 0 : 1);
    const other = page.locator("table").nth(target === "Board" ? 1 : 0);
    const send = () => page.evaluate(screen => window.postMessage({type: "studio-screen", version: 2, screen}, "*"), screen);
    await send();
    await expect(selected.locator("th")).toHaveText(["생산계획일", "비고", "생산완료예정일"]);
    await expect(selected.locator("td")).toHaveAttribute("colspan", "3");
    await selected.locator("tbody").evaluate(body => { body.innerHTML = "<tr><td>2026-12-09</td><td>기존 비고</td></tr>"; });
    await send();
    await expect(selected.locator("tbody td")).toHaveText(["2026-12-09", "기존 비고", ""]);
    await expect(selected.locator("th")).toHaveCount(3);
    await expect(other.locator("th")).toHaveText(["생산계획일", "비고"]);
    await expect(other.locator("td")).toHaveAttribute("colspan", "2");
  });
}

test("단위 없이 적은 기존 열은 다시 붙이지 않는다", async ({ page }) => {
  await page.setContent('<section data-help="production-plan-table"><table><thead><tr><th>품명</th><th>재고량(m)</th><th>생산속도(m/m)</th><th>비고</th></tr></thead></table></section>');
  await page.evaluate(() => {
    const path = "app/pages/production/plan/ProductionPlanBoardPage.tsx";
    Object.assign(window, { __studioPlannedPath: path, __studioCatalog: { screens: [{id: "plan", path: "mes_fe/src/" + path}] } });
  });
  await page.addScriptTag({ path: resolve("../ui-runtime/mes-grid-preview.js") });
  const screen = { source_screen_id: "plan", grid_preview_block_id: "grid",
    blocks: [{id: "grid", type: "table", columns: ["품명", "재고량", "생산속도", "비고", "등록자", "등록자 이메일"]}] };
  await page.evaluate(screen => window.postMessage({type: "studio-screen", version: 2, screen}, "*"), screen);
  await expect(page.locator("th")).toHaveText(["품명", "재고량(m)", "생산속도(m/m)", "비고", "등록자", "등록자 이메일"]);
});
