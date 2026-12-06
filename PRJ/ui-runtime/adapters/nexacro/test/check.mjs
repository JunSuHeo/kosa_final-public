// End-to-end check of a built Nexacro preview frame, the way Studio embeds it.
// Usage: PLAYWRIGHT=<path to playwright/index.mjs> node check.mjs <out-dir> <shots-dir> [reference-out-dir]
// Serves <out-dir> on its own origin with the runtime CSP, embeds it in a sandboxed iframe from another
// origin, posts every fixture screen in both variants and fails on a missing reply or any console error.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = await import(process.env.PLAYWRIGHT ?? "playwright");
const [outDir, shotsDir, referenceDir] = process.argv.slice(2);
if (!outDir || !shotsDir) throw new Error("usage: node check.mjs <out-dir> <shots-dir> [reference-out-dir]");
const here = path.dirname(fileURLToPath(import.meta.url));
const groups = JSON.parse(fs.readFileSync(path.join(here, "screens.json"), "utf8"));
fs.mkdirSync(shotsDir, { recursive: true });

const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'";
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".ico": "image/x-icon", ".bmp": "image/bmp", ".webp": "image/webp" };

function serveDir(root) {
  return http.createServer((req, res) => {
    const rel = decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/+/, "") || "index.html";
    const file = path.resolve(root, rel);
    if (!file.startsWith(path.resolve(root) + path.sep) || !fs.existsSync(file)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] ?? "application/octet-stream", "Content-Security-Policy": CSP, "Access-Control-Allow-Origin": "*" });
    fs.createReadStream(file).pipe(res);
  });
}

const HOST = (frameUrl) => `<!doctype html><meta charset="utf-8"><style>html,body{margin:0}iframe{border:0;width:100vw;height:100vh;display:block}</style>
<iframe id="f" sandbox="allow-scripts" src="${frameUrl}"></iframe>
<script>window.msgs=[];addEventListener("message",e=>{if(e.source===document.getElementById("f").contentWindow)window.msgs.push(e.data)})</script>`;

function listen(server) {
  return new Promise((ok) => server.listen(0, "127.0.0.1", () => ok(server.address().port)));
}

const framePort = await listen(serveDir(outDir));
const refPort = referenceDir ? await listen(serveDir(referenceDir)) : null;
const frameOrigin = `http://localhost:${framePort}`;
const host = http.createServer((req, res) => {
  res.writeHead(200, { "Content-Type": "text/html" });
  res.end(HOST(new URL(req.url, "http://x").searchParams.get("frame")));
});
const hostPort = await listen(host);

const browser = await chromium.launch();
const results = [];
const problems = [];

async function openHost(frameUrl) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error" || m.type() === "warning") errors.push(m.type() + ": " + m.text()); });
  page.on("pageerror", (e) => errors.push("pageerror: " + e.message));
  page.on("request", (r) => { const u = r.url(); if (!u.startsWith(`http://127.0.0.1:${hostPort}`) && !u.startsWith(frameOrigin) && !u.startsWith("http://localhost:" + refPort)) errors.push("unexpected request: " + u); });
  await page.goto(`http://127.0.0.1:${hostPort}/?frame=${encodeURIComponent(frameUrl)}`);
  await page.waitForFunction(() => window.msgs.some((m) => m.type === "studio-ready"), null, { timeout: 5000 });
  return { page, errors };
}

const waitFor = (page, pred) => page.waitForFunction(pred, null, { timeout: 5000 });

for (const { group, screens } of groups) {
  const index = screens.map((s) => ({ id: s.id, title: s.title }));
  for (const variant of ["full", "content"]) {
    for (const screen of screens) {
      const { page, errors } = await openHost(`${frameOrigin}/index.html`);
      await page.evaluate((msg) => document.getElementById("f").contentWindow.postMessage(msg, "*"), { type: "studio-screen", version: 1, variant, screen, screens: index });
      await waitFor(page, `window.msgs.some(m => m.type === "studio-rendered" && m.screenId === ${JSON.stringify(screen.id)})`);
      const shot = path.join(shotsDir, `${variant}_${group}_${screen.id}.png`);
      await page.waitForTimeout(150);
      await page.screenshot({ path: shot });
      const msgs = await page.evaluate(() => window.msgs.map((m) => m.type));
      results.push({ variant, group, screen: screen.id, shot, msgs, errors });
      if (errors.length || msgs.includes("studio-error")) problems.push({ variant, screen: screen.id, errors, msgs });
      await page.close();
    }
  }
}

// Navigation: a left-frame menu row and a button with target_screen_id post studio-navigate.
{
  const { screens } = groups.find((g) => g.screens.length > 1);
  const { page, errors } = await openHost(`${frameOrigin}/index.html`);
  await page.evaluate((msg) => document.getElementById("f").contentWindow.postMessage(msg, "*"), { type: "studio-screen", version: 1, variant: "full", screen: screens[0], screens: screens.map((s) => ({ id: s.id, title: s.title })) });
  await waitFor(page, `window.msgs.some(m => m.type === "studio-rendered")`);
  const frame = page.frameLocator("#f");
  await frame.locator(".Grid .body .row[data-nav]").nth(1).click();
  const target = screens[0].blocks.find((b) => b.type === "button" && b.target_screen_id);
  if (target) await frame.locator(".Button", { hasText: target.label }).first().click();
  const want = [screens[1].id].concat(target ? [target.target_screen_id] : []);
  await waitFor(page, `window.msgs.filter(m => m.type === "studio-navigate").length >= ${want.length}`).catch(() => {});
  const navs = await page.evaluate(() => window.msgs.filter((m) => m.type === "studio-navigate").map((m) => m.screenId));
  results.push({ check: "navigate", navs, want, errors });
  if (JSON.stringify(navs) !== JSON.stringify(want) || errors.length) problems.push({ check: "navigate", navs, want, errors });
  await page.close();
}

// Bad input gets studio-error, not a crash.
{
  const { page, errors } = await openHost(`${frameOrigin}/index.html`);
  await page.evaluate(() => document.getElementById("f").contentWindow.postMessage({ type: "studio-screen", version: 1, variant: "full", screen: { id: "x" } }, "*"));
  await waitFor(page, `window.msgs.some(m => m.type === "studio-error")`);
  results.push({ check: "bad-screen", errors });
  if (errors.length) problems.push({ check: "bad-screen", errors });
  await page.close();
}

// Screenshot mode: ?variant=&screen= on the frame itself.
{
  const screen = groups.at(-1).screens[0];
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  const errors = [];
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  await page.goto(`${frameOrigin}/index.html?variant=content&screen=${encodeURIComponent(JSON.stringify(screen))}`);
  const shot = path.join(shotsDir, `query_content_${screen.id}.png`);
  await page.screenshot({ path: shot, fullPage: true });
  const grids = await page.locator(".Grid").count();
  results.push({ check: "query-mode", shot, grids, errors });
  if (!grids || errors.length) problems.push({ check: "query-mode", grids, errors });
  await page.close();
}

if (refPort) {
  const { page, errors } = await openHost(`http://localhost:${refPort}/index.html?reference=1`);
  const shot = path.join(shotsDir, "reference_transvhc_full.png");
  await page.waitForTimeout(200);
  await page.screenshot({ path: shot });
  results.push({ check: "reference", shot, errors });
  if (errors.length) problems.push({ check: "reference", errors });
  await page.close();
}

await browser.close();
for (const s of [host]) s.close();
console.log(JSON.stringify({ results, problems }, null, 1));
process.exit(problems.length ? 1 : 0);
