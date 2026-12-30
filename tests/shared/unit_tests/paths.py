"""Locate this checkout from the shared tests, independent of depth and working directory."""

from pathlib import Path


# Anchor on the project pytest configuration. CI archives and QA images may
# lack .git, and subprocess tests often work in an unrelated temporary folder.
ROOT = next(
    parent
    for parent in Path(__file__).resolve().parents
    if (parent / "pytest.ini").is_file()
)
