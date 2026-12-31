"""Guard the Bash callers used by local setup and the WooCommerce action."""

import pytest
import yaml

from tests.shared.unit_tests.infrastructure.shell import run_bash
from tests.shared.unit_tests.paths import ROOT

from .seeding import SEEDS, seed_checkout

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.mark.parametrize("name", SEEDS)
def test_launcher_preserves_caller_and_failure(tmp_path, name):
    """Call from outside the checkout to catch accidental changes of directory."""
    root = seed_checkout(tmp_path)
    (root / "scripts/data" / name).write_text(
        'printf "<%s>" "$@"\ncat\necho diagnostic >&2\ntouch invoked\nexit 7\n',
        newline="\n",
    )
    result = run_bash(
        tmp_path,
        "-c",
        'exec "$BASH" "$1" "a b" "" "*"',
        "bash",
        (root / "scripts" / name).as_posix(),
        stdin="payload\n",
    )
    assert result.returncode == 7, result.stderr
    assert result.stdout == "<a b><><*>payload\n"
    assert result.stderr == "diagnostic\n"
    assert (tmp_path / "invoked").exists()


@pytest.mark.parametrize("name", SEEDS)
def test_seed_syntax_and_line_endings(tmp_path, name):
    root = seed_checkout(tmp_path)
    for folder in ("scripts", "scripts/data"):
        path = f"{folder}/{name}"
        assert b"\r" not in (root / path).read_bytes()
        result = run_bash(root, "-n", path)
        assert result.returncode == 0, result.stderr


def test_setup_action_seeds_products_before_optional_profiles():
    """Only UI jobs should need the persistent customers' credentials."""

    def load(path):
        return yaml.load(
            (ROOT / ".github" / path).read_text(encoding="utf-8"),
            Loader=yaml.BaseLoader,
        )

    steps = load("actions/setup-woocommerce/action.yml")["runs"]["steps"]
    products, customers = [
        step for step in steps if "bash scripts/seed_test_" in step.get("run", "")
    ]
    assert products["run"].strip() == "bash scripts/seed_test_products.sh"
    assert "if" not in products
    assert "bash scripts/seed_test_users.sh" in customers["run"]
    assert customers["if"] == "inputs.seed_ui_users == 'true'"
    runner = load("workflows/reusable-test-runner.yml")
    assert (
        runner["on"]["workflow_call"]["inputs"]["seed_ui_users"]["default"] == "false"
    )
    ui = load("workflows/ui.yml")
    assert any(
        job.get("with", {}).get("seed_ui_users") == "true"
        for job in ui["jobs"].values()
    )
