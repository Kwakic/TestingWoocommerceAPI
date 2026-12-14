# TestEcommerceAPI Architecture – Unified API Automation Suite

A unified, multi-team API automation platform for testing Customers, Orders, Coupons, Products, and other microservices in the Ecommerce ecosystem.

This README reflects the current repository layout and recent changes:
- REST and GraphQL share HTTPX-based synchronous and asynchronous transports, protocol contracts and service authentication.
- Reporting moved to Allure (pytest writes Allure results; CI generates HTML).
- Plugins are modular and live under the shared framework package.
- CI uses segmented workflows (preflight, smoke, regression, etc.)
  combined with matrix execution (one job per microservice where applicable).
- Runtime Docker images are kept small and do not include Allure by default.

---

## 🗃️ Repository layout (important parts)

Top-level (trimmed):

```
.
├── EcommerceAPI/              # installable framework
│   ├── pyproject.toml         # package and dependencies
│   ├── src/
│   │   ├── auth/              # strategies, factory and resolver
│   │   ├── clients/           # sync/async REST and GraphQL clients
│   │   ├── core/              # request/response and transport contracts, retries
│   │   ├── transports/        # httpx_sync.py and httpx_async.py
│   │   ├── integrations/      # application-specific identity and readiness
│   │   └── metadata/entity_metadata.py
│   └── plugins/
│       ├── config_pytest.py
│       ├── logging_plugin.py
│       ├── entities.py
│       ├── api/
│       │   ├── shared_api.py
│       │   ├── shared_async.py
│       │   ├── shared_graphql.py
│       │   ├── customers.py
│       │   ├── products.py
│       │   ├── orders.py
│       │   └── coupons.py
│
├── tests/                     # entity and framework-level test suites
│   ├── customers/
│   ├── products/
│   ├── orders/
│   ├── coupons/
│   ├── shared/                 # unit, preflight, contract, security, shared smoke
│   └── ui/
│       ├── config/
│       ├── pages/
│       ├── components/
│       ├── data/
│       ├── tests/
│       └── conftest.py
├── docs/                      # framework + CI + guides
├── scripts/                   # setup + CI helpers
├── .github/workflows/         # CI pipelines
├── Makefile                   # orchestration
├── docker-compose.wp.yml
├── .env.example
├── .env                       # ignored Docker host profile
├── .env.wamp                  # ignored existing-WAMP profile
└── conftest.py                # pytest plugin registration
```

👉 For a full breakdown of the structure, responsibilities, and where to extend the framework:

📚 [Full Project Structure](../project-structure/README_project_navigation.md)


---

# ⚙️ Execution Model (How tests actually run)

The framework is designed to be executed through a **controlled orchestration layer**, not by calling `pytest` directly.

👉 The default host-based entrypoint is:

```bash
make run
```

To validate the packaged Docker test runner, build `ecommerceapi-test-runner`
and run `make test-docker`. That target orchestrates the containerized suite
and by default cleans up the WooCommerce infrastructure it starts; reuse mode
leaves an existing provisioned stack running. See the
[Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md) for
details.

## 🧩 What make run does

`make run` orchestrates the full lifecycle:

**1. 🐳 Spin up environment**
* Docker Compose starts WordPress + WooCommerce

**2. 🔑 Provision credentials**
* WooCommerce generates WC_KEY / WC_SECRET
* Credentials are injected into runtime environment

**3. ⚙️ Configure framework**
* Environment variables resolved
* API client configured dynamically

**4. 🧪 Execute tests**
* pytest runs with proper environment
* Allure results are generated

**5. 📦 Collect artifacts**
* Reports (Allure)
* Structured logs

After `make run`, the Docker infrastructure remains available for local
iteration; use `make down` when finished. Managed `make test-docker` stops the
WooCommerce infrastructure it started; `DOCKER_INFRA=reuse` leaves an existing
provisioned stack running. Infrastructure persistence is separate from test-data ownership: reuse mode
does not disable fixture teardown or resource cleanup, so test-created records
may be deleted even though the database and containers remain. See the
[Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md)
for the detailed lifecycle table.

---

## ❗ Why NOT run pytest directly?

Pytest runs the selected tests and fixtures. It does not provision a site. Offline unit and preflight checks can run directly. Live tests require the matching site's URL, credentials and any data prerequisites.

- Use `make run` for the host-based Docker workflow.
- Use `make test-docker` for the container runner.
- Run a focused pytest selection directly against a provisioned checkout, or select `API_ENV=local` for the supported WAMP REST tests.

---

## 🧠 Design Principle

👉 pytest is the execution engine,
👉 `make run` orchestrates the default host-based workflow
👉 `make test-docker` orchestrates containerized test execution

```
make run
   ↓
Docker + setup
   ↓
pytest
   ↓
plugins
   ↓
fixtures (api/)
   ↓
helpers
   ↓
API / DB
```

---

## 🧠 Architecture Style

The framework contains two execution domains:

```text
                         TestEcommerceAPI
                                │
                 ┌──────────────┴──────────────┐
                 │                             │
              API TESTING                   UI TESTING
                 │                             │
          REST / GraphQL                   Playwright
                 │                             │
      APIClient / GraphQLClient            Browser
                 │                             │
       SyncTransport → HttpxSyncTransport      BrowserContext
                 │                             │
                 │                           Page
                 │                             │
                 └──────────────┬──────────────┘
                                │
                         WooCommerce SUT
```

The API and UI layers share the same application under test and environment
bootstrap, but they use different execution and abstraction layers.

The API architecture owns HTTP transport, API clients, helpers, validators,
database access and API-specific fixtures.

The UI architecture owns browser lifecycle, BrowserContexts, Pages, Page
Objects, components, roles and browser-specific execution.

The complete UI architecture is documented in:

`docs/development/README_UI_TESTING_GUIDE.md`


---

## 🧩 Shared framework package (EcommerceAPI)

- This folder is a pip-installable package: use `pip install -e './EcommerceAPI[dev]'` for local development.
- Only *shared* pytest plugins belong in `EcommerceAPI/plugins/`. They are global to all test suites.
- `EcommerceAPI/src/` contains universal utilities used by all microservices (logging, request helpers, env utils, etc.).

Key shared plugins:
- `logging_plugin.py` — logging setup, ContextVar injection, early redaction, structured JSONL output, and session metadata.
- `reporting.py` — Allure labels + attach structured JSONL logs on failed tests.
- `allure_autogen.py` — ensures results directory lifecycle and optionally generates Allure HTML at session finish if `AUTO_ALLURE_REPORT` is enabled.
- `api/shared_api.py`, `db_fixtures.py`, `entities.py`, `config_pytest.py` — other shared fixtures/config.

---

## How plugins are loaded

The repository [conftest.py](../../conftest.py) registers the logging, reporting, resource, protocol and execution-lock plugins. The REST and GraphQL fixture modules live under `EcommerceAPI/plugins/api/`. The resource registry fixture lives in `EcommerceAPI/plugins/entities.py`.

Order matters: logging must load first so all log records are created with the custom factory and redaction rules.

When adding a new entity plugin, add its module to this `pytest_plugins` list so
pytest loads the entity fixtures and helpers.

---

### 🧩 API Plugin Layer — REST and GraphQL

The `EcommerceAPI/plugins/api/` directory contains shared pytest plugins for
the API-facing test infrastructure.

The session-scoped synchronous fixtures and function-scoped async fixtures live here:

```text
EcommerceAPI/plugins/api/
├── shared_api.py
├── shared_graphql.py
└── shared_async.py
```

They have different responsibilities:

```text
shared_api.py
    ↓
Shared REST infrastructure

shared_graphql.py
    ↓
Shared GraphQL infrastructure

shared_async.py → async_api_client and async_graphql_client on the test event loop
```

`shared_graphql.py` provides the shared GraphQL test infrastructure, including
the `graphql_client` fixture and the configuration/authentication wiring
needed by GraphQL tests.

It does **not** contain Product, Customer, Order, or Coupon GraphQL business
behavior.

Entity-specific plugins remain separate:

```text
EcommerceAPI/plugins/api/
├── shared_api.py       ← shared REST infrastructure
├── shared_graphql.py   ← shared GraphQL infrastructure
├── shared_async.py     ← loop-local async REST and GraphQL fixtures
├── customers.py       ← Customer API fixtures/helpers
├── products.py         ← Product API fixtures/helpers
├── orders.py           ← Order API fixtures/helpers
└── coupons.py          ← Coupon API fixtures/helpers
```

Entity-specific GraphQL behavior remains in the corresponding test domain:

```text
tests/products/graphql/
tests/customers/graphql/
tests/orders/graphql/
tests/coupons/graphql/
```

Framework-level GraphQL contract tests remain under:

```text
tests/shared/contracts/graphql/
```

### 🧩 API Fixture Layer (plugins/api/)

This layer provides **entity-scoped pytest fixtures** and is responsible for:

- Creating domain-specific test data (e.g. `create_valid_customer`)
- Providing entity helpers (for example, `customer_helper`, `products_helper`)
- Abstracting API interactions from test code

It acts as the bridge between:

pytest → fixtures → helpers → API client

This design ensures:
- Tests remain clean and declarative
- Business logic stays in helpers
- API details are fully encapsulated



---

### Execution modes and resource ownership

The normal domain helpers, builders, factories and provisioners remain
synchronous. Async tests can reuse synchronous setup fixtures (which finish
before the coroutine runs) and the existing ownership registry. Use the async
client for the operations that actually need nonblocking I/O. Do not duplicate
every domain layer solely to add `async` to its name.

| Concern | Synchronous | Asynchronous |
|---|---|---|
| Fixture | `api_client`, `graphql_client` | `async_api_client`, `async_graphql_client` |
| Pool | Session fixture per xdist worker | Function fixture on the test loop |
| HTTP engine | `httpx.Client` | `httpx.AsyncClient` |
| Waiting between retries | `time.sleep()` | `await asyncio.sleep()` |
| Independent requests | Sequential by default | Explicit `TaskGroup` or `gather()` |
| Resource ownership | Existing registry and teardown | Same registry; join child tasks before teardown |

`pytest-xdist` provides process-level test parallelism for both modes. The async
transport defaults to four active attempts per pool, not four across the whole
suite. Keep independent test data isolated and account for all workers and pools
when selecting concurrency.

The shared contracts deliberately avoid native HTTPX response objects in tests.
Application identities and readiness remain in the integration/fixture layers,
not the transport. See [API Client Guide](README_API_CLIENT.md) for network
settings, retries, deadlines, pool ownership and OAuth1 redirect limitations.

## 🧪 Running tests (advanced / internal)

⚠️ This is **not the recommended way** to run the framework.

👉 Use `make run` for normal host-based development. Use `make test-docker` to
validate the packaged runner; use direct `pytest` when the environment is
already prepared.

---

### 🔧 When to use this

Direct `pytest` execution is useful for:

- debugging a specific test
- developing locally with an already running environment
- CI internal steps (inside jobs)

---

### 🧪 Examples

Run full test suite:

```bash
pytest tests --alluredir=reports/allure-results
```

Run a single microservice:


```
pytest tests/customers --alluredir=reports/customers/allure-results
```

Run Product GraphQL tests directly when the environment is already prepared:

```bash
pytest tests/products/graphql/ -v
```

Run shared GraphQL contract tests:

```bash
pytest tests/shared/contracts/graphql/ -v
```

---

### ❗ Requirements

This assumes:

* environment is already running (Docker)
* credentials are already valid
* configuration is already resolved

Otherwise results will be unreliable.

---

---

## Docker execution

The [Compose file](../../docker-compose.wp.yml) defines the application stack. The [Makefile](../../Makefile) selects the checkout's project, published ports and managed or reuse lifecycle. Host pytest uses those ports. Container pytest reaches WordPress by its service name. Use the existing runner target and pass a pytest selector to focus a run. See the [Docker infrastructure guide](../ci/README_DOCKER_INFRASTRUCTURE.md).

---

### 🪟 Windows (Git Bash) Compatibility

When using **Git Bash** on Windows, Unix-style paths passed to Docker
Compose commands may be rewritten automatically by the shell.

For example:

```text
/var/www/html
```

may become:

```text
C:/Program Files/Git/var/www/html
```

This causes WP-CLI to fail with an error similar to:

```text
Error: This does not seem to be a WordPress installation.
```

To prevent this, the framework disables Git Bash path conversion by
setting:

```text
MSYS_NO_PATHCONV=1
```

before executing Docker Compose commands that invoke WP-CLI.

> **Note**
>
> This behavior is specific to Git Bash on Windows.
> Linux, macOS and GitHub Actions are not affected.


---

## 🛠️ CI/CD Architecture

The framework uses **segmented GitHub Actions workflows**, not a single monolithic pipeline.

Each workflow answers a specific question:

- preflight → can the framework run?
- smoke → are critical flows working?
- contract → did the schema change?
- integration → API ↔ DB consistency
- regression → full coverage
- performance → latency + SLA
- security → auth & permissions

GraphQL follows the same segmented CI model. It is a test protocol, not a new
CI tier by itself.

GraphQL tests are selected by pytest markers and therefore run through the
existing CI suite workflows and reusable test runner:

```text
GraphQL test
    ↓
pytest markers
    ↓
existing CI suite
    ↓
reusable test runner
```

For example, framework-level GraphQL contract tests belong to the `contract`
suite, while entity-level GraphQL tests are classified according to the type
of behavior they verify.

This design provides:

- Faster feedback
- Clear failure ownership
- Independent execution
- Better reporting (Allure per suite)

---

### Pull-request validation at a glance

`pr-validation.yml` coordinates the focused PR test set and exposes one
**PR Quality Gate**:

```text
Pull Request
   ├── Impact analysis + static checks
   ├── Unit + offline Preflight
   ├── Focused shared Contract
   ├── Entity Smoke matrix
   ├── Shared Smoke (one shared job)
   └── Curated Integration matrix
                │
                ▼
         PR Quality Gate
```

Shared Smoke is a framework-level check from `tests/shared/`. The current
test validates the authenticated GET path across every discovered entity.
It is separate from entity Smoke, which validates entity-owned critical
behavior. Full Contract and UI run as separate informational PR workflows.
Allure report generation is diagnostic and is not an input to the PR
Quality Gate.

For the full workflow dependencies, marker selection, Shared Smoke
explanation, and branch-protection migration policy, see
[`README_CI_ARCHITECTURE.md`](../ci/README_CI_ARCHITECTURE.md) and
[`README_GITHUB_PRODUCTION_SETTINGS.md`](../ci/README_GITHUB_PRODUCTION_SETTINGS.md).

---

## 🚀 CI Platform

The framework is designed for **GitHub Actions**.

Previous references to GitLab CI are legacy and no longer supported.

Key integrations:
- GitHub Actions (execution)
- GitHub Pages (Allure reports)
---

## 🌍 Environment & Configuration

The framework intentionally separates **environment selection** from
**authentication**.

### Local development

- `.env` supplies Docker host-based settings (`API_ENV=test`).
- `.env.wamp` supplies the existing WAMP settings (`API_ENV=local`).
- Never commit secrets to the repository.
- During `make run`, Docker WooCommerce generates a fresh pair of
  REST API credentials (`WC_KEY` / `WC_SECRET`), which are merged into
  `.env` only; `.env.wamp` is untouched.

WAMP is external and is not started or provisioned by Docker. Run only the
REST API suites directly with `API_ENV=local`; GraphQL and Playwright UI tests
currently require Docker/CI provisioning.

### Continuous Integration

GitHub Actions does not use the repository `.env` file.

Instead, each workflow provisions a fresh WooCommerce environment,
generates new REST API credentials, and injects them directly into the
workflow environment.

### Runtime configuration

The framework resolves the active API endpoint dynamically using:

```text
API_ENV
    ↓
config_<entity>.py
    ↓
API_HOSTS
    ↓
APIClient
```

This means:

- `.env` and `.env.wamp` each store credentials and direct database settings
  for their own profile.
- `API_ENV` selects the active environment.
- Entity configuration files own endpoint mappings.
- REST endpoints, GraphQL endpoints, and direct DB credentials are loaded
  from the selected profile. GitHub Actions supplies its own values.

### GraphQL configuration

GraphQL follows the same environment-aware approach, but uses its own
framework configuration because `/graphql` is a GraphQL endpoint rather than
an entity-specific REST endpoint.

```text
API_ENV
   ↓
config_graphql.py
   ↓
get_graphql_host()
   ↓
GraphQLClient
```

GraphQL and REST share the authentication resolver and factory. Each service selects its own identity.

Docker/CI authenticated GraphQL mutations use WordPress Application Passwords:

```text
WP_ADMIN_USER
WP_ADMIN_APP_PASSWORD
        ↓
     BasicAuth
        ↓
 GraphQLClient
```

The Docker WordPress service uses:

```yaml
WP_ENVIRONMENT_TYPE: local
```

because the local Docker stack serves WordPress over plain HTTP. This enables
WordPress Application Password authentication in the local environment.

The GraphQL environment therefore has two separate concerns:

```text
Endpoint
  API_ENV → config_graphql.py → GraphQLClient

Authentication
  WP_ADMIN_USER + WP_ADMIN_APP_PASSWORD
             → BasicAuth → GraphQLClient
```


For a complete explanation of the configuration architecture, see:

👉 `docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md`

This document is the canonical reference for environment selection,
endpoint resolution and runtime configuration.

---

# 🧩 Failure Handling & Data Integrity Layers

The framework enforces reliability and correctness through **three complementary layers**:

| Layer | Responsibility |
|------|----------------|
| 🚪 Env Gate (`api_client` fixture) | Check administrator capability when the functional fixture first runs in each worker |
| RetryPolicy and transport | Decide whether another send is eligible and execute it |
| 📦 Pagination | Ensure **data integrity + fail-fast correctness** |

---

## 🚪 1. Environment Gate (Session-Level)

- Runs on first use of the session fixture in each worker
- Calls `system_status`
- Aborts execution using `pytest.exit()` if:
  - credentials are missing
  - the readiness route returns any status other than 200
  - API is unreachable

👉 Prevents:
- noisy test runs
- repeated failures
- infinite pagination loops caused by invalid environment

---

## 2. Retry decisions and execution

The REST client supplies a policy. The transport applies it after each eligible attempt:

- Retries:
  - `429` (rate limiting)
  - `500`, `502`, `503`, `504`
  - connection issues

- Does **NOT**:
  - raise on 4xx
  - enforce business correctness

Only GET, HEAD, OPTIONS, PUT and DELETE are eligible. GraphQL POST is sent once. See the [API client guide](README_API_CLIENT.md#lifecycle-retries-and-identity) for delay, timeout and ownership semantics.

---

## 📦 3. Pagination (Data Integrity Layer)

Pagination is responsible for **correctness of aggregated data**, not transport.

### Key guarantees:

- 🚨 Fail-fast on deterministic errors (all 4xx except 429)
- 🛑 Abort pagination if a page fails after retries
- ❌ Never silently skip pages
- 📊 Never return partial datasets

### Why this exists:

The environment gate only validates **once at session start**.

Failures can still occur:
- mid-test
- per-endpoint (permissions)
- due to bad parameters

👉 Pagination enforces correctness **at the point of data aggregation**

---

## 🧠 Design Principle

Each layer handles a different failure moment:

| When | Who handles it |
|------|----------------|
| At functional fixture setup | WooCommerce readiness check |
| During a transient failure | RetryPolicy and transport |
| During data aggregation | 📦 Pagination |

This avoids:
- duplicated logic
- hidden failures
- inconsistent datasets

---

## Reports & logs layout

Examples (host `./reports/`):

```
reports/
├── customers/
│   ├── allure-results/      ← raw Allure jsons & attachments
│   └── allure-report/       ← generated HTML (index.html)
└── logs/
    └── customers/
        └── test/
            └── test_debug_structured_<RUN_ID>_<PROCESS_ID>.jsonl
```

- The logging plugin writes structured JSONL logs to `LOG_DIR` (default: `reports/logs`).
- `reporting.py` attaches the worker’s structured JSONL file on a failed test call when the file exists and redaction is enabled.

---

## Adding a new entity

When adding a new API entity, keep the entity structure consistent with the
existing domains.

1. Create `tests/<entity>/` and follow the established layout used by the
   existing entity suites.
2. Add the entity API plugin under `EcommerceAPI/plugins/api/<entity>.py`.
3. Register the new entity plugin in the top-level `conftest.py`
   `pytest_plugins` list.
4. Add the entity to the framework's entity metadata/discovery configuration
   where required so matrix-driven CI can discover it.
5. If the entity needs a local Docker/matrix profile, add the corresponding
   profile configuration.
6. Add entity-specific tests under `tests/<entity>/`.

If the entity exposes GraphQL, follow the same domain structure:

```text
tests/<entity>/
├── api/                         ← REST behavior
├── graphql/                     ← GraphQL behavior
└── ...
```

Do not create a new GraphQL fixture implementation for each entity. Reuse the
shared `graphql_client` fixture from `EcommerceAPI/plugins/api/shared_graphql.py`.

Framework-level GraphQL contract tests belong under:

```text
tests/shared/contracts/graphql/
```

---

## Troubleshooting checklist

- No Allure HTML:
  - Did pytest write to `--alluredir`? Is the results folder non-empty?
  - Is `AUTO_ALLURE_REPORT` truthy and is `allure` installed in the environment attempting generation?
- Structured logs missing:
  - Is `ENABLE_STRUCTURED_LOGS=true`? Is `LOG_DIR` writable?
- Duplicate or missing logging fields:
  - Ensure `EcommerceAPI.plugins.logging_plugin` loads first (conftest order) — it installs the LogRecord factory.

---

## Quick commands

- Install framework locally:
  ```bash
  pip install -e './EcommerceAPI[dev]'
  ```

- Run customers tests and write Allure results:
  ```bash
  pytest tests/customers --alluredir=reports/customers/allure-results
  ```

- Generate HTML from results (local/CI where Allure CLI is present):
  ```bash
  allure generate reports/customers/allure-results -o reports/customers/allure-report --clean
  ```

- Run the customer suite in the Docker test runner:
  ```bash
  make test-docker PYTEST_ARGS='tests/customers/api'
  ```

---
## 🔐 Golden Rules

1. Plugins must not import from `tests/` at runtime.
2. Fixtures own test-data lifecycle and provide the appropriate test interface.
3. Helpers orchestrate API/domain workflows; they do not manage fixture lifecycle.
4. Tests use the public fixture/Helper interfaces rather than internal framework layers.
5. Keep entity-specific changes isolated and consistent with the existing architecture.

---
## 🔗 REST and GraphQL — Architecture Summary

REST and GraphQL share a sending contract for each execution mode. The diagram shows both execution modes. Async clients use the same protocol builders and response projection with `AsyncTransport.send` and a loop-local HTTPX pool. See the [async lifecycle and concurrency example](README_API_CLIENT.md#using-async-clients).

```mermaid
flowchart TD
    F[Pytest fixtures and service identities] --> S[APIClient / GraphQLClient]
    F --> A[AsyncAPIClient / AsyncGraphQLClient]
    S --> T[SyncTransport.send]
    A --> U[await AsyncTransport.send]
    T --> H[HttpxSyncTransport · httpx.Client]
    U --> I[HttpxAsyncTransport · httpx.AsyncClient]
    H --> R[Buffered HttpResponse]
    I --> R
    R --> V[REST assertion or GraphQL envelope projection]
```

The main responsibilities are:

| Component | Responsibility |
|---|---|
| `shared_api.py` | Shared REST pytest infrastructure |
| `shared_graphql.py` | Synchronous GraphQL fixture |
| `shared_async.py` | Async REST and GraphQL fixtures |
| `clients/protocols.py` | Shared request construction and protocol reporting |
| `APIClient` / `AsyncAPIClient` | REST request orchestration in each execution mode |
| `GraphQLClient` / `AsyncGraphQLClient` | GraphQL request orchestration and envelope projection |
| `SyncTransport` / `AsyncTransport` | Sending and closure contracts for their respective execution modes |
| `RequestContext`, `RetryPolicy`, `HttpResponse`, `GraphQLResponse` | Shared request, retry and response semantics |
| `HttpxSyncTransport` and `HttpxAsyncTransport` | Own their respective HTTPX pools, prepare and sign attempts, and execute the shared retry policy |
| Entity plugins | Entity-specific fixtures/helpers |
| Entity tests | Business behavior and assertions |
| `tests/shared/contracts/` | Framework/API contract checks |

Both execution modes use the same authentication resolver and factory. REST defaults to WooCommerce OAuth1 and GraphQL defaults to a WordPress Application Password. See the [authentication guide](../framework/README_AUTHENTICATION.md).

---

## Code review responsibilities

Domain teams maintain entity implementations and their tests. The QA platform maintains cross-domain contracts, UI journeys, CI and shared helpers. A test can use another domain's factory while staying under the owning domain's review rules. [Ownership and review rules](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)

## Final note

The framework is designed for multi-team scale: independent entity test folders,
shared plugins for consistent behavior, and CI matrix support for fast, isolated
feedback. Keeping Allure generation optional and CI-installed (rather than baked
into images) yields smaller images and more reproducible CI runs.
