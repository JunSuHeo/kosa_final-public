import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

// Source UI runtime (docs/source-ui-runtime.md) against a fixture bundle and mocked API, so no real build is needed.
const RUNTIME = "http://ui-runtime.test";
const id = "22222222-2222-4222-8222-222222222222";
const block = (id: string, type: string, label: string, extra = {}) =>
  ({ id, type, label, content: "", region: "content", columns: [], rows: [], target_screen_id: null, ...extra });
const snapshot = {
  prd: { title: "계약 업무", roles: ["담당자"], platforms: ["desktop"], assumptions: [], sections: [{ id: "prd-goal", group: "개요", title: "제품 목표와 핵심 범위", content: "목표" }] },
  requirements: [], features: [],
  flow: { nodes: [{ id: "n1", type: "start", title: "목록", section: "계약", x: 0, y: 0 }, { id: "n2", type: "end", title: "등록", section: "계약", x: 200, y: 0 }], edges: [{ id: "e1", source: "n1", target: "n2", label: "" }] },
  screens: [
    { id: "screen-list", node_id: "n1", title: "계약 목록", device: "desktop", layout: "workspace", blocks: [
      block("b1", "heading", "계약 목록", { region: "header" }),
      block("b2", "button", "계약 등록", { region: "actions", target_screen_id: "screen-new" }),
      block("b3", "table", "계약", { columns: ["거래처", "상태"], rows: [["가나식품", "진행"]] }),
    ] },
    { id: "screen-new", node_id: "n2", title: "계약 등록", device: "desktop", layout: "form", blocks: [block("b4", "input", "거래처명")] },
  ],
};
const fixture = (name: string) => readFileSync(new URL(`./fixtures/ui-runtime/${name}`, import.meta.url));

async function open(page: Page, uiRuntime: { url: string; protocol?: 2; required?: boolean; error?: string } | null) {
  const permissions = ["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export", "specs.read"];
  const policy = Object.fromEntries(["USER1", "USER2", "DEVELOPER", "ADMINISTRATOR"].map(role => [role, Object.fromEntries(permissions.map(p => [p, p === "specs.read" ? role === "DEVELOPER" : role !== "DEVELOPER" || p === "plans.read"]))]));
  const identity = { account: { id: "runtime-owner", loginId: "worker", name: "업무 담당자", role: "USER1", active: true }, policy };
  const project = { id, source_id: null, title: "계약 업무", idea: "계약 등록 개선", current_version: 1, updated_at: new Date().toISOString() };
  await page.route("**/health", route => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "mock", status: "ok" } }));
  await page.route("**/api/**", route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/login") return route.fulfill({ json: { access_token: "fixture", refresh_token: "fixture-refresh", expires_in: 3600, identity } });
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/projects") return route.fulfill({ json: [project] });
    if (path === `/api/projects/${id}`) return route.fulfill({ json: { project, revision: { version: 1, snapshot }, proposal: null, job: null, messages: [], revisions: [], screen_previews: {}, ui_runtime: uiRuntime } });
    if (path.includes("/reviews")) return route.fulfill({ json: null });
    return route.fulfill({ json: [] });
  });
  await page.route(`${RUNTIME}/**`, route => {
    const path = new URL(route.request().url()).pathname;
    const headers = { "Access-Control-Allow-Origin": "*", "Content-Security-Policy": "default-src 'self'; script-src 'self'; connect-src 'none'" };
    if (path.startsWith("/stalled/")) return new Promise(() => {});
    if (path.startsWith("/silent/")) return route.fulfill({ status: 404, contentType: "text/html", body: "<!doctype html><p>no bundle</p>", headers });
    if (path.endsWith("/frame.js")) return route.fulfill({ contentType: "text/javascript", body: fixture("frame.js"), headers });
    return route.fulfill({ contentType: "text/html", body: fixture("index.html"), headers });
  });
  await page.goto(`/?project=${id}`);
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await page.getByRole("tab", { name: "화면 시안", exact: true }).click();
}

const frames = (page: Page) => page.locator("iframe.source-ui-frame");

test("원본 UI 번들이 있으면 목록 썸네일과 상세를 격리된 iframe으로 표시하고 직접 편집은 기존 시안을 쓴다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/ok/index.html` });
  await expect(frames(page)).toHaveCount(2);
  for (const attribute of [["sandbox", "allow-scripts"], ["referrerpolicy", "no-referrer"]]) {
    await expect(frames(page).first()).toHaveAttribute(attribute[0], attribute[1]);
  }
  await expect(page.frameLocator("iframe.source-ui-frame").first().getByRole("heading")).toHaveText("content:계약 목록");
  await page.locator(".wire-thumbnail").first().click();
  const detail = page.frameLocator("iframe.source-ui-frame");
  await expect(detail.getByRole("heading")).toHaveText("full:계약 목록");
  await detail.getByRole("button", { name: "계약 등록" }).click();
  await expect(page.locator(".wire-pagination")).toContainText("계약 등록");
  await expect(detail.getByRole("heading")).toHaveText("full:계약 등록");
  await page.getByRole("button", { name: "화면 시안", exact: true }).click();
  await expect(frames(page)).toHaveCount(0);
  await expect(page.locator(".wire-single .wire-page")).toBeVisible();
  await page.getByRole("button", { name: "원본 UI", exact: true }).click();
  await expect(frames(page)).toHaveCount(1);
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await expect(frames(page)).toHaveCount(0);
  await expect(page.locator(".wire-single .wire-page")).toBeVisible();
});

test("번들이 없으면 원본 UI 선택 없이 기존 시안만 표시한다", async ({ page }) => {
  await open(page, null);
  await expect(page.locator(".wire-thumbnail .wire-page")).toHaveCount(2);
  await expect(frames(page)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "원본 UI", exact: true })).toHaveCount(0);
});

test("번들이 오류를 보내면 기존 시안으로 대체한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/broken/index.html` });
  await expect(page.locator(".wire-thumbnail .wire-page")).toHaveCount(2);
  await expect(frames(page)).toHaveCount(2);
  for (const frame of await frames(page).all()) await expect(frame).toBeHidden();
});

test("한 화면의 오류는 그 화면만 대체하고 다른 화면은 원본 UI로 표시한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/broken-list/index.html` });
  await expect(page.locator(".wire-thumbnail .wire-page")).toHaveCount(1);
  await expect(page.frameLocator("iframe.source-ui-frame >> visible=true").getByRole("heading")).toHaveText("content:계약 등록");
});

test("응답이 멈춘 번들도 8초 뒤 기존 시안으로 대체한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/stalled/index.html` });
  await expect(page.locator(".wire-thumbnail .wire-page")).toHaveCount(2, { timeout: 15000 });
  await expect(frames(page)).toHaveCount(0);
});


test("준비 신호가 8초 안에 오지 않으면 기존 시안으로 대체한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/silent/index.html` });
  await expect(frames(page)).toHaveCount(2);
  await expect(page.locator(".wire-thumbnail .wire-page")).toHaveCount(2, { timeout: 15000 });
  await expect(frames(page)).toHaveCount(0);
});


test("MES 원본 필수 번들 오류와 시간 초과는 기본 시안으로 대체하지 않는다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/broken/index.html`, protocol: 2, required: true });
  await expect(page.locator(".source-ui-error")).toHaveCount(2);
  await expect(page.locator(".wire-page")).toHaveCount(0);
  await expect(page.locator(".source-ui-error").first()).toContainText("fixture render failure");
  await page.locator(".wire-thumbnail").first().click();
  await page.getByRole("button", {name:"원본 화면 다시 시도"}).click();
  await expect(page.locator(".source-ui-error")).toHaveCount(1);
  await expect(page.locator(".wire-page")).toHaveCount(0);
});

test("MES 직접 편집도 원본 프레임을 보존하고 미지원 편집을 안내한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/ok/index.html`, protocol: 2, required: true });
  await page.locator(".wire-thumbnail").first().click();
  await expect(frames(page)).toHaveCount(1);
  await page.getByRole("button", {name:"직접 편집",exact:true}).click();
  await expect(frames(page)).toHaveCount(1);
  await expect(page.locator(".wire-page")).toHaveCount(0);
  await expect(page.getByLabel("원본 UI 직접 편집")).toContainText("지원하지 않는 요소 편집은 대화");
});

test("MES 응답 없는 번들은 시간 초과와 재시도를 표시한다", async ({ page }) => {
  await open(page, { url: `${RUNTIME}/silent/index.html`, protocol: 2, required: true });
  await expect(page.locator(".source-ui-error")).toHaveCount(2,{timeout:15000});
  await expect(page.locator(".wire-page")).toHaveCount(0);
});
