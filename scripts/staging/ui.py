"""Staging-only Chromium selection and isolation for the release pytest child.

Use the existing test functions so PR and Staging assertions stay aligned.
Each selected case must execute exactly once, including the complete checkout.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from scripts.staging.suites import SuiteEvidence
from scripts.staging.probe import _check_database, _targets
from scripts.staging.validation import SECRETS


JOURNEYS = (
    "tests/ui/tests/home/test_home_page.py::test_home_page_loads",
    "tests/ui/tests/catalog/test_product_discovery.py::test_guest_can_open_product",
    "tests/ui/tests/shopping/cart/test_add_product_to_cart.py::test_add_product_to_cart",
    "tests/ui/tests/auth/test_customer_login.py::test_customer_can_access_my_account",
    "tests/ui/tests/shopping/checkout/test_customer_checkout.py::test_customer_can_complete_checkout",
)


def browser_args() -> list[str]:
    """Load only Chromium and its base URL plugin alongside the project fixtures."""
    # pytest-playwright clears --output on startup. The parent owns a fresh
    # temporary directory, so no developer recordings can be removed.
    output = Path(os.environ["LOG_DIR"]).parent / "browser"
    return [
        "-p",
        "pytest_base_url.plugin",
        "-p",
        "pytest_playwright.pytest_playwright",
        "--browser",
        "chromium",
        "--output",
        str(output),
        "--tracing",
        "off",
        "--video",
        "off",
        "--screenshot",
        "off",
        *JOURNEYS,
    ]


class BrowserEvidence(SuiteEvidence):
    """Require the full curated selection, independently of API marker overlaps."""

    def __init__(self):
        super().__init__("UI", ())
        self.required = set(JOURNEYS)

    def coverage_key(self, item):
        """Ignore pytest's browser parameter suffix when matching a journey."""
        return item.nodeid.partition("[")[0]

    @pytest.hookimpl(trylast=True)
    def pytest_collection_modifyitems(self, config, items):
        """Reject missing cases, extra parameters and unexpected browsers before writes."""
        if (
            len(items) != len(JOURNEYS)
            or {self.coverage_key(item) for item in items} != set(JOURNEYS)
            or any(
                not item.get_closest_marker("ui")
                or item.callspec.params.get("browser_name") != "chromium"
                for item in items
            )
        ):
            raise pytest.UsageError("Incomplete or unexpected Staging UI selection")
        self.selected = {item.nodeid for item in items}

    @pytest.fixture(scope="session", autouse=True)
    def isolated_browser(self, request, ui_base_url, db):
        """Verify the live target and keep service credentials out of browser processes."""
        _targets(ui_base_url)
        _check_database(db, ui_base_url)
        with pytest.MonkeyPatch.context() as patch:
            for name in SECRETS:
                patch.delenv(name)
            launch = request.getfixturevalue("browser_type_launch_args")
            # Interception alone doesn't catch redirects. Deny network access
            # by default, including Chromium's implicit bypass for loopback.
            host = urlsplit(ui_base_url).netloc
            launch["args"] = [
                "--proxy-server=http://127.0.0.1:0",
                f"--proxy-bypass-list=<-loopback>;{host}",
            ]
            request.getfixturevalue("browser")
            request.getfixturevalue("browser_context_args")["service_workers"] = "block"

    @pytest.fixture(autouse=True)
    def storefront_only(self, context, ui_base_url):
        """Allow the site's assets and checkout API while blocking third-party requests."""

        def restrict(route):
            if route.request.url.startswith(ui_base_url):
                route.continue_()
            else:
                route.abort()

        context.route("**/*", restrict)
