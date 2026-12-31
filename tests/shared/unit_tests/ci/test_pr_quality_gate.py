"""Check the PR gate against Actions job, matrix and individual leg results."""

import json
import os
import subprocess
import sys
from importlib import import_module

import pytest
import yaml

from EcommerceAPI.plugins.entities import build_entity_matrix
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ENTRIES = build_entity_matrix()["include"]
REGISTERED = {row["entity"] for row in ENTRIES}


@pytest.fixture
def gate(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts/ci"))
    return import_module("pr_quality_gate")


def run_results(mode="affected", entities=("orders",)):
    rows = [entry for entry in ENTRIES if entry["entity"] in entities]
    needs = {
        "discover-entities": {
            "result": "success",
            "outputs": {
                "mode": mode,
                "matrix": json.dumps({"include": rows}),
                "application": "true" if mode == "full" else "false",
            },
        },
        "application": {"result": "success" if mode == "full" else "skipped"},
        "static": {"result": "success"},
        "shared-contract": {"result": "success"},
        "unit": {"result": "success"},
        "preflight": {"result": "success"},
        "shared-smoke": {"result": "success"},
    }
    names = [
        "Shared Contract / Shared • contract",
        "Unit tests / Shared • unit",
        "Preflight checks / Shared • preflight",
        "Shared Smoke / Shared • smoke",
    ]
    for lane in ("Smoke", "Integration"):
        needs[lane.lower()] = {"result": "success" if entities else "skipped"}
        names.extend(f"{lane} • {entity} / Test • {entity}" for entity in entities)
    jobs = {
        name: {
            "conclusion": "success",
            "steps": [{"name": "Run pytest", "conclusion": "success"}],
        }
        for name in names
    }
    jobs["Static checks"] = {
        "conclusion": "success",
        "steps": [{"name": "Run pre-commit", "conclusion": "success"}],
    }
    if mode == "full":
        jobs["Application image"] = {
            "conclusion": "success",
            "steps": [
                {"name": step, "conclusion": "success"}
                for step in ("Build application image", "Verify application readiness")
            ],
        }
    return needs, jobs


@pytest.mark.parametrize(
    ("mode", "entities"), [("full", REGISTERED), ("affected", ["orders"]), ("docs", [])]
)
def test_only_planned_checks_required(gate, mode, entities):
    needs, jobs = run_results(mode, entities)
    passed, report = gate.evaluate(needs, REGISTERED, jobs)
    assert passed
    assert "PR Quality Gate — PASS" in report
    for entity in REGISTERED - set(entities):
        assert entity in report.split("Intentionally unselected entities: ")[1]


@pytest.mark.parametrize(
    "job",
    list(run_results()[0]),
)
@pytest.mark.parametrize("status", ["failure", "skipped", "cancelled", "missing"])
def test_any_unsuccessful_required_job_blocks(gate, job, status):
    needs, jobs = run_results("full", REGISTERED)
    if status == "missing":
        del needs[job]
    else:
        needs[job]["result"] = status
    passed, report = gate.evaluate(needs, REGISTERED, jobs)
    assert not passed
    assert status in report


@pytest.mark.parametrize("decision", [None, "", "maybe", "true"])
def test_invalid_application_selection_blocks_merge(gate, decision):
    """Reject missing, malformed or contradictory docs-only decisions."""
    needs, jobs = run_results("docs", [])
    needs["discover-entities"]["outputs"]["application"] = decision
    assert not gate.evaluate(needs, REGISTERED, jobs)[0]


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("status", ["missing", "skipped", "failure", "cancelled"])
def test_application_requires_both_successful_steps(gate, index, status):
    """Neither a green job nor a successful build proves readiness by itself."""
    needs, jobs = run_results("full", REGISTERED)
    steps = jobs["Application image"]["steps"]
    if status == "missing":
        steps.pop(index)
    else:
        steps[index]["conclusion"] = status
    assert not gate.evaluate(needs, REGISTERED, jobs)[0]


@pytest.mark.parametrize(
    "job", ["static", "unit", "shared-smoke", "preflight", "shared-contract"]
)
def test_documentation_still_requires_all_shared_jobs(gate, job):
    needs, jobs = run_results("docs", [])
    needs[job]["result"] = "skipped"
    assert not gate.evaluate(needs, REGISTERED, jobs)[0]


@pytest.mark.parametrize("status", ["success", "failure", "cancelled", "missing"])
def test_docs_requires_an_intentional_matrix_skip(gate, status):
    needs, jobs = run_results("docs", [])
    needs["smoke"]["result"] = status
    assert not gate.evaluate(needs, REGISTERED, jobs)[0]


@pytest.mark.parametrize(
    "outputs",
    [
        {},
        {"mode": "", "matrix": "{}"},
        {"mode": "docs", "matrix": "["},
        {"mode": "docs", "matrix": '{"include":[],"entity":["orders"]}'},
        {"mode": "affected", "matrix": '{"include":[]}'},
        {"mode": "full", "matrix": json.dumps({"include": ENTRIES[:1]})},
        {"mode": "docs", "matrix": json.dumps({"include": ENTRIES})},
        {
            "mode": "affected",
            "matrix": json.dumps({"include": [ENTRIES[0], ENTRIES[0]]}),
        },
        {
            "mode": "affected",
            "matrix": json.dumps({"include": [{**ENTRIES[0], "entity": "unknown"}]}),
        },
    ],
)
def test_invalid_analysis_cannot_authorize_skips(gate, outputs):
    needs, jobs = run_results("docs", [])
    needs["discover-entities"]["outputs"] = outputs
    passed, report = gate.evaluate(needs, REGISTERED, jobs)
    assert not passed
    assert "invalid" in report


@pytest.mark.parametrize(
    "status", ["failure", "cancelled", "skipped", "missing", "skipped step"]
)
def test_successful_aggregate_cannot_hide_an_unexecuted_leg(gate, status):
    needs, jobs = run_results("affected", ["customers", "orders"])
    name = "Integration • orders / Test • orders"
    if status == "missing":
        del jobs[name]
    elif status == "skipped step":
        jobs[name]["steps"][0]["conclusion"] = "skipped"
    else:
        jobs[name]["conclusion"] = status
    passed, report = gate.evaluate(needs, REGISTERED, jobs)
    assert not passed
    assert "Integration • orders | success |" in report


def test_partial_rerun_uses_latest_execution_of_each_job(gate):
    needs, jobs = run_results()
    previous = [dict(record, name=name, run_attempt=1) for name, record in jobs.items()]
    retry = dict(previous[-1], run_attempt=2, conclusion="cancelled")
    assert not gate.evaluate(
        needs, REGISTERED, gate.latest_executions([retry, *previous])
    )[0]
    retry["conclusion"] = "success"
    assert gate.evaluate(needs, REGISTERED, gate.latest_executions([*previous, retry]))[
        0
    ]


def test_workflow_requires_shared_jobs_and_guards_empty_matrices():
    path = ROOT / ".github/workflows/pr-validation.yml"
    workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
    jobs = workflow["jobs"]
    required = jobs["pr-quality-gate"]
    assert required["name"] == "PR Quality Gate" and required["if"] == "always()"
    assert set(required["needs"]) == set(run_results()[0])
    early = {"static", "unit", "preflight"}
    image = jobs["application"]
    assert set(image["needs"]) == early | {"discover-entities"}
    assert image["if"] == "needs.discover-entities.outputs.application == 'true'"
    assert image["permissions"] == {"contents": "read"}
    assert image["name"] == "Application image"
    assert [s["name"] for s in image["steps"] if "name" in s] == [
        "Build application image",
        "Verify application readiness",
    ]
    assert set(jobs["shared-smoke"]["needs"]) == early
    assert set(jobs["smoke"]["needs"]) == early | {"discover-entities"}
    assert jobs["shared-contract"]["needs"] == "shared-smoke"
    assert jobs["shared-contract"]["with"]["pytest_markers"] == "contract and pr"
    assert set(jobs["integration"]["needs"]) == {
        "discover-entities",
        "smoke",
        "shared-smoke",
    }
    for name in ("unit", "preflight"):
        assert jobs[name]["with"]["setup_woocommerce"] == "false"
    for name in early:
        assert "if" not in jobs[name] and "needs" not in jobs[name]
    for name in ("smoke", "integration", "smoke-report", "integration-report"):
        assert "outputs.mode == 'affected'" in jobs[name]["if"]
        assert "outputs.mode == 'full'" in jobs[name]["if"]
        assert "outputs.matrix" in jobs[name]["strategy"]["matrix"]
        assert jobs[name]["strategy"]["fail-fast"] == "false"
    for name in (
        "unit",
        "preflight",
        "shared-smoke",
        "shared-contract",
        "smoke",
        "integration",
    ):
        assert jobs[name]["with"]["fail_on_empty"] == "true"


@pytest.mark.parametrize(
    "name", ["Static checks", "Shared Contract / Shared • contract"]
)
def test_required_step_cannot_be_skipped(gate, name):
    """A successful wrapper job alone does not prove that the check ran."""
    needs, jobs = run_results("docs", [])
    jobs[name]["steps"][0]["conclusion"] = "skipped"
    assert not gate.evaluate(needs, REGISTERED, jobs)[0]


def test_gate_imports_in_bare_checkout_and_fails_closed(tmp_path):
    """The final gate has no project install. Missing job evidence must fail it."""
    summary = tmp_path / "gate.md"
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(("GH_", "GITHUB_"))
    }
    # Missing run metadata exercises the offline error path before any gh command.
    env.update(PR_NEEDS=json.dumps(run_results()[0]), GITHUB_STEP_SUMMARY=str(summary))
    result = subprocess.run(
        [
            sys.executable,
            "-E",
            "-S",
            str(ROOT / ".github/scripts/ci/pr_quality_gate.py"),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == 1, result.stderr
    report = summary.read_text(encoding="utf-8")
    assert "PR Quality Gate" in report and "FAIL" in report
    assert "Could not verify" in report
