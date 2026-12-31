"""Verify the analysis commands from a fresh interpreter, without a shop."""

import subprocess
import sys

import pytest

from scripts.analysis import compare_selection as selection
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def run_cli(*args):
    """Run from the checkout with no inherited PYTHONPATH or cached imports."""
    return subprocess.run(
        [sys.executable, "-E", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=90,
    )


@pytest.mark.parametrize(
    "tool,option",
    [
        ("compare_selection", "--details"),
        ("compare_staging_rehearsals", "second_export"),
    ],
)
def test_help(tool, option):
    """Check the documented module arguments in a clean interpreter."""
    result = run_cli("-m", f"scripts.analysis.{tool}", "--help")
    assert result.returncode == 0, result.stderr
    assert option in result.stdout


@pytest.mark.parametrize("tool", ["compare_selection", "compare_staging_rehearsals"])
def test_usage_error_reaches_caller(tool):
    """Preserve argparse's nonzero exit status."""
    result = run_cli("-m", f"scripts.analysis.{tool}", "--unsupported")
    assert result.returncode == 2
    assert "usage:" in result.stderr


def test_rehearsal_failure_is_private_and_nonzero(tmp_path):
    """Pass distinct missing paths and ensure the command never discloses them."""
    inputs = [str(tmp_path / f"private-{i}") for i in range(5)]
    result = run_cli("-m", "scripts.analysis.compare_staging_rehearsals", *inputs)
    assert result.returncode == 1
    assert result.stdout.strip() == (
        "Rehearsal comparison failed. Check evidence, approval and history IDs."
    )
    assert not result.stderr


def test_missing_workflows_stop_selection(monkeypatch, tmp_path, capsys):
    """Selection requires a repository-root working directory before collection."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["compare_selection"])
    assert selection.main() == 2
    assert "Unsupported workflow inputs" in capsys.readouterr().out
