"""Exercise the real credential writer with synthetic input in a private checkout."""

import pytest

from .shell import checkout, run_bash

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.mark.parametrize(
    "path",
    [
        "scripts/write_env_credentials.sh",
        "scripts/infrastructure/write_env_credentials.sh",
    ],
)
def test_updates_only_docker_credentials(tmp_path, path):
    """Update an existing key and add missing keys without sourcing input."""
    root = checkout(tmp_path)
    dotenv = root / ".env"
    dotenv.write_text("OTHER=keep\nWC_KEY=old\n", newline="\n")
    wamp = root / ".env.wamp"
    wamp.write_bytes(b"WC_KEY=wamp\n")
    values = (
        "WC_KEY=dummy-key\nWC_SECRET=dummy-secret\nWP_ADMIN_APP_PASSWORD=dummy value\n"
    )
    result = run_bash(root, path, stdin="OTHER=replace\nUNKNOWN=ignored\n" + values)
    assert result.returncode == 0, result.stderr
    assert not result.stdout
    assert "dummy" not in result.stderr
    assert dotenv.read_text() == "OTHER=keep\n" + values
    assert wamp.read_bytes() == b"WC_KEY=wamp\n"


@pytest.mark.parametrize(
    "exists,values", [(False, "WC_KEY=dummy\n"), (True, ""), (True, "OTHER=ignored\n")]
)
def test_unusable_input_leaves_checkout_untouched(tmp_path, exists, values):
    root = checkout(tmp_path)
    dotenv = root / ".env"
    if exists:
        dotenv.write_bytes(b"OTHER=keep\n")
    result = run_bash(root, "scripts/write_env_credentials.sh", stdin=values)
    assert result.returncode == 1
    assert not result.stdout
    assert result.stderr and "dummy" not in result.stderr
    assert dotenv.exists() == exists
    if exists:
        assert dotenv.read_bytes() == b"OTHER=keep\n"
