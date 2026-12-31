# 🐳 Docker Infrastructure — TestingWoocommerceAPI

This document describes the Docker layer of the [TestingWoocommerceAPI](https://github.com/Kwakic/TestingWoocommerceAPI) framework: what it spins up, how it's orchestrated, and the commands you'll actually use day to day.

> Framework docs live in `docs/` (CI/Allure guide, environment config guide). This file covers **infra only** — Docker, Compose, and the bootstrap process.

---

## 🏛️ Architecture Diagram
```
                Developer
                    │
                    ▼
               make run
                    │
        ┌───────────┴───────────┐
        │                       │
        ▼                       ▼
  ensure-env              docker compose up
(create .env if needed)        │
        │                      ▼
        │              WordPress + MySQL
        │                      │
        └──────────────┬───────┘
                       ▼
                scripts/infrastructure/setup.sh
                       │
        ┌──────────────┼─────────────────┐
        │              │                 │
        ▼              ▼                 ▼
 Install WP     Install WooCommerce   Generate API Keys
                       │
                       ▼
          write_env_credentials.sh
                       │
          updates generated REST / GraphQL credentials
                       │
                       ▼
           Seed deterministic UI/E2E data
                       │
                       ├── baseline products
                       └── repository-local image fixtures
                       │
                       ▼
                pip install -e "./EcommerceAPI[dev]"
                       │
                       ▼
                Playwright browsers
                       │
                       ▼
                    pytest
```

Local runs and GitHub Actions use the same Compose service design, but separate running instances.

Ordinary local and CI pytest stacks execute the same `scripts/infrastructure/setup.sh` bootstrap, so WooCommerce
checkout configuration and local test-only WordPress policies are applied
consistently in local development and CI.

Running tests against the same Dockerized services
helps ensure consistency between local development
and CI execution.

---

### 🗺️ The big picture

```text
                        TESTINGWOOCOMMERCEAPI
                                  │
              ┌───────────────────┴──────────────────┐
              │                                      │
          API TESTING                             UI TESTING
              │                                      │
       Entity / Shared                        Playwright
              │                                      │
       GitHub matrix                         Browser selection
              │                                      │
              │                         ┌────────────┴────────────┐
              │                         │                         │
              │                       PR                    main/manual
              │                         │                         │
              │                     Chromium              Chromium + Firefox
              │                                             + WebKit
              │
              └──────────────────┬───────────────────────────┘
                                 │
                           reusable-test-runner
                                 │
                         Docker WooCommerce
                                 │
                          Allure / JUnit / Logs

```

---

## 1. What this infra provides

The stack gives you a disposable, reproducible WordPress/WooCommerce instance to run API + DB tests against. Docker Compose defines exactly three services; WooCommerce is a plugin in `wordpress`, not a separate container:

| Service  | Role                                    |
|----------|------------------------------------------|
| `db`     | MySQL — backing database for WordPress   |
| `wordpress` | WordPress + WooCommerce plugin, exposed on `http://localhost:8080` by default (named stacks use their configured host port) |
| `wpcli`  | WP-CLI — runs one-off commands (install WP, install/activate WooCommerce, generate API keys) |

This is orchestrated by `docker-compose.wp.yml` at the repo root, and bootstrapped by `scripts/infrastructure/setup.sh`.

### Test-only WordPress policies

`setup.sh` provisions application settings required by UI tests rather than
making each test change the environment. Alongside checkout configuration, it
creates a must-use plugin in `wp-content/mu-plugins/` that disables WordPress's
15-second comment flood limit only when `WP_ENVIRONMENT_TYPE=local`.

This lets parallel review-submission tests run from the shared localhost source
IP without receiving HTTP 429. The plugin is recreated on each bootstrap and
does not relax comment protection in non-local environments.

### 🌐 GraphQL uses the same Docker environment

GraphQL does not introduce a separate container, database, or Docker network.

The GraphQL endpoint is served by the existing WordPress application:

```text
WordPress container
       │
       ├── WooCommerce REST API
       │
       └── WPGraphQL
             ↓
          /graphql
```

Authenticated GraphQL mutations use the WordPress Application Password
provisioned during bootstrap. The Docker infrastructure is therefore shared
by both REST and GraphQL tests.

---
## 🐳 Why Docker?

The framework intentionally runs against a real
WooCommerce installation rather than mocked services.

Benefits:

*  reproducible environments
*  isolated test execution
*  realistic API behaviour
*  database validation
*  identical CI execution

---

## 2. Files involved

### Docker ownership and build contexts

| Maintainer | Path | Responsibility |
|---|---|---|
| DEV | [docker/dev/application](../../docker/dev/application/) | Lock, verify and package the public WooCommerce distribution. Only this directory goes into the application build context. |
| QA/SDET | [docker/qa/Dockerfile](../../docker/qa/Dockerfile) | Package the optional Python test runner. The final dot in the build command keeps the repository root as its context and uses the root `.dockerignore`. |
| Shared (DEV, QA and DevOps) | [docker/shared](../../docker/shared/) | Own the single service definitions and the overlay for an already packaged application. Review changes for both local and CI consumers. |
| DevOps | `docker/devops/environments/<environment>/` and deployment automation | Own environment-specific differences, credentials at runtime, provisioning and cleanup. Add an overlay only when a real difference exists. |

These are review responsibilities. Entity ownership and generated CODEOWNERS
continue to come from the framework's existing metadata.

From the repository root in Git Bash, the two independent builds are:

```bash
docker build --platform linux/amd64 -t wc-local:check docker/dev/application
docker build -f docker/qa/Dockerfile -t ecommerceapi-test-runner .
docker compose -f docker-compose.wp.yml config --quiet
```

Find the built runner in **Docker Desktop → Images**. The default stack
uses `ecommerceapi-test-runner:latest`. Named stacks build
`ecommerceapi-test-runner:<compose-project-name>` and run the resulting
image by ID. The [offline packaging check](#verify-the-qa-runner-without-a-stack)
uses a separate tag so it leaves the default runner intact.

The root Compose file delegates each service with `extends`. This preserves
the default project name, checkout-specific overrides and existing commands.
The shared services resolve `../../wp-data` relative to their file. The
packaged application overlay replaces both checkout mounts with one fresh
project volume. Keep the root file first when combining Compose files.
The optional observability stack has its own lifecycle and entry point.

```
docker-compose.wp.yml    → loads db / wordpress / wpcli from docker/shared/compose.wp.yml
docker/qa/Dockerfile     → builds the optional QA test-runner image
                            (Python, pytest, HTTPX, Playwright and framework)
docker/dev/application/      → independent application packaging context
  Dockerfile             → builds the packaged WordPress/WooCommerce image
  versions.env           → pinned component versions and checksums
  package.sh             → downloads, verifies and packages plugins
  .dockerignore          → restricts application build inputs
docker/shared/compose.application.yml → isolated packaged-application overlay
docker/devops/environments/staging/compose.yml → Staging-only differences
scripts/staging/deploy.py      → deploys, verifies and attempts cleanup of temporary Staging
scripts/infrastructure/verify_application.py → shared packaged shop lifecycle and checks
scripts/infrastructure/setup.sh         → waits for containers, fixes permissions,
                            installs WordPress + WooCommerce, generates
                            API keys, generates WooCommerce credentials.
write_env_credentials.sh → merges generated Docker REST and GraphQL credentials into `.env` only

Makefile                 → orchestrates the whole flow behind `make run`
.env.example             → template for required environment variables
.env.wamp.example        → template for the existing external WAMP profile
.dockerignore            → excludes files from the build context when
                            the Dockerfile image is built
```

**Important distinction:** the project has two independent Dockerfiles.
The QA Dockerfile packages the optional QA runner (`API_ENV=docker`);
ordinary GitHub Actions pytest jobs run directly on the hosted runner instead.
The new `docker/dev/application/Dockerfile` packages the application under test.
MySQL remains a separate service, not part of either image.

### Application infrastructure paths

| Path | Application source | Provisioning |
|---|---|---|
| Ordinary local and CI pytest | Official WordPress image | Base Compose + `scripts/infrastructure/setup.sh` installs/configures plugins and test credentials. |
| Application image verification (PR / CD Phase 1) | Custom packaged WooCommerce image | The [readiness verifier](../../scripts/infrastructure/README.md#packaged-application-readiness) combines base Compose and `docker/shared/compose.application.yml` to initialize a fresh store and activate already packaged components. |
| Temporary Staging (CD Phase 2A) | Verified candidate pulled from GHCR by immutable digest | Shared base and packaged-application overlay + `docker/devops/environments/staging/compose.yml` + `scripts/staging/deploy.py`; fresh database, disposable WordPress storage, temporary credentials and random loopback ports. |

The application verification path deliberately avoids the ordinary `wp-data`
bind mount: an old WordPress directory could hide the files in the newly built
image. It uses project-owned storage, a separate database and temporary
credentials. It attempts cleanup even if verification fails.

```mermaid
flowchart LR
    A[QA Dockerfile] --> B[Optional QA runner image]
    C[Application Dockerfile] --> D[WooCommerce application image]
    D --> E[Base Compose plus verification overlay]
    E --> F[Isolated application and database]
    F --> G[Readiness and integrity verification]
```

Phase 2A now deploys the exact published application digest to temporary
Staging. The Staging stack is isolated and teardown is attempted after
verification or ordinary failure; it is not the ordinary local
test stack. Staging release suites and Production promotion are future work.
Neither the QA runner nor the test database is packaged into the application
image. See the [Staging deployment guide](README_CONTINUOUS_DELIVERY.md#phase-2a-deployment-foundation)
for local rehearsal and remote acceptance, and the
[Application image job](README_CI_ARCHITECTURE.md#what-is-application-image)
and the [Continuous Delivery Guide](README_CONTINUOUS_DELIVERY.md) for registry
publication and inspection.

---

## 3. </> One-command bootstrap

```bash
git clone https://github.com/Kwakic/TestingWoocommerceAPI.git
cd TestingWoocommerceAPI
make run
```

`make run` chains together:


```text
Makefile
   ↓
docker compose up -d
   ↓
scripts/infrastructure/setup.sh
   │
   ├── WordPress + WooCommerce
   ├── Cash on Delivery
   ├── customer registration
   ├── checkout shipping destination
   ├── REST / GraphQL
   └── API credentials
   ↓
write_env_credentials.sh
   ↓
seed_test_products.sh
   ↓
seed_test_users.sh
   ↓
pip install -e "./EcommerceAPI[dev]"
   ↓
Playwright browser installation
   ↓
pre-commit Git hook installation
   ↓
pytest
```

Nothing needs to be run manually — no separate `docker compose up`, no manual WordPress install screen, no manually generated API keys.

`make run` orchestrates the complete local setup, including infrastructure startup,
environment bootstrap, framework installation, Playwright browser installation,
and the repository Git pre-commit hook.

The hook installation is a **local developer setup step**. It does not configure
Git hooks inside GitHub Actions; CI runs its validation directly through the
workflow commands. In the central PR workflow, `ci_static_checks.py` reuses
`.pre-commit-config.yaml` without starting Docker. Unit and offline Preflight
also run without WooCommerce. Each subsequent live job provisions its own
stack and checks readiness. The final `pr_quality_gate.py` evaluates job and
execution-step results after the mandatory jobs; it does not provision or
clean up infrastructure. See [CI static checks](README_CI_ARCHITECTURE.md#how-ci_static_checkspy-works)
and [the PR gate](README_CI_ARCHITECTURE.md#how-pr_quality_gatepy-works) for
script responsibilities.

---

### ⚠️ Running multiple local environments

`make run` is idempotent when used with the same project environment.
You do **not** need to run `make down` before every `make run`.

The default project uses host ports WordPress: `8080` and MySQL: `3306`. Give each additional checkout a named stack and unused ports to run side by side. Follow [Concurrent worktrees on one machine](#concurrent-worktrees-on-one-machine).


---

## 3.5 🔑 Bootstrap responsibilities

The local bootstrap process intentionally separates responsibilities across multiple components.

| Component | Responsibility |
|-----------|----------------|
| Makefile | Orchestrates the complete local workflow and installs the repository Git pre-commit hook. |
| docker-compose.wp.yml | Starts the Docker infrastructure. |
| setup.sh | Installs/configures WordPress and WooCommerce, including the COD payment prerequisite and checkout shipping-destination configuration required by UI tests. |
| write_env_credentials.sh | Updates the generated REST and GraphQL authentication credentials inside `.env`. |
| [scripts/data/seed_test_products.sh](../../scripts/data/seed_test_products.sh) | Creates baseline products, refreshes descriptions and repairs missing images. |
| [scripts/data/seed_test_users.sh](../../scripts/data/seed_test_users.sh) | Creates or updates persistent UI customers and restores Customer A's checkout addresses. |
| EcommerceAPI | Executes the test suite. |

Following the Single Responsibility Principle (SRP), each component owns one specific task. This keeps the bootstrap
process reusable, easier to maintain, and allows the same `setup.sh` script to be used unchanged by both local development and GitHub Actions.

---

### How the components work together

The Docker infrastructure and application bootstrap are separate responsibilities.

**1. `docker-compose.wp.yml` — Defines the environment**

Defines the three services required by the framework:

| Service | Purpose |
|---|---|
| `db` (MySQL) | Database for WordPress and WooCommerce |
| `wordpress` | Runs the WordPress application |
| `wpcli` | Provides command-line tools to install and configure WordPress |

**2. Docker Engine — Creates and runs the containers**

When Docker Compose executes:

```bash
docker compose -f docker-compose.wp.yml up -d
```

It instructs Docker Engine to create and start the containers using their respective images.

At this point, the infrastructure is running, but WordPress and WooCommerce still need to be provisioned.

**3. Install and configure the application**

Make and CI directly invoke the
[bootstrap implementation](../../scripts/infrastructure/setup.sh).
See [infrastructure scripts](../../scripts/infrastructure/README.md)
for the lock, credential stream and recovery responsibilities.

The bootstrap script uses WP-CLI to:

1. Install WordPress.
2. Install and activate WooCommerce.
3. Configure WooCommerce and checkout settings.
4. Install and activate additional plugins, including WPGraphQL.
5. Generate WooCommerce REST API credentials.
6. Provision the WordPress Application Password for authenticated GraphQL operations.

**4. WooCommerce environment ready**

The framework now has a configured WooCommerce instance with REST and GraphQL APIs available for testing.

#### End-to-end flow

```text
docker-compose.wp.yml
Defines the services and their configuration
        |
        v
Docker Compose
Orchestrates the services
        |
        v
Docker Engine
Creates and runs the containers
        |
        v
MySQL + WordPress + WP-CLI
Infrastructure is running
        |
        v
scripts/infrastructure/setup.sh
Installs and configures WordPress + WooCommerce
        |
        v
WooCommerce environment ready
        |
        v
EcommerceAPI / pytest
Executes API, GraphQL and database tests
```

---

## 4. 💫 What happens step by step

### Step 1 — Docker boots the empty environment
```bash
docker compose -f docker-compose.wp.yml up -d
```
On a fresh stack this prepares the Compose services; WP-CLI is used for one-off provisioning commands. At this point:
- ❌ WordPress is not installed yet
- ❌ WooCommerce is not installed
- ❌ No API keys exist

### Step 2 — `scripts/infrastructure/setup.sh` provisions WooCommerce

The setup script is intentionally idempotent and can safely be executed multiple times.

During the bootstrap it:

1. Waits for the infrastructure to become healthy.
2. Installs WordPress (if needed).
3. Ensures WooCommerce is installed and active.
4. Ensures WPGraphQL and WPGraphQL for WooCommerce are installed and active.
5. Configures the checkout shipping destination to use the customer's shipping address.
6. Configures the `Test Shipping` zone for Spain with a deterministic Flat Rate shipping method (`0.00`, no tax).
7. Configures permalinks.
7. Waits for the REST API to become available.
8. Waits for the GraphQL API to become available.
9. Generates fresh WooCommerce REST API credentials.
10. Provisions the WordPress Application Password used by authenticated GraphQL operations.
11. Emits the generated credentials to stdout in a machine-readable format.
12. Delegates `.env` updates to `write_env_credentials.sh`.

This step is **idempotent** — rerunning `make run` skips anything already installed instead of failing or duplicating data.

### Step 3 — Framework installs and tests run
```bash
python -m pip install -e "./EcommerceAPI[dev]"
pytest
```
The framework talks to:
- **REST API** → `http://localhost:8080/wp-json/wc/v3/`
- **GraphQL API** → `http://localhost:8080/graphql`
- **DB** → the `db` MySQL container, for direct state validation

REST and GraphQL use the same WordPress/WooCommerce container; GraphQL does
not require a separate Docker service or network.

---

## 5. Common Docker commands

For normal lifecycle operations, prefer `make up`, `make setup`, `make down`
and the supported runner targets from the owning checkout. Raw Compose
commands bypass the Make ownership, locking and configuration safeguards.
The direct Compose examples below illustrate Docker operations; do not use
them to bypass the safeguards for an active or named stack.

| Purpose | Command |
|---|---|
| Start the stack | `docker compose -f docker-compose.wp.yml up -d` |
| Stop and remove containers + volumes | `docker compose -f docker-compose.wp.yml down -v` |
| List running containers | `docker ps` |
| List all containers (incl. stopped) | `docker ps -a` |
| Show only container IDs (scripting) | `docker ps -q` |
| Show container disk usage | `docker ps -s` |
| Show most recently created container | `docker ps -l` |
| Full, untruncated output | `docker ps --no-trunc` |
| Custom column output | `docker ps --format "{{.Names}}"` |
| Filter by status | `docker ps -f "status=exited"` |

**Output columns** (`docker ps`): `CONTAINER ID`, `IMAGE`, `COMMAND`, `STATUS` (Up / Exited / Paused), `NAMES`.

---

## 6. 🔄 Clean reset

To fully tear down and start fresh:

```bash
make clean
```

The project uses `./wp-data` as a **bind mount** for the WordPress application files. Therefore, `docker compose down -v` removes containers and Docker-managed volumes, but it does **not** remove the repository's `wp-data` directory.

`make clean` performs the complete reset by:

1. stopping and removing the Docker services;
2. removing Docker-managed volumes and orphan containers;
3. deleting the repository's `wp-data` directory.

The next `make run` therefore performs a completely clean WordPress/WooCommerce setup.

### What is retained after `make down`?

`make down` removes the owning stack's containers and MySQL volume. It does
not delete the checkout's `wp-data/`, `reports/` or `test-results/` directories.

| Resource | After `make down` |
|---|---|
| Stack containers and MySQL volume | Removed |
| WooCommerce database records | Removed with the database |
| WordPress files and uploaded files in `wp-data/` | Retained |
| Reports, logs and UI artifacts | Retained |

Keeping WordPress files does **not** preserve the database. If you want to
inspect or reuse the same database, leave the provisioned stack running and
use `DOCKER_INFRA=reuse` for containerized runs. Perform teardown only from
the owning checkout and after active tests have stopped.

---

### UI/E2E data after a clean reset

A clean reset removes the WooCommerce application data used by the UI/E2E
suite.

The next `make run` therefore recreates the deterministic baseline UI/E2E
state required by Playwright before pytest starts:

- baseline products are provisioned by `seed_test_products.sh`;
- Customer A, Customer B, and Customer C are provisioned by
  `seed_test_users.sh`;
- Customer A's baseline billing and shipping address is provisioned by
  `seed_test_users.sh` because checkout tests depend on that saved customer
  state;
- Customer B remains the dedicated address-management customer whose shipping
  address is established by its own UI tests;
- Customer C remains the dedicated mutable profile customer.

This keeps checkout prerequisites in the environment bootstrap instead of
depending on another UI test having created the state first.

Repeated setup reuses products by SKU and customers by username. It updates
existing customers' email, password and display name from the environment,
and restores Customer A's baseline checkout address. Check the
[seed data guide](../../scripts/data/README.md) before reusing a stack.

### 🖼️ Repository-local UI image fixtures

Baseline UI/E2E products use image fixtures committed to the repository:

```text
tests/ui/data/images/
├── ui-seed-album.jpg
├── ui-seed-beanie.jpg
└── ui-seed-hoodie.jpg
```

The product seed script imports these files into WordPress through WP-CLI.

The fixtures are mounted read-only into the WP-CLI container during the import
operation.

This deliberately avoids external image URLs so that:

* clean local environments are reproducible
* CI does not depend on a third-party image host
* baseline product images remain deterministic
* UI/E2E seeding works consistently after make clean

The seed also validates the physical featured-image file, not only the
WordPress thumbnail metadata. If an attachment record exists but its physical
file is missing, `seed_test_products.sh` re-imports the repository fixture.
This allows an existing environment with incomplete upload files to repair its
baseline product images without creating duplicate baseline products.

---

## 7. Do you need to build anything yourself?

| Question | Answer |
|---|---|
| Does `docker compose up` build an image? | Not for the ordinary base stack — it uses official prebuilt images. The separate application verification path uses an already built custom application image. |
| Is the QA Dockerfile required for ordinary local test runs? | No — by default, pytest runs on the host against the Dockerized WordPress instance (`API_ENV=test`). |
| When is `docker/qa/Dockerfile` used? | When running tests inside a container (`API_ENV=docker`). Ordinary GitHub Actions pytest runs directly on the hosted runner. |
| When is `docker/dev/application/Dockerfile` used? | Selected PR application builds and post-merge candidate builds. Staging pulls the verified candidate rather than rebuilding it. |
| Do I need `.dockerignore` for ordinary host pytest? | Not for host execution; retain it for the QA image build. The independent application build uses its own allowlist. |

---

## 8. 🚦 Four test execution scenarios

Use the [Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md) for runner commands and pytest selections. This section describes what happens to the application, database and artifacts.

The project supports four execution scenarios. Three use the Docker Compose stack; WAMP is an existing external WordPress/WooCommerce/MySQL installation and does not require Docker orchestration. **For framework development, the recommended starting point is Docker Host-Based Execution.**

1. **WAMP REST Execution** — Host pytest against the existing WAMP installation (`API_ENV=local`).
2. **Docker Host-Based Execution** — Host pytest against Compose (`API_ENV=test`).
3. **Docker Containerized Execution** — Test-runner container against Compose (`API_ENV=docker`).
4. **GitHub Actions CI** — Hosted-runner pytest against Compose (`API_ENV=ci`).

All four scenarios use the same repository and endpoint configuration architecture. The difference is where pytest and WordPress/MySQL run, and which profile file supplies credentials.

### Quick decision guide

| What are you trying to do? | Use this model | Why? |
|---|---|---|
| Set up the project for the first time | **Host-Based Execution** | `make run` prepares the local development environment and runs the tests. |
| Write or change a test | **Host-Based Execution** | Your IDE, local Python environment and pytest work directly with your current source files. |
| Change framework code or dependencies | **Host-Based Execution** | You can edit, install and test changes without rebuilding a Docker image after every change. |
| Debug a failing test | **Host-Based Execution** | The local debugger and IDE can attach directly to pytest. |
| Check that the project runs in its packaged Docker environment | **Containerized Test Execution** | Confirms that the test-runner image contains the expected code, Python runtime and dependencies. |
| Validate a pull request or run scheduled suites | **CI Execution — GitHub Actions** | Runs automated checks and publishes the configured reports. |

> **The recommended team workflow:** develop and debug locally, validate changes through CI, and use containerized execution when you specifically need to verify the Docker test-runner environment. These are complementary options, not competing versions of the framework.

> 💡 **CI and containerized execution are different concepts.** CI describes how execution is triggered and orchestrated (for example, by GitHub Actions). Containerized execution describes where pytest runs (inside a Docker container). A CI pipeline can run pytest directly on its hosted runner or run a Dockerized test-runner image.

---

### 8.1 🧑‍💻 Default Local Execution — Host-Based

**Use this for normal day-to-day development.** Pytest runs on your computer using the project's local Python environment (`.venv`). Docker is still used for the application under test: WordPress, WooCommerce and MySQL.

You are not running a separate local Apache or WordPress server. The WordPress web server is inside the Dockerized application environment. Your local pytest process sends requests to it through the published host port (`localhost:8080` for the default stack).

#### Architecture

```text
┌──────────────────────────────────────────────┐
│              Developer's computer            │
│                                              │
│       Python + .venv + pytest + EcommerceAPI  │
│                  TEST RUNNER                  │
└──────────────────────┬───────────────────────┘
                       │
                       │ HTTP / REST / GraphQL
                       │ localhost:8080
                       ▼
┌──────────────────────────────────────────────┐
│                    Docker                    │
│                                              │
│       WordPress + WooCommerce + MySQL         │
│             APPLICATION UNDER TEST           │
└──────────────────────────────────────────────┘
```

#### First-time setup

Clone the repository, enter the project directory and run:

```bash
make run
```

This prepares the local environment, starts and provisions WooCommerce, installs the framework's development dependencies, prepares Playwright browsers and runs the test suite.

#### Everyday development workflow

Once the environment is set up, the normal development loop is:

1. Create a feature branch.
2. Edit tests or framework code in your IDE.
3. Run the relevant test or suite with your local pytest environment.
4. Debug and iterate as needed.
5. Commit and push your changes, then open a pull request.

For example, run pytest from the project root:

```bash
pytest
```

For a full run, use `make test`. To select only Orders smoke tests while
keeping pytest on the host, run:

```bash
API_ENV=test pytest -m "orders and smoke" -n auto
```

You can also target a specific test file, directory or marker using the usual
pytest options. `API_ENV` selects the Docker host profile, `-m` selects the
tests, and `-n auto` enables parallel workers. You do not need to rebuild the
test-runner Docker image when you change a test or framework file in this
host-based workflow.

If you have stopped the WooCommerce services, start them and provision the application again before running tests:

```bash
# starts the Docker infrastructure
make up
# provisions WordPress/WooCommerce, configures credentials, installs dependencies and prepares test data.
make setup
```

#### Connection configuration

The host-based test runner uses host-accessible endpoints. The examples below
show the default stack; for named stacks, use the saved `WP_PORT` and
`MYSQL_HOST_PORT` settings.

- `API_ENV=test`
- REST API: `http://localhost:8080/wp-json/wc/v3/`
- GraphQL API: `http://localhost:8080/graphql`
- Database host: the host-accessible MySQL address and published port (for example, `127.0.0.1:3306`).

#### When to use it

- Developing new API, GraphQL, database or UI tests.
- Updating shared framework code, fixtures, builders or helpers.
- Installing or changing Python dependencies during development.
- Running individual tests, test files or complete suites.
- Debugging failures using an IDE or Python debugger.
- Getting fast feedback without rebuilding a test-runner image.

**Recommended for everyday local development and the default approach for QA engineers contributing to this repository.**

---

### 8.2 🐳 Containerized Test Execution

In this model, **pytest itself runs inside Docker**. The custom test-runner image packages the Python runtime, framework dependencies and the project files copied into the image. The test-runner container connects to the WooCommerce services over the Docker network.

This is an additional execution option. It is not necessary for every test change or every local development run.

#### Architecture

```text
┌────────────────────────────────────────────────────┐
│                       Docker                       │
│                                                    │
│  ┌──────────────────────┐                          │
│  │   Test-runner        │                          │
│  │   container          │                          │
│  │                      │                          │
│  │   Python + pytest    │                          │
│  │   EcommerceAPI       │                          │
│  │   Tests              │                          │
│  └──────────┬───────────┘                          │
│             │                                      │
│             │ Docker network                       │
│             │                                      │
│  ┌──────────▼───────────┐    ┌──────────────────┐   │
│  │ WordPress +          │    │      MySQL       │   │
│  │ WooCommerce          │    │                  │   │
│  └──────────────────────┘    └──────────────────┘   │
│                                                    │
└────────────────────────────────────────────────────┘
```

#### How it works

1. For the default stack, build the runner from the project's `docker/qa/Dockerfile` with `docker build -f docker/qa/Dockerfile -t ecommerceapi-test-runner .` before the first run and after its inputs change. A named stack builds automatically.
2. By default, `make test-docker` uses managed mode: it starts the WooCommerce infrastructure and provisions WordPress, plugins, credentials and test data.
3. Alternatively, `DOCKER_INFRA=reuse` requires an already running, provisioned Compose stack and leaves it running after the tests.
4. The target starts a temporary test-runner container on the active Compose network.
5. Pytest executes inside that container and reaches WordPress and MySQL using Docker service names.

Inside a Docker network, containers should use service names such as `wordpress` and `db`, rather than `localhost`. Within the test-runner container, `localhost` refers to the test-runner container itself.


### Managed vs. Reuse

| Feature | Managed (`DOCKER_INFRA=managed`) | Reuse (`DOCKER_INFRA=reuse`) |
|---|---|---|
| Infrastructure | Starts and provisions a new Compose stack | Uses an existing, provisioned Compose stack |
| Existing stack | Refuses to take over existing containers, including stopped ones | Requires an already-running stack |
| Test execution | Runs the full suite or selected tests | Runs the full suite or selected tests |
| After pytest | Make removes its stack and MySQL volume once the original WordPress URLs are restored. If restoration fails, it keeps the stack available for [recovery](#recover-an-interrupted-docker-run). | WordPress and MySQL keep running. The same database is available for the next run until you run `make down`. |
| Test records | Pytest attempts to remove registered records before Make removes the database. | Pytest performs the same cleanup. Seeds and any leftover records can persist across runs. |
| Best for | Clean, isolated test execution | Repeated testing during development |

For commands and pytest selections see [Dockerized test execution](../getting-started/README_TEST_EXECUTION_GUIDE.md#3-dockerized-test-execution).

#### Inspect test data after a run

With `DOCKER_INFRA=reuse`, wait for Make to restore the WordPress URLs, then inspect data **before running `make down`**. The `wp-data/` folder holds WordPress files. WooCommerce records, including coupons, live in MySQL. Keeping those files alone does not preserve the database after `make down`.

1. Read **SESSION CLEANUP SUMMARY** at the end of pytest for one total across modules and workers. Both managed and reuse runs report the Docker profile and mode. To investigate a missing or failed deletion, find the individual ID and its DELETE response or exception under `reports/logs/` for the same run and worker. Save any evidence you need before the next run rotates logs or clears Allure results.
2. Open the local [WordPress admin](http://localhost:8080/wp-admin/) (replace `8080` with the selected stack's WordPress port if named) and inspect **Marketing → Coupons**. To look up one logged coupon ID directly, replace the example ID below with yours. This WP-CLI command only reads the record.

   ```bash
   coupon_id=123
   docker compose -f docker-compose.wp.yml run --rm -T wpcli wp post get "$coupon_id" --fields=ID,post_type,post_status --allow-root
   ```

3. A successfully deleted coupon should be absent. If you see an error, distinguish an invalid post ID from a database connection error before drawing a conclusion. In managed mode, use the saved logs and Allure results after teardown because the database has been removed.

An ordinary test failure still allows pytest to run teardown for active fixtures. Killing the runner or losing a worker can leave its in-memory list of IDs unrecoverable. Reuse keeps those leftover records along with the rest of the database. The [test suite guide](../../tests/README.md#when-test-records-are-deleted) explains what each cleanup count covers.

#### ⚠️ Important: What happens when you change code?

The image contains a snapshot of the tests and framework. The default stack uses the prebuilt image. A named stack builds its checkout before each Docker run and uses the resulting image ID. Host pytest uses the editable installation in its checkout.

#### Run it with Make

For the image build command and one-off execution, see [Dockerized test execution](../getting-started/README_TEST_EXECUTION_GUIDE.md#3-dockerized-test-execution). Managed mode provisions the site and removes its own stack after pytest. If URL restoration is pending, it retains the stack for [recovery](#recover-an-interrupted-docker-run).

### Reuse WooCommerce for several test runs

Reuse requires running, provisioned WordPress and MySQL services. WP-CLI runs on demand and can appear as exited. See [provision once, run many times](../getting-started/README_TEST_EXECUTION_GUIDE.md#reuse-provision-once-run-many-times) for setup, test selection and final cleanup. After `make down`, host files in `wp-data/`, `reports/` and `test-results/` remain.

Both modes discover the network and database credentials from the running Compose stack. The runner receives `.env` settings with explicit Docker overrides including `API_ENV=docker`, `DB_HOST=db` and `DB_PORT=3306`. The target disables Allure HTML generation inside the image, which lacks the Allure CLI.

Both modes use `docker run --rm` and mount the host artifact directories so test output survives removal of the runner container.

Host pytest and Make acquire the same project lock. A second execution reports the lock path and exits. If a hard stop leaves the URLs switched or a lock in place, follow [Recover an interrupted Docker run](#recover-an-interrupted-docker-run).

The recipe preserves the setup/pytest exit status through cleanup. GNU Make itself reports exit code `2` when any recipe fails; its error line includes the recipe's actual status (for example, `Error 7`).

The test-runner image includes the Playwright browser binaries and Linux
dependencies for **Chromium, Firefox and WebKit**. They are installed at image
build time using the Playwright CLI from the project's installed development
dependencies, so their revisions match the Python Playwright package in that
image. `make test-docker` runs browsers headlessly and does not require a
Playwright browser installation on the host.

For UI test diagnostics, `make test-docker` writes artifacts to
`test-results/`: traces and videos are retained for failed tests, and
screenshots are captured on failure. The directory is bind-mounted from the
host, so these files remain available after the runner container exits. Allure
results and structured logs remain under `reports/` through the other bind
mount. For the default runner, rebuild the image after changing the Dockerfile or
Playwright dependencies. Named runners build automatically.

`make run` remains the normal host-based development workflow. Use `make test-docker` when you want pytest to run inside the packaged image. See [Default Local Execution — Host-Based](#81--default-local-execution--host-based) for the standard workflow.

#### Verify the QA runner without a stack

Use this check after changing the [QA Dockerfile](../../docker/qa/Dockerfile),
[build exclusions](../../.dockerignore) or the files that tests import or read.
The build needs access to its dependencies. The following test runs use only
the built image, with external networking disabled. They require no checkout
mount, `.env`, Docker socket or WooCommerce services.

Run from the repository root in Bash or PowerShell.

```bash
docker build -f docker/qa/Dockerfile -t ecommerceapi-qa:r11-validation .
docker image ls ecommerceapi-qa
docker run --rm --network none -e API_ENV=ci -e AUTO_ALLURE_REPORT=false ecommerceapi-qa:r11-validation python -m pytest -o addopts= --strict-markers --collect-only -q --browser chromium --browser firefox --browser webkit tests
docker run --rm --network none -e API_ENV=ci -e AUTO_ALLURE_REPORT=false ecommerceapi-qa:r11-validation python -m pytest -o addopts= --strict-markers -n 2 -q -rs tests/shared -m "unit or preflight"
```

Collection should finish without import errors. The last command executes
the full shared unit and preflight selection, including checks that open
files at runtime. Compare skipped test IDs and reasons with the checkout
using `-vv -rs`. The image includes Git, Bash and OpenSSL. Tests that
generate HTML with the optional Java and Allure CLI can skip here. The
Python Allure adapter still records results when enabled.

| Inputs under `/app` | Why the runner needs them |
|---|---|
| `pytest.ini`, `conftest.py`, `EcommerceAPI/` and `tests/` | Keep discovery, fixtures, markers and test IDs aligned with the checkout. |
| `scripts/` and `.github/scripts/` | Include reusable packages and GitHub-specific scripts at their checkout paths. |
| `.github/workflows/`, `.github/actions/` and `.github/CODEOWNERS` | Check CI configuration and ownership offline. |
| `docker/dev/application/Dockerfile` and `docker/dev/application/versions.env` | Verify the application build inputs. |
| `docker/devops/environments/staging/bootstrap.php` and `docs/ci/evidence/staging-run-11.json` | Read the Staging bootstrap script during a simulated setup and replay public evidence metadata. |
| `docker/qa/Dockerfile` and `.dockerignore` | Run the same [packaging tests](../../tests/shared/unit_tests/infrastructure/test_qa_runner_packaging.py) inside the image. |

When adding a runtime input, preserve its repository-relative path. Update the
explicit copies and packaging tests together if the file falls outside these
directories. Keep local secrets, caches and generated reports out at every
depth. A source mount can hide missing files by supplying them from the host.
Rebuild the default runner separately when you want `make test-docker` to
use the reviewed changes.

#### Recover an interrupted Docker run

A Docker test temporarily sets WordPress `home` and `siteurl` to `http://wordpress`. Before either update, Make writes the two original values independently to the checkout's private `.env.wp-url-recovery` file. It also records the Compose project and the original DB and WordPress container IDs. Git and Docker exclude this file. Restrict access to the checkout on shared machines.

On ordinary teardown, Make restores and reads back both values under the project lock before removing the file. A failed restore keeps the file and site available, including in managed mode. A later lifecycle command encountering the file directs you to recovery. Recovery restores WordPress options only. After a hard kill, pytest can leave registered or unregistered test records in the database.

1. **Identify the checkout and services.** Pause other work on the stack. From the owning checkout in Bash or Git Bash, inspect the first three lines of the record and compare them with Docker. The first line is the project. The next two are the DB and WordPress container IDs. Verify Docker's project and working-directory labels against this checkout. If the record is missing, belongs to another checkout, or the containers were replaced, preserve the files and investigate with the owner.

   ```bash
   record=.env.wp-url-recovery
   project=$(sed -n '1p' "$record")
   db=$(sed -n '2p' "$record")
   site=$(sed -n '3p' "$record")
   docker inspect -f '{{.Id}} {{.State.Status}} {{index .Config.Labels "com.docker.compose.project"}} {{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$db" "$site"
   docker compose -f docker-compose.wp.yml ps -a
   ```

2. **Check for a surviving runner.** Inspect running containers carrying the project label and all members of the project network. Check host pytest, Make, IDE and other developer sessions as well. If a runner is still doing useful work, let it finish. If its owner confirms it is abandoned, stop **only that verified runner ID** with `docker stop <runner-id>`, then check again. The original WordPress and DB containers must be running for recovery. If stopped, start only those verified original IDs after checking with their owner.

   ```bash
   docker ps --filter "label=ecommerceapi.test-project=$project"
   network=$(docker network ls -q --filter "label=com.docker.compose.project=$project" --filter label=com.docker.compose.network=default)
   docker network inspect -f '{{range .Containers}}{{println .Name}}{{end}}' "$network"
   ```

3. **Check the lock.** Use the exact lock path reported by Make. It is under the Windows Public directory for native Windows Python and Git Bash or under `/tmp` on Linux. Inspect its `owner.txt` for the checkout, token and PID. Use the native process list and, on Git Bash, `ps -W`. A missing PID alone cannot establish exclusive access. If the lock is confirmed stale, with every other owner and runner excluded, remove only its known files and empty directory. An unexpected file or owner requires investigation. Keep the URL record.

   ```bash
   # Set lock to the exact verified lock directory before running these commands.
   cat "${lock:?}/owner.txt"
   # Only after confirming the owner has stopped and the network is clear:
   rm -f -- "$lock/runner.iid" "$lock/owner.txt"
   rmdir -- "$lock"
   ```

4. **Restore and verify.** The recovery target reacquires the project lock, checks the checkout, original containers and network membership, restores the saved values and verifies both. If it refuses, retain the record and address the reported mismatch. A successful restore keeps the reused database and its contents. Use `make down` later only when you intend to discard that stack's database.

   ```bash
   make recover-urls
   docker compose -f docker-compose.wp.yml run --rm --no-deps -T wpcli wp option get home --allow-root
   docker compose -f docker-compose.wp.yml run --rm --no-deps -T wpcli wp option get siteurl --allow-root
   ```

#### Concurrent worktrees on one machine

Use one checkout per active stack. Each checkout owns its source, `.env`, `wp-data/`, logs, Allure results and Playwright artifacts. Configure two **fresh** checkouts once, from their respective terminals. Choose four unused host ports. Named stacks publish WordPress and MySQL on IPv4 loopback only. Their Make targets require Docker Compose 2.24.4+ for model validation. Conflicting shell bind or port overrides are refused. Make checks the rendered port lists before startup and verifies every actual published binding before reuse. Direct host pytest checks the owning checkout and both live services for legacy as well as named stacks. Isolated unit and preflight selections do not require Docker.

| Terminal | One-time command |
| --- | --- |
| A | `make configure-stack STACK_ID=qa-a WP_PORT=8080 MYSQL_HOST_PORT=3306` |
| B | `make configure-stack STACK_ID=qa-b WP_PORT=8081 MYSQL_HOST_PORT=3307` |

If your original checkout already runs the default project, keep it as A and configure only B. If you also create a named A alongside the default, choose different ports for A. Configuration writes the project name and ports to the checkout's ignored `.env`. Existing credentials or WordPress files are preserved if configuration is refused. Keep that file with the checkout. Plain `docker compose -f docker-compose.wp.yml ps` reads the same identity. A checkout without custom settings keeps the original project and ports.

In **each terminal**, start the same command to run both selections concurrently:

```bash
make test-docker PYTEST_ARGS='-m regression -n 2'
```

Managed mode provisions and removes only its own stack. For repeated runs, use `make up && make setup`, then `make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='-m regression -n 2'`. Use `make down` in the owning checkout when finished. Reuse leaves the database running while pytest still cleans up its registered records. Both named runners build the checkout's current files and run by image ID. Docker's build cache can be shared safely. No host Python installation is required for these commands.

From A, the following checks two already provisioned stacks with real coupon tests and distinct database servers. Both stacks remain available afterwards:

```bash
bash scripts/infrastructure/check_parallel_stacks.sh ../checkout-b
```

Host pytest reaches WordPress at `http://localhost:<WP_PORT>` and MySQL on `127.0.0.1:<MYSQL_HOST_PORT>`. Inside Docker the same services are always `http://wordpress` and `db:3306`. Configure a separate checkout-local Python environment for host execution as described in [developer onboarding](../getting-started/README_QA_DEVELOPER_ONBOARDING.md#python-in-git-worktrees). Use the updated framework in every participating checkout. A second session against the same project must wait and retry once its lock is released. Make also checks which checkout owns existing containers. Run `make down` from the owner before moving or removing its worktree. Keep one stack within one OS and filesystem lock namespace. Git Bash and native Windows Python share the Windows Public lock location. Linux processes on the same host use /tmp. WSL uses its own Linux lock location. Windows and WSL, separate WSL distributions, VMs and remote hosts may share a Docker engine without sharing locks. Mixed-OS coordination is unsupported. Raw Docker commands bypass the Make guards.

If Docker reports a port is already allocated, check running projects with `docker ps`. Pick unused ports for the new stack. To change a named stack's ports, first run `make down` from its owner, then update `WP_PORT`, `MYSQL_HOST_PORT` and the matching `DB_PORT` in its `.env` before reprovisioning. Keep `wp-data/` and artifact directories separate. On a shared machine, two suites still compete for CPU, memory and disk. Limit xdist workers for functional tests and reserve dedicated capacity for performance measurements. GitHub-hosted jobs already provision their own services. These local settings do not change the CI matrices, artifacts or quality gate.

#### Configuration differences

| Setting | Host-Based Execution | Containerized Execution |
|---|---|---|
| `API_ENV` | `test` | `docker` |
| WordPress hostname | `localhost` | `wordpress` |
| Database hostname | Host-accessible address, e.g. `127.0.0.1` | `db` |
| Database port | Published host port | Internal MySQL service port |
| Test runner location | Developer's computer | Test-runner container |

`API_ENV` selects the endpoint configuration; it does not start Docker or decide where pytest runs. Selecting `API_ENV=docker` is appropriate when the test runner is actually inside the Docker network.

#### When to use it

- Verifying that the framework and tests run in the packaged Docker environment.
- Checking that the expected Python version and dependencies are included in the image.
- Reproducing an issue that occurs only inside the container.
- Providing a portable, controlled test-runner environment for another team or machine.
- Preparing or validating a containerized runner that could later be used by CI.

**Use this when you need to validate or distribute the containerized test-runner environment. It is not the default workflow for editing tests.**

---

### 8.3 ⚙️ CI Execution — GitHub Actions

CI execution automates test runs in response to events such as pull requests, pushes or scheduled workflows.

In the project's **current GitHub Actions setup**, the GitHub-hosted runner is the test runner. Python and the project dependencies are installed on that runner, while Docker Compose starts the WooCommerce application services. Pytest runs directly on the GitHub-hosted runner — it does not run inside the custom test-runner image.

Pull requests and pushes start the workflows configured for those events. To
start a workflow manually, open **GitHub → Actions**, choose a workflow that
supports manual runs, then select **Run workflow**. CI configures `API_ENV=ci`
and supplies the environment and generated credentials; contributors do not
need to copy `.env` or `.env.wamp` into GitHub Actions. The workflow selects
tests with its configured path and marker expression, and the reusable runner
uses `-n auto`. For the PR gate and per-workflow selections, see the
[CI/CD Architecture Guide](./README_CI_ARCHITECTURE.md).

#### Architecture

```text
┌────────────────────────────────────────────────────┐
│                  GitHub Actions                     │
│                                                    │
│  ┌──────────────────────────────────────────────┐  │
│  │              GitHub-hosted runner             │  │
│  │                                              │  │
│  │       Python + pytest + EcommerceAPI          │  │
│  │                 TEST RUNNER                   │  │
│  └──────────────────────┬───────────────────────┘  │
│                         │                          │
│                         │ localhost:8080           │
│                         ▼                          │
│  ┌──────────────────────────────────────────────┐  │
│  │                    Docker                    │  │
│  │                                              │  │
│  │       WordPress + WooCommerce + MySQL         │  │
│  │              APPLICATION UNDER TEST          │  │
│  └──────────────────────────────────────────────┘  │
│                                                    │
└────────────────────────────────────────────────────┘
```

#### How it works

1. A GitHub event triggers the relevant workflow.
2. GitHub Actions provisions a hosted runner and checks out the repository.
3. The workflow sets up Python and installs the project dependencies.
4. Docker Compose starts the WooCommerce infrastructure.
5. The setup process provisions WordPress, WooCommerce, plugins and test data.
6. Pytest executes directly on the GitHub-hosted runner.
7. Allure results and other test artifacts are uploaded.
8. The workflow attempts Docker cleanup, including when earlier steps fail.

The project's reusable workflows and composite actions coordinate common setup, execution, reporting and cleanup tasks.

#### Docker Hub access in CI

Docker Hub supplies the public WordPress, WP-CLI and MySQL images. GitHub
Container Registry (GHCR) stores the verified WooCommerce candidate. This portfolio
allows public pulls. Enterprise projects can require a private package.
The [candidate publisher](README_CONTINUOUS_DELIVERY.md#configure-github-once)
uses its own temporary login with GitHub's built-in token. Docker Hub credentials
grant no access to GHCR. See the [candidate publication flow](README_CONTINUOUS_DELIVERY.md#candidate-publication-flow)
for the post-merge visibility checks, immutable digest readback and manifest upload.

The [shared helper](../../scripts/infrastructure/docker_hub.py) creates a temporary
Docker configuration for each job. With neither secret set, public pulls are
anonymous and independent of existing runner logins. Fork PRs and Dependabot
PRs use this path even when the repository has Docker Hub secrets. Offline
Unit and Preflight need no registry. Local Make targets and WAMP are unchanged.

**Optional authenticated pulls for trusted runs**

1. Sign in at [Docker Home](https://app.docker.com). Open your avatar →
   **Account settings → Personal access tokens → Generate new token**.
2. Use a description such as `woocommerce-ci-pulls`, set an expiration and
   choose **Repo Public Read-only**. Leave Cloud Sandboxes disabled. The
   workflow needs no private repository, write or delete access. Copy the
   [personal access token](https://docs.docker.com/security/access-tokens/personal-access-tokens/)
   when generated.
3. In the GitHub repository open **Settings → Secrets and variables → Actions
   → Secrets → New repository secret**. Add both entries below.

   | Secret | Value |
   |---|---|
   | `DOCKERHUB_USERNAME` | Docker ID used to generate the token, without an email address |
   | `DOCKERHUB_TOKEN` | The generated Docker Hub personal access token |

4. Open **Pull Docker Hub images** or **Build application image** in the next
   trusted run. Look for `Docker Hub login succeeded`. A partial configuration
   fails immediately. Rotate an expired token in GitHub or remove both secrets
   to deliberately return to public anonymous pulls. Keep tokens out of source,
   local project environment files, screenshots and artifacts.

The helper supplies the token through standard input and removes the temporary
configuration before the store starts. Ordinary jobs fetch missing images in
sequence, then Compose starts once with `--pull never`. Packaging jobs build
the pinned base and prefetch only the pinned database and CLI helpers from the
overlay. Each job still owns its own environment.

**Diagnosing a failure before pytest**

| First failure | Interpretation and response |
|---|---|
| Incorrect username or password, 401 or denied | Inspect the logged authentication mode. For authenticated runs verify the Docker ID, expiry and token scope. Anonymous mode has no repository password to rotate. Check Docker Hub availability and runner network conditions. |
| 429 with too many failed login attempts | Docker Hub blocked an account or IP. Pause reruns during cooldown and investigate the mode. Repeated login attempts can prolong the incident. |
| Explicit pull quota exhausted | Check the account's pull allowance and wait for reset. This differs from a login lockout. |
| Generic 429, transient network errors or selected 5xx responses | Each operation gets at most three attempts with 15 and 30 seconds of backoff. Check [Docker status](https://www.dockerstatus.com/) if it persists. |
| Compose or MySQL startup fails after pulls | Inspect **Setup WooCommerce environment**. The store could not start and pytest has no result. |
| Run pytest fails with assertions | Inspect JUnit and Allure for the affected tests. Registry retries never rerun pytest. |
| Publish verified candidate fails | Follow the [GHCR troubleshooting guide](README_CONTINUOUS_DELIVERY.md#troubleshoot-a-failed-publication). |

[GitHub documents an exemption for hosted public pulls](https://docs.github.com/en/actions/reference/limits#docker-hubs-rate-limit-for-github-actions).
[Docker Hub also enforces IP-based abuse controls](https://docs.docker.com/docker-hub/usage/).
Authentication cannot guarantee that an IP restriction disappears.

#### Example: pull request validation

```mermaid
flowchart TD
    A["Pull Request"] --> B["pr-validation.yml"]
    B --> F["Static checks + Unit + offline Preflight"]
    B --> D["Analyze change impact"]
    D --> S["Selected entity Smoke"]
    F --> S
    F --> SS["Shared Smoke"]
    S --> I["Selected entity Integration"]
    SS --> I
    SS --> K["Focused shared Contract"]
    D --> G["PR Quality Gate"]
    F --> G
    S --> G
    SS --> G
    K --> G
    I --> G
```

Each live job gets its own stack. Setup checks MySQL, REST and GraphQL
readiness before pytest. Independent full Contract and eligible UI workflows
may provision their own stacks concurrently.

The gate aggregates the mandatory job results; it does not replace required
human reviews or other branch-protection conditions. See the
[CI Architecture Guide](README_CI_ARCHITECTURE.md) for the complete workflow
design and [GitHub Production Settings](README_GITHUB_PRODUCTION_SETTINGS.md)
for merge requirements. Manual Entity Tests and the operational suites use
their own configured triggers.

#### Configuration

The current CI execution uses the host-accessible service endpoints from the GitHub-hosted runner:

- `API_ENV=ci`
- REST API: `http://localhost:8080/wp-json/wc/v3/`
- GraphQL API: `http://localhost:8080/graphql`
- Database host: `127.0.0.1`
- Database port: the published MySQL port (`3306`).

The hosted runner reaches the Dockerized services through their published host ports. This is why the CI configuration differs from the `API_ENV=docker` configuration used by a test runner inside the Docker network.

#### When to use it

- Automatically validating pull requests.
- Running tests after code is pushed to a branch.
- Executing scheduled regression suites.
- Enforcing quality gates before changes are merged.
- Generating and publishing Allure reports.
- Providing repeatable validation results to the development team.

**This is the project's current approach to automated CI validation.**

---

### 8.4 🔀 Comparing the four execution scenarios

| Aspect | WAMP (`local`) | Docker host (`test`) | Docker container (`docker`) | GitHub Actions (`ci`) |
|---|---|---|---|---|
| Where pytest runs | Developer's computer | Developer's computer / `.venv` | Custom test-runner container | GitHub-hosted runner |
| Where WordPress + WooCommerce run | Existing WAMP outside Docker | Compose `wordpress` service | Compose `wordpress` service | Compose `wordpress` service |
| Where MySQL runs | Existing WAMP installation | Compose `db` service | Compose `db` service | Compose `db` service |
| API address | `localhost:8888/kwakiweb` | `localhost:8080` by default; named stack uses `WP_PORT` | `wordpress` | `localhost:8080` |
| Direct DB address | `.env.wamp` values (current WAMP port `8889`) | `127.0.0.1:3306` by default; named stack uses `MYSQL_HOST_PORT` | `db:3306` | `127.0.0.1:3306` |
| Credentials | `.env.wamp` | `.env`; `make run` injects the live Compose DB credentials | `.env` plus explicit runner DB/profile overrides | GitHub Actions environment and generated secrets |
| Command | Direct pytest with `API_ENV=local`; REST suites only | `make run` | `make test-docker` | Run a GitHub Actions workflow |

For WAMP, copy `.env.wamp.example` to `.env.wamp` and fill in the existing
WAMP REST and database credentials. `API_ENV=local` loads only `.env.wamp`;
Docker setup writes credentials only to `.env`. WAMP is not bootstrapped or
cleaned by any Docker target. From Bash or Git Bash, run an Orders REST
selection with:

```bash
API_ENV=local pytest -m orders -n auto
```

In PowerShell, set `$env:API_ENV = "local"` and run
`.\.venv\Scripts\python.exe -m pytest -m orders -n auto`, then clear the
variable with `Remove-Item Env:API_ENV`. Add `tests/orders/api` before the
marker when you want to restrict collection to that directory. GraphQL and UI
suites currently require the provisioned Docker/CI setup and are not supported
against WAMP.

### 8.5 🎯 Recommended team workflow

For a team sharing and maintaining this framework, use the execution models together:

| Team activity | Recommended execution |
|---|---|
| Run REST tests against the existing WAMP site | WAMP REST — direct pytest with `API_ENV=local` |
| New QA engineer onboarding | Host-Based — `make run` |
| Developing or updating tests | Host-Based |
| Changing framework code or dependencies | Host-Based |
| Debugging a failing test | Host-Based |
| Checking the packaged Docker runner | Containerized Test Runner |
| Validating a pull request | GitHub Actions CI |
| Running nightly regression | GitHub Actions CI |
| Investigating a container-specific failure | Containerized Test Runner |

The normal contribution lifecycle is:

```text
Clone / Pull latest changes
          │
          ▼
     make run
  (local setup)
          │
          ▼
 Develop tests and framework
     using local .venv
          │
          ▼
 Run relevant pytest tests
          │
          ▼
     Commit / Push
          │
          ▼
    Open Pull Request
          │
          ▼
    GitHub Actions CI
          │
          ▼
      Review / Merge
```

This keeps everyday development quick while ensuring that changes are validated automatically before they are merged.

### 8.6 🧩 CI and containerized execution can be combined

The three Docker-based scenarios are not mutually exclusive. A CI pipeline can also build and execute the test-runner Docker image instead of installing Python directly on the hosted runner.

For example, a future containerized CI flow could look like this:

```text
GitHub Actions
      │
      ▼
Build Test-runner Image
      │
      ▼
Start WooCommerce Infrastructure
      │
      ▼
Run Test-runner Container
      │
      ▼
Execute Pytest
      │
      ▼
Publish Allure Results
      │
      ▼
Cleanup Docker Environment
```

That approach combines automated CI orchestration with containerized test execution. It is an alternative architecture, not a description of the current workflow.

The key principle is to maintain **one shared framework and one test suite**, independent of the execution environment. Developers can work locally, validate the packaged runner in Docker, and rely on CI/CD for automated team-wide validation.

---

## 9. Core Docker concepts (quick reference)

- **Image** — a blueprint (e.g. a versioned MySQL or WordPress image)
- **Container** — a running instance of an image
- **Dockerfile** — instructions for building a custom image (docker/qa: QA runner; `docker/dev/application/Dockerfile`: packaged application; MySQL remains separate)
- **docker-compose** — orchestrates multiple containers as one stack

---

## 10. Framework vs Infrastructure (Mental model)

```
Framework (EcommerceAPI)  → HOW tests run
Docker + WordPress         → WHERE tests run
setup.sh                   → turns an empty Docker environment into a
                              usable WooCommerce instance
Makefile                   → single entrypoint tying it all together
```

---

## 11. Requirements

- Docker
- Docker Compose
- Python 3.13+ for host-based development (not required on the host for Docker-only execution)
- GNU Make and a compatible Bash shell (Git Bash on Windows)

---

## 12. 🛠️ Troubleshooting

| Symptom | Possible cause | Solution |
|---------|----------------|----------|
| 401 Unauthorized | Stale WooCommerce credentials | Re-run `make run` to regenerate credentials. |
| Tests target the wrong URL | `WC_API_URL` exists in `.env` | Remove `WC_API_URL`. The framework resolves URLs from `API_ENV`. |
| WordPress installation missing | Bootstrap interrupted | Run `make setup`. |
| WordPress files missing | `wp-data` bind mount missing | Create `wp-data/` and rerun `make run`. |
| `wp-graphql` reports “already installed” but cannot be activated | Stale WordPress plugin state / missing plugin files | Run `make run` again. `setup.sh` automatically reinstalls required plugins when they are not both installed and active. |
| `No generated credential lines received on stdin` | Bootstrap failed before credential generation | Check the setup error immediately above this message; the credential error is a downstream symptom. |
| Git Bash converts `/var/www/html` into `C:\Program Files\Git\...` | MSYS path conversion | Use `MSYS_NO_PATHCONV=1`. |

## 🔗 Related Documentation

- README_QA_DEVELOPER_ONBOARDING.md
- README_ARCHITECTURE.md
- README_ENVIRONMENT_CONFIG_GUIDE.md
- README_CI_ARCHITECTURE.md
- README_ALLURE.md
- docs/development/README_GRAPHQL_TESTING_GUIDE.md


---

## ⚠️ API Endpoint Resolution

The bootstrap process generates only authentication credentials.

It intentionally does **not** generate or overwrite `WC_API_URL`.

The framework resolves API endpoints from the selected execution
profile (`API_ENV`) and the applicable local stack configuration.
For named local stacks, the saved host ports determine the host-based
endpoints; changing the capitalization of `test` does not select a different stack.

REST entity APIs use the entity configuration files.

GraphQL uses dedicated GraphQL configuration:

```text
API_ENV
   ↓
config_graphql.py
   ↓
graphql_client fixture
   ↓
GraphQLClient
```

For example:

- API_ENV=test
- API_ENV=ci
- API_ENV=docker

all resolve their endpoints through the framework configuration.

GraphQL endpoint configuration is infrastructure configuration and must not
be hardcoded in individual GraphQL tests.

This prevents stale `.env` values from overriding the intended execution environment.

---

## 🎯 Design Principles

The Docker infrastructure follows several design principles.

- Infrastructure is disposable.
- Local development mirrors CI.
- Bootstrap is idempotent.
- Credentials are generated automatically.
- `API_ENV` selects the endpoint profile; the selected dotenv file supplies local credentials and DB settings.
- REST and GraphQL share the same Docker infrastructure.
- Components follow the Single Responsibility Principle.
- Developers should only need one command (`make run`) to obtain a fully working test environment.
