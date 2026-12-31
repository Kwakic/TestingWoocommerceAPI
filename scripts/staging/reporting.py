"""Private Staging observations and bounded, post-teardown Allure reporting.

The release parent owns all paths. Only inert observation data goes through
stdin to the writer. Credentials travel in its isolated environment only.
"""

from dataclasses import asdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from scripts.staging import allure_export as allure
from scripts.staging.validation import ROOT, validation_environment

EXPORT_TIMEOUT = 60
MAX_BYTES = 4 * 1024 * 1024


def receive(directory: Path, suite: str, stdout: bytes):
    """Check one private payload before the release runner deletes its workspace."""
    checks = [
        line.split()[1].decode("ascii")
        for line in stdout.splitlines()
        if re.fullmatch(rb"STAGING_CHECKSUM [a-f0-9]{64}", line)
    ]
    path = directory / "observations.json"
    if len(checks) != 1 or path.is_symlink() or not path.is_file():
        raise ValueError("Missing or ambiguous observation input")
    with path.open("rb") as stream:
        return allure.decode_suite(stream.read(MAX_BYTES + 1), checks[0], suite)


def _provenance(evidence):
    """Use the verified image label and checkout HEAD, never invented CI values."""

    def read(*args):
        return subprocess.check_output(
            args, cwd=ROOT, timeout=10, stderr=subprocess.DEVNULL, text=True
        ).strip()

    revision = read(
        "docker",
        "image",
        "inspect",
        "--format",
        '{{index .Config.Labels "org.opencontainers.image.revision"}}',
        evidence["image"],
    )
    automation = read("git", "rev-parse", "HEAD")
    if os.getenv("GITHUB_ACTIONS") == "true":
        if revision != evidence["commit"] or automation != revision:
            raise ValueError("Release identity mismatch")
        return evidence, int(os.environ["GITHUB_RUN_NUMBER"])
    local = {
        "application_commit": revision,
        "automation_commit": automation,
        "automation_dirty": bool(read("git", "status", "--porcelain")),
    }
    return evidence | {"local": local}, None


def _worker():
    """Write to private scratch only. Even a killed worker cannot publish files."""
    data = json.load(sys.stdin.buffer)
    workspace = Path(data["workspace"])
    observations = [allure.Observation(**row) for row in data["cases"]]
    result = allure.export_allure(
        workspace, observations, data["evidence"], os.environ, run_number=data["number"]
    )
    result.status_path.parent.rename(workspace / "finished")


def _run_worker(workspace, evidence, cases, number, runtime):
    """Bound the writer and suppress all diagnostics except the checked status."""
    env = validation_environment(runtime)
    payload = json.dumps(
        {
            "workspace": str(workspace),
            "evidence": evidence,
            "number": number,
            "cases": [asdict(c) for c in cases],
        }
    ).encode()
    subprocess.run(
        [sys.executable, "-m", "scripts.staging.reporting"],
        cwd=ROOT,
        env=env,
        input=payload,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=EXPORT_TIMEOUT,
        check=True,
    )


def publish_local(destination, evidence, runtime, cases):
    """Expose checked results locally or retain a denial marker only.

    Called after mandatory evidence is saved. Never reuse another run's files.
    In Actions, bind the approval to the validation step before the upload
    gate runs. The reporting outcome never determines the release exit code.
    """
    try:
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists() or destination.is_symlink():
            return "REJECTED"
        with TemporaryDirectory(prefix="wc-export-", dir=destination.parent) as temp:
            workspace = Path(temp)
            if any(row["status"] == "TIMEOUT" for row in evidence["suites"].values()):
                raise TimeoutError
            if runtime is None or not cases or None in cases:
                raise ValueError
            source, number = _provenance(evidence)
            _run_worker(workspace, source, cases, number, runtime)
            finished = workspace / "finished"
            if allure.approved_results(finished, source) is not None:
                approval = (finished / "safe-status.json").read_bytes()
                if os.getenv("GITHUB_ACTIONS") == "true":
                    # The child has no access to the runner's output file. A
                    # replacement manifest cannot approve replacement results.
                    with open(
                        os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8"
                    ) as out:
                        print(
                            f"approval_sha256={sha256(approval).hexdigest()}", file=out
                        )
                finished.rename(destination)
                return json.loads(approval)["status"]
            marker = json.loads((finished / "safe-status.json").read_bytes())
            if marker.get("status") == "FAILED":
                status, reason = "FAILED", "EXPORT_ERROR"
            else:
                status, reason = "REJECTED", "UNSAFE_RESULTS"
    except (TimeoutError, subprocess.TimeoutExpired):
        status, reason = "FAILED", "TIMEOUT"
    except (ValueError, KeyError, TypeError):
        status, reason = "REJECTED", "INVALID_INPUT"
    except Exception:
        status, reason = "FAILED", "EXPORT_ERROR"
    try:
        destination.mkdir()
        (destination / "safe-status.json").write_text(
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
    except OSError:
        # Even a missing marker must never be treated as approval.
        pass
    return status


if __name__ == "__main__":
    _worker()
