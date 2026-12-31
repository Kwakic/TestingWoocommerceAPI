"""Rehearse optional reporting with the release evidence writer and no live shop."""

from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import Mock

import pytest
import yaml

from scripts.staging import allure_export as report
from scripts.staging import reporting as staging_reporting, upload as staging_upload
from scripts.analysis import compare_staging_rehearsals as rehearsals
from scripts.staging.evidence import Evidence
from scripts.staging.validation import RUNTIME_IDENTITY, SECRETS
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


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
    # Simulate the parent receiving one separately checked payload per suite.
    observations = []
    for suite in report.SUITES:
        payload, digest = report.encode_suite([c for c in cases if c.suite == suite])
        observations.extend(report.decode_suite(payload, digest, suite))
    sample = evidence, observations, runtime
    outcome = export(tmp_path, sample)
    assert outcome.status == "OK" and outcome.complete
    marker = json.loads(outcome.status_path.read_bytes())
    assert marker["complete"] is True and marker["reason"] is None
    assert marker["observations"] == len(cases)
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
def test_rejection_retains_only_private_status(tmp_path, sample, problem):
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
    assert result.status == "REJECTED" and not result.complete
    assert list(tmp_path.rglob("*.*")) == [result.status_path]
    assert json.loads(result.status_path.read_bytes()) == {
        "status": "REJECTED",
        "reason": result.reason,
        "safe": False,
        "complete": False,
    }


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
    assert outcome.status == "FAILED" and not outcome.complete
    saved = json.loads((evidence.directory / "staging.json").read_bytes())
    assert saved["teardown"] == "PASS"
    assert saved["status"] == ("PASS" if passed else "FAIL")
    assert "private-error" not in repr(outcome) + str(capsys.readouterr())


def stop_after_smoke(sample):
    """Model the release runner blocking dependent suites after Smoke fails."""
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


def test_smoke_failure_keeps_only_completed_results(tmp_path, sample):
    """Blocked suites must not create artificial passes or skips."""
    evidence, cases, _ = sample
    stop_after_smoke(sample)
    outcome = export(tmp_path, sample)
    marker = json.loads(outcome.status_path.read_bytes())
    assert marker["status"] == outcome.status == "PARTIAL"
    assert marker["reason"] == "SMOKE_FAILED"
    assert marker["complete"] is False
    folder = report.approved_results(outcome.directory, evidence.data)
    (result,) = folder.glob("*-result.json")
    assert json.loads(result.read_bytes())["status"] == "failed"
    assert (
        report.approved_results(outcome.directory, evidence.data, require_complete=True)
        is None
    )
    cases.clear()
    assert export(tmp_path, sample).status == "REJECTED"


def test_not_requested_has_no_files():
    status = report.Export()
    assert status.status == "NOT_REQUESTED"
    assert not status.complete and status.status_path is None


@pytest.mark.parametrize("problem", ["totals", "teardown"])
def test_saved_evidence_must_agree_with_suite_rows(tmp_path, sample, problem):
    evidence = sample[0]
    evidence.removed()
    evidence.save(True)
    if problem == "totals":
        evidence.data["totals"]["selected"] += 1
    else:
        evidence.data["teardown"] = "UNCONFIRMED"
    assert export(tmp_path, sample).status == "REJECTED"


def test_private_roundtrip_and_checksum(sample):
    _, cases, _ = sample
    payload, checksum = report.encode_suite(cases[2:4])
    assert b"private" not in payload and b"tests/" not in payload
    observations = report.decode_suite(payload, checksum, "Integration")
    assert [c.evidence_line() for c in observations] == [
        c.evidence_line() for c in cases[2:4]
    ]
    assert len({c.name for c in observations}) == 2
    assert all(c.source_name == "test_shop::test_read" for c in observations)
    assert observations[0].name.endswith(f"[{cases[2].history_id[:16]}]")
    assert observations[0].result()["historyId"] == cases[2].history_id
    changed, _ = report.encode_suite(cases[2:4][::-1])
    with pytest.raises(ValueError):
        report.decode_suite(changed, checksum, "Integration")
    with pytest.raises(ValueError):
        report.decode_suite(payload, checksum, "Contract")


@pytest.mark.parametrize(
    "problem",
    [
        "extra",
        "missing",
        "unknown_category",
        "bad_name",
        "too_long",
        "bad_suffix",
        "timestamp",
        "bad_hash",
        "duplicate_case",
        "duplicate_key",
        "bad_version",
        "extra_envelope",
        "invalid_json",
        "oversize",
        "empty",
    ],
)
def test_closed_observation_schema(sample, problem):
    payload, _ = report.encode_suite([sample[1][0]])
    data = json.loads(payload)
    row = data["cases"][0]
    if problem == "extra":
        row["team"] = "private"
    elif problem == "missing":
        del row["category"]
    elif problem == "unknown_category":
        row.update(category="private", status="FAIL")
    elif problem == "bad_name":
        row["name"] += "@private"
    elif problem == "too_long":
        row["name"] += "a" * 256
    elif problem == "bad_suffix":
        row["name"] += "[private]"
    elif problem == "timestamp":
        row["start_ms"] = True
    elif problem == "bad_hash":
        row["history_id"] = "x" * 64
    elif problem == "duplicate_case":
        data["cases"].append(row)
    elif problem == "bad_version":
        data["version"] = 2
    elif problem == "extra_envelope":
        data["private"] = True
    elif problem == "empty":
        data["cases"] = []
    payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    if problem == "duplicate_key":
        payload = payload.replace(b'"version":1', b'"version":1,"version":1')
    elif problem == "invalid_json":
        payload = b"private"
    elif problem == "oversize":
        payload = b" " * (4 * 1024 * 1024 + 1)
    with pytest.raises(ValueError, match="^Invalid suite observations$"):
        report.decode_suite(payload, sha256(payload).hexdigest(), "Smoke")


@pytest.mark.parametrize("suite", ["Contract", "Integration", "UI"])
def test_assertion_retains_real_skips_and_all_safe_outcomes(tmp_path, sample, suite):
    evidence, cases, _ = sample
    index = {"Contract": 1, "Integration": 2, "UI": 4}[suite]
    old = cases[index]
    cases[index] = report.Observation(
        **(vars(old) | {"status": "FAIL", "category": "assertion"})
    )
    evidence.suites[suite].update(status="FAIL", failed=1, pytest_exit=1)
    evidence.suites[suite]["cases"][0]["status"] = "FAIL"
    if suite != "UI":
        cases.pop()
        evidence.suites["UI"] = {"status": "NOT_RUN", "cases": []}
    outcome = export(tmp_path, sample)
    assert outcome.complete == (suite == "UI")
    assert outcome.reason == (None if suite == "UI" else f"{suite.upper()}_FAILED")
    folder = report.approved_results(outcome.directory, evidence.data)
    results = [json.loads(p.read_bytes()) for p in folder.glob("*-result.json")]
    assert len(results) == len(cases)
    assert sum(r["status"] == "skipped" for r in results) == 1
    if suite == "Contract":
        evidence.suites["Integration"] = {"status": "NOT_RUN", "cases": []}
        del cases[2:]
        assert export(tmp_path, sample).status == "REJECTED"


def test_setup_error_omits_not_run_but_requires_every_final_case(tmp_path, sample):
    evidence, cases, _ = sample
    cases[2:] = [
        report.Case(
            "tests/products/api/test_shop.py::test_read[private-a]",
            "Integration",
            "ERROR",
            1,
            2,
            "setup_error",
        )
    ]
    row = evidence.suites["Integration"]
    row.update(status="INCOMPLETE", executed=0, failed=1, skipped=0, pytest_exit=2)
    row["cases"][0]["status"] = "ERROR"
    row["cases"][1]["status"] = "NOT_RUN"
    evidence.suites["UI"] = {"status": "NOT_RUN", "cases": []}
    outcome = export(tmp_path, sample)
    assert outcome.status == "PARTIAL" and outcome.reason == "SUITE_ERROR"
    folder = report.approved_results(outcome.directory, evidence.data)
    statuses = [
        json.loads(p.read_bytes())["status"] for p in folder.glob("*-result.json")
    ]
    assert sorted(statuses) == ["broken", "passed", "passed"]
    cases.pop()
    assert export(tmp_path, sample).status == "REJECTED"


@pytest.mark.parametrize(
    "key,value",
    [
        ("status", "OK"),
        ("reason", "UNKNOWN"),
        ("complete", True),
        ("observations", 0),
    ],
)
def test_changed_partial_approval_is_rejected(tmp_path, sample, key, value):
    evidence, cases, _ = sample
    cases[0] = report.Case(
        "tests/shared/test_shop.py::test_health", "Smoke", "FAIL", 10, 12, "assertion"
    )
    del cases[1:]
    evidence.suites["Smoke"].update(status="FAIL", failed=1, pytest_exit=1)
    evidence.suites["Smoke"]["cases"][0]["status"] = "FAIL"
    for suite in report.SUITES[1:]:
        evidence.suites[suite] = {"status": "NOT_RUN", "cases": []}
    outcome = export(tmp_path, sample)
    marker = json.loads(outcome.status_path.read_bytes())
    marker[key] = value
    outcome.status_path.write_text(json.dumps(marker, sort_keys=True), encoding="utf-8")
    assert report.approved_results(outcome.directory, evidence.data) is None


@pytest.mark.parametrize(
    "filename", ["uuid-attachment.txt", "a-attachment.json", ".hidden", "a.zip"]
)
def test_unexpected_files_rejected_before_and_after_scan(
    tmp_path, sample, monkeypatch, filename
):
    outcome = export(tmp_path, sample)
    (outcome.directory / "results" / filename).write_text("extra")
    assert report.approved_results(outcome.directory, sample[0].data) is None
    original = report._write_results

    def add_unexpected(folder, *args):
        original(folder, *args)
        (folder / filename).write_text("extra")

    monkeypatch.setattr(report, "_write_results", add_unexpected)
    result = export(tmp_path, sample)
    assert result.status == "REJECTED" and result.directory is None
    assert not list(tmp_path.glob("private-*"))


def test_timeout_never_authorizes_partial_output(tmp_path, sample, monkeypatch):
    monkeypatch.setattr(
        report,
        "_write_results",
        Mock(side_effect=subprocess.TimeoutExpired("private", 1)),
    )
    outcome = export(tmp_path, sample)
    assert outcome.status == "FAILED" and outcome.reason == "TIMEOUT"
    assert not list(tmp_path.rglob("*-result.json"))
    assert "private" not in outcome.status_path.read_text()
    assert report.approved_results(outcome.status_path.parent, sample[0].data) is None


def test_exporter_uses_no_command_line_for_secrets(tmp_path, sample, monkeypatch):
    """The offline exporter must keep the credential check in process."""
    launch = Mock(side_effect=AssertionError)
    monkeypatch.setattr(subprocess, "Popen", launch)
    assert export(tmp_path, sample).status == "OK"
    launch.assert_not_called()


def test_timeout_in_release_evidence_is_not_a_completed_suite(tmp_path, sample):
    sample[0].suites["UI"] = {"status": "TIMEOUT", "cases": []}
    sample[1].pop()
    assert export(tmp_path, sample).status == "FAILED"


def test_rehearsal_comparison_preserves_verdict_and_stable_ids(tmp_path, sample):
    """Exercise three independent report files. No running shop is required."""
    evidence, cases, _ = sample
    evidence.removed()
    evidence.save(True)
    baseline = evidence.directory / "staging.json"
    first, second = tmp_path / "B.json", tmp_path / "C.json"
    evidence.suites["Smoke"]["seconds"] = 4.12
    first.write_text(json.dumps(evidence.data))
    b = export(tmp_path, sample)
    evidence.data["attempt"] = "3"
    second.write_text(json.dumps(evidence.data))
    c = export(tmp_path, sample)
    assert rehearsals.compare(baseline, first, b.directory, second, c.directory) == len(
        cases
    )
    with pytest.raises(ValueError, match="separate"):
        rehearsals.compare(baseline, first, b.directory, first, b.directory)
    cases[2] = report.Case(
        "tests/products/api/test_shop.py::test_read[private-a2]",
        "Integration",
        "PASS",
        13,
        30,
    )
    drift = export(tmp_path, sample)
    with pytest.raises(ValueError, match="History IDs"):
        rehearsals.compare(baseline, first, b.directory, second, drift.directory)
    second.write_text(json.dumps(evidence.data | {"teardown": "UNCONFIRMED"}))
    with pytest.raises(ValueError, match="evidence mismatch"):
        rehearsals.compare(baseline, first, b.directory, second, c.directory)


def test_different_candidate_keeps_history_and_invalidates_old_approval(
    tmp_path, sample
):
    evidence, cases, _ = sample
    first = export(tmp_path, sample)
    ids = rehearsals.history_ids(evidence.data, first.directory)
    evidence.data.update(
        image="ghcr.io/example/shop@sha256:" + "e" * 64, commit="b" * 40
    )
    cases[2] = report.Case(
        "tests/products/api/test_shop.py::test_read[private-a]",
        "Integration",
        "PASS",
        71,
        80,
    )
    second = export(tmp_path, sample)
    assert ids == rehearsals.history_ids(evidence.data, second.directory)
    assert report.approved_results(first.directory, evidence.data) is None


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
        "${{ runner.temp }}/staging-allure/results/",
    ]


@pytest.fixture
def hosted_export(tmp_path, sample, monkeypatch):
    """Run the actual worker and approval handoff with synthetic credentials."""
    evidence, cases, runtime = sample
    runtime.update(
        RUNTIME_IDENTITY,
        COMPOSE_PROJECT_NAME="wc-staging-" + "0" * 20,
        WP_PORT="49153",
        DB_PORT="49152",
    )
    output = tmp_path / "validation-output"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setenv("GITHUB_RUN_NUMBER", "12")
    monkeypatch.setenv("RUNNER_TEMP", str(tmp_path))
    monkeypatch.setenv("STAGING_IMAGE", evidence.data["image"])
    monkeypatch.setattr(subprocess, "check_output", Mock(return_value="a" * 40))

    def prepare(passed=True):
        evidence.removed()
        evidence.save(passed)
        evidence.directory.rename(tmp_path / "staging-evidence")
        monkeypatch.setenv("VALIDATION_OUTCOME", "success" if passed else "failure")
        folder = tmp_path / "staging-allure"
        status = staging_reporting.publish_local(folder, evidence.data, runtime, cases)
        assert status in ("OK", "PARTIAL")
        approval = (folder / "safe-status.json").read_bytes()
        digest = sha256(approval).hexdigest()
        assert output.read_text().splitlines() == [f"approval_sha256={digest}"]
        monkeypatch.setenv("APPROVAL_SHA256", digest)
        monkeypatch.setenv("GITHUB_OUTPUT", str(tmp_path / "gate-output"))
        return folder

    return prepare


@pytest.mark.parametrize("partial", [False, True])
def test_hosted_export_approval(tmp_path, hosted_export, sample, partial):
    """A failed release can still provide checked diagnostic results."""
    if partial:
        stop_after_smoke(sample)
    hosted_export(not partial)
    assert staging_upload.main() == 0
    status = "PARTIAL" if partial else "OK"
    assert (tmp_path / "gate-output").read_text().splitlines() == [f"status={status}"]


def test_upload_requires_exact_release_and_attempt(hosted_export):
    hosted_export()
    env = dict(os.environ)
    for key, wrong in {
        "GITHUB_ACTIONS": "false",
        "GITHUB_SHA": "b" * 40,
        "GITHUB_RUN_ID": "37",
        "GITHUB_RUN_ATTEMPT": "3",
        "CANDIDATE_ATTEMPT": "2",
        "STAGING_IMAGE": "ghcr.io/example/shop@sha256:" + "a" * 64,
        "VALIDATION_OUTCOME": "failure",
        "APPROVAL_SHA256": "0" * 64,
    }.items():
        assert staging_upload.upload_status(env | {key: wrong}) == "REJECTED"
        assert (
            staging_upload.upload_status({k: v for k, v in env.items() if k != key})
            == "REJECTED"
        )


@pytest.mark.parametrize(
    "damage", ["missing", "invalid", "attachment", "rebuilt", "evidence"]
)
def test_green_release_rejects_untrusted_upload(
    tmp_path, hosted_export, damage, capsys
):
    folder = hosted_export()
    marker = folder / "safe-status.json"
    source = tmp_path / "staging-evidence" / "staging.json"
    results = folder / "results"
    if damage == "missing":
        marker.unlink()
    elif damage == "invalid":
        marker.write_bytes(b"private-data")
    elif damage == "attachment":
        (results / "private-data-attachment.txt").write_bytes(b"private-data")
    elif damage == "rebuilt":
        (results / "executor.json").write_bytes(b"private-data")
        evidence = json.loads(source.read_bytes())
        marker.write_bytes(report._manifest(results, evidence))
        assert report.approved_results(folder, evidence) == results
    else:
        evidence = json.loads(source.read_bytes())
        evidence["totals"]["selected"] += 1
        source.write_text(json.dumps(evidence))
    assert staging_upload.main() == 1
    assert (tmp_path / "gate-output").read_text().splitlines() == ["status=REJECTED"]
    assert json.loads(source.read_bytes())["status"] == "PASS"
    assert "private-data" not in str(capsys.readouterr())


def test_workflow_requires_approval_before_short_lived_upload():
    jobs = yaml.safe_load(
        (ROOT / ".github/workflows/continuous-delivery.yml").read_text(encoding="utf-8")
    )["jobs"]
    staging = jobs["staging"]
    approval, upload = staging["steps"][-2:]
    assert approval["run"] == "python -m scripts.staging.upload"
    assert (
        "steps.validation.outputs.approval_sha256" in approval["env"]["APPROVAL_SHA256"]
    )
    assert "steps.validation.outcome == 'failure'" in approval["if"]
    assert approval["continue-on-error"] is upload["continue-on-error"] is True
    assert upload["if"] == (
        "${{ !cancelled() && steps.approval.outcome == 'success' && "
        "(steps.approval.outputs.status == 'OK' || steps.approval.outputs.status == 'PARTIAL') }}"
    )
    assert upload["with"]["retention-days"] == 7
    assert upload["with"]["if-no-files-found"] == "error"
    assert upload["with"]["name"] == (
        "staging-allure-${{ steps.approval.outputs.status }}-"
        "${{ github.sha }}-${{ github.run_id }}-${{ github.run_attempt }}"
    )
    assert staging["outputs"] == {
        "approval": "${{ steps.approval.outcome }}",
        "report_status": "${{ steps.approval.outputs.status }}",
        "upload": "${{ steps.allure_upload.outcome }}",
        "artifact_id": "${{ steps.allure_upload.outputs.artifact-id }}",
    }
    job = jobs["staging-reporting"]
    assert job["needs"] == "staging" and job["permissions"] == {}
    assert job["if"] == "${{ !cancelled() && needs.staging.result != 'skipped' }}"


@pytest.mark.parametrize(
    "approval,status,upload,artifact_id,expected",
    [
        ("success", "OK", "success", "123", 0),
        ("success", "PARTIAL", "success", "123", 0),
        ("failure", "REJECTED", "skipped", "", 1),
        ("success", "REJECTED", "success", "123", 1),
        ("success", "OK", "failure", "123", 1),
        ("success", "OK", "success", "", 1),
        ("success", "OK", "success", "private-data", 1),
        ("", "", "", "", 1),
    ],
)
def test_reporting_job_outcome(
    tmp_path, approval, status, upload, artifact_id, expected
):
    """Execute the actual reporting job script without contacting GitHub."""
    job = yaml.safe_load(
        (ROOT / ".github/workflows/continuous-delivery.yml").read_text(encoding="utf-8")
    )["jobs"]["staging-reporting"]
    (step,) = job["steps"]
    summary = tmp_path / "summary.md"
    env = {"GITHUB_STEP_SUMMARY": str(summary), "PYTHONIOENCODING": "utf-8"}
    if "SYSTEMROOT" in os.environ:
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
    outputs = dict(
        approval=approval, report_status=status, upload=upload, artifact_id=artifact_id
    )
    for name, expression in step["env"].items():
        key = expression.removeprefix("${{ needs.staging.outputs.").removesuffix(" }}")
        env[name] = outputs[key]
    assert step["shell"] == "python"
    script = tmp_path / "reporting.py"
    script.write_text(step["run"], encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script)],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == expected
    assert b"private-data" not in result.stdout + result.stderr
    text = summary.read_text(encoding="utf-8")
    assert ("FAILED" if expected else status) in text
    assert "private-data" not in text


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
