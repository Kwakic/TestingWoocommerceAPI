"""Connect the isolated preparation and Pages write jobs to GitHub Actions."""

import argparse
import os
import subprocess
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import HistoryError, require
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_sources as sources, pages_writer

POLICY = Path(__file__).with_name("publisher-rollout.json")


def policy():
    """Load the reviewed boundaries and reject malformed write settings."""
    config = builder._read(POLICY)
    require(
        config.keys() == {"publish", "first"} and type(config["publish"]) is bool,
        "invalid rollout policy",
    )
    receipts.check_boundaries(config["first"])
    return config


def publish_enabled(config):
    """Manual runs default to preview. A repository variable can only downgrade."""
    event = os.environ["GITHUB_EVENT_NAME"]
    return (
        config["publish"] is True
        and os.environ.get("QA_PUBLISHER_MODE", "") in ("", "publish")
        and (
            event == "workflow_run"
            or (
                event == "workflow_dispatch"
                and os.environ.get("PREVIEW_ONLY") == "false"
            )
        )
    )


def _append(key, text):
    with open(os.environ[key], "a", encoding="utf-8") as file:
        print(text, file=file)


def _failure_hint(error):
    """Translate known rejection categories without printing input-controlled text."""
    if isinstance(error, subprocess.SubprocessError):
        return "A Git, GitHub CLI or Allure command failed. Check the last phase and runner access."
    if isinstance(error, sources.VerificationError):
        return "Actions rejected an inventory or upload check. Verify the run and its job attempts."
    if isinstance(error, HistoryError):
        reason = str(error)
        if reason in {"stale Pages base", "stale Pages base, regenerate"}:
            return "Pages advanced. Wait for the next preview or dispatch again."
        if reason in {"CI parity", "CI target mismatch", "CI evidence mismatch"}:
            return "CI comparison failed. Review the retained reports against their Actions uploads."
        if reason in {
            "invalid dispatch ID",
            "ineligible source",
            "dispatch superseded or missing",
        }:
            return "Check the numeric run ID and the first eligible run on main."
        if reason in {"site changed", "changed preview input", "receipt hash mismatch"}:
            return "The site or receipt hash changed. Regenerate from a fresh Pages checkout."
        if reason in {
            "unexpected Allure asset",
            "unexpected report file",
            "unexpected plugin",
        }:
            return "A report file is outside the pinned Allure file policy."
        if reason == "publication disabled":
            return "Preview only. The current policy prevents writing to Pages."
    return "Check the last phase in this summary. Private renderer output is withheld."


def main(argv=None):
    """Publish only fixed diagnostics. Signal report errors after the preview upload."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("scan", "prepare", "write"))
    args = parser.parse_args(argv)
    try:
        require(
            os.environ["GITHUB_REPOSITORY"] == sources.REPOSITORY
            and os.environ["GITHUB_REF"] == "refs/heads/main",
            "untrusted checkout",
        )
        config = policy()
        first = config["first"]
        publish = publish_enabled(config)
        work = Path(os.environ["RUNNER_TEMP"]) / "publisher-preview"
        if args.phase == "write":
            require(publish, "publication disabled")
            _append(
                "GITHUB_STEP_SUMMARY",
                "Checking the handoff, Pages base and source receipts before push.",
            )
            commit = pages_writer.publish(
                Path("pages-base"),
                work / "site",
                first,
                os.environ["PAGES_BASE"],
                os.environ["SITE_SHA256"],
            )
            _append(
                "GITHUB_STEP_SUMMARY",
                (
                    f"Published reports and receipts in `{commit}`."
                    if commit
                    else "No Pages changes."
                ),
            )
            return 0
        if args.phase == "scan":
            work.mkdir()
            requested = os.environ.get("SOURCE_RUN_ID", "")
            if os.environ["GITHUB_EVENT_NAME"] == "workflow_dispatch":
                require(requested, "missing source ID")
            ready = hosted.scan(work, Path("pages-base"), first, requested)
            _append("GITHUB_OUTPUT", f"work={str(ready).lower()}")
            if not ready:
                _append("GITHUB_STEP_SUMMARY", "No eligible work. Pages unchanged.")
        else:
            result, checked, unavailable, changed = hosted.prepare(
                work,
                first,
                progress=lambda phase: _append(
                    "GITHUB_STEP_SUMMARY", f"- Checking {phase}"
                ),
            )
            _append(
                "GITHUB_STEP_SUMMARY",
                "- Checking the public file and Allure asset policy",
            )
            pages_writer.check_assets(work / "site")
            rejected = set(result.unresolved + result.expired)
            reasons = {}
            for suite in {s.suite for s in rejected}:
                ledger = builder._read(work / "site" / receipts.receipt_path(suite))
                for row in ledger["attempts"]:
                    if row["reason"] in receipts.REASONS:
                        reasons[sources.Source(**row["source"])] = row["reason"]
            lines = [
                (
                    "## Prepared for Pages validation"
                    if publish
                    else "## Publisher preview (no Pages write)"
                ),
                f"- Pages base `{result.base}`",
                f"- Site SHA-256 `{result.site_sha256}`",
                f"- CI reports matched against the existing publisher: {checked}",
                f"- CI comparisons unavailable (expired or superseded): {unavailable}",
                f"- Unresolved: {len(result.unresolved)}",
                f"- Abandoned expired: {len(result.expired)}",
                *(
                    f"- {s.suite} #{s.number} attempt {s.attempt} — `{reasons[s]}`"
                    for s in result.unresolved + result.expired
                ),
                "### Changed paths",
                *(f"- `{path}`" for path in changed),
            ]
            _append("GITHUB_STEP_SUMMARY", "\n".join(lines))
            _append("GITHUB_OUTPUT", f"publish={str(publish).lower()}")
            _append("GITHUB_OUTPUT", f"base={result.base}")
            _append("GITHUB_OUTPUT", f"sha256={result.site_sha256}")
            _append("GITHUB_OUTPUT", f"failed={str(bool(result.exit_code)).lower()}")
        return 0
    except Exception as error:
        # Even exception messages can contain artifact names, URLs or response bodies.
        _append(
            "GITHUB_STEP_SUMMARY",
            f"Publisher {args.phase} failed. {_failure_hint(error)}",
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
