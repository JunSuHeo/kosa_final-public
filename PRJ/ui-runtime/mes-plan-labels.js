// Compatibility for immutable MES previews built before table/caption label bindings.
(() => {
  const bindings = {
    "ProductionPlanBoardPage.tsx": ["production-plan.board.remark-header", '[data-help="production-plan-table"] thead th'],
    "ProductionPlanEntryPage.tsx": ["production-plan.entry.remark-header", "thead th"],
    "ProductionPlanViewPage.tsx": ["production-plan.view.remark-caption", "td:has(+ td input[readonly])"],
  };
  let active;
  let changed;
  let appliedLabel;
  const bridged = new WeakSet();
  let observer;
  function apply() {
    const showing = active && window.__studioPlannedPath === active.path;
    if (changed && (!showing || !changed.isConnected || changed.data.trim() !== active.label)) {
      if (changed.isConnected && changed.data === appliedLabel) changed.data = "비고";
      changed = null;
    }
    if (!showing || changed) return;
    const cells = [...document.querySelectorAll(active.selector)].filter(cell =>
      !cell.closest('[role="dialog"]') && cell.textContent.trim() === "비고");
    if (cells.length !== 1) return;
    changed = [...cells[0].childNodes].find(node => node.nodeType === Node.TEXT_NODE && node.data.trim() === "비고");
    if (changed) {
      appliedLabel = active.label;
      changed.data = appliedLabel;
    }
  }
  window.addEventListener("message", event => {
    if (event.source !== parent || event.data?.type !== "studio-screen" || event.data.version !== 2) return;
    active = null;
    const screen = event.data.screen;
    const entry = window.__studioCatalog?.screens.find(item => item.id === screen?.source_screen_id && item.kind === "page");
    const file = entry?.path.split("/").pop();
    const binding = bindings[file];
    if (binding && entry.path === "mes_fe/src/app/pages/production/plan/" + file) {
      const [id, selector] = binding;
      const change = screen.native_changes?.find(item => item.element_id === id && item.operation === "label");
      if (change?.label?.trim() && !entry.elements.some(element => element.id === id)) {
        // Both handlers use the same in-frame catalog. Let the original renderer
        // validate the complete message and handle its JSX text bindings.
        entry.elements.push({id, label: "비고", operations: ["label"]});
        bridged.add(entry);
      }
      if (change?.label?.trim() && bridged.has(entry)) {
        active = {path: entry.path.slice("mes_fe/src/".length), selector, label: change.label};
      }
    }
    if (active && !observer) {
      observer = new MutationObserver(apply);
      observer.observe(document.body, {childList: true, characterData: true, subtree: true});
    }
    queueMicrotask(apply);
  }, true);
})();
