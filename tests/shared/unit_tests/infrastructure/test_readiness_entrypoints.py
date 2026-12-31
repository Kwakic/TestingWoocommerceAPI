"""Protect the workflow CLI and package entry points in fresh interpreters."""

import subprocess
import sys
from unittest.mock import Mock

import pytest

from scripts import verify_application as launcher
from scripts.infrastructure import verify_application as readiness
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.mark.parametrize(
    "entry",
    [
        "scripts/verify_application.py",
        "scripts/infrastructure/verify_application.py",
        "scripts.verify_application",
        "scripts.infrastructure.verify_application",
    ],
)
@pytest.mark.parametrize(
    "arguments,status", [(["--help"], 0), ([], 2), (["image", "--invalid"], 2)]
)
def test_cli_without_project_installation(tmp_path, entry, arguments, status):
    """Files work from another directory. Modules use the checkout as their root."""
    direct = entry.endswith(".py")
    command = [ROOT / entry] if direct else ["-m", entry]
    result = subprocess.run(
        [sys.executable, "-E", "-S", *command, *arguments],
        cwd=tmp_path if direct else ROOT,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == status, result.stderr
    if status == 0:
        assert "Local Docker image to verify without pulling" in result.stdout
        assert not result.stderr
    else:
        assert "usage:" in result.stderr
        assert "Traceback" not in result.stderr


@pytest.mark.parametrize("image", ["wc-pr:local", "wc-candidate:local"])
def test_launcher_forwards_image_to_canonical_verifier(monkeypatch, image):
    """Patch the implementation where the CLI resolves verify(), without Docker."""
    verify = Mock()
    monkeypatch.setattr(readiness, "verify", verify)
    monkeypatch.setattr(sys, "argv", ["scripts/verify_application.py", image])
    assert launcher.main() == 0
    verify.assert_called_once_with(image)


def test_cli_never_swallows_verification_failure(monkeypatch):
    """Failures in verification or teardown must reach the workflow."""
    monkeypatch.setattr(readiness, "verify", Mock(side_effect=RuntimeError("teardown")))
    monkeypatch.setattr(sys, "argv", ["scripts/verify_application.py", "wc-pr:local"])
    with pytest.raises(RuntimeError, match="teardown"):
        launcher.main()


def test_explicit_arguments_and_package_location(monkeypatch, tmp_path):
    """The version manifest belongs to the source checkout, independent of cwd."""
    monkeypatch.chdir(tmp_path)
    assert readiness.ROOT == ROOT
    assert readiness.PACKAGE == ROOT / "docker/dev/application"
    assert (readiness.PACKAGE / "versions.env").is_file()
    verify = Mock()
    monkeypatch.setattr(readiness, "verify", verify)
    assert readiness.main(["wc-local:check"]) == 0
    verify.assert_called_once_with("wc-local:check")
