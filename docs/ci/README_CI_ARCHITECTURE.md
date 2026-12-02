# 📚 CI/CD Architecture & Allure Reporting Guide

Your framework has evolved beyond a "simple pytest project." You now have:

- ✅ Layered REST + GraphQL API testing
- ✅ Segmented CI/CD pipelines
- ✅ Dockerized test environments
- ✅ Structured logging
- ✅ Allure reporting with history tracking
- ✅ GitHub Pages publishing
- ✅ Performance & contract testing
- ✅ Smoke validation & security testing
- ✅ Trend/history preservation

Your custom Allure integration implements many advanced reporting concepts.

## 🧭 End-to-End Development & CI/CD Flow

The PR path is coordinated by `pr-validation.yml`. It runs the focused
validation set, then exposes one result — **PR Quality Gate** — for GitHub
branch protection.

```text

Developer
    │
    │ git commit
    ▼
pre-commit
Local fast checks
    │
    ├── #1. Fix trailing whitespace
    ├── #2. Fix EOF newline
    ├── #3. Format code with Black
    ├── #4. Run Flake8
    ├── #5. Run Shared Unit tests
    ├── #6. Run Preflight tests
    └── #7. Block commit if anything fails
    │
    ▼
Push branch / Open Pull Request
    │
    ▼
Pull Request → main
    │
    ▼
pr-validation.yml
    │
    ▼
    ├── PR change impact ─────────────────┐
    │                                     │
    ├── Unit Tests (shared) ──────────────┤
    │                                     │
    ├── Preflight (shared) ───────────────┤
    │                                     │
    ├── Entity Smoke matrix ──────────────┤
    │                                     ├── PR Quality Gate
    ├── Shared Smoke (once) ──────────────┤       │
    │                                     │       ├── FAIL → merge blocked
    └── Curated Entity Integration ───────┘       └── PASS → eligible to merge
    │
    ├── Separate informational PR workflows:
    │       ├── Contract
    │       └── UI (Chromium on eligible/trusted PRs)
    │
    ▼
Branch Protection
    │
    ▼
main
    │
    ├── Full Integration suite (push to main)
    │
    └── Scheduled workflows
            ├── Regression
            ├── Performance
            └── Security

Allure report generation is separate from the PR Quality Gate:
test results → report generation → report artifacts / QA Portal

```

## Run an entity suite on demand

### Manual CI execution

**Choose what to test, directly from GitHub Actions.** A QA engineer can run a
particular business domain and test suite without creating a PR, changing
local configuration, or starting Docker Desktop. GitHub Actions prepares the
WooCommerce environment, runs the selected tests and saves the results.

#### Step 1 — Open the workflow and choose your tests

1. Open the repository's [Actions → Manual Entity Tests](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/manual-entity-tests.yml).
2. Click the green **Run workflow** button in the upper-right corner.
3. Under **Use workflow from**, select the branch to test (for example, `main`).
4. Choose an **Entity** and a **Test suite** from the dropdowns.
5. Click **Run workflow** again to start the execution.
6. Open the new run, for example **Manual regression • orders**, to follow its progress.

GitHub enables manual dispatch once the workflow exists on the default branch.
Starting a run requires write access. See the [GitHub manual workflow guide](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).

| Input | Available choices | What it controls |
|---|---|---|
| Branch | A branch available in the workflow selector | Which revision of the framework is tested |
| Entity | `all`, `customers`, `products`, `orders`, `coupons` | Which business domain(s) to test |
| Test suite | `smoke`, `integration`, `regression`, `performance` | Which pytest marker filters the tests |

For example, select `main`, `orders` and `regression`:

```mermaid
flowchart TD
    A["Actions → Manual Entity Tests"] --> B["Run workflow"]
    B --> C["Branch: main"]
    C --> D["Entity: orders"]
    D --> E["Test suite: regression"]
    E --> F["Run workflow"]
    F --> G["Manual regression • orders"]
```

#### Step 2 — Understand what your selection means

| What you want to test | Entity | Test suite |
|---|---|---|
| Critical customer functionality | `customers` | `smoke` |
| Product regression tests | `products` | `regression` |
| Order integration scenarios | `orders` | `integration` |
| Coupon response times | `coupons` | `performance` |
| Critical functionality across all API entities | `all` | `smoke` |
| Regression across all API entities | `all` | `regression` |

Selecting `orders` + `regression` is equivalent to this pytest selection:

```bash
pytest tests/orders -m regression
```

The path selects the Orders domain; the marker selects its regression tests.
This illustrates the test selection, not the complete CI command. CI also
supplies its environment configuration and reporting options.

Manual Smoke and Integration are not restricted to the curated `pr` subset.
The workflow accepts one entity or `all`, and one suite at a time. It does
not accept an arbitrary list of entities, a single test ID or free-form pytest
arguments. Shared Contract, Security, Preflight and browser UI tests have their
own workflows.

If you prefer the GitHub CLI (authenticated with sufficient access), the same
Orders regression run can be started with:

```bash
gh workflow run manual-entity-tests.yml -f entity=orders -f suite=regression
```

To choose a specific branch explicitly, for example `main`:

```bash
gh workflow run manual-entity-tests.yml --ref main -f entity=orders -f suite=regression
```

#### Step 3 — What happens behind the scenes?

```mermaid
flowchart TD
    A["QA engineer selects orders + regression"] --> B["manual-entity-tests.yml"]
    B --> C["Entity discovery and matrix selection"]
    C --> D["Orders test job"]
    subgraph J["Independent GitHub Actions test job"]
        D --> E["Provision WordPress / WooCommerce and MySQL"]
        E --> F["Host pytest on CI runner: API_ENV=ci"]
        F --> G["Save available Allure results, JUnit XML and logs"]
        G --> H["Clean up the owned Docker stack"]
    end
    G --> I["Report job: generate Allure HTML"]
    I --> K["Workflow run artifacts"]
```

The workflow filters the existing entity matrix rather than creating a separate
workflow for every possible selection. Pytest runs on the GitHub-hosted runner
against Dockerized services; it does not use your local `.venv`, local Docker
stack, or custom test-runner image. Each entity has its own test job, WooCommerce
stack and report job. CI cleans up its stack after testing. Reports are generated
from the available uploaded results, separately from test execution.

#### What happens if you select `all`?

```mermaid
flowchart TD
    A["Manual Entity Tests: all + regression"] --> B["Entity discovery: build matrix"]
    B --> C["Customers: own job, stack and database"]
    B --> P["Products: own job, stack and database"]
    B --> O["Orders: own job, stack and database"]
    B --> Q["Coupons: own job, stack and database"]
    C --> CR["report-customers-regression"]
    P --> PR["report-products-regression"]
    O --> OR["report-orders-regression"]
    Q --> QR["report-coupons-regression"]
```

GitHub creates one independent matrix job per registered entity for the chosen
suite. If one entity fails, the other entity jobs continue. Each entity has a
separate set of artifacts within the same workflow run. Selecting `all` does
not mean running every test in the repository: it means the selected suite
across all registered API entities.

A selected entity with zero matching tests fails its job. When tests fail,
available results and logs are uploaded and the report job can still generate
HTML. Early setup failures or cancellation can leave fewer artifacts.

### Open the Allure HTML report

1. Open the completed run's **Summary** and scroll to **Artifacts**. Click
   `report-orders-regression` to download the generated HTML as a ZIP. For an
   `all` run, choose the `report-<entity>-<suite>` artifact for the entity you
   want to inspect. See the [GitHub artifact download guide](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/download-workflow-artifacts).
2. Open a terminal in the download folder. Extract the entire Orders report
   and enter the folder containing `index.html`:

   ```bash
   python -m zipfile -e report-orders-regression.zip report-orders-regression
   cd report-orders-regression
   ```

3. Start a local server from that folder so the report can load its scripts and data:

   ```bash
   python -m http.server 8000 --bind 127.0.0.1
   ```

4. Open `http://127.0.0.1:8000/` in your browser. Choose **Suites** to inspect
   individual test results. Press **Ctrl+C** in the terminal when finished.

| Artifact (Orders regression example) | Contents | Retention |
|---|---|---|
| `report-orders-regression` | Generated Allure HTML report | 30 days |
| `orders-regression-allure-results` | Raw Allure results | 14 days |
| `orders-regression-junit-results` | JUnit XML | 14 days |
| `orders-regression-structured-logs` | Structured logs | 14 days |

**Manual reports stay in the Actions run.** They do not replace the published
Allure dashboard or update its trend history. See the [Allure Reporting Guide](README_ALLURE.md)
for the reporting architecture.

### Manual execution vs pull-request validation

| | Manual Entity Tests | Pull Request Validation |
|---|---|---|
| Trigger | QA engineer clicks Run workflow (or uses CLI) | PR opened or updated, according to workflow triggers |
| Who selects tests? | QA engineer chooses entity and suite | CI applies the configured PR selections |
| Purpose | On-demand remote testing | Automated validation before merging |
| Required PR Quality Gate | No; manual execution is independent | Yes; the central PR workflow supplies the gate |

A successful manual run is useful evidence, but does not replace the required
PR checks. For other local and remote execution modes, see the
[Test Execution Guide](../getting-started/README_TEST_EXECUTION_GUIDE.md).

## Local Pre-Commit Validation

Before a commit is created, the repository's pre-commit hooks run local quality checks. They help catch formatting, file-integrity, security, and test issues before code is pushed to GitHub.

```mermaid
flowchart TD
    A[Developer runs git commit] --> B[Pre-commit hooks]

    B --> C[File and security checks]
    C --> C1[Remove trailing whitespace]
    C1 --> C2[Ensure newline at end of file]
    C2 --> C3[Validate YAML and JSON]
    C3 --> C4[Check for large files]
    C4 --> C5[Check for merge-conflict markers]
    C5 --> C6[Detect private keys]

    C6 --> D[Code quality checks]
    D --> D1[Format Python code with Black]
    D1 --> D2[Lint Python code with Flake8]

    D2 --> E[Run Shared Unit tests]
    E --> F[Run Preflight tests]

    F --> G{Did every hook pass?}
    G -- No --> H[Commit is blocked]
    G -- Yes --> I[Commit is created]
    I --> J[Push branch and open Pull Request]
```

### Checks performed

| Stage | Checks |
|---|---|
| File and security checks | Trailing whitespace, final newline, YAML/JSON validity, large files, merge-conflict markers, private keys |
| Code quality | Black formatting and Flake8 linting |
| Tests | Shared Unit tests and Preflight tests |

The test hooks run these commands:

```bash
python -m pytest tests/shared/unit_tests -m unit -q
python -m pytest -m preflight -q
```

If a hook fails, the commit is blocked. Fix the reported issue and run `git commit` again.

### Local validation vs. CI validation

The same Shared Unit and Preflight test categories are also executed by the central GitHub Actions PR validation workflow. Locally, pre-commit runs its hooks sequentially as part of the commit process. In CI, Unit and Preflight are separate jobs and can run in parallel with the other PR validation jobs.

```mermaid
flowchart LR
    A[Local: git commit] --> B[Pre-commit hooks]
    B --> C[Shared Unit tests]
    C --> D[Preflight tests]
    D --> E[Commit allowed]

    F[Pull Request] --> G[GitHub Actions: pr-validation.yml]
    G --> H[Unit job]
    G --> I[Preflight job]
    G --> J[Smoke and Integration jobs]
    H --> K[PR Quality Gate]
    I --> K
    J --> K
```



### What each part means

| Component | Responsibility |
|---|---|
| **PR change impact** | Filters the discovered entity matrix using changed paths and test dependencies. |
| **Unit** | Runs isolated shared framework tests. |
| **Preflight** | Checks framework/test-harness readiness without starting the WooCommerce stack. |
| **Entity Smoke** | Runs critical tests for each selected entity. |
| **Shared Smoke** | Runs common framework/application checks once from `tests/shared/`. |
| **Curated Integration** | Runs PR-eligible integration tests for each selected entity. |
| **PR Quality Gate** | Checks that every mandatory dependency completed successfully; it does not execute the tests again. |
| **Allure reporting** | Generates diagnostic reports from uploaded results; report jobs are not inputs to the PR Quality Gate. |
| **Branch protection** | Decides whether GitHub requires the PR Quality Gate before merging. |

**Important:** the workflow, the Quality Gate, and the required status check
are three different things. A workflow runs tests; a gate aggregates their
results; branch protection decides whether that gate blocks a merge.

The repository's documented branch-protection policy requires the single
**PR Quality Gate** check rather than individual Smoke and Integration jobs.
Contract and UI are informational under this policy. Human review is a separate
requirement, explained in the next section.

---

## Domain ownership and code reviews

### Domain ownership, team responsibilities and CODEOWNERS

**Ownership answers who is responsible for a part of the framework. Branch
protection answers what must happen before a PR can be merged.** They work
alongside automated CI validation; neither replaces the other.

#### Current ownership model

| Business domain | Logical team | Current GitHub code owner |
|---|---|---|
| Customers | Commerce | `@Kwakic` |
| Products | Catalog | `@Kwakic` |
| Orders | Purchase | `@Kwakic` |
| Coupons | Promo | `@Kwakic` |
| Shared framework, CI, infrastructure | QA Platform | `@Kwakic` |

The logical teams represent engineering responsibilities, not five separate
GitHub accounts or actual organization teams in this personal repository.
All five currently map to the same GitHub account. In an enterprise, each
logical team could map to its own eligible GitHub organization team or users.

| Component | Responsibility |
|---|---|
| Entity registry and ownership metadata | Identifies the business domains, their logical teams and ownership |
| `.github/CODEOWNERS` | Maps repository paths to eligible GitHub code owners for review requests |
| Shared Unit checks | Validate the generated ownership rules as part of PR validation |
| `pr-validation.yml` | Executes the configured mandatory automated checks and exposes `PR Quality Gate` |
| GitHub branch protection | Enforces required status checks and, when configured, human/code-owner approvals |

CODEOWNERS is generated from the framework's ownership model. Keep the
source metadata and generated file consistent. See the
[Entity Discovery Architecture Guide](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)
for the detailed ownership rules and maintenance process.

### How Phase 3 would work in an enterprise

Imagine a developer changes a test under `tests/customers/` and opens a PR
against `main`. GitHub uses the CODEOWNERS rules from the PR's base branch to
identify the appropriate code owner. In an enterprise configuration with real
team membership and required owner reviews, the Commerce team is responsible
for reviewing that change. CI independently runs the required PR tests.

```mermaid
flowchart TD
    A["Developer or QA creates a PR: modifies tests/customers/"] --> B["CODEOWNERS identifies Commerce team"]
    A --> C["Automated validation: CI runs required tests"]
    B --> D["Human validation: Commerce team reviews changes"]
    D --> E["Code-owner approval"]
    C --> F["PR Quality Gate passed"]
    E --> G{"Branch protection: both requirements satisfied?"}
    F --> G
    G -->|Yes| H["Ready to merge, if other requirements are met"]
    G -->|No| I["Merge blocked until requirements are met"]
```
> Note:
> * CODEOWNERS identifies WHO should review the code.
> * Human validation is the actual review performed by that person.
> * Code-owner approval is the result of that review.
>
>The reviewer must be: Someone other than the PR author.
> An eligible code owner of the modified files. An eligible code owner of the modified files


A green PR Quality Gate does not mean that a code owner has approved the
changes. Similarly, a human approval does not mean that CI passed. With both
requirements enforced, GitHub requires both before allowing the merge.

#### Where is the review policy configured?

CODEOWNERS defines who should review a change; GitHub branch protection
determines whether those approvals are required. The `PR Quality Gate`
remains the required automated check, independent of human review.

All logical teams currently map to `@Kwakic`. A PR author cannot approve
their own PR, so mandatory independent code-owner review requires another
eligible owner for the affected paths. A passing CI gate cannot substitute
for that approval.

See the [GitHub Production Settings Guide](README_GITHUB_PRODUCTION_SETTINGS.md)
for the enterprise baseline, the repository's latest branch-protection
settings, approval scenarios and the optional solo-maintainer alternative.
That guide is the authoritative reference for merge policy; GitHub settings
can change independently of the workflow files.

---

# 🎯 1. CI/CD Philosophy

Your pipelines should answer **one specific question each**:

| Workflow | Question | Purpose |
|----------|----------|---------|
| **pr-validation.yml** | Is this PR safe to merge? | Coordinates Unit, Preflight, entity/shared Smoke, and curated Integration; exposes PR Quality Gate |\n| **preflight.yml** | Is the test harness healthy? | Standalone preflight workflow where configured; the central PR workflow also runs Preflight |
| **smoke.yml** | Are critical API paths healthy? | Smoke suite for entity and shared framework checks on its configured triggers |
| **contract.yml** | Did the REST/GraphQL API contract or schema change? | Contract validation; diagnostics |
| **integration.yml** | Do entity integration scenarios work? | Broader entity-scoped Integration suite on its configured triggers; PR uses a curated subset in `pr-validation.yml` |
| **regression.yml** | Did we break anything? | Full coverage; trends & history |
| **performance.yml** | Is the system getting slower? | Latency tracking; SLA validation |
| **security.yml** | Are auth/permission rules still safe? | Auth boundaries; internal audit |
| **ui.yml** | Can users complete critical browser-based journeys? | Playwright UI validation; cross-browser coverage |

### GitHub Actions dependency updates

The repository configures Dependabot in `.github/dependabot.yml` to check the
`github-actions` ecosystem at the repository root once a week. It opens a pull
request when it finds a newer action version; it does not merge the update
automatically. External actions are pinned to full commit SHAs, and Dependabot
updates both the SHA and its version comment. The configuration allows up to
five open update PRs at a time.

These version-update PRs change the action implementation referenced by a
workflow, not the Python or Java runtime version selected by the project.

For each update PR:

1. Review **Files changed** to confirm which action reference is changing.
2. Wait for the required checks. Dependabot PRs can show skipped jobs; that is
   expected for work that requires repository secrets.
3. Merge when the required checks pass. The merged change triggers workflows on
   `main`, where the full trusted test configuration runs.

GitHub does not provide regular **Actions secrets** to Dependabot-triggered
workflows; those runs can access only **Dependabot secrets**. This repository's
Playwright UI suite requires the `UI_CUSTOMER_*` Actions secrets to seed test
accounts, so `ui.yml` skips the UI test and report jobs for Dependabot PRs. UI
tests still run for eligible human pull requests, pushes to `main`, and manual
runs. The credentials are not missing from the repository; the bot-triggered
run is intentionally not given access to them.

If a Dependabot run fails in the UI seeding step, check whether the PR was
opened by Dependabot before changing or recreating the customer secrets. For
this repository, the intended response is to keep the secrets in Actions and
let the UI suite run after the update is merged to `main`.

The current config also requests the `dependencies` and `github-actions`
labels. Those labels must exist in the repository; missing labels produce a
Dependabot comment but do not fail the checks. Create the labels or remove
them from `.github/dependabot.yml`.



## 🚨 Environment Gate (Runtime Validation)

All test workflows that use the API rely on shared **environment validation** performed by the API client fixtures.

This validation runs at the start of the relevant pytest session when API client fixtures are required:

- API is reachable
- Credentials are valid
- Environment is correctly configured

If validation fails:

- The job exits immediately
- No tests are executed
- Exit code `10` is used to distinguish infra failures from test failures

### Why this design

- Avoids adding a dedicated CI stage
- Eliminates redundant checks
- Reduces CI runtime cost
- Prevents noisy test failures

### CI Observability

CI systems can detect environment failures via exit code:

```bash
if [ $? -eq 10 ]; then
  echo "🚨 Environment failure"
fi
```

### Why Segmentation Matters

Splitting pipelines by intent because:

- **⚡ Faster feedback** — Developers get PR results in 1–3 min, not 20+ min
- **📊 Cleaner dashboards** — Operational suites publish their Allure reports to GitHub Pages. Manual Entity Tests keep reports with the run.
- **📈 Stable trends** — Regression always runs the same tests (not mix of preflight + smoke + contract)
- **👥 Easier ownership** — Each team owns specific workflow
- **💰 Lower CI costs** — Don't run heavy tests on every PR
- **🔍 Clearer debugging** — Failed job = clear root cause

---

# 2. Recommended Workflow Architecture

## 🏛️ Repository Architecture

```text
├──.github/                                          ← CI/CD & GitHub Actions
│     ├── workflows/                                 ← GitHub Actions workflows
│     │     ├── manual-entity-tests.yml              ← On-demand entity and suite selection
│     │     ├── smoke.yml                            ← Smoke test pipeline
│     │     ├── integration.yml                      ← Integration test pipeline
│     │     ├── regression.yml                       ← Regression test pipeline
│     │     ├── performance.yml                      ← Performance test pipeline
│     │     ├── contract.yml                         ← Contract test pipeline
│     │     ├── preflight.yml                        ← Pre-flight checks
│     │     ├── e2e.yml                              ← Future development
│     │     ├── ui.yml                               ← Playwright UI tests pipeline
│     │     ├── security.yml                         ← Security test pipeline
│     │     ├── dashboard-publisher.yml              ← Allure dashboard publishing
│     │     ├── reusable-test-runner.yml             ← Reusable test execution
│     │     └── reusable-allure-report.yml           ← Reusable report generation
│     │
│     ├── actions/                                   ← Custom GitHub Actions
│     │     ├── setup-python-project/
│     │     │   └── action.yml                       ← Python project setup
│     │     ├── configure-ci-env/
│     │     │   └── action.yml                       ← CI environment setup
│     │     ├── docker-cleanup/
│     │     │   └── action.yml                       ← Docker cleanup action
│     │     └── setup-woocommerce/
│     │         └── action.yml                       ← WooCommerce container setup
│     │
│     ├── scripts/
│     │     ├── generate_matrix.py                   ← Generate test matrix
│     │     └── __init__.py
│     │
│     └── portal/                                    ← Allure portal configuration
│           ├── style.css                            ← Portal styling
│           ├── generate_portal.py                   ← Generate Allure portal
│           └── __init__.py
```

---

# 🌍 Environment Selection

The framework supports multiple execution environments. The selected environment determines which API endpoint is used during test execution.

| Execution Context | `API_ENV` | Description |
|-------------------|-----------|-------------|
| Existing WAMP site | `local` | Host pytest runs REST tests against the manually provisioned site at `localhost:8888/kwakiweb`; no Docker orchestration |
| Docker host-based | `test` | Host pytest targets Compose WordPress at `localhost:8080`; `.env` supplies Docker credentials and database settings |
| Docker containerized | `docker` | The custom test-runner container uses Compose service DNS (`wordpress`, `db`) |
| GitHub Actions | `ci` | Hosted-runner pytest targets the Compose WordPress service through `localhost:8080` |
| Shared development server | `dev` | Shared development environment |
| Staging | `staging` | Pre-production environment |
| Production | `prod` | Production environment |

Docker Compose provides exactly three services: `wordpress` (WordPress with
the WooCommerce plugin), `db` (MySQL), and `wpcli` (WP-CLI). WooCommerce is
not a separate container. The Docker profiles use this stack; WAMP is an
existing external WordPress/WooCommerce installation.

`API_ENV=local` loads the ignored `.env.wamp` file only. The other local Docker
profiles load `.env`; GitHub Actions supplies its credentials and database
settings through the workflow environment. WAMP currently supports REST API
tests only; GraphQL and UI suites use the provisioned Docker/CI environments.

All GitHub Actions workflows obtain their environment
configuration exclusively through the reusable
configure-ci-env composite action.

This guarantees consistent `API_ENV` selection across
Smoke, Integration, Regression, Performance,
Contract, Security and Preflight workflows.

---

### Why `.env` no longer contains `WC_API_URL`

Previous framework versions stored the API endpoint in `.env`.

The framework now resolves the endpoint dynamically from
`API_ENV` and the entity configuration (`config_<entity>.py`).

As a result:

- `.env` stores Docker host-based credentials and database settings.
- `.env.wamp` stores the separate WAMP credentials and database settings.
- Entity configuration owns endpoint mappings.
- Changing environments requires only changing `API_ENV`.

This removes duplicated configuration and keeps infrastructure
selection independent from authentication.

---


## 🌱 Local Bootstrap Architecture

The framework automatically provisions a complete WooCommerce testing
environment for local development.

The bootstrap process intentionally separates responsibilities so that
each component has a single, well-defined purpose.

### Bootstrap flow

```text
make run
    │
    ▼
Create .env (if missing)
    │
    ▼
Start Docker services
    │
    ▼
Bootstrap WordPress
    │
    ▼
Install WooCommerce
    │
    ▼
Generate fresh REST API credentials
    │
    ▼
write_env_credentials.sh
    │
    ▼
Update .env
    │
    ▼
pytest
```

### Component responsibilities

**Makefile**

- Creates `.env` from `.env.example` when necessary
- Starts Docker
- Orchestrates the complete bootstrap process
- Installs the repository Git pre-commit hook so fresh clones automatically
  enable the local pre-commit checks

**setup.sh**

- Installs WordPress
- Ensures WooCommerce is installed and active
- Enables Cash on Delivery as the payment method required by checkout UI tests
- Enables WooCommerce customer registration
- Ensures WPGraphQL and WPGraphQL for WooCommerce are installed and active
- Waits for REST and GraphQL readiness
- Generates fresh WooCommerce REST API credentials
- Provisions the WordPress Application Password used for authenticated GraphQL operations
- Outputs credentials in a machine-readable format

**write_env_credentials.sh**

- Updates only `WC_KEY` and `WC_SECRET`
- Preserves all existing developer configuration
- Never modifies endpoint configuration

This separation allows the same bootstrap script to be reused unchanged by both local development and GitHub Actions.

The shared bootstrap also provisions deterministic UI customer state through
`seed_test_users.sh`. Customer A's saved billing and shipping address is part
of that baseline because the authenticated checkout UI tests depend on it.
Therefore a clean CI environment does not rely on a previous UI test to create
Customer A's checkout address.

### Local bootstrap sequence

The responsibilities are deliberately split between the Makefile and `setup.sh`:

```text
make run
   │
   ├── ensure-env
   │      └── create .env from .env.example if needed
   │
   ├── docker compose up
   │
   ├── make setup
   │      │
   │      ├── scripts/setup.sh
   │      │      ├── WordPress
   │      │      ├── WooCommerce
   │      │      ├── Cash on Delivery
   │      │      ├── customer registration
   │      │      ├── permalinks
   │      │      ├── REST / GraphQL
   │      │      └── API credentials
   │      │
   │      ├── write_env_credentials.sh
   │      ├── seed_test_products.sh
   │      └── seed_test_users.sh
   │
   ├── install
   │      ├── Python development dependencies
   │      ├── Playwright browsers
   │      └── pre-commit Git hook
   │
   └── test
```

The **Git hook installation is developer tooling**, not WooCommerce
environment provisioning. The hook is installed by the Makefile so a fresh
clone does not require the developer to run `pre-commit install` manually.

The **Cash on Delivery configuration is test-environment provisioning**, so
it belongs in `setup.sh` and is therefore applied both locally and in CI.

---

### 🖥️ Windows (Git Bash)

Git Bash automatically rewrites Unix paths passed to Docker.

For WP-CLI commands this may transform

```
/var/www/html
```

into

```
C:/Program Files/Git/var/www/html
```

causing WordPress bootstrap to fail.

The framework automatically disables path conversion by setting

```
MSYS_NO_PATHCONV=1
```

before executing Docker Compose commands.

Linux, macOS and GitHub Actions are unaffected.

---

## 👉 Recommended Usage

| Where | `API_ENV` |
|-------|-----------|
| Local development | `test` |
| GitHub Actions | `ci` |
| Docker-native execution | `docker` |

> **Note**
> - All GitHub Actions workflows use `API_ENV=ci`.
> - Developers should normally use `API_ENV=test` when running tests locally.

---

## 🔗 Backward Compatibility

The framework primarily uses the `API_ENV` environment variable to select the execution environment.

For compatibility with older framework versions, the legacy `ENV` variable is still accepted as a fallback.

The active environment is resolved using:

```python
os.getenv("API_ENV") or os.getenv("ENV", "test")
```

New projects should always use `API_ENV`.

---

## 📊 Reporting Strategy

Public Allure reports are organized in two ways:

1. **API reports** are organized by **entity** and then **test suite**:
   `customers/smoke`, `products/integration`, etc.
2. **UI / Playwright** is a standalone report at `/ui` because UI tests
   validate user-facing behaviour rather than an individual API entity.

This mirrors the framework's domain-driven architecture while keeping the
standalone UI testing domain independent from the API entity matrix.

---

## 🔀 CI Flow

```text
                         GitHub Actions
                               │
              ┌────────────────┴────────────────┐
              │                                 │
       Entity workflows                   Shared workflows
              │                                 │
       entity discovery                 Preflight / Contract / Security
              │                                 │
       build entity matrix                    │
              │                                 │
       ┌──────┼──────┐                         │
       ▼      ▼      ▼                         │
     Smoke Integration Regression             │
       │      │      │                         │
       └──────┼──────┘                         │
              │                                 │
              └────────────┬────────────────────┘
                           ▼
                reusable-test-runner.yml
                           │
                ┌──────────┴──────────┐
                ▼                     ▼
       Entity Allure reports    Shared artifacts
                │
                ▼
       reusable-allure-report.yml
                │
                ▼
       dashboard-publisher.yml
                │
                ▼
            GitHub Pages

```
The matrix carries each entity's registered team and tier. Missing ownership fails discovery with a configuration error. The shared Unit job checks the generated CODEOWNERS rules as part of the existing PR Quality Gate. GitHub uses CODEOWNERS to identify eligible reviewers, while repository settings determine whether approval is mandatory. See [Domain ownership and code reviews](#domain-ownership-and-code-reviews). [Ownership and review rules](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)

---

## ⚡ Parallel pytest execution

Every workflow that calls `reusable-test-runner.yml` runs pytest with
`-n auto`. The shared `pytest_workers` input defaults to `auto`, and the
project's `pytest-xdist[psutil]` development dependency selects the available
physical CPU count on the runner.

This is a second layer of concurrency. GitHub Actions matrices split work
between jobs, while xdist runs tests concurrently inside each job:

```text
GitHub Actions matrix job
        │
        └── pytest -n auto
              ├── worker 1
              ├── worker 2
              └── worker N
```

Parallel execution requires tests to own their mutable data. Customers,
products, carts, orders, review data, and other mutable resources must not be
shared across workers or depend on execution order.

A workflow can limit its worker count when a suite has a deliberate resource
constraint:

```yaml
with:
  pytest_workers: "1"
```

---

## 🤖 GitHub Pages limitation

GitHub Pages accepts only one deployment at a time.

Test workflows upload their reports as run artifacts. The single
`dashboard-publisher.yml` workflow downloads those artifacts and serializes
publishing through a concurrency group, so test workflows never write to the
`gh-pages` branch directly.

This is a GitHub Pages platform limitation rather than a framework limitation.

Before downloading artifacts, the publisher verifies that the source run came
from an approved report workflow on this repository's default branch. This is
important because the publisher has permission to update `gh-pages`, while a
pull request's test artifacts are untrusted input.

The publisher lists the source run's `report-*` artifacts before downloading.
The downloader extracts a single artifact into the download root and multiple
artifacts into named subdirectories. The site builder validates each expected
report's HTML entry point, assets and Allure summary before staging updates.
Missing or invalid reports stop deployment, leaving the published site in
place. The builder retains unrelated reports and their history and records
the updated report paths and source run in `build.json`. Each updated report
also gets its own publication timestamp. [Read the QA Portal](README_ALLURE.md#read-the-qa-portal)

Environments commonly publish reports to dedicated artifact
repositories or static hosting platforms (Azure Storage, Amazon S3,
Artifactory, Nexus, internal web servers, etc.), where this limitation
does not exist.

1. [x] Framework owns discovery.
2. [x] Framework owns metadata.
3. [x] GitHub Actions consumes metadata.
4. [x] Deployment is independent.
5. [x] Reports are organized as:

```
customers/
    smoke/
    integration/
    regression/
    performance/
```

GitHub Pages deployments are serialized by the workflow's publisher
concurrency group. If a report artifact needs to be republished manually, run
`Deploy GitHub Pages 🚀` from the default branch and provide the source run ID.

---
## 🎨 Design principles

The CI/CD platform follows six principles:

1. The framework is the single source of truth.
2. Framework entities are centrally registered.
3. GitHub Actions orchestrates, it does not own metadata.
4. Every workflow answers one specific quality question.
5. Workflows remain independently executable.
6. Public dashboards are reserved for operational test suites
   (Smoke, Integration, Regression, Performance and UI / Playwright).

---
## 🧬 Entity vs Shared Test Suites

The framework contains two categories of automated test suites.

### 1. Entity Suites

Entity suites execute independently for each discovered framework entity.

Examples:

- Smoke
- Integration
- Regression
- Performance

The operational workflows use the framework entity registry and execute once per supported entity. **Manual Entity Tests** filters the same matrix to the requested selection.

Each entity receives its own:

- workflow execution
- artifacts
- Allure history
- GitHub Pages report (when enabled)

This approach keeps reports isolated and allows every microservice to own its own quality metrics.

---

### 2. Shared Framework Suites

Shared Framework suites validate the testing framework or platform itself rather than individual business entities.

Examples:

- Unit
- Preflight
- Contract
- Security

These workflows execute once for the entire framework.

These workflows intentionally do not use framework entity discovery because they validate the testing framework itself
rather than individual business domains.

Typical validations include:

- isolated framework logic
- framework startup
- authentication
- API contracts
- schema validation
- environment configuration

For this reason, their workflow summary displays:

```text
Scope: Shared Framework
```

instead of:

```text
Entity: customers
```
---

### 📍 Missing Allure Artifacts

During framework development, some discovered entities may not yet contain
implemented tests.

In this situation, the reusable test runner intentionally skips test
execution for that entity, so no Allure results artifact is produced.

The reusable report workflow still attempts to download the expected
artifact. GitHub Actions may therefore display an **"Artifact not found"**
annotation before the workflow detects the missing artifact.

The workflow then converts this expected condition into a clean report
summary, for example:

```text
Report Summary

Entity: orders
Status: SKIPPED
Reason: No Allure results artifact found
```

This behaviour is expected and does **not** indicate a CI failure.

As additional entities gain test coverage, the corresponding Allure
artifacts will be generated automatically and the annotations will
disappear without requiring workflow changes.


---

## 2.1 Unit Tests + Preflight Checks ⚡

The standalone `preflight.yml` workflow runs shared unit tests before framework
preflight; its `preflight` job depends on the `unit` job. In the central
`pr-validation.yml` pull-request workflow, Unit and Preflight run as independent
jobs, and both must pass for the PR Quality Gate. GitHub Actions is the
supported CI platform for this repository; the remaining GitLab configuration
and examples are legacy and are not part of the active CI process.

### Unit tests

The unit suite lives under `tests/shared/unit_tests/` and uses the `unit`
pytest marker. It covers isolated client retry, factory, and ownership logic
without starting WooCommerce, Docker, MySQL, or making network requests.

```bash
pytest tests/shared/unit_tests -m unit -v
```

### Preflight checks

#### Purpose
Ultra-fast validation before expensive infrastructure tests (it checks framework sanity).

#### What It Tests
- Framework imports & boot
- Environment loading & configuration
- Fixture sanity checks
- Pytest configuration and framework logging

#### Typical Runtime
**1–3 minutes**

#### Pytest Command
```bash
 pytest \
   -m "preflight" \
   -ra \
   -v \
   --maxfail=1 \
   --durations=5 \
   --clean-alluredir \
   --junitxml=reports/junit/results.xml \
   --alluredir=reports/allure-results
```

#### Triggers
```yaml
on:
  pull_request:          # Every PR
  workflow_dispatch:     # Manual
```

#### Allure Report?
❌ **NO** — Operationally low-value for dashboards

#### GitHub Pages?
❌ **NO** — Skip report generation entirely

#### Artifacts produced during runtime?
✅ **YES**
* `preflight-allure-results/` — Diagnostic raw data
* `preflight-structured-logs/` — Structured logs for troubleshooting
* `preflight-junit-results/` — A structured text file (XML) listing all tests and their results

#### Key CI Variables
```yaml
# Minimal setup — no Docker needed
cache: pip  # Critical for speed
```

#### Report Structure
- **Dashboard location:** `https://username.github.io/repo/`
  (Each implemented entity publishes its own report. As new entities are added to the framework, reports become
available automatically.)
- **Badge:** Shows last smoke run status

#### Why This Configuration?
- **PR-only trigger** ensures developers get instant feedback
- **No Docker** means no infrastructure spin-up delays
- **No Allure** keeps dashboard clean (preflight is developer-focused, not operational)
- **`--maxfail=1`** stops immediately on first failure (fail-fast)

---

## 2.2 smoke.yml (Critical business validation) 🔥

### Purpose
Validate critical business paths. Powers README badge & deployment gate.

### What It Tests
- Customer creation/retrieval/update
- Login & authentication flows
- Order placement & retrieval
- Essential business endpoints

### Typical Runtime
**3–10 minutes**

### Pytest Command
```bash
pytest \
  -m "smoke" \
  -ra \
  --durations=10 \
  --maxfail=3 \
  --clean-alluredir \
  --junitxml=reports/junit/results.xml \
  --alluredir=reports/allure-results
```

### Triggers

```yaml
on:
  pull_request:
    branches: [ main ]    # PR quality gate

  push:
    branches: [ main ]    # Post-merge validation

  workflow_dispatch:      # Manual
```

### Trigger Strategy

Smoke tests run in two CI contexts:

* **Pull requests targeting `main`**
  * Validate critical business paths before merge
  * Act as a PR quality gate
  * Provide fast feedback on application changes

* **Pushes to `main`**
  * Validate the merged code
  * Provide deployment confidence
  * Power the README status badge

This ensures critical business flows are validated both before and after merge.

### Allure Report?
✅ **YES** — Publishes to GitHub Pages

### GitHub Pages?
✅ **YES** — Powers `README.md` badge

### Artifacts produced during runtime?
✅ **YES**
* `smoke-allure-reports/` — Interactive HTML dashboard
* `smoke-allure-results/` — Diagnostic raw data
* `smoke-structured-logs/` — Structured logs for troubleshooting
* `smoke-junit-results/` — A structured text file (XML) listing all tests and their results


### Key CI Variables
```yaml
AUTO_ALLURE_REPORT=false
ENABLE_STRUCTURED_LOGS=true
STRICT_ENTITY_DISCOVERY=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```

### Report Structure
- **Dashboard location:** `https://username.github.io/repo/customers/smoke`
  - (Currently only the Customers entity publishes public reports. As additional entities are implemented, reports will be available under /orders/, /products/, /coupons/, etc.)
- **History:** Tracks run-to-run pass/fail trends
- **Badge:** Shows last smoke run status

### Why This Configuration?
- **Push to main only** ensures stable test population for trends
- **Allure + Pages** provides operational visibility & confidence signal
- **Maxfail=3** prevents cascading failures (stops after 3rd failure)
- **Structured logs** enable deep diagnostics on failures

---

## 2.3 integration.yml (API + Database validation) 🔗

### Purpose

Validate full API + database integration behavior across services.

**This suite verifies that:**

* API operations correctly persist data
* Database state matches API responses
* Cross-layer consistency is maintained
* End-to-end business flows work correctly

### What It Tests

* API + DB consistency validation
* DAO layer verification
* Timestamp synchronization
* CRUD lifecycle validation
* End-to-end entity workflows
* State persistence correctness

### Typical Runtime

**5–20 minutes**

### Pytest Command

```bash
pytest \
  -m "integration" \
  -ra \
  --durations=15 \
  --clean-alluredir \
  --junitxml=reports/junit/results.xml \
  --alluredir=reports/allure-results
```



### Triggers

```yaml
on:
  pull_request:
    branches: [ main ]    # PR integration validation

  push:
    branches: [ main ]    # Post-merge validation

  workflow_dispatch:      # Manual
```
### Trigger Strategy

The central `pr-validation.yml` workflow runs a **curated, explicitly PR-marked**
Integration subset for each entity selected by PR change impact. The broader Integration suite
runs on the workflow's configured post-merge and manual triggers.

* **Pull requests**
  * Run `integration and pr and not smoke` for the selected entity scope.
  * Keep the PR feedback set smaller and deliberate.
  * Feed the results into the central `PR Quality Gate`.
* **Pushes to `main` / manual runs**
  * Run the broader entity Integration selection.
  * Validate the merged code and maintain deeper integration coverage.

This separates fast merge-time validation from broader post-merge/manual
coverage. The workflow selector determines which tests execute; branch
protection determines whether the central gate is mandatory for merging.

For this project, the recommended production configuration is to make
integration tests a `required PR check` once the suite is stable.


### Allure Report?

✅ **YES** — Published to GitHub Pages

### GitHub Pages?

✅ **YES** — Separate dashboard at `/integration`

### Artifacts produced during runtime?

✅ **YES**

* `integration-allure-report/` — Interactive HTML dashboard
* `integration-allure-results/` — Raw Allure diagnostics
* `integration-structured-logs/` — Structured framework logs
* `integration-junit-results/` — JUnit XML results

### Key CI Variables

```yaml
AUTO_ALLURE_REPORT=false
ENABLE_STRUCTURED_LOGS=true
STRICT_ENTITY_DISCOVERY=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```

### Report Structure

* **Dashboard location:** `https://username.github.io/repo/customers/integration`
* **History enabled** for trend analysis
* **Separate from smoke/regression** to avoid trend contamination

### Why This Configuration?

* Integration tests are heavier than smoke tests
* DB verification benefits strongly from Allure diagnostics
* Separate trends help isolate integration instability
* Structured logs provide API + DB correlation visibility


---
## 2.4 contract.yml 📋

### Purpose
Validate REST and GraphQL API contracts and response schemas before regression runs.

REST and GraphQL contract tests run through the same shared `contract.yml` workflow; GraphQL does not require a separate CI workflow.

### What It Tests
- REST API contract validation
- GraphQL API contract validation
- JSON schema validation
- GraphQL response and type validation
- Required/immutable field validation
- Response structure correctness
- API contract compatibility

### Typical Runtime
**5–15 minutes**

### Pytest Command
```bash
pytest \
 -m "contract" \
 -ra \
 --durations=10 \
 --clean-alluredir \
 --junitxml=reports/junit/results.xml \
 --alluredir=reports/allure-results
```

### Triggers

```yaml
on:
  pull_request:
    branches: [ main ]    # PR contract validation

  push:
    branches: [ main ]    # Post-merge validation

  workflow_dispatch:      # Manual
```
### Trigger Strategy

Contract tests run on both pull requests and pushes to main.

* Pull requests
  * Validate REST and GraphQL contracts before merge
  * Detect schema and response-structure changes early
  * Protect API compatibility
* Pushes to main
  * Validate the merged API contract
  * Maintain post-merge confidence
  * Preserve diagnostic artifacts for troubleshooting

Contract validation should be configured as a **required PR check.**

A contract failure indicates that an API change may be incompatible
with its consumers and should therefore prevent the pull request from
being merged.


### Allure Report?
⚠️ **Artifact only** — Contract validation remains internal and is intentionally not published to GitHub Pages.

### GitHub Pages?
❌ **NO** — Not for public dashboard

### Artifacts produced during runtime?
✅ **YES**
* `contract-allure-results/` — Diagnostic raw data
* `contract-structured-logs/` — Structured logs for troubleshooting
* `contract-junit-results/` — A structured text file (XML) listing all tests and their results

### Key CI Variables
```yaml
ENABLE_STRUCTURED_LOGS=true
API_ENV=ci
SESSION_ID=${{ github.run_id }}
```

### Report Structure
- **Dashboard location:** `https://username.github.io/repo/`
- **Badge:** Shows last smoke run status

### Why This Configuration?
- **Push trigger** catches REST and GraphQL contract changes early
- **No public Allure** keeps dashboard focused on operational metrics
- **Artifacts only** allow developers to debug REST and GraphQL contract failures
- **Structured logs** provide detailed request/response data

---

## 2.5 regression.yml (Full functional validation) 🔬

### Purpose
Full comprehensive testing. Powers historical trend analysis & nightly validation.

### What It Tests
- **All** CRUD operations (create, read, update, delete)
- Positive & negative scenarios
- Edge cases & error handling
- Database consistency checks
- Bulk operations
- Integration flows
- Contract validation
- Business rule validation

### Typical Runtime
**Long** (20–60 min depending on suite)

### Pytest Command
```bash
pytest \
  -m "regression" \
  -ra \
  --durations=20 \
  --clean-alluredir \
  --junitxml=reports/junit/results.xml \
  --alluredir=reports/allure-results
```

### Triggers
```yaml
on:
  schedule:
    - cron: "0 2 * * *"  # Daily 2 AM UTC
  workflow_dispatch:      # Manual
```

### Allure Report?
✅ **YES** — Historical dashboard critical for trends

### GitHub Pages?
✅ **YES** — Separate from smoke at `/regression`

### Artifacts produced during runtime?
✅ **YES**
* `regression-allure-reports/` — Interactive HTML dashboard
* `regression-allure-results/` — Diagnostic raw data
* `regression-structured-logs/` — Structured logs for troubleshooting
* `regression-junit-results/` — A structured text file (XML) listing all tests and their results


### Key CI Variables
```yaml
ENABLE_STRUCTURED_LOGS=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```

### Report Structure
- **Dashboard location:** `https://username.github.io/repo/customers/regression`
- **History:** Full trend analysis enabled
- **Separate from smoke** to maintain distinct trend graphs
- **Badge:** Shows last smoke run status


### Why This Configuration?
- **Nightly schedule** keeps costs low while maintaining coverage
- **Separate destination_dir** prevents smoke/regression trends from mixing
- **Long timeout acceptable** (no developer waiting)
- **Allure + history** enables performance trending & flaky test detection

---

## 2.6 performance.yml (Performance trends) ⏱️

### Purpose
Track API latency & response times over time. Detect performance regressions early.

### What It Tests
- Entity-specific response-time summaries and configured thresholds. Current
  suites report average and approximate P95.
- Changes in response-time trends across runs
- Request failures and suspicious measurements

The customer benchmark sends three warm-up requests, then measures thirty
customer-list requests one at a time. Warm-up requests are excluded from the
summary. This is a response-time trend check; it does not simulate concurrent
users or measure throughput. Use a dedicated load-testing tool for those goals.

### Typical Runtime
**Varies** with the entity profiles, request latency, and any iteration override.

### Pytest Command
```bash
pytest \
  -m "performance" \
  -ra \
  --durations=20 \
  --clean-alluredir \
  --junitxml=reports/junit/results.xml \
  --alluredir=reports/allure-results
```

### Environment Variables
```yaml
ENABLE_STRUCTURED_LOGS=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```

`PERF_ITERATIONS` is an optional global override. When it is unset, each
performance test uses the request count in its own profile. For example,
`PERF_ITERATIONS=40 pytest -m performance` runs forty measured requests per
test; warm-up requests remain excluded where the profile defines them.

### Triggers
```yaml
on:
  schedule:
    - cron: "0 4 * * 0"  # Sunday 4 AM UTC
  workflow_dispatch:      # Manual
```

### Allure Report?
✅ **YES** — Trend graphs mandatory for performance

### GitHub Pages?
✅ **YES** — Separate dashboard at `/performance`

### Artifacts produced during runtime?
✅ **YES**
* `performance-allure-reports/` — Interactive HTML dashboard
* `performance-allure-results/` — Diagnostic raw data
* `performance-structured-logs/` — Structured logs for troubleshooting
* `performance-junit-results/` — A structured text file (XML) listing all tests and their results


### Report Structure
- **Dashboard location:** `https://username.github.io/repo/customers/performance`
- **Metrics tracked:** Response times, durations, outliers
- **History enabled** for response-time trend comparisons
- **Badge:** Shows last smoke run status

### Why This Configuration?
- **Weekly schedule** (Sunday) reduces costs while catching degradation
- **Profile-based sample counts** make repeat runs easier to compare
- **Average and approximate P95** highlight broad response-time changes; treat
  them as trend signals, not formal service-level or load-test measurements
- **Separate destination** keeps performance trends isolated
- **Structured logs** capture detailed request/response data

---

## 2.7 security.yml 🔒

### Purpose
Validate authorization & authentication boundaries. Internal audit only (no public dashboard).

### What It Tests
- Invalid credentials rejection
- Missing permissions enforcement
- Token expiration handling
- Auth bypass prevention attempts
- Role-based access control

### Typical Runtime
**5–20 minutes**

### Pytest Command
```bash
pytest \
  -m "security" \
  -ra \
  --durations=10 \
  --clean-alluredir \
  --junitxml=reports/junit/results.xml \
  --alluredir=reports/allure-results
```

### Triggers
```yaml
on:
  schedule:
    - cron: "0 3 * * 0"  # Sunday 3 AM UTC
  workflow_dispatch:      # Manual
```

### Allure Report?
⚠️ **Artifact only** — NOT published to GitHub Pages

### GitHub Pages?
❌ **NO** — Security data stays internal

### Artifacts produced during runtime?
✅ **YES**
* `security-allure-reports/` — Interactive HTML dashboard
* `security-structured-logs/` — Structured logs for troubleshooting
* `security-junit-results/` — A structured text file (XML) listing all tests and their results


### Key CI Variables
```yaml
ENABLE_STRUCTURED_LOGS=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```
### Report Structure
- **Dashboard location:** `https://username.github.io/repo/`
- **History:** Tracks run-to-run pass/fail trends
- **Badge:** Shows last smoke run status

### Why This Configuration?
- **No public dashboard** prevents exposure of security test details
- **Artifacts only** allows team to audit without external visibility
- **Structured logs** provide evidence trail for security reviews
- **Sunday schedule** aligns with regression (other nightly tests)

---

## 2.8 ui.yml 🎭 (Playwright UI validation)

### Purpose

Validate critical storefront and browser-based user journeys using Playwright.

The UI suite is intentionally separated from the API entity matrix because it
validates user-facing behaviour rather than an individual API entity.

### What It Tests

- Storefront page loading and navigation
- Product discovery
- Cart behaviour
- Product reviews
- Guest/customer/admin flows as they are implemented
- Future cross-layer E2E scenarios

### Browser Execution Policy

The UI pipeline uses an explicit browser matrix:

| Execution | Browser | Mode | Purpose |
|---|---|---|---|
| Pull request | Chromium | Headless | Fast feedback |
| Push to `main` | Chromium + Firefox + WebKit | Headless | Cross-browser coverage |
| Manual `workflow_dispatch` | Chromium + Firefox + WebKit | Headless | Full UI validation |
| Local debugging | Developer choice | Headed or headless | Development and debugging |

### Browser Selection

The selected browser is passed from `ui.yml` to the reusable test runner:

```text
ui.yml
   │
   ├── chromium
   ├── firefox
   └── webkit
         │
         ▼
reusable-test-runner.yml
         │
         ├── install selected Playwright browser
         └── pytest --browser <browser> -n auto
```

The reusable runner installs only the selected browser in each CI matrix job.

### Allure Report

✅ **YES** — The UI suite generates an Allure report.

The UI browser matrix produces separate raw-result artifacts because each
browser runs as an independent GitHub Actions matrix job:

```text
ui-chromium-allure-results
ui-firefox-allure-results
ui-webkit-allure-results
```

The reusable Allure workflow downloads the available browser result sets and
merges them into one Allure results directory before generating the report.

The generated UI report is published as:

```text
report-ui
```

and is exposed in the QA Portal under:

```text
/ui/
```

### GitHub Pages

✅ **YES** — UI Allure is part of the public QA Portal.

The UI report is deliberately standalone rather than being attached to
Customers, Products or another API entity.

Under **UI Quality**, the portal shows **Playwright** owned by QA platform.
The row links to the Allure report and its source run, and includes separate
execution and publication dates when available.

### Artifacts produced during runtime

✅ **YES**

For each browser matrix job:

- `ui-<browser>-allure-results/` — Raw Allure results
- `ui-<browser>-structured-logs/` — Structured logs for troubleshooting
- `ui-<browser>-junit-results/` — JUnit XML results

The browser-specific UI Allure results are merged before HTML generation. The
structured logs and JUnit artifacts remain browser-specific so failures can be
traced to the exact execution context.

### Headless Execution

CI does not pass `--headed`, so Playwright runs headlessly.

Local developers can explicitly request headed execution:

```bash
pytest -m ui --browser chromium --headed
```

### UI Reporting Flow

```text
ui.yml
   │
   ├── Chromium ──► ui-chromium-allure-results
   ├── Firefox  ──► ui-firefox-allure-results
   └── WebKit   ──► ui-webkit-allure-results
                         │
                         ▼
              reusable-allure-report.yml
                         │
                 merge browser results
                         │
                         ▼
                    report-ui
                         │
                         ▼
                 dashboard-publisher
                         │
                         ▼
                     site/ui/
```

This keeps browser execution, report generation and GitHub Pages assembly as
separate responsibilities.

### UI Environment

The UI workflow provisions:

- Dockerized WooCommerce
- Deterministic baseline UI/E2E products
- The persistent UI test customer when required
- The selected Playwright browser

UI credentials are supplied through GitHub Actions Secrets and are not stored
in source control.

### Why Browser Matrixing Is Scoped

Running every UI test against every browser on every pull request increases CI
runtime and cost. The current policy therefore prioritizes:

- fast Chromium feedback during pull requests
- full browser coverage after changes reach `main`
- explicit full-suite execution through manual workflow dispatch
- developer-controlled browser selection during local debugging


---

## 🛡️ Pull Request Quality Gate

A **Quality Gate** is an optional CI job that turns the result of one or more
test jobs into a single, explicit pass/fail decision.

The repository has used per-suite gates such as the **Integration Quality
Gate** during its earlier segmented-workflow design. The current PR design
centralizes the required PR result in `pr-validation.yml` as **PR Quality Gate**.
The following simplified example illustrates the general per-suite gate
pattern; it is not the target branch-protection check for PR validation:

```yaml
integration-gate:

  name: Integration Quality Gate

  needs:
    - test

  if: always()

  runs-on: ubuntu-latest

  steps:

    - name: Validate integration results
      run: |
        if [ "${{ needs.test.result }}" != "success" ]; then
          echo "Integration tests failed."
          exit 1
        fi

        echo "Integration tests passed."
```

The important distinction is:

```text
                 TEST EXECUTION
                       │
              ┌────────┴────────┐
              │                 │
          Entity A          Entity B
              │                 │
              └────────┬────────┘
                       ▼
                Quality Gate
                       │
                  PASS / FAIL
                       │
                       ▼
              GitHub branch rule
                       │
                ┌──────┴──────┐
                ▼             ▼
             Required       Optional
              check          check
```

### Why use a Quality Gate?

The test jobs answer:

> **"Did the tests pass?"**

The Quality Gate answers:

> **"Should this CI result be considered acceptable for the next stage?"**

This separation is particularly useful when a workflow uses a **matrix** and
therefore creates multiple test jobs.

Instead of making every individual matrix job a required GitHub status check,
the repository exposes one stable check. For the current PR design, that check
is:

```text
PR Quality Gate
```

GitHub branch protection can then require that single check.

### Quality Gate vs Required Status Check

These are related, but they are **not the same thing**.

| Concept | Responsibility |
|---|---|
| Test job | Executes the tests |
| Quality Gate | Aggregates/validates the test result |
| Required status check | GitHub repository rule that can block a PR |
| Branch protection / Ruleset | Defines whether the status check is mandatory |

The Quality Gate therefore works even when it is **not configured as a required
status check**.

This makes it useful during development:

1. Implement the Quality Gate.
2. Run it on pull requests.
3. Observe its behaviour.
4. Confirm that failures correctly propagate.
5. Once the workflow is stable, optionally add the gate to
   **Settings → Branches → Branch protection rules → Required status checks**.

This project deliberately keeps that final step configurable.

### PR change-impact selection

`pr-validation.yml` compares the PR head with its merge base with the event's base commit. This includes changes across the entire PR and excludes changes that landed only on the target branch. A move contributes both paths, so moving a test between domains or into documentation still covers its former domain.

| Changed paths | Required entity Smoke and curated Integration |
|---|---|
| Orders API tests or Orders implementation | Orders |
| Customers, Products or Coupons tests, entity implementation or domain API plugin | The changed entity and Orders |
| Customers and Products | Customers, Products and Orders |
| Only recognized Markdown guides, such as `docs/ci/*.md`, the root README or changelog | No entity jobs |
| Shared tests or framework code, settings, authentication, test-data infrastructure, dependencies, Docker, CI, unknown paths or an empty diff | All registered entities |

The selector reuses the framework matrix, including team and tier. Each entity declares its test dependencies in `ENTITY_METADATA[entity]["pr_dependencies"]`. Follow these relationships from a changed provider to every consuming suite, including indirect consumers. Record new cross-domain uses there when adding scenarios. CODEOWNERS continues to route human review.

The Actions summary shows the selection mode (`affected`, `full` or `docs`),
the selected entities and teams, and the paths and reasons behind the decision.
It displays up to 60 paths and evaluates the entire diff. If Git cannot
establish the comparison or discovery finds invalid metadata, analysis fails
and the gate blocks the PR.

### How Phase 5 reporting uses the selection

The PR and Manual Entity Tests summaries show the entities and teams from the
existing registry-backed matrix. During pytest, the test path identifies the
scope and the reporting plugin uses the same registry for Allure ownership
and criticality. The reusable test workflow combines pytest's exit status
with its JUnit XML results and links confirmed uploads. The test-data
fixtures report cleanup separately. [Read the execution summaries](../getting-started/README_TEST_EXECUTION_GUIDE.md#where-are-the-results)

### The PR Quality Gate used by this repository

The central workflow always requires a valid impact decision and successful Unit, Preflight and Shared Smoke jobs.

```text
Pull Request
     │
     ▼
     ├── PR change impact ───────────┐
     ├── Unit ───────────────────────┤
     ├── Preflight ──────────────────┤
     ├── Entity Smoke matrix ────────┤
     ├── Shared Smoke ───────────────┤
     └── Curated Integration matrix ─┤
                                     ▼
                              PR Quality Gate
                                 │       │
                               FAIL     PASS
                                 │       │
                             Block PR  Eligible to merge
```

Unit, Preflight and Shared Smoke run independently of impact analysis. Both entity matrices and their reports use the same selection. A valid documentation-only decision skips those matrices before expansion. Other unselected entities have no matrix job.

The gate checks the matrix results and verifies a successful `Run pytest` step for every required shared and entity job using this run's GitHub Actions job records. On a partial rerun it uses the latest execution of each job in that run. A missing, skipped, cancelled or failed required check blocks merging. Only a validated documentation-only selection permits skipped matrices. The gate summary lists expected and actual results and identifies intentionally unselected entities.

Allure report jobs are intentionally outside the gate dependency list:
they can generate diagnostic artifacts after a test failure, but a report
generation problem does not change the test gate's result.

### What Shared Smoke means

Shared Smoke is not a combination of all entity Smoke suites. It is a
framework-level test selection collected from `tests/shared/`.

The current example is
`tests/shared/security/test_authentication_success.py`. It discovers the
supported entities, performs an authenticated GET against each collection
endpoint, and checks for HTTP 200 and a JSON list. It validates the common
authenticated read path once, while entity Smoke suites validate
entity-specific critical behavior.

The runner selects it using the shared scope and `smoke and pr`:

```yaml
scope: shared
pytest_markers: "smoke and pr"
```

The equivalent local pytest command is:

```bash
pytest tests/shared -m "smoke and pr"
```

Entity Smoke uses the same marker expression but collects from each
`tests/<entity>/` directory. This illustrates two independent filters:
**scope/directory determines what pytest collects; markers determine which
collected tests are selected.**

### Why there is no separate Shared Integration PR job

The two shared REST checks in `tests/shared/contracts/rest/` carry
`shared`, `contract`, and `integration` markers because they exercise a live
API while validating endpoint availability and response format. They are
executed by the Contract workflow, which selects the shared scope using the
`contract` marker.

The `integration` marker describes a test characteristic/requirement; it
does not route the test to `integration.yml`. That workflow's scope and
pytest expression determine its test collection. The current PR Integration
matrix is entity-scoped and selects `integration and pr and not smoke`.
There is no separate Shared Integration job in the current PR design.

This is a deliberate scope distinction, not an unexecuted test gap for
those two REST checks: they run through Contract. Do not add a Shared
Integration job solely to mirror Shared Smoke. Add one only if the project
introduces genuinely shared integration scenarios that need a separate
CI lane and gate policy.

### Why this is better than requiring every matrix job

Requiring individual matrix jobs can make branch protection fragile. An
entity matrix may create separate checks for customers, orders, products,
and coupons. A stable `PR Quality Gate` gives GitHub one check to require
even as entities are added or renamed.

### Required PR checks

A Quality Gate becomes a merge blocker only when GitHub branch protection
or a repository ruleset selects it as a required status check.

| CI component | Role in target PR policy |
|---|---|
| Unit | Mandatory input to PR Quality Gate |
| Preflight | Mandatory input to PR Quality Gate |
| Entity Smoke | Mandatory for every selected entity |
| Shared Smoke | Mandatory input to PR Quality Gate |
| Curated Integration matrix | Mandatory for every selected entity |
| Contract | Runs separately; informational |
| UI | Runs separately on eligible/trusted PRs; informational |
| Allure report generation | Diagnostic/reporting output; not a gate dependency |

The documented branch-protection policy is one required check: **PR Quality
Gate**. Workflow YAML does not change branch-protection settings automatically.
Human/code-owner approvals are a separate policy; see
[Domain ownership and code reviews](#domain-ownership-and-code-reviews).

### Why Preflight remains on pull requests

`preflight.yml` remains a pull-request workflow even though the same general
checks may also run locally through `pre-commit`. The two layers have different
roles:

```text
git commit
   ↓
pre-commit
   ↓
fast local feedback

Pull Request
   ↓
preflight.yml
   ↓
clean CI-runner validation
```

Local hooks improve developer feedback, but they are not the authoritative CI
check because they can be bypassed or depend on the developer's local
environment. The CI preflight is intentionally lightweight: it does not start
Docker, WooCommerce, or MySQL, and is designed to fail fast before the
infrastructure-dependent suites.

### Heavy suites

Heavy suites are intentionally excluded from the normal PR gate:

| Suite | Trigger | Reason |
|---|---|---|
| Regression | Nightly | Long-running |
| Performance | Weekly | Stable environment required |
| Security | Weekly | Deeper security validation |



📚 We have different layers:

| Layer                 | Question                                   |
| --------------------- | ------------------------------------------ |
| **pre-commit**        | "Should I even create this commit?"        |
| **CI test**           | "Does the software actually work?"         |
| **Quality Gate**      | "Is the CI result acceptable for merging?" |
| **Branch protection** | "Must that result pass before merge?"      |

----


# 3. Understanding Allure Reporting

Your custom Allure integration automatically:

- ✅ Generates environment metadata (framework, version, Git info)
- ✅ Injects CI metadata (job URL, run ID, branch)
- ✅ Tracks team ownership dynamically
- ✅ Creates `categories.json` for failure classification
- ✅ Attaches framework configuration
- ✅ Preserves deterministic session identity
- ✅ Maintains run summaries (pass/fail counts)
- ✅ Manages history for trend analysis

---

# 4. What Allure Stores

Allure captures comprehensive test execution data:

| Data Type | Example | Use Case |
|-----------|---------|----------|
| Test status | passed/failed/skipped | Overall health |
| Duration | 450ms, 2.5s | Performance trending |
| Logs & attachments | JSON payloads, screenshots | Failure debugging |
| Environment metadata | `ENV=ci`, `version=dev-local` | Run traceability |
| Git metadata | branch, commit SHA | Change correlation |
| CI metadata | job URL, run ID | CI linkage & artifacts |
| Categories | timeout, server error, schema | Failure classification |
| History | 100+ previous runs | Trend analysis & flakiness |
| Request/response | Full HTTP data | Audit trail |

---

# 5. Allure Environment Tab

Your plugin automatically generates:

```properties
ENV=ci
framework=EcommerceAPI
framework_version=dev-local
git_commit=abc123def456...
git_branch=main
ci_provider=github
ci_job_url=https://github.com/user/repo/actions/runs/12345
session_id=12345
run_timestamp=2026-05-08T15:30:00Z
```

**This powers:**
- Environment tab visibility
- Run traceability & CI linkage
- Deterministic session identity (reproducibility)
- Audit trail for security reviews

---

# 6. Structured Logs

Your framework supports structured JSONL logs (JSON Lines format).

**Logs typically contain:**
- Timestamps (ISO 8601)
- Endpoint calls (method, URL, params)
- Request/response payloads
- Request duration & status codes
- Correlation IDs & session IDs
- Failures & retries
- Database queries & state changes

**Why they're valuable:**
- 📍 Precise failure root cause analysis
- 🔗 Full request/response audit trail
- 📊 Performance metrics & bottleneck detection
- 🔐 Security audit trail (who accessed what)

---

# 7. Where to Find Artifacts

## GitHub Actions Interface

1. Navigate to: **Actions → Workflow Run → Artifacts**
2. Download:
   - `allure-results/` — Raw Allure data (for re-running reports)
   - `allure-report/` — Generated HTML dashboard
   - `structured-logs/` — JSONL files for debugging

## Programmatically

```bash
# Download a specific artifact
gh run download <RUN_ID> -n allure-results
```

---

# 8. Debugging Failures: Step-by-Step

### Step 1: Check Workflow Status
```
GitHub Actions → [Workflow Name] → View Details
```
Look for:
- Which job failed (test, report, deploy)
- Error message summary

### Step 2: Review pytest Output
```
Jobs → [Failed Job] → pytest output
```
Look for:
- Assert failures
- Exception messages
- Database connection errors

### Step 3: Download Artifacts
```
Artifacts → [artifact name] → Download
```
Examine:
- `allure-results/history/` — Trend data
- `structured-logs/` — Request/response details
- `allure-report/index.html` — Full dashboard

### Step 4: Analyze Allure Report
Serve the extracted HTML report from the folder containing `index.html`. [Open the Allure HTML report](#open-the-allure-html-report)

Navigate to:
- **Overview** — Pass/fail summary
- **Failures** — Failed test details
- **Environment** — CI metadata & config
- **Timeline** — Test execution order
- **Categories** — Failure classification

### Step 5: Check CI Metadata
In Allure report Environment tab:
- `ci_job_url` — Link to failed GitHub Actions run
- `git_commit` — Exact commit that failed
- `git_branch` — Branch being tested
- `session_id` — Correlation ID for logs

---

# 9. Understanding Allure History

**History enables critical analytics:**

- 📈 **Trend charts** — Pass/fail evolution, duration trends
- 🔄 **Flaky test detection** — Tests that pass/fail randomly
- 📉 **Duration evolution** — Performance regression detection
- 🎯 **Pass rate tracking** — Overall suite health trending

### How History Works

1. **First run** — Allure creates initial history
2. **Subsequent runs** — New results appended to `history/`
3. **Report generation** — Allure merges history into report
4. **Trend charts** — Shows last N runs

### Your Setup (Correct Pattern)

```yaml
# Restore history from gh-pages
cp -r gh-pages/history/. reports/allure-results/history/

# Generate report (includes history)
allure generate reports/allure-results -o reports/allure-report

# Publish back to gh-pages
deploy to: gh-pages (keep_files: true)
```

**This creates a virtuous cycle:**
- Run → Generate → Publish → **Next run inherits history** → Trend analysis works

---

# 10. Why Stable Test Suites Matter for Trends

**Problem: Mixed test suites create unstable trend graphs**

❌ **BAD** (don't do this):
```bash
pytest -m "preflight or smoke or contract"
# Run 1: 50 tests (preflight doesn't exist today, only smoke & contract)
# Run 2: 75 tests (preflight added midway)
# Trend chart shows sudden jump in test count (not a real degradation!)
```

✅ **GOOD** (do this):
```bash
# smoke.yml → Always runs same smoke tests
pytest -m "smoke"

# regression.yml → Always runs same regression tests
pytest -m "regression"

# performance.yml → Always runs same performance tests
pytest -m "performance"
```

**Result:**
- Each workflow has stable test population
- Trend charts show real performance (not test count artifacts)
- Apples-to-apples comparison across 100+ runs

---

# 11. Recommended Pytest Flags

### Smoke Tests
```bash
pytest \
  -m "smoke" \
  -ra \
  --durations=10 \
  --maxfail=3 \
  --clean-alluredir \
  --alluredir=reports/allure-results
```

- `-ra` — Show all summary (passed, failed, skipped, xfailed)
- `--durations=10` — Show 10 slowest tests
- `--maxfail=3` — Stop after 3 failures (prevent cascade)
- `--clean-alluredir` — Clear previous Allure results
- `--alluredir` — Generate fresh Allure data

### Regression Tests
```bash
pytest \
  -m "regression" \
  -ra \
  --durations=20 \
  --clean-alluredir \
  --alluredir=reports/allure-results
```

- `--durations=20` — Show 20 slowest tests (more detail for heavy suite)
- No `--maxfail` — Run all tests (comprehensive)

### Performance Tests
```bash
pytest \
  -m "performance" \
  -ra \
  --durations=20 \
  --clean-alluredir \
  --alluredir=reports/allure-results
```

- By default, each entity uses its profile's measured request count. Customers
  use 30 requests after 3 excluded warm-ups.
- `--perf-iterations=40` or `PERF_ITERATIONS=40` — Set a global measured-request
  count when intentionally overriding profiles.
- The benchmark is sequential; it does not measure concurrent-user capacity
  or throughput.
- `--durations=20` — Identify slowest tests

### Contract Tests
```bash
pytest \
  -m "contract" \
  -ra \
  --alluredir=reports/allure-results
```

Contract tests cover both REST and GraphQL API contracts while remaining part of the same shared `contract.yml` workflow.

- `--maxfail=1` — Stop at the first contract failure (diagnostic-focused)

---

# 12. Recommended CI Triggers

| Workflow | Trigger | Reason |
|----------|---------|--------|
| **manual-entity-tests.yml** | `workflow_dispatch` | On-demand entity and suite selection with run-specific reports |
| **pr-validation.yml** | `pull_request:` to `main` | Central PR validation and `PR Quality Gate` |
| **contract.yml** | Pull request and its configured non-PR triggers | Shared REST/GraphQL contract diagnostics; informational for merge |
| **smoke.yml** | Pull request during migration, `push: [main]`, and/or manual trigger as configured | Entity and Shared Smoke validation; avoid duplicate PR runs after migration |
| **integration.yml** | Pull request during migration, `push: [main]`, and/or manual trigger as configured | Broader entity Integration; PR subset is owned by `pr-validation.yml` after migration |
| **regression.yml** | `schedule:` (nightly) + `workflow_dispatch:` | Full coverage; historical trends |
| **performance.yml** | `schedule:` (weekly) + `workflow_dispatch:` | SLA tracking; trend analysis |
| **security.yml** | `schedule:` (weekly) + `workflow_dispatch:` | Regular audit; on-demand validation |
| **ui.yml** | Pull request, `push: [main]`, and manual trigger where eligible | Browser-based user journeys; informational on PRs |

---

# 13. Why Tests Failed: Correct Failure Flow

### ❌ WRONG: Using `continue-on-error: true`

```yaml
- name: Run tests
  run: pytest ...
  continue-on-error: true  # ← WRONG! Forces job to pass

- name: Upload artifacts
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
```

**Result:**
- ✅ Job shows success (badge turns green)
- ❌ Tests actually failed (but hidden!)
- ❌ No one realizes framework is broken
- ❌ Artifacts uploaded, but workflow appears successful

---

### ✅ CORRECT: Proper failure handling

```yaml
- name: Run tests
  run: pytest ...
  # NO continue-on-error!

- name: Upload artifacts
  if: always()  # ← Run even on failure
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2

- name: Generate report
  if: always()  # ← Run even on failure
  run: allure generate ...
```

**Result:**
- 🔴 Job fails (badge stays red)
- ✅ Tests failed AND artifacts captured
- ✅ Report still generated for analysis
- ✅ Developers see the problem immediately

---

# 14. Correct Failure Flow

When tests fail, the proper sequence is:

```
1️⃣  Test execution fails
    ↓
2️⃣  Diagnostics collected (structured logs, tracebacks)
    ↓
3️⃣  Artifacts uploaded (if: always())
    ↓
4️⃣  Allure report generated (if: always())
    ↓
5️⃣  Report published to GitHub Pages (if: always())
    ↓
6️⃣  Workflow remains FAILED (badge is red)
    ↓
7️⃣  Developer sees red badge, checks report, debugs
```

**Key principle:** Failure visibility > Hidden problems

---

# 15. GitHub Pages Behavior

This repository uses a dedicated publisher. Test workflows only upload report
artifacts; they do not receive write permission for the Pages branch.

```yaml
on:
  workflow_run:
    workflows: ["Smoke Tests 🔥", "Integration Tests 🔗", "Regression Tests 🔬", "Performance Tests ⏱️", "UI Tests 🎭"]
    types: [completed]

permissions: {}

jobs:
  validate-source-run:
    permissions:
      actions: read
  deploy-dashboard:
    needs: validate-source-run
    permissions:
      actions: read
      contents: write
```

### How It Works

- 📍 Only report runs from the repository's default branch are accepted
- 📍 Report published to: `gh-pages` branch
- 📍 Accessible at: `https://username.github.io/repo/[destination_dir]`
- 📝 The publisher restores the previous site before updating reports, preserving Allure history.

### Result


```
main branch:  Your code & workflows
gh-pages/     Generated reports (indexed by destination_dir)
├── customers/
│   ├── smoke/ (latest smoke report)
│   ├── integration/ (latest integration report)
│   ├── regression/ (latest regression report)
│   └── performance/  (latest performance report)
│
├── orders/
├── products/
└── coupons/
```

### Note:

> The publisher uses a concurrency group with `cancel-in-progress: false`,
> so simultaneous report updates are serialized. If deployment fails, the
> source run's artifacts remain available and can be republished by run ID.

---

# 16. Suggested Repository Structure

```text
.github/workflows/
├── manual-entity-tests.yml # On demand — selected entity and suite
├── preflight.yml        # PR — lightweight framework validation
├── ui.yml               # PR — Chromium; main/manual — cross-browser
├── smoke.yml            # PR + main — critical business paths
├── contract.yml         # PR + main — API contract validation
├── integration.yml      # PR + main — API + DB validation
├── regression.yml       # Nightly — full functional suite
├── performance.yml      # Weekly — latency & SLA trends
└── security.yml         # Weekly — security validation

docs/
└── portal/
    └── style.css

.github/
└── scripts/
    ├── generate_matrix.py
    └── generate_portal.py

site/                # Generated during deployment
├── index.html
├── style.css
├── customers/
├── products/
└── ...

```

---

# 17. Dashboard Recommendation

### Public Dashboards

Public reports are organized by **entity** and **test suite**.

Current public structure:

```
customers/
├── smoke/
├── integration/
├── regression/
└── performance/

products/
├── smoke/
└── integration/

ui/
└── index.html
```

API entities use the entity/suite hierarchy. UI is intentionally standalone
because it is not an API entity.

As additional entities are implemented, the same structure will be extended to:

```
orders/
products/
coupons/
```

The README links directly to the public dashboards, while GitHub Actions badges provide the latest workflow status.

---

# 18. Common Questions & Answers

### Q: Should I run smoke on every PR?
**A:** Depends on team size & feedback speed goals.
- **Option 1** (fast feedback): smoke on push to main only, preflight on PR
- **Option 2** (catch early): smoke on both PR + push (slower PR feedback)
- **Recommendation for your project:** smoke on push to main only (faster PR flow)

### Q: Why is my trend chart empty?
**A:** History wasn't restored before report generation.
```yaml
- name: Restore history
  run: |
    cp -r gh-pages/history/. reports/allure-results/history/
```

### Q: Can I run regression manually?
**A:** Yes! Use `workflow_dispatch:` trigger.
```yaml
on:
  schedule: "0 2 * * *"
  workflow_dispatch:  # ← Enables manual trigger
```

### Q: How long should I keep history?
**A:** GitHub Pages has no storage limit for gh-pages branch. Keep indefinitely for trend analysis.

### Q: What if contract tests fail?
**A:** Check artifacts in GitHub Actions. Contract failures are diagnostic, not deployment-blocking (by design).

### Q: Should performance tests run nightly?
**A:** Recommend weekly (Sunday) to balance cost vs. trend data. Nightly if budget allows.

---

# 19. Framework Maturity

The framework is implementing best practice concepts:

✅ Full API + DB integration dashboards\
✅ Multi-dashboard GitHub Pages publishing\
✅ Segmented workflow ownership

✅ **Architecture**
- Layered test structure (API, DAO, validators)
- Segmented CI pipelines (intent-based)
- Structured observability (JSONL logs)

✅ **Observability**
- Deterministic session metadata
- Git/CI metadata injection
- Allure environment enrichment
- History preservation (trends)

✅ **Operations**
- Dockerized CI environment (reproducibility)
- API contract validation (REST + GraphQL schema checking)
- Performance telemetry (latency tracking)
- Security audit trails

✅ **Reporting**
- Multi-workflow Allure dashboards
- GitHub Pages automation
- Trend analysis & flaky detection
- Ownership-aware reporting

**Note:** Your custom Allure integration demonstrates many practices commonly found in mature CI/CD environments,
including reusable workflows, structured reporting, history preservation and metadata-driven execution.

The framework adopts many CI/CD practices, including reusable workflows, framework - driven entity registry,
metadata-driven execution, structured reporting and GitHub Pages publication for public reports.

---


4. **Monitor first runs:**
   - Check workflow execution times
   - Verify artifact generation
   - Validate GitHub Pages deployment
   - Review Allure dashboard

---

# 20. Troubleshooting Guide

### Workflows not triggering?
- ❌ Check YAML syntax (use GitHub Actions linter)
- ❌ Verify workflow is in `.github/workflows/` directory
- ❌ Confirm branch matches trigger (`push: [main]`)

### Allure report not generating?
- ❌ Verify `--alluredir=reports/allure-results` flag in pytest
- ❌ Check Java installation step completed
- ❌ Verify Allure CLI download succeeded

### GitHub Pages not updating?
- ❌ Enable Pages in repo settings (Settings → Pages)
- ❌ Verify `gh-pages` branch exists
- ❌ Check `keep_files: true` in deployment step
- ❌ Allow 1–2 min for Pages build

### History not showing in trends?
- ❌ Verify history restoration step runs (check logs)
- ❌ Confirm previous run successfully published to `gh-pages`
- ❌ Check that `gh-pages` branch has `history/` directory

### Tests running but not being detected?
- ❌ Verify test file names start with `test_`
- ❌ Verify pytest markers: `@pytest.mark.smoke`, etc.
- ❌ Run `pytest --collect-only -m "smoke"` locally to debug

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

---

**Last updated:** 2026-09-13
**Guide version:** 1.6 (CI/CD & Allure best practices)
