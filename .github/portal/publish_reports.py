"""Keep the direct script command for scripts.reporting.publisher.publish_reports."""

from pathlib import Path
import sys


if __name__ == "__main__":
    # Direct file execution puts .github/portal first. Import from this checkout.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from scripts.reporting.publisher.publish_reports import main

    raise SystemExit(main())
