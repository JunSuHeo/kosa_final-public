#!/usr/bin/env python3
"""Build a Studio preview frame that renders screens in a Nexacro project's look.

The repository is untrusted data: nothing from it is executed, XML with DTDs or
entities is rejected, paths must stay inside the project, and only image files
referenced by the kept styles and frame forms are copied (under hashed names).
"""
import hashlib
import json
import os
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
RUNTIME_FILES = ("index.html", "renderer.js", "base.css")
MAX_XML_BYTES = 4 * 1024 * 1024
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MAX_ASSET_TOTAL = 24 * 1024 * 1024
MAX_FORMS_SCANNED = 600
IMAGE_MAGIC = {
    ".png": (b"\x89PNG",),
    ".jpg": (b"\xff\xd8",),
    ".jpeg": (b"\xff\xd8",),
    ".gif": (b"GIF8",),
    ".bmp": (b"BM",),
    ".ico": (b"\x00\x00\x01\x00",),
    ".webp": (b"RIFF",),
}
SKIP_DIRS = {".git", "node_modules", "build", "dist", "target", ".idea", ".vscode"}

# Components the renderer draws. Theme rules for anything else are dropped.
COMPONENTS = {
    "Static", "Button", "Edit", "MaskEdit", "TextArea", "Combo", "Calendar", "CheckBox",
    "GroupBox", "Grid", "ImageViewer", "Menu", "Tab", "Div",
}
FRAME_CLASSES = {"Form", "MainFrame", "ChildFrame", "FrameSet", "VFrameSet", "HFrameSet"}
STYLED_CLASSES = COMPONENTS | FRAME_CLASSES
# Sub-parts the renderer emits inside components; rules for other parts (scrollbars, popups, title bars) are dropped.
PARTS = {
    "head", "body", "row", "cell", "groupboxcontents", "groupboxtitle", "comboedit", "calendaredit",
    "dropbutton", "menuitem", "tabbuttonitem", "tabpage",
}

VALIGN = {"middle": "center", "top": "flex-start", "bottom": "flex-end"}
UNSAFE_VALUE = re.compile(r"[;{}<>\\]|/\*|expression|@import|javascript:", re.I)
URL_RE = re.compile(r"""url\(\s*(['"]?)(.*?)\1\s*\)""", re.I)
SELECTOR_OK = re.compile(r'^[A-Za-z0-9_\-.\s:\[\]=~"()]+$')
BACKSLASH = chr(92)


class BuildError(Exception):
    pass


# ---------- safe file access ----------

class Project:
    def __init__(self, root):
        self.root = os.path.realpath(root)

    def inside(self, path):
        return path == self.root or path.startswith(self.root + os.sep)

    def resolve(self, rel, base=None):
        """Path of rel inside the project, case-insensitive on the last part, or None."""
        if not rel or "\x00" in rel:
            return None
        start = base or self.root
        path = os.path.realpath(os.path.join(start, rel.replace(BACKSLASH, "/").lstrip("/")))
        if not self.inside(path) or path == self.root:
            return None
        if os.path.isfile(path):
            return path
        parent, name = os.path.split(path)
        if os.path.isdir(parent):
            for entry in os.listdir(parent):
                if entry.lower() == name.lower():
                    found = os.path.join(parent, entry)
                    if os.path.isfile(found) and not os.path.islink(found):
                        return found
        return None


def read_xml(path):
    if os.path.islink(path) or os.path.getsize(path) > MAX_XML_BYTES:
        raise BuildError(f"refusing to read {path}: symlink or too large")
    with open(path, "rb") as f:
        data = f.read()
    if re.search(rb"<!(DOCTYPE|ENTITY)", data, re.I):
        raise BuildError(f"refusing to read {path}: DTDs and entities are not allowed")
    try:
        return ET.fromstring(data.removeprefix(b"\xef\xbb\xbf"))
    except ET.ParseError as e:
        raise BuildError(f"cannot parse {path}: {e}") from None


def find_project(repo):
    """Shallowest *.xprj (or *.xadl when there is no project file)."""
    found = []
    for dirpath, dirnames, filenames in os.walk(repo):
        depth = dirpath[len(repo):].count(os.sep)
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and depth < 5]
        for name in filenames:
            path = os.path.join(dirpath, name)
            if os.path.islink(path):
                continue
            if name.endswith(".xprj"):
                found.append((depth, 0, path))
            elif name.endswith(".xadl"):
                found.append((depth, 1, path))
    if not found:
        raise BuildError(f"no Nexacro project (*.xprj or *.xadl) found under {repo}")
    return min(found)[2]


# ---------- assets ----------

class Assets:
    def __init__(self, out_dir):
        self.out_dir = out_dir
        self.by_source = {}
        self.total = 0
        self.skipped = []

    def add(self, path):
        if path in self.by_source:
            return self.by_source[path]
        ext = os.path.splitext(path)[1].lower()
        size = os.path.getsize(path)
        rel = None
        if ext in IMAGE_MAGIC and size <= MAX_IMAGE_BYTES and self.total + size <= MAX_ASSET_TOTAL:
            with open(path, "rb") as f:
                data = f.read()
            if data.startswith(IMAGE_MAGIC[ext]):
                rel = "assets/" + hashlib.sha256(data).hexdigest()[:16] + ext
                target = os.path.join(self.out_dir, rel)
                if not os.path.exists(target):
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    with open(target, "wb") as f:
                        f.write(data)
                    self.total += size
        if rel is None:
            self.skipped.append(os.path.basename(path))
        self.by_source[path] = rel
        return rel


# ---------- Nexacro resource references ----------

class Resolver:
    """Turns theme:// and prefix:: references into copied asset paths."""

    def __init__(self, project, services, theme_dir, assets):
        self.project = project
        self.services = services
        self.theme_dir = theme_dir
        self.assets = assets

    def file(self, ref):
        ref = (ref or "").strip()
        if ref.startswith("theme://"):
            return self.theme_dir and self.project.resolve(ref[len("theme://"):], self.theme_dir)
        if "::" in ref:
            prefix, rel = ref.split("::", 1)
            base = self.services.get(prefix)
            return base and self.project.resolve(rel, base)
        return None

    def asset(self, ref):
        path = self.file(ref)
        return self.assets.add(path) if path else None

    def css_urls(self, value, fallback):
        """Rewrite every url() to a copied asset; unresolved ones become fallback (None drops the value)."""
        missing = False

        def repl(m):
            nonlocal missing
            rel = self.asset(m.group(2))
            if rel:
                return f'url("{rel}")'
            missing = True
            return fallback or ""

        out = URL_RE.sub(repl, value)
        return None if missing and fallback is None else out


# ---------- style properties: Nexacro name -> CSS ----------

def split_top(value):
    parts, depth, cur = [], 0, ""
    for ch in value:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            parts.append(cur.strip())
            cur = ""
        else:
            cur += ch
    parts.append(cur.strip())
    return parts


def border_decls(value, _resolver):
    parts = split_top(value)
    if len(parts) == 1:
        return [("border", parts[0])]
    t, r, b, l = {2: (0, 1, 0, 1), 3: (0, 1, 2, 1), 4: (0, 1, 2, 3)}.get(len(parts), (0, 0, 0, 0))
    return [("border-top", parts[t]), ("border-right", parts[r]), ("border-bottom", parts[b]), ("border-left", parts[l])]


def plain(css):
    return lambda value, _resolver: [(css, value)]


def background(value, resolver):
    out = resolver.css_urls(value, "none")
    return [("background", out)] if out else []


def icon(value, resolver):
    out = resolver.css_urls(value, None)
    return [("--nexa-icon", out)] if out and "url(" in out else []


def valign(value, _resolver):
    v = VALIGN.get(value.strip().lower())
    return [("justify-content", v)] if v else []


# Keys are normalized names: lowercase, no "-nexa-" prefix, no dashes (xcss and xfdl spell them differently).
PROPERTIES = {
    "background": background,
    "color": plain("color"),
    "font": plain("font"),
    "cursor": plain("cursor"),
    "opacity": plain("opacity"),
    "boxshadow": plain("box-shadow"),
    "borderradius": plain("border-radius"),
    "letterspacing": plain("letter-spacing"),
    "wordspacing": plain("word-spacing"),
    "textdecoration": plain("text-decoration"),
    "border": border_decls,
    "padding": plain("padding"),
    "textalign": plain("text-align"),
    "verticalalign": valign,
    "icon": icon,
}


def norm_prop(name):
    return name.strip().lower().removeprefix("-nexa-").replace("-", "")


def convert_props(pairs, resolver, stats=None):
    out = []
    for name, value in pairs:
        key = norm_prop(name)
        value = value.strip()
        handler = PROPERTIES.get(key)
        decls = handler(value, resolver) if handler and value and not UNSAFE_VALUE.search(value) else []
        if stats is not None:
            stats["kept" if decls else "dropped"][name.strip()] += 1
        out.extend(decls)
    return out


# ---------- xcss -> CSS ----------

STATUS = {
    "[status=mouseover]": ":hover",
    "[status=focused]": ":focus-within",
    "[userstatus=pushed]": ":active",
}


def convert_selector(sel):
    tokens = sel.split()
    heads = [re.match(r"^\.([A-Za-z]+)", t) for t in tokens]
    if not tokens or not all(heads) or heads[0].group(1) not in STYLED_CLASSES:
        return None
    if any(m.group(1) not in PARTS | STYLED_CLASSES for m in heads[1:]):
        return None
    sel = " ".join(tokens)
    for nexa, css in STATUS.items():
        sel = sel.replace(nexa, css)
    sel = re.sub(r"\[(user)?status=([A-Za-z]+)\]", lambda m: f'[data-{m.group(1) or ""}status~="{m.group(2)}"]', sel)
    return sel if SELECTOR_OK.match(sel) else None


def convert_xcss(text, resolver, stats):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    rules = []
    for sel_text, body in re.findall(r"([^{}]+)\{([^{}]*)\}", text):
        selectors = [s for s in (convert_selector(x) for x in sel_text.split(",")) if s]
        if not selectors:
            stats["rules_dropped"] += 1
            continue
        pairs = [tuple(d.split(":", 1)) for d in body.split(";") if ":" in d]
        decls = convert_props(pairs, resolver, stats)
        if decls:
            body_css = "".join(f"  {k}: {v};\n" for k, v in decls)
            rules.append(",\n".join(selectors) + " {\n" + body_css + "}\n")
            stats["rules_kept"] += 1
    return "".join(rules)


def xcss_text(path):
    return "".join(read_xml(path).itertext())


# ---------- forms (xfdl) -> static component data ----------

SAFE_CLASS = re.compile(r"^[A-Za-z0-9_\-]+$")
STYLE_ATTRS = {k for k in PROPERTIES if k != "icon"}


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def rect(el):
    out = {}
    for k in ("left", "top", "width", "height", "right", "bottom"):
        v = (el.get(k) or "").strip()
        if re.fullmatch(r"-?\d+(\.\d+)?", v):
            out[k] = f"{float(v):g}px"
        elif re.fullmatch(r"\d+(\.\d+)?%", v):
            out[k] = v
    return out


def cell_text(v):
    v = v or ""
    return "" if v.startswith(("bind:", "expr:")) else v[:200]


def classes(el):
    return [c.strip() for c in (el.get("cssclass") or "").split(",") if SAFE_CLASS.match(c.strip())]


def inline_style(el, resolver):
    pairs = [(k, v) for k, v in el.attrib.items() if norm_prop(k) in STYLE_ATTRS]
    return convert_props(pairs, resolver)


def grid_data(el, resolver):
    fmt = el.find("./Formats/Format")
    if fmt is None:
        return {"columns": [], "head": [], "headHeight": 0, "rowHeight": 24, "bodyStyle": []}
    cols = [num(c.get("size")) or 80 for c in fmt.findall("./Columns/Column")]
    head_h, row_h = 0, 24
    for r in fmt.findall("./Rows/Row"):
        if r.get("band") == "head":
            head_h = num(r.get("size")) or 24
        elif not r.get("band"):
            row_h = num(r.get("size")) or 24
    head = [""] * len(cols)
    for c in fmt.findall("./Band[@id='head']/Cell"):
        i = int(num(c.get("col")) or 0)
        if 0 <= i < len(head):
            head[i] = cell_text(c.get("text"))
    body = fmt.find("./Band[@id='body']/Cell")
    return {
        "columns": cols, "head": head if head_h else [], "headHeight": head_h, "rowHeight": row_h,
        "bodyStyle": inline_style(body, resolver) if body is not None else [],
    }


def children(layout, resolver, skipped):
    out = []
    if layout is None:
        return out
    for el in layout:
        if not isinstance(el.tag, str):
            continue
        if el.tag not in COMPONENTS:
            skipped[el.tag] += 1
            continue
        c = {"type": el.tag, "rect": rect(el), "classes": classes(el), "style": inline_style(el, resolver)}
        text = el.get("text") if el.get("text") is not None else el.get("value")
        if text:
            c["text"] = text[:300]
        if el.get("password") == "true":
            c["password"] = True
        if el.tag == "ImageViewer" and el.get("image"):
            m = URL_RE.search(el.get("image"))
            src = resolver.asset(m.group(2)) if m else None
            if src:
                c["image"] = src
            c["stretch"] = el.get("stretch") or "none"
        elif el.tag == "Grid":
            c["grid"] = grid_data(el, resolver)
        elif el.tag == "Div":
            c["children"] = children(el.find("./Layouts/Layout"), resolver, skipped)
        elif el.tag == "Tab":
            pages = el.findall("./Tabpages/Tabpage")
            index = int(num(el.get("tabindex")) or 0)
            c["pages"] = [(p.get("text") or "")[:100] for p in pages]
            c["tabindex"] = index
            if 0 <= index < len(pages):
                c["children"] = children(pages[index].find("./Layouts/Layout"), resolver, skipped)
        elif el.tag == "GroupBox" and el.get("titlealign"):
            c["titlealign"] = el.get("titlealign")
        out.append(c)
    return out


def read_form(path, resolver, skipped):
    form = read_xml(path).find("./Form")
    if form is None:
        raise BuildError(f"{path} has no Form element")
    return {
        "width": num(form.get("width")) or 0,
        "height": num(form.get("height")) or 0,
        "style": inline_style(form, resolver),
        "children": children(form.find("./Layouts/Layout"), resolver, skipped),
    }


# ---------- application frame (xadl) ----------

def sizes(value):
    return [num(part.strip()) for part in (value or "").split(",") if part.strip()]


def frame_tree(el, resolver, skipped):
    kind = {"VFrameSet": "v", "HFrameSet": "h", "FrameSet": "stack"}.get(el.tag)
    if kind:
        kids = [k for k in el.findall("./Frames/*") if k.tag in ("VFrameSet", "HFrameSet", "FrameSet", "ChildFrame")]
        return {"kind": kind, "sizes": sizes(el.get("separatesize")),
                "children": [frame_tree(k, resolver, skipped) for k in kids]}
    path = resolver.file(el.get("formurl"))
    return {"kind": "child", "form": read_form(path, resolver, skipped) if path else None}


def mark_work(node):
    """The work frame is the last ChildFrame in document order (Nexacro's usual layout)."""
    if node["kind"] == "child":
        node["work"] = True
        node["form"] = None
        return True
    return any(mark_work(k) for k in reversed(node["children"]))


# ---------- dominant cssclass per component ----------

def dominant_classes(project_dir):
    counts = {}
    seen = 0
    for dirpath, dirnames, filenames in os.walk(project_dir):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for name in filenames:
            if not name.endswith(".xfdl") or seen >= MAX_FORMS_SCANNED:
                continue
            seen += 1
            try:
                root = read_xml(os.path.join(dirpath, name))
            except (BuildError, OSError):
                continue
            for el in root.iter():
                if isinstance(el.tag, str) and el.tag in COMPONENTS:
                    for c in classes(el):
                        counts.setdefault(el.tag, Counter())[c] += 1
    return {tag: c.most_common(1)[0][0] for tag, c in counts.items() if c.most_common(1)[0][1] >= 2}


# ---------- main ----------

def js_data(name, value):
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    for ch in ("<", chr(0x2028), chr(0x2029)):
        text = text.replace(ch, BACKSLASH + "u%04x" % ord(ch))
    return f"window.{name}={text};\n"


def child_url(el, tag, default):
    node = el.find(f"./{tag}")
    return node.get("url", default) if node is not None else default


def load_project(repo):
    entry = find_project(repo)
    project = Project(os.path.dirname(entry))
    env_url, type_url, xadl = "environment.xml", "typedefinition.xml", entry
    if entry.endswith(".xprj"):
        xprj = read_xml(entry)
        env_url = child_url(xprj, "EnvironmentDefinition", env_url)
        type_url = child_url(xprj, "TypeDefinition", type_url)
        xadl = project.resolve(child_url(xprj, "AppInfos/AppInfo", ""))
        if not xadl:
            raise BuildError(f"{entry} names no readable application (*.xadl)")
    return project, project.resolve(env_url), project.resolve(type_url), xadl


def build(repo, out_dir, reference=None):
    project, env_path, type_path, xadl_path = load_project(repo)
    services = {}
    if type_path:
        for s in read_xml(type_path).findall("./Services/Service"):
            base = os.path.realpath(os.path.join(project.root, s.get("url", "")))
            if s.get("type") in ("resource", "form") and s.get("prefixid") and project.inside(base):
                services[s.get("prefixid")] = base
    theme_dir = None
    env = read_xml(env_path).find("./Environment") if env_path else None
    themeid = env.get("themeid", "") if env is not None else ""
    if "::" in themeid and themeid.split("::")[0] in services:
        candidate = os.path.realpath(os.path.join(services[themeid.split("::")[0]], themeid.split("::")[1]))
        if project.inside(candidate) and os.path.isdir(candidate):
            theme_dir = candidate

    resolver = Resolver(project, services, theme_dir, Assets(out_dir))
    stats = {"kept": Counter(), "dropped": Counter(), "rules_kept": 0, "rules_dropped": 0}
    skipped = Counter()

    app = read_xml(xadl_path).find("./Application")
    if app is None:
        raise BuildError(f"{xadl_path} has no Application element")
    main = app.find("./Layout/MainFrame")
    if main is None:
        raise BuildError(f"{xadl_path} has no MainFrame layout")

    theme_css = theme_dir and project.resolve("theme.xcss", theme_dir)
    style_paths = [p for p in [theme_css] + [resolver.file(s.get("url")) for s in app.findall("./Style")] if p]
    css_parts = [
        f"/* {os.path.relpath(p, project.root)} */\n" + convert_xcss(xcss_text(p), resolver, stats) for p in style_paths
    ]

    root_frame = next((k for k in main if isinstance(k.tag, str)), None)
    frame = frame_tree(root_frame, resolver, skipped) if root_frame is not None else {"kind": "child"}
    mark_work(frame)

    site = {
        "version": 1,
        "mainframe": {"width": num(main.get("width")) or 1280, "height": num(main.get("height")) or 720,
                      "style": inline_style(main, resolver)},
        "frame": frame,
        "classes": dominant_classes(project.root),
    }
    if reference:
        path = project.resolve(reference)
        if not path:
            raise BuildError(f"reference form {reference} not found in the project")
        site["reference"] = read_form(path, resolver, skipped)

    for name in RUNTIME_FILES:
        shutil.copyfile(os.path.join(HERE, "runtime", name), os.path.join(out_dir, name))
    with open(os.path.join(out_dir, "theme.css"), "w", encoding="utf-8") as f:
        f.write("/* Generated from the Nexacro project's xcss. */\n" + "\n".join(css_parts))
    with open(os.path.join(out_dir, "site.js"), "w", encoding="utf-8") as f:
        f.write(js_data("NEXA_SITE", site))
    assets = resolver.assets
    return {
        "project": os.path.relpath(project.root, os.path.realpath(repo)),
        "theme": theme_dir and os.path.relpath(theme_dir, project.root),
        "styles": [os.path.relpath(p, project.root) for p in style_paths],
        "rules": {"kept": stats["rules_kept"], "dropped": stats["rules_dropped"]},
        "properties_kept": dict(stats["kept"]),
        "properties_dropped": dict(stats["dropped"]),
        "components_skipped": dict(skipped),
        "classes": site["classes"],
        "assets": {"copied": len({v for v in assets.by_source.values() if v}), "bytes": assets.total,
                   "skipped": assets.skipped},
    }


def main(argv):
    reference = next((a.split("=", 1)[1] for a in argv if a.startswith("--reference=")), None)
    args = [a for a in argv if not a.startswith("--reference=")]
    if len(args) != 2:
        print("usage: build.py <repo-dir> <out-dir> [--reference=<form.xfdl inside the project>]", file=sys.stderr)
        return 64
    repo, out_dir = (os.path.realpath(a) for a in args)
    if not os.path.isdir(repo):
        print(f"nexacro adapter: {repo} is not a directory", file=sys.stderr)
        return 2
    if os.path.exists(out_dir) and os.listdir(out_dir) and not os.path.exists(os.path.join(out_dir, "site.js")):
        print(f"nexacro adapter: {out_dir} is not empty and is not a previous adapter output", file=sys.stderr)
        return 2
    staging = f"{out_dir}.tmp-{os.getpid()}"
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging)
    try:
        report = build(repo, staging, reference)
    except BuildError as e:
        shutil.rmtree(staging, ignore_errors=True)
        print(f"nexacro adapter: {e}", file=sys.stderr)
        return 2
    shutil.rmtree(out_dir, ignore_errors=True)
    os.replace(staging, out_dir)
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
