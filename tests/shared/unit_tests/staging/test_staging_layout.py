"""Exercise Staging package boundaries without starting a shop or contacting GitHub."""

import os
import subprocess
import sys

import pytest

from scripts.staging import validation
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def test_probe_location_and_package_root(monkeypatch, tmp_path):
    """The isolated pytest child needs the checkout root even from a different cwd."""
    monkeypatch.chdir(tmp_path)
    assert validation.ROOT == ROOT
    assert (validation.ROOT / "scripts/staging/probe.py").is_file()
    assert not (ROOT / "scripts/staging/allure.py").exists()


@pytest.mark.parametrize(
    "module,option", [("deploy", "--release-api"), ("sanitization", "directory")]
)
def test_staging_cli_arguments(module, option):
    """A missing argument must fail before Docker or a report is accessed."""
    cmd = [sys.executable, "-E", "-S", "-m", f"scripts.staging.{module}"]
    for args, code in [(["--help"], 0), ([], 2)]:
        result = subprocess.run(
            [*cmd, *args], cwd=ROOT, capture_output=True, text=True, timeout=15
        )
        assert result.returncode == code, result.stderr
        assert option in result.stdout + result.stderr


def test_upload_module_rejects_missing_approval(tmp_path):
    """Exercise the actual workflow command with only a private step-output file."""
    output = tmp_path / "output"
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("GITHUB_", "STAGING_", "RUNNER_"))
    }
    env.update(
        GITHUB_ACTIONS="true", GITHUB_OUTPUT=str(output), RUNNER_TEMP=str(tmp_path)
    )
    result = subprocess.run(
        [sys.executable, "-E", "-m", "scripts.staging.upload"],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1, result.stderr
    assert output.read_text().splitlines() == ["status=REJECTED"]
    assert not result.stderr
