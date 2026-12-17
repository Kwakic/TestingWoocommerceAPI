"""Verify the current run's candidate before Staging provisions any services.

The manifest is input, never a source of policy or shell commands. Reconstruct
the permitted image from the checkout, publisher outputs and workflow policy.
"""

import json
import os
import re
import sys
from pathlib import Path
from functools import partial
from tempfile import TemporaryDirectory

from publish_candidate import (
    PublicationError,
    destination,
    docker_command,
    require_visibility,
)

READ_HINT = "Check packages: read and this repository's Actions access to the package."


def validate(manifest: dict, versions: dict) -> str:
    """Return only the expected GHCR digest reference or reject the handoff."""
    repository = os.environ["GITHUB_REPOSITORY"]
    owner, repo = repository.lower().split("/")
    package, visibility = destination(repo)
    sha = os.environ["GITHUB_SHA"]
    run = os.environ["GITHUB_RUN_ID"]
    attempt = os.environ["CANDIDATE_ATTEMPT"]
    digest = os.environ["CANDIDATE_DIGEST"]
    if not (
        os.environ["GITHUB_EVENT_NAME"] == "push"
        and os.environ["GITHUB_REF"] == "refs/heads/main"
        and re.fullmatch("[a-f0-9]{40}", sha)
        and re.fullmatch("sha256:[a-f0-9]{64}", digest)
        and re.fullmatch("[1-9][0-9]*", attempt)
        and int(attempt) <= int(os.environ["GITHUB_RUN_ATTEMPT"])
    ):
        raise PublicationError(
            "Invalid producer identity or missing candidate outputs."
        )
    image = f"ghcr.io/{owner}/{package}@{digest}"
    expected = {
        "status": "candidate",
        "visibility": visibility,
        "repository": repository,
        "commit": sha,
        "run_id": run,
        "attempt": attempt,
        "tag": f"sha-{sha}-{run}-{attempt}",
        "digest": digest,
        "image": image,
        "versions": versions,
    }
    if not isinstance(manifest, dict):
        raise PublicationError("Expected a candidate JSON object.")
    for key, value in expected.items():
        if manifest.get(key) != value:
            raise PublicationError(f"Candidate mismatch in {key}. Deployment blocked.")
    return image


def pull(image: str) -> None:
    """Authenticate private reads in a disposable config and verify local identity."""
    owner, repo = os.environ["GITHUB_REPOSITORY"].lower().split("/")
    package, visibility = destination(repo)
    account = {"Organization": "orgs", "User": "users"}[os.environ["OWNER_TYPE"]]
    token = os.environ.pop("GH_TOKEN")
    require_visibility(
        f"https://api.github.com/{account}/{owner}/packages/container/{package}",
        token,
        visibility,
        access_hint=READ_HINT,
    )
    with TemporaryDirectory() as config:
        run = partial(
            docker_command, ["docker", "--config", config], access_hint=READ_HINT
        )
        if visibility == "private":
            run(
                "GHCR read login",
                "login",
                "ghcr.io",
                "-u",
                os.environ["GITHUB_ACTOR"],
                "--password-stdin",
                stdin=token,
            )
        run("Retrieve Staging image", "pull", image)
        (info,) = json.loads(run("Verify image identity", "image", "inspect", image))
    labels = info["Config"]["Labels"]
    if (
        image not in info["RepoDigests"]
        or labels.get("org.opencontainers.image.revision") != os.environ["GITHUB_SHA"]
        or labels.get("org.opencontainers.image.source")
        != "https://github.com/" + os.environ["GITHUB_REPOSITORY"]
    ):
        raise PublicationError(
            "Pulled image does not match the candidate revision or digest."
        )


def main(path: Path) -> None:
    """Expose the validated reference to later steps only after successful readback."""
    versions = Path("docker/dev/application/versions.env").read_text(encoding="utf-8")
    image = validate(
        json.loads(path.read_text(encoding="utf-8")),
        dict(
            line.split("=", 1) for line in versions.splitlines() if "_VERSION=" in line
        ),
    )
    pull(image)
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
        output.write(f"image={image}\n")
    print(f"Verified Staging candidate {image}")


if __name__ == "__main__":
    try:
        main(Path(sys.argv[1]))
    except PublicationError as exc:
        raise SystemExit(f"Staging retrieval failed. {exc}") from None
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise SystemExit(
            f"Invalid candidate or registry metadata ({type(exc).__name__})."
        ) from None
