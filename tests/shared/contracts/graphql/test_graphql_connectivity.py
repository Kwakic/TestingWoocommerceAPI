import pytest

pytestmark = [pytest.mark.pr, pytest.mark.shared]


@pytest.mark.contract
@pytest.mark.graphql
def test_graphql_endpoint(graphql_client):
    response = graphql_client.execute(
        """
        {
            __typename
        }
        """
    )

    assert response.ok


@pytest.mark.contract
@pytest.mark.graphql
def test_graphql_service_identity(graphql_client):
    """The authenticated fixture must establish a WordPress user on this endpoint."""
    response = graphql_client.execute("query ServiceIdentity { viewer { databaseId } }")
    assert response.ok
    assert response.data["viewer"]["databaseId"] > 0
