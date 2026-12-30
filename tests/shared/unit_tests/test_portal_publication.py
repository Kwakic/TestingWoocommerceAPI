"""Verify Allure publication and the static report index without GitHub services."""

import hashlib
import io
import json
import os
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path
from threading import Barrier, Lock
from zipfile import ZipFile

import pytest
import yaml

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ROOT = Path(__file__).resolve().parents[3]
STARTED = datetime(2026, 12, 1, 13, 30, tzinfo=UTC)
PUBLISHED = STARTED + timedelta(minutes=45)


@pytest.fixture
def portal(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / ".github/portal"))
    return import_module("generate_portal")


@pytest.fixture
def publisher(portal):
    return import_module("publish_reports")


def report(folder, *, started=STARTED, run_id="42", **counts):
    folder.mkdir(parents=True)
    for name in ("index.html", "app.js", "styles.css"):
        (folder / name).write_text("Report content", encoding="utf-8")
    widgets = folder / "widgets"
    widgets.mkdir()
    stats = dict(passed=1, failed=0, broken=0, skipped=0, unknown=0) | counts
    (widgets / "summary.json").write_text(
        json.dumps(
            {
                "statistic": {**stats, "total": sum(stats.values())},
                "time": {"start": int(started.timestamp() * 1000)},
            }
        ),
        encoding="utf-8",
    )
    (widgets / "environment.json").write_text(
        json.dumps([{"name": "ci_job_id", "values": [run_id]}]), encoding="utf-8"
    )


def test_portal_renders_known_results_without_inventing_missing_evidence(
    portal, tmp_path
):
    report(tmp_path / "coupons/regression", passed=3, failed=1)
    report(tmp_path / "ui", skipped=2, passed=0)
    record = tmp_path / "ui/publication.json"
    record.write_text(
        json.dumps({"source_run_id": "42", "published_at": PUBLISHED.isoformat()})
    )
    # A legacy report may still open when its summary is missing or unreadable.
    (tmp_path / "orders/integration").mkdir(parents=True)
    (tmp_path / "orders/integration/index.html").touch()
    html = portal.build_html(tmp_path, PUBLISHED + timedelta(days=2))

    assert all(
        f">{title}<" in html
        for title in ("API Quality", "UI Quality", "Shared Framework Quality")
    )
    assert 'class="tier tier-low">Tier: Low' in html
    assert "promo team" in html and "QA platform" in html
    assert html.count('class="tier tier-') == len(portal.ENTITY_METADATA)
    assert "3 passed · 1 failed" in html and ">Failed<" in html
    assert ">Skipped<" in html and ">Stale<" in html
    assert "No published results" in html and "Result counts unavailable" in html
    assert 'href="./orders/smoke/"' not in html
    assert "01/12/2026 · 14:30" in html and "01/12/2026 · 15:15" in html
    assert "Europe/Madrid" in html and "actions/runs/42" in html
    assert "workflows/contract.yml" in html and "dashboard-publisher.yml" in html


def test_freshness_uses_the_workflow_schedules_and_madrid_observes_dst(portal):
    for suite, expected_cron in (
        ("regression", "0 2 * * *"),
        ("performance", "0 4 * * 0"),
    ):
        path = ROOT / f".github/workflows/{suite}.yml"
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        assert workflow["on"]["schedule"] == [{"cron": expected_cron}]
    assert portal.freshness_deadline("regression", STARTED) == datetime(
        2026, 12, 2, 4, tzinfo=UTC
    )
    assert portal.freshness_deadline("performance", STARTED) == datetime(
        2026, 12, 6, 6, tzinfo=UTC
    )
    assert portal.freshness_deadline("ui", STARTED) is None
    assert "01/07/2026 · 15:30" in portal.timestamp(STARTED.replace(month=7))


# Each submission starts with immutable inputs and a fresh checkout of the last
# successful stage. The workflow test below verifies who provides serialization.
@pytest.fixture
def submissions(publisher, monkeypatch, tmp_path):
    import allure_results

    archives = {}

    def prepare(number, suite="smoke", stems=("orders",), *, failed=False):
        source_id = str(1000 + number)
        inventory = []
        for entity in stems:
            artifact_id = len(archives) + 1
            stem = f"ui-{entity}" if suite == "ui" else f"{entity}-{suite}"
            inventory.append({"id": artifact_id, "name": f"{stem}-allure-results"})
            archive = io.BytesIO()
            with ZipFile(archive, "w") as data:
                test = {
                    "name": entity,
                    "fullName": entity,
                    "historyId": entity,
                    "uuid": f"test-{artifact_id}",
                    "status": "failed" if failed else "passed",
                    "stage": "finished",
                    "start": int(STARTED.timestamp() * 1000) + number,
                    "stop": int(STARTED.timestamp() * 1000) + number + 10,
                }
                data.writestr(f"{artifact_id}-result.json", json.dumps(test))
                data.writestr("environment.properties", f"ci_job_id={source_id}\n")
            archives[artifact_id] = archive.getvalue()
            inventory[-1]["digest"] = (
                "sha256:" + hashlib.sha256(archives[artifact_id]).hexdigest()
            )
        return dict(
            inventory=inventory,
            suite=suite,
            run_id=source_id,
            run_number=number,
            commit=f"{number:040x}",
            now=PUBLISHED + timedelta(seconds=number),
        )

    def download(endpoint, stdout):
        artifact_id = int(endpoint.split("/")[-2])
        stdout.write(archives[artifact_id])

    monkeypatch.setattr(allure_results, "gh_api", download)
    return prepare, archives


@pytest.fixture
def simulate_cli(monkeypatch, portal):
    """Stand in for Java only. Exercise the production archive and history code."""
    import allure_results

    def generate(dirs, out):
        if out.exists():
            shutil.rmtree(out)
        run_id = (dirs[0] / "environment.properties").read_text().strip().split("=")[1]
        order = portal.read_json(dirs[0] / "executor.json")["buildOrder"]
        failed = sum(
            portal.read_json(next(d.glob("*-result.json")))["status"] == "failed"
            for d in dirs
        )
        report(out, run_id=run_id, failed=failed, passed=len(dirs) - failed)
        trends = portal.read_json(dirs[0] / "history/history-trend.json") or []
        (out / "history").mkdir()
        for name in (
            "history-trend",
            "duration-trend",
            "categories-trend",
            "retry-trend",
        ):
            (out / f"history/{name}.json").write_text(
                json.dumps(([{"buildOrder": order}] + trends)[:20])
            )
        (out / "history/history.json").write_text("{}")

    monkeypatch.setattr(allure_results, "run_allure", generate)


def test_ci_render_contract(
    publisher, submissions, simulate_cli, tmp_path, monkeypatch
):
    """Freeze CI's executor, restored history and deterministic output before sharing rendering."""
    import allure_results

    generate = allure_results.run_allure
    prepare, _ = submissions
    previous = tmp_path / "empty"
    expected_history = {}

    def inspect(inputs, output):
        assert len(inputs) == 1
        folder = inputs[0]
        assert json.loads((folder / "executor.json").read_bytes()) == {
            "name": "GitHub Actions",
            "type": "github",
            "buildOrder": number,
            "buildName": f"Run #{number}",
            "buildUrl": f"https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/{1000+number}",
        }
        assert {
            p.name: p.read_bytes() for p in (folder / "history").glob("*")
        } == expected_history
        generate(inputs, output)

    monkeypatch.setattr(allure_results, "run_allure", inspect)
    for number in (10, 11):
        site = tmp_path / str(number)
        request = prepare(number)
        publisher.publish_reports(previous, site, **request)
        output = site / "orders/smoke"
        trend = json.dumps([{"buildOrder": i} for i in range(number, 9, -1)]).encode()
        expected_history = {
            f"{name}-trend.json": trend
            for name in ("history", "duration", "retry", "categories")
        } | {"history.json": b"{}"}
        expected = tmp_path / f"golden-{number}"
        report(expected, run_id=str(1000 + number))
        (expected / "history").mkdir()
        for name, body in expected_history.items():
            (expected / "history" / name).write_bytes(body)
        publication = dict(
            commit=f"{number:040x}",
            source_run_id=str(1000 + number),
            run_number=number,
            source_attempt=1,
            published_at=request["now"].isoformat(timespec="seconds"),
        )
        (expected / "publication.json").write_text(
            json.dumps(publication, indent=2) + "\n"
        )

        def contents(folder):
            return {
                p.relative_to(folder): p.read_bytes()
                for p in folder.rglob("*")
                if p.is_file()
            }

        assert contents(output) == contents(expected)
        previous = site


def orders(site, target="orders/smoke"):
    return [
        entry["buildOrder"]
        for entry in json.loads(
            (site / target / "history/history-trend.json").read_bytes()
        )
    ]


@pytest.mark.parametrize("second_suite", ["smoke", "integration"])
def test_concurrent_submissions_consume_last_successful_stage(
    second_suite, publisher, submissions, simulate_cli, tmp_path
):

    prepare, _ = submissions
    current = tmp_path / "initial"
    waiting, queue = Barrier(2), Lock()

    def submit(request):
        nonlocal current
        waiting.wait(timeout=10)
        with queue:
            output = tmp_path / request["run_id"]
            publisher.publish_reports(current, output, **request)
            current = output

    with ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(submit, [prepare(1), prepare(2, second_suite)]))
    if second_suite == "smoke":
        assert orders(current) == [2, 1]
    else:
        assert orders(current) == [1]
        assert orders(current, "orders/integration") == [2]


def test_late_run_and_duplicate_keep_newest_evidence(
    publisher, portal, submissions, simulate_cli, tmp_path
):
    prepare, _ = submissions
    requests = [prepare(10), prepare(12, failed=True), prepare(11)]
    previous = tmp_path / "empty"
    for request in requests:
        stage = tmp_path / request["run_id"]
        publisher.publish_reports(previous, stage, **request)
        previous = stage

    assert orders(previous) == [12, 11, 10]
    latest = previous / "orders/smoke"
    assert portal.publication(latest) == ("1012", requests[1]["now"])
    assert portal.read_summary(latest).outcome == "Failed"
    assert (
        portal.read_json(latest / "publication.json")["commit"] == requests[1]["commit"]
    )
    assert "actions/runs/1012" in (previous / "index.html").read_text(encoding="utf-8")
    for request in requests:
        output = tmp_path / "duplicate"
        publisher.publish_reports(previous, output, **request)
        assert not output.exists()


def test_migration_seeds_legacy_history_and_enforces_its_boundary(
    publisher, submissions, simulate_cli, monkeypatch, tmp_path
):
    prepare, _ = submissions
    original = tmp_path / "legacy"
    publisher.publish_reports(tmp_path / "empty", original, **prepare(20))
    shutil.rmtree(original / "publication-state")
    (original / "orders/smoke/publication.json").unlink()  # legacy environment fallback
    monkeypatch.setattr(
        publisher, "legacy_run_number", lambda run_id: {"1020": 20}[run_id]
    )
    publisher.publish_reports(original, tmp_path / "older", **prepare(19))
    assert not (tmp_path / "older").exists()
    updated = tmp_path / "updated"
    publisher.publish_reports(original, updated, **prepare(22))
    assert orders(updated) == [22, 20]
    assert orders(original) == [20]


def test_failure_on_second_target_then_retry_from_same_sources(
    publisher, submissions, simulate_cli, tmp_path
):
    prepare, archives = submissions
    original = tmp_path / "original"
    publisher.publish_reports(tmp_path / "empty", original, **prepare(1))
    incoming = prepare(2, stems=("orders", "shared"))
    broken_id = incoming["inventory"][-1]["id"]
    source = archives[broken_id]
    archives[broken_id] = b"incomplete download"
    retry = tmp_path / "retry"
    with pytest.raises(ValueError, match="Digest mismatch"):
        publisher.publish_reports(original, retry, **incoming)
    assert not retry.exists()
    assert orders(original) == [1]
    archives[broken_id] = source
    publisher.publish_reports(original, retry, **incoming)
    assert orders(retry) == [2, 1]
    assert orders(retry, "shared/smoke") == [2]
    assert not list(retry.rglob("*-result.json"))


def test_replay_is_bounded_and_evicted_runs_are_noops(
    publisher, submissions, simulate_cli, monkeypatch, tmp_path
):
    monkeypatch.setattr(publisher, "HISTORY_LIMIT", 3)
    prepare, _ = submissions
    current = tmp_path / "empty"
    for number in (1, 3, 5, 4):
        stage = tmp_path / str(number)
        publisher.publish_reports(current, stage, **prepare(number))
        current = stage
    state = current / "publication-state/orders/smoke"
    assert sorted(p.name for p in state.glob("*.gz")) == [
        "3.json.gz",
        "4.json.gz",
        "5.json.gz",
    ]
    for number in (1, 2):
        publisher.publish_reports(current, tmp_path / "old", **prepare(number))
        assert not (tmp_path / "old").exists()


@pytest.mark.parametrize(
    "invalid", ["empty", "wrong suite", "missing raw", "duplicate", "bad name"]
)
def test_rejects_bad_artifact_inventory(publisher, submissions, tmp_path, invalid):
    prepare, _ = submissions
    request = prepare(1)
    inventory = request["inventory"]
    if invalid == "empty":
        inventory.clear()
    elif invalid == "wrong suite":
        request["suite"] = "regression"
    elif invalid == "missing raw":
        inventory.append({"id": 888, "name": "report-shared-smoke"})
    elif invalid == "duplicate":
        inventory.append(inventory[0])
    else:
        inventory[0]["name"] = "../orders-smoke-allure-results"
    with pytest.raises(ValueError):
        publisher.publish_reports(tmp_path / "empty", tmp_path / "stage", **request)
    assert not (tmp_path / "stage").exists()


def test_workflow_serializes_whole_publisher_only():
    def workflow(name):
        return yaml.load(
            (ROOT / f".github/workflows/{name}.yml").read_text(encoding="utf-8"),
            Loader=yaml.BaseLoader,
        )

    job = workflow("dashboard-publisher")["jobs"]["deploy-dashboard"]
    assert job["needs"] == "validate-source-run"
    assert job["concurrency"] == {
        "group": "github-pages-publisher",
        "queue": "max",
        "cancel-in-progress": "false",
    }
    steps = [step.get("name") for step in job["steps"]]
    assert (
        steps.index("Checkout GitHub Pages")
        < steps.index("Generate reports and stage the dashboard")
        < steps.index("Publish staged site to gh-pages")
    )
    assert job["steps"][-1]["if"] == "steps.stage.outputs.changed == 'true'"
    for name in (
        "reusable-allure-report",
        "reusable-test-runner",
        "smoke",
        "integration",
        "regression",
        "performance",
        "ui",
    ):
        assert "github-pages-publisher" not in str(workflow(name))
    assert "ref: gh-pages" not in (
        ROOT / ".github/workflows/reusable-allure-report.yml"
    ).read_text(encoding="utf-8")


def test_real_allure_replays_multiple_browsers_and_test_history(
    publisher, portal, submissions, tmp_path
):
    if not shutil.which("allure") or not shutil.which("java"):
        pytest.skip("Requires the Allure 2 CLI and Java")
    prepare, _ = submissions
    current = tmp_path / "initial"
    for number in (3, 2):
        stage = tmp_path / str(number)
        publisher.publish_reports(
            current,
            stage,
            **prepare(number, "ui", ("chromium", "firefox"), failed=number == 3),
        )
        current = stage
    assert orders(current, "ui") == [3, 2]
    assert portal.read_summary(current / "ui").counts["failed"] == 2
    assert portal.publication(current / "ui")[0] == "1003"
    tests = portal.read_json(current / "ui/history/history.json")
    assert set(tests) == {"chromium", "firefox"}
    for test in tests.values():
        assert [item["status"] for item in test["items"]] == ["failed", "passed"]
        assert test["statistic"]["total"] == 2


@pytest.mark.parametrize(
    "problem", ["no assets", "bad stats", "wrong run", "mixed runs", "no history"]
)
def test_invalid_generated_report_is_never_staged(
    publisher, submissions, simulate_cli, tmp_path, monkeypatch, problem
):
    import allure_results

    generate = allure_results.run_allure

    def damage(inputs, output):
        generate(inputs, output)
        if problem == "no assets":
            (output / "app.js").unlink()
        elif problem == "bad stats":
            (output / "widgets/summary.json").write_text("{}")
        elif problem == "no history":
            (output / "history/history-trend.json").unlink()
        else:
            ids = ["999"] if problem == "wrong run" else ["1001", "999"]
            (output / "widgets/environment.json").write_text(
                json.dumps([{"name": "ci_job_id", "values": ids}])
            )

    monkeypatch.setattr(allure_results, "run_allure", damage)
    prepare, _ = submissions
    with pytest.raises(ValueError):
        publisher.publish_reports(tmp_path / "empty", tmp_path / "stage", **prepare(1))
    assert not (tmp_path / "stage").exists()


def test_branch_push_rejects_stale_stage_and_retry_preserves_other_suite(
    publisher, submissions, simulate_cli, tmp_path
):
    """Run the workflow's actual push command against a disposable bare remote."""
    git = shutil.which("git")
    bash = (
        Path(git).parents[1] / "bin/bash.exe"
        if os.name == "nt" and git
        else shutil.which("bash")
    )
    if not git or not bash or not Path(bash).exists():
        pytest.skip("Requires Git and Bash")
    workflow = yaml.load(
        (ROOT / ".github/workflows/dashboard-publisher.yml").read_text("utf-8"),
        Loader=yaml.BaseLoader,
    )
    push = workflow["jobs"]["deploy-dashboard"]["steps"][-1]["run"]
    remote = tmp_path / "pages.git"
    subprocess.run([git, "init", "--bare", "-b", "gh-pages", remote], check=True)
    env = {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GITHUB_SERVER_URL": tmp_path.as_posix(),
        "GITHUB_REPOSITORY": "pages",
    }

    def publish(work, request, *, clone=True):
        work.mkdir()
        if clone:
            subprocess.run(
                [git, "clone", remote, work / "gh-pages"], check=True, env=env
            )
        publisher.publish_reports(work / "gh-pages", work / "site", **request)
        return subprocess.run(
            [bash, "-c", push],
            cwd=work,
            env={**env, "SOURCE_RUN_ID": request["run_id"]},
            capture_output=True,
            text=True,
        )

    def head():
        return subprocess.check_output(
            [git, "--git-dir", remote, "rev-parse", "gh-pages"]
        )

    prepare, _ = submissions
    first = publish(tmp_path / "first", prepare(1), clone=False)
    assert first.returncode == 0, first.stderr
    # Hold a checkout open while another suite advances the branch.
    stale = tmp_path / "stale"
    stale.mkdir()
    subprocess.run([git, "clone", remote, stale / "gh-pages"], check=True, env=env)
    other = publish(tmp_path / "other", prepare(3, "integration"))
    assert other.returncode == 0, other.stderr
    before = head()
    source = prepare(2)
    publisher.publish_reports(stale / "gh-pages", stale / "site", **source)
    rejected = subprocess.run(
        [bash, "-c", push],
        cwd=stale,
        env={**env, "SOURCE_RUN_ID": source["run_id"]},
        capture_output=True,
        text=True,
    )
    assert rejected.returncode != 0 and "rejected" in rejected.stderr
    assert head() == before
    retried = publish(tmp_path / "retry", source)
    assert retried.returncode == 0, retried.stderr
    for target, expected in (("orders/smoke", [2, 1]), ("orders/integration", [3])):
        data = subprocess.check_output(
            [
                git,
                "--git-dir",
                remote,
                "show",
                f"gh-pages:{target}/history/history-trend.json",
            ]
        )
        assert [x["buildOrder"] for x in json.loads(data)] == expected


@pytest.fixture
def attempt_evidence(submissions):
    """Model the run-wide REST inventory, including old same-name UI uploads."""
    prepare, archives = submissions
    inventory, jobs = [], []

    def upload(number, suite, legs, attempt, failed=False):
        request = prepare(number, suite, legs, failed=failed)
        for leg, artifact in zip(legs, request["inventory"]):
            raw = io.BytesIO(archives[artifact["id"]])
            with ZipFile(raw, "a") as data:
                data.writestr(
                    "publication-source.json",
                    json.dumps(
                        {
                            "source_run_id": request["run_id"],
                            "source_attempt": attempt,
                        }
                    ),
                )
            archives[artifact["id"]] = raw.getvalue()
            start = STARTED + timedelta(hours=attempt)
            artifact.update(
                created_at=start.isoformat(),
                digest="sha256:" + hashlib.sha256(raw.getvalue()).hexdigest(),
            )
            inventory.append(artifact)
            name = (
                f"Playwright UI Tests ({leg}) / Test • "
                if suite == "ui"
                else f"test ({leg}) / Test • {leg}"
            )
            jobs.append(
                dict(
                    id=artifact["id"] + 200,
                    run_attempt=attempt,
                    name=name,
                    conclusion="failure" if failed else "success",
                    steps=[
                        {"name": "Record Allure source attempt"},
                        {
                            "name": "Upload Allure results",
                            "conclusion": "success",
                            "started_at": start.isoformat(),
                            "completed_at": (start + timedelta(seconds=2)).isoformat(),
                        },
                    ],
                )
            )
        return {**request, "attempt": attempt}

    return upload, inventory, jobs


def test_replacement_replays_later_run_only_once(
    publisher, portal, submissions, attempt_evidence, simulate_cli, tmp_path
):
    upload, inventory, jobs = attempt_evidence

    def resolve(request):
        return {
            **request,
            "inventory": publisher.select_evidence(
                inventory, jobs, request["suite"], request["attempt"]
            ),
        }

    first = resolve(upload(1, "smoke", ["orders"], 1, failed=True))
    previous = tmp_path / "first"
    publisher.publish_reports(tmp_path / "empty", previous, **first)
    assert portal.read_summary(previous / "orders/smoke").outcome == "Failed"
    new = resolve(upload(1, "smoke", ["orders"], 2))
    replaced = tmp_path / "second"
    publisher.publish_reports(previous, replaced, **new)
    assert orders(replaced) == [1]
    assert portal.read_summary(replaced / "orders/smoke").outcome == "Passed"
    assert (
        portal.read_json(replaced / "orders/smoke/publication.json")["source_attempt"]
        == 2
    )
    for request in (first, new):
        publisher.publish_reports(replaced, tmp_path / "duplicate", **request)
        assert not (tmp_path / "duplicate").exists()

    later = tmp_path / "later"
    publisher.publish_reports(previous, later, **submissions[0](2))
    replay = tmp_path / "replay"
    publisher.publish_reports(later, replay, **new)
    assert orders(replay) == [2, 1]
    assert portal.publication(replay / "orders/smoke")[0] == "1002"
    assert (
        portal.read_json(replay / "publication-state/orders/smoke/runs.json")["runs"][
            0
        ]["source_attempt"]
        == 2
    )


def test_partial_ui_rerun_uses_evidence_per_browser(
    publisher, portal, attempt_evidence, tmp_path
):
    import allure_results

    if not shutil.which("allure") or not shutil.which("java"):
        pytest.skip("Requires the Allure 2 CLI and Java")
    upload, inventory, jobs = attempt_evidence
    first = upload(1, "ui", ["chromium"], 1)
    upload(1, "ui", ["firefox"], 1, failed=True)
    first["inventory"] = publisher.select_evidence(inventory, jobs, "ui", 1)
    before = tmp_path / "before"
    publisher.publish_reports(tmp_path / "empty", before, **first)
    assert portal.read_summary(before / "ui").outcome == "Failed"
    second = upload(1, "ui", ["firefox"], 2)
    second["inventory"] = publisher.select_evidence(inventory, jobs, "ui", 2)
    current = tmp_path / "current"
    publisher.publish_reports(before, current, **second)
    assert orders(current, "ui") == [1]
    assert portal.read_summary(current / "ui").counts["passed"] == 2
    receipt = portal.read_json(current / "publication-state/ui/runs.json")["runs"][0]
    assert [(a["job_id"], a["source_attempt"]) for a in receipt["artifacts"]] == [
        (201, 1),
        (203, 2),
    ]
    cases = allure_results.read_history(current / "ui")["history.json"]
    assert {k: [item["status"] for item in v["items"]] for k, v in cases.items()} == {
        "chromium": ["passed"],
        "firefox": ["passed"],
    }


@pytest.mark.parametrize("problem", ["missing", "ambiguous", "expired", "wrong marker"])
def test_rerun_requires_attributable_new_evidence(
    publisher, attempt_evidence, simulate_cli, tmp_path, problem
):
    upload, inventory, jobs = attempt_evidence
    first = upload(1, "smoke", ["orders"], 1, failed=True)
    first["inventory"] = publisher.select_evidence(inventory, jobs, "smoke", 1)
    previous = tmp_path / "original"
    publisher.publish_reports(tmp_path / "empty", previous, **first)
    incoming = upload(1, "smoke", ["orders"], 2)
    if problem == "missing":
        inventory.pop()
    elif problem == "ambiguous":
        inventory.append({**inventory[-1], "id": 222})
    elif problem == "expired":
        inventory[-1]["expired"] = True
    else:
        # Simulate ambiguous legacy naming with the wrong archive inside an
        # otherwise plausible second-attempt upload interval.
        inventory[0]["created_at"] = inventory.pop()["created_at"]
    out = tmp_path / "invalid"
    with pytest.raises(ValueError):
        incoming["inventory"] = publisher.select_evidence(inventory, jobs, "smoke", 2)
        publisher.publish_reports(previous, out, **incoming)
    assert not out.exists() and orders(previous) == [1]


def test_partial_rerun_cannot_drop_previously_published_destination(
    publisher, submissions, simulate_cli, tmp_path
):
    prepare, _ = submissions
    current = tmp_path / "current"
    publisher.publish_reports(
        tmp_path / "empty", current, **prepare(1, stems=("orders", "shared"))
    )
    incoming = prepare(1)
    incoming["inventory"][0]["source_attempt"] = 2
    with pytest.raises(ValueError, match="previously published"):
        publisher.publish_reports(current, tmp_path / "invalid", **incoming, attempt=2)
    assert not (tmp_path / "invalid").exists()
