# 🧪 Test Execution Guide — TestEcommerceAPI

**The central command reference for running the framework locally, in Docker and in GitHub Actions.**

Audience: QA engineers, SDETs, developers and new contributors. Use this guide to decide how to run tests, prepare an environment, select tests, debug failures and find the results. For writing new tests, see the [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md).

> **Recommended enterprise workflow:** develop using a project-local Python environment, validate packaged execution with Docker, isolate application infrastructure for concurrent integration runs, and use CI for independent pull-request validation. These are complementary execution models.

## Table of contents

1. [Choose how to run tests](#1-choose-how-to-run-tests)
2. [Host-based development](#2-host-based-development)
3. [Dockerized test execution](#3-dockerized-test-execution)
4. [Existing WAMP installation](#4-existing-wamp-installation)
5. [Select tests with pytest](#5-select-tests-with-pytest)
6. [Run API, GraphQL, UI and shared suites](#6-run-api-graphql-ui-and-shared-suites)
7. [Parallel execution and Git worktrees](#7-parallel-execution-and-git-worktrees)
8. [GitHub Actions and PR validation](#8-github-actions-and-pr-validation)
9. [Reports, cleanup and troubleshooting](#9-reports-cleanup-and-troubleshooting)
10. [Makefile command reference](#10-makefile-command-reference)

## 1. Choose how to run tests

Three independent decisions determine a run:

| Decision | Question | Example |
|---|---|---|
| Execution location | Where does pytest run? | Host Python, Docker runner or GitHub-hosted runner |
| Target environment | Which application and credentials are used? | `API_ENV=test`, `docker`, `local` or `ci` |
| Test selection | Which tests run, and with how many workers? | `tests/orders/api -m smoke -n 2` |

`API_ENV` selects configuration. It does not start the application, switch pytest into a container or choose a test suite. Paths and markers select tests; `-n` controls parallel execution.

| Goal | Recommended mode | Command (after preparation, where required) |
|---|---|---|
| Install and run everything locally | Host-based, one-command bootstrap | `make run` |
| Prepare the site without running tests | Host-based, staged setup | `make install`, `make up`, `make setup` |
| Develop and debug tests | Host-based, existing Compose stack | `API_ENV=test pytest -m "orders and smoke" -v` |
| Rerun the whole suite | Host-based, existing Compose stack | `make test` |
| Validate the packaged framework once | Docker runner, managed | `make test-docker` |
| Rerun the packaged framework against a prepared site | Docker runner, reuse | `make test-docker DOCKER_INFRA=reuse` |
| Use an existing WAMP site | Host-based, REST only | `API_ENV=local pytest tests/orders/api -m orders` |
| Run isolated framework unit tests | Host Python; no site needed | `pytest tests/shared/unit_tests -m unit -v` |
| Run a domain suite remotely | GitHub Actions | Actions → Manual Entity Tests |
| Validate a PR | GitHub Actions | Open/update a PR targeting `main` |

```mermaid
flowchart TD
    A[What do you need to do?] --> B[Write or debug tests locally]
    A --> C[Validate containerized framework]
    A --> D[Run against existing WAMP site]
    A --> E[Remote CI validation]
    B --> F[Host Python + Docker application]
    C --> G{Keep provisioned stack running?}
    G -->|No| H[Managed Docker runner]
    G -->|Yes| I[Reuse Docker runner]
    D --> J[Host Python: REST only]
    E --> K[GitHub Actions]
```

### Environment and endpoint reference

| Profile | Where pytest runs | Application | REST / GraphQL base host | MySQL |
|---|---|---|---|---|
| `test` | Developer's `.venv` | Local Compose stack | `localhost:8080` by default | `127.0.0.1:3306` by default |
| `docker` | Test-runner container | Local Compose stack | `wordpress` | `db:3306` |
| `local` | Developer's `.venv` | Existing WAMP | Configured WAMP site (example `localhost:8888/kwakiweb`); REST only | From `.env.wamp` |
| `ci` | GitHub-hosted runner | CI-provisioned Compose stack | `localhost:8080` | `127.0.0.1:3306` |

Named local stacks can use different host ports (Section 7). The REST path is `/wp-json/wc/v3/`; GraphQL uses `/graphql` on the supported Docker/CI profiles. The Compose services are `wordpress`, `db` and `wpcli`; WooCommerce is installed inside WordPress, not a fourth service.

```mermaid
flowchart LR
    H[Host pytest: API_ENV=test] -->|Published host ports| A[Local WordPress / WooCommerce]
    R[Docker runner: API_ENV=docker] -->|Docker network| A
    H -->|Published MySQL port| B[(Local MySQL)]
    R -->|db:3306| B
    A --> B
    C[GitHub-hosted pytest: API_ENV=ci] --> D[Independent CI application]
    D --> E[(CI MySQL)]
    W[Host pytest: API_ENV=local] --> F[Existing WAMP REST API]
```

See the [Environment & Config Guide](../framework/README_ENVIRONMENT_CONFIG_GUIDE.md) for profile resolution and credentials. Do not copy credentials or generated application files between checkouts.

## 2. Host-based development

### Prerequisites and first setup

Install Git, GNU Make, Docker Desktop (or a compatible Docker Engine with Compose), and Python 3.13+ as documented in the project README. On Windows, run Make targets in Git Bash. Start Docker before using the local Compose stack.

```bash
git clone https://github.com/Kwakic/TestingWoocommerceAPI.git
cd TestingWoocommerceAPI
```

For a second checkout running concurrently, configure its distinct stack **before** creating `.env` or `wp-data/` (Section 7). Otherwise, the default setup is sufficient.

### Option A — Prepare without running tests

```bash
make install
make up
make setup
```

| Target | Responsibility |
|---|---|
| `make install` | Creates or validates `.venv`, installs editable framework and dev dependencies, pre-commit hooks and Playwright browsers |
| `make up` | Starts WordPress/MySQL Compose infrastructure |
| `make setup` | Provisions WordPress, WooCommerce, plugins, credentials and deterministic seed data |

Then use either Make or direct pytest:

```bash
make test
```

Make invokes the project interpreter; manual activation is not needed for Make targets. For direct pytest commands, activate the checkout's own environment:

```bash
# Windows Git Bash
source .venv/Scripts/activate

# Linux / macOS / WSL (a venv created in that OS)
# source .venv/bin/activate

API_ENV=test pytest -m "orders and smoke" -n 2
```

In PowerShell:

```powershell
$env:API_ENV = "test"
.\.venv\Scripts\python.exe -m pytest -m "orders and smoke" -n 2
Remove-Item Env:API_ENV
```

The following Bash examples use `pytest` from the active checkout's `.venv`. For host integration tests, select `API_ENV=test` explicitly or ensure the current configuration already selects that profile.

### Option B — Prepare and execute the full suite in one command

```bash
make run
```

`make run` orchestrates host environment setup, Docker startup, application provisioning, seed data and test execution. It uses the host-based Docker profile, not the Docker test-runner container. It is not necessary to repeat the bootstrap before every test run.

### Daily development

```bash
# Full suite against the already prepared environment
make test

# Selected tests (host pytest)
API_ENV=test pytest tests/orders/api -m smoke -v
API_ENV=test pytest -m customers -n auto
```

Use the IDE's interpreter from this checkout. Because the framework is installed in editable mode, normal Python source changes are picked up without rebuilding an image. If dependencies change, refresh the local installation with `make install`.

`make test-ci` runs a local full suite with clean Allure results. It neither provisions the application nor triggers GitHub Actions nor automatically reproduces the PR marker selections.

After the final run, when the test database can be discarded:

```bash
make down
```

`make down` removes the selected stack's containers, network and MySQL volume according to the documented lifecycle. WordPress files and host reports may remain. Do not use it as a pause command if you need to retain database records.

## 3. Dockerized test execution

Here pytest runs **inside a test-runner container**, not on the host. Docker runs the application and database separately. A host `.venv` is not needed to run pytest inside Docker.

### Managed vs reuse

| | Managed (default) | Reuse |
|---|---|---|
| Before the run | Selected stack must not already have containers | Selected stack must be running and provisioned |
| Provisioning | Make starts and provisions its own stack | Developer prepares the stack once |
| Test command | `make test-docker` | `make test-docker DOCKER_INFRA=reuse` |
| After normal completion/failure | Restores the site URLs, then removes the owned stack and database volume. A pending URL recovery keeps the stack available. | Restores site URLs and leaves app/database running |
| Best use | Disposable validation | Repeated testing and debugging |
| Reports | Host artifacts survive | Host artifacts survive |

### Build the Docker runner

The Dockerfile copies source into the image. An existing image does not automatically see edits to host tests or framework code.

- **Default stack:** explicitly build the runner before the first run and after changes to its inputs:

  ```bash
  docker build -f docker/qa/Dockerfile -t ecommerceapi-test-runner .
  ```

- **Named stack:** configure the checkout's stack, then use `make test-docker`. The named runner builds from its own checkout, as documented in the [Git Worktree Guide](../contributing/README_GIT_WORKTREE_GUIDE.md). Do not manually use a shared mutable image tag for two concurrent branches.

Named stacks build before each Docker test run and execute the resulting image by ID. Both modes mount the checkout’s reports and test artifacts on the host.

### Managed: one disposable run

```bash
# Full suite
make test-docker

# Orders smoke selection
make test-docker PYTEST_ARGS='-m "orders and smoke" -n auto'

# Directory and marker together
make test-docker PYTEST_ARGS='tests/orders/api -m regression -n 2'
```

Run these as alternatives, not prerequisites for each other. Each managed run provisions its own selected stack and attempts teardown after execution. It refuses to take over a project with existing containers, including stopped containers; use reuse if you intentionally want to test that site.

### Reuse: provision once, run many times

```bash
# Only if the selected stack is not already prepared
make up && make setup

# Full suite
make test-docker DOCKER_INFRA=reuse

# Focused reruns
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='-m customers -n 2'
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='tests/orders/api -m smoke -v'

# When finished and the database can be discarded
make down
```

Both modes use `PYTEST_ARGS` to pass normal pytest options. Use outer single quotes in Git Bash so that inner marker-expression double quotes reach pytest together. A Docker profile uses internal service names; `localhost` inside the runner refers to the runner itself.

**Reuse preserves infrastructure, not all test-created records.** Fixture cleanup still deletes registered resources. Ordinary failures still allow teardown; a forced kill or host failure can leave a stale lock, leftover data or temporarily changed WordPress URLs. Consult the [interrupted-run instructions](../ci/README_DOCKER_INFRASTRUCTURE.md#recover-an-interrupted-docker-run) before running `make recover-urls`.

## 4. Existing WAMP installation

Use this only when an existing non-Docker WordPress/WooCommerce site is intentionally configured as a test environment. WAMP supports REST tests only in this framework; do not select GraphQL or Playwright UI suites against it.

```bash
# Host environment (make install, or manual editable installation)
python -m pip install -e './EcommerceAPI[dev]'

# First time only: create the external profile and fill in its settings
cp -n .env.wamp.example .env.wamp
```

Do not overwrite an existing profile. Fill in the credentials and DB connection in the ignored `.env.wamp` file and confirm that the configured local REST endpoint points to your WAMP site. Then:

```bash
API_ENV=local pytest tests/orders/api -m orders -n 2
API_ENV=local pytest tests/customers/api -m smoke -v
```

PowerShell:

```powershell
$env:API_ENV = "local"
.\.venv\Scripts\python.exe -m pytest tests/orders/api -m orders -n 2
Remove-Item Env:API_ENV
```

No local Compose startup or teardown is required. Never point mutable tests at a production site. The same test-data cleanup rules apply to registered resources in the external test environment.

## 5. Select tests with pytest

### Paths, markers and test IDs

| Selector | What it does | Example |
|---|---|---|
| No selector | Collects the full configured suite | `pytest` |
| Directory | Restricts collection to a folder | `pytest tests/orders/api` |
| File | Collects tests in one file | `pytest tests/coupons/api/test_get_coupon.py` |
| Node ID | Selects one test or a parameterized case | `pytest tests/coupons/api/test_get_coupon.py::test_get_coupon_by_id_matches_db` |
| `-m` | Filters collected items by registered markers | `pytest -m "orders and smoke"` |
| `-k` | Filters by name/keyword expression | `pytest -k "coupon and not invalid"` |
| `--collect-only` | Previews collection without executing test bodies | `pytest tests/orders -m smoke --collect-only -q` |

Paths and markers combine: `pytest tests/orders/api -m smoke` means collect in that directory and run only items marked `smoke`. Use `--collect-only` to find exact node IDs, including parameterized case suffixes. Collection still loads pytest plugins and configuration.

### Marker reference

The following are documented markers. [`pytest.ini`](../../pytest.ini) and `pytest --markers` are authoritative for the exact registered list on your branch. Strict marker checking is enabled. Domain markers are inferred from test paths; do not add them manually. Markers can overlap; not every combination necessarily has tests.

| Dimension | Markers | Purpose |
|---|---|---|
| Business domain | `customers`, `products`, `orders`, `coupons` | Entity ownership/selection |
| Shared scope | `shared` | Shared framework selection |
| Test type | `unit`, `integration`, `contract`, `ui`, `performance` | What the test exercises |
| Execution lane / tier | `smoke`, `sanity`, `regression`, `preflight`, `pr` | Select test sets for particular feedback purposes |
| Scenario traits | `negative`, `bulk`, `e2e`, `security`, `graphql` | Additional scenario/protocol classification |

```bash
pytest --markers
pytest --collect-only -q
```

| Expression | Meaning |
|---|---|
| `customers` | All collected items carrying the Customers marker |
| `orders and smoke` | Orders smoke tests only |
| `customers or products` | Either domain |
| `regression and not ui` | Regression excluding UI-marked tests |
| `(orders or coupons) and integration` | Integration in either domain |
| `integration and pr and not smoke` | Curated PR integration selection excluding smoke |

`pr` is an opt-in execution label, not a test type or a branch-protection rule. It only affects workflows whose filter includes it. `regression` is not synonymous with the entire test suite: it selects regression-marked items only. There is no need to invent a `rest` marker: use the API directory when restricting a domain to REST.

### Common selection commands

Run against the provisioned Docker host profile unless the selected suite is isolated:

```bash
# All four business domains, separately
pytest -m customers -n auto
pytest -m products -n auto
pytest -m orders -n auto
pytest -m coupons -n auto

# Suites across applicable domains
pytest -m smoke -n auto
pytest -m sanity -n 2
pytest -m integration -n auto
pytest -m regression -n auto
pytest -m "orders and negative" -v
pytest -m "products and bulk" --collect-only -q

# Framework/shared selection
pytest tests/shared -v
```

A zero-item selection may be legitimate for an unsupported marker combination; preview it before assuming a suite exists. Required CI lanes fail if their required selection is empty.

### Same selection, different runner

| Host Python | Dockerized pytest |
|---|---|
| `pytest -m customers -n 2` | `make test-docker PYTEST_ARGS='-m customers -n 2'` |
| `pytest tests/orders/api -m smoke -v` | `make test-docker PYTEST_ARGS='tests/orders/api -m smoke -v'` |
| `pytest -m "products and graphql" -v` | `make test-docker PYTEST_ARGS='-m "products and graphql" -v'` |
| `pytest -m regression -n 2` | `make test-docker PYTEST_ARGS='-m regression -n 2'` |

Add `DOCKER_INFRA=reuse` to the Docker commands only when the intended stack is prepared and running.

### Useful pytest options

| Option | Purpose |
|---|---|
| `-v` / `-vv` | More detail per test |
| `-q` | Less console output |
| `-x` / `--maxfail=3` | Stop at the first failure / after three failures |
| `-n 2` | Two pytest-xdist workers |
| `-n auto` | Available physical CPU cores with the installed xdist/psutil setup |
| `-n 0` | Disable xdist for sequential debugging |
| `--lf` | Rerun previous failures from the pytest cache, if available |
| `--durations=10` | Display ten slowest test phases |
| `--collect-only -q` | Preview test selection |
| `--trace-config` | Inspect loaded pytest configuration/plugins |
| `--markers` | List registered markers |

For a debugger, run one test with `-n 0 -vv`. Do not assume a pytest cache survives a disposable Docker runner.

## 6. Run API, GraphQL, UI and shared suites

### REST and GraphQL

```bash
pytest tests/customers/api -n 2
pytest tests/orders/api -m integration -n 2
pytest tests/products/graphql -v
pytest -m "products and graphql" -v
pytest tests/shared/contracts/rest -v
pytest tests/shared/contracts/graphql -v
pytest -m contract -v
```

GraphQL entity tests live under their domain, not a separate top-level domain. Shared contracts are framework-level. REST contracts call the live API; contract tests are not isolated unit tests. Use Docker/CI for GraphQL.

### Unit, preflight and security

```bash
# No WooCommerce, DB or network needed for the isolated unit suite
pytest tests/shared/unit_tests -m unit -v

# Preflight checks (supply required environment/profile configuration)
pytest -m preflight -v

# Both fast checks sequentially
pytest tests/shared/unit_tests -m unit -v && pytest -m preflight -v

# Security suite (appropriate provisioned test environment)
pytest tests/shared/security -m security -v
```

### Playwright UI

Prepare the application and seed data and install browsers with `make install` plus `make up && make setup` for host execution. Then:

```bash
pytest -m ui --browser chromium
pytest -m ui --browser firefox
pytest -m ui --browser webkit

# Interactive debugging on the host
pytest -m ui --browser chromium --headed -n 0 -v

# Save traces for failures
pytest -m ui --browser chromium --tracing retain-on-failure --output test-results -n 2
```

Docker execution uses the browsers packaged in the runner image. For example:

```bash
make test-docker PYTEST_ARGS='-m ui --browser chromium -n 2'
```

Use headless execution in the standard Docker/CI environment. Headed mode is intended for host debugging unless graphical display forwarding is explicitly configured. See the [UI Testing Guide](../development/README_UI_TESTING_GUIDE.md) and [Allure Guide](../ci/README_ALLURE.md) for browser prerequisites, traces and artifacts.

### Performance

```bash
pytest -m performance -n 0
pytest tests/orders/performance -m performance -n 0
PERF_ITERATIONS=40 pytest -m performance -n 0
pytest -m performance --perf-iterations=40 -n 0
```

These are sequential API response-time benchmarks within each test, not load or throughput tests. The documented suite uses three excluded warm-ups and 30 measured requests by default. Override the measured count intentionally. Run performance tests on controlled, preferably dedicated resources; simultaneous suites on the same host can distort latency even with separate databases.

## 7. Parallel execution and Git worktrees

### Understand the two kinds of parallelism

| Mechanism | What it isolates or controls |
|---|---|
| Git worktree | Checked-out source files for a branch |
| Independent `.venv` | Python packages and editable installation |
| Docker runner | Test-runtime dependencies and packaged source |
| Named Compose stack | Application, database, network and infrastructure identity |
| pytest-xdist | Workers within one pytest session |
| Execution lock | Prevents conflicting sessions/lifecycle commands targeting the same protected environment |

A worktree and `.venv` do not isolate application data. A Docker runner sharing the same application/database does not make concurrent independent sessions safe. Use an independent environment for each concurrent integration run. For full details, see the [Git Worktree Guide](../contributing/README_GIT_WORKTREE_GUIDE.md).

### Two simultaneous checkouts

Create separate worktrees/checkouts following the Git Worktree Guide. Named stacks require Docker Compose 2.24.4+ and publish only on IPv4 loopback. On fresh checkouts, choose a unique stack ID and free host ports **before** creating `.env` or `wp-data/`. If A already owns the default stack, leave its configuration alone; configure only B with distinct free ports. Never reconfigure an active stack just to resolve a conflict.

| | Checkout A (fresh) | Checkout B (fresh) |
|---|---|---|
| Configuration | `make configure-stack STACK_ID=qa-a WP_PORT=8082 MYSQL_HOST_PORT=3308` | `make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307` |
| Host WordPress | `http://localhost:8082` | `http://localhost:8081` |
| Host MySQL | `127.0.0.1:3308` | `127.0.0.1:3307` |
| Inside each runner | `wordpress` / `db:3306` | `wordpress` / `db:3306` |

For host development, run `make install` independently in each checkout. Never copy or share a mutable `.venv`; editable installations must point to the checkout being tested. Docker-only execution needs no host `.venv`.

**Terminal A — from checkout A's root:**

```bash
# Fresh checkout only; skip configuration if A already owns the default stack.
make configure-stack STACK_ID=qa-a WP_PORT=8082 MYSQL_HOST_PORT=3308
make test-docker PYTEST_ARGS='-m regression -n 2'
```

**Terminal B — from checkout B's root:**

```bash
make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307
make test-docker PYTEST_ARGS='-m regression -n 2'
```

Execute the test commands simultaneously after configuration. If A is already running, use reuse mode in A or deliberately stop its own stack before using managed mode. The configuration commands are one-time setup for fresh checkouts, not something to repeat for each run. Use `-n 2` initially to avoid overloading a shared host.

For repeated runs, use this sequence independently in **each** configured checkout:

```bash
make up && make setup
make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='tests/orders/api -m smoke -n 2'
# Repeat the selected test command as needed.
make down
```

Alternatively, prepare each stack, install its own `.venv`, and run host pytest from its own checkout with `API_ENV=test`. Direct host pytest and Make share the Compose project lock. Host tests validate the checkout and published WordPress and MySQL endpoints before live tests run. Git Bash and native Windows Python share a lock directory. Linux processes coordinate through the same /tmp directory. Use one OS environment per stack when working with Windows and WSL.

```mermaid
flowchart TD
    A[Checkout A] --> RA[Runner A / 2 workers]
    B[Checkout B] --> RB[Runner B / 2 workers]
    A --> LA[Environment lock A]
    B --> LB[Environment lock B]
    LA -. protects .-> RA
    LB -. protects .-> RB
    RA --> WA[qa-a WordPress: 8082]
    RB --> WB[qa-b WordPress: 8081]
    WA --> DA[(MySQL A: 3308 host)]
    WB --> DB[(MySQL B: 3307 host)]
    RA --> OA[Reports A]
    RB --> OB[Reports B]
```

Do not run `docker system prune`, global volume removal or broad container deletion to stop one environment. Use the selected checkout's documented Make lifecycle and verify the identity before teardown. For architecture and exact recovery details, consult the [Docker Infrastructure Guide](../ci/README_DOCKER_INFRASTRUCTURE.md).

## 8. GitHub Actions and PR validation

GitHub-hosted pytest runs directly on the CI runner, with its own provisioned Compose application for jobs that require it. CI is not the custom Docker test-runner image. Isolated unit jobs do not need the application.

### Manual Entity Tests — run one team's suite remotely

1. Open the repository → **Actions → Manual Entity Tests → Run workflow**.
2. Select the branch, entity (`customers`, `products`, `orders`, `coupons`, `all`) and suite (`smoke`, `integration`, `regression`, `performance`).
3. Start the workflow and open the new run. Each selected entity has an independent test job and report. Selecting `all` does not mean every pytest test; it means the chosen suite for every registered entity.

GitHub CLI (authenticated, with appropriate access; the workflow must exist on the default branch):

```bash
gh workflow run manual-entity-tests.yml -f entity=orders -f suite=regression
gh workflow run manual-entity-tests.yml -f entity=all -f suite=smoke
```

Optional explicit branch: add `--ref <branch>` with the actual branch name. Shared Contract, Security, Preflight and UI have their own workflows; they are not suite choices in Manual Entity Tests.

### Pull-request selections

Open/update a PR targeting `main` to trigger the configured workflows. These commands reproduce static checks and pytest selections locally. CI also manages matrices, credentials, artifacts and the gate. Prepare the required local environment before running application-dependent lanes.

| Lane | Local command | PR gate |
|---|---|---|
| Static checks | `python .github/scripts/ci/ci_static_checks.py` (can reformat files) | Mandatory |
| Unit | `pytest tests/shared -m "unit and pr" -v` | Mandatory |
| Preflight | `pytest tests/shared -m "preflight and pr" -v` | Mandatory |
| Entity Smoke (example Orders) | `pytest tests/orders -m "smoke and pr" -n 2` | Mandatory for each selected entity |
| Shared Smoke | `pytest tests/shared -m "smoke and pr" -v` | Mandatory, shared |
| Curated Integration (example Orders) | `pytest tests/orders -m "integration and pr and not smoke" -n 2` | Mandatory for each selected entity |
| Shared Contract | `pytest tests/shared -m "contract and pr" -v` | Mandatory, shared |
| Full Contract workflow | `pytest tests/shared -m contract -v` | Informational |
| UI (trusted PRs) | `pytest -m "ui and pr" --browser chromium` | Informational |

Every PR requires static checks, Unit, offline Preflight, Shared Smoke and focused shared Contract. Changes to Customers, Products or Coupons also select Orders. Shared or unknown paths select all entities. Recognized documentation alone skips both entity matrices. To preview the selection locally after fetching both PR commits, run `python .github/scripts/ci/pr_impact.py <base-commit-sha> <head-commit-sha>` from the repository root with the project environment active. Use full commit SHAs.

The **PR Quality Gate** checks that each required test job executed successfully. Its summary identifies intentionally unselected entities. [PR change-impact selection](../ci/README_CI_ARCHITECTURE.md#pr-change-impact-selection)

```mermaid
flowchart TD
    P[Pull request targeting main] --> F[Static checks + Unit + offline Preflight]
    P --> A[PR change impact]
    A --> S[Selected entity Smoke]
    F --> S
    F --> SS[Shared Smoke]
    S --> I[Selected curated Integration]
    SS --> I
    SS --> K[Shared Contract subset]
    A --> G[PR Quality Gate]
    F --> G
    S --> G
    SS --> G
    I --> G
    K --> G
    G --> M[GitHub evaluates merge requirements]
    P --> R[Required human reviews, when enabled]
    R --> M
```

Each live job starts a temporary stack and checks readiness before pytest.
The full Contract and eligible UI workflows run independently of this gate.

Dedicated operational workflows run on configured push, schedule or manual triggers. See [CI Architecture](../ci/README_CI_ARCHITECTURE.md) for exact triggers and the full matrix, and [GitHub Production Settings](../ci/README_GITHUB_PRODUCTION_SETTINGS.md) for enterprise review and merge enforcement.

## 9. Reports, cleanup and troubleshooting

### Where are the results?

| Execution | Evidence |
|---|---|
| Local host and Docker | `reports/allure-results/`, `reports/logs/`, UI artifacts in `test-results/` or an explicitly configured output directory |
| Pull Request Validation | Actions **Summary** for impact and the gate, plus job links to uploaded results and reports |
| Manual Entity Tests | Actions run artifacts, e.g. `report-orders-regression`, raw Allure results, JUnit and structured logs |
| Operational CI suites | Configured artifacts and supported published reports on the QA Portal |

In Actions, open a test job's **Test execution** summary for the environment,
trigger, requested suite, pytest result and counts. Use the PR Quality Gate
summary to see which suites were required and how they concluded.

| What you see | How to read it |
|---|---|
| Intentionally unselected entity | PR impact analysis left this entity out of the matrix. |
| Skipped test | Pytest collected the test and recorded a skip. Module-level collection skips appear separately. |
| No eligible tests | Pytest started and found no matching tests. Required jobs treat this as a failure. |
| Failed | Pytest reported a failure. The reported counts cover the records written before pytest stopped. |
| Incomplete, cancelled, or not started | Setup, collection, or execution stopped early. Check the job log for the cause and use any available results as partial evidence. |

With the Allure CLI installed on the host:

```bash
allure serve reports/allure-results
# Or generate a reusable HTML report
allure generate reports/allure-results -o reports/allure-report --clean
allure open reports/allure-report
```

The Docker runner persists raw results on the host; do not assume the image contains the Allure CLI. Archive important evidence before subsequent runs rotate logs or clear Allure results. Do not publish sensitive credentials, payloads or browser traces.

To view a downloaded manual CI HTML report, extract the complete ZIP (example filename):

```bash
python -m zipfile -e report-orders-regression.zip report-orders-regression
cd report-orders-regression
python -m http.server 8000 --bind 127.0.0.1
```

Open `http://127.0.0.1:8000/` in your browser. Stop the server with Ctrl+C. If port 8000 is occupied, choose a free port. Manual reports remain Actions artifacts, separate from the QA Portal and its history. See [manual CI report instructions](../ci/README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand) and [Allure Reporting](../ci/README_ALLURE.md).

### Test-data cleanup vs infrastructure teardown

Test fixtures track explicitly registered mutable resources and attempt cleanup even after ordinary failures. Look for API/UI cleanup banners and the aggregated **SESSION CLEANUP SUMMARY**. Review registered, deleted, missing, failed and skipped counts separately. A passing suite is not proof of complete data cleanup; unregistered records are outside the totals, and missing worker reports may produce partial totals.

GitHub Actions also shows these counts under **Test-data cleanup** for jobs
that report fixture activity. Missing worker reports make the totals partial.
An absent cleanup section means no cleanup data was reported for that job.

Infrastructure teardown is separate. Managed mode removes its owned stack after URL restoration; an unresolved recovery record keeps it available. Reuse mode preserves it until explicit teardown. Save evidence before removing a database that you need to inspect. See [test cleanup coverage](../../tests/README.md#when-test-records-are-deleted) and [Test Data Architecture](../development/README_TEST_DATA_ARCHITECTURE.md).

### Troubleshooting

| Symptom | First action |
|---|---|
| Zero tests collected | Check the path and `pytest --markers`; preview with `--collect-only -q` |
| Wrong Python or wrong source checkout | Activate the checkout's `.venv`; run `python -m pip show ecommerceapi` and inspect the editable project location |
| Connection refused | Verify the selected profile, correct stack, published port and completed provisioning |
| REST authentication error | Verify credentials belong to the selected test site; do not copy credentials from another stack |
| Docker runner executes old source | Check runner build context/image identity; rebuild as required by the actual workflow |
| Port already allocated | Verify running stacks and choose free ports for a fresh named checkout; do not stop an unrelated stack |
| Lock contention | Wait for the active run to finish or use a distinct isolated environment; do not delete an active lock |
| Interrupted execution | Follow [Recover an interrupted Docker run](../ci/README_DOCKER_INFRASTRUCTURE.md#recover-an-interrupted-docker-run) to verify the checkout, owners and network before restoring both site URLs |
| Slow or flaky concurrent runs | Reduce workers, check CPU/memory/disk, and isolate performance testing |
| Missing Allure HTML | Verify raw results exist and the host Allure CLI is installed |

## 10. Makefile command reference

Run from the intended repository/worktree root. The [Makefile](../../Makefile) defines the targets and their overrides.

| Command | Installs host dependencies | Provisions application | Runs tests | Lifecycle |
|---|---|---|---|---|
| `make install` | Yes | No | No | Leaves `.venv` ready |
| `make up` | No | Starts infrastructure only | No | Leaves stack running |
| `make setup` | No host test install | Yes | No | Leaves provisioned stack running |
| `make run` | Yes | Yes | Full suite | Host-based bootstrap, leaves stack available |
| `make test` | Uses existing environment | No | Full suite | Uses configured profile |
| `make test-ci` | Uses existing environment | No | Local full suite, clean Allure results | Not a remote CI run |
| `make test-docker` | No host `.venv` | Yes (managed) | Full or `PYTEST_ARGS` selection | Attempts owned stack teardown |
| `make test-docker DOCKER_INFRA=reuse` | No host `.venv` | No; requires ready stack | Full or `PYTEST_ARGS` selection | Keeps application running |
| `make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307` | No | No | No | Configure fresh checkout once |
| `make guard-test-lock` | No | No | No | Checks whether the selected project is busy |
| `make recover-urls` | No | No | No | Restores and verifies both saved WordPress URLs on the original stack |
| `make down` | No | No | No | Removes selected services, network and database volume |
| `make clean` | No | No | No | Destructive reset of selected local application data; verify ownership first |

**Keep documentation maintainable:** this guide owns execution recipes and selector examples; the landing README owns the quick start, the Test Suite README owns test organization and marker policy, the Docker guide owns infrastructure lifecycle and recovery, and the CI guide owns workflow behavior. Update this guide whenever execution commands, supported profiles or marker selection policies change.

### Related documentation

- [Developer Onboarding](README_QA_DEVELOPER_ONBOARDING.md) — prerequisites, IDE and first contribution.
- [Test Suite README](../../tests/README.md) — test layout, marker policy and cleanup counts.
- [Git Worktree Guide](../contributing/README_GIT_WORKTREE_GUIDE.md) — branch/worktree lifecycle and environment isolation.
- [Docker Infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md) — orchestration, lifecycle and recovery.
- [CI Architecture](../ci/README_CI_ARCHITECTURE.md) — triggers, matrices, required checks and reporting.
- [Environment & CI](../ci/README_ENV_AND_CI.md) — profiles and CI configuration.
- [Test Development Guide](../development/README_TEST_DEVELOPMENT_GUIDE.md) — conventions for developing tests.
