"""Offline foundation for a separate, optional Staging Allure export.

No pytest plugin, deployment or uploader is started here. The future runner
will provide the same case observations used by mandatory release evidence.
Only the caller owns the temporary workspace and application lifecycle.
"""

from collections import Counter
from dataclasses import dataclass, field, InitVar
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from uuid import uuid4

from EcommerceAPI.plugins.reporting import reporting_labels
from EcommerceAPI.src.utils.entity_discovery import extract_entity_from_nodeid
from scripts.check_allure_sanitization import UnsafeReport, check_allure_results
from scripts.staging_validation import API_TIMEOUTS

SUITES = (*API_TIMEOUTS, "UI")
STATUSES = {"PASS": "passed", "FAIL": "failed", "SKIP": "skipped", "ERROR": "broken"}
FAILURES = {
    "FAIL": {"assertion", "http_5xx", "timeout"},
    "ERROR": {"setup_error", "teardown_error", "timeout", "http_5xx", "runtime_error"},
}
RUNS = "https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/"


@dataclass(frozen=True)
class Case:
    """One final pytest observation. Times are Unix milliseconds.

    The node ID is consumed once and never stored. Hash its complete pytest
    identity so two parameter IDs do not merge. Never inspect callspec values.
    Only source identifiers may appear in the display name.
    """

    nodeid: InitVar[str]
    suite: str
    status: str
    start_ms: int
    stop_ms: int
    category: str | None = None
    browser: str | None = None
    name: str = field(init=False)
    scope: str = field(init=False)
    history_id: str = field(init=False)

    def __post_init__(self, nodeid):
        source = nodeid.partition("[")[0].replace("\\", "/")
        match = re.fullmatch(
            r"tests/(?:[\w-]+/)+(test_\w+)\.py::(?:\w+::)*(test_\w+)", source, re.ASCII
        )
        scope = extract_entity_from_nodeid(source)
        if not match or not reporting_labels(scope) or self.suite not in SUITES:
            raise ValueError("Invalid Staging test identity")
        if (scope == "ui") != (self.suite == "UI") or self.browser != (
            "chromium" if self.suite == "UI" else None
        ):
            raise ValueError("Unexpected Staging browser")
        if self.status not in STATUSES or self.category not in FAILURES.get(
            self.status, {None}
        ):
            raise ValueError("Invalid outcome or failure category")
        if not all(type(t) is int for t in (self.start_ms, self.stop_ms)) or not (
            0 <= self.start_ms <= self.stop_ms < 2**63
        ):
            raise ValueError("Invalid case timing")
        identity = f"staging\0{nodeid}\0{self.browser or ''}"
        object.__setattr__(self, "name", "::".join(match.groups()))
        object.__setattr__(self, "scope", scope)
        object.__setattr__(self, "history_id", sha256(identity.encode()).hexdigest())

    def evidence_line(self) -> bytes:
        """Project the same observation onto the existing Evidence.collect protocol."""
        return f"STAGING_CASE {self.status} {self.name.replace('::', ' ')}".encode(
            "ascii"
        )

    def result(self) -> dict:
        """Create an Allure 2 result from scratch. No arbitrary labels or payloads."""
        owner = reporting_labels(self.scope)
        labels = {
            "environment": "staging",
            "suite": self.suite,
            "entity": self.scope,
            "team": owner["team"],
        }
        if "tier" in owner:
            labels["criticality"] = owner["tier"]
        if self.browser:
            labels["browser"] = self.browser
        result = {
            "uuid": str(uuid4()),
            "name": self.name,
            "fullName": self.name,
            "historyId": self.history_id,
            "status": STATUSES[self.status],
            "start": self.start_ms,
            "stop": self.stop_ms,
            "labels": [{"name": k, "value": v} for k, v in labels.items()],
        }
        if self.category:
            result["statusDetails"] = {"message": self.category}
        return result


@dataclass(frozen=True)
class Export:
    """Reporting outcome only. A rejection never supplies a directory to upload."""

    directory: Path | None = field(default=None, repr=False)
    inspected: int = 0
    rejections: dict[str, int] = field(default_factory=dict)


def _identity(evidence: dict) -> dict:
    """Accept only the release parent's validated identity fields."""
    if evidence["environment"] != "staging" or not re.fullmatch(
        r"ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", evidence["image"]
    ):
        raise ValueError("Invalid candidate")
    fields = {
        "commit": "[0-9a-f]{40}",
        "run_id": "[1-9][0-9]*",
        "attempt": "[1-9][0-9]*",
        "candidate_attempt": "[1-9][0-9]*",
    }
    if not all(re.fullmatch(pattern, evidence[key]) for key, pattern in fields.items()):
        raise ValueError("Missing or invalid attempt identity")
    return {key: evidence[key] for key in (*fields, "image")}


def _reconcile(cases: list[Case], evidence: dict) -> None:
    """Reject missing, duplicate or reordered observations before writing any file."""
    if not cases or len({case.history_id for case in cases}) != len(cases):
        raise ValueError("Missing or duplicate results")
    if set(evidence["suites"]) != set(SUITES):
        raise ValueError("Unexpected release suite inventory")
    failed = False
    for suite in SUITES:
        row = evidence["suites"][suite]
        observed = [
            {"name": c.name, "status": c.status} for c in cases if c.suite == suite
        ]
        if observed != row["cases"]:
            raise ValueError("Case records disagree")
        if (
            failed
            and row["status"] == "NOT_RUN"
            and not observed
            and not row.get("selected")
        ):
            continue
        totals = Counter(case["status"] for case in observed)
        if (
            not observed
            or row["status"] not in {"PASS", "FAIL"}
            or (
                len(observed),
                totals["PASS"] + totals["FAIL"],
                totals["SKIP"],
                totals["FAIL"],
            )
            != (row["selected"], row["executed"], row["skipped"], row["failed"])
        ):
            raise ValueError("Incomplete suite or inconsistent totals")
        if totals["ERROR"] or bool(totals["FAIL"]) != (row["status"] == "FAIL"):
            raise ValueError("Invalid suite outcome")
        failed |= row["status"] == "FAIL"


def _write_results(
    folder: Path, cases: list[Case], identity: dict, run_number: int
) -> None:
    """Write only fixed metadata files and generated result records."""
    if type(run_number) is not int or run_number < 1:
        raise ValueError("Invalid workflow number")
    metadata = {
        "ENV": "staging",
        "execution_mode": "serial",
        "git_commit": identity["commit"],
        "image_digest": identity["image"].split("@")[1],
        "ci_job_id": identity["run_id"],
        "run_attempt": identity["attempt"],
        "candidate_attempt": identity["candidate_attempt"],
    }
    (folder / "environment.properties").write_text(
        "".join(f"{key}={value}\n" for key, value in metadata.items()), encoding="utf-8"
    )
    executor = {
        "name": "GitHub Actions",
        "type": "github",
        "buildOrder": run_number,
        "buildName": f"Staging #{run_number} (attempt {identity['attempt']})",
        "buildUrl": RUNS + identity["run_id"],
    }
    (folder / "executor.json").write_text(json.dumps(executor), encoding="utf-8")
    for case in cases:
        result = case.result()
        (folder / f"{result['uuid']}-result.json").write_text(
            json.dumps(result), encoding="utf-8"
        )


def _manifest(folder: Path, identity: dict) -> bytes:
    """Bind the approval to this run and the exact flat set of checked bytes."""
    if folder.is_symlink() or folder.is_junction():
        raise ValueError("Unsafe directory")
    files = {}
    for path in folder.iterdir():
        if path.is_symlink() or path.is_junction() or not path.is_file():
            raise ValueError("Unsafe entry")
        if path.name not in {
            "environment.properties",
            "executor.json",
        } and not re.fullmatch(r"[a-f0-9-]{36}-result\.json", path.name):
            raise ValueError("Unexpected export file")
        files[path.name] = sha256(path.read_bytes()).hexdigest()
    if (
        len(files) < 3
        or not {"environment.properties", "executor.json"} <= files.keys()
    ):
        raise ValueError("Incomplete export")
    return json.dumps(
        {"safe": True, "source": identity, "files": files}, sort_keys=True
    ).encode()


def approved_results(directory: Path | None, evidence: dict) -> Path | None:
    """Return only the checked results path. Missing or changed evidence denies upload."""
    try:
        if directory is None or directory.is_symlink() or directory.is_junction():
            return None
        status = directory / "safe-status.json"
        if status.is_symlink() or not status.is_file():
            return None
        results = directory / "results"
        if status.read_bytes() == _manifest(results, _identity(evidence)):
            return results
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return None


def export_allure(
    workspace: Path, cases, evidence: dict, runtime, *, run_number: int
) -> Export:
    """Prepare a fresh export inside a caller-owned temporary workspace.

    Pass an iterable of Case observations, the parent Evidence.data, the same
    deployment's in-memory credentials and the GitHub workflow run number.
    Use approved_results again immediately before upload. The caller must
    always dispose of the workspace. No exception details cross this boundary.
    """
    try:
        identity = _identity(evidence)
        observations = list(cases)
        _reconcile(observations, evidence)
        with TemporaryDirectory(prefix="private-", dir=workspace) as temp:
            private = Path(temp) / "export"
            results = private / "results"
            results.mkdir(parents=True)
            _write_results(results, observations, identity, run_number)
            before = _manifest(results, identity)
            count = check_allure_results(results, runtime)
            if count != len(observations) + 2 or before != _manifest(results, identity):
                raise ValueError("Result inventory changed during inspection")
            (private / "safe-status.json").write_bytes(before)
            destination = workspace / f"checked-{uuid4()}"
            private.rename(destination)
        return Export(destination, count)
    except UnsafeReport as error:
        return Export(inspected=error.inspected, rejections=dict(error.categories))
    except Exception:
        # Reporting must never replace a release failure or interrupt cleanup.
        return Export(rejections={"export_error": 1})
