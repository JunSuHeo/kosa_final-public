"""Shared types and pure helpers for server-side API route checks."""

from typing import Literal, TypedDict

VERIFIER_VERSION = "routes.v0"


class Declaration(TypedDict):
    path: str
    start_line: int
    end_line: int


class RouteCheck(TypedDict):
    status: Literal["confirmed", "unconfirmed"]
    reason: str | None
    declarations: list[Declaration]
    any_method: bool
    config_prefix_excluded: bool


def _variables(path: str) -> list[str] | None:
    """Return variable names in order, or None for unbalanced braces."""
    names, depth, start = [], 0, 0
    for index, char in enumerate(path):
        if char == "{":
            if depth == 0:
                start = index + 1
            depth += 1
        elif char == "}":
            if depth == 0:
                return None
            depth -= 1
            if depth == 0:
                names.append(path[start:index].split(":", 1)[0].strip())
    return None if depth else names


def path_variables(path: str) -> list[str] | None:
    return _variables(path)


def normalize_path(path: str) -> str | None:
    """Replace each path variable with {}; None when the path cannot be compared."""
    if _variables(path) is None:
        return None
    out, depth = [], 0
    for char in path:
        if char == "{":
            if depth == 0:
                out.append("{}")
            depth += 1
        elif char == "}":
            depth -= 1
        elif depth == 0:
            if char in "*?":
                return None
            out.append(char)
    return "".join(out)


def final_decision(spec: dict, checks: dict[str, RouteCheck]) -> dict[str, str]:
    """Server's final decision; the AI result is never modified."""
    if spec["decision"] == "none":
        for endpoint in spec["endpoints"]:
            if endpoint["action"] == "reuse" and checks.get(endpoint["id"], {}).get("status") != "confirmed":
                return {
                    "decision": "undetermined",
                    "reason": "기존 API로 추정한 항목의 경로를 확인하지 못해 API 변경 여부를 판단할 수 없습니다.",
                }
    return {"decision": spec["decision"], "reason": spec["decision_reason"]}
