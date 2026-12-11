# API authentication

REST and GraphQL resolve their service identities independently through the same resolver and factory. The application supplies the credentials. The selected strategy produces an Authorization header for the final prepared request, after URL parameters and the body have been encoded.

| Service | Default setting | Credential source | What it exercises |
| --- | --- | --- | --- |
| WooCommerce REST | `AUTH_TYPE=oauth1` | `WC_KEY`, `WC_SECRET` | The WooCommerce key's permissions and its owner's capabilities |
| WPGraphQL | `GRAPHQL_AUTH_TYPE=basic` | `WP_ADMIN_USER`, `WP_ADMIN_APP_PASSWORD` | The WordPress user's capabilities |

WooCommerce's application profile maps `basic` to a WordPress Application Password. Selecting it for REST changes the tested identity and permissions. OAuth1 security tests explicitly construct the WooCommerce key identity so that changing a functional default cannot silently change their coverage. A successful read with an administrator's Application Password provides no evidence about write restrictions on a read-only key. WordPress enables Application Passwords on the provisioned HTTP Docker stack through its local environment setting. Use verified HTTPS for reusable Basic credentials outside an isolated local test environment.

## How a service gets an identity

1. The pytest fixture asks `resolve_auth("rest")` or `resolve_auth("graphql")` for a strategy. Existing direct `APIClient(base_url)` callers resolve the REST default. A directly constructed `GraphQLClient(base_url)` sends without an explicit strategy.
2. The WooCommerce integration selects the method and reads the matching profile's credentials. An independent application can pass its own `identity_for(service)` callable to the resolver or inject a strategy directly. A `ServiceIdentity` carries a method, identifier and secret. Its representation hides the credential fields.
3. `build_auth(identity)` validates the supplied values and constructs a Basic or one-legged OAuth1 strategy. OAuthLib signs each attempt afresh. For OAuth1, URL-encoded form fields participate in signing. JSON is sent unchanged and its fields are excluded from the signature.
4. Both the Requests and async HTTPX adapters pass the prepared method, URL, headers and body to `strategy.authorization(...)`. The strategy returns the header value. Each retry prepares and signs a fresh request.

```python
from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.graphql_client import GraphQLClient

with GraphQLClient(graphql_url, resolve_auth("graphql")) as client:
    result = client.execute("query Identity { viewer { databaseId } }")
```

### Configure a checkout

1. Select the execution profile before starting pytest. Host-based Docker uses `API_ENV=test` and the checkout's ignored `.env`. The Docker runner uses the container address and CI supplies its own settings. For WAMP select `API_ENV=local` in the launching environment and use `.env.wamp`. The supported WAMP suite exercises REST.
2. Keep the existing provisioned credentials. Below is a **complete authentication section** for host-based Docker. The values in angle brackets stand for secrets from the matching site; keep those values in the ignored profile or CI secret store. The rest of the profile, including database and port settings, still applies.

   ```dotenv
   API_ENV=test
   AUTH_TYPE=oauth1
   GRAPHQL_AUTH_TYPE=basic
   WC_KEY='<existing-woocommerce-consumer-key>'
   WC_SECRET='<matching-woocommerce-consumer-secret>'
   WP_ADMIN_USER='<wordpress-user>'
   WP_ADMIN_APP_PASSWORD='<application-password-for-that-user>'
   ```

3. To exercise WordPress Basic authentication on protected REST reads, change the REST selector to `AUTH_TYPE=basic` and supply the matching WordPress pair. Keep `GRAPHQL_AUTH_TYPE=basic` for the established WPGraphQL identity. To resume WooCommerce key coverage, select `AUTH_TYPE=oauth1` again. The selectors are independent, but two services selecting the same method in the WooCommerce profile use the same credential variables. Inject separate strategies or a different identity provider when distinct accounts are required.
4. Start a fresh pytest process after changing a selector. Runtime configuration is cached, and an existing client keeps its constructed strategy. Existing profiles missing the GraphQL selector inherit `basic`. No credential rotation or regeneration is required for this migration.

For example, the following is a complete **REST-only WAMP OAuth1** auth section. Use credentials issued by that WAMP site. Add the WordPress pair only if explicitly testing a supported Basic scenario there. Selecting a method cannot enable server support for it.

```dotenv
API_ENV=local
AUTH_TYPE=oauth1
GRAPHQL_AUTH_TYPE=basic
WC_KEY='<wamp-consumer-key>'
WC_SECRET='<matching-wamp-consumer-secret>'
```

The local Docker proof established Application Password access to a protected WooCommerce REST route. WooCommerce consumer-key Basic over verified HTTPS is a different credential pair: selecting `basic` in this profile uses the WordPress pair. Keep OAuth1 as the functional REST default and the explicit identity in WooCommerce key-permission tests. The GraphQL fixture defaults to WordPress Basic. The availability of an OAuth1 strategy in the factory says nothing about whether a particular GraphQL server accepts it.

## Readiness and security tests

The shared functional REST fixture checks WooCommerce's privileged `system_status` route and requires HTTP 200. Failure exits pytest with code 10 and a sanitized reason. The fixture closes the client on failure. Restricted and invalid identities can be injected directly into a client using `api_base_url` so their expected denials reach the assertions. GraphQL receives its own client and pool. Test-data registration and cleanup remain with the existing entity fixtures.

For a custom strategy previously implementing `apply(request_kwargs)`, migrate the code to `authorization(method, url, headers, body)` and return the header value. Direct factory callers now pass a `ServiceIdentity`; `resolve_auth()` retains the configured REST default.

A new mechanism implements the prepared-request strategy and adds a factory case. Credential acquisition, service selection and readiness probes belong to the application integration. OAuth2 grants, token refresh and JWT issuance are outside the current implementation.

### Test a particular identity

Authentication establishes who sent the request. Authorization decides what that identity may do. Readiness is the suite's stronger requirement that its functional identity can access `system_status`. The following controls answer different questions.

| Question | Setup | Assertion |
| --- | --- | --- |
| Does the server authenticate this actor? | Valid WooCommerce key on a protected read, or a GraphQL viewer query with a WordPress Application Password | Assert the response status and expected body or viewer |
| Does it reject a bad signature? | Known key and deliberately wrong secret in a new OAuth1 strategy | Assert 401 and the expected WooCommerce signature error |
| Does the server enforce key scope? | Read-only key belonging to a suitably capable user | First establish an authorized read, then assert the documented denial for a write. Use an owned target and the independently privileged cleanup identity |
| Is the functional suite ready? | Session fixture with the configured administrative identity | Require HTTP 200 on `system_status`. A restricted key can be valid and still fail this check |

```python
from EcommerceAPI.src.auth.oauth1_auth import OAuth1Auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.utils.credentials_utility import get_wc_api_keys


def test_invalid_signature(api_base_url):
    key = get_wc_api_keys()["wc_key"]
    with APIClient(api_base_url, auth_strategy=OAuth1Auth(key, "invalid-test-value")) as client:
        result = client.get("products", params={"per_page": 1})
    assert result.status_code == 401
```

For a restricted identity, inject `OAuth1Auth(read_only_key, read_only_secret)` obtained from the test's own secret source in the same way. Leave the session fixture's identity intact. Identify cases by labels such as `invalid_secret` or `read_only` in logs and parametrization.

For an **anonymous REST control**, `APIClient(..., auth_strategy=None)` resolves the default identity. Instead use the current adapter with a fresh session, no cookies and no ambient netrc credentials. On the isolated local target this sends the protected read once:

```python
from contextlib import closing

from EcommerceAPI.src.core.http_client import HttpClient
from EcommerceAPI.src.core.request_context import RequestContext
from EcommerceAPI.src.core.retry import RetryPolicy


def test_anonymous_products(api_base_url):
    request = RequestContext("GET", api_base_url.rstrip("/") + "/products")
    with closing(HttpClient()) as transport:
        transport.session.trust_env = False
        result = transport.send(request, None, RetryPolicy(max_attempts=1))
    assert result.status_code == 401
```

For anonymous GraphQL, borrow the same kind of fresh transport in `GraphQLClient(graphql_url, transport=transport)` and assert the application's anonymous viewer behavior. A public query succeeding cannot establish identity. Keep anonymous controls separate from authenticated pools and avoid putting credentials into URLs, fixtures' IDs, exceptions or attachments.

### Extend the framework

- **Another application using existing mechanisms.** Implement `identity_for(service)` in its integration package. Return a `ServiceIdentity("basic", identifier, secret)` or an OAuth1 identity sourced from that service's secret store. Call `resolve_auth("graphql", identity_for=identity_for)` (or `"rest"`) in the application fixture and inject the result into the client. Put capability probes in the integration and call them only from fixtures that require that capability.
- **Another mechanism.** Implement `AuthStrategy.authorization(method, url, headers, body)` for a prepared attempt. Register the mechanism in `build_auth`, update the integration's identity mapping and add cases for valid, invalid and restricted credentials. Verify that final query/body encoding is covered and diagnostics redact the new credential fields. If acquiring credentials needs network I/O or refresh coordination, design that lifecycle explicitly before adding async usage. The current strategy returns one header synchronously.
- **Compatibility boundary.** The synchronous adapter uses Requests and the async adapter uses HTTPX. Async fixtures inject each service identity. Construct a fresh async client without a strategy for an anonymous control. JWT and OAuth2 files are placeholders; neither is a selectable runtime method.

## Implementation and verification

- `EcommerceAPI/src/auth/` contains the strategy, factory and resolver.
- `EcommerceAPI/src/integrations/woocommerce.py` selects application identities and checks REST readiness.
- `tests/shared/unit_tests/test_sync_transport_contracts.py` covers independent identities, signing and redacted evidence.
- `tests/shared/security/` exercises WooCommerce's mechanism-specific responses on a live stack. Authenticated GraphQL identity is covered by the shared GraphQL contract checks.

See the [API client guide](../development/README_API_CLIENT.md) for pool ownership, retries and diagnostic access.
