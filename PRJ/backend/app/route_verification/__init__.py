import logging
from typing import Callable

from .fastapi import extract_fastapi
from .model import (
    VERIFIER_VERSION, Route, RouteCheck, final_decision, match_route, normalize_path, path_variables,
)
from .spring_boot import extract_spring_boot
from .spring_mvc import extract_spring_mvc

log = logging.getLogger(__name__)
Extractor = Callable[[dict[str, str]], list[Route]]
EXTRACTORS: tuple[Extractor, ...] = (
    extract_spring_mvc, extract_spring_boot, extract_fastapi,
)


def verify_routes(spec: dict, source_context: dict, files: dict[str, str]) -> dict[str, RouteCheck]:
    """Check existing APIs against static declarations. Never runs code or calls other services."""
    routes: list[Route] = []
    for extract in EXTRACTORS:
        try:
            routes.extend(extract(files))
        except Exception as exc:
            # One framework must not hide another. Never log code or exception text.
            log.warning("route_extractor_failed name=%s type=%s", extract.__name__, type(exc).__name__)
    evidence = {item["id"]: item["path"] for item in source_context["evidence"]}
    checks = {}
    for endpoint in spec["endpoints"]:
        if endpoint["action"] == "create":
            continue
        target = endpoint["current"] if endpoint["action"] == "modify" else endpoint
        cited = {evidence[item["evidence_id"]] for item in endpoint["evidence"] if item["evidence_id"] in evidence}
        checks[endpoint["id"]] = match_route(target["method"], target["path"], cited, routes)
    return checks


__all__ = ["EXTRACTORS", "VERIFIER_VERSION", "RouteCheck", "final_decision", "normalize_path", "path_variables",
           "verify_routes"]
