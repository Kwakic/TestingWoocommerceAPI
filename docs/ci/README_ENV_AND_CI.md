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

For the complete command reference, test markers and supported execution modes,
see the [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md).
This runbook focuses on everyday operations and troubleshooting.

### .env
- `.env` supplies local Docker settings and credentials (`API_ENV=test` for
  host pytest). For a fresh named worktree, use `make configure-stack` **before**
  creating `.env` or `wp-data/`. For a default checkout, Make creates `.env`
  when needed; if preparing it manually, copy the example only when `.env`
  does not already exist. **Do not commit** real credentials:
  - macOS / Linux / Git Bash:
    ```bash
    cp -n .env.example .env
    # edit .env
    ```
  - Windows (PowerShell):
    ```powershell
    if (-not (Test-Path .env)) { Copy-Item .env.example .env }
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
| Dockerized test runner | For the default stack, build with `docker build -f docker/qa/Dockerfile -t ecommerceapi-test-runner .` before the first run and after image inputs change. Named stacks build automatically. Use `make test-docker` (managed lifecycle) or `make test-docker DOCKER_INFRA=reuse` (keep an existing provisioned stack running). Forward a pytest selection with `PYTEST_ARGS='-m "orders and smoke" -n auto'`. |
| GitHub Actions | Pull requests and pushes trigger configured workflows. For a manual run, open **Actions**, select a workflow that supports manual execution, then choose **Run workflow**. CI supplies `API_ENV=ci` and its own credentials. |

For PowerShell syntax and more detail about each mode, see the project
[README](../../README.md) and [Docker Infrastructure Guide](README_DOCKER_INFRASTRUCTURE.md).
`make test-ci` is a local Allure-ready pytest run; it does not start a CI workflow.

### Working with multiple local checkouts

Each worktree can have its own `.venv` and its own Docker stack. For example,
in a fresh second checkout, before creating `.env` or `wp-data/`:

```bash
make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307
```

Keep an existing default stack in the original checkout unchanged. Both
checkouts must contain the parallel-stack implementation and use distinct
stack identities and free host ports. The same `API_ENV=test` profile can
target different stacks because their saved local configurations differ.
`API_ENV=TEST` is equivalent to `API_ENV=test`; capitalization does not
select another environment.

For setup, locking and recovery, see
[Concurrent worktrees on one machine](README_DOCKER_INFRASTRUCTURE.md#concurrent-worktrees-on-one-machine)
and the [Git Worktree Guide](../contributing/README_GIT_WORKTREE_GUIDE.md).
Use separate terminals and activate each checkout's own `.venv` for host
testing; the Docker runner does not require a host `.venv`.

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

### On-demand CI execution

Open **GitHub → Actions → Manual Entity Tests → Run workflow**. Choose the
branch, entity (`all`, `customers`, `products`, `orders`, `coupons`) and suite
(`smoke`, `integration`, `regression`, `performance`), then start the run.
No local Docker stack or local Python environment is needed to start it from
GitHub. CI provisions a separate WooCommerce stack for each selected entity.

See the [step-by-step manual execution guide](./README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand)
for examples, diagrams, CLI commands and report downloads. Manual runs do not
replace the required PR Quality Gate.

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
| Change-impact analysis | Changed paths and entity/application selection; no pytest | Mandatory input to `PR Quality Gate` |
| Static checks | All tracked files via `ci_static_checks.py` | Mandatory input to `PR Quality Gate` |
| Application image | Docker build and [application readiness](../../scripts/infrastructure/README.md#packaged-application-readiness) run independently of pytest markers | Mandatory when packaging is selected |
| Shared Contract | Shared tests marked `contract and pr` | Mandatory after Shared Smoke |
| Unit | Shared tests marked `unit and pr`; no WooCommerce setup | Mandatory input to `PR Quality Gate` |
| Preflight | Shared tests marked `preflight and pr`; no WooCommerce setup; runs independently of Unit | Mandatory input to `PR Quality Gate` |
| Smoke | Entity and shared tests marked `smoke and pr` | Mandatory input to `PR Quality Gate` |
| Integration | Per-entity tests marked `integration and pr and not smoke` | Mandatory curated PR subset; full integration runs on pushes to `main` and manual runs |
| UI | Tests marked `ui and pr`; Chromium on trusted PRs | Informational |
| Full Contract workflow | Shared tests marked `contract` | Informational |

`Pull Request Validation` is the central PR workflow. Its **PR Quality Gate**
requires successful change-impact analysis, static checks, Unit, Preflight, Shared Smoke and focused shared Contract on every PR. When packaging is selected, it also requires successful application image build and readiness steps.
Entity Smoke and curated Integration run for each selected entity. Documentation-only
changes skip the entity jobs. Shared, infrastructure and unknown changes select
the full registry. [PR change-impact selection](README_CI_ARCHITECTURE.md#pr-change-impact-selection)

Unit and offline Preflight run independently alongside static checks. All three must pass before the central workflow provisions live stacks. Each stack checks service readiness during setup. Allure report jobs
are separate from the gate and run after their test matrix finishes, including
when tests fail.

PR test execution is now centralized in `pr-validation.yml`. The standalone
Smoke and Integration workflows no longer run on PRs, avoiding duplicate
execution; they retain their configured post-merge and manual runs. The
standalone Unit + Preflight workflow is manual, while Unit and Preflight both
run as independent jobs in the central PR workflow.

The documented branch protection policy requires **PR Quality Gate**. Standalone Contract and
UI workflows still run separately on eligible PRs as informational checks and
are not dependencies of the required gate. Keep them off the required status
check list unless the merge policy changes. Workflow files do not change
GitHub's branch-protection settings. Passing the gate does not replace any
required human or code-owner approvals.

### Inspect the Application image job or reproduce it locally

In **Actions → Pull Request Validation → Application image**, expand **Build
application image** and **Verify application readiness**. The first packages the
application; the second starts an isolated copy and checks its components, REST,
GraphQL and served-file integrity. This is not a pytest suite and does not use
`-m pr`. The temporary PR image is not published.

From the repository root with Docker Desktop running (Git Bash):

```bash
docker build --platform linux/amd64 --tag wc-local:check docker/dev/application
python -m scripts.infrastructure.verify_application wc-local:check
```

This is independent of the ordinary local `make run` stack. For the actual
post-merge candidate, retrieve the exact GHCR image by digest. This portfolio
allows anonymous reads. Enterprise users need read access to the private package
as described in [GHCR setup](README_CONTINUOUS_DELIVERY.md#configure-github-once).
The [candidate publication flow](README_CONTINUOUS_DELIVERY.md#candidate-publication-flow)
shows the independent post-merge build, visibility and digest checks.
Follow the verification steps in the [Continuous Delivery Guide](README_CONTINUOUS_DELIVERY.md#phase-1-acceptance-checklist).
See [What is Application image?](README_CI_ARCHITECTURE.md#what-is-application-image)
for the job lifecycle and conditional gate policy.

### Reproduce a failed static check or inspect the PR gate

Static checks run automatically on every triggered PR validation, using
`.github/scripts/ci/ci_static_checks.py`. Editing `.pre-commit-config.yaml` does
not require reinstalling an existing local hook or manually triggering CI.
For early feedback or to reproduce a CI static failure, activate the project
virtual environment and run from the repository root:

```bash
python -m pre_commit validate-config
python .github/scripts/ci/ci_static_checks.py
git diff
```

The wrapper uses the same hook configuration with CI-only file-size and
merge-conflict flags. Auto-fixing hooks can modify files; review and stage
intended fixes, then rerun and push. No live application is required.

If `PR Quality Gate` fails, open the gate job in the PR workflow run and inspect
the expected/actual table. Check upstream failures, impact selection and the
`Run pre-commit` or `Run pytest` steps. A green job with a skipped required
step is not sufficient. For local policy testing (not a live gate run):

```bash
python -m pytest tests/shared/unit_tests/ci/test_pr_quality_gate.py -q
```

See the CI Architecture Guide for [static-check internals](README_CI_ARCHITECTURE.md#how-ci_static_checkspy-works)
and [gate policy and troubleshooting](README_CI_ARCHITECTURE.md#how-pr_quality_gatepy-works).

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
For the distinction between domain ownership, human approval and automated
validation, see [Phase 3 — Domain ownership and code reviews](README_CI_ARCHITECTURE.md#domain-ownership-and-code-reviews).

---

### 📊 UI Allure reporting in CI

The UI suite is a standalone reporting domain rather than an API entity.

Each browser matrix job produces its own artifacts:

```text
ui-chromium-allure-results
ui-firefox-allure-results
ui-webkit-allure-results
```

The browser jobs produce raw results for two independent reports.

```text
Chromium ──┐
Firefox  ──┼──► Raw browser results
WebKit   ──┘           ├──► Reusable Allure workflow → report-ui download
                       └──► Queued publisher restores history and generates HTML
                               └──► gh-pages commit → Pages deployment → /ui/
```

Additional runtime artifacts remain browser-specific:

```text
ui-<browser>-structured-logs
ui-<browser>-junit-results
```

Open **UI Quality → Playwright** in the public QA Portal to see the published browser report.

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
`.env` by the [local credential writer](../../scripts/infrastructure/write_env_credentials.sh).

The WooCommerce bootstrap also enables **Cash on Delivery**. This is an
environment prerequisite for the checkout UI tests, so the payment method is
configured by the [bootstrap script](../../scripts/infrastructure/setup.sh).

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
- 🌍 `API_ENV` chooses the profile; saved stack settings choose the local Docker instance and its published ports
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
- For the Dockerized test runner, pass pytest paths and markers through `PYTEST_ARGS` (see below).


### Generate Allure HTML locally

Install Allure CLI and its Java runtime on the host if you want to view the
raw results from local host or Docker runs. See the [Allure Reporting
Guide](README_ALLURE.md) for requirements and report commands.

```bash
allure serve reports/allure-results
# Or generate a reusable HTML report:
allure generate reports/allure-results -o reports/allure-report --clean
allure open reports/allure-report
```

---

## Docker notes (developer image)

Use the supported Make targets from the owning checkout. The default stack
requires a prebuilt runner image; named stacks build their own runner
automatically. Follow the [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md)
for the image build and setup commands.

```bash
# Managed: provisions and tears down its own stack
make test-docker

# Managed: Customers only
make test-docker PYTEST_ARGS='-m customers'

# Reuse: requires an already provisioned, running stack
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='-m customers'
```

Make selects the Docker execution profile and project network, coordinates
the project lock and handles WordPress URL restoration. Raw Docker commands
do not provide those safeguards.

The runner does not include Allure CLI. Make disables automatic HTML
generation inside it; raw Allure results and logs remain under `reports/`,
and UI artifacts under `test-results/`, in the owning checkout. Generate
HTML on the host using the commands above.

Reuse mode retains the application and database for later inspection.
`make down` removes the selected stack and its MySQL volume; use it only
when that data is no longer needed. For interrupted runs, follow
[Recover an interrupted Docker run](README_DOCKER_INFRASTRUCTURE.md#recover-an-interrupted-docker-run).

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

1. Use separate matrix jobs for the selected business entities for isolated feedback.
2. Keep test execution and Allure report generation in the reusable workflows.
3. Upload available results and logs even when tests fail.
4. Publish only eligible operational reports to GitHub Pages; keep manual and diagnostic reports with their Actions runs.

### GitHub Actions — manual entity execution

The implemented `.github/workflows/manual-entity-tests.yml` already supports
`workflow_dispatch` with `entity` and `suite` inputs. Use **Manual Entity Tests**
in GitHub Actions or the GitHub CLI:

```bash
gh workflow run manual-entity-tests.yml -f entity=orders -f suite=regression
```

No workflow edits are needed to select an entity or suite. See
[Run an entity suite on demand](README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand).

### CI report generation and merge policy

See [CI Architecture](README_CI_ARCHITECTURE.md) for the reusable test runner
and report jobs, [Allure Reporting](README_ALLURE.md) for artifacts and history,
and [GitHub Production Settings](README_GITHUB_PRODUCTION_SETTINGS.md) for
branch protection and independent review requirements.

GitHub Actions is the active CI platform for this repository.

---

## Persistent Allure History (GitHub Pages)

This project publishes selected operational Allure reports to GitHub Pages with
persistent history/trend support.

API reports are separated by entity and suite. UI has its own standalone
history under `/ui/`.

Test workflows upload raw results and downloadable HTML independently. The queued
publisher restores committed history for each destination, renders operational
reports from raw inputs, and publishes the index and reports in a single branch
update. GitHub manages the subsequent Pages deployment.

For queue limits, late or duplicate runs, source rerun attempts, artifact retention and recovery by
source run ID, see the [Allure reporting runbook](README_ALLURE.md#publication-order-and-retention).

---

## Troubleshooting checklist

- "No Allure results / no HTML":
  - Confirm pytest ran with `--alluredir` and the results directory is non-empty.
  - For local host HTML auto-generation, check `AUTO_ALLURE_REPORT` and the Allure CLI. Docker runs produce raw results; CI generates HTML in its report workflow where configured.
  - If running in container, ensure `LOG_DIR` and `reports/` are writable.

- **Tests completed but the QA Portal is missing the result.** Confirm the source
  is eligible and has raw artifacts. Check the publisher and the report's
  `publication.json` on `gh-pages`, then the separate Pages deployment. If a
  deployment was superseded, check its successor. Recover a failed publisher
  with the source run ID. A successful duplicate dispatch should skip the branch push; do not rerun tests just to republish unchanged evidence. [Allure recovery procedure](README_ALLURE.md#recover-a-failed-or-canceled-publication)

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
