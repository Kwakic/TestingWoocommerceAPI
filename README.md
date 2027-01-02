<div align="center">

# 🧪 TestEcommerceAPI

**Enterprise-style API and UI test automation framework for WooCommerce**

## 📊 [Open the QA Report Index →](https://kwakic.github.io/TestingWoocommerceAPI/)

Browse published API, Playwright, and shared test results. Open an Allure report or follow it back to the GitHub Actions run that produced it.

[Getting Started](#-where-to-start) · [GitHub Actions](https://github.com/Kwakic/TestingWoocommerceAPI/actions) · [Documentation](#-documentation-hub)

[![Python](https://img.shields.io/badge/python-3.13-blue?logo=python)](https://www.python.org/)
[![HTTPX](https://img.shields.io/badge/HTTPX-sync%20%2B%20async-blue)](https://www.python-httpx.org/)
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

</div>

---

## 📋 Overview

TestEcommerceAPI is a **pytest-based quality engineering framework for WooCommerce** that brings API, UI, data, environment, reporting, and CI/CD concerns into one maintainable automation platform.

The framework supports:

- **🔌 REST API** testing through the WooCommerce API
- **🔗 GraphQL API** testing through WPGraphQL / WooGraphQL
- **HTTPX transport** for synchronous and asynchronous REST and GraphQL, with connection pooling, shared authentication, retry policies and buffered responses
- **Asynchronous API testing** with `asyncio` and `pytest-asyncio` for concurrent requests, cancellation and resource-lifecycle scenarios
- **🎭 UI/browser automation** with Playwright
- **🗄️ Database verification** through MySQL / DAO checks
- **🐳 Reproducible infrastructure** through Docker
- **📊 Automated reporting** with Allure and GitHub Pages
- **🧪 Enterprise-style test data architecture** with Factory, Builder, Provisioner, Ownership, Seeds, and pytest lifecycle integration
- **⚡ Parallel-ready execution** with `pytest-xdist`, physical-core worker detection, and test-owned resources
- **🔁 Segmented CI/CD** through GitHub Actions, with a central pull-request workflow coordinating static checks, Unit, Preflight, Smoke, focused Contract and curated Integration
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
| **API** | REST and GraphQL clients, shared request/response contracts and HTTP transport | HTTPX (`Client`, `AsyncClient`), OAuthLib, WooCommerce API, WPGraphQL / WooGraphQL |
| **UI** | End-to-end browser workflows | Playwright, Chromium, Firefox, WebKit |
| **Test Data** | Data generation, scenario customization, provisioning, ownership and cleanup | Factory, Builder, Provisioner, pytest fixtures |
| **Tests** | Domain and framework-level quality validation; concurrent API operations and parallel test execution | pytest, pytest-asyncio, asyncio, pytest-xdist |
| **Reporting** | Test evidence and public QA visibility | Allure, GitHub Pages |
| **CI/CD** | Independent execution and artifact management | GitHub Actions |

---

## 🚦 Pull Request Validation

**New here?** Start with [CI/CD at a glance](./docs/ci/README_CI_ARCHITECTURE.md#cicd-at-a-glance).
It maps the rows in GitHub Actions to the tests, merge decision and reports.
For a worked example, [verify the three downloads from PR #107](./docs/ci/README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence).

When a pull request targets `main`, the central
[`pr-validation.yml`](./.github/workflows/pr-validation.yml) workflow coordinates
the mandatory checks. Local pre-commit checks staged files for formatting,
lint, file problems and private keys. Keeping pytest on demand avoids collecting
tests on every commit and keeps commits independent of application services.

```mermaid
flowchart TD
    A[Pre-commit checks] --> B[Commit to feature branch] --> C[Push] --> D[Open or update PR]
    D --> E[Checkout and Python dependency setup per applicable job]
    E --> F[Static checks, Unit and offline Preflight]
    E --> I[Change-impact analysis]
    I -->|Application build selected| A1[Build temporary PR application artifact]
    F --> A1
    A1 --> V[Deploy isolated stack and verify application readiness]
    V --> G[PR Quality Gate]
    F --> S[Shared Smoke]
    F --> T[Selected entity Smoke]
    I --> T
    S --> K[Shared Contract subset]
    S --> L[Curated Integration]
    T --> L
    I --> G
    F --> G
    S --> G
    T --> G
    K --> G
    L --> G
    D --> R[Code review]
    D --> R1[Independent full Contract and selected Chromium UI]
    G --> M[Merge to main once GitHub requirements are met]
    R --> M
    M --> P[Fresh CI stacks for Smoke, Contract, Integration and full UI]
    P --> P1[Smoke, Integration and UI update operational reports]
    M --> A2[CD Phase 1 - build and verify release candidate]
    A2 --> A3[Publish to GHCR under configured visibility policy]
    A3 --> A4[Save candidate.json with immutable digest]
    A4 --> A5[Phase 2A - retrieve and validate exact candidate]
    A5 --> A6[Deploy and verify temporary Staging]
    A6 --> A7[Verify QA access and run API suites]
    A7 -->|API pass| A8[Five critical Chromium journeys]
    A7 -->|Failure| A9[Attempt cleanup and retain Staging evidence]
    A8 --> A9
    A9 --> A10[Check optional Allure upload separately]
```

Each live PR or standalone pytest job provisions its own temporary WooCommerce stack and checks
readiness before testing. Documentation-only changes skip both entity matrices
after impact analysis. The full shared Contract workflow, eligible UI runs and
Allure report generation remain outside the gate. GitHub enforces required
checks and approvals through repository settings.

📚 See the [CI/CD Architecture Guide](./docs/ci/README_CI_ARCHITECTURE.md)
for workflow dependencies, test selection, reporting, and branch-protection details.

### Application builds and release artifacts

The project simulates the separation between Development, QA and DevOps
responsibilities found in mature enterprise CI/CD pipelines. WordPress and
WooCommerce are existing third-party application software; the project packages
them rather than developing their source code.

Two independent Dockerfiles are maintained:

See [Docker ownership and build contexts](./docs/ci/README_DOCKER_INFRASTRUCTURE.md#docker-ownership-and-build-contexts)
for the DEV, QA, shared infrastructure and DevOps responsibilities and build commands.

- **[`docker/dev/application/Dockerfile`](./docker/dev/application/Dockerfile) — Application image (DEV):**
  packages PHP, Apache, WordPress, WooCommerce, GraphQL plugins and themes.
  MySQL runs as a separate service.
- **[`docker/qa/Dockerfile`](./docker/qa/Dockerfile) — QA runner image (QA/SDET):**
  packages Python, pytest, HTTPX, Playwright and the automation framework
  for `make test-docker`. Look for `ecommerceapi-test-runner` in Docker
  Desktop under **Images**. Use the [standalone QA runner check](./docs/ci/README_DOCKER_INFRASTRUCTURE.md#verify-the-qa-runner-without-a-stack)
  to test the package without starting WooCommerce. Ordinary CI pytest
  jobs run directly on GitHub-hosted runners.

The application has two distinct build stages:

| Build stage | Purpose | Artifact destination |
|---|---|---|
| PR application build (CI) | Validate proposed application packaging changes before merging, when selected by change-impact analysis | Temporary CI runner (`wc-pr:$GITHUB_SHA`); not published |
| Release candidate build (CD Phase 1) | Prepare a verified, versioned application image from the merged `main` revision | Public GitHub Container Registry (GHCR) package |

**Before merge:** the conditional **Application image** job in
[`pr-validation.yml`](./.github/workflows/pr-validation.yml) builds a real Docker
image after the early checks pass. The
[shared readiness verifier](./scripts/infrastructure/verify_application.py) starts the image in an isolated Docker Compose stack with fresh
MySQL state. It checks startup, packaged component versions and activation,
REST and GraphQL readiness, and the integrity of the served application files.
It attempts to remove the temporary infrastructure on success or failure.

This job is not a pytest suite selected by the `pr` marker. Its build and
readiness results are enforced through the PR Quality Gate whenever the
application check is required. The ordinary Smoke, Contract and
Integration jobs still use their existing independently provisioned stacks;
they do not consume the newly built PR image.

For public base image pulls, optional read-only credentials and login errors,
see [Docker Hub access in CI](./docs/ci/README_DOCKER_INFRASTRUCTURE.md#docker-hub-access-in-ci).

## 📦 Continuous Delivery — Phase 1: Release candidate publication

**After merge:** [`continuous-delivery.yml`](./.github/workflows/continuous-delivery.yml)
runs on pushes to `main` (including PR merges), in a separate **Build WooCommerce
candidate** workflow. It builds the application from the integrated revision,
starts and verifies an isolated copy, then publishes under the configured registry
visibility policy. Existing post-merge suites run independently.

```mermaid
flowchart TD
    A["Push to main (including PR merge)"] --> B["Build WooCommerce application image"]
    B --> C["Start isolated stack and verify application readiness"]
    C --> D{"Configured GHCR visibility?"}
    D -->|Public| E["Verify public source, image contents and metadata"]
    D -->|Private| F{"Existing GHCR package matches policy?"}
    D -->|Invalid| X["Block publication"]
    E -->|Verified| F
    E -->|Failed| X
    F -->|Mismatch or unavailable| X
    F -->|Match| G["Authenticate Docker to GHCR and push candidate"]
    G --> H{"Recheck package visibility"}
    H -->|Mismatch or unavailable| Y["Fail and investigate uploaded image"]
    H -->|Match| I["Read push digest and pull immutable image"]
    I --> J{"Registry and local image IDs match?"}
    J -->|No| Z["Fail verification; no candidate manifest"]
    J -->|Yes| K["Generate candidate.json"]
    K --> L["Upload candidate.json to Actions artifacts"]
```

The arrows represent successful completion of each operation unless a failure
path is shown. Any build, readiness, authentication, push, digest readback or
manifest upload error also fails the job. A failure after pushing may leave an
image in GHCR; it is not an accepted candidate without successful verification
and a manifest from that run. The checks run in **one** job, not separate GitHub
checks for every node.

### Registry and release artifact configuration

Both jobs share the workflow visibility policy:

```yaml
GHCR_CANDIDATE_PACKAGE: testingwoocommerceapi-woocommerce-candidate
GHCR_CANDIDATE_VISIBILITY: public
```

This public portfolio lets reviewers download the application without a registry
login. A package is a named collection of image versions; the Docker image is
the deployable artifact, and a container is an instance of an image. The
[`publish_candidate.py`](./.github/scripts/release/publish_candidate.py) publisher
requires an existing GHCR package whose actual visibility matches the configured
policy. Omitting visibility defaults to private. Enterprise users can provision
a separate private package and change both configuration values, with no change
to the publishing logic.

For public uploads, [`public_image.py`](./.github/scripts/release/public_image.py)
checks the approved application layer fingerprints, base image identities,
configuration, build history and source/revision labels before publishing.
This is a reviewed-content safeguard, not a guarantee of secret detection.
The candidate build disables additional provenance and SBOM attestations for
now; see the [public image review policy](./docs/ci/README_CONTINUOUS_DELIVERY.md#review-a-public-image)
for the trade-off and the dependency-upgrade process.

Docker Hub supplies the upstream images; GHCR stores the built release
candidate. [Docker Hub credentials](./docs/ci/README_DOCKER_INFRASTRUCTURE.md#docker-hub-access-in-ci)
are separate from the built-in GitHub token used to publish the artifact.

### Where to verify the result

- **Actions → [Build WooCommerce candidate](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/continuous-delivery.yml):**
  verify the build, readiness, publishing and manifest upload steps.
- **[Packages → testingwoocommerceapi-woocommerce-candidate](https://github.com/users/Kwakic/packages/container/package/testingwoocommerceapi-woocommerce-candidate):**
  check package visibility and the exact `sha-...` image tag.
- **Actions run → Artifacts:** download `candidate.json` and use its full
  `image` reference (including `@sha256:`) to retrieve the verified image.
  The manifest records visibility, source commit, run, attempt, component
  versions and the immutable digest; it is a record, not the image itself.

A successful publication does not establish that independent post-merge tests
passed or that the image has release approval. Complete the
[Phase 1 acceptance checklist](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-1-acceptance-checklist)
and the [Phase 2A acceptance checklist](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-2a-acceptance-checklist).

Use the [Git Bash verification walkthrough](./docs/ci/README_CONTINUOUS_DELIVERY.md#verify-a-candidate-in-git-bash)
to check the manifest, inspect a digest-only image and run the disposable startup check.
For Staging, see [how the components interact](./docs/ci/README_CONTINUOUS_DELIVERY.md#how-the-components-will-interact-in-staging)
and the [Phase 2 architecture](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-2-architecture).
Follow the [six-step QA release assessment](./docs/ci/README_QA_RELEASE_ASSESSMENT.md)
to verify what was tested and explain when a single checkout failure should block promotion.

### CD Phase 2 — Temporary Staging deployment and API validation

**[Phase 2A](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-2a-deployment-foundation)**
pulls the published digest on a fresh runner, starts a temporary Staging shop,
and checks identity and access. [Phase 2B.1](./docs/ci/README_CONTINUOUS_DELIVERY.md#staging-runtime-check)
then checks that the QA framework can reach the same shop through REST,
GraphQL, MySQL and Chromium. [Phase 2B.2](./docs/ci/README_CONTINUOUS_DELIVERY.md#staging-api-validation)
runs Smoke, Contract and Integration. [Phase 2B.3](./docs/ci/README_CONTINUOUS_DELIVERY.md#staging-browser-validation)
checks five Chromium journeys on the same deployment, including checkout. Restrict the
GitHub environment `staging` to `main`. Use the [Phase 2 QA checklist](./docs/ci/README_QA_RELEASE_ASSESSMENT.md#phase-2-acceptance-checklist)
to review the hosted run. [Phase 2B.4](./docs/ci/README_CONTINUOUS_DELIVERY.md#staging-release-evidence)
adds an Actions summary and downloadable Markdown, JSON and JUnit results.
The [target delivery flow](./docs/ci/README_CI_ARCHITECTURE.md#target-delivery-flow)
separates PR checks, release validation and operational reporting.
[Phase 2C.1](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence)
compares post-merge and Staging selections offline.
[Phase 2C.2](./docs/ci/README_CONTINUOUS_DELIVERY.md#phase-2c2-operational-reporting-equivalence)
documents how to preserve CI history.
After a push to `main`, open **Actions → Build WooCommerce candidate → Summary**.
The [Staging Allure upload](./docs/ci/README_ALLURE.md#phase-2c33-secure-staging-allure-upload)
keeps checked results for seven days. **Staging reporting** tracks the upload
separately from the release verdict. Existing triggers and QA portal history stay unchanged.
Use the [local Staging history walkthrough](./docs/ci/README_ALLURE.md#isolated-staging-history)
to open a consolidated report from the three original archives.
The [combined site rehearsal](./docs/ci/README_ALLURE.md#rehearse-the-combined-site)
adds that report to a **local copy** of the QA portal. The
[controlled Pages writer](./docs/ci/README_ALLURE.md#hosted-rollout-contract)
can publish verified reports automatically on `main`. Manual runs default to
preview. In the [QA Report Index](https://kwakic.github.io/TestingWoocommerceAPI/#staging),
compare the latest attempt with the latest complete release before opening
[Staging Allure](https://kwakic.github.io/TestingWoocommerceAPI/staging/release/).
The [Staging card](./docs/ci/README_ALLURE.md#staging-release-in-the-qa-portal)
explains when a newer attempt has no replacement report.
Once the workflow is on `main`, use the
[QA reporting monitor](./docs/ci/README_ALLURE.md#operational-monitor)
to investigate missing runs, late reports and delivery failures.
Approval and Production promotion remain future work.

Use the [scripts guide](scripts/README.md) to locate release and infrastructure
tools. The [reporting guide](scripts/reporting/README.md) maps verification,
history, publication, previews and the portal to their implementations and tests.

📚 See the [Continuous Delivery Guide](./docs/ci/README_CONTINUOUS_DELIVERY.md)
for implementation details, local builds, artifact inspection and release
candidate verification.

---

## ✨ Core architectural principles

- 🏗️ **Domain-Driven Architecture** — Organizes the framework into independent business entities (Customers, Orders, Products, Coupons), each with its own REST/GraphQL API tests, UI tests where applicable, DAO, validators, models, helpers, and test data.

- 🐳 **Reproducible Test Environment** — Spins up a complete WordPress + WooCommerce stack using Docker, providing a deterministic environment for API and Playwright UI testing. The environment can be prepared separately with `make install`, `make up`, and `make setup`, or bootstrapped together with `make run`.

- 🌍 **Environment-Aware Configuration** — Uses `API_ENV` together with entity configuration files to resolve endpoints dynamically, completely separating environment selection from authentication.

- 🧩 **Metadata-Driven Framework** — Automatically discovers entities, registers pytest plugins, generates CI matrices, and scales as new business domains are added with minimal configuration.

- 📝 **Structured Logging Architecture** — Implements a dual-layer logging system with developer-friendly console output and optional structured JSONL artifacts enriched with test context, correlation IDs, Git metadata, CI metadata, request details, and automatic payload redaction. An optional OpenTelemetry Collector integration can forward a run's JSONL records to an organization's OTLP endpoint without changing the test runner's logging path.

- 🧪 **Test Data Architecture** — Separates test-data generation, scenario customization, system provisioning, resource ownership, stable seed data, cleanup, and pytest lifecycle management through Factory, Builder, Provisioner, Ownership, and Fixture layers. The same data-preparation model is designed for REST, GraphQL, and Playwright UI scenarios.

- **Shared HTTP Transport** — Uses HTTPX for both execution modes. Protocol clients reuse request construction, authentication, retry decisions and response models. Concrete transports manage network I/O and connection pools, independently of WooCommerce-specific logic.

- **Controlled Async Concurrency** — Async fixtures own a connection pool for the test event loop. Independent HTTP operations can overlap within a test using `asyncio.TaskGroup`; existing synchronous tests and data fixtures remain supported.

- ⚡ **Parallel Test Execution** — Uses `pytest-xdist[psutil]` to run tests across available physical CPU cores. CI passes `-n auto` through the shared runner; tests own mutable data and do not depend on execution order.

- **Team ownership** — Domain teams maintain their tests and framework components. The QA platform maintains shared fixtures, CI and reporting. [Ownership and review rules](./docs/framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews)

- 🔄 **Segmented CI/CD Pipelines** — A central GitHub Actions pull-request workflow coordinates static checks, Unit, Preflight, shared and selected Smoke, focused shared Contract and curated Integration behind one PR Quality Gate. Dedicated workflows also cover Regression, Performance, Contract, Security, and UI validation.

- 🤖 **Automated Action Updates** — Dependabot checks pinned GitHub Actions weekly and opens update PRs for review. Secret-backed UI tests are skipped on Dependabot PRs and run on trusted pushes to `main`. See the [CI guide](./docs/ci/README_CI_ARCHITECTURE.md#github-actions-dependency-updates).

- 📊 **Automated QA Reporting** — Produces independent downloadable Allure reports and publishes eligible reports with serialized, attempt-aware history updates, safe duplicate handling and atomic Git branch publication.

- 🎭 **Multi-Layer Test Automation** — Combines REST API, GraphQL API, database validation, and Playwright browser testing in a single pytest-based automation framework.

- 🔐 **Multi-Protocol Authentication** — Uses WooCommerce OAuth1 for REST API tests and WordPress Application Passwords over HTTP Basic Auth for authenticated GraphQL mutations, while keeping authentication independent from endpoint configuration.

---

### 🧪 Test Data Architecture

Test data is treated as a **first-class architectural concern**, separating data generation, scenario customization, system provisioning, ownership, and cleanup.

The framework distinguishes **stable environment seeds** from **dynamic test-owned data**, ensuring baseline UI personas and other shared resources are protected from normal test cleanup.

📚 [Explore the Test Data Architecture](./docs/development/README_TEST_DATA_ARCHITECTURE.md)

For the products, images and customer accounts created during setup, see
[Baseline test data](./scripts/data/README.md). It explains what a repeat run
updates and which credentials the UI workflow needs.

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
| **Async API** | Representative concurrent REST reads, authentication, GraphQL execution, product lifecycle and transport cancellation |
| **Security** | Authentication and security-oriented validation |
| **Performance** | Response-time benchmarks with defined thresholds |

This structure makes the test strategy visible at a glance: **functional correctness, integration behavior, contracts, data consistency, security, browser workflows, and performance are treated as distinct quality concerns.**

---



<a id="-live-qa-portal"></a>

## 🌐 QA Report Index

The [QA Report Index](https://kwakic.github.io/TestingWoocommerceAPI/) links to the Allure reports published on GitHub Pages.

API reports are organized by **entity and suite**, for example:

```text
/customers/smoke
/customers/integration
/products/smoke
```

The [Playwright Allure report](https://kwakic.github.io/TestingWoocommerceAPI/ui/)
is published separately:

```text
/ui/
```

The UI report combines browser-specific results from the Chromium, Firefox, and WebKit CI matrix when the full browser policy applies.

When Playwright tracing is enabled, local Allure results attach a failed test's
trace ZIP to that test. CI keeps trace contents out of the published reports
and uploads traces for failed UI test runs as browser-specific, seven-day
GitHub Actions artifacts. The shared CI action enables these uploads; passing
UI runs do not publish trace artifacts. In a public repository, artifact
access follows the repository's visibility and can expose captured page and
network data, so keep test data safe to share.

Test execution, downloadable HTML, `gh-pages` publication and live Pages deployment are separate. A publication retry does not rerun tests or duplicate an already published source. See the [Allure publication and recovery guide](docs/ci/README_ALLURE.md#recover-a-failed-or-canceled-publication).

The index groups API, UI and shared evidence. It shows ownership, published
results and execution dates in Europe/Madrid. Unit, Preflight, Contract and
Security link to their workflow runs for artifact evidence. [How to read the QA Report Index](docs/ci/README_ALLURE.md#read-the-qa-portal)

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

    O --> H[REST and GraphQL clients - sync]
    O --> Q[REST and GraphQL clients - async]
    H --> HT[HTTPX Client]
    Q --> AT[HTTPX AsyncClient]

    G --> I[Helpers]
    G --> J[Validators]
    G --> K[DAO Layer]

    HT -->|REST / GraphQL HTTP| E
    AT -->|REST / GraphQL HTTP| E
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

Activate this checkout’s virtual environment and run an Orders smoke selection:

```bash
API_ENV=test python -m pytest tests/orders/api -m smoke
```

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
| WAMP, existing local site | Host `.venv` / Python | Existing WAMP installation outside Docker | REST `localhost:8888/kwakiweb`; DB settings from `.env.wamp` (current WAMP MySQL port: `8889`) | `.env.wamp`; `API_ENV=local pytest tests/orders/api -m orders -n auto` (REST tests only) |
| Docker, host-based | Host `.venv` / Python | Compose `wordpress` (WordPress + WooCommerce plugin), `db`, and `wpcli` | Default REST/GraphQL `localhost:8080` and MySQL `127.0.0.1:3306`; named stacks use configured host ports | `.env`; `make install`, then `make up` and `make setup` for initial preparation; use `make test` or a focused pytest command afterwards |
| Docker, containerized | Custom test-runner container | Same three Compose services | REST/GraphQL `wordpress`; MySQL `db:3306` | `.env` plus runner overrides; `make test-docker` (full or selected pytest run; managed or reused infrastructure) |
| GitHub Actions CI | GitHub-hosted runner | Same three Compose services | REST/GraphQL `localhost:8080`; MySQL `127.0.0.1:3306` | GitHub Actions supplies its own environment; PR/push or a manual workflow run |

`API_ENV` selects the endpoint and credentials profile. A pytest path or
`-m` expression selects which tests run, and `-n auto` runs them in parallel.
These are separate choices: for example, `API_ENV=local pytest tests/orders/api -m orders -n auto`
selects the Orders tests and points them at WAMP.

Docker Compose has exactly three services: `wordpress`, `db`, and `wpcli`.
WooCommerce is a plugin inside `wordpress`, not its own container. WAMP is an
existing external installation and requires no Docker startup, provisioning,
or cleanup. Copy `.env.wamp.example` to the ignored `.env.wamp` and fill in its
REST API and MySQL credentials. With the project virtual environment active,
run a WAMP REST selection from Bash or Git Bash like this:

```bash
API_ENV=local pytest tests/orders/api -m orders -n auto
```

In PowerShell, run the equivalent command with the project interpreter:

```powershell
$env:API_ENV = "local"
.\.venv\Scripts\python.exe -m pytest tests/orders/api -m orders -n auto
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

For normal development, `make run` provisions WooCommerce and runs the full suite on the host. For a focused run, you can prepare the site once with `make install` and `make up && make setup`, then select tests directly:

```bash
API_ENV=test python -m pytest tests/orders -m smoke
```

Activate the checkout’s development virtual environment before invoking Python. The [test commands and marker reference](./docs/getting-started/README_TEST_EXECUTION_GUIDE.md) covers the full suite, individual tests, Docker managed and reuse modes, WAMP, parallel workers and GitHub Actions. For on-demand CI artifacts, see [Manual Entity Tests and its Allure report](./docs/ci/README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand).

---

## Synchronous and asynchronous API tests

HTTPX is the framework's HTTP implementation in both execution modes. Ordinary
CRUD tests can remain synchronous. Async tests are useful when independent
network operations can overlap or when concurrency is itself part of the behavior
under test. `pytest-xdist` runs separate tests across worker processes; it does
not replace `asyncio` concurrency inside a test.

```python
import asyncio
import pytest


@pytest.mark.asyncio
async def test_read_collections(async_api_client):
    async with asyncio.TaskGroup() as group:
        products = group.create_task(
            async_api_client.get("products", {"per_page": 1})
        )
        orders = group.create_task(
            async_api_client.get("orders", {"per_page": 1})
        )

    for task in (products, orders):
        assert task.result().status_code == 200
```

This illustrative test overlaps two independent reads. Simply using `await` on
successive requests does not make them concurrent. The default async transport
allows four active attempts per pool; total concurrency also depends on the
number of active pools and xdist workers.

After preparing the Docker site and activating the development environment, run
existing async examples on the host:

```bash
API_ENV=test python -m pytest -v tests/shared/contracts/rest/test_async_rest.py tests/shared/contracts/graphql/test_async_graphql.py tests/products/api/test_async_product_lifecycle.py
```

See the [async test-development guide](./docs/development/README_TEST_DEVELOPMENT_GUIDE.md#48-writing-asynchronous-api-tests)
and [API Client Guide](./docs/development/README_API_CLIENT.md#using-async-clients)
for test design, fixture ownership, cleanup and network configuration.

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
| | [API Client Guide](./docs/development/README_API_CLIENT.md) | HTTPX sync/async clients, authentication, connection pools, retry and network policies |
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
| | [Continuous Delivery Guide](./docs/ci/README_CONTINUOUS_DELIVERY.md) | Application packaging, immutable release candidates and artifact verification |
| | [QA Release Assessment](./docs/ci/README_QA_RELEASE_ASSESSMENT.md) | Verify a deployment, assess customer risk and write a GO, NO-GO or BLOCKED recommendation |
| | [Allure Reporting Guide](./docs/ci/README_ALLURE.md) | Report generation and publication |
| | [Environment & CI Guide](./docs/ci/README_ENV_AND_CI.md) | Environment-to-pipeline mapping |
| | [Docker Infrastructure Guide](./docs/ci/README_DOCKER_INFRASTRUCTURE.md) | Local containerized runner and Docker infrastructure |
| | [Git Workflow Handbook](./docs/ci/README_GIT_WORKFLOW_HANDBOOK.md) | Branching and PR conventions |
| | [GitHub Production Settings](./docs/ci/README_GITHUB_PRODUCTION_SETTINGS.md) | Required checks, review and branch protection |
| **Contributing** | [Contributing Guide](./docs/contributing/README_CONTRIBUTING.md) | Contribution workflow |
| | [Changelog Guidelines](./docs/contributing/README_CHANGELOG_GUIDELINES.md) | Changelog conventions |
| | [Pyproject Guide](./docs/contributing/README_PYPROJECT.md) | Packaging and dependency notes |
| | [Git Worktree Guide](./docs/contributing/README_GIT_WORKTREE_GUIDE.md) | Separate checkouts, environments and local stacks |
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

See the [shared unit test guide](tests/shared/unit_tests/README.md) to locate component tests, fixtures and offline checks.

📚 [Full Project Structure](./docs/project-structure/README_project_navigation.md)

---

## 🔐 Authentication Model

| Protocol | Authentication |
|---|---|
| REST API | WooCommerce OAuth1 with API keys |
| GraphQL API | HTTP Basic Auth using WordPress Application Password |

REST and GraphQL authentication are intentionally independent from endpoint/environment configuration. These are the default service identities in both execution modes; OAuthLib signs OAuth1 requests after HTTPX prepares them. Use canonical endpoints for signed traffic because automatic redirects are not re-signed.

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
| 🌐 QA Report Index | [Browse published test results](https://kwakic.github.io/TestingWoocommerceAPI/) |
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
