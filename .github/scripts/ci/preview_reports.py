"""Run the read-only publisher phases and emit only reviewed Actions outputs."""

import argparse
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import HistoryError, require
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_sources as sources

POLICY = Path(__file__).with_name("publisher-rollout.json")


def policy():
    """Only a reviewed code change can introduce publication."""
    config = builder._read(POLICY)
    require(
        config.keys() == {"publish", "first"} and config["publish"] is False,
        "preview only",
    )
    receipts.check_boundaries(config["first"])
    return config["first"]


def _append(key, text):
    with open(os.environ[key], "a", encoding="utf-8") as file:
        print(text, file=file)


def _failure_hint(error):
    """Translate known rejection categories without printing input-controlled text."""
    if isinstance(error, HistoryError):
        reason = str(error)
        if reason in {"stale Pages base", "stale Pages base, regenerate"}:
            return "Pages advanced. Wait for the next preview or dispatch again."
        if reason in {"CI parity", "CI target mismatch", "CI evidence mismatch"}:
            return "CI comparison failed. Review the retained reports against their Actions uploads."
        if reason in {
            "invalid dispatch ID",
            "ineligible release",
            "dispatch superseded or missing",
        }:
            return "Check the numeric run ID and the first eligible delivery on main."
    return "Check source inventory, CI comparison and Pages revision."


def main(argv=None):
    """Publish only fixed diagnostics. Signal report errors after the preview upload."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("scan", "prepare"))
    args = parser.parse_args(argv)
    try:
        require(
            os.environ["GITHUB_REPOSITORY"] == sources.REPOSITORY
            and os.environ["GITHUB_REF"] == "refs/heads/main",
            "untrusted checkout",
        )
        first = policy()
        work = Path(os.environ["RUNNER_TEMP"]) / "publisher-preview"
        if args.phase == "scan":
            work.mkdir()
            requested = os.environ.get("RELEASE_RUN_ID", "")
            if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
                require(requested, "missing release ID")
            ready = hosted.scan(work, Path("pages-base"), first, requested)
            _append("GITHUB_OUTPUT", f"work={str(ready).lower()}")
            if not ready:
                _append("GITHUB_STEP_SUMMARY", "Preview only. No eligible work.")
        else:
            result, checked, unavailable, changed = hosted.prepare(work, first)
            lines = [
                "## Publisher preview (no Pages write)",
                f"- Pages base `{result.base}`",
                f"- Site SHA-256 `{result.site_sha256}`",
                f"- CI reports matched against the existing publisher: {checked}",
                f"- CI comparisons unavailable (expired or superseded): {unavailable}",
                f"- Unresolved: {len(result.unresolved)}",
                f"- Abandoned expired: {len(result.expired)}",
                *(
                    f"- {s.suite} #{s.number} attempt {s.attempt}"
                    for s in result.unresolved + result.expired
                ),
                "### Changed paths",
                *(f"- `{path}`" for path in changed),
            ]
            _append("GITHUB_STEP_SUMMARY", "\n".join(lines))
            _append("GITHUB_OUTPUT", f"failed={str(bool(result.exit_code)).lower()}")
        return 0
    except Exception as error:
        # Even exception messages can contain artifact names, URLs or response bodies.
        _append(
            "GITHUB_STEP_SUMMARY",
            f"Preview {args.phase} failed. No safe handoff. {_failure_hint(error)}",
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
