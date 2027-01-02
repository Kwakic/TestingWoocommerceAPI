# 📊 Allure Reporting Guide

A quick guide to understanding how Allure works in this framework.

[Local development](#-local-development) · [CI reporting](#-ci-reporting-architecture) ·
[Verify a Staging source](#verify-the-staging-publisher-source) ·
[Rehearse locally](#rehearse-the-combined-site) ·
[Inspect a hosted preview](#hosted-rollout-contract) ·
[Check report health](#operational-monitor) ·
[Publication rules](#publication-and-failure-rules)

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
    H -->|Preview only| P["Validated site artifact"]
    H -->|Writes enabled and changes verified| I["One gh-pages commit for reports, history and receipts"]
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

## Phase 2C.2 operational reporting review

**Decision — preserve CI history and start a separate Staging series.**
Phase 2C.2 introduced the offline credential check. The
[hosted policy](#hosted-rollout-contract) now controls when verified
Staging evidence can enter public history.

### What would disappear if we removed a push trigger?

| Producer today | What QA receives | What Staging can replace today | Decision |
|---|---|---|---|
| Shared and entity Smoke | Per-scope Actions artifacts, HTML and Pages history | Case outcomes on the packaged image, without per-scope Allure history | Keep both CI paths until the reporting gap is resolved |
| Entity Integration | Per-entity results, diagnostics, HTML and Pages history | Serial release results with a different suite split and timing | Keep the CI series intact |
| Shared Contract | Actions summary, JUnit, raw Allure and available logs. No Pages dashboard | Contract outcomes in consolidated release evidence | Verify diagnostic needs before changing the trigger. Creating a public Contract dashboard is out of scope |
| Full UI | Browser-specific artifacts and a combined UI report with history | Five critical Chromium journeys only | Retain the full UI push trigger and separate its trends from critical UI |
| Regression and Performance | Scheduled entity reports, history and portal freshness | Neither suite is part of Staging | Preserve both schedules and histories |
| Security and Preflight | Actions artifacts, no public dashboard | No equivalent release suite | Keep independent |
| PR checks and Manual Entity Tests | Run-specific results and available previews | Different selection and purpose | Keep outside operational history |

The [CI test runner](../../.github/workflows/reusable-test-runner.yml) attempts
to upload raw Allure, structured logs and JUnit for 14 days. Optional failed
UI traces have a seven-day retention period. The [preview job](../../.github/workflows/reusable-allure-report.yml)
retains generated HTML for 30 days where configured. The [Pages publisher](../../.github/workflows/dashboard-publisher.yml)
uses eligible raw results from the default branch. It checks the source
workflow, commit and attempt, then matches artifacts to producing jobs.
It regenerates reports with history independently of the HTML previews.
Compare the [publication and replay rules](#publication-order-and-retention)
before changing producer names, artifact names or report destinations.

The [Staging workflow](../../.github/workflows/continuous-delivery.yml) retains
`staging.json`, `summary.md` and `junit.xml` for 30 days. These describe the
candidate, suite outcomes and cleanup. The sanitized case names omit parameter
values. They cannot reconstruct Allure test identity, per-test timings, labels,
steps or attachments. Converting that JUnit file into a replacement trend
would lose information.

For comparison, today's Allure plugin writes `ENV` and available Git and
CI metadata to `environment.properties`. The publisher records the source
SHA and attempt in its ledger and builds `executor.json` with run number
and URL. Neither establishes the deployed image digest. The following
requirements apply to the future migration, not to existing published files.

### History boundary and attribution

Keep existing `<entity>/<suite>/`, `shared/smoke/`, `ui/` and their publication state
intact. Reserve `staging/release/` for the consolidated report and
`publication-state/staging/release/` for hosted replay state.
The [local rehearsal](#isolated-staging-history) starts with empty history.
Do not copy checkpoints, merge counts, backfill from JUnit or overwrite CI
paths. The [controlled publisher](#hosted-rollout-contract) verifies the CD
producer and its consolidated artifacts before updating Staging separately.

Record the last CI and first Staging run links, UTC times, full commit SHAs,
first candidate digest and selection differences at cutover. Keep earlier
CI reports accessible and mark a retired series with its last refresh date.
Preserve one history point per logical run within each series. Rehearse
duplicate publication, partial reruns, missing inputs and rollback separately.

| Future report field | Source and validation |
|---|---|
| Environment and source | Set `ENV=ci` or `ENV=staging` and full `git_commit` in `environment.properties`. Include the tested SHA even for scheduled runs. Compare with the source run, never the publisher checkout. |
| Candidate | Include `image_digest=sha256:…` for Staging. Match the validated manifest and release evidence. CI uses `not_applicable` when no candidate was deployed. |
| Traceability | Include source run ID, attempt and publisher attempt where applicable. Generate `executor.json` from trusted metadata with source run URL, build order and an environment-specific build name. Show the same identity in the portal and summaries. |
| Ownership and scope | Preserve entity, team, criticality and suite separately using framework metadata. Retain the actual browser and distinguish full UI from critical UI. |
| Timing | Label matrix versus serial execution. Compare per-case durations within each series. Record wall time and total runner minutes separately. |

CI distributes work across jobs and can use multiple pytest workers.
Staging runs sequentially against one database. Setup cost, shared state and
parallelism can all move duration trends. The [2C.1 collection baseline](README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence)
also found 15 standalone Integration selections assigned to Staging Smoke.
That is a measured selection difference. It says nothing about a historical
drop in passes or a change in application performance.

## Phase 2C.3.1 isolated Staging Allure export

The [exporter](../../scripts/staging/allure_export.py) builds results from approved
fields. The live runner uses the same exporter for the
[Actions artifact](#phase-2c33-secure-staging-allure-upload). The
[central publisher](#hosted-rollout-contract) verifies that artifact before
updating the separate Staging history.

```mermaid
flowchart LR
    A[One final case observation] --> B[Existing evidence record]
    A --> C[New allowlisted Allure result]
    B --> D[Compare cases and counts]
    C --> D
    D --> E[Inspect private files with runtime credentials]
    E -->|Rejected| F[Discard and report categories]
    E -->|Passed| G[Checked results and separate approval file]
```

The offline rehearsal uses one `Case` per observation. Its `evidence_line()`
feeds the existing evidence writer and `result()` builds fresh Allure JSON.
The live integration uses the same Staging capture point. It runs each
suite once and keeps ordinary Allure capture disabled.

| Allowed data | Rule |
|---|---|
| Identity | Static module and function, an opaque suffix for parameterized cases, a fresh UUID and a stable history ID. No raw parameters or node IDs are exported. |
| Labels | Staging environment, suite, entity and team from framework ownership, criticality where defined and Chromium for UI. Shared and UI scopes have no invented tier. |
| Timing and status | Unix milliseconds from setup start through teardown end. PASS, FAIL, SKIP and ERROR map to passed, failed, skipped and broken. Never divide suite time among cases. |
| Failure categories | FAIL accepts `assertion`, `timeout` or `http_5xx`. ERROR accepts `setup_error`, `teardown_error`, `runtime_error`, `timeout` or `http_5xx`. No exception text or stack trace. |
| Run metadata | `environment.properties` records environment, execution mode, commit, image digest, run ID and attempts. `executor.json` identifies the Actions run, workflow number and attempt. |

Smoke, **Contract**, Integration and critical Chromium UI are included.
Standalone CI Contract remains artifact-only. The Staging export includes
Contract results without adding a separate Pages dashboard. Compare
the case names, statuses and counts with the parent evidence before writing.
After a blocking failure, keep completed results and omit unstarted suites.
Consult mandatory evidence for why a suite did not run.

Use a private, per-attempt temporary workspace. Call
`export_allure(workspace, cases, evidence.data, runtime, run_number=number)`.
On rejection, keep only the private diagnostic status. The checked directory
contains `results/` and a sibling `safe-status.json`. Immediately before
upload, call `approved_results(outcome.directory, evidence.data)`.
Only its returned results path is eligible. A missing, unreadable, stale or
mismatched approval returns `None`. File changes also invalidate approval.
This check assumes a trusted runner and private workspace. Never upload
the workspace, approval file or private scratch area. Dispose of the workspace
even on failure.

No attachments, raw messages, cookies, logs, screenshots or traces are
exported. This limits UI diagnosis. Reproduce a failed journey locally in
a trusted environment for visual investigation.

### Phase 2C.3.2 offline contracts

The [live runner](../../scripts/staging/deploy.py) accepts
`--allure-export-dir` only with `--release --evidence-dir`. It captures
per-case outcomes in each existing pytest child, validates a private suite
file in the parent and retains checked cases in memory. Credentials reach
only a separate worker's environment. The worker starts after Compose teardown
and mandatory evidence save. A 60-second timeout cannot change the release
verdict. No GitHub workflow upload was added in this phase.

**1. Which cases belong in the report?**

Reconcile each suite against its recorded final outcomes, including genuine
skips. Check source name, status and order alongside totals. Never convert
`NOT_RUN` into a skip. A missing observation, duplicate history ID or
unexplained gap rejects the export, even when the total looks plausible.
The only allowed reasons for a partial report are below.

| Reason | Evidence required |
|---|---|
| `SMOKE_FAILED` | Smoke finished with assertion failures. All later suites stayed unstarted. |
| `CONTRACT_FAILED` | Contract assertions failed. Integration still ran and UI stayed unstarted. |
| `INTEGRATION_FAILED` | Integration assertions failed after passing Smoke and Contract. UI stayed unstarted. |
| `SUITE_ERROR` | An identifiable error ended execution. Only `NOT_RUN` records may follow the error, and later suites must be unstarted. |

If both Contract and Integration assertions fail, retain both sets of
results and use the first blocking failure. A suite timeout with no final
records cannot satisfy this contract.

**2. What may cross the process boundary?**

The [observation format](../../scripts/staging/allure_export.py) uses canonical
JSON with exactly `version` (1) and `cases`. Each case requires
`history_id`, `name`, `suite`, `scope`, `browser`, `status`, `category`,
`start_ms` and `stop_ms`. Use JSON null for an absent browser or category.
The parent derives team and criticality from the registry.

The name is at most 256 ASCII characters and follows
`test_module::test_function` with an optional bracketed 16-character
hexadecimal prefix of the history ID. Only letters, digits and underscores
are allowed inside the source identifiers. The mandatory name stays unchanged.

`encode_suite` returns the bytes and a separate checksum. The parent
receives the checksum in captured stdout, reads at most
4 MiB plus one byte before removing private storage, and keep only validated
observations in memory. `decode_suite` rejects oversized, altered, ambiguous
or unexpected input. This detects file edits when the control channel is
trusted. It cannot authenticate a compromised child. Mandatory evidence
alone omits parameter IDs, so it cannot distinguish two identical source
names and outcomes.

**3. How does reporting affect a release?**

| Reporting status | `complete` | Permitted use |
|---|---|---|
| `NOT_REQUESTED` | false | Default off. No export or status file. |
| `OK` | true | Full coverage, including a completed failing UI suite. Eligible for complete history after approval. |
| `PARTIAL` | false | Checked diagnostics only. Require a known stop reason. |
| `REJECTED` | false | Unsafe or inconsistent data. Delete private results and deny upload. |
| `FAILED` | false | Timeout or exporter failure. Deny upload. |

The private `safe-status.json` binds approved output to the evidence,
file hashes, observation count, status, reason and completeness. The export
root accepts only that file and `results/`. Inside `results/` allow only
`environment.properties`, `executor.json` and `<uuid>-result.json`.
Hidden files, links, directories and **all** attachments invalidate approval.
Call `approved_results(..., require_complete=True)` before using a trend point.
A missing status file always denies upload.

Release exit codes stay independent of reporting
(0 pass, 1 failure, 2 command usage). Hosted acceptance must demonstrate the
[separate red reporting check](README_QA_RELEASE_ASSESSMENT.md#isolated-export-acceptance).

**4. How do we keep history stable?**

The Staging history ID hashes the environment, full pytest node ID and
browser. Changing commits, image digests, outcomes or timings preserves it.
CI retains its own history. Run `python -m scripts.analysis.compare_selection`
to flag likely generated parameter IDs in the release selection. UUIDs,
timestamps and email addresses need stable scenario names such as
`ids=["valid_customer", "duplicate_email"]`. The heuristic cannot prove
stability, so compare repeated exports too.

The [comparison tool](../../scripts/analysis/compare_staging_rehearsals.py) accepts
three saved evidence files and two checked directories. A is the baseline
without export. B and C use the same candidate with export enabled. This
example requires existing rehearsal files. It does not deploy anything.

```bash
python -m scripts.analysis.compare_staging_rehearsals \
  "$A/staging.json" "$B/staging.json" "$B_CHECKED" \
  "$C/staging.json" "$C_CHECKED"
```

Use the directories containing `safe-status.json` for the two checked paths.
Only suite seconds, run ID and run attempt are ignored in the A/B/C evidence
comparison. B and C must each have complete approval and identical sets of
distinct history IDs. Different candidates are tested separately offline.

The local rehearsal command used by this branch is:

```bash
IMAGE="ghcr.io/kwakic/testingwoocommerceapi-woocommerce-candidate@sha256:2800104268de2ab1587af5f1f5f9a9cb12205ad78121906f3932ed88d4afc730"
RUN="reports/phase2c32"

python -m scripts.staging.deploy "$IMAGE" --release --evidence-dir "$RUN/A"
python -m scripts.staging.deploy "$IMAGE" --release --evidence-dir "$RUN/B" \
  --allure-export-dir "$RUN/B-allure"
python -m scripts.staging.deploy "$IMAGE" --release --evidence-dir "$RUN/C" \
  --allure-export-dir "$RUN/C-allure"
python -m scripts.analysis.compare_staging_rehearsals \
  "$RUN/A/staging.json" "$RUN/B/staging.json" "$RUN/B-allure" \
  "$RUN/C/staging.json" "$RUN/C-allure"
```

The image digest above identifies the three local rehearsals recorded during
Phase 2C.3.2. For another rehearsal, first verify the image revision and
versions against its candidate manifest, then use its `@sha256` reference.
The directories contain synthetic customer and store data. Keep local and
do not upload them. Confirm Compose cleanup by the exact project labels shown
in the terminal with `docker ps -a`, `docker volume ls` and
`docker network ls`. Each run uses its own temporary database.

### Phase 2C.3.3 secure Staging Allure upload

On a push to `main`, open **Actions → Build WooCommerce candidate → Summary**.
PR checks exercise the upload rules offline. Only the delivery workflow
produces the Staging artifact.

1. **Deploy temporary Staging** runs the existing suites once. After teardown
   and mandatory evidence generation, the private worker checks the export
   against the temporary credentials. The parent records the approval file's
   SHA-256 checksum as a validation step output. The credentials stay private.
2. The release job uploads the three mandatory files for 30 days. On the
   same runner, the [upload check](../../scripts/staging/upload.py) compares
   the approval checksum, files, evidence, commit, image, run ID, validation
   outcome and both attempts. A missing or changed approval blocks upload,
   even if someone recomputes file hashes in a replacement approval.
3. Only a successful check with `OK` or `PARTIAL` permits upload of
   `results/`. Treat the artifact as public. The approval, scratch files,
   attachments and raw output stay out of the archive.
4. **Staging reporting** checks the original step outcomes and the uploaded
   artifact ID. This job has no repository permissions and runs no tests.
   A reporting failure turns the workflow red while the release job keeps
   its own verdict. Cancellation can prevent reporting altogether.

| What happened | Deploy temporary Staging | Staging reporting | Allure artifact |
|---|---|---|---|
| All required checks and upload passed | Pass | Pass | `OK` |
| A UI assertion failed after full coverage, upload succeeded | Fail | Pass | `OK` records the failure |
| Smoke failed and all recorded outcomes were verified | Fail | Pass on successful upload | `PARTIAL` for diagnosis only |
| Export failed, was rejected or lost approval | Original verdict | Fail | Upload blocked |
| Upload failed or returned no usable ID | Original verdict | Fail | Unconfirmed |

Under **Artifacts**, download
`staging-allure-<OK or PARTIAL>-<commit>-<run ID>-<attempt>` within seven days.
Extract it to an empty folder. Expect one `<uuid>-result.json` per recorded
outcome, plus `executor.json` and `environment.properties`. To view the
report locally with the Allure CLI and Java, run this from that folder.

```bash
allure serve .
```

The archive contains Allure input files. This phase leaves the QA portal,
GitHub Pages and operational CI trends unchanged. Exclude partial runs from
future complete trends. Follow the [hosted checklist](README_QA_RELEASE_ASSESSMENT.md#isolated-export-acceptance).

### Phase 2C.4.1 hosted evidence verification

The [verification walkthrough and run #11 comparison](README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence)
show how to reconcile original downloads with independently recorded GitHub
checksums. Run the verifier before interpreting a local Allure report.
Verification reads the archives in memory and leaves CI history untouched.
The [history boundary](#history-boundary-and-attribution) applies to future
publication. The current [Pages publisher](README_CI_ARCHITECTURE.md#why-several-deployments-appear-after-one-merge)
still consumes operational CI reports only.

### Isolated Staging history

Phase 2C.4.2 builds **one local report** for Smoke, Contract, Integration
and critical Chromium UI on the deployed image. Use **Suites** to inspect
each group. The [run #11 comparison](README_QA_RELEASE_ASSESSMENT.md#first-successful-hosted-export)
shows why the histories stay separate. Mixing five critical journeys into a
117-case CI series would make 112 browser selections appear to have vanished.

```mermaid
flowchart TD
    A[Reviewed run record and three ZIPs] --> B{Hashes, source and coverage agree?}
    B -->|No| C[Reject and preserve previous report]
    B -->|Yes| D{Complete?}
    D -->|No| E[Update latest verified attempt only]
    D -->|Yes, including test failures| F[Check order and Staging history]
    F --> G[Generate with Allure in a temporary directory]
    G --> H{Trend, cases and run match?}
    H -->|Yes| I[Replace local Staging report and checkpoint together]
    H -->|No| C
```

#### Open the report

1. Follow the [download and review instructions](README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence).
   Keep all three original ZIPs together. The builder repeats verification
   and uses the same bytes in memory. An earlier verifier run is optional.
2. Use Java and **Allure 2.29.0**, the version in the
   [CI setup action](../../.github/actions/setup-allure/action.yml).
   CI uses Java 17. Check the CLI in Git Bash from the repository root.
   If a different version appears, prepend the pinned installation's
   `bin` folder to this shell's `PATH`.
3. Generate and open the local report. This runs no WooCommerce tests.

```bash
source .venv/Scripts/activate
allure --version
python -m scripts.reporting.allure.build_staging_history \
  --record docs/ci/evidence/staging-run-11.json \
  --artifacts "$HOME/Downloads"
allure open reports/staging/release
```

On an empty workspace expect `append`, 182 passed, three skipped and
one point for #11. Repeating the command returns `unchanged`. A trend
line needs another complete run. Start public history with the first eligible
post-merge release after live publication is enabled. Keep #11 as a rehearsal.
Stop the local server with Ctrl+C before replacing an open report on Windows.

| Local file under the ignored `reports/staging/` folder | What to check |
|---|---|
| `release/index.html` | Latest complete report. Check the four suites, environment, commit, image digest and Actions link. |
| `release/publication.json` | The ledger lists each complete run, attempt and content hash, plus the CLI version, source checksums, latest verified attempt, latest complete run and latest successful complete run. Older ledgers gain the success field on their next update. |
| `release/history/` | Allure shows the newest 20 trend points and up to 20 items per test. The ledger continues beyond that window. |
| `before.json` | A checkpoint, meaning the validated history immediately before the latest complete point. A retry starts here so the replaced attempt disappears from the trend. |

#### How the builder decides

The [builder](../../scripts/reporting/allure/build_staging_history.py) uses the [same renderer as CI](../../scripts/reporting/allure/allure_results.py).
The [Staging rules](../../scripts/reporting/allure/staging_history.py) compare numeric
`(run_number, attempt)`. The workflow run ID identifies the run.
`executor.json` must use its workflow number for `buildOrder`. The ID of
each test stays stable across commits, candidates, attempts and outcomes.
Only the selected browser and test identity in Staging determine its series.

| Input | Effect |
|---|---|
| Fully verified `complete: true` | Append one point even if the release failed after a UI assertion. Exit 0 means the history operation succeeded. Read the release verdict separately. |
| Verified partial | Exit 2. Record the newest verified attempt. The latest complete report stays in place. If none exists yet, there is only metadata. |
| Same run and attempt | Identical content is a no-op. Conflicting checksums, identity or verdict cause rejection. |
| Higher attempt of the latest complete point | Rebuild from its checkpoint. Older point replacements and stale retries are rejected. |
| #12 arrives before #11 | Insert #11 immediately before #12 and replay #12 from its original ZIPs. If a second later point would need replay, reject the insertion. |
| Missing inputs, invalid history, incompatible CLI or generation failure | Exit 1. Keep the prior report. Never substitute another attempt's archives or rebuild from JUnit. The Allure upload expires after seven days. |

For example, after a partial #13 following a complete #12, `latest_attempt`
shows #13 and `latest_complete` shows #12. A missing, cancelled or rejected
upload has no verified bundle. This offline tool cannot discover such runs.
The [operational monitor](#operational-monitor) checks Actions independently.

The builder checks history filenames, hashes, sizes, test IDs, item counts,
statuses and trend order before reuse. It refuses links and junctions.
Synthetic records are accepted only by the test interface under
`reports/synthetic/staging/` in a temporary workspace. Never feed CI history,
local development results or rehearsal data into the hosted series.
Checksums detect inconsistent content. They rely on an independently trusted
run record and cannot authenticate someone who controls both inputs.

**Recovery.** Close any process locking the report and retry. The builder
uses a single-writer directory lock and two local renames with rollback.
After a forced interruption, check that no build is active before inspecting
`reports/.staging-lock` and `reports/.staging-previous`. If `reports/staging`
is absent, restore the previous directory to that name. Preserve both copies
if uncertain. Clear a stale lock only after checking the report and ledger.
Keep unrelated files outside this dedicated output tree.

### Verify the Staging publisher source

Phase 2C.4.3.1 covers the **read side** locally. The live publisher still
handles CI only. Its `completed` trigger has no success-only filter. It
does not yet list **Build WooCommerce candidate** or select its three ZIPs.
The [source checks](../../scripts/reporting/publisher/publisher_sources.py) handle successful
and failed releases independently of whether a report can be generated.

```mermaid
flowchart TD
    A[Complete Actions run inventory] --> B[Compare with recorded attempts and rollout boundaries]
    B --> C[Read current Staging run, all jobs and artifacts]
    C --> D[Check producer, attempts and upload times]
    D --> E[Select three IDs and verify ZIP digests]
    E --> F[Match candidate, release evidence and Allure cases]
    F --> G{Complete and still current?}
    G -->|Yes| H[Render isolated site preview]
    G -->|Valid partial| I[Diagnostics only]
    G -->|Changed or inconsistent| J[Reject]
```

| Check | Reason |
|---|---|
| Repository and head repository IDs and names, workflow ID, path and name, push to `main` | Prevent a fork or similarly named workflow from supplying release reports. Recreating the repository or workflow requires reviewing its numeric ID. |
| Current validation, approval, upload and separate reporting check | The approval and upload steps allow the release job to continue on error. The reporting check verifies their original outcomes. Only the candidate job may come from an earlier attempt. |
| Exact artifact name, unique ID, source, creation time within the upload step and `expired: false` | Reject missing, ambiguous or stale inputs before downloading. Recheck the source attempt after downloading. |
| [GitHub artifact digest](https://docs.github.com/en/rest/actions/artifacts) for every ZIP | A missing or mismatched digest blocks publication. The image digest in the candidate manifest cannot authenticate a ZIP. |
| All four suite rows, allowed stop rules and one result for every recorded outcome | Derive completeness from content and check that the export label agrees. Preserve genuine skips. Compare repeated cases by occurrence count because mandatory evidence omits parameter values. |

For example, after a passing #12, a fully tested failed #13 and a partial
#14, the ledger shows `latest_attempt` 14, `latest_complete` 13 and
`latest_successful` 12. The last field uses retained complete points after
retry replacement. A cancelled source is neutral and leaves history alone.
An expected but missing, expired or rejected upload is an error.

#### Rehearse locally

The [snapshot](../../tests/shared/unit_tests/fixtures/staging-source-11.json)
contains selected public metadata from #11. It models what GitHub returned
at the time of capture. It cannot grant publication permission or establish
current availability. The [automated tests](../../tests/shared/unit_tests/reporting/test_publisher_sources.py)
generate their own tiny ZIPs and work after hosted artifacts expire.

With the original downloads and [pinned CLI](#open-the-report), run from
the repository root in Git Bash.

```bash
python -m scripts.reporting.preview.preview_staging_source \
  --metadata tests/shared/unit_tests/fixtures/staging-source-11.json \
  --artifacts "$HOME/Downloads"
```

The [preview command](../../scripts/reporting/preview/preview_staging_source.py) enforces
`publish=False`. It builds a fresh, single-point report under
`reports/staging-previews/preview-52624807880-1.zip` without changing
local history. Extract into an empty folder and run
`allure open staging/release` from that folder. Exit 0 means preview created
or cancellation explicitly reported, 2 means partial diagnostics or invalid
arguments, and 1 means verification or generation failed. A previous ZIP
can still exist after failure. Always check the current exit and message.

### Rehearse the combined site

See the [reporting package map](../../scripts/reporting/README.md) for the
implementation, test locations and compatible command names.

Phase 2C.4.3.2 adds a [batch publisher](../../scripts/reporting/publisher/publisher_site.py)
for local verification. A **producer** is a workflow such as Smoke, UI
or Staging. A **receipt** records which attempts the publisher handled
and binds each current report to its files. The hosted workflow uses the
same engine. This local rehearsal never commits or pushes the result.

```mermaid
flowchart TD
    A[One completion wakes the publisher] --> B[Scan all eligible runs across all pages]
    C[Pages revision and validated receipts] --> B
    B --> D[Order pending attempts within each producer]
    D --> E[CI job evidence and existing CI renderer]
    D --> F[Verified Staging evidence and isolated history]
    E --> G[Apply each successful update to a disposable site]
    F --> G
    D --> H[Record unresolved attempts and preserve affected reports]
    H --> I[Check whole site and receipts]
    G --> I
    I --> J{Same Pages base?}
    J -->|Yes| K[Local preview ZIP]
    J -->|No| L[Discard and rebuild from the new revision]
```

#### Open the combined preview

Use the [pinned CLI](#open-the-report) and the original #11 downloads.
The [command](../../scripts/reporting/preview/preview_publisher_site.py) reads the local
`origin/gh-pages` tracking ref, with no network fetch or checkout.
It models one Staging completion using the checked-in
[metadata snapshot](../../tests/shared/unit_tests/fixtures/staging-source-11.json).
The [offline tests](../../tests/shared/unit_tests/reporting/test_publisher_site.py)
generate small archives independently of GitHub retention.

```bash
source .venv/Scripts/activate
allure --version  # expect 2.29.0
python -m scripts.reporting.preview.preview_publisher_site --artifacts "$HOME/Downloads"
```

The rehearsal uses fixed starting run numbers from Pages commit `dd38de5d3`.
The command reads the current local tracking ref. If a newer CI publisher
has already added runs at or beyond those numbers without matching receipts,
expect `NO NEW SITE - CI receipt mismatch`. For example, Pages commit
`8991bc08c` already includes Smoke #337 at the rehearsal boundary.
Keep the previous site intact. Use the offline fixtures for repeatable
checks. The [hosted preview](#hosted-rollout-contract) imports existing CI
records on a private copy and uses separate boundaries.

On exit 0 the command prints the base commit and site hash. A failed
rehearsal leaves any previous ZIP in place. After a successful run, use
Git Bash from the repository root to serve a fresh extraction.

```bash
preview=$(mktemp -d reports/publisher-previews/view-XXXXXX) &&
python -m zipfile -e reports/publisher-previews/qa-site-preview-52624807880-1.zip "$preview" &&
python -m http.server 8000 --bind 127.0.0.1 --directory "$preview"
```

Open [the QA homepage](http://127.0.0.1:8000/#staging) and follow
**Open Staging Allure** to the [complete report](http://127.0.0.1:8000/staging/release/).
Stop the server with Ctrl+C. The preview retains existing CI attachments. Keep the ZIP and
extraction local under the ignored `reports/` directory.

#### Publication and failure rules

The publisher compares the full supplied Actions inventory with
`publication-state/rollout.json` and the receipts. It rejects incomplete
pagination. For example, a Smoke event can also recover Integration, UI
and Staging results even if their own events never start a publisher.
The ordering key is numeric `(run_number, attempt)` within each workflow.
Cancelled runs are neutral. A changed identity for the same run stops the batch.

| Inclusive first run in the **local** rehearsal | Smoke | Integration | UI | Regression | Performance | Staging |
|---|---:|---:|---:|---:|---:|---:|
| CI snapshot `dd38de5d` plus historical Staging fixture | 337 | 287 | 213 | 237 | 40 | 11 |

These are fixed practice values. Staging #10 is excluded and #11 included.
A newer CI snapshot that already contains runs at or above those boundaries
needs a reviewed baseline. Hosted rollout must set fresh first numbers for
all six producers at enablement. Start Staging with the first eligible
post-merge run. Never backfill #11 into production reporting. Subsequent
batches check the stored boundaries against the reviewed configuration.

One workflow attempt is one unit of change. If a matrix fails halfway
through generation, discard that attempt's entire copy. Other attempts
can still update their own reports.

| Evidence or failure | Receipt and visible result | Publisher outcome |
|---|---|---|
| Complete verified run, including a failed release | `APPLIED`. Refresh the report and its history. | Green if no outstanding reporting errors |
| Valid early stop | `PARTIAL`. Advance the latest verified attempt only. Keep the previous HTML and trend, or metadata alone before the first complete run. | Green for reporting |
| Missing, invalid, ambiguous, unreplayable or failed generation | `UNRESOLVED` with no targets. Keep the prior verified report and retry on the next scan. | Deliver healthy updates and the diagnostic together, then report red |
| GitHub explicitly confirms expiry of the selected upload | `ABANDONED_EXPIRED` with reason `EXPIRED` and no targets. A newer attempt remains eligible. | Red on detection. A subsequent scan with this saved receipt skips the attempt. |
| Corrupt state, incomplete inventory, invalid final tree or stale base | Discard the whole proposed update. | Stop and rebuild from a valid base |

An unresolved attempt stays eligible for retry. A successful retry replaces
its diagnostic. A higher handled attempt of the same run supersedes it.
The receipt records a fixed reason such as `INVALID_SOURCE`, `REPLAY_UNAVAILABLE`,
`GENERATION_FAILED` or `EXPIRED`. Only the terminal status stops retries.
A later, different run can advance history while the earlier gap stays
visible. The batch returns outstanding errors separately from the checked
tree. Its `exit_code` is 1 with outstanding failures and 0 otherwise.
The #11-only preview command exits 1 if that source is unresolved.
The hosted preview reports its own outcome independently of the CD verdict.
Preview receipts exist only in the ZIP. A new preview starts from Pages, so
the same expiry can surface again until a successful push persists receipts.

**The site and its receipts must travel in one `gh-pages` commit.** A dry-run
or failed push advances neither on the remote. The next scan reads only the
accepted revision. The handoff includes that base commit and a hash of the
proposed site. If the branch advances, discard the preview and rebuild.

| Location inside the site | What the publisher checks |
|---|---|
| `publication-state/receipts/<producer>-receipt.json` | Ordered attempts, fixed statuses and reasons, report paths, current `content_sha256` and replay-state hashes. Older attempts refer to the current destination after the chart drops a point. |
| `staging/release/publication.json` | Latest verified attempt, latest complete and latest successful complete release. Each complete point matches an applied attempt. |
| `publication-state/staging/release/before.json` | Validated history before the latest complete point. Only that point can be replaced. A late insertion can replay **one** subsequent point and requires both sets of original verified archives. The seven-day Staging retention can close that window earlier. |
| `staging/release/plugin/` | Allure 2.29.0 generates the behaviors, packages and screen-diff assets. Only the expected names and pinned bytes are allowed. Screen-diff assets do not imply screenshots were collected. |

The [site validator](../../scripts/reporting/publisher/publication_receipts.py) rejects links,
private inputs, raw archives and Staging attachments. CI retains its own
attachment policy. `staging` and `publication-state` are reserved paths.
Hashes detect mismatches against the reviewed base. They cannot authenticate
a replacement site and replacement receipts supplied together by an untrusted
party. Keep the base revision and handoff values independent of the ZIP.

#### Staging release in the QA portal

The [QA Report Index](https://kwakic.github.io/TestingWoocommerceAPI/#staging)
shows one **Staging release** above **Continuous integration**. Staging
validates one deployed image. CI reports track individual suites on fresh
stacks. For example, delivery #25 ran five critical UI cases while CI ran
117 browser cases. Each keeps its own history.

| What to read | What it tells you |
|---|---|
| Latest attempt | The highest delivery run number and attempt recorded by the publisher. Follow the run or commit link to investigate. The image digest links to the verified publication record when available. |
| Latest complete | The source of the counts, execution time and **Open Staging Allure** link. A complete failed release replaces the report too. |
| Latest successful | The most recent passing point in retained Staging history. Its link opens the original Actions attempt. |
| Delivery runs | Check for a newer run that is still in progress or has yet to reach the publisher. |

For example, if #26 stops after Smoke, its failed partial attempt heads
the card. The warning identifies the retained results and the button still
opens #25. An unresolved or expired upload also keeps the previous complete
report. Before any complete release, there are no counts or Allure link.
The publisher badge describes reporting health separately from the release.

```mermaid
flowchart LR
    Receipts[Ordered Staging receipts] --> Attempt[Latest attempt and reporting status]
    Ledger[Verified release ledger] --> History[Latest complete and successful]
    Allure[Complete Staging Allure report] --> Counts[Checked totals and suite counts]
    Attempt --> Index[Static QA index]
    History --> Index
    Counts --> Index
    CI[Independent CI reports] --> Index
    Index --> Check[Writer reproduces HTML and checks the trusted stylesheet]
```

The publisher renders the homepage after processing the batch. The writer
independently checks the HTML and stylesheet before a push. A Staging-only
update preserves CI's `build.json`, report files and history. The first
eligible update after a portal change delivers the new layout. Duplicate
scans with no work leave the deployed version in place.

To try the current layout on a **disposable copy** of a complete site ZIP,
extract the ZIP into `reports/publisher-previews/portal`. From the repository
root with the QA environment active, run these commands in Git Bash or PowerShell.
Keep the original ZIP unchanged for verification.

```bash
python -m scripts.reporting.portal.generate_portal --site reports/publisher-previews/portal
python -m http.server 8000 --bind 127.0.0.1 --directory reports/publisher-previews/portal
```

Open [the local release card](http://127.0.0.1:8000/#staging). Compare
the linked run and suite totals with the report. Stop the server with Ctrl+C.

#### Hosted rollout contract

**2C.4.3.3d — Controlled Pages writer activation**

[Deploy GitHub Pages 🚀](../../.github/workflows/dashboard-publisher.yml)
handles both previews and writes. The earlier **Preview combined QA reports**
workflow was a read-only rehearsal alongside the original CI publisher.
This replacement listens directly to the five CI producers and
**Build WooCommerce candidate**. No second workflow writes the same branch.

> [!IMPORTANT]
> The [reviewed policy](../../.github/scripts/ci/publisher-rollout.json) sets
> `publish: true`. Automatic runs using this revision on `main` can update
> **both CI and Staging**. Manual runs default to preview. A ZIP shows what
> preparation produced. Confirm the writer commit and final workflow status
> separately using the [acceptance checks](README_QA_RELEASE_ASSESSMENT.md#controlled-pages-acceptance).

```mermaid
flowchart TD
    CI[Operational CI or delivery completed] --> Scan
    ID[Validated manual source ID] --> Scan
    Scan[Read all six inventories and Pages revision] --> Seed[Check receipts or import retained CI on a private copy]
    Seed --> Work{Outstanding work or migration?}
    Work -->|No| End[Skip rendering and publication]
    Work -->|Yes| Render[Compare legacy CI and render eligible attempts]
    Render --> Check{Valid tree and unchanged base?}
    Check -->|No| Reject[Fail before upload]
    Check -->|Yes| Zip[Upload checked site for seven days]
    Zip --> Enabled{Writes permitted?}
    Enabled -->|No| Status
    Enabled -->|Yes| Verify[Fresh checkout and independent writer checks]
    Verify -->|Stale or invalid| Stop[Fail and require a new scan]
    Verify -->|Valid and changed| Push[Push one commit with reports and receipts]
    Verify -->|Identical| Status
    Push --> Status[Surface unresolved or newly expired attempts]
```

| Control | Effect |
|---|---|
| Reviewed `publish` boolean | Only `true` permits a write. Both jobs read the policy from trusted code on `main`. |
| Repository variable `QA_PUBLISHER_MODE` | Unset or `publish` respects the reviewed policy. Set `preview` to suspend writes. Unknown values also prevent writes. |
| Manual `preview_only` | Checked by default. Clear only for an intentional retry with publication enabled. |
| `first` | Inclusive **workflow run numbers**. The first successful push persists these in `publication-state/rollout.json`. A changed boundary subsequently fails validation. |

| First eligible run | Smoke | Integration | UI | Regression | Performance | Staging |
|---|---:|---:|---:|---:|---:|---:|
| Cutover | 347 | 297 | 236 | 238 | 40 | **25** |

[Delivery #24](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995700)
was the last rehearsal in [preview #942](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53189757434).
Even a new attempt of #24 stays outside the boundary. A CI completion can
publish first, preserving existing CI history and recording all six numbers
before any Staging HTML exists. The first complete, verified delivery at or
above #25 starts the chart. A trend needs two complete points.

Each wake-up scans all six workflows. A manual ID must appear in this
inventory and cannot narrow the scan. Trusted pushes to `main` supply
delivery evidence. Complete failed releases can enter history. A valid
partial updates only the latest attempt. Cancellations are neutral.
PR evidence, Contract and manual entity runs stay outside published trends.

The workflow serializes the whole transaction. Both jobs use the same
trusted default-branch revision, pinned actions and checkouts without
persisted credentials. Only **prepare** downloads source ZIPs and runs
Allure. It has `contents: read` and `actions: read`. The output artifact
contains only the site, including the empty `.nojekyll` marker. The
artifact ID, site hash and Pages base commit travel separately as job outputs.

The Python verification step requires only the standard library and PyYAML.
It rebuilds ownership labels from the [entity registry](../../EcommerceAPI/src/metadata/entity_metadata.py).
Importing a pytest plugin here can reject every Staging result while CI reports
still render. The [isolated verifier test](../../tests/shared/unit_tests/reporting/test_publisher_sources.py)
checks passing, failed and partial evidence in a fresh interpreter with only
PyYAML available. Run it from the repository root with the QA environment active.

```bash
python -m pytest -p no:EcommerceAPI.plugins.allure_autogen -o addopts= -q tests/shared/unit_tests/reporting/test_publisher_sources.py -k only_pyyaml
```

Expect three passing cases. A hosted preview also needs an `APPLIED` Staging
receipt and `staging/release/index.html` for a complete release.

The [migration check](../../scripts/reporting/publisher/ci_migration.py)
matches retained CI entries to Actions and creates provisional receipts.
For each overlapping current report it rebuilds from the selected uploads
and saved checkpoint, then compares trend points and case identities with
their outcomes, including retries. Expired or superseded comparisons are
listed separately. A mismatch blocks the ZIP. A failed new attempt can
still leave safe independent changes available for review.

**Inspect a hosted run**

1. Open **Actions → Deploy GitHub Pages 🚀**. Select an automatic run
   or choose **Run workflow → main**. Leave **preview_only** checked.
   Copy the numeric ID after `/actions/runs/` from an eligible completed
   CI or delivery run. The display number such as #25 is a different value.
2. Check the **prepare** summary for the Pages commit, site hash, CI comparisons,
   reporting errors and changed paths. A no-work scan produces no ZIP.
   Check the [acceptance list](README_QA_RELEASE_ASSESSMENT.md#hosted-preview-acceptance)
   before permitting writes.

3. Download `qa-site-preview-<publisher-run-id>-<attempt>.zip` under
   **Artifacts**. Extract it into a fresh directory, for example
   `reports/publisher-previews/hosted`. Keep the extracted CI attachments
   local. From the repository root in Git Bash or PowerShell, run

   ```bash
   python -m http.server 8000 --bind 127.0.0.1 --directory reports/publisher-previews/hosted
   ```

4. Open the [release card](http://127.0.0.1:8000/#staging) and follow
   the Allure link when a complete report exists.
   Read `staging/release/publication.json` before interpreting old HTML.
   A first partial attempt has metadata only. Stop the server with Ctrl+C.

**Cutover and recovery**

1. Immediately before merging activation, open **Actions → Build WooCommerce
   candidate** without filters. Include queued and running builds. Confirm
   #24 is still the highest number and `gh-pages` has no rollout record.
   If a newer delivery started, stop and review the next unused number in
   the policy, tests and guide. Preserve all five CI numbers. If a rollout
   already exists, compare it with the policy and investigate any difference.
2. Check **Settings → Secrets and variables → Actions → Variables** for
   a preview override. After merge, let the workflow generate a fresh site.
   Never promote a downloaded ZIP or copy rehearsal receipts to Pages.
3. The [writer](../../scripts/reporting/publisher/pages_writer.py) uses
   `actions: read` and `contents: write`. It downloads the same run's
   generated site by artifact ID outside the checkout. It checks hashes,
   receipts, changed paths, pinned Allure assets, portal HTML and source
   metadata against a fresh Pages snapshot. Staging permits no attachments.
   Only the final command receives the write token through `GH_TOKEN`.
4. The writer pushes one commit only when content changed. A fast-forward
   adds a commit on top of the original Pages revision. If Pages moved,
   Git rejects the competing update. Start a new scan from the new revision.
   Never force-push or reuse a stale preview.
5. Check the final workflow status separately from the CD verdict. A
   source-specific failure can leave healthy updates published with an
   error receipt. **reporting-errors** turns that run red after the transfer.
   A failed push leaves both reports and receipts unchanged on the remote.
   Verify **Pages build and deployment** separately. The
   [previous deployment](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53153843728)
   covered the rehearsal base. Check that the live site serves the new
   revision or a later one containing the same report. If no deployment starts,
   check the [Pages publishing source](https://docs.github.com/en/pages/getting-started-with-github-pages/configuring-a-publishing-source-for-your-github-pages-site)
   and token restrictions before retrying.
6. To pause future writes, set `QA_PUBLISHER_MODE` to `preview`. This
   pauses CI too. Check any writer already in progress and the current
   `gh-pages` tip. The switch leaves published content intact. Resolve the
   issue, inspect a fresh preview, then clear the override and rescan.
   Keep the persisted boundaries and receipts intact throughout recovery.

| Symptom | Action |
|---|---|
| Preparation exits 1 with a redirected log | Read the last phase in **Summary**. Renderer output stays private. For a changed base, wait for the next scan or dispatch again. |
| ZIP uploaded and run red | Check the suite, run, attempt and reason in the summary and `publication-state/receipts/<suite>-receipt.json`. A ZIP is provisional until the branch advances. |
| `INVALID_CANDIDATE`, `INVALID_EVIDENCE` or `INVALID_ALLURE` | Compare the three original ZIPs against the [Staging verifier](#verify-the-staging-publisher-source). Do not edit the archives. |
| `UNRESOLVED` | Correct the missing evidence, selection or rendering problem. The next scan retries eligible attempts. |
| `ABANDONED_EXPIRED` | The upload is confirmed expired. After a successful push the same attempt is terminal. A newer eligible attempt may supply fresh evidence. |

### Operational monitor

**First rollout.** Commit and push the feature branch, open a PR, wait for
the required checks and merge it into `main`. The [workflow](../../.github/workflows/reporting-monitor.yml)
has no PR trigger. GitHub requires it on the default branch before it can
be [run manually](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
Leave `QA_REPORTING_ALERTS` unset for the first review.

After merge, open **Actions → QA reporting monitor → Run workflow**, select
`main` and click **Run workflow**. Open the resulting run and select **Summary**
to check whether the latest expected reports reached readers. The monitor
runs hourly at minute 17 UTC. A failed or timed-out producer or publisher on
`main` also requests a scan. A skipped monitor after a successful completion
is expected. The independent hourly check catches missing runs, checks the
Pages deployment on `gh-pages` and verifies recovery.

```mermaid
flowchart LR
    A[Hourly or failed workflow] --> C[Read Actions and Pages]
    B[Manual export rehearsal] --> C
    C --> D[Summary and health result]
    C --> E{Automatic and alerts enabled?}
    E -->|Yes| F[Reconcile monitor issues]
    E -->|No| G[No issue changes]
```

The [reader](../../.github/scripts/ci/reporting_monitor.py) inspects the 30 most
recent completed runs per workflow on the expected branch. It checks workflow
identity, origin and event, then uses the highest eligible run number. PRs,
cancelled runs and manual publisher previews cannot establish recovery.
It reads job attempts and artifact metadata without downloading archives.
A receipt is the publisher's record of how it processed one source attempt.

| What to inspect | What counts as current |
|---|---|
| Staging, entity and shared CI reports | The validated receipt and publication record match the source commit, run and producing attempt. Public `publication.json` and `widgets/summary.json` match the branch. A failed or incomplete test run still needs attention. |
| UI | Check Chromium, Firefox and WebKit jobs separately. A selective retry can reuse a previous job. Recovery also needs the combined report. |
| Contract, Security and manually dispatched Unit and Preflight | Both Allure and JUnit artifacts belong to the right job upload windows within the 14-day retention period. They have no dedicated Pages target. |
| Portal | The public homepage and stylesheet match the inspected Pages revision. If the branch advances during the scan, wait for a consistent reading. |

**Deadlines.** The [health rules](../../scripts/reporting/verification/report_health.py)
flag known failures on observation. For event-driven results, allow two hours
from the completed workflow's `updated_at`. An idle branch has no new deadline.
Allow two hours from the Pages commit for the homepage. Scheduled runs use
their expected UTC start, even when Actions starts late.

| Schedule | Expected start UTC | Missing after grace UTC |
|---|---|---|
| Regression | Daily 02:00 | 04:00 |
| Security | Sunday 03:00 | 05:00 |
| Performance | Sunday 04:00 | 06:00 |

A manual success cannot satisfy the scheduled-run check. A delayed or still
running job can therefore cause a genuine deadline alert. Check Actions
before retrying. This monitor also depends on GitHub scheduling. If the
monitor itself stops running, it cannot report its own absence.

#### Review and enable notifications

1. In the first manual run, look for **Synthetic rehearsal passed**.
   The workflow checks the real export guard with temporary clean and unsafe
   synthetic inputs, then scans the site. It never uploads evidence or writes
   issues, even when notifications are enabled.
2. Review **inspect** and the [operational acceptance checklist](README_QA_RELEASE_ASSESSMENT.md#operational-acceptance).
   A finding fails **health** independently of the Staging verdict. A skipped
   **health** job means no finding was handed to it. Check **inspect** itself
   for setup or API errors. Review at least one scheduled run for delays.
3. To opt in, confirm Issues is available and the workflow can write issues.
   Under **Settings → Secrets and variables → Actions → Variables → New
   repository variable**, set `QA_REPORTING_ALERTS` to `enabled`. Only the
   automatic **sync** job receives issue write access. Remove the variable
   to pause future updates. This leaves existing issues open.

The [issue handler](../../.github/scripts/ci/reporting_issues.py) maintains
one open bot issue per key, for example `staging/release/shared` or
`ci/ui/firefox`. It includes the source attempt, commit, deadline and last
successful source when available. It leaves unchanged issues alone.
Test failures use the [registered QA reviewer](../../EcommerceAPI/src/metadata/entity_metadata.py).
DevOps handles missing evidence, delivery and inspection failures through
the shared platform reviewer. The monitor never attaches rejected files.
Only an explicit **healthy** result closes the matching issue. **Pending**,
**before rollout**, **outside retention** and **no eligible run** leave it
unchanged. Missing observations also leave it open.

#### Respond and recover

1. Follow the source attempt. For a test failure, inspect the affected job
   and its release evidence. For an export rejection, fix the cause at the
   source and produce a new checked export. Keep the guard enabled.
2. For overdue publication, inspect the receipt, publisher and Pages build
   separately. Use the [preview and recovery procedure](#hosted-rollout-contract)
   with verified evidence while it is retained. A reporting incident alone
   does not invalidate a passing release.
3. If a bad Pages commit requires rollback, pause writes with
   `QA_PUBLISHER_MODE=preview` and confirm no writer is still running. This
   pauses **both** CI and Staging publication. Review the current tip and
   the last good revision. For a single bad tip after rollout, revert the
   **whole** commit with a reviewed forward commit so reports and receipts
   move together. Never force-push or restore individual receipts. If later
   changes exist, stop and review the combined diff before restoring anything.
4. Verify the deployed revision, correct the source, generate a fresh preview
   against the new tip and resume publication. An old preview must fail its
   base check. Verify recovery on the next automatic scan. No monitor job
   writes Pages, changes deployment settings or reruns tests.

Rehearse locally from the repository root in an activated development
environment with Git installed. The rollback test uses a disposable remote.

```bash
python -m pytest -q tests/shared/unit_tests/ci/test_reporting_monitor.py tests/shared/unit_tests/reporting/test_report_health.py tests/shared/unit_tests/reporting/test_pages_writer.py
```

### Offline Staging export check

The current [Staging runner](../../scripts/staging/validation.py) disables
plugin autoload and the [suite child](../../scripts/staging/suites.py) disables
normal Allure startup and clears default pytest arguments. Enabling Allure
would change the release execution path. It requires a separate review.

The normal [Allure plugin](../../EcommerceAPI/plugins/allure_autogen.py)
can attach framework configuration, summaries and CI links. The current
configuration model excludes credential fields, but parameters, exception
messages, captured output, URLs and request or response bodies may still
contain sensitive data. The [existing publisher](../../scripts/reporting/allure/allure_results.py)
checks paths, records and attachment references. Those checks do not inspect
attachment contents for live credentials.

Run the [offline tests](../../tests/shared/unit_tests/staging/test_allure_sanitization.py)
in Git Bash with the project environment active. They create synthetic data
and exercise the installed Allure pytest adapter in a temporary directory.
They require no deployment, real credentials or existing results.

```bash
API_ENV=ci python -m pytest -p no:EcommerceAPI.plugins.allure_autogen -o addopts= -n 0 -q -rs \
  tests/shared/unit_tests/staging/test_allure_sanitization.py \
  tests/shared/unit_tests/staging/test_staging_allure.py \
  tests/shared/unit_tests/analysis/test_selection_equivalence.py
```

The exporter already calls
[`check_allure_results(directory, runtime)`](../../scripts/staging/sanitization.py)
on the finished private export **before any artifact upload**, while the
same deployment's credential values are still available in memory. An
isolated child can instead run `python -m scripts.staging.sanitization <directory>`
with those values supplied by the parent environment. Never paste secrets into
commands, store them in artifacts or send them to the Pages publisher.

- The check uses the five required values from the Staging runner's `SECRETS`
  list. It examines file names, raw text, decoded JSON keys and strings,
  URL-encoded values and common Base64 and HTTP Basic representations.
  Harmless terms such as `password` and `authorization` can appear in test names.
- Additional patterns reject unredacted authorization and bearer values,
  Cookie and Set-Cookie headers, JWT-shaped strings, WooCommerce consumer
  keys and secrets, WordPress nonces and password-bearing database URLs.
  Diagnostics count one rejection category per unsafe file. Pattern checks
  cannot guarantee detection of every unknown credential.
- The generic scanner accepts flat UTF-8 Allure result and container records, environment and executor
  metadata, and text or JSON attachments. The Staging exporter applies the
  stricter file list above before calling this scanner. Unreferenced files
  are checked too. Missing credentials or results, malformed records, links,
  subdirectories, binary files, screenshots, traces, HTML and unknown files
  block the whole export. The command returns 0 on success and 1 on rejection.
  Errors omit file names, matched content and values.
- This check detects known values. It cannot certify arbitrary encodings,
  personal data, cookies or unrelated tokens. Build an allowlisted export
  without raw payloads, logs or browser recordings. Verify references, expected
  producers, counts and identity separately. Publish only the exact checked
  files. Discard local raw files on every outcome.

The [QA review checklist](README_QA_RELEASE_ASSESSMENT.md#operational-reporting-review)
separates this offline proof from future hosted enforcement.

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
publication of that source stops. An entity that uploaded neither artifact supplies no evidence.

### Publication order and retention

Only the publisher holds the repository-wide `github-pages-publisher` lock.
One workflow run proceeds and up to 100 wait with `queue: max`. GitHub can cancel additional
runs when the queue is full. Runs enter the queue when ready, so a later test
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
conflicting archive provenance blocks that source while independent reports can proceed. Legacy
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
   branch. Enter the source test run ID. Clear **preview_only** only for
   an enabled publication retry. The scan can include other pending sources.
3. Inspect **prepare**, **write** and **reporting-errors** using the
   [recovery table](#hosted-rollout-contract). A completed duplicate skips the push.
4. Inspect the new `gh-pages` commit. Its receipts identify the processed
   attempts. Each report's `publication.json` identifies the results shown.
   Root `build.json` describes the most recent CI update. A Staging-only
   publication refreshes the [release card](#staging-release-in-the-qa-portal)
   while keeping the CI build record and CI reports intact.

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
   source run ID and unchanged attempt. Clear **preview_only** for this check when enabled. Confirm a skipped push, one history
   point and no additional commit for that source. Other suites may advance
   the branch during this check.

For a known current source with no other pending updates, expect
**No eligible work. Pages unchanged.** Verify that **write** was skipped.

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
