"""Check the PR selection, required job results and individual test executions."""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def selected_entities(outputs: dict, registered: set[str]) -> set[str]:
    mode = outputs.get("mode")
    matrix = json.loads(outputs.get("matrix", ""))
    if not isinstance(matrix, dict) or set(matrix) != {"include"}:
        raise ValueError("Expected an include-only PR matrix.")
    rows = matrix["include"]
    if not isinstance(rows, list) or any(
        not isinstance(row, dict)
        or set(row) != {"entity", "team", "tier"}
        or not all(isinstance(v, str) and v.strip() for v in row.values())
        for row in rows
    ):
        raise ValueError("Invalid PR matrix entries.")
    selected = {row["entity"] for row in rows}
    if not registered or len(selected) != len(rows) or selected - registered:
        raise ValueError("PR matrix disagrees with entity discovery.")
    if (
        mode not in {"full", "affected", "docs"}
        or (mode == "docs") != (not selected)
        or (mode == "full" and selected != registered)
    ):
        raise ValueError("Selection mode disagrees with the PR matrix.")
    return selected


def test_executions() -> dict:
    # A failed-jobs rerun can reuse successful legs from an earlier attempt
    # of this same run. Only the most recent execution of each job counts.
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/jobs?filter=all&per_page=100"
    pages = json.loads(
        subprocess.check_output(["gh", "api", "--paginate", "--slurp", endpoint])
    )
    return latest_executions(job for page in pages for job in page["jobs"])


def latest_executions(jobs) -> dict:
    latest = {}
    for job in jobs:
        name = job["name"]
        previous = latest.get(name)
        if previous is None or job["run_attempt"] > previous["run_attempt"]:
            latest[name] = job
    return latest


def execution_result(jobs: dict, name: str) -> str:
    job = jobs.get(name)
    if job is None:
        return "missing"
    if job.get("conclusion") != "success":
        return job.get("conclusion") or "incomplete"
    steps = [
        s.get("conclusion") for s in job.get("steps", []) if s["name"] == "Run pytest"
    ]
    if steps != ["success"]:
        return f"pytest {steps[0] if len(steps) == 1 else 'missing or ambiguous'}"
    return "success"


def evaluate(needs: dict, registered: set[str], jobs: dict) -> tuple[bool, str]:
    checks = []

    def require(name, actual, expected="success"):
        checks.append((name, actual, expected))

    def result(name):
        return needs.get(name, {}).get("result", "missing")

    require("Impact analysis", result("discover-entities"))
    selected = None
    if result("discover-entities") == "success":
        try:
            selected = selected_entities(
                needs["discover-entities"].get("outputs", {}), registered
            )
        except (TypeError, ValueError) as exc:
            require("Impact selection", f"invalid ({exc})", "valid")

    for job, label, suite in (
        ("unit", "Unit tests", "unit"),
        ("preflight", "Preflight checks", "preflight"),
        ("shared-smoke", "Shared Smoke", "smoke"),
    ):
        status = result(job)
        if status == "success":
            status = execution_result(jobs, f"{label} / Shared • {suite}")
        require(label, status)

    for lane, label in (("smoke", "Smoke"), ("integration", "Integration")):
        require(
            f"{label} matrix",
            result(lane),
            "skipped" if selected == set() else "success",
        )
        for entity in sorted(selected or ()):
            require(
                f"{label} • {entity}",
                execution_result(jobs, f"{label} • {entity} / Test • {entity}"),
            )

    passed = all(actual == expected for _, actual, expected in checks)
    lines = [
        f"## PR Quality Gate — {'PASS' if passed else 'FAIL'}",
        "",
        "| Required check | Expected | Actual |",
        "| --- | --- | --- |",
        *(f"| {name} | {expected} | {actual} |" for name, actual, expected in checks),
    ]
    if selected is not None:
        unselected = ", ".join(sorted(registered - selected)) or "none"
        lines.extend(["", f"Intentionally unselected entities: {unselected}."])
    return passed, "\n".join(lines) + "\n"


def main() -> int:
    from EcommerceAPI.src.metadata.entity_metadata import discover_framework_entities

    try:
        jobs = test_executions()
        error = ""
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        jobs = {}
        error = f"\nCould not verify this run's GitHub Actions job records ({type(exc).__name__}).\n"
    passed, report = evaluate(
        json.loads(os.environ["PR_NEEDS"]), set(discover_framework_entities()), jobs
    )
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        stream.write(report + error)
    print(report + error)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
