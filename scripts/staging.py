"""Deploy a previously pulled GHCR digest into a disposable Staging project.

CI passes the validated publisher reference. Local rehearsals may use --hold
to inspect a running shop. No credentials are persisted or printed.
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from http.client import HTTPConnection
from pathlib import Path

# Direct execution in CD starts with scripts/ on the search path. Resolve
# the checkout before importing the same modules used by pytest.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.infrastructure.verify_application import ROOT, packaged_store
from scripts.staging_evidence import Evidence
from scripts.staging_validation import (
    API_TIMEOUTS,
    ValidationError,
    run_api_validation,
    run_ui_validation,
    run_validation,
)

IMAGE_PATTERN = r"ghcr\.io/[a-z0-9-]+/[a-z0-9._-]+@sha256:[0-9a-f]{64}"
BOOTSTRAP = ROOT / "docker/devops/environments/staging/bootstrap.php"


def check_access(runtime: dict) -> None:
    """Verify the published loopback route and the generated WP application password.

    Connect directly, ignoring proxy variables and refusing redirects. Credentials
    must never be forwarded to an unexpected host.
    """
    auth = runtime["WP_ADMIN_USER"] + ":" + runtime["WP_ADMIN_APP_PASSWORD"]
    client = HTTPConnection("127.0.0.1", int(runtime["WP_PORT"]), timeout=15)
    try:
        client.request(
            "GET",
            "/wp-json/wp/v2/users/me",
            headers={
                "Authorization": "Basic " + base64.b64encode(auth.encode()).decode()
            },
        )
        response = client.getresponse()
        if (
            response.status != 200
            or json.load(response).get("slug") != runtime["WP_ADMIN_USER"]
        ):
            raise ValueError("Staging application authentication failed")
    finally:
        client.close()


@contextmanager
def deploy(image: str, evidence=None):
    """Yield a live shop's runtime settings for validation within this job only."""
    if not re.fullmatch(IMAGE_PATTERN, image):
        raise ValueError("Staging requires a GHCR digest")
    observer = {"on_removed": evidence.removed} if evidence else {}
    with packaged_store(image, staging=True, **observer) as (wp, runtime):
        print("Configuring synthetic store and disposable credentials.", flush=True)
        credentials = json.loads(
            wp("eval-file", "-", stdin=BOOTSTRAP.read_text(encoding="utf-8"))
        )
        for key in ("WC_KEY", "WC_SECRET", "WP_ADMIN_APP_PASSWORD"):
            if not isinstance(credentials.get(key), str) or not credentials[key]:
                raise ValueError("Incomplete bootstrap credentials")
            runtime[key] = credentials[key]
        check_access(runtime)
        print(
            f"Staging verified at http://127.0.0.1:{runtime['WP_PORT']} for {image}",
            flush=True,
        )
        yield runtime


def main(argv=None):
    """Run one deployment mode, keeping validation inside the owned stack."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "image", help="Previously pulled application@sha256:... reference"
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--hold", action="store_true", help="Wait for Enter during a local rehearsal"
    )
    mode.add_argument(
        "--validate", action="store_true", help="Check framework access before teardown"
    )
    mode.add_argument(
        "--release-api",
        action="store_true",
        help="Check framework access, then run Staging Smoke, Contract and Integration",
    )
    mode.add_argument(
        "--release",
        action="store_true",
        help="Run the runtime probe, API and selected Chromium journeys on one shop",
    )
    parser.add_argument(
        "--evidence-dir",
        help="New directory for --release JSON, Markdown and JUnit results",
    )
    parser.add_argument(
        "--allure-export-dir",
        type=Path,
        help="New, separate directory for optional checked Staging results",
    )
    args = parser.parse_args(argv)
    destination = args.allure_export_dir
    if destination:
        if not args.release or not args.evidence_dir:
            parser.error("--allure-export-dir requires --release and --evidence-dir")
        mandatory = Path(args.evidence_dir).resolve()
        if (
            destination.exists()
            or destination.is_symlink()
            or destination.resolve().is_relative_to(mandatory)
            or mandatory.is_relative_to(destination.resolve())
        ):
            parser.error("Use a new Allure directory separate from release evidence")
    evidence = None
    if args.evidence_dir:
        if not args.release or not re.fullmatch(IMAGE_PATTERN, args.image):
            parser.error("Evidence requires --release with a GHCR digest")
        evidence = Evidence(args.evidence_dir, args.image, [*API_TIMEOUTS, "UI"])
    options = {"evidence": evidence} if evidence else {}
    cases = [] if destination else None
    runtime = None
    completed = False
    if args.hold and os.environ.get("GITHUB_ACTIONS"):
        parser.error("--hold is local only")
    try:
        with deploy(args.image, **options) as runtime:
            if destination:
                options["observations"] = cases
            if evidence:
                evidence.data.update(deployment="PASS", runtime="INCOMPLETE")
            if args.validate or args.release_api or args.release:
                run_validation(runtime)
                if evidence:
                    evidence.data["runtime"] = "PASS"
            if args.release_api or args.release:
                run_api_validation(runtime, **options)
            if args.release:
                run_ui_validation(runtime, **options)
            if args.hold:
                input("Press Enter to remove this temporary Staging project. ")
        completed = True
    except ValidationError as error:
        raise SystemExit(str(error)) from None
    except subprocess.SubprocessError:
        raise SystemExit(
            "Staging Docker operation failed. Check provisioning and cleanup."
        ) from None
    finally:
        if evidence:
            evidence.save(completed)
            if destination:
                # This boundary must never replace a release exception or exit code.
                try:
                    from scripts.staging_reporting import publish_local

                    status = publish_local(destination, evidence.data, runtime, cases)
                except Exception:
                    status = "FAILED"
                print(f"Staging reporting: {status}", flush=True)


if __name__ == "__main__":
    main()
