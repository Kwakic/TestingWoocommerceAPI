"""Verify Allure publication and the static report index without GitHub services."""

import json
from datetime import UTC, datetime, timedelta
from importlib import import_module
from pathlib import Path

import pytest
import yaml

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ROOT = Path(__file__).resolve().parents[3]
STARTED = datetime(2026, 12, 1, 13, 30, tzinfo=UTC)
PUBLISHED = STARTED + timedelta(minutes=45)


@pytest.fixture
def portal(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / ".github/portal"))
    return import_module("generate_portal")


@pytest.fixture
def publisher(portal):
    return import_module("publish_reports")


def report(folder, *, started=STARTED, run_id="42", **counts):
    folder.mkdir(parents=True)
    for name in ("index.html", "app.js", "styles.css"):
        (folder / name).write_text("Report content", encoding="utf-8")
    widgets = folder / "widgets"
    widgets.mkdir()
    stats = dict(passed=1, failed=0, broken=0, skipped=0, unknown=0) | counts
    (widgets / "summary.json").write_text(
        json.dumps(
            {
                "statistic": {**stats, "total": sum(stats.values())},
                "time": {"start": int(started.timestamp() * 1000)},
            }
        ),
        encoding="utf-8",
    )
    (widgets / "environment.json").write_text(
        json.dumps([{"name": "ci_job_id", "values": [run_id]}]), encoding="utf-8"
    )


@pytest.mark.parametrize(
    "names,targets",
    [
        (["report-ui"], ["ui"]),
        (["report-customers-regression"], ["customers/regression"]),
        (
            ["report-orders-smoke", "report-shared-smoke"],
            ["orders/smoke", "shared/smoke"],
        ),
    ],
)
def test_publisher_processes_expected_layouts_and_preserves_history(
    publisher, portal, tmp_path, names, targets
):
    download, previous, site = [
        tmp_path / name for name in ("downloads", "previous", "site")
    ]
    report(previous / "products/performance", run_id="11")
    previous_history = previous / targets[0] / "history"
    previous_history.mkdir(parents=True)
    (previous_history / "history.json").write_text("preserved", encoding="utf-8")
    for name in names:
        report(download / name if len(names) > 1 else download)

    publisher.publish_reports(
        download, previous, site, names, "42", "a" * 40, PUBLISHED
    )

    build = portal.read_json(site / "build.json")
    assert build["reports"] == targets
    assert build["source_run_id"] == "42"
    for target in targets:
        assert portal.read_summary(site / target).started == STARTED
        assert portal.publication(site / target) == ("42", PUBLISHED)
    assert (site / targets[0] / "history/history.json").read_text() == "preserved"
    assert (site / "products/performance/index.html").is_file()
    assert portal.publication(site / "products/performance") == ("11", None)


@pytest.mark.parametrize(
    "problem",
    [
        "empty",
        "missing",
        "no assets",
        "bad stats",
        "wrong run",
        "mixed runs",
        "bad name",
    ],
)
def test_publisher_refuses_to_stage_incomplete_or_invalid_reports(
    publisher, tmp_path, problem
):
    downloads = tmp_path / "downloads"
    report(downloads / "report-orders-smoke")
    expected = ["report-orders-smoke", "report-ui"]
    if problem == "empty":
        expected = []
    elif problem == "bad name":
        expected[-1] = "report-../smoke"
    elif problem != "missing":
        ui = downloads / "report-ui"
        report(
            ui,
            run_id="11" if problem == "wrong run" else "42",
            passed=0 if problem == "bad stats" else 1,
        )
        if problem == "no assets":
            (ui / "app.js").unlink()
        if problem == "mixed runs":
            (ui / "widgets/environment.json").write_text(
                json.dumps([{"name": "ci_job_id", "values": ["42", "11"]}]),
                encoding="utf-8",
            )

    site = tmp_path / "site"
    with pytest.raises(ValueError):
        publisher.publish_reports(
            downloads, tmp_path / "previous", site, expected, "42", "a" * 40, PUBLISHED
        )
    assert not site.exists()


def test_portal_renders_known_results_without_inventing_missing_evidence(
    portal, tmp_path
):
    report(tmp_path / "coupons/regression", passed=3, failed=1)
    report(tmp_path / "ui", skipped=2, passed=0)
    record = tmp_path / "ui/publication.json"
    record.write_text(
        json.dumps({"source_run_id": "42", "published_at": PUBLISHED.isoformat()})
    )
    # A legacy report may still open when its summary is missing or unreadable.
    (tmp_path / "orders/integration").mkdir(parents=True)
    (tmp_path / "orders/integration/index.html").touch()
    html = portal.build_html(tmp_path, PUBLISHED + timedelta(days=2))

    assert all(
        f">{title}<" in html
        for title in ("API Quality", "UI Quality", "Shared Framework Quality")
    )
    assert 'class="tier tier-low">Tier: Low' in html
    assert "promo team" in html and "QA platform" in html
    assert html.count('class="tier tier-') == len(portal.ENTITY_METADATA)
    assert "3 passed · 1 failed" in html and ">Failed<" in html
    assert ">Skipped<" in html and ">Stale<" in html
    assert "No published results" in html and "Result counts unavailable" in html
    assert 'href="./orders/smoke/"' not in html
    assert "01/12/2026 · 14:30" in html and "01/12/2026 · 15:15" in html
    assert "Europe/Madrid" in html and "actions/runs/42" in html
    assert "workflows/contract.yml" in html and "dashboard-publisher.yml" in html


def test_freshness_uses_the_workflow_schedules_and_madrid_observes_dst(portal):
    for suite, expected_cron in (
        ("regression", "0 2 * * *"),
        ("performance", "0 4 * * 0"),
    ):
        path = ROOT / f".github/workflows/{suite}.yml"
        workflow = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)
        assert workflow["on"]["schedule"] == [{"cron": expected_cron}]
    assert portal.freshness_deadline("regression", STARTED) == datetime(
        2026, 12, 2, 4, tzinfo=UTC
    )
    assert portal.freshness_deadline("performance", STARTED) == datetime(
        2026, 12, 6, 6, tzinfo=UTC
    )
    assert portal.freshness_deadline("ui", STARTED) is None
    assert "01/07/2026 · 15:30" in portal.timestamp(STARTED.replace(month=7))
