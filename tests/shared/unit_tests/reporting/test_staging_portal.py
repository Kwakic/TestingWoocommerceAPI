"""Verify the Staging card against real offline publication and replay decisions."""

from pathlib import Path

import pytest

from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_sources as sources
from .helpers import PUBLISHED, read, snapshot

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
REPORT = Path("staging/release")
LINK = 'href="./staging/release/"'
FIRST = dict.fromkeys(receipts.SUITES, 11)


def card(site):
    """Check that the shared index keeps the release separate from CI."""
    page = (site / "index.html").read_text(encoding="utf-8")
    assert page.count('href="#staging"') == 1
    assert page.index('id="staging"') < page.index('id="api"')
    return page.split('id="staging"', 1)[1].split("</section>", 1)[0]


def test_ci_only_and_legacy_sites_do_not_infer_a_release(batch, portal, tmp_path):
    stray = tmp_path / REPORT
    stray.mkdir(parents=True)
    (stray / "index.html").touch()
    assert LINK not in portal.build_html(tmp_path, PUBLISHED)
    site, _ = batch(None, batch.ci(11))
    assert LINK not in card(site)
    assert "No published Staging attempts" in card(site)
    assert "continuous-delivery.yml" in card(site)


def test_first_release_migrates_legacy_styles_and_keeps_ci_build(batch, portal):
    ci, _ = batch(None, batch.ci(11))
    (ci / "style.css").write_text("legacy")
    (ci / "index.html").write_text("legacy")
    before = receipts.validate(ci, FIRST)
    site, _ = batch(ci, batch.release(12))
    after = receipts.validate(site, FIRST)
    changed = hosted.changed_paths(ci, site, before, after)
    assert {"index.html", "style.css"} <= set(changed)
    assert "build.json" not in changed
    assert (site / "style.css").read_bytes() == portal.STYLESHEET.read_bytes()
    assert (site / "build.json").read_bytes() == (ci / "build.json").read_bytes()
    text = card(site)
    assert text.count(LINK) == 1 and "Open Staging Allure #12" in text
    assert "6 tests" in text and "4 passed · 2 skipped" in text
    assert "<dt>Integration</dt><dd>1 passed · 2 skipped</dd>" in text
    latest = read(site / REPORT / "publication.json")["latest_attempt"]
    assert f'/runs/{latest["run_id"]}/attempts/1' in text
    assert f'/commit/{latest["commit"]}' in text
    assert latest["image"].split("@")[1] in text
    assert "data-overdue" not in text
    assert (site / "index.html").read_text("utf-8") == portal.build_html(
        site, portal.ci_build_time(site)
    )


def test_partial_first_has_no_allure_link_or_invented_counts(batch):
    site, _ = batch(None, batch.release(11, problem="Smoke"))
    text = card(site)
    assert "Failed · Partial" in text and "No complete Staging report" in text
    assert LINK not in text and "passed" not in text
    assert text.count("None yet") == 2


def test_complete_failure_then_partial_and_retry_on_same_run(batch):
    site, _ = batch(None, batch.release(11), batch.release(12, problem="UI"))
    assert ">Failed<" in card(site) and "1 failed" in card(site)
    partial, _ = batch(site, batch.release(13, problem="Smoke"))
    text = card(partial)
    assert "Failed · Partial" in text and "previous complete attempt" in text
    assert text.index("#13 ·") < text.index("#12 ·") < text.index("#11 ·")
    assert "Open Staging Allure #12" in text
    recovered, _ = batch(partial, batch.release(13, attempt=2))
    text = card(recovered)
    assert "#13 · Attempt 2" in text and "Open Staging Allure #13" in text
    assert "Partial" not in text and ">Passed<" in text


@pytest.mark.parametrize("expired", [False, True])
@pytest.mark.parametrize("prior", [False, True])
def test_unverified_source_never_inherits_a_green_result(batch, expired, prior):
    earlier = batch(None, batch.release(11))[0] if prior else None
    incoming = batch.release(12)
    item = sources.source(incoming)

    def reject():
        error = sources.ExpiredArtifact if expired else ValueError
        raise error("private diagnostic")

    batch.pending[item] = reject
    site, result = batch(earlier, incoming)
    text = card(site)
    assert result.exit_code == 1 and "#12 · Attempt 1" in text
    assert ("Expired" if expired else "Unresolved") in text
    assert ">Passed<" not in text and "private diagnostic" not in text
    assert (LINK in text) is prior
    if prior:
        assert "Open Staging Allure #11" in text and "previous complete" in text
        assert snapshot(site / REPORT) == snapshot(earlier / REPORT)
    else:
        assert "No complete" in text


def test_ci_refresh_keeps_the_staging_card_and_its_report(batch):
    site, _ = batch(None, batch.release(11))
    updated, _ = batch(site, batch.ci(12, "ui", "webkit"))
    assert card(updated) == card(site)
    assert snapshot(updated / REPORT) == snapshot(site / REPORT)


@pytest.mark.parametrize(
    "problem", ["summary", "receipt", "suites", "suite-count", "suite-name", "missing"]
)
def test_staging_card_rejects_inconsistent_input(batch, portal, problem):
    site, _ = batch(None, batch.release(11))
    folder = site / REPORT
    if problem == "missing":
        (folder / "index.html").unlink()
    elif problem.startswith("suite"):
        path = folder / "widgets/suites.json"
        data = read(path)
        first = data["items"][0]
        if problem == "suites":
            del first["statistic"]
        elif problem == "suite-count":
            first["statistic"]["passed"] += 1
        else:
            first["name"] = "<script>"
        hosted.builder._write(path, data)
    elif problem == "summary":
        path = folder / "widgets/summary.json"
        data = read(path)
        data["statistic"].update(passed=5, skipped=1)
        hosted.builder._write(path, data)
    path = site / receipts.receipt_path("staging")
    rows = read(path)["attempts"]
    if problem == "receipt":
        rows[0]["source"]["commit"] = "b" * 40
    hosted.builder._write(path, receipts.receipt(site, "staging", rows))
    before = (site / "index.html").read_bytes()
    with pytest.raises(HistoryError):
        portal.write_portal(site, PUBLISHED)
    assert (site / "index.html").read_bytes() == before
