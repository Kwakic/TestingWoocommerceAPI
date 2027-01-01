"""Read-only publication planning and Staging source verification.

Take run/job/artifact metadata from GitHub's repository-scoped REST endpoints.
Never trust metadata inside a downloaded artifact to choose a workflow, path,
attempt or download URL. These functions have no Git or Pages write capability.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re
from typing import Callable

from scripts.staging.allure_export import REPOSITORY
from scripts.reporting.verification.verify_staging_artifacts import (
    VerifiedBundle,
    VerificationError,
    verify_archives,
)

# Bind this privileged producer to the existing repository and workflow.
# Re-creating either requires review before accepting a new numeric identity.
REPOSITORY_ID = 1162479178
CD_WORKFLOW_ID = 457007566
CD_PATH = ".github/workflows/continuous-delivery.yml"
# Preserve the existing operational producer policy. Manual entity tests and
# PR validation have separate workflow paths and never enter this inventory.
PRODUCERS = {
    f".github/workflows/{suite}.yml": (suite, {event, "workflow_dispatch"})
    for suite, event in (
        ("smoke", "push"),
        ("integration", "push"),
        ("ui", "push"),
        ("regression", "schedule"),
        ("performance", "schedule"),
    )
}
PRODUCERS[CD_PATH] = ("staging", {"push"})


def _require(condition, reason):
    if not condition:
        raise VerificationError(reason)


class ExpiredArtifact(VerificationError):
    """Only an explicit Actions expiry flag is terminal for this attempt."""


def _positive(value):
    return type(value) is int and value > 0


@dataclass(frozen=True)
class Source:
    """Immutable run coordinates to compare again after queueing or downloading."""

    suite: str
    run_id: int
    number: int
    attempt: int
    commit: str
    conclusion: str

    @classmethod
    def from_release(cls, record):
        """Recover the expected source for a verified Staging ledger point."""
        return cls(
            "staging",
            int(record["run_id"]),
            record["run_number"],
            int(record["attempt"]),
            record["commit"],
            "success" if record["release"] == "PASS" else "failure",
        )


def source(run: dict) -> Source | None:
    """Recognize completed main-branch producers, including failed test runs.

    Return None for expected exclusions such as PRs and cancellations. A
    malformed eligible source must surface as an error rather than disappear.
    """
    producer = PRODUCERS.get(run.get("path"))
    if (
        not producer
        or run.get("event") not in producer[1]
        or run.get("head_branch") != "main"
    ):
        return None
    if run.get("status") != "completed" or run.get("conclusion") == "cancelled":
        return None
    for key in ("repository", "head_repository"):
        repo = run.get(key) or {}
        _require(
            repo.get("full_name") == REPOSITORY and repo.get("id") == REPOSITORY_ID,
            "source repository",
        )
    if run["path"] == CD_PATH:
        _require(
            run.get("name") == "Build WooCommerce candidate"
            and run.get("workflow_id") == CD_WORKFLOW_ID,
            "delivery workflow",
        )
    conclusion = run.get("conclusion")
    _require(conclusion in ("success", "failure", "timed_out"), "unexpected conclusion")
    _require(
        all(_positive(run.get(key)) for key in ("id", "run_number", "run_attempt"))
        and re.fullmatch("[a-f0-9]{40}", run.get("head_sha") or ""),
        "run coordinates",
    )
    return Source(
        producer[0],
        run["id"],
        run["run_number"],
        run["run_attempt"],
        run["head_sha"],
        # A timeout still needs verified failure evidence to enter history.
        "failure" if conclusion == "timed_out" else conclusion,
    )


def _inventory(pages, field):
    """Reject partial or unstable REST pagination before selecting any inputs."""
    seen = set()
    total = None
    rows = []
    for page in pages:
        if total is None:
            total = page["total_count"]
        _require(
            type(total) is int and total == page["total_count"], "changing inventory"
        )
        for row in page[field]:
            _require(
                _positive(row["id"]) and row["id"] not in seen, "overlapping inventory"
            )
            seen.add(row["id"])
            rows.append(row)
    _require(total == len(seen), "incomplete inventory")
    return rows


def reconcile(
    pages, first_numbers: dict[str, int], recorded: dict[int, int]
) -> list[Source]:
    """Plan all unaccounted attempts from a complete, paginated run inventory.

    first_numbers sets each producer's inclusive cutover. recorded maps run
    IDs to the latest handled attempt from durable state. Never advance it
    for previews, failed writes or by assuming all smaller numbers arrived.
    """
    _require(
        first_numbers
        and all(_positive(n) for n in first_numbers.values())
        and first_numbers.keys() <= {p[0] for p in PRODUCERS.values()},
        "cutover",
    )
    _require(
        all(_positive(k) and _positive(v) for k, v in recorded.items()),
        "publication receipts",
    )
    pending = {}
    for run in _inventory(pages, "workflow_runs"):
        item = source(run)
        if (
            not item
            or item.suite not in first_numbers
            or item.number < first_numbers[item.suite]
        ):
            continue
        key = (item.suite, item.number)
        _require(key not in pending, "conflicting workflow number")
        pending[key] = item
    return [
        item
        for _, item in sorted(pending.items())
        if recorded.get(item.run_id, 0) < item.attempt
    ]


def _one(items, reason):
    matches = list(items)
    _require(len(matches) == 1, reason)
    return matches[0]


def _step(job, name, conclusion="success"):
    step = _one((s for s in job["steps"] if s["name"] == name), "required step")
    _require(step["conclusion"] == conclusion, "step outcome")
    return step


def _jobs(item, jobs):
    """Only candidate publication may be reused from an earlier attempt."""
    candidates = []
    current = {}
    seen = set()
    for job in jobs:
        attempt = job["run_attempt"]
        _require(
            _positive(job["id"])
            and job["id"] not in seen
            and job["run_id"] == item.run_id
            and job["head_sha"] == item.commit
            and _positive(attempt)
            and attempt <= item.attempt
            and job["status"] == "completed",
            "job provenance",
        )
        seen.add(job["id"])
        if job["name"] == "candidate":
            candidates.append(job)
        if attempt == item.attempt:
            _require(job["name"] not in current, "duplicate job")
            current[job["name"]] = job
    _require(candidates, "missing candidate job")
    latest = max(j["run_attempt"] for j in candidates)
    candidate = _one(
        (j for j in candidates if j["run_attempt"] == latest), "ambiguous candidate"
    )
    staging = current.get("Deploy temporary Staging")
    reporting = current.get("Staging reporting")
    _require(
        candidate["conclusion"] == "success"
        and staging
        and reporting
        and (
            staging["conclusion"] == item.conclusion
            or (item.conclusion == "failure" and staging["conclusion"] == "timed_out")
        )
        and reporting["conclusion"] == "success",
        "required job outcome",
    )
    _step(candidate, "Publish verified candidate")
    _step(staging, "Deploy, verify and clean up Staging", item.conclusion)
    # continue-on-error can mask approval or upload failures. The separate
    # reporting job checks original step outcomes and the uploaded ID.
    _step(staging, "Recheck Staging Allure approval")
    _step(reporting, "Verify Staging reporting outcome")
    return latest, {
        "candidate": _step(candidate, "Save candidate manifest"),
        "evidence": _step(staging, "Save Staging release evidence"),
        "allure": _step(staging, "Save approved Staging Allure results"),
    }


def _select(item, jobs, artifacts):
    attempt, uploads = _jobs(item, jobs)
    suffix = f"{item.commit}-{item.run_id}-{item.attempt}"
    names = {
        "candidate": {f"woocommerce-candidate-{item.commit}-{attempt}"},
        "evidence": {f"staging-evidence-{suffix}"},
        "allure": {f"staging-allure-{label}-{suffix}" for label in ("OK", "PARTIAL")},
    }
    ids = set()
    selected = {}
    for kind, allowed in names.items():
        artifact = _one(
            (a for a in artifacts if a["name"] in allowed),
            "missing or ambiguous artifact",
        )
        origin = artifact["workflow_run"]
        _require(
            origin["id"] == item.run_id
            and origin["head_sha"] == item.commit
            and origin["head_branch"] == "main"
            and origin["head_repository_id"]
            == origin["repository_id"]
            == REPOSITORY_ID,
            "artifact provenance",
        )
        _require(type(artifact.get("expired")) is bool, "missing expiry status")
        _require(_positive(artifact["id"]) and artifact["id"] not in ids, "artifact ID")
        ids.add(artifact["id"])
        _require(
            re.fullmatch("sha256:[0-9a-f]{64}", artifact.get("digest") or ""),
            "artifact digest",
        )
        upload = uploads[kind]
        start, created, end = [
            datetime.fromisoformat(value)
            for value in (
                upload["started_at"],
                artifact["created_at"],
                upload["completed_at"],
            )
        ]
        _require(start.tzinfo and start <= created <= end, "upload interval")
        selected[kind] = artifact
    # A missing or ambiguous attempt must stay retryable. Only mark an
    # expiry terminal once all three uploads belong to the selected jobs.
    if any(artifact["expired"] for artifact in selected.values()):
        raise ExpiredArtifact("expired or unavailable artifact")
    return selected, {
        "commit": item.commit,
        "run_number": item.number,
        "run_id": str(item.run_id),
        "attempt": str(item.attempt),
        "candidate_attempt": str(attempt),
        "release": "PASS" if item.conclusion == "success" else "FAIL",
        "export": selected["allure"]["name"].split("-")[2],
        "sha256": {k: a["digest"].removeprefix("sha256:") for k, a in selected.items()},
    }


def verify_staging(
    expected: Source,
    run: dict,
    jobs: list,
    artifacts: list,
    download: Callable[[int], Path],
) -> VerifiedBundle:
    """Resolve the current attempt, then request only the three selected IDs.

    The caller supplies complete job and artifact inventories from the same
    run and a read-only ID downloader. Downloads may be disposed after return.
    No untrusted artifact name is passed to the downloader.
    """
    try:
        _require(
            expected and expected.suite == "staging" and source(run) == expected,
            "stale or ineligible source",
        )
        selected, record = _select(expected, jobs, artifacts)
        paths = {kind: download(a["id"]) for kind, a in selected.items()}
        return verify_archives(record, paths, from_actions=True)
    except VerificationError:
        raise
    except Exception:
        raise VerificationError("source inventory or download") from None


def run_inventory(item, get_pages):
    """List complete job and artifact inventories for one run across all attempts."""
    endpoint = f"actions/runs/{item.run_id}"
    jobs = _inventory(get_pages(f"{endpoint}/jobs?filter=all&per_page=100"), "jobs")
    uploads = _inventory(get_pages(f"{endpoint}/artifacts?per_page=100"), "artifacts")
    return jobs, uploads


def read_staging_run(expected: Source, get_run, get_pages, download) -> VerifiedBundle:
    """Read fresh REST data before and after the three ID-based downloads.

    The read job supplies repository-scoped GET functions. get_pages returns
    the complete sequence of API pages, including total_count on each page.
    Never reuse the triggering event as the authoritative current attempt.
    """
    _require(
        expected.suite == "staging" and _positive(expected.run_id), "delivery source"
    )
    endpoint = f"actions/runs/{expected.run_id}"
    try:
        run = get_run(endpoint)
        _require(source(run) == expected, "superseded attempt")
        jobs, artifacts = run_inventory(expected, get_pages)
        result = verify_staging(expected, run, jobs, artifacts, download)
        _require(source(get_run(endpoint)) == expected, "superseded attempt")
        return result
    except VerificationError:
        raise
    except Exception:
        raise VerificationError("source API") from None
