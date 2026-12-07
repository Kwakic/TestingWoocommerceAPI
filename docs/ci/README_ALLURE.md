# 📊 Allure Reporting Guide

A quick guide to understanding how Allure works in this framework.

---

## 🚀 What is Allure?

```text
pytest
  ↓
reports/allure-results
  ↓
Allure CLI
  ↓
HTML report
```

`pytest.ini` configures:

```ini
addopts = --alluredir=reports/allure-results
```

so test execution produces raw Allure results that can be rendered into an
interactive HTML report.

---

## 💻 Local development

### Run API tests

```bash
pytest -m customers
pytest -m "products and graphql"
```

### Run UI tests

```bash
pytest -m ui --browser chromium
pytest -m ui --browser firefox
pytest -m ui --browser webkit
```

The UI tests use the same Allure integration as the API tests.

Playwright tracing can be enabled locally for failed tests or for every test:

```bash
# Keep traces only for failed tests
pytest -m ui --browser chromium --tracing retain-on-failure --output reports/playwright

# Keep a trace for every test
pytest -m ui --browser chromium --tracing on --output reports/playwright
```

For a local run, the failed test's Allure result includes its trace ZIP as an
attachment. Download it from the test's Attachments section and inspect it with:

```bash
playwright show-trace path/to/trace.zip
```

The session-persistence test launches persistent browser profiles directly, so
its custom contexts use the same trace mode and output directory through the
`trace_custom_context` fixture.



### 🔍 Preview a report

```bash
allure serve reports/allure-results
```

This generates a temporary HTML report, starts a local server and opens it in
your browser.

### Generate a permanent report

```bash
allure generate reports/allure-results -o reports/allure-report --clean
allure open reports/allure-report
```

The plugin automatically:
- 🧹 Cleans previous results
- 📝 Writes new Allure results
- 🌍 Creates `environment.properties`
- 🏷️ Creates `categories.json`

---

## ⚙️ AUTO_ALLURE_REPORT

Set:

```text
AUTO_ALLURE_REPORT=true
```

For host-based runs with Allure CLI and Java available, the framework can
automatically generate:

```text
reports/allure-report
```

after pytest finishes. `make test-docker` disables automatic HTML generation
inside the runner; use the raw results on the host. GitHub Actions uses its
separate report workflow where configured.

When disabled, pytest still produces:

```text
reports/allure-results
```

---

## 🤖 CI Reporting Architecture

GitHub Actions separates test execution from report generation.

```mermaid
flowchart TD
    A["GitHub Actions test workflow"] --> B["reusable-test-runner.yml"]
    B --> C["Raw Allure results, JUnit XML and structured logs"]
    B --> T["Failure-only UI traces, when available"]
    C --> D{"HTML report configured?"}
    D -->|No| R["Raw artifacts remain in Actions"]
    D -->|Yes| E["reusable-allure-report.yml"]
    E --> F["HTML report artifact"]
    C --> G{"Eligible operational run?"}
    G -->|Yes| H["Queued publisher restores history and renders raw results"]
    H --> I["One gh-pages commit for reports, history and QA Portal"]
    I --> K["GitHub-managed Pages deployment"]
```

Manual Entity Tests generate downloadable reports without publishing to the
QA Portal. Contract, Security and Preflight retain raw artifacts. Report
availability depends on the configured jobs and the results produced.

### API entity reports

API suites are generated independently per entity and suite:

```text
report-customers-smoke
report-products-integration
report-orders-regression
...
```

The dashboard organizes them as:

```text
/customers/smoke/
/products/integration/
/orders/regression/
```

### UI / Playwright report

UI is a standalone testing domain.

The browser matrix produces:

```text
ui-chromium-allure-results
ui-firefox-allure-results
ui-webkit-allure-results
```

The reusable Allure workflow extracts each browser archive separately. Allure
reads the available result directories together so the report includes each
browser's tests and environment metadata in one HTML artifact.

```text
report-ui
```

The operational publisher independently generates the public UI report from validated raw browser evidence and persistent history. The QA Portal exposes that report at:

```text
/ui/
```

Open **UI Quality → Playwright** in the [QA Portal](https://kwakic.github.io/TestingWoocommerceAPI/)
for the published result, its dates, and links to Allure and GitHub Actions.
The portal groups UI and Shared under QA platform. It displays business-tier badges for registered API entities.

Only `dashboard-publisher.yml` writes the assembled portal to `gh-pages`.
It checks that an artifact run belongs to an approved workflow on the
repository's default branch before downloading it. To republish manually,
start that workflow from the default branch and enter the report-producing
workflow run ID.

### Read the QA Portal

The index groups reports under **API Quality**, **UI Quality**, and
**Shared Framework Quality**. API ownership and criticality come from the entity
registry. Shared jobs without public HTML, such as Unit, Preflight, Contract and
Security, link to Actions. The **Published result** column describes the tests in
that Allure report. Check the source run for the full workflow outcome and
**Publication runs** for publisher failures.

**Executed** is the start time recorded by Allure. **Published** is the
timestamp recorded when the publisher staged that report for deployment.
Older reports may have an execution time and source run but no confirmed
publication time. The index displays `DD/MM/YYYY` and 24-hour time in
`Europe/Madrid`, while metadata stays in UTC. Allure retains its own date display.

**Stale** means the next scheduled Regression or Performance run is overdue
by at least two hours. Smoke, Integration and UI run on events, so the index
shows their execution dates without an age limit. Use the workflow link to
check for newer executions. Missing results and unavailable counts are
shown explicitly.

The UI workflow passes `tier: critical` as a workflow input. The portal renders the Playwright row without a tier badge, and raw UI results omit the API entity tier label.

UI tests use repository secrets to seed their isolated test accounts. For
security, the UI test job is skipped for pull requests from forks and
Dependabot. The UI report job is also skipped on Dependabot runs. Forks do not
receive repository secrets, and Dependabot-triggered runs can access Dependabot
secrets but not regular Actions secrets. The seeded `UI_CUSTOMER_*` values are
Actions secrets, so the UI suite runs on eligible same-repository human pull
requests, trusted pushes to `main`, and manual workflow runs. This keeps the
customer credentials unavailable to Dependabot while still testing merged
changes on `main`.

Failed UI tests produce traces on the runner, and the CI configuration enables
uploading browser-specific `ui-<browser>-playwright-traces` artifacts for seven
days. The upload runs only when pytest fails and at least one trace ZIP exists;
successful UI runs do not publish trace artifacts. The diagnostic step logs
whether `reports/playwright/` exists, how many ZIPs were found, their paths,
and why upload is skipped when applicable. If the action flag is set to
`false`, the Allure result explains how to reproduce the trace locally. Trace
uploads do not replace or disable the separate Allure results, JUnit, or
structured-log artifacts. The local value remains in `.env` and `.env.example`
for configuration consistency.

Trace files can contain page, screenshot, DOM, and network data. In a public
repository, artifact access may be public; use test data safe for the
repository's audience or set `PLAYWRIGHT_TRACE_ARTIFACT_ENABLED=false` in the
CI action to disable uploads.

---

## 🌐 Public vs internal reports

Not every CI workflow is published to GitHub Pages.

| Suite | Allure | GitHub Pages |
|---|---|---|
| [Manual Entity Tests](./README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand) | HTML and raw artifacts for this run | ❌ |
| Smoke | ✅ | ✅ |
| Integration | ✅ | ✅ |
| Regression | ✅ | ✅ |
| Performance | ✅ | ✅ |
| UI / Playwright | ✅ | ✅ |
| Preflight | ✅ raw artifacts | ❌ |
| Contract | ✅ raw artifacts | ❌ |
| Security | ✅ raw artifacts | ❌ |

Security, Contract and Preflight remain artifact-only rather than being
published to the QA Portal. Artifact-only does not mean private: access
follows GitHub repository and Actions permissions.

### Manual Entity Tests reports

Open the completed **Manual Entity Tests** run in GitHub Actions, select
**Summary → Artifacts**, and download `report-<entity>-<suite>`, for example
`report-orders-regression`. Each selected entity has its own report, including
when `all` is selected. Manual reports do not replace the published QA Portal
reports or update their history. They remain with the workflow run.

See [how to run an entity suite on demand](README_CI_ARCHITECTURE.md#run-an-entity-suite-on-demand)
and [open the downloaded Allure HTML report](README_CI_ARCHITECTURE.md#open-the-allure-html-report)
for the complete steps and local viewing commands.

---

## 📦 CI artifacts

### Ownership and execution metadata

Previously, an Orders test used `orders` for both its service and team. Phase 5
keeps `orders` as the service and reads `purchase team` and `tier: critical`
from `entity_metadata.py`. The service identifies the domain or test scope,
the team identifies who owns it, and the tier describes business criticality.
The requested CI suite, such as Smoke, describes the test selection. Allure's
standard suite groups continue to describe the test layout.

| Test path | Allure `service` | Allure `team` | Allure `tier` |
|---|---|---|---|
| `tests/orders/` | `orders` | `purchase team` | `tier: critical` |
| `tests/products/` | `products` | `catalog team` | `tier: high` |
| `tests/shared/` | `shared` | `QA platform` | Omitted |
| `tests/ui/` | `ui` | `QA platform` | Omitted |

Open a raw Allure `*-result.json` file to inspect those labels, including on
tests skipped during setup. In the HTML report, the **Environment** panel
shows the reported scopes, logical teams, execution type, requested CI suite,
pytest exit code and recorded outcome totals. In a parallel run these totals
come from the pytest controller after it receives worker reports.
For a merged UI report, the Environment panel identifies one browser job.
Use the Allure Overview for results across browsers.

### Find the report for a run

Open **Actions → Workflow run → Summary**. The test job links its uploaded raw
Allure results, logs and JUnit results. The report job links the HTML ZIP when
generation and upload succeed. PR and Manual Entity Tests reports stay attached
to their runs. Each selected API entity keeps its own report. The operational
publisher continues to publish eligible reports and maintain their history on
the QA Portal.

Raw Allure results, JUnit files and structured logs are retained for 14 days.
Generated HTML report artifacts are retained for 30 days. Failed UI trace
artifacts are retained for seven days when pytest fails and traces exist. The
GitHub Pages portal keeps the published reports and their trend history
separately.

API entity jobs use predictable artifacts such as:

```text
customers-smoke-allure-results
customers-smoke-structured-logs
customers-smoke-junit-results
```

UI browser jobs use:

```text
ui-chromium-allure-results
ui-chromium-structured-logs
ui-chromium-junit-results
ui-chromium-playwright-traces  (failed UI runs with traces; 7 days)

ui-firefox-allure-results
ui-firefox-structured-logs
ui-firefox-junit-results
ui-firefox-playwright-traces  (failed UI runs with traces; 7 days)

ui-webkit-allure-results
ui-webkit-structured-logs
ui-webkit-junit-results
ui-webkit-playwright-traces  (failed UI runs with traces; 7 days)
```

The browser-specific UI Allure results are merged before HTML generation.

---

## 📈 Persistent Allure History

The source workflow uploads raw results for each entity or browser. Its downloadable
HTML is a standalone report. The operational publisher uses the validated source
run's raw artifact IDs and the latest committed history for each destination.
A failed preview-HTML job can therefore be recovered while raw results exist.
If an HTML artifact advertises a destination whose raw results are missing,
publication stops. An entity that uploaded neither artifact supplies no evidence.

### Publication order and retention

Only the publisher holds the repository-wide `github-pages-publisher` lock.
One job runs and up to 100 wait with `queue: max`. GitHub can cancel additional
jobs when the queue is full. Jobs enter the queue when ready, so a later test
execution can publish first. Test matrices and pytest workers continue to run
independently. [GitHub Actions concurrency](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)

Each report path has its own history. Within that path, the source workflow's
run number orders executions and its run ID identifies a publication, including
repeated requests for the same run. For example, if Smoke #42 publishes before
#41, the publisher restores the history from before #42, generates #41, then
rebuilds #42 with that history. The dashboard still links to #42, with its
original counts, commit and publication timestamp. The trend and per-test
history now include both executions. A duplicate request produces no commit.

### Source reruns and publisher retries

GitHub keeps the source run ID and run number when someone reruns tests and
increments the attempt. A publisher retry with identical evidence leaves the
report and history untouched. A newer test attempt replaces the same logical
run's history point. For example, when Smoke #42 changes from failed on
attempt 1 to passed on attempt 2, the dashboard shows passed and the trend
contains #42 once. If #43 already exists, the publisher also rebuilds #43
against the corrected history and keeps #43 on the dashboard.

For each entity, shared job or browser, the publisher selects its last test
job through the requested attempt. It matches the raw artifact name and its
GitHub creation time to that job's successful upload step. New producers also
write the source run and attempt into the archive for verification. The
per-path run record keeps the job ID, producing attempt and immutable artifact
ID. In a failed-jobs-only UI rerun, a browser that ran again supplies fresh
evidence. Each other browser contributes its preceding evidence. A report's
`source_attempt` is the newest producing attempt it contains. The site's
`build.json` records the source attempt requested for publication.

Superseded automatic requests and already published attempts cannot replace
newer results. A missing upload, expired raw archive, ambiguous match or
conflicting archive provenance stops staging before the branch write. Legacy
uploads can be attributed using GitHub's job and upload records. A report
imported as a legacy baseline has no pre-run checkpoint, so replacing that
baseline with a newer attempt is unavailable.

### Replay limits

The publisher keeps up to 20 run records per destination in
`publication-state/`. Each record identifies immutable raw artifact IDs and
has a compressed copy of the native Allure history immediately before that run.
An out-of-order insertion or replacement by a newer attempt may need to download and regenerate newer retained runs. The site stores generated reports and history checkpoints. Raw archives
stay in Actions and temporary runner storage. Allure manages its own trend
and per-test retention. [Allure 2 history and retries](https://allurereport.org/docs/history-and-retries/)

Existing published history becomes the starting checkpoint. Older legacy trend
entries lack source identities. Requests at or before that legacy run, and
requests older than a full replay window, are skipped to avoid double counting.
Migration requires an identifiable source run for the existing report.

### Recover a failed or canceled publication

1. Open the **source test workflow → Summary → Artifacts**. Copy its run ID
   from the URL. Raw `*-allure-results` uploads are retained for 14 days.
   For a late insertion or attempt replacement, the raw artifacts for subsequent runs being replayed
   must also remain available. HTML previews remain downloadable for 30 days.
2. Open **Actions → Deploy GitHub Pages 🚀 → Run workflow** on the default
   branch. Enter the source test run ID. This requests publication only.
3. Open the publisher job (`deploy-dashboard`). Check **Validate report source**
   in the separate validation job, then **Generate reports and stage the
   dashboard** and **Publish staged site to gh-pages** in the publisher job. The first failing step
   identifies validation, artifact, rendering or branch-write failures. A retry
   starts with a fresh branch checkout. A completed duplicate skips the push.
4. If publication changes the site, inspect the new `gh-pages` commit. Its `build.json` identifies the triggering
   run and affected paths. Each report's `publication.json` identifies the run
   currently shown. The index, reports, history and run records move together in
   one fast-forward push. A failed stage or rejected push leaves the prior commit
   available in full. Retry if another writer moved the branch.
5. Check the separate **Pages build and deployment** run and the live report's
   **Source run** link. GitHub controls deployment of the branch to the live
   site and may supersede intermediate deployments. If the branch already
   contains the correct report, investigate or retry the Pages deployment.
   Republishing a duplicate produces no new branch event.
   [GitHub Pages publishing sources](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)

If a required raw archive has expired or was deleted, its HTML preview can
still be inspected during HTML retention. Reconstructing the original
historical report requires its raw inputs.

### Validate a publisher change on GitHub

1. After merge, observe the next eligible default-branch operational run with
   raw artifacts. Automatic publication uses the default-branch workflow.
2. Check the publisher and its `gh-pages` commit. Verify the source run ID,
   attempt, SHA, report counts, a single trend entry for the run, and the QA
   Portal source link.
3. Confirm the separate GitHub-managed Pages deployment and open the live
   report to verify the same evidence.
4. Dispatch **Deploy GitHub Pages 🚀** on the default branch with the same
   source run ID and unchanged attempt. Confirm a skipped push, one history
   point and no additional commit for that source. Other suites may advance
   the branch during this check.

A successful duplicate dispatch may report `Source run ... already accounted for or outside retained history.` For a known current run, verify the `deploy-dashboard` job skips **Publish staged site to gh-pages**. An out-of-window run can also be a no-op, so choose a known current run for this check.

Pre-merge hosted validation requires an isolated repository with its own
eligible default-branch source runs and Pages configuration. Local checks and
the PR Quality Gate cover different parts of the release.

### Hosted validation example — 7 December 2026

Following the reporting reliability change (`7da1ace`), Smoke #322, Integration #272 and UI #175 were published, and later scheduled Regression and Performance reports were visible on the QA Portal. A manual duplicate dispatch of Smoke source run `47326660468` completed successfully in publisher #792 (22 seconds). Its summary reported the source was already accounted for or outside retained history, and **Publish staged site to gh-pages** was skipped. This demonstrates the no-op behavior for that published source. The screenshots also showed existing UI and Shared Smoke trends; individual historical entries and exceptional hosted source-rerun/recovery cases were not independently checked.

---

## 🔧 Requirements

- `allure-pytest`
- Allure CLI for local HTML generation
- Java for the Allure CLI

CI installs the required Allure CLI and Java runtime during report generation.

---

## 📝 Quick Reference

| Task | Command |
| :--- | :--- |
| Run API tests | `pytest -m customers` |
| Run UI on Chromium | `pytest -m ui --browser chromium` |
| Run UI on Firefox | `pytest -m ui --browser firefox` |
| Run UI on WebKit | `pytest -m ui --browser webkit` |
| Preview report | `allure serve reports/allure-results` |
| Generate HTML | `allure generate reports/allure-results -o reports/allure-report --clean` |
| Open report | `allure open reports/allure-report` |

💡 **Recommendation:** During development, use:

```bash
allure serve reports/allure-results
```

It is the fastest way to inspect the latest local execution.

---

**Last updated:** 2026-12-07
