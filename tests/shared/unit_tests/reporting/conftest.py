"""Share CI and Staging producers only within the offline reporting suite."""

from datetime import timedelta
import hashlib
import io
import json
import shutil
from zipfile import ZipFile

import pytest

from scripts.staging import allure_export as allure
from scripts.reporting.allure import allure_results
from scripts.reporting.portal import generate_portal
from scripts.reporting.publisher import publish_reports
from scripts.reporting.verification import verify_staging_artifacts as verifier
from scripts.staging.evidence import Evidence
from scripts.staging.validation import SECRETS
from tests.shared.unit_tests.paths import ROOT
from scripts.reporting.preview import preview_publisher_site as preview
from scripts.reporting.publisher import (
    publisher_site as central,
    publisher_sources as sources,
    publication_receipts as receipts,
)
from .helpers import PUBLISHED, STARTED, report, read, save, simulate


@pytest.fixture
def portal():
    """Expose the portal module to tests that inspect its rendering."""
    return generate_portal


@pytest.fixture
def publisher():
    """Expose the CI publisher used by the hosted command."""
    return publish_reports


@pytest.fixture
def submissions(publisher, monkeypatch, tmp_path):
    """Build CI artifacts and serve their exact bytes in place of GitHub."""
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


COMMIT = "a" * 40
DIGEST = "sha256:" + "d" * 64
IMAGE = "ghcr.io/kwakic/testingwoocommerceapi-woocommerce-candidate@" + DIGEST


@pytest.fixture
def bundle(tmp_path, monkeypatch):
    """Make a hosted-style attempt from synthetic observations and real writers."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.setenv("CANDIDATE_ATTEMPT", "1")

    def build(problem=None, *, number=12, attempt=2):
        run_id = str(309 + number)
        commit = COMMIT if number == 12 else f"{number:040x}"
        monkeypatch.setenv("GITHUB_RUN_ID", run_id)
        monkeypatch.setenv("GITHUB_RUN_ATTEMPT", str(attempt))
        monkeypatch.setenv("GITHUB_SHA", commit)
        folder = tmp_path / f"source-{number}-{attempt}"
        source = Evidence(folder / "mandatory", IMAGE, allure.SUITES)
        source.data.update(deployment="PASS", runtime="PASS")
        cases = []
        for suite in allure.SUITES:
            source.start(suite)
            if suite == "Smoke" and problem == "setup":
                # The child reports the fixture error and marks its remaining
                # selected case NOT_RUN. Only the error goes into Allure.
                error = allure.Case(
                    "tests/shared/test_store.py::test_smoke",
                    suite,
                    "ERROR",
                    1,
                    5,
                    "setup_error",
                )
                cases.append(error)
                assert not source.collect(
                    suite,
                    [
                        error.evidence_line(),
                        b"STAGING_CASE NOT_RUN test_store test_remaining",
                    ],
                    [2, 0, 0, 1, 0, 1, 2],
                )
                break
            failed = problem == suite
            status = "FAIL" if failed else "PASS"
            browser = "chromium" if suite == "UI" else None
            scope = "ui" if browser else "shared"
            case = allure.Case(
                f"tests/{scope}/test_store.py::test_{suite.lower()}",
                suite,
                status,
                1,
                25,
                "assertion" if failed else None,
                browser,
            )
            group = [case]
            if suite == "Integration":
                for param in ("a", "b"):
                    group.append(
                        allure.Case(
                            f"tests/products/test_shop.py::test_read[{param}]",
                            suite,
                            "SKIP",
                            2,
                            10,
                        )
                    )
            cases.extend(group)
            assert source.collect(
                suite,
                [c.evidence_line() for c in group],
                [len(group), 1, len(group) - 1, int(failed), 0, 0, int(failed)],
            )
            source.suites[suite]["status"] = status
            if failed and suite == "Smoke":
                break
        source.removed()
        source.save(problem is None)
        runtime = {name: "synthetic-private-" + name for name in SECRETS}
        result = allure.export_allure(
            folder, cases, source.data, runtime, run_number=number
        )
        assert result.status in ("OK", "PARTIAL")
        versions = (ROOT / "docker/dev/application/versions.env").read_text(
            encoding="utf-8"
        )
        manifest = {
            "status": "candidate",
            "visibility": "public",
            "repository": allure.REPOSITORY,
            "commit": commit,
            "run_id": run_id,
            "attempt": "1",
            "tag": f"sha-{commit}-{run_id}-1",
            "image": IMAGE,
            "digest": DIGEST,
            "versions": dict(
                line.split("=", 1)
                for line in versions.splitlines()
                if "_VERSION=" in line
            ),
        }
        record = {key: source.data[key] for key in verifier.IDENTITY}
        record.update(
            run_number=number,
            release=source.data["status"],
            export=result.status,
            sha256={},
        )
        names = {
            "candidate": f"woocommerce-candidate-{commit}-1.zip",
            "evidence": f"staging-evidence-{commit}-{run_id}-{attempt}.zip",
            "allure": f"staging-allure-{result.status}-{commit}-{run_id}-{attempt}.zip",
        }
        files = {
            "candidate": {"candidate.json": json.dumps(manifest).encode()},
            "evidence": {p.name: p.read_bytes() for p in source.directory.iterdir()},
            "allure": {
                p.name: p.read_bytes() for p in (result.directory / "results").iterdir()
            },
        }
        return record, names, files

    return build


@pytest.fixture
def batch(tmp_path, submissions, bundle, simulate_cli, monkeypatch):
    """Use actual ZIP verifiers and both history engines. Stub GitHub and Java only."""
    builder = central.builder
    ci_generate = builder.publisher.run_allure
    monkeypatch.setattr(builder, "_check_cli", lambda: None)

    def render(inputs, out):
        if out.name == "release":
            simulate(inputs, out)
        else:
            ci_generate(inputs, out)

    monkeypatch.setattr(builder.publisher, "run_allure", render)
    template = read(preview.SNAPSHOT)["run"]
    pending = {}
    calls = []

    def release(number=11, attempt=1, problem=None):
        record, names, files = bundle(problem, number=number, attempt=attempt)
        record.update(complete=record["export"] == "OK", synthetic=False)
        save(tmp_path, record, names, files)
        run = template | dict(
            id=int(record["run_id"]),
            run_attempt=attempt,
            run_number=number,
            head_sha=record["commit"],
            conclusion="failure" if problem else "success",
        )
        pending[sources.source(run)] = lambda: verifier.verified_bundle(
            record, tmp_path
        )
        return run

    def operational(number, suite="smoke", entity="orders"):
        prepare, _ = submissions
        submission = prepare(number, suite, (entity,))
        run = template | dict(
            id=int(submission["run_id"]),
            run_number=number,
            head_sha=submission["commit"],
            path=f".github/workflows/{suite}.yml",
            name=f"{suite} tests",
            workflow_id=99,
        )
        job = (
            f"Playwright UI Tests ({entity}) / Test •"
            if suite == "ui"
            else f"Test • {entity}"
        )
        started = "2026-01-01T00:00:00Z"
        jobs = [
            dict(
                id=10,
                name=job,
                run_attempt=1,
                conclusion="success",
                steps=[
                    dict(
                        name="Upload Allure results",
                        conclusion="success",
                        started_at=started,
                        completed_at=started,
                    )
                ],
            )
        ]
        artifacts = [
            a | dict(created_at=started, expired=False) for a in submission["inventory"]
        ]
        pending[sources.source(run)] = lambda: (artifacts, jobs)
        return run

    def resolve(item):
        calls.append(item)
        return pending[item]()

    def stage(previous, *runs, base="b" * 40, first=dict.fromkeys(receipts.SUITES, 11)):
        output = tmp_path / f"result-{len(list(tmp_path.glob('result-*')))}"
        pages = [dict(total_count=len(runs), workflow_runs=[run]) for run in runs]
        result = central.stage_batch(
            previous or tmp_path / "empty",
            output,
            base=base,
            pages=pages,
            first=first,
            read_ci=resolve,
            read_staging=resolve,
            now=PUBLISHED,
            bootstrap=previous is None,
        )
        return output, result

    stage.release, stage.ci, stage.calls, stage.pending = (
        release,
        operational,
        calls,
        pending,
    )
    return stage
