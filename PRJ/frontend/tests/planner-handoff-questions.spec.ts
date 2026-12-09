import { test, expect, type Page } from "@playwright/test";
import type { Role } from "../src/accounts/types";

const A = "11111111-1111-4111-8111-111111111111";
const source = { id: "business-source", name: "발주 업무", description: "발주 개선", publication_id: "published", published_snapshot_id: "code", published_model: null };
const snapshot = { prd: { title: "발주 업무", roles: [], platforms: [], assumptions: [], sections: [{ id: "goal", title: "제품 목표", group: "개요", content: "기존 업무" }] }, requirements: [], features: [], flow: { nodes: [], edges: [] }, screens: [] };
const brief = { current_work: "발주", problem: "대기", desired_change: "승인", actors: [], rules: [], exceptions: [], confirmed_facts: [], user_statements: [], open_questions: [] };

// 개발 인계 조회·답변·결정을 가짜 API로 제어한다. 실제 서비스·DB에는 연결하지 않는다.
async function setup(page: Page, handoff: object, role: Role = "USER1") {
  const calls: { path: string; body: unknown }[] = [];
  const permissions = ["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export"];
  const identity = { account: { id: "owner", loginId: "worker", name: "담당자", role, active: true }, policy: { [role]: Object.fromEntries(permissions.map((p) => [p, true])) } };
  const detail = { project: { id: A, source_id: source.id, title: "발주 업무", idea: "발주 승인 개선", current_version: 1, updated_at: new Date().toISOString(), conversation_brief: brief }, revision: { version: 1, snapshot }, proposal: null, job: null, messages: [], revisions: [], screen_previews: [] };
  await page.route("**/health", (route) => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "mock", status: "ok" } }));
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/auth/login" || path === "/api/auth/refresh") return route.fulfill({ json: { access_token: "fixture", refresh_token: "refresh", expires_in: 3600, identity } });
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/sources") return route.fulfill({ json: [source] });
    if (path === "/api/projects") return route.fulfill({ json: [detail.project] });
    if (path === `/api/projects/${A}`) return route.fulfill({ json: detail });
    if (path === `/api/projects/${A}/revisions/1/handoff`) return route.fulfill({ json: handoff });
    if (req.method() === "POST" && path.startsWith(`/api/projects/${A}/revisions/1/handoff/`)) {
      calls.push({ path: path.split("/handoff/")[1], body: req.postDataJSON() });
      return route.fulfill({ json: handoff });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto(`/?project=${A}`);
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  return calls;
}
const base = { generation: 3, execution_generation: 1, status: "in_progress", roles: {}, screen_actions: [], auto_spec: true,
  item_names: {}, items: [] as object[], questions: {} as Record<string, string> };

test("현업 작성자가 IT 질문에 답하고 수정안 만들기를 요청한다", async ({ page }) => {
  const calls = await setup(page, { ...base, questions: { q1: "취소 시 재고를 되돌리나요?" } });
  const card = page.getByRole("region", { name: "IT에서 온 질문" });
  await expect(card.getByText("취소 시 재고를 되돌리나요?")).toBeVisible();
  const submit = card.getByRole("button", { name: "보완 답변으로 수정안 만들기" });
  await expect(submit).toBeDisabled();
  await card.getByRole("textbox").fill("되돌립니다");
  await submit.click();
  await expect.poll(() => calls.length).toBe(1);
  expect(calls[0]).toEqual({ path: "answers", body: { answers: { q1: "되돌립니다" } } });
});

test("현업 판단 대기 조치에서 기존 기준 유지를 기록한다", async ({ page }) => {
  const item = { title: "승인 기준", change_request: "한도를 바꿀까요?", verified: false };
  const calls = await setup(page, { ...base, items: [item] });
  const card = page.getByRole("region", { name: "IT에서 온 질문" });
  const keep = card.getByRole("button", { name: "기존 기준 유지" });
  await expect(keep).toBeDisabled();
  await card.getByRole("textbox").fill("현행 유지");
  await keep.click();
  await expect.poll(() => calls.length).toBe(1);
  expect(calls[0]).toEqual({ path: "decision", body: { operation: "keep_policy", generation: 3, execution_generation: 1, index: 0, evidence: "현행 유지" } });
});

test("change 질문은 대기 조치와 한 블록으로 합쳐 같은 문장을 한 번만 보인다", async ({ page }) => {
  const item = { title: "승인 기준", change_request: "한도를 바꿀까요?", verified: false };
  const calls = await setup(page, { ...base, items: [item], questions: { "change:0": item.change_request } });
  const card = page.getByRole("region", { name: "IT에서 온 질문" });
  await expect(card.getByText("한도를 바꿀까요?")).toHaveCount(1);
  await expect(card.getByText("승인 기준")).toHaveCount(1);
  const submit = card.getByRole("button", { name: "보완 답변으로 수정안 만들기" });
  await expect(submit).toBeDisabled();
  await card.getByLabel("한도를 바꿀까요?").fill("바꿉니다");
  await expect(submit).toBeEnabled();
  await card.getByLabel("기존 기준을 유지하는 이유").fill("현행 유지");
  await card.getByRole("button", { name: "기존 기준 유지" }).click();
  await expect.poll(() => calls.length).toBe(1);
  expect(calls[0].path).toBe("decision");
});

test("질문이 없으면 카드를 표시하지 않는다", async ({ page }) => {
  await setup(page, base);
  await expect(page.locator(".panel-heading").getByText("내용 확인", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "IT에서 온 질문" })).toHaveCount(0);
});
