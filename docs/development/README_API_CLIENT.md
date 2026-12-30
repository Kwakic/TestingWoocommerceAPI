# API client architecture and request flow

Synchronous and asynchronous REST and GraphQL use pooled HTTPX clients. Both paths use the same request construction, prepared authentication, retry decisions, response models and protocol reporting.

```mermaid
flowchart LR
    F["Fixtures resolve a service identity"] --> S["APIClient / GraphQLClient"]
    F --> A["AsyncAPIClient / AsyncGraphQLClient"]
    S --> T["SyncTransport · httpx.Client"]
    A --> H["AsyncTransport · HTTPX AsyncClient"]
    T --> B["Buffered HttpResponse"]
    H --> B
    B --> V["REST assertions"]
    B --> Q["GraphQLResponse · data and errors"]
```

## Using async clients

Choose asynchronous execution for overlapping independent I/O or for behavior
that depends on concurrent requests. For an ordinary single-request CRUD test,
the existing synchronous fixture is usually simpler. The two modes use the
same response models; there is no need to convert the whole suite.

`async def` defines a coroutine, `await` waits for an asynchronous result, and
`asyncio.TaskGroup` schedules and joins multiple tasks. Consecutive `await`
expressions remain sequential. `pytest-asyncio` runs the test on an event loop;
`pytest-xdist` distributes separate tests across processes. See the
[async test-development examples](README_TEST_DEVELOPMENT_GUIDE.md#48-writing-asynchronous-api-tests).

Install the checkout's developer dependencies with `python -m pip install -e "./EcommerceAPI[dev]"`. Mark the test with `pytest.mark.asyncio` and await the fixture client. The fixture identity comes from the same resolver used for synchronous tests. The async REST fixture does not probe administrator readiness. Request the existing ownership fixture when creating test data.

```python
import asyncio
import pytest


@pytest.mark.asyncio
async def test_two_collections(async_api_client):
    async with asyncio.TaskGroup() as group:
        products = group.create_task(async_api_client.get("products", {"per_page": 1}))
        orders = group.create_task(async_api_client.get("orders", {"per_page": 1}))
    for task in (products, orders):
        response = task.result()
        assert response.status_code == 200
        assert "json" in response.headers["Content-Type"]
```

Each async fixture owns a pool for one test on that test's event loop. Direct callers use `async with AsyncAPIClient(url, strategy)` inside a running loop. For an injected `HttpxAsyncTransport(max_concurrency=2)`, the creator awaits `aclose()` after all borrowers finish. Share it only within one identity and loop. Each pool permits four simultaneous attempts by default. Multiply that limit by active pools and xdist workers when budgeting load on the target.

The executor releases its concurrency slot before awaiting retry backoff. Cancellation propagates to the caller. Await or cancel and join child tasks before leaving the fixture. The explicit HTTPX connect, read, write and pool timeouts are 5, 30, 30 and 5 seconds respectively. Time queued at the application concurrency limit is outside HTTPX's pool timeout. A test can set an end-to-end deadline with `asyncio.timeout()`. Redirects and ambient proxy configuration are disabled by default on the async adapter. Supply the intended endpoint directly.

`await async_graphql_client.execute(document, variables)` sends one POST and returns the same GraphQL projection as the synchronous client. HTTP header lookups are case-insensitive across both backends. Use `dict(response.headers)` for JSON serialization. For writes, register the returned database ID immediately with `shared_api_resources["register_resource"]`. After explicitly verifying deletion, call `mark_resource_deleted` so teardown skips a second delete. See the [owned product example](../../tests/products/api/test_async_product_lifecycle.py).

## Verifying async runs

Use the JUnit test case's `ecommerce_correlation_id` and `ecommerce_worker_id` to locate the matching request events in that run's structured JSONL. Allure's ordinary captured log is human-readable and may omit these fields. The default `KEEP_STRUCTURED_RUNS=1` retains the newest complete run under a log directory. When comparing offline, xdist and final checks, set separate `LOG_DIR` paths or increase retention before the first run.

The ownership fixture survives an individual async test failure and can use its own synchronous client during normal pytest teardown. This also covers a handled interrupt after registration. A killed worker cannot execute its in-memory finalizers. A create whose response is lost before its ID is registered also falls outside this guarantee.

## Component responsibilities

| Component | Decision it owns |
| --- | --- |
| `APIClient` | Joins the service root and REST route, supplies a retry policy, and returns a buffered HTTP result to the test. |
| `GraphQLClient` | Sends the document and variables to one endpoint and projects the GraphQL envelope, retaining partial data and errors. |
| `AsyncAPIClient` / `AsyncGraphQLClient` | Awaitable REST and GraphQL operations using the same protocol builders and response contracts. |
| `SyncClient` and async client lifecycle (`clients/async_client.py`) | Track owned vs borrowed transports; close owned pools at the end of their lifecycle. |
| `clients/protocols.py` | Shared protocol request construction and reporting, independent of execution mode. |
| `RequestContext` | Carries the logical inputs and preserves existing query parameters when adding filters. |
| `SyncTransport` | Defines what a synchronous sender must return and how its owner releases it. An injected test sender can satisfy this contract without a network connection. |
| `AsyncTransport` | Awaitable sending contract and asynchronous closure for a loop-local pool. |
| `HttpxSyncTransport` | Owns `httpx.Client`, prepares and signs each attempt, waits synchronously and returns a buffered response. |
| `HttpxAsyncTransport` | Owns `httpx.AsyncClient`, bounds active attempts, uses cancellable waits and returns a buffered response. |
| `RetryPolicy` | Computes a delay or stops replay using method, attempt, status and elapsed time. The executor supplies the clock and handles waiting. |
| `HttpResponse` and `GraphQLResponse` | Preserve the result after the native response closes. The GraphQL model adds protocol-specific data and errors. |
| Integration and pytest fixtures | Select the application's identity, perform the required capability check and release clients after dependent fixtures finish. |

## Choosing a client

### Follow a REST read from fixture to assertion

1. The session fixture receives the REST service root for the active checkout, resolves the REST identity and checks the WooCommerce administrator capability. A direct client can exercise a restricted identity without that check.
2. The entity API chooses a verb and a route. For example, `ProductsApi.get_product(id)` delegates to `APIClient.get("/products/<id>")`. The client joins this path to the configured root, preserving a site prefix such as WAMP's `/kwakiweb`.
3. `RequestContext` carries the method, URL, headers, query parameters and JSON payload. The client's transport prepares the concrete request, applies the supplied identity and sends it through its pool. A retry prepares and signs a new attempt.
4. The transport buffers the final response, releases the native response and returns an `HttpResponse`. The test can assert status before passing the parsed body to a schema or business validator. A 404 is a response the test can inspect. A connection failure can raise before there is a response.

| What the test needs | Entry point | What comes back |
| --- | --- | --- |
| An owned product as setup | `create_valid_product()` | A validated dictionary with an ID already registered for cleanup |
| A domain operation | `ProductsHelper.get_product_by_id(id)` | Parsed body by default. Pass `return_http_response=True` to inspect status and body together |
| The exact entity route and HTTP outcome | `ProductsApi.get_product(id)` | `HttpResponse` |
| A custom route, verb or negative input | `api_client.request(...)` or the `product_api_raw` fixture's verb methods | `HttpResponse`. Here “raw” means skipping the product setup and helper layers |
| Concurrent REST operations | `async_api_client` with awaited calls or `asyncio.TaskGroup` | `HttpResponse` per operation |
| Async GraphQL operation | `await async_graphql_client.execute(...)` | `GraphQLResponse` |

```python
from EcommerceAPI.src.entities.products.api.products_api import ProductsApi


def test_read_owned_product(create_valid_product, api_client):
    product = create_valid_product()
    result = ProductsApi(api_client).get_product(product["id"])
    assert result.status_code == 200
    assert result.json["id"] == product["id"]


def test_reject_invalid_page_size(product_api_raw):
    result = product_api_raw.get("products", params={"per_page": 101})
    assert result.status_code == 400
    assert result.json["code"] == "rest_invalid_param"
```

### Follow a GraphQL operation

The fixture resolves a complete GraphQL URL and its own identity. `execute(document, variables)` builds one JSON POST, using the same sending contract as REST. The adapter returns an `HttpResponse`. The client reads its parsed JSON to populate `GraphQLResponse.data` and `.errors`, including both when a field fails. It records operation metadata and the error count. The test owns the assertions.

```python
def test_viewer_identity(graphql_client):
    result = graphql_client.execute("query Identity { viewer { databaseId } }")
    assert result.status_code == 200
    assert result.errors == []
    assert result.data["viewer"]["databaseId"] > 0
```

For a field-error test, assert the expected error path and the surviving data in the same response. HTTP success alone does not establish that the resolver returned the requested field. A mutation that returns a newly owned product must register its WordPress `databaseId` with `graphql_resources` before subsequent assertions, so REST teardown can delete it even if an assertion fails.

Continue using `api_client.get/post/put/delete` and `graphql_client.execute` in tests. Use `api_client.request(method, endpoint, ...)` for another HTTP method or to inspect diagnostic fields. HTTP error statuses are returned to the caller. REST tests assert the HTTP status and inspect the parsed JSON. GraphQL tests also inspect application-level errors, including partial data on HTTP 200.

| Field | Contract |
| --- | --- |
| `status_code`, `headers`, `url` | HTTP status, response headers, final URL as a string |
| `json`, `text`, `content` | Parsed JSON or `None`, decoded text and buffered bytes |
| `elapsed` | Seconds spent on the exchange including retries and backoff |
| GraphQL `data`, `errors`, `ok` | Envelope projection. The existing `.ok` rule is HTTP 200 with an empty errors collection. A malformed HTTP 200 envelope can satisfy this rule. Validate the expected data shape in contract tests. |

### Inspecting buffered responses

```python
# Inspect the framework response returned by the REST client.
response = api_client.request("GET", "products")
assert response.status_code == 200
products = response.json
seconds = response.elapsed
```

**Debugging an unexpected response.** Check the correlated test node, method, route path, HTTP status, elapsed time and retry events first. If a JSON assertion fails, inspect the media type, byte length and whether `response.json is None`. A login page can return HTML and even HTTP 200. For JSON `null`, an empty body or malformed JSON, `.json` is also `None`. Use the in-memory body locally only as needed. For a report, attach the allowlisted diagnostic fields. Headers, redirect locations, URLs, variables and response bodies may contain credentials or personal data.

Use explicit status assertions. The framework no longer exposes the legacy `request_raw()` method; use the buffered `request()` result for diagnostics. Native response truthiness, redirect history, prepared-request internals and streaming are library-specific. The ordinary response retains diagnostic data in memory. Keep signed headers, cookies and raw bodies out of logs and report attachments.

## Lifecycle, retries and identity

A synchronous transport is injected by passing an object with `send(request, auth, policy)` and `close()`. The async contract instead uses awaitable `send(...)` and `aclose()`. This lets an offline test inspect a context and return a buffered response without opening a socket. It also makes ownership explicit when a fixture supplies a real transport. For example, this fixture borrows a pool with a shorter connect timeout. The outer context releases the pool after the inner client has finished.

```python
from contextlib import closing

import pytest

from EcommerceAPI.src.auth.auth_resolver import resolve_auth
from EcommerceAPI.src.clients.api_client import APIClient
from EcommerceAPI.src.transports.httpx_sync import HttpxSyncTransport


@pytest.fixture
def diagnostic_client(api_base_url):
    with closing(HttpxSyncTransport(timeout=(2, 10))) as pool:
        with APIClient(api_base_url, auth_strategy=resolve_auth("rest"),
                       transport=pool) as client:
            yield client
```

Use the shared fixtures for ordinary tests. A pool retains session state such as cookies. Scope pools to the worker and identity using them. A session-scoped fixture under xdist is created separately in each worker process; the framework makes no cross-thread or async-task sharing guarantee.

- Each worker's synchronous session fixtures own their clients and close them after dependent teardown. Async fixtures instead own their pools for the individual test event loop. A client constructed directly owns its default pool. Use it with `with` or call `close()`. When supplying a transport explicitly, its creator owns and closes it. A closed protocol client rejects further calls.
- Service URL resolution still uses `API_ENV`, including named host ports, Docker service names and WAMP's path prefix. The WooCommerce functional REST fixture checks `system_status`. Direct clients can use an injected identity without that privileged readiness requirement. See the [authentication guide](../framework/README_AUTHENTICATION.md).
- REST allows three total attempts by default. Eligible methods are GET, HEAD, OPTIONS, PUT and DELETE. Eligible status codes are 429, 500, 502, 503 and 504. Network errors, timeouts, proxy connection failures and remote protocol errors use the same replay policy. POST and PATCH are single-attempt, including GraphQL POST.
- Both adapters raise a sanitized `OSError` when they cannot produce a buffered response, for example `GET failed (ReadTimeout)`. The message contains the method and failure type and omits the URL and backend error text. Invalid URLs, unsupported protocols, local protocol errors, exhausted redirect chains and invalid wire encodings (such as corrupt gzip) end the attempt immediately. Malformed JSON in an otherwise readable response remains available as text with `response.json is None`. Async cancellation propagates as `asyncio.CancelledError`.
- The executor owns waiting. The shared policy computes exponential backoff plus jitter and honors numeric or HTTP-date `Retry-After` on 429/503. When a further wait would reach the 60-second retry window, the last response or exception is returned immediately. The window limits scheduling retries. Each exchange retains the existing connect/read timeouts of 5/30 seconds.
- Query values use consistent encoding across adapters. `None` is omitted, booleans use `True` or `False`, and list values become repeated parameters. Authentication sees the prepared URL. JSON is serialized once per attempt by the adapter.
- Request logs retain method, route path, HTTP status, elapsed time and pytest correlation context. Query values, auth headers and remote error text are excluded from protocol events. Opt-in REST payload logging masks recognized nested credential fields before the log record is created. Allure's structured-log file attachment requires enabled redaction.

The synchronous adapter follows redirects, retains cookies within its pool, honors environment proxies and verifies TLS. Existing REQUESTS_CA_BUNDLE and CURL_CA_BUNDLE settings can point to a CA file or certificate directory. The async adapter keeps its explicitly isolated proxy and redirect defaults. Supply service credentials through the resolver or an injected strategy; HTTPX does not implicitly load netrc credentials. Catch OSError for transport failures and inspect status_code for an HTTP rejection.

### Redirects and deployment settings

**OAuth1 and redirects.** A retry starts a new signed attempt. A redirect followed inside one synchronous send does not run the strategy again. A same-origin redirect can carry a signature computed for the original URL and be rejected at the new route. HTTPX strips authorization when redirecting to a different origin, with an exception for a same-host standard-port HTTP-to-HTTPS upgrade. Configure the canonical HTTPS endpoint directly for signed traffic. The async adapter returns the redirect response for the caller to inspect. Any future redirect signing should require an explicit trusted destination and method policy before issuing another signed request.

Both adapters verify TLS. Synchronous fixtures honor environment proxies and CA configuration for compatibility with existing deployments. Async fixtures default to direct connections so a developer's proxy settings cannot redirect concurrent local tests. Each adapter accepts `trust_env`, `follow_redirects`, `proxy` and `ssl_context` when constructing a pool. An explicit TLS context takes precedence over environment trust roots. Scope these choices to the service fixture that needs them.

```python
import ssl
from contextlib import aclosing

from EcommerceAPI.src.clients.async_client import AsyncAPIClient
from EcommerceAPI.src.transports.httpx_async import HttpxAsyncTransport


async def read_catalog(url, identity, ca_file, proxy_url):
    context = ssl.create_default_context(cafile=ca_file)
    async with aclosing(HttpxAsyncTransport(ssl_context=context, proxy=proxy_url)) as pool:
        async with AsyncAPIClient(url, identity, transport=pool) as client:
            return await client.get("products", {"per_page": 1})
```

Provide proxy credentials from the environment's secret store. For mutual TLS, load the service certificate and key into the context before creating the pool. See the [HTTPX TLS guide](https://www.python-httpx.org/advanced/ssl/) and [environment settings](https://www.python-httpx.org/environment_variables/).

## Entry points

| Responsibility | Location |
| --- | --- |
| Request and response models, retry decisions, transport contract | `EcommerceAPI/src/core/` |
| Default synchronous and asynchronous adapters | `EcommerceAPI/src/transports/httpx_sync.py`, `httpx_async.py` |
| Synchronous protocol clients and pool ownership | `EcommerceAPI/src/clients/api_client.py`, `graphql_client.py`, `sync_client.py` |
| Asynchronous protocol clients | `EcommerceAPI/src/clients/async_client.py` |
| Shared protocol builders and reporting | `EcommerceAPI/src/clients/protocols.py` |
| Service identity and readiness | `EcommerceAPI/src/integrations/woocommerce.py` |
| Pytest lifecycle | `EcommerceAPI/plugins/api/shared_api.py`, `shared_graphql.py`, `shared_async.py` |

# 🧪 Validation Layer

After a protocol-specific response object is returned, validation happens
outside the transport layer.

For REST, the test owns the HTTP status assertion for the operation under test.
Validators validate the supplied response body/data.

## REST

```text
HttpResponse
     ↓
Test → HTTP status assertion
     ↓
Validators
     ↓
Pydantic Models
     ↓
DB Validators
```

## GraphQL

GraphQL first distinguishes HTTP-level success from GraphQL-level errors.

```text
GraphQLResponse
     ↓
GraphQL error handling
     ↓
Schema / domain validation
     ↓
Business assertions
```

The protocol clients themselves do not perform test assertions or business
validation.

---

# 🧪 Shared Test Suites (Framework-Level Tests)

The framework also contains shared tests that validate infrastructure,
security, and environment behavior before or independently of
entity-specific tests.

Directory structure:

```text
tests/shared/
├── unit_tests/
│   ├── clients/
│   │   └── test_api_client_retries.py
│   ├── transports/
│   │   ├── test_async_transport.py
│   │   ├── test_httpx_errors.py
│   │   ├── test_httpx_network_policy.py
│   │   ├── test_httpx_sync.py
│   │   └── test_sync_transport_contracts.py
│   └── test_data_infrastructure/
│       ├── test_product_factory.py
│       └── test_resource_ownership.py
├── preflight/
│   └── test_logging_globals.py
├── security/
│   ├── test_authentication_matrix.py
│   └── test_authentication_success.py
└── contracts/
    ├── rest/
    │   ├── error_schema.py
    │   ├── test_response_format.py
    │   ├── test_async_rest.py
    │   └── test_api_connectivity.py
    └── graphql/
        ├── test_graphql_connectivity.py
        ├── test_async_graphql.py
        └── test_product_mutation_schema.py
```

## Unit tests

The shared unit tests cover framework logic without calling WooCommerce,
accessing a live database or an external application. Some transport regression tests use a local loopback HTTP/TLS peer to verify wire behavior. Run them with:

```bash
pytest tests/shared/unit_tests -m unit -v
```

The standalone Preflight workflow runs Unit before Preflight. In the central
pull-request workflow, Unit and Preflight run as independent jobs and both are
required by the PR Quality Gate.

## Preflight tests

Verify the test harness and framework configuration before executing the
full test suite.

Preflight is intentionally lightweight and does **not** call live APIs or
require WooCommerce, Docker, OAuth credentials, or a database.

Examples:

- logging configuration
- correlation ID and nodeid propagation
- structured logging
- pytest configuration, markers, and CLI flags

## Security tests

Validate authentication and access-control behavior.

Example matrix:

```text
4 entities
× 4 HTTP methods
× 3 invalid credential cases
= 48 security tests
```

## Contract tests

Validate the API contracts exposed by the framework.

Contract tests are organized by API protocol:

```text
tests/shared/contracts/
├── rest/
│   ├── error_schema.py
│   ├── test_response_format.py
│   ├── test_async_rest.py
│   └── test_api_connectivity.py
└── graphql/
    ├── test_graphql_connectivity.py
    ├── test_async_graphql.py
    └── test_product_mutation_schema.py
```

The shared REST contract tests check collection endpoint availability and the
basic response format: HTTP 200, JSON content type, and a JSON array. These
checks call the live WooCommerce API. They do not validate each entity's fields;
some domain and security tests validate entity behavior and error payloads.

GraphQL contract tests validate the GraphQL transport and schema contract,
including endpoint connectivity and the schema required by GraphQL operations.

Contract tests are framework-level tests. They do not belong to a specific
business entity and are executed separately from entity-specific API tests.

The async REST and GraphQL contract modules exercise the live service through the async fixtures. The entity-level [async product lifecycle](../../tests/products/api/test_async_product_lifecycle.py) additionally verifies writes and ownership management.

When adding a new API protocol, its contract tests should be placed under the
corresponding protocol directory.
