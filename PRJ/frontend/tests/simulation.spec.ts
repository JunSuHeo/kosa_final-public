import { expect, test } from "./server-fixture";
import { begin, draft, login, readBundle } from "./business-helpers";
import { readFileSync } from "node:fs";
const example = JSON.parse(
  readFileSync(new URL("./simulation-fixture.json", import.meta.url), "utf8"),
);

test("시안에서 추천 사례·입력 제한·가상 등록·승인·초기화·AI 수정 요청을 확인한다", async ({
  page,
}) => {
  await login(page);
  const id = await begin(page);
  await draft(page);
  const bundle = await readBundle(page, id);
  bundle.proposal.candidate = {
    ...example,
    source_context: bundle.proposal.candidate.source_context,
    design_profile: bundle.proposal.candidate.design_profile,
  };
  await page.route(`**/api/projects/${id}`, (route) =>
    route.fulfill({ json: bundle }),
  );
  await page.reload();
  await page.getByRole("tab", { name: "화면 시안", exact: true }).click();
  await page.getByRole("button", { name: "모의 테스트", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "선택 불가", exact: true }),
  ).toBeDisabled();
  await page.getByLabel("추천 시나리오").selectOption("case-limit");
  await page.getByRole("button", { name: "발주 등록", exact: true }).click();
  await expect(page.locator(".simulation-result")).toContainText("허용 범위");
  await expect(page.locator(".simulation-case")).toContainText(
    "정의된 기대 결과와 일치",
  );
  await page.getByLabel("추천 시나리오").selectOption("case-normal");
  await page.getByLabel("수량 *", { exact: true }).fill("3");
  await page.getByRole("button", { name: "발주 등록", exact: true }).click();
  await expect(page.locator(".simulation-result")).toHaveText("발주 등록 완료");
  await page.getByRole("button", { name: "발주 승인", exact: true }).click();
  await expect(page.locator(".simulation-page tbody").last()).toContainText(
    "승인",
  );
  await page.getByRole("button", { name: "초기화", exact: true }).click();
  await expect(
    page.locator(".simulation-page tbody").last().locator("tr"),
  ).toHaveCount(0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "산출물", exact: true }).click();
  await expect(page.locator(".simulation-view")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.screenshot({
    path: "test-results/simulation-mobile.png",
    fullPage: true,
  });
  await page
    .getByLabel("바꾸고 싶은 동작")
    .fill("승인 전에 확인 메시지를 보여 주세요.");
  await page.route(`**/api/projects/${id}/jobs`, (route) =>
    route.fulfill({
      status: 201,
      json: { ...bundle.job, kind: "revise", status: "queued" },
    }),
  );
  const submitted = page.waitForRequest(
    (r) =>
      r.url().endsWith(`/api/projects/${id}/jobs`) && r.method() === "POST",
  );
  await page
    .getByRole("button", { name: "이 동작 수정 요청", exact: true })
    .click();
  const request = (await submitted).postDataJSON();
  expect(request.kind).toBe("revise");
  expect(request.target_id).toBe("screen-order");
  expect(request.request).toContain("case-normal");
  expect(request.request).toContain("승인 전에 확인 메시지");
  await page.reload();
  await page.getByRole("button", { name: "산출물", exact: true }).click();
  await page.getByRole("button", { name: "모의 테스트", exact: true }).click();
  await expect(page.getByLabel("추천 시나리오")).toHaveValue("");
  await expect(page.getByLabel("수량 *", { exact: true })).toHaveValue("1");
});
