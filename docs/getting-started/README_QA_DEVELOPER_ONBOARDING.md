# 🚀 Developer Onboarding — TestEcommerceAPI

Quick guide to set up a developer environment, run tests locally, and contribute.

> Recommended canonical file: keep this as the single onboarding doc and remove duplicate DEV_SETUP.md.

---

## 📋Prerequisites
- Python 3.13+
- pip, virtualenv
- Git
- Docker & Docker Compose (optional — for matrix runs)
- IDE: VS Code, PyCharm, or similar
- (Optional) curl, jq for CI troubleshooting

The public WordPress, MySQL and WP-CLI images come from Docker Hub. No
repository secret is required to get started locally. Maintainers can configure
optional `DOCKERHUB_USERNAME` and `DOCKERHUB_TOKEN` Actions secrets for trusted
CI runs using [Docker Hub access in CI](../ci/README_DOCKER_INFRASTRUCTURE.md#docker-hub-access-in-ci).
Fork PRs use anonymous pulls. A registry error before pytest is an infrastructure
failure. Public [GHCR candidates](../ci/README_CONTINUOUS_DELIVERY.md#configure-github-once)
can be pulled anonymously. Publishing uses the built-in GitHub token. A private
enterprise package requires authenticated reads. After a successful push to
`main`, the [candidate workflow](../ci/README_CONTINUOUS_DELIVERY.md#candidate-publication-flow)
publishes the application image and uploads its `candidate.json` manifest. The
manifest identifies the exact image by digest; it is not deployment approval.

---

## Repo layout (short)
- `EcommerceAPI/` — shared, installable framework (package-level pyproject)
- `tests/` — per-service test suites (customers, orders…)
- `reports/` — Allure results & test artifacts
- `.github/` — active GitHub Actions workflows; `.gitlab-ci.yml` is legacy and is not part of current CI
- `pyproject.toml` (repo root) — tooling config (pytest, etc.)
- `EcommerceAPI/pyproject.toml` — packaging metadata & extras

We intentionally use two `pyproject.toml` files:
- Root for toolkit/test config.
- Package-level for packaging/install metadata.

---

## 🚀 Quick Setup — One-Command Setup

Make sure **Docker Desktop** is running first.

Then clone the repository and bootstrap the complete test environment:

```bash
git clone https://github.com/Kwakic/TestingWoocommerceAPI.git && cd TestingWoocommerceAPI && make run
```

👉 **That's it — no manual Python or virtual-environment setup is required.**

---

### 🚀 How `make run` Works

`make run` is the single-command bootstrap for the complete local test
environment.

On the first run, it automatically:

- 📁 Creates `.env` from `.env.example` when needed
- 🐍 Creates the project-local `.venv` if it does not exist
- 🔍 Verifies that the Python interpreter used by `.venv` is **Python 3.13+**
- 📦 Installs `EcommerceAPI[dev]` into the project-local `.venv`
- 🐳 Starts the Docker infrastructure
- 🌐 Installs WordPress
- 🛒 Installs WooCommerce
- 🔑 Generates WooCommerce REST API credentials
- ⚙️ Configures the local test environment
- 🧪 Runs the test suite

---

### 🔁 Re-running `make run`

`make run` is designed to be idempotent. When run again in the same project
environment, it:

- ♻️ Reuses the existing `.venv` when it is valid
- 🐳 Reuses the existing Docker environment
- ⏭️ Skips already-installed components where applicable
- 🚫 Avoids creating duplicate data
- 💾 Preserves the existing database
- 🔑 Regenerates WooCommerce REST API credentials only when a fresh
  WordPress installation is created
- 🧪 Runs the test suite again using the project-local `.venv`
- 🔄 Refreshes credentials when a fresh WordPress installation requires them

> **💡 No manual virtual-environment activation is required.**
>
> `make run` invokes the project's `.venv` directly. Manual activation is only
> needed if you want to run `python`, `pytest`, or other Python commands
> directly from your terminal.

If an existing `.venv` was created with an unsupported Python version, `make run`
fails with an explicit version error rather than silently continuing.

---

### Python in Git worktrees

A worktree is another checkout of the same Git repository. It shares Git history and hooks, while its source files, `.env` and `.venv` live in its own directory. For example, create a worktree for a second task and install its dependencies there:

```bash
git worktree add -b feature/orders-check ../orders-check origin/main
cd ../orders-check
make install
```

Point your IDE at this checkout's `.venv`. Activate it using the commands below. To verify the editable installation from Git Bash or another activated shell:

```bash
python -I -c "import EcommerceAPI; print(EcommerceAPI.__file__)"
```

The printed path should be inside the current checkout. An editable installation refers to a source directory, so reinstalling a different checkout into a shared environment can redirect imports for both branches. Use one environment per worktree for local development. Linked worktrees share the Git hooks installed by the primary checkout. Run `python -m pre_commit run` in the active worktree to check staged changes with its Python.

The commit hook checks formatting, lint, file integrity and private keys.
It skips pytest so that a small commit needs no application setup or test
collection. With the environment active, run either offline check on demand.

```bash
python -m pytest tests/shared/unit_tests -m unit -q
python -m pytest tests/shared/preflight -m preflight -q
```

After pushing, open or update a PR to `main`. Check **Pull Request Validation →
PR Quality Gate** for automated results and the PR review panel for approvals.
See [PR selections](README_TEST_EXECUTION_GUIDE.md#pull-request-selections).

For Docker-only execution you can skip Python installation. To run two suites at once, give each checkout its own WordPress and MySQL instance. Follow the [concurrent stacks walkthrough](../ci/README_DOCKER_INFRASTRUCTURE.md#concurrent-worktrees-on-one-machine).

### 🧑‍💻 Manual virtual-environment activation — optional

You only need to activate `.venv` if you want to run `python`, `pytest`, or
other Python commands directly from your shell rather than through `make`.

**Git Bash on Windows:**

```bash
source .venv/Scripts/activate
```

**PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows Command Prompt:**

```cmd
.venv\Scripts\activate.bat
```

**macOS / Linux:**

```bash
source .venv/bin/activate
```

After activation, direct commands such as:

```bash
python --version
pytest -q
```

use the project-local environment.

### 🛠️ Manual setup — framework development only

Manual setup is useful when you need to configure the Python environment before
running Make targets, or when working on the framework itself.

Create the environment with Python 3.13+:

```bash
python -m venv .venv
```

Activate it using the command for your shell shown above, then install the
framework and development dependencies:

```bash
python -m pip install --upgrade pip setuptools wheel
python -m pip install -e "./EcommerceAPI[dev]"
```

Verify the editable installation:

```bash
python -c "import EcommerceAPI; print(getattr(EcommerceAPI, '__file__', 'NOT IMPORTABLE'))"
```

Expected: a path inside your repository.

> ⚠️ **Do not use a Python `sys.path` hack as a substitute for installing the
> framework.** Use the editable installation shown above.

## 🌎 Environment Configuration

For local development, simply run:

```bash
make run
```

The bootstrap process automatically:

- creates `.env` from `.env.example` (if needed)
- starts Docker
- installs WordPress
- installs WooCommerce
- generates REST API credentials
- writes Docker REST and GraphQL credentials into `.env` only
- creates (or reuses) a project-local `.venv` and installs the framework + dev dependencies into it

Developers should not manually edit endpoint URLs.

Environment selection is controlled by:

```
API_ENV
```

Entity configuration files resolve the correct API endpoint dynamically.

For details see:

docs/framework/README_ENVIRONMENT_CONFIG_GUIDE.md


---

## 🧭 Local Development Environment

For Docker-based local development, pytest runs on the host against the
Dockerized WordPress + WooCommerce environment.

The local Docker environment uses:

```text
API_ENV=test
```

With `API_ENV=test:`

* pytest runs on the host
* WordPress + WooCommerce run in Docker
* the framework resolves the API endpoint for the Dockerized environment

This is the recommended setup for local framework development.

Use `make run` to provision the complete local Docker environment. It:

* creates .env if needed
* starts Docker
* provisions WordPress and WooCommerce
* generates WooCommerce API credentials
* stores Docker credentials in `.env` (never in `.env.wamp`)
* runs the test suite

`make run` explicitly selects `API_ENV=test` and passes the active Compose
database credentials to host pytest. Docker Compose has three services:
`wordpress` (WordPress + WooCommerce plugin), `db` (MySQL), and `wpcli`
(WP-CLI). WooCommerce is not a separate container.

### Existing WAMP installation — direct REST tests

WAMP is an existing WordPress + WooCommerce + MySQL installation outside
Docker. It is not started, provisioned, or cleaned up by the framework. Copy
`.env.wamp.example` to the ignored `.env.wamp`, fill in the existing WAMP REST
credentials and DB connection, then run pytest directly with
`API_ENV=local`. The runtime loads only `.env.wamp` for this profile; Docker
bootstrap updates `.env` and leaves WAMP credentials untouched.

Only REST API suites are currently supported against WAMP. GraphQL and
Playwright UI tests require the provisioned Docker/CI environment. With the
project virtual environment active, the requested Orders REST selection is:

```bash
API_ENV=local pytest tests/orders/api -m orders -n auto
```

In PowerShell, run:

```powershell
$env:API_ENV = "local"
.\.venv\Scripts\python.exe -m pytest tests/orders/api -m orders -n auto
Remove-Item Env:API_ENV
```

The environment variable selects the WAMP profile; `-m orders` selects the
Orders tests; `-n auto` enables parallel workers. Use a test path, such as
`tests/orders/api`, to restrict collection to a specific directory.

This direct pytest command does not invoke Docker Compose.

For environment resolution details, see:

[Environment & Config Guide](../framework/README_ENVIRONMENT_CONFIG_GUIDE.md)





---


## 💡 IDE setup (avoid two different environments)

`make run` / `make install` create and use a single project-local `.venv` at
the repo root. Point your IDE at that **same** interpreter, or it can end up
running a different Python than your terminal — same packages installed in
one, missing in the other, with no obvious reason why.

- **PyCharm:** *Settings → Project → Python Interpreter → Add → Existing
  environment* → select `.venv/Scripts/python.exe` (Windows) or
  `.venv/bin/python` (macOS/Linux)
- **VS Code:** Command Palette → *Python: Select Interpreter* → choose the
  one listed under `.venv`

If you ever see an IDE error like `No module named 'requests'` while the
same import works fine from your terminal, this mismatch is almost always
the cause — check which interpreter the IDE is actually using before
suspecting a missing dependency.

---

## ⚡ Running tests (recommended commands)

Open the [test commands and marker reference](../getting-started/README_TEST_EXECUTION_GUIDE.md) to pick a runner, preview the matching tests and run a file, a single case or a suite. For your first host smoke run, prepare the site once using the Quick Setup above. For repeat Docker runs against that site, choose reuse mode.

### ⚛️ GraphQL tests

Product and shared contract selections are in [Common pytest selections](../getting-started/README_TEST_EXECUTION_GUIDE.md#6-run-api-graphql-ui-and-shared-suites). REST and GraphQL use the same provisioned WordPress site. For authentication and writing tests, see the [GraphQL Testing Guide](../development/README_GRAPHQL_TESTING_GUIDE.md).

---

## 🩺Troubleshooting: “0 tests collected”
1. Avoid filters while debugging (`-m`, `-k`, `-q`).
   Run `pytest --collect-only -q tests/`.
2. Confirm package importable (see step 5 above).
3. Check for environment-level filters:
   - Linux/macOS: `echo "$PYTEST_ADDOPTS"`
   - PowerShell: `echo $env:PYTEST_ADDOPTS`
4. Disable third-party plugins if you suspect interference:
```bash
pytest --collect-only -q tests/ -p no:allure_pytest -p no:faker -p no:pytest_metadata
```
5. Look for collection hooks (`pytest_collection_modifyitems`) or `collect_ignore` in `conftest.py` or plugins.
6. Use verbose collect to surface errors:
```bash
pytest --collect-only -vv tests/
```

---

## 🐳 Running with Docker

For most developers, the Makefile provides the recommended interface.

For a first Docker run, follow [Dockerized test execution](../getting-started/README_TEST_EXECUTION_GUIDE.md#3-dockerized-test-execution). Choose managed for a disposable site or reuse to keep the database between runs. The guide covers the default image build, automatic named-stack builds and final teardown.

### 🎭 Playwright UI tests

The project includes a Playwright UI test layer.

The normal `make run` workflow prepares the local environment for both API and
UI testing, including the Playwright browser binaries.

To run the UI suite:

```bash
pytest -m ui
```

To select a browser explicitly:

```bash
pytest -m ui --browser chromium
pytest -m ui --browser firefox
pytest -m ui --browser webkit
```
For interactive debugging:
```bash
pytest -m ui --browser chromium --headed
```

CI runs UI tests headlessly.

For the complete UI architecture and development rules, see:

`docs/development/README_UI_TESTING_GUIDE.md`

---

For named projects, published ports, locks and interrupted runs, see [Docker infrastructure](../ci/README_DOCKER_INFRASTRUCTURE.md#concurrent-worktrees-on-one-machine).

## CI notes (summary)

- GitHub Actions workflows install the development extras:
```bash
python -m pip install -e './EcommerceAPI[dev]'
```
- Pull requests and pushes trigger their configured workflows automatically.
- CI sets `API_ENV=ci`, provisions its own WooCommerce services and credentials, and selects tests through the markers configured in each workflow. See the [CI Architecture Guide](../ci/README_CI_ARCHITECTURE.md) for the current workflow matrix and PR gate.

### Practise reviewing a release

Start with the [six-step QA release assessment](../ci/README_QA_RELEASE_ASSESSMENT.md).
Check a real candidate locally, then use the fictional Staging results to
decide whether 354 passing tests and one failed checkout justify promotion.

### Run Manual Entity Tests in GitHub Actions

1. In the GitHub repository, open **Actions → Manual Entity Tests → Run workflow**.
2. Select the branch you want to test. For an Orders regression run, set **Entity** to `orders` and **Test suite** to `regression`. To run Regression for every entity, set **Entity** to `all`.
3. Click **Run workflow**, then open the new run. For Orders alone, look for the Orders test job. For `all`, follow the separate test job for each entity.
4. When the report jobs finish, open **Summary → Artifacts** and select `report-orders-regression` to inspect Orders. Follow the [instructions for opening the Allure HTML report](../ci/README_CI_ARCHITECTURE.md#open-the-allure-html-report).

---

## Adding tests & fixtures
- Add tests in the appropriate service directory:
```
tests/<service>/api/test_new_feature.py
```
- Name files `test_*.py`, classes `Test*`, functions `test_*`.
- Reuse fixtures in `tests/<service>/conftest.py` or shared fixtures in `tests/shared/` or framework plugins (`EcommerceAPI/plugins/`).
- If adding a new marker, document it under `[tool.pytest.ini_options].markers` in root `pyproject.toml`.

---

## Making changes & PRs

For a domain change, start with the entity's team guide. For shared fixtures, UI journeys or CI, involve the QA platform. When adding a team or entity, update the registry, regenerate CODEOWNERS and run the ownership unit tests. [Ownership and review rules](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews) · [Step by step: assign two entities to one team](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#assign-two-entities-to-one-team)

1. Create a branch:
```bash
git checkout -b feat/short-description
```
2. Run the tests relevant to your change.
3. Commit small, focused changes:
```bash
git add .
git commit -m "fix: short explanation"
git push origin feat/short-description
```
4. Open a PR against `main` (or `develop`) and include:
- What changed and why
- How to run tests locally
- Any CI/Docker impact

---

## Helpful commands & debugging
- Show config & plugins:
```bash
pytest -o log_cli=false --trace-config
```
- List discovered tests:
```bash
pytest --collect-only -q tests/
```
- Run a failing test with full tracebacks:
```bash
pytest tests/customers/api/test_create_customer.py -q -vv
```

---

## Tips & best practices
- Keep extras consistent: use `dev` in `EcommerceAPI/pyproject.toml`.
- Prefer editable install to `pythonpath` entries in pytest config.
- Keep a single repo-level pytest config for discovery consistency.
- Use `.dockerignore` to reduce Docker build context (`.venv/`, `reports/`, `build/`, etc.).

---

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

The pull-request Quality Gate requires both Unit and Preflight jobs to pass;
they run independently in that workflow. The standalone Preflight workflow
also includes a Unit dependency before its Preflight job.

Preflight tests
---------------
Verify offline framework configuration. Live jobs check service readiness after starting their own stack.

Examples:
- logging configuration
- correlation ID and nodeid propagation
- pytest configuration and marker registration

Preflight does not call the live API. API connectivity and REST response
format checks belong to the shared REST contract suite.

Security tests
--------------
Validate authentication and access control behavior.

Example matrix:

4 entities
× 4 HTTP methods
× 3 invalid credential cases
= 48 security tests

Contract tests
-----------------
Validate the API contracts exposed by the framework.

Contract tests are organized by API protocol:

```
tests/shared/contracts/
├── rest/
│   ├── error_schema.py
│   ├── test_response_format.py
│   └── test_api_connectivity.py
└── graphql/
    ├── test_graphql_connectivity.py
    └── test_product_mutation_schema.py
```

The shared REST contract tests check collection endpoint availability and the
basic response format: HTTP 200, JSON content type, and a JSON array. They call
the live WooCommerce API and do not validate each entity's fields. Run them
with `pytest tests/shared/contracts/rest -v`.

GraphQL contract tests validate the GraphQL transport and schema contract,
including endpoint connectivity and the schema required by GraphQL operations.

Contract tests are framework-level tests. They do not belong to a specific
business entity and are executed separately from entity-specific API tests.

When adding a new API protocol, its contract tests should be placed under
the corresponding protocol directory.

------------------------------------------------------------------
