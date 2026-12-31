"""
Evaluate the mandatory PR checks and publish one merge-gate result.
Evaluates whether mandatory validation succeeded.

Called by the final ``PR Quality Gate`` job in ``pr-validation.yml``. The
workflow runs this job with ``if: always()`` so failed or skipped upstream
jobs can be evaluated rather than silently preventing the gate from running.
The script does not execute pytest, pre-commit, Docker or human code review.

Inputs:
    PR_NEEDS: JSON from GitHub Actions' ``needs`` context, containing the
        direct dependency results and the impact-analysis outputs.
    Entity registry: The framework's registered business entities, used to
        validate the selected test matrix.
    GitHub Actions job records: Fetched through ``gh api`` for the current
        repository and workflow run, using GH_TOKEN with actions: read.
        These include job conclusions, attempt numbers and step conclusions.

Policy:
    Impact analysis, static checks, Unit, offline Preflight, Shared Smoke
    and focused Shared Contract are mandatory. Entity Smoke and Integration
    are mandatory for each selected entity. Only a valid docs-only selection
    allows both entity matrices to be skipped. The independent application
    decision must explicitly authorize skipping the build and readiness job.

    A green job alone is insufficient: the expected ``Run pre-commit`` or
    ``Run pytest`` step must also have succeeded. This guards against a job
    reporting success while its required execution step was skipped. It does
    not inspect individual pytest assertions or test counts; the test runner
    remains responsible for interpreting the test execution correctly.

Output:
    A Markdown table in the Actions job summary and logs, with exit code 0
    for PASS or 1 for FAIL. GitHub branch protection must require the named
    status check to enforce this result before merging. Review approvals and
    informational workflows are separate from this automated decision.

For local development, unit-test the policy functions with synthetic job
records. Running this script directly requires the GitHub Actions context
and authenticated CLI access; it is not a local Git hook.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

# The script lives in .github/scripts/ci/. Add the checkout root so the gate
# can import the framework's entity registry without relying on the cwd.
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))


def selected_entities(outputs: dict, registered: set[str]) -> set[str]:
    """Validate the impact-analysis outputs and return the selected entities.

    Args:
        outputs: Discovery outputs containing ``mode`` and a JSON ``matrix``
            with include rows, each holding entity, team and tier strings.
        registered: All known entity names from the framework registry.

    Returns:
        A set of selected entities (empty only for a valid docs-only PR).

    Raises:
        ValueError: If the JSON, matrix structure, entries or mode are
            inconsistent with the registry. Invalid input must not allow
            required tests to be skipped.
        TypeError: If the matrix value cannot be decoded as JSON.

    Example: an affected PR with one include row for orders returns
    {"orders"}; a docs PR with an empty include list returns set().
    """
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
    # Reject duplicate/unknown entities and an empty framework registry.
    selected = {row["entity"] for row in rows}
    if not registered or len(selected) != len(rows) or selected - registered:
        raise ValueError("PR matrix disagrees with entity discovery.")
    # full: all registered entities; affected: a nonempty known selection;
    # docs: no entity jobs. The actual change-impact algorithm runs upstream.
    if (
        mode not in {"full", "affected", "docs"}
        or (mode == "docs") != (not selected)
        or (mode == "full" and selected != registered)
    ):
        raise ValueError("Selection mode disagrees with the PR matrix.")
    return selected


def test_executions() -> dict:
    """Fetch job and step records for this workflow run through GitHub CLI.

    GITHUB_REPOSITORY and GITHUB_RUN_ID identify the run. GH_TOKEN, supplied
    by the workflow, authenticates the CLI. ``filter=all`` includes earlier
    attempts; pagination avoids dropping jobs in larger matrices.

    Returns:
        Job records keyed by their displayed GitHub Actions job names,
        retaining the latest attempt of each job.

    CLI, JSON and response errors are handled by main() for the expected
    error types; unverifiable required executions must not pass the gate.
    """
    # A failed-jobs rerun can reuse successful legs from an earlier attempt
    # of this same run. Only the most recent execution of each job counts.
    endpoint = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{os.environ['GITHUB_RUN_ID']}/jobs?filter=all&per_page=100"
    pages = json.loads(
        subprocess.check_output(["gh", "api", "--paginate", "--slurp", endpoint])
    )
    return latest_executions(job for page in pages for job in page["jobs"])


def latest_executions(jobs) -> dict:
    """Keep the most recent attempt for each displayed job name.

    A rerun of failed jobs may not rerun already successful jobs. Use each
    job's own run_attempt instead of discarding earlier successful jobs.
    For example, Smoke from attempt 1 can remain valid when Integration
    is rerun in attempt 2. A newer result for the same name replaces the old.
    """
    latest = {}
    for job in jobs:
        name = job["name"]
        previous = latest.get(name)
        if previous is None or job["run_attempt"] > previous["run_attempt"]:
            latest[name] = job
    return latest


def execution_result(jobs: dict, name: str, step: str = "Run pytest") -> str:
    """Return the status of one required job and its execution step.

    Args:
        jobs: Latest GitHub job records indexed by displayed name.
        name: Exact displayed job name (including reusable workflow prefixes).
        step: Exact step name; defaults to ``Run pytest``. Static checks use
            ``Run pre-commit`` instead.

    Returns:
        ``success`` only when the job succeeded and exactly one matching
        step succeeded; otherwise a diagnostic string such as ``missing``,
        ``failure``, ``incomplete`` or ``Run pytest skipped``.

    Keep job and step names in sync with pr-validation.yml and the reusable
    runner. Renaming them without updating the gate can block a valid PR.
    """
    job = jobs.get(name)
    if job is None:
        return "missing"
    if job.get("conclusion") != "success":
        return job.get("conclusion") or "incomplete"
    steps = [s.get("conclusion") for s in job.get("steps", []) if s["name"] == step]
    if steps != ["success"]:
        return f"{step} {steps[0] if len(steps) == 1 else 'missing or ambiguous'}"
    return "success"


def evaluate(needs: dict, registered: set[str], jobs: dict) -> tuple[bool, str]:
    """Apply the PR policy without making network calls or running tests.

    Args:
        needs: GitHub's dependency results, keyed by workflow job ID.
        registered: All framework entity names.
        jobs: Latest job records, keyed by displayed job name.

    Returns:
        (passed, report): Whether every actual status equals the expected
        status, and a Markdown explanation of the decision.

    The needs context provides aggregate results (including matrices), while
    job records verify the individual execution steps. Both sources matter.
    This pure policy function can be unit-tested with synthetic inputs.
    """
    # Each entry records (check label, actual result, expected result).
    checks = []

    def require(name, actual, expected="success"):
        # Collect every decision so a failed run still shows useful diagnostics.
        checks.append((name, actual, expected))

    def result(name):
        # An absent dependency is a failure, not an implicit success.
        return needs.get(name, {}).get("result", "missing")

    # 1. Validate discovery before allowing any intentional matrix skips.
    require("Impact analysis", result("discover-entities"))
    selected = None
    if result("discover-entities") == "success":
        try:
            selected = selected_entities(
                needs["discover-entities"].get("outputs", {}), registered
            )
        except (TypeError, ValueError) as exc:
            require("Impact selection", f"invalid ({exc})", "valid")

    # 2. Static validation is required for every PR, including docs-only PRs.
    static = result("static")
    if static == "success":
        static = execution_result(jobs, "Static checks", "Run pre-commit")
    require("Static checks", static)

    # 3. Shared checks are required regardless of the entity selection.
    # Job IDs come from needs; labels form the reusable runner's display names.
    for job, label, suite in (
        ("shared-contract", "Shared Contract", "contract"),
        ("unit", "Unit tests", "unit"),
        ("preflight", "Preflight checks", "preflight"),
        ("shared-smoke", "Shared Smoke", "smoke"),
    ):
        status = result(job)
        if status == "success":
            status = execution_result(jobs, f"{label} / Shared • {suite}")
        require(label, status)

    # 4. Require aggregate matrix success AND the execution for each selected
    # entity. Only a validated empty selection expects skipped matrices.
    # selected=None means discovery was not verified, not a docs-only PR.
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

    # Validate both the selector and the actual steps. A missing output makes
    # GitHub skip an 'if' job, which must never silently authorize a merge.
    outputs = needs.get("discover-entities", {}).get("outputs", {})
    application = outputs.get("application")
    if application == "true" and outputs.get("mode") == "full":
        require("Application image", result("application"))
        for step in ("Build application image", "Verify application readiness"):
            require(step, execution_result(jobs, "Application image", step))
    elif application == "false":
        require("Application image", result("application"), "skipped")
    else:
        require("Application selection", "invalid or missing", "valid")

    # Fail closed: every required result must match the policy exactly.
    # Allure reports and human approvals are outside this automated gate.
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
    """Connect the policy to GitHub Actions and return the process status.

    PR_NEEDS and GITHUB_STEP_SUMMARY are supplied by the workflow/runner.
    The summary path is a file GitHub renders in the Actions run summary.
    A CLI retrieval error leaves no verifiable jobs, so required checks fail.
    The returned integer becomes the final job's shell exit code.
    """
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
    # Publish the same decision to the Actions summary and console logs.
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        stream.write(report + error)
    print(report + error)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
