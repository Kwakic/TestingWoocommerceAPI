# 📁 Project Structure Guide

Quick navigation to understand what each directory does and where to find related documentation.

---

## 🗺️ Visual Project Map

```
TestEcommerceAPI (Root)
│
├── 📚 docs/                          ← Documentation Hub (START HERE)
├── 🔧 EcommerceAPI/                  ← Shared Framework Package
├── 🧪 tests/                         ← Domain-Driven Test Suites
├── 📊 reports/                       ← Test Results & Artifacts
├── ⚙️  .github/                      ← CI/CD & GitHub Actions
├── 🛠️  scripts/                      ← Utility Scripts
├── 📦 Root Config Files              ← Project Configuration
│
└── [Full tree below ↓]
```

---

## 📚 **Docs/** — Documentation Hub

Your **single source of truth** for learning the framework.

| Directory | Purpose | Best For |
|-----------|---------|----------|
| **getting-started/** | Onboarding & framework overview | New team members |
| **development/** | How to write tests & extend framework | Test writers, QA devs |
| **framework/** | Technical deep-dives (plugins, auth, config) | Framework maintainers |
| **ci/** | CI/CD pipeline design & workflows | DevOps, pipeline setup |
| **contributing/** | Contributing, changelog, packaging | Contributors |
| **observability/** | Optional OpenTelemetry log export | Observability and diagnostics |
| **project-structure/** | This directory structure | Navigation & orientation |

### 📖 Key Documents

| Document | Read When |
|----------|-----------|
| [Framework Overview](../getting-started/README_FRAMEWORK_OVERVIEW.md) | You're new to the project |
| [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md) ⭐ | Writing tests (canonical reference) |
| [API Client Guide](../development/README_API_CLIENT.md) | HTTPX sync/async REST and GraphQL, pool ownership, retries and network settings |
| [Authentication Guide](../framework/README_AUTHENTICATION.md) | Service identities, supported strategies, fixtures and negative controls |
| [Plugins Reference](../framework/README_PLUGINS_REFERENCE.md) | Understanding fixtures & plugin system |
| [CI Architecture](../ci/README_CI_ARCHITECTURE.md) | Understanding workflows & pipelines |
| [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md) | Local, Docker and CI test commands |
| [Allure Reporting](../ci/README_ALLURE.md) | History, publication and recovery |
| [GitHub Production Settings](../ci/README_GITHUB_PRODUCTION_SETTINGS.md) | Branch protection and review policy |
| [Git Workflow Handbook](../ci/README_GIT_WORKFLOW_HANDBOOK.md) | Branching and PRs |
| [Git Worktree Guide](../contributing/README_GIT_WORKTREE_GUIDE.md) | Independent checkouts and environments |
| [Test Data Architecture](../development/README_TEST_DATA_ARCHITECTURE.md) | Builders, factories, provisioning and cleanup |

---

## 🔧 **EcommerceAPI/** — Shared Framework Package

**Installable Python package** that all tests depend on.

### What It Does
- Provides reusable **pytest fixtures** (one per domain: customers, products, orders, coupons)
- Implements **shared HTTP transport contracts** with pooled synchronous and asynchronous HTTPX adapters
- Defines shared sync/async REST and GraphQL clients and entity-specific API operations
- Supplies **data validators** & Pydantic models
- Offers **shared utilities** (logging, DB ops, credentials, etc.)
- Manages **configuration & environment resolution**

### Structure

```text
EcommerceAPI/
├── plugins/                   ← pytest integration and domain fixtures
│   ├── api/                   ← Domain and shared sync/async REST/GraphQL fixtures
│   ├── allure_autogen.py      ← Local Allure HTML generation
│   ├── cleanup_reporting.py   ← Cleanup reporting
│   ├── config_pytest.py       ← pytest configuration/hooks
│   ├── db_fixtures.py         ← Database fixtures
│   ├── entities.py            ← Entity dependency wiring
│   ├── logging_plugin.py      ← Structured logging integration
│   ├── reporting.py           ← Test reporting metadata
│   └── test_execution_lock.py ← Test execution locking
├── src/
│   ├── auth/                 ← Authentication strategies
│   ├── clients/              ← Sync/async REST and GraphQL client orchestration
│   ├── configs/              ← Environment and runtime configuration
│   ├── core/                 ← Transport contract, retry policy and responses
│   ├── integrations/         ← Application-specific identity and readiness
│   ├── entities/             ← Customers, products, orders, coupons
│   ├── manual_cleanup_scripts/ ← Manual cleanup utilities
│   ├── metadata/             ← Entity ownership and discovery metadata
│   ├── shared/               ← Shared APIs, assertions and helpers
│   ├── test_data/            ← Builders, factories, ownership, provisioning, seeds
│   ├── transports/           ← Concrete synchronous and asynchronous HTTPX adapters
│   └── utils/                ← Reusable utilities
├── README.md
└── pyproject.toml            ← Package metadata & dependencies
```

See the [full project tree](#-full-project-tree) for the individual files visible in the supplied snapshot. For deeper entity internals, see the [Architecture Guide](../development/README_ARCHITECTURE.md).

### 📝 When to Edit

- **Add new domain?** → Create `src/entities/{domain}/` with DAOs, APIs, validators, models
- **Add shared utility?** → Add to `src/utils/`
- **Add new auth scheme?** → Add to `src/auth/`
- **Change HTTP execution or connection settings?** → Review `src/transports/`; keep shared request, response and retry contracts in `src/core/`.
- **Change REST or GraphQL request construction?** → Review `src/clients/`, including `protocols.py`.
- **Change async client fixtures?** → Review `plugins/api/shared_async.py`.
- **Add new fixture?** → Add to `plugins/api/{domain}.py` or `plugins/*_fixtures.py`

### 📖 Read Also

- [Plugins Reference](../framework/README_PLUGINS_REFERENCE.md)
- [API Client Guide](../development/README_API_CLIENT.md)
- [Authentication Guide](../framework/README_AUTHENTICATION.md)

---

## 🧪 **Tests/** — Domain-Driven Test Suites

Each **business entity owns its own test suite**. Independent, scalable, and clear ownership.

### Structure

```text
tests/
├── customers/                ← REST, configuration, data, performance
├── products/                 ← REST, GraphQL, configuration, data, performance
├── orders/                   ← REST, configuration, data, performance
├── coupons/                  ← REST, configuration, data, performance
├── shared/
│   ├── contracts/            ← REST and GraphQL contracts
│   ├── preflight/            ← Framework readiness
│   ├── security/             ← Authentication and permission checks
│   └── unit_tests/           ← Isolated framework and CI logic
│       ├── test_data_infrastructure/
│       ├── test_async_transport.py
│       ├── test_httpx_network_policy.py
│       ├── test_httpx_sync.py
│       ├── test_sync_transport_contracts.py
│       ├── test_execution_lock.py
│       ├── test_execution_reporting.py
│       ├── test_manual_entity_selection.py
│       ├── test_portal_publication.py
│       ├── test_pr_impact.py
│       ├── test_pr_quality_gate.py
│       ├── test_team_ownership.py
│       └── ...
├── ui/
│   ├── components/           ← Shared UI components
│   ├── config/               ← UI configuration
│   ├── data/                 ← UI test data and seed images
│   ├── fixtures/             ← Browser, authentication and resources
│   ├── pages/                ← Page Objects by feature
│   └── tests/                ← Account, admin, auth, catalog, home, shopping
├── conftest.py
└── README.md
```

The full tree below lists the files visible at depth four (excluding generated build output). Deeper UI and contract test files are not expanded in that snapshot; see the async navigation table for known deeper contract tests.

### 📋 Test Types per Domain

The entity suites use these markers and locations; the exact selection depends on the domain:

| Test Type | Location | Examples |
|-----------|----------|----------|
| **Smoke** | `api/` | Create, read, delete basic operations |
| **Integration** | `api/` | Multi-step workflows, cross-entity tests |
| **Regression** | `api/` | Bug fixes, edge cases, known issues |
| **Performance** | `performance/` | Sequential response-time trend checks and thresholds |

### 📖 Team Guides

Use the registry to find the logical owner and GitHub reviewer for each domain. [Ownership and review rules](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)

| Domain | Team Guide |
|--------|-----------|
| **customers/** | [Customers Guide](../development/team-guides/README_CUSTOMERS.md) |
| **products/** | [Products Guide](../development/team-guides/README_PRODUCTS.md) |
| **orders/** | [Orders Guide](../development/team-guides/README_ORDERS.md) |
| **coupons/** | [Coupons Guide](../development/team-guides/README_COUPONS.md) |
| **shared/** | Framework-level validation — no dedicated team guide |

### 📝 When to Edit

- **Add domain test?** → Create `tests/{domain}/api/test_*.py`
- **Add test data?** → Add to `tests/{domain}/data/`
- **Add domain fixture?** → Add to `tests/{domain}/conftest.py`
- **Add shared unit test?** → Add to `tests/shared/unit_tests/` and mark it `unit`
- **Add shared API/environment test?** → Add to `tests/shared/{contracts,security,preflight}/`

### 📖 Read Also

- [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md)
- [Team Guides](../development/team-guides/) — Domain-specific conventions
  - [Customers Guide](../development/team-guides/README_CUSTOMERS.md)
  - [Products Guide](../development/team-guides/README_PRODUCTS.md)
  - [Orders Guide](../development/team-guides/README_ORDERS.md)
  - [Coupons Guide](../development/team-guides/README_COUPONS.md)

---

## 📊 **Reports/** — Test Results & Artifacts

Generated test results, logs, and interactive reports.

```
reports/
│
├── allure-report/                    ← Interactive HTML report
│   ├── data/                         ← Allure data files
│   ├── export/                       ← Export data
│   ├── history/                      ← Historical trends
│   ├── plugins/                      ← Allure plugins
│   ├── widgets/                      ← Report widgets
│   ├── app.js                        ← Report application
│   ├── favicon.ico
│   ├── index.html                    ← Open this in browser
│   └── style.css
│
├── allure-results/                   ← Raw test results (JSON)
│   ├── *-result.json                 ← Test execution results
│   ├── *-container.json              ← Test containers
│   ├── *-attachment.txt              ← Logs & attachments
│   ├── categories.json               ← Result categories
│   ├── environment.properties        ← Test environment info
│   └── etc.
│
└── logs/                             ← Structured test logs
    ├── customers/
    │   ├── docker/                   ← Docker environment logs
    │   │   └── test_debug_structured_*.jsonl
    │   └── test/                     ← Test environment logs
    │       └── test_debug_structured_*.jsonl
    ├── products/
    │   └── test/
    │       └── test_debug_structured_*.jsonl
    └── shared/
        ├── dev/
        │   └── test_debug_structured_*.jsonl
        └── test/
            └── test_debug_structured_*.jsonl
```

### 📝 How to Use

- **View local report** → Run `allure open reports/allure-report` or `allure serve reports/allure-results`
- **Debug failures** → Check `reports/logs/{domain}/test/` for structured logs
- **Analyze public trends** → Open the [QA Report Index](https://kwakic.github.io/TestingWoocommerceAPI/); persistent history is maintained on `gh-pages`, separately from local reports.

### 📖 Read Also

- [Allure Reporting Guide](../ci/README_ALLURE.md)

---

## ⚙️ **.github/** — CI/CD & GitHub Actions

Automation, workflows, and GitHub-specific configuration.

```text
.github/
├── actions/
│   ├── configure-ci-env/action.yml      ← CI environment setup
│   ├── docker-cleanup/action.yml        ← Docker cleanup
│   ├── setup-allure/action.yml          ← Shared Allure CLI/Java setup
│   ├── setup-python-project/action.yml  ← Python project setup
│   └── setup-woocommerce/action.yml     ← WooCommerce setup
├── portal/
│   ├── allure_results.py               ← Raw artifact validation and Allure generation
│   ├── source_attempts.py              ← Attempt-aware source evidence selection
│   ├── publish_reports.py              ← History reconciliation and staged publication
│   ├── generate_portal.py              ← QA Report Index generation
│   └── style.css                       ← Portal styling
├── scripts/
│   ├── generate_codeowners.py          ← Ownership rules
│   ├── generate_matrix.py              ← Entity matrix
│   ├── ci_static_checks.py             ← Run repository hooks on a clean CI checkout
│   ├── pr_impact.py                    ← PR change-impact selection
│   ├── pr_quality_gate.py              ← Required PR check aggregation
│   └── summarize_execution.py          ← Execution summaries
├── workflows/
│   ├── pr-validation.yml              ← Central PR Quality Gate
│   ├── preflight.yml                  ← Standalone Unit + Preflight
│   ├── smoke.yml                      ← Operational Smoke
│   ├── integration.yml                ← Operational Integration
│   ├── regression.yml                 ← Regression
│   ├── performance.yml                ← Performance
│   ├── contract.yml                   ← Contract validation
│   ├── security.yml                   ← Security validation
│   ├── ui.yml                         ← Playwright validation
│   ├── manual-entity-tests.yml         ← On-demand artifact-only testing
│   ├── reusable-test-runner.yml       ← Test execution and raw artifacts
│   ├── reusable-allure-report.yml     ← Standalone HTML artifacts
│   └── dashboard-publisher.yml        ← Serialized public report publication
├── CODEOWNERS                         ← Review ownership rules
└── dependabot.yml                     ← Action dependency updates
```

Test workflows produce raw evidence and downloadable HTML independently. Only the publisher updates `gh-pages`; it restores history, handles source attempts and commits the site atomically. GitHub manages the separate Pages deployment. See the [Allure Reporting Guide](../ci/README_ALLURE.md#publication-order-and-retention).

### 📝 When to Edit

- **Add new test pipeline?** → Create `workflows/new-test-type.yml`
- **Modify CI environment?** → Edit `actions/configure-ci-env/action.yml`
- **Update Docker setup?** → Edit `actions/setup-woocommerce/action.yml`
- **Change CI pytest workers or shared flags?** → Edit `workflows/reusable-test-runner.yml`
- **Change public report publication?** → Review `workflows/dashboard-publisher.yml`, `portal/` and `tests/shared/unit_tests/test_portal_publication.py`.

### 📖 Read Also

- [CI Architecture Guide](../ci/README_CI_ARCHITECTURE.md)
- [Allure Reporting Guide](../ci/README_ALLURE.md)

---

## 🛠️ **Scripts/** — Utility Scripts

Shared project utilities and helpers.

```text
scripts/
├── check_parallel_stacks.sh          ← Parallel stack checks
├── local_stack.sh                    ← Local stack configuration and lifecycle helpers
├── seed_test_products.sh             ← Seed UI products
├── seed_test_users.sh                ← Seed UI users
├── setup.sh                          ← WordPress/WooCommerce bootstrap
├── wordpress_urls.sh                 ← WordPress URL handling and recovery
└── write_env_credentials.sh          ← Generated credentials setup
```

### 📝 When to Edit

- Add new setup or utility scripts here

---

## 📦 **Root Configuration Files**

Project-level configuration and orchestration.

| File                          | Purpose                                                         |
|-------------------------------|-----------------------------------------------------------------|
| **Makefile**                  | Orchestrates common tasks (`make run`, `make test`, `make test-docker`, etc.) |
| **pytest.ini**                | pytest configuration & marker definitions                       |
| **conftest.py**               | Shared root-level fixtures & hooks                              |
| **.env**                      | Ignored local Docker settings and credentials; never commit |
| **.env.wamp**                 | Ignored WAMP REST credentials and database settings              |
| **.env.example**              | Docker host-based template for `.env`                            |
| **.env.wamp.example**         | Existing WAMP REST template for `.env.wamp`                      |
| **docker-compose.wp.yml**     | Three services: WordPress + WooCommerce plugin, MySQL, WP-CLI    |
| **Dockerfile**                | Reusable image for local containerized tests; GitHub Actions does not use it |
| **README.md**                 | Project landing page & documentation index                      |
| **.gitignore**                | Git ignore rules                                                |
| **CHANGELOG.md**              | Project changelog                                               |
| **pyproject.toml**            | Python project metadata (in EcommerceAPI/)                      |
| **.pre-commit-config.yaml**    | Staged file, formatting, lint and private key checks reused by PR validation |
| **.gitattributes**            | Git file attributes and line endings |
| **docker-compose.otel-logs.yml** | Optional OpenTelemetry log collector |
| **.gitlab-ci.yml**            | Legacy CI configuration; not active |

### 📝 When to Edit

- **Changing local test execution?** → Edit `Makefile`, `pytest.ini`, `conftest.py`
- **Changing CI pytest workers or shared flags?** → Edit `.github/workflows/reusable-test-runner.yml`
- **Adding environment variable?** → Edit `.env.example` & `.env`
- **Changing Docker setup?** → Edit `docker-compose.wp.yml`
- **Recording changes?** → Update `CHANGELOG.md`

---

## 🚀 Common Tasks & Where to Find Files

### 👤 QA Developer — Writing Tests

```
📍 Workspace:
   └── tests/{domain}/api/test_*.py              ← Write tests here
   └── tests/{domain}/data/                      ← Add test payloads
   └── tests/{domain}/conftest.py                ← Add domain fixtures

📖 Read:
   └── docs/development/team-guides/README_{DOMAIN}.md  ← Team conventions
   └── docs/development/README_TEST_DEVELOPMENT_GUIDE.md ← Framework guide

🚀 Execute:
   └── pytest tests/{domain}                     ← Run domain tests
   └── make run                                  ← Full setup & execution
```

### Writing or locating asynchronous API tests

| Location | Responsibility |
|---|---|
| `EcommerceAPI/plugins/api/shared_async.py` | Function-scoped async REST and GraphQL fixtures |
| `EcommerceAPI/src/clients/async_client.py` | Async protocol clients and pool lifecycle |
| `EcommerceAPI/src/clients/protocols.py` | Shared request building and protocol logging |
| `EcommerceAPI/src/core/` | Shared transport contracts, request/response models and retry decisions |
| `EcommerceAPI/src/transports/httpx_sync.py` / `httpx_async.py` | Concrete HTTPX adapters and network policies |
| `tests/shared/unit_tests/test_async_transport.py` | Offline async transport behavior |
| `tests/shared/unit_tests/test_httpx_sync.py` / `test_httpx_network_policy.py` | HTTPX sync regression and network settings |
| `tests/shared/contracts/rest/test_async_rest.py` | Live async REST contracts |
| `tests/shared/contracts/graphql/test_async_graphql.py` | Live async GraphQL contracts |
| `tests/products/api/test_async_product_lifecycle.py` | Async product writes and ownership lifecycle |

Keep new entity-specific async scenarios in the corresponding domain's API or
GraphQL directory. Shared transport tests remain under `tests/shared/`. See
[Writing asynchronous API tests](../development/README_TEST_DEVELOPMENT_GUIDE.md#48-writing-asynchronous-api-tests)
for examples and selection guidance.

### 🛠️ Framework Maintainer — Extending Framework

```
📍 Workspace:
   └── EcommerceAPI/src/                         ← Core framework
   └── EcommerceAPI/plugins/                     ← Fixtures & plugins
   └── docs/framework/                           ← Framework documentation

📖 Read:
   └── docs/framework/README_PLUGINS_REFERENCE.md
   └── docs/development/README_ARCHITECTURE.md

🚀 Execute:
   └── pytest tests/shared                       ← Test framework
   └── make install                          ← Develop mode
```

### 🔄 DevOps Engineer — CI/CD Pipeline

```
📍 Workspace:
   └── .github/workflows/                        ← Edit pipelines
   └── .github/actions/                          ← Edit custom actions
   └── docker-compose.wp.yml                 ← Docker config

📖 Read:
   └── docs/ci/README_CI_ARCHITECTURE.md
   └── docs/ci/README_DOCKER_INFRASTRUCTURE.md

🚀 Execute:
   └── Commit & push to trigger workflows
```

### 🔍 Test Analyzer — Debugging Failures

```
📍 Workspace:
   └── reports/allure-report/index.html          ← View results
   └── reports/logs/{domain}/test/               ← Read logs

📖 Read:
   └── docs/ci/README_ALLURE.md

🚀 Execute:
   └── allure serve reports/allure-results       ← Preview report
```

---

## 🗂️ Full Project Tree

Snapshot supplied on 12 December 2026 (`tree -a --dirsfirst -L 4`). This is a depth-limited checkout snapshot, not an exhaustive Git-tracked file inventory. Generated directories such as `.venv/`, `reports/`, `wp-data/`, caches and `.git/` are excluded by the supplied command; the generated `EcommerceAPI/build/` subtree is also omitted from this guide. Local profiles (`.env`, `.env.wamp`) and IDE settings may appear, but their presence does not mean they are tracked or should be committed. Contract test files at depth five are listed separately in the async navigation table above.

```text
TestEcommerceAPI
├── .github
│   ├── actions
│   │   ├── configure-ci-env
│   │   │   └── action.yml
│   │   ├── docker-cleanup
│   │   │   └── action.yml
│   │   ├── setup-allure
│   │   │   └── action.yml
│   │   ├── setup-python-project
│   │   │   └── action.yml
│   │   └── setup-woocommerce
│   │       └── action.yml
│   ├── portal
│   │   ├── __init__.py
│   │   ├── allure_results.py
│   │   ├── generate_portal.py
│   │   ├── publish_reports.py
│   │   ├── source_attempts.py
│   │   └── style.css
│   ├── scripts
│   │   ├── __init__.py
│   │   ├── generate_codeowners.py
│   │   ├── generate_matrix.py
│   │   ├── ci_static_checks.py
│   │   ├── pr_impact.py
│   │   ├── pr_quality_gate.py
│   │   └── summarize_execution.py
│   ├── workflows
│   │   ├── contract.yml
│   │   ├── dashboard-publisher.yml
│   │   ├── integration.yml
│   │   ├── manual-entity-tests.yml
│   │   ├── performance.yml
│   │   ├── pr-validation.yml
│   │   ├── preflight.yml
│   │   ├── regression.yml
│   │   ├── reusable-allure-report.yml
│   │   ├── reusable-test-runner.yml
│   │   ├── security.yml
│   │   ├── smoke.yml
│   │   └── ui.yml
│   ├── CODEOWNERS
│   ├── __init__.py
│   └── dependabot.yml
├── .idea
│   ├── inspectionProfiles
│   │   └── profiles_settings.xml
│   ├── .gitignore
│   ├── .name
│   ├── API_TESTING_MS.iml
│   ├── misc.xml
│   ├── modules.xml
│   ├── vcs.xml
│   └── workspace.xml
├── EcommerceAPI
│   ├── plugins
│   │   ├── api
│   │   │   ├── __init__.py
│   │   │   ├── coupons.py
│   │   │   ├── customers.py
│   │   │   ├── orders.py
│   │   │   ├── products.py
│   │   │   ├── shared_api.py
│   │   │   ├── shared_async.py
│   │   │   └── shared_graphql.py
│   │   ├── README_plugins.md
│   │   ├── __init__.py
│   │   ├── allure_autogen.py
│   │   ├── cleanup_reporting.py
│   │   ├── config_pytest.py
│   │   ├── db_fixtures.py
│   │   ├── entities.py
│   │   ├── logging_plugin.py
│   │   ├── reporting.py
│   │   └── test_execution_lock.py
│   ├── src
│   │   ├── auth
│   │   │   ├── __init__.py
│   │   │   ├── auth_factory.py
│   │   │   ├── auth_resolver.py
│   │   │   ├── base_auth.py
│   │   │   ├── basic_auth.py
│   │   │   ├── jwt_auth.py
│   │   │   ├── oauth1_auth.py
│   │   │   └── oauth2_auth.py
│   │   ├── clients
│   │   │   ├── __init__.py
│   │   │   ├── api_client.py
│   │   │   ├── async_client.py
│   │   │   ├── graphql_client.py
│   │   │   ├── protocols.py
│   │   │   └── sync_client.py
│   │   ├── configs
│   │   │   ├── __init__.py
│   │   │   ├── config_graphql.py
│   │   │   ├── config_loader.py
│   │   │   ├── runtime_config.py
│   │   │   └── runtime_metadata.py
│   │   ├── core
│   │   │   ├── __init__.py
│   │   │   ├── graphql_response.py
│   │   │   ├── http_response.py
│   │   │   ├── request_context.py
│   │   │   ├── retry.py
│   │   │   └── transport.py
│   │   ├── entities
│   │   │   ├── coupons
│   │   │   ├── customers
│   │   │   ├── orders
│   │   │   ├── products
│   │   │   └── __init__.py
│   │   ├── integrations
│   │   │   ├── __init__.py
│   │   │   └── woocommerce.py
│   │   ├── manual_cleanup_scripts
│   │   │   ├── __init__.py
│   │   │   ├── coupons_cleaner.py
│   │   │   ├── delete_coupon_individually.py
│   │   │   └── delete_entities_from_code_and_CLI.py
│   │   ├── metadata
│   │   │   ├── __init__.py
│   │   │   └── entity_metadata.py
│   │   ├── shared
│   │   │   ├── api
│   │   │   ├── assertions
│   │   │   ├── helpers
│   │   │   └── __init__.py
│   │   ├── test_data
│   │   │   ├── builders
│   │   │   ├── factories
│   │   │   ├── ownership
│   │   │   ├── provisioning
│   │   │   ├── seeds
│   │   │   └── __init__.py
│   │   ├── transports
│   │   │   ├── __init__.py
│   │   │   ├── httpx_async.py
│   │   │   └── httpx_sync.py
│   │   ├── utils
│   │   │   ├── __init__.py
│   │   │   ├── bulk_ops.py
│   │   │   ├── credentials_utility.py
│   │   │   ├── custom_logger.py
│   │   │   ├── data_utils.py
│   │   │   ├── date_timestamp_utils.py
│   │   │   ├── db_utility.py
│   │   │   ├── entities_registry.py
│   │   │   ├── entity_discovery.py
│   │   │   ├── env_utils.py
│   │   │   ├── exceptions.py
│   │   │   ├── filtering_utils.py
│   │   │   ├── generic_utilities.py
│   │   │   ├── log_context.py
│   │   │   ├── pagination_utils.py
│   │   │   ├── performance_utils.py
│   │   │   └── truncate_logging_utils.py
│   │   └── __init__.py
│   ├── README.md
│   ├── __init__.py
│   └── pyproject.toml
├── docs
│   ├── ci
│   │   ├── README_ALLURE.md
│   │   ├── README_CI_ARCHITECTURE.md
│   │   ├── README_DOCKER_INFRASTRUCTURE.md
│   │   ├── README_ENV_AND_CI.md
│   │   ├── README_GITHUB_PRODUCTION_SETTINGS.md
│   │   └── README_GIT_WORKFLOW_HANDBOOK.md
│   ├── contributing
│   │   ├── README_CHANGELOG_GUIDELINES.md
│   │   ├── README_CONTRIBUTING.md
│   │   ├── README_GIT_WORKTREE_GUIDE.md
│   │   └── README_PYPROJECT.md
│   ├── development
│   │   ├── team-guides
│   │   │   ├── README_COUPONS.md
│   │   │   ├── README_CUSTOMERS.md
│   │   │   ├── README_ORDERS.md
│   │   │   └── README_PRODUCTS.md
│   │   ├── README_API_CLIENT.md
│   │   ├── README_ARCHITECTURE.md
│   │   ├── README_GRAPHQL_TESTING_GUIDE.md
│   │   ├── README_TEST_DATA_ARCHITECTURE.md
│   │   ├── README_TEST_DEVELOPMENT_GUIDE.md
│   │   ├── README_UI_TESTING_GUIDE.md
│   │   └── README_VALIDATORS.md
│   ├── framework
│   │   ├── README_AUTHENTICATION.md
│   │   ├── README_CONFIG_CONTRACT.md
│   │   ├── README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md
│   │   ├── README_ENVIRONMENT_CONFIG_GUIDE.md
│   │   ├── README_LOGGING_ARCHITECTURE.md
│   │   └── README_PLUGINS_REFERENCE.md
│   ├── getting-started
│   │   ├── README_ARCHITECTURE_QUICK_START.md
│   │   ├── README_FRAMEWORK_OVERVIEW.md
│   │   ├── README_QA_DEVELOPER_ONBOARDING.md
│   │   └── README_TEST_EXECUTION_GUIDE.md
│   ├── observability
│   │   ├── README_OPENTELEMETRY_LOG_EXPORT.md
│   │   └── otel-collector.yaml
│   └── project-structure
│       └── README_project_navigation.md
├── scripts
│   ├── check_parallel_stacks.sh
│   ├── local_stack.sh
│   ├── seed_test_products.sh
│   ├── seed_test_users.sh
│   ├── setup.sh
│   ├── wordpress_urls.sh
│   └── write_env_credentials.sh
├── tests
│   ├── coupons
│   │   ├── api
│   │   │   ├── __init__.py
│   │   │   ├── test_create_coupons.py
│   │   │   └── test_get_coupon.py
│   │   ├── configs
│   │   │   ├── Entity_Configuration_Guide.md
│   │   │   ├── __init__.py
│   │   │   └── config_coupons.py
│   │   ├── data
│   │   │   └── __init__.py
│   │   ├── performance
│   │   │   ├── __init__.py
│   │   │   └── test_coupon_performance.py
│   │   ├── __init__.py
│   │   └── conftest.py
│   ├── customers
│   │   ├── api
│   │   │   ├── __init__.py
│   │   │   ├── test_create_customer.py
│   │   │   ├── test_customer_deletion.py
│   │   │   ├── test_customer_filters.py
│   │   │   ├── test_e2e_customer_lifecycle.py
│   │   │   ├── test_get_all_customers.py
│   │   │   ├── test_get_customer.py
│   │   │   ├── test_soft_deleted_customer_handling.py
│   │   │   └── test_update_customer.py
│   │   ├── configs
│   │   │   ├── Entity_Configuration_Guide.md
│   │   │   ├── __init__.py
│   │   │   └── config_customers.py
│   │   ├── data
│   │   │   └── __init__.py
│   │   ├── performance
│   │   │   ├── __init__.py
│   │   │   └── test_customer_performance.py
│   │   ├── __init__.py
│   │   └── conftest.py
│   ├── orders
│   │   ├── api
│   │   │   ├── __init__.py
│   │   │   ├── test_apply_valid_coupon_to_order.py
│   │   │   ├── test_create_order.py
│   │   │   ├── test_create_order_negative.py
│   │   │   ├── test_get_order.py
│   │   │   ├── test_orders_param_inside_module.py
│   │   │   ├── test_orders_params_using_json_file.py
│   │   │   └── test_update_order.py
│   │   ├── configs
│   │   │   ├── Entity_Configuration_Guide.md
│   │   │   ├── __init__.py
│   │   │   └── config_orders.py
│   │   ├── data
│   │   │   ├── __init__.py
│   │   │   ├── coupon_scenarios.json
│   │   │   └── scenario_loader.py
│   │   ├── performance
│   │   │   ├── __init__.py
│   │   │   └── test_order_performance.py
│   │   ├── __init__.py
│   │   └── conftest.py
│   ├── products
│   │   ├── api
│   │   │   ├── __init__.py
│   │   │   ├── test_async_product_lifecycle.py
│   │   │   ├── test_create_products.py
│   │   │   ├── test_create_products_negative.py
│   │   │   ├── test_get_products.py
│   │   │   ├── test_get_products_with_filter.py
│   │   │   └── test_update_product_price.py
│   │   ├── configs
│   │   │   ├── Entity_Configuration_Guide.md
│   │   │   ├── __init__.py
│   │   │   └── config_products.py
│   │   ├── data
│   │   │   └── __init__.py
│   │   ├── graphql
│   │   │   ├── __init__.py
│   │   │   ├── test_create_product.py
│   │   │   ├── test_delete_product.py
│   │   │   ├── test_filter_products.py
│   │   │   ├── test_get_all_products.py
│   │   │   ├── test_get_product.py
│   │   │   ├── test_product_error_handling.py
│   │   │   ├── test_search_product.py
│   │   │   └── test_update_product.py
│   │   ├── performance
│   │   │   ├── __init__.py
│   │   │   └── test_product_performance.py
│   │   ├── __init__.py
│   │   └── conftest.py
│   ├── shared
│   │   ├── contracts
│   │   │   ├── graphql
│   │   │   ├── rest
│   │   │   └── __init__.py
│   │   ├── preflight
│   │   │   ├── README_PREFLIGHT.md
│   │   │   ├── __init__.py
│   │   │   └── test_logging_globals.py
│   │   ├── security
│   │   │   ├── __init__.py
│   │   │   ├── test_authentication_matrix.py
│   │   │   └── test_authentication_success.py
│   │   ├── unit_tests
│   │   │   ├── test_data_infrastructure
│   │   │   ├── __init__.py
│   │   │   ├── test_api_client_retries.py
│   │   │   ├── test_async_transport.py
│   │   │   ├── test_environment_profiles.py
│   │   │   ├── test_execution_lock.py
│   │   │   ├── test_execution_reporting.py
│   │   │   ├── test_httpx_network_policy.py
│   │   │   ├── test_httpx_sync.py
│   │   │   ├── test_manual_entity_selection.py
│   │   │   ├── test_portal_publication.py
│   │   │   ├── test_pr_impact.py
│   │   │   ├── test_pr_quality_gate.py
│   │   │   ├── test_sync_transport_contracts.py
│   │   │   ├── test_team_ownership.py
│   │   │   └── test_wordpress_url_recovery.py
│   │   └── __init__.py
│   ├── ui
│   │   ├── components
│   │   │   ├── __init__.py
│   │   │   └── site_header.py
│   │   ├── config
│   │   │   ├── __init__.py
│   │   │   └── config_ui.py
│   │   ├── data
│   │   │   ├── images
│   │   │   ├── models
│   │   │   ├── __init__.py
│   │   │   └── checkout_address.py
│   │   ├── fixtures
│   │   │   ├── __init__.py
│   │   │   ├── admin.py
│   │   │   ├── authentication.py
│   │   │   ├── browser.py
│   │   │   ├── customer_auth.py
│   │   │   └── resources.py
│   │   ├── pages
│   │   │   ├── account
│   │   │   ├── admin
│   │   │   ├── authentication
│   │   │   ├── catalog
│   │   │   ├── common
│   │   │   ├── shopping
│   │   │   └── __init__.py
│   │   ├── tests
│   │   │   ├── account
│   │   │   ├── admin
│   │   │   ├── auth
│   │   │   ├── catalog
│   │   │   ├── home
│   │   │   ├── shopping
│   │   │   └── __init__.py
│   │   ├── README.md
│   │   └── __init__.py
│   ├── README.md
│   ├── __init__.py
│   └── conftest.py
├── .dockerignore
├── .env
├── .env.example
├── .env.wamp
├── .env.wamp.example
├── .gitattributes
├── .gitignore
├── .gitlab-ci.yml
├── .pre-commit-config.yaml
├── AGENTS.md
├── CHANGELOG.md
├── Dockerfile
├── Makefile
├── README.md
├── conftest.py
├── docker-compose.otel-logs.yml
├── docker-compose.wp.yml
└── pytest.ini
```

Original command totals: 106 directories, 290 files (including generated build output). The displayed tree omits the generated build subtree; the command totals are not the displayed-tree counts.

## 💡 Key Design Principles

| Principle | Benefit |
|-----------|---------|
| **Domain Ownership** | Each team owns their domain tests |
| **Shared Framework** | All tests use the same base infrastructure |
| **Clear Boundaries** | Framework code lives in `EcommerceAPI/`, tests in `tests/` |
| **Reusable Utilities** | `src/utils/` & `src/shared/` prevent duplication |
| **Scalability** | Easy to add new domains without affecting existing ones |
| **CI Separation** | Central PR validation, independent operational suites and serialized publication |
| **Transport Independence** | Shared contracts and response models keep HTTPX execution separate from business-domain code |
| **Controlled Concurrency** | Async tasks overlap independent I/O within a test; pytest-xdist distributes tests across worker processes |

---

## 🎯 Next Steps

- **Getting Started?** → Read [Framework Overview](../getting-started/README_FRAMEWORK_OVERVIEW.md)
- **Writing Tests?** → Read [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md) ⭐
- **Extending Framework?** → Read [Plugins Reference](../framework/README_PLUGINS_REFERENCE.md)
- **Setting Up CI?** → Read [CI Architecture](../ci/README_CI_ARCHITECTURE.md)
- **Need Full Tree?** → See [Full Project Tree](#-full-project-tree) above

---

**Happy testing! 🚀**
