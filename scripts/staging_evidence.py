"""Consolidate one Staging attempt without collecting raw pytest or browser output.

Only the deployment parent writes persistent reports. A run can fail before
pytest starts, so every planned suite has a row even when no counts exist.
"""

from collections import Counter
import json
import os
from pathlib import Path
import re
from time import monotonic
from xml.etree import ElementTree as ET


FIELDS = (
    "selected",
    "executed",
    "skipped",
    "failed",
    "cleanup_failures",
    "missing_scopes",
    "pytest_exit",
)


def _identity(name, pattern):
    """Keep unrelated shell inputs out of published metadata."""
    value = os.getenv(name, "")
    return value if re.fullmatch(pattern, value) else None


class Evidence:
    """Hold only allowlisted release facts for one validated image reference."""

    def __init__(self, directory, image, suites):
        self.directory = Path(directory)
        # Reusing a path could publish stale evidence after a failed retry.
        self.directory.mkdir(parents=True, exist_ok=False)
        self.suites = {name: {"status": "NOT_RUN", "cases": []} for name in suites}
        self.data = {
            "schema_version": 1,
            "environment": "staging",
            "image": image,
            "commit": _identity("GITHUB_SHA", "[0-9a-f]{40}"),
            "run_id": _identity("GITHUB_RUN_ID", "[0-9]+"),
            "attempt": _identity("GITHUB_RUN_ATTEMPT", "[0-9]+"),
            "candidate_attempt": _identity("CANDIDATE_ATTEMPT", "[0-9]+"),
            "deployment": "INCOMPLETE",
            "runtime": "NOT_RUN",
            "teardown": "UNCONFIRMED",
            "suites": self.suites,
        }

    def removed(self):
        """Called only after Compose down returns successfully."""
        self.data["teardown"] = "PASS"

    def start(self, suite):
        """Default to incomplete until the child and its summary agree."""
        self.started = monotonic()
        self.suites[suite]["status"] = "INCOMPLETE"

    def collect(self, suite, lines, counts):
        """Match sanitized per-case records to pytest totals, excluding parameters."""
        row = self.suites[suite]
        row.update(zip(FIELDS, counts))
        row["seconds"] = round(monotonic() - self.started, 2)
        for line in lines:
            if re.fullmatch(
                rb"STAGING_CASE (PASS|FAIL|SKIP|ERROR|NOT_RUN) test_\w+ test_\w+", line
            ):
                _, status, module, test = line.decode("ascii").split()
                row["cases"].append({"name": f"{module}::{test}", "status": status})
        totals = Counter(case["status"] for case in row["cases"])
        return (
            len(row["cases"]) == row["selected"]
            and totals["PASS"] + totals["FAIL"] == row["executed"]
            and totals["SKIP"] == row["skipped"]
            and totals["FAIL"] == row["failed"]
            and not totals["ERROR"]
            and not totals["NOT_RUN"]
        )

    def save(self, completed):
        """Write the same attempt as JSON, sanitized JUnit and an Actions summary."""
        data = self.data
        passed = (
            completed
            and all(
                data[key] == "PASS" for key in ("deployment", "runtime", "teardown")
            )
            and all(row["status"] == "PASS" for row in self.suites.values())
        )
        data["status"] = "PASS" if passed else "FAIL"
        data["totals"] = {
            key: sum(row.get(key, 0) for row in self.suites.values())
            for key in FIELDS[:5]
        }
        markdown = self.render_summary(data)
        (self.directory / "staging.json").write_text(
            json.dumps(data, indent=2) + "\n", encoding="utf-8"
        )
        self.render_junit(data).write(
            self.directory / "junit.xml", encoding="utf-8", xml_declaration=True
        )
        (self.directory / "summary.md").write_text(markdown, encoding="utf-8")
        if os.getenv("GITHUB_STEP_SUMMARY"):
            with open(
                os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8"
            ) as stream:
                stream.write(markdown)
        if completed and not passed:
            raise RuntimeError("Incomplete Staging evidence")

    @staticmethod
    def render_summary(data: dict) -> str:
        """Show partial counts as unknown and bound the list of cases to review."""
        summary = [
            f"## Staging validation — {data['status']}",
            "",
            f"Candidate `{data['image']}`",
            "",
            f"Commit `{data['commit'] or 'local'}` · Run {data['run_id'] or 'local'} · Attempt {data['attempt'] or 'local'} · Publisher attempt {data['candidate_attempt'] or 'local'}",
            "",
            f"Deployment **{data['deployment']}** · Runtime **{data['runtime']}** · Teardown **{data['teardown']}**",
            "",
            "| Suite | Status | Selected | Executed | Skipped | Failed | Cleanup failures | Missing scopes | Pytest exit | Seconds |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
        details = []
        for name, row in data["suites"].items():
            summary.append(
                f"| {name} | {row['status']} | "
                + " | ".join(str(row.get(k, "—")) for k in (*FIELDS, "seconds"))
                + " |"
            )
            for index, case in enumerate(row["cases"], 1):
                status = case["status"]
                if status != "PASS":
                    details.append(f"- {name} #{index} {status} `{case['name']}`")
        totals = " · ".join(
            f"{key.replace('_', ' ')} {value}" for key, value in data["totals"].items()
        )
        summary.extend(["", f"**Recorded totals** · {totals}", ""])
        if details:
            summary.extend(
                [
                    "### Cases to review",
                    *details[:30],
                    "",
                    "See the JSON artifact for the full list.",
                    "",
                ]
            )
        summary.append("Staging evidence only. Production approval is separate.\n")
        return "\n".join(summary)

    @staticmethod
    def render_junit(data: dict) -> ET.ElementTree:
        """Use ordinals to distinguish parameter sets without publishing their values."""
        root = ET.Element("testsuites")
        for name, row in data["suites"].items():
            cases = row["cases"]
            counts = Counter(case["status"] for case in cases)
            suite = ET.SubElement(
                root,
                "testsuite",
                name=name,
                tests=str(len(cases)),
                failures=str(counts["FAIL"]),
                errors=str(counts["ERROR"]),
                skipped=str(counts["SKIP"] + counts["NOT_RUN"]),
            )
            for index, case in enumerate(cases, 1):
                status = case["status"]
                test = ET.SubElement(
                    suite, "testcase", classname=name, name=f"{case['name']} #{index}"
                )
                if status != "PASS":
                    tag = {"FAIL": "failure", "ERROR": "error"}.get(status, "skipped")
                    ET.SubElement(test, tag, message=status)
        return ET.ElementTree(root)
