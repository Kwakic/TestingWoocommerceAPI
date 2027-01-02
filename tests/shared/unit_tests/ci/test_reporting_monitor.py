"""Verify the Actions monitor and issue lifecycle without contacting GitHub."""

from importlib import import_module
import json
import re

import pytest
import yaml

from scripts.reporting.verification.report_health import Check
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


@pytest.fixture
def monitor(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts/ci"))
    monkeypatch.setenv("GITHUB_REPOSITORY", "Kwakic/TestingWoocommerceAPI")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "schedule")
    return import_module("reporting_monitor")


@pytest.fixture
def issues(monitor):
    return import_module("reporting_issues")


def test_monitor_has_an_independent_clock_and_separate_opt_in_writer(monitor):
    def spec(name):
        return yaml.load(
            (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8"),
            Loader=yaml.BaseLoader,
        )

    wf = spec("reporting-monitor")
    assert wf["permissions"] == {}
    assert wf["on"]["schedule"] == [{"cron": "17 * * * *"}]
    assert wf["on"]["workflow_run"]["branches"] == ["main"]
    assert {
        spec(
            {"staging": "continuous-delivery", "publisher": "dashboard-publisher"}.get(
                s, s
            )
        )["name"]
        for s in monitor.WORKFLOWS
        if s != "pages"
    } == set(wf["on"]["workflow_run"]["workflows"])
    assert wf["concurrency"]["cancel-in-progress"] == "false"
    jobs = wf["jobs"]
    assert jobs["inspect"]["permissions"] == dict(contents="read", actions="read")
    assert jobs["sync"]["permissions"] == dict(contents="read", issues="write")
    assert jobs["health"]["permissions"] == {}
    assert (
        "workflow_dispatch" in jobs["sync"]["if"]
        and "vars.QA_REPORTING_ALERTS == 'enabled'" in jobs["sync"]["if"]
    )
    assert (
        "github.event.workflow_run.head_repository.full_name == github.repository"
        in jobs["inspect"]["if"]
    )
    for job in jobs.values():
        for step in job["steps"]:
            if action := step.get("uses"):
                assert re.fullmatch(
                    "actions/(checkout|setup-python)@[a-f0-9]{40}", action
                )
                if action.startswith("actions/checkout"):
                    assert step["with"]["persist-credentials"] == "false"
                    assert step["with"]["ref"] in {"${{ github.sha }}", "gh-pages"}


def test_only_latest_trusted_run_is_eligible(monitor, monkeypatch):
    repo = dict(id=monitor.sources.REPOSITORY_ID, full_name=monitor.sources.REPOSITORY)
    run = dict(
        id=81,
        head_branch="main",
        head_sha="1" * 40,
        event="push",
        run_number=12,
        run_attempt=1,
        path=monitor.sources.CD_PATH,
        workflow_id=monitor.WORKFLOWS["staging"],
        status="completed",
        repository=repo,
        head_repository=repo,
        conclusion="failure",
    )
    rows = [
        run | dict(run_number=11),
        run,
        run | dict(event="pull_request"),
        run | dict(conclusion="cancelled"),
    ]
    monkeypatch.setattr(
        monitor.github, "get", lambda endpoint: dict(workflow_runs=rows)
    )
    assert [r["run_number"] for r in monitor.recent("staging")] == [12, 11]
    rows.append(run | dict(head_repository=repo | dict(id=123)))
    with pytest.raises(ValueError):
        monitor.recent("staging")


@pytest.mark.parametrize(
    "event,enabled",
    [("workflow_dispatch", "enabled"), ("schedule", ""), ("workflow_run", "true")],
)
def test_no_issue_mutations_without_opt_in(issues, event, enabled, monkeypatch):
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("QA_REPORTING_ALERTS", enabled)
    monkeypatch.setattr(
        issues.github, "pages", lambda _: pytest.fail("unexpected issue access")
    )
    with pytest.raises(ValueError):
        issues.main()


def test_create_update_deduplicate_hold_and_close(issues, monkeypatch):
    monkeypatch.setenv("QA_REPORTING_ALERTS", "enabled")
    incident = Check(
        "smoke",
        "orders",
        "tests failed",
        42,
        1,
        "a" * 40,
        "2027-01-03T04:00:00+00:00",
        41,
    )
    posts = []
    current = []
    monkeypatch.setattr(issues.github, "pages", lambda _: [[], current])

    def send(args, **kw):
        assert args[0:2] == ["gh", "api"] and kw["check"] and kw["capture_output"]
        posts.append((args[2], args[4], json.loads(kw["input"])))

    monkeypatch.setattr(issues.subprocess, "run", send)

    def sync(**changes):
        monkeypatch.setenv("CHECKS", json.dumps([vars(incident) | changes]))
        issues.main()

    sync()
    endpoint, method, payload = posts.pop()
    assert endpoint.endswith("/issues") and method == "POST"
    assert all(
        x in payload["body"]
        for x in (
            "purchase team",
            "/42/attempts/1",
            "/41",
            "2027-01-03T04:00:00",
            "a" * 40,
        )
    )
    current.append(dict(**payload, number=7, user=dict(login="github-actions[bot]")))
    sync()
    assert not posts
    sync(outcome="unresolved publication")
    endpoint, method, payload = posts.pop()
    assert (
        endpoint.endswith("/issues/7")
        and method == "PATCH"
        and "DevOps" in payload["body"]
    )
    for status in ("pending", "outside retention", "no eligible run", "before rollout"):
        sync(outcome=status)
    assert not posts
    sync(outcome="healthy", run=43)
    assert posts == [
        (endpoint, "PATCH", dict(state="closed", state_reason="completed"))
    ]


@pytest.mark.parametrize(
    "change",
    [dict(user=dict(login="human")), dict(pull_request={}), dict(body="unrelated")],
)
def test_human_issues_and_prs_are_untouched(issues, change):
    c = Check("staging", "shared", "healthy")
    existing = dict(
        user=dict(login="github-actions[bot]"),
        number=22,
        title=issues.PREFIX + c.key,
        body=f"<!-- qa-monitor:{c.key} -->\ntext",
    )
    assert not list(issues.changes({c.key: c}, [existing | change]))


@pytest.mark.parametrize(
    "change",
    [
        dict(scope="orders\n@someone"),
        dict(outcome="failed [text](url)"),
        dict(commit="bad"),
        dict(run=True),
        dict(suite="prod"),
    ],
)
def test_reject_unsafe_issue_inputs(issues, change):
    row = vars(Check("ui", "webkit", "tests failed", 87, 1, "a" * 40))
    with pytest.raises(ValueError):
        issues.parse(json.dumps([row | change]))


def test_manual_rehearsal_and_sanitized_inspection_error(
    monitor, issues, monkeypatch, tmp_path
):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "workflow_dispatch")
    for key in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT"):
        monkeypatch.setenv(key, str(tmp_path / key))

    def unavailable(*args):
        raise ValueError("private diagnostic")

    monkeypatch.setattr(monitor.hosted, "snapshot", unavailable)
    assert monitor.main() == 0
    text = (tmp_path / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8")
    assert "Synthetic rehearsal passed" in text and "inspection failed" in text
    assert "private diagnostic" not in text and "disposable-guard" not in text
    result = dict(
        line.split("=", 1)
        for line in (tmp_path / "GITHUB_OUTPUT").read_text().splitlines()
    )
    assert result["failed"] == "true"
    assert list(issues.parse(result["checks"])) == ["ci/site/monitor"]


def test_one_unavailable_source_cannot_close_other_incidents(monitor, monkeypatch):
    monkeypatch.setattr(monitor.receipts, "validate", lambda *_: {})

    def inspect(site, suite, *args):
        if suite == "security":
            raise ValueError("do not publish")
        yield Check(suite, "workflow", "healthy")

    monkeypatch.setattr(monitor, "inspect_suite", inspect)
    checks = monitor.scan(None, None, None)
    assert [c.key for c in checks if c.failed] == ["ci/security/monitor"]
    assert not any(c.key == "ci/security/workflow" for c in checks)
    assert any(c.key == "ci/contract/workflow" for c in checks)


@pytest.mark.parametrize("homepage", ["available", "unreachable", "moved"])
def test_summary_holds_transitions_only_when_pages_moves(
    monitor, issues, monkeypatch, tmp_path, homepage
):
    for key in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT"):
        monkeypatch.setenv(key, str(tmp_path / key))
    tip = dict(sha="a" * 40, commit=dict(committer=dict(date="2027-01-01T10:00:00Z")))
    monkeypatch.setattr(monitor.hosted, "snapshot", lambda *_: tip["sha"])
    monkeypatch.setattr(monitor.github, "get", lambda _: tip)
    monkeypatch.setattr(
        monitor.github,
        "current_base",
        lambda: "b" * 40 if homepage == "moved" else tip["sha"],
    )
    incident = Check("staging", "shared", "Staging export rejected or upload failed")
    monkeypatch.setattr(monitor, "scan", lambda *_: [incident])
    requested = []

    def public_file(site, relative):
        requested.append(relative)
        if homepage == "unreachable":
            raise TimeoutError("private diagnostic")
        return True

    monkeypatch.setattr(monitor, "live_file", public_file)
    assert monitor.main() == 0
    summary = (tmp_path / "GITHUB_STEP_SUMMARY").read_text(encoding="utf-8")
    assert "private diagnostic" not in summary
    result = dict(
        line.split("=", 1)
        for line in (tmp_path / "GITHUB_OUTPUT").read_text().splitlines()
    )
    checks = issues.parse(result["checks"])
    if homepage == "moved":
        assert result["failed"] == "false"
        assert list(checks.values()) == [Check("site", "monitor", "pending")]
        assert not list(issues.changes(checks, []))
    else:
        assert result["failed"] == "true"
        assert checks[incident.key] == incident
        assert incident.outcome in summary
        if homepage == "available":
            assert requested == ["index.html", "style.css"]
            assert checks["ci/site/portal"].outcome == "healthy"
        else:
            assert checks["ci/site/portal"].outcome == "Pages request failed"
