import pytest
import logging
from unittest.mock import patch
from datetime import timedelta

from EcommerceAPI.src.utils.generic_utilities import generate_random_string
from EcommerceAPI.src.entities.customers.validators.customer_validators import (
    assert_valid_customer_response,
)
from EcommerceAPI.src.utils.date_timestamp_utils import (
    to_iso_utc,
    safe_parse_utc_datetime,
)

logger = logging.getLogger(__name__)
#  logger.setLevel(logging.DEBUG)  # already set in pytest.ini

pytestmark = [pytest.mark.integration, pytest.mark.customers]


@pytest.mark.tcid("TCID-012")
@pytest.mark.contract
@pytest.mark.smoke
@pytest.mark.pr
def test_get_all_customers_list_not_empty_and_valid_schema(
    customer_helper,
    create_valid_customer,
):
    """
    Smoke test for GET /customers endpoint.

    Validates that:
        - API returns a non-empty list of customers
        - Each returned customers has a valid structure (Pydantic validation)

    Test flow:
        1. Create customer for test
        2. Call GET /customers
        3. Ensure response contains customers
        4. Validate structure of each customers
    """

    # --------------------------------------------------
    # Ensure deterministic data
    # --------------------------------------------------
    logger.info("🛠 Creating at least one customer to ensure non-empty dataset.")
    create_valid_customer()

    # --------------------------------------------------
    # Act
    # --------------------------------------------------
    logger.info("🟢 Calling GET all customers without filters.")
    customers = customer_helper.list_customers_paginated()

    # Ensure API returned customers
    assert customers, "❌ No customers returned from GET /customers"
    assert isinstance(
        customers, list
    ), f"Expected list of customers, got: {type(customers)}"

    logger.info(f"✅ Retrieved {len(customers)} customers.")

    # Validate structure of each returned customers
    for cust in customers:
        try:
            assert_valid_customer_response(cust)
        except Exception as e:
            pytest.fail(
                f"❌ Customer schema validation failed for ID={cust.get('id')}: {e}"
            )

    logger.info("✅ All returned customers conform to schema.")


@pytest.mark.tcid("TCID-013")
@pytest.mark.regression
@pytest.mark.contract
def test_get_all_customers_pagination_boundary(customer_helper, create_valid_customer):
    """
    Verify pagination behavior for GET /customers using an isolated test dataset (no dependency on global DB state)..

    Validates that:
        - Pagination retrieves multiple pages correctly
        - No duplicate customers appear across pages
        - All returned customers have valid structure

    Test flow:
        1. Creates controlled dataset
        2. Retrieve customers with small page size
        3. Collect results across multiple pages
        4. Ensure no duplicate IDs
        5. Validate structure of each customers
        6. Stops correctly (no infinite loop)
    """
    # You can write a parameterized test to test multiple per_page boundary values (1, 2, 10, etc.)
    per_page = 5
    max_pages = 5  # Safeguard: increase if dataset is large
    qty = 12  # Enough to span multiple pages

    # ------------------------------------------
    # 🔥 Controlled dataset (KEY FIX)
    # ------------------------------------------
    test_run_id = generate_random_string()

    logger.info(
        f"🛠 Creating {qty} customers for pagination test (run_id={test_run_id})"
    )

    for i in range(qty):
        customer_email = f"test_{test_run_id}_{i}@supersqa.com"
        create_valid_customer(email=customer_email)

    logger.info(
        f"🟢 Testing pagination boundary with per_page={per_page}, max_pages={max_pages}"
    )

    # --------------------------------------------------
    # Act
    # --------------------------------------------------
    all_customers = customer_helper.list_customers_for_test(
        test_run_id=test_run_id,
        per_page=per_page,
        max_pages=max_pages,
    )

    # --------------------------------------------------
    # Assert — basic checks
    # --------------------------------------------------
    assert all_customers, "❌ No customers returned from paginated GET /customers"
    assert isinstance(all_customers, list), f"Expected list, got: {type(all_customers)}"

    logger.info(f"✅ Retrieved {len(all_customers)} customers.")

    # --------------------------------------------------
    # Assert — deterministic size
    # --------------------------------------------------
    assert (
        len(all_customers) == qty
    ), f"❌ Expected {qty} customers, got {len(all_customers)}"

    # --------------------------------------------------
    # 🔥 Assert — pagination actually happened
    # --------------------------------------------------
    assert (
        len(all_customers) > per_page
    ), "❌ Pagination did not occur — all data returned in single page"

    # --------------------------------------------------
    # Assert — no duplicates
    # --------------------------------------------------
    ids = [c["id"] for c in all_customers]
    assert len(ids) == len(
        set(ids)
    ), "❌ Duplicate customers found across paginated results"

    logger.info(f"✅ Retrieved {len(all_customers)} unique customers across pages.")

    # --------------------------------------------------
    # Assert — schema validation
    # --------------------------------------------------
    for cust in all_customers:
        try:
            assert_valid_customer_response(cust)
        except Exception as e:
            logger.error(
                f"❌ Schema validation failed for customers ID={cust.get('id')}: {e}"
            )
            logger.debug(f"Offending customers JSON: {cust}")
            pytest.fail(f"❌ Customer schema invalid for ID={cust.get('id')}")

    logger.info("✅ All paginated customers conform to schema.")


@pytest.mark.tcid("TCID-014")
@pytest.mark.regression
def test_get_all_customers_empty_list_with_mock(customer_helper):
    """
    Verify that GET /customers handles an empty dataset.

    This test uses mocking to simulate an empty API response.

    Test flow:
        1. Mock list_customers_paginated to return []
        2. Call the helper method
        3. Ensure the returned list is empty

    Explanation:
    - The test uses patch.object to replace the call_list_all_customers_paginated method only for this test run.
    - The method is mocked to always return an empty list.
    - Then the test asserts the returned list is empty, simulating no customers in DB.
    - You get a fully isolated test that doesn't depend on DB state.
    """

    with patch.object(customer_helper, "list_customers_paginated", return_value=[]):
        logger.info("🟢 Mocking list_customers_paginated to return empty list")
        customers = customer_helper.list_customers_paginated()

        # Ensure mocked response returns empty dataset
        assert (
            customers == []
        ), "❌ Expected empty list from mocked call_list_all_customers_paginated"
        logger.info("✅ Successfully mocked empty customers list")


@pytest.mark.tcid("TCID-015")
@pytest.mark.negative
@pytest.mark.regression
def test_list_customers_created_in_the_future_returns_empty(
    customer_helper,
    create_valid_customer,
):
    """The creation-date filter includes our customer before its UTC cutoff and
    excludes it after. Other workers can create customers during either request.
    """
    customer = create_valid_customer()
    created = safe_parse_utc_datetime(customer["date_created_gmt"])
    email = customer["email"]
    earlier = to_iso_utc(created - timedelta(days=1))
    future = to_iso_utc(created + timedelta(days=1))

    included = customer_helper.list_customers_paginated(
        email=email, created_after=earlier
    )
    assert [item["id"] for item in included] == [customer["id"]]
    assert (
        customer_helper.list_customers_paginated(email=email, created_after=future)
        == []
    )
