import { test, expect, type Page } from "@playwright/test";

const A = "11111111-1111-4111-8111-111111111111";
const B = "22222222-2222-4222-8222-222222222222";
const owner = "journey-owner";
const source = { id: "business-source", name: "발주 업무", description: "발주 개선", publication_id: "published", published_snapshot_id: "code", published_model: null };
const snapshot = (text = "기존 업무") => ({ prd: { title: "발주 업무", roles: [], platforms: [], assumptions: [], sections: [{ id: "goal", title: "제품 목표", group: "개요", content: text }] }, requirements: [], features: [], flow: { nodes: [], edges: [] }, screens: [] });
const brief = { current_work: "발주", problem: "대기", desired_change: "승인", actors: [], rules: [], exceptions: [], confirmed_facts: [], user_statements: [], open_questions: [] };
const question = { key: "decision", title: "승인 담당자는 누구인가요?", options: ["팀장", "담당자"] };
function data(id: string, empty = false) {
  const value = snapshot();
  if (empty) value.prd.sections = [];
  return { project: { id, source_id: source.id, title: id === B ? "다른 업무" : "발주 업무", idea: "발주 승인 개선", current_version: empty ? 0 : 1, updated_at: new Date().toISOString(), conversation_brief: brief }, revision: { version: empty ? 0 : 1, snapshot: value }, proposal: null as any, job: null as any, messages: [], revisions: [], screen_previews: [], ai_revision: { has_draft: false, used: false } };
}
async function setup(page: Page, options: { pending?: boolean; empty?: boolean; questions?: boolean } = {}) {
  const all: Record<string, ReturnType<typeof data>> = { [A]: data(A, options.empty), [B]: data(B) };
  if (options.pending) all[A].proposal = { id: "pending", review_items: [], review_changes: [], review_token: "fixture", base_version: all[A].project.current_version, candidate: snapshot("작성 중인 개선안"), issues: [{ severity: "blocking", target: "prd", message: "연결 확인 필요" }], diff: [], summary: "개선안" };
  if (options.questions) all[A].job = { id: "discussion", kind: "discuss", status: "completed", stage: "done", partial: { discussion: { reply: "정리했어요", questions: [question] } }, questions: [], base_version: all[A].project.current_version };
  const state = { all, creates: [] as any[], jobs: [] as any[], answers: [] as any[], saves: [] as any[], failList: false, failDetail: false, abortCreate: false, abortJob: false, holdSave: null as null | Promise<void>, holdJob: null as null | Promise<void>, holdDecision: null as null | Promise<void>, holdDetail: null as null | Promise<void>, decisionStarted: false, saveStarted: false };
  const permissions = ["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export"];
  const identity = { account: { id: owner, loginId: "worker", name: "담당자", role: "USER1", active: true }, policy: { USER1: Object.fromEntries(permissions.map(p => [p, true])) } };
  await page.route("**/health", route => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "mock", status: "ok" } }));
  await page.route("**/api/**", async route => {
    const req = route.request(), path = new URL(req.url()).pathname;
    if (path === "/api/auth/login") return route.fulfill({ json: { access_token: "fixture", refresh_token: "refresh", expires_in: 3600, identity } });
    if (path === "/api/auth/me") return route.fulfill({ json: identity });
    if (path === "/api/sources") return route.fulfill({ json: [source] });
    if (path === "/api/projects" && req.method() === "POST") {
      const body = req.postDataJSON(); state.creates.push(body); state.all[body.id] = data(body.id, true);
      if (state.abortCreate) { state.abortCreate = false; return route.abort("failed"); }
      return route.fulfill({ json: state.all[body.id].project });
    }
    if (path === "/api/projects") return state.failList ? route.fulfill({ status: 503, json: { detail: "목록을 다시 불러와 주세요" } }) : route.fulfill({ json: Object.values(all).map(x => x.project) });
    const match = path.match(/^\/api\/projects\/([^/]+)(.*)$/);
    if (match) {
      const [, id, tail] = match;
      if (tail === "/jobs" && req.method() === "POST") {
        state.jobs.push(req.postDataJSON());
        if (state.holdJob) await state.holdJob;
        if (state.abortJob) { state.abortJob = false; return route.abort("failed"); }
        return route.fulfill({ json: { id: req.postDataJSON().id, kind: req.postDataJSON().kind, status: "queued", stage: "prd", questions: [], partial: {}, base_version: 1 } });
      }
      if (tail.endsWith("/answers")) {
        state.answers.push(req.postDataJSON());
        return route.fulfill({ json: { ...all[id].job, status: "queued" } });
      }
      if (tail.endsWith("/approve") || tail.endsWith("/reject")) {
        state.decisionStarted = true;
        if (state.holdDecision) await state.holdDecision;
        return route.fulfill({ json: { status: "approved", version: 2 } });
      }
      if (tail === "/proposals" && req.method() === "POST") {
        state.saves.push(req.postDataJSON()); state.saveStarted = true;
        if (state.holdSave) await state.holdSave;
        return route.fulfill({ json: { id: "saved" } });
      }
      if (!tail && state.holdDetail) await state.holdDetail;
      if (!tail) return state.failDetail ? route.fulfill({ status: 503, json: { detail: "기획 조회를 다시 시도해 주세요" } }) : route.fulfill({ json: all[id] });
      if (tail.includes("/reviews")) return route.fulfill({ json: null });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto(`/?project=${A}`);
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await expect(page.getByRole("button", { name: "현업 확인본 v1", exact: true }).or(page.getByRole("button", { name: "작성 중인 초안", exact: true })).first()).toBeVisible();
  return state;
}

test("상태 조회가 느려도 새로고침 없이 완료된 초안을 표시한다", async ({ page }) => {
  const state = await setup(page);
  let sentRunning = false;
  let pending = 0;
  let maxPending = 0;
  await page.route(`**/api/projects/${A}`, async route => {
    const job = state.jobs.at(-1);
    if (!job) return route.fulfill({ json: state.all[A] });
    const jobDetails = { ...job, questions: [], partial: {} };
    if (!sentRunning) {
      sentRunning = true;
      return route.fulfill({
        json: { ...state.all[A], job: { ...jobDetails, status: "running", stage: "prd" } },
      });
    }
    const bundle = {
      ...state.all[A],
      job: { ...jobDetails, status: "waiting_review", stage: "done" },
      proposal: { id: "generated", review_items: [], review_changes: [], review_token: "fixture", base_version: 1, candidate: snapshot("생성이 끝난 초안"), issues: [], diff: [], summary: "초안" },
    };
    pending++;
    maxPending = Math.max(maxPending, pending);
    await new Promise(resolve => setTimeout(resolve, 1800));
    pending--;
    await route.fulfill({ json: bundle });
  });

  await page.locator(".draft-action").click();
  await expect(page.getByRole("button", { name: "AI 실행 취소" })).toBeVisible();
  await expect(page.locator(".review-chat-card")).toHaveAttribute("data-proposal-id", "generated");
  await expect(page.getByRole("button", { name: "AI 실행 취소" })).toHaveCount(0);
  expect(maxPending).toBe(1);
});

test("확인본에서 직접 편집하여 보관 중인 초안을 덮어쓸 수 없다", async ({ page }) => {
  const state = await setup(page, { pending: true });
  await page.getByRole("button", { name: "현업 확인본 v1", exact: true }).click();
  await expect(page.getByRole("button", { name: "직접 편집", exact: true })).toBeDisabled();
  await expect(page.getByText("작성 중인 초안을 선택한 뒤 편집해 주세요.", { exact: true })).toBeVisible();
  expect(state.saves).toHaveLength(0);
});

test("확인본이 비어 있어도 보관 중인 초안의 검토 도구를 유지한다", async ({ page }) => {
  await setup(page, { pending: true, empty: true });
  await page.goto(`/?project=${A}&confirmed=1`);
  await expect(page.getByRole("button", { name: "내용 확인", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  await expect(page.locator(".business-review")).toContainText("작성 중인 개선안");
});

test("초안 상단은 탭과 상태·행동 두 줄이며 내용 확인은 승인 없이 검토를 연다", async ({ page }) => {
  const state = await setup(page, { pending: true, empty: true });
  state.all[A].proposal.candidate.source_context = { source_id: source.id, snapshot_id: "code", name: "캐터링", repository: "fixture", ref: "HEAD", commit_sha: "a".repeat(40), analysis_version: "fixture", files_analyzed: 1, analysis_paths: [], excluded: {}, evidence: [] };
  await page.reload();
  await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  const workspace = page.locator(".workspace");
  await expect(workspace.locator(".workspace-source, .journey-stage, .export-guide, .review-document-bar, .document-toolbar, .tab-ready")).toHaveCount(0);
  await expect(workspace.getByRole("button", { name: "아직 확인본이 없어요", exact: true })).toHaveCount(0);
  await expect(workspace.getByRole("button", { name: "다운로드", exact: true })).toHaveCount(0);
  await expect(workspace.getByRole("button", { name: "작성 중인 초안", exact: true })).toHaveText("초안 · 미확정");
  await expect(workspace.getByRole("tab", { name: "기획 내용", exact: true })).toHaveCSS("font-size", "12px");
  const tabs = (await workspace.locator(".workspace-tabs").boundingBox())!;
  const status = (await workspace.locator(".version-bar").boundingBox())!;
  const body = (await workspace.locator(".document-scroll").boundingBox())!;
  expect(status.y).toBeCloseTo(tabs.y + tabs.height, 0);
  expect(body.y).toBeCloseTo(status.y + status.height, 0);
  expect(tabs.height + status.height).toBeLessThanOrEqual(96);
  await workspace.getByRole("button", { name: "초안 내용 확인", exact: true }).click();
  await expect(page.locator(".business-review")).toBeVisible();
  expect(state.decisionStarted).toBe(false);
  expect(state.all[A].project.current_version).toBe(0);
});

test("초안에서는 다운로드를 숨기고 확인본 선택 시 두 파일을 해당 버전으로 내려받는다", async ({ page }) => {
  await setup(page, { pending: true });
  const workspace = page.locator(".workspace");
  await expect(workspace.getByRole("button", { name: "다운로드", exact: true })).toHaveCount(0);
  const exports: string[] = [];
  await page.route(`**/api/projects/${A}/revisions/1/export?format=*`, route => {
    exports.push(route.request().url());
    const pdf = new URL(route.request().url()).searchParams.get("format") === "pdf";
    const filename = pdf ? "기획서.pdf" : "개발명세.md";
    return route.fulfill({
      contentType: pdf ? "application/pdf" : "text/markdown",
      headers: { "Content-Disposition": "attachment; filename*=UTF-8''" + encodeURIComponent(filename) },
      body: pdf ? "%PDF-1.4" : "# 개발명세서",
    });
  });
  await workspace.getByRole("button", { name: "현업 확인본 v1", exact: true }).click();
  for (const filename of ["기획서.pdf", "개발명세.md"]) {
    await workspace.getByRole("button", { name: "다운로드", exact: true }).click();
    const downloaded = page.waitForEvent("download");
    await workspace.getByRole("button", { name: filename, exact: true }).click();
    expect((await downloaded).suggestedFilename()).toBe(filename);
    await expect(workspace.getByRole("button", { name: "다운로드", exact: true })).toHaveAttribute("aria-expanded", "false");
  }
  expect(exports.map(url => new URL(url).pathname + new URL(url).search)).toEqual([
    `/api/projects/${A}/revisions/1/export?format=pdf`,
    `/api/projects/${A}/revisions/1/export?format=spec`,
  ]);
  await workspace.getByRole("button", { name: "작성 중인 초안", exact: true }).click();
  await expect(workspace.getByRole("button", { name: "다운로드", exact: true })).toHaveCount(0);
});

test("프로젝트 생성 응답이 유실되어도 같은 입력의 재시도는 같은 ID를 사용한다", async ({ page }) => {
  const state = await setup(page);
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".business-card").click();
  await page.getByLabel("업무 설명", { exact: true }).fill("발주 승인을 개선해 주세요.");
  state.abortCreate = true;
  await page.getByRole("button", { name: "업무 대화 시작", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "업무 대화 시작", exact: true }).click();
  await expect.poll(() => state.creates.length).toBe(2);
  expect(state.creates[1]).toEqual(state.creates[0]);
});

test("생성 POST 성공은 목록 조회 실패와 구분하고 입력을 다시 제출하게 하지 않는다", async ({ page }) => {
  const state = await setup(page);
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".business-card").click();
  await page.getByLabel("업무 설명", { exact: true }).fill("발주 승인 개선 요청입니다.");
  state.failList = true;
  await page.getByRole("button", { name: "업무 대화 시작", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`project=${state.creates[0]?.id || "[a-f0-9-]+"}`));
  await expect(page.getByLabel("업무 설명", { exact: true })).toHaveCount(0);
  expect(state.creates).toHaveLength(1);
});

test("대화 POST 성공 후 조회가 실패해도 이미 보낸 입력을 비운다", async ({ page }) => {
  const state = await setup(page);
  await page.getByLabel("업무 대화 입력").fill("승인자는 팀장입니다.");
  state.failDetail = true;
  await page.getByRole("button", { name: "업무 대화 보내기", exact: true }).click();
  await expect(page.getByLabel("업무 대화 입력")).toHaveValue("");
  expect(state.jobs).toHaveLength(1);
});

test("이전 프로젝트의 편집 저장 응답은 현재 프로젝트의 복원된 편집을 닫지 않는다", async ({ page }) => {
  const state = await setup(page);
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await page.getByLabel("제품 목표 편집").fill("A에서 편집한 내용");
  let release!: () => void;
  state.holdSave = new Promise<void>(resolve => { release = resolve; });
  await page.getByRole("button", { name: "수정 내용 확인", exact: true }).click();
  await expect.poll(() => state.saveStarted).toBe(true);
  await page.evaluate(({ owner, B, saved }) => sessionStorage.setItem(`hplan-tab-draft.v1:${owner}:edit:${B}`, JSON.stringify(saved)), { owner, B, saved: { baseVersion: 1, proposalId: null, candidate: false, snapshot: snapshot("B에서 이어 쓰는 내용") } });
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "다른 업무" }).click();
  await expect(page.getByLabel("제품 목표 편집")).toHaveValue("B에서 이어 쓰는 내용");
  release();
  await expect(page.getByRole("button", { name: "수정 내용 확인", exact: true })).toBeEnabled();
  await expect(page.getByLabel("제품 목표 편집")).toHaveValue("B에서 이어 쓰는 내용");
});

test("초안 이후 재진입하면 이전 질문의 보관된 답변을 다시 표시하지 않는다", async ({ page }) => {
  const state = await setup(page, { pending: true, questions: true });
  state.all[A].ai_revision.has_draft = true;
  await page.evaluate(({ owner, A }) => sessionStorage.setItem(`hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + A)}:dialogue:discussion:decision`, JSON.stringify({ choice: "custom", custom: "담당자에게 확인 중", sent: false })), { owner, A });
  await page.reload();
  await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await expect(page.getByLabel("질문 직접 답변")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "AI 수정 요청", exact: true })).toBeDisabled();
  expect(state.jobs).toHaveLength(0);
});

test("브라우저 뒤로 가기는 검토 패널 대신 질문 대기 대화를 다시 연다", async ({ page }) => {
  const state = await setup(page);
  state.all[A].job = { id: "waiting", kind: "generate", status: "awaiting_answers", stage: "prd", partial: {}, questions: [question], base_version: 1 };
  await page.reload();
  await expect(page.locator(".question-card")).toBeVisible();
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "다른 업무" }).click();
  await page.getByRole("button", { name: "내용 확인", exact: true }).click();
  await page.goBack(); await page.goBack();
  await expect(page.locator(".question-card")).toBeVisible();
});


test("질문 답변 POST 성공 후 조회가 실패해도 질문을 다시 제출하지 않는다", async ({ page }) => {
  const state = await setup(page);
  state.all[A].job = { id: "waiting", kind: "generate", status: "awaiting_answers", stage: "prd", partial: {}, questions: [question], base_version: 1 };
  await page.reload();
  await page.locator(".question-card").getByRole("button", { name: "팀장", exact: true }).click();
  state.failDetail = true;
  await page.getByRole("button", { name: "기획 시작", exact: true }).click();
  await expect(page.locator(".question-card")).toHaveCount(0);
  await expect(page.locator(".generation-progress")).toBeVisible();
  expect(state.answers).toHaveLength(1);
});

test("초안 생성 응답이 유실되면 재시도에 같은 작업 ID와 요청을 사용한다", async ({ page }) => {
  const state = await setup(page);
  state.abortJob = true;
  await page.locator(".draft-action").click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.reload();
  await page.locator(".draft-action").click();
  await expect.poll(() => state.jobs.length).toBe(2);
  expect(state.jobs[1]).toEqual(state.jobs[0]);
});


for (const newer of [false, true]) {
  test(newer ? "전송 중 재진입해서 새로 쓴 입력은 이전 전송 성공이 지우지 않는다" : "전송 중 홈으로 이동해도 성공한 입력은 재진입 때 남지 않는다", async ({ page }) => {
    const state = await setup(page);
    let release!: () => void;
    state.holdJob = new Promise<void>(resolve => { release = resolve; });
    await page.getByLabel("업무 대화 입력").fill("서버에 보낼 승인 담당자 설명입니다.");
    const response = page.waitForResponse(res => res.request().method() === "POST" && res.url().endsWith("/jobs"));
    await page.getByRole("button", { name: "업무 대화 보내기", exact: true }).click();
    await expect.poll(() => state.jobs.length).toBe(1);
    await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
    await expect(page.locator(".business-home")).toBeVisible();
    const reopen = () => page.locator(".project-card").filter({ hasText: "발주 업무" }).click();
    if (newer) {
      await reopen();
      await page.getByLabel("업무 대화 입력").fill("이후에 새로 적고 있는 예외 처리 설명입니다.");
    }
    const storedInput = () => page.evaluate(({ owner, A }) => sessionStorage.getItem(`hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + A)}:chat:input`), { owner, A });
    await expect.poll(storedInput).toBe(JSON.stringify(newer ? "이후에 새로 적고 있는 예외 처리 설명입니다." : "서버에 보낼 승인 담당자 설명입니다."));
    release();
    await response;
    if (!newer) {
      await expect.poll(storedInput).not.toBe(JSON.stringify("서버에 보낼 승인 담당자 설명입니다."));
      await reopen();
    }
    if (newer) await expect(page.getByRole("button", { name: "업무 대화 보내기", exact: true })).toBeEnabled();
    await expect(page.getByLabel("업무 대화 입력")).toHaveValue(newer ? "이후에 새로 적고 있는 예외 처리 설명입니다." : "");
    expect(state.jobs).toHaveLength(1);
  });
}


test("이전 프로젝트 승인 응답은 현재 프로젝트에 복원한 편집을 닫지 않는다", async ({ page }) => {
  const state = await setup(page, { pending: true });
  state.all[A].proposal.issues = [];
  await page.reload();
  let release!: () => void;
  state.holdDecision = new Promise<void>(resolve => { release = resolve; });
  await page.getByRole("button", { name: "현업 확인본으로 확정", exact: true }).click();
  await expect.poll(() => state.decisionStarted).toBe(true);
  await page.evaluate(({ owner, B, saved }) => sessionStorage.setItem(`hplan-tab-draft.v1:${owner}:edit:${B}`, JSON.stringify(saved)), { owner, B, saved: { baseVersion: 1, proposalId: null, candidate: false, snapshot: snapshot("B에서 이어 쓰는 승인 기준") } });
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "다른 업무" }).click();
  await expect(page.getByLabel("제품 목표 편집")).toHaveValue("B에서 이어 쓰는 승인 기준");
  release();
  await expect(page.getByRole("button", { name: "수정 내용 확인", exact: true })).toBeEnabled();
  await expect(page.getByLabel("제품 목표 편집")).toHaveValue("B에서 이어 쓰는 승인 기준");
});

async function failedGeneration(page: Page) {
  const state = await setup(page);
  state.all[A].job = { id: "failed-original", kind: "generate", status: "failed", stage: "prd", partial: { target_id: "goal" }, questions: [], base_version: 1, base_proposal_id: null, request: "승인 담당자와 반려 절차를 정리해 주세요.", error: "일시적인 생성 오류" };
  await page.reload();
  await expect(page.getByRole("button", { name: "다시 시도", exact: true })).toBeVisible();
  return state;
}

test("실패 작업 재시도 응답이 유실되어도 같은 ID와 payload를 다시 보낸다", async ({ page }) => {
  const state = await failedGeneration(page);
  state.abortJob = true;
  await page.getByRole("button", { name: "다시 시도", exact: true }).click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "다시 시도", exact: true }).click();
  await expect.poll(() => state.jobs.length).toBe(2);
  expect(state.jobs[1]).toEqual(state.jobs[0]);
  expect(state.jobs[1]).toMatchObject({ kind: "generate", target_id: "goal", request: state.all[A].job.request });
});

test("실패 작업 재시도가 수락되면 후속 조회 실패에도 다시 제출하지 않는다", async ({ page }) => {
  const state = await failedGeneration(page);
  state.failDetail = true;
  await page.getByRole("button", { name: "다시 시도", exact: true }).click();
  await expect(page.getByRole("button", { name: "다시 시도", exact: true })).toHaveCount(0);
  await expect(page.locator(".generation-progress")).toBeVisible();
  expect(state.jobs).toHaveLength(1);
});

test("새로 입력한 내용을 보내기 전에는 실패한 생성 작업을 재시도할 수 없다", async ({ page }) => {
  const state = await failedGeneration(page);
  await page.getByLabel("업무 대화 입력").fill("예외 처리에 추가로 반영할 내용입니다.");
  await expect(page.getByRole("button", { name: "다시 시도", exact: true })).toBeDisabled();
  await expect(page.getByText("입력한 내용을 먼저 보내면 초안에 반영할 수 있어요.", { exact: true })).toBeVisible();
  expect(state.jobs).toHaveLength(0);
});

test("재시도 진입점은 Chat 상태에 없는 저장된 질문 초안도 확인한다", async ({ page }) => {
  const state = await failedGeneration(page);
  state.all[A].job.partial.discussion = { questions: [question] };
  await page.reload();
  await page.evaluate(({ owner, A }) => sessionStorage.setItem(`hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + A)}:dialogue:failed-original:decision`, JSON.stringify({ choice: "custom", custom: "승인자를 아직 확인 중입니다.", sent: false })), { owner, A });
  await page.getByRole("button", { name: "다시 시도", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("입력한 내용을 먼저 보내 주세요.");
  expect(state.jobs).toHaveLength(0);
});

const SAVE_FAILED = "임시 저장 실패, 현재 화면에만 남습니다";
// Only tab-draft writes fail; the auth session keeps using sessionStorage.
const failDraftWrites = (page: Page) => page.evaluate(() => {
  const original = Storage.prototype.setItem;
  Storage.prototype.setItem = function (key: string, value: string) {
    if (key.startsWith("hplan-tab-draft.v1:")) throw new DOMException("quota", "QuotaExceededError");
    return original.call(this, key, value);
  };
});

test("임시 저장이 실패하면 첫 설명에 경고하고 응답 유실 후 재제출은 같은 ID를 사용한다", async ({ page }) => {
  const state = await setup(page);
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".business-card").click();
  await expect(page.getByText("입력한 내용은 이 탭에서 임시 저장됩니다.")).toBeVisible();
  await failDraftWrites(page);
  await page.getByLabel("업무 설명", { exact: true }).fill("발주 승인을 개선해 주세요.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await expect(page.getByText("입력한 내용은 이 탭에서 임시 저장됩니다.")).toHaveCount(0);
  state.abortCreate = true;
  await page.getByRole("button", { name: "업무 대화 시작", exact: true }).click();
  await expect.poll(() => state.creates.length).toBe(1);
  await page.getByRole("button", { name: "업무 대화 시작", exact: true }).click();
  await expect.poll(() => state.creates.length).toBe(2);
  expect(state.creates[1].id).toBe(state.creates[0].id);
  expect(state.creates[1]).toEqual(state.creates[0]);
});

test("임시 저장이 실패하면 대화·질문 입력에 경고한다", async ({ page }) => {
  const state = await setup(page, { questions: true });
  await failDraftWrites(page);
  await page.getByLabel("업무 대화 입력").fill("보내지 않은 설명입니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await expect(page.locator(".header-status")).toContainText(SAVE_FAILED);
  await page.getByLabel("업무 대화 입력").fill("");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(0);
  await page.getByRole("button", { name: "직접 입력", exact: true }).click();
  await page.getByLabel("질문 직접 답변").fill("담당자에게 확인 중");
  await expect(page.locator(".dialogue-question")).toContainText(SAVE_FAILED);
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(1);
  await expect(page.locator(".header-status")).toContainText(SAVE_FAILED);
  await page.getByRole("button", { name: "직접 입력", exact: true }).click();
  await page.getByLabel("질문 직접 답변").fill("");
  await page.locator(".dialogue-question").getByRole("button", { name: "아직 미정이에요" }).click();
  await page.locator(".dialogue-question").getByRole("button", { name: "답변 보내기" }).click();
  await expect.poll(() => state.jobs.length).toBe(1);
});

test("임시 저장이 실패한 직접 편집에도 경고하고 초안 생성 재시도는 같은 ID를 사용한다", async ({ page }) => {
  const state = await setup(page);
  await failDraftWrites(page);
  state.abortJob = true;
  await page.locator(".draft-action").click();
  await expect(page.getByRole("alert")).toBeVisible();
  await page.locator(".draft-action").click();
  await expect.poll(() => state.jobs.length).toBe(2);
  expect(state.jobs[1]).toEqual(state.jobs[0]);
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await page.getByLabel("제품 목표 편집").fill("저장 실패 중 작성한 목표");
  await expect(page.locator(".header-status")).toContainText(SAVE_FAILED);
});

const reenterProject = async (page: Page) => {
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "발주 업무" }).click();
};

test("저장 실패한 대화 입력은 프로젝트 재진입 때 메모리에서 복원되며 경고도 유지한다", async ({ page }) => {
  await setup(page);
  await failDraftWrites(page);
  await page.getByLabel("업무 대화 입력").fill("저장 실패 중인 설명입니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await reenterProject(page);
  await expect(page.getByLabel("업무 대화 입력")).toHaveValue("저장 실패 중인 설명입니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(1);
  await expect(page.locator(".header-status")).toContainText(SAVE_FAILED);
});

test("저장 실패한 직접 편집은 재진입 때 복원되며 경고를 유지하고 다른 프로젝트에는 새지 않는다", async ({ page }) => {
  await setup(page);
  await failDraftWrites(page);
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await page.getByLabel("제품 목표 편집").fill("저장 실패 중 작성한 목표");
  await reenterProject(page);
  await expect(page.getByLabel("제품 목표 편집")).toHaveValue("저장 실패 중 작성한 목표");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await page.getByRole("button", { name: "프로젝트 목록", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "다른 업무" }).click();
  // The target project must be loaded before "no editor, no warning" means anything.
  await expect(page.getByRole("button", { name: "직접 편집", exact: true })).toBeVisible();
  await expect(page.getByLabel("업무 대화 입력")).toBeVisible();
  await expect(page.getByLabel("제품 목표 편집")).toHaveCount(0);
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(0);
});

test("기준 버전이 바뀐 메모리 직접 편집은 자동 적용하지 않고 실패 경고도 띄우지 않는다", async ({ page }) => {
  const state = await setup(page);
  await failDraftWrites(page);
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await page.getByLabel("제품 목표 편집").fill("옛 기준에서 작성한 목표");
  state.all[A].project.current_version = 2;
  state.all[A].revision.version = 2;
  await reenterProject(page);
  await expect(page.getByText("다른 기준 버전에서 작성한 임시 편집이 있습니다.")).toBeVisible();
  await expect(page.getByLabel("제품 목표 편집")).toHaveCount(0);
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(0);
});

test("650px 이하에서도 직접 편집의 저장 실패 경고가 보인다", async ({ page }) => {
  await setup(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await failDraftWrites(page);
  await page.getByRole("button", { name: "산출물", exact: true }).click();
  await page.getByRole("button", { name: "직접 편집", exact: true }).click();
  await page.getByLabel("제품 목표 편집").fill("모바일에서 작성한 목표");
  await expect(page.locator(".header-status")).toBeHidden();
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
});

test("로그아웃 뒤 다른 계정으로 들어가도 저장 실패한 이전 계정의 입력은 보이지 않는다", async ({ page }) => {
  await setup(page);
  // A draft that was stored successfully must be removed by logout (clearTabDrafts).
  await page.evaluate(({ owner, B }) => sessionStorage.setItem(`hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + B)}:chat:input`, JSON.stringify("저장 성공한 이전 입력")), { owner, B });
  await failDraftWrites(page);
  await page.getByLabel("업무 대화 입력").fill("이전 계정의 보내지 않은 설명입니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await page.getByLabel("계정 메뉴", { exact: true }).filter({ visible: true }).click();
  await page.getByRole("button", { name: "로그아웃", exact: true }).click();
  await expect(page.getByRole("form", { name: "로그인", exact: true })).toBeVisible();
  const other = { account: { id: "other-owner", loginId: "other", name: "다른 담당자", role: "USER1", active: true }, policy: { USER1: Object.fromEntries(["plans.read", "plans.create", "plans.edit", "plans.confirm", "plans.export"].map(p => [p, true])) } };
  await page.route("**/api/auth/login", route => route.fulfill({ json: { access_token: "other", refresh_token: "refresh", expires_in: 3600, identity: other } }));
  await page.route("**/api/auth/me", route => route.fulfill({ json: other }));
  await page.getByLabel("아이디", { exact: true }).fill("other");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  await page.locator(".project-card").filter({ hasText: "발주 업무" }).click();
  await expect(page.getByLabel("업무 대화 입력")).toBeVisible();
  await expect(page.getByLabel("업무 대화 입력")).toHaveValue("");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage).filter(key => key.startsWith("hplan-tab-draft.v1:")))).toEqual([]);
});

test("대화 입력과 단계형 질문 답변이 모두 저장 실패해도 경고 alert는 하나다", async ({ page }) => {
  const state = await setup(page);
  state.all[A].job = { id: "waiting", kind: "generate", status: "awaiting_answers", stage: "prd", partial: {}, questions: [question], base_version: 1 };
  await page.reload();
  await expect(page.locator(".question-card")).toBeVisible();
  await failDraftWrites(page);
  await page.getByLabel("업무 대화 입력").fill("보내지 않은 설명입니다.");
  await page.locator(".question-card").getByRole("button", { name: "팀장", exact: true }).click();
  await expect(page.locator(".question-card")).toContainText(SAVE_FAILED);
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(1);
  await page.getByLabel("업무 대화 입력").fill("");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(1);
});

test("정상 저장된 초안을 복원할 때는 저장 점검이 실패해도 경고하지 않고 이후 쓰기 실패 때 경고한다", async ({ page }) => {
  await setup(page);
  await page.evaluate(({ owner, A }) => sessionStorage.setItem(`hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + A)}:chat:input`, JSON.stringify("저장된 설명입니다.")), { owner, A });
  await failDraftWrites(page);
  await reenterProject(page);
  await expect(page.getByLabel("업무 대화 입력")).toHaveValue("저장된 설명입니다.");
  await expect(page.getByText(SAVE_FAILED)).toHaveCount(0);
  await page.getByLabel("업무 대화 입력").fill("저장된 설명입니다. 추가합니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toHaveCount(1);
});

test("저장 실패한 질문 답변은 같은 작업으로 돌아오면 복원되고, 새 작업으로 대체되면 정리된다", async ({ page }) => {
  const state = await setup(page, { questions: true });
  const original = state.all[A].job;
  await failDraftWrites(page);
  await page.getByRole("button", { name: "직접 입력", exact: true }).click();
  await page.getByLabel("질문 직접 답변").fill("담당자에게 확인 중");
  await reenterProject(page);
  await expect(page.getByLabel("질문 직접 답변")).toHaveValue("담당자에게 확인 중");
  await page.getByLabel("업무 대화 입력").fill("다른 이야기를 먼저 보냅니다.");
  let release!: () => void;
  state.holdJob = new Promise<void>(resolve => { release = resolve; });
  await page.getByRole("button", { name: "업무 대화 보내기", exact: true }).click();
  await expect.poll(() => state.jobs.length).toBe(1);
  state.all[A].job = { id: "next", kind: "discuss", status: "completed", stage: "done", partial: { discussion: { reply: "정리했어요", questions: [] } }, questions: [], base_version: 1 };
  release();
  await expect(page.locator(".dialogue-question")).toHaveCount(0);
  // Back on the replaced job (old question key) nothing from the failed answer may return.
  state.all[A].job = original;
  await reenterProject(page);
  await expect(page.locator(".dialogue-question")).toBeVisible();
  await expect(page.getByLabel("질문 직접 답변")).toHaveCount(0);
});

test("대화 전송이 수락되면 후속 조회가 멈춰 있어도 대체된 질문 초안을 바로 정리한다", async ({ page }) => {
  const state = await setup(page, { questions: true });
  const answerKey = `hplan-tab-draft.v1:${encodeURIComponent(owner + ":" + A)}:dialogue:discussion:decision`;
  await page.getByRole("button", { name: "직접 입력", exact: true }).click();
  await page.getByLabel("질문 직접 답변").fill("담당자에게 확인 중");
  await expect.poll(() => page.evaluate(key => sessionStorage.getItem(key), answerKey)).not.toBeNull();
  await page.getByLabel("업무 대화 입력").fill("다른 이야기를 먼저 보냅니다.");
  let release!: () => void;
  state.holdDetail = new Promise<void>(resolve => { release = resolve; });
  await page.getByRole("button", { name: "업무 대화 보내기", exact: true }).click();
  await expect.poll(() => state.jobs.length).toBe(1);
  // The POST was accepted; the detail refresh is still pending.
  await expect.poll(() => page.evaluate(key => sessionStorage.getItem(key), answerKey)).toBeNull();
  release();
});

test("로그아웃 API가 실패해 재로드되지 않아도 같은 페이지에서 저장 실패한 입력의 메모리 보관분은 지워진다", async ({ page }) => {
  await setup(page);
  await page.route("**/api/auth/logout", route => route.fulfill({ status: 500, json: { detail: "로그아웃 실패" } }));
  await failDraftWrites(page);
  await page.getByLabel("업무 대화 입력").fill("메모리에만 남은 입력입니다.");
  await expect(page.getByRole("alert").filter({ hasText: SAVE_FAILED })).toBeVisible();
  await page.getByLabel("계정 메뉴", { exact: true }).filter({ visible: true }).click();
  await page.getByRole("button", { name: "로그아웃", exact: true }).click();
  // No reload happens, so only clearTabDrafts can empty the module memory.
  await expect(page.getByRole("form", { name: "로그인", exact: true })).toBeVisible();
  await page.getByLabel("아이디", { exact: true }).fill("worker");
  await page.getByLabel("비밀번호", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  // The URL still names the project, so login returns straight to it.
  await expect(page.getByLabel("업무 대화 입력")).toBeVisible();
  await expect(page.getByLabel("업무 대화 입력")).toHaveValue("");
});

for (const width of [1440, 390]) {
  for (const kind of ["discuss", "generate"]) {
    test(`질문 제목·설명 분리와 두 줄 입력창 ${kind} ${width}px`, async ({ page }) => {
      const state = await setup(page);
      state.all[A] = data(A, true);
      const title = "사용품목·미사용품목 분류 기준";
      const description = "분류 기준이 정해지지 않아 선택값의 실제 조회 결과를 확정할 수 없습니다.";
      const current = { ...question, title, description };
      state.all[A].job = {
        id: "question-layout", kind, status: kind === "discuss" ? "completed" : "awaiting_answers",
        stage: "questions", questions: kind === "generate" ? [current] : [],
        partial: kind === "discuss" ? { discussion: { reply: "정리했어요", questions: [current] } } : {},
        base_version: 0,
      };
      const content = `정리했어요\n\n${title}\n${description}\n${current.options.join(" / ")}`;
      await page.route(`**/api/projects/${A}`, route => route.fulfill({ json: {
        ...state.all[A], messages: [{ id: 1, role: "assistant", content }],
      } }));
      await page.route("**/health", route => route.fulfill({ json: { auth_mode: "supabase", ai_mode: "live", status: "ok", provider: "openai", model: "fixture-model" } }));
      await page.setViewportSize({ width, height: 1000 });
      await page.reload();
      const card = page.locator(".question-card");
      await expect(card.locator("h3")).toHaveText(title);
      await expect(card.locator(".question-description")).toHaveText(description);
      expect(await card.locator("h3").evaluate(el => Number(getComputedStyle(el).fontWeight))).toBeGreaterThan(400);
      await expect(card.locator(".question-description")).toHaveCSS("font-weight", "400");
      if (kind === "discuss") await expect(page.locator(".message.assistant")).not.toContainText(description);
      await expect(page.locator(".conversation-brief")).toHaveCount(0);
      await expect(page.locator(".composer-hint")).toHaveCount(0);
      const label = page.locator(".model-label");
      await expect(label).toHaveText("업무 기획 AI - AI가 작성한 내용은 검토 후 확정해 주세요");
      const textarea = page.getByLabel("업무 대화 입력");
      const size = await textarea.evaluate(el => {
        const style = getComputedStyle(el);
        return { height: el.getBoundingClientRect().height, lineHeight: parseFloat(style.lineHeight), minimum: parseFloat(style.minHeight) };
      });
      expect(Math.abs(size.height - size.lineHeight * 2)).toBeLessThan(2);
      expect(Math.abs(size.minimum - size.lineHeight * 2)).toBeLessThan(2);
      const labelBox = (await label.boundingBox())!;
      const buttonBox = (await page.locator(".composer-bottom > button").boundingBox())!;
      expect(labelBox.x + labelBox.width).toBeLessThanOrEqual(buttonBox.x);
      expect(buttonBox.x + buttonBox.width).toBeLessThanOrEqual(width);
      if (width === 1440) await expect(page.locator(".brief-summary")).toBeVisible();
      await page.screenshot({ path: test.info().outputPath("chat-layout.png") });
      if (kind === "discuss") {
        await card.getByRole("button", { name: "팀장", exact: true }).click();
        await card.getByRole("button", { name: "답변 보내기", exact: true }).click();
        await expect.poll(() => state.jobs.length).toBe(1);
        expect(state.jobs[0].request).toBe(`${title}\n답변: 팀장`);
      } else {
        await card.getByRole("button", { name: "팀장", exact: true }).click();
        await card.getByRole("button", { name: "기획 시작", exact: true }).click();
        await expect.poll(() => state.answers.length).toBe(1);
        expect(state.answers[0].answers).toEqual({ decision: "팀장" });
      }
    });
  }
}

test("설명이 없는 기존 질문은 원문을 보통 굵기로 보존하고 데모 안내를 입력창에 표시한다", async ({ page }) => {
  await setup(page, { questions: true });
  await expect(page.locator(".dialogue-question h3")).toHaveText(question.title);
  await expect(page.locator(".dialogue-question h3")).toHaveCSS("font-weight", "400");
  await expect(page.locator(".question-description")).toHaveCount(0);
  await expect(page.locator(".model-label")).toHaveText("로컬 데모 - 데모 모드 · 예시 결과로 동작합니다");
});
