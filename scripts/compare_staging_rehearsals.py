"""Compatibility launcher for python -m scripts.analysis.compare_staging_rehearsals."""

from pathlib import Path
import sys


def main() -> int:
    """Forward the original arguments and exit status to the analysis package."""
    if __name__ == "__main__" and not __package__:
        # Direct file execution puts scripts/ on sys.path. Resolve this checkout
        # before importing the package, even without an editable installation.
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

    from scripts.analysis.compare_staging_rehearsals import main as compare

    return compare()


if __name__ == "__main__":
    raise SystemExit(main())
