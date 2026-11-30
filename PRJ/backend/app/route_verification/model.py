"""Shared types and pure helpers for server-side API route checks."""

from dataclasses import dataclass
from typing import Literal, TypedDict

VERIFIER_VERSION = "routes.v1"


# Repository code is untrusted: exceeding a limit leaves routes unconfirmed instead of stalling the worker.
MAX_STRING = 2_000
MAX_STEPS = 20_000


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


@dataclass(frozen=True)
class Route:
    framework: Literal["spring_mvc", "spring_boot", "fastapi"]
    app: str
    methods: frozenset[str] | None  # None accepts every HTTP method
    path: str
    file: str
    start_line: int
    end_line: int


def unconfirmed(reason: str) -> RouteCheck:
    return {"status": "unconfirmed", "reason": reason, "declarations": [], "any_method": False,
            "config_prefix_excluded": False}


def match_route(method: str, path: str, cited_files: set[str], routes: list[Route]) -> RouteCheck:
    target = normalize_path(path)
    matches = [r for r in routes if target is not None and normalize_path(r.path) == target
               and (r.methods is None or method in r.methods)]
    if not matches:
        return unconfirmed("not_found")
    cited = [r for r in matches if r.file in cited_files]
    if not cited:
        return unconfirmed("uncited_file")
    if len({r.app for r in cited}) > 1:
        return unconfirmed("ambiguous_app")
    places = sorted({(r.file, r.start_line, r.end_line) for r in cited})
    return {
        "status": "confirmed",
        "reason": None,
        "declarations": [{"path": file, "start_line": start, "end_line": end} for file, start, end in places],
        "any_method": any(r.methods is None for r in cited),
        "config_prefix_excluded": cited[0].framework in ("spring_boot", "fastapi"),
    }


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
