import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

// One preparation for each distinct immutable MES bundle distributed with Studio.
for (const bundle of ["aa0b25c6-74a1-40d5-9508-a43e15a7522f", "1fde9c04-e378-449e-ae88-4fb58a2229f6"]) {
  test(`게시한 MES 번들의 생산계획 비고 다섯 곳을 변경하고 원본으로 복원한다 ${bundle}`, async ({ page }) => {
    const dir = await mkdtemp(join(tmpdir(), "studio-plan-labels-"));
    try {
      const archive = process.env.E2E_NATIVE_ARCHIVE || resolve("../infra/native-ui-bundles.tgz");
      execFileSync("tar", ["-xzf", archive, "-C", dir, bundle]);
      const root = join(dir, bundle);
      const catalog = JSON.parse(await readFile(join(root, "catalog.json"), "utf8")) as { screens: {
        id: string; path: string; kind: string; title: string; elements: {id: string; label: string; operations: string[]}[];
      }[] };
      await page.route("http://mes.test/**", async route => {
        const file = new URL(route.request().url()).pathname.slice(1);
        if (file === "plan-labels.js") return route.fulfill({path: resolve("../ui-runtime/mes-plan-labels.js")});
        if (file === "index.html") {
          const html = await readFile(join(root, file), "utf8");
          return route.fulfill({contentType: "text/html", body: html.replace("</head>", '<script defer src="/plan-labels.js"></script></head>')});
        }
        return route.fulfill({path: join(root, file), headers: {"Access-Control-Allow-Origin": "*"}});
      });
      const runtimeErrors: string[] = [];
      await page.exposeFunction("recordPlanError", (message: string) => runtimeErrors.push(message));
      await page.evaluate(() => window.addEventListener("message", event => {
        if (event.data?.type === "studio-error") (window as Window & {recordPlanError(message: string): void}).recordPlanError(event.data.message);
      }));
      await page.setContent('<iframe sandbox="allow-scripts" src="http://mes.test/index.html"></iframe>');
      const frame = page.frameLocator("iframe");
      await expect(frame.locator("#root")).toBeAttached();
      const child = await (await page.locator("iframe").elementHandle())!.contentFrame();
      await child!.waitForFunction(() => "__studioCatalog" in window);
      for (const [suffix, extra, count] of [
        ["Board", "production-plan.board.remark-header", 1], ["Entry", "production-plan.entry.remark-header", 2],
        ["View", "production-plan.view.remark-caption", 1], ["Update", "", 1],
      ] as const) {
        const source = catalog.screens.find(s => s.kind === "page" && s.path.endsWith(`/ProductionPlan${suffix}Page.tsx`))!;
        const ids = source.elements.filter(e => e.label === "비고" && e.operations.includes("label")).map(e => e.id);
        if (extra) ids.push(extra);
        const send = (changed: boolean) => page.evaluate(({id, changes}) => {
          document.querySelector("iframe")!.contentWindow!.postMessage({type: "studio-screen", version: 2,
            screen: {id, source_screen_id: id, native_changes: changes}, screens: []}, "*");
        }, {id: source.id, changes: changed ? ids.map(element_id => ({element_id, operation: "label", label: "생산특이사항"})) : []});
        await send(false);
        await expect(frame.getByRole("heading", {name: source.title, exact: true}).first()).toBeVisible();
        const labels = (name: string) => frame.locator("td,th").filter({hasText: new RegExp(`^\\s*${name}\\s*$`)});
        await expect(labels("비고")).toHaveCount(count);
        if (suffix === "View") await expect(frame.locator("input[readonly]").last()).toHaveValue("합성 비고");
        await send(true);
        await expect(labels("생산특이사항")).toHaveCount(count);
        await expect(labels("비고")).toHaveCount(0);
        if (suffix === "View") await expect(frame.locator("input[readonly]").last()).toHaveValue("합성 비고");
        await send(false);
        await expect(labels("비고")).toHaveCount(count);
        await expect(labels("생산특이사항")).toHaveCount(0);
      }
      expect(runtimeErrors).toEqual([]);
    } finally {
      await rm(dir, { recursive: true, force: true });
    }
  });
}
