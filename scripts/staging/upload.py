"""Recheck the private Staging export on the validation runner before upload."""

from hashlib import sha256
import json
import os
from pathlib import Path

from scripts.staging.allure_export import approved_results


def upload_status(env: dict[str, str]) -> str:
    """Return a permitted artifact label or reject the entire export.

    The release parent checked credentials while they were still available.
    Its step output pins the exact approval, including all file hashes. This
    later step needs only public run identifiers and the private runner files.
    """
    try:
        if env["GITHUB_ACTIONS"] != "true":
            return "REJECTED"
        root = Path(env["RUNNER_TEMP"])
        folder = root / "staging-allure"
        source = root / "staging-evidence" / "staging.json"
        if (
            not root.is_absolute()
            or source.parent.is_symlink()
            or source.parent.is_junction()
            or source.is_symlink()
            or not source.is_file()
        ):
            return "REJECTED"
        evidence = json.loads(source.read_bytes())
        expected = {
            "commit": env["GITHUB_SHA"],
            "run_id": env["GITHUB_RUN_ID"],
            "attempt": env["GITHUB_RUN_ATTEMPT"],
            "candidate_attempt": env["CANDIDATE_ATTEMPT"],
            "image": env["STAGING_IMAGE"],
            "status": {"success": "PASS", "failure": "FAIL"}[env["VALIDATION_OUTCOME"]],
        }
        if any(evidence[key] != value for key, value in expected.items()):
            return "REJECTED"
        if approved_results(folder, evidence) is None:
            return "REJECTED"
        approval = (folder / "safe-status.json").read_bytes()
        if sha256(approval).hexdigest() != env["APPROVAL_SHA256"]:
            return "REJECTED"
        status = json.loads(approval)["status"]
        if status in ("OK", "PARTIAL"):
            return status
    except (OSError, KeyError, ValueError, TypeError, RecursionError):
        # Neither paths nor parser exceptions are safe diagnostics.
        pass
    return "REJECTED"


def main() -> int:
    """Emit only a closed status. A failed gate must never enable upload."""
    status = upload_status(dict(os.environ))
    print(f"Staging Allure upload approval: {status}")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print(f"status={status}", file=out)
    return 0 if status in ("OK", "PARTIAL") else 1


if __name__ == "__main__":
    raise SystemExit(main())
