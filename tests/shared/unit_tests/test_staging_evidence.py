"""Exercise the real Staging parent and evidence writers without Docker or HTTP."""

from contextlib import contextmanager
from importlib import import_module
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree as ET

import pytest

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
IMAGE = "ghcr.io/example/candidate@sha256:" + "d" * 64
ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    """Provide deterministic child output and record what the parent would publish."""
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts"))
    staging = import_module("staging")
    runner = import_module("staging_validation")
    monkeypatch.setattr(runner, "validation_environment", lambda settings: {})
    summary = tmp_path / "github.md"
    destination = tmp_path / "evidence"
    for name, value in {
        "GITHUB_SHA": "a" * 40,
        "GITHUB_RUN_ID": "789",
        "GITHUB_RUN_ATTEMPT": "2",
        "CANDIDATE_ATTEMPT": "1",
        "GITHUB_STEP_SUMMARY": str(summary),
    }.items():
        monkeypatch.setenv(name, value)

    def simulate(problem=None):
        @contextmanager
        def deploy(image, evidence):
            assert image == IMAGE
            try:
                if problem == "deployment":
                    raise subprocess.CalledProcessError(1, ["private-value"])
                yield {}
            finally:
                if problem == "teardown":
                    raise subprocess.CalledProcessError(1, ["private-value"])
                evidence.removed()

        def run(command, **kwargs):
            suite = command[-1]
            if suite == "scripts/staging_probe.py":
                data = "\n".join(f"verified:{check}" for check in runner.CHECKS)
                return subprocess.CompletedProcess(
                    command, int(problem == "runtime"), data.encode()
                )
            if problem == "timeout":
                raise subprocess.TimeoutExpired(command, 1, output=b"private-value")
            code = int(problem == suite)
            outcome = "FAIL" if code else "PASS"
            output = f"private-value\nSTAGING_CASE {outcome} test_shop test_buy\n"
            if problem == "missing":
                output = ""
            if problem == "invalid":
                output = "STAGING_CASE PASS test_shop test_buy[private-value]\n"
            skipped = int(suite == "Integration")
            if skipped:
                output += "STAGING_CASE SKIP test_shop test_manual\n"
            if problem != "no_summary":
                output += f"STAGING_COUNTS {1+skipped} 1 {skipped} {code} 0 0 {code}\n"
            return subprocess.CompletedProcess(command, code, output.encode())

        monkeypatch.setattr(staging, "deploy", deploy)
        monkeypatch.setattr(runner.subprocess, "run", run)
        args = [IMAGE, "--release", "--evidence-dir", str(destination)]
        if problem:
            with pytest.raises(SystemExit) as exc:
                staging.main(args)
            assert exc.value.code
        else:
            staging.main(args)
        assert sorted(p.name for p in destination.iterdir()) == [
            "junit.xml",
            "staging.json",
            "summary.md",
        ]
        assert summary.read_bytes() == (destination / "summary.md").read_bytes()
        for path in destination.iterdir():
            assert b"private-value" not in path.read_bytes()
        return (
            json.loads((destination / "staging.json").read_text(encoding="utf-8")),
            destination,
        )

    return simulate


def test_success_reconciles_with_existing_junit_reader(rehearsal):
    data, directory = rehearsal()
    assert data["image"] == IMAGE and data["commit"] == "a" * 40
    assert data["attempt"] == "2" and data["candidate_attempt"] == "1"
    assert data["run_id"] == "789" and data["status"] == "PASS"
    assert data["totals"] == dict(
        selected=5, executed=4, skipped=1, failed=0, cleanup_failures=0
    )
    counts = import_module("summarize_execution").junit_counts(directory / "junit.xml")
    assert counts["passed"] == 4 and counts["skipped"] == 1
    with pytest.raises(FileExistsError):
        rehearsal()


@pytest.mark.parametrize(
    "problem,states",
    [
        ("deployment", ["NOT_RUN"] * 4),
        ("runtime", ["NOT_RUN"] * 4),
        ("Smoke", ["FAIL", "NOT_RUN", "NOT_RUN", "NOT_RUN"]),
        ("Contract", ["PASS", "FAIL", "PASS", "NOT_RUN"]),
        ("Integration", ["PASS", "PASS", "FAIL", "NOT_RUN"]),
        ("UI", ["PASS", "PASS", "PASS", "FAIL"]),
        ("timeout", ["TIMEOUT", "NOT_RUN", "NOT_RUN", "NOT_RUN"]),
        ("missing", ["INCOMPLETE", "NOT_RUN", "NOT_RUN", "NOT_RUN"]),
        ("invalid", ["INCOMPLETE", "NOT_RUN", "NOT_RUN", "NOT_RUN"]),
        ("no_summary", ["INCOMPLETE", "NOT_RUN", "NOT_RUN", "NOT_RUN"]),
        ("teardown", ["PASS"] * 4),
    ],
)
def test_failure_retains_partial_evidence(rehearsal, problem, states):
    data, directory = rehearsal(problem)
    assert data["status"] == "FAIL"
    assert data["teardown"] == ("UNCONFIRMED" if problem == "teardown" else "PASS")
    assert [row["status"] for row in data["suites"].values()] == states
    xml = ET.parse(directory / "junit.xml")
    assert len(xml.findall(".//failure")) == states.count("FAIL")
