import { expect, test, headers } from "./server-fixture";
import { begin, confirm, draft, login } from "./business-helpers";
import type { Browser, Page } from "@playwright/test";

async function open(page: Page, browser: Browser, response?: object) {
  await login(page);
  const id = await begin(page);
  await draft(page);
  await confirm(page);
  const source = (await (await page.request.get(`/api/projects/${id}`, { headers })).json()).project.source_id;
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const dev = accounts.find((a: { loginId: string }) => a.loginId === "developer1").id;
  await page.request.put(`/api/sources/${source}/assignments/${dev}`, { headers });
  const reader = await (await browser.newContext()).newPage();
  if (response) await reader.route("**/api-spec", (route) => route.fulfill({ json: response }));
  await login(reader, `/?shared=${id}&version=1&tab=api-spec`, "developer1");
  return reader;
}
const route = (status: string, extra = {}) => ({ status, reason: null, declarations: [], any_method: false, config_prefix_excluded: false, ...extra });
const item = (id: string, action: string, title: string) => ({
  id, action, title, method: "GET", path: `/${id}`, description: "설명", change_summary: "", current: action === "modify" ? { method: "GET", path: "/old" } : null,
  feature_ids: ["feat-1"], auth: "미확인", request_fields: [], responses: [{ status: 200, description: "성공", fields: [] }], evidence: [],
});
const completed = (decision: string, endpoints: object[] = [], checks = {}) => ({
  version: 1, status: "completed", error: null, updated_at: new Date().toISOString(), can_generate: false, blocked_reason: null,
  result: { spec: { summary: "요약", decision, decision_reason: "AI 이유", endpoints, assumptions: ["확인할 가정"], open_questions: ["미결정 질문"] },
    verification: { version: "routes.v1", decision, reason: "서버 이유", endpoints: checks } },
});

test("확인본을 저장하면 개발자에게 명세가 표시된다", async ({ page, browser }) => {
  const reader = await open(page, browser);
  await expect(reader.getByText("새로 제안됨")).toBeVisible({ timeout: 20000 });
  await expect(reader.getByText(/로컬 데모/).first()).toBeVisible();
  await expect(reader.getByText("구현 전 전체 코드에서 기존 API를 확인하세요")).toBeVisible();
});

test("확인 상태를 구분하고 명세의 HTML을 실행하지 않는다", async ({ page, browser }) => {
  const endpoints = [item("api-a", "reuse", '<img src=x onerror="window.specXss=1">'), item("api-b", "modify", "변경"), item("api-c", "create", "신규"), item("api-d", "modify", "경로 변경")];
  const reader = await open(page, browser, completed("changes", endpoints, {
    "api-a": route("confirmed", { any_method: true, config_prefix_excluded: true, declarations: [{ path: "Api.java", start_line: 3, end_line: 5 }] }),
    "api-b": route("unconfirmed", { reason: "not_found" }),
    "api-d": route("confirmed", { declarations: [{ path: "Old.java", start_line: 7, end_line: 9 }] }),
  }));
  for (const text of ["분석된 코드의 정적 선언과 경로 일치", "기존 API로 추정 · 경로 미확인", "새로 제안됨", "API 변경 3개", "메서드 제한 없음", "설정 파일에서 붙는 경로는 제외", "Api.java:3-5", "확인할 가정", "미결정 질문"])
    await expect(reader.getByText(text, { exact: true })).toBeVisible();
  await expect(reader.getByText("GET /old", { exact: true })).toHaveCount(2);
  const modified = reader.locator("details", { hasText: "경로 변경" });
  await expect(modified.locator("summary").getByText("현재 경로만 분석된 코드의 정적 선언과 일치", { exact: true })).toBeVisible();
  await expect(modified.getByText(/현재 경로\(변경 전\)에서 메서드와 경로가 일치하는지만.*변경 후 경로는 확인하지 않았습니다/)).toBeVisible();
  await expect(modified.getByText("Old.java:7-9", { exact: true })).toBeVisible();
  await expect(reader.getByText('<img src=x onerror="window.specXss=1">', { exact: true })).toBeVisible();
  expect(await reader.evaluate(() => (window as unknown as { specXss?: number }).specXss)).toBeUndefined();
  await expect(reader.getByRole("button", { name: /Try it out|실행/ })).toHaveCount(0);
});

test("서버가 지어낸 근거를 제외한 항목만 안내한다", async ({ page, browser }) => {
  const endpoints = [item("api-a", "reuse", "근거 제외"), item("api-b", "reuse", "일반 미확인"), item("api-c", "reuse", "인용 불일치")];
  const reader = await open(page, browser, completed("none", endpoints, {
    "api-a": route("unconfirmed", { reason: "unknown_evidence" }),
    "api-b": route("unconfirmed", { reason: "not_found" }),
    "api-c": route("unconfirmed", { reason: "quote_mismatch" }),
  }));
  for (const [title, notice] of [["근거 제외", "AI가 제공된 코드 발췌에 없는 근거를 인용해 그 근거를 제외했습니다."],
    ["인용 불일치", "AI가 인용한 문장이 코드 발췌와 달라 그 근거를 제외했습니다."]]) {
    await expect(reader.locator("details", { hasText: title }).getByText(notice, { exact: true })).toBeVisible();
    await expect(reader.getByText(notice, { exact: true })).toHaveCount(1);
  }
});

for (const [decision, label] of [["none", "분석된 코드 기준 API 변경 없음"], ["undetermined", "API 변경 여부를 판단할 수 없음"]])
  test(label, async ({ page, browser }) => {
    const reader = await open(page, browser, completed(decision));
    await expect(reader.getByText(label, { exact: true })).toBeVisible();
    await expect(reader.getByText("서버 이유", { exact: true })).toBeVisible();
  });

test("생성할 수 없으면 이유를 보여주고 버튼을 비활성화한다", async ({ page, browser }) => {
  const reader = await open(page, browser, { version: 1, status: "missing", result: null, error: null, updated_at: null, can_generate: false, blocked_reason: "동의가 필요합니다." });
  await expect(reader.getByText("동의가 필요합니다.")).toBeVisible();
  await expect(reader.getByRole("button", { name: "명세 생성" })).toBeDisabled();
});

test("실패한 명세를 다시 생성하고 자동으로 갱신한다", async ({ page, browser }) => {
  const failed = { version: 1, status: "failed", result: null, error: "생성 실패", updated_at: "2026-01-01", can_generate: true, blocked_reason: null };
  const reader = await open(page, browser, failed);
  let posts = 0, reads = 0;
  await reader.route("**/api-spec/generate", (r) => { posts++; return r.fulfill({ json: { ...failed, status: "queued", error: null, can_generate: false } }); });
  await reader.route("**/api-spec", (r) => r.fulfill({ json: !posts ? failed : reads++ ? completed("none") : { ...failed, status: "queued", error: null, can_generate: false } }));
  await expect(reader.getByText("생성 실패", { exact: true })).toBeVisible();
  await reader.getByRole("button", { name: "다시 생성" }).click();
  await expect(reader.getByText("API 명세를 만드는 중이에요.")).toBeVisible();
  await expect(reader.getByText("분석된 코드 기준 API 변경 없음", { exact: true })).toBeVisible();
  expect(posts).toBe(1);
});

test("상태 응답이 조회 주기보다 느려도 완료로 바뀐다", async ({ page, browser }) => {
  const queued = { version: 1, status: "queued", result: null, error: null, updated_at: null, can_generate: false, blocked_reason: null };
  const reader = await open(page, browser, queued);
  await expect(reader.getByText("API 명세를 만드는 중이에요.")).toBeVisible();
  await reader.route("**/api-spec", async (r) => {
    await new Promise((resolve) => setTimeout(resolve, 2200));
    await r.fulfill({ json: completed("none") }).catch(() => {});
  });
  await expect(reader.getByText("분석된 코드 기준 API 변경 없음", { exact: true })).toBeVisible({ timeout: 8500 });
});

test("30초보다 느린 상태 응답도 취소하지 않고 창 활성화 때는 새로 조회한다", async ({ page, browser }) => {
  const queued = { version: 1, status: "queued", result: null, error: null, updated_at: null, can_generate: false, blocked_reason: null };
  const reader = await open(page, browser, queued);
  await expect(reader.getByText("API 명세를 만드는 중이에요.")).toBeVisible();
  let reads = 0, release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  await reader.route("**/api-spec", async (r) => {
    if (!reads++) return r.fulfill({ json: queued });
    await wait;
    await r.fulfill({ json: completed("none") }).catch(() => {});
  });
  await reader.clock.install();
  await reader.reload();
  await expect(reader.getByText("API 명세를 만드는 중이에요.")).toBeVisible();
  await reader.clock.runFor(2000);
  await expect.poll(() => reads).toBe(2);
  await reader.clock.runFor(34_000);
  await reader.evaluate(() => fetch("/health").catch(() => {}));
  expect(reads).toBe(2);
  await reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect.poll(() => reads).toBe(3);
  release();
  await expect(reader.getByText("분석된 코드 기준 API 변경 없음", { exact: true })).toBeVisible();
});

test("버전을 바꾼 뒤 늦게 온 명세는 표시하지 않는다", async ({ page, browser }) => {
  const reader = await open(page, browser);
  await expect(reader.getByRole("tab", { name: "API 명세" })).toBeVisible();
  const url = new URL(reader.url());
  const id = url.searchParams.get("shared")!;
  let release!: () => void, started!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  const requested = new Promise<void>((resolve) => { started = resolve; });
  await reader.route(`**/api/shared/projects/${id}`, async (r) => {
    const body = await (await r.fetch()).json();
    await r.fulfill({ json: { ...body, current_version: 2, revisions: [{ version: 2, created_at: "" }, { version: 1, created_at: "" }] } });
  });
  const summary = (version: number) => { const value = completed("none"); return { ...value, version, result: { ...value.result, spec: { ...value.result.spec, summary: `v${version} 요약` } } }; };
  await reader.route("**/revisions/1/api-spec", async (r) => { started(); await wait; await r.fulfill({ json: summary(1) }).catch(() => {}); });
  await reader.route("**/revisions/2/api-spec", (r) => r.fulfill({ json: summary(2) }));
  await reader.reload();
  await requested;
  await reader.getByLabel("보기").selectOption("2");
  await expect(reader.getByText("v2 요약", { exact: true })).toBeVisible();
  release();
  await reader.waitForTimeout(300);
  await expect(reader.getByText("v1 요약", { exact: true })).toHaveCount(0);
});

test("초안과 USER 화면에는 명세 탭이 없다", async ({ page, browser }) => {
  const reader = await open(page, browser);
  await expect(reader.getByRole("tab", { name: "API 명세" })).toBeVisible();
  const id = new URL(reader.url()).searchParams.get("shared")!;
  await reader.route(`**/api/shared/projects/${id}`, async (r) => {
    const body = await (await r.fetch()).json();
    await r.fulfill({ json: { ...body, draft: body.confirmed } });
  });
  const calls: string[] = [];
  reader.on("request", (r) => { if (r.url().endsWith("/api-spec")) calls.push(r.url()); });
  await reader.goto(`/?shared=${id}&version=draft&tab=api-spec`);
  await expect(reader.getByRole("tab", { name: "기획 내용" })).toHaveAttribute("aria-selected", "true");
  await expect(reader.getByRole("tab", { name: "API 명세" })).toHaveCount(0);
  const detail = await (await page.request.get(`/api/projects/${id}`, { headers })).json();
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const userId = accounts.find((a: { loginId: string }) => a.loginId === "user1").id;
  await page.request.put(`/api/sources/${detail.project.source_id}/assignments/${userId}`, { headers });
  const user = await (await browser.newContext()).newPage();
  user.on("request", (r) => { if (r.url().endsWith("/api-spec")) calls.push(r.url()); });
  await login(user, `/?shared=${id}&version=1&tab=api-spec`, "user1");
  await expect(user.getByRole("tab", { name: "기획 내용" })).toHaveAttribute("aria-selected", "true");
  await expect(user.getByRole("tab", { name: "API 명세" })).toHaveCount(0);
  expect(calls).toEqual([]);
});
