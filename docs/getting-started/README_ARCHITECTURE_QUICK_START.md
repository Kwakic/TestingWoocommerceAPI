
# 🚀 ARCHITECTURE QUICK START — TestEcommerceAPI

This document gives a **fast 3‑minute overview** of how the TestEcommerceAPI framework works.

It is designed for:
- New QA engineers
- Developers integrating new API tests
- Contributors trying to understand the framework quickly

For deeper explanations see:

- [Architecture Guide](../development/README_ARCHITECTURE.md)
- [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md)
- [Validators Guide](../development/README_VALIDATORS.md)
- [Framework Overview](README_FRAMEWORK_OVERVIEW.md)

------------------------------------------------------------------
# 🧠 What This Framework Is

TestEcommerceAPI is a **modular API testing framework** for validating:

- Customers API
- Orders API
- Coupons API
- Products API

It provides:

✔ shared test utilities
✔ reusable helpers
✔ consistent validation patterns
✔ structured logging
✔ Allure reporting
✔ CI matrix execution


------------------------------------------------------------------
# 🧱 Core Framework Layers

The framework uses a shared HTTP transport layer with
protocol-specific API clients.

REST and GraphQL share the same low-level HTTP transport,
but each protocol has its own request orchestration and
response model.

```text
                         ┌── REST ──────→ APIClient ──────→ HttpResponse
                         │
HttpxSyncTransport ──────────────┤
                         │
                         └── GraphQL ───→ GraphQLClient ──→ GraphQLResponse
```

Above these protocol layers, tests remain organized by
business entity.

```
REST / GraphQL clients
          ↓
   Entity-specific tests
          ↓
     Business assertions
```

The REST and GraphQL clients therefore share infrastructure
without forcing both protocols into the same client or
response abstraction.

So the final architecture story becomes:
```
                    TestEcommerceAPI
                          │
              ┌───────────┴───────────┐
              │                       │
            REST                   GraphQL
              │                       │
          APIClient              GraphQLClient
              │                       │
        HttpResponse          GraphQLResponse
              │                       │
              └───────────┬───────────┘
                          │
                     HttpxSyncTransport
                          │
                   httpx.Client
                          │
                       Server
```


---

# 🎭 UI Testing Layer

The framework also contains a browser-based UI automation layer built with
Playwright.

The UI layer is intentionally separated from the REST/GraphQL transport
architecture:

```text
                         TestEcommerceAPI
                              │
                ┌─────────────┴─────────────┐
                │                           │
             API TESTING                 UI TESTING
                │                           │
          REST / GraphQL                 Playwright
                │                           │
          APIClient /                    Browser
        GraphQLClient                       │
                │                       BrowserContext
                │                           │
                │                          Page
                │                           │
                └───────────────┬───────────┘
                                │
                         WooCommerce
```

UI tests are organized by business behavior rather than by Page Object.

For the complete UI architecture, see:

`docs/development/README_UI_TESTING_GUIDE.md`

------------------------------------------------------------------
# 🔄 REST End-to-End Execution Flow

The following flow describes the REST API execution path, including the
current valid-test-data lifecycle.

GraphQL uses the same low-level `HttpxSyncTransport` transport but has its own
`GraphQLClient` and `GraphQLResponse` layers.

### Valid setup + operation under test

```text
pytest
 │
 ▼
Test
 │
 ▼
Fixture
 │
 ├── Builder
 │      ↓
 │   Factory
 │      ↓
 │   prepared in-memory data
 │
 └── Provisioner
        ↓
     Helper
        ↓
     API Layer
        ↓
     APIClient
        ↓
     HttpxSyncTransport
        ↓
     httpx.Client
        ↓
     🌐 Server
        ↓
     httpx.Response
        ↓
     HttpResponse
        ↓
     fixture validates setup + response body
        ↓
     ownership registration
        ↓
     clean test data
        │
        ▼
     Test operation
        ↓
     Helper → API → APIClient → HttpxSyncTransport
        ↓
     HttpResponse
        ↓
     Test status assertion
        ↓
     Validator / Pydantic
        ↓
     Business assertions
```

The important distinction is that **test-data preparation and the operation
under test are separate flows**. The Fixture/Builder/Factory/Provisioner path
creates valid state; the Test then exercises the behavior it is actually
testing.


------------------------------------------------------------------
# 📦 Key Framework Components

## HttpxSyncTransport
Lowest layer.

Responsibilities:

- Own a pooled HTTPX client with connect and read timeouts.
- Prepare each attempt, apply the supplied strategy, and execute eligible retries.
- Buffer the final exchange as `HttpResponse`. Tests and validators inspect its status and data.


------------------------------------------------------------------
## APIClient

Orchestrates the full request lifecycle.

Responsibilities:

- build URL
- supply the retry policy and service identity
- structured logging
- return the transport's buffered `HttpResponse`


------------------------------------------------------------------
## HttpResponse

Buffered response shared by transport implementations. See the [API client guide](../development/README_API_CLIENT.md).

Provides:

- `.status_code`
- `.json`
- `.text`
- safe JSON parsing
- normalized interface


------------------------------------------------------------------
## API Layer

Example:

```
CustomersApi
OrdersApi
ProductsApi
```

Responsibilities:

- map endpoints
- call APIClient

Does NOT:

- validate business logic
- perform assertions


------------------------------------------------------------------
## Helper Layer

Example:

```
CustomersHelper
OrdersHelper
```

Responsibilities:

- orchestrate domain/API calls
- simplify common workflows
- combine API and DAO/DB operations where needed
- return parsed data or `HttpResponse`, depending on the caller's need

Helpers may:

- fetch API data
- fetch DB data
- participate in provisioning through the Provisioner

Helpers do **not** generate random test data, build scenario payloads, own
pytest lifecycle, register cleanup, or assert test expectations.

Test-data preparation belongs to the **Factory + Builder** layer. Real system
creation belongs to the **Provisioner**, which delegates the domain operation
to the Helper/API layers.


------------------------------------------------------------------
# 🧪 Validation Architecture

Validation is performed in **multiple layers**.

```
Structure validation
      ↓
API validation
      ↓
Business validation
      ↓
Database validation
```


------------------------------------------------------------------
# 🔍 Structure Validation

Structure validation uses **Pydantic models**.

Example:

```
customer_model = CustomerModel(**response.json)
```

Benefits:

- strong typing
- validation errors
- IDE support
- easier debugging


------------------------------------------------------------------
# 🧠 Validator Responsibilities

Validators **ONLY validate data**.

They must NOT:

❌ fetch API data
❌ query database
❌ orchestrate workflows

Correct architecture:

```
TEST / HELPER
     ↓
FETCH DATA (API / DAO)
     ↓
VALIDATORS
     ↓
PYDANTIC MODELS
```


------------------------------------------------------------------
# 🧪 Test Pattern (Recommended)

Example positive test flow:

```
customer = create_valid_customer()

response = customer_helper.get_customer_by_id(
    customer["id"],
    return_http_response=True
)

customer_model = assert_customer_retrieved_successfully(response)

assert_customer_identity(customer_model, customer["id"], customer["email"])

customer_helper.assert_customer_exists_and_matches_db(
    customer["email"],
    customers_dao
)
```


------------------------------------------------------------------
# 🧱 Fixture Responsibilities

Fixtures act as **pytest-facing gatekeepers for test data and lifecycle**.

For valid setup data they:

✔ obtain scenario data through the Builder/Factory path
✔ pass prepared data to the Provisioner
✔ receive the provisioning `HttpResponse`
✔ validate the setup status code
✔ validate the response structure
✔ register ownership for cleanup
✔ return safe, validated data to tests

The fixture is the connection point between **test-data preparation** and
**real system state**. It does not become the data factory itself.


------------------------------------------------------------------
# 🔧 Plugin Architecture

The framework uses **pytest plugins** located in:

```
EcommerceAPI/plugins/

api/
    shared_api.py
    shared_graphql.py
    customers.py
    orders.py
    products.py
    coupons.py

config_pytest.py
logging_plugin.py
entities.py
reporting.py
allure_autogen.py
cleanup_reporting.py
db_fixtures.py
test_execution_lock.py
```

Examples:

- logging_plugin.py
- reporting.py
- allure_autogen.py
- api/shared_api.py
- db_fixtures.py


Plugins handle:

- logging
- reporting
- entity discovery
- configuration
- fixture registration


------------------------------------------------------------------
# 📊 Reporting & Observability

Framework produces:

### Allure reports

Test results are written as:

```
reports/allure-results
```

CI uploads raw results and can generate standalone HTML artifacts. A separate queued publisher generates eligible public reports with persistent history, tracks source attempts and updates `gh-pages` atomically. GitHub deploys the site separately. See [Allure Reporting](../ci/README_ALLURE.md).

### Structured Logs

JSONL logs stored in:

```
reports/logs/
```

These logs are useful for:

- debugging CI failures
- log ingestion pipelines
- analytics


------------------------------------------------------------------
# 🧠 Configuration Model

Configuration follows a **single source of truth**.

```
    API_ENV
      │
      ▼
config_<entity>.py
      │
      ▼
   API_HOSTS
      │
      ▼
   APIClient
```

>Authentication credentials (WC_KEY / WC_SECRET) are generated independently during the bootstrap process and are intentionally kept separate from endpoint selection.

Rules:

- env vars parsed once
- values frozen at startup
- plugins consume resolved constants


------------------------------------------------------------------
# 🧪 CI Architecture

CI runs entity tests in **matrix mode**. The central `pr-validation.yml` coordinates the required PR Quality Gate; independent operational workflows cover broader tests. UI has a browser matrix, while shared checks run separately.

Each business entity runs independently:

```
customers
orders
products
coupons
```

Benefits:

✔ parallel execution
✔ faster feedback
✔ failure isolation


------------------------------------------------------------------
# 🧠 Mental Model

```text
Factory          → generate valid test data
Builder          → customize scenario data
Provisioner      → create real system state
HttpxSyncTransport       → send HTTP request
APIClient        → manage REST request lifecycle
GraphQLClient    → manage GraphQL request lifecycle
HttpResponse     → represent REST response
GraphQLResponse  → represent GraphQL response
API Layer        → map domain endpoints
Helper           → orchestrate domain/API workflows
Validator        → validate supplied data
Fixture          → manage setup lifecycle + ownership
Test             → assert behaviour
```


------------------------------------------------------------------
# 📌 Golden Rules

1️⃣ Tests own the HTTP status assertion for the operation they are testing
2️⃣ Validators only validate supplied data/response content
3️⃣ Factories generate valid data; Builders customize it
4️⃣ Provisioners create real system state from prepared data
5️⃣ Helpers orchestrate workflows; they do not generate test data or assert
6️⃣ Fixtures validate valid setup and register ownership
7️⃣ Transport layers never perform business validation
8️⃣ Structure validation happens via Pydantic models


------------------------------------------------------------------
# 👥 For New Contributors

If you are unsure where code belongs:

| Task | Location |
|------|----------|
| Generate valid test data | Factory |
| Customize scenario data | Builder |
| Create real test resource | Provisioner |
| Send HTTP request | HttpxSyncTransport |
| Manage REST request | APIClient |
| Manage GraphQL request | GraphQLClient |
| Wrap REST response | HttpResponse |
| Wrap GraphQL response | GraphQLResponse |
| Call REST endpoints | API layer |
| Orchestrate REST/domain workflow | Helper |
| Manage pytest setup + ownership | Fixture |
| Validate data | Validators |
| Assert behaviour | Tests |


------------------------------------------------------------------
# 🚀 Final Takeaway

The framework follows **QA architecture patterns** used by large engineering teams.

Key goals:

✔ clear separation of concerns
✔ maintainable validation logic
✔ readable tests
✔ reliable CI execution


------------------------------------------------------------------
# 📚 Recommended Reading

For deeper understanding:

- [Architecture Guide](../development/README_ARCHITECTURE.md)
- [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md)
- [Validators Guide](../development/README_VALIDATORS.md)
- [QA Developer Onboarding](README_QA_DEVELOPER_ONBOARDING.md)
- [UI Testing Guide](../development/README_UI_TESTING_GUIDE.md)
- [Project Navigation](../project-structure/README_project_navigation.md)


------------------------------------------------------------------
# 🧪 Shared Test Suites (Framework-Level Tests)

The framework also contains shared tests that validate infrastructure,
security, and environment behavior before running entity-specific tests.

Directory structure:


```
tests/shared/
    unit_tests/
        clients/
            test_api_client_retries.py
        test_data_infrastructure/
            test_product_factory.py
            test_resource_ownership.py
    preflight/
        test_logging_globals.py
    security/
        test_authentication_matrix.py
        test_authentication_success.py
    contracts/
           rest/
              test_api_connectivity.py
              test_response_format.py
           graphql/
              test_graphql_connectivity.py
              test_product_mutation_schema.py
```

Purpose of each category:

Unit tests
----------
Verify isolated framework logic without WooCommerce, a database, or network
access. Run them with `pytest tests/shared/unit_tests -m unit -v`.

The standalone Preflight workflow runs Unit before Preflight. In the central
pull-request workflow, Unit and Preflight run as independent jobs and both are
required by the PR Quality Gate.

Preflight tests
---------------
Verify the test environment and framework configuration before executing
the full test suite.

Examples:
- logging configuration
- correlation ID and nodeid propagation
- pytest configuration and marker registration

Preflight does not call the live API. API connectivity and REST response
format checks belong to the shared REST contract suite.

---

Security tests
--------------
Validate authentication and access control behavior.

Example matrix:

4 entities
× 4 HTTP methods
× 3 invalid credential cases
= 48 security tests

---

Contract tests
------------------
Contract tests validate the expected API response structure.

The shared REST contract tests check collection endpoint availability and the
basic response format: HTTP 200, JSON content type, and a JSON array. They call
the live WooCommerce API and do not validate each entity's fields.

GraphQL contract tests validate GraphQL schema-level expectations,
such as the availability of required GraphQL types and mutation
fields.

GraphQL contract tests do not replace entity-specific GraphQL tests.
They validate the GraphQL API contract at framework level, while
tests under `tests/<entity>/graphql/` validate business behaviour.

------------------------------------------------------------------
