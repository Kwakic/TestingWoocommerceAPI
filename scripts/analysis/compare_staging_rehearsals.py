"""Compare local Staging evidence and checked exports without running any tests."""

import argparse
import json
from pathlib import Path
import re

from scripts.staging.allure_export import approved_results


def _normalized(evidence: dict) -> dict:
    """Ignore only suite wall times and the workflow run/attempt identifiers."""
    result = dict(evidence)
    for key in ("run_id", "attempt"):
        result.pop(key, None)
    result["suites"] = {}
    for suite, row in evidence["suites"].items():
        result["suites"][suite] = {k: v for k, v in row.items() if k != "seconds"}
    return result


def history_ids(evidence: dict, directory: Path) -> set[str]:
    """Read distinct IDs from a complete, checked export for one candidate."""
    if evidence["commit"] is None:
        # Local comparison only. Hosted approval must use the workflow's
        # independent run identity and never infer it from an export.
        marker = json.loads((directory / "safe-status.json").read_bytes())
        evidence = evidence | {"local": marker["source"]["local"]}
    folder = approved_results(directory, evidence, require_complete=True)
    if folder is None:
        raise ValueError("Missing or incomplete approval")
    ids = set()
    for path in folder.glob("*-result.json"):
        key = json.loads(path.read_bytes())["historyId"]
        if not re.fullmatch("[0-9a-f]{64}", key) or key in ids:
            raise ValueError("Invalid history ID inventory")
        ids.add(key)
    if not ids:
        raise ValueError("Empty history")
    return ids


def compare(
    baseline: Path, first: Path, first_export: Path, second: Path, second_export: Path
) -> int:
    """Require equivalent mandatory A/B/C evidence and identical B/C history IDs."""
    paths = (baseline, first, second)
    if (
        len({p.resolve() for p in paths}) != 3
        or first_export.resolve() == second_export.resolve()
    ):
        raise ValueError("Use separate rehearsals")
    a, b, c = [json.loads(p.read_bytes()) for p in paths]
    if a["status"] != "PASS" or not _normalized(a) == _normalized(b) == _normalized(c):
        raise ValueError("Release evidence mismatch")
    ids = history_ids(b, first_export)
    if ids != history_ids(c, second_export):
        raise ValueError("History IDs changed")
    if b["commit"] is None:
        sources = [
            json.loads((folder / "safe-status.json").read_bytes())["source"]["local"]
            for folder in (first_export, second_export)
        ]
        if sources[0] != sources[1]:
            raise ValueError("Local provenance changed")
    return len(ids)


def main() -> int:
    """Exit nonzero on any mismatch without displaying paths or case data."""
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("baseline", "first", "first_export", "second", "second_export"):
        parser.add_argument(name, type=Path)
    try:
        count = compare(**vars(parser.parse_args()))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print("Rehearsal comparison failed. Check evidence, approval and history IDs.")
        return 1
    print(f"Equivalent release evidence and {count} stable Staging history IDs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
