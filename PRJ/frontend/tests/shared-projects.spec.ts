import { execFileSync } from "node:child_process";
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

test("개발자는 배정 해제 후에도 전체 현업 확정본에서 기획을 열 수 있다", async ({ page, browser }) => {
  const { id, assignment, reader } = await shared(page, browser);
  const authorCalls: string[] = [];
  reader.on("request", (r) => { if (r.url().includes(`/api/projects/${id}`)) authorCalls.push(r.url()); });
  await expect(reader.getByRole("region", { name: "업무 선택" })).toHaveCount(0);
  await reader.getByRole("region", { name: "프로젝트 기획" }).getByRole("button", { name: /확인본 v1/ }).click();
  await expect(reader).toHaveURL(new RegExp(`shared=${id}`));
  await expect(reader.getByRole("tab", { name: "IT 상세 검토" })).toHaveAttribute("aria-selected", "true");
  await expect(reader.getByRole("group", { name: "검토 역할" }).getByRole("button")).toHaveCount(5);
  for (const tab of ["기획 내용", "기능 상세", "업무 흐름", "화면 시안"]) {
    await reader.getByRole("tab", { name: tab }).click();
    await expect(reader.getByRole("tab", { name: tab })).toHaveAttribute("aria-selected", "true");
    // Plan content such as the mock's "상세 조회와 수정" feature also names the buttons that open it.
    const controls = reader.locator(":not(.requirement-heading, .feature-article > .text-button, .thumbnail-open)");
    await expect(controls.and(reader.getByRole("button", { name: /수정|편집|내보내기|확인본 저장|업무 대화/ }))).toHaveCount(0);
  }
  await reader.reload();
  await expect(reader.getByRole("tab", { name: "화면 시안" })).toHaveAttribute("aria-selected", "true");
  expect(authorCalls).toEqual([]);
  expect((await page.request.delete(assignment, { headers })).ok()).toBe(true);
  await reader.evaluate(() => window.dispatchEvent(new Event("focus")));
  await expect(reader.getByRole("tab", { name: "API 명세" })).toHaveCount(0);
  await reader.goto("/");
  const plans = reader.getByRole("region", { name: "프로젝트 기획" });
  await expect(plans.getByLabel("프로젝트 선택")).toHaveValue("");
  await plans.getByRole("button", { name: /확인본 v1/ }).click();
  await expect(reader).toHaveURL(new RegExp(`shared=${id}`));
  await expect(reader.getByRole("tab", { name: "IT 상세 검토" })).toHaveAttribute("aria-selected", "true");
  await reader.getByRole("button", { name: "선택한 역할 분석" }).click();
  await expect(reader.locator(".role-progress")).toContainText("1/5 역할 완료", { timeout: 20000 });
  await expect(reader.getByRole("button", { name: "전체 역할 분석" })).toBeEnabled();
});

// Recreate a pre-upgrade partial review in the disposable E2E DB.
function queueRemainingWithTwoLegacyFailures(id: string) {
  const project = process.env.E2E_COMPOSE_PROJECT;
  if (!project || !/^kosa-e2e-[a-z0-9]+$/.test(project)) throw new Error("Use the isolated E2E Compose project.");
  execFileSync("docker", ["exec", "-i", `${project}-api-1`, "/app/.venv/bin/python", "-c", `
import sys
from urllib.parse import urlsplit
from app.config import settings
from app.db import connect
from app.role_reviews import MODEL_MISMATCH

url = urlsplit(settings().database_url)
assert settings().ai_mode == "mock" and (url.hostname, url.path) == ("db", "/studio_e2e")
with connect() as c:
    row = c.execute("UPDATE studio_reviews SET status='queued' WHERE project_id=%s AND target_key='revision:1' AND status='completed' RETURNING id", (sys.stdin.read(),)).fetchone()
    for role in ("planner", "security", "ux", "qa"):
        failed = role in {"ux", "qa"}
        c.execute("INSERT INTO studio_review_agents(review_id,role,status,error) VALUES (%s,%s,%s,%s)",
                  (row["id"], role, "failed" if failed else "queued", MODEL_MISMATCH if failed else None))
`], { input: id });
}

test("다른 개발자 세션의 검토를 열린 목록과 IT 상세 검토에서 확인한다", async ({ page, browser }) => {
  test.setTimeout(150000);
  const { id, reader } = await shared(page, browser);
  const observer = await browser.newContext();
  try {
    const list = await observer.newPage();
    await login(list, "/", "developer1");
    const row = list.getByRole("button", { name: /확인본 v1/ });
    await expect(row).toContainText("검토 시작 전");
    const tab = await observer.newPage();
    await login(tab, `/?shared=${id}&tab=it-review`, "developer1");
    await expect(tab.locator(".role-review-content [role=status]")).toHaveText("검토 시작 전");
    await reader.getByRole("button", { name: /확인본 v1/ }).click();
    await reader.getByRole("button", { name: "선택한 역할 분석" }).click();
    await expect(tab.getByRole("button", { name: "개발자 완료" })).toBeVisible({ timeout: 15000 });
    await expect(tab.locator(".role-review-content [role=status]")).toHaveText("미분석 역할 남음 · 1/5 완료");
    await expect(row).toContainText("미분석 역할 남음 · 1/5 완료", { timeout: 35000 });

    queueRemainingWithTwoLegacyFailures(id);
    const status = tab.locator(".role-review-content [role=status]");
    await expect(status).toHaveText("3/5 완료 · 2개 재시도 필요", { timeout: 15000 });
    await expect(row).toContainText("3/5 완료 · 2개 재시도 필요", { timeout: 35000 });
    for (const [role, next] of [["UI/UX", "4/5 완료 · 1개 재시도 필요"], ["QA", "최종 확정 대기"]]) {
      await reader.getByRole("button", { name: role + " 실패" }).click();
      await expect(reader.locator(".role-failure")).toContainText("검토를 맡은 워커의 AI 설정이 달라 시작하지 못했습니다.");
      await reader.getByRole("button", { name: "이 역할만 재시도" }).click();
      await expect(status).toHaveText(next, { timeout: 15000 });
    }
    await expect(row).toContainText("최종 확정 대기", { timeout: 35000 });
  } finally {
    await observer.close();
  }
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
  await expect(userPage.getByRole("tab", { name: "IT 상세 검토" })).toHaveCount(0);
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
  await expect(list(reader)).toContainText("아직 현업 확정본이 없어요.");
  await expect(picker(reader)).toHaveCount(0);
  await expect(reader.getByRole("heading", { name: /내 기획/ })).toBeVisible();
  expect((await page.request.put("/api/roles/DEVELOPER/plans.create", { headers, data: { enabled: true } })).ok()).toBe(true);
  await reader.reload();
  await expect(picker(reader)).toBeVisible();
});

test("읽기 화면의 기획 항목과 기능·흐름 상세에는 수정 동작이 없다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  await reader.goto(`/?shared=${id}&tab=prd`);
  await expect(reader.locator(".prd-field").first()).toBeVisible();
  await expect.soft(reader.locator(".prd-field .field-title button")).toHaveCount(0);
  const inspector = reader.locator(".inspector");
  for (const [tab, item] of [["기능 상세", ".feature-article > .text-button"], ["업무 흐름", ".react-flow__node"]]) {
    await reader.getByRole("tab", { name: tab }).click();
    await expect(inspector).toHaveCount(0);
    await reader.locator(item).first().click();
    await expect(inspector).toBeVisible();
    await expect.soft(inspector.getByRole("button", { name: "이 항목을 AI와 수정" }), tab).toHaveCount(0);
    await expect.soft(inspector.locator("input, textarea, select, [contenteditable=true]"), tab).toHaveCount(0);
  }
});

type Flow = { flow: { nodes: { title: string; x: number; y: number }[] } };
const flowed = <T extends Flow>(snapshot: T, name: string, offset: number) => ({
  ...snapshot,
  flow: {
    ...snapshot.flow,
    nodes: snapshot.flow.nodes.map((node) => ({ ...node, title: `${name} ${node.title}`, x: node.x + offset, y: node.y + offset })),
  },
});

test("업무 흐름은 버전 전환과 재조회의 첫 렌더부터 표시 중인 버전만 보여준다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  const body = await detail(reader, id);
  const at = (version: number) => ({ version, created_at: body.updated_at });
  // The heading names the response, so a frame is mixed when its nodes belong to another one.
  let response = {
    ...body, title: "응답1", status: "draft", current_version: 2, revisions: [at(2), at(1)],
    confirmed: flowed(body.confirmed, "확인본2", 4000), draft: flowed(body.confirmed, "초안가", -4000),
  };
  await reader.route(`**/api/shared/projects/${id}`, (route) => route.fulfill({ json: response }));
  await reader.route(`**/api/shared/projects/${id}/revisions/1`, (route) => route.fulfill({
    json: { ...at(1), snapshot: flowed(body.confirmed, "확인본1", 8000) },
  }));
  await reader.goto(`/?shared=${id}&tab=flow`);
  const nodes = reader.locator(".react-flow__node");
  const total = body.confirmed.flow.nodes.length;
  const shows = async (name: string) => {
    await expect(nodes.filter({ hasText: name })).toHaveCount(total);
    await expect(nodes).toHaveCount(total);
    // Readable initial scale can show part of a large graph; whole view is explicit.
    await expect.poll(() => reader.locator(".react-flow__viewport").evaluate(element => new DOMMatrix(getComputedStyle(element).transform).a)).toBeGreaterThanOrEqual(0.75);
    await reader.getByRole("button", { name: "흐름도 전체 보기", exact: true }).click();
    for (const node of await nodes.all()) await expect(node, `${name} 화면 맞춤`).toBeInViewport();
  };
  // Records every DOM commit, and marks the canvas to detect one reused for another artifact.
  const watch = () => reader.evaluate(() => {
    const frames: { heading: string; version: string; nodes: string[] }[] = [];
    const record = () => frames.push({
      heading: document.querySelector(".shared-project-header h1")?.textContent ?? "",
      version: document.querySelector<HTMLSelectElement>("#shared-version")?.value ?? "",
      nodes: [...document.querySelectorAll(".react-flow__node strong")].map((node) => node.textContent!.split(" ")[0]),
    });
    const observer = new MutationObserver(record);
    observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true });
    document.querySelector(".react-flow")!.setAttribute("data-stale-canvas", "true");
    Object.assign(window, { stopWatching: () => { observer.disconnect(); record(); return frames; } });
  });
  const change = async (name: string, version: string, action: () => Promise<unknown>) => {
    await watch();
    await action();
    await expect(nodes.filter({ hasText: name })).toHaveCount(total);
    const frames = await reader.evaluate(() =>
      (window as unknown as { stopWatching: () => { heading: string; version: string; nodes: string[] }[] }).stopWatching());
    const current = frames.filter((frame) => frame.version === version && frame.heading === response.title);
    expect(current.length).toBeGreaterThan(0);
    const mixed = current.filter((frame) => frame.nodes.some((node) => node !== name));
    expect.soft(mixed, `${name} 표시와 섞인 렌더`).toEqual([]);
    expect.soft(await reader.locator("[data-stale-canvas]").count(), `${name} 이전 캔버스 재사용`).toBe(0);
    await shows(name);
  };
  const select = (value: string) => () => reader.getByLabel("보기", { exact: true }).selectOption(value);
  const focus = () => reader.evaluate(() => { window.dispatchEvent(new Event("focus")); });
  await shows("확인본2");

  // Polling moves the default view to a new confirmed version.
  response = {
    ...response, title: "응답2", current_version: 3, revisions: [at(3), at(2), at(1)],
    confirmed: flowed(body.confirmed, "확인본3", -8000),
  };
  await change("확인본3", "3", focus);
  await change("초안가", "draft", select("draft"));
  // Polling replaces the draft while the version label stays the same.
  response = { ...response, title: "응답3", draft: flowed(body.confirmed, "초안나", 12000) };
  await change("초안나", "draft", focus);
  await change("확인본1", "1", select("1"));
  await change("확인본3", "3", select("3"));
  await change("초안나", "draft", select("draft"));
});

test("잘못된 공유 ID와 버전은 API 경로에 넣지 않는다", async ({ page, browser }) => {
  const { id, reader } = await shared(page, browser);
  await reader.goto("about:blank");
  const calls: string[] = [];
  reader.on("request", (r) => {
    const path = new URL(r.url()).pathname;
    if (/^\/api\/projects|^\/api\/shared\/projects/.test(path)) calls.push(path);
  });
  const denied = reader.getByText("이 기획을 더 이상 볼 수 없습니다.");
  for (const value of [`../../projects/${id}`, `..\\..\\projects\\${id}`, `%2e%2e/%2e%2e/projects/${id}`, `${id}/revisions/1`, `${id}?x=1`, "not-a-uuid", ""]) {
    await reader.goto(`/?shared=${encodeURIComponent(value)}&project=${id}`);
    await expect.soft(denied, value).toBeVisible();
    await reader.evaluate(() => { window.dispatchEvent(new Event("focus")); });
    await reader.waitForTimeout(200);
    expect.soft(calls, value).toEqual([]);
    calls.length = 0;
  }
  await reader.getByRole("button", { name: "프로젝트 기획" }).click();
  await expect(reader.getByRole("region", { name: "프로젝트 기획" })).toBeVisible();

  await reader.goto("about:blank");
  calls.length = 0;
  for (const value of [`../../../../projects/${id}`, "1/../../../../../projects", "0", "-1", "1e3", "1.5", ""]) {
    await reader.goto(`/?shared=${id}&version=${encodeURIComponent(value)}`);
    await expect(reader.getByLabel("보기", { exact: true }), value).toHaveValue("1");
  }
  expect([...new Set(calls)]).toEqual([`/api/shared/projects/${id}`]);
});
