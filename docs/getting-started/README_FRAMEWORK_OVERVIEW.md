# Framework Overview — TestEcommerceAPI 🚀

A short, high-level introduction for new contributors, product/QA teams, and cross-team readers.
Covers purpose, quick-start steps, key conventions, and where to find deeper docs (see the [Architecture Guide](../development/README_ARCHITECTURE.md) for details).

---

## 🎯 Purpose — what this repo is for
- Provide a reusable, team-friendly API test framework for the EcommerceAPI (WooCommerce) ecosystem.
- Support both **REST API testing** and **GraphQL API testing**.
- Run fast preflight checks and full regression suites per microservice (customers, orders, products, coupons).
- Produce machine- and human-friendly outputs: structured JSONL logs for ingestion and Allure results/HTML for test reporting.
- Make it easy to run tests locally, in containers, and in GitHub Actions CI.

### 🌐 API Capabilities

The framework currently covers two API protocols:

- **REST API testing**
  - Entity-level REST behavior
  - Shared REST contract tests
  - Authentication and security validation

- **GraphQL API testing**
  - Entity-level GraphQL behavior
  - Shared GraphQL contract tests
  - GraphQL authentication using WordPress Application Passwords + Basic Auth

Who should read this
- New engineers joining the test team
- Product/QA stakeholders wanting to understand test coverage & reports
- Cross-functional teams integrating with the API who want to run or extend tests

---
### 🎭 UI / Browser Testing

The framework also includes a Playwright-based browser automation layer for
user-facing WooCommerce workflows.

Current UI coverage includes:

- storefront navigation
- product discovery
- cart interactions
- product reviews

The UI layer is documented separately in:

`docs/development/README_UI_TESTING_GUIDE.md`



---

## 🚀 Quick Start (Recommended)

### Option 1 — Local Development with Docker Services (Recommended)

For most contributors, the quickest way to get started is:

```bash
git clone https://github.com/Kwakic/TestingWoocommerceAPI.git
cd TestingWoocommerceAPI

make run
```

The bootstrap process automatically:

- 🐳 Starts the Docker environment
- 🌐 Installs WordPress
- 🛒 Installs WooCommerce
- 🔑 Generates fresh WooCommerce REST API credentials
- 🔐 Provisions the local WordPress Application Password used by authenticated GraphQL tests
- 📝 Creates `.env` (if it does not already exist)
- 🐍 Creates (or reuses) a project-local `.venv` and installs the framework + dev dependencies into it
- ⚙️ Configures the local testing environment

Run the test suite:

```bash
make test
```

In this standard workflow, Docker runs WordPress and WooCommerce while pytest
runs on the host in the project `.venv`. To run pytest inside the optional
Docker test-runner image, build it and run `make test-docker` from the
repository root. That target preserves reports and test artifacts on the host;
its default managed mode cleans up the infrastructure it starts, while reuse
mode leaves a provisioned stack running. See the
[Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md) for
details.

---

### Option 2 — Framework Development (Without Docker)

If you are developing the framework itself or running against an existing
environment, follow the complete onboarding guide:

`README_QA_DEVELOPER_ONBOARDING.md`

It explains:

- Creating a virtual environment
- Installing the framework in editable mode
- Running pytest directly
- Debugging
- Docker workflows
- CI development
3. Install the editable package + development extras inside your activated
`.venv` — see the onboarding guide for creating one, or let `make install`
create it for you:
```bash
# Active the environment if already exists:

# Git Bash on Windows
source .venv/Scripts/activate
# or on Windows Command Prompt (cmd.exe)
.venv\Scripts\activate.bat

# or on PowerShell
.\.venv\Scripts\Activate.ps1

# or on Linux/macOS
source .venv/bin/activate

python -m pip install --upgrade pip setuptools wheel
python -m pip install -e './EcommerceAPI[dev]'
```
**Why?**

It makes the relationship explicit:

```text
activated .venv
      ↓
python
      ↓
python -m pip
      ↓
the pip belonging to that Python
```
rather than:
```text
pip
 ↓
whatever pip happens to be first on PATH
```

Run a focused test once the target environment is ready:

```bash
pytest tests/customers/api/test_create_customer.py -q -vv
```

For containerized test execution, follow the [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md) and use the supported Make targets. CI runs its entity matrices on GitHub Actions.

For full developer setup, see [Developer Onboarding](README_QA_DEVELOPER_ONBOARDING.md).

---

## Key conventions & patterns

- Repo layout
  - `EcommerceAPI/` — framework package and package-level `pyproject.toml`.
  - `tests/` — per-microservice test suites (e.g. `tests/customers/`, `tests/orders/`).
  - `reports/` — Allure results, generated HTML, structured logs.
  - `.github/` — active CI workflows and reusable actions.
  - `.gitlab-ci.yml` — legacy configuration; GitLab CI is not an active project workflow.

- Packaging & install
  - `EcommerceAPI/pyproject.toml` defines packaging and extras; root `pytest.ini` defines pytest settings and markers.
- Use editable install for development:
  `python -m pip install -e './EcommerceAPI[dev]'`.
- Test discovery & structure
  - Root-level `pytest.ini` controls discovery and marker definitions.
  - Tests follow naming: `test_*.py`, `Test*` classes, `test_*` functions.
  - Markers used: `preflight`, `schema`, `api`, `smoke`, `regression`, `integration`, `performance`.
  - Schema validation runs per-test (via `APIClient` and helper assertions) — not just in preflight.

- Helpers & fixtures
  - `APIClient` — REST client that supplies the service identity and retry policy, logs request metadata and returns a buffered response. Tests and validators own schema checks.
  - Helper classes (e.g., `CustomersHelper`) encapsulate API operations and domain assertions.
  - Factory fixtures like `create_valid_customer` validate responses by default and register created resources for teardown.

- Logging & reporting
  - Human logs: `custom_logger.CustomFormatter` (console); live pytest logging is used for human view.
  - Structured logs: per-team JSONL files under `reports/...` when `ENABLE_STRUCTURED_LOGS` is enabled.
  - Allure integration: tests write `reports/allure-results`. CI uploads raw results and can generate standalone downloadable HTML.

- CI & matrix testing
  - GitHub Actions discovers the test entities and runs them through the reusable test runner.
  - Older GitLab matrix examples are retained as legacy references and are not used by current CI.
  - `AUTO_ALLURE_REPORT` controls local host HTML generation; CI uses separate reporting workflows. Eligible operational reports are generated by the serialized, attempt-aware publisher and deployed through GitHub Pages. See [Allure Reporting](../ci/README_ALLURE.md).

---

## 📚 Where to find deeper docs

Use this page as the map; use the documents below when you need implementation
details or development guidance.

- **GraphQL testing:**
  - `docs/development/README_GRAPHQL_TESTING_GUIDE.md` — GraphQL client,
    authentication, fixtures, entity tests, contract tests, and execution
- Developer onboarding and CLI commands:
  - `README_QA_DEVELOPER_ONBOARDING.md` — full developer setup & troubleshooting
- Architecture and internals:
  - [Architecture Guide](../development/README_ARCHITECTURE.md) — full design overview and component responsibilities
  - `README_ARCHITECTURE_QUICK_START.md` — concise architecture mental model
- Schema & validation:
  - [Validators Guide](../development/README_VALIDATORS.md) — REST response schemas, where they live, and how to add new schemas
  - `tests/shared/contracts/graphql/` — shared GraphQL contract tests for the GraphQL API schema
- Environment & CI:
  - [Environment & CI Guide](../ci/README_ENV_AND_CI.md) — Allure, `.env`, Docker and CI best practices
  - `docs/development/README_GRAPHQL_TESTING_GUIDE.md` — GraphQL-specific environment and authentication details
- Contribution & workflows:
  - [Contributing Guide](../contributing/README_CONTRIBUTING.md) — PR guidelines, test expectations, and branch workflow
- Logging & diagnostics:
  - `EcommerceAPI/src/utils/custom_logger.py`, `EcommerceAPI/plugins/logging_plugin.py`
- Tests & fixtures examples:
  - `EcommerceAPI/plugins/api/` — shared and entity fixtures
  - `EcommerceAPI/src/entities/customers/` — customer-specific framework components
- **UI testing:**
  - `docs/development/README_UI_TESTING_GUIDE.md` — Playwright architecture,
    Page Objects, fixtures, roles, browser execution and UI/E2E strategy
---

## 🌐 GraphQL at a Glance

GraphQL and REST have separate protocol clients and service identities. Both use the shared transport contract and authentication resolver.

```text
                    API TESTING
                         │
              ┌──────────┴──────────┐
              │                     │
            REST                 GraphQL
              │                     │
          APIClient           GraphQLClient
              │                     │
              └──────────┬──────────┘
                         │
                    HttpxSyncTransport
```

GraphQL tests are organized in two levels:

```text
tests/<entity>/graphql/
    → entity-specific GraphQL behavior

tests/shared/contracts/graphql/
    → framework-level GraphQL contract checks
```

For authenticated GraphQL mutations, the local environment uses:

```text
WP_ADMIN_USER + WP_ADMIN_APP_PASSWORD
                ↓
             BasicAuth
                ↓
          GraphQLClient
```

See `docs/development/README_GRAPHQL_TESTING_GUIDE.md` for the complete
GraphQL testing flow.

---

## Common questions & tips

- “Where is project configuration?”
  Package metadata and development dependencies live in `EcommerceAPI/pyproject.toml`; root `pytest.ini` configures pytest and `.pre-commit-config.yaml` defines local hooks.

- “Why editable install?”
  Makes `EcommerceAPI` importable without mangling `PYTHONPATH` and reflects live changes during development.

- “Where are test failures reported?”
  - Human: pytest console and Allure HTML (CI uploads artifacts).
  - Machine: structured JSONL logs under `reports/` (when enabled).

- “How to debug warnings & import-order issues?”
  - Run pytest without `--disable-warnings` (override addopts) and consider lazy imports for plugin modules. See `EcommerceAPI/plugins/logging_plugin.py` and `EcommerceAPI/plugins/config_pytest.py` for patterns.

---

## How to contribute improvements
- Small changes: branch → commit → PR against `main` and ensure relevant tests pass locally.
- Add tests for any functional change. For docs or config changes, include reproduction steps.
- Use [Contributing Guide](../contributing/README_CONTRIBUTING.md) for PR template and expectations.

---

## Contacts & support
- For framework-level decisions, open an issue titled `framework: ...` and tag the test leads.
- For flaky tests or CI failures, include:
  - failing job logs
  - pytest command used
  - environment (OS, Python, pytest version)
  - Any recent related PRs

---

This document is the high-level landing page for contributors and stakeholders.

For architecture details see [Architecture Guide](../development/README_ARCHITECTURE.md).
For the concise architecture model see `README_ARCHITECTURE_QUICK_START.md`.
For GraphQL testing details see `docs/development/README_GRAPHQL_TESTING_GUIDE.md`.
