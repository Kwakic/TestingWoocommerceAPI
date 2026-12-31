"""Protect the Bash interfaces used by Make, GitHub Actions and developers."""

import pytest

from .shell import SCRIPTS, checkout, run_bash

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.mark.parametrize("name", SCRIPTS)
def test_bash_syntax_and_line_endings(tmp_path, name):
    """Check each executable script in a checkout with spaces in its path."""
    root = checkout(tmp_path)
    path = f"scripts/infrastructure/{name}"
    assert b"\r" not in (root / path).read_bytes()
    result = run_bash(root, "-n", path)
    assert result.returncode == 0, result.stderr


def test_setup_sources_checkout_manifest_before_provisioning(tmp_path):
    """Stop at a synthetic version manifest before contacting WordPress."""
    root = checkout(tmp_path)
    manifest = root / "docker/dev/application/versions.env"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("echo manifest >&2\nexit 23\n", newline="\n")
    result = run_bash(root, "scripts/infrastructure/setup.sh")
    assert result.returncode == 23, result.stderr
    assert result.stdout == ""
    assert result.stderr == "manifest\n"


@pytest.mark.parametrize(
    "producer,writer,expected", [(7, 0, 7), (0, 8, 8), (7, 8, 8), (0, 0, 0)]
)
def test_setup_pipeline(tmp_path, producer, writer, expected):
    """Model the Make pipeline, including Bash's rightmost failing exit status."""
    root = checkout(tmp_path)
    folder = root / "scripts/infrastructure"
    (folder / "setup.sh").write_text(f"echo synthetic\nexit {producer}\n", newline="\n")
    (folder / "write_env_credentials.sh").write_text(
        f"cat\nexit {writer}\n", newline="\n"
    )
    result = run_bash(
        root,
        "-o",
        "pipefail",
        "-c",
        "bash scripts/infrastructure/setup.sh | bash scripts/infrastructure/write_env_credentials.sh",
    )
    assert result.returncode == expected, result.stderr
    assert result.stdout == "synthetic\n"
