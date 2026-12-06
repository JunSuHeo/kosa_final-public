// iDempiere-look renderer for Studio screen JSON (protocol v1).
// Emits ZK-like DOM that iDempiere's theme CSS (theme.css) styles. No ZK runtime.
// All JSON text reaches the DOM through text nodes only.
(function () {
  "use strict"

  var ASSETS = (self.IDEMPIERE_ASSETS && self.IDEMPIERE_ASSETS.images) || {}
  var REGIONS = ["navigation", "header", "filters", "actions", "content", "detail"]

  // Toolbar buttons iDempiere shows as icons, matched by Studio button label.
  var TOOLBAR_ICONS = [
    [/조회|검색|찾기|search|find/i, "Find24"],
    [/신규|추가|등록|new|add/i, "New24"],
    [/저장|save/i, "Save24"],
    [/삭제|delete/i, "Delete24"],
    [/엑셀|다운로드|내보내기|export|excel/i, "Export24"],
    [/인쇄|출력|print/i, "Print24"],
    [/새로\s*고침|refresh/i, "Refresh24"],
    [/복사|copy/i, "Copy24"],
    [/도움말|help/i, "Help24"],
  ]

  // ---------- boundary: parse untrusted message data ----------
  function str(v) { return v == null ? "" : String(v) }
  function strList(v) { return Array.isArray(v) ? v.map(str) : [] }

  function parseBlock(b) {
    if (!b || typeof b !== "object") return null
    var p = b.presentation && typeof b.presentation === "object" ? b.presentation : {}
    var region = REGIONS.indexOf(b.region) >= 0 ? b.region : "content"
    return {
      id: str(b.id), type: str(b.type), label: str(b.label), content: str(b.content), region: region,
      target: b.target_screen_id ? str(b.target_screen_id) : null,
      columns: strList(b.columns),
      widths: Array.isArray(b.column_widths) ? b.column_widths.map(Number) : [],
      rows: Array.isArray(b.rows) ? b.rows.map(strList) : [],
      control: p.control ? str(p.control) : null,
      options: strList(p.options),
      width: typeof p.width === "number" ? p.width : null,
      emphasis: p.emphasis ? str(p.emphasis) : null,
    }
  }

  function parseScreen(s) {
    if (!s || typeof s !== "object" || !Array.isArray(s.blocks)) throw new Error("screen must be an object with a blocks array")
    var p = s.presentation && typeof s.presentation === "object" ? s.presentation : {}
    var blocks = s.blocks.map(parseBlock).filter(Boolean)
    var byRegion = {}
    REGIONS.forEach(function (r) { byRegion[r] = blocks.filter(function (b) { return b.region === r }) })
    var screen = {
      id: str(s.id), title: str(s.title), layout: str(s.layout), regions: byRegion, blocks: blocks,
      panels: p.panels === "horizontal" ? "horizontal" : "vertical",
      filterColumns: Math.max(1, Math.min(4, Number(p.filter_columns) || 3)),
    }
    screen.login = /로그인|login|sign\s*in/i.test(screen.title) ||
      blocks.some(function (b) { return b.type === "input" && isPassword(b) })
    return screen
  }

  function isPassword(b) { return /비밀번호|패스워드|password/i.test(b.label) }

  // ---------- DOM helpers ----------
  function h(tag, cls, children, attrs) {
    var el = document.createElement(tag)
    if (cls) el.className = cls
    if (attrs) Object.keys(attrs).forEach(function (k) { if (attrs[k] != null) el.setAttribute(k, attrs[k]) })
    ;(children || []).forEach(function (c) {
      if (c == null || c === false) return
      el.appendChild(typeof c === "string" ? document.createTextNode(c) : c)
    })
    return el
  }
  function img(name, cls) { return ASSETS[name] ? h("img", cls || null, [], { src: ASSETS[name], alt: "" }) : null }
  function label(text, cls) { return h("span", "z-label" + (cls ? " " + cls : ""), [text]) }

  function navigate(id) { post({ type: "studio-navigate", screenId: id }) }
  function clickable(el, target) {
    if (target) { el.addEventListener("click", function () { navigate(target) }); el.setAttribute("data-target", target) }
    return el
  }

  // ---------- editors ----------
  function controlOf(b) {
    if (b.control) return b.control
    if (b.options.length) return "select"
    if (/상태|여부|구분|유형|종류/.test(b.label)) return "select"
    if (/일자|날짜|기간|일시|(시작|종료|만료)일$|date/i.test(b.label)) return "date"
    if (/비고|메모|설명|내용/.test(b.label)) return "textarea"
    return "text"
  }

  function combobox(b, placeholder) {
    return h("span", "z-combobox", [
      h("input", "z-combobox-input", [], { type: "text", placeholder: placeholder, readonly: "", value: b.options[0] || "" }),
      h("a", "z-combobox-button", [img("downarrow", "z-combobox-icon")]),
    ])
  }

  var EDITORS = {
    text: function (b) { return h("input", "z-textbox editor-input", [], { type: isPassword(b) ? "password" : "text", placeholder: b.content }) },
    number: function (b) { return h("input", "z-decimalbox editor-input", [], { type: "text", placeholder: b.content, inputmode: "decimal" }) },
    date: function (b) {
      return h("span", "z-datebox", [
        h("input", "z-datebox-input", [], { type: "text", placeholder: b.content || "YYYY-MM-DD" }),
        h("a", "z-datebox-button", [img("Calendar16")]),
      ])
    },
    select: function (b) { return combobox(b, b.content) },
    checkbox: function (b) {
      return h("span", "z-checkbox", [h("input", null, [], { type: "checkbox" }), h("label", "z-checkbox-content", [b.content])])
    },
    textarea: function (b) { return h("textarea", "z-textbox editor-input", [], { rows: "3", placeholder: b.content }) },
  }

  function editorFor(b) {
    var el = (EDITORS[controlOf(b)] || EDITORS.text)(b)
    if (b.width) el.style.width = Math.max(40, Math.min(800, b.width)) + "px"
    return el
  }

  // ---------- form cells per block type (label, field) ----------
  var FORM_FIELDS = {
    input: function (b) { return { label: b.label, field: editorFor(b) } },
    stat: function (b) {
      return { label: b.label, field: h("input", "z-textbox editor-input", [], { type: "text", readonly: "", value: b.content }) }
    },
    text: function (b) { return { label: b.label, field: label(b.content, "idem-text"), wide: true } },
    list: function (b) {
      var items = b.content.split(/\n|·|,/).map(function (t) { return t.trim() }).filter(Boolean)
      return {
        label: b.label, wide: true,
        field: h("div", "z-listbox idem-listbox", [h("div", "z-listbox-body", [h("table", null, [h("tbody", null,
          items.map(function (t) { return h("tr", "z-listitem", [h("td", "z-listcell", [h("div", "z-listcell-content", [t])])]) }))])])]),
      }
    },
    button: function (b) { return { label: "", field: button(b) } },
  }

  function button(b) {
    return clickable(h("button", "z-button" + (b.emphasis === "primary" ? " btn-ok" : ""), [b.label], { type: "button" }), b.target)
  }

  // A form is iDempiere's grid-layout: label/field pairs, headings as group rows.
  function form(blocks, pairsPerRow, cls) {
    var tbody = h("tbody", "z-rows")
    var row = null, used = 0
    function newRow() { row = h("tr", "z-row"); tbody.appendChild(row); used = 0 }
    blocks.forEach(function (b) {
      if (b.type === "heading") {
        tbody.appendChild(h("tr", "z-group", [h("td", "z-group-inner", [h("div", "z-group-content", [
          h("span", "z-group-icon z-group-icon-open"), label(b.label)])], { colspan: String(pairsPerRow * 2) })]))
        if (b.content) tbody.appendChild(h("tr", "z-row", [h("td", "z-cell", [label(b.content, "idem-text")], { colspan: String(pairsPerRow * 2) })]))
        row = null
        return
      }
      var make = FORM_FIELDS[b.type]
      if (!make) return
      var f = make(b)
      var span = f.wide ? pairsPerRow : 1
      if (!row || used + span > pairsPerRow) newRow()
      row.appendChild(h("td", "z-cell form-label idempiere-label", [f.label ? label(f.label, "field-label") : null]))
      row.appendChild(h("td", "z-cell", [f.field], span > 1 ? { colspan: String(span * 2 - 1) } : null))
      used += span
    })
    var cols = []
    for (var i = 0; i < pairsPerRow; i++) { cols.push(h("col", "idem-label-col")); cols.push(h("col")) }
    return h("div", "z-grid grid-layout adwindow-form" + (cls ? " " + cls : ""), [
      h("div", "z-grid-body", [h("table", null, [h("colgroup", null, cols), tbody])]),
    ])
  }

  function grid(b) {
    var widths = b.columns.map(function (_, i) { var w = b.widths[i]; return w >= 40 && w <= 800 ? w + "px" : null })
    var colgroup = function () {
      return h("colgroup", null, [h("col", null, [], { style: "width:28px" })].concat(widths.map(function (w) {
        return h("col", null, [], w ? { style: "width:" + w } : null)
      })))
    }
    var head = h("tr", "z-columns", [h("th", "z-column row-indicator-header", [h("div", "z-column-content")])].concat(
      b.columns.map(function (c) { return h("th", "z-column", [h("div", "z-column-content", [c])]) })))
    var rows = b.rows.length ? b.rows.map(function (r, i) {
      return h("tr", "z-row" + (i === 0 ? " highlight" : "") + (i % 2 ? " z-grid-odd" : ""), [
        h("td", "z-cell row-indicator" + (i === 0 ? " row-indicator-selected" : "")),
      ].concat(b.columns.map(function (_, j) { return h("td", "z-cell", [h("span", "z-label", [r[j] || ""])]) })))
    }) : [h("tr", "z-grid-emptybody", [h("td", null, ["조회된 데이터가 없습니다."], { colspan: String(b.columns.length + 1) })])]
    return h("div", "idem-grid-panel", [
      b.label ? h("div", "idem-grid-caption", [label(b.label)]) : null,
      h("div", "z-grid adtab-grid", [
        h("div", "z-grid-header", [h("table", null, [colgroup(), h("thead", null, [head])])]),
        h("div", "z-grid-body", [h("table", null, [colgroup(), h("tbody", "z-rows", rows)])]),
      ]),
      h("div", "adtab-grid-south", [h("div", "z-paging", [label(b.rows.length ? "1 / " + b.rows.length : "0 / 0")])]),
    ])
  }

  // Splits a region into forms and grids, keeping block order.
  function regionBody(blocks, pairsPerRow) {
    var parts = [], pending = []
    function flush() { if (pending.length) parts.push(form(pending, pairsPerRow)); pending = [] }
    blocks.forEach(function (b) {
      if (b.type === "table") { flush(); parts.push(grid(b)) }
      else if (b.type !== "navigation") pending.push(b)
    })
    flush()
    return parts
  }

  function toolbar(actions) {
    var icons = [], texts = []
    actions.forEach(function (b) {
      var hit = TOOLBAR_ICONS.filter(function (t) { return t[0].test(b.label) })[0]
      var icon = hit && img(hit[1])
      var btn = icon
        ? h("a", "z-toolbarbutton toolbar-button", [h("div", "z-toolbarbutton-content", [icon])], { title: b.label, "aria-label": b.label })
        : h("a", "z-toolbarbutton toolbarbutton-with-text", [h("div", "z-toolbarbutton-content", [b.label])])
      clickable(btn, b.target)
      ;(icon ? icons : texts).push(btn)
    })
    return h("div", "z-toolbar adwindow-toolbar", [h("div", "z-toolbar-content", icons.concat(
      icons.length && texts.length ? [h("span", "idem-toolbar-sep")].concat(texts) : texts))])
  }

  function groupbox(caption, children) {
    return h("div", "z-groupbox idem-groupbox", [
      h("div", "z-groupbox-header", [h("div", "z-caption", [h("div", "z-caption-content", [h("span", "z-caption-label", [caption])])])]),
      h("div", "z-groupbox-content", children),
    ])
  }

  function windowTitle(screen) {
    var head = screen.regions.header.filter(function (b) { return b.type === "heading" })[0]
    return (head && head.label) || screen.title || screen.id
  }

  // ---------- AD window ----------
  function adWindow(screen) {
    var r = screen.regions
    var head = r.header.filter(function (b) { return b.type === "heading" })[0]
    var headerRest = r.header.filter(function (b) { return b !== head })
    var north = h("div", "z-north adwindow-north", [h("div", "z-north-body", [
      h("div", "adwindow-breadcrumb", [h("div", "adwindow-breadcrumb-paths", [label(windowTitle(screen), "breadcrumb-record-info")])]),
      toolbar(r.actions),
    ])])

    var main = []
    if (head && head.content) main.push(h("div", "idem-description", [label(head.content)]))
    if (r.filters.length) main.push(groupbox("검색", [form(r.filters, screen.filterColumns, "idem-filter-form")]))
    main = main.concat(regionBody(headerRest.concat(r.content), 2))

    var center = h("div", "adtab-content idem-tab-content", main)
    var body = center
    if (r.detail.length) {
      var detailHead = r.detail.filter(function (b) { return b.type === "heading" })[0]
      var detailBlocks = r.detail.filter(function (b) { return b !== detailHead })
      var pane = h("div", "adwindow-detailpane", [h("div", "z-tabbox adwindow-detailpane-tabbox", [
        h("div", "z-tabs", [h("ul", "z-tabs-content", [h("li", "z-tab z-tab-selected", [h("a", "z-tab-content", [
          h("span", "z-tab-text", [(detailHead && detailHead.label) || "상세"])])])])]),
        h("div", "z-tabpanels", [h("div", "z-tabpanel adwindow-detailpane-tabpanel", regionBody(detailBlocks, screen.panels === "horizontal" ? 1 : 2))]),
      ])])
      body = h("div", "idem-split idem-split-" + screen.panels, [center, pane])
    }

    var table = r.content.filter(function (b) { return b.type === "table" })[0]
    var status = h("div", "z-south adwindow-south", [h("div", "z-south-body", [h("div", "adwindow-status", [
      h("div", "adwindow-status-docstatus", [label(screen.title)]),
      h("div", "adwindow-status-docinfo", [label(table ? (table.rows.length ? "1/" + table.rows.length : "0/0") : "")]),
    ])])])

    return h("div", "z-borderlayout adwindow-layout", [
      north,
      h("div", "z-center", [h("div", "z-center-body", [body])]),
      status,
    ])
  }

  // ---------- login box ----------
  function loginBox(screen) {
    var r = screen.regions
    var all = r.header.concat(r.filters, r.content, r.detail)
    var heading = all.filter(function (b) { return b.type === "heading" })[0]
    var rows = [h("tr", null, [h("td", "login-box-header-logo", [img("login-logo")], { colspan: "2", align: "center" })])]
    all.forEach(function (b) {
      if (b === heading || b.type === "navigation") return
      if (b.type === "input") {
        rows.push(h("tr", null, [h("td", "login-label", [label(b.label)]), h("td", "login-field", [editorFor(b)])]))
      } else if (b.type === "button") {
        rows.push(h("tr", null, [h("td", "login-label"), h("td", "login-field", [button(b)])]))
      } else if (b.type !== "table") {
        rows.push(h("tr", null, [h("td", "login-label", [label(b.label)]), h("td", "login-field", [label(b.content)])]))
      }
    })
    var buttons = r.actions.map(function (b, i) {
      return clickable(h("button", "z-button login-btn" + (i === 0 ? " btn-ok" : ""), [b.label], { type: "button" }), b.target)
    })
    return h("div", "z-window z-window-embedded login-box", [h("div", "z-window-content", [
      h("div", "login-box-header", [label((heading && heading.label) || screen.title, "login-box-header-txt")]),
      h("table", "login-box-body", [h("tbody", null, rows)]),
      h("div", "login-box-footer", [h("div", "confirm-panel login-box-footer-pnl", [h("div", "confirm-panel-right", buttons)])]),
    ])])
  }

  // ---------- desktop shell ----------
  function desktop(screen, screens) {
    var nav = screen.regions.navigation[0]
    var list = screens.length ? screens : [{ id: screen.id, title: screen.title }]
    var treeRows = [h("tr", "z-treerow", [h("td", "z-treecell menu-tree-cell", [h("div", "z-treecell-content", [
      h("span", "z-tree-icon idem-tree-open"), img("Folder16", "idem-tree-img"), label((nav && nav.label) || "업무 화면")])])])]
    list.forEach(function (s) {
      var row = h("tr", "z-treerow" + (s.id === screen.id ? " z-treerow-selected" : ""), [h("td", "z-treecell menu-tree-cell", [
        h("div", "z-treecell-content idem-tree-leaf", [h("a", "menu-href", [img("mWindow"), s.title || s.id])])])])
      treeRows.push(clickable(row, s.id === screen.id ? null : s.id))
    })
    var header = h("div", "desktop-header", [
      h("div", "desktop-header-left", [img("header-logo", "idem-logo")]),
      h("div", "desktop-user-panel", [h("div", "desktop-header-user-chip", [
        h("div", "desktop-header-user-avatar", ["S"]),
        h("div", "desktop-header-user-meta", [label("Studio", "desktop-header-username"), label("미리보기", "desktop-header-usersub")]),
      ])]),
    ])
    var tabs = h("div", "z-tabbox z-tabbox-top desktop-tabbox", [
      h("div", "z-tabs", [h("ul", "z-tabs-content", [
        h("li", "z-tab desktop-hometab", [h("a", "z-tab-content", [img("Home16", "idem-tab-img"), h("span", "z-tab-text", ["Home"])])]),
        h("li", "z-tab z-tab-selected", [h("a", "z-tab-content", [h("span", "z-tab-text", [windowTitle(screen)])])]),
      ])]),
      h("div", "z-tabpanels", [h("div", "z-tabpanel desktop-tabpanel", [adWindow(screen)])]),
    ])
    return h("div", "z-borderlayout desktop-layout idem-desktop", [
      h("div", "z-north desktop-north", [h("div", "z-north-body", [header])]),
      h("div", "z-west desktop-left-column", [h("div", "z-west-body", [h("div", "menu-panel", [
        h("div", "z-tree", [h("div", "z-tree-body", [h("table", null, [h("tbody", null, treeRows)])])])])])]),
      h("div", "z-center desktop-center", [h("div", "z-center-body", [tabs])]),
    ])
  }

  // variant x screen kind -> root view
  var VIEWS = {
    full: function (s, list) { return s.login ? h("div", "z-borderlayout login-window idem-login-page", [h("div", "z-center", [h("div", "z-center-body", [loginBox(s)])])]) : desktop(s, list) },
    content: function (s) { return s.login ? h("div", "login-window idem-login-content", [loginBox(s)]) : adWindow(s) },
  }

  // ---------- protocol ----------
  function post(msg) { if (window.parent !== window) window.parent.postMessage(msg, "*") }

  function render(variant, rawScreen, rawScreens) {
    try {
      var screen = parseScreen(rawScreen)
      var screens = (Array.isArray(rawScreens) ? rawScreens : []).filter(function (s) { return s && typeof s === "object" })
        .map(function (s) { return { id: str(s.id), title: str(s.title) } })
      var view = (VIEWS[variant] || VIEWS.full)(screen, screens)
      var root = document.getElementById("root")
      root.replaceChildren(view)
      document.body.className = "idem-variant-" + (VIEWS[variant] ? variant : "full")
      document.title = screen.title || "iDempiere preview"
      post({ type: "studio-rendered", screenId: screen.id })
    } catch (e) {
      post({ type: "studio-error", message: str(e && e.message ? e.message : e) })
    }
  }

  window.addEventListener("message", function (e) {
    if (e.source !== window.parent) return
    var d = e.data
    if (!d || d.type !== "studio-screen" || d.version !== 1) return
    render(d.variant, d.screen, d.screens)
  })

  post({ type: "studio-ready" })
  var q = new URLSearchParams(location.search)
  if (q.has("screen")) {
    var parsed
    try { parsed = JSON.parse(q.get("screen")) } catch (e) { post({ type: "studio-error", message: "screen query is not JSON" }) }
    if (parsed) render(q.get("variant") || "full", parsed, [])
  }
})()
