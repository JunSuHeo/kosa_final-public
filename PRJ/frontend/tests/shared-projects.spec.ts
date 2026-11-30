import { expect, test, headers, loginHeaders } from "./server-fixture";
import { begin, confirm, draft, login } from "./business-helpers";
import type { Browser, Page } from "@playwright/test";

async function shared(page: Page, browser: Browser) {
  await login(page);
  const id = await begin(page);
  await draft(page);
  await confirm(page);
  const source = (await (await page.request.get(`/api/projects/${id}`, { headers })).json()).project.source_id;
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const dev = accounts.find((a: { loginId: string }) => a.loginId === "developer1").id;
  const assignment = `/api/sources/${source}/assignments/${dev}`;
  expect((await page.request.put(assignment, { headers })).ok()).toBe(true);
  const reader = await (await browser.newContext()).newPage();
  await login(reader, "/", "developer1");
  return { id, source, assignment, reader };
}

test("개발자는 확인본을 읽고 배정 해제 후 내용을 볼 수 없다", async ({ page, browser }) => {
  const { id, assignment, reader } = await shared(page, browser);
  const authorCalls: string[] = [];
  reader.on("request", (r) => { if (r.url().includes(`/api/projects/${id}`)) authorCalls.push(r.url()); });
  await expect(reader.getByRole("region", { name: "업무 선택" })).toHaveCount(0);
  await reader.getByRole("region", { name: "프로젝트 기획" }).getByRole("button", { name: /확인본 v1/ }).click();
  await expect(reader).toHaveURL(new RegExp(`shared=${id}`));
  await expect(reader.getByText("읽기 전용", { exact: true })).toBeVisible();
  for (const tab of ["기획 내용", "기능 상세", "업무 흐름", "화면 시안"]) {
    await reader.getByRole("tab", { name: tab }).click();
    await expect(reader.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true");
    // Plan content such as the mock's "상세 조회와 수정" feature also names the buttons that open it.
    const controls = reader.locator(":not(.requirement-heading, .feature-article > .text-button, .wire-thumbnail)");
    await expect(controls.and(reader.getByRole("button", { name: /수정|편집|내보내기|확인본 저장|업무 대화/ }))).toHaveCount(0);
  }
  await reader.reload();
  await expect(reader.getByRole("tab", { name: "화면 시안" })).toHaveAttribute("aria-selected", "true");
  expect(authorCalls).toEqual([]);
  expect((await page.request.delete(assignment, { headers })).ok()).toBe(true);
  await reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(reader.getByText("이 기획을 더 이상 볼 수 없습니다.")).toBeVisible();
  await expect(reader.getByRole("tab")).toHaveCount(0);
});

test("기획을 바꾼 뒤 늦게 온 응답은 표시하지 않는다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await (await reader.request.get(`/api/shared/projects/${id}`, { headers: await loginHeaders(reader.request, "developer1") })).json();
  const other = "00000000-0000-4000-8000-000000000001";
  let release!: () => void;
  const wait = new Promise<void>((resolve) => { release = resolve; });
  await reader.route(`**/api/shared/projects/${id}`, async (route) => {
    await wait;
    await route.fulfill({ json: { ...body, title: "이전 기획" } }).catch(() => {});
  });
  await reader.route(`**/api/shared/projects/${other}`, (route) => route.fulfill({ json: { ...body, id: other, title: "현재 기획" } }));
  const requested = reader.waitForRequest(`**/api/shared/projects/${id}`);
  await reader.goto(`/?shared=${id}`);
  await requested;
  await reader.evaluate((next) => { history.pushState({}, "", `/?shared=${next}`); dispatchEvent(new PopStateEvent("popstate")); }, other);
  await expect(reader.getByRole("heading", { name: "현재 기획" })).toBeVisible();
  release();
  await reader.waitForTimeout(300);
  await expect(reader.getByText("이전 기획")).toHaveCount(0);
});

test("USER는 본인 기획은 작성 화면에서, 동료의 초안은 읽기 화면에서 연다", async ({ page, browser }) => {
  const { id, source } = await shared(page, browser);
  const base = { title: "동료 기획", author_name: "동료", current_version: 0, updated_at: new Date().toISOString() };
  const accounts = await (await page.request.get("/api/accounts/assignment-options", { headers })).json();
  const user = accounts.find((a: { loginId: string }) => a.loginId === "user1").id;
  await page.request.put(`/api/sources/${source}/assignments/${user}`, { headers });
  const userPage = await (await browser.newContext()).newPage();
  await userPage.route("**/api/shared/sources/*/projects", (route) => route.fulfill({ json: [
    { ...base, id, mine: false, status: "draft" },
    { ...base, id: crypto.randomUUID(), title: "제목 미정", mine: false, status: "preparing" },
    { ...base, id: "00000000-0000-4000-8000-000000000002", title: "내 기획", mine: true, status: "confirmed", current_version: 1 },
  ] }));
  await login(userPage, "/", "user1");
  const list = userPage.getByRole("region", { name: "프로젝트 기획" });
  await expect(userPage.getByRole("region", { name: "업무 선택" })).toBeVisible();
  await expect(list.getByRole("button", { name: /제목 미정.*초안 준비 중/ })).toBeDisabled();
  await list.getByRole("button", { name: /동료 기획.*작성 중/ }).click();
  await expect(userPage).toHaveURL(new RegExp(`shared=${id}`));
  await userPage.goBack();
  await list.getByRole("button", { name: /내 기획.*확인본 v1/ }).click();
  await expect(userPage).toHaveURL(/project=00000000-0000-4000-8000-000000000002/);
});

async function detail(reader: Page, id: string) {
  return (await reader.request.get(`/api/shared/projects/${id}`, { headers: await loginHeaders(reader.request, "developer1") })).json();
}
const titled = (snapshot: { prd: object }, title: string) => ({ ...snapshot, prd: { ...snapshot.prd, title } });

test("초안과 확인본을 바꿔 본다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await detail(reader, id);
  const draftSnapshot = titled(body.confirmed, "초안 제목");
  let response = { ...body, status: "draft", draft: draftSnapshot, confirmed: titled(body.confirmed, "확인본 제목") };
  await reader.route(`**/api/shared/projects/${id}`, (route) => route.fulfill({ json: response }));
  await reader.goto(`/?shared=${id}`);
  await expect(reader.getByRole("heading", { name: "확인본 제목" })).toBeVisible();
  await reader.getByLabel("보기", { exact: true }).selectOption({ label: "작성 중" });
  await expect(reader.getByRole("heading", { name: "초안 제목" })).toBeVisible();
  await expect(reader).toHaveURL(/version=draft/);
  await reader.goBack();
  await expect(reader.getByRole("heading", { name: "확인본 제목" })).toBeVisible();

  response = { ...response, confirmed: null, current_version: 0, revisions: [] };
  await reader.goto(`/?shared=${id}`);
  await expect(reader.getByRole("heading", { name: "초안 제목" })).toBeVisible();
});

test("과거 확인본이 거부되면 모두 지우고 일시 오류에는 현재 내용을 유지한다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await detail(reader, id);
  let detailStatus = 200;
  let revisionStatus = 200;
  let detailCalls = 0;
  await reader.route(`**/api/shared/projects/${id}`, (route) => {
    detailCalls++;
    return route.fulfill(detailStatus === 200
      ? { json: { ...body, current_version: 2, revisions: [{ version: 2, created_at: body.updated_at }, ...body.revisions] } }
      : { status: detailStatus, json: { detail: "조회 실패" } });
  });
  await reader.route(`**/api/shared/projects/${id}/revisions/1`, (route) => route.fulfill(revisionStatus === 200
    ? { json: { version: 1, created_at: body.updated_at, snapshot: titled(body.confirmed, "과거 확인본 제목") } }
    : { status: revisionStatus, json: { detail: "조회 실패" } }));
  await reader.goto(`/?shared=${id}&version=1`);
  const old = reader.getByRole("heading", { name: "과거 확인본 제목" });
  const denied = reader.getByText("이 기획을 더 이상 볼 수 없습니다.");
  const focus = () => reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(old).toBeVisible();

  detailStatus = revisionStatus = 503;
  const before = detailCalls;
  await focus();
  await expect.poll(() => detailCalls).toBeGreaterThan(before);
  await expect(reader.getByText("조회 실패")).toBeVisible();
  await expect(old).toBeVisible();

  // Only the revision is denied; the detail response still succeeds.
  detailStatus = 200;
  revisionStatus = 404;
  await focus();
  await expect(denied).toBeVisible();
  await expect(old).toHaveCount(0);
  await expect(reader.getByRole("tab")).toHaveCount(0);
  await expect(reader.getByLabel("보기", { exact: true })).toHaveCount(0);

  // Only the detail is denied; the old revision still succeeds.
  revisionStatus = 200;
  await reader.reload();
  await expect(old).toBeVisible();
  detailStatus = 403;
  await focus();
  await expect(denied).toBeVisible();
  await expect(old).toHaveCount(0);

  // Expired sessions return to login without leaving the plan on screen.
  detailStatus = 200;
  await reader.reload();
  await expect(old).toBeVisible();
  detailStatus = 401;
  await focus();
  await expect(reader.getByRole("form", { name: "로그인", exact: true })).toBeVisible();
  await expect(old).toHaveCount(0);
});

test("읽기 화면은 작성자 API와 산출물 저장소를 쓰지 않고 시안을 이동·확대한다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await detail(reader, id);
  const marker = "저장되면 안 되는 산출물";
  await reader.route(`**/api/shared/projects/${id}`, (route) => route.fulfill({ json: { ...body, confirmed: titled(body.confirmed, marker) } }));
  const authorCalls: string[] = [];
  await reader.goto("about:blank");
  reader.on("request", (r) => { if (new URL(r.url()).pathname.startsWith("/api/projects")) authorCalls.push(r.url()); });
  await reader.goto(`/?shared=${id}&project=${id}&tab=prd`);
  await expect(reader.getByRole("heading", { name: marker })).toBeVisible();
  await reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await reader.getByRole("tab", { name: "화면 시안" }).click();
  await reader.locator(".wire-thumbnail").first().click();
  const zoom = reader.locator(".zoom-value");
  const initial = await zoom.textContent();
  await reader.getByRole("button", { name: "와이어프레임 확대" }).click();
  await expect(zoom).not.toHaveText(initial!);
  await reader.getByRole("button", { name: "다음 화면", exact: true }).click();
  await expect(reader.locator(".wire-pagination")).toContainText(body.confirmed.screens[1].title);
  await expect(reader.locator(".wire-inspector").getByRole("textbox")).toHaveCount(0);
  await expect(reader.locator(".wire-page [role=button]")).toHaveCount(0);
  await reader.getByRole("button", { name: "업무 흐름에서 확인" }).click();
  await expect(reader.getByRole("tab", { name: "업무 흐름" })).toHaveAttribute("aria-selected", "true");
  await reader.goBack();
  await expect(reader.getByRole("tab", { name: "화면 시안" })).toHaveAttribute("aria-selected", "true");
  expect(authorCalls).toEqual([]);
  const stored = await reader.evaluate(() => JSON.stringify([{ ...localStorage }, { ...sessionStorage }]));
  expect(stored).not.toContain(marker);
  expect(stored).not.toContain(body.confirmed.prd.sections[0].content);
});

test("관리자와 배정되지 않은 사용자의 홈, 작성 권한을 받은 개발자의 홈을 구분한다", async ({ page, browser }) => {
  const list = (target: Page) => target.getByRole("region", { name: "프로젝트 기획" });
  const picker = (target: Page) => target.getByRole("region", { name: "업무 선택" });
  await login(page);
  await expect(picker(page)).toBeVisible();
  await expect(list(page)).toHaveCount(0);
  const reader = await (await browser.newContext()).newPage();
  await login(reader, "/", "developer1");
  await expect(list(reader)).toContainText("배정된 프로젝트가 없어요.");
  await expect(picker(reader)).toHaveCount(0);
  await expect(reader.getByRole("heading", { name: /내 기획/ })).toBeVisible();
  expect((await page.request.put("/api/roles/DEVELOPER/plans.create", { headers, data: { enabled: true } })).ok()).toBe(true);
  await reader.reload();
  await expect(picker(reader)).toBeVisible();
});
