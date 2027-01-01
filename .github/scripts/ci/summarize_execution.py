"""Write the reusable test runner's summary from pytest and upload results."""

import html
import os
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

RESULT_PRIORITY = {"passed": 0, "skipped": 1, "failed": 2}


def junit_counts(path: Path) -> Counter | None:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return None
    suites = list(root.iter("testsuite"))
    if root.tag not in {"testsuite", "testsuites"} or not suites:
        return None

    counts = Counter()
    for suite in suites:
        cases = {}
        for case in suite.findall("testcase"):
            # Pytest represents a module that could not be collected as a
            # testcase in JUnit. It never produced a test outcome.
            if case.find("error[@message='collection failure']") is not None:
                counts["collection_errors"] += 1
                continue
            if case.find("skipped[@message='collection skipped']") is not None:
                counts["collection_skips"] += 1
                continue
            # Pytest can emit both a call failure and a teardown error for a
            # single test. Count its final outcome once.
            if case.find("failure") is not None or case.find("error") is not None:
                status = "failed"
            elif case.find("skipped") is not None:
                status = "skipped"
            else:
                status = "passed"
            key = case.get("classname"), case.get("name")
            previous = cases.get(key, "passed")
            cases[key] = max((status, previous), key=RESULT_PRIORITY.get)
        counts.update(cases.values())
    return counts


def pytest_status(step: str, code: str, required: bool, counts: Counter | None) -> str:
    if step == "cancelled":
        return "Cancelled"
    if step == "skipped":
        return "Not started"
    if code == "5":
        return (
            "Failed (no eligible tests)" if required else "No eligible tests (allowed)"
        )
    if code == "0" and step == "success":
        return "Passed" if counts is not None else "Passed (JUnit results unavailable)"
    if code == "1":
        return "Failed (pytest reported failures)"
    return "Incomplete (pytest did not finish normally)"


def main() -> None:
    from EcommerceAPI.plugins.reporting import execution_type
    from EcommerceAPI.src.metadata.entity_metadata import reporting_labels

    env = os.environ
    suite = env["TEST_SUITE"]
    scope = env["TEST_SCOPE"]
    if suite == "ui":
        scope = "ui"
    elif scope == "entity":
        scope = env["TEST_ENTITY"]
    labels = reporting_labels(scope)
    counts = junit_counts(Path("reports/junit/results.xml"))
    code = env["PYTEST_EXIT_CODE"]
    status = pytest_status(
        env["PYTEST_OUTCOME"], code, env["FAIL_ON_EMPTY"] == "true", counts
    )
    if env.get("HUB_OUTCOME") == "failure":
        status = "Not started (infrastructure failure while pulling Docker Hub images)"
    elif env.get("PROVISION_OUTCOME") == "failure":
        status = "Not started (WooCommerce infrastructure setup failed)"
    profile = env.get("API_ENV") or "unavailable"
    lines = [
        "## Test execution",
        "",
        f"- Environment: {profile}",
        f"- Execution type: {execution_type()}",
        f"- Scope: {scope}",
        f"- Owning team: {labels.get('team', 'unassigned')}",
        f"- Requested suite: {suite}",
        f"- Pytest marker filter: <code>{html.escape(env['PYTEST_MARKERS'])}</code>",
        f"- Pytest result: {status}",
        f"- Job status before summary: {env['JOB_STATUS']}",
    ]
    if suite == "ui":
        lines.append(f"- Browser: {env['TEST_BROWSER']}")
    if counts is None:
        lines.append("- Passed, failed and skipped counts unavailable.")
    elif any(counts[key] for key in RESULT_PRIORITY) or code in {"0", "5"}:
        qualifier = " (available records)" if code not in {"0", "5"} else ""
        lines.append(
            "- Reported tests"
            + qualifier
            + ": "
            + ", ".join(
                f"{counts[key]} {key}" for key in ("passed", "failed", "skipped")
            )
        )
    else:
        lines.append("- No test outcomes were recorded in JUnit.")

    if counts and (counts["collection_errors"] or counts["collection_skips"]):
        lines.append(
            f"- Collection errors: {counts['collection_errors']}. "
            f"Collection skips: {counts['collection_skips']}."
        )

    lines.extend(["", "### Artifacts uploaded by this job", ""])
    uploads = (
        ("Raw Allure results", "ALLURE"),
        ("JUnit results", "JUNIT"),
        ("Structured logs", "LOGS"),
        ("Playwright traces", "TRACES"),
    )
    available = [
        f"- [{label}]({env[f'{key}_URL']})"
        for label, key in uploads
        if env.get(f"{key}_UPLOAD") == "success" and env.get(f"{key}_URL")
    ]
    lines.extend(available or ["No confirmed artifact uploads."])
    if any(env.get(f"{key}_UPLOAD") == "failure" for _, key in uploads):
        lines.append("- At least one artifact upload failed. See the job log.")
    with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
