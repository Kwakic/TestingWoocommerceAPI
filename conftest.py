"""
Test suite conftest.py

Loads framework-level shared plugins + specific plugins.

Shared plugins live inside the installable framework:
    - EcommerceAPI/plugins/
"""

pytest_plugins = [
    # -----------------------
    # Core Framework Plugins
    # -----------------------
    "EcommerceAPI.plugins.logging_plugin",  # MUST load first!!!
    "EcommerceAPI.plugins.config_pytest",
    "EcommerceAPI.plugins.reporting",
    "EcommerceAPI.plugins.cleanup_reporting",
    "EcommerceAPI.plugins.allure_autogen",
    # -----------------------
    # Core Dependency Layer
    # -----------------------
    "EcommerceAPI.plugins.entities",  # <-- defines shared_api_resources
    "EcommerceAPI.plugins.db_fixtures",
    # -----------------------
    # API Layer (split by domain)
    # -----------------------
    "EcommerceAPI.plugins.api.shared_api",
    "EcommerceAPI.plugins.api.shared_graphql",
    "EcommerceAPI.plugins.api.shared_async",
    "EcommerceAPI.plugins.api.customers",
    "EcommerceAPI.plugins.api.products",
    "EcommerceAPI.plugins.api.orders",
    "EcommerceAPI.plugins.api.coupons",
    # -----------------------
    # UI Fixture Layer
    # -----------------------
    "tests.ui.fixtures.browser",
    "tests.ui.fixtures.authentication",
    "tests.ui.fixtures.customer_auth",
    "tests.ui.fixtures.admin",
    "tests.ui.fixtures.resources",
    # Keep the lock plugin last so the logging plugin remains first.
    "EcommerceAPI.plugins.test_execution_lock",
]
