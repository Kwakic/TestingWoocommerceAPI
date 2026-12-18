"""Explicit, read-only pytest target for the Staging deployment runner.

This file is outside normal test discovery. It checks wiring and authenticated
access without creating business data or launching any release suite.
"""

from contextlib import closing
import os

from playwright.sync_api import sync_playwright

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.clients.graphql_client import GraphQLClient
from EcommerceAPI.src.configs.config_graphql import get_graphql_host
from EcommerceAPI.src.configs.config_loader import get_api_host
from EcommerceAPI.src.configs.runtime_config import get_config
from EcommerceAPI.src.integrations.woocommerce import check_rest_readiness
from EcommerceAPI.src.metadata.entity_metadata import discover_framework_entities
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport
from scripts.staging_validation import SECRETS, validation_environment

pytest_plugins = ("tests.ui.fixtures.browser", "EcommerceAPI.plugins.db_fixtures")


def _targets(ui_base_url):
    """Reject unexpected profiles and routes before opening any connection."""
    runtime = validation_environment(os.environ)
    origin = f"http://127.0.0.1:{runtime['WP_PORT']}"
    rest = {get_api_host(entity) for entity in discover_framework_entities()}
    graphql = get_graphql_host()
    if (
        get_config().ENV != "staging"
        or rest != {origin + "/wp-json/wc/v3/"}
        or graphql != origin + "/graphql"
        or ui_base_url != origin + "/"
    ):
        raise ValueError("Unexpected Staging framework target")
    return rest.pop(), graphql


def _check_database(db, ui_base_url):
    """Match the actual database and WordPress site URL to this deployment."""
    url = db.engine.url
    if (
        url.host != "127.0.0.1"
        or url.port != int(os.environ["DB_PORT"])
        or url.database != "wc_staging"
        or url.username != "staging"
        or db.table_prefix != "wp_"
    ):
        raise ValueError("Unexpected Staging database target")
    try:
        rows = db.execute_select(
            "SELECT DATABASE() AS db_name, option_value AS site "
            "FROM wp_options WHERE option_name = 'siteurl'"
        )
        if rows != [{"db_name": "wc_staging", "site": ui_base_url.rstrip("/")}]:
            raise ValueError("Database does not belong to this Staging site")
    finally:
        db.engine.dispose()


def _check_browser(ui_base_url):
    """Load only the storefront document in Chromium, blocking redirects and assets."""
    # This is the final check in a dedicated child. The browser driver and
    # Chromium have no reason to inherit service credentials.
    for key in SECRETS:
        os.environ.pop(key, None)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(java_script_enabled=False, service_workers="block")

            def document_only(route):
                if (
                    route.request.url != ui_base_url
                    or not route.request.is_navigation_request()
                ):
                    route.abort()
                    return
                response = route.fetch(max_redirects=0)
                if response.status != 200:
                    route.abort()
                    return
                route.fulfill(response=response)

            page.route("**/*", document_only)
            response = page.goto(
                ui_base_url, wait_until="domcontentloaded", timeout=30000
            )
            if not response or response.status != 200 or page.url != ui_base_url:
                raise ValueError("Unexpected Staging storefront response")
        finally:
            browser.close()


def test_staging_runtime(ui_base_url, db):
    """Verify all clients on one live shop. Emit only fixed completion markers."""
    rest, graphql = _targets(ui_base_url)
    print("\nverified:targets")
    _check_database(db, ui_base_url)
    print("verified:database")
    with closing(
        HttpxSyncTransport(trust_env=False, follow_redirects=False)
    ) as transport:
        with APIClient(rest, retries=1, transport=transport) as client:
            check_rest_readiness(client)
        print("verified:REST")
        with GraphQLClient(
            graphql, resolve_auth("graphql"), transport=transport
        ) as client:
            result = client.execute("{ viewer { username } }")
            if not result.ok or result.data != {
                "viewer": {"username": os.environ["WP_ADMIN_USER"]}
            }:
                raise ValueError("Unexpected Staging GraphQL identity")
        print("verified:GraphQL")
    _check_browser(ui_base_url)
    print("verified:Playwright")
