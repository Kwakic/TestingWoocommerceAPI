"""Staging-only pytest selection and completion checks for one release suite.

Invoked in a separate process by the Staging validation module after the runtime probe.
Ordinary pytest sessions never register this plugin. Optional private case
observations share the mandatory status decision. Never emit raw parameters.
"""

import os
from pathlib import Path
import sys

import pytest

from EcommerceAPI.plugins.cleanup_reporting import cleanup_failure_count
from EcommerceAPI.src.metadata.entity_metadata import discover_framework_entities
from scripts.staging.validation import validation_environment


def suite_for(scope: str, markers: set[str]) -> str | None:
    """Assign each eligible case once, keeping the existing CI suite boundaries."""
    if markers & {"ui", "unit", "preflight", "performance"}:
        return None
    if "smoke" in markers:
        return "Smoke"
    # Shared contract tests can also carry integration. Conversely, entity
    # lifecycle tests often validate a schema as part of the same operation.
    if "contract" in markers and (scope == "shared" or "integration" not in markers):
        return "Contract"
    if "integration" in markers:
        return "Integration"
    return None


class SuiteEvidence:
    """Track coverage and distinguish assertion failures from unsafe execution."""

    def __init__(self, suite, entities):
        self.suite = suite
        self.required = set(entities) if suite != "Contract" else set()
        if suite != "Integration":
            self.required.add("shared")
        self.selected = set()
        self.executed = set()
        self.skipped = set()
        self.failed = set()
        self.cleanup_failures = 0
        self.errors = set()
        self.unsafe = False
        self.observe = os.getenv("STAGING_OBSERVE") == "1"
        self.phases = {}

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        """Use markers after tests/conftest.py has assigned directory markers."""
        selected, excluded = [], []
        for item in items:
            scope = item.nodeid.split("/")[1]
            markers = {mark.name for mark in item.iter_markers()}
            if suite_for(scope, markers) == self.suite:
                selected.append(item)
                self.selected.add(item.nodeid)
            else:
                excluded.append(item)
        if len(selected) != len(self.selected):
            raise pytest.UsageError("Duplicate Staging node IDs")
        config.hook.pytest_deselected(items=excluded)
        items[:] = selected

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(self, item, call):
        """Account for setup skips and stop on infrastructure or fixture errors."""
        report = yield
        if self.observe:
            try:
                self._record_phase(item.nodeid, report, call)
            except Exception:
                # Ambiguous timing or reruns invalidate only optional reporting.
                self.observe = False
        if report.skipped:
            self.skipped.add(item.nodeid)
            print(f"\nSTAGING_SKIPPED {item.path.stem} {item.originalname}")
        elif report.when == "call":
            self.executed.add(item.nodeid)
            self.required.discard(self.coverage_key(item))
        if report.failed:
            self.failed.add(item.nodeid)
            print(f"\nSTAGING_FAILED {item.path.stem} {item.originalname}")
            if (
                report.when != "call"
                or not call.excinfo
                or not call.excinfo.errisinstance(AssertionError)
            ):
                self.errors.add(item.nodeid)
                self.unsafe = True
                item.session.shouldstop = "Staging execution error"
        return report

    def _record_phase(self, node, report, call):
        """Retain wall times and a closed category, never pytest report objects."""
        phases = self.phases.setdefault(node, {})
        phase = report.when
        if phase in phases or report.outcome not in {"passed", "failed", "skipped"}:
            raise ValueError("Ambiguous test phases")
        category = None
        if report.failed:
            if phase != "call":
                category = f"{phase}_error"
            elif call.excinfo and call.excinfo.errisinstance(AssertionError):
                category = "assertion"
            elif call.excinfo and call.excinfo.errisinstance(TimeoutError):
                category = "timeout"
            else:
                category = "runtime_error"
        phases[phase] = (report.start, report.stop, category)

    def _save_observations(self, outcomes):
        """Write once after mandatory output, with a separate digest on captured stdout."""
        from scripts.staging.allure_export import Case, encode_suite

        cases = []
        for node, status in outcomes:
            phases = self.phases[node]
            if tuple(phases) not in (
                ("setup", "call", "teardown"),
                ("setup", "teardown"),
            ):
                raise ValueError("Incomplete observation")
            category = next((p[2] for p in reversed(phases.values()) if p[2]), None)
            cases.append(
                Case(
                    node,
                    self.suite,
                    status,
                    round(phases["setup"][0] * 1000),
                    round(phases["teardown"][1] * 1000),
                    category,
                    "chromium" if self.suite == "UI" else None,
                )
            )
        payload, digest = encode_suite(cases)
        path = Path(os.environ["LOG_DIR"]).parent / "observations.json"
        with path.open("xb") as stream:
            stream.write(payload)
        print(f"\nSTAGING_CHECKSUM {digest}")

    def coverage_key(self, item):
        """Require API execution per scope. Browser coverage is per journey."""
        return item.nodeid.split("/")[1]

    def pytest_sessionfinish(self, session):
        """Read the same teardown counters as the existing cleanup summary."""
        self.cleanup_failures = cleanup_failure_count(session.config)
        outcomes = []
        # Emit static source names only. Parameter IDs may contain synthetic
        # account details or tokens, even when pytest output is captured.
        for item in session.items:
            node = item.nodeid
            if node not in self.selected:
                continue
            if node in self.failed:
                status = "ERROR" if node in self.errors else "FAIL"
            elif node in self.skipped:
                status = "SKIP"
            elif node in self.executed:
                status = "PASS"
            else:
                status = "NOT_RUN"
            print(f"\nSTAGING_CASE {status} {item.path.stem} {item.originalname}")
            if self.observe and status != "NOT_RUN":
                outcomes.append((node, status))
        if self.observe:
            try:
                self._save_observations(outcomes)
            except Exception:
                # Missing checksum denies export without changing pytest's exit.
                print("\nSTAGING_OBSERVATIONS_REJECTED")

    def outcome(self, code: int) -> int:
        """Return 0 for pass, 1 for completed assertions failing, 2 for incomplete."""
        if (
            self.unsafe
            or self.cleanup_failures
            or self.required
            or not self.executed
            or self.executed | self.skipped != self.selected
            or code not in (0, 1)
            or bool(self.failed) != bool(code)
        ):
            return 2
        return code


def main(suite: str) -> int:
    """Run one serial suite against the deployment supplied by the parent."""
    validation_environment(os.environ)
    entities = discover_framework_entities()
    if not entities or suite not in {"Smoke", "Contract", "Integration", "UI"}:
        return 2
    if suite == "UI":
        from scripts.staging.ui import BrowserEvidence, browser_args

        evidence = BrowserEvidence()
        targets = browser_args()
    else:
        evidence = SuiteEvidence(suite, entities)
        targets = [
            "--ignore=tests/shared/unit_tests",
            "tests/shared",
            *(str(Path("tests") / entity) for entity in entities),
        ]
    # No normal Allure session startup here. It would clear the developer's
    # results. Enable asyncio explicitly because plugin autoload is disabled.
    code = pytest.main(
        [
            "-p",
            "pytest_asyncio.plugin",
            "-p",
            "no:allure_pytest",
            "-p",
            "no:EcommerceAPI.plugins.allure_autogen",
            "-p",
            "no:cacheprovider",
            "-o",
            "addopts=",
            "-o",
            "log_cli=false",
            "--strict-markers",
            "--tb=no",
            "-q",
            *targets,
        ],
        plugins=[evidence],
    )
    print(
        f"\nSTAGING_COUNTS {len(evidence.selected)} {len(evidence.executed)} "
        f"{len(evidence.skipped)} {len(evidence.failed)} {evidence.cleanup_failures} "
        f"{len(evidence.required)} {int(code)}"
    )
    return evidence.outcome(code)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
