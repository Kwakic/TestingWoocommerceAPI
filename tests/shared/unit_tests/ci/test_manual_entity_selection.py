"""Check the manual CI form and entity selection without a WooCommerce stack."""

import json
from pathlib import Path
import shlex
import subprocess
import sys

import pytest
import yaml

from EcommerceAPI.plugins.entities import build_entity_matrix
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def generate(*args):
    return subprocess.run(
        [sys.executable, ".github/scripts/ci/generate_matrix.py", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_form_offers_all_registered_entities():
    workflow = ROOT / ".github/workflows/manual-entity-tests.yml"
    form = yaml.load(workflow.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    choices = form["on"]["workflow_dispatch"]["inputs"]["entity"]["options"]
    entities = [entry["entity"] for entry in build_entity_matrix()["include"]]
    assert sorted(choices) == sorted(["all", *entities])


def test_manual_dispatch_targets_this_test_module():
    """Keep the direct pytest command working when the unit suite is reorganized."""
    workflow = ROOT / ".github/workflows/manual-entity-tests.yml"
    steps = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]["select"][
        "steps"
    ]
    target = Path(__file__).resolve().relative_to(ROOT).as_posix()
    commands = [
        shlex.split(line)
        for step in steps
        for line in step.get("run", "").splitlines()
        if "pytest" in line
    ]
    assert any(
        cmd[:3] == ["python", "-m", "pytest"] and target in cmd for cmd in commands
    )


@pytest.mark.parametrize("args", [(), ("--entity", "all")], ids=["default", "all"])
def test_all_preserves_the_existing_matrix(args):
    result = generate(*args)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == build_entity_matrix()


@pytest.mark.parametrize(
    "entry", build_entity_matrix()["include"], ids=lambda entry: entry["entity"]
)
def test_one_entity_keeps_its_registry_metadata(entry):
    result = generate("--entity", entry["entity"])
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {"include": [entry]}


def test_unregistered_entity_fails_without_a_matrix():
    result = generate("--entity", "shared")
    assert result.returncode != 0
    assert "invalid choice" in result.stderr
    assert result.stdout == ""
