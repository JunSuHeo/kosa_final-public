import { test, expect, headers } from "./server-fixture";
import { begin, businessSource, confirm, draft, login, readBundle } from "./business-helpers";

test.beforeEach(async ({ page }) => { await login(page); });

test("관리자 업무 홈 상단에 데스크톱과 모바일 모두 업무 연결 설정 버튼이 없다", async ({ page }) => {
  const header = page.locator(".business-home .business-header");
  const settings = header.getByRole("button", {
    name: "업무 연결 설정",
    exact: true,
    includeHidden: true,
  });
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    await expect(header).toBeVisible();
    await expect(settings).toHaveCount(0);
  }
});

test("업무 홈의 관리자 햄버거 메뉴에서 업무 연결 설정을 연다", async ({ page }) => {
  await page
    .getByRole("button", { name: "관리자 메뉴 열기", exact: true })
    .click();
  await page
    .getByRole("navigation", { name: "관리자 메뉴", exact: true })
    .getByRole("button", { name: "업무 연결 설정", exact: true })
    .click();
  await expect(
    page.getByRole("heading", { name: "업무 연결 설정", exact: true }),
  ).toBeVisible();
});

test("업무 한 번 선택으로 대화를 열고 첫 설명과 선택 유형을 새로고침 후 복원한다", async ({ page }) => {
  const source = await businessSource(page.request);
  await page.goto("/");
  await page.locator(`.business-card[data-source-id="${source.id}"]`).click();
  await expect(page.getByLabel("업무 설명", { exact: true })).toBeVisible();
  await page.getByLabel("업무 설명", { exact: true }).fill("발주 반려 사유 확인 과정을 개선하고 싶어요.");
  await page.getByLabel("기획 유형 (선택)").selectOption("process");
  await page.reload();
  await expect(page.getByLabel("업무 설명", { exact: true })).toHaveValue("발주 반려 사유 확인 과정을 개선하고 싶어요.");
  await expect(page.getByLabel("기획 유형 (선택)")).toHaveValue("process");
});

test("보내지 않은 대화를 보존하고 초안 생성을 막으며 한글 조합 Enter를 전송하지 않는다", async ({ page }) => {
  const id = await begin(page);
  const input = page.getByLabel("업무 대화 입력", { exact: true });
  const text = "승인자가 반려 이유를 남기도록 해 주세요.";
  await input.fill(text);
  await expect(page.locator(".draft-action")).toBeDisabled();
  await expect(page.getByText("입력한 내용을 먼저 보내면 초안에 반영할 수 있어요.", { exact: true })).toBeVisible();
  await page.reload();
  await expect(input).toHaveValue(text);
  const before = await readBundle(page, id);
  await input.dispatchEvent("compositionstart");
  await input.dispatchEvent("keydown", { key: "Enter", code: "Enter", isComposing: true, keyCode: 229 });
  await input.dispatchEvent("compositionend");
  await expect(input).toHaveValue(text);
  expect((await readBundle(page, id)).messages.length).toBe(before.messages.length);
  await input.press("Enter");
  await expect(input).toHaveValue("");
  await expect(page.locator(".draft-action")).toBeEnabled();
  await page.reload();
  await expect(input).toHaveValue("");
});

test("현재 확인 질문을 한 번 표시하고 직접 답변 초안을 보존하며 미정 답변도 보낸다", async ({ page }) => {
  const id = await begin(page);
  const bundle = await readBundle(page, id);
  const question = bundle.job.partial.discussion.questions[0];
  const card = page.locator(".dialogue-question").first();
  await expect(page.getByText(question.title, { exact: true })).toHaveCount(1);
  await expect(page.locator(".message.assistant").last()).not.toContainText(question.title);
  await card.getByRole("button", { name: "직접 입력", exact: true }).click();
  await card.getByLabel("질문 직접 답변").fill("발주 승인 팀은 아직 확인하고 있어요.");
  await page.reload();
  await expect(card.getByLabel("질문 직접 답변")).toHaveValue("발주 승인 팀은 아직 확인하고 있어요.");
  await card.getByRole("button", { name: "아직 미정이에요", exact: true }).click();
  await card.getByRole("button", { name: "답변 보내기", exact: true }).click();
  await expect.poll(async () => (await readBundle(page, id)).messages.some((m: { role: string; content: string }) => m.role === "user" && m.content.includes("답변: 아직 미정이에요"))).toBe(true);
});

test("모바일에서 입력·초안 생성이 화면 안에 있고 수정안은 이전과 이번 업무 내용을 보여준다", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const id = await begin(page);
  await expect(page.getByRole("tab")).toHaveCount(0);
  await expect(page.getByLabel("업무 대화 입력")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await draft(page);
  await confirm(page);
  const before = await readBundle(page, id);
  const snapshot = structuredClone(before.revision.snapshot);
  const original = snapshot.features[0].description;
  snapshot.features[0].description = "팀장이 반려 사유를 확인한 뒤 재승인합니다.";
  const response = await page.request.post(`/api/projects/${id}/proposals`, { headers, data: { base_version: 1, snapshot } });
  expect(response.ok()).toBeTruthy();
  await page.reload();
  await page.getByLabel("기획 도구").selectOption("review");
  const comparison = page.locator(".review-change-row").filter({ hasText: "팀장이 반려 사유" });
  await expect(comparison).toContainText(original);
  await expect(comparison).toContainText("이전 업무");
  await expect(comparison).toContainText("이번 업무");
});

test("모바일에서 초안 검토와 확인본 재열기가 올바른 화면으로 이어진다", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await begin(page);
  const question = page.getByLabel("업무 확인 질문").first();
  await question.getByRole("button", { name: "담당자가 요청하고 팀장이 승인해요" }).click();
  await question.getByRole("button", { name: "답변 보내기" }).click();
  await expect(page.getByRole("heading", { name: "예외가 발생하면 어떻게 처리할까요?" })).toBeVisible();
  await draft(page);
  await expect(page.locator(".message.user").filter({ hasText: "답변: 담당자가 요청하고 팀장이 승인해요" })).toHaveCount(1);
  await page.locator(".review-chat-card").click();
  await expect(page.locator(".decision-footer")).toContainText(/확인 사항 [1-9]\d*개/);
  await page.getByRole("button", { name: "내용 보기" }).nth(2).click();
  await page.getByRole("tab", { name: "화면 시안" }).click();
  await expect(page.getByRole("button", { name: "검토로 돌아가기" })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole("tab", { name: "업무 흐름" })).toHaveAttribute("aria-selected", "true");
  await page.getByRole("button", { name: "확인 안내로 돌아가기" }).click();
  await page.getByRole("button", { name: "내용 보기" }).nth(3).click();
  await expect.poll(async () => page.locator(".wire-sheet").evaluate((sheet) => {
    const bounds = sheet.getBoundingClientRect();
    const canvas = sheet.closest(".wire-canvas")!.getBoundingClientRect();
    return bounds.right <= canvas.right && bounds.top < 400;
  })).toBe(true);
  await page.getByRole("button", { name: "검토로 돌아가기" }).click();
  await page.getByRole("checkbox", { name: "위 확인 사항과 가정을 살펴봤어요" }).check();
  await page.getByRole("button", { name: "현업 확인본 저장", exact: true }).click();
  await expect(page.getByRole("complementary").getByText("현업 확인본 v1 · 읽기 전용")).toBeVisible();
  await page.getByRole("button", { name: "업무 선택", exact: true }).click();
  await page.getByRole("button", { name: /확인본 보기/ }).click();
  await expect(page.getByRole("tab", { name: "기획 내용" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "기획 내용" })).toHaveAttribute("aria-selected", "true");
  await expect(page.getByRole("button", { name: "현업 확인본 v1", exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("tab", { name: "기획 내용" })).toBeVisible();
});

test("업무 배정 전 홈에서 요청에 필요한 정보를 안내한다", async ({ page, browser }) => {
  await expect(page.getByRole("heading", { name: "연결된 업무가 없어요" })).toBeVisible();
  await expect(page.getByRole("button", { name: "업무 연결 설정 열기" })).toBeVisible();
  const member = await browser.newPage();
  try {
    await login(member, page.url(), "user1");
    await expect(member.getByText(/배정할 업무 이름/)).toBeVisible();
    await expect(member.getByText(/업무를 선택해 시작해 보세요/)).toHaveCount(0);
  } finally {
    await member.close();
  }
});
