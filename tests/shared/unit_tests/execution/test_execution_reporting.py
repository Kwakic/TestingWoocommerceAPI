"""Verify generated Allure metadata and the GitHub Actions execution summary."""

import json
import os
import subprocess
import sys
from importlib import util

import pytest
import yaml

from EcommerceAPI.plugins.reporting import reporting_labels
from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA, PLATFORM_TEAM
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
SUMMARY_SCRIPT = ROOT / ".github/scripts/ci/summarize_execution.py"


@pytest.mark.parametrize("workers", [0, 2])
def test_generated_allure_metadata(tmp_path, workers):
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (tmp_path / "conftest.py").write_text(
        'pytest_plugins = ["EcommerceAPI.plugins.reporting", "EcommerceAPI.plugins.allure_autogen"]\n',
        encoding="utf-8",
    )
    examples = {
        "orders": "def test_order():\n    assert True\n",
        "shared": "import pytest\n@pytest.fixture\ndef unavailable():\n    pytest.skip('offline')\ndef test_shared(unavailable): pass\n",
        "ui": "import pytest\n@pytest.fixture\ndef broken():\n    yield\n    raise RuntimeError('teardown error')\ndef test_ui(broken): pass\n",
        "unregistered": "def test_unknown(): pass\n",
    }
    for scope, source in examples.items():
        path = tmp_path / "tests" / scope / f"test_{scope}.py"
        path.parent.mkdir(parents=True)
        path.write_text(source, encoding="utf-8")

    args = [
        sys.executable,
        "-m",
        "pytest",
        "--confcutdir=.",
        "-p",
        "allure_pytest.plugin",
        "-q",
        "--alluredir",
        "allure-results",
        "--clean-alluredir",
        "--junitxml",
        "junit.xml",
    ]
    if workers:
        args.extend(["-p", "xdist.plugin", "-n", str(workers)])
    result = subprocess.run(
        args,
        cwd=tmp_path,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT),
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTEST_ADDOPTS": "",
            # Reproduce the environment inherited from the CI Unit worker
            # even when this test runs under a serial parent pytest.
            "PYTEST_XDIST_WORKER": "outer-worker",
            "GITHUB_EVENT_NAME": "pull_request",
            "TEST_SUITE": "smoke",
            "API_ENV": "test",
            "AUTO_ALLURE_REPORT": "false",
            "PYTHONIOENCODING": "utf-8",
        },
        capture_output=True,
        encoding="utf-8",
        timeout=45,
    )
    assert result.returncode == 1, result.stdout + result.stderr
    results_dir = tmp_path / "allure-results"
    records = {}
    for path in results_dir.glob("*-result.json"):
        record = json.loads(path.read_text(encoding="utf-8"))
        records[record["name"]] = record

    for scope, name in (
        ("orders", "test_order"),
        ("shared", "test_shared"),
        ("ui", "test_ui"),
        ("unregistered", "test_unknown"),
    ):
        labels = records[name]["labels"]
        keys = {"service", "team", "tier", "env"}
        expected = reporting_labels(scope) | {"env": "test"}
        assert sorted(
            (label["name"], label["value"]) for label in labels if label["name"] in keys
        ) == sorted(expected.items())
        assert any(label["name"] == "suite" for label in labels)
    assert records["test_shared"]["status"] == "skipped"
    assert records["test_ui"]["status"] == "broken"
    properties = dict(
        line.split("=", 1)
        for line in (results_dir / "environment.properties")
        .read_text(encoding="utf-8")
        .splitlines()
    )
    assert properties["scopes"] == "orders,shared,ui"
    assert properties["teams"] == ",".join(
        sorted([PLATFORM_TEAM, ENTITY_METADATA["orders"]["team"]])
    )
    assert properties["requested_suite"] == "smoke"
    assert properties["execution_type"] == "Pull request"
    assert [
        properties[f"tests_{status}"] for status in ("passed", "failed", "skipped")
    ] == ["2", "1", "1"]
    assert summary_module().junit_counts(tmp_path / "junit.xml") == {
        "passed": 2,
        "failed": 1,
        "skipped": 1,
    }


def summary_module():
    spec = util.spec_from_file_location("summarize_execution", SUMMARY_SCRIPT)
    module = util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ownership_uses_registry_and_platform_fallback():
    for entity, metadata in ENTITY_METADATA.items():
        assert reporting_labels(entity) == {
            "service": entity,
            "team": metadata["team"],
            "tier": metadata["tier"],
        }
    assert reporting_labels("shared") == {"service": "shared", "team": PLATFORM_TEAM}
    assert reporting_labels("ui") == {"service": "ui", "team": PLATFORM_TEAM}
    assert reporting_labels("other") == {}


@pytest.mark.parametrize(
    "step,code,required,expected",
    [
        ("success", "0", True, "Passed (JUnit results unavailable)"),
        ("failure", "1", True, "Failed (pytest reported failures)"),
        ("failure", "5", True, "Failed (no eligible tests)"),
        ("success", "5", False, "No eligible tests (allowed)"),
        ("failure", "2", True, "Incomplete (pytest did not finish normally)"),
        ("cancelled", "", True, "Cancelled"),
        ("skipped", "", True, "Not started"),
    ],
)
def test_execution_states(step, code, required, expected):
    assert summary_module().pytest_status(step, code, required, None) == expected


@pytest.mark.parametrize("with_test_outcomes", [True, False])
def test_execution_summary_links_available_artifacts_and_lists_outcomes(
    tmp_path, monkeypatch, with_test_outcomes
):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "reports/junit/results.xml"
    path.parent.mkdir(parents=True)
    test_cases = (
        '<testcase name="a"/><testcase name="b"><skipped/></testcase>'
        '<testcase name="c"><failure/></testcase><testcase name="c"><error/></testcase>'
        if with_test_outcomes
        else ""
    )
    path.write_text(
        f"<testsuites><testsuite>{test_cases}"
        '<testcase name="broken_module"><error message="collection failure"/></testcase>'
        '<testcase name="skipped_module"><skipped message="collection skipped"/></testcase>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    target = tmp_path / "summary.md"
    for key, value in {
        "TEST_SCOPE": "entity",
        "TEST_ENTITY": "orders",
        "TEST_SUITE": "integration",
        "API_ENV": "ci",
        "GITHUB_EVENT_NAME": "workflow_dispatch",
        "PYTEST_MARKERS": "integration and pr",
        "FAIL_ON_EMPTY": "true",
        "PYTEST_EXIT_CODE": "1" if with_test_outcomes else "2",
        "PYTEST_OUTCOME": "failure",
        "JOB_STATUS": "failure",
        "JUNIT_URL": "https://example.test/artifact/1",
        "JUNIT_UPLOAD": "success",
        "ALLURE_URL": "https://example.test/artifact/unconfirmed",
        "ALLURE_UPLOAD": "failure",
        "GITHUB_STEP_SUMMARY": str(target),
    }.items():
        monkeypatch.setenv(key, value)
    summary_module().main()
    summary = target.read_text(encoding="utf-8")
    assert "Manual dispatch" in summary
    assert f"Owning team: {ENTITY_METADATA['orders']['team']}" in summary
    assert "Collection errors: 1. Collection skips: 1." in summary
    if with_test_outcomes:
        assert "1 passed, 1 failed, 1 skipped" in summary
    else:
        assert "Incomplete" in summary
        assert "No test outcomes were recorded" in summary
        assert "0 passed" not in summary
    assert "[JUnit results](https://example.test/artifact/1)" in summary
    assert "At least one artifact upload failed" in summary
    assert "Raw Allure results" not in summary


def test_runner_uses_detailed_execution_summary(tmp_path):
    """The fallback also exits zero, so verify the guard, command and rendered counts."""
    workflow = ROOT / ".github/workflows/reusable-test-runner.yml"
    steps = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]["test"][
        "steps"
    ]
    step = next(s for s in steps if s.get("name") == "Summarize test execution")
    script = SUMMARY_SCRIPT.relative_to(ROOT).as_posix()
    assert f"[[ -f {script} ]]" in step["run"]
    assert f"python3 {script}; then" in step["run"]

    junit = tmp_path / "reports/junit/results.xml"
    junit.parent.mkdir(parents=True)
    junit.write_text(
        '<testsuite><testcase name="example"/></testsuite>', encoding="utf-8"
    )
    target = tmp_path / "summary.md"
    env = {key: "" for key in step["env"]}
    env.update(
        GITHUB_STEP_SUMMARY=str(target),
        TEST_SCOPE="shared",
        TEST_SUITE="smoke",
        JOB_STATUS="success",
        PYTEST_EXIT_CODE="0",
        PYTEST_OUTCOME="success",
    )
    subprocess.run(
        [sys.executable, "-I", str(SUMMARY_SCRIPT)],
        cwd=tmp_path,
        env={**os.environ, **env},
        capture_output=True,
        timeout=30,
        check=True,
    )
    summary = target.read_text(encoding="utf-8")
    assert "Detailed reporting unavailable" not in summary
    assert "Reported tests: 1 passed, 0 failed, 0 skipped" in summary
    assert f"Owning team: {PLATFORM_TEAM}" in summary
