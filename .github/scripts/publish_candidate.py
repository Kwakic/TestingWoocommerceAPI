"""Publish the already verified main-branch image and record its registry digest.

Only continuous-delivery.yml calls this script. It can initialize a package
with a README marker but never rebuilds or deploys the application. An API
error, unexpected visibility or ambiguous digest blocks the candidate manifest.
"""

import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class PublicationError(RuntimeError):
    """A safe, actionable error for the Actions log, without raw token-bearing output."""


ACCESS_HINT = (
    "Check Set up job → GITHUB_TOKEN Permissions for Packages: write, "
    "private package creation policy and Package settings → Manage Actions access "
    "for this repository (Write)."
)


def require_private(url: str, token: str, *, allow_new: bool = False) -> bool:
    """Return True only for confirmed private visibility.

    A first lookup can return 404 for an absent OR inaccessible package.
    False authorizes only an empty initialization image, never application data.
    All later lookups must confirm private visibility or raise PublicationError.
    """
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urlopen(request, timeout=30) as response:
            package = json.load(response)
    except HTTPError as exc:
        if allow_new and exc.code == 404:
            return False
        if exc.code == 401:
            raise PublicationError(
                "GitHub API authentication failed (401). Check GITHUB_TOKEN."
            ) from None
        if exc.code == 403:
            raise PublicationError(
                f"Package metadata authorization failed (403). {ACCESS_HINT}"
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
    if visibility != "private":
        state = visibility if visibility in ("public", "internal") else "unknown"
        raise PublicationError(
            f"Package visibility is {state}. Only private packages may receive candidates. "
            "Use a separate private package if this name is public."
        )
    print("GitHub confirmed private package visibility.", flush=True)
    return True


def docker_command(
    docker: list[str], stage: str, *args: str, stdin: str | None = None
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
        reason = f"Registry authorization denied. {ACCESS_HINT}"
    else:
        reason = f"Docker exited with code {result.returncode}. Check Docker and registry availability."
    raise PublicationError(f"{stage} failed. {reason}")


def initialize_package(docker: list[str], marker: str) -> None:
    """Create the package with one harmless manifest before pushing a candidate.

    A first push can store an untagged attestation before the image is accepted.
    Build from stdin with no checkout context. Only this marker uses a single
    platform push. The verified application's original attestations are preserved.
    """
    docker_command(
        docker,
        "Build package marker",
        "build",
        "--network=none",
        "--platform=linux/amd64",
        "--tag",
        marker,
        "-",
        stdin="FROM scratch\nCOPY <<EOF /README\nPackage initialization only.\nEOF\n",
    )
    docker_command(
        docker, "Initialize GHCR package", "push", "--platform=linux/amd64", marker
    )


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
    # The original -woocommerce package is public and must never be reused.
    package = f"{repo}-woocommerce-candidate"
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
    exists = require_private(url, token, allow_new=True)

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
        if not exists:
            print(
                "Initial lookup returned 404. Sending only a non-sensitive package marker."
            )
            initialize_package(docker, f"{image}:bootstrap-{run}-{attempt}")
            require_private(url, token)
        docker_command(docker, "Tag verified image", "tag", local, f"{image}:{tag}")
        receipt = docker_command(
            docker, "Publish candidate image", "push", f"{image}:{tag}"
        )
        require_private(url, token)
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

    versions = Path("docker/application/versions.env").read_text(encoding="utf-8")
    manifest = {
        "status": "candidate",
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
