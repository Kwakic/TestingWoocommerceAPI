"""Protect post-merge API and critical UI selection without starting a shop."""

import subprocess
import sys
from types import SimpleNamespace

import pytest

from EcommerceAPI.plugins.entities import build_entity_matrix
from scripts.staging import ui as staging_ui
from scripts.analysis import compare_selection as selection
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def test_mandatory_post_merge_coverage():
    """Run real discovery in a child so parent pytest plugins and flags cannot leak."""
    result = subprocess.run(
        [sys.executable, "-m", "scripts.analysis.compare_selection"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout
    assert "Unique API" in result.stdout


def test_entity_matrix_matches_release_scopes():
    """Catch newly registered entities missing from either side of the comparison."""
    entities = selection.discover_framework_entities()
    entries = build_entity_matrix()["include"]
    assert sorted(row["entity"] for row in entries) == sorted(entities)


def test_required_journeys_and_browser(monkeypatch, tmp_path):
    """Changing the release policy must be deliberate, even if collection succeeds."""
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    args = staging_ui.browser_args()
    assert args[args.index("--browser") + 1] == "chromium"
    assert tuple(arg for arg in args if arg.startswith("tests/")) == staging_ui.JOURNEYS
    assert {node.split("::")[-1] for node in staging_ui.JOURNEYS} == {
        "test_home_page_loads",
        "test_guest_can_open_product",
        "test_add_product_to_cart",
        "test_customer_can_access_my_account",
        "test_customer_can_complete_checkout",
    }


@pytest.fixture
def comparison():
    """Model a new domain with an overlapping Smoke and Integration case."""
    result = selection.Comparison({"new"})
    result.add_api("tests/shared/test_api.py::health", {"smoke", "pr"})
    result.add_api("tests/shared/test_api.py::schema", {"contract", "integration"})
    result.add_api("tests/new/test_api.py::read", {"smoke", "pr", "integration"})
    result.add_api("tests/new/test_api.py::create", {"integration"})
    for browser in selection.BROWSERS:
        result.standalone[browser].add(("tests/ui/test_ui.py::shop", browser))
    result.staging["chromium"].update(result.standalone["chromium"])
    return result


def test_compare_across_suites_and_preserve_parameters(comparison):
    """A moved case is covered, but another parameter of that case cannot replace it."""
    assert not comparison.errors()
    assert len(comparison.standalone["Integration"]) == 2
    assert len(comparison.staging["Integration"]) == 1
    for param in ("a", "b"):
        comparison.add_api(f"tests/new/test_api.py::update[{param}]", {"integration"})
    comparison.staging["Integration"].remove(("tests/new/test_api.py::update[b]", None))
    assert comparison.errors() == [
        "Integration absent from release: tests/new/test_api.py::update"
    ]


def test_excluded_mandatory_case_fails_even_with_other_coverage(comparison):
    comparison.add_api("tests/new/test_api.py::missing", {"integration", "performance"})
    assert any("missing" in error for error in comparison.errors())


def test_coverage_gap_returns_one_with_details(comparison, monkeypatch, capsys):
    """Keep a genuine coverage gap distinct from a collection error."""
    missing = "tests/new/test_api.py::create"
    comparison.staging["Integration"].remove((missing, None))

    def collect(args, plugins):
        plugins[0].items = [object()]
        return 0

    monkeypatch.setattr(
        selection, "os", SimpleNamespace(environ={}, devnull=selection.os.devnull)
    )
    monkeypatch.setattr(selection.pytest, "main", collect)
    monkeypatch.setattr(
        selection.Inventory, "compare", lambda self, entities: comparison
    )
    monkeypatch.setattr(sys, "argv", ["compare_selection", "--details"])
    assert selection.main() == 1
    output = capsys.readouterr().out
    assert f"Integration CI only  {missing}" in output
    assert f"Integration absent from release: {missing}" in output


def test_new_entity_requires_smoke_and_integration(comparison):
    comparison.entities.add("another")
    errors = comparison.errors()
    for suite in ("Smoke", "Integration"):
        for target in ("Standalone", "Staging"):
            assert f"{target} {suite} empty for another" in errors


def test_browser_is_part_of_identity(comparison):
    """A Firefox execution cannot satisfy the same node required on Chromium."""
    comparison.standalone["chromium"] = comparison.standalone["firefox"]
    assert "Critical Chromium journey missing from standalone UI" in comparison.errors()


@pytest.mark.parametrize(
    "parameter",
    [
        "shop-4a1f2c90-a24b-406c-88bd-154ad982c230",
        "1713922000000",
        "2026-03-05T12:15:30",
        "user-7362@example.invalid",
    ],
)
def test_staging_history_flags_unstable_ids_without_printing_them(
    comparison, parameter
):
    source = "tests/new/test_api.py::read"
    comparison.add_api(f"{source}[{parameter}]", {"integration"})
    assert comparison.errors() == [f"Use stable pytest ids= in {source}"]
    assert not selection.unstable_id(source + "[scenario-2]")
    assert not selection.unstable_id(source + "_1713922000000")


def test_id_guard_covers_selected_ui_only(comparison):
    key = ("tests/ui/test_ui.py::shop[user123@example.invalid]", "chromium")
    comparison.standalone["chromium"].add(key)
    assert not comparison.errors()
    comparison.staging["chromium"].add(key)
    assert comparison.errors() == [
        "Use stable pytest ids= in tests/ui/test_ui.py::shop"
    ]


def test_cli_browser_jobs_with_identical_node_ids():
    """Track all three browser jobs even without a browser_name parameter."""
    inventory = selection.Inventory()
    marker = SimpleNamespace(name="ui")
    node = "tests/ui/test_ui.py::shop"
    inventory.items = [SimpleNamespace(nodeid=node, iter_markers=lambda: [marker])]
    for journey in staging_ui.JOURNEYS:
        inventory.items.append(
            SimpleNamespace(
                nodeid=journey + "[chromium]",
                iter_markers=lambda: [marker],
                callspec=SimpleNamespace(params={"browser_name": "chromium"}),
                get_closest_marker=lambda name: marker,
            )
        )
    result = inventory.compare({"new"})
    assert {(node, b) for b in selection.BROWSERS} <= set.union(
        *(result.standalone[b] for b in selection.BROWSERS)
    )
    assert (node, "chromium") not in result.staging["chromium"]


def test_smoke_requires_both_markers():
    for markers in ({"smoke"}, {"pr"}):
        assert not selection.standalone_suites("new", markers, {"new"})


def test_reject_duplicate_and_incomplete_browser_selection():
    inventory = selection.Inventory()
    item = SimpleNamespace(
        nodeid="tests/new/test_api.py::read", iter_markers=lambda: ()
    )
    inventory.items = [item, item]
    with pytest.raises(pytest.UsageError, match="Duplicate"):
        inventory.compare({"new"})
    inventory.items = [item]
    with pytest.raises(pytest.UsageError, match="Staging UI"):
        inventory.compare({"new"})


@pytest.mark.parametrize("exit_code,skipped", [(0, True), (2, False), (5, False)])
def test_incomplete_collection_never_passes(monkeypatch, exit_code, skipped):
    """A successful exit alone cannot rule out collection-level skips."""

    def fake_collect(args, plugins):
        # CI holds the checkout lock throughout the parent unit job. Only the
        # isolated, collection-only child may omit the stack lock plugin.
        assert "--collect-only" in args
        assert ("-p", "no:EcommerceAPI.plugins.test_execution_lock") in zip(
            args, args[1:]
        )
        plugins[0].items = [object()]
        plugins[0].pytest_collectreport(
            SimpleNamespace(passed=not skipped, nodeid="tests/example.py")
        )
        return exit_code

    monkeypatch.setattr(
        selection, "os", SimpleNamespace(environ={}, devnull=selection.os.devnull)
    )
    monkeypatch.setattr(sys, "argv", ["compare_selection"])
    monkeypatch.setattr(selection.pytest, "main", fake_collect)
    assert selection.main() == 2


def test_changed_workflow_selector_requires_review(tmp_path):
    source = ROOT / ".github/workflows/smoke.yml"
    runner = source.with_name("reusable-test-runner.yml")
    (tmp_path / runner.name).write_bytes(runner.read_bytes())
    (tmp_path / source.name).write_text(
        source.read_text(encoding="utf-8").replace("smoke and pr", "smoke or pr"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="pytest_markers"):
        selection.verify_workflows(tmp_path)
