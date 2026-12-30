"""Checked, optional Staging Allure export.

No pytest plugin, deployment or uploader is started here. The runner
provides the same case observations used by mandatory release evidence.
Only the caller owns the temporary workspace and application lifecycle.
"""

from collections import Counter
from dataclasses import asdict, dataclass, field, fields
from hashlib import sha256
import json
from pathlib import Path
import re
from subprocess import TimeoutExpired
from tempfile import TemporaryDirectory
from uuid import uuid4

from EcommerceAPI.src.metadata.entity_metadata import ENTITY_METADATA
from EcommerceAPI.src.utils.entity_discovery import extract_entity_from_nodeid
from scripts.check_allure_sanitization import UnsafeReport, check_allure_results
from scripts.staging_evidence import FIELDS
from scripts.staging_validation import API_TIMEOUTS

SUITES = (*API_TIMEOUTS, "UI")
STATUSES = {"PASS": "passed", "FAIL": "failed", "SKIP": "skipped", "ERROR": "broken"}
FAILURES = {
    "FAIL": {"assertion", "http_5xx", "timeout"},
    "ERROR": {"setup_error", "teardown_error", "timeout", "http_5xx", "runtime_error"},
}
REPOSITORY = "Kwakic/TestingWoocommerceAPI"
RUNS = f"https://github.com/{REPOSITORY}/actions/runs/"


def reporting_labels(scope):
    """Load framework plugins only in the isolated writer, never in the Docker parent."""
    from EcommerceAPI.plugins.reporting import reporting_labels as labels

    return labels(scope)


@dataclass(frozen=True)
class Observation:
    """Closed wire format for a final outcome, including setup through teardown.

    Even nullable fields must be present. The parent derives team and tier
    from the entity registry and checks the source name against release evidence.
    """

    history_id: str
    name: str
    suite: str
    scope: str
    browser: str | None
    status: str
    category: str | None
    start_ms: int
    stop_ms: int

    def __post_init__(self):
        if not all(
            isinstance(value, str)
            for value in (
                self.history_id,
                self.name,
                self.suite,
                self.scope,
                self.status,
            )
        ) or any(
            value is not None and not isinstance(value, str)
            for value in (self.browser, self.category)
        ):
            raise ValueError("Invalid field type")
        if (
            not re.fullmatch("[0-9a-f]{64}", self.history_id)
            or len(self.name) > 256
            or not re.fullmatch(r"test_\w+::test_\w+", self.source_name, re.ASCII)
            or self.name
            not in (self.source_name, f"{self.source_name}[{self.history_id[:16]}]")
            or self.scope not in (*ENTITY_METADATA, "shared", "ui")
            or self.suite not in SUITES
        ):
            raise ValueError("Invalid Staging test identity")
        if (self.scope == "ui") != (self.suite == "UI") or self.browser != (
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

    @property
    def source_name(self) -> str:
        """Mandatory evidence uses only the static module and function."""
        return self.name.partition("[")[0]

    def evidence_line(self) -> bytes:
        """Project the same observation onto the existing Evidence.collect protocol."""
        return (
            f"STAGING_CASE {self.status} {self.source_name.replace('::', ' ')}".encode(
                "ascii"
            )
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


@dataclass(frozen=True, init=False)
class Case(Observation):
    """Build a safe child observation without retaining node IDs or parameter data."""

    def __init__(
        self,
        nodeid: str,
        suite: str,
        status: str,
        start_ms: int,
        stop_ms: int,
        category: str | None = None,
        browser: str | None = None,
    ):
        source, separator, _ = nodeid.partition("[")
        source = source.replace("\\", "/")
        match = re.fullmatch(
            r"tests/(?:[\w-]+/)+(test_\w+)\.py::(?:\w+::)*(test_\w+)", source, re.ASCII
        )
        if not match:
            raise ValueError("Invalid Staging test identity")
        identity = f"staging\0{nodeid}\0{browser or ''}"
        history_id = sha256(identity.encode()).hexdigest()
        name = "::".join(match.groups())
        if separator:
            name += f"[{history_id[:16]}]"
        super().__init__(
            history_id,
            name,
            suite,
            extract_entity_from_nodeid(source),
            browser,
            status,
            category,
            start_ms,
            stop_ms,
        )


def encode_suite(cases: list[Observation]) -> tuple[bytes, str]:
    """Return canonical JSON and an independent checksum for the control channel."""
    payload = json.dumps(
        {"version": 1, "cases": [asdict(case) for case in cases]},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return payload, sha256(payload).hexdigest()


def decode_suite(payload: bytes, checksum: str, suite: str) -> list[Observation]:
    """Check a bounded private payload against the separately received checksum.

    Require canonical bytes to reject duplicate keys and ambiguous encodings.
    The checksum detects file changes, not a compromised pytest process.
    """
    try:
        if len(payload) > 4 * 1024 * 1024 or sha256(payload).hexdigest() != checksum:
            raise ValueError
        data = json.loads(payload)
        if not isinstance(data, dict) or not isinstance(data.get("cases"), list):
            raise ValueError
        keys = {f.name for f in fields(Observation)}
        cases = []
        seen = set()
        for row in data["cases"]:
            if not isinstance(row, dict) or row.keys() != keys:
                raise ValueError
            case = Observation(**row)
            if case.suite != suite or case.history_id in seen:
                raise ValueError
            seen.add(case.history_id)
            cases.append(case)
        if not cases or encode_suite(cases)[0] != payload:
            raise ValueError
        return cases
    except (TypeError, ValueError, RecursionError):
        raise ValueError("Invalid suite observations") from None


@dataclass(frozen=True)
class Export:
    """Optional reporting status. Only approved outcomes have a results directory."""

    status: str = "NOT_REQUESTED"
    reason: str | None = None
    directory: Path | None = field(default=None, repr=False)
    inspected: int = 0
    rejections: dict[str, int] = field(default_factory=dict)
    status_path: Path | None = field(default=None, repr=False)

    @property
    def complete(self) -> bool:
        """Only fully reconciled coverage can contribute to complete trends."""
        return self.status == "OK"


def evidence_identity(evidence: dict) -> dict:
    """Accept only the release parent's validated identity fields."""
    if evidence["environment"] != "staging" or not re.fullmatch(
        r"ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}", evidence["image"]
    ):
        raise ValueError("Invalid candidate")
    if "local" in evidence:
        local = evidence["local"]
        if (
            any(
                evidence[key] is not None
                for key in ("commit", "run_id", "attempt", "candidate_attempt")
            )
            or set(local)
            != {"application_commit", "automation_commit", "automation_dirty"}
            or type(local["automation_dirty"]) is not bool
            or not all(
                re.fullmatch("[0-9a-f]{40}", local[key])
                for key in ("application_commit", "automation_commit")
            )
        ):
            raise ValueError("Invalid local provenance")
        return {"image": evidence["image"], "local": local}
    fields = {
        "commit": "[0-9a-f]{40}",
        "run_id": "[1-9][0-9]*",
        "attempt": "[1-9][0-9]*",
        "candidate_attempt": "[1-9][0-9]*",
    }
    if not all(re.fullmatch(pattern, evidence[key]) for key, pattern in fields.items()):
        raise ValueError("Missing or invalid attempt identity")
    return {key: evidence[key] for key in (*fields, "image")} | {
        "application_commit": evidence["commit"],
        "automation_commit": evidence["commit"],
    }


def coverage_reason(evidence: dict) -> str | None:
    """Derive a closed stop reason from the serial release policy, never caller input.

    Smoke gates the remaining API suites. A Contract assertion still requires
    Integration. Any API failure blocks UI. A completed UI failure is full
    coverage. An interrupted child without final records cannot be reconciled.
    """
    suites = evidence["suites"]
    if set(suites) != set(SUITES):
        raise ValueError("Unexpected release suite inventory")
    reason = None
    for suite in SUITES:
        row = suites[suite]
        if reason and not (suite == "Integration" and reason == "CONTRACT_FAILED"):
            if row != {"status": "NOT_RUN", "cases": []}:
                raise ValueError("Unexpected blocked suite")
            continue
        if row["status"] == "TIMEOUT":
            raise TimeoutError
        records = row["cases"]
        counts = Counter(case["status"] for case in records)
        if (
            not records
            or counts.keys() - {*STATUSES, "NOT_RUN"}
            or any(type(row[key]) is not int or row[key] < 0 for key in FIELDS)
            or len(records) != row["selected"]
            or counts["SKIP"] != row["skipped"]
            or counts["FAIL"] + counts["ERROR"] != row["failed"]
        ):
            raise ValueError("Incomplete suite or inconsistent totals")
        executed = counts["PASS"] + counts["FAIL"]
        if counts["ERROR"]:
            # The runner stops at the first fixture/runtime error. Setup errors
            # never reach call, whereas teardown errors can follow a real call.
            last = len(records) - counts["NOT_RUN"] - 1
            if (
                row["status"] != "INCOMPLETE"
                or counts["ERROR"] != 1
                or records[last]["status"] != "ERROR"
                or any(c["status"] != "NOT_RUN" for c in records[last + 1 :])
                or row["executed"] not in (executed, executed + 1)
                or row["pytest_exit"] not in (1, 2)
            ):
                raise ValueError("Ambiguous interrupted suite")
            reason = "SUITE_ERROR"
            continue
        if (
            counts["NOT_RUN"]
            or not executed
            or row["executed"] != executed
            or row["status"] != ("FAIL" if counts["FAIL"] else "PASS")
            or row["pytest_exit"] != int(bool(counts["FAIL"]))
            or row["cleanup_failures"]
            or row["missing_scopes"]
            or (suite == "UI" and counts["SKIP"])
        ):
            raise ValueError("Invalid suite outcome")
        if counts["FAIL"] and suite != "UI":
            reason = (
                reason
                or {
                    "Smoke": "SMOKE_FAILED",
                    "Contract": "CONTRACT_FAILED",
                    "Integration": "INTEGRATION_FAILED",
                }[suite]
            )
    # A saved release has aggregate counts as well as suite rows. Offline
    # callers can also use Evidence.data before save(), when neither exists.
    if "totals" in evidence or "status" in evidence:
        expected = {
            key: sum(row.get(key, 0) for row in suites.values()) for key in FIELDS[:5]
        }
        if evidence["totals"] != expected or evidence["status"] not in ("PASS", "FAIL"):
            raise ValueError("Invalid release summary")
        if evidence["status"] == "PASS" and (
            any(row["status"] != "PASS" for row in suites.values())
            or any(
                evidence[key] != "PASS" for key in ("deployment", "runtime", "teardown")
            )
        ):
            raise ValueError("Contradictory release verdict")
    return reason


def _reconcile(cases: list[Observation], evidence: dict) -> None:
    """Match every final outcome in order, preserving real skips and omitting NOT_RUN."""
    if (
        not cases
        or any(type(case) not in (Case, Observation) for case in cases)
        or len({case.history_id for case in cases}) != len(cases)
    ):
        raise ValueError("Missing or duplicate results")
    expected = [
        (suite, record["name"], record["status"])
        for suite in SUITES
        for record in evidence["suites"][suite]["cases"]
        if record["status"] != "NOT_RUN"
    ]
    if expected != [(c.suite, c.source_name, c.status) for c in cases]:
        raise ValueError("Case records disagree")


def export_metadata(identity: dict, run_number: int | None) -> tuple[str, dict]:
    """Build the same environment and executor for export and offline verification."""
    metadata = {
        "ENV": "staging",
        "execution_mode": "serial",
        "image_digest": identity["image"].split("@")[1],
    }
    if "local" in identity:
        if run_number is not None:
            raise ValueError("Unexpected local run number")
        metadata.update(identity["local"])
        executor = {"name": "Local Staging rehearsal", "type": "local"}
    else:
        if type(run_number) is not int or run_number < 1:
            raise ValueError("Invalid workflow number")
        metadata.update(
            git_commit=identity["commit"],
            application_commit=identity["application_commit"],
            automation_commit=identity["automation_commit"],
            ci_job_id=identity["run_id"],
            run_attempt=identity["attempt"],
            candidate_attempt=identity["candidate_attempt"],
        )
        executor = {
            "name": "GitHub Actions",
            "type": "github",
            "buildOrder": run_number,
            "buildName": f"Staging #{run_number} (attempt {identity['attempt']})",
            "buildUrl": RUNS + identity["run_id"],
        }
    return "".join(f"{key}={value}\n" for key, value in metadata.items()), executor


def _write_results(
    folder: Path, cases: list[Observation], identity: dict, run_number: int | None
) -> None:
    """Write only fixed metadata files and generated result records."""
    properties, executor = export_metadata(identity, run_number)
    (folder / "environment.properties").write_text(properties, encoding="utf-8")
    (folder / "executor.json").write_text(json.dumps(executor), encoding="utf-8")
    for case in cases:
        result = case.result()
        (folder / f"{result['uuid']}-result.json").write_text(
            json.dumps(result), encoding="utf-8"
        )


def _manifest(folder: Path, evidence: dict) -> bytes:
    """Bind the approval to this run and the exact flat set of checked bytes."""
    identity = evidence_identity(evidence)
    reason = coverage_reason(evidence)
    if folder.is_symlink() or folder.is_junction():
        raise ValueError("Unsafe directory")
    files = {}
    for path in folder.iterdir():
        if path.is_symlink() or path.is_junction() or not path.is_file():
            raise ValueError("Unsafe entry")
        if path.name not in {
            "environment.properties",
            "executor.json",
        } and not re.fullmatch(
            r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}-result\.json", path.name
        ):
            raise ValueError("Unexpected export file")
        files[path.name] = sha256(path.read_bytes()).hexdigest()
    expected = sum(
        case["status"] != "NOT_RUN"
        for row in evidence["suites"].values()
        for case in row["cases"]
    )
    if (
        not expected
        or len(files) != expected + 2
        or not {"environment.properties", "executor.json"} <= files.keys()
    ):
        raise ValueError("Incomplete export")
    return json.dumps(
        {
            "safe": True,
            "source": identity,
            "files": files,
            "status": "PARTIAL" if reason else "OK",
            "reason": reason,
            "complete": reason is None,
            "observations": expected,
            "evidence_sha256": sha256(
                json.dumps(evidence, sort_keys=True).encode()
            ).hexdigest(),
        },
        sort_keys=True,
    ).encode()


def approved_results(
    directory: Path | None, evidence: dict, *, require_complete=False
) -> Path | None:
    """Recheck approval. For trend history require full coverage, even on failures."""
    try:
        if directory is None or directory.is_symlink() or directory.is_junction():
            return None
        if {p.name for p in directory.iterdir()} != {"safe-status.json", "results"}:
            return None
        status = directory / "safe-status.json"
        if status.is_symlink() or not status.is_file():
            return None
        results = directory / "results"
        if status.read_bytes() == _manifest(results, evidence) and (
            not require_complete or coverage_reason(evidence) is None
        ):
            return results
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        return None
    return None


def _denied(workspace, status, reason, inspected=0, categories=None) -> Export:
    """Keep only a private diagnostic status after deleting rejected files."""
    path = None
    try:
        folder = workspace / f"denied-{uuid4()}"
        folder.mkdir()
        marker = folder / "safe-status.json"
        marker.write_text(
            json.dumps(
                {
                    "status": status,
                    "reason": reason,
                    "complete": False,
                    "safe": False,
                }
            ),
            encoding="utf-8",
        )
        path = marker
    except (OSError, TypeError, ValueError):
        # A missing marker always denies approval, even on a full disk.
        pass
    return Export(
        status,
        reason,
        inspected=inspected,
        rejections=categories or {reason.lower(): 1},
        status_path=path,
    )


def export_allure(
    workspace: Path, cases, evidence: dict, runtime, *, run_number: int | None
) -> Export:
    """Prepare a fresh export inside a caller-owned temporary workspace.

    Pass an iterable of Case observations, the parent Evidence.data, the same
    deployment's in-memory credentials and the GitHub workflow run number.
    Use approved_results again immediately before upload. The caller must
    always dispose of the workspace. No exception details cross this boundary.
    """
    try:
        identity = evidence_identity(evidence)
        reason = coverage_reason(evidence)
        observations = list(cases)
        _reconcile(observations, evidence)
        with TemporaryDirectory(prefix="private-", dir=workspace) as temp:
            private = Path(temp) / "export"
            results = private / "results"
            results.mkdir(parents=True)
            _write_results(results, observations, identity, run_number)
            before = _manifest(results, evidence)
            count = check_allure_results(results, runtime)
            if count != len(observations) + 2 or before != _manifest(results, evidence):
                raise ValueError("Result inventory changed during inspection")
            (private / "safe-status.json").write_bytes(before)
            destination = workspace / f"checked-{uuid4()}"
            private.rename(destination)
        return Export(
            "PARTIAL" if reason else "OK",
            reason,
            destination,
            count,
            status_path=destination / "safe-status.json",
        )
    except UnsafeReport as error:
        return _denied(
            workspace,
            "REJECTED",
            "UNSAFE_RESULTS",
            error.inspected,
            dict(error.categories),
        )
    except (TimeoutExpired, TimeoutError):
        return _denied(workspace, "FAILED", "TIMEOUT")
    except (ValueError, KeyError, TypeError, AttributeError):
        return _denied(workspace, "REJECTED", "INVALID_INPUT")
    except Exception:
        # Reporting must never replace a release failure or interrupt cleanup.
        return _denied(workspace, "FAILED", "EXPORT_ERROR")
