"""Publish the already verified main-branch image and record its registry digest.

Only an existing GHCR package with verified visibility can receive the image.
An API error, unexpected visibility or ambiguous digest blocks the manifest.
"""

import json
import os
import re
import subprocess
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from public_image import verify_public_image


class PublicationError(RuntimeError):
    """A safe, actionable error for the Actions log, without raw token-bearing output."""


ACCESS_HINT = (
    "Check Set up job → GITHUB_TOKEN Permissions for Packages: write, "
    "and Package settings → Manage Actions access "
    "for this repository (Write)."
)


def destination(repo: str) -> tuple[str, str]:
    """Accept a single GHCR name under this owner. Only explicit public opts in."""
    package = os.environ.get("GHCR_CANDIDATE_PACKAGE", f"{repo}-woocommerce-candidate")
    expected = os.environ.get("GHCR_CANDIDATE_VISIBILITY", "private")
    if not re.fullmatch(r"[a-z0-9]+(?:[._-][a-z0-9]+)*", package):
        raise PublicationError(
            "Invalid GHCR_CANDIDATE_PACKAGE. Use a lowercase package name only."
        )
    if expected not in ("private", "public"):
        raise PublicationError("GHCR_CANDIDATE_VISIBILITY must be public or private.")
    return package, expected


def require_visibility(
    url: str, token: str, expected: str, *, access_hint: str = ACCESS_HINT
) -> None:
    """Fail closed on missing, inaccessible or mismatched package metadata."""
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urlopen(request, timeout=30) as response:
            package = json.load(response)
    except HTTPError as exc:
        if exc.code == 401:
            raise PublicationError(
                "GitHub API authentication failed (401). Check GITHUB_TOKEN."
            ) from None
        if exc.code == 403:
            raise PublicationError(
                f"Package metadata authorization failed (403). {access_hint}"
            ) from None
        raise PublicationError(
            f"Cannot verify package visibility (HTTP {exc.code}). "
            "Check the package name and repository access. No candidate accepted."
        ) from None
    except (URLError, TimeoutError, ValueError) as exc:
        raise PublicationError(
            f"Cannot verify package visibility ({type(exc).__name__})."
        ) from None
    visibility = package.get("visibility") if isinstance(package, dict) else None
    if visibility != expected:
        state = (
            visibility if visibility in ("public", "private", "internal") else "unknown"
        )
        raise PublicationError(
            f"Package visibility is {state}, expected {expected}. Check the destination and policy."
        )
    print(f"GitHub confirmed {expected} package visibility.", flush=True)


def docker_command(
    docker: list[str],
    stage: str,
    *args: str,
    stdin: str | None = None,
    access_hint: str = ACCESS_HINT,
) -> str:
    """Run Docker without echoing credentials, daemon diagnostics or registry responses."""
    print(stage, flush=True)
    try:
        result = subprocess.run(
            [*docker, *args], input=stdin, text=True, capture_output=True
        )
    except OSError as exc:
        raise PublicationError(
            f"{stage} failed to start Docker ({type(exc).__name__})."
        ) from None
    if not result.returncode:
        return result.stdout
    diagnostic = (result.stdout + "\n" + result.stderr).lower()
    # Match status codes as words so a layer digest containing "403" cannot
    # turn a network outage into a misleading permissions diagnosis.
    if re.search(r"\b(unauthorized|authentication required|401)\b", diagnostic):
        reason = "Registry authentication failed. Check the job token and GitHub actor."
    elif re.search(r"\b(denied|forbidden|insufficient_scope|403)\b", diagnostic):
        reason = f"Registry authorization denied. {access_hint}"
    else:
        reason = f"Docker exited with code {result.returncode}. Check Docker and registry availability."
    raise PublicationError(f"{stage} failed. {reason}")


def pushed_digest(output: str, tag: str) -> str:
    """Read the exact tag's registry receipt, never a layer ID or local ID."""
    matches = re.findall(
        rf"^{re.escape(tag)}: digest: (sha256:[0-9a-f]{{64}}) size: \d+\s*$",
        output,
        re.MULTILINE,
    )
    if len(matches) != 1:
        raise PublicationError(
            "Image publication unverified. Expected one SHA-256 registry receipt for this tag."
        )
    return matches[0]


def main() -> None:
    """Publish with a disposable Docker login and verify the digest by pulling it."""
    if (
        os.environ["GITHUB_EVENT_NAME"] != "push"
        or os.environ["GITHUB_REF"] != "refs/heads/main"
    ):
        raise PublicationError("Candidates require a push to main")
    repository = os.environ["GITHUB_REPOSITORY"]
    owner, repo = repository.lower().split("/")
    package, expected = destination(repo)
    account = {"Organization": "orgs", "User": "users"}[os.environ["OWNER_TYPE"]]
    url = f"https://api.github.com/{account}/{owner}/packages/container/{package}"
    sha = os.environ["GITHUB_SHA"]
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    image = f"ghcr.io/{owner}/{package}"
    tag = f"sha-{sha}-{run}-{attempt}"
    local = f"wc-candidate:{sha}"
    token = os.environ.pop("GH_TOKEN", "")
    if not token:
        raise PublicationError(
            "Authentication unavailable. Pass github.token as GH_TOKEN."
        )
    print(f"Candidate destination: {image}:{tag}", flush=True)
    if expected == "public":
        if os.environ.get("SOURCE_VISIBILITY") != "public":
            raise PublicationError(
                "Public candidates require a confirmed public source repository."
            )
        try:
            verify_public_image(local, repository, sha)
        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
            tarfile.TarError,
            subprocess.SubprocessError,
        ):
            raise PublicationError(
                "Public image verification failed. Review Docker availability, image layers, "
                "labels and build metadata before publication."
            ) from None
        print("Verified public application layers and build metadata.", flush=True)
    require_visibility(url, token, expected)

    # Keep credentials out of argv, the checkout, the build and uploaded files.
    with TemporaryDirectory() as config:
        docker = ["docker", "--config", config]
        docker_command(
            docker,
            "GHCR authentication",
            "login",
            "ghcr.io",
            "-u",
            os.environ["GITHUB_ACTOR"],
            "--password-stdin",
            stdin=token,
        )
        docker_command(docker, "Tag verified image", "tag", local, f"{image}:{tag}")
        receipt = docker_command(
            docker, "Publish candidate image", "push", f"{image}:{tag}"
        )
        try:
            require_visibility(url, token, expected)
        except PublicationError as exc:
            raise PublicationError(
                f"Image already pushed. Inspect package access immediately. {exc}"
            ) from None
        digest = pushed_digest(receipt, tag)
        reference = f"{image}@{digest}"
        docker_command(docker, "Pull candidate by digest", "pull", reference)
        ids = docker_command(
            docker,
            "Compare registry and local image IDs",
            "image",
            "inspect",
            "--format",
            "{{.Id}}",
            local,
            reference,
        ).splitlines()
        if len(ids) != 2 or not ids[0] or ids[0] != ids[1]:
            raise PublicationError(
                "Registry image differs from the verified local image"
            )

    versions = Path("docker/dev/application/versions.env").read_text(encoding="utf-8")
    manifest = {
        "status": "candidate",
        "visibility": expected,
        "repository": repository,
        "commit": sha,
        "run_id": run,
        "attempt": attempt,
        "tag": tag,
        "digest": digest,
        "image": reference,
        "versions": dict(
            line.split("=", 1) for line in versions.splitlines() if "_VERSION=" in line
        ),
    }
    Path("candidate.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    # Bind the downstream job to this publication, including on a failed-job
    # rerun where the consumer's GITHUB_RUN_ATTEMPT may have increased.
    if output := os.getenv("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as stream:
            stream.write(f"digest={digest}\nattempt={attempt}\n")
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        summary.write(
            f"## WooCommerce candidate only\n\nCommit `{sha}`\n\n`{reference}`\n"
        )


if __name__ == "__main__":
    try:
        main()
    except PublicationError as exc:
        print(f"::error title=GHCR candidate publication::{exc}")
        raise SystemExit(1) from None
