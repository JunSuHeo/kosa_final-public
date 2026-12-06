import { login } from "./business-helpers";
import { expect, test, headers } from "./server-fixture";
test.beforeEach(async ({ page }) => {
  await login(page);
});
import {
  businessSource,
  begin,
  confirm,
  draft,
  readBundle,
} from "./business-helpers";

test("MES 재분석 직후 이전 UI 완료 응답을 받으면 새 준비 기준으로 게시 미리보기를 복구한다", async ({page}) => {
  const base=await businessSource(page.request);
  const source=(await (await page.request.get('/api/sources',{headers})).json()).find((s:{id:string})=>s.id===base.id);
  const response=await page.request.post(`/api/sources/${base.id}/snapshots/${source.current_snapshot_id}/publication-preview`,{headers,data:{}});
  expect(response.ok()).toBeTruthy();
  const preview=await response.json();
  let reads=0,previews=0;
  await page.route('**/api/sources',route=>{
    reads++;
    return route.fulfill({json:[{...source,name:'StandardMES',can_manage:true,
      ui_preparation:{id:reads<3?'old-ui':'new-ui',status:reads===2?'queued':'ready',stage:reads===2?'queued':'ready',total_screens:205,verified_screens:reads===2?0:205,retryable:false,error:null}}]});
  });
  await page.route('**/publication-preview',route=>{
    previews++;
    return previews===1?route.fulfill({status:409,json:{detail:'MES 원본 UI가 준비되지 않았습니다.'}}):route.fulfill({json:preview});
  });
  await page.goto(`/?view=settings&source=${base.id}`);
  await expect(page.getByRole('heading',{name:'화면 디자인',exact:true})).toBeVisible({timeout:15000});
  await expect(page.getByRole('button',{name:'이 코드 범위와 디자인으로 준비',exact:true})).toBeEnabled();
  expect(reads).toBeGreaterThanOrEqual(3);
  expect(previews).toBe(2);
  await expect(page.getByText('MES 원본 UI가 준비되지 않았습니다.',{exact:true})).toHaveCount(0);
});

test("업무 연결 설정에서 소스 디자인·사용 범위를 확인해 게시한다", async ({
  page,
}) => {
  const repository = process.env.E2E_FIXTURE_REPO;
  test.skip(!repository, "Run scripts/e2e.sh to mount the isolated fixture.");
  // Keep the mock v1 fixture here; live connections always enforce native onboarding.
  await page.route("**/api/sources", async route => {
    if(route.request().method()!=="POST")return route.continue();
    const response=await route.fetch({postData:{...route.request().postDataJSON(),prepare_ui:false}});
    return route.fulfill({response});
  });
  // A stale tab: the first preview was computed under an older model and consent scope.
  let first = true;
  await page.route("**/publication-preview", async (route) => {
    const response = await route.fetch();
    if (!first) return route.fulfill({ response });
    first = false;
    const { consent_scope: _ignored, ...stale } = await response.json();
    await route.fulfill({ response, json: { ...stale, model: { provider: "old-provider", model: "old-model" } } });
  });
  await page.goto("/");
  await expect(
    page
      .locator(".business-header-actions")
      .getByRole("button", { name: "업무 연결 설정", exact: true }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "관리자 메뉴 열기", exact: true })
    .click();
  await page
    .getByRole("navigation", { name: "관리자 메뉴", exact: true })
    .getByRole("button", { name: "업무 연결 설정", exact: true })
    .click();
  await page
    .getByRole("button", { name: "기준 프로젝트 등록", exact: true })
    .click();
  await expect(page.getByText("큰 저장소는 컨트롤러와 웹 설정 폴더를 입력해 주세요.")).toBeVisible();
  await page.getByLabel("이름", { exact: true }).fill("발주관리 업무");
  await page.getByLabel("저장소", { exact: true }).fill(repository!);
  await page
    .getByLabel("설명", { exact: true })
    .fill("발주 요청·승인·처리 내역을 관리합니다.");
  await page.getByRole("button", { name: "등록하고 분석" }).click();
  await expect(page.getByRole("region", { name: "유저 배정", exact: true })).toContainText(
    "업무를 게시한 뒤 유저를 배정할 수 있습니다",
  );
  await expect(
    page.getByRole("heading", { name: "화면 디자인", exact: true }),
  ).toBeVisible({ timeout: 20000 });
  await expect(page.getByLabel("주요 버튼", { exact: true })).toHaveValue(
    "#0c7a6b",
  );
  await expect(page.getByText(/old-provider \/ old-model에 관련 코드 발췌가 전송되며/)).toBeVisible();
  await expect(page.getByText(/API 명세(·구현 계획·역할 검토)?를 만들 때/)).toHaveCount(0);
  await page.getByLabel("주요 버튼", { exact: true }).fill("#126c60");
  await page
    .getByRole("button", { name: "이 코드 범위와 디자인으로 준비" })
    .click();
  // The final confirmation shows the preview that will be submitted, not the stale one.
  await expect(page.getByText("old-provider / old-model")).toHaveCount(0);
  await expect(page.getByText("API 명세·구현 계획·역할 검토를 만들 때 같은 코드 기준에서 관련 발췌를 추가로 사용할 수 있습니다. 코드 발췌와, 이를 바탕으로 AI가 작성한 구현 계획·검토 결과는 이후 단계(기획 보강·검토·수정)에 함께 사용될 수 있습니다.")).toBeVisible();
  await page.getByRole("button", { name: "확인하고 업무 게시" }).click();
  await expect(page.getByRole("status")).toContainText("업무를 게시했어요");
  const assignments = page.getByRole("region", { name: "유저 배정", exact: true });
  await assignments.getByLabel("user1 업무 배정", { exact: true }).check();
  await assignments.getByRole("button", { name: "배정 저장", exact: true }).click();
  await expect(assignments.getByRole("status")).toHaveText("업무 배정을 저장했습니다.");
  await page.screenshot({
    path: "test-results/hplan-settings.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "업무 선택으로 돌아가기" }).click();
  const source = await businessSource(page.request);
  await expect(
    page.locator(`.business-card[data-source-id="${source.id}"]`),
  ).toBeEnabled();
  await page.screenshot({
    path: "test-results/hplan-home.png",
    fullPage: true,
  });
});

test("게시된 코드·디자인 기준은 재접속과 확인본 내보내기에서 유지된다", async ({
  page,
}) => {
  await businessSource(page.request);
  const id = await begin(page);
  await draft(page);
  const before = await readBundle(page, id);
  await page.getByRole("tab", { name: "화면 시안", exact: true }).click();
  await page.locator(".wire-thumbnail").first().click();
  const color = before.proposal.candidate.design_profile.primary;
  await expect(page.locator(".wire-page .wire-button-surface")).toHaveCSS(
    "background-color",
    color === "#126c60" ? "rgb(18, 108, 96)" : "rgb(12, 122, 107)",
  );
  await page.screenshot({
    path: "test-results/hplan-workspace.png",
    fullPage: true,
  });
  await confirm(page);
  await page.reload();
  const after = await readBundle(page, id);
  expect(after.project.code_snapshot_id).toBe(before.project.code_snapshot_id);
  expect(after.revision.snapshot.design_profile).toEqual(
    before.proposal.candidate.design_profile,
  );
  await page.getByRole("button", { name: "내보내기" }).click();
  const download = page.waitForEvent("download");
  await page
    .getByRole("button", { name: "문서 파일 (.md)", exact: true })
    .click();
  expect((await download).suggestedFilename()).toBe("studio-v1.md");
});

test("GitHub 승인 후 업무 연결 등록에서 비공개 저장소를 선택한다", async ({ page }) => {
  const state = "a".repeat(43);
  let connected = false;
  await page.route("**/api/sources/github", (route) => route.fulfill({
    json: { enabled: true, connected, login: connected ? "octo" : null, install_url: null },
  }));
  await page.route("**/api/sources/github/start", (route) => route.fulfill({
    json: { url: `https://github.com/login/oauth/authorize?state=${state}` },
  }));
  await page.route("https://github.com/login/oauth/authorize?*", (route) => route.fulfill({
    status: 302, headers: { location: new URL(`/github/callback?state=${state}&code=example`, page.url()).href },
  }));
  await page.route("**/api/sources/github/complete", (route) => {
    expect(route.request().postDataJSON()).toEqual({ state, code: "example" });
    connected = true;
    return route.fulfill({ json: { enabled: true, connected, login: "octo", install_url: null } });
  });
  await page.route("**/api/sources/github/repositories", (route) => route.fulfill({
    json: [{ name: "octo/private", branch: "trunk", private: true }],
  }));
  await page.route("**/api/sources/*/analyze", (route) => route.fulfill({
    json: { status: "queued" },
  }));
  await page.goto("/?view=settings");
  await page.getByRole("button", { name: "기준 프로젝트 등록" }).click();
  await page.getByLabel("연결 유형").selectOption("github");
  await page.getByLabel("이름", { exact: true }).fill("케이터링");
  await page.getByRole("button", { name: "GitHub 연결", exact: true }).click();
  await expect(page).toHaveURL(/\?view=settings$/);
  await expect(page.getByText("GitHub 연결됨 · octo")).toBeVisible();
  await expect(page.getByLabel("이름", { exact: true })).toHaveValue("케이터링");
  await page.getByLabel("연결한 GitHub 저장소").selectOption("octo/private");
  await expect(page.getByLabel("저장소", { exact: true })).toHaveValue("https://github.com/octo/private");
  await expect(page.getByLabel("브랜치", { exact: true })).toHaveValue("trunk");
  const registered = page.waitForRequest((request) =>
    request.method() === "POST" && new URL(request.url()).pathname === "/api/sources"
  );
  await page.getByRole("button", { name: "등록하고 분석" }).click();
  expect((await registered).postDataJSON()).toMatchObject({
    kind: "github", repository: "https://github.com/octo/private", ref: "trunk",
  });
  await expect(page.getByRole("button", { name: "기준 프로젝트 등록" })).toBeVisible();
  await page.getByRole("button", { name: "업무 선택으로 돌아가기" }).click();
  await page.getByRole("button", { name: "관리자 메뉴 열기" }).click();
  await page.getByRole("navigation", { name: "관리자 메뉴" })
    .getByRole("button", { name: "업무 연결 설정" }).click();
  await expect(page.getByRole("button", { name: "기준 프로젝트 등록" })).toBeVisible();
});
