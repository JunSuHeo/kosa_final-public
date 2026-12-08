import json
from pathlib import Path
import shutil
import subprocess

import pytest

from app.simulation_recovery import repair
from test_simulation_recovery import draft


def test_recovered_scenario_runs_in_frontend_engine():
    node = shutil.which("node")
    if not node:
        pytest.skip("Node 22 이상이 필요합니다.")
    major = int(subprocess.check_output([node, "--version"], text=True).strip().lstrip("v").split(".")[0])
    if major < 22:
        pytest.skip("Node 22 이상이 필요합니다.")
    snapshot, _ = repair(draft())
    script = Path(__file__).resolve().parents[2] / "frontend/tests/recovery-engine.mjs"
    subprocess.run([node, "--experimental-strip-types", str(script)], input=json.dumps(snapshot),
                   text=True, check=True, timeout=30)
