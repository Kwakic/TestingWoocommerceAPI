"""Rehearse the combined site locally using a read-only Pages snapshot and run #11."""

import argparse
from datetime import UTC, datetime
from pathlib import Path
import shutil
import subprocess
import tarfile
from tempfile import TemporaryDirectory

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.preview.preview_staging_source import read_snapshot
from scripts.reporting.publisher.publisher_site import stage_batch
from scripts.reporting.publisher.publisher_sources import source
from scripts.reporting.allure.staging_history import HistoryError, require
from scripts.staging_validation import ROOT

# Fixed rehearsal boundaries from the CI snapshot at dd38de5d plus release
# number 11. Hosted enablement must supply its own reviewed post-merge values.
REHEARSAL = dict(
    smoke=337, integration=287, regression=237, performance=40, ui=213, staging=11
)
SNAPSHOT = ROOT / "tests/shared/unit_tests/fixtures/staging-source-11.json"


def pages_base():
    """Resolve the local tracking ref only. Never fetch, check out or push."""
    return subprocess.check_output(
        ["git", "rev-parse", "--verify", "origin/gh-pages^{commit}"],
        cwd=ROOT,
        text=True,
    ).strip()


def snapshot(base, previous):
    """Export a Git-free copy from the exact immutable revision used by the handoff."""
    archive = previous.with_suffix(".tar")
    subprocess.run(
        [
            "git",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=tar",
            "-o",
            archive,
            base,
        ],
        cwd=ROOT,
        check=True,
    )
    with tarfile.open(archive, "r:") as tree:
        for member in tree:
            require(member.isfile() or member.isdir(), "linked Pages input")
            require(
                "\\" not in member.name
                and ":" not in member.name
                and not member.name.startswith("/")
                and ".." not in member.name.split("/"),
                "unsafe Pages input",
            )
            tree.extract(member, previous, filter="data")


def preview(directory: Path, *, publish=False):
    """Recheck the Pages revision before exposing the ZIP. Leave all real state alone."""
    require(publish is False, "publishing disabled")
    metadata = builder._read(SNAPSHOT)
    run = metadata["run"]
    item = source(run)
    require(item and item.suite == "staging" and item.number == 11)
    root = builder.REPORTS / "publisher-previews"
    for path in (builder.REPORTS, root):
        builder._plain(path)
    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as temp:
        scratch = Path(temp)
        previous, site = scratch / "previous", scratch / "site"
        base = pages_base()
        snapshot(base, previous)
        result = stage_batch(
            previous,
            site,
            base=base,
            pages=[dict(total_count=1, workflow_runs=[run])],
            first=REHEARSAL,
            read_ci=None,
            bootstrap=True,
            now=datetime.now(UTC),
            read_staging=lambda expected: read_snapshot(expected, metadata, directory),
        )
        require(
            result and result.exit_code == 0,
            "run #11 unresolved, check ZIPs and Allure 2.29.0",
        )
        archive = Path(shutil.make_archive(str(scratch / "site"), "zip", site))
        result.check(site, pages_base())
        target = root / f"qa-site-preview-{item.run_id}-{item.attempt}.zip"
        builder._plain(target)
        archive.replace(target)
        return target, result


def main(argv=None):
    """Report the independent base and site hashes. No preview authorizes a push."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        path, result = preview(args.artifacts)
    except HistoryError as error:
        print(f"NO NEW SITE - {error}")
        return 1
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        RecursionError,
        tarfile.TarError,
        subprocess.SubprocessError,
    ):
        print("NO NEW SITE - check Pages snapshot and inputs")
        return 1
    print(
        f"Local only - {path.name}\nBase {result.base}\nSite SHA-256 {result.site_sha256}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
