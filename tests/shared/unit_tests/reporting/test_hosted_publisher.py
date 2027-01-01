"""Rehearse the read-only workflow with local CI archives and no runner credentials."""

from pathlib import Path
from importlib import import_module
import re
import shutil
import subprocess
from zipfile import ZipFile

import pytest
import yaml

from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.allure import allure_results
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import github_sources as github
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.publisher import publication_receipts as receipts
from tests.shared.unit_tests.paths import ROOT
from .helpers import read, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
FIRST = dict.fromkeys(receipts.SUITES, 11)
BASE = "b" * 40


def workflow(path):
    return yaml.load((ROOT / path).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


@pytest.fixture
def runner(monkeypatch):
    """Load the same Actions command as the workflow without installing the project."""
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts/ci"))
    return import_module("preview_reports")


def test_preview_is_read_only_for_every_trigger(runner):
    """Never allow a dispatch input or a repository variable to enable a writer."""
    spec = workflow(".github/workflows/publisher-preview.yml")
    assert spec["permissions"] == {}
    assert set(spec["jobs"]) == {"preview"}
    job = spec["jobs"]["preview"]
    assert job["permissions"] == {"actions": "read", "contents": "read"}
    trigger = spec["on"]["workflow_run"]
    assert trigger["types"] == ["completed"] and trigger["branches"] == ["main"]
    assert set(trigger["workflows"]) == {
        workflow(sources.CD_PATH)["name"],
        workflow(".github/workflows/dashboard-publisher.yml")["name"],
    }
    assert set(spec["on"]["workflow_dispatch"]["inputs"]) == {"release_run_id"}
    assert "head_repository.full_name == github.repository" in job["if"]
    assert "github.ref == 'refs/heads/main'" in job["if"]
    assert "conclusion == 'success'" not in job["if"]
    assert spec["concurrency"]["cancel-in-progress"] == "false"
    steps = job["steps"]
    checkout, pages = steps[:2]
    assert checkout["with"]["ref"] == "$" + "{{ github.sha }}"
    assert pages["with"]["ref"] == "gh-pages"
    assert all(s["with"]["persist-credentials"] == "false" for s in steps[:2])
    for step in (
        steps + workflow(".github/actions/setup-allure/action.yml")["runs"]["steps"]
    ):
        uses = step.get("uses", "")
        if uses and not uses.startswith("./"):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", uses)
        run = step.get("run", "")
        assert "$" + "{{" not in run and "git push" not in run
    scan, setup, prepare, upload, fail = steps[-5:]
    assert scan["id"] == "scan" and prepare["id"] == "prepare"
    assert setup["if"] == prepare["if"] == "steps.scan.outputs.work == 'true'"
    assert upload["if"] == "steps.prepare.outcome == 'success'"
    assert upload["with"]["path"] == "$" + "{{ runner.temp }}/publisher-preview/site/"
    assert upload["with"]["include-hidden-files"] == "true"
    assert (
        fail["if"] == "steps.prepare.outputs.failed == 'true'"
        and fail["run"] == "exit 1"
    )
    assert runner.policy().keys() == receipts.SUITES == github.WORKFLOWS.keys()
    assert str(sources.CD_WORKFLOW_ID) in job["if"]
    assert "preview_reports.py scan" in scan["run"]
    assert "preview_reports.py prepare" in prepare["run"]


def test_publisher_policy_cannot_enable_writes(tmp_path, runner, monkeypatch):
    policy = tmp_path / "policy.json"
    hosted.builder._write(policy, dict(first=FIRST, publish=True))
    monkeypatch.setattr(runner, "POLICY", policy)
    with pytest.raises(HistoryError, match="preview only"):
        runner.policy()


def test_renderer_receives_no_actions_credentials_or_command_paths(
    monkeypatch, tmp_path
):
    private = {
        "GH_TOKEN",
        "GITHUB_TOKEN",
        "GITHUB_OUTPUT",
        "GITHUB_ENV",
        "GITHUB_PATH",
        "GITHUB_STEP_SUMMARY",
        "GITHUB_STATE",
    }
    for key in private:
        monkeypatch.setenv(key, "private")
    seen = {}
    monkeypatch.setattr(
        subprocess, "run", lambda args, **kwargs: seen.update(kwargs["env"])
    )
    allure_results.run_allure([tmp_path], tmp_path / "output")
    assert "PATH" in seen and private.isdisjoint(seen)


@pytest.fixture
def run():
    return read(ROOT / "tests/shared/unit_tests/fixtures/staging-source-11.json")["run"]


@pytest.mark.parametrize(
    "issue",
    ["wrong-id", "branch", "foreign", "name", "path", "early", "missing", "incomplete"],
)
def test_dispatch_requires_current_eligible_release(monkeypatch, run, issue):
    requested = str(run["id"])
    if issue == "wrong-id":
        requested = "123"
    elif issue == "branch":
        run["head_branch"] = "topic"
    elif issue == "foreign":
        run["head_repository"] = {}
    elif issue == "name":
        run["name"] = "Continuous Delivery"
    elif issue == "path":
        run["path"] = ".github/workflows/smoke.yml"
    elif issue == "early":
        run["run_number"] = 10
    monkeypatch.setattr(github, "get", lambda _: run)
    monkeypatch.setattr(
        github,
        "pages",
        lambda _: [dict(total_count=int(issue == "incomplete"), workflow_runs=[])],
    )
    with pytest.raises(ValueError):
        github.inventory(FIRST, requested)


def test_dispatch_cannot_narrow_the_scan(monkeypatch, run):
    visited = []

    def pages(endpoint):
        workflow_id = int(endpoint.split("/")[2])
        visited.append(workflow_id)
        suite = next(s for s, n in github.WORKFLOWS.items() if n == workflow_id)
        path, (_, events) = next(
            pair for pair in sources.PRODUCERS.items() if pair[1][0] == suite
        )
        row = (
            run
            if suite == "staging"
            else run
            | dict(
                id=workflow_id, workflow_id=workflow_id, path=path, event=min(events)
            )
        )
        return [
            dict(total_count=2, workflow_runs=[row | dict(id=1, run_number=10)]),
            dict(total_count=2, workflow_runs=[row]),
        ]

    monkeypatch.setattr(github, "get", lambda _: run)
    monkeypatch.setattr(github, "pages", pages)
    pages_read = github.inventory(FIRST, str(run["id"]))
    items = sources.reconcile(pages_read, FIRST, {})
    assert len(visited) == len(items) == 6
    assert {item.suite for item in items} == receipts.SUITES


def test_cancelled_and_no_work_skip_render(monkeypatch, run, tmp_path):
    run["conclusion"] = "cancelled"
    monkeypatch.setattr(github, "get", lambda _: run)
    assert not hosted.scan(tmp_path, None, FIRST, str(run["id"]))
    monkeypatch.setattr(
        github, "pages", lambda _: [dict(total_count=0, workflow_runs=[])]
    )
    assert not hosted.scan(tmp_path, None, FIRST, "")
    assert not list(tmp_path.iterdir())


@pytest.fixture
def existing(tmp_path, publisher, run, submissions, request, monkeypatch):
    """Start with a report published by the operational CLI, without receipts."""
    prepare, _ = submissions
    args = prepare(11)
    row = run | dict(
        id=int(args["run_id"]),
        head_sha=args["commit"],
        path=".github/workflows/smoke.yml",
        workflow_id=github.WORKFLOWS["smoke"],
    )
    instant = "2026-01-01T00:00:00Z"
    job = dict(
        id=55,
        run_id=row["id"],
        head_sha=row["head_sha"],
        run_attempt=1,
        name="Test • orders",
        conclusion="success",
        steps=[
            dict(
                name="Upload Allure results",
                conclusion="success",
                started_at=instant,
                completed_at=instant,
            )
        ],
    )
    artifact = args["inventory"][0] | dict(
        created_at=instant,
        expired=False,
        workflow_run=dict(
            id=row["id"],
            head_sha=row["head_sha"],
            head_branch="main",
            repository_id=sources.REPOSITORY_ID,
            head_repository_id=sources.REPOSITORY_ID,
        ),
    )

    def pages(endpoint):
        field, value = (
            ("jobs", job) if "/jobs?" in endpoint else ("artifacts", artifact)
        )
        return [{"total_count": 1, field: [value]}]

    monkeypatch.setattr(github, "get", lambda _: row)
    monkeypatch.setattr(github, "pages", pages)
    monkeypatch.setattr(github, "current_base", lambda: BASE)
    monkeypatch.setattr(
        github, "inventory", lambda *_: [dict(total_count=1, workflow_runs=[row])]
    )
    real = getattr(request, "param", None) == "real"
    if real:
        if not shutil.which("allure") or not shutil.which("java"):
            pytest.skip("CI parity rehearsal requires Java and Allure 2.29.0")
    else:
        request.getfixturevalue("simulate_cli")
        monkeypatch.setattr(hosted.builder, "_check_cli", lambda: None)
    monkeypatch.setattr(subprocess, "check_output", lambda *a, **kw: BASE)
    # The normal Java stub only emits trend files. Add one stable case per input.
    render = publisher.generate_report

    def cases(record, history, output, work):
        result = render(record, history, output, work)
        folder = output / "data/test-cases"
        folder.mkdir(parents=True)
        hosted.builder._write(
            folder / "1.json", dict(historyId="orders", status="passed")
        )
        return result

    if not real:
        monkeypatch.setattr(publisher, "generate_report", cases)
    args["inventory"] = publisher.select_evidence(
        *github.read_ci(sources.source(row)), "smoke", 1
    )
    site = tmp_path / "pages"
    publisher.publish_reports(tmp_path / "empty", site, **args)
    (site / ".nojekyll").touch()
    return site, artifact


@pytest.mark.parametrize("existing", ["fake", "real"], indirect=True)
def test_seeded_replay_adds_no_duplicate_and_preserves_hidden_marker(
    existing, tmp_path
):
    site, _ = existing
    original = snapshot(site)
    assert hosted.scan(tmp_path, site, FIRST, "")
    result, count, unavailable, changed = hosted.prepare(tmp_path, FIRST)
    assert result.exit_code == 0 and count == 1 and not unavailable
    assert sorted(changed) == [
        "publication-state/receipts/",
        "publication-state/rollout.json",
    ]
    assert snapshot(site) == original
    output = tmp_path / "site"
    assert snapshot(output / "orders") == snapshot(site / "orders")
    assert not hosted.scan(tmp_path / "replay", output, FIRST, "")
    archive = shutil.make_archive(str(tmp_path / "transfer"), "zip", output)
    with ZipFile(archive) as transfer:
        assert [
            n
            for n in transfer.namelist()
            if any(p.startswith(".") for p in Path(n).parts)
        ] == [".nojekyll"]


@pytest.mark.parametrize(
    "issue", ["trend", "case", "hidden", "stale", "foreign", "artifact", "snapshot"]
)
def test_legacy_or_transport_mismatch_rejected(existing, tmp_path, monkeypatch, issue):
    site, artifact = existing
    if issue == "case":
        hosted.builder._write(
            site / "orders/smoke/data/test-cases/1.json",
            dict(historyId="other", status="passed"),
        )
    elif issue == "trend":
        hosted.builder._write(
            site / "orders/smoke/history/history-trend.json", [{"buildOrder": 88}]
        )
    elif issue == "hidden":
        (site / "orders/smoke/.env").write_text("private")
    elif issue == "artifact":
        artifact["id"] += 1
    elif issue == "foreign":
        artifact["workflow_run"]["head_branch"] = "foreign"
    with pytest.raises(HistoryError):
        hosted.scan(tmp_path, site, FIRST, "")
        if issue == "stale":
            monkeypatch.setattr(github, "current_base", lambda: "a" * 40)
        elif issue == "snapshot":
            (tmp_path / "previous/index.html").write_text("changed")
        hosted.prepare(tmp_path, FIRST)


def test_unrelated_report_mutation_fails_even_with_recomputed_hash(existing, tmp_path):
    site, _ = existing
    hosted.scan(tmp_path, site, FIRST, "")
    previous = tmp_path / "previous"
    state = receipts.validate(previous, FIRST)
    output = tmp_path / "site"
    shutil.copytree(previous, output)
    (output / "orders/smoke/index.html").write_text("modified")
    forged = hosted.central.Handoff(BASE, receipts.tree_hash(output), ())
    forged.check(output, BASE)
    with pytest.raises(HistoryError):
        receipts.validate(output, FIRST)
    with pytest.raises(HistoryError):
        hosted.changed_paths(previous, output, state, state)


def test_retained_ci_expiry_never_claims_a_match(existing, tmp_path):
    site, artifact = existing
    artifact["expired"] = True
    assert hosted.scan(tmp_path, site, FIRST, "")
    result, checked, unavailable, _ = hosted.prepare(tmp_path, FIRST)
    assert checked == 0 and unavailable == 1 and not result.exit_code
    assert snapshot(site / "orders") == snapshot(tmp_path / "site/orders")


def test_seed_does_not_credit_an_unpublished_rerun(existing, tmp_path, monkeypatch):
    """Import the first attempt, leaving the new one eligible for reconciliation."""
    site, _ = existing
    prior = github.inventory(FIRST)[0]["workflow_runs"][0]
    new = prior | {"run_attempt": 2}
    pages = [dict(total_count=1, workflow_runs=[new])]
    monkeypatch.setattr(github, "inventory", lambda *_: pages)
    calls = []

    def get(endpoint):
        calls.append(endpoint)
        return prior

    monkeypatch.setattr(github, "get", get)
    assert hosted.scan(tmp_path, site, FIRST, "")
    assert calls == [f"actions/runs/{prior['id']}/attempts/1"]
    previous = tmp_path / "previous"
    state = receipts.validate(previous, FIRST)
    assert state["smoke"][0]["source"]["attempt"] == 1
    current = sources.source(new)
    assert list(hosted.central._pending(pages, FIRST, state)) == [current]
    assert hosted.ci_migration.parity(previous, state, {current}, pytest.fail) == (0, 1)


@pytest.mark.parametrize("event", ["invalid", "expired", "stale"])
def test_actions_handoff_preserves_ci_and_only_emits_safe_diagnostics(
    existing, runner, run, tmp_path, monkeypatch, event
):
    """Run both workflow commands. Only a safe handoff can reach the upload step."""
    checkout, _ = existing
    monkeypatch.chdir(tmp_path)
    checkout.rename("pages-base")
    (tmp_path / "pages-base/.git").mkdir()
    (tmp_path / "pages-base/.git/config").write_text("private")
    summary, output = tmp_path / "summary", tmp_path / "output"
    for key, value in dict(
        GITHUB_REPOSITORY=sources.REPOSITORY,
        GITHUB_REF="refs/heads/main",
        GITHUB_EVENT_NAME="workflow_run",
        RUNNER_TEMP=tmp_path,
        GITHUB_STEP_SUMMARY=summary,
        GITHUB_OUTPUT=output,
    ).items():
        monkeypatch.setenv(key, str(value))
    rows = github.inventory(FIRST)[0]["workflow_runs"] + [run]
    monkeypatch.setattr(
        github, "inventory", lambda *_: [dict(total_count=2, workflow_runs=rows)]
    )
    monkeypatch.setattr(runner, "policy", lambda: FIRST)

    def reject(item):
        error = sources.ExpiredArtifact if event == "expired" else ValueError
        raise error("private ::warning::archive")

    monkeypatch.setattr(github, "read_staging", reject)
    assert runner.main(["scan"]) == 0 and output.read_text().strip() == "work=true"
    site = tmp_path / "publisher-preview/site"
    if event == "stale":
        monkeypatch.setattr(github, "current_base", lambda: "c" * 40)
        assert runner.main(["prepare"]) == 1 and not site.exists()
        assert "Pages advanced" in summary.read_text()
        assert "failed=" not in output.read_text()
    else:
        assert runner.main(["prepare"]) == 0
        assert "failed=true" in output.read_text()
        assert "staging #11 attempt 1" in summary.read_text()
        assert not (site / ".git").exists()
        assert snapshot(site / "orders") == snapshot(tmp_path / "pages-base/orders")
        status = receipts.validate(site, FIRST)["staging"][0]["status"]
        assert status == ("ABANDONED_EXPIRED" if event == "expired" else "UNRESOLVED")
    assert "private" not in summary.read_text()
    assert "private" not in output.read_text()
