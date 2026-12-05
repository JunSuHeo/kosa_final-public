import type { CSSProperties, ReactNode } from "react";
import type { Block, DesignProfile, Screen } from "./types";

export const isBusinessScreen = (screen: Screen) =>
  screen.layout === "workspace" || screen.layout === "master_detail";

const fonts = { system: '"Noto Sans KR", system-ui, sans-serif', sans: 'Arial, "Noto Sans KR", sans-serif', serif: "Georgia, serif", mono: "monospace" };

export function designStyle(profile?: DesignProfile, screen?: Screen): CSSProperties | undefined {
  const style: Record<string, string | number | undefined> = profile ? {
    "--wire-primary": profile.primary,
    "--wire-bg": profile.background,
    "--wire-surface": profile.surface,
    "--wire-text": profile.text,
    "--wire-gap": `${profile.spacing}px`,
    "--wire-radius": `${profile.radius}px`,
    fontFamily: fonts[profile.font],
  } : {};
  for (const [name, value] of Object.entries(screen?.presentation?.style || {})) {
    if (value == null) continue;
    if (name === "font") style.fontFamily = fonts[value as keyof typeof fonts];
    else style[`--wire-${{ background: "bg", spacing: "gap" }[name] || name.replaceAll("_", "-")}`] = typeof value === "number" ? `${value}px` : value;
  }
  if (screen?.presentation?.filter_columns) style["--wire-filter-columns"] = screen.presentation.filter_columns;
  return Object.keys(style).length ? style as CSSProperties : undefined;
}

export function blockRegion(block: Block) {
  if (block.region && block.region !== "content") return block.region;
  return block.type === "navigation" ? "navigation"
    : block.type === "heading" ? "header"
      : block.type === "button" ? "actions" : "content";
}

// Both renderers supply their own controls; policy execution stays in simulation.ts.
export function BusinessFrame({ screen, renderBlock }: {
  screen: Screen;
  renderBlock: (block: Block) => ReactNode;
}) {
  const area = (name: string) => screen.blocks.filter((b) => blockRegion(b) === name);
  const render = (name: string) => area(name).map((b) => (
    <div key={b.id} className={`business-block business-block-${b.type} emphasis-${b.presentation?.emphasis || "primary"}`} style={b.presentation?.width ? { width: b.presentation.width, maxWidth: "100%" } : undefined}>{renderBlock(b)}</div>
  ));
  const presentation = screen.presentation;
  const shell = presentation ? presentation.shell || "plain" : "sidebar";
  return (
    <div className={`business-frame ${screen.layout === "master_detail" ? "business-split" : ""} ${presentation ? `source-ui source-shell-${shell} panels-${presentation.panels || "vertical"}` : ""}`} data-source-screen={screen.source_screen_id || undefined}>
      <div className="business-appbar"><strong>업무 화면</strong><span>화면 구성 시안</span></div>
      {(!presentation || shell === "sidebar") && <aside className="business-sidebar" aria-label="시안 업무 메뉴">
        <span className="business-section-label">업무 메뉴</span>
        {area("navigation").length ? render("navigation") : <div className="business-current-menu">{screen.title}</div>}
      </aside>}
      <div className="business-workspace">
        {(!presentation || presentation.tabs === true) && <div className="business-tabs"><span aria-current="page">{screen.title}</span></div>}
        <div className="business-body">
          <div className="business-heading">{area("header").length ? render("header") : <h2>{screen.title}</h2>}</div>
          {(area("filters").length > 0 || area("actions").length > 0) && (
            <div className="business-search-panel">
              {area("filters").length > 0 && <div><div className="business-section-label">조회 조건</div><div className="business-filters">{render("filters")}</div></div>}
              {area("actions").length > 0 && <div className="business-actions">{render("actions")}</div>}
            </div>
          )}
          <div className="business-panels">
            <div className="business-main-panel">{render("content")}</div>
            {area("detail").length > 0 && <div className="business-detail-panel">{render("detail")}</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
