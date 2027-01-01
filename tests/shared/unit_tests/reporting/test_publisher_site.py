"""Exercise the full local Pages handoff with independent, offline producers."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from scripts.reporting.preview import preview_publisher_site as preview
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_site as central
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.allure.staging_history import HistoryError
from scripts.reporting.verification.verify_staging_artifacts import (
    VerificationError,
    verified_bundle,
)
from .helpers import PUBLISHED, read, save, simulate, snapshot

pytestmark = [pytest.mark.unit, pytest.mark.shared, pytest.mark.pr]


def test_baseline_ci_only(publisher, submissions, simulate_cli, tmp_path):
    """Freeze the CI entry point and the exact scope of a CI update."""
    prepare, _ = submissions
    first, second = tmp_path / "first", tmp_path / "second"
    publisher.publish_reports(tmp_path / "empty", first, **prepare(10))
    assert {p.name for p in first.iterdir()} == {
        "build.json",
        "style.css",
        "index.html",
        "orders",
        "publication-state",
    }
    prior = snapshot(first)
    submission = prepare(11, "ui", ("chromium",))
    publisher.publish_reports(first, second, **submission)
    assert snapshot(first) == prior
    assert {p for p, data in prior.items() if (second / p).read_bytes() != data} == {
        Path("index.html"),
        Path("build.json"),
    }
    assert json.loads((second / "build.json").read_bytes())["reports"] == ["ui"]
    publisher.publish_reports(second, tmp_path / "repeat", **submission)
    assert not (tmp_path / "repeat").exists()


BASE = "b" * 40
FIRST = dict.fromkeys(receipts.SUITES, 11)
REPORT = Path("staging/release")
PUBLICATION = REPORT / "publication.json"
CHECKPOINT = central.builder.CHECKPOINT
STAGING = receipts.receipt_path("staging")


@pytest.fixture
def batch(tmp_path, submissions, bundle, simulate_cli, monkeypatch):
    """Use actual ZIP verifiers and both history engines. Stub GitHub and Java only."""
    builder = central.builder
    ci_generate = builder.publisher.run_allure
    monkeypatch.setattr(builder, "_check_cli", lambda: None)

    def render(inputs, out):
        if out.name == "release":
            simulate(inputs, out)
        else:
            ci_generate(inputs, out)

    monkeypatch.setattr(builder.publisher, "run_allure", render)
    template = read(preview.SNAPSHOT)["run"]
    pending = {}
    calls = []

    def release(number=11, attempt=1, problem=None):
        record, names, files = bundle(problem, number=number, attempt=attempt)
        record.update(complete=record["export"] == "OK", synthetic=False)
        save(tmp_path, record, names, files)
        run = template | dict(
            id=int(record["run_id"]),
            run_attempt=attempt,
            run_number=number,
            head_sha=record["commit"],
            conclusion="failure" if problem else "success",
        )
        pending[sources.source(run)] = lambda: verified_bundle(record, tmp_path)
        return run

    def operational(number, suite="smoke", entity="orders"):
        prepare, _ = submissions
        submission = prepare(number, suite, (entity,))
        run = template | dict(
            id=int(submission["run_id"]),
            run_number=number,
            head_sha=submission["commit"],
            path=f".github/workflows/{suite}.yml",
            name=f"{suite} tests",
            workflow_id=99,
        )
        job = (
            f"Playwright UI Tests ({entity}) / Test •"
            if suite == "ui"
            else f"Test • {entity}"
        )
        started = "2026-01-01T00:00:00Z"
        jobs = [
            dict(
                id=10,
                name=job,
                run_attempt=1,
                conclusion="success",
                steps=[
                    dict(
                        name="Upload Allure results",
                        conclusion="success",
                        started_at=started,
                        completed_at=started,
                    )
                ],
            )
        ]
        artifacts = [
            a | dict(created_at=started, expired=False) for a in submission["inventory"]
        ]
        pending[sources.source(run)] = lambda: (artifacts, jobs)
        return run

    def resolve(item):
        calls.append(item)
        return pending[item]()

    def stage(previous, *runs, base=BASE, first=FIRST):
        output = tmp_path / f"result-{len(list(tmp_path.glob('result-*')))}"
        pages = [dict(total_count=len(runs), workflow_runs=[run]) for run in runs]
        result = central.stage_batch(
            previous or tmp_path / "empty",
            output,
            base=base,
            pages=pages,
            first=first,
            read_ci=resolve,
            read_staging=resolve,
            now=PUBLISHED,
            bootstrap=previous is None,
        )
        return output, result

    stage.release, stage.ci, stage.calls, stage.pending = (
        release,
        operational,
        calls,
        pending,
    )
    return stage


def test_one_wakeup_recovers_the_other_three_producers(batch):
    """Only publisher A runs. Its scan also sees B, C and D on separate REST pages."""
    trigger = batch.ci(11)
    other = [
        batch.ci(12, "integration"),
        batch.ci(13, "ui", "chromium"),
        batch.release(),
    ]
    site, handoff = batch(None, trigger, *other)
    assert not handoff.unresolved
    assert {s.suite for s in batch.calls} == {"smoke", "integration", "ui", "staging"}
    for report in ("orders/smoke", "orders/integration", "ui", "staging/release"):
        assert (site / report / "index.html").is_file()
    assert "staging/release" not in (site / "index.html").read_text("utf-8")
    batch.calls.clear()
    duplicate, second = batch(site, *other, trigger)
    assert second is None and not duplicate.exists() and not batch.calls
    # A failed push or dry-run leaves the original empty base in force.
    retry, again = batch(None, *other, trigger)
    assert len(batch.calls) == 4 and again.exit_code == 0
    assert read(site / PUBLICATION)["points"] == read(retry / PUBLICATION)["points"]
    assert read(site / receipts.receipt_path("smoke")) == read(
        retry / receipts.receipt_path("smoke")
    )


def test_cutover_and_partial_following_complete_failure(batch):
    excluded = batch.release(10)
    first, failed, partial = (
        batch.release(),
        batch.release(12, problem="UI"),
        batch.release(13, problem="Smoke"),
    )
    site, result = batch(None, failed, excluded, first)
    assert not result.unresolved
    assert [s.number for s in batch.calls] == [11, 12]
    assert read(site / receipts.ROLLOUT) == FIRST
    before = snapshot(site)
    next_site, result = batch(site, partial)
    assert not result.unresolved
    after = snapshot(next_site)
    assert before.keys() == after.keys()
    assert {p for p in before if before[p] != after[p]} == {PUBLICATION, STAGING}
    data = read(next_site / PUBLICATION)
    assert [
        data[k]["run_number"]
        for k in ("latest_attempt", "latest_complete", "latest_successful")
    ] == [13, 12, 11]
    assert data["latest_complete"]["release"] == "FAIL"
    assert read(next_site / STAGING)["attempts"][-1]["status"] == "PARTIAL"
    assert batch(next_site, partial)[1] is None
    with pytest.raises(HistoryError, match="rollout"):
        batch(next_site, partial, first=FIRST | {"staging": 10})


def test_partial_first_has_no_invented_html(batch):
    site, result = batch(None, batch.release(problem="setup"))
    assert not result.unresolved and not (site / REPORT / "index.html").exists()
    assert read(site / PUBLICATION)["latest_complete"] is None
    second, result = batch(site, batch.release(12))
    assert (second / REPORT / "index.html").is_file()


@pytest.mark.parametrize("suite", ["staging", "smoke"])
def test_confirmed_expiry_is_terminal_only_for_the_recorded_attempt(batch, suite):
    """A discarded preview has no authority. A retained receipt suppresses repeats."""
    run = batch.release() if suite == "staging" else batch.ci(11)
    item = sources.source(run)
    resolve = batch.pending[item]

    def expired():
        if suite == "staging":
            raise sources.ExpiredArtifact("explicitly expired")
        artifacts, jobs = resolve()
        return [artifacts[0] | {"expired": True}], jobs

    batch.pending[item] = expired
    healthy = batch.ci(14, "ui", "chromium")
    site, result = batch(None, run, healthy)
    assert result.expired == (item,) and not result.unresolved and result.exit_code == 1
    assert (site / "ui/index.html").is_file()
    assert read(site / receipts.receipt_path(suite))["attempts"] == [
        dict(
            source=vars(item), reason="EXPIRED", status="ABANDONED_EXPIRED", targets=[]
        )
    ]
    assert batch(None, run)[1].exit_code == 1
    batch.calls.clear()
    assert batch(site, run)[1] is None and not batch.calls
    _, next_result = batch(site, run, batch.ci(15))
    assert next_result.exit_code == 0 and item not in batch.calls
    if suite == "staging":
        recovered, retry = batch(site, batch.release(11, 2))
        assert retry.exit_code == 0
        assert read(recovered / STAGING)["attempts"][-1]["status"] == "APPLIED"


def test_unavailable_is_recorded_red_and_retry_can_recover(batch):
    previous, _ = batch(None, batch.release())
    run = batch.release(12)
    item = sources.source(run)
    original = batch.pending[item]

    def expired():
        raise VerificationError("expired or unavailable artifact")

    batch.pending[item] = expired
    site, handoff = batch(previous, run, batch.ci(14, "ui", "chromium"))
    assert handoff.unresolved == (item,) and handoff.exit_code == 1
    assert read(site / STAGING)["attempts"][-1] == {
        "source": vars(item),
        "reason": "EXPIRED",
        "status": "UNRESOLVED",
        "targets": [],
    }
    assert snapshot(site / REPORT) == snapshot(previous / REPORT)
    assert (site / CHECKPOINT).read_bytes() == (previous / CHECKPOINT).read_bytes()
    assert (site / "ui/index.html").is_file()
    batch.pending[item] = original
    restored, result = batch(site, run)
    assert not result.unresolved
    assert [r["status"] for r in read(restored / STAGING)["attempts"]] == [
        "APPLIED",
        "APPLIED",
    ]


def test_whole_tree_isolation_in_both_directions(batch):
    ci, _ = batch(None, batch.ci(11), batch.ci(12, "ui", "webkit"))
    prior = snapshot(ci)
    staging, _ = batch(ci, batch.release())
    updated = snapshot(staging)
    assert {p: v for p, v in prior.items() if p != STAGING} == {
        p: v
        for p, v in updated.items()
        if p != STAGING and REPORT not in p.parents and p != CHECKPOINT
    }
    assert snapshot(ci) == prior
    later, _ = batch(staging, batch.ci(13))

    def unrelated(tree):
        return {
            p: v
            for p, v in tree.items()
            if p
            not in (
                Path("index.html"),
                Path("build.json"),
                receipts.receipt_path("smoke"),
            )
            and Path("orders/smoke") not in p.parents
            and Path("publication-state/orders/smoke") not in p.parents
        }

    assert unrelated(snapshot(later)) == unrelated(updated)
    assert snapshot(staging) == updated


@pytest.mark.parametrize(
    "change",
    [
        "report",
        "receipt",
        "checkpoint",
        "lost",
        "attachment",
        "plugin",
        "private",
        "zip",
        "oversize",
        "synthetic",
        "receipt_without_report",
    ],
)
def test_tamper_aborts_before_any_read_or_new_site(batch, change):
    site, _ = batch(None, batch.release())
    if change == "report":
        (site / REPORT / "app.js").write_bytes(b"tamper")
    elif change == "receipt":
        data = read(site / STAGING)
        data["unexpected"] = True
        central.builder._write(site / STAGING, data)
    elif change == "checkpoint":
        central.builder._write(site / CHECKPOINT, {"bad": "state"})
        central.builder._write(
            site / STAGING,
            receipts.receipt(site, "staging", read(site / STAGING)["attempts"]),
        )
    elif change == "lost":
        (site / STAGING).unlink()
    elif change == "oversize":
        with (site / STAGING).open("wb") as stream:
            stream.truncate(central.builder.MAX_BYTES + 1)
    elif change == "synthetic":
        data = read(site / PUBLICATION)
        data["synthetic"] = True
        central.builder._write(site / PUBLICATION, data)
        central.builder._write(
            site / STAGING,
            receipts.receipt(site, "staging", read(site / STAGING)["attempts"]),
        )
    elif change == "receipt_without_report":
        (site / REPORT / "index.html").unlink()
    else:
        filename = {
            "plugin": "staging/release/plugin/behaviors/index.js",
            "attachment": "staging/release/data/attachments/file.txt",
            "private": "safe-status.json",
            "zip": "staging/release/inputs.zip",
        }[change]
        path = site / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("bad")
    batch.calls.clear()
    with pytest.raises((ValueError, KeyError)):
        batch(site, batch.ci(14))
    assert not batch.calls and not (site.parent / "result-1").exists()


def test_stale_rebuild_uses_new_base_and_checks_hash(batch):
    first = batch.release()
    site, result = batch(None, first)
    with pytest.raises(HistoryError, match="regenerate"):
        result.check(site, "c" * 40)
    newer, _ = batch(None, batch.ci(12))
    rebuilt, result = batch(newer, first, base="c" * 40)
    assert (rebuilt / "orders/smoke/index.html").is_file()
    result.check(rebuilt, "c" * 40)
    (rebuilt / "index.html").write_bytes(b"new")
    with pytest.raises(HistoryError, match="site changed"):
        result.check(rebuilt, "c" * 40)


def test_one_point_replay_and_rerun_limit(batch):
    site, _ = batch(None, batch.release(13))
    next_site, result = batch(site, batch.release(12))
    assert not result.unresolved
    assert [s.number for s in batch.calls] == [13, 12, 13]
    replaced, _ = batch(next_site, batch.release(13, 10))
    assert read(replaced / PUBLICATION)["latest_complete"]["attempt"] == "10"
    blocked, result = batch(replaced, batch.release(11), batch.release(12, 2))
    assert len(result.unresolved) == 2
    assert snapshot(blocked / REPORT) == snapshot(replaced / REPORT)
    assert {
        r["reason"] for r in read(blocked / STAGING)["attempts"] if not r["targets"]
    } == {"REPLAY_UNAVAILABLE"}


def test_renderer_exception_does_not_promote_half_written_files(batch, monkeypatch):
    site, _ = batch(None, batch.release())

    def fail(evidence, points, history, output, scratch):
        (output / "index.html").write_text("partly generated")
        raise OSError("private diagnostic")

    monkeypatch.setattr(central.builder, "_render", fail)
    next_site, result = batch(site, batch.release(12), batch.ci(14, "ui", "firefox"))
    assert result.unresolved and snapshot(next_site / REPORT) == snapshot(site / REPORT)
    assert read(next_site / STAGING)["attempts"][-1]["reason"] == "GENERATION_FAILED"
    assert b"private diagnostic" not in (next_site / STAGING).read_bytes()
    assert (next_site / "ui/index.html").is_file()


@pytest.mark.parametrize("entity", ["staging", "publication-state"])
def test_reserved_namespace_even_if_registered(monkeypatch, entity):
    monkeypatch.setitem(central.builder.publisher.ENTITY_METADATA, entity, {})
    with pytest.raises(ValueError):
        central.ci.group_artifacts(
            [{"id": 1, "name": f"{entity}-smoke-allure-results"}], "smoke"
        )


def test_history_rollover_does_not_forget_receipts(batch):
    runs = [batch.ci(n) for n in range(11, 32)]
    site, result = batch(None, *reversed(runs))
    assert not result.unresolved
    assert len(read(site / receipts.receipt_path("smoke"))["attempts"]) == 21
    assert read(site / "publication-state/orders/smoke/runs.json")["floor"] == 11
    batch.calls.clear()
    assert batch(site, runs[0])[1] is None
    assert not batch.calls


def test_restored_ci_checkpoint_cannot_choose_an_output_path(tmp_path):
    with pytest.raises(ValueError, match="history filename"):
        central.builder.publisher.render_report(
            {"source_run_id": "11"},
            {"../executor.json": {}},
            [tmp_path],
            tmp_path / "out",
        )
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("filename", ["download.zip", "source.tgz", "approval.json"])
def test_ci_raw_archive_in_existing_site_blocks_publication(batch, filename):
    site, _ = batch(None, batch.ci(11))
    (site / "orders/smoke/data").mkdir()
    (site / "orders/smoke/data" / filename).touch()
    with pytest.raises(HistoryError, match="private input"):
        receipts.validate(site, FIRST, allow_legacy=True)


def test_missing_staging_receipt_even_with_recomputed_hash(batch):
    site, _ = batch(None, batch.release())
    central.builder._write(site / STAGING, receipts.receipt(site, "staging", []))
    with pytest.raises(HistoryError, match="missing Staging receipt"):
        receipts.validate(site, FIRST)


def test_source_conflict_and_incomplete_scan_abort_without_render(batch):
    run = batch.release()
    site, _ = batch(None, run)
    batch.calls.clear()
    with pytest.raises(HistoryError, match="conflicting"):
        batch(site, run | {"head_sha": "f" * 40})
    with pytest.raises(VerificationError, match="incomplete inventory"):
        central.stage_batch(
            site,
            site.parent / "next",
            base=BASE,
            first=FIRST,
            now=PUBLISHED,
            pages=[{"total_count": 2, "workflow_runs": [run]}],
            read_ci=None,
            read_staging=None,
        )
    assert not batch.calls


def test_ci_failure_preserves_healthy_release_and_reports_failure(batch):
    run = batch.ci(11)
    batch.pending[sources.source(run)] = lambda: ([], [])
    site, result = batch(None, run, batch.release())
    assert result.unresolved == (sources.source(run),)
    assert (site / REPORT / "index.html").is_file()
    assert not (site / "orders").exists()
    assert (
        read(site / receipts.receipt_path("smoke"))["attempts"][0]["status"]
        == "UNRESOLVED"
    )


def test_stale_zip_discarded_and_fresh_rehearsal_is_complete(
    batch, tmp_path, monkeypatch
):
    """A moving Pages branch discards the temporary ZIP before it becomes visible."""
    run = batch.release()
    metadata = tmp_path / "input.json"
    central.builder._write(metadata, {"run": run})
    monkeypatch.setattr(central.builder, "REPORTS", tmp_path / "reports")
    monkeypatch.setattr(preview, "SNAPSHOT", metadata)
    monkeypatch.setattr(preview, "snapshot", lambda commit, folder: folder.mkdir())
    monkeypatch.setattr(
        preview, "read_snapshot", lambda expected, *args: batch.pending[expected]()
    )
    commits = iter((BASE, "a" * 40, "a" * 40, "a" * 40))
    monkeypatch.setattr(preview, "pages_base", lambda: next(commits))
    with pytest.raises(HistoryError, match="disabled"):
        preview.preview(tmp_path, publish=True)
    with pytest.raises(HistoryError, match="regenerate"):
        preview.preview(tmp_path)
    assert not list(central.builder.REPORTS.rglob("*.zip"))
    archive, result = preview.preview(tmp_path, publish=False)
    assert result.base == "a" * 40
    with ZipFile(archive) as site:
        names = set(site.namelist())
        assert {
            "index.html",
            "style.css",
            "staging/release/index.html",
            STAGING.as_posix(),
            CHECKPOINT.as_posix(),
        } <= names
        assert not any(
            n.endswith((".zip", "-result.json", "safe-status.json")) for n in names
        )
        site.extractall(tmp_path / "extracted")
    result.check(tmp_path / "extracted", "a" * 40)


def test_invalid_final_site_blocks_handoff(batch, monkeypatch, tmp_path):
    render = central.builder.update_site

    def unsafe(site, *args):
        render(site, *args)
        (site / REPORT / "private.zip").touch()

    monkeypatch.setattr(central.builder, "update_site", unsafe)
    with pytest.raises(HistoryError, match="unexpected Staging file"):
        batch(None, batch.release())
    assert not (tmp_path / "result-0").exists()


def test_expired_replay_source_keeps_previous_site(batch):
    run = batch.release(12)
    previous, _ = batch(None, run)

    def unavailable():
        raise VerificationError("expired or unavailable artifact")

    batch.pending[sources.source(run)] = unavailable
    site, result = batch(previous, batch.release(11))
    assert result.unresolved[0].number == 11
    assert read(site / STAGING)["attempts"][0]["reason"] == "REPLAY_UNAVAILABLE"
    assert snapshot(site / REPORT) == snapshot(previous / REPORT)
