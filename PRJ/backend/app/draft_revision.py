from .schema import review_screen


PROMPT_VERSION = "revision.v1"
REVALIDATION_VERSIONS = {"checklist.revalidate.v1": PROMPT_VERSION, "checklist.revalidate.v2": "revision.v2"}
CHECKLIST_VERSIONS = {"checklist.v1": PROMPT_VERSION, "checklist.v2": "revision.v2", **REVALIDATION_VERSIONS}


def state(c, project):
    return c.execute(
        """
        SELECT %s > 0 OR EXISTS (
            SELECT 1 FROM studio_proposals WHERE project_id=%s AND job_id IS NOT NULL
        ) AS has_draft, EXISTS (
            SELECT 1 FROM studio_jobs j JOIN studio_proposals p ON p.job_id=j.id
            WHERE j.project_id=%s AND NOT (j.partial ? 'checklist_token') AND (j.kind IN ('revise','repair')
                OR j.base_proposal_id IS NOT NULL OR j.base_version > 0)
        ) AS used
        """,
        (project["current_version"], project["id"], project["id"]),
    ).fetchone()


def unchanged_issues(issues, before, after, diff):
    changed = {change["key"].split(":")[-1] for change in diff if change["key"] != "planning"}
    for key in ("policies", "scenarios", "blocks"):
        def items(snapshot):
            values = ([block for screen in snapshot["screens"] for block in review_screen(screen)["blocks"]]
                      if key == "blocks" else snapshot["planning"][key])
            return {item["id"]: item for item in values}

        old, new = items(before), items(after)
        changed.update(item_id for item_id in old.keys() | new.keys() if old.get(item_id) != new.get(item_id))
    return [issue for issue in issues if issue["target"] not in changed]
