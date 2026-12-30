"""Prevent local host and Docker test runs from sharing a mutable environment.

The Docker runner temporarily changes the local WordPress home URLs so OAuth
requests use the Docker service hostname. A per-Compose-project lock prevents a
host pytest session from using that same WordPress environment at the same
time. The Makefile owns the lock for its managed workflows; direct pytest
sessions acquire and release it here. Root conftest.py loads this runtime
plugin. Its unit tests live in tests/shared/unit_tests/execution/test_execution_lock.py.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from dotenv import dotenv_values

from EcommerceAPI.src.utils.env_utils import active_profile


DEFAULT_PROJECT = "wc-testing-woocommerce-api"
RECOVERY_FILE = ".env.wp-url-recovery"
LOCK_DIRECTORY = ".test-execution.lock"
LOCK_OWNER_FILE = "owner.txt"
MAKE_LOCK_HELD_ENV = "TEST_EXECUTION_LOCK_HELD_BY_MAKE"

_active_locks: dict[int, tuple[Path, str]] = {}


class ExecutionLockError(RuntimeError):
    """Raised when another test execution already owns the local lock."""


def _read_lock_owner(lock_path: Path) -> str:
    owner_path = lock_path / LOCK_OWNER_FILE
    try:
        return owner_path.read_text(encoding="utf-8").strip()
    except OSError:
        return "owner metadata is not available yet"


def acquire_execution_lock(root: Path, mode: str = "pytest") -> str:
    """Create the repository lock directory atomically and return its token."""
    lock_path = root / LOCK_DIRECTORY

    try:
        lock_path.mkdir()
    except FileExistsError as exc:
        raise ExecutionLockError(
            f"Another test execution holds {lock_path}. "
            f"Owner: {_read_lock_owner(lock_path)}. "
            "Wait for it to finish. If it was interrupted, verify no test is "
            "running before removing the stale lock directory."
        ) from exc

    token = uuid.uuid4().hex
    owner_text = f"token={token}\n" f"pid={os.getpid()}\n" f"mode={mode}\n"
    try:
        (lock_path / LOCK_OWNER_FILE).write_text(owner_text, encoding="utf-8")
    except OSError:
        lock_path.rmdir()
        raise

    return token


def release_execution_lock(root: Path, token: str) -> bool:
    """Release the lock only when its owner token matches this process."""
    lock_path = root / LOCK_DIRECTORY
    owner_path = lock_path / LOCK_OWNER_FILE

    try:
        owner = owner_path.read_text(encoding="utf-8")
    except OSError:
        return False

    if f"token={token}\n" not in owner:
        return False

    try:
        owner_path.unlink()
        lock_path.rmdir()
    except OSError:
        return False

    return True


def checkout_project(settings: dict) -> str:
    project = settings.get("COMPOSE_PROJECT_NAME") or DEFAULT_PROJECT
    if os.getenv("COMPOSE_PROJECT_NAME", project) != project:
        raise ExecutionLockError(
            "COMPOSE_PROJECT_NAME disagrees with this checkout's .env."
        )
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,100}", project):
        raise ExecutionLockError("Invalid Compose project name.")
    return project


def project_lock_root(checkout: Path) -> Path:
    """Use the same Compose identity as Make, including unconfigured legacy checkouts."""
    if active_profile() != "test":
        return checkout
    if (checkout / LOCK_DIRECTORY).is_dir():
        raise ExecutionLockError(
            f"Another execution holds the legacy lock in {checkout}."
        )
    project = checkout_project(dotenv_values(checkout / ".env", interpolate=False))
    shared = Path(os.environ["PUBLIC"]) if os.name == "nt" else Path("/tmp")
    return shared / f"ecommerceapi-{project}"


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config: pytest.Config) -> None:
    """Claim the stack before reporting plugins open or clean output directories."""

    # Make owns a wider lock around setup + tests for `make run` and
    # `make test-docker`; xdist workers also rely on their controller's lock.
    if hasattr(config, "workerinput"):
        return

    try:
        checkout = Path(config.rootpath)
        root = project_lock_root(checkout)
        if os.getenv(MAKE_LOCK_HELD_ENV) == "1":
            if active_profile() == "docker":
                return
            token = os.getenv("WC_STACK_LOCK_TOKEN")
            owner = _read_lock_owner(root / LOCK_DIRECTORY).splitlines()
            if token and f"token={token}" in owner:
                return
        if not root.is_dir():
            try:
                root.mkdir(mode=0o1777)
            except FileExistsError:
                pass
            else:
                if os.name != "nt":
                    root.chmod(0o1777)
        token = acquire_execution_lock(root)
    except ExecutionLockError as exc:
        pytest.exit(str(exc), returncode=2)

    _active_locks[id(config)] = (root, token)


def verify_host_stack(checkout: Path) -> None:
    """Match the effective REST/GraphQL/UI port and DB connection to the owned containers."""
    if (checkout / RECOVERY_FILE).exists():
        raise ExecutionLockError(
            "WordPress URL recovery is pending. Use make recover-urls."
        )
    settings = dotenv_values(checkout / ".env", interpolate=False)
    project = checkout_project(settings)
    named = project != DEFAULT_PROJECT
    if named and not all(settings.get(k) for k in ("WP_PORT", "MYSQL_HOST_PORT")):
        raise ExecutionLockError(
            "Named stack identity requires both persisted host ports."
        )
    wp = settings.get("WP_PORT") or "8080"
    db = settings.get("MYSQL_HOST_PORT") or "3306"
    if not named and (wp, db) != ("8080", "3306"):
        raise ExecutionLockError(
            "Custom published ports require a configured named stack."
        )
    if (os.getenv("WP_PORT") or "8080") != wp or (
        os.getenv("MYSQL_HOST_PORT") or "3306"
    ) != db:
        raise ExecutionLockError(
            "Effective published ports disagree with this checkout's .env."
        )
    if (
        os.getenv("DB_PORT") != db
        or os.getenv("DB_HOST") not in {"localhost", "127.0.0.1"}
        or os.getenv("DB_SOCKET")
    ):
        raise ExecutionLockError(
            "Host tests require this checkout's loopback MySQL endpoint."
        )
    compose = ["docker", "compose", "-p", project, "-f", "docker-compose.wp.yml"]
    ids = subprocess.check_output(
        [*compose, "ps", "-q", "wordpress", "db"], cwd=checkout, text=True
    ).split()
    if len(ids) != 2:
        raise ExecutionLockError(
            "Both services must be running. Use make up && make setup."
        )
    fields = (
        '{{index .Config.Labels "com.docker.compose.project.working_dir"}}\t'
        '{{index .Config.Labels "com.docker.compose.service"}}\t'
        "{{json .NetworkSettings.Ports}}"
    )
    rows = subprocess.check_output(
        ["docker", "inspect", "--format", fields, *ids], cwd=checkout, text=True
    )
    expected = {"wordpress": ("80/tcp", wp), "db": ("3306/tcp", db)}
    seen = set()
    for row in rows.splitlines():
        owner, service, ports = row.split("\t")
        if (
            service not in expected
            or service in seen
            or Path(owner).resolve() != checkout.resolve()
        ):
            raise ExecutionLockError(
                "Compose returned an unexpected service or checkout owner."
            )
        seen.add(service)
        internal, published = expected[service]
        mappings = json.loads(ports)
        bindings = mappings.get(internal) or []
        addresses = {entry["HostIp"] for entry in bindings}
        if not bindings or any(entry["HostPort"] != published for entry in bindings):
            raise ExecutionLockError(f"{service} publishes a different port.")
        if named and (
            addresses != {"127.0.0.1"}
            or any(v for k, v in mappings.items() if k != internal)
        ):
            raise ExecutionLockError(
                f"{service} must publish only its configured IPv4 loopback binding."
            )
        if not addresses.intersection({"127.0.0.1", "0.0.0.0"}):
            raise ExecutionLockError(
                f"{service} is unreachable through the checkout's IPv4 loopback endpoint."
            )
    if seen != set(expected):
        raise ExecutionLockError("Incomplete Compose service identity.")

    database = subprocess.check_output(
        [*compose, "exec", "-T", "db", "printenv", "MYSQL_DATABASE"],
        cwd=checkout,
        text=True,
    ).strip()
    if not database or os.getenv("DB_DATABASE") != database:
        raise ExecutionLockError(
            "Host DB_DATABASE disagrees with the running Compose database."
        )


def pytest_collection_finish(session: pytest.Session) -> None:
    if session.config.option.collectonly or active_profile() != "test":
        return
    if any(
        not (item.get_closest_marker("unit") or item.get_closest_marker("preflight"))
        for item in session.items
    ):
        try:
            verify_host_stack(Path(session.config.rootpath))
        except (
            ExecutionLockError,
            KeyError,
            ValueError,
            OSError,
            subprocess.CalledProcessError,
        ) as exc:
            pytest.exit(
                f"Could not verify this checkout's WooCommerce stack: {exc}",
                returncode=2,
            )


def pytest_unconfigure(config: pytest.Config) -> None:
    """Release a direct pytest session's lock after reporting has finished."""
    active_lock = _active_locks.pop(id(config), None)
    if active_lock is None:
        return

    root, token = active_lock
    if not release_execution_lock(root, token):
        sys.stderr.write(
            f"[WARNING] Could not safely release the test execution lock in {root}.\n"
        )
