"""Catch moved commands before CI tries to start a missing file or module."""

import re

import pytest

from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def test_scripts_have_one_location_per_responsibility():
    """Root-level forwarding scripts make it unclear which file to maintain."""
    scripts = ROOT / "scripts"
    assert not [p.name for p in scripts.iterdir() if p.suffix in {".sh", ".py"}]
    assert not list((ROOT / ".github/scripts").glob("*.py"))
    assert not list((ROOT / ".github/portal").glob("*.py"))


def test_workflow_and_action_commands_resolve():
    """Resolve local script references in the checkout and in the unmounted QA image."""
    github = ROOT / ".github"
    files = [
        path
        for ext in ("yml", "yaml")
        for path in (
            *github.glob(f"workflows/*.{ext}"),
            *github.glob(f"actions/**/action.{ext}"),
        )
    ]
    modules = set()
    paths = set()
    for path in files:
        source = path.read_text(encoding="utf-8")
        modules.update(re.findall(r"(?<!\S)-m\s+(scripts(?:\.\w+)+)", source))
        paths.update(
            re.findall(r"(?<![\w-])(?:\.github/)?scripts/[\w./-]+\.(?:py|sh)\b", source)
        )

    assert {
        "scripts.infrastructure.docker_hub",
        "scripts.staging.deploy",
        "scripts.staging.upload",
        "scripts.infrastructure.verify_application",
        "scripts.reporting.publisher.publish_reports",
    } <= modules
    assert {
        ".github/scripts/ci/generate_matrix.py",
        ".github/scripts/ci/pr_quality_gate.py",
        ".github/scripts/ci/pr_impact.py",
        ".github/scripts/ci/preview_reports.py",
        ".github/scripts/ci/ci_static_checks.py",
        ".github/scripts/ci/summarize_execution.py",
        ".github/scripts/release/publish_candidate.py",
        ".github/scripts/release/validate_candidate.py",
        "scripts/infrastructure/setup.sh",
        "scripts/data/seed_test_products.sh",
        "scripts/data/seed_test_users.sh",
    } <= paths
    missing = [script for script in paths if not (ROOT / script).is_file()]
    for module in modules:
        target = ROOT.joinpath(*module.split("."))
        if not (
            target.with_suffix(".py").is_file() or (target / "__main__.py").is_file()
        ):
            missing.append(module)
    assert not missing, f"Broken automation references: {sorted(missing)}"
