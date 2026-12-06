# Nexacro adapter

Renders Studio screen JSON in the look of a Nexacro project (for example `JeongHeon2/Nexacro`, project in `logi80_front/`).
The licensed Nexacro runtime is not used, downloaded or bundled. The adapter is a Studio-written renderer that emits DOM with Nexacro's
class names (`.Button`, `.Grid .head .row .cell`, `.GroupBox .groupboxtitle`, ...) so the target's own xcss, converted to CSS, styles it.

## Build

```bash
build.sh <checked-out-repo-dir> <out-dir>
```

`build.sh` runs `build.py` with `python3 -I` (stdlib only). Output: `index.html`, `renderer.js`, `base.css`, `theme.css`, `site.js`, `assets/`.
All references are relative. The frame makes no network calls and runs under `sandbox="allow-scripts"`.

What the build reads, as untrusted data (no target code runs; XML with a DTD or entity is rejected; paths must stay in the project):

| Source | Used for |
| --- | --- |
| shallowest `*.xprj` (else `*.xadl`) | project directory. No match fails with `no Nexacro project ... found` |
| `typedefinition.xml` Services | `prefix::path` resolution (`xcssrc`, `imagerc`, `theme`, form prefixes) |
| `environment.xml` `themeid` | theme directory, its `theme.xcss` and `theme://images/...` |
| `*.xadl` | MainFrame size, VFrameSet/HFrameSet/FrameSet tree and `separatesize`, `<Style url>` files in order |
| non-work ChildFrame forms (`Form_Top`, `Form_Left`) | static components at their design coordinates. The work frame is the last ChildFrame |
| all `*.xfdl` (up to 600) | most used `cssclass` per component type, for example `Button` to `btn_normal` |
| images | only those referenced by kept rules or frame forms. Copied as `assets/<sha256-16>.<ext>` after an extension and magic-byte check (4 MB each, 24 MB total) |

`build.py <repo> <out> --reference=<form.xfdl>` also embeds one target form. Open `index.html?reference=1` to compare the
converter's static rendering of a real form with the Studio rendering. `build.sh` never passes it.

## xcss conversion

Selectors are kept only when they start with a rendered component or frame class and every descendant part is one the renderer emits
(`head`, `body`, `row`, `cell`, `groupboxcontents`, `groupboxtitle`, `comboedit`, `calendaredit`, `dropbutton`, `menuitem`, `tabbuttonitem`, `tabpage`).
`[status=mouseover]` becomes `:hover`, `[status=focused]` becomes `:focus-within`, `[userstatus=pushed]` becomes `:active`, and other states become `[data-status~=...]` or `[data-userstatus~=...]`.

| Kept | CSS |
| --- | --- |
| `background`, `color`, `font`, `cursor`, `opacity`, `box-shadow`, `border-radius`, `letter-spacing`, `word-spacing` | same name. `url()` is rewritten to a copied asset, or `none` |
| `-nexa-border` | `border`. A comma list becomes `border-top/right/bottom/left` |
| `-nexa-padding`, `-nexa-text-align`, `-nexa-text-decoration` | `padding`, `text-align`, `text-decoration` |
| `-nexa-vertical-align` | `justify-content` (components are column flex boxes) |
| `-nexa-icon` | `--nexa-icon`, drawn by drop buttons and check boxes |

Dropped: `-nexa-text-padding`, `-nexa-word-wrap`, `-nexa-edge`, `-nexa-icon-position`, unknown properties, and values containing `; { } < > \\`, comments, `expression` or `@import`.
The same table converts inline style attributes in xfdl (`textAlign`, `borderRadius`, `boxShadow`, ...).

## Block mapping

| Studio block | Nexacro rendering |
| --- | --- |
| first `heading` in `header` | title Static, content as subtitle |
| `actions` | Button row at the top right, dominant Button class |
| `filters` | GroupBox search area of label Static + Edit / Combo (`select`) / Calendar (`date`) / MaskEdit (`number`) / TextArea / CheckBox |
| `table` | Grid with head band, body rows, `column_widths` as proportional tracks, at least 10 body rows |
| `detail` | right GroupBox panel |
| `stat`, `text`, `list`, `card` | Static boxes, GroupBox for `card` |
| `navigation` | top Menu items. The left frame's largest Grid lists `screens` and posts `studio-navigate` |

`variant: "full"` draws the MainFrame with the target's top and left frames. `"content"` draws only the work form.
Login-like screens (title contains 로그인/login or a password input) render without the frame.

## Check

```bash
PLAYWRIGHT=<path>/node_modules/playwright/index.mjs node test/check.mjs <out-dir> <shots-dir> [reference-out-dir]
```

The check serves the output on its own origin with the runtime CSP, embeds it in a sandboxed iframe from another origin, posts every screen in
`test/screens.json` in both variants, and fails on a missing `studio-ready` or `studio-rendered`, any console error or warning, or any outside request.
It also checks navigation, a malformed screen (`studio-error`) and the `?variant=&screen=` screenshot mode.

## Limits

- No Nexacro runtime and no target scripts. Datasets, transactions and `bind:`/`expr:` cells stay empty.
- Component visuals are approximate: no scrollbars, popups, tree grids, charts (`BasicChart` is skipped) or title bars.
- Fonts named by the target (Gulim and others) are not bundled. The browser falls back to installed fonts.
- The work form layout is Studio's own flow layout in the target's style, not the target's absolute coordinates.
