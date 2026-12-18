"""Offline tests for the deployment-to-QA boundary. Never contact a real shop."""

from contextlib import contextmanager
from importlib import import_module
from subprocess import CompletedProcess, TimeoutExpired
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
import yaml

from scripts import staging_probe as probe
from scripts import staging_validation as runner

pytestmark = [pytest.mark.shared, pytest.mark.unit, pytest.mark.pr]
ORIGIN = "http://127.0.0.1:49153"
IMAGE = "ghcr.io/example/candidate@sha256:" + "a" * 64


@pytest.fixture
def runtime():
    """Represent only the deployment-owned values, using synthetic secrets."""
    return dict(
        API_ENV="staging",
        COMPOSE_PROJECT_NAME="wc-staging-" + "0" * 20,
        DB_DATABASE="wc_staging",
        DB_HOST="127.0.0.1",
        DB_PORT="49152",
        WP_PORT="49153",
        DB_USER="staging",
        DB_TABLE_PREFIX="wp_",
        WP_ADMIN_USER="staging_admin",
        UI_ADMIN_USERNAME="staging_admin",
        **{key: f"fake-{key}" for key in runner.SECRETS},
    )


@pytest.mark.parametrize(
    "profile", ["ci", "test", "local", "docker", "prod", "dev", ""]
)
def test_reject_other_profiles_before_launch(runtime, monkeypatch, profile):
    child = Mock()
    monkeypatch.setattr(runner.subprocess, "run", child)
    with pytest.raises(runner.ValidationError, match="API_ENV"):
        runner.run_validation(dict(runtime, API_ENV=profile))
    child.assert_not_called()


@pytest.mark.parametrize(
    "key,value",
    [
        ("COMPOSE_PROJECT_NAME", "local"),
        ("COMPOSE_PROJECT_NAME", "wc-staging-" + "f" * 19),
        ("DB_HOST", "localhost"),
        ("DB_DATABASE", "other"),
        ("DB_TABLE_PREFIX", "other_"),
        ("DB_USER", "root"),
        ("WP_ADMIN_USER", "admin"),
        ("UI_ADMIN_USERNAME", "admin"),
        ("DB_PORT", "49153"),
        ("DB_PORT", "0"),
        ("DB_PORT", "65536"),
        ("WP_PORT", "8080/path"),
        ("WP_PORT", None),
        ("WP_PORT", "-1"),
        ("WC_SECRET", " "),
    ],
)
def test_reject_misrouted_or_invalid_settings(runtime, key, value):
    with pytest.raises(runner.ValidationError):
        runner.validation_environment({**runtime, key: value})


@pytest.mark.parametrize("key", runner.SECRETS)
def test_missing_secret_cannot_be_inherited(runtime, key, monkeypatch):
    monkeypatch.setenv(key, "from-developer")
    runtime.pop(key)
    with pytest.raises(runner.ValidationError, match=key):
        runner.validation_environment(runtime)


def test_only_deployment_environment_reaches_pytest(runtime, monkeypatch, capsys):
    forbidden = (
        "ENV",
        "GH_TOKEN",
        "DB_SOCKET",
        "GRAPHQL_URL",
        "HTTPS_PROXY",
        "PYTEST_ADDOPTS",
        "PYTHONPATH",
        "UI_CUSTOMER_PASSWORD",
        "LOG_PAYLOADS",
    )
    # Keep simulated developer settings away from the test session's logging plugin.
    parent = dict.fromkeys((*forbidden, *runtime), "from-developer")
    monkeypatch.setattr(runner, "os", SimpleNamespace(environ=parent))
    lines = "\n".join(f"verified:{check}" for check in runner.CHECKS)
    result = CompletedProcess([], 0, (lines + "\nfake-WC_SECRET").encode())
    child = Mock(return_value=result)
    monkeypatch.setattr(runner.subprocess, "run", child)
    runner.run_validation(dict(runtime, DB_SOCKET="unexpected"))
    command = child.call_args.args[0]
    env = child.call_args.kwargs["env"]
    assert command[-1] == "scripts/staging_probe.py"
    assert child.call_args.kwargs["cwd"] == runner.ROOT
    assert runtime.items() <= env.items()
    assert not set(forbidden).intersection(env)
    assert parent["API_ENV"] == "from-developer"
    assert env["AUTH_TYPE"] == "oauth1" and env["GRAPHQL_AUTH_TYPE"] == "basic"
    assert env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] == "1"
    assert "fake-" not in str(command) + capsys.readouterr().out


@pytest.mark.parametrize("code", [0, 1, 2, 3, 4, 5])
def test_missing_completion_or_pytest_failure_blocks_success(
    runtime, monkeypatch, code
):
    checks = runner.CHECKS if code else runner.CHECKS[:-1]
    output = "\r\n".join(f"verified:{key}" for key in checks)
    child = Mock(return_value=CompletedProcess([], code, output.encode()))
    monkeypatch.setattr(runner.subprocess, "run", child)
    with pytest.raises(runner.ValidationError, match="exit" if code else "Playwright"):
        runner.run_validation(runtime)


@pytest.mark.parametrize("error", [OSError("private"), TimeoutExpired("private", 180)])
def test_subprocess_failures_are_sanitized(runtime, monkeypatch, error):
    monkeypatch.setattr(runner.subprocess, "run", Mock(side_effect=error))
    with pytest.raises(runner.ValidationError) as failure:
        runner.run_validation(runtime)
    assert "private" not in str(failure.value)


@pytest.mark.parametrize("mode", ["default", "hold", "validate", "failed"])
def test_single_deployment_owns_teardown(runtime, monkeypatch, mode):
    monkeypatch.syspath_prepend(str(runner.ROOT / "scripts"))
    staging = import_module("staging")
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    events = []

    @contextmanager
    def deploy(image):
        assert image == IMAGE
        events.append("deploy")
        try:
            yield runtime
        finally:
            events.append("removed")

    def validate(settings):
        assert settings is runtime
        events.append("validate")
        if mode == "failed":
            raise staging.ValidationError("blocked")

    monkeypatch.setattr(staging, "deploy", deploy)
    monkeypatch.setattr(staging, "run_validation", validate)
    monkeypatch.setattr("builtins.input", lambda _: events.append("hold"))
    if mode == "failed":
        with pytest.raises(SystemExit, match="blocked"):
            staging.main([IMAGE, "--validate"])
    else:
        staging.main([IMAGE] if mode == "default" else [IMAGE, "--" + mode])
    middle = {"default": [], "hold": ["hold"]}.get(mode, ["validate"])
    assert events == ["deploy", *middle, "removed"]


def test_workflow_uses_the_validated_digest_and_single_runtime():
    workflow = runner.ROOT / ".github/workflows/continuous-delivery.yml"
    steps = yaml.safe_load(workflow.read_text(encoding="utf-8"))["jobs"]["staging"][
        "steps"
    ]
    assert any(
        step.get("uses") == "./.github/actions/setup-python-project" for step in steps
    )
    assert "playwright install --with-deps chromium" in steps[-2]["run"]
    assert "steps.pull.outputs.image" in steps[-1]["env"]["STAGING_IMAGE"]
    assert steps[-1]["run"] == 'python scripts/staging.py "$STAGING_IMAGE" --validate'


@pytest.fixture
def configured(runtime, monkeypatch):
    """Resolve real framework endpoints without polluting another test's cache."""
    from EcommerceAPI.src.configs import runtime_config

    monkeypatch.setattr(runtime_config, "_config_cache", None)
    for key, value in runner.validation_environment(runtime).items():
        monkeypatch.setenv(key, value)
    return ORIGIN + "/"


def test_real_clients_resolve_this_shop(configured):
    from EcommerceAPI.src.integrations.woocommerce import service_identity

    assert probe._targets(configured) == (
        ORIGIN + "/wp-json/wc/v3/",
        ORIGIN + "/graphql",
    )
    assert service_identity("rest").method == "oauth1"
    assert service_identity("graphql").method == "basic"


@pytest.mark.parametrize(
    "client", ["rest", "graphql", "browser", "cached_profile", "empty"]
)
def test_one_wrong_route_blocks_access(configured, monkeypatch, client):
    other = "https://example.invalid/"
    if client == "rest":
        original = probe.get_api_host
        monkeypatch.setattr(
            probe,
            "get_api_host",
            lambda name: other if name == "products" else original(name),
        )
    elif client == "graphql":
        monkeypatch.setattr(probe, "get_graphql_host", lambda: other)
    elif client == "browser":
        configured = other
    elif client == "cached_profile":
        monkeypatch.setattr(probe, "get_config", lambda: SimpleNamespace(ENV="test"))
    else:
        monkeypatch.setattr(probe, "discover_framework_entities", lambda: [])
    with pytest.raises(ValueError, match="target"):
        probe._targets(configured)


@pytest.fixture
def database(configured):
    """Fake a SQLAlchemy target without connecting to MySQL."""
    db = Mock(table_prefix="wp_")
    db.engine.url = SimpleNamespace(
        host="127.0.0.1", port=49152, database="wc_staging", username="staging"
    )
    db.execute_select.return_value = [{"db_name": "wc_staging", "site": ORIGIN}]
    return db


def test_wrong_db_port_rejected_before_connection(database):
    database.engine.url.port = 3306
    with pytest.raises(ValueError, match="database target"):
        probe._check_database(database, ORIGIN + "/")
    database.execute_select.assert_not_called()


def test_database_must_belong_to_wordpress_instance(database):
    database.execute_select.return_value[0]["site"] = "http://127.0.0.1:8080"
    with pytest.raises(ValueError, match="belong"):
        probe._check_database(database, ORIGIN + "/")
    database.engine.dispose.assert_called_once()


@pytest.mark.parametrize("ok,username", [(True, "wrong"), (False, "staging_admin")])
def test_graphql_must_authenticate_as_deployed_admin(
    database, monkeypatch, ok, username
):
    # A HTTP 200 alone does not establish an authenticated GraphQL session.
    transport = Mock()
    monkeypatch.setattr(probe, "HttpxSyncTransport", Mock(return_value=transport))
    monkeypatch.setattr(probe, "check_rest_readiness", Mock())
    result = SimpleNamespace(ok=ok, data={"viewer": {"username": username}})
    monkeypatch.setattr(probe.GraphQLClient, "execute", Mock(return_value=result))
    browser = Mock()
    monkeypatch.setattr(probe, "_check_browser", browser)
    with pytest.raises(ValueError, match="GraphQL identity"):
        probe.test_staging_runtime(ORIGIN + "/", database)
    browser.assert_not_called()
    transport.close.assert_called_once()


def test_browser_rejects_redirects_and_external_requests(configured, monkeypatch):
    """Chromium must have no API secrets and may fetch only the local document."""
    playwright = MagicMock()
    browser = (
        playwright.return_value.__enter__.return_value.chromium.launch.return_value
    )
    page = browser.new_page.return_value

    def navigate(url, **kwargs):
        assert not set(runner.SECRETS).intersection(os.environ)
        handle = page.route.call_args.args[1]
        external = Mock()
        external.request.url = "https://example.invalid/"
        handle(external)
        external.abort.assert_called_once()
        external.fetch.assert_not_called()
        redirect = Mock()
        redirect.request.url = url
        redirect.fetch.return_value.status = 302
        handle(redirect)
        redirect.fetch.assert_called_once_with(max_redirects=0)
        redirect.abort.assert_called_once()
        return None

    page.goto.side_effect = navigate
    monkeypatch.setattr(probe, "sync_playwright", playwright)
    with pytest.raises(ValueError, match="storefront"):
        probe._check_browser(configured)
    browser.close.assert_called_once()
