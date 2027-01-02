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
├── 🐳 docker/                        ← DEV, QA, shared infrastructure & DevOps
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
| [Docker Infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md) | Application and QA images, Compose ownership and environment lifecycle |
| [Continuous Delivery](../ci/README_CONTINUOUS_DELIVERY.md) | Immutable candidates, GHCR and temporary Staging |
| [QA Release Assessment](../ci/README_QA_RELEASE_ASSESSMENT.md) | Evaluate deployment evidence, customer risk and release recommendations |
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
│       ├── analysis/
│       ├── ci/                      ← Includes the manual selection workflow test
│       ├── clients/
│       ├── configuration/
│       ├── execution/
│       ├── fixtures/
│       ├── infrastructure/
│       ├── release/
│       ├── reporting/
│       ├── staging/
│       ├── test_data_infrastructure/
│       ├── transports/
│       └── paths.py                 ← Find the checkout using pytest.ini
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

The full tree below expands the unit suite. See the async navigation table
for deeper contract tests and the [unit test guide](../../tests/shared/unit_tests/README.md)
for component responsibilities and commands.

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
- **Add a shared unit test?** Choose the component under `tests/shared/unit_tests/`
  from the [placement guide](../../tests/shared/unit_tests/README.md#where-to-add-a-test).
  The [manual selector](../../tests/shared/unit_tests/ci/test_manual_entity_selection.py)
  lives under `ci/` and runs by its exact path in GitHub Actions.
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

## 🐳 **docker/** — Application, QA & Deployment Infrastructure

Docker files are grouped by engineering responsibility. The two images are
independent: Development packages the application under test; QA packages the
optional test runner. Docker Compose orchestrates the application, MySQL and
WP-CLI as separate services.

### Structure

```text
docker/
├── dev/
│   └── application/         ← Independent application build context
│       ├── .dockerignore    ← Allowlist of application build inputs
│       ├── Dockerfile       ← WooCommerce application image
│       ├── package.sh       ← Download and verify packaged components
│       └── versions.env     ← Pinned versions and checksums
├── devops/
│   └── environments/
│       └── staging/
│           └── compose.yml  ← Staging-only infrastructure differences
├── qa/
│   └── Dockerfile           ← Optional Python/pytest/HTTPX/Playwright runner
└── shared/
    ├── compose.application.yml ← Overlay for an already packaged application
    └── compose.wp.yml          ← Shared WordPress, MySQL and WP-CLI services
```

| Responsibility | Where to work |
|---|---|
| DEV — Application packaging | `docker/dev/application/` |
| QA/SDET — Test runner packaging | `docker/qa/Dockerfile` and root `.dockerignore` · [Check the built image](../ci/README_DOCKER_INFRASTRUCTURE.md#verify-the-qa-runner-without-a-stack) |
| Shared — Service definitions and packaged-image overlay | `docker/shared/`; changes affect multiple consumers |
| DevOps — Environment-specific deployment and lifecycle | `docker/devops/environments/`, `scripts/staging/deploy.py` and the CD workflow |

These are engineering review boundaries, not new GitHub CODEOWNERS rules.
The root `docker-compose.wp.yml` remains the stable entry point for Make,
local scripts and ordinary CI. It delegates to the shared service definitions
rather than duplicating them.

### 📝 When to Edit

- **Upgrade or package application components?** → Review `docker/dev/application/versions.env`, `package.sh` and `Dockerfile`.
- **Change the test runner image?** → Edit `docker/qa/Dockerfile` and review the root `.dockerignore`.
- **Change services used across environments?** → Review `docker/shared/compose.wp.yml` and its consumers.
- **Change isolated packaged-application verification?** → Review `docker/shared/compose.application.yml` and [the shared verifier](../../scripts/infrastructure/verify_application.py). Its lifecycle also serves Staging.
- **Change Staging-specific settings or lifecycle?** → Review `docker/devops/environments/staging/compose.yml` and `scripts/staging/deploy.py`. Do not change the ordinary local bootstrap to provision Staging.
- **Check QA access to the deployed shop?** → Follow the [Staging runtime check](../ci/README_CONTINUOUS_DELIVERY.md#staging-runtime-check). QA owns the probe and runner. DevOps owns the deployment and teardown.

### 📖 Read Also

- [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md#docker-ownership-and-build-contexts)
- [Phase 2A Deployment Foundation](../ci/README_CONTINUOUS_DELIVERY.md#phase-2a-deployment-foundation)

---

## ⚙️ **.github/** — CI/CD & GitHub Actions

Use the [GitHub scripts guide](../../.github/scripts/README.md) to trace a job to its implementation. Keep workflow orchestration under `workflows/`, reusable steps under `actions/` and GitHub policy under `scripts/ci/` or `scripts/release/`.

```text
.github/
├── actions/
│   ├── configure-ci-env/action.yml      ← CI environment setup
│   ├── docker-cleanup/action.yml        ← Docker cleanup
│   ├── setup-allure/action.yml          ← Shared Allure CLI/Java setup
│   ├── setup-python-project/action.yml  ← Python project setup
│   └── setup-woocommerce/action.yml     ← WooCommerce setup
├── scripts/
│   ├── README.md                       ← Commands, callers and checks
│   ├── ci/
│   │   ├── ci_static_checks.py         ← Repository hooks on a clean checkout
│   │   ├── generate_codeowners.py      ← Ownership rules
│   │   ├── generate_matrix.py          ← Entity matrix
│   │   ├── pr_impact.py                ← PR change-impact selection
│   │   ├── pr_quality_gate.py          ← Required PR check aggregation
│   │   ├── dashboard_publisher.py      ← Actions inputs, summaries and Pages handoff
│   │   ├── publisher-rollout.json      ← Reviewed publishing policy
│   │   ├── reporting_issues.py         ← Optional issue updates and recovery
│   │   ├── reporting_monitor.py        ← Compare Actions and live Pages
│   │   └── summarize_execution.py      ← Execution summaries
│   └── release/
│       ├── public_image.py             ← Public image contents and labels
│       ├── publish_candidate.py        ← Publish verified image to GHCR
│       └── validate_candidate.py       ← Check manifest and pull by digest
├── workflows/
│   ├── pr-validation.yml              ← Central PR Quality Gate
│   ├── continuous-delivery.yml         ← Candidate publication and temporary Staging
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
│   ├── dashboard-publisher.yml        ← Serialized CI and Staging publication
│   └── reporting-monitor.yml          ← Independent hourly health checks
├── CODEOWNERS                         ← Review ownership rules
└── dependabot.yml                     ← Action dependency updates
```

Test workflows produce raw evidence and downloadable HTML independently. Only the enabled publisher updates `gh-pages`. It restores history, handles source attempts and commits the site and receipts together. GitHub manages the separate Pages deployment. See the [Allure Reporting Guide](../ci/README_ALLURE.md#publication-order-and-retention).

### CI/CD delivery status

| Stage | Responsibility | Status |
|---|---|---|
| CI — PR validation | Validate changes before merging, including selected application builds | Implemented |
| CD Phase 1 — candidate publication | Build from `main`, verify, publish to GHCR and save the immutable digest in `candidate.json` | Implemented |
| CD Phase 2A — deployment foundation | Retrieve the candidate, verify its digest and own the temporary shop through cleanup | Accepted |
| CD Phase 2B — release validation | Check client access, run API suites and validate [five browser journeys](../ci/README_CONTINUOUS_DELIVERY.md#staging-browser-validation) on the same shop | [Consolidated release evidence](../ci/README_CONTINUOUS_DELIVERY.md#staging-release-evidence) accepted in PR #104 |
| CD Phase 2C.1 — coverage analysis | [Compare API and browser selections](../ci/README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence) on distinct targets | Offline guard, no trigger changes |
| CD Phase 2C.2 — reporting analysis | [Review reporting gaps and future export checks](../ci/README_ALLURE.md#phase-2c2-operational-reporting-review) | Offline guard, no publication changes |
| CD Phase 2C.3.1 — isolated export | [Build and verify sanitized Allure results](../ci/README_ALLURE.md#phase-2c31-isolated-staging-allure-export) | Offline only |
| CD Phase 2C.3.2 — reporting integration | [Run the opt-in exporter and compare three rehearsals](../ci/README_ALLURE.md#phase-2c32-offline-contracts) | Locally rehearsed |
| CD Phase 2C.3.3 — secure upload | [Review the approved Staging artifact and independent reporting check](../ci/README_ALLURE.md#phase-2c33-secure-staging-allure-upload) | Hosted success verified |
| CD Phase 2C.4.1 — hosted evidence | [Verify three original ZIPs offline](../ci/README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence) and [understand the workflow list](../ci/README_CI_ARCHITECTURE.md#cicd-at-a-glance) | Run #11 verified |
| CD Phase 2C.4.2 — isolated history | [Open one local Staging report](../ci/README_ALLURE.md#isolated-staging-history) and [check the ledger](../ci/README_QA_RELEASE_ASSESSMENT.md#local-history-acceptance) | Local only |
| CD Phase 2C.4.3.3a — reporting layout | [Find the implementation and check the existing commands](../../scripts/reporting/README.md) | Workflows unchanged |
| CD Phase 2C.4.3.3d — writer activation | [Check publication controls](../ci/README_ALLURE.md#hosted-rollout-contract) and [verify the first write](../ci/README_QA_RELEASE_ASSESSMENT.md#controlled-pages-acceptance) | Automatic publication on main, manual preview by default |
| CD Phase 2C.4.4 — QA portal | [Read the Staging card](../ci/README_ALLURE.md#staging-release-in-the-qa-portal) and [test release states](../../tests/shared/unit_tests/reporting/test_staging_portal.py) | The portal reads existing reports and receipts. Keep release decisions in the Staging runner. |
| CD Phase 2C.4.5 — Operations | [Monitor reports](../ci/README_ALLURE.md#operational-monitor) and [verify recovery](../ci/README_QA_RELEASE_ASSESSMENT.md#operational-acceptance) | Put deadline and attribution tests in [reporting](../../tests/shared/unit_tests/reporting/test_report_health.py). Keep Actions permissions and issue lifecycle tests in [CI](../../tests/shared/unit_tests/ci/test_reporting_monitor.py). |
| CD Phase 2C.4.3.1 — publisher source | [Verify source metadata and preview the site ZIP](../ci/README_ALLURE.md#verify-the-staging-publisher-source) | Offline only |
| CD Phase 2C.4.3.2 — combined site | [Inspect CI and Staging together](../ci/README_ALLURE.md#rehearse-the-combined-site) | Offline only |
| Production | Release approval and promotion of the validated digest, smoke, monitoring and rollback | Planned |

Independent post-merge test workflows still run. Staging validation does
not approve a Production release.

### 📝 When to Edit

- **Add new test pipeline?** → Create `workflows/new-test-type.yml`
- **Modify CI environment?** → Edit `actions/configure-ci-env/action.yml`
- **Update ordinary CI Docker setup?** → Review `actions/setup-woocommerce/action.yml` and `docker/shared/`.
- **Change candidate publication or retrieval?** → Review the [delivery workflow](../../.github/workflows/continuous-delivery.yml) and [release scripts](../../.github/scripts/release/). For Docker Hub pulls, see the [shared infrastructure helper](../../scripts/infrastructure/docker_hub.py).
- **Change CI pytest workers or shared flags?** → Edit `workflows/reusable-test-runner.yml`
- **Change report publication?** → Review the [workflow](../../.github/workflows/dashboard-publisher.yml), [reporting packages](../../scripts/reporting/README.md) and [CI publication tests](../../tests/shared/unit_tests/reporting/test_portal_publication.py).
- **Change the controlled writer?** → Keep triggers and permissions in [the workflow](../../.github/workflows/dashboard-publisher.yml), Actions inputs and policy in [CI automation](../../.github/scripts/ci/) and report validation in [the publisher](../../scripts/reporting/publisher/). Add [workflow tests](../../tests/shared/unit_tests/reporting/test_hosted_publisher.py) and [Git transaction tests](../../tests/shared/unit_tests/reporting/test_pages_writer.py) alongside the source and site tests.

### 📖 Read Also

- [CI Architecture Guide](../ci/README_CI_ARCHITECTURE.md)
- [Continuous Delivery Guide](../ci/README_CONTINUOUS_DELIVERY.md)
- [Allure Reporting Guide](../ci/README_ALLURE.md)

---

## 🛠️ **Scripts/** — Utility Scripts

See the [root scripts guide](../../scripts/README.md) for deployment, setup and
verification. The [reporting guide](../../scripts/reporting/README.md) maps
the reporting packages. The [Staging guide](../../scripts/staging/README.md)
explains the release checks and evidence handoff.

```text
scripts/
├── README.md
├── analysis
│   ├── __init__.py
│   ├── README.md
│   ├── compare_selection.py          ← Compare coverage and check Staging parameter IDs offline
│   └── compare_staging_rehearsals.py ← Compare three mandatory reports and two checked exports
├── data
│   ├── README.md
│   ├── seed_test_products.sh         ← Baseline products and featured image repair
│   └── seed_test_users.sh            ← UI accounts and checkout addresses
├── infrastructure
│   ├── __init__.py
│   ├── README.md
│   ├── check_parallel_stacks.sh      ← Parallel stack isolation checks
│   ├── docker_hub.py                 ← Docker Hub authentication, image pulls and retries
│   ├── local_stack.sh                ← Stack configuration, ownership and locking
│   ├── setup.sh                      ← Ordinary WordPress/WooCommerce bootstrap
│   ├── verify_application.py         ← Packaged image readiness and temporary shop lifecycle
│   ├── wordpress_urls.sh             ← WordPress URL handling and recovery
│   └── write_env_credentials.sh      ← Merge generated credentials into Docker .env
├── reporting
│   ├── __init__.py
│   ├── allure
│   ├── portal
│   ├── preview
│   ├── publisher
│   ├── README.md
│   └── verification
└── staging
    ├── __init__.py
    ├── README.md
    ├── allure_export.py              ← Allowlisted Allure exporter and approval verification
    ├── deploy.py                     ← Isolated Staging deployment, verification and cleanup
    ├── evidence.py                   ← Staging summary and sanitized JSON and JUnit reports
    ├── probe.py                      ← Read-only pytest checks for the four QA clients
    ├── reporting.py                  ← Private worker and validation step approval checksum
    ├── sanitization.py               ← Credential check for private Staging Allure results
    ├── suites.py                     ← API selection and shared release execution checks
    ├── ui.py                         ← Required Chromium journeys and Staging browser isolation
    ├── upload.py                     ← Check the approved files against this release before upload
    └── validation.py                 ← Validate runtime settings and handle pytest outcomes
```

### 📝 When to Edit

- Put offline comparisons in [scripts/analysis/](../../scripts/analysis/README.md) and their tests in [unit_tests/analysis/](../../tests/shared/unit_tests/analysis/).
- Put shared baseline provisioning in [scripts/data/](../../scripts/data/README.md) and its tests in [unit_tests/test_data_infrastructure/](../../tests/shared/unit_tests/test_data_infrastructure/). Keep the [image fixtures](../../tests/ui/data/images/) with the UI suite.
- Change setup, locking, recovery and packaged image readiness in [scripts/infrastructure/](../../scripts/infrastructure/README.md). Test the shared lifecycle and commands in [unit_tests/infrastructure/](../../tests/shared/unit_tests/infrastructure/). Test release-specific deployment and evidence in [unit_tests/staging/](../../tests/shared/unit_tests/staging/).
- Put post-run reporting changes in the matching `scripts/reporting/` package. Keep release-time export changes with the Staging worker.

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
| **docker-compose.wp.yml**     | Stable Compose entry point; delegates WordPress, MySQL and WP-CLI definitions to `docker/shared/compose.wp.yml` |
| **.dockerignore**             | Excludes files from the repository-root QA runner build context |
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
- **Changing Docker infrastructure?** → Review the Docker ownership section above; preserve the stable root Compose entry point.
- **Recording changes?** → Update `CHANGELOG.md`

---

## 🚀 Common Tasks & Where to Find Files

### 👤 QA Developer — Writing Tests

```
📍 Workspace:
   └── tests/{domain}/api/test_*.py              ← Write tests here
   └── tests/{domain}/data/                      ← Add test payloads
   └── tests/{domain}/conftest.py                ← Add domain fixtures
   └── docker/qa/Dockerfile                      ← Maintain optional QA runner image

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
| `tests/shared/unit_tests/transports/test_async_transport.py` | Offline async transport behavior |
| `tests/shared/unit_tests/transports/test_httpx_sync.py` / `test_httpx_network_policy.py` | HTTPX sync regression and network settings |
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

### 👨‍💻 Developer — Application Packaging

```
📍 Workspace:
   └── docker/dev/application/                  ← Package the application
   └── scripts/infrastructure/verify_application.py  ← Verify packaged image

📖 Read:
   └── docs/ci/README_CONTINUOUS_DELIVERY.md
   └── docs/ci/README_DOCKER_INFRASTRUCTURE.md
```

This portfolio packages an existing third-party application distribution;
it does not develop WordPress or WooCommerce source code.

### 🔄 DevOps Engineer — CI/CD Pipeline

```
📍 Workspace:
   └── .github/workflows/                        ← Edit pipelines
   └── .github/actions/                          ← Edit custom actions
   └── docker/shared/                           ← Shared Compose infrastructure
   └── docker/devops/environments/staging/       ← Staging-specific settings
   └── scripts/staging/deploy.py                        ← Staging lifecycle

📖 Read:
   └── docs/ci/README_CI_ARCHITECTURE.md
   └── docs/ci/README_DOCKER_INFRASTRUCTURE.md
   └── docs/ci/README_CONTINUOUS_DELIVERY.md

🚀 Execute:
   └── Push feature branch and open/update PR for CI
   └── Merge after required checks and review for CD on main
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

Based on the supplied checkout tree after Docker reorganization and Phase 2A
(`tree -a --dirsfirst -L 4`). It is a depth-limited navigation snapshot, not an
exhaustive Git-tracked inventory. Generated output, caches, virtual environments
and the obsolete empty `docker/application/` directory are omitted. Local
profiles (`.env`, `.env.wamp`) and IDE settings may appear, but their presence
does not mean they are tracked or should be committed. The Staging Compose
overlay is expanded one extra level for navigation; contract test files
at depth five are listed separately in the async navigation table.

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
│   ├── scripts
│   │   ├── README.md
│   │   ├── ci
│   │   │   ├── __init__.py
│   │   │   ├── ci_static_checks.py
│   │   │   ├── generate_codeowners.py
│   │   │   ├── generate_matrix.py
│   │   │   ├── pr_impact.py
│   │   │   ├── pr_quality_gate.py
│   │   │   ├── dashboard_publisher.py
│   │   │   ├── publisher-rollout.json
│   │   │   ├── reporting_issues.py
│   │   │   ├── reporting_monitor.py
│   │   │   └── summarize_execution.py
│   │   └── release
│   │       ├── __init__.py
│   │       ├── public_image.py
│   │       ├── publish_candidate.py
│   │       └── validate_candidate.py
│   ├── workflows
│   │   ├── continuous-delivery.yml
│   │   ├── contract.yml
│   │   ├── dashboard-publisher.yml
│   │   ├── reporting-monitor.yml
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
│   │   │   ├── _httpx_errors.py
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
├── docker
│   ├── dev
│   │   └── application
│   │       ├── .dockerignore
│   │       ├── Dockerfile
│   │       ├── package.sh
│   │       └── versions.env
│   ├── devops
│   │   └── environments
│   │       └── staging
│   │           └── compose.yml
│   ├── qa
│   │   └── Dockerfile
│   └── shared
│       ├── compose.application.yml
│       └── compose.wp.yml
├── docs
│   ├── ci
│   │   ├── evidence/
│   │   │   └── staging-run-11.json
│   │   ├── README_ALLURE.md
│   │   ├── README_CI_ARCHITECTURE.md
│   │   ├── README_CONTINUOUS_DELIVERY.md
│   │   ├── README_DOCKER_INFRASTRUCTURE.md
│   │   ├── README_ENV_AND_CI.md
│   │   ├── README_GITHUB_PRODUCTION_SETTINGS.md
│   │   ├── README_GIT_WORKFLOW_HANDBOOK.md
│   │   └── README_QA_RELEASE_ASSESSMENT.md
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
│   ├── README.md
│   ├── analysis
│   │   ├── __init__.py
│   │   ├── README.md
│   │   ├── compare_selection.py
│   │   └── compare_staging_rehearsals.py
│   ├── data
│   │   ├── README.md
│   │   ├── seed_test_products.sh
│   │   └── seed_test_users.sh
│   ├── infrastructure
│   │   ├── __init__.py
│   │   ├── README.md
│   │   ├── check_parallel_stacks.sh
│   │   ├── docker_hub.py
│   │   ├── local_stack.sh
│   │   ├── setup.sh
│   │   ├── verify_application.py
│   │   ├── wordpress_urls.sh
│   │   └── write_env_credentials.sh
│   ├── reporting
│   │   ├── __init__.py
│   │   ├── allure
│   │   │   ├── __init__.py
│   │   │   ├── allure_results.py
│   │   │   ├── build_staging_history.py
│   │   │   └── staging_history.py
│   │   ├── portal
│   │   │   ├── __init__.py
│   │   │   ├── generate_portal.py
│   │   │   ├── staging_release.py
│   │   │   └── style.css
│   │   ├── preview
│   │   │   ├── __init__.py
│   │   │   ├── hosted_publisher.py
│   │   │   ├── preview_publisher_site.py
│   │   │   └── preview_staging_source.py
│   │   ├── publisher
│   │   │   ├── __init__.py
│   │   │   ├── ci_migration.py
│   │   │   ├── github_sources.py
│   │   │   ├── publication_receipts.py
│   │   │   ├── publish_reports.py
│   │   │   ├── pages_writer.py
│   │   │   ├── publisher_site.py
│   │   │   ├── publisher_sources.py
│   │   │   └── source_attempts.py
│   │   ├── README.md
│   │   └── verification
│   │       ├── __init__.py
│   │       ├── report_health.py
│   │       └── verify_staging_artifacts.py
│   └── staging
│       ├── __init__.py
│       ├── README.md
│       ├── allure_export.py
│       ├── deploy.py
│       ├── evidence.py
│       ├── probe.py
│       ├── reporting.py
│       ├── sanitization.py
│       ├── suites.py
│       ├── ui.py
│       ├── upload.py
│       └── validation.py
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
│   │   │   ├── analysis
│   │   │   │   ├── __init__.py
│   │   │   │   ├── test_analysis_entrypoints.py
│   │   │   │   └── test_selection_equivalence.py
│   │   │   ├── ci
│   │   │   │   ├── __init__.py
│   │   │   │   ├── test_manual_entity_selection.py
│   │   │   │   ├── test_pr_impact.py
│   │   │   │   ├── test_reporting_monitor.py
│   │   │   │   ├── test_script_layout.py
│   │   │   │   ├── test_pr_quality_gate.py
│   │   │   │   └── test_team_ownership.py
│   │   │   ├── clients
│   │   │   │   ├── __init__.py
│   │   │   │   └── test_api_client_retries.py
│   │   │   ├── configuration
│   │   │   │   ├── __init__.py
│   │   │   │   └── test_environment_profiles.py
│   │   │   ├── execution
│   │   │   │   ├── __init__.py
│   │   │   │   ├── test_execution_lock.py
│   │   │   │   └── test_execution_reporting.py
│   │   │   ├── fixtures
│   │   │   │   └── staging-source-11.json
│   │   │   ├── infrastructure
│   │   │   │   ├── __init__.py
│   │   │   │   ├── shell.py
│   │   │   │   ├── test_application_readiness.py
│   │   │   │   ├── test_credential_writer.py
│   │   │   │   ├── test_docker_hub.py
│   │   │   │   ├── test_infrastructure_entrypoints.py
│   │   │   │   ├── test_qa_runner_packaging.py
│   │   │   │   ├── test_readiness_entrypoints.py
│   │   │   │   ├── test_stack_lifecycle.py
│   │   │   │   └── test_wordpress_url_recovery.py
│   │   │   ├── release
│   │   │   │   ├── __init__.py
│   │   │   │   └── test_application_candidate.py
│   │   │   ├── reporting
│   │   │   │   ├── __init__.py
│   │   │   │   ├── conftest.py
│   │   │   │   ├── helpers.py
│   │   │   │   ├── test_hosted_publisher.py
│   │   │   │   ├── test_pages_writer.py
│   │   │   │   ├── test_portal_publication.py
│   │   │   │   ├── test_publisher_site.py
│   │   │   │   ├── test_publisher_sources.py
│   │   │   │   ├── test_report_health.py
│   │   │   │   ├── test_reporting_layout.py
│   │   │   │   ├── test_staging_history.py
│   │   │   │   ├── test_staging_portal.py
│   │   │   │   └── test_verify_staging_artifacts.py
│   │   │   ├── staging
│   │   │   │   ├── __init__.py
│   │   │   │   ├── test_allure_sanitization.py
│   │   │   │   ├── test_staging_allure.py
│   │   │   │   ├── test_staging_deployment.py
│   │   │   │   ├── test_staging_evidence.py
│   │   │   │   ├── test_staging_layout.py
│   │   │   │   └── test_staging_validation.py
│   │   │   ├── test_data_infrastructure
│   │   │   │   ├── __init__.py
│   │   │   │   ├── seeding.py
│   │   │   │   ├── test_cleanup_outcomes.py
│   │   │   │   ├── test_data_entrypoints.py
│   │   │   │   ├── test_product_factory.py
│   │   │   │   ├── test_resource_ownership.py
│   │   │   │   ├── test_seed_products.py
│   │   │   │   ├── test_seed_users.py
│   │   │   │   └── test_session_cleanup_reporting.py
│   │   │   ├── transports
│   │   │   │   ├── __init__.py
│   │   │   │   ├── helpers.py
│   │   │   │   ├── test_async_transport.py
│   │   │   │   ├── test_httpx_errors.py
│   │   │   │   ├── test_httpx_network_policy.py
│   │   │   │   ├── test_httpx_sync.py
│   │   │   │   └── test_sync_transport_contracts.py
│   │   │   ├── README.md
│   │   │   ├── __init__.py
│   │   │   └── paths.py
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
├── Makefile
├── README.md
├── conftest.py
├── docker-compose.otel-logs.yml
├── docker-compose.wp.yml
└── pytest.ini
```

The tree above intentionally omits generated output and the retired empty directory; deeper files are not expanded. Use the actual checkout for an exhaustive inventory.

## 💡 Key Design Principles

| Principle | Benefit |
|-----------|---------|
| **Domain Ownership** | Each team owns their domain tests |
| **Shared Framework** | All tests use the same base infrastructure |
| **Clear Boundaries** | Framework code lives in `EcommerceAPI/`, tests in `tests/` |
| **Reusable Utilities** | `src/utils/` & `src/shared/` prevent duplication |
| **Scalability** | Easy to add new domains without affecting existing ones |
| **CI Separation** | Central PR validation, independent operational suites and serialized publication |
| **Infrastructure Ownership** | Distinct DEV, QA, shared and DevOps responsibilities prevent duplicated service definitions |
| **Immutable Candidates** | Staging consumes the verified GHCR digest rather than rebuilding or pulling a mutable tag |
| **Environment Isolation** | Temporary deployments use their own storage, network and credentials and attempt cleanup |
| **Transport Independence** | Shared contracts and response models keep HTTPX execution separate from business-domain code |
| **Controlled Concurrency** | Async tasks overlap independent I/O within a test; pytest-xdist distributes tests across worker processes |

---

## 🎯 Next Steps

- **Getting Started?** → Read [Framework Overview](../getting-started/README_FRAMEWORK_OVERVIEW.md)
- **Writing Tests?** → Read [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md) ⭐
- **Extending Framework?** → Read [Plugins Reference](../framework/README_PLUGINS_REFERENCE.md)
- **Setting Up CI?** → Read [CI Architecture](../ci/README_CI_ARCHITECTURE.md)
- **Changing Docker or deploying a candidate?** → Read [Docker Infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md) and [Continuous Delivery](../ci/README_CONTINUOUS_DELIVERY.md)
- **Need Full Tree?** → See [Full Project Tree](#-full-project-tree) above

---

**Happy testing! 🚀**
