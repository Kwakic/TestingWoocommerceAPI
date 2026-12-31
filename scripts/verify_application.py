"""Compatibility launcher for the application check used by PR and CD workflows."""

from pathlib import Path
import sys


def main() -> int:
    """Forward the image argument and return the shared readiness command's status."""
    if __name__ == "__main__" and not __package__:
        # Direct execution starts with scripts/ on the search path.
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    from scripts.infrastructure.verify_application import main as verify_main

    return verify_main()


if __name__ == "__main__":
    raise SystemExit(main())
