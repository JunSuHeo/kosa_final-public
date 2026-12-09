import { test, expect, type Page } from "@playwright/test";
import type { Role } from "../src/accounts/types";

const A = "11111111-1111-4111-8111-111111111111";
const source = { id: "business-source", name: "발주 업무", description: "발주 개선", publication_id: "published", published_snapshot_id: "code", published_model: null };
const snapshot = { prd: { title: "발주 업무", roles: [], platforms: [], assumptions: [], sections: [{ id: "goal", title: "제품 목표", group: "개요", content: "기존 업무" }] }, requirements: [], features: [], flow: { nodes: [], edges: [] }, screens: [] };
const brief = { current_work: "발주", problem: "대기", desired_change: "승인", actors: [], rules: [], exceptions: [], confirmed_facts: [], user_statements: [], open_questions: [] };
const report = (status: string) => ({ id: "report-1", proposal_id: null, version: 1, snapshot_hash: "hash", status, ai_mode: "mock", model: "mock", agents: [] });

// 역할 검토 상태 조회를 가짜 API로 제어한다. 실제 서비스·DB에는 연결하지 않는다.
async function setup(page: Page, initial: string, expiresIn = 3600, role: Role = "ADMINISTRATOR") {
  const state = {
    gets: 0,
    inflight: 0,
    maxInflight: 0,
    aborted: 0,
    holdRefresh: null as Promise<void> | null,
    queue: [] as (() => Promise<{ status: number; body: unknown }>)[],
  };
  const permissions = ["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export"];
  const identity = { account: { id: "poll-owner", loginId: "worker", name: "담당자", role, active: true }, policy: { [role]: Object.fromEntries(permissions.map((p) => [p, true])) } };
  const detail = { project: { id: A, source_id: source.id, title: "발주 업무", idea: "발주 승인 개선", current_version: 1, updated_at: new Date().toISOString(), conversation_brief: brief }, revision: { version: 1, snapshot }, proposal: null, job: null, messages: [], revisions: [], screen_previews: [] };
  await page.clock.install();
  await page.route("**/health", (route) => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "mock", status: "ok" } }));
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    if (path === "/api/auth/login" || path === "/api/auth/refresh") {
      if (path === "/api/auth/refresh" && state.holdRefresh) await state.holdRefresh;
      return route.fulfill({ json: { access_token: "fixture", refresh_token: "refresh", expires_in: expiresIn, identity } });
    }
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/sources") return route.fulfill({ json: [source] });
    if (path === "/api/projects") return route.fulfill({ json: [detail.project] });
    if (path === `/api/projects/${A}`) return route.fulfill({ json: detail });
    if (path === `/api/projects/${A}/reviews` && req.method() === "GET") {
      const next = state.queue.shift();
      state.gets += 1;
      state.inflight += 1;
      state.maxInflight = Math.max(state.maxInflight, state.inflight);
      const result = next ? await next() : { status: 200, body: report(initial) };
      state.inflight -= 1;
      return route.fulfill({ status: result.status, json: result.body as object });
    }
    return route.fulfill({ json: [] });
  });
  // 화면 쪽에서 /reviews 조회마다 id를 붙여 시작 시각(가상 시계)과 종료(거절 또는 본문 처리 완료)를 같은 id로 기록한다.
  await page.addInitScript(() => {
    const w = window as unknown as { __rv: { starts: number[]; done: Record<number, boolean>; stall?: boolean } };
    w.__rv = { starts: [], done: {} };
    const ids = new WeakMap<Response, number>();
    const isReview = (u: unknown) => String(u).includes("/reviews");
    const rawFetch = window.fetch.bind(window);
    window.fetch = (input, init) => {
      if (!isReview(input instanceof Request ? input.url : input)) return rawFetch(input, init);
      const id = w.__rv.starts.length;
      w.__rv.starts.push(Date.now());
      if (w.__rv.stall) {
        // 헤더(200)만 받고 본문이 멈춘 응답: 요청이 abort되면 본문 읽기가 거절된다.
        w.__rv.stall = false;
        const body = new ReadableStream({
          start(c) { init?.signal?.addEventListener("abort", () => c.error(new DOMException("Aborted", "AbortError"))); },
        });
        const res = new Response(body, { status: 200, headers: { "Content-Type": "application/json" } });
        ids.set(res, id);
        return Promise.resolve(res);
      }
      const p = rawFetch(input, init);
      p.then((res) => ids.set(res, id), () => { w.__rv.done[id] = true; });
      return p;
    };
    const rawJson = Response.prototype.json;
    Response.prototype.json = function () {
      const id = ids.get(this);
      // 본문 읽기가 성공하든 거절되든(abort) 종료로 기록한다.
      return rawJson.call(this).finally(() => {
        if (id !== undefined) w.__rv.done[id] = true;
      });
    };
  });
  page.on("requestfailed", (req) => {
    if (req.url().includes("/reviews")) state.aborted += 1;
  });
  await page.goto(`/?project=${A}`);
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  return state;
}
for (const role of ["USER1", "USER2"] as const) {
  test(`${role} 기획자에게 IT 상세 검토 탭을 숨긴다`, async ({ page }) => {
    const state = await setup(page, "completed", undefined, role);
    await expect(page.locator(".panel-heading").getByText("내용 확인", { exact: true })).toBeVisible();
    await expect(page.getByRole("group", { name: "확인 방식" })).toHaveCount(0);
    await expect(page.getByRole("button", { name: "IT 상세 검토", exact: true })).toHaveCount(0);
    expect(state.gets).toBe(0);
  });
}

// 가상 시계를 멈춰 이후 시간 경과를 runFor로만 진행한다.
async function freeze(page: Page) {
  const now = await page.evaluate(() => Date.now());
  await page.clock.pauseAt(now + 200);
  await page.waitForTimeout(500);
}
const rv = (page: Page) => page.evaluate(() => (window as unknown as { __rv: { starts: number[]; done: Record<number, boolean> } }).__rv);
// 지금까지 시작된 모든 조회(취소된 것 포함)가 종료되고 응답이 처리될 때까지 기다린 뒤 시계를 진행한다.
async function idle(page: Page, started: number) {
  await expect.poll(async () => {
    const { starts, done } = await rv(page);
    return starts.length >= started && starts.every((_, i) => done[i]);
  }).toBe(true);
  await page.evaluate(() => new Promise<void>((done) => { const c = new MessageChannel(); c.port1.onmessage = () => done(); c.port2.postMessage(0); }));
}
// n번째 조회가 도착할 때까지 시계를 진행하고, 직전 조회와의 가상 시간 간격을 돌려준다.
async function advanceToRequest(page: Page, state: { gets: number }, n: number, delay: number, inflightMs = 0) {
  await idle(page, 1);
  await page.clock.runFor(delay - 500);
  await page.waitForTimeout(50);
  expect(state.gets).toBe(n - 1);
  for (let i = 0; i < 300 && state.gets < n; i += 1) {
    await page.clock.runFor(100);
    await page.waitForTimeout(10);
  }
  expect(state.gets).toBe(n);
  const starts = (await rv(page)).starts;
  // 개발 서버의 초기 effect 중복 실행으로 첫 시작 시각이 겹칠 수 있어 마지막 두 시각만 비교한다.
  const gap = starts[starts.length - 1] - starts[starts.length - 2];
  // inflightMs: 직전 조회가 응답을 기다린 가상 시간(시작 시각 간격에 포함된다).
  expect(gap).toBeGreaterThanOrEqual(delay + inflightMs);
  expect(gap).toBeLessThan(delay + inflightMs + 1000);
}
const fail = async () => ({ status: 503, body: { detail: "일시 오류" } });
const ok = (status: string) => async () => ({ status: 200, body: report(status) });

test("상태 조회가 느려도 요청이 겹치지 않는다", async ({ page }) => {
  const state = await setup(page, "running");
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  // 첫 조회(최초 로드)는 즉시 응답하고 두 번째(폴링)를 지연시킨다. 제한 시간(10초) 안에 응답한다.
  state.queue.push(ok("running"), async () => { await held; return { status: 200, body: report("running") }; });
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  await advanceToRequest(page, state, 2, 1600);
  await page.clock.runFor(8000);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(2);
  expect(state.maxInflight).toBe(1);
  release();
  await advanceToRequest(page, state, 3, 1600, 8000);
  expect(state.maxInflight).toBe(1);
});

test("연속 실패하면 간격을 늘리고 성공하면 복구하며 완료되면 멈춘다", async ({ page }) => {
  const state = await setup(page, "running");
  state.queue.push(ok("running"), fail, fail, ok("running"), ok("completed"));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  await advanceToRequest(page, state, 2, 1600); // 1번째 실패
  await advanceToRequest(page, state, 3, 3200); // 2번째 실패 후 2배
  await expect(page.getByRole("alert")).toContainText("일시 오류");
  await advanceToRequest(page, state, 4, 6400); // 연속 실패 간격 4배, 성공
  await advanceToRequest(page, state, 5, 1600); // 성공 후 기본 간격 복구, completed
  await expect(page.getByRole("alert")).toHaveCount(0);
  // 완료 결과가 화면에 반영(진행 표시 제거)된 뒤에 시계를 진행한다.
  await expect(page.locator(".role-progress")).toBeVisible();
  await expect(page.locator(".role-progress .spin")).toHaveCount(0);
  await idle(page, 1);
  await page.clock.runFor(60000);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(5);
  expect(state.maxInflight).toBe(1);
});

test("연속 실패 간격은 12.8초를 넘지 않는다", async ({ page }) => {
  const state = await setup(page, "running");
  state.queue.push(ok("running"), fail, fail, fail, fail, fail);
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  const delays = [1600, 3200, 6400, 12800, 12800];
  for (const [i, delay] of delays.entries()) await advanceToRequest(page, state, i + 2, delay);
});

test("응답이 끝나지 않는 조회는 제한 시간 뒤 중단하고 백오프 후 다시 조회한다", async ({ page }) => {
  const state = await setup(page, "running");
  state.queue.push(ok("running"), () => new Promise(() => undefined), ok("completed"));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  await advanceToRequest(page, state, 2, 1600);
  await page.clock.runFor(9000); // 제한 시간(10초) 전에는 그대로 기다린다.
  await page.waitForTimeout(100);
  expect(state.aborted).toBe(0);
  await page.clock.runFor(1500); // 제한 시간 초과로 요청을 취소한다.
  await expect.poll(() => state.aborted).toBe(1);
  await expect(page.getByRole("alert")).toContainText("지연");
  expect(state.gets).toBe(2);
  // 시간 초과는 실패로 처리되어 요청 시작 후 10초 + 3.2초 백오프 뒤 다시 조회한다.
  await idle(page, 1);
  await page.clock.runFor(2000);
  await page.waitForTimeout(50);
  expect(state.gets).toBe(2);
  for (let i = 0; i < 100 && state.gets < 3; i += 1) {
    await page.clock.runFor(100);
    await page.waitForTimeout(10);
  }
  expect(state.gets).toBe(3);
  const starts = (await rv(page)).starts;
  const gap = starts[starts.length - 1] - starts[starts.length - 2];
  expect(gap).toBeGreaterThanOrEqual(13200);
  expect(gap).toBeLessThan(14200);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.locator(".role-progress")).toBeVisible();
  await expect(page.locator(".role-progress .spin")).toHaveCount(0);
  await idle(page, 1);
  await page.clock.runFor(60000);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(3);
});

test("언마운트하면 진행 중인 상태 조회를 취소하고 타이머를 멈춘다", async ({ page }) => {
  const state = await setup(page, "running");
  let release!: () => void;
  const held = new Promise<void>((resolve) => (release = resolve));
  state.queue.push(ok("running"), async () => { await held; return { status: 200, body: report("running") }; });
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  await advanceToRequest(page, state, 2, 1600);
  await page.getByRole("button", { name: "업무 내용 확인", exact: true }).click();
  await expect.poll(() => state.aborted).toBeGreaterThan(0);
  release(); // 화면을 떠난 뒤 도착한 늦은 응답은 새 조회를 예약하지 않는다.
  await page.waitForTimeout(100);
  await page.clock.runFor(60000);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(2);
});

test("최초 조회가 응답하지 않아도 제한 시간 뒤 안내하고 백오프 후 다시 조회한다", async ({ page }) => {
  const state = await setup(page, "running");
  state.queue.push(() => new Promise(() => undefined), ok("completed"));
  await freeze(page); // 시계를 멈춘 채 화면에 진입해 모든 시각을 가상 시계로만 진행한다.
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await page.clock.runFor(9999); // 제한 시간(10초) 직전까지는 그대로 기다린다.
  await page.waitForTimeout(100);
  expect(state.aborted).toBe(0);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.clock.runFor(1);
  await expect.poll(() => state.aborted).toBe(1);
  await expect(page.getByRole("alert")).toContainText("지연");
  await expect(page.getByText("검토 결과를 불러오고 있어요.")).toBeVisible();
  await idle(page, 1);
  await page.clock.runFor(1599); // 10초 제한 + 1.6초 백오프(11600ms) 직전에는 재조회가 없다.
  await page.waitForTimeout(100);
  expect(state.gets).toBe(1);
  await page.clock.runFor(1);
  await expect.poll(() => state.gets).toBe(2);
  const starts = (await rv(page)).starts;
  expect(starts[starts.length - 1] - starts[starts.length - 2]).toBe(11600);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.locator(".role-progress")).toBeVisible();
  await expect(page.locator(".role-progress .spin")).toHaveCount(0);
  await idle(page, 1);
  await page.clock.runFor(60000);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(2);
});

test("인증 갱신이 응답하지 않아도 제한 시간 뒤 안내하고 갱신 후 다시 조회한다", async ({ page }) => {
  // 만료가 임박한 토큰이라 /reviews 조회 전에 /api/auth/refresh를 기다린다.
  const state = await setup(page, "completed", 30);
  let release!: () => void;
  state.holdRefresh = new Promise<void>((resolve) => (release = resolve));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await page.waitForTimeout(300);
  expect(state.gets).toBe(0);
  await freeze(page);
  await page.clock.runFor(8000);
  await page.waitForTimeout(100);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.clock.runFor(2500);
  await expect(page.getByRole("alert")).toContainText("지연");
  expect(state.gets).toBe(0);
  release(); // 갱신이 끝나면 다음 재조회는 정상 동작한다(공용 갱신 상태가 오염되지 않는다).
  await page.waitForTimeout(100);
  for (let i = 0; i < 100 && state.gets < 1; i += 1) {
    await page.clock.runFor(100);
    await page.waitForTimeout(10);
  }
  expect(state.gets).toBe(1);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.locator(".role-progress")).toBeVisible();
});

test("응답 헤더만 받고 본문이 멈춘 조회도 제한 시간 뒤 중단하고 백오프 후 다시 조회한다", async ({ page }) => {
  const state = await setup(page, "running");
  state.queue.push(ok("running"), ok("completed"));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await expect.poll(() => state.gets).toBe(1);
  await freeze(page);
  await idle(page, 1);
  const before = (await rv(page)).starts.length;
  await page.evaluate(() => { (window as unknown as { __rv: { stall: boolean } }).__rv.stall = true; });
  await page.clock.runFor(1600); // 폴링이 시작되고 헤더만 받은 응답의 본문이 멈춘다.
  await expect.poll(async () => (await rv(page)).starts.length).toBe(before + 1);
  // 폴링 타이머가 멈추기 전 시계 위치에 따라 달라지므로 조회 시작 시각 기준으로 제한 시간(10초)에 맞춘다.
  const stalledAt = (await rv(page)).starts[before];
  const elapsed = (await page.evaluate(() => Date.now())) - stalledAt;
  await page.clock.runFor(10000 - elapsed - 1);
  await page.waitForTimeout(100);
  await expect(page.getByRole("alert")).toHaveCount(0);
  await page.clock.runFor(1); // 제한 시간 초과로 본문 읽기가 abort 거절된다.
  await expect(page.getByRole("alert")).toContainText("지연");
  await idle(page, before + 1); // 본문 읽기 거절도 종료로 기록되어야 한다.
  await page.clock.runFor(3199);
  await page.waitForTimeout(100);
  expect(state.gets).toBe(1);
  await page.clock.runFor(1);
  await expect.poll(() => state.gets).toBe(2); // 10초 + 3.2초 백오프 뒤 정상 조회
  await expect(page.getByRole("alert")).toHaveCount(0);
  await expect(page.locator(".role-progress .spin")).toHaveCount(0);
});

test("인증 갱신 대기 중 화면을 떠나면 갱신이 끝나도 그 조회는 요청을 보내지 않는다", async ({ page }) => {
  const state = await setup(page, "completed", 30);
  let release!: () => void;
  state.holdRefresh = new Promise<void>((resolve) => (release = resolve));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  await page.waitForTimeout(300);
  expect(state.gets).toBe(0);
  await freeze(page);
  await page.clock.runFor(3000); // 제한 시간 전: 조회는 갱신을 기다리는 중이다.
  await page.getByRole("button", { name: "업무 내용 확인", exact: true }).click();
  await page.waitForTimeout(100);
  const before = (await rv(page)).starts.length;
  release();
  await page.waitForTimeout(200);
  await page.clock.runFor(60000);
  await page.waitForTimeout(100);
  // 갱신 대기가 abort로 끝났으므로 갱신 뒤에도 이탈한 조회의 fetch 호출이 생기지 않는다.
  expect((await rv(page)).starts.length).toBe(before);
  expect(state.gets).toBe(0);
});

test("검토 추가 근거는 인용문 대신 코드 위치로 보이고 위치 목록으로 이동한다", async ({ page }) => {
  const state = await setup(page, "completed");
  const location = { path: "src/order/OrderService.java", start_line: 17, end_line: 32 };
  const finding = {
    severity: "warning", title: "승인 상태 전이 확인", rationale: "근거", recommendation: "제안", acceptance: ["확인"],
    evidence: [{ target_id: "goal", quote: "기존 업무" }, { target_id: "code-pack-1", ...location }],
  };
  const completed = {
    ...report("completed"),
    evidence_locations: [{ evidence_id: "code-pack-1", ...location }],
    agents: [{ role: "developer", status: "completed", attempts: [], error: null, updated_at: null,
               result: { summary: "요약", reviewed_checks: ["API 계약과 동시성"], findings: [finding] } }],
  };
  state.queue.push(async () => ({ status: 200, body: completed }));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  const evidence = page.getByRole("button", { name: "코드 근거 상세 보기" });
  await expect(evidence).toBeVisible();
  await expect(page.getByRole("button", { name: "기존 업무 제품 목표" })).toBeVisible();
  await evidence.click();
  await expect(page.locator("#role-code-evidence")).toHaveAttribute("open", "");
  const target = page.locator("#role-code-evidence #review-evidence-code-pack-1");
  await expect(target).toBeFocused();
  await expect(target).toContainText("src/order/OrderService.java:17–32");
});

test("서버가 제외한 검토 근거는 지적마다 한 줄로 안내하고 모두 빠진 지적은 근거 없음으로 표시한다", async ({ page }) => {
  const state = await setup(page, "completed");
  const base = { severity: "warning", rationale: "근거", recommendation: "제안", acceptance: ["확인"] };
  const completed = {
    ...report("completed"),
    agents: [{ role: "developer", status: "completed", attempts: [], error: null, updated_at: null,
               result: { summary: "요약", reviewed_checks: ["API 계약과 동시성"],
                         findings: [{ ...base, title: "일부 제외", evidence: [{ target_id: "goal", quote: "기존 업무" }] },
                                    { ...base, title: "모두 제외", evidence: [] }],
                         evidence_removed: [{ finding: 0, target_id: "code-9", reason: "unknown_evidence" },
                                            { finding: 1, target_id: "goal", reason: "quote_mismatch" },
                                            { finding: 1, target_id: "code-8", reason: "unknown_evidence" }] } }],
  };
  state.queue.push(async () => ({ status: 200, body: completed }));
  await page.getByRole("button", { name: "IT 상세 검토", exact: true }).click();
  const [partly, emptied] = [page.locator(".role-finding").nth(0), page.locator(".role-finding").nth(1)];
  await expect(partly).toContainText("AI가 인용한 근거 1개가 기획·코드 발췌와 맞지 않아 제외했습니다.");
  await expect(partly.getByRole("button", { name: "기존 업무 제품 목표" })).toBeVisible();
  await expect(emptied).toContainText("근거 없음: AI가 인용한 근거가 기획·코드 발췌와 맞지 않아 모두 제외했습니다.");
  await expect(emptied.locator(".finding-evidence")).toHaveCount(0);
  await expect(emptied.locator(".finding-severity")).toHaveText("확인 필요"); // 심각도는 그대로
});
