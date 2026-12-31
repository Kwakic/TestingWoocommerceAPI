"""Protect the Bash interfaces used by Make, GitHub Actions and developers."""

import pytest

from .shell import SCRIPTS, checkout, run_bash

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.mark.parametrize("name", SCRIPTS)
def test_launcher_preserves_process_contract(tmp_path, name):
    """Prove that forwarding preserves empty arguments, streams, cwd and failure."""
    root = checkout(tmp_path)
    implementation = root / "scripts/infrastructure" / name
    implementation.write_text(
        'printf "<%s>" "$@"\ncat\necho diagnostic >&2\ntouch invoked\nexit 7\n',
        newline="\n",
    )
    # Git Bash can expand a wildcard on startup before the launcher sees it.
    # Supply the literal argument inside Bash, as Make does.
    result = run_bash(
        root,
        "-c",
        'exec "$BASH" "$1" "a b" "" "*"',
        "bash",
        (root / "scripts" / name).as_posix(),
        stdin="payload\n",
    )
    assert result.returncode == 7, result.stderr
    assert result.stdout == "<a b><><*>payload\n"
    assert result.stderr == "diagnostic\n"
    assert (root / "invoked").exists()


@pytest.mark.parametrize("name", SCRIPTS)
def test_bash_syntax_and_line_endings(tmp_path, name):
    """Parse each file separately because bash -n only parses its first script."""
    root = checkout(tmp_path)
    for folder in ("scripts", "scripts/infrastructure"):
        path = f"{folder}/{name}"
        assert b"\r" not in (root / path).read_bytes()
        result = run_bash(root, "-n", path)
        assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    "path", ["scripts/setup.sh", "scripts/infrastructure/setup.sh"]
)
def test_setup_sources_checkout_manifest_before_provisioning(tmp_path, path):
    """Stop at a synthetic version manifest before contacting WordPress."""
    root = checkout(tmp_path)
    manifest = root / "docker/dev/application/versions.env"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("echo manifest >&2\nexit 23\n", newline="\n")
    result = run_bash(root, path)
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
        "bash scripts/setup.sh | bash scripts/write_env_credentials.sh",
    )
    assert result.returncode == expected, result.stderr
    assert result.stdout == "synthetic\n"
