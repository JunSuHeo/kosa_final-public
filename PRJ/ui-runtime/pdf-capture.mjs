import { createServer } from "node:http";
import { createRequire } from "node:module";
import { readFile, readdir, rename, writeFile } from "node:fs/promises";
import { join, resolve, sep } from "node:path";
import { setTimeout as wait } from "node:timers/promises";

const require = createRequire("/opt/ui-check/package.json");
const { chromium } = require("playwright");
const queue = "/var/lib/studio/pdf";
const formats = { html: "text/html", js: "text/javascript", css: "text/css", json: "application/json",
  png: "image/png", svg: "image/svg+xml", woff2: "font/woff2", ttf: "font/ttf" };

async function serve(root, native = false) {
  const server = createServer(async (request, response) => {
    try {
      const pathname = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
      const file = resolve(root, "." + pathname);
      if (!file.startsWith(root + sep)) throw new Error("Invalid path");
      const bytes = await readFile(file);
      response.setHeader("Content-Type", formats[file.split(".").at(-1)] ?? "application/octet-stream");
      response.setHeader("X-Content-Type-Options", "nosniff");
      if (native) {
        response.setHeader("Access-Control-Allow-Origin", "*");
        response.setHeader("Content-Security-Policy",
          "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'; form-action 'none'");
      }
      response.end(bytes);
    } catch {
      response.writeHead(404).end();
    }
  });
  await new Promise(resolve => server.listen(0, "127.0.0.1", resolve));
  return `http://127.0.0.1:${server.address().port}`;
}

const studio = await serve("/opt/pdf-preview");
const native = await serve("/var/lib/studio/native-ui", true);
const legacy = await serve("/var/lib/studio/ui-runtime", true);
const browser = await chromium.launch({ headless: true });

async function preview(page, data, file) {
  await page.goto(studio + "/pdf-preview.html");
  await page.waitForFunction(() => typeof window.renderPlanPdfPreview === "function");
  await page.evaluate(value => window.renderPlanPdfPreview(value), data);
  const target = page.locator(data.kind === "flow" ? ".flow-diagram" : ".wire-page").first();
  await target.waitFor();
  if (data.kind === "flow") {
    await page.waitForFunction(count => document.querySelectorAll(".react-flow__node").length === count, data.flow.nodes.length);
    await page.evaluate(() => document.querySelector('[aria-label="흐름도 전체 보기"]').click());
  }
  await settle(page);
  if (data.kind === "flow") {
    const clip = await target.evaluate(element => {
      const viewport = element.getBoundingClientRect();
      const parts = [...element.querySelectorAll(".react-flow__node, .react-flow__edge, .flow-edge-label:not(.flow-measure-label)")]
        .map(part => part.getBoundingClientRect()).filter(rect => rect.width || rect.height);
      const x = Math.max(0, Math.floor(viewport.left), Math.floor(Math.min(...parts.map(rect => rect.left)) - 30));
      const y = Math.max(0, Math.floor(viewport.top), Math.floor(Math.min(...parts.map(rect => rect.top)) - 30));
      const right = Math.min(innerWidth, Math.ceil(viewport.right), Math.ceil(Math.max(...parts.map(rect => rect.right)) + 30));
      const bottom = Math.min(innerHeight, Math.ceil(viewport.bottom), Math.ceil(Math.max(...parts.map(rect => rect.bottom)) + 30));
      return { x, y, width: right - x, height: bottom - y };
    });
    await page.screenshot({ path: file, clip, animations: "disabled" });
  } else {
    await target.screenshot({ path: file, animations: "disabled" });
  }
}

async function settle(frame) {
  await frame.evaluate(async () => {
    await document.fonts.ready;
    await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
}

async function original(page, bundle, protocol, screen, screens, file) {
  if (!/^[a-f0-9-]{36}$/.test(bundle)) throw new Error("Invalid bundle");
  await page.goto(studio + "/pdf-preview.html");
  await page.evaluate(({ url, protocol, screen, screens }) => {
    const frame = document.createElement("iframe");
    frame.sandbox = "allow-scripts";
    frame.style.cssText = "border:0;width:1280px;height:800px;display:block";
    window.addEventListener("message", event => {
      if (event.source !== frame.contentWindow) return;
      if (event.data?.type === "studio-ready") {
        const placed = event.data.inlinePreviewInputs?.[screen.source_screen_id];
        if (Array.isArray(placed)) {
          for (const label of [...fields.children]) {
            if (placed.includes(label.dataset.previewInput)) label.remove();
          }
          if (!fields.childElementCount) fields.remove();
        }
        frame.dataset.sent = "true";
        frame.contentWindow.postMessage({ type: "studio-screen", version: protocol, variant: "full", screen, screens }, "*");
      }
      if (event.data?.type === "studio-rendered") frame.dataset.rendered = event.data.screenId;
      if (event.data?.type === "studio-error") frame.dataset.error = "true";
    });
    frame.src = url;
    document.body.style.margin = "0";
    const preview = document.createElement("div");
    preview.id = "source-pdf-preview";
    preview.style.width = "1280px";
    preview.append(frame);
    const fields = document.createElement("section");
    const inputs = screen.preview_inputs ?? [];
    if (inputs.length) {
      fields.style.cssText = "box-sizing:border-box;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px;padding:18px 24px;border-top:1px solid #e2e8f0;background:#fff;color:#1e293b;font:15px sans-serif";
      for (const name of inputs) {
        const label = document.createElement("label");
        label.dataset.previewInput = name;
        label.style.cssText = "display:grid;gap:6px;overflow-wrap:anywhere";
        label.append(document.createTextNode(name));
        const input = document.createElement("input");
        input.style.cssText = "min-width:0;height:36px;border:1px solid #cbd5e1;border-radius:6px";
        label.append(input);
        fields.append(label);
      }
      preview.append(fields);
    }
    document.body.append(preview);
  }, { url: `${protocol === 1 ? legacy : native}/${bundle}/index.html`, protocol, screen, screens });
  const element = page.locator("iframe");
  const frame = await (await element.elementHandle()).contentFrame();
  if (protocol === 1) {
    await frame.locator("body").waitFor();
    await page.waitForFunction(() => document.querySelector("iframe").dataset.sent === "true");
  } else await frame.waitForFunction(source =>
    window.__studioScreen === source && document.querySelector("#root")?.childElementCount > 0,
    screen.source_screen_id,
    { timeout: 2500 }).catch(async () => {
      await page.waitForFunction(id => document.querySelector("iframe")?.dataset.rendered === id ||
        document.querySelector("iframe")?.dataset.error === "true", screen.id);
    });
  await settle(frame);
  if (await element.getAttribute("data-error")) throw new Error("Original screen failed");
  const target = screen.preview_inputs?.length ? page.locator("#source-pdf-preview") : element;
  await target.screenshot({ path: file, animations: "disabled" });
}

async function capture(dir, plan) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 820 }, locale: "ko-KR",
    serviceWorkers: "block", acceptDownloads: false });
  let activeBundle = null;
  try {
    await context.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin === studio || ((url.origin === native || url.origin === legacy) && activeBundle &&
          url.pathname.startsWith(`/${activeBundle}/`))) return route.continue();
      return route.abort();
    });
    const page = await context.newPage();
    if (plan.pairs.some(pair => [pair.before, pair.after].some(item => item?.screen.native_changes?.some(
      change => change.operation === "label" && change.element_id.startsWith("production-plan."))))) {
      await page.addInitScript({ path: "/opt/ui-check/mes-plan-labels.js" });
    }
    page.setDefaultTimeout(7000);
    if (plan.flow.nodes.length) await preview(page, { kind: "flow", flow: plan.flow }, join(dir, "flow.png"));
    for (const [index, pair] of plan.pairs.entries()) {
      for (const side of ["before", "after"]) {
        const item = pair[side];
        if (!item) continue;
        const dest = join(dir, `screen-${index}-${side}.png`);
        if (item.bundle) {
          activeBundle = item.bundle;
          await original(page, item.bundle, item.protocol, item.screen, plan.catalog, dest);
        } else {
          activeBundle = null;
          await preview(page, { kind: "screen", screen: item.screen, designProfile: item.designProfile }, dest);
        }
      }
    }
  } finally {
    await context.close();
  }
}

for (;;) {
  for (const id of await readdir(queue)) {
    if (!/^[a-f0-9]{32}$/.test(id)) continue;
    const dir = join(queue, id);
    try {
      await rename(join(dir, "request.json"), join(dir, "processing.json"));
    } catch (error) {
      if (error.code === "ENOENT") continue;
      throw error;
    }
    let ok = false;
    try {
      await capture(dir, JSON.parse(await readFile(join(dir, "processing.json"), "utf8")));
      ok = true;
    } catch (error) {
      console.error("PDF preview failed:", error.name);
    }
    await writeFile(join(dir, "result.tmp"), JSON.stringify({ ok })).then(() =>
      rename(join(dir, "result.tmp"), join(dir, "result.json"))).catch(error => {
        if (error.code !== "ENOENT") throw error;
      });
  }
  await wait(150);
}
