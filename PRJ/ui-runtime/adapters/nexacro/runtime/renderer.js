// Renders Studio screen JSON with Nexacro-like DOM so the target's converted xcss applies.
// All screen text goes through textContent; nothing from the screen becomes markup.
(function () {
  "use strict";

  var SITE = window.NEXA_SITE;
  var PROTOCOL_VERSION = 1;
  var REGIONS = ["navigation", "header", "filters", "actions", "content", "detail"];
  var CONTROLS = { text: "Edit", number: "MaskEdit", date: "Calendar", select: "Combo", checkbox: "CheckBox", textarea: "TextArea" };
  var stage = document.getElementById("stage");
  var state = { variant: "full", screen: null, screens: [] };

  // ---------- protocol ----------

  function post(message) {
    if (window.parent !== window) window.parent.postMessage(message, "*");
  }

  function navigate(screenId) {
    if (screenId) post({ type: "studio-navigate", screenId: screenId });
  }

  // ---------- boundary: untrusted screen JSON -> internal shape ----------

  function str(v, max) {
    if (typeof v === "number" && isFinite(v)) v = String(v);
    return typeof v === "string" ? v.slice(0, max || 500) : "";
  }

  function list(v, max) {
    return Array.isArray(v) ? v.slice(0, max) : [];
  }

  function parseBlock(raw) {
    var p = raw.presentation && typeof raw.presentation === "object" ? raw.presentation : {};
    var region = REGIONS.indexOf(raw.region) >= 0 ? raw.region : "content";
    return {
      id: str(raw.id, 200),
      type: str(raw.type, 40),
      label: str(raw.label),
      content: str(raw.content, 4000),
      target: str(raw.target_screen_id, 200),
      region: region,
      columns: list(raw.columns, 40).map(function (c) { return str(c, 200); }),
      widths: list(raw.column_widths, 40).map(Number),
      rows: list(raw.rows, 200).map(function (r) { return list(r, 40).map(function (c) { return str(c); }); }),
      control: str(p.control, 20),
      options: list(p.options, 50).map(function (o) { return str(o, 200); }),
    };
  }

  function parseScreen(raw) {
    if (!raw || typeof raw !== "object" || !Array.isArray(raw.blocks)) throw new Error("screen.blocks must be an array");
    return {
      id: str(raw.id, 200),
      title: str(raw.title),
      blocks: raw.blocks.slice(0, 400).filter(function (b) { return b && typeof b === "object"; }).map(parseBlock),
    };
  }

  function parseScreens(raw) {
    return list(raw, 200).filter(function (s) { return s && typeof s === "object"; }).map(function (s) {
      return { id: str(s.id, 200), title: str(s.title) };
    });
  }

  // ---------- Nexacro-like components ----------

  function h(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    return node;
  }

  function applyStyle(node, decls) {
    (decls || []).forEach(function (d) { node.style.setProperty(d[0], d[1]); });
  }

  function comp(type, extra, text) {
    var classes = ["nx", type].concat(extra || []);
    return h("div", classes.join(" "), text);
  }

  // Classes the target uses most for each component type (from its forms), e.g. Button -> btn_normal.
  function dominant(type) {
    var c = SITE.classes && SITE.classes[type];
    return c ? [c] : [];
  }

  var C = {
    Static: function (o) { return comp("Static", o.classes, o.text); },
    Button: function (o) {
      var n = comp("Button", o.classes, o.text);
      n.setAttribute("role", "button");
      n.tabIndex = 0;
      if (o.target) n.addEventListener("click", function () { navigate(o.target); });
      return n;
    },
    Edit: function (o) { return inputBox("Edit", o); },
    MaskEdit: function (o) { return inputBox("MaskEdit", o); },
    TextArea: function (o) {
      var n = comp("TextArea", o.classes);
      var t = h("textarea", "nx-input");
      t.value = o.text || "";
      t.placeholder = o.placeholder || "";
      t.readOnly = !!o.readonly;
      n.appendChild(t);
      return n;
    },
    Combo: function (o) { return dropBox("Combo", "comboedit", o); },
    Calendar: function (o) { return dropBox("Calendar", "calendaredit", o); },
    CheckBox: function (o) {
      var n = comp("CheckBox", o.classes);
      n.appendChild(h("span", "nx-icon"));
      n.appendChild(h("span", "", o.text));
      return n;
    },
    GroupBox: function (o) {
      var n = comp("GroupBox", o.classes);
      if (o.titlealign) n.setAttribute("data-titlealign", o.titlealign);
      n.appendChild(h("div", "groupboxcontents"));
      if (o.text) n.appendChild(h("div", "groupboxtitle", o.text));
      var body = h("div", "nx-gbody");
      (o.body || []).forEach(function (c) { body.appendChild(c); });
      n.appendChild(body);
      return n;
    },
    Grid: function (o) {
      var n = comp("Grid", o.classes);
      n.style.setProperty("--nx-cols", o.tracks.join(" "));
      n.style.setProperty("--nx-row-h", (o.rowHeight || 24) + "px");
      n.style.setProperty("--nx-head-h", (o.headHeight || 24) + "px");
      if (o.head && o.head.length) {
        var head = h("div", "head");
        var hr = h("div", "row");
        o.head.forEach(function (t) { hr.appendChild(cellNode(t)); });
        head.appendChild(hr);
        n.appendChild(head);
      }
      var body = h("div", "body");
      var count = Math.max(o.rows.length, o.minRows || 0);
      for (var i = 0; i < count; i++) {
        var r = h("div", "row");
        var values = o.rows[i] || [];
        for (var j = 0; j < o.tracks.length; j++) {
          var cell = cellNode(values[j] || "");
          applyStyle(cell, o.bodyStyle);
          r.appendChild(cell);
        }
        if (o.selected === i) r.querySelectorAll(".cell").forEach(function (c) { c.setAttribute("data-userstatus", "selected"); });
        if (o.onRow && i < o.rows.length) {
          r.setAttribute("data-nav", "");
          r.addEventListener("click", o.onRow.bind(null, i));
        }
        body.appendChild(r);
      }
      n.appendChild(body);
      return n;
    },
    Menu: function (o) {
      var n = comp("Menu", o.classes);
      (o.items || []).forEach(function (t) { n.appendChild(h("div", "menuitem", t)); });
      return n;
    },
    Tab: function (o) {
      var n = comp("Tab", o.classes);
      var bar = h("div", "nx-tabbar");
      (o.pages || []).forEach(function (t, i) {
        var b = h("div", "tabbuttonitem", t);
        if (i === o.tabindex) b.setAttribute("data-userstatus", "selected");
        bar.appendChild(b);
      });
      var page = h("div", "tabpage");
      (o.body || []).forEach(function (c) { page.appendChild(c); });
      n.appendChild(bar);
      n.appendChild(page);
      return n;
    },
    ImageViewer: function (o) {
      var n = comp("ImageViewer", o.classes);
      n.setAttribute("data-stretch", o.stretch || "none");
      if (o.image) {
        var img = h("img");
        img.alt = "";
        img.src = o.image;
        n.appendChild(img);
      }
      return n;
    },
    Div: function (o) {
      var n = comp("Div", o.classes);
      (o.body || []).forEach(function (c) { n.appendChild(c); });
      return n;
    },
  };

  function cellNode(text) {
    var cell = h("div", "cell");
    cell.appendChild(h("span", "", text));
    return cell;
  }

  function inputBox(type, o) {
    var n = comp(type, o.classes);
    var input = h("input", "nx-input");
    input.type = o.password ? "password" : "text";
    input.value = o.text || "";
    input.placeholder = o.placeholder || "";
    input.readOnly = !!o.readonly;
    if (o.readonly) n.setAttribute("data-status", "readonly");
    n.appendChild(input);
    return n;
  }

  function dropBox(type, editClass, o) {
    var n = comp(type, o.classes);
    n.appendChild(h("div", editClass, o.text || o.placeholder || ""));
    n.appendChild(h("div", "dropbutton"));
    return n;
  }

  // ---------- target forms (absolute design coordinates) ----------

  function area(c) {
    return (parseFloat(c.rect.width) || 0) * (parseFloat(c.rect.height) || 0);
  }

  function designComponent(c, nav) {
    var o = { classes: c.classes, text: c.text, password: c.password, readonly: true, titlealign: c.titlealign };
    if (c.type === "Div") o.body = designChildren(c.children, nav);
    if (c.type === "Tab") { o.pages = c.pages; o.tabindex = c.tabindex; o.body = designChildren(c.children, nav); }
    if (c.type === "ImageViewer") { o.image = c.image; o.stretch = c.stretch; }
    if (c.type === "Menu") o.items = nav ? nav.menuItems : [];
    if (c.type === "Grid") {
      var g = c.grid;
      o.tracks = g.columns.length ? g.columns.map(function (w) { return w + "px"; }) : ["1fr"];
      o.head = g.head;
      o.headHeight = g.headHeight;
      o.rowHeight = g.rowHeight;
      o.bodyStyle = g.bodyStyle;
      o.rows = [];
      if (nav && nav.grid === c) {
        o.rows = nav.screens.map(function (s) { return [s.title]; });
        o.selected = nav.selected;
        o.onRow = function (i) { navigate(nav.screens[i].id); };
      }
    }
    var n = (C[c.type] || C.Static)(o);
    n.classList.add("nx-abs");
    Object.keys(c.rect).forEach(function (k) { n.style.setProperty(k, c.rect[k]); });
    applyStyle(n, c.style);
    return n;
  }

  function designChildren(children, nav) {
    return (children || []).map(function (c) { return designComponent(c, nav); });
  }

  function designForm(form, nav) {
    var f = comp("Form", ["nx-designform"]);
    applyStyle(f, form.style);
    if (nav) {
      var grids = [];
      (function walk(cs) { (cs || []).forEach(function (c) { if (c.type === "Grid") grids.push(c); walk(c.children); }); })(form.children);
      nav = Object.assign({}, nav, { grid: grids.sort(function (a, b) { return area(b) - area(a); })[0] || null });
    }
    designChildren(form.children, nav).forEach(function (n) { f.appendChild(n); });
    return f;
  }

  // ---------- application frame ----------

  function frameNode(node, work, nav) {
    if (node.kind === "child") {
      var cf = comp("ChildFrame", node.work ? ["nx-workframe"] : []);
      if (node.work) cf.appendChild(work);
      else if (node.form) cf.appendChild(designForm(node.form, nav));
      return cf;
    }
    var cls = { v: ["VFrameSet", "nx-v"], h: ["HFrameSet", "nx-h"], stack: ["FrameSet", "nx-stack"] }[node.kind];
    var set = comp(cls[0], [cls[1]]);
    node.children.forEach(function (child, i) {
      var n = frameNode(child, work, nav);
      var size = node.kind === "stack" ? null : node.sizes[i];
      n.style.flex = typeof size === "number" ? "0 0 " + size + "px" : "1 1 0";
      set.appendChild(n);
    });
    return set;
  }

  // Width and height of the work frame inside the main frame.
  function workSize(node, w, hgt) {
    if (node.kind === "child") return node.work ? { w: w, h: hgt } : null;
    var fixed = 0;
    node.sizes.slice(0, node.children.length).forEach(function (s) { if (typeof s === "number") fixed += s; });
    var flexible = node.children.filter(function (_, i) { return typeof node.sizes[i] !== "number"; }).length || 1;
    for (var i = 0; i < node.children.length; i++) {
      var s = node.kind === "stack" ? null : node.sizes[i];
      var share = typeof s === "number" ? s : ((node.kind === "v" ? hgt : w) - fixed) / flexible;
      var found = workSize(node.children[i], node.kind === "h" ? share : w, node.kind === "v" ? share : hgt);
      if (found) return found;
    }
    return null;
  }

  // ---------- Studio blocks -> components ----------

  function byRegion(screen, region) {
    return screen.blocks.filter(function (b) { return b.region === region; });
  }

  function control(b) {
    var type = CONTROLS[b.control] || "Edit";
    var o = { classes: dominant(type).concat(["nx-control"]), placeholder: b.content, password: isPassword(b) };
    if (type === "Combo") o.text = b.options[0] || b.content || "";
    if (type === "CheckBox") o.text = b.label;
    return C[type](o);
  }

  function field(b) {
    var row = h("div", "nx-field");
    if (b.control !== "checkbox") row.appendChild(C.Static({ classes: dominant("Static"), text: b.label }));
    row.appendChild(control(b));
    return row;
  }

  function button(b) {
    return C.Button({ classes: dominant("Button"), text: b.label, target: b.target });
  }

  function section(label, children) {
    var s = h("div", "nx-section");
    if (label) s.appendChild(C.Static({ classes: ["nx-label"], text: label }));
    children.forEach(function (c) { s.appendChild(c); });
    return s;
  }

  function tracks(b) {
    var ok = b.widths.length === b.columns.length && b.widths.every(function (w) { return isFinite(w) && w > 0; });
    return b.columns.map(function (_, i) { return ok ? b.widths[i] + "fr" : "minmax(80px, 1fr)"; });
  }

  var BLOCKS = {
    heading: function (b) {
      return section(null, [C.Static({ classes: ["nx-label"], text: b.label })].concat(b.content ? [C.Static({ text: b.content })] : []));
    },
    text: function (b) { return section(b.label, b.content ? [C.Static({ text: b.content })] : []); },
    list: function (b) {
      var items = b.content.split(/\n|·/).map(function (t) { return t.trim(); }).filter(Boolean);
      return section(b.label, items.map(function (t) { return C.Static({ text: "· " + t }); }));
    },
    card: function (b) {
      return C.GroupBox({ classes: dominant("GroupBox"), text: b.label, body: [C.Static({ text: b.content })] });
    },
    stat: function (b) {
      var n = comp("Static", ["nx-stat"]);
      n.appendChild(h("div", "nx-stat-label", b.label));
      n.appendChild(h("div", "nx-stat-value", b.content));
      return n;
    },
    input: field,
    button: button,
    table: function (b) {
      var cols = b.columns.length ? b.columns : [""];
      return section(b.label, [C.Grid({
        classes: dominant("Grid"), tracks: b.columns.length ? tracks(b) : ["1fr"], head: cols,
        rows: b.rows, minRows: 10,
      })]);
    },
    navigation: function () { return null; },
  };

  function blockNodes(blocks) {
    var out = [];
    var stats = null;
    var buttons = null;
    blocks.forEach(function (b) {
      var n = (BLOCKS[b.type] || BLOCKS.text)(b);
      if (!n) return;
      if (b.type === "stat") {
        if (!stats) out.push(stats = h("div", "nx-stats"));
        stats.appendChild(n);
        return;
      }
      if (b.type === "button") {
        if (!buttons) out.push(buttons = h("div", "nx-buttons"));
        buttons.appendChild(n);
        return;
      }
      stats = buttons = null;
      out.push(n);
    });
    return out;
  }

  function buttonRow(blocks) {
    var row = h("div", "nx-buttons");
    blocks.forEach(function (b) { row.appendChild(b.type === "button" ? button(b) : C.Static({ text: b.label })); });
    return row;
  }

  function workForm(screen) {
    var form = comp("Form", ["nx-work"]);
    var header = byRegion(screen, "header");
    var heading = header.filter(function (b) { return b.type === "heading"; })[0];
    var top = h("div", "nx-toprow");
    top.appendChild(C.Static({ classes: ["nx-title"], text: heading ? heading.label : screen.title }));
    var actions = byRegion(screen, "actions");
    if (actions.length) top.appendChild(buttonRow(actions));
    form.appendChild(top);
    if (heading && heading.content) form.appendChild(C.Static({ classes: ["nx-subtitle"], text: heading.content }));

    var filters = byRegion(screen, "filters");
    if (filters.length) {
      form.appendChild(C.GroupBox({ classes: dominant("GroupBox").concat(["nx-search"]), body: filters.map(function (b) {
        return b.type === "input" ? field(b) : (BLOCKS[b.type] || BLOCKS.text)(b);
      }).filter(Boolean) }));
    }

    var body = h("div", "nx-body");
    var main = h("div", "nx-main");
    blockNodes(header.filter(function (b) { return b !== heading; }).concat(byRegion(screen, "content")))
      .forEach(function (n) { main.appendChild(n); });
    body.appendChild(main);
    var detail = byRegion(screen, "detail");
    if (detail.length) {
      var title = detail[0].type === "heading" ? detail.shift().label : "상세";
      body.appendChild(C.GroupBox({ classes: dominant("GroupBox").concat(["nx-detail"]), text: title, body: blockNodes(detail) }));
    }
    form.appendChild(body);
    return form;
  }

  function isPassword(b) {
    return b.type === "input" && /비밀번호|패스워드|password/i.test(b.label);
  }

  function isLogin(screen) {
    return /로그인|login/i.test(screen.title) || screen.blocks.some(isPassword);
  }

  function loginForm(screen) {
    var form = comp("Form", ["nx-login"]);
    var heading = screen.blocks.filter(function (b) { return b.type === "heading"; })[0];
    form.appendChild(C.Static({ classes: ["nx-login-title"], text: heading ? heading.label : screen.title }));
    var box = C.Div({ classes: ["nx-login-box"] });
    var rest = screen.blocks.filter(function (b) { return b !== heading && b.type !== "navigation"; });
    var inputs = rest.filter(function (b) { return b.type === "input"; });
    var buttons = rest.filter(function (b) { return b.type === "button"; });
    var others = rest.filter(function (b) { return b.type !== "input" && b.type !== "button"; });
    inputs.forEach(function (b) { box.appendChild(field(b)); });
    if (buttons.length) box.appendChild(buttonRow(buttons));
    blockNodes(others).forEach(function (n) { box.appendChild(n); });
    form.appendChild(box);
    return form;
  }

  // ---------- page ----------

  function navContext(screen, screens) {
    var labels = screen.blocks.filter(function (b) { return b.type === "navigation" && b.label; }).map(function (b) { return b.label; });
    var list = screens.length ? screens : [{ id: screen.id, title: screen.title }];
    return {
      menuItems: labels.length ? labels : [screen.title],
      screens: list,
      selected: list.map(function (s) { return s.id; }).indexOf(screen.id),
    };
  }

  function fit(node, designWidth) {
    var scale = Math.min(1, window.innerWidth / designWidth);
    node.style.width = designWidth + "px";
    node.style.transform = scale < 1 ? "scale(" + scale + ")" : "";
    document.body.style.height = Math.ceil(node.offsetHeight * scale) + "px";
  }

  var layout = null;

  function render() {
    var mf = SITE.mainframe;
    var work = workSize(SITE.frame, mf.width, mf.height) || { w: mf.width, h: mf.height };
    var screen = state.screen;
    var login = screen && isLogin(screen);
    var content = state.reference ? designForm(SITE.reference, null) : login ? loginForm(screen) : workForm(screen);
    var root;
    var width;
    if (state.variant === "content" || (login && !state.reference)) {
      root = content;
      width = login && state.variant === "full" ? mf.width : work.w;
      root.style.minHeight = (login && state.variant === "full" ? mf.height : work.h) + "px";
    } else {
      root = comp("MainFrame");
      applyStyle(root, mf.style);
      root.style.width = mf.width + "px";
      root.style.height = mf.height + "px";
      root.appendChild(frameNode(SITE.frame, content, navContext(screen || { id: "", title: "", blocks: [] }, state.screens)));
      width = mf.width;
    }
    stage.replaceChildren(root);
    layout = function () { fit(stage, width); };
    layout();
  }

  window.addEventListener("resize", function () { if (layout) layout(); });

  function show(message) {
    var raw = message.screen;
    var screen = parseScreen(raw);
    state = {
      variant: message.variant === "content" ? "content" : "full",
      screen: screen,
      screens: parseScreens(message.screens),
    };
    render();
    return screen.id;
  }

  function fail(err) {
    var message = String((err && err.message) || err).slice(0, 500);
    stage.replaceChildren(h("div", "nx-error", message));
    post({ type: "studio-error", message: message });
  }

  window.addEventListener("message", function (e) {
    if (e.source !== window.parent || window.parent === window) return;
    var d = e.data;
    if (!d || typeof d !== "object" || d.type !== "studio-screen") return;
    try {
      if (d.version !== PROTOCOL_VERSION) throw new Error("unsupported protocol version: " + str(String(d.version), 20));
      post({ type: "studio-rendered", screenId: show(d) });
    } catch (err) {
      fail(err);
    }
  });

  try {
    if (!SITE || SITE.version !== 1) throw new Error("site.js is missing or from another adapter version");
    var q = new URLSearchParams(window.location.search);
    if (q.get("reference") === "1" && SITE.reference) {
      state = { variant: "full", screen: null, screens: [], reference: true };
      render();
    } else if (q.get("screen")) {
      var id = show({
        variant: q.get("variant"),
        screen: JSON.parse(q.get("screen")),
        screens: q.get("screens") ? JSON.parse(q.get("screens")) : [],
      });
      post({ type: "studio-rendered", screenId: id });
    }
  } catch (err) {
    fail(err);
  }
  post({ type: "studio-ready" });
})();
