"""Catch moved commands before CI tries to start a missing file or module."""

import re

import pytest

from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def test_scripts_have_one_location_per_responsibility():
    """Root-level forwarding scripts make it unclear which file to maintain."""
    scripts = ROOT / "scripts"
    assert not [p.name for p in scripts.iterdir() if p.suffix in {".sh", ".py"}]
    assert not list((ROOT / ".github/portal").glob("*.py"))


def test_workflow_and_action_commands_resolve():
    """Resolve local script references in the checkout and in the unmounted QA image."""
    github = ROOT / ".github"
    files = [*github.glob("workflows/*.yml"), *github.glob("actions/*/action.yml")]
    modules = set()
    paths = set()
    for path in files:
        source = path.read_text(encoding="utf-8")
        modules.update(re.findall(r"\bpython3? -m (scripts\.[\w.]+)", source))
        paths.update(
            re.findall(
                r"(?:^|\s)((?:\.github/)?scripts/[\w./-]+\.(?:py|sh))\b", source, re.M
            )
        )

    assert {
        "scripts.staging.deploy",
        "scripts.staging.upload",
        "scripts.infrastructure.verify_application",
        "scripts.reporting.publisher.publish_reports",
    } <= modules
    assert {
        "scripts/infrastructure/setup.sh",
        "scripts/data/seed_test_products.sh",
        "scripts/data/seed_test_users.sh",
    } <= paths
    for module in modules:
        assert (ROOT / (module.replace(".", "/") + ".py")).is_file(), module
    for script in paths:
        assert (ROOT / script).is_file(), script
