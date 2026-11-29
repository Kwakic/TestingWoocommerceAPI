import json
from pathlib import Path

import pytest

from EcommerceAPI.plugins.test_execution_lock import (
    ExecutionLockError,
    acquire_execution_lock,
    release_execution_lock,
    project_lock_root,
    verify_host_stack,
)


pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]


def test_execution_lock_rejects_a_second_owner(tmp_path: Path) -> None:
    token = acquire_execution_lock(tmp_path, mode="test")

    with pytest.raises(ExecutionLockError, match="Another test execution"):
        acquire_execution_lock(tmp_path, mode="second-test")

    assert release_execution_lock(tmp_path, token)


def test_execution_lock_can_only_be_released_by_its_owner(tmp_path: Path) -> None:
    token = acquire_execution_lock(tmp_path, mode="test")

    assert not release_execution_lock(tmp_path, "not-the-owner")
    assert (tmp_path / ".test-execution.lock").is_dir()
    assert release_execution_lock(tmp_path, token)


def test_checkouts_lock_the_project_selected_in_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("API_ENV", "test")
    monkeypatch.delenv("COMPOSE_PROJECT_NAME", raising=False)
    roots = []
    for checkout_name, project in (
        ("first", "qa-a"),
        ("second", "qa-b"),
        ("third", "qa-a"),
    ):
        checkout = tmp_path / checkout_name
        checkout.mkdir()
        (checkout / ".env").write_text(
            f"COMPOSE_PROJECT_NAME={project}\n", encoding="utf-8"
        )
        roots.append(project_lock_root(checkout))
    assert roots[0] == roots[2]
    assert roots[0] != roots[1]


def test_conflicting_exported_project_is_refused(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("COMPOSE_PROJECT_NAME=qa-a\n", encoding="utf-8")
    monkeypatch.setenv("API_ENV", "test")
    monkeypatch.setenv("COMPOSE_PROJECT_NAME", "qa-b")
    with pytest.raises(ExecutionLockError, match="disagrees"):
        project_lock_root(tmp_path)


def test_only_host_profile_uses_the_published_port(monkeypatch):
    from EcommerceAPI.src.configs.config_loader import local_stack_url

    monkeypatch.setenv("WP_PORT", "8765")
    for path in ("/wp-json/wc/v3/", "/graphql", "/"):
        assert (
            local_stack_url("test", f"http://localhost:8080{path}")
            == f"http://localhost:8765{path}"
        )
        assert (
            local_stack_url("ci", f"http://localhost:8080{path}")
            == f"http://localhost:8080{path}"
        )
        assert (
            local_stack_url("docker", f"http://wordpress{path}")
            == f"http://wordpress{path}"
        )


@pytest.mark.parametrize("profile", ["test", "TEST", " Test "])
def test_equivalent_profiles_share_routes_and_lock(tmp_path, monkeypatch, profile):
    from EcommerceAPI.src.configs.config_graphql import get_graphql_host
    from EcommerceAPI.src.configs.config_loader import get_api_host
    from EcommerceAPI.src.configs.runtime_config import get_config
    from tests.ui.fixtures.browser import ui_base_url

    (tmp_path / ".env").write_text("COMPOSE_PROJECT_NAME=qa-b\n")
    monkeypatch.setenv("API_ENV", profile)
    monkeypatch.setenv("WP_PORT", "8181")
    monkeypatch.delenv("COMPOSE_PROJECT_NAME", raising=False)
    monkeypatch.setattr("EcommerceAPI.src.configs.runtime_config._config_cache", None)
    assert get_config().ENV == "test"
    assert get_api_host("orders") == "http://localhost:8181/wp-json/wc/v3/"
    assert get_graphql_host() == "http://localhost:8181/graphql"
    assert ui_base_url.__wrapped__() == "http://localhost:8181/"
    assert project_lock_root(tmp_path).name == "ecommerceapi-qa-b"


@pytest.fixture
def host_stack(tmp_path, monkeypatch):
    """Supply Docker inspection data without a daemon or a live database."""
    from EcommerceAPI.plugins import test_execution_lock as plugin

    project = "qa-b"
    monkeypatch.setenv("API_ENV", "test")
    for key, val in {
        "WP_PORT": "8181",
        "MYSQL_HOST_PORT": "3311",
        "DB_PORT": "3311",
        "DB_HOST": "127.0.0.1",
        "DB_DATABASE": "wordpress",
        "COMPOSE_PROJECT_NAME": project,
    }.items():
        monkeypatch.setenv(key, val)
    monkeypatch.delenv("DB_SOCKET", raising=False)
    (tmp_path / ".env").write_text(
        f"COMPOSE_PROJECT_NAME={project}\nWP_PORT=8181\nMYSQL_HOST_PORT=3311\n"
    )
    state = {"wordpress": ("80/tcp", "8181"), "db": ("3306/tcp", "3311")}
    addresses = ["127.0.0.1"]

    def inspect(cmd, **kwargs):
        if cmd[-1] == "MYSQL_DATABASE":
            return "wordpress\n"
        if cmd[1] == "compose":
            return "wordpress-id\ndb-id\n"
        rows = []
        for service, (internal, port) in state.items():
            bindings = [{"HostPort": port, "HostIp": ip} for ip in addresses]
            rows.append(f"{tmp_path}\t{service}\t{json.dumps({internal: bindings})}")
        return "\n".join(rows)

    monkeypatch.setattr(plugin.subprocess, "check_output", inspect)
    return state, addresses


def test_named_routes_require_exclusive_loopback(host_stack, tmp_path):
    state, addresses = host_stack
    verify_host_stack(tmp_path)
    addresses.append("0.0.0.0")
    with pytest.raises(ExecutionLockError, match="loopback"):
        verify_host_stack(tmp_path)
    addresses.pop()
    state["db"] = ("3306/tcp", "3306")
    with pytest.raises(ExecutionLockError, match="port"):
        verify_host_stack(tmp_path)


@pytest.mark.parametrize(
    "key,value",
    [
        ("WP_PORT", "8080"),
        ("MYSQL_HOST_PORT", "3306"),
        ("DB_PORT", "3306"),
        ("DB_HOST", "other-db"),
        ("DB_DATABASE", "unrelated_schema"),
        ("DB_SOCKET", "/tmp/mysql.sock"),
    ],
)
def test_live_host_rejects_conflicting_routes(
    host_stack, tmp_path, monkeypatch, key, value
):
    monkeypatch.setenv(key, value)
    with pytest.raises(ExecutionLockError):
        verify_host_stack(tmp_path)


def test_legacy_default_requires_its_own_services(host_stack, tmp_path, monkeypatch):
    state, addresses = host_stack
    (tmp_path / ".env").write_text("DB_PORT=3306\n")
    for key in ("COMPOSE_PROJECT_NAME", "WP_PORT", "MYSQL_HOST_PORT"):
        monkeypatch.delenv(key)
    monkeypatch.setenv("DB_PORT", "3306")
    addresses[:] = ["0.0.0.0", "::"]
    state.update(wordpress=("80/tcp", "8080"), db=("3306/tcp", "3306"))
    verify_host_stack(tmp_path)
    monkeypatch.setenv("WP_PORT", "8181")
    with pytest.raises(ExecutionLockError, match="ports"):
        verify_host_stack(tmp_path)


def test_missing_project_cannot_inherit_named_routes(host_stack, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("WP_PORT=8181\nMYSQL_HOST_PORT=3311\n")
    monkeypatch.delenv("COMPOSE_PROJECT_NAME")
    with pytest.raises(ExecutionLockError, match="named stack"):
        verify_host_stack(tmp_path)


def test_controller_requires_make_lock_token_workers_share_it(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from EcommerceAPI.plugins import test_execution_lock as plugin

    monkeypatch.setenv("API_ENV", "TeSt")
    monkeypatch.setenv(plugin.MAKE_LOCK_HELD_ENV, "1")
    monkeypatch.setattr(plugin, "project_lock_root", lambda _: tmp_path)
    token = acquire_execution_lock(tmp_path, mode="make")
    try:
        controller = SimpleNamespace(rootpath=tmp_path)
        monkeypatch.delenv("WC_STACK_LOCK_TOKEN", raising=False)
        with pytest.raises(pytest.exit.Exception, match="Another test execution"):
            plugin.pytest_configure(controller)
        monkeypatch.setenv("WC_STACK_LOCK_TOKEN", token)
        plugin.pytest_configure(controller)
        plugin.pytest_unconfigure(controller)
        plugin.pytest_configure(SimpleNamespace(workerinput={}, rootpath=tmp_path))
        assert (tmp_path / plugin.LOCK_DIRECTORY).exists()
    finally:
        assert release_execution_lock(tmp_path, token)
