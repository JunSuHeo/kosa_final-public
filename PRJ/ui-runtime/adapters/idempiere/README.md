# iDempiere adapter

Renders Studio screen JSON in the look of iDempiere's ZK web UI. It does not run ZK or Java.
`build.sh` reads the theme CSS and images out of an iDempiere checkout, and a vanilla JS
renderer emits ZK-like DOM (`z-borderlayout`, `z-tabbox`, `z-grid`, `z-textbox`,
`z-combobox`, `z-toolbarbutton`, `z-groupbox`, ...) that the extracted theme styles.

## Build

```sh
build.sh <checked-out-repo-dir> <out-dir>
```

- Finds `org.idempiere.zk.*.theme/src/web/theme/<name>/css/theme.css.dsp` and prefers the
  `breeze` bundle and the `default` theme. It exits 1 when no theme is found.
- Inlines `<c:include page=...>` fragments in order. Strips `<%@ %>`, `<%-- --%>` and other
  `<c:...>` tags.
- Resolves `${c:encodeURL('~./theme/<name>/...')}` to a copied asset and
  `${u:sysConfig("KEY", "default")}` to its default. Any other `${...}` expression drops the
  declaration it sits in, and the build log lists each one.
- Rewrites `url()` relative to `css/theme.css.dsp` (includes are server-side). It keeps theme-local
  images and `data:image`, drops absolute or missing URLs with their declaration, and drops `@import`.
- Copies only the images the CSS or the renderer references. Paths must resolve inside the theme
  directory, so symlinks and `..` cannot reach other files.
- Writes `index.html`, `theme.css`, `zk-base.css`, `runtime.js`, `assets.js` and `images/`.
  The output has no source maps, absolute URLs, inline scripts or runtime network.

Nothing from the target repo runs. The build uses only Node's standard library.

## Runtime

Protocol v1. The frame posts `studio-ready`, then `studio-rendered` or `studio-error` for each
`{type: "studio-screen", version: 1, variant, screen, screens}` message, and `studio-navigate`
when a menu item or a block with `target_screen_id` is clicked. `?variant=&screen=<JSON>` renders
without a message.

| Studio | iDempiere |
| --- | --- |
| `variant: "full"` | Desktop: header with logo, west menu tree of `screens`, center tabbox (Home + active window) |
| `variant: "content"` | The AD window only |
| login-like screen (title has 로그인/login, or a password input) | iDempiere login box (`login-box-*`), no desktop |
| `header` heading | Breadcrumb, desktop tab title and description line |
| `actions` buttons | AD toolbar. 조회/신규/저장/삭제/엑셀/인쇄/새로고침/복사/도움말 map to theme icons (`Find24`, `New24`, ...); others are text buttons |
| `filters` | "검색" groupbox with a label/field form, `filter_columns` pairs per row |
| `table` | `z-grid adtab-grid` with row indicator, first row highlighted, `column_widths` in px |
| `input` / `stat` / `text` / `list` / `heading` | Form grid rows: editor by `presentation.control` or label, read-only field, label, listbox, group row |
| `detail` | Detail pane tab below the grid (`panels: "horizontal"` puts it beside) |

## Check

```sh
PLAYWRIGHT_MODULE=/path/to/playwright/index.mjs node check.mjs <out-dir> <shots-dir> [screens.json]
```

It serves the output with the production CSP from one origin, loads it in an
`iframe sandbox="allow-scripts"` from another, posts every screen in `fixtures/screens.json` in both
variants, clicks a navigation target and loads the query-parameter entry. It exits non-zero on any
console error or a screen without `studio-rendered`.

## Limits

- No ZK runtime. `zk-base.css` approximates ZK's own widget CSS, which ships in the ZK jar and is
  not in the repo. ZK font icons (`z-icon-*`) have no font, so the renderer uses the theme's PNG icons.
- Real AD windows come from the application dictionary in the database. The repo has no
  screen-specific layout, so field placement follows Studio's regions, not a real window.
- DSP variables such as `${fontSizeM}` are defined at runtime and are dropped.
