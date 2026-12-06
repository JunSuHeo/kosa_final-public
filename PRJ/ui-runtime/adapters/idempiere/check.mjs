// Loads a built output in a sandboxed cross-origin iframe under the production CSP,
// posts every fixture screen in both variants, and saves screenshots.
// usage: node check.mjs <out-dir> <shots-dir> [screens.json]
// PLAYWRIGHT_MODULE: path to playwright's index.mjs (default: PRJ/frontend/node_modules).
import fs from "node:fs"
import http from "node:http"
import path from "node:path"
import { fileURLToPath, pathToFileURL } from "node:url"

const HERE = path.dirname(fileURLToPath(import.meta.url))
const [outDir, shotsDir, screensArg] = process.argv.slice(2)
if (!outDir || !shotsDir) { console.error("usage: node check.mjs <out-dir> <shots-dir> [screens.json]"); process.exit(2) }
const pwPath = process.env.PLAYWRIGHT_MODULE || path.resolve(HERE, "../../../frontend/node_modules/playwright/index.mjs")
const { chromium } = await import(pathToFileURL(pwPath).href)
const screens = JSON.parse(fs.readFileSync(screensArg || path.join(HERE, "fixtures/screens.json"), "utf8"))
const CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; connect-src 'none'"
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".png": "image/png", ".gif": "image/gif", ".jpg": "image/jpeg", ".svg": "image/svg+xml" }

const frameServer = http.createServer((req, res) => {
  const rel = decodeURIComponent(new URL(req.url, "http://x").pathname).replace(/^\/+/, "") || "index.html"
  const file = path.resolve(outDir, rel)
  if (!file.startsWith(path.resolve(outDir) + path.sep) || !fs.existsSync(file)) { res.writeHead(404); return res.end() }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream", "Content-Security-Policy": CSP, "Access-Control-Allow-Origin": "*" })
  fs.createReadStream(file).pipe(res)
})
const hostServer = http.createServer((req, res) => {
  res.writeHead(200, { "Content-Type": "text/html" })
  res.end('<!doctype html><body style="margin:0"><iframe id="f" sandbox="allow-scripts" style="border:0;width:100vw;height:100vh" src="' +
    "http://127.0.0.1:" + frameServer.address().port + '/index.html"></iframe><script>window.__msgs=[];addEventListener("message",e=>{if(e.source===document.getElementById("f").contentWindow)window.__msgs.push(e.data)})</script></body>')
})
await new Promise((r) => frameServer.listen(0, "127.0.0.1", r))
await new Promise((r) => hostServer.listen(0, "localhost", r))

fs.mkdirSync(shotsDir, { recursive: true })
const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const errors = []
page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()) })
page.on("pageerror", (e) => errors.push(e.message))
page.on("requestfailed", (r) => errors.push("requestfailed " + r.url()))
await page.goto("http://localhost:" + hostServer.address().port + "/")
await page.waitForFunction(() => window.__msgs.some((m) => m && m.type === "studio-ready"))

const list = screens.map((s) => ({ id: s.id, title: s.title }))
const results = []
for (const variant of ["full", "content"]) for (const screen of screens) {
  const before = await page.evaluate(() => window.__msgs.length)
  await page.evaluate(([variant, screen, list]) => document.getElementById("f").contentWindow.postMessage(
    { type: "studio-screen", version: 1, variant, screen, screens: list }, "*"), [variant, screen, list])
  await page.waitForFunction((n) => window.__msgs.slice(n).some((m) => m.type === "studio-rendered" || m.type === "studio-error"), before)
  const msgs = await page.evaluate((n) => window.__msgs.slice(n), before)
  await page.waitForTimeout(150)
  const shot = path.resolve(shotsDir, variant + "_" + screen.id + ".png")
  await page.screenshot({ path: shot })
  results.push({ variant, screen: screen.id, messages: msgs.map((m) => m.type + (m.screenId ? ":" + m.screenId : "") + (m.message ? ":" + m.message : "")), shot })
}

// Navigation: clicking a block with target_screen_id posts studio-navigate.
const withTarget = screens.find((s) => s.blocks.some((b) => b.target_screen_id))
if (withTarget) {
  await page.evaluate(([screen, list]) => document.getElementById("f").contentWindow.postMessage(
    { type: "studio-screen", version: 1, variant: "full", screen, screens: list }, "*"), [withTarget, list])
  await page.waitForTimeout(200)
  const before = await page.evaluate(() => window.__msgs.length)
  await page.frameLocator("#f").locator("[data-target]").first().click()
  await page.waitForTimeout(200)
  results.push({ navigate: await page.evaluate((n) => window.__msgs.slice(n), before) })
}

// Query-parameter entry for screenshots, loaded directly under the same CSP.
const direct = await browser.newPage({ viewport: { width: 1440, height: 900 } })
direct.on("console", (m) => { if (m.type() === "error") errors.push("direct: " + m.text()) })
direct.on("pageerror", (e) => errors.push("direct: " + e.message))
await direct.goto("http://127.0.0.1:" + frameServer.address().port + "/index.html?variant=content&screen=" + encodeURIComponent(JSON.stringify(screens[screens.length - 1])))
await direct.waitForSelector(".adwindow-layout, .login-box")
const queryShot = path.resolve(shotsDir, "query_content_" + screens[screens.length - 1].id + ".png")
await direct.screenshot({ path: queryShot })
results.push({ query: queryShot })

await browser.close()
frameServer.close(); hostServer.close()
console.log(JSON.stringify({ results, consoleErrors: errors }, null, 1))
process.exit(errors.length || results.some((r) => r.messages && !r.messages.some((m) => m.startsWith("studio-rendered"))) ? 1 : 0)
