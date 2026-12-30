"""Check the QA runner's repository layout without requiring a Docker daemon."""

from pathlib import PurePosixPath

import pytest

from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]

RECIPE = ROOT / "docker/qa/Dockerfile"

# Importable packages, compatibility launchers and workflow definitions evolve
# together. Other inputs are individual files read by the offline suite.
DIRECTORIES = {
    "EcommerceAPI",
    "tests",
    "scripts",
    ".github/scripts",
    ".github/portal",
    ".github/workflows",
    ".github/actions",
}
FILES = {
    "pytest.ini",
    "conftest.py",
    ".dockerignore",
    ".github/CODEOWNERS",
    "docker/qa/Dockerfile",
    "docker/dev/application/Dockerfile",
    "docker/dev/application/versions.env",
    "docker/devops/environments/staging/bootstrap.php",
    "docs/ci/evidence/staging-run-11.json",
}


def check_runtime_layout(recipe):
    """Check plain, single-line COPY instructions in the final /app stage.

    Limit the check to this recipe's syntax. Docker itself checks the build
    context and file exclusions during the separate no-mount rehearsal.
    """
    runtime = recipe.read_text(encoding="utf-8").rsplit("\nFROM ", 1)[-1]
    sources = set()
    workdir = None
    for line in runtime.splitlines():
        fields = line.split()
        if not fields:
            continue
        instruction = fields[0].upper()
        if instruction == "WORKDIR":
            workdir = fields[1]
        elif instruction == "COPY":
            if fields[1] == "--from=builder":
                assert fields[2:] == ["/usr/local", "/usr/local"]
                continue
            assert workdir == "/app"
            destination = fields[-1]
            for source in fields[1:-1]:
                path = PurePosixPath(source)
                target = PurePosixPath(destination)
                if str(path) in FILES and destination.endswith("/"):
                    target /= path.name
                assert target == path, f"relocated input: {source}"
                sources.add(str(path))
        elif instruction == "ADD":
            pytest.fail("Use explicit COPY sources for the QA runner")
    assert sources == DIRECTORIES | FILES


def test_runtime_includes_repository_inputs():
    """Catch missing imports and files read only after pytest collection."""
    check_runtime_layout(RECIPE)
    for directory in DIRECTORIES:
        assert (ROOT / directory).is_dir(), directory
    for filename in FILES:
        assert (ROOT / filename).is_file(), filename


@pytest.mark.parametrize(
    "remove_scripts,extra",
    [
        (True, ""),
        (True, "COPY scripts/ ./tools/"),
        (False, "COPY . ."),
        (False, "COPY .env ./.env"),
    ],
    ids=["omitted", "relocated", "whole-checkout", "private-file"],
)
def test_incorrect_runtime_copy_is_detected(tmp_path, remove_scripts, extra):
    """A missing or unsafe copy must fail even when the host checkout is complete."""
    draft = tmp_path / "Dockerfile"
    lines = RECIPE.read_text(encoding="utf-8").splitlines()
    if remove_scripts:
        lines.remove("COPY scripts/ ./scripts/")
    if extra:
        lines.append(extra)
    draft.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(AssertionError):
        check_runtime_layout(draft)


def test_build_context_excludes_nested_local_state():
    """Protect directory copies against root-only ignores and later exceptions."""
    rules = {
        line.strip()
        for line in (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    assert {
        "**/.env",
        "**/.env.*",
        "**/__pycache__",
        "**/*.py[cod]",
        "**/.venv",
        "**/.pytest_cache",
        "**/build",
        "**/reports",
        "**/.git",
        "**/*.key",
        "**/*.pem",
    } <= rules
    assert not any(rule.startswith("!") for rule in rules)
    assert not (ROOT / "docker/qa/Dockerfile.dockerignore").exists()
