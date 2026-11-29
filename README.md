<div align="center">

# 🧪 TestEcommerceAPI

**Enterprise-style API and UI test automation framework for WooCommerce**

Python · pytest · Playwright · Docker · REST · GraphQL · MySQL · GitHub Actions · Allure

[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python)](https://www.python.org/)
[![Pytest](https://img.shields.io/badge/tested%20with-pytest-0A9EDC?logo=pytest)](https://pytest.org/)
[![Docker](https://img.shields.io/badge/docker-ready-2496ED?logo=docker)](https://www.docker.com/)
![License](https://img.shields.io/badge/license-MIT-lightgrey)

[![PR Validation](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/pr-validation.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/pr-validation.yml)
[![Smoke](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/smoke.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/smoke.yml)
[![UI](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/ui.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/ui.yml)
[![Integration](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/integration.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/integration.yml)
[![Regression](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/regression.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/regression.yml)
[![Performance](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/performance.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/performance.yml)
[![Contract](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/contract.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/contract.yml)
[![Security](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/security.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/security.yml)
[![Unit + Preflight](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/preflight.yml/badge.svg)](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/preflight.yml)

[🌐 QA Portal](https://kwakic.github.io/TestingWoocommerceAPI) · [🎭 UI Report](https://kwakic.github.io/TestingWoocommerceAPI/ui/) · [⚙️ GitHub Actions](https://github.com/Kwakic/TestingWoocommerceAPI/actions)

</div>

---

## 📋 Overview

TestEcommerceAPI is a **pytest-based quality engineering framework for WooCommerce** that brings API, UI, data, environment, reporting, and CI/CD concerns into one maintainable automation platform.

The framework supports:

- **🔌 REST API** testing through the WooCommerce API
- **🔗 GraphQL API** testing through WPGraphQL / WooGraphQL
- **🎭 UI/browser automation** with Playwright
- **🗄️ Database verification** through MySQL / DAO checks
- **🐳 Reproducible infrastructure** through Docker
- **📊 Automated reporting** with Allure and GitHub Pages
- **🧪 Enterprise-style test data architecture** with Factory, Builder, Provisioner, Ownership, Seeds, and pytest lifecycle integration
- **⚡ Parallel-ready execution** with `pytest-xdist`, physical-core worker detection, and test-owned resources
- **🔁 Segmented CI/CD** through GitHub Actions, with a central pull-request workflow coordinating Unit, Preflight, Smoke, and curated Integration checks
- **⚙️ Flexible local bootstrap** (`make install`, `make up`, `make setup`) with an optional one-command workflow (`make run`)

Playwright is intentionally integrated into the same pytest architecture rather than maintained as a separate UI automation project.

### 💡 What this project demonstrates

The framework demonstrates an enterprise-style approach to QA automation by combining domain-driven test architecture, API and UI automation, database verification, contract testing, CI matrix execution, and automated reporting within a single pytest ecosystem.

---

## 🏛️ Architecture at a Glance

The framework is designed around clear separation of responsibilities and business-domain ownership.

| Layer | Responsibility | Key technologies |
|---|---|---|
| **Infrastructure** | Reproducible application and database environment | Docker, Docker Compose, WordPress, WooCommerce, MySQL, WP-CLI |
| **Framework** | Clients, configuration, helpers, validators, plugins and data access | Python, pytest, Pydantic, DAO |
| **API** | REST and GraphQL communication and validation | WooCommerce API, WPGraphQL / WooGraphQL |
| **UI** | End-to-end browser workflows | Playwright, Chromium, Firefox, WebKit |
| **Test Data** | Data generation, scenario customization, provisioning, ownership and cleanup | Factory, Builder, Provisioner, pytest fixtures |
| **Tests** | Domain and framework-level quality validation | pytest |
| **Reporting** | Test evidence and public QA visibility | Allure, GitHub Pages |
| **CI/CD** | Independent execution and artifact management | GitHub Actions |

---

## 🚦 Pull Request Validation

When a pull request targets `main`, the central
[`pr-validation.yml`](./.github/workflows/pr-validation.yml) workflow coordinates
the mandatory checks. Unit and Preflight run independently, while Smoke and
Integration validate the relevant entity-level scenarios.

```mermaid
flowchart TD
    PR["Pull Request targeting main"] --> PV["pr-validation.yml"]

    PV --> UNIT["Unit Tests<br/>Shared framework tests"]
    PV --> PREFLIGHT["Preflight<br/>Framework health checks"]
    PV --> SMOKE["Entity Smoke<br/>Per-entity critical tests"]
    PV --> SHARED["Shared Smoke<br/>Cross-entity authentication"]
    PV --> INTEGRATION["Entity Integration<br/>Curated PR integration tests"]

    UNIT --> GATE["PR Quality Gate<br/>All mandatory checks must succeed"]
    PREFLIGHT --> GATE
    SMOKE --> GATE
    SHARED --> GATE
    INTEGRATION --> GATE

    GATE --> RESULT["PR validation result"]
```

The PR Quality Gate succeeds only when every mandatory check succeeds. Allure
report generation is handled separately and does not determine the gate result.
Contract and UI workflows remain separate informational PR checks.

📚 See the [CI/CD Architecture Guide](./docs/ci/README_CI_ARCHITECTURE.md)
for workflow dependencies, test selection, reporting, and branch-protection details.

---

## ✨ Core architectural principles

- 🏗️ **Domain-Driven Architecture** — Organizes the framework into independent business entities (Customers, Orders, Products, Coupons), each with its own REST/GraphQL API tests, UI tests where applicable, DAO, validators, models, helpers, and test data.

- 🐳 **Reproducible Test Environment** — Spins up a complete WordPress + WooCommerce stack using Docker, providing a deterministic environment for API and Playwright UI testing. The environment can be prepared separately with `make install`, `make up`, and `make setup`, or bootstrapped together with `make run`.

- 🌍 **Environment-Aware Configuration** — Uses `API_ENV` together with entity configuration files to resolve endpoints dynamically, completely separating environment selection from authentication.

- 🧩 **Metadata-Driven Framework** — Automatically discovers entities, registers pytest plugins, generates CI matrices, and scales as new business domains are added with minimal configuration.

- 📝 **Structured Logging Architecture** — Implements a dual-layer logging system with developer-friendly console output and optional structured JSONL artifacts enriched with test context, correlation IDs, Git metadata, CI metadata, request details, and automatic payload redaction. An optional OpenTelemetry Collector integration can forward a run's JSONL records to an organization's OTLP endpoint without changing the test runner's logging path.

- 🧪 **Test Data Architecture** — Separates test-data generation, scenario customization, system provisioning, resource ownership, stable seed data, cleanup, and pytest lifecycle management through Factory, Builder, Provisioner, Ownership, and Fixture layers. The same data-preparation model is designed for REST, GraphQL, and Playwright UI scenarios.

- ⚡ **Parallel Test Execution** — Uses `pytest-xdist[psutil]` to run tests across available physical CPU cores. CI passes `-n auto` through the shared runner; tests own mutable data and do not depend on execution order.

- **Team ownership** — Domain teams maintain their tests and framework components. The QA platform maintains shared fixtures, CI and reporting. [Ownership and review rules](./docs/framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)

- 🔄 **Segmented CI/CD Pipelines** — A central GitHub Actions pull-request workflow coordinates independent Unit and Preflight checks, entity-level Smoke and curated Integration tests, and Shared Smoke behind one PR Quality Gate. Dedicated workflows also cover Regression, Performance, Contract, Security, and UI validation.

- 🤖 **Automated Action Updates** — Dependabot checks pinned GitHub Actions weekly and opens update PRs for review. Secret-backed UI tests are skipped on Dependabot PRs and run on trusted pushes to `main`. See the [CI guide](./docs/ci/README_CI_ARCHITECTURE.md#github-actions-dependency-updates).

- 📊 **Automated QA Reporting** — Generates interactive Allure reports and publishes a dynamic GitHub Pages QA Portal that automatically grows as new entity reports become available.

- 🎭 **Multi-Layer Test Automation** — Combines REST API, GraphQL API, database validation, and Playwright browser testing in a single pytest-based automation framework.

- 🔐 **Multi-Protocol Authentication** — Uses WooCommerce OAuth1 for REST API tests and WordPress Application Passwords over HTTP Basic Auth for authenticated GraphQL mutations, while keeping authentication independent from endpoint configuration.

---

### 🧪 Test Data Architecture

Test data is treated as a **first-class architectural concern**, separating data generation, scenario customization, system provisioning, ownership, and cleanup.

The framework distinguishes **stable environment seeds** from **dynamic test-owned data**, ensuring baseline UI personas and other shared resources are protected from normal test cleanup.

📚 [Explore the Test Data Architecture](./docs/development/README_TEST_DATA_ARCHITECTURE.md)

---

## 🎯 Quality Engineering Scope

The framework validates the application across multiple complementary layers rather than relying on a single test type.

| Quality layer | Coverage |
|---|---|
| **Unit** | Isolated client retry, test-data factory, and resource-ownership logic |
| **Functional API** | Positive, negative, CRUD, lifecycle, entity and business-flow validation |
| **GraphQL** | Queries, mutations, authentication, schema and connectivity contracts |
| **UI / E2E** | Browser workflows and cross-browser validation with Playwright |
| **Data consistency** | API ↔ database validation and timestamp checks |
| **Contract** | REST and GraphQL response/connectivity contracts |
| **Security** | Authentication and security-oriented validation |
| **Performance** | Response-time benchmarks with defined thresholds |

This structure makes the test strategy visible at a glance: **functional correctness, integration behavior, contracts, data consistency, security, browser workflows, and performance are treated as distinct quality concerns.**

---



## 🌐 Live QA Portal

The project publishes interactive Allure evidence to GitHub Pages.

**[Open the QA Portal →](https://kwakic.github.io/TestingWoocommerceAPI)**

API reports are organized by **entity and suite**, for example:

```text
/customers/smoke
/customers/integration
/products/smoke
```

The Playwright Allure report is published separately:

```text
/ui/
```

The UI report combines browser-specific results from the Chromium, Firefox, and WebKit CI matrix when the full browser policy applies.

When Playwright tracing is enabled, local Allure results attach a failed test's
trace ZIP to that test. CI keeps trace contents out of the published QA Portal
and uploads traces for failed UI test runs as browser-specific, seven-day
GitHub Actions artifacts. The shared CI action enables these uploads; passing
UI runs do not publish trace artifacts. In a public repository, artifact
access follows the repository's visibility and can expose captured page and
network data, so keep test data safe to share.

The portal is **metadata-driven**: when additional entities publish supported operational suites such as Smoke, Integration, Regression, or Performance, the corresponding reports can appear without requiring manual HTML or README changes.

> Contract, Security, and Preflight intentionally remain artifact-oriented CI outputs and are not displayed in the public QA Portal.

---


## 🎯 Who is this for?

* QA Engineers
* SDETs
* Python API automation developers
* UI automation engineers
* Teams building reusable test frameworks

---



## 🚀 Where to Start

New to the framework? Follow this path:

1. 📖 [Framework Overview](./docs/getting-started/README_FRAMEWORK_OVERVIEW.md)
2. 🧭 [Project Navigation Guide](./docs/project-structure/README_project_navigation.md)
3. ▶️ [Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md) — choose an execution mode and run your first tests
4. 🧪 [Test Development Guide](./docs/development/README_TEST_DEVELOPMENT_GUIDE.md)
5. 🎭 [UI Testing Guide](./docs/development/README_UI_TESTING_GUIDE.md)

This will give you:
- what the framework does
- how it's structured
- how to select and execute tests locally, in Docker, or in CI
- how to write API tests
- how to write and run Playwright UI tests

---


## 🏗️ System Architecture

```mermaid
flowchart TD

    A[User] -->|make install / make up / make setup| B[Makefile]
    B --> C[Docker Compose]

    C --> D[MySQL Database]
    C --> E[WordPress + WooCommerce]
    C --> F[WP-CLI]

    F -->|Bootstrap WordPress| E
    F -->|Generate REST API credentials| D

    G[Pytest Framework] --> N[API Environment]
    N --> O[Entity Configuration]

    O --> H[REST API Clients]
    O --> Q[GraphQL Client]

    G --> I[Helpers]
    G --> J[Validators]
    G --> K[DAO Layer]

    H -->|REST HTTP| E
    Q -->|GraphQL HTTP| E
    K -->|SQL| D

    G --> L[Test Suite]

    L --> R[REST Entity Tests]
    L --> S[GraphQL Entity Tests]
    L --> W[Playwright UI Tests]
    W --> X[Chromium · Firefox · WebKit]

    L --> T[Shared Framework Tests]
    T --> U[Unit Tests]
    T --> V[Preflight]
    T --> AA[REST and GraphQL Contracts]
    T --> AB[Security]

    L --> M[Allure Reports]
```

The diagram shows how the main framework components connect through a single pytest-based execution model.

📚 [Architecture Quick Start](./docs/getting-started/README_ARCHITECTURE_QUICK_START.md) · [Architecture Guide](./docs/development/README_ARCHITECTURE.md)

---

## 🚀 Quick Start (One-Command Setup)

### 📋 Prerequisites

| Tool | Required | Notes |
|---|:---:|---|
| Python 3.13+ | ✅ | Required by the framework |
| Docker Desktop | ✅ | Runs WordPress, WooCommerce, and MySQL |
| Git | ✅ | Clone the repository |
| GNU Make | ✅ | Required by the Makefile targets |
| Playwright browsers | ⚙️ | Installed by `make install` |

#### 🛠️ Installing GNU Make (Windows does not include `GNU Make` by default.)

| Platform | Installation |
|---|---|
| **Windows** | [Chocolatey](https://chocolatey.org/) → `choco install make` |
| **Windows** | [Scoop](https://scoop.sh/) → `scoop install make` |
| **Linux** | `sudo apt install make` |
| **macOS** | `xcode-select --install` |

> **Windows:** After installing GNU Make, restart Git Bash or your terminal.

---

## 🖥️ Quick Setup (Without Running Tests)

> 📚 For all supported execution modes, setup commands, pytest markers and
> parallel execution examples, see the **[Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md)**.
> The steps below are the quick start for host-based development against Docker.

Make sure **Docker Desktop is running**, then clone the repository:

```bash
git clone https://github.com/Kwakic/TestingWoocommerceAPI.git
cd TestingWoocommerceAPI
```

### Step 1: Prepare the local environment

```bash
make install
```

This creates or validates the project virtual environment, installs EcommerceAPI in editable mode with its development dependencies, installs the configured pre-commit hooks, and downloads the Playwright browser binaries.

### Step 2: Start and provision the application

```bash
make up
make setup
```

These commands start the Docker infrastructure and provision WordPress/WooCommerce, generate REST API credentials, configure the local environment, and seed deterministic UI test data.

> **Note:** `pytest-xdist[psutil]` is included in the development dependencies, so parallel test execution is available through `-n auto`.

### Step 3: Select and execute tests

Once installation and provisioning are complete, execute the tests you need:

```bash
# Full test suite
pytest -n auto

# Customers entity
pytest -m customers -n auto

# Products entity
pytest -m products -n auto

# Orders smoke tests
pytest -m "orders and smoke" -n auto

# Specific test directory
pytest tests/orders/api -n auto

# Single test
pytest tests/orders/api/test_orders.py -v
```

Use `-m` to select tests by entity or marker, and `-n auto` to distribute execution across available physical CPU cores. Direct `pytest` commands assume that the project's development environment is active. On Windows, you can invoke the project interpreter directly with `.venv/Scripts/python.exe -m pytest`.

### Alternative: One-command execution

If you prefer to prepare the environment and immediately execute the complete test suite, use:

```bash
make run
```

`make run` orchestrates the local environment setup, Docker startup, application provisioning, test-data seeding, and full test execution.

You do not need to activate `.venv` manually for Makefile targets; the Makefile invokes the project-local environment directly.

### Re-running tests

Once the environment is installed and provisioned, you do not need to repeat those steps just to execute tests.

Run the full suite with:

```bash
make test
```

Or use a focused pytest command to run the tests relevant to your development task.

---

## 🌍 Environment Selection

Use `API_ENV` to select the target environment, for example:

```bash
API_ENV=test pytest
```

The framework resolves the appropriate API endpoint from the selected environment and entity configuration while keeping authentication concerns separate.

📚 [Environment & Config Guide](./docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md) · [Authentication Guide](./docs/framework/README_AUTHENTICATION.md)

### Four test execution scenarios

| Scenario | Pytest runs | WordPress / WooCommerce and MySQL | API and DB connection | Profile file and command |
|---|---|---|---|---|
| WAMP, existing local site | Host `.venv` / Python | Existing WAMP installation outside Docker | REST `localhost:8888/kwakiweb`; DB settings from `.env.wamp` (current WAMP MySQL port: `8889`) | `.env.wamp`; `API_ENV=local pytest -m orders -n auto` (REST tests only) |
| Docker, host-based | Host `.venv` / Python | Compose `wordpress` (WordPress + WooCommerce plugin), `db`, and `wpcli` | REST/GraphQL `localhost:8080`; MySQL `127.0.0.1:3306` | `.env`; `make install`, then `make up` and `make setup` for initial preparation; use `make test` or a focused pytest command afterwards |
| Docker, containerized | Custom test-runner container | Same three Compose services | REST/GraphQL `wordpress`; MySQL `db:3306` | `.env` plus runner overrides; `make test-docker` (full or selected pytest run; managed or reused infrastructure) |
| GitHub Actions CI | GitHub-hosted runner | Same three Compose services | REST/GraphQL `localhost:8080`; MySQL `127.0.0.1:3306` | GitHub Actions supplies its own environment; PR/push or a manual workflow run |

`API_ENV` selects the endpoint and credentials profile. A pytest path or
`-m` expression selects which tests run, and `-n auto` runs them in parallel.
These are separate choices: for example, `API_ENV=local pytest -m orders -n auto`
selects the Orders tests and points them at WAMP.

Docker Compose has exactly three services: `wordpress`, `db`, and `wpcli`.
WooCommerce is a plugin inside `wordpress`, not its own container. WAMP is an
existing external installation and requires no Docker startup, provisioning,
or cleanup. Copy `.env.wamp.example` to the ignored `.env.wamp` and fill in its
REST API and MySQL credentials. With the project virtual environment active,
run a WAMP REST selection from Bash or Git Bash like this:

```bash
API_ENV=local pytest -m orders -n auto
```

In PowerShell, run the equivalent command with the project interpreter:

```powershell
$env:API_ENV = "local"
.\.venv\Scripts\python.exe -m pytest -m orders -n auto
Remove-Item Env:API_ENV
```

`-m orders` selects every collected test item carrying the `orders` marker.
Use a test path as well when you want to limit collection to a specific folder,
for example `tests/orders/api`. WAMP currently supports REST tests only;
GraphQL and Playwright UI tests require the provisioned Docker/CI environment.

`make run` always selects the Docker host-based profile and supplies the
database credentials from the running Compose `db` service. `make test` runs
the selected profile without starting or provisioning infrastructure.

---

## 🧪 Manual Test Execution

The **[Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md)** is the canonical reference for running tests:
local host-based pytest, Docker managed/reuse modes, WAMP, GitHub Actions,
marker expressions, test paths, parallel worktrees, reports and troubleshooting.
The commands below are common examples for quick reference.

For normal development:

```bash
# First time (and whenever you need to prepare/reseed the local environment):
make install
make up
make setup

# Full suite after the environment is prepared:
make test

# Focus on Orders smoke tests against the local Docker environment:
API_ENV=test pytest -m "orders and smoke" -n auto
```

The direct pytest examples assume the project's development environment is
active. On PowerShell, set the environment variable and invoke the project
interpreter. Clear the variable afterwards if you will switch profiles in the
same terminal. `make test` uses the profile in `.env` and does not start Docker
services.

```powershell
$env:API_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -m "orders and smoke" -n auto
Remove-Item Env:API_ENV
```

Run the isolated shared unit tests first:

```bash
python -m pytest tests/shared/unit_tests -m unit -v
```

The central PR workflow runs this suite independently from Preflight. These
tests do not require the local WooCommerce environment.

For a CI-style, Allure-ready run:

```bash
make test-ci
```

`make test-ci` is a local full-suite run with clean Allure results; it does not
start a GitHub Actions workflow or provision the application. To run a team's
suite in GitHub Actions, open **Actions → Manual Entity Tests → Run workflow**
and select a suite for one entity or `all`. CI sets `API_ENV=ci` and provisions
its own WooCommerce environment and credentials. [Run an entity suite and open its Allure report](./docs/ci/README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand)

**Running pytest inside Docker.** Build the runner image from the repository
root before the first run. Rebuild it after changing the tests, framework or
dependencies it contains.

```bash
docker build -t ecommerceapi-test-runner .
```

| What do you want to do? | Before testing | Test command | After testing |
|---|---|---|---|
| Run once with automatic cleanup (managed, the default) | Start with this project's Compose containers removed. Make starts and prepares WooCommerce for you. | `make test-docker` | Make runs `make down` automatically when tests finish, whether they pass or fail. |
| Keep WooCommerce running for repeated tests (reuse) | If no project containers are running, run `make up && make setup` once. If `make run` already prepared the running stack, go straight to testing. | `make test-docker DOCKER_INFRA=reuse` | Repeat the test command as often as needed. Run `make down` yourself after the last run. |

Both commands run the full suite by default. Add `PYTEST_ARGS` to select tests
in either mode. For example, to run Orders smoke tests on the prepared stack:

```bash
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='-m "orders and smoke" -n auto'
```

Reports, logs and UI failure artifacts are saved on the host in `reports/` and
`test-results/`. Host pytest, `make run`, and `make test-docker` share an
execution lock so concurrent tests cannot change or use the same WooCommerce
environment while its WordPress URLs are temporarily switched for Docker.
Run Make targets from Git Bash on Windows. `make run` remains the normal
host-based development workflow. See the
[Docker Infrastructure Guide](./docs/ci/README_DOCKER_INFRASTRUCTURE.md#run-it-with-make) for
lifecycle details and recovery guidance.

For direct framework installation and pytest execution:

```bash
python -m pip install -e "./EcommerceAPI[dev]"
python -m pytest -n auto -v
```

`pytest-xdist[psutil]` is installed through the `dev` dependency group. `-n auto`
uses the available physical CPU cores; omit it when debugging one test in one
process. Manual pytest execution is primarily intended for framework
development. Playwright browsers are installed automatically as part of the
project development/bootstrap flow.

> ⚠️ Install the framework in editable mode rather than relying on a `sys.path` workaround from the repository root.

---

## 📚 Documentation Hub

This README is the **landing page**. Detailed implementation and operational guidance lives under [`docs/`](./docs).

| Area | Guide | Purpose |
|---|---|---|
| **Getting Started** | [Framework Overview](./docs/getting-started/README_FRAMEWORK_OVERVIEW.md) | High-level framework tour |
| | [QA Developer Onboarding](./docs/getting-started/README_QA_DEVELOPER_ONBOARDING.md) | Contributor onboarding |
| | [Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md) ⭐ | Canonical guide for running tests locally, in Docker and in GitHub Actions; markers, parallel execution and reports |
| | [Architecture Quick Start](./docs/getting-started/README_ARCHITECTURE_QUICK_START.md) | Fast architecture primer |
| **Development** | [Test Development Guide](./docs/development/README_TEST_DEVELOPMENT_GUIDE.md) ⭐ | Canonical guide for writing tests |
| | [API Client Guide](./docs/development/README_API_CLIENT.md) | API client design and usage |
| | [UI Testing Guide](./docs/development/README_UI_TESTING_GUIDE.md) | Playwright architecture, fixtures, Page Objects, roles, and browser execution |
| | [Test Data Architecture](./docs/development/README_TEST_DATA_ARCHITECTURE.md) ⭐ | Factory, Builder, Provisioner, Ownership, Seeds, and cleanup |
| | [Architecture Guide](./docs/development/README_ARCHITECTURE.md) | Framework internals |
| | [Validators Guide](./docs/development/README_VALIDATORS.md) | Validation patterns |
| | [Team Guides](./docs/development/team-guides) | Per-entity testing conventions |
| | [GraphQL Testing Guide](./docs/development/README_GRAPHQL_TESTING_GUIDE.md) | GraphQL architecture, authentication, contracts, and tests |
| **Framework** | [Plugins Reference](./docs/framework/README_PLUGINS_REFERENCE.md) | Pytest plugin architecture |
| | [Environment & Config Guide](./docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md) | `API_ENV` and configuration resolution |
| | [Config Contract](./docs/framework/README_CONFIG_CONTRACT.md) | Configuration schema and contract |
| | [Authentication Guide](./docs/framework/README_AUTHENTICATION.md) | Credential handling |
| | [Logging Architecture](./docs/framework/README_LOGGING_ARCHITECTURE.md) | Structured logging design |
| | [Entity Discovery Guide](./docs/framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md) | Metadata-driven discovery |
| **Observability** | [Optional OpenTelemetry log export](./docs/observability/README_OPENTELEMETRY_LOG_EXPORT.md) | Forward structured test logs to an OTLP/HTTP endpoint |
| **CI/CD** | [CI/CD Architecture Guide](./docs/ci/README_CI_ARCHITECTURE.md) | Workflow design and artifact strategy |
| | [Allure Reporting Guide](./docs/ci/README_ALLURE.md) | Report generation and publication |
| | [Environment & CI Guide](./docs/ci/README_ENV_AND_CI.md) | Environment-to-pipeline mapping |
| | [Docker Infrastructure Guide](./docs/ci/README_DOCKER_INFRASTRUCTURE.md) | Local containerized runner and Docker infrastructure |
| | [Git Workflow Handbook](./docs/ci/README_GIT_WORKFLOW_HANDBOOK.md) | Branching and PR conventions |
| **Contributing** | [Contributing Guide](./docs/contributing/README_CONTRIBUTING.md) | Contribution workflow |
| | [Changelog Guidelines](./docs/contributing/README_CHANGELOG_GUIDELINES.md) | Changelog conventions |
| | [Pyproject Guide](./docs/contributing/README_PYPROJECT.md) | Packaging and dependency notes |
| **Reference** | [Full Project Structure](./docs/project-structure/README_project_navigation.md) | Complete directory and extension guide |

### Suggested reading path

New to the framework? Start here:

1. [Framework Overview](./docs/getting-started/README_FRAMEWORK_OVERVIEW.md)
2. [Project Navigation Guide](./docs/project-structure/README_project_navigation.md)
3. [Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md)
4. [Test Data Architecture](./docs/development/README_TEST_DATA_ARCHITECTURE.md)
5. [Test Development Guide](./docs/development/README_TEST_DEVELOPMENT_GUIDE.md)
6. [UI Testing Guide](./docs/development/README_UI_TESTING_GUIDE.md)

This path explains **what the framework does, how it is structured, how to run tests, and how to extend both API and UI automation**.

---

## 🗂️ Project Structure

The repository follows a domain-driven model in which business entities own the test assets that validate them.

```text
customers/
products/
orders/
coupons/
```

Within the broader test architecture, framework-level concerns remain under `tests/shared/`, including:

```text
tests/shared/unit_tests/
tests/shared/preflight/
tests/shared/contracts/rest/
tests/shared/contracts/graphql/
tests/shared/security/
```

The intent is to keep **business-domain validation** separate from **framework-level unit and preflight checks**, and from **protocol-level contracts**.

📚 [Full Project Structure](./docs/project-structure/README_project_navigation.md)

---

## 🔐 Authentication Model

| Protocol | Authentication |
|---|---|
| REST API | WooCommerce OAuth1 with API keys |
| GraphQL API | HTTP Basic Auth using WordPress Application Password |

REST and GraphQL authentication are intentionally independent from endpoint/environment configuration.

📚 [Authentication Guide](./docs/framework/README_AUTHENTICATION.md)

---


## 🔧 Troubleshooting

<details>
<summary><code>make: command not found</code></summary>

GNU Make is not installed or the terminal needs to be restarted after installation.

See the **Platform Notes** section above.

</details>

<details>
<summary>Docker reports <code>Virtualization support not detected</code></summary>

Ensure hardware virtualization is enabled in BIOS/UEFI.

Verify from PowerShell:

```powershell
systeminfo
```

The output should include:

```text
Virtualization Enabled In Firmware: Yes
```

</details>

<details>
<summary>Docker test target reports that an environment already exists</summary>

Managed `make test-docker` will not take ownership of containers already
created by this Compose project. If the existing stack is running and already
provisioned, run against it without shutting it down:

```bash
make test-docker DOCKER_INFRA=reuse
```

When you have finished using that stack and can discard its test database,
run `make down`. You can then start a managed run.

</details>

<details>
<summary>Git Bash rewrites Docker paths</summary>

Git Bash can rewrite Unix-style paths passed to Docker. The framework disables this behavior for WP-CLI invocations with:

```text
MSYS_NO_PATHCONV=1
```

When invoking Docker Compose manually from Git Bash, apply the same environment setting where required.

</details>

---

## 🔗 Quick Links

| Resource | Link |
|---|---|
| 🌐 QA Portal | [Live portal](https://kwakic.github.io/TestingWoocommerceAPI) |
| 🎭 UI Allure Report | [Playwright report](https://kwakic.github.io/TestingWoocommerceAPI/ui/) |
| ⚙️ CI Workflows | [GitHub Actions](https://github.com/Kwakic/TestingWoocommerceAPI/actions) |
| ▶️ Run Tests | [Test Execution Guide](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md) |
| 🧪 Test Suite Docs | [Tests README](tests/README.md) |
| 🔧 Config Guide | [Environment & Config Guide](./docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md) |
| 🚀 CI Architecture | [CI/CD Architecture Guide](./docs/ci/README_CI_ARCHITECTURE.md) |
| 📊 Allure Guide | [Allure Guide](./docs/ci/README_ALLURE.md) |
| 🔗 GraphQL Guide | [GraphQL Testing Guide](./docs/development/README_GRAPHQL_TESTING_GUIDE.md) |

---

## 👤 Author

**Martin Svach** — QA/Test Automation Engineer
GitHub: [@Kwakic](https://github.com/Kwakic)

Questions or feedback? [Open an issue](https://github.com/Kwakic/TestingWoocommerceAPI/issues).

---

## 📜 License

This project is licensed under the **Apache License 2.0**.

Read the [Apache License 2.0 text](https://www.apache.org/licenses/LICENSE-2.0.txt).
