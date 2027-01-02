"""Synchronize only monitor-owned issues from the read-only job's bounded output."""

import json
import os
from pathlib import Path
import re
import subprocess
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from reporting_monitor import WORKFLOWS, details
from scripts.reporting.verification import report_health as health
from scripts.reporting.publisher import (
    github_sources as github,
    publisher_sources as sources,
)
from scripts.reporting.allure.staging_history import require

PREFIX = "[QA reporting] "


def parse(payload):
    """Reject the entire handoff before any writes if a field could inject Markdown."""
    require(len(payload) <= 60000)
    rows = json.loads(payload)
    require(isinstance(rows, list) and 0 < len(rows) <= 100)
    checks = {}
    for row in rows:
        c = health.Check(**row)
        require(
            c.suite in {*WORKFLOWS, "unit", "site"}
            and re.fullmatch("[a-z0-9_-]{1,60}", c.scope)
            and re.fullmatch("[a-zA-Z ]{1,60}", c.outcome)
            and all(
                type(n) is int and 0 <= n < 2**63
                for n in (c.run, c.attempt, c.last_good)
            )
            and (
                not c.run
                and not c.attempt
                and c.commit == ""
                or c.run
                and c.attempt
                and re.fullmatch("[a-f0-9]{40}", c.commit)
            )
            and (c.deadline == "" or re.fullmatch("[0-9T:+.Z-]{20,35}", c.deadline))
            and c.key not in checks
        )
        checks[c.key] = c
    return checks


def changes(checks, issues):
    """Plan one issue per stable key. Never close an absent, deferred or unknown check."""
    existing = {}
    for issue in issues:
        if (
            "pull_request" in issue
            or issue["user"]["login"] != "github-actions[bot]"
            or not issue["title"].startswith(PREFIX)
        ):
            continue
        key = issue["title"][len(PREFIX) :]
        if key not in checks or not (issue["body"] or "").replace(
            "\r\n", "\n"
        ).startswith(f"<!-- qa-monitor:{key} -->\n"):
            continue
        require(
            key not in existing and type(issue["number"]) is int and issue["number"] > 0
        )
        existing[key] = issue
    for key, c in checks.items():
        issue = existing.get(key)
        if c.failed:
            body = f"<!-- qa-monitor:{key} -->\n" + details(c)
            if not issue:
                yield "issues", dict(title=PREFIX + key, body=body)
            elif issue["body"].replace("\r\n", "\n") != body:
                yield f"issues/{issue['number']}", dict(body=body)
        elif issue and c.outcome == "healthy":
            yield f"issues/{issue['number']}", dict(
                state="closed", state_reason="completed"
            )


def main():
    """Only automatic monitored runs with an explicit repository opt-in may write."""
    require(
        os.environ["GITHUB_REPOSITORY"] == sources.REPOSITORY
        and os.environ["GITHUB_REF"] == "refs/heads/main"
        and os.environ["GITHUB_EVENT_NAME"] in ("schedule", "workflow_run")
        and os.environ.get("QA_REPORTING_ALERTS") == "enabled"
    )
    checks = parse(os.environ["CHECKS"])
    issues = [
        i for page in github.pages("issues?state=open&per_page=100") for i in page
    ]
    plan = list(changes(checks, issues))
    for endpoint, data in plan:
        subprocess.run(
            [
                "gh",
                "api",
                f"repos/{sources.REPOSITORY}/{endpoint}",
                "--method",
                "POST" if endpoint == "issues" else "PATCH",
                "--input",
                "-",
            ],
            input=json.dumps(data).encode(),
            capture_output=True,
            timeout=30,
            check=True,
        )
    print(f"Applied {len(plan)} reporting issue changes.")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(
            "Reporting issue sync failed. Check issue permissions and the scan summary."
        )
