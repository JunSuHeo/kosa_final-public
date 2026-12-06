import { test, expect } from "./server-fixture";
import { businessSource, draft, login, readBundle } from "./business-helpers";

// Small real PDF, including a valid xref table. No binary fixture or external generator.
function pdf(text: string) {
  const stream = `BT /F1 12 Tf 40 720 Td (${text}) Tj ET`;
  const objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>", `<< /Length ${Buffer.byteLength(stream)} >>\nstream\n${stream}\nendstream`];
  let data = "%PDF-1.4\n";
  const offsets = [0];
  objects.forEach((object, index) => { offsets.push(Buffer.byteLength(data)); data += `${index + 1} 0 obj\n${object}\nendobj\n`; });
  const xref = Buffer.byteLength(data);
  data += `xref\n0 6\n0000000000 65535 f \n${offsets.slice(1).map((n) => `${n.toString().padStart(10, "0")} 00000 n \n`).join("")}trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(data);
}

test.beforeEach(async ({ page }) => { await login(page); });

test("PDF만으로 최초 대화, 임시 첨부 복원, 추가 문서와 상세 기획, 원본 다운로드", async ({ page }) => {
  const source = await businessSource(page.request);
  await page.goto("/");
  await page.locator(`.business-card[data-source-id="${source.id}"]`).click();
  await page.getByLabel("PDF 파일 선택").setInputFiles({ name: "비고-업무.pdf", mimeType: "application/pdf", buffer: pdf("Notes are optional. Preserve existing records.") });
  await expect(page.locator(".attachment-card")).toContainText("비고-업무.pdf");
  await page.reload();
  await expect(page.locator(".attachment-card")).toContainText("비고-업무.pdf");
  await expect(page.getByLabel("업무 설명", { exact: true })).toHaveValue("");
  await page.getByRole("button", { name: "업무 대화 시작" }).click();
  await expect(page).toHaveURL(/project=/);
  const id = new URL(page.url()).searchParams.get("project")!;
  await expect(page.locator(".message.assistant").last()).toContainText("Notes are optional", { timeout: 30000 });
  const first = await readBundle(page, id);
  expect(first.job.usage.map((u: { stage: string }) => u.stage)).toEqual(["documents", "discuss"]);
  expect(first.proposal).toBeNull();
  await page.getByRole("button", { name: "원본 다운로드" }).click({ trial: true });
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "원본 다운로드" }).click();
  expect((await downloading).suggestedFilename()).toBe("비고-업무.pdf");
  await page.getByLabel("PDF 파일 선택").setInputFiles({ name: "additional.pdf", mimeType: "application/pdf", buffer: pdf("Allow adding, editing and deleting note choices.") });
  await expect(page.locator(".attachment-picker .attachment-card")).toContainText("additional.pdf");
  await expect(page.locator(".draft-action")).toBeDisabled();
  await page.reload();
  await expect(page.locator(".attachment-picker .attachment-card")).toContainText("additional.pdf");
  await page.getByLabel("업무 대화 보내기").click();
  await expect(page.locator(".message.assistant").last()).toContainText("Allow adding", { timeout: 30000 });
  const follow = await readBundle(page, id);
  expect(follow.job.usage.filter((u: { stage: string }) => u.stage === "documents")).toHaveLength(1);
  await expect(page.locator(".message .attachment-card")).toHaveCount(2);
  await draft(page);
  const detailed = await readBundle(page, id);
  expect(detailed.proposal.candidate.document_sources).toHaveLength(2);
  expect(detailed.proposal.candidate.planning.version).toBe("planning.v2");
  expect(detailed.proposal.candidate.planning.policies.some((p: { origin: string }) => p.origin === "user_document")).toBe(true);
  await page.reload();
  await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await expect(page.locator(".message .attachment-card")).toHaveCount(2);
});

test("첨부 개수와 파일 형식 오류, 전송 전 제거", async ({ page }) => {
  const source = await businessSource(page.request);
  await page.goto("/");
  await page.locator(`.business-card[data-source-id="${source.id}"]`).click();
  const input = page.getByLabel("PDF 파일 선택");
  await input.setInputFiles([1, 2, 3, 4].map((n) => ({ name: `${n}.pdf`, mimeType: "application/pdf", buffer: pdf("Policy") })));
  await expect(page.getByRole("alert")).toContainText("최대 3개");
  await input.setInputFiles({ name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("invalid") });
  await expect(page.getByRole("alert")).toContainText("PDF 파일만");
  await input.setInputFiles({ name: "remove.pdf", mimeType: "application/pdf", buffer: pdf("Policy") });
  await expect(page.locator(".attachment-card")).toBeVisible();
  await page.getByRole("button", { name: "remove.pdf 제거" }).click();
  await expect(page.locator(".attachment-card")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "업무 대화 시작" })).toBeDisabled();
});


test("상세 초안 이후 PDF만으로 수정 1회, 이전 문서 보존과 추가 요청 차단", async ({ page }) => {
  const source = await businessSource(page.request);
  await page.goto("/");
  await page.locator(`.business-card[data-source-id="${source.id}"]`).click();
  await page.getByLabel("PDF 파일 선택").setInputFiles({ name: "initial.pdf", mimeType: "application/pdf", buffer: pdf("Notes are optional.") });
  await page.getByRole("button", { name: "업무 대화 시작" }).click();
  await expect(page).toHaveURL(/project=/);
  const id = new URL(page.url()).searchParams.get("project")!;
  await expect(page.locator(".message.assistant").last()).toContainText("Notes are optional", { timeout: 30000 });
  await draft(page);
  const original = await readBundle(page, id);
  if (!await page.getByLabel("PDF 파일 선택").count())
    await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await page.getByLabel("PDF 파일 선택").setInputFiles({ name: "revision.pdf", mimeType: "application/pdf", buffer: pdf("Rename note label to special remarks.") });
  await expect(page.locator(".attachment-picker .attachment-card")).toContainText("revision.pdf");
  await page.getByRole("button", { name: "AI 수정 요청", exact: true }).click();
  await expect.poll(async () => {
    const result = await readBundle(page, id);
    return result.proposal?.id !== original.proposal.id && result.job.status === "waiting_review";
  }, { timeout: 30000 }).toBe(true);
  const revised = await readBundle(page, id);
  expect(revised.job.prompt_version).toBe("revision.v2");
  expect(revised.job.usage.map((item: { stage: string }) => item.stage)).toEqual(["documents", "revise"]);
  expect(revised.proposal.candidate.document_sources).toHaveLength(2);
  expect(revised.ai_revision.used).toBe(true);
  await page.reload();
  if (!await page.getByLabel("PDF 파일 선택").count())
    await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await expect(page.getByRole("button", { name: "AI 수정 요청", exact: true })).toHaveCount(0);
  await expect(page.getByLabel("PDF 파일 선택")).toBeDisabled();
});
