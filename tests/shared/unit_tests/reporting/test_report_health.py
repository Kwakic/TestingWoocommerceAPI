"""Rehearse operational deadlines, producer attribution and rejected Staging exports."""

from datetime import UTC, datetime, timedelta

import pytest

from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher.publisher_sources import source
from scripts.reporting.verification import report_health as health
from .helpers import PUBLISHED, read, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]


@pytest.mark.parametrize(
    "suite,hour", [("regression", 2), ("performance", 4), ("security", 3)]
)
def test_schedule_requires_a_real_run_at_the_deadline(suite, hour):
    slot = datetime(2027, 1, 3, hour, tzinfo=UTC)  # Sunday
    deadline = slot + timedelta(hours=2)
    assert health.due_slot(suite, deadline - timedelta(seconds=1)) < slot
    assert health.due_slot(suite, deadline) == slot
    run = dict(
        id=1, event="schedule", conclusion="success", created_at=slot.isoformat()
    )
    assert not health.schedule_check(suite, [run], deadline).failed
    for recent in (
        [],
        [run | dict(event="workflow_dispatch")],
        [run | dict(conclusion="cancelled")],
    ):
        check = health.schedule_check(suite, recent, deadline)
        assert check.failed and check.deadline == deadline.isoformat()


def delivery(
    site, run, elapsed=0, live=True, reporting="success", validation="success"
):
    jobs = [
        dict(name=name, conclusion=outcome, run_attempt=run["run_attempt"])
        for name, outcome in [
            ("Staging reporting", reporting),
            ("Deploy temporary Staging", validation),
        ]
    ]
    rows = read(site / receipts.receipt_path("staging"))["attempts"]
    (check,) = health.report_checks(
        site,
        "staging",
        rows,
        run | dict(updated_at=PUBLISHED.isoformat()),
        jobs,
        PUBLISHED + timedelta(seconds=elapsed),
        lambda _: live,
    )
    return check


def test_rejected_optional_export_preserves_history_and_recovers(batch):
    prior = batch.release(11)
    site, _ = batch(None, prior)
    rejected = batch.release(12)
    item = source(rejected)
    valid = batch.pending[item]

    def blocked():
        raise ValueError("private diagnostic")

    batch.pending[item] = blocked
    bad, decision = batch(site, rejected)
    assert decision.exit_code == 1
    assert snapshot(bad / "staging") == snapshot(site / "staging")
    alert = delivery(bad, rejected | dict(conclusion="failure"), reporting="failure")
    assert alert.outcome == "Staging export rejected or upload failed"
    assert alert.last_good == prior["id"] and alert.run == rejected["id"]
    assert delivery(bad, rejected).outcome == "unresolved publication"
    assert "private diagnostic" not in repr(alert)
    batch.pending[item] = valid
    fixed, result = batch(bad, rejected)
    assert result.exit_code == 0 and delivery(fixed, rejected).outcome == "healthy"
    trend = read(fixed / "staging/release/history/history-trend.json")
    assert [r["buildOrder"] for r in trend] == [12, 11]


@pytest.mark.parametrize(
    "change",
    [{"head_sha": "c" * 40}, {"run_attempt": 2}, {"id": 1}, {"run_number": 15}],
)
def test_a_different_publication_does_not_clear_an_alert(batch, change):
    run = batch.release(11)
    site, _ = batch(None, run)
    assert delivery(site, run | change, 7199).outcome == "pending"
    assert delivery(site, run | change, 7200).outcome == "publication overdue"
    assert delivery(site, run, 7200, live=False).outcome == "Pages delivery overdue"
    assert delivery(site, run, 800000).outcome == "healthy"


@pytest.mark.parametrize(
    "problem,reason",
    [("UI", "Staging validation failed"), ("Smoke", "partial release")],
)
def test_failed_release_alert_is_immediate_even_after_publication(
    batch, problem, reason
):
    run = batch.release(11, problem=problem)
    site, _ = batch(None, run)
    assert delivery(site, run, validation="failure").outcome == reason


def test_failed_matrix_leg_uses_browser_owner_and_holds_recovery(batch):
    run = batch.ci(11, "ui", "webkit")
    site, _ = batch(None, run)
    rows = read(site / receipts.receipt_path("ui"))["attempts"]
    jobs = [
        dict(
            name=f"Playwright UI Tests ({browser}) / Test •",
            run_attempt=1,
            conclusion="success",
        )
        for browser in health.BROWSERS
    ]
    jobs[1].update(
        conclusion="failure", steps=[dict(name="Run pytest", conclusion="failure")]
    )

    def check(attempt, live):
        current = run | dict(run_attempt=attempt, updated_at=PUBLISHED.isoformat())
        return {
            c.scope: c.outcome
            for c in health.report_checks(
                site, "ui", rows, current, jobs, PUBLISHED, lambda _: live
            )
        }

    assert check(1, True) == dict(
        combined="healthy", chromium="healthy", firefox="tests failed", webkit="healthy"
    )
    jobs.append(jobs[1] | dict(run_attempt=2, conclusion="success", steps=[]))
    assert check(2, False)["firefox"] == "pending"


@pytest.mark.parametrize(
    "problem", ["missing", "expired", "prior", "wrong-run", "duplicate", "none", "old"]
)
def test_artifact_only_suites_match_the_actual_upload_window(problem):
    now = PUBLISHED.isoformat()
    job = dict(
        name="test / Shared • contract",
        run_attempt=1,
        conclusion="success",
        completed_at=now,
        steps=[
            dict(name=name, started_at=now, completed_at=now, conclusion="success")
            for name in ("Publish JUnit artifact", "Upload Allure results")
        ],
    )
    run = dict(id=44, run_attempt=1, head_sha="1" * 40)
    uploads = [
        dict(
            name=f"shared-contract-{kind}-results",
            workflow_run=run,
            created_at=now,
            expired=False,
        )
        for kind in ("allure", "junit")
    ]
    if problem == "missing":
        uploads.pop()
    elif problem == "expired":
        uploads[0]["expired"] = True
    elif problem == "prior":
        uploads[0]["created_at"] = (PUBLISHED - timedelta(hours=1)).isoformat()
    elif problem == "wrong-run":
        uploads[0]["workflow_run"] = dict(id=12)
    elif problem == "duplicate":
        uploads.append(uploads[0])
    when = PUBLISHED + timedelta(days=14 if problem == "old" else 0)
    (check,) = health.artifact_checks("contract", run, [job], uploads, when)
    assert check.outcome == {"none": "healthy", "old": "outside retention"}.get(
        problem, "missing required artifact"
    )
