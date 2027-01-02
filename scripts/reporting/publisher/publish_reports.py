#!/usr/bin/env python3
"""Stage a complete report publication against one checked-out Pages revision."""

import argparse
import gzip
import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from scripts.reporting.allure.allure_results import (
    HISTORY_LIMIT,
    generate_report,
    gh_api,
    group_artifacts,
    read_history,
)
from scripts.reporting.portal.generate_portal import publication, write_portal
from scripts.reporting.publisher.source_attempts import select_evidence


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


@cache
def legacy_run_number(run_id: str) -> int:
    if not re.fullmatch(r"[0-9]+", run_id):
        raise ValueError("Existing report has no identifiable source workflow run.")
    response = gh_api(f"actions/runs/{run_id}", capture_output=True)
    number = json.loads(response.stdout)["run_number"]
    if type(number) is not int or number < 1:
        raise ValueError(f"Unknown workflow run number for legacy run {run_id}")
    return number


def update_report(report: Path, state: Path, incoming: dict, work: Path) -> bool:
    """Insert by source workflow order, regenerating only the affected suffix."""
    manifest = state / "runs.json"
    if manifest.exists():
        ledger = json.loads(manifest.read_bytes())
        floor, runs = ledger["floor"], ledger["runs"]
        if not runs or publication(report)[0] != runs[-1]["source_run_id"]:
            raise ValueError(
                f"Publication ledger disagrees with current report: {report}"
            )
    else:
        # Legacy trend entries have no source IDs. Import them as a baseline
        # and never append a possibly already-counted run at or below it.
        runs, floor = [], 0
        if report.exists():
            previous_id, _ = publication(report)
            if previous_id == incoming["source_run_id"]:
                if incoming["source_attempt"] > 1:
                    raise ValueError(
                        "Cannot replace a legacy run without its pre-run history checkpoint"
                    )
                return False
            floor = legacy_run_number(previous_id)

    number = incoming["run_number"]
    if number <= floor or (
        len(runs) == HISTORY_LIMIT and number < runs[0]["run_number"]
    ):
        print(f"Skipping run #{number} outside replayable history for {report.name}")
        return False
    # Each checkpoint holds only native, already-public history immediately
    # before its run. A late arrival never imports entries from its future.
    index = next(
        (i for i, run in enumerate(runs) if run["run_number"] >= number), len(runs)
    )
    replace = index < len(runs) and runs[index]["run_number"] == number
    if replace:
        existing = runs[index]
        if (
            existing["source_run_id"] != incoming["source_run_id"]
            or existing["commit"] != incoming["commit"]
        ):
            raise ValueError(f"Conflicting source run identity for run #{number}")
        if incoming["source_attempt"] < existing.get("source_attempt", 1):
            return False
        previous_jobs = {a["name"]: a for a in existing["artifacts"]}
        current_jobs = {a["name"]: a for a in incoming["artifacts"]}
        if previous_jobs.keys() - current_jobs.keys():
            raise ValueError(f"Missing previously published producer for run #{number}")
        for name, prior in previous_jobs.items():
            current = current_jobs[name]
            old_attempt = prior.get("source_attempt", 1)
            if current.get("source_attempt", 1) < old_attempt or (
                current.get("source_attempt", 1) == old_attempt
                and current["id"] != prior["id"]
            ):
                raise ValueError(f"Inconsistent attempt evidence for {name}")
        if incoming["source_attempt"] == existing.get("source_attempt", 1):
            if previous_jobs.keys() != current_jobs.keys():
                raise ValueError(f"Conflicting producer set for run #{number}")
            return False
    if index < len(runs):
        checkpoint = state / f"{runs[index]['run_number']}.json.gz"
        history = json.loads(gzip.decompress(checkpoint.read_bytes()))
    else:
        history = read_history(report) if report.exists() else {}
    if replace:
        runs[index] = incoming
    else:
        runs.insert(index, incoming)
    state.mkdir(parents=True, exist_ok=True)
    for run in runs[index:]:
        checkpoint = state / f"{run['run_number']}.json.gz"
        checkpoint.write_bytes(gzip.compress(json.dumps(history).encode(), mtime=0))
        history = generate_report(run, history, report, work)
    if len(runs) > HISTORY_LIMIT:
        floor = runs.pop(0)["run_number"]
        (state / f"{floor}.json.gz").unlink()
    write_json(manifest, {"floor": floor, "runs": runs})
    latest = {k: v for k, v in runs[-1].items() if k != "artifacts"}
    write_json(report / "publication.json", latest)
    return True


def publish_reports(
    previous: Path,
    site: Path,
    inventory: list,
    suite: str,
    run_id: str,
    run_number: int,
    commit: str,
    now: datetime,
    attempt: int = 1,
    *,
    render_portal: bool = True,
) -> None:
    if (
        not re.fullmatch(r"[0-9]+", run_id)
        or not re.fullmatch(r"[a-f0-9]{40}", commit)
        or attempt < 1
        or run_number < 1
    ):
        raise ValueError("Invalid source run ID, number or commit.")
    if site.exists():
        raise ValueError(f"Output directory already exists: {site}")
    groups = group_artifacts(inventory, suite)
    # A partial rerun may change individual producers, but cannot silently
    # omit a whole previously published destination from this run's inventory.
    state_root = previous / "publication-state"
    for manifest in state_root.glob("**/runs.json"):
        target = manifest.parent.relative_to(state_root)
        if target not in groups and any(
            r["source_run_id"] == run_id
            for r in json.loads(manifest.read_bytes())["runs"]
        ):
            raise ValueError(f"Missing evidence for previously published {target}")
    metadata = {
        "commit": commit,
        "source_run_id": run_id,
        "run_number": run_number,
        "source_attempt": attempt,
        "published_at": now.astimezone(UTC).isoformat(timespec="seconds"),
    }
    # Keep raw downloads outside the website. Expose a stage only after every
    # report, its replay state and the index have been generated successfully.
    with TemporaryDirectory(dir=site.parent) as tmp:
        work = Path(tmp)
        stage = work / "site"
        if previous.is_dir():
            shutil.copytree(previous, stage, ignore=shutil.ignore_patterns(".git"))
        else:
            stage.mkdir()
        updated = []
        for target, artifacts in sorted(groups.items()):
            if update_report(
                stage / target,
                stage / "publication-state" / target,
                {
                    **metadata,
                    "source_attempt": max(
                        a.get("source_attempt", 1) for a in artifacts
                    ),
                    "artifacts": artifacts,
                },
                work,
            ):
                updated.append(target.as_posix())
        if not updated:
            return
        write_json(
            stage / "build.json",
            {
                "framework": "TestEcommerceAPI",
                "workflow": "Deploy GitHub Pages 🚀",
                **metadata,
                "reports": updated,
            },
        )
        if render_portal:
            write_portal(stage, now)
        stage.rename(site)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--site", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--jobs", type=Path, required=True)
    parser.add_argument("--attempt", type=int, required=True)
    parser.add_argument("--suite", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-number", type=int, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    try:
        publish_reports(
            args.previous,
            args.site,
            select_evidence(
                json.loads(args.inventory.read_bytes()),
                json.loads(args.jobs.read_bytes()),
                args.suite,
                args.attempt,
            ),
            args.suite,
            args.run_id,
            args.run_number,
            args.commit,
            datetime.now(UTC),
            args.attempt,
        )
    except (OSError, ValueError, BadZipFile, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Report publication stopped: {exc}\n")


if __name__ == "__main__":
    main()
