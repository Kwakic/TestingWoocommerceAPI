# SECURITY TEST
"""
================================================================================
Authentication Success Test

Purpose
-------
Verify that valid OAuth credentials are accepted by every supported
framework entity.

Unlike the authentication rejection matrix, this test validates the
successful authentication path.

Entity discovery is delegated to the framework.

The entities plugin remains the Single Source of Truth, therefore
adding a new entity automatically extends this test without modifying
its implementation.
================================================================================
"""

import pytest

from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.utils.credentials_utility import get_wc_api_keys

from EcommerceAPI.src.metadata.entity_metadata import (
    discover_framework_entities,
)

pytestmark = [
    pytest.mark.security,
    pytest.mark.smoke,
    pytest.mark.shared,
    pytest.mark.pr,
]


# ------------------------------------------------------------------
# Framework entity discovery.
#
# Every supported framework entity must accept authenticated requests.
#
# Adding a new entity automatically expands this validation without
# modifying the test.
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "entity",
    discover_framework_entities(),
)
def test_authenticated_requests_are_allowed(api_base_url, entity):
    """
    Authentication success guard.

    Ensures valid OAuth credentials allow access
    to WooCommerce API endpoints.

    This complements the negative authentication matrix
    which verifies invalid credentials are rejected.
    """

    creds = get_wc_api_keys()
    with APIClient(
        api_base_url, auth_strategy=OAuth1Auth(creds["wc_key"], creds["wc_secret"])
    ) as client:
        response = client.get(entity)

    assert response.status_code == 200
    assert isinstance(response.json, list)
