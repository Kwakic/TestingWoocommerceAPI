"""Strict local Staging ledger and Allure 2 history contracts.

The ledger tracks complete points beyond the native chart window. It also
records the latest verified attempt, which may have stopped before UI.
Only JSON that passes these checks may enter the next Allure invocation.
"""

from collections import Counter
from hashlib import sha256
import json
import re

from scripts.staging.allure_export import FAILURES, STATUSES
from scripts.reporting.verification.verify_staging_artifacts import (
    MAX_BYTES,
    MAX_FILES,
    validate_record,
)

CLI_VERSION = "2.29.0"
TRENDS = (
    "history-trend.json",
    "duration-trend.json",
    "categories-trend.json",
    "retry-trend.json",
)
NAMES = (*TRENDS, "history.json")
COUNT_KEYS = {*STATUSES.values(), "unknown", "total"}


class HistoryError(ValueError):
    """Report a fixed rejection category without echoing untrusted data."""


def require(condition, reason="invalid Staging history"):
    """Fail closed with a diagnostic that can be printed by the CLI."""
    if not condition:
        raise HistoryError(reason)


def digest(value):
    """Hash ordered JSON independently of file formatting and filesystem dates."""
    return sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def key(run):
    """Use workflow order. A decimal attempt string must compare numerically."""
    return run["run_number"], int(run["attempt"])


def title(run):
    """Distinguish synthetic charts and the retained attempt in Allure tooltips."""
    prefix = "Synthetic Staging" if run["synthetic"] else "Staging"
    return f"{prefix} release #{run['run_number']} (attempt {run['attempt']})"


def check_source(run, synthetic):
    """Require explicit provenance and coverage even for legacy verifier inputs."""
    validate_record(run)
    require(run.get("synthetic") is synthetic, "missing or wrong source type")
    require(
        run.get("complete") is (run["export"] == "OK"),
        "missing or inconsistent completeness",
    )
    require(run["complete"] or run["release"] == "FAIL")


def ledger(points, latest, history, before, synthetic):
    """Keep the original reviewed hashes for replay and a hash of each entire record."""
    return {
        "environment": "staging",
        "synthetic": synthetic,
        "allure_version": CLI_VERSION,
        "points": [{"record": r, "content_sha256": digest(r)} for r in points],
        "latest_complete": points[-1] if points else None,
        "latest_successful": next(
            (r for r in reversed(points) if r["release"] == "PASS"), None
        ),
        "latest_attempt": latest,
        "history_sha256": digest(history),
        "before_sha256": digest(before),
    }


def check_ledger(data, history, before, synthetic):
    """Cross-check source uniqueness, ordering, checkpoint and current history."""
    points = [p["record"] for p in data["points"]]
    latest = data["latest_attempt"]
    for run in [*points, latest]:
        check_source(run, synthetic)
    numbers = [r["run_number"] for r in points]
    require(numbers == sorted(set(numbers)) and all(r["complete"] for r in points))
    require(len({r["run_id"] for r in points}) == len(points))
    require(not points or key(latest) >= key(points[-1]))
    if latest["complete"]:
        require(points and latest == points[-1])
    else:
        for point in points:
            check_identity(point, latest)
    expected = ledger(points, latest, history, before, synthetic)
    # Local 2C.4.2 reports predate the derived success pointer. Upgrade on
    # the next actual change, preserving byte-for-byte duplicate handling.
    if "latest_successful" not in data:
        del expected["latest_successful"]
    require(
        digest(data) == digest(expected),
        "ledger or history checksum mismatch",
    )
    return points, latest


def check_identity(previous, run):
    """Prevent reusing a run number or ID for a different source or payload."""
    if (
        previous["run_number"] == run["run_number"]
        or previous["run_id"] == run["run_id"]
    ):
        require(
            all(previous[k] == run[k] for k in ("run_id", "run_number", "commit")),
            "conflicting workflow identity",
        )
        if key(previous) == key(run):
            require(previous == run, "conflicting content for the same attempt")


def action(points, latest, run):
    """Decide how to update a single pre-latest checkpoint, without modifying it."""
    for prior in points + ([latest] if latest else []):
        check_identity(prior, run)
    if run in points or latest == run:
        return "unchanged" if run["complete"] else "partial-unchanged"
    number = run["run_number"]
    if latest and latest["run_number"] == number:
        require(key(run) > key(latest), "stale attempt")
    if not run["complete"]:
        require(not latest or key(run) > key(latest), "stale partial attempt")
        return "partial"
    if not points or number > points[-1]["run_number"]:
        return "append"
    if number == points[-1]["run_number"]:
        require(key(run) > key(points[-1]), "stale attempt")
        return "replace"
    require(
        all(p["run_number"] != number for p in points),
        "older point replacement blocked",
    )
    require(
        len(points) == 1 or number > points[-2]["run_number"],
        "outside replay checkpoint",
    )
    return "insert"


def _numbers(values, keys):
    require(isinstance(values, dict) and values.keys() == keys)
    require(all(type(v) is int and 0 <= v < 2**63 for v in values.values()))


def _counts(data):
    _numbers(data, COUNT_KEYS)
    require(data["unknown"] == 0 and data["total"] > 0)
    require(data["total"] == sum(data[s] for s in STATUSES.values()))


def _case(case, limit):
    require(set(case) == {"statistic", "items"})
    _counts(case["statistic"])
    items = case["items"]
    require(isinstance(items, list) and 0 < len(items) <= limit)
    counts = Counter()
    for item in items:
        status = item["status"]
        require(re.fullmatch("[0-9a-f]{1,16}", item["uid"]))
        require(status in STATUSES.values())
        fields = {"status", "time", "uid"}
        if status in ("failed", "broken"):
            fields.add("statusDetails")
            require(
                item["statusDetails"]
                in FAILURES["FAIL" if status == "failed" else "ERROR"]
            )
        require(set(item) == fields)
        time = item["time"]
        _numbers(time, {"start", "stop", "duration"})
        require(time["stop"] - time["start"] == time["duration"])
        counts[status] += 1
    # Native statistics can span more runs than the retained items.
    require(all(case["statistic"][k] >= v for k, v in counts.items()))


def check_history(history, points, limit):
    """Reject arbitrary paths, links in JSON, unknown fields and oversized histories."""
    if not points:
        require(history == {})
        return
    require(
        isinstance(history, dict)
        and set(history) == set(NAMES)
        and len(json.dumps(history)) <= MAX_BYTES
    )
    cases = history["history.json"]
    require(isinstance(cases, dict) and 0 < len(cases) <= MAX_FILES)
    for identity, case in cases.items():
        require(re.fullmatch("[0-9a-f]{64}", identity))
        _case(case, min(limit, len(points)))
        require(case["statistic"]["total"] <= len(points))
    runs = points[-limit:][::-1]
    for name in TRENDS:
        trend = history[name]
        require(isinstance(trend, list) and len(trend) == len(runs))
        for item, run in zip(trend, runs):
            require(set(item) == {"buildOrder", "reportName", "data"})
            require(
                type(item["buildOrder"]) is int
                and item["buildOrder"] == run["run_number"]
            )
            require(item["reportName"] == title(run))
            data = item["data"]
            if name == "history-trend.json":
                _counts(data)
                require(data["total"] <= MAX_FILES)
            elif name == "duration-trend.json":
                _numbers(data, {"duration"})
            elif name == "retry-trend.json":
                _numbers(data, {"run", "retry"})
                require(data["retry"] == 0 and 0 < data["run"] <= MAX_FILES)
            else:
                require(set(data) <= {"Product defects", "Test defects"})
                _numbers(data, set(data))
