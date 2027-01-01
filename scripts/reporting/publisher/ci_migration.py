"""Rehearse importing the operational publisher's retained CI points.

Operate only on the disposable copy of Pages. A ledger entry proves nothing
about gaps before it. Every imported attempt must have matching Actions
coordinates and each producer must still own its report.
"""

from collections import Counter, defaultdict
from dataclasses import asdict
import gzip
import json
from tempfile import TemporaryDirectory
from pathlib import Path

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import require
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.publisher import publish_reports as ci
from scripts.reporting.publisher.source_attempts import ExpiredUpload


def seed(site, first, items, get):
    """Import retained, post-boundary CI identities once. Never infer Staging."""
    receipts.check_boundaries(first)
    receipts._check_files(site)
    require(
        not any(
            (site / p).exists()
            for p in (
                receipts.ROLLOUT,
                receipts.STATE / "receipts",
                "staging",
                receipts.STATE / "staging",
            )
        ),
        "unexpected legacy state",
    )
    by_number = {(item.suite, item.number): item for item in items}
    state = {}
    for suite in receipts.SUITES:
        retained = defaultdict(dict)
        for target in sorted(receipts.targets(suite)):
            manifest = site / receipts.STATE / target / "runs.json"
            if not manifest.exists():
                require(not (site / target).exists(), "missing legacy ledger")
                continue
            data = builder._read(manifest)
            for run in data["runs"]:
                if run["run_number"] >= first[suite]:
                    retained[run["run_number"]][target] = run
        rows = []
        for number, reports in sorted(retained.items()):
            item = by_number.get((suite, number))
            require(item is not None, "published source missing from inventory")
            # Failed-job reruns can reuse earlier legs. Never give an unprocessed
            # newer attempt credit for the previous publication.
            attempt = max(r.get("source_attempt", 1) for r in reports.values())
            require(0 < attempt <= item.attempt, "invalid legacy attempt")
            if attempt < item.attempt:
                prior = sources.source(
                    get(f"actions/runs/{item.run_id}/attempts/{attempt}")
                )
                require(
                    prior
                    and prior.suite == suite
                    and prior.number == number
                    and prior.commit == item.commit
                    and prior.run_id == item.run_id
                    and prior.attempt == attempt,
                    "invalid previous attempt",
                )
                item = prior
            rows.append(
                dict(
                    source=asdict(item),
                    status="APPLIED",
                    targets=sorted(reports),
                    reason=None,
                )
            )
        state[suite] = rows
        receipts._check_ci(site, suite, rows, first[suite])

    (site / receipts.STATE / "receipts").mkdir(parents=True)
    builder._write(site / receipts.ROLLOUT, first)
    for suite, rows in state.items():
        builder._write(
            site / receipts.receipt_path(suite), receipts.receipt(site, suite, rows)
        )
    return receipts.validate(site, first)


def _identities(folder):
    """Allure UIDs are random. Stable case IDs and outcomes must match including retries."""
    cases = Counter()
    for path in (folder / "data/test-cases").glob("*.json"):
        case = builder._read(path)
        key = case["historyId"]
        require(isinstance(key, str) and key, "missing CI case ID")
        cases[key, case["status"]] += 1
    require(cases, "empty CI report")
    return cases


def parity(site, state, current, read_ci):
    """Rebuild the current overlapping reports privately from the same raw CI jobs.

    Never replay an arbitrary artifact ID from Pages. Compare checked Actions
    evidence with the retained record first. Ignore volatile publication dates.
    """
    checked = 0
    unavailable = 0
    for suite, rows in state.items():
        if suite == "staging":
            continue
        latest = {target: row for row in rows for target in row["targets"]}
        inputs = {}
        for target, row in latest.items():
            item = sources.Source(**row["source"])
            # A rerun is a new pending attempt. Its jobs cannot establish
            # parity with the previous attempt's retained artifact IDs.
            if item not in current:
                unavailable += 1
                continue
            if item not in inputs:
                artifacts, jobs = read_ci(item)
                try:
                    selected = ci.select_evidence(artifacts, jobs, suite, item.attempt)
                except ExpiredUpload:
                    # Previously published points stay intact after raw retention ends.
                    inputs[item] = None
                    unavailable += 1
                    continue
                inputs[item] = ci.group_artifacts(selected, suite)
                require(
                    sorted(p.as_posix() for p in inputs[item]) == row["targets"],
                    "CI target mismatch",
                )
            elif inputs[item] is None:
                unavailable += 1
                continue
            folder = site / receipts.STATE / target
            record = builder._read(folder / "runs.json")["runs"][-1]
            require(
                record["artifacts"] == inputs[item][Path(target)],
                "CI evidence mismatch",
            )
            with gzip.open(folder / f"{item.number}.json.gz") as stream:
                raw = stream.read(builder.MAX_BYTES + 1)
            require(len(raw) <= builder.MAX_BYTES, "checkpoint too large")
            with TemporaryDirectory() as work:
                rebuilt = Path(work) / "report"
                replay = ci.generate_report(
                    record, json.loads(raw), rebuilt, Path(work)
                )
                existing = ci.read_history(site / target)
                require(
                    replay["history-trend.json"] == existing["history-trend.json"]
                    and _identities(rebuilt) == _identities(site / target),
                    "CI parity",
                )
            checked += 1
    return checked, unavailable
