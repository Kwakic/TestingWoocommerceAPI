"""Rehearse optional reporting with the release evidence writer and no live shop."""

import json
from pathlib import Path
import shutil
import subprocess
from unittest.mock import Mock

import pytest
import yaml

from scripts import staging_allure as report
from scripts.staging_evidence import Evidence
from scripts.staging_validation import SECRETS

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def sample(tmp_path, monkeypatch):
    """Project one set of observations into the mandatory evidence format."""
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    for key, value in {
        "GITHUB_SHA": "a" * 40,
        "GITHUB_RUN_ID": "321",
        "GITHUB_RUN_ATTEMPT": "2",
        "CANDIDATE_ATTEMPT": "1",
    }.items():
        monkeypatch.setenv(key, value)
    runtime = {name: "synthetic-private-" + name for name in SECRETS}
    evidence = Evidence(
        tmp_path / "mandatory", "ghcr.io/example/shop@sha256:" + "d" * 64, report.SUITES
    )
    evidence.data.update(deployment="PASS", runtime="PASS")
    cases = [
        report.Case("tests/shared/test_shop.py::test_health", "Smoke", "PASS", 10, 12),
        report.Case(
            "tests/shared/contracts/test_shop.py::test_schema",
            "Contract",
            "PASS",
            10,
            30,
        ),
        report.Case(
            "tests/products/api/test_shop.py::test_read[private-a]",
            "Integration",
            "PASS",
            10,
            55,
        ),
        report.Case(
            "tests/products/api/test_shop.py::test_read[private-b]",
            "Integration",
            "SKIP",
            10,
            11,
        ),
        report.Case(
            "tests/ui/tests/test_shop.py::test_checkout[chromium]",
            "UI",
            "PASS",
            10,
            64,
            browser="chromium",
        ),
    ]
    for suite in report.SUITES:
        evidence.start(suite)
        lines = [case.evidence_line() for case in cases if case.suite == suite]
        assert evidence.collect(
            suite, lines, [len(lines), 1, len(lines) - 1, 0, 0, 0, 0]
        )
        evidence.suites[suite]["status"] = "PASS"
    return evidence, cases, runtime


def export(tmp_path, sample):
    evidence, cases, runtime = sample
    return report.export_allure(tmp_path, cases, evidence.data, runtime, run_number=12)


def test_checked_results_are_minimal_and_reconcile(tmp_path, sample):
    evidence, cases, runtime = sample
    outcome = export(tmp_path, sample)
    assert not outcome.rejections and outcome.inspected == 7
    folder = report.approved_results(outcome.directory, evidence.data)
    assert report.check_allure_results(folder, runtime) == 7
    records = [json.loads(p.read_bytes()) for p in folder.glob("*-result.json")]
    assert len({r["uuid"] for r in records}) == len(cases)
    assert {r["historyId"] for r in records} == {c.history_id for c in cases}
    for r in records:
        assert set(r) == {
            "uuid",
            "historyId",
            "name",
            "fullName",
            "labels",
            "start",
            "stop",
            "status",
        }
        labels = {item["name"]: item["value"] for item in r["labels"]}
        assert labels["environment"] == "staging"
        assert labels["team"]
        if labels["entity"] == "products":
            assert labels["criticality"] == report.reporting_labels("products")["tier"]
        if labels["suite"] == "UI":
            assert labels["browser"] == "chromium"
    contents = b"".join(p.read_bytes() for p in folder.iterdir())
    assert b"private-" not in contents and b"tests/" not in contents
    assert b"ENV=staging" in contents and b"git_commit=" + b"a" * 40 in contents
    assert b"image_digest=sha256:" + b"d" * 64 in contents
    assert json.loads((folder / "executor.json").read_bytes())["buildUrl"].endswith(
        "/runs/321"
    )
    assert cases[2].history_id != cases[3].history_id
    assert cases[2].result()["uuid"] != cases[2].result()["uuid"]
    assert (
        cases[2].history_id
        == report.Case(
            "tests/products/api/test_shop.py::test_read[private-a]",
            "Integration",
            "FAIL",
            0,
            1,
            "assertion",
        ).history_id
    )


@pytest.mark.parametrize(
    "status,category",
    [
        ("FAIL", "assertion"),
        ("FAIL", "timeout"),
        ("FAIL", "http_5xx"),
        ("ERROR", "setup_error"),
        ("ERROR", "teardown_error"),
        ("ERROR", "runtime_error"),
    ],
)
def test_failure_categories(status, category):
    record = report.Case(
        "tests/products/test_shop.py::test_read", "Integration", status, 1, 2, category
    ).result()
    assert record["statusDetails"] == {"message": category}
    assert record["status"] == ("failed" if status == "FAIL" else "broken")


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "NOT_RUN"},
        {"category": "raw exception"},
        {"status": "FAIL", "category": "raw exception"},
        {"browser": "firefox"},
        {"nodeid": "tests/unknown/test_a.py::test_x"},
        {"nodeid": "tests/products/test_a.py::test_x\nprivate"},
        {"stop_ms": 0},
        {"suite": "random"},
    ],
)
def test_reject_arbitrary_fields(changes):
    fields = dict(
        nodeid="tests/products/test_a.py::test_x",
        suite="Integration",
        status="PASS",
        start_ms=1,
        stop_ms=2,
    )
    with pytest.raises(ValueError):
        report.Case(**(fields | changes))


@pytest.mark.parametrize(
    "problem",
    ["missing", "duplicate", "counts", "status", "identity", "secret", "credentials"],
)
def test_failed_export_leaves_no_files(tmp_path, sample, problem):
    evidence, cases, runtime = sample
    if problem == "missing":
        cases.pop()
    elif problem == "duplicate":
        cases.append(cases[0])
    elif problem == "counts":
        evidence.suites["Smoke"]["selected"] += 1
    elif problem == "status":
        evidence.suites["UI"]["cases"][0]["status"] = "FAIL"
    elif problem == "identity":
        evidence.data["commit"] = "invalid"
    elif problem == "secret":
        runtime["WC_SECRET"] = "test_checkout"
    else:
        runtime.clear()
    result = export(tmp_path, sample)
    assert result.rejections and result.directory is None
    assert report.approved_results(result.directory, evidence.data) is None
    assert list(tmp_path.iterdir()) == [evidence.directory]


@pytest.mark.parametrize(
    "problem", ["missing", "unreadable", "partial", "new_file", "changed", "stale"]
)
def test_upload_requires_exact_approval(tmp_path, sample, problem, monkeypatch):
    evidence, _, _ = sample
    directory = export(tmp_path, sample).directory
    status = directory / "safe-status.json"
    if problem == "missing":
        status.unlink()
    elif problem == "unreadable":
        read = Path.read_bytes

        def deny(path):
            if path == status:
                raise PermissionError
            return read(path)

        monkeypatch.setattr(Path, "read_bytes", deny)
    elif problem == "partial":
        status.write_text('{"safe":true}')
    elif problem == "new_file":
        (directory / "results" / "surprise.txt").write_text("extra")
    elif problem == "changed":
        (directory / "results" / "executor.json").write_text("{}")
    else:
        evidence.data["attempt"] = "3"
    assert report.approved_results(directory, evidence.data) is None


@pytest.mark.parametrize("passed", [True, False])
def test_optional_exception_cannot_change_release_or_cleanup(
    tmp_path, sample, monkeypatch, capsys, passed
):
    evidence, cases, _ = sample
    if not passed:
        cases[-1] = report.Case(
            "tests/ui/tests/test_shop.py::test_checkout[chromium]",
            "UI",
            "FAIL",
            10,
            15,
            "assertion",
            "chromium",
        )
        evidence.suites["UI"].update(status="FAIL", failed=1, pytest_exit=1)
        evidence.suites["UI"]["cases"][0]["status"] = "FAIL"
    failure = Mock(side_effect=OSError("private-error"))
    monkeypatch.setattr(report, "_write_results", failure)
    try:
        outcome = export(tmp_path, sample)
    finally:
        evidence.removed()
        evidence.save(passed)
    failure.assert_called_once()
    assert outcome.rejections == {"export_error": 1}
    saved = json.loads((evidence.directory / "staging.json").read_bytes())
    assert saved["teardown"] == "PASS"
    assert saved["status"] == ("PASS" if passed else "FAIL")
    assert "private-error" not in repr(outcome) + str(capsys.readouterr())


def test_smoke_failure_keeps_only_completed_results(tmp_path, sample):
    """Blocked suites must not create artificial passes or skips."""
    evidence, cases, _ = sample
    cases[:] = [
        report.Case(
            "tests/shared/test_shop.py::test_health",
            "Smoke",
            "FAIL",
            10,
            12,
            "assertion",
        )
    ]
    evidence.suites["Smoke"].update(status="FAIL", failed=1, pytest_exit=1)
    evidence.suites["Smoke"]["cases"][0]["status"] = "FAIL"
    for suite in ("Contract", "Integration", "UI"):
        evidence.suites[suite] = {"status": "NOT_RUN", "cases": []}
    folder = report.approved_results(export(tmp_path, sample).directory, evidence.data)
    (result,) = folder.glob("*-result.json")
    assert json.loads(result.read_bytes())["status"] == "failed"


def test_existing_cd_uploads_are_explicit():
    workflow = yaml.safe_load(
        (ROOT / ".github/workflows/continuous-delivery.yml").read_text(encoding="utf-8")
    )
    paths = [
        line
        for job in workflow["jobs"].values()
        for step in job["steps"]
        if step.get("uses", "").startswith("actions/upload-artifact@")
        for line in step["with"]["path"].splitlines()
    ]
    assert paths == [
        "candidate.json",
        *[
            "${{ runner.temp }}/staging-evidence/" + name
            for name in ("staging.json", "summary.md", "junit.xml")
        ],
    ]


def test_allure_cli_renders_checked_results(tmp_path, sample):
    """Render only synthetic checked output if Allure and Java are installed."""
    if not shutil.which("allure") or not shutil.which("java"):
        pytest.skip("Optional Allure CLI and Java required")
    folder = report.approved_results(export(tmp_path, sample).directory, sample[0].data)
    subprocess.run(
        [
            shutil.which("allure"),
            "generate",
            str(folder),
            "-o",
            str(tmp_path / "report"),
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    counts = json.loads((tmp_path / "report/widgets/summary.json").read_bytes())[
        "statistic"
    ]
    assert (counts["total"], counts["passed"], counts["skipped"]) == (5, 4, 1)
