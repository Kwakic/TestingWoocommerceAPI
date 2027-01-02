"""Evaluate report freshness independently of the workflow that produced the tests.

All decisions use UTC and an explicit observation time. No network access or
issue writes belong here. A pending observation never closes an existing alert.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from scripts.reporting.portal import generate_portal as portal
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher.source_attempts import producer_name

SCHEDULES = {**portal.SCHEDULES, "security": (3, 6)}
BROWSERS = ("chromium", "firefox", "webkit")
ARTIFACTS = {
    "contract": ("contract",),
    "security": ("security",),
    "preflight": ("unit", "preflight"),
}
QUIET = {"healthy", "pending", "no eligible run", "outside retention", "before rollout"}


@dataclass(frozen=True)
class Check:
    """One stable incident key with public coordinates only. No raw diagnostics."""

    suite: str
    scope: str
    outcome: str
    run: int = 0
    attempt: int = 0
    commit: str = ""
    deadline: str = ""
    last_good: int = 0

    @property
    def key(self):
        if self.suite == "staging":
            return f"staging/release/{self.scope}"
        return f"ci/{self.suite}/{self.scope}"

    @property
    def failed(self):
        return self.outcome not in QUIET


def due_slot(suite, now):
    """Most recent scheduled start whose full grace period has elapsed."""
    hour, weekday = SCHEDULES[suite]
    cutoff = now.astimezone(UTC) - portal.REPORT_GRACE
    slot = cutoff.replace(hour=hour, minute=0, second=0, microsecond=0)
    if slot > cutoff:
        slot -= timedelta(days=1)
    if weekday is not None:
        slot -= timedelta(days=(slot.weekday() - weekday) % 7)
    return slot


def schedule_check(suite, runs, now):
    """A manual success must never conceal a missed scheduled execution."""
    slot = due_slot(suite, now)
    scheduled = [
        r for r in runs if r["event"] == "schedule" and r["conclusion"] != "cancelled"
    ]
    present = any(datetime.fromisoformat(r["created_at"]) >= slot for r in scheduled)
    return Check(
        suite,
        "schedule",
        "healthy" if present else "missing scheduled run",
        deadline=(slot + portal.REPORT_GRACE).isoformat(),
        last_good=next((r["id"] for r in scheduled if r["conclusion"] == "success"), 0),
    )


def observed(suite, scope, outcome, run, deadline=None, last_good=0):
    """Only trusted numeric run coordinates and a validated commit enter the summary."""
    return Check(
        suite,
        scope,
        outcome,
        run["id"],
        run["run_attempt"],
        run["head_sha"],
        deadline.isoformat() if deadline else "",
        last_good,
    )


def _job(jobs, suite, scope):
    """A selective rerun may legitimately reuse an earlier matrix job."""
    stem = f"ui-{scope}" if suite == "ui" else f"{scope}-{suite}"
    matches = [j for j in jobs if producer_name(j, suite) == f"{stem}-allure-results"]
    return max(matches, key=lambda j: j["run_attempt"], default=None)


def _job_problem(job):
    if not job or job["conclusion"] != "success":
        steps = (job.get("steps") or []) if job else []
        if any(
            s["name"] == "Run pytest" and s["conclusion"] == "failure" for s in steps
        ):
            return "tests failed"
        return "test job incomplete"
    return ""


def artifact_checks(suite, run, jobs, uploads, now):
    """Match both required archives to their upload steps, even on a partial rerun."""
    for name in ARTIFACTS[suite]:
        relevant = [j for j in jobs if j["name"].endswith(f"Shared • {name}")]
        job = _job(relevant, name, "shared")
        problem = _job_problem(job)
        if not problem:
            # GitHub purges the run's source evidence after fourteen days.
            if now >= datetime.fromisoformat(job["completed_at"]) + timedelta(days=14):
                problem = "outside retention"
            else:
                for kind, step in (
                    ("allure", "Upload Allure results"),
                    ("junit", "Publish JUnit artifact"),
                ):
                    steps = [
                        s
                        for s in job["steps"]
                        if s["name"] == step and s["conclusion"] == "success"
                    ]
                    if (
                        len(steps) != 1
                        or sum(
                            a["name"] == f"shared-{name}-{kind}-results"
                            and a["expired"] is False
                            and a["workflow_run"]["id"] == run["id"]
                            and a["workflow_run"]["head_sha"] == run["head_sha"]
                            and datetime.fromisoformat(steps[0]["started_at"])
                            <= datetime.fromisoformat(a["created_at"])
                            <= datetime.fromisoformat(steps[0]["completed_at"])
                            for a in uploads
                        )
                        != 1
                    ):
                        problem = "missing required artifact"
                        break
        yield observed(name, "shared", problem or "healthy", run)


def _staging_problem(jobs, run):
    current = {
        j["name"]: j["conclusion"]
        for j in jobs
        if j["run_attempt"] == run["run_attempt"]
    }
    if current.get("Staging reporting") == "failure":
        return "Staging export rejected or upload failed"
    if (
        current.get("Deploy temporary Staging") == "failure"
        and current.get("Staging reporting") == "success"
    ):
        return "Staging validation failed"
    if run["conclusion"] != "success" or current.get("Staging reporting") != "success":
        return "Staging execution incomplete"
    return ""


def _matches(site, target, run, attempt):
    """Compare the displayed result to the actual producer, including its job attempt."""
    row = portal.read_json(site / target / "publication.json") or {}
    if target == "staging/release":
        point = row.get("latest_complete") or {}
        return (
            point.get("run_id"),
            point.get("run_number"),
            point.get("commit"),
            point.get("attempt"),
        ) == (str(run["id"]), run["run_number"], run["head_sha"], str(attempt))
    return (
        row.get("source_run_id"),
        row.get("run_number"),
        row.get("commit"),
        row.get("source_attempt", 1),
    ) == (str(run["id"]), run["run_number"], run["head_sha"], attempt)


def report_checks(site, suite, rows, run, jobs, now, is_live):
    """Separate producer failures from overdue publication and delayed Pages delivery."""
    deadline = datetime.fromisoformat(run["updated_at"]) + portal.REPORT_GRACE
    if suite in SCHEDULES and run["event"] == "schedule":
        start = datetime.fromisoformat(run["created_at"])
        deadline = due_slot(suite, start + portal.REPORT_GRACE) + portal.REPORT_GRACE
    row = next(
        (
            r
            for r in rows
            if r["source"]["run_id"] == run["id"]
            and r["source"]["attempt"] == run["run_attempt"]
        ),
        None,
    )
    for target in sorted(receipts.targets(suite)):
        scope = {"staging": "shared", "ui": "combined"}.get(suite, target.split("/")[0])
        last_good = next(
            (
                r["source"]["run_id"]
                for r in reversed(rows)
                if target in r["targets"]
                and r["status"] == "APPLIED"
                and r["source"]["conclusion"] == "success"
            ),
            0,
        )
        attempt = run["run_attempt"]
        problem = ""
        browser_checks = {}
        if suite == "staging":
            problem = _staging_problem(jobs, run)
        elif suite == "ui":
            attempts = []
            for browser in BROWSERS:
                job = _job(jobs, suite, browser)
                issue = _job_problem(job)
                if job:
                    attempts.append(job["run_attempt"])
                browser_checks[browser] = issue
            attempt = max(attempts, default=attempt)
        else:
            job = _job(jobs, suite, scope)
            problem = _job_problem(job)
            if job:
                attempt = job["run_attempt"]
        if (
            row
            and row["status"] == "PARTIAL"
            and problem == "Staging validation failed"
        ):
            problem = "partial release"
        if not problem and row and row["status"] != "APPLIED":
            problem = {
                "UNRESOLVED": "unresolved publication",
                "ABANDONED_EXPIRED": "source expired",
                "PARTIAL": "partial release",
            }[row["status"]]
        if not problem:
            matched = (
                row
                and target in row["targets"]
                and row["source"]["commit"] == run["head_sha"]
                and row["source"]["number"] == run["run_number"]
                and _matches(site, target, run, attempt)
            )
            if not matched or not is_live(target):
                problem = (
                    "pending"
                    if now < deadline
                    else (
                        "Pages delivery overdue" if matched else "publication overdue"
                    )
                )
            else:
                summary = portal.read_summary(site / target)
                if not summary or summary.outcome in ("Skipped", "Incomplete"):
                    problem = "test results incomplete"
                elif summary.outcome == "Failed" and not any(browser_checks.values()):
                    problem = "tests failed"
        for browser, issue in browser_checks.items():
            yield observed(
                suite,
                browser,
                issue or ("pending" if problem else "healthy"),
                run,
                deadline,
                last_good,
            )
        yield observed(suite, scope, problem or "healthy", run, deadline, last_good)
