"""Rehearse the controlled publisher with local CI archives and no runner credentials."""

from pathlib import Path
from importlib import import_module
from hashlib import sha256
import re
import shutil
import subprocess
from zipfile import ZipFile

import pytest
import yaml

from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.allure import allure_results
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import pages_writer, github_sources as github
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.publisher import publication_receipts as receipts
from tests.shared.unit_tests.paths import ROOT
from .helpers import PUBLISHED, read, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
FIRST = dict.fromkeys(receipts.SUITES, 11)
BASE = "b" * 40


def workflow(path):
    return yaml.load((ROOT / path).read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


@pytest.fixture
def runner(monkeypatch):
    """Load the same Actions command as the workflow without installing the project."""
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts/ci"))
    return import_module("dashboard_publisher")


def test_separate_writer_and_trusted_handoff(runner):
    """Only the final writer can modify Pages. It receives one same-run artifact."""
    spec = workflow(".github/workflows/dashboard-publisher.yml")
    assert spec["permissions"] == {}
    assert set(spec["jobs"]) == {"prepare", "write", "reporting-errors"}
    prepare, writer, errors = (
        spec["jobs"][key] for key in ("prepare", "write", "reporting-errors")
    )
    assert prepare["permissions"] == {"actions": "read", "contents": "read"}
    assert writer["permissions"] == {"actions": "read", "contents": "write"}
    assert errors["permissions"] == {}
    assert errors["needs"] == ["prepare", "write"] and "always()" in errors["if"]
    assert errors["steps"][-1]["run"] == "exit 1"
    trigger = spec["on"]["workflow_run"]
    assert trigger["types"] == ["completed"] and trigger["branches"] == ["main"]
    assert set(trigger["workflows"]) == {
        workflow(path)["name"] for path in sources.PRODUCERS
    }
    assert all(str(identity) in prepare["if"] for identity in github.WORKFLOWS.values())
    assert "head_repository.full_name == github.repository" in prepare["if"]
    assert "timed_out" in prepare["if"] and "failure" in prepare["if"]
    assert (
        spec["on"]["workflow_dispatch"]["inputs"]["preview_only"]["default"] == "true"
    )
    for job in (prepare, writer):
        assert "github.ref == 'refs/heads/main'" in job["if"]
        checkout, pages = job["steps"][:2]
        assert checkout["with"]["ref"] == "$" + "{{ github.sha }}"
        assert pages["with"]["ref"] == "gh-pages"
        assert all(
            s["with"]["persist-credentials"] == "false" for s in (checkout, pages)
        )
    for step in (
        prepare["steps"]
        + writer["steps"]
        + workflow(".github/actions/setup-allure/action.yml")["runs"]["steps"]
    ):
        uses = step.get("uses", "")
        if uses and not uses.startswith("./"):
            assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", uses)
        assert "$" + "{{" not in step.get("run", "")
    scan, setup, render, upload = prepare["steps"][-4:]
    assert "dashboard_publisher.py scan" in scan["run"]
    assert setup["if"] == render["if"] == "steps.scan.outputs.work == 'true'"
    assert "dashboard_publisher.py prepare" in render["run"]
    assert "::error::" in render["run"] and "Summary" in render["run"]
    assert upload["if"] == "steps.prepare.outcome == 'success'"
    assert upload["with"]["include-hidden-files"] == "true"
    assert writer["needs"] == "prepare"
    assert "needs.prepare.outputs.publish == 'true'" in writer["if"]
    assert (
        "vars.QA_PUBLISHER_MODE" in writer["if"]
        and "inputs.preview_only == false" in writer["if"]
    )
    download, push = writer["steps"][-2:]
    assert "download-artifact@" in download["uses"]
    assert (
        download["with"]["artifact-ids"]
        == "$" + "{{ needs.prepare.outputs.artifact_id }}"
    )
    assert (
        upload["with"]["path"]
        == download["with"]["path"]
        == "$" + "{{ runner.temp }}/publisher-preview/site/"
    )
    assert push["run"] == "python -S .github/scripts/ci/dashboard_publisher.py write"
    assert "pip install" not in str(writer) and "setup-allure" not in str(writer)
    assert runner.policy()["first"].keys() == receipts.SUITES == github.WORKFLOWS.keys()
    assert not (ROOT / ".github/workflows/publisher-preview.yml").exists()


def test_activation_preserves_ci_boundaries_and_excludes_rehearsals(
    runner, run, monkeypatch
):
    """Scan all six real policy boundaries, including an old delivery rerun."""
    config = runner.policy()
    assert config["publish"] is True
    first = config["first"]
    assert first == dict(
        smoke=347, integration=297, ui=236, regression=238, performance=40, staging=25
    )
    runs = {}
    for path, (suite, events) in sources.PRODUCERS.items():
        workflow_id = github.WORKFLOWS[suite]
        current = run | dict(
            path=path,
            workflow_id=workflow_id,
            event=min(events),
            id=workflow_id,
            run_number=first[suite],
        )
        older = current | dict(
            id=workflow_id + 1000000000, run_number=first[suite] - 1, run_attempt=2
        )
        runs[workflow_id] = [current, older]

    def pages(endpoint):
        return [dict(total_count=2, workflow_runs=runs[int(endpoint.split("/")[2])])]

    monkeypatch.setattr(github, "pages", pages)
    current, rehearsal = runs[sources.CD_WORKFLOW_ID]
    monkeypatch.setattr(github, "get", lambda _: rehearsal)
    with pytest.raises(HistoryError, match="ineligible source"):
        github.inventory(first, str(rehearsal["id"]))
    monkeypatch.setattr(github, "get", lambda _: current)
    for requested in ("", str(current["id"])):
        items = sources.reconcile(github.inventory(first, requested), first, {})
        assert sorted((i.suite, i.number) for i in items) == sorted(first.items())


@pytest.mark.parametrize(
    "event,mode,manual,expected",
    [
        ("workflow_run", "", "", True),
        ("workflow_run", "publish", "", True),
        ("workflow_run", "preview", "", False),
        ("workflow_run", "unexpected", "", False),
        ("workflow_dispatch", "", "", False),
        ("workflow_dispatch", "", "true", False),
        ("workflow_dispatch", "", "false", True),
        ("workflow_dispatch", "publish", "false", True),
        ("workflow_dispatch", "publish", "true", False),
        ("workflow_dispatch", "preview", "false", False),
        ("pull_request", "publish", "false", False),
    ],
)
def test_reviewed_policy_is_an_upper_bound(
    runner, monkeypatch, event, mode, manual, expected
):
    monkeypatch.setenv("GITHUB_EVENT_NAME", event)
    monkeypatch.setenv("QA_PUBLISHER_MODE", mode)
    monkeypatch.setenv("PREVIEW_ONLY", manual)
    assert runner.publish_enabled(runner.policy()) is expected
    assert not runner.publish_enabled({"publish": False})


def test_invalid_rollout_is_rejected(tmp_path, runner, monkeypatch):
    policy = tmp_path / "policy.json"
    hosted.builder._write(policy, dict(first=FIRST, publish="true"))
    monkeypatch.setattr(runner, "POLICY", policy)
    with pytest.raises(HistoryError, match="invalid rollout"):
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
        monkeypatch.setattr(
            pages_writer,
            "ASSETS",
            {
                name: sha256(b"Report content").hexdigest()
                for name in ("app.js", "index.html", "styles.css")
            },
        )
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
    existing, tmp_path, request
):
    site, _ = existing
    if request.node.callspec.params["existing"] == "real":
        pages_writer.check_assets(site)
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


def actions_files(tmp_path, monkeypatch):
    """Use isolated Actions outputs and simulate a trusted automatic run."""
    summary, output = tmp_path / "summary", tmp_path / "output"
    for key, value in dict(
        GITHUB_REPOSITORY=sources.REPOSITORY,
        GITHUB_REF="refs/heads/main",
        GITHUB_EVENT_NAME="workflow_run",
        SOURCE_RUN_ID="",
        QA_PUBLISHER_MODE="",
        RUNNER_TEMP=tmp_path,
        GITHUB_STEP_SUMMARY=summary,
        GITHUB_OUTPUT=output,
    ).items():
        monkeypatch.setenv(key, str(value))
    return summary, output


def test_first_staging_publication(runner, tmp_path, monkeypatch, batch, publisher):
    """Rehearse the checked-in policy through both jobs, stopping at the Git boundary."""
    monkeypatch.chdir(tmp_path)
    checkout = Path("pages-base")
    checkout.mkdir()
    publisher.write_portal(checkout, PUBLISHED)
    publisher.write_json(
        checkout / "build.json", {"framework": "TestEcommerceAPI", "reports": []}
    )
    (checkout / ".nojekyll").touch()
    first = runner.policy()["first"]
    rehearsal, release = batch.release(24, attempt=2), batch.release(25)
    summary, output = actions_files(tmp_path, monkeypatch)
    visible = [rehearsal]

    def pages(endpoint):
        rows = visible if endpoint.split("/")[2] == str(sources.CD_WORKFLOW_ID) else []
        return [dict(total_count=len(rows), workflow_runs=rows)]

    monkeypatch.setattr(subprocess, "check_output", lambda *args, **kwargs: BASE)
    monkeypatch.setattr(github, "current_base", lambda: BASE)
    monkeypatch.setattr(github, "pages", pages)
    monkeypatch.setattr(github, "get", lambda _: release)
    monkeypatch.setattr(github, "read_staging", lambda item: batch.pending[item]())
    monkeypatch.setattr(
        github, "staging_metadata", lambda item: batch.pending[item]().record
    )
    # Pin the three static files produced by the simulated Allure renderer.
    monkeypatch.setattr(
        pages_writer,
        "ASSETS",
        {
            name: sha256(b"25").hexdigest()
            for name in ("app.js", "index.html", "styles.css")
        },
    )
    pushes = []
    monkeypatch.setattr(
        pages_writer, "_push", lambda *args: pushes.append(args) or "a" * 40
    )

    assert not hosted.scan(tmp_path / "old", checkout, first, "")
    visible.append(release)
    for phase in ("scan", "prepare"):
        assert runner.main([phase]) == 0, summary.read_text(encoding="utf-8")
    outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert outputs["work"] == outputs["publish"] == "true"
    assert outputs["failed"] == "false", summary.read_text(encoding="utf-8")
    site = tmp_path / "publisher-preview/site"
    (row,) = receipts.validate(site, first)["staging"]
    assert row["status"] == "APPLIED" and row["source"]["number"] == 25
    assert read(site / receipts.ROLLOUT) == first
    with pytest.raises(HistoryError, match="rollout changed"):
        receipts.validate(site, first | {"staging": 24})

    monkeypatch.setenv("PAGES_BASE", outputs["base"])
    monkeypatch.setenv("SITE_SHA256", outputs["sha256"])
    monkeypatch.setenv("QA_PUBLISHER_MODE", "preview")
    assert runner.main(["write"]) == 1 and not pushes
    monkeypatch.setenv("QA_PUBLISHER_MODE", "")
    assert runner.main(["write"]) == 0, summary.read_text(encoding="utf-8")
    assert pushes == [(checkout, site, BASE)]
    assert not hosted.scan(tmp_path / "repeat", site, first, "")


@pytest.mark.parametrize("event", ["invalid", "expired", "stale", "evidence"])
def test_actions_handoff_preserves_ci_and_only_emits_safe_diagnostics(
    existing, runner, run, tmp_path, monkeypatch, event
):
    """Run both workflow commands. Only a safe handoff can reach the upload step."""
    checkout, _ = existing
    monkeypatch.chdir(tmp_path)
    checkout.rename("pages-base")
    (tmp_path / "pages-base/.git").mkdir()
    (tmp_path / "pages-base/.git/config").write_text("private")
    summary, output = actions_files(tmp_path, monkeypatch)
    rows = github.inventory(FIRST)[0]["workflow_runs"] + [run]
    monkeypatch.setattr(
        github, "inventory", lambda *_: [dict(total_count=2, workflow_runs=rows)]
    )
    monkeypatch.setattr(runner, "policy", lambda: dict(publish=True, first=FIRST))

    def reject(item):
        if event == "evidence":
            raise sources.VerificationError("release evidence")
        error = sources.ExpiredArtifact if event == "expired" else ValueError
        raise error("private ::warning::archive")

    monkeypatch.setattr(github, "read_staging", reject)
    assert runner.main(["scan"]) == 0 and output.read_text().strip() == "work=true"
    site = tmp_path / "publisher-preview/site"
    if event == "stale":
        monkeypatch.setattr(github, "current_base", lambda: "c" * 40)
        assert runner.main(["prepare"]) == 1 and not site.exists()
        assert "Pages advanced" in summary.read_text(encoding="utf-8")
        assert "failed=" not in output.read_text()
    else:
        assert runner.main(["prepare"]) == 0
        assert "failed=true" in output.read_text()
        assert "staging #11 attempt 1" in summary.read_text(encoding="utf-8")
        if event == "evidence":
            assert "INVALID_EVIDENCE" in summary.read_text(encoding="utf-8")
        assert not (site / ".git").exists()
        assert snapshot(site / "orders") == snapshot(tmp_path / "pages-base/orders")
        status = receipts.validate(site, FIRST)["staging"][0]["status"]
        assert status == ("ABANDONED_EXPIRED" if event == "expired" else "UNRESOLVED")
    assert "private" not in summary.read_text(encoding="utf-8")
    assert "private" not in output.read_text()


@pytest.mark.parametrize(
    "enabled,ref,expected", [(True, "main", 0), (False, "main", 1), (True, "topic", 1)]
)
def test_write_command_checks_policy_again(
    runner, monkeypatch, tmp_path, enabled, ref, expected
):
    """Simulate a forced write step with a disabled policy or untrusted ref."""
    summary = tmp_path / "summary"
    for key, value in dict(
        GITHUB_REPOSITORY=sources.REPOSITORY,
        GITHUB_EVENT_NAME="workflow_run",
        GITHUB_REF=f"refs/heads/{ref}",
        QA_PUBLISHER_MODE="",
        PAGES_BASE=BASE,
        SITE_SHA256="d" * 64,
        RUNNER_TEMP=tmp_path,
        GITHUB_STEP_SUMMARY=summary,
    ).items():
        monkeypatch.setenv(key, str(value))
    calls = []

    def publish(*args):
        calls.append(args)
        return "a" * 40

    monkeypatch.setattr(pages_writer, "publish", publish)
    monkeypatch.setattr(runner, "policy", lambda: dict(publish=enabled, first=FIRST))
    assert runner.main(["write"]) == expected
    if expected:
        assert not calls
    else:
        assert calls == [
            (
                Path("pages-base"),
                tmp_path / "publisher-preview/site",
                FIRST,
                BASE,
                "d" * 64,
            )
        ]
        assert "a" * 40 in summary.read_text()


def test_dispatch_accepts_operational_ci(run, monkeypatch):
    """Manual recovery accepts operational CI as well as delivery runs."""
    run.update(
        path=".github/workflows/smoke.yml", workflow_id=github.WORKFLOWS["smoke"]
    )
    monkeypatch.setattr(github, "get", lambda _: run)

    def pages(endpoint):
        rows = [run] if str(run["workflow_id"]) in endpoint else []
        return [dict(total_count=len(rows), workflow_runs=rows)]

    monkeypatch.setattr(github, "pages", pages)
    assert github.inventory(FIRST, str(run["id"]))[0]["workflow_runs"] == [run]
