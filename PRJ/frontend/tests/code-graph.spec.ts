import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";

const source = "77222222-2222-4222-8222-222222222222", snapshot = "77333333-3333-4333-8333-333333333333";
const permission = ["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export", "sources.manage", "sources.assign", "accounts.manage", "roles.manage", "audit.read"];
const identity = { account: { id: "it-owner", loginId: "admin", name: "IT 관리자", role: "ADMINISTRATOR", active: true },
  policy: Object.fromEntries(["ADMINISTRATOR", "USER1", "USER2", "DEVELOPER"].map((role) => [role, Object.fromEntries(permission.map((key) => [key, role === "ADMINISTRATOR"]))])) };
const fixture = {
  graph_version: "graphify 0.9.124", commit_sha: "c".repeat(40),
  totals: { nodes: 40, edges: 90, files: 260 }, truncated: true,
  files: [
    { path: "backend/app/main.py", symbols: 20, community: 0, degree: 12 },
    { path: "backend/app/source_api.py", symbols: 12, community: 0, degree: 8 },
    { path: "backend/app/db.py", symbols: 3, community: 1, degree: 5 },
    { path: "frontend/src/App.tsx", symbols: 30, community: 2, degree: 4 },
  ],
  links: [
    { source: "backend/app/main.py", target: "backend/app/db.py", relation: "calls", count: 3 },
    { source: "backend/app/source_api.py", target: "backend/app/db.py", relation: "imports_from", count: 1 },
    { source: "backend/app/main.py", target: "backend/app/source_api.py", relation: "imports", count: 1 },
  ],
};

export async function openGraph(page: Page, graph: unknown = fixture) {
  const requested: string[] = [];
  await page.route("**/health", (route) => route.fulfill({ json: { status: "ok", auth_mode: "supabase", ai_mode: "mock" } }));
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/login") return route.fulfill({ json: { access_token: "fixture", refresh_token: "refresh", expires_in: 3600, identity } });
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/sources") return route.fulfill({ json: [
      { id: source, name: "H-PlanIT Studio", description: "", kind: "github", repository: "https://github.com/fixture/studio", ref: "main",
        current_snapshot_id: snapshot, commit_sha: "c".repeat(40), working_tree_dirty: false, status: "ready", error: null, last_error: null,
        can_manage: true, knowledge_status: "ready" },
      { id: "77444444-4444-4444-8444-444444444444", name: "그래프 없는 업무", description: "", kind: "local", repository: "plain", ref: "HEAD",
        current_snapshot_id: snapshot, commit_sha: "d".repeat(40), working_tree_dirty: false, status: "ready", error: null, last_error: null,
        can_manage: true, knowledge_status: "failed" },
    ] });
    if (path.endsWith("/knowledge/graph")) { requested.push(path); return route.fulfill({ json: graph }); }
    return route.fulfill({ json: [] });
  });
  await page.goto("/?view=graph");
  await page.getByLabel("아이디", { exact: true }).fill("admin");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  return requested;
}

test("코드 그래프 탭은 준비된 업무의 파일 그래프와 범례를 표시하고 이웃을 강조한다", async ({ page }) => {
  const requested = await openGraph(page);
  await expect(page.getByRole("heading", { name: "H-PlanIT Studio" })).toBeVisible();
  expect(requested).toEqual([`/api/sources/${source}/snapshots/${snapshot}/knowledge/graph`]);
  await expect(page.getByLabel("그래프를 볼 업무", { exact: true }).locator("option")).toHaveCount(1);
  const canvas = page.getByTestId("code-graph-canvas");
  await expect(canvas.locator(".react-flow__node")).toHaveCount(4);
  await expect(canvas.locator(".react-flow__edge")).toHaveCount(3);
  await expect(canvas.locator(".react-flow__minimap-node")).toHaveCount(4);
  await expect(canvas.getByText("main.py", { exact: true })).toBeVisible();
  await expect(page.getByText("연결이 많은 파일 4개만 표시합니다. 전체 260개 파일 중 일부입니다.")).toBeVisible();
  const legend = page.getByLabel("그래프 범례");
  await expect(legend).toContainText("호출");
  await expect(legend).toContainText("가져오기");
  await canvas.locator('.react-flow__node[data-id="frontend/src/App.tsx"]').click();
  await expect(page.getByRole("status")).toContainText("이웃 파일 0");
  await expect(canvas.locator(".code-graph-node.dim")).toHaveCount(3);
});

test("관리자 메뉴와 업무 연결 설정에서 코드 그래프로 이동한다", async ({ page }) => {
  await openGraph(page);
  await page.getByRole("button", { name: "업무 연결 설정", exact: true }).click();
  await page.getByRole("button", { name: "코드 그래프", exact: true }).click();
  await expect(page).toHaveURL(/view=graph/);
  await page.getByRole("button", { name: "관리자 메뉴 열기" }).click();
  await expect(page.getByRole("navigation", { name: "관리자 메뉴" }).getByRole("button", { name: "코드 그래프" })).toHaveAttribute("aria-current", "page");
});

test("발표용 1920x1080 화면", async ({ page }) => {
  test.skip(!process.env.CODE_GRAPH_SCREENSHOT, "발표용 화면은 CODE_GRAPH_SCREENSHOT=그래프.json 으로만 만든다");
  await page.setViewportSize({ width: 1920, height: 1080 });
  await openGraph(page, JSON.parse(readFileSync(process.env.CODE_GRAPH_SCREENSHOT!, "utf8")));
  await expect(page.getByTestId("code-graph-canvas").locator(".react-flow__node").first()).toBeVisible();
  await page.waitForTimeout(500);
  const output = process.env.CODE_GRAPH_OUTPUT || "test-results/code-graph.png";
  await page.screenshot({ path: output });
  await page.getByTestId("code-graph-canvas").locator(".react-flow__node").first().click();
  await page.waitForTimeout(300);
  await page.screenshot({ path: output.replace(/\.png$/, "-focus.png") });
});
