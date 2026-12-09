"""Label bindings for the MES production plan pages and their published previews."""

PLAN_DIR = "mes_fe/src/app/pages/production/plan/"
PLAN_PAGES = [PLAN_DIR + f"ProductionPlan{name}Page.tsx" for name in ("Board", "Entry", "View", "Update")]
EXTRA_LABELS = dict(zip(PLAN_PAGES, (
    "production-plan.board.remark-header", "production-plan.entry.remark-header",
    "production-plan.view.remark-caption", None,
), strict=True))

# Both immutable MES bundles distributed in infra/native-ui-bundles.tgz use these
# same table headers and read-only caption. Their JSX text labels already work.
PUBLISHED_BUNDLES = {
    "265bc142e3050f584273b79c4d4856aca92ca1e0ad119d344e1bae7811ce3b45",
    "3647ded709e1eff0f28c761d402c8b126d1f1965e546c7e9f389d23908255f2b",
}


def published_catalog(catalog, bundle_hash):
    if bundle_hash not in PUBLISHED_BUNDLES:
        return catalog
    screens = []
    for screen in catalog["screens"]:
        element = EXTRA_LABELS.get(screen["path"])
        if element and screen["kind"] == "page" and not screen.get("source_only"):
            screen = {**screen, "elements": [*screen["elements"], {"id": element, "label": "비고", "operations": ["label"]}]}
        screens.append(screen)
    return {**catalog, "screens": screens}


def rename_decisions(screens, label):
    pages = {screen["path"]: screen for screen in screens if screen.get("kind") == "page" and not screen.get("source_only")}
    decisions = []
    for path in PLAN_PAGES:
        source = pages.get(path)
        if not source:
            return []
        changes = [{"element_id": e["id"], "operation": "label", "label": label} for e in source["elements"]
                   if e["label"] == "비고" and "label" in e["operations"]]
        extra = EXTRA_LABELS[path]
        if extra and not any(change["element_id"] == extra for change in changes):
            return []
        if path in (PLAN_PAGES[1], PLAN_PAGES[3]) and not any(change["element_id"] != extra for change in changes):
            return []
        decisions.append({"kind": "existing", "source_screen_id": source["id"], "native_changes": changes})
    return decisions
