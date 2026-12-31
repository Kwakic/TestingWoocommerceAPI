"""Run QA checks while the caller owns the temporary Staging deployment.

Each child starts with a fresh framework configuration cache. The runtime
probe, API suites and selected browser journeys share the same deployed site and database.
"""

import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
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
API_TIMEOUTS = {"Smoke": 300, "Contract": 600, "Integration": 1500}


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
        "scripts/staging/probe.py",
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


def _run_suite(
    suite: str, env: dict[str, str], evidence=None, observations=None
) -> bool:
    """Return whether assertions passed. Raise on unsafe or incomplete execution."""
    if evidence:
        evidence.start(suite)
    print(f"Starting Staging {suite}", flush=True)
    with TemporaryDirectory(prefix="wc-staging-qa-") as directory:
        # Isolate even fallback report paths from ordinary CI and local history.
        child = dict(
            env,
            ALLURE_RESULTS_DIR=str(Path(directory) / "allure"),
            LOG_DIR=str(Path(directory) / "logs"),
            PYTHONIOENCODING="utf-8",
        )
        if observations is not None:
            child["STAGING_OBSERVE"] = "1"
        try:
            result = subprocess.run(
                [sys.executable, "-m", "scripts.staging.suites", suite],
                cwd=ROOT,
                env=child,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                timeout=600 if suite == "UI" else API_TIMEOUTS[suite],
            )
        except subprocess.TimeoutExpired:
            if evidence:
                evidence.suites[suite]["status"] = "TIMEOUT"
            raise ValidationError(f"Staging {suite} timed out") from None
        except OSError:
            raise ValidationError(f"Could not start Staging {suite}") from None
        if observations is not None:
            try:
                from scripts.staging.reporting import receive

                observations.extend(receive(Path(directory), suite, result.stdout))
            except Exception:
                # A missing row is fatal to reporting only. Never let a later
                # successful suite hide a rejected or missing observation file.
                observations.append(None)

    # pytest diagnostics can contain headers, parameters and response bodies.
    # Allow only source identifiers and numeric outcomes into public logs.
    counts = []
    for line in result.stdout.splitlines():
        if re.fullmatch(rb"STAGING_(FAILED|SKIPPED) test_\w+ test_\w+", line):
            status, module, test = line.decode("ascii").split()
            label = "failed" if status == "STAGING_FAILED" else "skipped"
            print(f"Staging {suite} {label}: {module}::{test}", flush=True)
        if re.fullmatch(rb"STAGING_COUNTS( [0-9]+){7}", line):
            counts.append([int(n) for n in line.split()[1:]])
    if len(counts) != 1:
        raise ValidationError(f"Staging {suite} missing or ambiguous execution summary")
    selected, executed, skipped, failed, cleanup, missing, code = counts[0]
    print(
        f"Staging {suite}: selected={selected} executed={executed} skipped={skipped} "
        f"failed={failed} cleanup_failures={cleanup} missing_scopes={missing} pytest_exit={code}",
        flush=True,
    )
    if evidence and not evidence.collect(suite, result.stdout.splitlines(), counts[0]):
        raise ValidationError(f"Staging {suite} incomplete case evidence")
    if (
        result.returncode not in (0, 1)
        or result.returncode != code
        or not executed
        or (suite == "UI" and skipped)
        or executed + skipped != selected
        or missing
        or cleanup
        or bool(failed) != bool(code)
    ):
        raise ValidationError(f"Staging {suite} incomplete or unsafe to continue")
    if evidence:
        evidence.suites[suite]["status"] = "FAIL" if failed else "PASS"
    return not failed


def run_api_validation(
    runtime: dict[str, str], evidence=None, observations=None
) -> None:
    """Run after the probe. Smoke gates later suites, and failures stay failures."""
    env = validation_environment(runtime)
    failed = []
    for suite in API_TIMEOUTS:
        if not _run_suite(suite, env, evidence, observations):
            failed.append(suite)
            if suite == "Smoke":
                break
    if failed:
        raise ValidationError("Staging API validation failed: " + ", ".join(failed))


def run_ui_validation(
    runtime: dict[str, str], evidence=None, observations=None
) -> None:
    """Check all required journeys after API success, before releasing the shop."""
    if not _run_suite("UI", validation_environment(runtime), evidence, observations):
        raise ValidationError("Staging UI/E2E validation failed")
