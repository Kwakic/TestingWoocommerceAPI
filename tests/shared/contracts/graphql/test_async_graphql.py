"""Authenticated viewer verifies that async GraphQL uses its own service identity."""

import pytest


@pytest.mark.shared
@pytest.mark.contract
@pytest.mark.graphql
@pytest.mark.asyncio
async def test_async_viewer(async_graphql_client):
    result = await async_graphql_client.execute(
        "query Identity { viewer { databaseId } }"
    )
    assert result.ok
    assert result.data["viewer"]["databaseId"] > 0
