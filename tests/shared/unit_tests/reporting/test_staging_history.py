"""Exercise the local Staging builder without GitHub, Docker or public writes."""

from collections import Counter
from pathlib import Path
import shutil
import subprocess

import pytest

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure import staging_history as policy
from scripts.reporting.verification.verify_staging_artifacts import VerificationError
from .helpers import read, save, simulate, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Place every report in this test's own workspace, including real CLI tests."""
    monkeypatch.setattr(builder, "REPORTS", tmp_path / "reports")
    return builder.REPORTS / "synthetic/staging/release"


@pytest.fixture
def submit(workspace, bundle, tmp_path):
    """Recreate all three ZIPs including their producer metadata for each run."""

    def prepare(number, attempt=1, problem=None):
        record, names, files = bundle(problem, number=number, attempt=attempt)
        record.update(complete=record["export"] == "OK", synthetic=True)
        path = save(tmp_path, record, names, files)
        target = tmp_path / f"{number}-{attempt}.json"
        path.rename(target)
        return target

    def send(number, attempt=1, problem=None):
        return builder.build(
            prepare(number, attempt, problem), tmp_path, synthetic=True
        )

    send.prepare = prepare
    return send


@pytest.fixture
def simulated(monkeypatch, submit):
    """Keep the live publisher renderer and replace its external process only."""
    monkeypatch.setattr(builder, "_check_cli", lambda: None)
    monkeypatch.setattr(builder.publisher, "run_allure", simulate)
    return submit


def orders(report):
    return [p["buildOrder"] for p in read(report / "history/history-trend.json")]


def test_insert_late_then_replace_latest_only(workspace, simulated, tmp_path):
    assert simulated(12, 2, "UI") == "append"
    assert simulated(11) == "insert"
    assert orders(workspace) == [12, 11]
    receipt = workspace / "publication.json"
    assert read(receipt)["latest_complete"]["release"] == "FAIL"
    original = snapshot(workspace.parent)
    for number, attempt, reason in [
        (11, 2, "older point"),
        (12, 1, "stale"),
        (10, 1, "outside replay"),
    ]:
        with pytest.raises(policy.HistoryError, match=reason):
            simulated(number, attempt)
    assert snapshot(workspace.parent) == original
    assert simulated(12, 10) == "replace"
    assert orders(workspace) == [12, 11]
    assert read(receipt)["latest_complete"]["attempt"] == "10"
    assert all(
        len(v["items"]) == 2 for v in read(workspace / "history/history.json").values()
    )
    original = snapshot(workspace.parent)
    assert (
        builder.build(tmp_path / "12-10.json", tmp_path, synthetic=True) == "unchanged"
    )
    assert snapshot(workspace.parent) == original


def test_partial_is_visible_without_replacing_report(workspace, simulated, tmp_path):
    assert simulated(10, 1, "Smoke") == "partial"
    assert not (workspace / "index.html").exists()
    receipt = workspace / "publication.json"
    assert read(receipt)["latest_complete"] is None
    assert read(receipt)["latest_successful"] is None
    assert simulated(11) == "append"
    previous = snapshot(workspace.parent)
    assert simulated(12, 1, "Smoke") == "partial"
    assert (
        builder.build(tmp_path / "12-1.json", tmp_path, synthetic=True)
        == "partial-unchanged"
    )
    assert read(receipt)["latest_attempt"]["complete"] is False
    assert read(receipt)["latest_complete"]["run_number"] == 11
    assert [k for k, v in snapshot(workspace.parent).items() if previous[k] != v] == [
        Path("release/publication.json")
    ]
    assert simulated(12, 2, "UI") == "append"
    assert read(receipt)["latest_complete"]["release"] == "FAIL"
    assert read(receipt)["latest_successful"]["run_number"] == 11
    assert orders(workspace) == [12, 11]


def test_missing_replay_inputs_preserve_newer_point(workspace, simulated, tmp_path):
    simulated(12)
    original = snapshot(workspace.parent)
    next(tmp_path.glob("staging-allure-*.zip")).unlink()
    with pytest.raises(VerificationError):
        simulated(11)
    assert original == snapshot(workspace.parent)


def test_no_cross_environment_writes(workspace, simulated, tmp_path):
    root = builder.REPORTS
    for target in (
        "products/smoke/history/history.json",
        "ui/index.html",
        "index.html",
        "build.json",
        "publication-state/shared/smoke/runs.json",
        "staging/release/index.html",
    ):
        path = root / target
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"existing")
    before = snapshot(root)
    simulated(11)
    simulated(12)
    assert {
        k: v for k, v in snapshot(root).items() if k.parts[0] != "synthetic"
    } == before
    with pytest.raises(policy.HistoryError, match="source type"):
        builder.build(tmp_path / "12-1.json", tmp_path)
    assert (root / "staging/release/index.html").read_bytes() == b"existing"


@pytest.mark.parametrize("change", ["legacy", "bool", "partial", "tamper", "source"])
def test_require_reviewed_coverage(workspace, submit, tmp_path, change):
    path = submit.prepare(11, problem="Smoke" if change == "partial" else None)
    data = read(path)
    if change == "legacy":
        del data["complete"], data["synthetic"]
    elif change == "bool":
        data["complete"] = 1
    elif change == "partial":
        data["complete"] = True
    elif change == "source":
        data["synthetic"] = False
    else:
        data["sha256"]["allure"] = "0" * 64
    builder._write(path, data)
    with pytest.raises((policy.HistoryError, VerificationError)):
        builder.build(path, tmp_path, synthetic=True)
    assert not workspace.exists()


@pytest.mark.parametrize("change", ["run_id", "run_number", "commit", "sha256"])
def test_conflicting_same_attempt(workspace, simulated, change):
    simulated(11)
    original = read(workspace / "publication.json")["latest_attempt"]
    other = original | {
        change: {
            "run_id": "89",
            "run_number": 9,
            "commit": "c" * 40,
            "sha256": original["sha256"] | {"candidate": "0" * 64},
        }[change]
    }
    with pytest.raises(policy.HistoryError, match="conflicting"):
        policy.action([original], original, other)


@pytest.mark.parametrize(
    "damage",
    [
        "id",
        "oversize",
        "order",
        "extra",
        "count",
        "detail",
        "file",
        "items",
        "ledger",
        "checkpoint",
        "version",
    ],
)
def test_untrusted_restore_never_reaches_allure(
    workspace, simulated, damage, monkeypatch
):
    simulated(11)
    report = workspace / "history"
    receipt = workspace / "publication.json"
    data = read(receipt)
    history = builder.publisher.read_history(workspace)
    cases = history["history.json"]
    case = next(iter(cases.values()))
    trend = history["history-trend.json"][0]
    if damage == "id":
        cases["../ui"] = cases.pop(next(iter(cases)))
    elif damage == "oversize":
        history["history.json"]["oversized"] = "x" * 10000
    elif damage == "order":
        trend["buildOrder"] += 1
    elif damage == "extra":
        trend["reportUrl"] = "untrusted"
    elif damage == "count":
        trend["data"]["total"] = -1
    elif damage == "detail":
        case["items"][0]["statusDetails"] = "untrusted"
    elif damage == "file":
        (report / ".extra").write_text("bad")
    elif damage == "items":
        case["items"] *= 21
    elif damage == "ledger":
        data["points"][0]["content_sha256"] = "a" * 64
    elif damage == "version":
        data["allure_version"] = "other"
    else:
        (workspace.parent / "before.json").write_text('{"extra":1}')
    # Even a recomputed checksum cannot authorize unsafe history fields.
    for name, value in history.items():
        builder._write(report / name, value)
    data["history_sha256"] = policy.digest(history)
    builder._write(receipt, data)
    if damage == "oversize":
        monkeypatch.setattr(builder, "MAX_BYTES", 9000)
    before = snapshot(workspace.parent)
    monkeypatch.setattr(
        builder.publisher, "run_allure", lambda *_: pytest.fail("rendered")
    )
    with pytest.raises(
        policy.HistoryError, match="oversized" if damage == "oversize" else None
    ):
        simulated(12)
    assert snapshot(workspace.parent) == before


@pytest.mark.parametrize(
    "failure", ["cli", "interrupted", "locked", "case", "summary", "link", "lock"]
)
def test_failed_build_preserves_previous(workspace, simulated, failure, monkeypatch):
    simulated(11)
    before = snapshot(workspace.parent)
    rename = Path.rename

    def move(self, destination):
        if destination == workspace.parent and self.name == "staging":
            if failure == "locked":
                raise PermissionError("locked")
            if failure == "interrupted":
                raise KeyboardInterrupt
        return rename(self, destination)

    monkeypatch.setattr(Path, "rename", move)

    def generate(inputs, out):
        if failure == "cli":
            raise subprocess.CalledProcessError(1, "allure")
        simulate(inputs, out)
        if failure == "case":
            next((out / "data/test-cases").glob("*")).unlink()
        if failure == "summary":
            (out / "widgets/summary.json").unlink()

    monkeypatch.setattr(builder.publisher, "run_allure", generate)
    if failure == "link":
        monkeypatch.setattr(Path, "is_junction", lambda p: p == workspace / "history")
    if failure == "lock":
        (workspace.parents[1] / ".staging-lock").mkdir()
    with pytest.raises(
        (OSError, ValueError, subprocess.CalledProcessError, KeyboardInterrupt)
    ):
        simulated(12)
    assert snapshot(workspace.parent) == before


def test_chart_window_does_not_truncate_ledger(workspace, simulated):
    for number in range(1, 22):
        simulated(number)
    assert orders(workspace) == list(range(21, 1, -1))
    receipt = read(workspace / "publication.json")
    assert len(receipt["points"]) == 21
    assert receipt["allure_version"] == "2.29.0"
    assert all(
        len(case["items"]) == 20
        for case in read(workspace / "history/history.json").values()
    )


def test_wrong_cli_rejected(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _: "allure")
    monkeypatch.setattr(
        subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, "2.20.1")
    )
    with pytest.raises(policy.HistoryError, match="2.29.0"):
        builder._check_cli()


def test_pinned_cli_retains_cases_and_caps_native_history(
    workspace, submit, monkeypatch
):
    """Check the real 21st append against twenty deterministic prior points."""
    try:
        builder._check_cli()
    except (policy.HistoryError, OSError):
        pytest.skip("Optional rehearsal needs Java and Allure 2.29.0")
    with monkeypatch.context() as override:
        override.setattr(builder.publisher, "run_allure", simulate)
        override.setattr(builder, "_check_cli", lambda: None)
        for number in range(1, 21):
            submit(number)
    submit(21, problem="UI")
    assert orders(workspace) == list(range(21, 1, -1))
    cases = read(workspace / "history/history.json")
    assert Counter(c["items"][0]["status"] for c in cases.values()) == {
        "passed": 3,
        "failed": 1,
        "skipped": 2,
    }
    assert all(len(c["items"]) == 20 for c in cases.values())
