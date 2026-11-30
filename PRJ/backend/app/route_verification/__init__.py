from .model import VERIFIER_VERSION, RouteCheck, final_decision, normalize_path, path_variables


def verify_routes(spec: dict, source_context: dict, files: dict[str, str]) -> dict[str, RouteCheck]:
    """Stage 2: no framework is supported yet, so every existing API stays unconfirmed."""
    return {
        endpoint["id"]: {
            "status": "unconfirmed",
            "reason": "unsupported_framework",
            "declarations": [],
            "any_method": False,
            "config_prefix_excluded": False,
        }
        for endpoint in spec["endpoints"]
        if endpoint["action"] in ("reuse", "modify")
    }


__all__ = ["VERIFIER_VERSION", "RouteCheck", "final_decision", "normalize_path", "path_variables", "verify_routes"]
