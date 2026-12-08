import { confirmItems } from "./business-helpers";
import { test, expect, headers } from "./server-fixture";
import { begin, businessSource, confirm, draft, login, readBundle } from "./business-helpers";

test.beforeEach(async ({ page }) => { await login(page); });

test("명확한 비고 변경 요청은 질문 없이 업무 초안을 먼저 제공하고 상세 기획은 별도로 만든다", async ({ page }) => {
  const request = "생산계획 등록 화면의 비고를 목록에서 선택하고 항목을 등록·수정·삭제하고 싶어요.";
  const id = await begin(page, request);
  const current = await readBundle(page, id);
  expect(current.job.kind).toBe("discuss");
  expect(current.job.prompt_version).toBe("business.v7");
  expect(current.job.usage.map((item: { stage: string }) => item.stage)).toEqual(["discuss"]);
  expect(current.proposal).toBeNull();
  expect(current.project.current_version).toBe(0);
  expect(current.project.conversation_brief.rules).toEqual([]);
  await expect(page.getByLabel("업무 확인 질문")).toHaveCount(0);
  await expect(page.locator(".message.assistant").last()).toContainText(request);
  await expect(page.locator(".message.assistant").last()).toContainText("추천안(미확정)");
  await expect(page.locator(".brief-summary")).toContainText("확인사항 · 미정");
  await expect(page.locator(".draft-action")).toHaveText("상세 기획 만들기");
  await page.screenshot({ path: test.info().outputPath("short-business-draft.png"), fullPage: true });
  const message = "비고 선택 필수 여부는 아직 미정이에요.";
  await page.getByLabel("업무 대화 입력", { exact: true }).fill(message);
  await page.getByRole("button", { name: "업무 대화 보내기", exact: true }).click();
  await expect(page.locator(".draft-action")).toBeEnabled();
  await expect(page.locator(".message.assistant").last()).toContainText(message);
  const revised = await readBundle(page, id);
  await page.reload();
  await expect(page.locator(".message.assistant").last()).toContainText(message);
  await expect(page.getByLabel("업무 확인 질문")).toHaveCount(0);
  expect((await readBundle(page, id)).messages).toEqual(revised.messages);
  await draft(page);
  expect((await readBundle(page, id)).job.kind).toBe("generate");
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
  const id = await begin(page, "업무를 개선하고 싶어요.");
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

test("확인 질문이 두 개면 답변을 하나의 업무 대화로 보낸다", async ({ page }) => {
  const id = await begin(page, "업무를 개선하고 싶어요.");
  const current = await readBundle(page, id);
  const question = { key: "approval_deadline", title: "승인 기한은 어떻게 정하나요?", options: ["당일", "다음 영업일"] };
  const first = current.job.partial.discussion.questions[0];
  current.job.partial.discussion.questions.push(question);
  current.messages.at(-1).content += `\n\n${question.title}\n${question.options.join(" / ")}`;
  const projectDetail = `**/api/projects/${id}`;
  await page.route(projectDetail, (route) => route.fulfill({ json: current }));
  await page.reload();
  const cards = page.getByLabel("업무 확인 질문");
  await expect(cards).toHaveCount(2);
  const submit = page.getByRole("button", { name: "답변 보내기", exact: true });
  await cards.first().getByRole("button", { name: first.options[0], exact: true }).click();
  await expect(submit).toBeDisabled();
  await page.reload();
  await expect(cards.first().getByRole("button", { name: first.options[0], exact: true })).toHaveAttribute("aria-pressed", "true");
  await cards.last().getByRole("button", { name: "당일", exact: true }).click();
  await page.unroute(projectDetail);
  await submit.click();
  const sent = `${first.title}\n답변: ${first.options[0]}\n\n${question.title}\n답변: 당일`;
  await expect.poll(async () => (await readBundle(page, id)).messages.filter((message: { role: string; content: string }) =>
    message.role === "user" && message.content === sent).length).toBe(1);
});

test("첫 초안의 질문 평가에서 여러 사유를 고르고 저장 실패 후 다시 보낼 수 있다", async ({ page }) => {
  const id = await begin(page, "업무를 개선하고 싶어요.");
  const survey = page.getByRole("form", { name: "추가 질문의 개수와 내용이 적절했나요?" });
  await expect(survey).toHaveCount(0);
  await draft(page, { keepFeedbackOpen: true });
  await expect(page.getByRole("dialog", { name: "기획 질문 평가" })).toBeVisible();
  await expect(survey).toBeVisible();

  await survey.getByLabel("개선이 필요해요").check();
  await survey.getByLabel("질문이 너무 많았어요").check();
  await survey.getByLabel("질문이 기획과 맞지 않았어요").check();
  await survey.getByLabel("기타", { exact: true }).check();
  const send = survey.getByRole("button", { name: "평가 보내기" });
  await expect(send).toBeDisabled();
  await survey.getByLabel("기타 사유").fill("이미 설명한 업무 흐름을 다시 확인했어요.");

  const url = "**/proposals/*/question-feedback";
  await page.route(url, (route) => route.fulfill({ status: 503, json: { detail: "평가를 저장하지 못했습니다." } }), { times: 1 });
  await send.click();
  await expect(survey.getByRole("alert")).toHaveText("평가를 저장하지 못했습니다.");
  await expect(survey.getByLabel("기타 사유")).toHaveValue("이미 설명한 업무 흐름을 다시 확인했어요.");
  await expect(survey.getByLabel("질문이 너무 많았어요")).toBeChecked();
  const submitted = page.waitForResponse((response) => response.url().endsWith("/question-feedback"));
  await send.click();
  const response = await submitted;
  expect(response.ok()).toBeTruthy();
  expect(response.request().postDataJSON()).toEqual({
    result: "inappropriate",
    reasons: ["too_many", "irrelevant", "other"],
    other: "이미 설명한 업무 흐름을 다시 확인했어요.",
  });
  await expect(survey).toHaveCount(0);
  const current = await readBundle(page, id);
  expect(current.messages.some((message: { content: string }) => message.content.includes("이미 설명한 업무 흐름"))).toBe(false);
  await confirm(page);
  await expect(survey).toHaveCount(0);
  await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await page.locator(".composer textarea").fill("기획 제목을 현업 업무 개선으로 변경해 주세요.");
  await page.getByRole("button", { name: "AI 수정 요청", exact: true }).click();
  await expect.poll(async () => (await readBundle(page, id)).ai_revision.used, { timeout: 20000 }).toBe(true);
  await expect(page.getByRole("dialog", { name: "기획 질문 평가" })).toHaveCount(0);
});

test("질문이 없는 초안의 평가를 건너뛰면 제출하거나 다시 표시하지 않는다", async ({ page }) => {
  const id = await begin(page);
  await page.route(`**/api/projects/${id}`, async (route) => {
    const response = await route.fetch();
    const current = await response.json();
    if (current.question_feedback) current.question_feedback.question_count = 0;
    await route.fulfill({ response, json: current });
  });
  let submissions = 0;
  await page.route("**/proposals/*/question-feedback", (route) => {
    submissions += 1;
    return route.continue();
  });
  await draft(page, { keepFeedbackOpen: true });
  const survey = page.getByRole("form", { name: "추가 질문 없이 초안을 만든 것이 적절했나요?" });
  await survey.getByLabel("개선이 필요해요").check();
  await expect(survey.getByLabel("질문이 필요했는데 없었어요")).toBeVisible();
  await expect(survey.getByLabel("질문이 너무 많았어요")).toHaveCount(0);
  await survey.getByRole("button", { name: "건너뛰기" }).click();
  await page.reload();
  await expect(page.getByRole("tab", { name: "기획 내용" })).toBeVisible();
  await expect(survey).toHaveCount(0);
  expect(submissions).toBe(0);
});

for (const method of ["닫기", "ESC", "건너뛰기"]) {
  test(`질문 평가 팝업을 ${method}로 닫으면 제출 없이 초안을 계속 확인한다`, async ({ page }) => {
    const id = await begin(page);
    let submissions = 0;
    page.on("request", request => { if (request.url().endsWith("/question-feedback")) submissions++; });
    await draft(page, { keepFeedbackOpen: true });
    const dialog = page.getByRole("dialog", { name: "기획 질문 평가" });
    const close = dialog.getByRole("button", { name: "질문 평가 닫기" });
    await expect(close).toBeFocused();
    expect(await dialog.evaluate(element => element.matches(":modal"))).toBe(true);
    await page.mouse.click(4, 4);
    await expect(dialog).toBeVisible();
    await close.focus();
    await page.keyboard.press("Shift+Tab");
    expect(await dialog.evaluate(element => element.contains(document.activeElement))).toBe(true);
    await page.keyboard.press("Tab");
    await expect(close).toBeFocused();
    if (method === "ESC") await page.keyboard.press("Escape");
    else await dialog.getByRole("button", { name: method === "닫기" ? "질문 평가 닫기" : "건너뛰기", exact: true }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.locator(".review-chat-card")).toBeFocused();
    expect(await page.evaluate(() => document.body.style.overflow)).toBe("");
    await page.locator(".review-chat-card").click();
    await expect(page.locator(".draft-checklist")).toBeVisible();
    await page.reload();
    await expect(page.locator(".studio")).toBeVisible();
    await expect(dialog).toHaveCount(0);
    await page.goto("/");
    await page.goto(`/?project=${id}`);
    await expect(page.locator(".document-page")).toBeVisible();
    await expect(dialog).toHaveCount(0);
    expect(submissions).toBe(0);
  });
}

test("질문 평가 저장 중에는 닫기와 중복 제출을 막고 적절 평가 성공 후 닫는다", async ({ page }) => {
  await begin(page);
  await draft(page, { keepFeedbackOpen: true });
  const dialog = page.getByRole("dialog", { name: "기획 질문 평가" });
  await dialog.getByLabel("적절했어요", { exact: true }).check();
  let submissions = 0;
  let release!: () => void;
  const pending = new Promise<void>(resolve => { release = resolve; });
  await page.route("**/proposals/*/question-feedback", async route => {
    submissions++;
    expect(route.request().postDataJSON()).toEqual({ result: "appropriate", reasons: [], other: "" });
    await pending;
    await route.continue();
  });
  await dialog.getByRole("button", { name: "평가 보내기" }).click();
  await expect.poll(() => submissions).toBe(1);
  await expect(dialog.getByRole("button", { name: "질문 평가 닫기" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "건너뛰기" })).toBeDisabled();
  await expect(dialog.getByRole("button", { name: "저장 중…" })).toBeDisabled();
  await page.keyboard.press("Escape");
  await page.mouse.click(4, 4);
  await page.keyboard.press("Enter");
  await expect(dialog).toBeVisible();
  expect(submissions).toBe(1);
  release();
  await expect(dialog).toHaveCount(0);
});

test("생성 중·실패·취소에서는 평가를 열지 않고 완료 후 열어 기존 포커스를 복원한다", async ({ page }) => {
  const id = await begin(page);
  let status = "running";
  await page.route(`**/api/projects/${id}`, async route => {
    const response = await route.fetch();
    const current = await response.json();
    if (current.question_feedback) current.job.status = status;
    await route.fulfill({ response, json: current });
  });
  await page.locator(".draft-action").click();
  await expect.poll(async () => (await readBundle(page, id)).job.status, { timeout: 20000 }).toBe("waiting_review");
  const dialog = page.getByRole("dialog", { name: "기획 질문 평가" });
  await expect(page.locator(".header-status")).toHaveText("기획 정리 중");
  await expect(dialog).toHaveCount(0);
  for (const next of ["failed", "cancelled", "running"]) {
    status = next;
    await page.reload();
    await expect(page.locator(".workspace-header input")).toBeVisible();
    const chat = page.getByRole("button", { name: "업무 대화", exact: true });
    if (!(await chat.getAttribute("class"))?.includes("active")) await chat.click();
    if (next === "running") await expect(page.locator(".header-status")).toHaveText("기획 정리 중");
    else await expect(page.locator(".job-error")).toBeVisible();
    await expect(dialog).toHaveCount(0);
  }
  const title = page.locator(".workspace-header input");
  await title.focus();
  status = "waiting_review";
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "질문 평가 닫기" }).click();
  await expect(title).toBeFocused();
});

for (const width of [1440, 390]) {
  test(`${width}px 질문 평가 팝업에서 본문만 스크롤하고 배경 문서 공간을 유지한다`, async ({ page }, testInfo) => {
    await page.setViewportSize({ width, height: 844 });
    await begin(page);
    await draft(page, { keepFeedbackOpen: true });
    const dialog = page.getByRole("dialog", { name: "기획 질문 평가" });
    await expect(dialog).toBeVisible();
    const background = page.locator(width === 390 ? ".side-panel" : ".workspace");
    const before = await background.boundingBox();
    const bounds = (await dialog.boundingBox())!;
    expect(bounds.width).toBeLessThanOrEqual(560);
    expect(bounds.x).toBeGreaterThanOrEqual(16);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(width - 16);
    await dialog.getByLabel("개선이 필요해요").check();
    await dialog.getByLabel("기타", { exact: true }).check();
    await dialog.getByLabel("기타 사유").fill("화면이 작아도 평가와 초안을 확인할 수 있어야 해요.");
    await page.setViewportSize({ width, height: 420 });
    const body = dialog.locator(".question-feedback-body");
    expect(await body.evaluate(element => element.scrollHeight > element.clientHeight)).toBe(true);
    for (const button of ["질문 평가 닫기", "평가 보내기"]) {
      const box = (await dialog.getByRole("button", { name: button }).boundingBox())!;
      expect(box.y).toBeGreaterThanOrEqual(16);
      expect(box.y + box.height).toBeLessThanOrEqual(404);
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    await page.screenshot({ path: testInfo.outputPath(`question-feedback-${width}.png`) });
    await page.setViewportSize({ width, height: 844 });
    await dialog.getByRole("button", { name: "건너뛰기" }).click();
    expect(await background.boundingBox()).toEqual(before);
    await page.locator(".review-chat-card").click();
    await expect(page.locator(".draft-checklist")).toBeVisible();
  });
}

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
  await begin(page, "업무를 개선하고 싶어요.");
  const question = page.getByLabel("업무 확인 질문").first();
  await question.getByRole("button", { name: "입력하는 업무" }).click();
  await question.getByRole("button", { name: "답변 보내기" }).click();
  await expect(page.getByLabel("업무 확인 질문")).toHaveCount(0);
  await expect(page.locator(".message.assistant").last()).toContainText("업무 초안");
  await draft(page);
  await expect(page.locator(".message.user").filter({ hasText: "답변: 입력하는 업무" })).toHaveCount(1);
  await page.locator(".review-chat-card").click();
  await expect(page.locator(".draft-checklist")).toContainText(/검토할 항목 · \d+\/[1-9]\d* 완료/);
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
  await confirmItems(page);
  await page.getByRole("button", { name: "현업 확인본으로 확정", exact: true }).click();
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
