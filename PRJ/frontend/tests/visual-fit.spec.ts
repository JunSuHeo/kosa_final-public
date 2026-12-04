import type { Page } from "@playwright/test";
import { expect, test } from "./server-fixture";
import { begin, draft, login, readBundle } from "./business-helpers";

test("겹친 좌표와 긴 글자의 업무 흐름을 자동 정리하고 조회 데이터는 보존한다", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await login(page);
  const id = await begin(page);
  await draft(page);
  const bundle = await readBundle(page, id);
  const storedFlow = structuredClone(bundle.proposal.candidate.flow);
  const flow = bundle.proposal.candidate.flow;
  const kinds = ["start", "action", "decision", "action", "action", "action", "end"];
  flow.nodes = flow.nodes.slice(0, 7).map((node, i) => ({
    ...node, type: kinds[i], x: 0, y: 0,
    title: `${i + 1} ${"긴한글업무명과LongUnbrokenBusinessTitle".repeat(i === 2 ? 5 : 2)}`,
    section: "발주 담당자가 내용을 확인하고 처리하는 업무 구간입니다. ".repeat(3),
  }));
  const links = [[0, 1], [1, 2], [2, 3], [2, 4], [3, 5], [4, 5], [5, 6], [5, 1], [2, 3], [3, 3]];
  flow.edges = links.map(([source, target], i) => ({
    id: `readable-edge-${i}`, source: flow.nodes[source].id, target: flow.nodes[target].id,
    label: `${i + 1} ${"조건을 확인하고 다음 업무를 진행합니다LongCondition".repeat(3)}`,
  }));
  const writes: string[] = [];
  page.on("request", request => {
    if (request.url().includes(`/api/projects/${id}`) && request.method() !== "GET") writes.push(request.method());
  });
  await page.route(`**/api/projects/${id}`, route => route.fulfill({ json: bundle }));
  await page.reload();
  await page.getByRole("tab", { name: "업무 흐름", exact: true }).click();
  await expect(page.locator(".react-flow__node")).toHaveCount(7);
  await expect.poll(() => page.locator(".react-flow__viewport").evaluate(element => new DOMMatrix(getComputedStyle(element).transform).a)).toBeGreaterThanOrEqual(0.75);
  await expect(page.locator(".canvas-node.start")).toBeInViewport();
  // Captured before the assertion so the original overlap remains available on a failing baseline run.
  const screenshot = (name: string) => process.env.FLOW_SCREENSHOT_DIR ? `${process.env.FLOW_SCREENSHOT_DIR}/${name}.png` : test.info().outputPath(`${name}.png`);
  await page.screenshot({ path: screenshot("flow-desktop"), fullPage: true });
  const overlaps = () => page.locator(".react-flow__node, .flow-edge-label:not(.flow-measure-label)").evaluateAll(elements => {
    const boxes = elements.map(element => element.getBoundingClientRect());
    return boxes.some((a, i) => boxes.slice(i + 1).some(b =>
      Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
      Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1));
  });
  await expect.poll(overlaps).toBe(false);
  await expect(page.locator(".canvas-node strong").first()).toHaveCSS("font-size", "14px");
  await expect.poll(() => page.locator(".canvas-node strong, .canvas-node small, .flow-edge-label").evaluateAll(elements =>
    elements.every(element => element.scrollWidth <= element.clientWidth + 1 && element.scrollHeight <= element.clientHeight + 1),
  )).toBe(true);
  const positions = () => page.locator(".react-flow__node").evaluateAll(nodes => nodes.map(node => (node as HTMLElement).style.transform));
  const before = await positions();
  await page.getByRole("button", { name: "흐름도 전체 보기", exact: true }).click();
  await page.getByRole("button", { name: "업무 대화", exact: true }).click();
  await page.locator(".canvas-node.decision").click();
  await expect(page.locator(".inspector")).toBeVisible();
  expect(await positions()).toEqual(before);
  await page.getByRole("button", { name: "흐름도 100% 보기", exact: true }).click();
  await expect.poll(() => page.locator(".react-flow__viewport").evaluate(element => new DOMMatrix(getComputedStyle(element).transform).a)).toBe(1);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "산출물", exact: true }).click();
  await page.getByRole("button", { name: "상세 닫기", exact: true }).click();
  await expect(page.locator(".react-flow__minimap")).toBeHidden();
  await expect(page.getByRole("button", { name: "흐름도 전체 보기", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "흐름도 전체 보기", exact: true }).click();
  await page.screenshot({ path: screenshot("flow-mobile"), fullPage: true });
  const toolbar = (await page.locator(".flow-view-controls").boundingBox())!;
  const canvas = (await page.locator(".react-flow").boundingBox())!;
  expect(toolbar.y + toolbar.height).toBeLessThanOrEqual(canvas.y + 1);
  await page.getByRole("button", { name: "흐름도 100% 보기", exact: true }).click();
  await page.screenshot({ path: screenshot("flow-mobile-readable"), fullPage: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  expect(await overlaps()).toBe(false);
  expect(writes).toEqual([]);
  expect((await readBundle(page, id)).proposal.candidate.flow).toEqual(storedFlow);
  bundle.proposal.candidate.flow = {
    nodes: [flow.nodes[0]],
    edges: [{ id: "broken-edge", source: flow.nodes[0].id, target: "missing-node", label: "연결 확인 필요" }],
  };
  await page.reload();
  await expect(page.locator(".react-flow__node")).toHaveCount(1);
  await expect(page.locator(".react-flow__edge")).toHaveCount(0);
  bundle.proposal.candidate.flow = { nodes: [], edges: [] };
  await page.reload();
  await expect(page.locator(".react-flow__node")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "이 탭에 표시할 산출물이 없어요.", exact: true })).toBeVisible();
  expect(errors).toEqual([]);
});
async function expectContained(page: Page) {
  await expect
    .poll(async () =>
      page.locator(".thumbnail-viewport").evaluateAll((frames) =>
        frames.every((frame) => {
          const screen = frame.querySelector<HTMLElement>(".wire-page")!;
          const fit = frame.querySelector<HTMLElement>(".thumbnail-fit")!;
          const outer = frame.getBoundingClientRect(),
            inner = screen.getBoundingClientRect();
          return (
            getComputedStyle(fit).visibility === "visible" &&
            inner.width > 0 &&
            inner.left >= outer.left + 11 &&
            inner.top >= outer.top + 11 &&
            inner.right <= outer.right - 11 &&
            inner.bottom <= outer.bottom - 11 &&
            inner.width <= screen.offsetWidth + 1
          );
        }),
      ),
    )
    .toBe(true);
}
test("흐름도의 모든 유형과 조작 UI는 밝고 목록 시안은 크기 변경 후에도 전체가 보인다", async ({
  page,
}) => {
  await login(page);
  const id = await begin(page);
  await draft(page);
  const bundle = await readBundle(page, id);
  const snapshot = structuredClone(bundle.proposal.candidate);
  const base = snapshot.screens[0];
  const block = base.blocks[0];
  snapshot.screens = [
    {
      ...base,
      id: "fit-short",
      title: "짧은 화면",
      blocks: [
        { ...block, type: "heading", label: "짧은 화면", content: "전체 표시" },
      ],
    },
    {
      ...base,
      id: "fit-long",
      title: "긴 화면",
      blocks: Array.from({ length: 12 }, (_, i) => ({
        ...block,
        id: `long-${i}`,
        type: "text",
        label: `업무 ${i + 1}`,
        content: "긴 업무 설명을 확인합니다. ".repeat(20),
      })),
    },
    {
      ...base,
      id: "fit-mobile",
      title: "모바일 화면",
      device: "mobile",
      blocks: [
        {
          ...block,
          type: "text",
          label: "모바일 안내",
          content: "작은 화면의 전체 높이도 맞춥니다.",
        },
      ],
    },
  ];
  const kinds = ["start", "screen", "action", "decision", "end"];
  snapshot.flow.nodes = kinds.map((type, i) => ({
    ...snapshot.flow.nodes[0],
    id: `light-${type}`,
    type,
    title: `밝은 ${type}`,
    x: (i % 3) * 280,
    y: Math.floor(i / 3) * 180,
  }));
  snapshot.flow.edges = kinds
    .slice(1)
    .map((_, i) => ({
      id: `light-edge-${i}`,
      source: `light-${kinds[i]}`,
      target: `light-${kinds[i + 1]}`,
      label: "업무 확인",
    }));
  bundle.proposal.candidate = snapshot;
  await page.route(`**/api/projects/${id}`, (route) =>
    route.fulfill({ json: bundle }),
  );
  await page.reload();
  await page.getByRole("tab", { name: "업무 흐름", exact: true }).click();
  await expect(page.locator(".react-flow")).toHaveClass(/light/);
  await expect(page.locator(".graph-canvas")).toHaveCSS(
    "background-color",
    "rgb(243, 246, 251)",
  );
  for (const kind of kinds) {
    const color =
      kind === "decision"
        ? "rgb(255, 248, 231)"
        : ["screen", "start", "end"].includes(kind)
          ? "rgb(234, 242, 255)"
          : "rgb(255, 255, 255)";
    await expect(page.locator(`.canvas-node.${kind}`)).toHaveCSS(
      "background-color",
      color,
    );
  }
  await expect(page.locator(".react-flow__controls-button").first()).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  );
  await expect(page.locator(".react-flow__minimap")).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  );
  await expect(page.locator(".react-flow__edgelabel-renderer .flow-edge-label").first()).toHaveCSS(
    "background-color",
    "rgb(255, 255, 255)",
  );
  await page.locator(".canvas-node.action").click();
  await expect(page.locator(".canvas-node.action")).toHaveCSS(
    "border-top-color",
    "rgb(37, 99, 235)",
  );
  await page.screenshot({
    path: "test-results/hplan-light-flow.png",
    fullPage: true,
  });
  await page.getByRole("tab", { name: "화면 시안", exact: true }).click();
  await expect(page.locator(".wire-thumbnail")).toHaveCount(3);
  await expectContained(page);
  await expect(page.locator(".thumbnail-viewport").first()).toHaveCSS(
    "height",
    "275px",
  );
  const before = await page
    .locator('[data-screen-id="fit-short"] .wire-page')
    .boundingBox();
  const handle = await page
    .getByRole("separator", { name: "대화와 산출물 너비 조절" })
    .boundingBox();
  await page.mouse.move(handle!.x + 4, 300);
  await page.mouse.down();
  await page.mouse.move(950, 300, { steps: 10 });
  await page.mouse.up();
  await expectContained(page);
  await expect
    .poll(
      async () =>
        (await page
          .locator('[data-screen-id="fit-short"] .wire-page')
          .boundingBox())!.width,
    )
    .not.toBe(before!.width);
  await page.screenshot({
    path: "test-results/hplan-fit-thumbnails.png",
    fullPage: true,
  });
  await page.locator(".wire-thumbnail").first().click();
  await expect(page.locator(".wire-single .wire-page")).toBeVisible();
  await page.getByRole("button", { name: "미리보기", exact: true }).click();
  await expect(page.locator(".preview-notice")).toBeVisible();
  await page.getByRole("button", { name: "전체 화면", exact: true }).click();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "산출물", exact: true }).click();
  await expectContained(page);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  await page.setViewportSize({ width: 1600, height: 1000 });
  await expectContained(page);
});
