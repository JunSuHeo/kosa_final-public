// Extracts the iDempiere ZK theme CSS and images from a checked-out repo and
// assembles the static renderer. Repo files are read as data only.
import fs from "node:fs"
import path from "node:path"
import { fileURLToPath } from "node:url"

const HERE = path.dirname(fileURLToPath(import.meta.url))
const [repoArg, outArg] = process.argv.slice(2)
if (!repoArg || !outArg) {
  console.error("usage: build.mjs <checked-out-repo-dir> <out-dir>")
  process.exit(2)
}
const repo = fs.realpathSync(repoArg)
const out = path.resolve(outArg)

const ASSET_EXT = /\.(png|gif|jpe?g|svg|webp|woff2?|ttf|eot)$/i
// Images the renderer itself places in the DOM (toolbar, menu tree, header, login).
const RENDERER_IMAGES = [
  "Find24.png", "New24.png", "Save24.png", "Delete24.png", "Export24.png", "Print24.png",
  "Refresh24.png", "Undo24.png", "Copy24.png", "Help24.png", "Report24.png", "Process24.png",
  "header-logo.png", "login-logo.png", "mWindow.png", "Folder16.png", "Home16.png",
  "Calendar16.png", "downarrow.png", "EditRecord16.png",
]

function inside(root, p) {
  const rel = path.relative(root, p)
  return rel !== "" && !rel.startsWith("..") && !path.isAbsolute(rel)
}

// Safe read: regular file, real path inside root.
function readInside(root, p) {
  if (!fs.existsSync(p)) return null
  const real = fs.realpathSync(p)
  if (!inside(root, real) || !fs.statSync(real).isFile()) return null
  return real
}

function findTheme() {
  const candidates = []
  for (const bundle of fs.readdirSync(repo)) {
    if (!/^org\.idempiere\.zk\..+\.theme$/.test(bundle)) continue
    const themesDir = path.join(repo, bundle, "src", "web", "theme")
    if (!fs.existsSync(themesDir)) continue
    for (const name of fs.readdirSync(themesDir)) {
      const css = path.join(themesDir, name, "css", "theme.css.dsp")
      if (readInside(repo, css)) candidates.push({ bundle, name, root: fs.realpathSync(path.join(themesDir, name)) })
    }
  }
  const rank = (c) => (c.bundle.includes("breeze") ? 0 : 2) + (c.name === "default" ? 0 : 1)
  candidates.sort((a, b) => rank(a) - rank(b) || a.bundle.localeCompare(b.bundle))
  return candidates[0]
}

const theme = findTheme()
if (!theme) {
  console.error("error: no iDempiere ZK theme found (expected org.idempiere.zk.*.theme/src/web/theme/<name>/css/theme.css.dsp)")
  process.exit(1)
}

const log = { directives: 0, includes: [], missingIncludes: [], expressions: { resolved: 0, dropped: [] }, urls: { kept: 0, dropped: [] }, imports: 0 }
const cssDir = path.join(theme.root, "css")
const assets = new Map() // theme-relative path -> output-relative path

function addAsset(themeRel) {
  const src = readInside(theme.root, path.join(theme.root, themeRel))
  if (!src || !ASSET_EXT.test(src)) return null
  const rel = path.relative(theme.root, src).split(path.sep).join("/")
  if (!/^[A-Za-z0-9._\/-]+$/.test(rel)) return null
  assets.set(rel, rel)
  return rel
}

// Server-side includes are inlined, so every url() resolves against css/theme.css.dsp.
function expandIncludes(file, depth) {
  if (depth > 8) throw new Error("include depth exceeded at " + file)
  let text = fs.readFileSync(file, "utf8")
  text = text.replace(/<%--[\s\S]*?--%>/g, () => (log.directives++, ""))
  text = text.replace(/<%[@!=]?[\s\S]*?%>/g, () => (log.directives++, ""))
  return text.replace(/<c:include\s+page\s*=\s*"([^"]+)"\s*\/?>/g, (_, page) => {
    const target = readInside(cssDir, path.resolve(path.dirname(file), page))
    if (!target) { log.missingIncludes.push(page); return "" }
    log.includes.push(path.relative(cssDir, target))
    return "\n/* " + path.basename(target) + " */\n" + expandIncludes(target, depth + 1)
  })
}

let css = expandIncludes(path.join(cssDir, "theme.css.dsp"), 0)
css = css.replace(/<\/?c:[^>]*>/g, () => (log.directives++, ""))

// Resolve the expressions that are static; anything else is dropped with its declaration.
css = css.replace(/\$\{\s*c:encode(?:Theme)?URL\(\s*'~\.\/theme\/[^\/']+\/([^']+)'\s*\)\s*\}/g, (m, rel) => {
  const asset = addAsset(rel)
  if (!asset) return m
  log.expressions.resolved++
  return asset
})
css = css.replace(/\$\{\s*u:sysConfig\(\s*"[^"]*"\s*,\s*"([^"]*)"\s*\)\s*\}/g, (_, def) => (log.expressions.resolved++, def))
css = css.replace(/[^;{}]*\$\{[^}]*\}[^;{}]*;?/g, (decl) => {
  log.expressions.dropped.push(decl.trim().replace(/\s+/g, " ").slice(0, 120))
  return ""
})
css = css.replace(/@import[^;]*;/g, () => (log.imports++, ""))

// url(): keep data: and theme-local assets (copied), drop everything else with its declaration.
css = css.replace(/[^;{}]*url\(\s*(['"]?)([^'")]+)\1\s*\)[^;{}]*;?/g, (decl) => {
  let ok = true
  const next = decl.replace(/url\(\s*(['"]?)([^'")]+)\1\s*\)/g, (m, _q, raw) => {
    const u = raw.trim()
    if (/^data:image\//i.test(u)) return m
    if (/^[a-z][a-z0-9+.-]*:|^\/\//i.test(u) || u.startsWith("/")) { ok = false; return m }
    const themeRel = assets.has(u) ? u : path.relative(theme.root, path.resolve(cssDir, u)).split(path.sep).join("/")
    const asset = themeRel.startsWith("..") ? null : addAsset(themeRel)
    if (!asset) { ok = false; return m }
    log.urls.kept++
    return "url(" + asset + ")"
  })
  if (ok) return next
  log.urls.dropped.push(decl.trim().replace(/\s+/g, " ").slice(0, 120))
  return ""
})

const rendererImages = {}
for (const name of RENDERER_IMAGES) {
  const asset = addAsset("images/" + name)
  if (asset) rendererImages[name.replace(/\.\w+$/, "")] = asset
}

fs.rmSync(out, { recursive: true, force: true })
fs.mkdirSync(out, { recursive: true })
for (const rel of assets.keys()) {
  const dest = path.join(out, rel)
  fs.mkdirSync(path.dirname(dest), { recursive: true })
  fs.copyFileSync(path.join(theme.root, rel), dest)
}
const header = "/* iDempiere theme: " + theme.bundle + "/" + theme.name + " (generated, DSP directives stripped) */\n"
fs.writeFileSync(path.join(out, "theme.css"), header + css.replace(/\n{3,}/g, "\n\n"))
fs.writeFileSync(path.join(out, "assets.js"),
  "self.IDEMPIERE_ASSETS = " + JSON.stringify({ theme: theme.bundle + "/" + theme.name, images: rendererImages }) + "\n")
for (const f of ["index.html", "runtime.js", "zk-base.css"]) fs.copyFileSync(path.join(HERE, "runtime", f), path.join(out, f))

const size = (f) => fs.statSync(path.join(out, f)).size
console.log("theme: " + path.relative(repo, theme.root))
console.log("includes inlined: " + log.includes.length + (log.missingIncludes.length ? ", missing: " + log.missingIncludes.join(", ") : ""))
console.log("directives stripped: " + log.directives + ", @import dropped: " + log.imports)
console.log("expressions resolved: " + log.expressions.resolved + ", dropped: " + log.expressions.dropped.length)
for (const d of log.expressions.dropped) console.log("  dropped expr: " + d)
console.log("url() kept: " + log.urls.kept + ", dropped: " + log.urls.dropped.length)
for (const d of log.urls.dropped) console.log("  dropped url: " + d)
console.log("theme.css: " + size("theme.css") + " bytes; images copied: " + assets.size + " (" +
  [...assets.keys()].reduce((n, f) => n + size(f), 0) + " bytes)")
console.log("out: " + out)
