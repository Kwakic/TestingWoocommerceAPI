# 🚀 Environment & CI Runbook

> **Operational guide for local development and Continuous Integration.**

This document explains how to **run**, **debug**, and **operate** the framework during everyday development and CI execution.

Typical topics include:

- 🧪 Local development workflow
- 🔐 `.env` usage
- 📊 Allure reporting
- 🐳 Docker execution
- ⚙️ GitHub Actions / CI configuration
- 🛠️ Operational troubleshooting

---

> 💡 **Looking for the configuration architecture?**
>
> This document intentionally focuses on **operations**, not framework internals.
>
> For the complete configuration architecture, environment resolution and runtime design, see:
>
> - `docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md`
> - `docs/framework/README_CONFIG_CONTRACT.md`
---

## Local development

### .env
- `.env` is the Docker host-based profile (`API_ENV=test`). Copy the example and **do not commit** its real credentials:
  - macOS / Linux / Git Bash:
    ```bash
    cp .env.example .env
    # edit .env
    ```
  - Windows (PowerShell):
    ```powershell
    Copy-Item .env.example .env
    # edit .env in your editor
    ```
- `API_ENV=local` selects `.env.wamp` instead. Copy `.env.wamp.example` to `.env.wamp` for an existing WAMP installation; the runtime does not load Docker `.env` in that profile.
- Docker bootstrap writes generated credentials only to `.env`. It never writes to `.env.wamp`.
- GitHub Actions supplies its own profile values and does not require either local file.

### Run a suite locally or in CI

The shell examples below use Bash or Git Bash and assume the project
development dependencies are installed and active. `API_ENV` chooses the
endpoint and credentials profile; the pytest path or marker chooses the test
selection. Use `-n auto` to enable pytest-xdist parallel execution. For
PowerShell syntax, see the project [README](../../README.md).

| Mode | How to run |
|---|---|
| Docker-backed local development (host pytest) | Run `make run` for first-time setup. When the Compose services are running, use `make test` for the full suite or `API_ENV=test pytest -m "orders and smoke" -n auto` for a focused selection. |
| Existing WAMP site | Copy `.env.wamp.example` to `.env.wamp`, add the WAMP REST and DB settings, then run `API_ENV=local pytest -m orders -n auto`. WAMP currently supports REST tests only. |
| Dockerized test runner | Build with `docker build -t ecommerceapi-test-runner .`, then use `make test-docker` (managed lifecycle) or `make test-docker DOCKER_INFRA=reuse` (keep an existing provisioned stack running). Forward a pytest selection with `PYTEST_ARGS='-m "orders and smoke" -n auto'`. |
| GitHub Actions | Pull requests and pushes trigger configured workflows. For a manual run, open **Actions**, select a workflow that supports manual execution, then choose **Run workflow**. CI supplies `API_ENV=ci` and its own credentials. |

For PowerShell syntax and more detail about each mode, see the project
[README](../../README.md) and [Docker Infrastructure Guide](README_DOCKER_INFRASTRUCTURE.md).
`make test-ci` is a local Allure-ready pytest run; it does not start a CI workflow.

---

## 🛠 Typical Development Workflow

A typical development session looks like this:

```text
git pull
    ↓
make run
    │
    ├── bootstrap WooCommerce test environment
    ├── install Playwright browsers
    └── install repository pre-commit Git hook
    ↓
Implement changes
    ↓
pytest
    ↓
Review Allure report
    ↓
Commit
    ↓
Push
    ↓
GitHub Actions
```

---

The same workflow is used by all entity teams
(customers, products, orders and coupons).

For an on-demand CI run, choose the entity and suite in **Manual Entity Tests**.
CI provisions a separate WooCommerce stack for each selected entity.
[Manual selection and reports](./README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand)

---

### 🎭 Playwright browser setup

Playwright is included as a development dependency of the framework.

When `make run` executes the `install` target, it:

1. Installs the Python development dependencies from `pyproject.toml`.
2. Installs the Playwright browser binaries required for UI tests.
3. Seeds deterministic baseline WooCommerce UI/E2E data.
4. Runs the pytest suite.

Therefore, a fresh local environment is fully prepared for both API and UI
testing through the existing:

```bash
make run
```
---

### 🌐 Browser selection

Playwright UI tests support Chromium, Firefox and WebKit.

Local developers can select the browser explicitly:

```bash
pytest -m ui --browser chromium -n auto
pytest -m ui --browser firefox -n auto
pytest -m ui --browser webkit -n auto
```

For interactive debugging, headed execution can be requested explicitly:

```bash
pytest -m ui --browser chromium --headed
```

Without `--headed`, Playwright runs headlessly.

---

### 🤖 CI browser policy
GitHub Actions uses an explicit browser matrix with different coverage
depending on the execution context:

| Execution                  | Browser                     | Mode     | Purpose                |
| -------------------------- | --------------------------- | -------- | ---------------------- |
| Pull request               | Chromium                    | Headless | Fast feedback          |
| Push to `main`             | Chromium + Firefox + WebKit | Headless | Cross-browser coverage |
| Manual `workflow_dispatch` | Chromium + Firefox + WebKit | Headless | Full UI validation     |

The browser is passed from `ui.yml` into the reusable test runner and then to
pytest using:

```bash
--browser <browser>
```

The reusable runner also passes `-n auto`. `pytest-xdist[psutil]` is installed
through `EcommerceAPI[dev]` and selects the available physical CPU cores. This
parallelism happens inside each browser matrix job; it is separate from the
Chromium, Firefox, and WebKit job matrix.

Tests must own their mutable customers, products, carts, orders, and review
data so that their outcome does not depend on worker order.

CI does not pass `--headed`, so UI tests execute headlessly.

GitHub Actions also installs the selected Playwright browser explicitly before
running the UI suite.

For `main` and manual runs, each browser executes as its own CI matrix job.
Their Allure raw-result artifacts are later merged into one UI Allure report.

### 🧪 PR test selection and quality gates

The `pr` marker identifies tests selected for focused pull-request validation.
It is combined with a test-type or suite marker; it does not by itself make a
test a required check. GitHub branch protection determines which workflow
quality-gate results block a merge.

| PR validation | Test selection | Gate policy |
| --- | --- | --- |
| Unit | Shared tests marked `unit and pr`; no WooCommerce setup | Mandatory input to `PR Quality Gate` |
| Preflight | Shared tests marked `preflight and pr`; no WooCommerce setup; runs independently of Unit | Mandatory input to `PR Quality Gate` |
| Smoke | Entity and shared tests marked `smoke and pr` | Mandatory input to `PR Quality Gate` |
| Integration | Per-entity tests marked `integration and pr and not smoke` | Mandatory curated PR subset; full integration runs on pushes to `main` and manual runs |
| UI | Tests marked `ui and pr`; Chromium on trusted PRs | Informational |
| Contract | Shared tests marked `contract` | Informational |

`Pull Request Validation` is the central PR workflow. Its **PR Quality Gate**
requires successful change-impact analysis, Unit, Preflight and Shared Smoke on every PR.
Entity Smoke and curated Integration run for each selected entity. Documentation-only
changes skip the entity jobs. Shared, infrastructure and unknown changes select
the full registry. [PR change-impact selection](README_CI_ARCHITECTURE.md#pr-change-impact-selection)

Unit and Preflight run independently. Allure report jobs
are separate from the gate and run after their test matrix finishes, including
when tests fail.

PR test execution is now centralized in `pr-validation.yml`. The standalone
Smoke and Integration workflows no longer run on PRs, avoiding duplicate
execution; they retain their configured post-merge and manual runs. The
standalone Unit + Preflight workflow is manual, while Unit and Preflight both
run as independent jobs in the central PR workflow.

GitHub branch protection currently requires **PR Quality Gate**. Contract and
UI workflows still run separately on eligible PRs as informational checks and
are not dependencies of the required gate. Keep them off the required status
check list unless the merge policy changes. Workflow files do not change
GitHub's branch-protection settings.

### What exactly is Shared Smoke?

Shared Smoke is a small framework-level test selection, not a combined
execution of the Customers, Products, Orders, and Coupons Smoke suites.

The current Shared Smoke test is
`tests/shared/security/test_authentication_success.py`. It discovers the
supported entities and makes an authenticated GET request to each
collection endpoint. It checks that each request returns HTTP 200 and a
JSON list. In other words, it verifies the common authenticated read path.

```text
Shared Smoke (one shared job)
      │
      ▼
discover supported entities
      │
      ├── GET /customers
      ├── GET /products
      ├── GET /orders
      └── GET /coupons
      │
      ▼
HTTP 200 + JSON list for each
```

Entity Smoke is different: it runs entity-owned critical tests from each
`tests/<entity>/` directory. Both Shared Smoke and Entity Smoke can use the
same `smoke and pr` marker expression because the runner supplies a
different collection scope.

Run the shared selection locally after the WooCommerce environment and
credentials are ready:

```bash
pytest tests/shared -m "smoke and pr" -v
```

**Remember:** the directory/scope controls what is collected; pytest
markers filter the collected tests; the workflow determines which scope
and marker expression are passed to pytest.

For marker assignment conventions, see [`tests/README.md`](../../tests/README.md)
and the declarations in [`pytest.ini`](../../pytest.ini). The branch-protection
policy is described in [`README_GITHUB_PRODUCTION_SETTINGS.md`](README_GITHUB_PRODUCTION_SETTINGS.md).

---

### 📊 UI Allure reporting in CI

The UI suite is a standalone reporting domain rather than an API entity.

Each browser matrix job produces its own artifacts:

```text
ui-chromium-allure-results
ui-firefox-allure-results
ui-webkit-allure-results
```

The reusable Allure workflow merges the available browser result sets before
generating the single UI HTML report:

```text
Chromium ──┐
Firefox  ──┼──► merged Allure results ──► report-ui ──► /ui/
WebKit   ──┘
```

Additional runtime artifacts remain browser-specific:

```text
ui-<browser>-structured-logs
ui-<browser>-junit-results
```

The UI report is published to the public QA Portal and displayed as
**🎭 UI / Playwright — TIER: CRITICAL**.

The public portal contains only operational reports. Preflight, Contract and
Security remain artifact-only.

---

### 🖼️ UI seed image fixtures

Deterministic baseline UI/E2E products use image fixtures stored in the
repository:

```text
tests/ui/data/images/
├── ui-seed-album.jpg
├── ui-seed-beanie.jpg
└── ui-seed-hoodie.jpg
```

The WooCommerce seed script imports these local fixtures into WordPress rather
than depending on an external image host.

This makes `make clean && make run` reproducible and prevents UI/E2E seed data
from depending on external network resources.

---

### 🧹 Playwright and clean environments

`make clean` removes the Docker environment and its persistent volumes.
This also removes WooCommerce data, including the deterministic baseline
products used by UI/E2E tests.

Running `make run` afterwards recreates the complete test environment:

```text
make clean
    ↓
Fresh Docker volumes
    ↓
WordPress + WooCommerce bootstrap
    ↓
REST / GraphQL credentials
    ↓
Baseline UI/E2E seed data
    ↓
Python dependencies
    ↓
Playwright browsers
    ↓
pytest
```

For UI test architecture, browser selection, role fixtures and Playwright
development conventions, see:

`docs/development/README_UI_TESTING_GUIDE.md`

---


### 🦾 Automatic `.env` creation and Playwright setup

For Docker host-based development, `make run` automatically creates `.env`
from `.env.example` the first time it is executed. It explicitly runs pytest
with `API_ENV=test` and the database credentials read from the Compose `db`
service. It never uses `.env.wamp`.

During the bootstrap process, WooCommerce automatically generates
a fresh pair of REST API credentials for the newly provisioned
WordPress installation. These credentials are then merged into
`.env` by `write_env_credentials.sh`.

The WooCommerce bootstrap also enables **Cash on Delivery**. This is an
environment prerequisite for the checkout UI tests, so the payment method is
configured by `setup.sh` rather than by individual Playwright tests.

The bootstrap also writes a local-only WordPress must-use plugin that disables
the default 15-second comment flood limit. Parallel browser workers share the
localhost source IP, and valid product-review tests would otherwise receive
HTTP 429 responses. The plugin checks `WP_ENVIRONMENT_TYPE` and applies only
when it is `local`.

The same `make run` bootstrap also installs the project's Python
development dependencies and Playwright browser binaries.

**Playwright browser installation:** The Playwright Python package
is declared in `pyproject.toml` as a development dependency.
The required browser binaries are installed automatically by the
Makefile, so developers do not need to run `playwright install`
manually.

Authentication credentials are updated as part of bootstrap:

- `WC_KEY`
- `WC_SECRET`
- `WP_ADMIN_USER`
- `WP_ADMIN_APP_PASSWORD`

All other developer-specific settings remain unchanged.

---

### ⚙️ Endpoint configuration

Unlike previous framework versions, the framework no longer stores
API endpoint URLs inside `.env`.

Instead, the active endpoint is resolved dynamically from
`API_ENV` using the entity configuration files
(`config_customers.py`, `config_products.py`, etc.).

This separation provides several advantages:

- 🔐 Authentication and infrastructure remain independent
- 🌍 Switching environments only requires changing `API_ENV`
- 🐳 Docker, local development and CI use the same configuration model
- 🧩 Entity teams own their endpoint mappings without modifying `.env`

GitHub Actions follows the same architecture. Instead of writing
a repository `.env` file, the bootstrap process generates fresh
WooCommerce credentials and exports them directly into the workflow
environment.

> 📖 For the complete environment architecture and endpoint resolution
> process, see:
>
> `docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md`

---

### GraphQL endpoint configuration

GraphQL follows the same environment-selection principle as REST, but uses
dedicated GraphQL configuration.

```text
API_ENV
   ↓
config_graphql.py
   ↓
graphql_client fixture
   ↓
GraphQLClient
```

The GraphQL endpoint is infrastructure configuration and must not be
hardcoded inside individual GraphQL tests.

GraphQL authentication is also separate from WooCommerce REST
authentication:

```text
REST
WC_KEY + WC_SECRET
       ↓
     OAuth1
       ↓
WooCommerce REST API
```

```text
GraphQL
WP_ADMIN_USER + WP_ADMIN_APP_PASSWORD
       ↓
    BasicAuth
       ↓
    WPGraphQL
```

The local bootstrap provisions the WordPress credentials required for
authenticated GraphQL operations and preserves them in `.env` alongside
the REST credentials.

GitHub Actions does not use the repository `.env` file. The CI environment
is provisioned during the workflow and the required credentials are
exported directly into the workflow environment.

> 📖 For the complete GraphQL endpoint and authentication flow, see:
>
> `docs/development/README_GRAPHQL_TESTING_GUIDE.md`

---


### Run pytest (Allure results)
- Run the full repository and write Allure results:
```bash
pytest tests --alluredir=./reports/allure-results
```
- Run an API entity:
```bash
pytest tests/customers --alluredir=./reports/allure-results
```
- Run UI tests with an explicit browser:
```bash
pytest -m ui --browser chromium
```
- If you run tests inside containers, the `SERVICE` env var (or Docker `ARG`) can limit the scope.


### Generate Allure HTML locally
- Allure CLI is not bundled in the test Docker image. Install it locally if you want HTML:
  - macOS (Homebrew):
    ```bash
    brew install allure
    ```
  - Linux (manual):
    ```bash
    ALLURE_VER=2.29.0
    curl -fsSL "https://github.com/allure-framework/allure2/releases/download/${ALLURE_VER}/allure-${ALLURE_VER}.tgz" \
      | tar -xz -C /opt
    sudo ln -s /opt/allure-${ALLURE_VER}/bin/allure /usr/local/bin/allure
    ```
- Or use the helper script included in this repo:
  ```bash
  # generate HTML from results (default: reports/allure-results)
  ./scripts/generate_allure.sh reports/customers/allure-results
  ```

---

## Helper: scripts/generate_allure.sh (recommended)
Create `scripts/generate_allure.sh` (executable). It downloads a temporary Allure binary if none is found and generates the HTML report.

Usage:
```bash
chmod +x scripts/generate_allure.sh
./scripts/generate_allure.sh reports/customers/allure-results
```

(If you want, I can add this script to the repo — say the word and I’ll produce the file content.)

---

## Docker notes (developer image)

- The runtime image intentionally does **not** include Allure CLI (keeps image small). CI installs Allure during the job runtime when HTML is required.
- Default behavior:
  - Results written to `reports/allure-results` or `reports/<service>/allure-results` when `SERVICE` is set.
  - If `AUTO_ALLURE_REPORT=true` and `allure` exists on PATH, the image will attempt to generate HTML after pytest finishes.
- Run examples:
  - Run everything:
    ```bash
    docker run --rm my-ecommerce-tests
    ```
  - Run one service:
    ```bash
    docker run --rm -e SERVICE=customers my-ecommerce-tests
    ```
  - Run without auto HTML generation:
    ```bash
    docker run --rm -e AUTO_ALLURE_REPORT=false my-ecommerce-tests
    ```

> Tip: when running locally and your image lacks Allure, set `AUTO_ALLURE_REPORT=false` and use the helper script on host to generate HTML.

---

## CI / Production best practices

- Never commit `.env` with real secrets. GitHub Actions is the supported CI
  platform for this repository; store CI secrets under *Repository → Settings
  → Secrets and variables → Actions*.

Dependabot-triggered workflows cannot read GitHub Actions secrets; they can
read only Dependabot secrets. Keep the seeded UI customer credentials in
Actions secrets. In this repository, UI tests are skipped on Dependabot PRs and
run on trusted pushes to `main`, where those credentials are available.

Recommended CI habits:
1. Use a matrix of jobs (one per microservice) to get fast, isolated feedback.
2. Install Allure CLI in the job runtime (per-job installation) — do not bake it into the runtime Docker image.
3. Use `--alluredir` to write results to a predictable location (per-service folder for matrix jobs).
4. Generate and publish reports even on failed test runs to preserve trend consistency.

### GitHub Actions — workflow_dispatch example
Add `workflow_dispatch` with an optional `SERVICE` input so you can run one service manually from the Actions UI:

```yaml
on:
  push:
    branches: [ main, develop ]
  pull_request:
    branches: [ main, develop ]
  workflow_dispatch:
    inputs:
      SERVICE:
        description: 'Optional single service to run (e.g. customers)'
        required: false
        default: ''
```

### Install Allure in a workflow & upload artifacts
Example steps (insert into your job):
```yaml
- name: Install Allure CLI
  if: env.AUTO_ALLURE_REPORT == 'true'
  run: |
    ALLURE_VER="2.29.0"
    curl -fsSL "https://github.com/allure-framework/allure2/releases/download/${ALLURE_VER}/allure-${ALLURE_VER}.tgz" | tar -xz
    sudo mv "allure-${ALLURE_VER}" /opt/allure-${ALLURE_VER}
    sudo ln -sf /opt/allure-${ALLURE_VER}/bin/allure /usr/bin/allure
    allure --version

- name: Generate Allure HTML (if results exist)
  if: env.AUTO_ALLURE_REPORT == 'true'
  run: |
    RESULTS=reports/${{ matrix.service }}/allure-results
    if [ -d "$RESULTS" ] && [ "$(ls -A $RESULTS)" ]; then
      allure generate "$RESULTS" -o reports/${{ matrix.service }}/allure-report --clean || true
    else
      echo "No Allure results for ${{ matrix.service }}; skipping."
    fi

- name: Upload Allure results & report
  if: always()
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
  with:
    name: allure-${{ matrix.service }}
    path: |
      reports/${{ matrix.service }}/allure-results/**
      reports/${{ matrix.service }}/allure-report/**
```

This ensures results and HTML are downloadable from the Actions UI even if the job fails.

### Legacy GitLab CI — child job artifacts

This is a retained example only. The project currently runs CI through GitHub
Actions; this GitLab snippet is not used by the active workflows.
When dynamically generating child jobs, ensure each generated job includes `artifacts` so CI stores results/report:

```yaml
artifacts:
  when: always
  paths:
    - reports/$s/allure-results/**
    - reports/$s/allure-report/**
```

---


## Persistent Allure History (GitHub Pages)

This project publishes selected operational Allure reports to GitHub Pages with
persistent history/trend support.

API reports are separated by entity and suite. UI has its own standalone
history under `/ui/`.

The CI reporting flow performs the following:

1. Restore the previous report-specific `history/`
2. Generate fresh Allure results
3. Generate the corresponding HTML report
4. Publish the generated report artifact
5. Assemble the public QA Portal
6. Preserve trend data for the next execution


### GitHub Pages history preservation

The publisher restores the existing `gh-pages` site into `site/`, adds the new
reports and their history, then deploys the assembled directory. The final
deploy uses `keep_files: false` because all retained content is already in
`site/`.

The publisher also serializes deployments with `cancel-in-progress: false` so
simultaneous report runs queue instead of racing to update `gh-pages`.

The deploy action is configured with:

```yaml
keep_files: false
```

The previous reports and Allure history remain because they were copied into
the staged site before deployment.

### Restore previous Allure history

Before generating a new report, CI restores:

```text
gh-pages/history
```

into:

```text
reports/allure-results/history
```

This is required for Allure trend graphs and historical charts to function correctly across multiple executions.

### Recommended reporting flow

```text
pytest
  ↓
generate allure-results
  ↓
restore previous history
  ↓
generate new report
  ↓
upload report artifact
  ↓
dashboard-publisher restores gh-pages and deploys the assembled portal
  ↓
preserve trends for next execution
```

Generate and publish reports even on failed test runs to preserve trend consistency and historical analytics.


---

## Troubleshooting checklist

- "No Allure results / no HTML":
  - Confirm pytest ran with `--alluredir` and the results directory is non-empty.
  - Confirm `AUTO_ALLURE_REPORT` is set to `"true"` (CI) if you expect auto-generation.
  - If running in container, ensure `LOG_DIR` and `reports/` are writable.

- "Structured logs missing":
  - Ensure `ENABLE_STRUCTURED_LOGS=true`
  - Confirm `LOG_DIR` is writable and plugin creates files there (JSONL)

- "0 tests collected":
  - Run: `pytest --collect-only -q tests/`
  - Confirm package importable: `python -c "import EcommerceAPI; print(getattr(EcommerceAPI,'__file__','NOT IMPORTABLE'))"`
  - Disable plugins for debugging:
    ```bash
    pytest --collect-only -q tests/ -p no:allure_pytest -p no:faker -p no:pytest_metadata
    ```

---
## ⚠️ Note:
### Never use in CI:

```
latest
latest-stable
nightly
edge
```

Because:

* CI becomes nondeterministic
* builds randomly break
* historical runs become unreproducible
