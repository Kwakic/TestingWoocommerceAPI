"""Assemble a complete Pages tree without a Git writer or workflow credentials.

The inventory, not the event that woke the publisher, determines the work.
The caller supplies read-only adapters. A completed stage is provisional until
the writer commits the entire tree, including its receipts, in one revision.
"""

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import BadZipFile

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.portal import generate_portal as portal
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publish_reports as ci
from scripts.reporting.publisher.publisher_sources import (
    Source,
    reconcile,
    ExpiredArtifact,
)
from scripts.reporting.publisher.source_attempts import ExpiredUpload
from scripts.reporting.allure.staging_history import HistoryError, require
from scripts.reporting.verification.verify_staging_artifacts import VerificationError


@dataclass(frozen=True)
class Handoff:
    """Transport these values independently of the files handed to the writer."""

    base: str
    site_sha256: str
    unresolved: tuple[Source, ...]
    expired: tuple[Source, ...] = ()

    @property
    def exit_code(self) -> int:
        """Report unresolved sources after delivery of any safe independent updates."""
        return int(bool(self.unresolved or self.expired))

    def check(self, site, current_base):
        """Refuse the entire preview if Pages advanced or any file changed."""
        require(self.base == current_base, "stale Pages base, regenerate")
        builder._check_tree(site)
        require(receipts.tree_hash(site) == self.site_sha256, "site changed")


def _identity(item, ids, numbers):
    identity = item.suite, item.number, item.commit
    require(ids.setdefault(item.run_id, identity) == identity, "conflicting run ID")
    key = item.suite, item.number
    require(numbers.setdefault(key, item.run_id) == item.run_id, "conflicting number")


def _pending(pages, first, state):
    ids, numbers, handled, attempts = {}, {}, {}, {}
    for rows in state.values():
        for row in rows:
            item = Source(**row["source"])
            _identity(item, ids, numbers)
            attempts[item.run_id, item.attempt] = item
            if row["status"] != "UNRESOLVED":
                handled[item.run_id] = item.attempt
    # Compare identities even for duplicates. Filtering solely by run ID
    # would hide a conflicting commit or a changed conclusion.
    for item in reconcile(pages, first, {}):
        _identity(item, ids, numbers)
        require(
            attempts.get((item.run_id, item.attempt), item) == item, "source changed"
        )
        if item.attempt > handled.get(item.run_id, 0):
            yield item


def _stage_ci(previous, candidate, item, read_ci, now):
    """Reuse CI selection and replay. The combined index needs the final receipts."""
    artifacts, jobs = read_ci(item)
    selected = ci.select_evidence(artifacts, jobs, item.suite, item.attempt)
    groups = ci.group_artifacts(selected, item.suite)
    ci.publish_reports(
        previous,
        candidate,
        selected,
        item.suite,
        str(item.run_id),
        item.number,
        item.commit,
        now,
        item.attempt,
        render_portal=False,
    )
    # A matrix may have changed only some producers on a retry. Require
    # every target to reflect the selected job attempt, even on a no-op.
    for target, inputs in groups.items():
        root = candidate if candidate.exists() else previous
        ledger = builder._read(root / receipts.STATE / target / "runs.json")
        require(
            any(
                r["source_run_id"] == str(item.run_id)
                and r["run_number"] == item.number
                and r["commit"] == item.commit
                and r.get("source_attempt", 1)
                == max(a["source_attempt"] for a in inputs)
                for r in ledger["runs"]
            ),
            "outside replay checkpoint",
        )
    return "APPLIED", sorted(target.as_posix() for target in groups)


def _stage_release(previous, candidate, item, read_staging, scratch):
    """Use one verified bundle per source, including the point after a late insert."""

    def read(expected):
        bundle = read_staging(expected)
        record = bundle.record
        require(
            Source.from_release(record) == expected
            and bundle.complete is record["complete"],
            "source mismatch",
        )
        return bundle

    def replay(prior):
        try:
            return read(Source.from_release(prior))
        except (OSError, ValueError):
            raise HistoryError("replay unavailable") from None

    bundle = read(item)
    shutil.copytree(previous, candidate)
    builder.update_site(candidate, bundle, replay, scratch)
    return ("APPLIED" if bundle.complete else "PARTIAL"), ["staging/release"]


def _reason(error):
    # Never copy arbitrary exception text, URLs or filenames into a public ledger.
    if isinstance(error, VerificationError):
        return receipts.SOURCE_ERRORS.get(str(error), "INVALID_SOURCE")
    if isinstance(error, HistoryError) and str(error) in {
        "outside replay checkpoint",
        "older point replacement blocked",
        "replay unavailable",
        "replay source mismatch",
        "stale partial attempt",
        "stale attempt",
    }:
        return "REPLAY_UNAVAILABLE"
    if isinstance(error, (HistoryError, OSError, subprocess.SubprocessError)):
        return "GENERATION_FAILED"
    return "INVALID_SOURCE"


def _attempt(site, item, read_ci, read_staging, now, scratch):
    """Discard failed renderings as a unit, including any earlier matrix outputs."""
    candidate = scratch / "next"
    try:
        if item.suite == "staging":
            status, targets = _stage_release(
                site, candidate, item, read_staging, scratch
            )
        else:
            status, targets = _stage_ci(site, candidate, item, read_ci, now)
    except (
        OSError,
        ValueError,
        RuntimeError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        BadZipFile,
        subprocess.SubprocessError,
    ) as error:
        expired = isinstance(error, (ExpiredArtifact, ExpiredUpload))
        return {
            "source": asdict(item),
            "status": "ABANDONED_EXPIRED" if expired else "UNRESOLVED",
            "targets": [],
            "reason": "EXPIRED" if expired else _reason(error),
        }
    if candidate.exists():
        # Swapping disposable trees is outside the error handler. Filesystem
        # failures here must abort the batch, never promote a partial copy.
        site.rename(scratch / "old")
        candidate.rename(site)
    return {
        "source": asdict(item),
        "status": status,
        "targets": targets,
        "reason": None,
    }


def _unresolved(state):
    latest = {}
    for rows in state.values():
        for row in rows:
            latest[row["source"]["run_id"]] = row
    return tuple(
        Source(**row["source"])
        for _, row in sorted(latest.items())
        if row["status"] == "UNRESOLVED"
    )


def stage_batch(
    previous: Path,
    output: Path,
    *,
    base: str,
    pages,
    first: dict,
    read_ci,
    read_staging,
    now: datetime,
    bootstrap=False
) -> Handoff | None:
    """Stage reconciled sources against a clean, Git-free snapshot at base.

    read_ci(Source) supplies filtered artifact and job inventories.
    read_staging(Source) supplies a verified bundle from read_staging_run.
    Use bootstrap only for the initial CI-only migration. A duplicate batch
    creates no output. A nonempty unresolved list requires a red publisher
    result even when the remaining site is safe to deliver.
    """
    require(re.fullmatch("[0-9a-f]{40}", base) and now.tzinfo, "invalid base or clock")
    builder._plain(output)
    require(
        not output.exists() and not output.resolve().is_relative_to(previous.resolve()),
        "fresh output required",
    )
    state = receipts.validate(previous, first, allow_legacy=bootstrap)
    pending = list(_pending(pages, first, state))
    if not pending and not _unresolved(state):
        return None
    with TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp)
        site = work / "site"
        if previous.exists():
            shutil.copytree(previous, site)
        else:
            site.mkdir()
        if not (site / "index.html").exists():
            ci.write_json(
                site / "build.json", {"framework": "TestEcommerceAPI", "reports": []}
            )
            (site / ".nojekyll").touch()
        initial = not (site / receipts.ROLLOUT).exists()
        if initial:
            (site / receipts.STATE / "receipts").mkdir(parents=True)
            builder._write(site / receipts.ROLLOUT, first)
            for suite in state:
                builder._write(
                    site / receipts.receipt_path(suite),
                    receipts.receipt(site, suite, []),
                )
        expired = []
        refresh = initial
        for item in pending:
            with TemporaryDirectory(dir=work) as scratch:
                row = _attempt(site, item, read_ci, read_staging, now, Path(scratch))
            if row["status"] == "ABANDONED_EXPIRED":
                expired.append(item)
            suite = item.suite
            rows = state[suite]
            if row not in rows and (suite == "staging" or row["status"] == "APPLIED"):
                refresh = True
            rows[:] = [old for old in rows if old["source"] != row["source"]]
            rows.append(row)
            rows.sort(key=lambda r: (r["source"]["number"], r["source"]["attempt"]))
            builder._write(
                site / receipts.receipt_path(suite), receipts.receipt(site, suite, rows)
            )
        # A partial or blocked attempt can change the headline without replacing
        # Allure. Render once after every producer has recorded its outcome.
        if refresh:
            portal.write_portal(site, portal.ci_build_time(site))
        require(receipts.validate(site, first) == state, "unexpected final state")
        handoff = Handoff(
            base, receipts.tree_hash(site), _unresolved(state), tuple(expired)
        )
        site.rename(output)
        return handoff
