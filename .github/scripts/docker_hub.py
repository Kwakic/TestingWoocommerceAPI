"""Prepare Docker Hub inputs before starting a CI stack or checking an image.

Use 'docker_hub.py compose' for the ordinary stack or prefix the workflow's
'docker build ...' command with this script to also fetch the pinned readiness
helpers. 'helpers' alone fetches only pinned MySQL and WP-CLI for Staging.
The temporary Docker config is discarded before bootstrap, pytest or GHCR.
"""

import os
import re
import subprocess
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

BACKOFF = (15, 30)
AUTH_HINT = (
    "Check DOCKERHUB_USERNAME and the token's validity and public read permission."
)


class InfrastructureError(RuntimeError):
    """A safe message for the Actions annotation and job summary."""


def classify(error: str) -> tuple[str, bool]:
    """Return a diagnosis and whether a short wait can plausibly help.

    Login lockouts and pull quotas can both report 429. Acting on the status
    alone would keep submitting credentials during a lockout.
    """
    message = error.lower()
    if "too many failed login attempts" in message:
        return (
            "Docker Hub login lockout (username or IP). Wait for cooldown. "
            + AUTH_HINT,
            False,
        )
    if "pull rate limit" in message or "pull limit" in message:
        return (
            "Docker Hub pull quota exhausted. Check account limits and wait for reset.",
            False,
        )
    if re.search(
        r"incorrect username|invalid (username|password|token)|unauthorized|authentication required|\b401\b",
        message,
    ):
        return "Docker Hub rejected authentication. " + AUTH_HINT, False
    if re.search(r"denied|forbidden|insufficient_scope|\b403\b", message):
        return (
            "Docker Hub denied pull access. Check token permissions and image access.",
            False,
        )
    if re.search(r"\b429\b|too many requests|toomanyrequests", message):
        return "Docker Hub temporarily throttled requests.", True
    if re.search(
        r"\b50[0234]\b|connection reset|unexpected eof|temporary failure|timed? ?out|context deadline exceeded|tls handshake timeout",
        message,
    ):
        return "Transient Docker Hub network or server failure.", True
    return (
        "Check image references, Compose configuration and Docker availability.",
        False,
    )


def execute(
    stage: str, command: list[str], env: dict, password: str | None = None
) -> None:
    """Retry transient registry failures without logging the login command or response."""
    for attempt in range(len(BACKOFF) + 1):
        try:
            result = subprocess.run(
                command,
                env=env,
                input=password,
                capture_output=True,
                text=True,
                timeout=300 if stage == "Application build" else 150,
            )
        except subprocess.TimeoutExpired:
            raise InfrastructureError(
                f"{stage} timed out. Check Docker and network availability."
            ) from None
        except OSError:
            raise InfrastructureError(
                f"{stage} could not start the Docker CLI."
            ) from None
        if result.returncode == 0:
            print(f"{stage} succeeded.", flush=True)
            return
        output = result.stdout + "\n" + result.stderr
        # A failed plugin checksum, Dockerfile instruction or WordPress.org
        # download must not trigger another build.
        if stage == "Application build" and not re.search(
            r"auth\.docker\.io|registry-1\.docker\.io|failed to (resolve source metadata|fetch (oauth|anonymous) token|resolve reference)",
            output,
            re.I,
        ):
            raise InfrastructureError(
                "Application build failed outside Docker Hub resolution. Check the Dockerfile and plugin checksums."
            )
        reason, transient = classify(output)
        if not transient or attempt == len(BACKOFF):
            raise InfrastructureError(
                f"{stage} failed after {attempt + 1} attempt(s). {reason}"
            )
        delay = BACKOFF[attempt]
        print(f"{stage}: {reason} Retrying in {delay}s.", flush=True)
        time.sleep(delay)


def prepare(args: list[str]) -> None:
    """Authenticate when configured and pull using the existing Compose definitions."""
    ordinary = args == ["compose"]
    helpers = args == ["helpers"]
    if not ordinary and not helpers and args[:2] != ["docker", "build"]:
        raise ValueError("Expected compose, helpers or docker build arguments")
    env = os.environ.copy()
    env.pop("DOCKER_AUTH_CONFIG", None)
    username = env.pop("DOCKERHUB_USERNAME", "")
    token = env.pop("DOCKERHUB_TOKEN", "")
    if bool(username) != bool(token):
        raise InfrastructureError(
            "Set both DOCKERHUB_USERNAME and DOCKERHUB_TOKEN or neither."
        )

    with TemporaryDirectory() as directory:
        # Never reuse runner credentials or write to ~/.docker. A blank Hub
        # entry avoids Docker auto-selecting a native credential store.
        env["DOCKER_CONFIG"] = directory
        Path(directory, "config.json").write_text(
            '{"auths":{"https://index.docker.io/v1/":{}}}', encoding="utf-8"
        )
        if token:
            execute(
                "Docker Hub login",
                ["docker", "login", "--username", username, "--password-stdin"],
                env,
                password=token,
            )
        else:
            print(
                "Docker Hub: anonymous public pulls with isolated configuration.",
                flush=True,
            )

        # Pull serially so a rejected request is not amplified across services.
        compose = [
            "docker",
            "compose",
            "--parallel",
            "1",
            "-f",
            "docker-compose.wp.yml",
        ]
        services = ["db", "wpcli"]
        if ordinary:
            services.append("wordpress")
        else:
            if not helpers:
                execute("Application build", args, env)
            compose.extend(["-f", "docker/shared/compose.application.yml"])
            # Compose interpolates all services even for a pull-only command.
            # No containers start here. verify_application.py supplies real
            # per-run values when creating its isolated readiness stack.
            env.update(
                CHECK_IMAGE="local:unused",
                CHECK_ROOT_PASSWORD="unused",
                CHECK_DB_PASSWORD="unused",
            )
        execute(
            "Docker Hub image pull",
            [*compose, "pull", "--policy", "missing", *services],
            env,
        )


if __name__ == "__main__":
    try:
        prepare(sys.argv[1:])
    except InfrastructureError as exc:
        print(f"::error title=Docker infrastructure::{exc}")
        if summary := os.getenv("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as stream:
                stream.write(
                    f"### Docker infrastructure failure\n\n{exc}\n\nValidation did not start in this job.\n"
                )
        raise SystemExit(1) from None
