"""Exercise the Pages transaction with disposable clones and no remote credentials."""

from hashlib import sha256
import os
import shutil
import subprocess

import pytest

from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.allure.allure_results import run_allure
from scripts.reporting.publisher import (
    pages_writer as writer,
    publisher_sources as sources,
)
from scripts.reporting.publisher import publication_receipts as receipts
from .helpers import PUBLISHED, read, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]
FIRST = dict.fromkeys(receipts.SUITES, 11)


@pytest.fixture
def pages(tmp_path, monkeypatch, publisher):
    """Use a local bare remote so branch races exercise Git's actual push rules."""
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")
    remote = tmp_path / "remote.git"

    def git(*args):
        return subprocess.check_output(
            ["git", *args], cwd=tmp_path, text=True, stderr=subprocess.PIPE, timeout=30
        ).strip()

    def clone(name):
        git("clone", remote, name)
        return tmp_path / name

    git("init", "--bare", "-b", "gh-pages", remote)
    initial = clone("initial")
    publisher.write_portal(initial, PUBLISHED)
    publisher.write_json(
        initial / "build.json", {"framework": "TestEcommerceAPI", "reports": []}
    )
    (initial / ".nojekyll").touch()
    git("-C", initial, "-c", "core.autocrlf=false", "add", "-A")
    git(
        "-C",
        initial,
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-m",
        "base",
    )
    git("-C", initial, "push", "origin", "gh-pages")
    monkeypatch.setattr(
        writer.github,
        "current_base",
        lambda: git("-C", remote, "rev-parse", "gh-pages"),
    )
    return clone


def prepare(batch, monkeypatch, *runs, previous=None, real=False):
    """Supply independent Actions inventories and pin only the fake renderer's files."""
    monkeypatch.setattr(
        writer.github,
        "inventory",
        lambda first: [dict(total_count=len(runs), workflow_runs=list(runs))],
    )
    monkeypatch.setattr(writer.github, "read_ci", lambda item: batch.pending[item]())
    monkeypatch.setattr(
        writer.github, "staging_metadata", lambda item: batch.pending[item]().record
    )
    if real:
        monkeypatch.setattr(writer.builder.publisher, "run_allure", run_allure)
    else:
        sample = (
            b"Report content"
            if any(not r["path"].endswith("continuous-delivery.yml") for r in runs)
            else b"12"
        )
        monkeypatch.setattr(
            writer,
            "ASSETS",
            {
                name: sha256(sample).hexdigest()
                for name in ("app.js", "index.html", "styles.css")
            },
        )
    return batch(previous, *runs, base=writer.github.current_base())


@pytest.mark.parametrize("release", [True, False])
def test_one_revision_contains_reports_and_receipts(pages, batch, monkeypatch, release):
    """A failed source stays visible without holding up a healthy CI report."""
    if release:
        runs = [batch.release(12)]
    else:

        def missing():
            raise ValueError("private")

        runs = [batch.ci(11), batch.release(12)]
        batch.pending[sources.source(runs[-1])] = missing
    site, result = prepare(batch, monkeypatch, *runs)
    assert result.exit_code == int(not release)
    commit = writer.publish(
        pages("writer"), site, FIRST, result.base, result.site_sha256
    )
    assert commit == writer.github.current_base() != result.base
    committed = pages("published")
    clean = site.parent / "clean"
    writer.hosted.snapshot(committed, clean)
    assert snapshot(clean) == snapshot(site)
    state = receipts.validate(clean, FIRST)
    assert state["staging"][0]["status"] == ("APPLIED" if release else "UNRESOLVED")
    if not release:
        assert state["smoke"][0]["status"] == "APPLIED"
    assert writer.publish(committed, site, FIRST, commit, result.site_sha256) is None
    assert writer.github.current_base() == commit


@pytest.mark.parametrize(
    "issue",
    [
        "transport",
        "receipt",
        "unknown",
        "script",
        "portal",
        "inventory",
        "evidence",
        "stale",
    ],
)
def test_writer_rejects_untrusted_handoff(pages, batch, monkeypatch, issue):
    run = batch.ci(11)
    site, result = prepare(batch, monkeypatch, run)
    report = site / "orders/smoke"
    if issue == "inventory":
        monkeypatch.setattr(
            writer.github,
            "inventory",
            lambda first: [dict(total_count=0, workflow_runs=[])],
        )
    elif issue == "evidence":
        batch.pending[sources.source(run)]()[0][0]["id"] += 1
    elif issue == "portal":
        (site / "index.html").write_bytes(b"<script>bad()</script>")
    elif issue != "stale":
        (report / ("bad.js" if issue == "unknown" else "app.js")).write_bytes(b"bad")
        if issue in {"script", "unknown"}:
            path = site / receipts.receipt_path("smoke")
            writer.builder._write(
                path, receipts.receipt(site, "smoke", read(path)["attempts"])
            )
    digest = result.site_sha256 if issue == "transport" else receipts.tree_hash(site)
    with pytest.raises(HistoryError):
        writer.publish(
            pages("writer"),
            site,
            FIRST,
            "0" * 40 if issue == "stale" else result.base,
            digest,
        )
    assert writer.github.current_base() == result.base


def test_branch_push_rejects_stale_stage_and_retry_preserves_other_suite(
    pages, batch, monkeypatch
):
    """Simulate another publisher winning after the last remote base check."""
    smoke = batch.ci(11)
    site, result = prepare(batch, monkeypatch, smoke)
    stale = pages("stale")
    other = batch.ci(12, "integration")
    winner, _ = prepare(batch, monkeypatch, other)
    advanced = writer._push(pages("winner"), winner, result.base)
    with pytest.raises(subprocess.CalledProcessError):
        writer._push(stale, site, result.base)
    assert writer.github.current_base() == advanced
    with pytest.raises(HistoryError, match="stale Pages base"):
        writer.publish(pages("fresh"), site, FIRST, result.base, result.site_sha256)
    regenerated, updated = prepare(batch, monkeypatch, smoke, other, previous=winner)
    writer.publish(
        pages("retry"), regenerated, FIRST, updated.base, updated.site_sha256
    )
    final = pages("final")
    for suite, expected in (("integration", winner), ("smoke", site)):
        folder = "orders/" + suite
        assert snapshot(final / folder) == snapshot(expected / folder)


@pytest.mark.parametrize("change", ["html", "css", "old-index", "build", "marker"])
def test_staging_writer_checks_shared_files(pages, batch, monkeypatch, change):
    """Rehashing the transfer cannot authorize a different homepage or CI build."""
    checkout = pages("writer")
    site, result = prepare(batch, monkeypatch, batch.release(12))
    if change == "old-index":
        shutil.copyfile(checkout / "index.html", site / "index.html")
    else:
        target = {
            "html": "index.html",
            "css": "style.css",
            "build": "build.json",
            "marker": ".nojekyll",
        }[change]
        with (site / target).open("ab") as stream:
            stream.write(b" ")
    with pytest.raises(HistoryError):
        writer.publish(checkout, site, FIRST, result.base, receipts.tree_hash(site))
    assert writer.github.current_base() == result.base


def test_writer_rejects_mismatched_release_digest(pages, batch, monkeypatch):
    site, result = prepare(batch, monkeypatch, batch.release(12))
    monkeypatch.setattr(writer.github, "staging_metadata", lambda _: {"sha256": {}})
    with pytest.raises(HistoryError, match="Staging evidence mismatch"):
        writer.publish(pages("writer"), site, FIRST, result.base, result.site_sha256)
    assert writer.github.current_base() == result.base


def test_partial_attempt_preserves_last_complete_report(pages, batch, monkeypatch):
    run = batch.release(12)
    complete, first = prepare(batch, monkeypatch, run)
    writer.publish(pages("first"), complete, FIRST, first.base, first.site_sha256)
    partial, second = prepare(
        batch, monkeypatch, run, batch.release(13, problem="Smoke"), previous=complete
    )
    folder = "staging/release/"
    (partial / folder / "widgets/summary.json").write_text("{}")
    path = partial / receipts.receipt_path("staging")
    writer.builder._write(
        path, receipts.receipt(partial, "staging", read(path)["attempts"])
    )
    with pytest.raises(HistoryError, match="partial changed report"):
        writer.publish(
            pages("second"), partial, FIRST, second.base, receipts.tree_hash(partial)
        )
    assert writer.github.current_base() == second.base


def test_revert_tip_and_reconcile_again(pages, batch, monkeypatch):
    """Rehearse a reviewed rollback on an isolated local branch, preserving ancestry."""
    first = batch.release(12)
    original, ready = prepare(batch, monkeypatch, first)
    writer.publish(pages("good"), original, FIRST, ready.base, ready.site_sha256)
    partial = batch.release(13, problem="Smoke")
    updated, handoff = prepare(batch, monkeypatch, first, partial, previous=original)
    tip = writer.publish(
        pages("next"), updated, FIRST, handoff.base, handoff.site_sha256
    )
    checkout = pages("revert")

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                checkout,
                "-c",
                "user.name=Local QA",
                "-c",
                "user.email=qa@example.invalid",
                *args,
            ],
            timeout=30,
            text=True,
            stderr=subprocess.PIPE,
        ).strip()

    git("revert", "--no-edit", tip)
    assert git("rev-parse", "HEAD^") == tip
    git("push", "origin", "HEAD:gh-pages")
    restored = original.parent / "restored"
    revision = writer.hosted.snapshot(pages("restored-clone"), restored)
    assert snapshot(restored) == snapshot(original)
    assert receipts.validate(restored, FIRST)["staging"][-1]["source"]["number"] == 12
    with pytest.raises(HistoryError, match="stale Pages base"):
        writer.publish(checkout, updated, FIRST, handoff.base, handoff.site_sha256)
    fresh, result = prepare(batch, monkeypatch, first, partial, previous=restored)
    assert result.base == revision
    writer.publish(pages("resumed"), fresh, FIRST, revision, result.site_sha256)
    assert snapshot(fresh) == snapshot(updated)


def test_combined_commit_with_pinned_allure(pages, batch, monkeypatch):
    """Render both producers, transfer the real files and inspect a fresh clone."""
    if not shutil.which("allure") or not shutil.which("java"):
        pytest.skip("Combined writer rehearsal requires Java and Allure 2.29.0")
    site, result = prepare(
        batch, monkeypatch, batch.ci(11), batch.release(12), real=True
    )
    assert result.exit_code == 0
    writer.check_assets(site)
    archive = shutil.make_archive(str(site.parent / "handoff"), "zip", site)
    transferred = site.parent / "download"
    shutil.unpack_archive(archive, transferred)
    writer.publish(pages("writer"), transferred, FIRST, result.base, result.site_sha256)
    checkout = pages("received")
    assert (checkout / ".nojekyll").is_file()
    for folder, suite in (("orders/smoke", "smoke"), ("staging/release", "staging")):
        assert snapshot(checkout / folder) == snapshot(site / folder)
        assert (
            read(checkout / receipts.receipt_path(suite))["attempts"][0]["status"]
            == "APPLIED"
        )
