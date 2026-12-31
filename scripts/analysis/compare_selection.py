"""Compare post-merge and Staging selection offline from the repository root.

Collect and compare standalone and Staging test selections.

Run with python -m scripts.analysis.compare_selection in a fresh process. This measures
collection only. Runtime skips, server state and the image under test can differ.
"""

import argparse
from contextlib import redirect_stderr, redirect_stdout
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

import pytest
import yaml

from EcommerceAPI.src.metadata.entity_metadata import discover_framework_entities
from scripts.staging import suites as staging_api, ui as staging_ui

API = ("Smoke", "Contract", "Integration")
BROWSERS = ("chromium", "firefox", "webkit")
Case = tuple[str, str | None]

# Check only the pytest parameter suffix. File names and scenario names may
# legitimately contain version numbers. Never echo suspicious IDs in CI.
_UNSTABLE_ID = re.compile(
    r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}|\d{10,}|"
    r"\d{4}-\d\d-\d\d[T _]\d\d[:_-]?\d\d|[\w.+-]+@[\w.-]+",
    re.IGNORECASE,
)


def unstable_id(nodeid: str) -> bool:
    """Flag likely generated IDs so test authors can give cases stable ids=."""
    return bool(_UNSTABLE_ID.search(nodeid.partition("[")[2]))


def verify_workflows(directory: Path) -> None:
    """Stop if the modeled push selectors drift. Never evaluate Actions expressions."""
    runner = directory / "reusable-test-runner.yml"
    defaults = yaml.load(runner.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)[
        "on"
    ]["workflow_call"]["inputs"]
    browser_matrix = (
        """${{ github.event_name == 'pull_request' && fromJSON('["chromium"]') """
        f"|| fromJSON('{json.dumps(BROWSERS)}') }}}}"
    )
    for name in ("smoke", "contract", "integration", "ui"):
        path = directory / f"{name}.yml"
        jobs = yaml.safe_load(path.read_text(encoding="utf-8"))["jobs"]
        for job in ("test", "shared-smoke") if name == "smoke" else ("test",):
            definition = jobs[job]
            inputs = definition["with"]
            shared = name == "contract" or job == "shared-smoke"
            expected = {
                "scope": "shared" if shared else "entity",
                "entity": "" if shared or name == "ui" else "${{ matrix.entity }}",
                "pytest_markers": {
                    "smoke": "smoke and pr",
                    "contract": "contract",
                    "integration": "${{ github.event_name == 'pull_request' && 'integration and pr and not smoke' || 'integration' }}",
                    "ui": "${{ github.event_name == 'pull_request' && 'ui and pr' || 'ui' }}",
                }[name],
                "pytest_extra_args": "-v" if name == "integration" else "",
                "browser": "${{ matrix.browser }}" if name == "ui" else "chromium",
            }
            if definition["uses"] != "./.github/workflows/reusable-test-runner.yml":
                raise ValueError(f"Review {name} runner")
            for key, value in expected.items():
                if inputs.get(key, defaults[key].get("default")) != value:
                    raise ValueError(f"Review {name}/{job} {key}")
            if not shared:
                matrix = definition["strategy"]["matrix"]
                if name == "ui":
                    if matrix["browser"] != browser_matrix:
                        raise ValueError("Review UI browser matrix")
                elif (
                    matrix != "${{ fromJson(needs.discover-entities.outputs.matrix) }}"
                ):
                    raise ValueError(f"Review {name} entity matrix")


def standalone_suites(scope: str, markers: set[str], entities: set[str]) -> set[str]:
    """Mirror the standalone push selectors pinned by the workflow contract test."""
    suites = set()
    if scope in entities | {"shared"} and {"smoke", "pr"} <= markers:
        suites.add("Smoke")
    if scope == "shared" and "contract" in markers:
        suites.add("Contract")
    if scope in entities and "integration" in markers:
        suites.add("Integration")
    return suites


class Comparison:
    """Compare full parameterized identities while keeping execution targets separate."""

    def __init__(self, entities: set[str]):
        self.entities = entities
        self.standalone = {name: set() for name in (*API, *BROWSERS)}
        self.staging = {name: set() for name in (*API, *BROWSERS)}

    def add_api(self, nodeid: str, markers: set[str]) -> None:
        """A standalone case can belong to several jobs. Staging assigns it once."""
        scope = nodeid.split("/")[1]
        key = (nodeid, None)
        for suite in standalone_suites(scope, markers, self.entities):
            self.standalone[suite].add(key)
        if scope in self.entities | {"shared"} and not nodeid.startswith(
            "tests/shared/unit_tests/"
        ):
            suite = staging_api.suite_for(scope, markers)
            if suite:
                self.staging[suite].add(key)

    def errors(self) -> list[str]:
        """Require API coverage across suites and keep the wider UI gap visible."""
        errors = []
        if not self.entities:
            errors.append("No registered entities")
        release = set.union(*(self.staging[name] for name in API))
        for node, _ in sorted(release | self.staging["chromium"]):
            if unstable_id(node):
                errors.append(f"Use stable pytest ids= in {node.partition('[')[0]}")
        for suite in API:
            missing = self.standalone[suite] - release
            for node, _ in sorted(missing):
                # Parameter suffixes can contain account details. Compare in
                # full, but print only the static source for troubleshooting.
                errors.append(f"{suite} absent from release: {node.partition('[')[0]}")
            required = staging_api.SuiteEvidence(suite, self.entities).required
            for target, cases in (
                ("Standalone", self.standalone[suite]),
                ("Staging", self.staging[suite]),
            ):
                scopes = {node.split("/")[1] for node, _ in cases}
                for scope in sorted(required - scopes):
                    errors.append(f"{target} {suite} empty for {scope}")
        for browser in BROWSERS:
            if not self.standalone[browser]:
                errors.append(f"Empty standalone UI selection for {browser}")
        if not self.staging["chromium"] <= self.standalone["chromium"]:
            errors.append("Critical Chromium journey missing from standalone UI")
        return errors

    def display(self, details: bool = False) -> None:
        """Report intersections per suite and across the full API selection."""
        print("Standalone = fresh CI stack at commit | Staging = GHCR image by digest")
        print("Scope           Standalone  Staging  Common  Only CI  Only Staging")
        for name in (*API, "Unique API", *BROWSERS):
            left, right = (
                (
                    set.union(*(target[k] for k in API))
                    if name == "Unique API"
                    else target[name]
                )
                for target in (self.standalone, self.staging)
            )
            print(
                f"{name:15} {len(left):10} {len(right):8} {len(left & right):7}"
                f" {len(left - right):8} {len(right - left):13}"
            )
            if details:
                for label, cases in (
                    ("CI only", left - right),
                    ("Staging only", right - left),
                ):
                    for node, _ in sorted(cases):
                        print(f"  {name} {label}  {node.partition('[')[0]}")
        for source in API:
            for dest in API:
                moved = self.standalone[source] & self.staging[dest]
                if source != dest and moved:
                    print(
                        f"Standalone {source} covered by Staging {dest}: {len(moved)}"
                    )


class Inventory:
    """Read final pytest items after directory markers and browser parametrization."""

    def __init__(self):
        self.items = []
        self.incomplete = []

    def pytest_collectreport(self, report):
        """A skipped module could conceal an entire mandatory test set."""
        if not report.passed:
            self.incomplete.append(report.nodeid.partition("[")[0])

    def pytest_collection_finish(self, session):
        """Capture items directly so log formatting cannot affect the comparison."""
        self.items = session.items

    def compare(self, entities: set[str]) -> Comparison:
        """Validate the critical selection with the same checks as the live runner."""
        result = Comparison(entities)
        ui = staging_ui.BrowserEvidence()
        journeys = []
        seen: set[Case] = set()
        for item in self.items:
            markers = {mark.name for mark in item.iter_markers()}
            callspec = getattr(item, "callspec", None)
            browser = callspec.params.get("browser_name") if callspec else None
            key = (item.nodeid, browser)
            if key in seen or browser not in (*BROWSERS, None):
                raise pytest.UsageError("Duplicate case or unknown browser")
            seen.add(key)
            result.add_api(item.nodeid, markers)
            if "ui" in markers:
                # A UI case without a Playwright fixture still runs once per
                # CLI matrix job even when its node ID has no browser suffix.
                for name in (browser,) if browser else BROWSERS:
                    result.standalone[name].add((item.nodeid, name))
            if browser == "chromium" and ui.coverage_key(item) in ui.required:
                journeys.append(item)
        ui.pytest_collection_modifyitems(None, journeys)
        result.staging["chromium"] = {(node, "chromium") for node in ui.selected}
        return result


def main() -> int:
    """Exit 0 for mandatory selection, 1 for gaps and 2 for invalid collection."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--details", action="store_true", help="List static names for suite differences"
    )
    args = parser.parse_args()
    try:
        verify_workflows(Path(".github/workflows"))
    except ValueError as error:
        print(error)
        return 2
    except (KeyError, TypeError, OSError, yaml.YAMLError) as error:
        print(
            f"Unsupported workflow inputs ({type(error).__name__}). Review the comparison."
        )
        return 2
    inventory = Inventory()
    with TemporaryDirectory(prefix="wc-selection-") as directory:
        os.environ.update(
            PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
            PYTEST_ADDOPTS="",
            PYTEST_PLUGINS="",
            PYTHON_DOTENV_DISABLED="1",
            API_ENV="ci",
            ENABLE_STRUCTURED_LOGS="false",
            AUTO_ALLURE_REPORT="false",
            LOG_DIR=str(Path(directory) / "logs"),
            ALLURE_RESULTS_DIR=str(Path(directory) / "allure"),
        )
        # Never clear developer traces or print pytest's parameterized node IDs.
        with open(os.devnull, "w") as sink, redirect_stdout(sink), redirect_stderr(
            sink
        ):
            code = pytest.main(
                [
                    "--collect-only",
                    "--strict-markers",
                    "-o",
                    "addopts=",
                    "-o",
                    "log_cli=false",
                    "-p",
                    "no:cacheprovider",
                    # The parent CI pytest process owns the checkout lock.
                    # This child only collects items and uses private output
                    # directories. It never needs the mutable application stack.
                    "-p",
                    "no:EcommerceAPI.plugins.test_execution_lock",
                    "-p",
                    "no:EcommerceAPI.plugins.allure_autogen",
                    "-p",
                    "pytest_asyncio.plugin",
                    "-p",
                    "pytest_base_url.plugin",
                    "-p",
                    "pytest_playwright.pytest_playwright",
                    "--output",
                    str(Path(directory) / "browser"),
                    *(arg for name in BROWSERS for arg in ("--browser", name)),
                    "tests",
                ],
                plugins=[inventory],
            )
    if code or inventory.incomplete or not inventory.items:
        print(
            f"Incomplete pytest collection (exit {int(code)}). Check pytest startup, imports and module skips."
        )
        for node in inventory.incomplete:
            print(f"Check collection of {node}")
        return 2
    try:
        result = inventory.compare(set(discover_framework_entities()))
    except pytest.UsageError as error:
        print(error)
        return 2
    result.display(args.details)
    errors = result.errors()
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
