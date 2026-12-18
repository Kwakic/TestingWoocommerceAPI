"""Run QA checks while the caller owns the temporary Staging deployment.

The child starts with a fresh framework configuration cache. Only the runtime
probe is enabled in 2B.1. No Compose commands or deployment secrets live here.
"""

import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_IDENTITY = {
    "API_ENV": "staging",
    "DB_HOST": "127.0.0.1",
    "DB_DATABASE": "wc_staging",
    "DB_USER": "staging",
    "DB_TABLE_PREFIX": "wp_",
    "WP_ADMIN_USER": "staging_admin",
    "UI_ADMIN_USERNAME": "staging_admin",
}
SECRETS = (
    "DB_PASSWORD",
    "WC_KEY",
    "WC_SECRET",
    "WP_ADMIN_APP_PASSWORD",
    "UI_ADMIN_PASSWORD",
)
CHECKS = ("targets", "database", "REST", "GraphQL", "Playwright")


class ValidationError(RuntimeError):
    """A safe, user-facing reason why validation could not be completed."""


def validation_environment(runtime: dict[str, str]) -> dict[str, str]:
    """Validate deploy() output and construct a private child environment.

    Never merge arbitrary caller settings. Proxy, dotenv, pytest, credentials
    and endpoint overrides from a developer shell could redirect this check.
    """
    for key, expected in RUNTIME_IDENTITY.items():
        if runtime.get(key) != expected:
            raise ValidationError(f"Unexpected Staging setting: {key}")
    for key in SECRETS:
        value = runtime.get(key)
        if not isinstance(value, str) or not value.strip() or "\0" in value:
            raise ValidationError(f"Missing or invalid Staging setting: {key}")
    project = runtime.get("COMPOSE_PROJECT_NAME")
    if not isinstance(project, str) or not re.fullmatch(
        "wc-staging-[0-9a-f]{20}", project
    ):
        raise ValidationError("Invalid Staging project")
    for key in ("WP_PORT", "DB_PORT"):
        port = runtime.get(key)
        if (
            not isinstance(port, str)
            or not re.fullmatch("[1-9][0-9]{0,4}", port)
            or int(port) > 65535
        ):
            raise ValidationError(f"Invalid Staging port: {key}")
    if runtime["WP_PORT"] == runtime["DB_PORT"]:
        raise ValidationError(
            "Staging requires distinct application and database ports"
        )

    # Keep OS and browser discovery working on Linux and Windows Git Bash.
    system = (
        "PATH",
        "HOME",
        "USERPROFILE",
        "SYSTEMROOT",
        "WINDIR",
        "COMSPEC",
        "TEMP",
        "TMP",
        "TMPDIR",
        "LOCALAPPDATA",
        "APPDATA",
        "XDG_CACHE_HOME",
        "PLAYWRIGHT_BROWSERS_PATH",
    )
    env = {key: os.environ[key] for key in system if key in os.environ}
    env.update(RUNTIME_IDENTITY)
    for key in (*SECRETS, "COMPOSE_PROJECT_NAME", "WP_PORT", "DB_PORT"):
        env[key] = runtime[key]
    env.update(
        AUTH_TYPE="oauth1",
        GRAPHQL_AUTH_TYPE="basic",
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        ENABLE_STRUCTURED_LOGS="false",
        AUTO_ALLURE_REPORT="false",
    )
    return env


def run_validation(runtime: dict[str, str]) -> None:
    """Execute the fixed runtime probe or raise ValidationError before teardown.

    This diagnostic must leave existing reports alone. Load only its explicit
    fixtures, without the repository's normal reporting hooks or disk cache.
    Never relay raw subprocess output, even on failure or timeout.
    """
    env = validation_environment(runtime)
    command = [
        sys.executable,
        "-m",
        "pytest",
        "--noconftest",
        "-p",
        "no:cacheprovider",
        "-p",
        "no:logging",
        "-o",
        "addopts=",
        "--tb=no",
        "-s",
        "-q",
        "scripts/staging_probe.py",
    ]
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=180,
        )
    except subprocess.TimeoutExpired:
        raise ValidationError(
            "Staging runtime check timed out after 180 seconds"
        ) from None
    except OSError:
        raise ValidationError("Could not start Staging pytest process") from None

    # A skipped probe can return exit code zero. Require explicit evidence
    # for each client as well as a successful pytest teardown.
    lines = result.stdout.splitlines()
    for check in CHECKS:
        if f"verified:{check}".encode() not in lines:
            raise ValidationError(
                f"Staging runtime incomplete at {check} (pytest exit {result.returncode})"
            )
        print(f"Staging runtime verified: {check}", flush=True)
    if result.returncode:
        raise ValidationError(
            f"Staging runtime pytest failed (exit {result.returncode})"
        )
