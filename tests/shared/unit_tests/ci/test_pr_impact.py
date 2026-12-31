"""Exercise the PR selector against registry metadata and real Git history."""

import json
import os
import subprocess
import sys
from importlib import import_module

import pytest

from EcommerceAPI.plugins.entities import build_entity_matrix
from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA
from tests.shared.unit_tests.paths import ROOT

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ENTRIES = build_entity_matrix()["include"]
ALL = {row["entity"] for row in ENTRIES}


@pytest.fixture
def impact(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / ".github/scripts"))
    return import_module("pr_impact")


@pytest.mark.parametrize("folder", ["scripts", "scripts/data"])
@pytest.mark.parametrize("script", ["seed_test_products.sh", "seed_test_users.sh"])
def test_seed_changes_require_full_validation(impact, folder, script):
    """Baseline provisioning affects every entity using the shared setup action."""
    result = impact.select([f"{folder}/{script}"], ENTRIES, ENTITY_METADATA)
    assert result.mode == "full"
    assert result.matrix["include"] == ENTRIES
    assert result.application_required


@pytest.mark.parametrize("folder", ["scripts", "scripts/infrastructure"])
@pytest.mark.parametrize(
    "script",
    [
        "check_parallel_stacks.sh",
        "local_stack.sh",
        "setup.sh",
        "wordpress_urls.sh",
        "write_env_credentials.sh",
        "verify_application.py",
    ],
)
def test_infrastructure_changes_require_full_validation(impact, folder, script):
    """A launcher change can affect every entity just like its implementation."""
    result = impact.select([f"{folder}/{script}"], ENTRIES, ENTITY_METADATA)
    assert result.mode == "full"
    assert result.matrix["include"] == ENTRIES
    assert result.application_required


@pytest.mark.parametrize(
    ("paths", "mode", "expected"),
    [
        (["tests/orders/api/test_get_order.py"], "affected", {"orders"}),
        (["EcommerceAPI/plugins/api/coupons.py"], "affected", {"coupons", "orders"}),
        (
            ["EcommerceAPI/src/entities/products/models/product_model.py"],
            "affected",
            {"products", "orders"},
        ),
        (["tests/customers/conftest.py"], "affected", {"customers", "orders"}),
        (
            ["tests/customers/api/a.py", "tests/products/graphql/b.py", "README.md"],
            "affected",
            {"customers", "products", "orders"},
        ),
        (
            [
                "docs/ci/guide.md",
                "CHANGELOG.md",
                "tests/orders/configs/Entity_Configuration_Guide.md",
            ],
            "docs",
            set(),
        ),
        ([], "full", ALL),
    ],
)
def test_selection_preserves_metadata(impact, paths, mode, expected):
    plan = impact.select(paths, ENTRIES, ENTITY_METADATA)
    assert plan.mode == mode
    assert plan.matrix == {
        "include": [row for row in ENTRIES if row["entity"] in expected]
    }
    assert set(plan.paths) == set(paths)


@pytest.mark.parametrize(
    "path",
    [
        "EcommerceAPI/src/auth/auth_factory.py",
        "EcommerceAPI/src/configs/runtime_config.py",
        "tests/products/configs/config_products.py",
        "EcommerceAPI/src/test_data/factories/products/product_factory.py",
        "tests/shared/contracts/test_shared.py",
        "conftest.py",
        "EcommerceAPI/pyproject.toml",
        "docker-compose.wp.yml",
        "docs/observability/otel-collector.yaml",
        ".github/workflows/pr-validation.yml",
        ".github/CODEOWNERS",
        "tests/new-domain/api/test_a.py",
        "unknown/README.md",
        "tests/orders/data/fixture.md",
    ],
)
def test_shared_or_unknown_path_overrides_narrow_selection(impact, path):
    plan = impact.select(
        ["README.md", "tests/orders/api/a.py", path], ENTRIES, ENTITY_METADATA
    )
    assert plan.mode == "full"
    assert plan.matrix["include"] == ENTRIES
    assert path in plan.reasons[0]


@pytest.mark.parametrize(
    "relative",
    [
        "analysis/test_selection_equivalence.py",
        "ci/test_pr_impact.py",
        "transports/helpers.py",
        "paths.py",
    ],
)
def test_shared_unit_changes_keep_full_coverage_without_image_build(impact, relative):
    """A shared test or helper still overrides an otherwise narrow domain change."""
    shared = f"tests/shared/unit_tests/{relative}"
    assert (ROOT / shared).is_file()
    plan = impact.select(
        ["tests/orders/api/test_get_order.py", shared], ENTRIES, ENTITY_METADATA
    )
    assert plan.mode == "full"
    assert plan.matrix == {"include": ENTRIES}
    assert not plan.application_required


@pytest.mark.parametrize(
    ("paths", "required"),
    [
        (["docker/dev/application/Dockerfile"], True),
        (["docker/dev/application/versions.env", "README.md"], True),
        (["docker-compose.wp.yml"], True),
        (["scripts/setup.sh"], True),
        (["scripts/verify_application.py"], True),
        ([".github/workflows/continuous-delivery.yml"], True),
        (["new-packaging-input"], True),
        ([], True),
        (["tests/orders/api/test_get_order.py"], False),
        (["EcommerceAPI/src/configs/runtime_config.py"], False),
        (["docker/qa/Dockerfile"], False),
        (["docker/shared/compose.wp.yml"], True),
        (["docker/shared/compose.application.yml"], True),
        (["docker/devops/environments/staging/compose.yml"], True),
        (["README.md", "docs/ci/README_CONTINUOUS_DELIVERY.md"], False),
        pytest.param(
            ["scripts/reporting/publisher/publisher_site.py"], True, id="reporting-code"
        ),
        pytest.param(
            [".github/portal/publish_reports.py"], True, id="workflow-launcher"
        ),
        pytest.param(
            ["tests/shared/unit_tests/reporting/test_publisher_site.py"],
            False,
            id="reporting-tests",
        ),
    ],
)
def test_application_selection_is_independent_of_entity_scope(impact, paths, required):
    """QA-only changes can require all entities without rebuilding the shop."""
    assert (
        impact.select(paths, ENTRIES, ENTITY_METADATA).application_required is required
    )


def test_dependencies_expand_transitively_and_cycles_terminate(impact):
    metadata = {**ENTITY_METADATA, "products": {"pr_dependencies": ("orders",)}}
    plan = impact.select(["tests/customers/api/a.py"], ENTRIES, metadata)
    assert {r["entity"] for r in plan.matrix["include"]} == {
        "customers",
        "orders",
        "products",
    }
    assert "orders tests depend on customers." in plan.reasons
    assert "products tests depend on orders." in plan.reasons


@pytest.mark.parametrize(
    "entry", [{}, {"pr_dependencies": ("typo",)}, {"pr_dependencies": "orders"}]
)
def test_incomplete_dependency_catalog_blocks_even_doc_selections(impact, entry):
    with pytest.raises(ValueError, match="pr_dependencies"):
        impact.select(["README.md"], ENTRIES, {**ENTITY_METADATA, "orders": entry})


def test_empty_registry_cannot_authorize_an_empty_matrix(impact):
    with pytest.raises(ValueError, match="nonempty"):
        impact.select(["README.md"], [], {})


def test_summary_escapes_unusual_paths_and_only_caps_display(impact):
    paths = [f"docs/{n}.md" for n in range(65)] + ["unknown/<b>\n.md"]
    plan = impact.select(paths, ENTRIES, ENTITY_METADATA)
    report = impact.summary(plan)
    assert "Selection mode: full" in report
    for row in ENTRIES:
        assert f"{row['entity']} ({row['team']})" in report
    assert "Full selection triggered: yes" in report
    assert "6 more paths evaluated" in report
    assert "<b>" not in report and "&lt;b&gt;" in report


def test_cli_compares_whole_pr_and_both_sides_of_moves(impact, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-c",
                "user.name=QA",
                "-c",
                "user.email=qa@example.invalid",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=unused-hooks",
                *args,
            ],
            text=True,
        ).strip()

    def write(path, contents):
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(contents, encoding="utf-8")

    def snapshot(label):
        git("add", "-A")
        git("commit", "-qm", label)
        return git("rev-parse", "HEAD")

    git("init", "-q", "-b", "main")
    source = "tests/products/api/test_old.py"
    renamed = "tests/coupons/api/test_new.py"
    removed = "tests/customers/api/test_deleted.py"
    added = "tests/orders/api/test_added.py"
    for name in (source, removed, "README.md"):
        write(name, name)
    snapshot("common ancestor")
    git("switch", "-qc", "pr")
    write(renamed, source)
    (tmp_path / source).unlink()
    (tmp_path / removed).unlink()
    snapshot("move and delete domain tests")
    write(added, "new")
    write("README.md", "updated")
    head = snapshot("add test and modify guide")
    git("switch", "-q", "main")
    write("Dockerfile", "base-only change")
    base = snapshot("main advanced")

    assert set(impact.changed_paths(base, head)) == {
        source,
        renamed,
        removed,
        added,
        "README.md",
    }
    output, summary = tmp_path / "output", tmp_path / "summary"
    subprocess.run(
        [sys.executable, str(ROOT / ".github/scripts/pr_impact.py"), base, head],
        env={
            **os.environ,
            "GITHUB_OUTPUT": str(output),
            "GITHUB_STEP_SUMMARY": str(summary),
        },
        check=True,
    )
    outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert outputs["mode"] == "affected"
    assert outputs["application"] == "false"
    assert json.loads(outputs["matrix"]) == {"include": ENTRIES}
    assert "Dockerfile" not in summary.read_text(encoding="utf-8")
    with pytest.raises(subprocess.CalledProcessError):
        impact.changed_paths(base, "a" * 40)
