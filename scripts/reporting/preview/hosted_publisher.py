"""Prepare and compare Pages snapshots for preview and controlled publication."""

from datetime import UTC, datetime
from pathlib import Path
import re
import shutil
import subprocess

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import require
from scripts.reporting.portal import generate_portal as portal
from scripts.reporting.publisher import ci_migration, github_sources as github
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_site as central
from scripts.reporting.publisher import publisher_sources as sources


def snapshot(checkout, destination):
    """Leave the Pages Git directory and its credentials out of the preview."""
    revision = subprocess.check_output(
        ["git", "-C", checkout, "rev-parse", "--verify", "HEAD"], text=True
    ).strip()
    require(
        re.fullmatch("[0-9a-f]{40}", revision) and revision == github.current_base(),
        "stale Pages base",
    )
    shutil.copytree(
        checkout,
        destination,
        symlinks=True,
        ignore=lambda path, names: {".git"} if Path(path) == checkout else set(),
    )
    builder._check_tree(destination)
    require((destination / ".nojekyll").is_file(), "missing Pages marker")
    return revision


def load_base(previous, first, pages):
    """Reconstruct the initial CI receipts independently in each job."""
    if not (previous / receipts.ROLLOUT).exists():
        items = sources.reconcile(pages, first, {})
        return ci_migration.seed(previous, first, items, github.get), True
    return receipts.validate(previous, first), False


def scan(work, checkout, first, requested):
    """Do the read-only inventory and overlap check before installing Allure."""
    pages = github.inventory(first, requested)
    if not pages:
        return False
    previous = work / "previous"
    base = snapshot(checkout, previous)
    state, legacy = load_base(previous, first, pages)
    pending = list(central._pending(pages, first, state))
    compare = legacy and any(state.values())
    if not (pending or compare or central._unresolved(state)):
        return False
    # Keep a small, private inventory. Do not retain commit messages or event payloads.
    rows = []
    for run in pages[0]["workflow_runs"]:
        row = {
            key: run[key]
            for key in (
                "path",
                "name",
                "workflow_id",
                "id",
                "run_number",
                "run_attempt",
                "event",
                "head_sha",
                "head_branch",
                "status",
                "conclusion",
            )
        }
        for repo in ("repository", "head_repository"):
            row[repo] = {key: run[repo][key] for key in ("id", "full_name")}
        rows.append(row)
    builder._write(
        work / "plan.json",
        dict(
            base=base,
            legacy=legacy,
            compare=compare,
            total_count=len(rows),
            workflow_runs=rows,
            snapshot=receipts.tree_hash(previous),
        ),
    )
    return True


def changed_paths(previous, site, before, after):
    """Reject edits outside the applied report roots and their corresponding state."""
    changed = set()
    for suite in sorted(before):
        allowed = {
            target
            for row in after[suite]
            if row not in before[suite]
            for target in row["targets"]
        }
        path = receipts.receipt_path(suite)
        if (previous / path).read_bytes() != (site / path).read_bytes():
            require(before[suite] != after[suite], "unexpected receipt change")
            changed.add(path.as_posix())
        for target in receipts.targets(suite):
            for folder in (target, f"publication-state/{target}"):
                if receipts.tree_hash(previous / folder) != receipts.tree_hash(
                    site / folder
                ):
                    require(target in allowed, "unrelated report changed")
                    changed.add(folder + "/")
    ci_update = any(
        row["status"] == "APPLIED" and row not in before[s]
        for s in before
        if s != "staging"
        for row in after[s]
    )
    # Both jobs must reproduce the shared files, even when an old homepage
    # was silently carried forward instead of advertising the new attempt.
    refresh = ci_update or before["staging"] != after["staging"]
    if refresh:
        require(
            (site / "style.css").read_bytes() == portal.STYLESHEET.read_bytes(),
            "unexpected portal stylesheet",
        )
        require(
            (site / "index.html").read_bytes()
            == portal.build_html(site, portal.ci_build_time(site)).encode("utf-8"),
            "unexpected portal HTML",
        )
    for filename in receipts.ROOT_FILES | {receipts.ROLLOUT.as_posix()}:
        a, b = previous / filename, site / filename
        if a.read_bytes() != b.read_bytes():
            require(
                (refresh and filename in {"index.html", "style.css"})
                or (ci_update and filename == "build.json"),
                "unexpected root change",
            )
            changed.add(filename)
    return sorted(changed)


def prepare(work, first, *, progress=lambda phase: None):
    """Validate the entire handoff before exposing its fixed directory for upload."""
    progress("the Pages base and validated receipt snapshot")
    plan = builder._read(work / "plan.json")
    previous, site = work / "previous", work / "site"
    require(receipts.tree_hash(previous) == plan["snapshot"], "changed preview input")
    require(github.current_base() == plan["base"], "stale Pages base")
    before = receipts.validate(previous, first)
    progress("the pinned Allure CLI")
    builder._check_cli()
    current = sources.reconcile([plan], first, {})
    if plan["compare"]:
        progress("retained CI reports against their Actions uploads")
    checked, unavailable = (
        ci_migration.parity(previous, before, set(current), github.read_ci)
        if plan["compare"]
        else (0, 0)
    )
    progress("eligible sources and generated reports")
    result = central.stage_batch(
        previous,
        site,
        base=plan["base"],
        pages=[plan],
        first=first,
        read_ci=github.read_ci,
        read_staging=github.read_staging,
        now=datetime.now(UTC),
    )
    if result is None:
        # A migration-only preview includes the proposed receipts for inspection.
        require(plan["compare"] and (checked or unavailable), "empty handoff")
        shutil.copytree(previous, site)
        result = central.Handoff(plan["base"], plan["snapshot"], ())
    progress("site isolation, final source attempts and Pages revision")
    after = receipts.validate(site, first)
    changed = changed_paths(previous, site, before, after)
    if plan["legacy"]:
        changed.extend([receipts.ROLLOUT.as_posix(), "publication-state/receipts/"])
    for item in current:
        if item not in result.unresolved and item not in result.expired:
            github.check_current(item)
    result.check(site, github.current_base())
    return result, checked, unavailable, changed
