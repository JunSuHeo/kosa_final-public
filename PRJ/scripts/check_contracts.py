"""Compare the stored Studio contracts to the API and Pydantic models."""

import argparse
import json
from pathlib import Path
import sys

# This script runs with PRJ/backend's locked Python environment.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.api_spec_schema import ApiSpec, ApiSpecError, validate_api_spec
from app.main import app
from app.role_reviews import AgentResult, evidence_items, validate_evidence
from app.schema import Snapshot, validate_snapshot
from pydantic import ValidationError

SPEC = Path(__file__).resolve().parents[1] / "docs/spec"


def verify():
    errors = []
    generated = {
        "openapi.json": app.openapi(),
        "snapshot.schema.json": Snapshot.model_json_schema(),
        "role-review.schema.json": AgentResult.model_json_schema(),
        "api-spec.schema.json": ApiSpec.model_json_schema(),
    }
    for name, expected in generated.items():
        if json.loads((SPEC / name).read_text()) != expected:
            errors.append(f"{name} differs from the generated API/model contract.")
    snapshot = Snapshot.model_validate_json((SPEC / "example-snapshot.json").read_text()).model_dump()
    simulation = Snapshot.model_validate_json((SPEC.parent.parent / "frontend/tests/simulation-fixture.json").read_text()).model_dump()
    if any(issue["severity"] == "blocking" for issue in validate_snapshot(simulation)):
        errors.append("Simulation example has blocking validation errors.")
    review = AgentResult.model_validate_json((SPEC / "example-role-review.json").read_text()).model_dump()
    if any(issue["severity"] == "blocking" for issue in validate_snapshot(snapshot)):
        errors.append("Example snapshot has blocking validation errors.")
    if validate_evidence(review, evidence_items(snapshot)):
        errors.append("Example role review cites evidence the example snapshot does not back.")
    api_spec = ApiSpec.model_validate_json((SPEC / "example-api-spec.json").read_text()).model_dump()
    if any(validate_api_spec(api_spec, snapshot).values()):
        errors.append("Example API spec cites evidence the example snapshot does not back.")
    return errors


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    try:
        errors = verify()
    except (OSError, ValueError, ValidationError, ApiSpecError) as exc:
        print(f"Contract check could not validate the stored files: {exc}", file=sys.stderr)
        return 1
    for error in errors:
        print(error, file=sys.stderr)
    if not errors:
        print("4 generated contracts and 4 examples verified.")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
