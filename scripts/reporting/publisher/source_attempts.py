"""Resolve a run-wide artifact inventory to the test jobs that actually executed."""

import re
from collections import defaultdict
from datetime import datetime


class ExpiredUpload(ValueError):
    """The unique upload for the selected CI job is explicitly expired."""


def producer_name(job, suite):
    """Reusable runner jobs have a distinct leaf name; UI carries its browser in the caller."""
    caller, _, leaf = job["name"].rpartition(" / ")
    leaf = leaf.strip()
    if leaf == f"Shared • {suite}":
        return f"shared-{suite}-allure-results"
    if suite == "ui" and leaf == "Test •":
        match = re.fullmatch(r"Playwright UI Tests \(([\w-]+)\)", caller)
        if match:
            return f"ui-{match[1]}-allure-results"
    elif match := re.fullmatch(r"Test • ([\w-]+)", leaf):
        return f"{match[1]}-{suite}-allure-results"
    if any(
        s["name"] in ("Upload Allure results", "Run pytest")
        for s in (job.get("steps") or [])
    ):
        raise ValueError(f"Unrecognized test producer: {job['name']}")
    return None


def select_evidence(inventory, jobs, suite, attempt):
    """Match immutable IDs to the latest execution of each producer at the requested attempt."""
    producers = defaultdict(dict)
    for job in jobs:
        name = producer_name(job, suite)
        if not name or job["run_attempt"] > attempt:
            continue
        executions = producers[name]
        if job["run_attempt"] in executions:
            raise ValueError(
                f"Ambiguous test jobs for {name} in attempt {job['run_attempt']}"
            )
        executions[job["run_attempt"]] = job

    raw = defaultdict(list)
    previews = {}
    for artifact in inventory:
        if artifact["name"].startswith("report-"):
            previews[artifact["name"]] = artifact
        else:
            raw[artifact["name"]].append(artifact)
    if raw.keys() - producers.keys():
        raise ValueError("Raw artifacts have no matching source test job.")

    selected = []
    for name, executions in sorted(producers.items()):
        job = executions[max(executions)]
        if job["conclusion"] == "skipped" and not raw[name] and len(executions) == 1:
            continue
        uploads = [
            s for s in (job.get("steps") or []) if s["name"] == "Upload Allure results"
        ]
        if len(uploads) != 1 or uploads[0]["conclusion"] != "success":
            raise ValueError(f"Missing successful upload for {name}, job {job['id']}")
        # The REST artifact list has run scope. Match the exact name within
        # GitHub's upload-step timestamps, never the newest same-name archive.
        start = datetime.fromisoformat(uploads[0]["started_at"])
        end = datetime.fromisoformat(uploads[0]["completed_at"])
        candidates = [
            a
            for a in raw[name]
            if start <= datetime.fromisoformat(a["created_at"]) <= end
        ]
        if len(candidates) != 1:
            raise ValueError(
                f"Missing, expired or ambiguous {name} for attempt {job['run_attempt']}, job {job['id']}"
            )
        artifact = candidates[0]
        created = datetime.fromisoformat(artifact["created_at"])
        for earlier in executions.values():
            if earlier["id"] == job["id"]:
                continue
            for step in earlier.get("steps") or []:
                if (
                    step["name"] == "Upload Allure results"
                    and step.get("started_at")
                    and step.get("completed_at")
                ):
                    if (
                        datetime.fromisoformat(step["started_at"])
                        <= created
                        <= datetime.fromisoformat(step["completed_at"])
                    ):
                        raise ValueError(f"Ambiguous upload interval for {name}")
        # A terminal receipt needs a unique match, including across attempts.
        if artifact.get("expired") is True:
            raise ExpiredUpload("expired source upload")
        if artifact.get("expired", False) is not False:
            raise ValueError("Invalid expiry flag")
        selected.append(
            {
                **artifact,
                "job_id": job["id"],
                "source_attempt": job["run_attempt"],
                "requires_source_record": any(
                    s["name"] == "Record Allure source attempt" for s in job["steps"]
                ),
            }
        )
    return selected + list(previews.values())
