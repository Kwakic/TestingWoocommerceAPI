#!/usr/bin/env python3
"""Verify downloaded Allure artifacts and assemble the site before deployment."""

import argparse
import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from generate_portal import PUBLIC_SUITES, read_summary, reported_run_ids
from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA


def report_path(name: str) -> Path:
    if name == "report-ui":
        return Path("ui")
    entity, _, suite = name.removeprefix("report-").rpartition("-")
    if name.startswith("report-") and (
        (entity in ENTITY_METADATA and suite in PUBLIC_SUITES)
        or (entity, suite) == ("shared", "smoke")
    ):
        return Path(entity, suite)
    raise ValueError(f"Unexpected report artifact: {name!r}")


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def publish_reports(
    downloads: Path,
    previous: Path,
    site: Path,
    expected: list[str],
    run_id: str,
    commit: str,
    now: datetime,
) -> None:
    if not expected or len(set(expected)) != len(expected):
        raise ValueError("Expected a nonempty inventory of distinct report artifacts.")
    if not re.fullmatch(r"[0-9]+", run_id) or not re.fullmatch(r"[a-f0-9]{40}", commit):
        raise ValueError("Invalid source run ID or commit.")

    reports = []
    for name in expected:
        target = report_path(name)
        source = downloads / name
        # A lone pattern match is extracted into the download root by v8.
        if len(expected) == 1 and not source.exists():
            source = downloads
        if (
            not all(
                (source / filename).is_file() and (source / filename).stat().st_size
                for filename in ("index.html", "app.js", "styles.css")
            )
            or read_summary(source) is None
        ):
            raise ValueError(f"Missing or invalid Allure report for {name}: {source}")
        recorded = reported_run_ids(source)
        if recorded and recorded != {run_id}:
            raise ValueError(
                f"{name} contains run IDs {sorted(recorded)}, expected {run_id}."
            )
        reports.append((source, target))

    if previous.is_dir():
        shutil.copytree(
            previous, site, dirs_exist_ok=True, ignore=shutil.ignore_patterns(".git")
        )
    metadata = {
        "commit": commit,
        "source_run_id": run_id,
        "published_at": now.astimezone(UTC).isoformat(timespec="seconds"),
    }
    for source, target in reports:
        shutil.copytree(source, site / target, dirs_exist_ok=True)
        write_json(site / target / "publication.json", metadata)
        print(f"Staged {target.as_posix()} from run {run_id}")
    write_json(
        site / "build.json",
        {
            "framework": "TestEcommerceAPI",
            "workflow": "Deploy GitHub Pages 🚀",
            **metadata,
            "reports": [target.as_posix() for _, target in reports],
        },
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--downloads", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        publish_reports(
            args.downloads,
            args.previous,
            args.site,
            args.inventory.read_text(encoding="utf-8").splitlines(),
            args.run_id,
            args.commit,
            datetime.now(UTC),
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Report publication stopped: {exc}\n")


if __name__ == "__main__":
    main()
