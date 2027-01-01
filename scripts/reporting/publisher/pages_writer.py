"""Verify the prepared site against a fresh Pages checkout before a single push.

The writer gets no raw archives, approval records or executable code from
the read job. A matching transport hash alone does not authorize an edit.
"""

from datetime import datetime
from hashlib import sha256
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from scripts.reporting.allure import build_staging_history as builder
from scripts.reporting.allure.staging_history import require
from scripts.reporting.portal import generate_portal as portal
from scripts.reporting.preview import hosted_publisher as hosted
from scripts.reporting.publisher import github_sources as github
from scripts.reporting.publisher import publication_receipts as receipts
from scripts.reporting.publisher import publisher_site as central
from scripts.reporting.publisher import publish_reports as ci
from scripts.reporting.publisher.publisher_sources import Source

# Static assets from the pinned Allure 2.29.0 distribution. Recheck these
# against a clean render when upgrading. Only the generated UUID varies.
ASSETS = {
    "index.html": "e0275bd9940521328f553f0a6bd7249e4b4b48519edb275316225fb440ca5945",
    "app.js": "b522479fda4955117ac3c5db051128b47c6e554d930d6dc73cdecfcd2cef6a62",
    "styles.css": "facc123cd6f01818945f182b69844f90bc6f3bab2bc6f7dc0d5a9defda1982dc",
    "favicon.ico": "4ad711c50b7f12a981f768129681062503812b6d09b81f5f77a76a159b7d2030",
    "export/mail.html": "75e9f8b5e54a24efec6ef438c153c771d8821d16a6115d7ecda90f777aaf7b14",
    **{f"plugin/{name}": digest for name, digest in receipts.PLUGINS.items()},
}


def check_assets(site):
    """Allow only known report files and inert CI attachments in the public tree."""
    require((site / ".nojekyll").read_bytes() == b"", "invalid Pages marker")
    for suite in receipts.SUITES:
        for target in receipts.targets(suite):
            root = site / target
            for path in root.rglob("*"):
                if not path.is_file():
                    continue
                name = path.relative_to(root).as_posix()
                if name in ASSETS:
                    data = path.read_bytes()
                    if name == "index.html":
                        data = re.sub(
                            rb"('reportUuid': ')[a-f0-9-]{36}'",
                            rb"\1'",
                            data.replace(b"\r\n", b"\n"),
                        )
                    require(
                        sha256(data).hexdigest() == ASSETS[name],
                        "unexpected Allure asset",
                    )
                else:
                    require(
                        name in receipts.STAGING_FILES
                        or re.fullmatch(r"data/test-cases/[a-f0-9]{1,16}\.json", name)
                        or (
                            suite != "staging"
                            and re.fullmatch(
                                r"data/attachments/[a-f0-9]{1,16}\.(txt|json|png|jpe?g|webp)",
                                name,
                            )
                        ),
                        "unexpected report file",
                    )


def _check_staging(previous, site, updates):
    """Verify new release coordinates and keep partial attempts metadata-only."""
    points, latest, _, _ = builder.load_site(site)
    records = {Source.from_release(r): r for r in [*points, latest]}
    for item, status in updates.items():
        metadata = github.staging_metadata(item)
        # Multiple partial attempts in one batch leave only the latest in the ledger.
        record = records.get(item)
        if record is None:
            require(
                status == "PARTIAL" and metadata["export"] == "PARTIAL",
                "missing release record",
            )
        else:
            require(
                all(record[k] == v for k, v in metadata.items()),
                "Staging evidence mismatch",
            )
    if "APPLIED" not in updates.values() and (previous / "staging").exists():
        for root in ("staging", "publication-state/staging"):
            require(
                receipts.tree_hash(
                    previous / root, exclude={"release/publication.json"}
                )
                == receipts.tree_hash(
                    site / root, exclude={"release/publication.json"}
                ),
                "partial changed report",
            )


def _check_updates(previous, site, first, before, after, pages):
    """Forbid lost receipts, changed identities and updates outside current sources."""
    eligible = set(central._pending(pages, first, before))
    applied = {}
    releases = {}
    for suite, rows in after.items():
        by_source = {Source(**row["source"]): row for row in rows}
        for old in before[suite]:
            item = Source(**old["source"])
            require(item in by_source, "lost receipt")
            if old["status"] != "UNRESOLVED":
                require(old == by_source[item], "rewritten receipt")
        for item, row in by_source.items():
            if row in before[suite]:
                continue
            require(item in eligible, "unverified source")
            if suite == "staging" and row["status"] in {"APPLIED", "PARTIAL"}:
                releases[item] = row["status"]
            if suite == "staging" or row["status"] != "APPLIED":
                continue
            # Recheck the immutable CI upload coordinates without downloading ZIPs.
            selected = ci.select_evidence(*github.read_ci(item), suite, item.attempt)
            groups = ci.group_artifacts(selected, suite)
            require(
                sorted(target.as_posix() for target in groups) == row["targets"],
                "CI target mismatch",
            )
            for target, artifacts in groups.items():
                ledger = builder._read(site / receipts.STATE / target / "runs.json")
                require(
                    any(
                        r["run_number"] == item.number and r["artifacts"] == artifacts
                        for r in ledger["runs"]
                    ),
                    "CI evidence mismatch",
                )
            applied[str(item.run_id)] = item

    if releases:
        _check_staging(previous, site, releases)
    changes = hosted.changed_paths(previous, site, before, after)
    if "index.html" in changes or "build.json" in changes:
        build = builder._read(site / "build.json")
        item = applied.get(build["source_run_id"])
        require(
            build.keys()
            == {
                "framework",
                "workflow",
                "commit",
                "source_run_id",
                "run_number",
                "source_attempt",
                "published_at",
                "reports",
            }
            and build["framework"] == "TestEcommerceAPI"
            and build["workflow"] == "Deploy GitHub Pages 🚀"
            and item
            and build["commit"] == item.commit
            and build["run_number"] == item.number
            and build["source_attempt"] == item.attempt
            and build["reports"]
            and set(build["reports"]) <= receipts.targets(item.suite),
            "unexpected portal source",
        )
        published = datetime.fromisoformat(build["published_at"])
        require(
            published.tzinfo
            and (site / "index.html").read_text("utf-8")
            == portal.build_html(site, published),
            "unexpected portal HTML",
        )


def publish(checkout, site, first, base, site_sha256):
    """Return the pushed commit or None for identical bytes. Never retry a stale site."""
    require(
        re.fullmatch("[a-f0-9]{40}", base)
        and re.fullmatch("[a-f0-9]{64}", site_sha256),
        "invalid handoff",
    )
    handoff = central.Handoff(base, site_sha256, ())
    with TemporaryDirectory() as work:
        previous = Path(work) / "base"
        revision = hosted.snapshot(checkout, previous)
        handoff.check(site, revision)
        after = receipts.validate(site, first)
        check_assets(site)
        pages = github.inventory(first)
        before, _ = hosted.load_base(previous, first, pages)
        _check_updates(previous, site, first, before, after, pages)
        handoff.check(site, github.current_base())
    return _push(checkout, site, base)


def _push(checkout, site, base):
    """Use the trusted clone's index and remote, with only validated site files staged."""

    def git(*args):
        return subprocess.check_output(
            [
                "git",
                "-C",
                checkout,
                "-c",
                "core.autocrlf=false",
                "--work-tree=" + str(site.resolve()),
                *args,
            ],
            text=True,
            stderr=subprocess.PIPE,
            timeout=180,
        ).strip()

    require(git("rev-parse", "HEAD") == base, "stale Pages base")
    git("add", "--all", "--force")
    if git("write-tree") == git("rev-parse", "HEAD^{tree}"):
        return None
    git(
        "-c",
        "user.name=github-actions[bot]",
        "-c",
        "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit",
        "-m",
        "Publish QA reports and publication receipts",
    )
    # The only parent is the reviewed base. If another writer advanced the
    # branch, Git refuses this fast-forward and the next scan must rebuild.
    git(
        "-c",
        "credential.helper=",
        "-c",
        "credential.helper=!gh auth git-credential",
        "push",
        "origin",
        "HEAD:refs/heads/gh-pages",
    )
    return git("rev-parse", "HEAD")
