// Loaded only for changed-grid previews on a pinned MES screen.
(() => {
  let columns = [];
  let sourcePath;
  const normalize = label => label.replace(/\s/g, "");
  // Source headers carry a unit ("재고량(m)"); a plan column may name the same column without it.
  const base = name => name.replace(/\([^()]*\)$/, "");

  function apply() {
    if (!columns.length || !sourcePath?.endsWith("/" + window.__studioPlannedPath)) return;
    let table;
    if (sourcePath.endsWith("/ProductionPlanBoardPage.tsx")) {
      table = document.querySelector('[data-help="production-plan-table"] table');
    } else if (sourcePath.endsWith("/ProductionPlanEntryPage.tsx")) {
      table = [...document.querySelectorAll("table")].find(candidate =>
        !candidate.closest('[data-help="production-plan-table"]') &&
        [...(candidate.tHead?.rows[0]?.cells ?? [])].some(cell => normalize(cell.textContent) === "생산계획일"));
    }
    const header = table?.tHead?.rows[0];
    if (!header) return;
    const names = new Set([...header.cells].map(cell => normalize(cell.textContent)));
    const bases = new Set([...names].map(base));
    for (const label of columns) {
      const name = normalize(label);
      if (!name || names.has(name) || bases.has(base(name))) continue;
      const cell = document.createElement("th");
      cell.className = header.lastElementChild?.className || "";
      cell.textContent = label;
      cell.dataset.studioPreviewColumn = "";
      header.append(cell);
      names.add(name);
      bases.add(base(name));
    }
    const added = header.querySelectorAll("[data-studio-preview-column]").length;
    if (!added) return;
    for (const body of table.tBodies) {
      for (const row of body.rows) {
        if (row.cells.length === 1 && row.cells[0].hasAttribute("colspan")) {
          if (row.cells[0].colSpan !== header.cells.length) row.cells[0].colSpan = header.cells.length;
        } else if (row.cells.length === header.cells.length - added) {
          const className = row.lastElementChild?.className || "";
          for (let i = 0; i < added; i++) row.insertCell().className = className;
        }
      }
    }
  }

  window.addEventListener("message", event => {
    if (event.source !== parent || event.data?.type !== "studio-screen" || event.data.version !== 2) return;
    const screen = event.data.screen;
    sourcePath = window.__studioCatalog?.screens?.find(entry => entry.id === screen?.source_screen_id)?.path;
    const table = screen?.blocks?.find(block => block.id === screen.grid_preview_block_id && block.type === "table");
    columns = table?.columns?.filter(label => typeof label === "string") ?? [];
    apply();
  });
  new MutationObserver(apply).observe(document.body, { childList: true, subtree: true });
})();
