"""Protect the reporting package boundaries and existing operator commands."""

import json
from pathlib import Path
import subprocess
import sys

import pytest

from scripts.reporting.portal import generate_portal
from tests.shared.unit_tests.paths import ROOT
from .helpers import save

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def run_python(*args, cwd=ROOT):
    """Use a fresh interpreter so pytest import caches cannot hide missing imports."""
    return subprocess.run(
        [sys.executable, "-E", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        timeout=30,
    )


@pytest.mark.parametrize(
    "section,name,required",
    [
        ("allure", "build_staging_history", "--record"),
        ("verification", "verify_staging_artifacts", "directory"),
        ("preview", "preview_publisher_site", "--artifacts"),
        ("preview", "preview_staging_source", "--metadata"),
    ],
)
def test_module_commands_preserve_options_and_usage_exit(section, name, required):
    """Old invocations share the parser, including required arguments."""
    legacy = f"scripts.{name}"
    canonical = f"scripts.reporting.{section}.{name}"
    for args, code in [(("--help",), 0), ((), 2)]:
        old = run_python("-m", legacy, *args)
        new = run_python("-m", canonical, *args)
        assert old.returncode == new.returncode == code, (old.stderr, new.stderr)
        assert required in new.stdout + new.stderr
        assert (old.stdout, old.stderr) == (new.stdout, new.stderr)


@pytest.mark.parametrize("problem,code", [(None, 0), ("Smoke", 2), ("corrupt", 1)])
def test_verification_compatibility_with_real_archives(bundle, tmp_path, problem, code):
    """Exercise complete, partial and corrupted data through both command names."""
    record, names, files = bundle("Smoke" if problem == "Smoke" else None)
    path = save(tmp_path, record, names, files)
    if problem == "corrupt":
        (tmp_path / names["allure"]).write_bytes(b"corrupt")
    old = run_python("-m", "scripts.verify_staging_artifacts", path, tmp_path)
    new = run_python(
        "-m", "scripts.reporting.verification.verify_staging_artifacts", path, tmp_path
    )
    assert old.returncode == new.returncode == code, (old.stderr, new.stderr)
    assert old.stdout == new.stdout and old.stdout.strip()
    assert not old.stderr and not new.stderr


def test_workflow_publisher_starts_without_installed_project_or_pythonpath(tmp_path):
    """The hosted CI publisher runs directly after checkout, without pytest or PyYAML."""
    launcher = ROOT / ".github/portal/publish_reports.py"
    args = run_python("-I", "-S", launcher, "--help", cwd=tmp_path)
    assert args.returncode == 0, args.stderr
    assert "--jobs" in args.stdout and "--inventory" in args.stdout
    empty = tmp_path / "empty.json"
    empty.write_text("[]")
    rejected = run_python(
        "-I",
        "-S",
        launcher,
        "--previous",
        "previous",
        "--site",
        "site",
        "--inventory",
        empty,
        "--jobs",
        empty,
        "--suite",
        "smoke",
        "--run-id",
        "100",
        "--run-number",
        "11",
        "--attempt",
        "1",
        "--commit",
        "a" * 40,
        cwd=tmp_path,
    )
    assert rejected.returncode == 1
    assert "Missing source Allure results" in rejected.stderr
    assert not (tmp_path / "site").exists()


def test_portal_file_command_resolves_its_own_stylesheet(tmp_path):
    """Run from another directory with no checkout on PYTHONPATH."""
    (tmp_path / "style.css").write_text("wrong stylesheet")
    legacy = run_python(
        "-I",
        ROOT / ".github/portal/generate_portal.py",
        "--site",
        "legacy",
        cwd=tmp_path,
    )
    canonical = run_python(
        "-m",
        "scripts.reporting.portal.generate_portal",
        "--site",
        tmp_path / "canonical",
    )
    assert legacy.returncode == canonical.returncode == 0, (
        legacy.stderr,
        canonical.stderr,
    )
    css = Path(generate_portal.__file__).with_name("style.css").read_bytes()
    for folder in ("legacy", "canonical"):
        assert (tmp_path / folder / "style.css").read_bytes() == css
        assert "QA Report Index" in (tmp_path / folder / "index.html").read_text(
            "utf-8"
        )


def test_reporting_imports_are_independent_of_entry_point_and_import_order():
    """Import the entire package without injecting portal directories into sys.path."""
    process = run_python(
        "-c",
        """
import importlib, json, pkgutil, sys
import scripts.reporting
before = list(sys.path)
modules = {}
for info in pkgutil.walk_packages(scripts.reporting.__path__, "scripts.reporting."):
    if not info.ispkg:
        modules[info.name] = importlib.import_module(info.name)
assert sys.path == before
assert not {"allure_results", "generate_portal", "publish_reports", "source_attempts"} & sys.modules.keys()
assert "scripts.staging" not in sys.modules and "scripts.staging_reporting" not in sys.modules
print(json.dumps(sorted(modules)))
""",
    )
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout) == sorted(
        ".".join(p.relative_to(ROOT).with_suffix("").parts)
        for p in (ROOT / "scripts/reporting").rglob("*.py")
        if p.name != "__init__.py"
    )
