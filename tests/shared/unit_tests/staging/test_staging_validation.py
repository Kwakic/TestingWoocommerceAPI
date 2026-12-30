"""Offline tests for the deployment-to-QA boundary. Never contact a real shop."""

from contextlib import contextmanager
from importlib import import_module
import subprocess
import sys
from subprocess import CompletedProcess, TimeoutExpired
import os
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest
import yaml

from scripts import staging_probe as probe
from scripts import staging_api as api
from scripts import staging_ui as ui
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
    index = next(i for i, step in enumerate(steps) if step.get("id") == "validation")
    assert "playwright install --with-deps chromium" in steps[index - 1]["run"]
    assert "steps.pull.outputs.image" in steps[index]["env"]["STAGING_IMAGE"]
    assert (
        steps[index]["run"] == 'python scripts/staging.py "$STAGING_IMAGE" --release '
        '--evidence-dir "$RUNNER_TEMP/staging-evidence" '
        '--allure-export-dir "$RUNNER_TEMP/staging-allure"'
    )
    upload = steps[index + 1]
    assert "always()" in upload["if"] and "failure" in upload["if"]
    assert upload["with"]["if-no-files-found"] == "error"
    assert {line.split("/")[-1] for line in upload["with"]["path"].splitlines()} == {
        "summary.md",
        "staging.json",
        "junit.xml",
    }
    assert "github.run_attempt" in upload["with"]["name"]


@pytest.mark.parametrize(
    "scope,markers,expected",
    [
        ("shared", "smoke security", "Smoke"),
        ("products", "integration contract smoke", "Smoke"),
        ("shared", "integration contract", "Contract"),
        ("orders", "integration contract", "Integration"),
        ("customers", "integration e2e", "Integration"),
        ("coupons", "contract", "Contract"),
        ("shared", "contract unit", None),
        ("shared", "preflight smoke", None),
        ("products", "performance integration", None),
        ("ui", "ui smoke", None),
        ("shared", "security", None),
    ],
)
def test_release_assignment_is_exclusive(scope, markers, expected):
    assert api.suite_for(scope, set(markers.split())) == expected


def test_new_entity_requires_smoke_and_integration_execution():
    for suite in ("Smoke", "Integration"):
        evidence = api.SuiteEvidence(suite, ["new_entity"])
        assert "new_entity" in evidence.required
        evidence.selected = {"first", "skipped"}
        evidence.executed = {"first"}
        evidence.skipped = {"skipped"}
        assert evidence.outcome(0) == 2
        evidence.required.clear()
        assert evidence.outcome(0) == 0
        evidence.skipped.clear()
        assert evidence.outcome(0) == 2


@pytest.mark.parametrize("reason", ["cleanup", "unsafe", "missing", "all_skipped"])
def test_incomplete_execution_stops_even_with_successful_pytest(reason):
    evidence = api.SuiteEvidence("Contract", ["example"])
    evidence.required.clear()
    evidence.selected = {"case"}
    evidence.executed = {"case"}
    if reason == "cleanup":
        evidence.cleanup_failures = 1
    elif reason == "unsafe":
        evidence.unsafe = True
    elif reason == "missing":
        evidence.selected.add("other")
    else:
        evidence.skipped = {"case"}
        evidence.executed.clear()
    assert evidence.outcome(0) == 2


@pytest.mark.parametrize(
    "results,expected",
    [
        ([False], ["Smoke"]),
        ([True, False, True], ["Smoke", "Contract", "Integration"]),
        ([True, True, False], ["Smoke", "Contract", "Integration"]),
        ([True, runner.ValidationError("unsafe")], ["Smoke", "Contract"]),
    ],
)
def test_api_failure_policy(runtime, monkeypatch, results, expected):
    child = Mock(side_effect=results)
    monkeypatch.setattr(runner, "_run_suite", child)
    with pytest.raises(runner.ValidationError):
        runner.run_api_validation(runtime)
    assert [call.args[0] for call in child.call_args_list] == expected


def test_all_suites_use_one_private_environment(runtime, monkeypatch, capsys):
    output = (
        b"private trace\nSTAGING_SKIPPED test_customer test_bulk\n"
        b"STAGING_FAILED test_order test_parameter[private]\n"
        b"STAGING_COUNTS 3 2 1 0 0 0 0\n"
    )
    child = Mock(return_value=CompletedProcess([], 0, output))
    monkeypatch.setattr(runner.subprocess, "run", child)
    runner.run_api_validation(runtime)
    assert [call.args[0][-1] for call in child.call_args_list] == [
        "Smoke",
        "Contract",
        "Integration",
    ]
    for call in child.call_args_list:
        assert runtime.items() <= call.kwargs["env"].items()
        assert "fake-" not in str(call.args)
        assert call.kwargs["timeout"] > 0
        assert not runner.Path(call.kwargs["env"]["LOG_DIR"]).parent.exists()
    logged = capsys.readouterr().out
    assert "private" not in logged and "fake-" not in logged
    assert logged.count("skipped=1") == 3
    assert "skipped: test_customer::test_bulk" in logged


@pytest.mark.parametrize(
    "statement,outcome",
    [("pass", 0), ("assert False", 1), ("raise RuntimeError()", 2)],
)
def test_real_pytest_hooks_separate_assertions_from_errors(
    tmp_path, runtime, statement, outcome
):
    """Run tiny synthetic cases in a fresh pytest process with no network or project hooks."""
    directory = tmp_path / "tests" / "shared"
    directory.mkdir(parents=True)
    (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (directory / "test_examples.py").write_text(
        "import pytest\n"
        "@pytest.mark.contract\n"
        "def test_skipped(): pytest.skip('offline')\n"
        "@pytest.mark.contract\n"
        f"def test_contract(): {statement}\n"
        "@pytest.mark.smoke\n"
        "def test_unselected(): raise RuntimeError()\n",
        encoding="utf-8",
    )
    script = """
import pytest, sys
from scripts.staging_api import SuiteEvidence
evidence = SuiteEvidence("Contract", ["example"])
code = pytest.main(["--noconftest", "--tb=no", "-q", sys.argv[1]], plugins=[evidence])
assert len(evidence.selected) == 2 and len(evidence.skipped) == 1
print("outcome", evidence.outcome(code))
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(directory)],
        env=runner.validation_environment(runtime),
        cwd=runner.ROOT,
        capture_output=True,
        timeout=30,
        check=True,
    )
    assert f"outcome {outcome}".encode() in result.stdout


@pytest.mark.parametrize(
    "code,counts",
    [
        (0, ""),
        (0, "0 0 0 0 0 0 0"),
        (0, "2 0 2 0 0 0 0"),
        (0, "2 1 0 0 0 0 0"),
        (0, "1 1 0 0 1 0 0"),
        (0, "1 1 0 0 0 1 0"),
        (1, "1 1 0 0 0 0 0"),
        (2, "1 1 0 1 0 0 1"),
        (5, "0 0 0 0 0 0 5"),
    ],
)
def test_missing_or_untrustworthy_api_summary(runtime, monkeypatch, code, counts):
    result = CompletedProcess([], code, f"STAGING_COUNTS {counts}".encode())
    child = Mock(return_value=result)
    monkeypatch.setattr(runner.subprocess, "run", child)
    with pytest.raises(runner.ValidationError):
        runner.run_api_validation(runtime)
    child.assert_called_once()


@pytest.mark.parametrize(
    "mode,fail_at",
    [
        ("--release-api", None),
        ("--release", "probe"),
        ("--release", "api"),
        ("--release", "ui"),
        ("--release", None),
    ],
)
def test_release_mode_probes_before_suites_and_always_tears_down(
    runtime, monkeypatch, mode, fail_at
):
    monkeypatch.syspath_prepend(str(runner.ROOT / "scripts"))
    staging = import_module("staging")
    events = []

    @contextmanager
    def deploy(image):
        assert image == IMAGE
        try:
            yield runtime
        finally:
            events.append("removed")

    def run(name, settings):
        assert settings is runtime
        events.append(name)
        if name == fail_at:
            raise staging.ValidationError("blocked")

    monkeypatch.setattr(staging, "deploy", deploy)
    monkeypatch.setattr(staging, "run_validation", lambda env: run("probe", env))
    monkeypatch.setattr(staging, "run_api_validation", lambda env: run("api", env))
    monkeypatch.setattr(staging, "run_ui_validation", lambda env: run("ui", env))
    if fail_at:
        with pytest.raises(SystemExit, match="blocked"):
            staging.main([IMAGE, mode])
    else:
        staging.main([IMAGE, mode])
    expected = ["probe", "api"] if mode == "--release-api" else ["probe", "api", "ui"]
    if fail_at:
        expected = expected[: expected.index(fail_at) + 1]
    assert events == expected + ["removed"]


@pytest.mark.parametrize("problem", [None, "missing", "duplicate", "browser", "marker"])
def test_browser_selection_requires_exact_journeys(problem):
    evidence = ui.BrowserEvidence()
    items = [
        SimpleNamespace(
            nodeid=name + "[chromium]",
            get_closest_marker=lambda name: True,
            callspec=SimpleNamespace(params={"browser_name": "chromium"}),
        )
        for name in ui.JOURNEYS
    ]
    assert len(items) == 5
    assert any(
        "::test_customer_can_complete_checkout[" in item.nodeid for item in items
    )
    if problem == "missing":
        items.pop()
    elif problem == "duplicate":
        items[-1] = items[0]
    elif problem == "browser":
        items[0].callspec.params["browser_name"] = "firefox"
    elif problem == "marker":
        items[0].get_closest_marker = lambda name: None
    if problem:
        with pytest.raises(pytest.UsageError):
            evidence.pytest_collection_modifyitems(None, items)
    else:
        evidence.pytest_collection_modifyitems(None, items)
        assert evidence.selected == {item.nodeid for item in items}


@pytest.mark.parametrize(
    "counts,code",
    [
        ("5 4 1 0 0 0 0", 0),
        ("5 5 0 1 0 0 1", 1),
        ("5 5 0 0 1 0 0", 2),
        ("5 5 0 0 0 0 0", 0),
    ],
)
def test_browser_validation_rejects_skips_errors_and_failed_cleanup(
    runtime, monkeypatch, counts, code
):
    child = Mock(
        return_value=CompletedProcess([], code, f"STAGING_COUNTS {counts}".encode())
    )
    monkeypatch.setattr(runner.subprocess, "run", child)
    if code or counts.startswith("5 4"):
        with pytest.raises(runner.ValidationError):
            runner.run_ui_validation(runtime)
    else:
        runner.run_ui_validation(runtime)
    assert child.call_args.args[0][-1] == "UI"
    assert child.call_args.kwargs["timeout"] == 600


def test_private_playwright_output(tmp_path, monkeypatch):
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    args = ui.browser_args()
    assert args[args.index("--output") + 1] == str(tmp_path / "browser")
    for option in ("--tracing", "--video", "--screenshot"):
        assert args[args.index(option) + 1] == "off"


def test_browser_starts_without_service_secrets(configured, database, runtime):
    """Only the pytest fixtures need the temporary REST and database credentials."""
    launch, context = {}, {}

    def get_fixture(name):
        assert all(key not in os.environ for key in runner.SECRETS)
        if name == "browser":
            assert "--proxy-bypass-list=<-loopback>;127.0.0.1:49153" in launch["args"]
            return Mock()
        return {"browser_type_launch_args": launch, "browser_context_args": context}[
            name
        ]

    plugin = ui.BrowserEvidence()
    request = SimpleNamespace(getfixturevalue=get_fixture)
    plugin.isolated_browser.__wrapped__(plugin, request, configured, database)
    assert context["service_workers"] == "block"
    assert all(os.environ[key] == runtime[key] for key in runner.SECRETS)


@pytest.mark.parametrize(
    "target,allowed",
    [
        (ORIGIN + "/checkout/", True),
        (ORIGIN + ".example.invalid/", False),
        ("http://127.0.0.1:8080/", False),
        ("https://example.invalid/", False),
    ],
)
def test_browser_routes_only_this_storefront(target, allowed):
    context, route = Mock(), Mock()
    route.request.url = target
    plugin = ui.BrowserEvidence()
    plugin.storefront_only.__wrapped__(plugin, context, ORIGIN + "/")
    context.route.call_args.args[1](route)
    assert route.continue_.called is allowed
    assert route.abort.called is not allowed


@pytest.mark.parametrize(
    "path,expected",
    [
        ("/checkout/order-received/123/?key=example", "123"),
        ("/checkout/?next=/order-received/123/", None),
        ("/checkout/order-received/0/", None),
    ],
)
def test_checkout_cleanup_uses_only_the_confirmed_order(path, expected):
    from tests.ui.pages.shopping.order_confirmation_page import OrderConfirmationPage

    confirmation = OrderConfirmationPage(Mock(url=ORIGIN + path))
    if expected:
        assert confirmation.order_id() == expected
    else:
        with pytest.raises(AssertionError, match="order ID"):
            confirmation.order_id()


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
