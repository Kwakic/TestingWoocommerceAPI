"""Independently compare Actions, the committed Pages tree and the public site."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import urlopen

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from scripts.reporting.allure.staging_history import require
from scripts.reporting.portal.generate_portal import REPORT_GRACE
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import (
    github_sources as github,
    publication_receipts as receipts,
    publisher_sources as sources,
)
from scripts.reporting.verification import report_health as health
from scripts.staging import sanitization
from EcommerceAPI.src.metadata.entity_metadata import (
    PLATFORM_TEAM,
    TEAM_REVIEWERS,
    reporting_labels,
)

PUBLIC = "https://kwakic.github.io/TestingWoocommerceAPI/"
WORKFLOWS = {
    **github.WORKFLOWS,
    "contract": 273393221,
    "security": 273393228,
    "preflight": 273393225,
    "publisher": 308278769,
    "pages": 271184863,
}
EXTRA_EVENTS = {
    "contract": {"push", "workflow_dispatch"},
    "security": {"schedule", "workflow_dispatch"},
    "preflight": {"workflow_dispatch"},
    "publisher": {"workflow_run"},
    "pages": {"dynamic"},
}


def recent(suite):
    """Select by trusted workflow and branch. Never let a PR or preview clear an alert."""
    branch = "gh-pages" if suite == "pages" else "main"
    workflow = WORKFLOWS[suite]
    paths = {
        "pages": "dynamic/pages/pages-build-deployment",
        "publisher": ".github/workflows/dashboard-publisher.yml",
        "staging": sources.CD_PATH,
    }
    path = paths.get(suite, f".github/workflows/{suite}.yml")
    events = (
        EXTRA_EVENTS[suite] if suite in EXTRA_EVENTS else sources.PRODUCERS[path][1]
    )
    result = github.get(
        f"actions/workflows/{workflow}/runs?branch={branch}&status=completed&per_page=30"
    )
    eligible = []
    for run in result["workflow_runs"]:
        if run["event"] not in events or run["conclusion"] in (
            "skipped",
            "cancelled",
            "neutral",
        ):
            continue
        require(
            run["path"] == path
            and run["workflow_id"] == workflow
            and run["head_branch"] == branch
            and run["status"] == "completed"
            and all(
                run[k]["id"] == sources.REPOSITORY_ID
                and run[k]["full_name"] == sources.REPOSITORY
                for k in ("repository", "head_repository")
            )
            and all(
                type(run[k]) is int and run[k] > 0
                for k in ("id", "run_number", "run_attempt")
            )
            and re.fullmatch("[0-9a-f]{40}", run["head_sha"])
        )
        eligible.append(run)
    return sorted(eligible, key=lambda r: r["run_number"], reverse=True)


def live_file(site, relative):
    """Use only destinations derived from the registry. Never send Actions credentials."""
    expected = (site / relative).read_bytes()
    try:
        with urlopen(PUBLIC + relative, timeout=12) as response:
            return (
                response.geturl() == PUBLIC + relative
                and response.read(len(expected) + 1) == expected
            )
    except HTTPError as exc:
        if exc.code == 404:
            return False
        raise


def inspect_suite(site, suite, first, state, now):
    """Collect a run's jobs across retries without downloading any test artifacts."""
    runs = recent(suite)
    if suite in health.SCHEDULES:
        yield health.schedule_check(suite, runs, now)
    if not runs:
        yield health.Check(suite, "workflow", "no eligible run")
        return
    if runs[0]["run_number"] < first.get(suite, 1):
        yield health.Check(suite, "workflow", "before rollout")
        return
    run = runs[0]
    if suite in {"publisher", "pages"}:
        outcome = (
            "healthy"
            if run["conclusion"] == "success"
            else "publication workflow failed"
        )
        yield health.observed(suite, "workflow", outcome, run)
        return
    endpoint = f"actions/runs/{run['id']}"
    jobs = sources._inventory(
        github.pages(endpoint + "/jobs?filter=all&per_page=100"), "jobs"
    )
    require(
        all(
            j["run_id"] == run["id"]
            and j["head_sha"] == run["head_sha"]
            and 0 < j["run_attempt"] <= run["run_attempt"]
            and j["status"] == "completed"
            for j in jobs
        )
    )
    if suite in health.ARTIFACTS:
        uploads = sources._inventory(
            github.pages(endpoint + "/artifacts?per_page=100"), "artifacts"
        )
        checks = list(health.artifact_checks(suite, run, jobs, uploads, now))
    else:

        def live(target):
            return all(
                live_file(site, f"{target}/{filename}")
                for filename in ("publication.json", "widgets/summary.json")
            )

        checks = list(
            health.report_checks(site, suite, state[suite], run, jobs, now, live)
        )
    yield from checks
    # A separate quality gate or HTML generation step can fail after pytest passed.
    if run["conclusion"] != "success" and not any(c.failed for c in checks):
        yield health.observed(suite, "workflow", "producer workflow failed", run)
    elif all(c.outcome == "healthy" for c in checks):
        yield health.observed(suite, "workflow", "healthy", run)


def scan(site, first, now):
    """Keep independent checks visible on a partial API outage. Never infer recovery."""
    state = receipts.validate(site, first)
    checks = []

    def inspect(suite):
        try:
            return [
                *inspect_suite(site, suite, first, state, now),
                health.Check(suite, "monitor", "healthy"),
            ]
        except Exception:
            # Even a remote exception message can contain untrusted diagnostics.
            return [health.Check(suite, "monitor", "inspection failed")]

    with ThreadPoolExecutor(max_workers=4) as pool:
        for group in pool.map(inspect, sorted(WORKFLOWS)):
            checks.extend(group)
    return checks


def rehearse_rejection():
    """Run the actual export guard with one clean and one deliberately unsafe input."""
    runtime = {
        key: f"disposable-guard-{i}-value" for i, key in enumerate(sanitization.SECRETS)
    }
    with TemporaryDirectory() as work:
        folder = Path(work)
        case = folder / "sample-result.json"
        case.write_text(
            json.dumps({"uuid": "sample", "name": "clean"}), encoding="utf-8"
        )
        require(sanitization.check_allure_results(folder, runtime) == 1)
        value = next(iter(runtime.values()))
        case.write_text(json.dumps({"uuid": "sample", "name": value}), encoding="utf-8")
        try:
            sanitization.check_allure_results(folder, runtime)
        except sanitization.UnsafeReport as error:
            require(error.categories == {"credential": 1} and value not in str(error))
            return
        raise ValueError("Expected the guard to reject the synthetic export")


def details(check):
    """Build the same reviewable message for the Actions summary and issue."""
    base = f"https://github.com/{sources.REPOSITORY}/actions/runs/"
    qa = check.outcome in {"tests failed", "Staging validation failed"}
    team = (
        reporting_labels(check.scope).get("team", PLATFORM_TEAM)
        if qa
        else PLATFORM_TEAM
    )
    owner = team if qa else "DevOps"
    lines = [
        f"**{check.key}** — {check.outcome}",
        f"Owner — {owner} {TEAM_REVIEWERS[team]}",
    ]
    if check.run:
        lines.append(
            f"[Source attempt]({base}{check.run}/attempts/{check.attempt}) · Commit `{check.commit}`"
        )
    if check.deadline:
        lines.append(f"Publication deadline (UTC) — {check.deadline}")
    if check.last_good:
        lines.append(f"[Last successful source]({base}{check.last_good})")
    lines.append(
        "[Reporting runbook](https://github.com/"
        + sources.REPOSITORY
        + "/blob/main/docs/ci/README_ALLURE.md#operational-monitor)"
    )
    return "\n\n".join(lines)


def portal_check(site, tip, now):
    """Keep the other findings if the public homepage itself is unreachable."""
    deadline = datetime.fromisoformat(tip["commit"]["committer"]["date"]) + REPORT_GRACE
    try:
        delivered = all(live_file(site, p) for p in ("index.html", "style.css"))
    except OSError:
        outcome = "Pages request failed"
    else:
        outcome = "healthy" if delivered else "pending"
        if not delivered and now >= deadline:
            outcome = "Pages delivery overdue"
    return health.Check("site", "portal", outcome, deadline=deadline.isoformat())


def main():
    """Publish a fixed-format summary even when inspection fails before any suite."""
    if (
        os.environ["GITHUB_REPOSITORY"] != sources.REPOSITORY
        or os.environ["GITHUB_REF"] != "refs/heads/main"
    ):
        return 1
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        rehearse_rejection()
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
            print(
                "Synthetic rehearsal passed. Clean export accepted and unsafe export rejected. No upload or issue writes.",
                file=summary,
            )
    try:
        with TemporaryDirectory() as work:
            site = Path(work) / "site"
            revision = hosted.snapshot(Path("pages-base"), site)
            first = json.loads(
                Path(__file__).with_name("publisher-rollout.json").read_bytes()
            )["first"]
            now = datetime.now(UTC)
            checks = scan(site, first, now)
            tip = github.get(f"commits/{revision}")
            require(tip["sha"] == revision)
            checks.append(portal_check(site, tip, now))
            # A new Pages commit during the scan can make valid responses differ.
            # Hold all transitions until the next consistent snapshot.
            if github.current_base() == revision:
                checks.append(health.Check("site", "monitor", "healthy"))
            else:
                checks = [health.Check("site", "monitor", "pending")]
    except Exception:
        checks = [health.Check("site", "monitor", "inspection failed")]
    failed = [c for c in checks if c.failed]
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print("## Operational reporting checks", file=summary)
        print("\n| Destination | Result |\n|---|---|", file=summary)
        for check in checks:
            print(f"| {check.key} | {check.outcome} |", file=summary)
        for check in failed:
            print("\n" + details(check), file=summary)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        print(
            "checks=" + json.dumps([vars(c) for c in checks], separators=(",", ":")),
            file=output,
        )
        print("failed=" + str(bool(failed)).lower(), file=output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
