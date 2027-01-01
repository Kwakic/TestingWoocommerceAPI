"""Repository-scoped GitHub reads for the combined report publisher."""

import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from scripts.reporting.allure.allure_results import gh_api
from scripts.reporting.allure.staging_history import require
from scripts.reporting.publisher import publisher_sources as sources
from scripts.reporting.verification.verify_staging_artifacts import MAX_BYTES

# Do not discover producers by a display name supplied in an event.
WORKFLOWS = {
    "smoke": 273393230,
    "integration": 274193297,
    "ui": 353354739,
    "regression": 273393226,
    "performance": 273393222,
    "staging": sources.CD_WORKFLOW_ID,
}


def get(endpoint):
    """Fetch metadata without exposing raw Actions responses in logs."""
    return json.loads(gh_api(endpoint, capture_output=True, timeout=60).stdout)


def pages(endpoint):
    """Follow Link headers. The inventory reader also checks total_count and unique IDs."""
    result = subprocess.run(
        [
            "gh",
            "api",
            "--paginate",
            "--slurp",
            f"repos/{sources.REPOSITORY}/{endpoint}",
        ],
        check=True,
        capture_output=True,
        timeout=180,
    )
    return json.loads(result.stdout)


def current_base():
    """Return the commit accepted by the remote Pages ref, independent of the checkout."""
    ref = get("git/ref/heads/gh-pages")
    require(ref["ref"] == "refs/heads/gh-pages" and ref["object"]["type"] == "commit")
    return ref["object"]["sha"]


def inventory(first, requested=""):
    """Read all six inventories, even when only one producer woke the publisher.

    A dispatch ID is a required member of the scan, never a way to narrow it
    or to bypass the reviewed boundary. Cancelled releases are neutral.
    """
    required = None
    if requested:
        require(re.fullmatch("[1-9][0-9]{0,18}", requested), "invalid dispatch ID")
        run = get(f"actions/runs/{requested}")
        require(run["id"] == int(requested) and run["path"] in sources.PRODUCERS)
        suite = sources.PRODUCERS[run["path"]][0]
        require(run["workflow_id"] == WORKFLOWS[suite], "unexpected workflow")
        # Apply the same origin and workflow guards even to neutral cancellations.
        cancelled = run["conclusion"] == "cancelled"
        required = sources.source(run | {"conclusion": "failure"} if cancelled else run)
        require(required and required.number >= first[suite], "ineligible source")
        if cancelled:
            return []
    runs = []
    for path, (suite, events) in sources.PRODUCERS.items():
        workflow = WORKFLOWS[suite]
        endpoint = f"actions/workflows/{workflow}/runs?branch=main&per_page=100"
        for run in sources._inventory(pages(endpoint), "workflow_runs"):
            if run["run_number"] < first[suite] or run["event"] not in events:
                continue
            require(run["workflow_id"] == workflow and run["path"] == path)
            if sources.source(run):
                runs.append(run)
    result = [{"total_count": len(runs), "workflow_runs": runs}]
    planned = sources.reconcile(result, first, {})
    require(not required or required in planned, "dispatch superseded or missing")
    return result if planned else []


def check_current(item):
    """Reject a superseded attempt rather than mixing two observations."""
    run = get(f"actions/runs/{item.run_id}")
    require(
        run["workflow_id"] == WORKFLOWS[item.suite] and sources.source(run) == item,
        "source changed",
    )


def read_ci(item):
    """Supply the same report inventory shape as the operational publisher."""
    check_current(item)
    jobs, uploads = sources.run_inventory(item, pages)
    require(
        all(
            j["run_id"] == item.run_id
            and j["head_sha"] == item.commit
            and 0 < j["run_attempt"] <= item.attempt
            for j in jobs
        ),
        "job identity",
    )
    artifacts = []
    for raw in uploads:
        name = raw["name"]
        if not (name.endswith("-allure-results") or name.startswith("report-")):
            continue
        origin = raw["workflow_run"]
        require(
            origin["id"] == item.run_id
            and origin["head_sha"] == item.commit
            and origin["head_branch"] == "main"
            and origin["repository_id"]
            == origin["head_repository_id"]
            == sources.REPOSITORY_ID
            and type(raw["expired"]) is bool,
            "artifact identity",
        )
        if name.endswith("-allure-results"):
            require(
                re.fullmatch("sha256:[a-f0-9]{64}", raw["digest"]), "artifact digest"
            )
        artifacts.append(
            {k: raw[k] for k in ("name", "id", "digest", "created_at", "expired")}
        )
    check_current(item)
    return artifacts, jobs


def staging_metadata(item):
    """Recheck the three upload digests without bringing any ZIP into the writer."""
    check_current(item)
    jobs, uploads = sources.run_inventory(item, pages)
    _, record = sources._select(item, jobs, uploads)
    check_current(item)
    return record


def read_staging(item):
    """Dispose of private ZIPs immediately after verification, including on failure."""
    with TemporaryDirectory() as directory:

        def download(artifact_id):
            archive = Path(directory) / f"{artifact_id}.zip"
            with archive.open("xb") as stream:
                gh_api(
                    f"actions/artifacts/{artifact_id}/zip",
                    stdout=stream,
                    stderr=subprocess.PIPE,
                    timeout=120,
                )
            require(archive.stat().st_size <= MAX_BYTES, "oversized artifact")
            return archive

        return sources.read_staging_run(item, get, pages, download)
