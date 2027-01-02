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

---

### Concept of CI — Continuous Integration

**Is the proposed change sufficiently validated to merge?**

Developers integrate changes frequently, supported by automated builds and
checks. In this project, the PR Quality Gate verifies the mandatory pre-merge
validation; GitHub also enforces the required code reviews.

---

## CI/CD at a glance

Start with the event and commit on the Actions run. A pull request (PR)
asks whether a change can merge. A push to `main` starts two independent
paths. Standalone CI tests fresh installations from the merged checkout.
Continuous delivery (CD) tests the exact package proposed for release.

| What you see in Actions | When and what runs | Where to look |
|---|---|---|
| Pull Request Validation | PR to `main`. Static checks, shared Unit and offline Preflight, shared Smoke and focused shared Contract. Impact analysis selects the application build and entity Smoke and Integration. | **PR Quality Gate** evaluates the mandatory jobs. GitHub enforces branch rules and reviews. |
| Contract Tests and UI Tests | Separate PR workflows. Full shared `contract` and Chromium `ui and pr`. | Independent checks and run artifacts. Neither feeds the central gate or public trends. |
| Smoke, Contract, Integration and UI Tests | Four separate workflows on push to `main`. Fresh stacks run shared and entity Smoke, full shared Contract, entity Integration and full UI across three browsers. | Smoke, Integration and UI feed the QA portal. Contract keeps its own Actions results. |
| Build WooCommerce candidate | Same push. Build the image, start it to check readiness, then publish to GitHub Container Registry (GHCR). | **candidate** saves the manifest. The digest identifies the exact image. |
| Deploy temporary Staging | Next job in that CD run. Pull by digest, deploy once, then run Smoke, Contract, Integration and five critical Chromium journeys on one database, subject to [failure rules](README_CONTINUOUS_DELIVERY.md#staging-failure-handling). | Read the release verdict, teardown outcome and mandatory evidence in the CD summary. |
| Staging reporting | Final CD job. Check approval and upload outcomes without rerunning tests. | [Download and verify the three archives](README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence). The central publisher owns Staging history. |
| Deploy GitHub Pages | **prepare** scans all eligible CI and Staging sources. **write** rechecks the generated site when enabled. | [Inspect the ZIP and publication controls](README_ALLURE.md#hosted-rollout-contract). A reporting error leaves the release verdict intact and can coexist with healthy published updates. |
| QA reporting monitor | **inspect** checks Actions and public delivery hourly, on demand and after eligible failures. **sync** manages opt-in issues. **health** fails on findings. | [Read the operational summary](README_ALLURE.md#operational-monitor). Manual runs are read-only. Successful producer events can leave a skipped monitor entry. |
| Regression and Performance | Separate scheduled coverage on the default branch. | Operational trends in the QA portal. Use manual entity runs for investigation. |

**Where is the report?** An Actions artifact is a downloadable file for one
run. The publisher uses verified results to generate the Allure report
and carries forward history between runs. The portal is the homepage
linking to published reports. The [combined preview](README_ALLURE.md#rehearse-the-combined-site)
rehearses the publisher locally. Its Staging report has its own directory
and history. The [Staging section](README_ALLURE.md#staging-release-in-the-qa-portal)
shows the newest recorded attempt and links to the latest complete report.
The CI sections retain their own execution dates, publication times and histories.

**Example.** A Coupons change can select Coupons and its declared dependencies.
Unknown impact selects broader coverage. A documentation-only change can
skip both entity matrices while mandatory shared checks still run. The PR
uses `contract and pr` for focused API compatibility and
`integration and pr and not smoke` for selected Integration cases.
Both shared and entity Smoke use `smoke and pr`.

On merge, the four standalone workflows and the candidate workflow can
run at the same time. The candidate build checks startup, component versions,
REST, GraphQL and file integrity. The release suites run **after deployment**.
The [coverage comparison](README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence)
explains why identical test names can still check different risks.

## 🧭 End-to-End Development & CI/CD Flow

The PR path is coordinated by `pr-validation.yml`. It runs the focused
validation set, then exposes one result — **PR Quality Gate** — for GitHub
branch protection.

```mermaid
flowchart TD
    A[Pre-commit on staged files] --> B[Commit to feature branch] --> C[Push]
    C --> D[Open or update PR targeting main]
    D --> E[Checkout, set up Python and install dependencies per job]
    E --> F[Static checks + Unit + offline Preflight]
    E --> I[Analyze change impact]
    I --> A1[Application image when selected]
    F --> A1
    A1 --> G
    F --> S[Shared Smoke]
    F --> T[Selected entity Smoke]
    I --> T
    S --> K[Focused shared Contract]
    S --> L[Selected entity Integration]
    T --> L
    I --> G[PR Quality Gate]
    F --> G
    S --> G
    T --> G
    K --> G
    L --> G
    D --> R[Code review]
    D --> X[Independent full Contract and selected Chromium UI]
    R --> M[Meet branch rules and merge to main]
    G --> M
    M --> P[Post-merge Smoke, full Integration, shared Contract and UI]
    P --> Q[Smoke, Integration and UI feed the operational portal]
    M --> A2[Build and verify WooCommerce candidate]
    A2 --> A3[Publish to GHCR under configured visibility policy]
    A3 --> A4[Save candidate.json with immutable digest]
    A4 --> A5[Phase 2A - validate manifest and pull exact digest]
    A5 --> A6[Deploy and verify temporary Staging]
    A6 --> A7[Check QA runtime and run Smoke, Contract and Integration]
    A7 -->|API pass| A8[Five critical Chromium journeys]
    A7 -->|Failure| A9[Attempt cleanup and retain Staging evidence]
    A8 --> A9
    A9 --> A10[Recheck optional export and upload approved results]
    A10 --> A11[Staging reporting checks upload independently]
```

**Before live validation**, the runner prepares public Docker Hub images with
isolated credentials and bounded retries. The [Docker Hub setup and troubleshooting
guide](README_DOCKER_INFRASTRUCTURE.md#docker-hub-access-in-ci) covers the optional
read-only secrets and the anonymous fork path. Pull or provisioning failures
leave pytest unstarted and still block mandatory jobs at the PR Quality Gate.
Public GHCR candidate publication happens separately on `main`.

**Inside each live PR or standalone pytest job** the runner provisions a temporary Docker stack, checks
MySQL, WooCommerce REST and GraphQL readiness, runs pytest, uploads diagnostics
and attempts cleanup even on failure. The authenticated REST client also checks
access on first use in each worker. This is the environment preflight. There is
no separate live `preflight` marker or shared deployment across runners.

The diagram shows dependencies in the central workflow. Setup is repeated per
job. Shared Contract can start while entity Smoke is still running. Integration
waits for both Smoke jobs. Only selected entities enter the matrices. Independent
full Contract and eligible UI workflows can start earlier and are informational.
Regression, Performance and Security have separate scheduled runs. PR artifacts
remain separate from published operational history.

The conditional **Application image** job starts the newly built shop in an
isolated stack. Its checks exercise the package without installing replacement
plugins. On pushes to `main`, candidate packaging runs alongside the existing
workflows. See the [Continuous Delivery guide](README_CONTINUOUS_DELIVERY.md)
for the selection rules, public and private registry setup and inspection walkthrough.
The [candidate publication flow](README_CONTINUOUS_DELIVERY.md#candidate-publication-flow)
expands the post-merge job, including the public-image review, both visibility
checks and pull-by-digest verification. Phase 2A then retrieves the candidate
from the successful job attempt on a fresh runner, deploys and verifies
temporary Staging, runs Phase 2B validation and attempts cleanup. These
post-merge results are separate from the PR Quality Gate.

## Target delivery flow

The diagram above shows today's triggers. The target below separates three
decisions. Phases 2C.1 and 2C.2 compare coverage and reporting while both
post-merge paths still run. The release gate and Production steps are future work.

```mermaid
flowchart TD
    L[Local pre-commit, feature commit and push] --> PR[Open or update PR]
    PR --> CI[Per-job setup, static checks, Unit, offline Preflight and impact analysis]
    CI --> Live[Isolated PR stacks for mandatory and selected checks]
    Live --> Gate[PR Quality Gate]
    Gate --> Merge[Merge to main after required review]
    Merge --> Build[Build once, verify and publish candidate to GHCR]
    Build --> Deploy[Deploy by digest and verify one isolated Staging stack]
    Deploy --> Tests[Smoke, Contract, Integration and critical Chromium journeys]
    Tests --> Evidence[Attempt teardown and retain release evidence]
    Evidence -. Future .-> Release[Release Quality Gate]
    Release -->|Pass| Human[Human deployment approval]
    Human -->|Approved| Prod[Promote the same digest]
    Prod --> Monitor[Production-safe smoke, monitoring and rollback if needed]
    Ops[Operational runs on main] --> Prepare[Read-only scan and site preparation]
    Evidence --> Reports[Checked export and independent Staging reporting job]
    Reports --> Prepare
    Prepare -->|Writes enabled and site revalidated| Writer[Commit reports and receipts together]
    Writer --> History[CI Allure history and report freshness]
    Writer -->|Complete verified deliveries| Trends[Separate Staging history]
    Manual[Manual investigation] --> Artifacts[Run-specific artifacts]
```

| Role | Decision and evidence |
|---|---|
| PR | Can we merge? Local hooks check formatting, lint, file integrity and private keys. CI preserves mandatory shared checks, conservative entity selection, the conditional application build and the exact `PR Quality Gate` check. Required reviews remain separate. |
| Release | What passed on this specific image? Staging owns the sequence on one deployment and database. Smoke failure blocks dependent suites. Only an API pass unlocks UI. Review [failure handling](README_CONTINUOUS_DELIVERY.md#staging-failure-handling) and retained evidence before considering promotion. |
| Operational | Is the broader system healthy over time? Keep full browser coverage, scheduled suites and published trends independently attributable. PR and manual artifacts stay out of public history. |

No polling coordinator is needed. The Staging runner already knows which
suites ran and whether cleanup succeeded. **Deploy temporary Staging** owns
the release outcome and mandatory evidence. **Staging reporting** checks the
[seven-day Allure artifact](README_ALLURE.md#phase-2c33-secure-staging-allure-upload)
independently. The future release gate must use the release job and required
evidence. See the [reporting decisions and roadmap](README_CONTINUOUS_DELIVERY.md#phase-2c2-operational-reporting-equivalence).
A future trigger change requires
[coverage and reporting review](README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence)
for that suite, including the risk of losing feedback on each merge.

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

The installed hook checks staged files at `git commit`. It trims trailing
whitespace, fixes final newlines, checks YAML, JSON, added file sizes, merge
conflicts and private keys, formats Python with Black and runs Flake8. Review
and stage any fixes before retrying. There is no mandatory pre-push hook.

Starting pytest on each commit adds collection time and couples small edits to
the framework environment. Run either offline suite when useful from the
repository root with the project environment active.

```bash
python -m pytest tests/shared/unit_tests -m unit -q
python -m pytest tests/shared/preflight -m preflight -q
```

### Local validation vs. CI validation

The same `.pre-commit-config.yaml` is the source of truth for both local
and CI static checks. Local Git hooks are a developer convenience; CI is the
mandatory enforcement mechanism. Local hooks can be bypassed, so a successful
local commit cannot replace CI validation.

| Action | What runs | Scope |
|---|---|---|
| `git commit` | Installed pre-commit hook | Staged files, subject to hook filters |
| `python -m pre_commit run` | Manual pre-commit | Staged files |
| `python -m pre_commit run --all-files` | Manual pre-commit | Applicable tracked files |
| `python -m pre_commit validate-config` | Configuration syntax/structure validation | Hook configuration |
| `python .github/scripts/ci/ci_static_checks.py` | CI-equivalent static checks | Applicable tracked files with CI-specific flags |

When you edit `.pre-commit-config.yaml`, validate it and run all hooks locally
before pushing if practical. This provides early feedback; it is not a separate
mandatory Git step. You normally do not need to reinstall an existing hook after
editing the configuration. If an auto-fixing hook changes files, review and stage
the fixes, then rerun the checks or retry the commit.

### How ci_static_checks.py works

**File:** [`.github/scripts/ci/ci_static_checks.py`](../../.github/scripts/ci/ci_static_checks.py)

**Trigger:** The `Static checks` job in `pr-validation.yml` executes the script
on each triggered PR run, even if the hook configuration has not changed.
A local commit does not trigger GitHub Actions; push the branch and open or
update a PR targeting `main`.

```yaml
- name: Run pre-commit
  run: python .github/scripts/ci/ci_static_checks.py
```

This wrapper is needed because a clean CI checkout has no staged additions or
merge in progress. Two hooks otherwise may not perform their intended checks:

| Hook | CI-only argument | Why |
|---|---|---|
| `check-added-large-files` | `--enforce-all` | Include existing tracked files, not only staged additions |
| `check-merge-conflict` | `--assume-in-merge` | Check for conflict markers even outside an active merge |

```mermaid
flowchart TD
    A[Read .pre-commit-config.yaml] --> B[Append two CI-only flags in memory]
    B --> C[Write temporary ci-hooks.yaml]
    C --> D[Run pre-commit against all applicable tracked files]
    D --> E[Return exit code and remove temporary configuration]
    E --> F[Static checks job result]
    F --> G[PR Quality Gate]
```

The wrapper preserves hook versions and existing arguments. PyYAML loads and
writes the configuration; `TemporaryDirectory` removes the temporary file;
`sys.executable` runs pre-commit using the current Python interpreter.
It invokes `python -m pre_commit run --all-files --config <temporary-config>`.
The original YAML is not rewritten. No Docker stack, pytest or Git hook
installation is required in CI. The Python environment needs PyYAML and
pre-commit installed, and hook setup may need network access.

**Results:** exit code 0 means the configured checks succeeded. A nonzero exit
code or an unhandled setup error fails the job. Auto-fixing hooks can change
files and fail validation; CI does not commit or push those changes. The
PR Quality Gate also checks that the `Run pre-commit` step actually succeeded.
Private-key detection is a basic check, not comprehensive secret scanning.

**Reproduce a CI failure locally** from the repository root, with the project
virtual environment activated:

```bash
python -m pre_commit validate-config
python .github/scripts/ci/ci_static_checks.py
git diff
```

Review the hook output and any changes before staging fixes. Rerun the script,
commit the intended changes and push to update the PR. Ordinary
`pre-commit run --all-files` is useful, but it does not add the two CI-only flags.

Unit and configuration-only Preflight run independently alongside static checks.
All three must succeed before the central workflow starts its live tests.

### What each part means

| Component | Responsibility |
|---|---|
| **PR change impact** | Filters the discovered entity matrix using changed paths and test dependencies. |
| **Static checks** | Rechecks tracked files on the runner regardless of local hook installation. |
| **Application image** | Conditionally builds and starts the packaged WooCommerce application and verifies its versions, endpoints and file integrity. See [What is Application image?](#what-is-application-image). |
| **Shared Contract** | Checks REST collection response formats and GraphQL connectivity and service identity. |
| **Unit** | Runs isolated shared framework tests. |
| **Preflight** | Checks framework/test-harness readiness without starting the WooCommerce stack. |
| **Entity Smoke** | Runs critical tests for each selected entity. |
| **Shared Smoke** | Runs common framework/application checks once from `tests/shared/`. |
| **Curated Integration** | Runs PR-eligible integration tests for each selected entity. |
| **PR Quality Gate** | Checks that every mandatory dependency completed successfully; it does not execute the tests again. |
| **Allure reporting** | Generates diagnostic reports from uploaded results; report jobs are not inputs to the PR Quality Gate. |
| **Branch protection** | Decides whether GitHub requires the PR Quality Gate before merging. |

_**Note**: Curated Integration tests are a deliberately selected subset of your Integration tests that are considered
important enough to run before merging a PR._

**Important:** the workflow, the Quality Gate, and the required status check
are three different things. A workflow runs tests; a gate aggregates their
results; branch protection decides whether that gate blocks a merge.

The repository's documented branch-protection policy requires the single
**PR Quality Gate** check rather than individual Smoke and Integration jobs.
The separate full Contract and UI workflows are informational under this policy. Human review is a separate
requirement, explained in the next section.

---

## What is Application image?

**GitHub check:** `Pull Request Validation / Application image (pull_request)`.

**Defined in:** [pr-validation.yml](../../.github/workflows/pr-validation.yml), job ID `application`.

Introduced in Continuous Delivery Phase 1, this job simulates the Development
team's application packaging and startup validation. It packages external
WordPress/WooCommerce software rather than compiling application source code
maintained by this repository. It is separate from the Python QA framework.

### When does it run?

Change-impact analysis emits `application=true` when packaging, bootstrap,
infrastructure or other conservatively classified changes require verification.
The job waits for successful impact analysis, Static checks, Unit and offline
Preflight. It can run alongside Smoke; Smoke does not depend on it. QA-only
and recognized documentation-only changes can legitimately skip it. See
[Which PRs build the application?](README_CONTINUOUS_DELIVERY.md#which-prs-build-the-application)
for the selection policy.

### What does it execute?

These are the two execution steps in the workflow (the conditional Docker Hub
secret environment is omitted here for readability):

```yaml
- name: Build application image
  run: python3 -m scripts.infrastructure.docker_hub docker build --platform linux/amd64 --tag "wc-pr:$GITHUB_SHA" docker/dev/application
- name: Verify application readiness
  run: python3 -m scripts.infrastructure.verify_application "wc-pr:$GITHUB_SHA"
```

The first command invokes the [Docker Hub helper](../../scripts/infrastructure/docker_hub.py)
to build with isolated registry authentication and bounded retries. It uses
`docker/dev/application/` as the context and its Dockerfile as the packaging recipe. `GITHUB_SHA` identifies the
revision checked out for the PR workflow (normally the temporary merge commit).
The result is a runner-local Linux AMD64 application image. The optional
[QA runner](README_DOCKER_INFRASTRUCTURE.md#verify-the-qa-runner-without-a-stack)
has a separate build context and a local packaging check. Shared PR tests
check its recipe directly on Ubuntu, so a green PR alone cannot confirm
that pytest runs inside the built QA image.

The second command runs the [shared verifier](../../scripts/infrastructure/verify_application.py),
which starts that exact image using the base Compose definition
and the application verification overlay. It initializes a disposable shop
with fresh storage and temporary credentials, activates the packaged plugins
without downloading replacements, verifies readiness and cleans up the stack.

```mermaid
flowchart TD
    A[Application Dockerfile and pinned dependencies] --> B[Build temporary PR application image]
    B --> C[Deploy isolated Compose stack: application and MySQL]
    C --> D[Initialize shop and activate packaged plugins]
    D --> E[Verify versions, REST, GraphQL and file checksums]
    E --> F[Cleanup owned containers, network and volumes]
    F --> G[Job and step conclusions]
    G --> H[PR Quality Gate]
```

| Verification | What it proves |
|---|---|
| Startup | The packaged application starts and its database is ready. |
| Component versions | WordPress, active WooCommerce/GraphQL plugins and active theme match the locked versions. |
| REST readiness | The WooCommerce REST namespace exposes the expected product route. |
| GraphQL readiness | A products query returns a valid list without GraphQL errors. |
| File integrity | Checksums of the served application files match the packaged files. |
| Isolation and cleanup | The check uses its own Compose project and attempts to remove its temporary infrastructure even after failure. |

### Is it a pytest test or a required GitHub check?

It is neither a pytest suite selected by `pr` nor a separately configured
required status check. It is a conditional, mandatory input to the central
**PR Quality Gate**. When selected, the gate requires the job and both named
execution steps to succeed. A failed, missing or unexpectedly skipped required
execution blocks the gate. An explicit valid `application=false` allows skipping.
Keep only `PR Quality Gate` required in branch protection.

Ordinary PR Smoke, Contract and Integration jobs still provision their own
WooCommerce instances through the original bootstrap. They do not consume the
newly built PR image in Phase 1. Its checks are packaging and readiness checks,
not full business-functional validation or a security certification.

### What happens to the image?

The PR image is temporary, remains on the runner and is not published to GHCR.
After merging, `continuous-delivery.yml` builds a separate candidate from the
merged commit. The publishing step checks the configured public/private policy
against GHCR before and after the push, checks approved image contents and metadata
for public publication, and pulls the exact registry digest to compare image
identities. The manifest `candidate.json` is saved as a separate Actions artifact.
A [temporary Staging job](README_CONTINUOUS_DELIVERY.md#phase-2a-deployment-foundation)
consumes that digest on a fresh runner. Independent test workflows still run.
Configure the GitHub environment `staging` for `main` only before merging;
[Phase 2A acceptance](README_CONTINUOUS_DELIVERY.md#phase-2a-acceptance-checklist)
requires a successful hosted Actions run and cleanup. The
[Phase 2B.1 runtime check](README_CONTINUOUS_DELIVERY.md#staging-runtime-check)
uses the same job and shop to verify QA client access. The
[Staging API suites](README_CONTINUOUS_DELIVERY.md#staging-api-validation)
run serially. If all pass, [five Chromium journeys](README_CONTINUOUS_DELIVERY.md#staging-browser-validation)
exercise the same deployment before teardown. [Staging release evidence](README_CONTINUOUS_DELIVERY.md#staging-release-evidence)
is saved separately from operational reporting on success and failure.
The PR Quality Gate remains independent.
The main candidate is not yet a Production-approved release. See the
[candidate publication flow](README_CONTINUOUS_DELIVERY.md#candidate-publication-flow)
and [Phase 1 acceptance checklist](README_CONTINUOUS_DELIVERY.md#phase-1-acceptance-checklist)
for the next steps.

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
| **pr-validation.yml** | Is this PR safe to merge? | Coordinates impact analysis, static checks, Unit, Preflight, conditional application packaging, entity/shared Smoke, focused Contract and curated Integration and exposes PR Quality Gate |
| **preflight.yml** | Is the test harness healthy? | Manual Unit then Preflight workflow. The central PR workflow also runs Preflight |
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

The [dashboard workflow](../../.github/workflows/dashboard-publisher.yml)
runs [dashboard_publisher.py](../../.github/scripts/ci/dashboard_publisher.py) from the checkout root.
Keep workflow policy in `.github/` and change report generation and styling
in `scripts/reporting/`.

```text
.github/
├── actions
│   ├── configure-ci-env
│   │   └── action.yml
│   ├── docker-cleanup
│   │   └── action.yml
│   ├── setup-allure
│   │   └── action.yml
│   ├── setup-python-project
│   │   └── action.yml
│   └── setup-woocommerce
│       └── action.yml
├── scripts
│   ├── README.md
│   ├── ci
│   │   ├── __init__.py
│   │   ├── ci_static_checks.py
│   │   ├── generate_codeowners.py
│   │   ├── generate_matrix.py
│   │   ├── pr_impact.py
│   │   ├── pr_quality_gate.py
│   │   ├── dashboard_publisher.py
│   │   ├── publisher-rollout.json
│   │   ├── reporting_issues.py
│   │   ├── reporting_monitor.py
│   │   └── summarize_execution.py
│   └── release
│       ├── __init__.py
│       ├── public_image.py
│       ├── publish_candidate.py
│       └── validate_candidate.py
├── workflows
│   ├── continuous-delivery.yml
│   ├── contract.yml
│   ├── dashboard-publisher.yml
│   ├── integration.yml
│   ├── manual-entity-tests.yml
│   ├── performance.yml
│   ├── pr-validation.yml
│   ├── preflight.yml
│   ├── regression.yml
│   ├── reporting-monitor.yml
│   ├── reusable-allure-report.yml
│   ├── reusable-test-runner.yml
│   ├── security.yml
│   ├── smoke.yml
│   └── ui.yml
├── CODEOWNERS
├── __init__.py
└── dependabot.yml
```

See the [Project Navigation Guide](../project-structure/README_project_navigation.md) for file responsibilities.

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
| Staging | `staging` | Temporary candidate deployment with isolated infrastructure and sequential release suites |
| Production | `prod` | Target Production profile; promotion is future work |

Docker Compose provides exactly three services: `wordpress` (WordPress with
the WooCommerce plugin), `db` (MySQL), and `wpcli` (WP-CLI). WooCommerce is
not a separate container. The Docker profiles use this stack; WAMP is an
existing external WordPress/WooCommerce installation.

`API_ENV=local` loads the ignored `.env.wamp` file only. The other local Docker
profiles load `.env`; GitHub Actions supplies its credentials and database
settings through the workflow environment. WAMP currently supports REST API
tests only; GraphQL and UI suites use the provisioned Docker/CI environments.

Ordinary GitHub Actions pytest workflows use the reusable
`configure-ci-env` composite action for consistent `API_ENV=ci` selection
across Smoke, Integration, Regression, Performance, Contract, Security and
Preflight. The separate Continuous Delivery workflow uses deployment-specific
automation rather than the ordinary pytest configuration. The Phase 2A
Staging runtime profile skips checkout dotenv files and receives its isolated
project identity, ports and credentials from the deployment context.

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

After bootstrap, the [WooCommerce action](../../.github/actions/setup-woocommerce/action.yml)
seeds baseline products. The reusable runner defaults `seed_ui_users` to
`false`. The UI workflow enables it so authenticated checkout tests start
with Customer A's saved billing and shipping addresses. API jobs can therefore
use the setup action without customer credentials.

Local Make runs both [seed scripts](../../scripts/data/README.md) directly.
The guide explains which fields change when setup runs again.

### Local bootstrap sequence

Make and the CI setup action both run `scripts/infrastructure/setup.sh`.
The [infrastructure scripts](../../scripts/infrastructure/README.md) own
bootstrap and credential handling. Local Make pipes the generated values to
the writer with Bash `pipefail`. CI captures the stream in the action.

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
   │      ├── scripts/infrastructure/setup.sh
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
| Ordinary GitHub Actions pytest | `ci` |
| Docker-native execution | `docker` |
| Temporary Staging deployment | `staging` |

> **Note**
> - Ordinary CI pytest workflows use `API_ENV=ci`. The release suites share a temporary deployment with `API_ENV=staging`.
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
       Raw Allure results       Other run artifacts
                ├── reusable-allure-report.yml (downloadable HTML)
                ▼
       dashboard-publisher.yml (operational history and HTML)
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

## 🤖 GitHub Pages publication

### Why several deployments appear after one merge

The [publisher](../../.github/workflows/dashboard-publisher.yml) listens for
completed Smoke, Integration, UI, Regression, Performance and candidate workflows.
Each eligible completion can update the site. Publishing uses existing
test results and consumes no additional test environment.

```mermaid
flowchart LR
    A[Watched workflow completes] --> B{Eligible source?}
    B -->|PR or other ineligible source| C[Publisher skips]
    B -->|Approved default branch run| D[Deploy GitHub Pages]
    D --> Scan[Reconcile all six producers and prepare a site]
    Scan -->|Preview| Review[Inspect ZIP only]
    Scan -->|Enabled and verified| E[Commit reports and receipts to gh-pages]
    E --> F[GitHub Pages builds and deploys the site]
    F --> G[QA portal]
```

| Observation | Meaning and action |
|---|---|
| **Deploy GitHub Pages** skipped after a PR | The publisher can receive a completion event and decline publication. This protects operational history. Check the original PR jobs for test outcomes. |
| Several successful **Deploy GitHub Pages** runs | Different suites finished independently. Each scan can pick up other pending sources. Duplicates need no push. |
| **pages build and deployment** cancelled | Inspect the cancellation annotation. If superseded, verify a later deployment succeeded **and** still contains the original suite's source run and commit. |
| Publisher failed, latest deployment failed or report is stale | Investigate the first failed step and compare source run IDs. Follow the [publication recovery guide](README_ALLURE.md#publication-order-and-retention) before replaying anything. |

For PR #107, the publisher wrote Smoke, Integration and UI in succession.
GitHub [cancelled deployment #791](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52625707324)
when a higher priority request was waiting. [#792](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52625786680)
and [#793](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52625971770)
succeeded. The [last revision](https://github.com/Kwakic/TestingWoocommerceAPI/tree/5af7ccd9e2f418abe7ee74625ea13e41308ba515)
retained Smoke #336 alongside Integration #286 and UI #212. The earlier
[skipped PR publisher #881](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52619996367)
was a separate event.

### How the publisher updates the site

Test workflows produce raw inputs and downloadable HTML. The central publisher
validates the completed source run and serializes report generation, history
updates and the branch write. Only approved operational workflows on this
repository's default branch can supply publication inputs. Test jobs keep their
existing permissions and parallelism.

The read-only job stages the full site against the checked-out `gh-pages` revision.
When [enabled by policy](README_ALLURE.md#hosted-rollout-contract), a separate writer checks that revision again.
A single fast-forward push makes all report paths, metadata and the dashboard
visible together on the branch. GitHub manages deployment of that revision to
the live site. See the [Allure publication and recovery runbook](README_ALLURE.md#publication-order-and-retention).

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

The [shared unit suite](../../tests/shared/unit_tests/README.md) groups tests by
component. GitHub collects `tests/shared/` recursively and selects `unit and pr`.
The local command below also runs cases without `pr`. The
[manual entity selection](../../tests/shared/unit_tests/ci/test_manual_entity_selection.py)
test lives under `ci/`. The [manual workflow](../../.github/workflows/manual-entity-tests.yml)
runs it by path before generating its matrix. See the [GitHub command map](../../.github/scripts/README.md).

```bash
pytest tests/shared/unit_tests -m unit -v
```

### Preflight checks

#### Purpose
Ultra-fast validation before expensive infrastructure tests (it checks framework sanity).

#### What It Tests
- Playwright trace flag defaults and parsing
- Global report metadata
- Structured logging when enabled

#### Typical Runtime
**1–3 minutes**

#### Pytest Command
```bash
 pytest \
   tests/shared -m "preflight and pr" \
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
  workflow_dispatch:     # Standalone manual Unit + Preflight
```

#### Allure Report?
❌ **NO** — Operationally low-value for dashboards

#### GitHub Pages?
❌ **NO** — Raw artifacts remain attached to the workflow run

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
- **Evidence:** Standalone Unit + Preflight and central PR workflow artifacts; no public Preflight HTML report.
- **Badge:** Standalone Unit + Preflight workflow status.

#### Why This Configuration?
- **Central PR validation** provides fast feedback; standalone Unit + Preflight is available manually
- **No Docker** means no infrastructure spin-up delays
- **No public HTML** keeps the portal focused on operational reports; raw Allure evidence is retained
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
  push:
    branches: [ main ]    # Post-merge validation

  workflow_dispatch:      # Manual
```

### Trigger Strategy

Smoke tests run in two CI contexts:

* **Pull requests targeting `main` (via `pr-validation.yml`)**
  * Validate the curated `smoke and pr` selection before merge
  * Feed the central PR Quality Gate
  * Provide fast feedback on application changes

* **Pushes to `main`**
  * Validate the merged code
  * Provide deployment confidence
  * Power the README status badge

This ensures critical business flows are validated both before and after merge.

### Allure Report?
✅ **YES** — Publishes to GitHub Pages

### GitHub Pages?
✅ **YES** — Eligible operational reports; workflow badges reflect Actions status independently

### Artifacts produced during runtime?
✅ **YES**
* `report-<entity>-smoke` — Standalone downloadable HTML
* `<entity>-smoke-allure-results` — Diagnostic raw data
* `<entity>-smoke-structured-logs` — Structured logs for troubleshooting
* `<entity>-smoke-junit-results` — A structured text file (XML) listing all tests and their results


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
  - Equivalent paths exist for Products, Orders and Coupons; Shared Smoke has its own report.
- **History:** Tracks run-to-run pass/fail trends
- **Badge:** Shows last smoke run status

### Why This Configuration?
- **Operational default-branch runs** keep the public trend separate from focused PR results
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

The curated Integration selection is already a mandatory input to the central `PR Quality Gate`; do not require a separate Integration workflow status check.


### Allure Report?

✅ **YES** — Published to GitHub Pages

### GitHub Pages?

✅ **YES** — Entity-specific paths such as `/customers/integration/`

### Artifacts produced during runtime?

✅ **YES**

* `report-<entity>-integration` — Standalone downloadable HTML
* `<entity>-integration-allure-results` — Raw Allure diagnostics
* `<entity>-integration-structured-logs` — Structured framework logs
* `<entity>-integration-junit-results` — JUnit XML results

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
pytest tests/shared \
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

The central workflow requires `pytest tests/shared -m "contract and pr"`.
This small subset checks JSON collection responses for every registered entity,
GraphQL availability and the authenticated viewer. The broader `contract.yml`
runs all shared contracts, including these cases, for independent diagnostics.
Its `Contract Quality Gate` stays outside branch protection under this policy.

### Allure Report?
⚠️ **Artifact only** — Contract validation is artifact-only and is intentionally not published to GitHub Pages.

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
- **Evidence:** Workflow artifacts in GitHub Actions; the QA Portal links to the workflow.
- **Badge:** Shows latest Contract workflow status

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
✅ **YES** — Entity-specific paths such as `/customers/regression/`

### Artifacts produced during runtime?
✅ **YES**
* `report-<entity>-regression` — Standalone downloadable HTML
* `<entity>-regression-allure-results` — Diagnostic raw data
* `<entity>-regression-structured-logs` — Structured logs for troubleshooting
* `<entity>-regression-junit-results` — A structured text file (XML) listing all tests and their results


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
- **Badge:** Shows latest Regression workflow status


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
✅ **YES** — Entity-specific paths such as `/customers/performance/`

### Artifacts produced during runtime?
✅ **YES**
* `report-<entity>-performance` — Standalone downloadable HTML
* `<entity>-performance-allure-results` — Diagnostic raw data
* `<entity>-performance-structured-logs` — Structured logs for troubleshooting
* `<entity>-performance-junit-results` — A structured text file (XML) listing all tests and their results


### Report Structure
- **Dashboard location:** `https://username.github.io/repo/customers/performance`
- **Metrics tracked:** Response times, durations, outliers
- **History enabled** for response-time trend comparisons
- **Badge:** Shows latest Performance workflow status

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
❌ **NO** — No public Allure HTML report

### Artifacts produced during runtime?
✅ **YES**
* `*-allure-results` — Raw Allure results
* `security-structured-logs/` — Structured logs for troubleshooting
* `security-junit-results/` — A structured text file (XML) listing all tests and their results


### Key CI Variables
```yaml
ENABLE_STRUCTURED_LOGS=true
SESSION_ID=${{ github.run_id }}
API_ENV=ci
```
### Report Structure
- **Evidence:** Workflow artifacts in GitHub Actions; the QA Portal links to the workflow.
- **Badge:** Shows latest Security workflow status

### Why This Configuration?
- **No public dashboard** avoids publishing security test details to Pages
- **Artifacts only** retain evidence subject to repository and Actions permissions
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

The reusable Allure workflow reads each browser's raw results to generate
`report-ui`, the downloadable standalone HTML artifact. The serialized
publisher independently generates the public report at `/ui/` from raw
browser results and committed UI history.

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
              raw browser artifacts
                         ├── reusable-allure-report → report-ui (downloadable)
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

Every PR requires valid impact analysis, static checks, Unit, offline Preflight,
Shared Smoke and focused Shared Contract. Application image build and readiness
are also required when impact analysis selects packaging. Both entity matrices and their
reports use the same selection. A validated documentation-only change skips
those matrices. Unselected entities have no matrix job.

### How pr_quality_gate.py works

**File:** [`.github/scripts/ci/pr_quality_gate.py`](../../.github/scripts/ci/pr_quality_gate.py)

**Trigger:** the final `PR Quality Gate` job in `pr-validation.yml`. It declares
all mandatory jobs as `needs` and uses `if: always()` so failed or skipped
upstream jobs can be evaluated. It does not execute tests again or start Docker.

The workflow passes the dependency results and the workflow token:

```yaml
- name: Verify required checks and test executions
  env:
    PR_NEEDS: ${{ toJSON(needs) }}
    GH_TOKEN: ${{ github.token }}
  shell: bash
  run: python3 .github/scripts/ci/pr_quality_gate.py
```

The job grants `contents: read` and `actions: read`. The GitHub CLI (`gh`)
uses the token to retrieve job records from the current workflow run.

#### Why both dependency results and job records are needed

| Input | Meaning |
|---|---|
| `PR_NEEDS` | JSON of direct dependency job IDs, aggregate results and discovery outputs |
| Framework entity registry | Known entities against which the selected matrix is validated |
| GitHub Actions job records | Displayed job names, job conclusions, attempt numbers and individual step conclusions |

A successful aggregate job result is not sufficient if a required execution
step was skipped. The script checks the exact `Run pre-commit` or `Run pytest`
step in each expected job. For a matrix, it also verifies each selected entity.
When impact analysis selects packaging, the gate requires the **Application image**
job and its **Build application image** and **Verify application readiness** steps.
Only an explicit `application=false` permits this job to be skipped.
It does not inspect individual assertions or test counts; those remain the
responsibility of pytest and the reusable test runner.

```mermaid
flowchart TD
    A[PR_NEEDS: results and selection] --> D[Evaluate required checks]
    B[Framework entity registry] --> D
    C[GitHub job records: latest attempt per job] --> D
    D --> E[Compare expected and actual statuses]
    E --> F[PASS or FAIL plus Markdown summary]
    F --> G[GitHub required status check and branch rules]
```

#### Function responsibilities

| Function | What it does |
|---|---|
| `selected_entities()` | Decodes and validates the discovery matrix against the registry; rejects duplicate/unknown entities and inconsistent selection modes |
| `test_executions()` | Queries the GitHub Actions jobs API for this run, including all attempts and pages |
| `latest_executions()` | Keeps the highest `run_attempt` for each displayed job name |
| `execution_result()` | Requires a successful job and exactly one successful expected execution step |
| `evaluate()` | Applies the gate policy to the inputs and creates the expected/actual result table; does not make API calls |
| `main()` | Retrieves records, invokes the policy, prints and writes the summary, returns exit code 0 or 1 |

The impact-analysis job decides which entities are affected. The gate validates
that decision's structure and consistency; it does not independently compute
the Git diff. `full` requires the entire registry, `affected` requires a
nonempty known selection, and `docs` requires an empty selection.

#### Practical examples

For an affected PR selecting `orders`, the gate requires successful impact
analysis, static checks, Unit, offline Preflight, Shared Smoke, focused Shared
Contract, both entity matrix results, and the individual Orders Smoke and
Integration job executions. The other entities are intentionally unselected.

For a validated docs-only PR, both entity matrices must be skipped, but all
shared checks and static checks still have to pass.

| Scenario | Gate decision |
|---|---|
| All required jobs and execution steps succeed | PASS |
| Static job succeeds but `Run pre-commit` is skipped | FAIL |
| Orders matrix succeeds but its `Run pytest` step is missing | FAIL |
| Packaging is selected but the build or readiness step is missing | FAIL |
| The application selection output is missing or malformed | FAIL |
| Required job fails or is cancelled | FAIL |
| A valid docs-only PR skips both entity matrices; shared checks pass | PASS |
| Entity matrix is skipped for an affected PR | FAIL |
| GitHub job records cannot be retrieved | FAIL (required executions cannot be verified) |

On a partial rerun, GitHub may reuse successful jobs from an earlier attempt.
For example, Smoke may have passed in attempt 1 and Integration passed in
attempt 2. The gate uses the most recent record for each job, not only records
from the most recent attempt overall.

#### Where to inspect results and how to maintain the gate

Open GitHub Actions → **Pull Request Validation** → the relevant run →
**PR Quality Gate**. The job summary/logs show a table of required checks,
expected and actual statuses, and intentionally unselected entities where known.
The script writes to `GITHUB_STEP_SUMMARY` and returns 0 for PASS or 1 for FAIL.

If a gate fails while another job appears green, check the exact expected
execution step and the job records. Job display names (including reusable
workflow prefixes) and step names are part of the gate's contract. When
renaming a job/step, adding a mandatory lane or changing matrix policy, update
`pr-validation.yml`, the gate script and its unit tests together.

To validate the policy locally, activate the project virtual environment and
run its unit tests without Docker or live GitHub API calls:

```bash
python -m pytest tests/shared/unit_tests/ci/test_pr_quality_gate.py -q
```

The script itself normally runs only in Actions: it needs the `PR_NEEDS`,
`GITHUB_REPOSITORY`, `GITHUB_RUN_ID`, `GITHUB_STEP_SUMMARY` and authenticated
CLI context. Do not add it to local pre-commit.

Allure report jobs are intentionally outside the gate dependency list:
they can generate diagnostic artifacts after a test failure, but a report
problem does not change the test gate's result. The full standalone Contract
and eligible UI workflows are informational for PRs. Human reviewer approvals
and whether the gate blocks merging are determined separately by branch
protection. A passing gate is evidence of configured checks, not a guarantee
of defect-free code or a security boundary against edits to the CI policy.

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

The two synchronous shared REST checks in `tests/shared/contracts/rest/` carry
`shared`, `contract`, and `integration` markers because they exercise a live
API while validating endpoint availability and response format. They are
executed by the Contract workflow, which selects the shared scope using the
`contract` marker. The response format check also carries `pr` and runs in the mandatory shared Contract job.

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
| Static checks and impact analysis | Mandatory inputs to PR Quality Gate |
| Unit | Mandatory input to PR Quality Gate |
| Preflight | Mandatory input to PR Quality Gate |
| Application image | Build and readiness are mandatory when packaging is selected |
| Entity Smoke | Mandatory for every selected entity |
| Shared Smoke | Mandatory input to PR Quality Gate |
| Curated Integration matrix | Mandatory for every selected entity |
| Shared Contract | Focused `contract and pr` required. Separate full workflow informational |
| UI | Runs separately on eligible/trusted PRs; informational |
| Allure report generation | Diagnostic/reporting output; not a gate dependency |

The documented branch-protection policy is one required check: **PR Quality
Gate**. Workflow YAML does not change branch-protection settings automatically.
Human/code-owner approvals are a separate policy; see
[Domain ownership and code reviews](#domain-ownership-and-code-reviews).

### Why Preflight remains on pull requests

`pr-validation.yml` verifies the test harness on a clean runner even when
developers have already run local checks. The separate `preflight.yml` workflow
is manual and runs Unit first, then Preflight.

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
| History | Up to 20 recent reports | Trend analysis & flakiness |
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
   - `*-allure-results` — Raw Allure data (14 days)
   - `report-<entity>-<suite>` or `report-ui` — Standalone HTML, where configured (30 days)
   - `*-structured-logs` — JSONL files for debugging (14 days)
   - `*-junit-results` — JUnit XML (14 days)

## Programmatically

```bash
# Download a specific artifact
gh run download <RUN_ID> -n customers-smoke-allure-results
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
- Each published report's `history/` directory on `gh-pages` — Trend data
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

Test workflows upload raw results and can generate standalone downloadable HTML
in parallel. Once the publisher holds its queue slot, it restores the committed
history for each destination and generates the public report from the selected
job evidence. Within the replay window it inserts late runs or replaces a run
with a newer attempt, then regenerates the affected newer reports. One branch
update publishes the index, reports, history and metadata together. GitHub Pages
then deploys that revision. [Ordering, attempts and retention](README_ALLURE.md#publication-order-and-retention)

---

# 10. Why Stable Test Suites Matter for Trends

**Problem: Mixed test suites create unstable trend graphs**

❌ **BAD** (don't do this):
```bash
pytest -m "preflight or smoke or contract"
# Illustrative run: the count depends on the selected tests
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
| **continuous-delivery.yml** | Push to `main` | Build, verify and publish candidate; validate the immutable digest, deploy and verify temporary Staging, and attempt cleanup |
| **contract.yml** | Pull request and its configured non-PR triggers | Shared REST/GraphQL contract diagnostics; informational for merge |
| **smoke.yml** | `push: [main]` and manual trigger | Entity and Shared Smoke validation; PR subset is owned by `pr-validation.yml` |
| **integration.yml** | `push: [main]` and manual trigger | Broader entity Integration; PR subset is owned by `pr-validation.yml` |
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

The [workflow](../../.github/workflows/dashboard-publisher.yml) serializes
preparation and writing together. Test jobs remain parallel.

| Job | Token permissions | Responsibility |
|---|---|---|
| `prepare` | `actions: read`, `contents: read` | Validate sources, render Allure and upload the checked site when needed. |
| `write` | `actions: read`, `contents: write` | Independently validate the same-run site and push a single commit when enabled. |
| `reporting-errors` | None | Surface unresolved or newly expired attempts after healthy updates. |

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

> Check the publisher for branch updates and the GitHub-managed Pages run
> for live deployment. [Recovery by source run ID](README_ALLURE.md#recover-a-failed-or-canceled-publication)

---

# 16. Repository Structure

The active `.github/` structure is shown in [Repository Architecture](#-repository-architecture) and the [Project Navigation Guide](../project-structure/README_project_navigation.md). The publisher generates the site on `gh-pages`, not in a tracked `site/` directory on `main`.

```text
gh-pages (generated site)
├── index.html
├── style.css
├── build.json
├── publication-state/
├── customers/
├── products/
├── orders/
├── coupons/
├── shared/
└── ui/
```

Each public report destination has its own history and publication metadata.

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

Orders and Coupons already use the same structure. Shared Smoke has its own public report. Other shared checks retain workflow artifacts.

The README links directly to the public dashboards, while GitHub Actions badges provide the latest workflow status.

---

# 18. Common Questions & Answers

### Q: Should I run smoke on every PR?
**A:** This project runs focused entity Smoke and Shared Smoke in `pr-validation.yml` before merge, and broader Smoke on `main` or by manual dispatch. The central PR Quality Gate remains the required check.

### Q: Why is my trend chart empty?
**A:** Check the publisher log and the report-specific `history/` directory on
`gh-pages`. The first execution has no preceding results.

### Q: Can I run regression manually?
**A:** Yes! Use `workflow_dispatch:` trigger.
```yaml
on:
  schedule: "0 2 * * *"
  workflow_dispatch:  # ← Enables manual trigger
```

### Q: How long should I keep history?
**A:** Allure history controls what the report displays. The publisher keeps up to 20 run records per path, while reconstruction requires the relevant 14-day raw artifacts. [Replay limits](README_ALLURE.md#replay-limits)

### Q: What if contract tests fail?
**A:** Check artifacts in GitHub Actions. The focused shared Contract job blocks the gate on failure. Investigate broader `contract.yml` failures separately.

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

Check source-run eligibility and raw artifacts, then inspect the publisher's
validation, generation and branch-write steps. Compare the report's
`publication.json` on `gh-pages` with the expected run and attempt. Check the
separate Pages deployment, including any newer deployment that superseded a
canceled one. Recover a failed publication using the source test run ID.
[Allure recovery procedure](README_ALLURE.md#recover-a-failed-or-canceled-publication)

### History not showing in trends?
- ❌ Verify history restoration step runs (check logs)
- ❌ Confirm previous run successfully published to `gh-pages`
- ❌ Check the report-specific `history/` directory on `gh-pages`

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

**Last updated:** 2026-12-07
**Guide version:** 1.7 (CI/CD & Allure best practices)
