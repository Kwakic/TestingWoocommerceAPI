"""Publish the already verified main-branch image and record its registry digest.

Only continuous-delivery.yml calls this script. It deliberately has no build
or deployment path. An API error, unexpected visibility or ambiguous digest
fails the job before the candidate manifest is written.
"""

import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def require_private(url: str, token: str, *, allow_new: bool = False) -> None:
    """Reject existing public/internal packages and unverifiable responses.

    GHCR creates a new container package as private. Allow 404 only before
    creation, then require positive confirmation even for the first push.
    """
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    try:
        with urlopen(request, timeout=30) as response:
            package = json.load(response)
    except HTTPError as exc:
        if allow_new and exc.code == 404:
            return
        raise
    if package.get("visibility") != "private":
        raise RuntimeError("The target GHCR package must be private")


def pushed_digest(output: str, tag: str) -> str:
    """Read the exact tag's registry receipt, never a layer ID or local ID."""
    matches = re.findall(
        rf"^{re.escape(tag)}: digest: (sha256:[0-9a-f]{{64}}) size: \d+\s*$",
        output,
        re.MULTILINE,
    )
    if len(matches) != 1:
        raise ValueError("Expected one SHA-256 registry receipt for this candidate")
    return matches[0]


def main() -> None:
    """Publish with a disposable Docker login and verify the digest by pulling it."""
    if (
        os.environ["GITHUB_EVENT_NAME"] != "push"
        or os.environ["GITHUB_REF"] != "refs/heads/main"
    ):
        raise RuntimeError("Candidates require a push to main")
    repository = os.environ["GITHUB_REPOSITORY"]
    owner, repo = repository.lower().split("/")
    package = f"{repo}-woocommerce"
    account = {"Organization": "orgs", "User": "users"}[os.environ["OWNER_TYPE"]]
    url = f"https://api.github.com/{account}/{owner}/packages/container/{package}"
    sha = os.environ["GITHUB_SHA"]
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["GITHUB_RUN_ATTEMPT"]
    image = f"ghcr.io/{owner}/{package}"
    tag = f"sha-{sha}-{run}-{attempt}"
    local = f"wc-candidate:{sha}"
    token = os.environ.pop("GH_TOKEN")
    require_private(url, token, allow_new=True)

    # Keep credentials out of argv, the checkout, the build and uploaded files.
    with TemporaryDirectory() as config:
        docker = ["docker", "--config", config]
        subprocess.run(
            [
                *docker,
                "login",
                "ghcr.io",
                "-u",
                os.environ["GITHUB_ACTOR"],
                "--password-stdin",
            ],
            input=token,
            text=True,
            check=True,
        )
        subprocess.run([*docker, "tag", local, f"{image}:{tag}"], check=True)
        receipt = subprocess.check_output(
            [*docker, "push", f"{image}:{tag}"], text=True
        )
        require_private(url, token)
        digest = pushed_digest(receipt, tag)
        reference = f"{image}@{digest}"
        subprocess.run([*docker, "pull", reference], check=True)
        ids = subprocess.check_output(
            [*docker, "image", "inspect", "--format", "{{.Id}}", local, reference],
            text=True,
        ).splitlines()
        if len(ids) != 2 or ids[0] != ids[1]:
            raise RuntimeError("Registry image differs from the verified local image")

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
    main()
