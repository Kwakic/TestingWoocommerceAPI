# 🧪 QA Release Assessment — Staging Validation Handbook

A practical walkthrough for validating Continuous Delivery in this project,
one phase at a time. Follow the active phase first; the reference sections
later in this document explain how to assess a complete release.

> [!IMPORTANT]
> **Phase 2C.4.5 — Operational validation and alerting.** Delivery #26
> verified the live Staging card. Review [hosted sign-off](#hosted-sign-off)
> before changing any existing trigger.

## 🚦 Quick navigation

| I want to… | Go to |
|---|---|
| Understand the Actions list | [CI/CD at a glance](README_CI_ARCHITECTURE.md#cicd-at-a-glance) |
| Verify the Staging card | [Staging portal acceptance](#staging-portal-acceptance) |
| Check operational reporting | [Operational acceptance](#operational-acceptance) |
| Inspect the combined site ZIP | [Hosted preview acceptance](#hosted-preview-acceptance) |
| Verify downloaded artifacts | [Hosted Staging verification](#verify-hosted-staging-evidence) |
| Review the local Staging trend | [Local history acceptance](#local-history-acceptance) |
| Verify the offline exporter | [Isolated export acceptance](#isolated-export-acceptance) |
| Review the migration | [Phase 2C.2 — Operational reporting review](#operational-reporting-review) |
| Compare test coverage | [Phase 2C.1 — Selection review](#selection-review) |
| Check retained evidence | [Phase 2B.4 — Release evidence](#release-evidence-acceptance) |
| Check browser coverage | [Phase 2B.3 — Browser release acceptance](#browser-release-acceptance) |
| Review Smoke, Contract and Integration | [Phase 2B.2 — API release acceptance](#api-release-acceptance) |
| Rehearse locally in Git Bash | [Run Staging browser validation](README_CONTINUOUS_DELIVERY.md#staging-browser-validation) |
| Interpret a failed or incomplete run | [Staging failure handling](README_CONTINUOUS_DELIVERY.md#staging-failure-handling) |
| Check the five runtime messages | [Phase 2B.1 — Runtime acceptance](#runtime-acceptance) |
| Review the original deployment checks | [Phase 2A — Review a completed deployment](#2a--review-a-completed-deployment) |
| Check a running Docker environment manually | [Optional hands-on inspection in Git Bash](#optional-hands-on-inspection-in-git-bash) |
| Understand what will be required for a release | [Before Phase 3](#before-phase-3--validate-the-release-evidence) |
| Record a QA decision | [Release review template](#copy-this-template-into-your-release-review) |

## Phase 2 acceptance checklist

### 🗺️ Where are we in the roadmap?

| Milestone | What are we proving? | Current status |
|---|---|---|
| Phase 1 — Candidate | The application image is built, verified and published to GHCR. | ✅ Accepted |
| Phase 2A — Deployment | The exact published image can start in isolation and be cleaned up. | ✅ Accepted (PR #100, run #4) |
| Phase 2B.1 — Runtime | The existing QA clients can reach that same deployment safely. | ✅ Accepted (PR #101) |
| Phase 2B.2 — API release suites | Smoke, Contract and Integration validate the deployed business functionality. | ✅ Accepted (PR #102) |
| Phase 2B.3 — UI/E2E | Selected critical customer journeys work on the deployed candidate. | ✅ Accepted (PR #103) |
| Phase 2B.4 — Evidence | Review the Actions summary and retained results. | ✅ Accepted (PR #104, run #8) |
| Phase 2C.1 — Selection | Compare standalone and release coverage, including target and browser. | Merged in PR #105 |
| Phase 2C.2 — Reporting | Identify missing reports, define separate histories and test the offline export check. | Merged in PR #105 |
| Phase 2C.3.1 — Export foundation | Verify the new exporter and strengthened guard offline. | Merged in PR #106 |
| Phase 2C.3.2 — Runtime integration | [Review the contracts and rehearsals](README_ALLURE.md#phase-2c32-offline-contracts). | Merged in PR #106 |
| Phase 2C.3.3 — Secure upload | [Review the upload and separate reporting status](README_ALLURE.md#phase-2c33-secure-staging-allure-upload). | PR #107 merged. Hosted success verified. |
| Phase 2C.4.1 — Hosted evidence | [Reconcile all three original downloads](#verify-hosted-staging-evidence). | Verified on run #11 |
| Phase 2C.4.2 — Local history | [Check Staging trends and retries](#local-history-acceptance). | Rehearsed offline |
| Phase 2C.4.3.1 — Publisher source | [Rehearse eligibility and a site preview](#publisher-source-acceptance). | Offline only |
| Phase 2C.4.3.2 — Combined site | [Check CI and Staging together](#combined-site-acceptance). | Offline only |
| Phase 2C.4.3.3a — Reporting structure | [Verify package and command boundaries](#reporting-layout-acceptance). | Local checks |
| Phase 2C.4.3.3b–c — Hosted preparation and controlled writer | [Compare CI and Staging in the downloaded site](#hosted-preview-acceptance). | Preview #942 reviewed, writer skipped |
| Phase 2C.4.3.3d — Activation | [Check the first Pages commit and deployed report](#controlled-pages-acceptance). | Live report verified on #25 |
| Phase 2C.4.4 — Portal | [Compare the Staging card with delivery evidence](#staging-portal-acceptance). | Live homepage verified on #26 |
| Phase 2C.4.5 — Operations | [Check deadlines, attribution and recovery](#operational-acceptance). | Local rehearsal complete, hosted sign-off pending |
| Remaining 2C.5–2C.6 work | [Review coverage before changing triggers](README_CONTINUOUS_DELIVERY.md#consolidation-roadmap). | ⏳ Planned |
| Phase 3 — Release gate | A Release Quality Gate evaluates evidence before Production approval. | ⏳ Planned |

### How the current workflow works

```mermaid
flowchart TD
    A["Merge approved PR to main"] --> B["Build, verify and publish candidate"]
    B --> C["Save candidate.json with immutable digest"]
    C --> D["Deploy exact image to isolated Staging"]
    D --> E["Bootstrap and verify application readiness (2A)"]
    E --> F["Check QA runtime access (2B.1)"]
    F --> H["API Smoke"]
    H -->|Pass| I["Contract"]
    I -->|Safe to continue| J["Integration"]
    H -->|Fail| G["Remove temporary containers, volumes and network"]
    I -->|Unsafe or incomplete| G
    J -->|All API suites passed| K["Five Chromium journeys"]
    J -->|Any API failure| G
    K --> G
    G --> L["Publish Staging evidence (2B.4)"]
    G --> M["Check private Allure export"]
    M -->|Approved| N["Upload checked results"]
    M -->|Rejected| O["Staging reporting"]
    N --> O
    style B fill:#d4edda,color:#000
    style E fill:#d4edda,color:#000
    style F fill:#cce5ff,color:#000
    style G fill:#d4edda,color:#000
```

Phase 2A starts the shop. Phase 2B.1 checks that the framework can use it.
Phase 2B.2 exercises API behavior. Phase 2B.3 verifies five browser journeys,
including an authenticated purchase through order confirmation.

### Isolated export acceptance

- [ ] Follow the [offline checks](README_ALLURE.md#offline-staging-export-check).
      Verify the Allure CLI renders four passes and one skip from the synthetic
      rehearsal when Java and Allure are available. Record a skipped render separately.
- [ ] Confirm Smoke, Contract, Integration and UI match the mandatory case
      records. Parameterized cases must stay distinct without leaking values.
- [ ] Verify unsafe inputs and missing or changed approval files deny upload.
      Errors must show only categories and counts.
- [ ] Verify an injected exporter exception leaves both simulated release
      verdicts and the teardown result intact.
- [ ] Check that ordinary Allure capture remains disabled in Staging and
      existing upload steps contain no glob covering the private workspace.

- [ ] Confirm a Smoke failure retains its result with `PARTIAL`, `SMOKE_FAILED`
      and `complete: false`. Missing final results or a changed reason must
      block approval. A completed UI assertion failure still has full coverage.
- [ ] Reject invalid names, extra or missing fields, changed checksums,
      duplicate observations, attachments and hidden files. On timeout
      expect `FAILED` and no approved results.
- [ ] Check that the selection guard catches UUID-style parameters and
      prints only the source name. Verify the synthetic comparison detects
      changed cases and keeps history IDs stable across image digests.

**Completed local rehearsal evidence**

- [x] Run the same verified digest with export off once and on twice.
      Compare [all three rehearsals](README_ALLURE.md#phase-2c32-offline-contracts).
      Verify application and automation commits separately. For each run,
      check containers, networks and volumes by its exact Compose project label.
- [ ] Inspect the worker command for credentials, inject a timeout, verify
      bounded completion and confirm the original release exit code and cleanup.

**Required hosted acceptance in 2C.3.3**

- [x] After merge, open **Actions → Build WooCommerce candidate → Summary**.
      Record the run link, commit and attempt. Check **Deploy temporary Staging**
      and **Staging reporting** separately. Preserve the manifest and mandatory
      evidence with their original 30-day retention.
- [x] Compare the [Allure archive](README_ALLURE.md#phase-2c33-secure-staging-allure-upload)
      to `staging.json`. Check commit, digest and counts including genuine skips.
      Exclude blocked cases. Confirm no private approval, attachments or logs.
- [ ] Prove that release `PASS` plus reporting `REJECTED` leaves the release
      green, turns **Staging reporting** red and uploads no Allure results.
      A missing or unreadable approval must also block upload.
      Use a controlled test repository or an observed rejection. Do not
      introduce an intentional failure on `main` to exercise this case.
- [x] Confirm seven-day retention for approved Allure results on run #11.
- [ ] Before publishing trends, verify partial diagnostics stay excluded.
      The future release gate must use the release job independently of reporting.

### Verify hosted Staging evidence

**Question for QA:** Do the downloaded results describe the exact image,
tests and attempt shown in GitHub Actions? The
[offline verifier](../../scripts/reporting/verification/verify_staging_artifacts.py) checks this
without Docker, credentials, network access, extraction or another test run.
It cannot reproduce the live credential check or authorize publication.

```mermaid
flowchart TD
    A[Reviewed Actions run and three ZIP checksums] --> B[Check original archives]
    B --> C[Manifest and exact image digest]
    B --> D[Staging JSON, Markdown and JUnit]
    B --> E[Allure metadata and case outcomes]
    C --> F[Match run, commit, image and attempts]
    D --> F
    E --> F
    F --> G[Compare recorded outcomes and coverage]
    G --> H[Report consistency separately from release verdict]
```

1. In **Actions → Build WooCommerce candidate**, select the intended push
   to `main` and check its commit, workflow attempt and publisher attempt.
   Download the candidate, Staging evidence and Staging Allure ZIPs from
   **Summary → Artifacts**. Keep the original names and bytes together
   outside the repository. Repacking or renaming them invalidates the check.
2. Use the reviewed [run #11 record](evidence/staging-run-11.json) for the
   example below. For another run, copy the record outside the repository.
   Fill it from the trusted Actions summary and artifact list **independently
   of the downloads**. Never replace a failed checksum with one from the ZIP.
3. Use a checkout with the same package policy, component versions, entity
   registry and report format as the producer. From the repository root in
   Git Bash, with the project environment installed, run the following.

```bash
source .venv/Scripts/activate
python -m scripts.reporting.verification.verify_staging_artifacts docs/ci/evidence/staging-run-11.json "$HOME/Downloads"
echo $?
```

| Record field | Where to find it |
|---|---|
| `run_number`, `run_id` | Numeric heading number such as `11` and the distinct ID at the end of the run URL, stored as a string. |
| `commit`, `image` | Full commit SHA and complete GHCR reference including `@sha256:…` in the candidate summary. |
| `attempt`, `candidate_attempt` | Staging attempt and publisher attempt as strings. A retry can reuse a previously published candidate. |
| `release`, `export` | Staging validation `PASS` or `FAIL` and reporting `OK` or `PARTIAL`. Missing or rejected reporting cannot supply a valid set. |
| `complete`, `synthetic` | Required for history. Record the reporting summary's completeness as a JSON boolean. Set `synthetic` to `false` for authentic hosted downloads. The verifier checks completeness against actual coverage. Only the standalone verifier accepts older records missing both fields. |
| `sha256` | Copy the 64 hexadecimal digits from each artifact's Digest column. The candidate ZIP checksum and application image digest identify different objects. |

| Exit | Interpretation | QA action |
|---|---|---|
| `0` | Three consistent archives and complete observations. A fully recorded UI assertion failure still gives `release FAIL`. | Read the release verdict and mandatory job outcome separately. |
| `1` | A record, archive, projection or case comparison failed. Only the affected stage is printed. | Check the original downloads, checksums, attempt and checkout. Keep missing evidence unresolved. |
| `2` | Verified `PARTIAL` diagnostics, or a command usage error if help text appears. | Keep diagnostic results out of complete trends. Correct invalid arguments before retrying. |

The verifier expects flat text files, at most 10,000 entries and 16 MiB
each for compressed and expanded archive size. It compares Markdown and
JUnit with fresh renderings from `staging.json`. Allure must match each
suite, static module and function name, outcome and occurrence count.
Genuine skips count. Blocked `NOT_RUN` cases have no Allure result. ZIP
ordering is irrelevant. The verifier checks unique UUIDs and history IDs.
Mandatory evidence omits parameter values, so it cannot independently
distinguish two parameter sets of the same function with identical outcomes.

#### First successful hosted export

[PR #107](https://github.com/Kwakic/TestingWoocommerceAPI/pull/107) produced
[CD run #11](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52624807880)
on `main` at `9d94fbbd0`, with both attempts set to `1`. All three ZIPs
matched GitHub's SHA-256 values. Deployment, runtime and teardown passed,
with zero cleanup failures. The export held 185 distinct results and two
metadata files. The archive contained no attachments or private approval.
After artifact expiry, reproducing this check requires retained original ZIPs.
The record alone cannot reconstruct results.

| Suite | Standalone CI at the same commit | Staging on the published image |
|---|---|---|
| Smoke | [#336](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52624807961) · 19 passed | 19 passed |
| Contract | #335 succeeded. 66 selected offline. No operational Allure count. | 66 passed |
| Integration | [#286](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52624807919) · 107 passed, 3 skipped | 92 passed, 3 skipped |
| UI | [#212](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/52624807923) · 117 passed across three browsers | 5 critical Chromium journeys passed |

The [published CI revision](https://github.com/Kwakic/TestingWoocommerceAPI/tree/5af7ccd9e2f418abe7ee74625ea13e41308ba515)
and Staging evidence show the same three Integration skips by source
function, two customer edge cases and one product lifecycle case.
The [offline selection comparison](README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence)
found all 180 unique API selections in both paths. Staging assigns 15
overlapping Integration cases to Smoke. Standalone UI retains 112 additional
browser-specific selections. These findings do not establish fresh-install
equivalence or authorize removal of any trigger.

### Local history acceptance

Use the [local walkthrough](README_ALLURE.md#isolated-staging-history).
The reviewed record captures the hosted reporting outcome. The private
`safe-status.json` stays on the runner. Offline verification cannot repeat
the credential scan or grant permission to publish.

- [ ] Compare the four suites with the table above. Run #11 should have
      185 distinct IDs, 182 passes and three real skips.
- [ ] Confirm one point for #11 after a duplicate submission. Check
      `latest_attempt`, `latest_complete` and the CLI version in the ledger.
- [ ] In the [history tests](../../tests/shared/unit_tests/reporting/test_staging_history.py),
      verify late arrivals, latest-only retries, partial attempts, tampering,
      recovery and the 21st point. The native CLI check requires Allure 2.29.0.
- [ ] Confirm the [CI comparison fixture](../../tests/shared/unit_tests/reporting/test_portal_publication.py)
      still passes and that workflow files and published paths are unchanged.

In the local rehearsal, a separate temporary series reused all 185 IDs
with synthetic run metadata. A complete UI failure recorded 181 passes,
one failure and three skips. The next attempt replaced that point.
Only #11 came from a real hosted run. No public Staging series exists yet.

### Publisher source acceptance

Follow the [source verification walkthrough](README_ALLURE.md#verify-the-staging-publisher-source).

- [ ] Check the preview contains only generated files below `staging/release/`.
      Confirm the executor, image, four suites and counts against [run #11](#first-successful-hosted-export).
- [ ] Check the source tests cover failure with complete results, partial
      diagnostics, cancellation, expired or missing ZIPs and a newer attempt
      during download. Only a complete current bundle can generate a site.
- [ ] Recover four completions from a paginated inventory. Verify CI publishing
      preserves the Staging report and checkpoint byte for byte.
- [ ] Keep live acceptance open until GitHub runs the read-only preview,
      the writer permissions are checked and two real releases show history.

### Combined site acceptance

Follow the [combined rehearsal](README_ALLURE.md#rehearse-the-combined-site).
The [offline tests](../../tests/shared/unit_tests/reporting/test_publisher_site.py)
build small archives with the real evidence writers and substitute local
fixtures for GitHub and Java. The manual preview uses real Allure.

- [ ] Confirm one inventory scan processes four producers even when only
      one triggers the scan. Verify the inclusive boundary excludes #10
      and accepts #11. A duplicate after chart rollover stays a duplicate.
- [ ] Compare the entire tree in both directions. Only the producer's
      files, its receipt and the shared homepage and stylesheet may change.
      Only a CI update can change the root `build.json`.
- [ ] Check the preview homepage and the direct Staging URL. For #11 expect
      185 recorded outcomes, 182 passed and 3 skipped. No second trend point yet.
- [ ] Check a complete failure enters history, a partial changes only
      verified metadata and a missing upload records `UNRESOLVED` while
      a healthy producer can advance. The publisher must signal failure.
- [ ] Reject changed report bytes, invalid receipts or checkpoints, private
      files, Staging attachments and unexpected plugins. Reject a stale
      handoff and regenerate from the new Pages revision.
- [ ] Leave live acceptance open for the hosted dry-run and a successful
      single-commit publication of site and receipts in 2C.4.3.3c.

### Reporting layout acceptance

- [ ] Follow the [reporting guide](../../scripts/reporting/README.md#verify-the-layout).
      Check the documented module commands, required options and exit codes.
      Verification should return 0 for complete evidence, 2 for partial and 1 for corrupt.
- [ ] Confirm the CI publisher starts from a clean checkout root and
      portal generation loads the packaged stylesheet.
- [ ] Confirm the shared PR selection still collects each moved test exactly once.
      Check the release runner, export worker and workflows use the same module paths.
- [ ] Compare the generated homepage and CSS at the same time and with the
      same inputs. Keep the known [preview boundary](README_ALLURE.md#open-the-combined-preview)
      in mind when checking a newer Pages snapshot.

Hosted preview permissions, CI receipt migration and the controlled writer
have separate [rollout criteria](README_ALLURE.md#hosted-rollout-contract).

### Hosted preview acceptance

Follow the [hosted runbook](README_ALLURE.md#hosted-rollout-contract) on
`main`. Save the preview run URL, source run and attempt, Pages revision
and site hash with the review. A green CD run alone cannot prove this step.

- [ ] Confirm **prepare** has only read permissions and **write** is skipped in preview mode.
      Check the ZIP contains the site root and `.nojekyll`. Exclude other
      hidden files, raw ZIPs, approval files and Staging attachments.
- [ ] Require at least one matched CI comparison and investigate any
      unavailable comparisons. Check CI chart points against the same
      Pages revision. Repeating the preview must not duplicate a point.
- [ ] Compare the Staging run, attempt, commit, image digest and four suite
      counts with CD evidence. A valid partial keeps the prior complete
      report. A complete failed release remains visible.
- [ ] Review changed paths and receipts. Check independent CI reports
      survive an unresolved Staging attempt. A confirmed expiry produces
      `ABANDONED_EXPIRED`. Either issue makes that preview red after upload.
- [ ] Require a clean hosted preview before activation. A ZIP from a failed
      run is diagnostic evidence only.

### Controlled Pages acceptance

**Activation baseline.** [Preview #942](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53189757434)
used [delivery #24, attempt 1](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995700).
The writer was skipped. The downloaded site retained 18 CI reports and
showed 182 passed and 3 skipped Staging cases across all four suites.
Its 11 applied receipts, including #24, were provisional.

| Review evidence | Value |
|---|---|
| Pages base | `8beff653f30227bd9a39ee4aa72fb43e4c703539` |
| Local SHA-256 of the extracted site tree | `f0c3db5a6daf193a1ee308fd13c971c67786bb106787aac8cf5fe0269aa7ff2c` |

Use the fresh run's own base and hash for live acceptance.

- [ ] Review the [cutover policy](README_ALLURE.md#hosted-rollout-contract),
      the latest delivery number and the repository override before merge.
      Confirm only **write** has repository write permission and no source
      archives cross into it.
- [ ] Compare the writer summary commit with `gh-pages`. Check the first
      `publication-state/rollout.json` for Staging **25** and the five CI
      boundaries. Confirm CI trends survived. A CI-only first commit is valid.
- [ ] Check `publication-state/receipts/staging-receipt.json` for the
      eligible source, attempt and status. Exclude #24. A `PARTIAL` receipt
      updates attempt metadata only. For the first `APPLIED` receipt, compare
      `staging/release/publication.json` with the release run and digest.
- [ ] After Pages deploys that revision, open the
      [Staging report](https://kwakic.github.io/TestingWoocommerceAPI/staging/release/)
      directly. Compare the executor and suite counts with the same delivery.
      Check **reporting-errors** and the final publisher conclusion separately.
- [ ] Repeat the same eligible source with publication enabled. With no
      pending changes, expect no commit or duplicate history point.
- [ ] Check the [offline Git race tests](../../tests/shared/unit_tests/reporting/test_pages_writer.py)
      for stale-base rejection and recovery. Avoid inducing a live branch race.

The first live report came from [delivery #25](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196206974),
attempt 1. [Publisher #943](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196766525)
wrote the site and receipts together. [Pages deployed the report](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53197094112).
The [next CI deployment](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53197216572)
preserved the Staging results.

### Staging portal acceptance

1. After the first eligible publication with the new layout, open the
   [Staging card](https://kwakic.github.io/TestingWoocommerceAPI/#staging).
   Compare the latest attempt, commit and available image digest with the
   delivery and its publication record. A duplicate scan can leave the old
   homepage in place.
2. Follow **Open Staging Allure** and compare the latest complete attempt,
   execution time and four suite totals. For the #25 snapshot expect 182
   passed and 3 skipped across 185 tests. For a newer release use its own totals.
3. Check that the **UI Quality** link still opens the independent CI report.
   Verify Staging and CI histories separately.
4. Rehearse [incomplete and failed attempts](README_ALLURE.md#staging-release-in-the-qa-portal)
   offline. Check that a partial attempt shows a warning, that the last
   complete report keeps its identity and that a first partial has no report
   link. A complete failure can advance the report while the last successful
   attempt stays unchanged.

### Operational acceptance

Use the [monitor runbook](README_ALLURE.md#operational-monitor) for the
deadlines, issue switch and recovery procedure. These records distinguish
the live portal baseline from the monitor's own hosted acceptance.

#### Staging history boundary

Standalone CI continued across the cutover. No series was retired. The
[policy](../../.github/scripts/ci/publisher-rollout.json) sets inclusive
first run numbers for each workflow independently. Candidate #24 was a
rehearsal and must never enter Staging history.

| UTC start | Main commit | Comparison runs |
|---|---|---|
| 2027-01-01 19:37:09 | `9f94cb1320930f550d13dcaed36c41ccd9cd668e` | Last push before activation. [Smoke #349](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995791), [Integration #299](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995773), [Contract #363](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995715), [UI #240](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53188995783) |
| 2027-01-01 20:37:09 | `92fec57b90d198178587e26f838f9cd8d510b917` | First live [Staging #25](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196206974), attempt 1. Independent [Smoke #350](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196207059), [Integration #300](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196207011), [Contract #365](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196207052), [UI #242](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53196207053) |
| 2027-01-02 09:35:54 | `07897f9a89d2bba2d1f80c90e5e5ba43baa09feb` | [Staging #26](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255601), attempt 1. First live Staging card |

- The first published candidate used `sha256:f812164e502536026605ea051f1386eaa68c81b9269ef5864f9485b600bec93c`.
- [The #26 record](https://github.com/Kwakic/TestingWoocommerceAPI/blob/809623a27a3f53efd70386d79b0116d1e24081fb/staging/release/publication.json)
  used `sha256:49b0a82dc15bf5c619c78fadc244e68841fb558d3d2c70ade85da58c04b37742`.
  [Publisher #949](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279799899)
  processed Integration and Staging together. [Pages #836](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53280053664)
  deployed the update. The [UI refresh in #837](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53280181857)
  preserved the Staging report and state.
- The portal and Allure agreed on all 185 cases. Smoke passed 19, Contract
  passed 66, Integration passed 92 and skipped 3, and UI passed 5. All 185
  Staging history IDs had two results, one per delivery. The
  [selection comparison](README_ALLURE.md#history-boundary-and-attribution)
  explains why 15 standalone Integration selections belong to Staging Smoke.
  Staging runs five critical Chromium cases. CI retains the full browser matrix.

#### Timing at the #26 commit

| Source | Workflow elapsed | Sum of job minutes |
|---|---:|---:|
| [Delivery #26](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255601) | 5m 25s | 5.30 |
| [Smoke #351](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255612) | 4m 56s | 18.30 |
| [Integration #301](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255629) | 5m 19s | 16.82 |
| [Contract #367](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255568) | 3m 53s | 3.80 |
| [UI #244](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53279255565) | 6m 46s | 16.80 |

Elapsed time uses the completed run's `updated_at` minus `created_at`.
For runner usage, sum `completed_at` minus `started_at` across non-skipped
jobs. This estimate includes overlapping work and excludes time waiting
for runners. Billing can differ. The Staging Allure span was 111.548 seconds
within the larger delivery workflow. Compare trends within each series.

#### Hosted sign-off

1. Run the monitor manually on `main` after merge. Confirm the synthetic
   rejection, the source identities and the public reports. The local
   rehearsal used #26 Actions metadata and the live site. Performance #39
   predated its #40 boundary and there was no recent eligible standalone
   Preflight run. Neither observation verified a new report.
2. Check an automatic hourly scan with issue updates disabled. Compare
   scheduled start times with actual Actions creation times. For example,
   [Regression #239](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/53275184286)
   appeared at 08:57 UTC, after the 04:00 deadline. Record unexpected delays.
3. Confirm a controlled hosted rejection separately from the synthetic
   guard test. Verify mandatory release evidence, absence of an unsafe upload,
   a visible reporting failure and an unchanged previous report. Never inject
   a real credential or publish a rejected archive.
4. After opt-in, record the first approved incident and recovery. Confirm
   correct reviewer, a single issue across repeated observations, no close
   while pending and closure after verified recovery. Record the issue and
   source links. Local tests simulate issue writes and rehearse a Git revert
   in a disposable repository. They do not prove hosted notification delivery.
5. Keep existing CI triggers through this review. A change to coverage or
   scheduling needs a separate decision.

### Operational reporting review

Use the [reporting inventory](README_ALLURE.md#phase-2c2-operational-reporting-review)
and [failure policy](README_CONTINUOUS_DELIVERY.md#two-independent-outcomes)
to review Phase 2C.2.

- [ ] In **Actions**, compare a standalone Smoke or Integration run with
      **Build WooCommerce candidate** for the same SHA. Identify the raw
      results, previews, Pages destinations and retained Staging evidence.
      Confirm Contract remains artifact-only.
- [ ] Check that the migration plan preserves CI history, starts Staging
      separately and records the cutover SHA, image digest, run and attempt.
      Explain how browser scope and parallel versus serial timing affect trends.
- [ ] Review the [offline guard tests](README_ALLURE.md#offline-staging-export-check)
      in the shared Unit job or run them locally. Clean output must pass.
      Missing inputs, an injected credential and unsupported attachments
      must be rejected without exposing the value.
- [ ] Walk through two examples. A failed checkout blocks release even when
      reporting succeeds. A failed optional dashboard publication leaves
      a valid Staging pass intact and raises a separate reporting failure.
- [ ] Confirm the [freshness proposal](README_CONTINUOUS_DELIVERY.md#freshness-and-ownership)
      specifies deadlines, issue ownership and recovery for a missed run.
- [ ] In **Files changed**, verify that no workflow, live reporter, portal,
      deployment or history file changed. Confirm existing PR checks pass.

Acceptance covers analysis and offline tests only. Hosted export enforcement,
alert delivery and recovery drills belong to later phases. No trigger removal
is authorized by this checklist.

### Selection review

- [ ] Follow the [offline comparison and baseline](README_CONTINUOUS_DELIVERY.md#phase-2c1-coverage-equivalence).
      Confirm that each standalone API case has a release suite. Trace any
      differences across suites before calling a case missing.
- [ ] Check each browser separately. Five critical Chromium journeys leave
      broader Chromium, Firefox and WebKit coverage with standalone UI.
- [ ] Record the commit and compare fresh CI setup with the actual candidate
      digest. Review skips, incomplete suites and cleanup in hosted evidence.
- [ ] Confirm the shared unit guard passes and existing triggers and report
      destinations remain intact. Record any residual risk before proposing
      a trigger change. A green comparison alone cannot authorize removal.

### Release evidence acceptance

1. Open **Actions → Build WooCommerce candidate → Summary**. Compare the
   commit and full GHCR digest in **Staging validation** with the candidate
   summary and `candidate.json`. Check the run ID and attempt number.
2. Check deployment, runtime and teardown. Review each suite using the
   [failure policy](README_CONTINUOUS_DELIVERY.md#staging-failure-handling).
   Confirm every required scope ran and explain every skip.
3. Under **Artifacts**, download the matching [Staging evidence](README_CONTINUOUS_DELIVERY.md#staging-release-evidence).
   Compare `summary.md` with the Actions table and `staging.json`. For a
   completed run, reconcile selected cases with JUnit results, including
   skips. Check the checkout case explicitly.
4. Check **Save Staging release evidence** and the final job conclusion.
   If a suite failed, check that the report retained the failure and shows
   blocked suites as `NOT_RUN`. Missing evidence blocks acceptance. Never
   break a live workflow to simulate failure. The [offline tests](../../tests/shared/unit_tests/staging/test_staging_evidence.py)
   exercise these cases.
5. Record the run link, digest, evidence name, unexplained gaps and QA
   recommendation. A green report alone grants no Production approval.

**Worked example from PR #103.** The log showed 19 Smoke, 66 Contract,
92 Integration and 5 browser cases executed. Three Integration cases were
skipped. A report for that selection would show 185 selected, 182 executed,
3 skipped and 0 failed. Use the actual selection for each new candidate.

### Browser release acceptance

1. Open **Actions → Build WooCommerce candidate → Deploy temporary Staging**.
   Expand **Deploy, verify and clean up Staging**. Check that the command
   includes `--release`. The earlier `--release-api` mode ends after Integration.
   The suite counts appear in this step's log. GHCR shows the packaged image
   and the candidate job summary shows the commit and digest.
2. Match the candidate digest to the deployment, then check the
   [runtime messages](#runtime-acceptance) and [three API results](#api-release-acceptance).
   The earlier `Staging runtime verified: Playwright` checks a page load only.
3. After Integration look for `Starting Staging UI` and the following line.

```text
Staging UI: selected=5 executed=5 skipped=0 failed=0 cleanup_failures=0 missing_scopes=0 pytest_exit=0
```

4. Confirm the original project was removed and the job passed. Record the
   run, commit, image digest and outcome. No second deployment should appear.
5. If any journey is skipped or missing, block acceptance. If API validation
   failed first, record UI as **not run**. Use the [failure handling table](README_CONTINUOUS_DELIVERY.md#staging-failure-handling)
   to distinguish an assertion failure from incomplete execution.

The [journey list](README_CONTINUOUS_DELIVERY.md#staging-browser-validation)
explains what checkout proves. This exercise uses synthetic customers and
cash on delivery. Live payment processing is outside its scope.

### API release acceptance

1. In **Actions → Build WooCommerce candidate**, open the run for the merge
   containing `--release-api` or `--release`. Record the run URL, attempt, commit and full
   digest from `candidate.json`.
2. Open **Deploy temporary Staging → Deploy, verify and clean up Staging**.
   Confirm the same digest, one `wc-staging-…` project and all five
   [runtime messages](#runtime-acceptance) before the first API suite.
3. Check **Smoke → Contract → Integration** in that order. Each summary
   must show positive `executed`, with `selected = executed + skipped`.
   Check that `failed`, `cleanup_failures`, `missing_scopes` and
   `pytest_exit` are all zero. Executed includes failing calls.
4. Explain every skip. For example, the customer bulk boundary cases
   are explicitly marked for manual use and the async product mutation
   only runs on the local test profile. Investigate changed skip counts.
5. Confirm the same project's removal message, green job and deployment
   record. Check that the independent workflows still run. Record API
   acceptance separately from browser results and the future release gate.

**Worked example from the local rehearsal.** The candidate from PR #101
(`0c0b30c02`) produced the following results on one disposable shop. Use
these counts as a reference. New tests can change the totals.

| Suite | Selected | Executed | Skipped | Failed |
|---|---:|---:|---:|---:|
| Smoke | 19 | 19 | 0 | 0 |
| Contract | 66 | 66 | 0 | 0 |
| Integration | 95 | 92 | 3 | 0 |
| **Total** | **180** | **177** | **3** | **0** |

For example, a summary with `missing_scopes=1` means at least one required
group had no executed cases. Smoke requires shared coverage and each
discovered entity. Contract requires shared coverage. Integration requires
each discovered entity. Check the markers and skip guards before accepting
the results. Never remove an environment safety guard just to reduce skips.

**If something fails**, follow the [Staging failure handling table](README_CONTINUOUS_DELIVERY.md#staging-failure-handling).
Use the first failing suite and test name to
investigate. If Smoke fails, record Contract and Integration as unrun.
A later green Integration result cannot override a Contract failure.
Missing required coverage or uncertain isolation blocks acceptance.
The [suite selection rules](README_CONTINUOUS_DELIVERY.md#staging-api-validation)
explain how a test with several markers is assigned once.

---

### Runtime acceptance

**Phase 2B.1 reference.** This milestone is complete. Keep the original PR
walkthrough for historical context. For a new run, start at Step C to
review the runtime checks before the API suites.

#### Step A — Review, commit and open the PR

Codex reported 118 focused offline regression tests passed (no failures or
skips), and a successful local deployment using the verified candidate from
run #4. The runtime checks and cleanup returned exit code 0.

If implementation files have changed since that validation, repeat the
affected tests. A full shared unit run is also a useful final pre-commit
check. From the repository root in Git Bash, with the appropriate virtual
environment active:

```bash
git branch --show-current
git status --short
git diff --stat
git diff --check
source .venv/Scripts/activate
python -m pytest tests/shared/unit_tests/ -n 0 -q
```

Expected: no failed tests; review any skips. Do not expect the historical
370-pass count to remain unchanged, since Phase 2B.1 added tests.

**If your current branch is `main`**, create a feature branch first:

```bash
git switch -c feature/staging-runtime-validation
```

If you are already on a dedicated Phase 2B.1 feature branch based on the
accepted Phase 2A code, stay on it. If the branch or base is uncertain, stop
and review the branch history rather than switching with uncommitted changes.

**Review and stage only the intended changes.** Based on Codex's reported
file list, the Phase 2B.1 implementation and documentation paths are:

```bash
git add -- scripts/staging/deploy.py scripts/staging/validation.py scripts/staging/probe.py \
  .github/workflows/continuous-delivery.yml \
  tests/shared/unit_tests/staging/test_staging_validation.py \
  README.md docs/ci/README_CONTINUOUS_DELIVERY.md \
  docs/ci/README_QA_RELEASE_ASSESSMENT.md docs/ci/README_CI_ARCHITECTURE.md \
  docs/project-structure/README_project_navigation.md
git diff --cached --stat
git diff --cached --check
git status --short
```

Verify the actual changed files first. Keep unrelated work, such as existing
Git workflow handbook edits, out of this commit unless intentionally included.
Do not stage credentials, environment files or generated reports.

```bash
git commit -m "feat(cd): validate QA runtime against temporary Staging"
git push -u origin "$(git branch --show-current)"
```

- [ ] Open/update the PR targeting `main`.
- [ ] Confirm all required CI checks, PR Quality Gate and reviews pass.
- [ ] Merge the PR. The post-merge Continuous Delivery workflow runs automatically.

> [!NOTE]
> You do not need to configure new GitHub environments or secrets. The existing
> `staging` environment remains restricted to `main`. See the
> [Git workflow handbook](README_GIT_WORKFLOW_HANDBOOK.md) for branch and PR steps.
> Run #4 cannot validate 2B.1; it used the earlier Phase 2A workflow.

#### Step B — Open the new workflow run

1. Open [GitHub Actions — Build WooCommerce candidate](https://github.com/Kwakic/TestingWoocommerceAPI/actions/workflows/continuous-delivery.yml).
2. Select the run created by **your Phase 2B.1 merge commit**, not run #4.
3. On the Summary page, check the `candidate` job. Download the
   `woocommerce-candidate-…` artifact and extract `candidate.json`.

- [ ] The candidate job is green.
- [ ] The manifest commit matches the merged commit.
- [ ] The manifest `status` is `candidate`, visibility matches the configured
      policy, and the complete `image` reference agrees with the run summary.

📌 Save the full `image` value for the next step. It includes the GHCR path
and the image digest after `@sha256:`. **Do not compare the image digest with
the ZIP checksum displayed in the Actions Artifacts table.**

#### Step C — Check the Staging job

In the same workflow run, click **Deploy temporary Staging** in the left menu.

| Done | Expand this step | What to check |
|---|---|---|
| ☐ | Verify manifest and pull the published digest | `Verified Staging candidate` shows the exact image from this run's manifest. |
| ☐ | Prepare pinned MySQL and WP-CLI images | The image pull succeeds. No application rebuild occurs in Staging. |
| ☐ | Setup Python Project | Python and the existing QA framework dependencies install successfully. |
| ☐ | Install Chromium for Staging validation | Chromium installation succeeds. |
| ☐ | Deploy, verify and clean up Staging | Expand the logs and continue to Step D. |

#### Step D — Verify the five NEW runtime messages ⭐

Inside **Deploy, verify and clean up Staging**, look for these messages in
order, after application readiness and before teardown:

```text
Staging runtime verified: targets
Staging runtime verified: database
Staging runtime verified: REST
Staging runtime verified: GraphQL
Staging runtime verified: Playwright
```

| Done | Check | Meaning |
|---|---|---|
| ☐ | `targets` | REST, GraphQL and the Playwright URL fixture point to this temporary shop, not WAMP, ordinary CI, local Docker or Production. |
| ☐ | `database` | The QA framework reads the isolated `wc_staging` database and its stored site URL matches this deployment. |
| ☐ | `REST` | The existing OAuth client reads WooCommerce system status with the disposable keys. |
| ☐ | `GraphQL` | The expected administrator identity is returned with no GraphQL errors using temporary credentials. |
| ☐ | `Playwright` | Headless Chromium loads the storefront document with HTTP 200. Scripts and extra assets are blocked for this check. |

These are read-only runtime probes using the existing clients and fixtures.
They **do not** prove checkout, cart behavior, full UI functionality, API
CRUD, or full Smoke, Contract and Integration coverage.

#### Step E — Confirm identity, isolation and cleanup

In the same deployment log, find the messages in this order:

```text
Checking <exact-candidate-image> in wc-staging-...
Staging verified at http://127.0.0.1:... for <exact-candidate-image>
Staging runtime verified: targets
...
Staging runtime verified: Playwright
Removed wc-staging-... and its volumes.
```

- [ ] Image matches the full manifest reference throughout.
- [ ] The Compose project name in `Checking` and `Removed` is identical.
- [ ] One deployed shop and its isolated application/database storage remain
      alive throughout the runtime checks.
- [ ] Containers, volumes and network were removed; the step AND entire
      Staging job are green. Cleanup alone is not proof of success.
- [ ] Logs expose no passwords, tokens or authorization headers.
- [ ] [GitHub Deployments](https://github.com/Kwakic/TestingWoocommerceAPI/deployments)
      shows a successful `staging` deployment from `main` for this merge/run.
- [ ] Independent post-merge workflows and operational report publication
      still behave as expected; investigate any failure separately.

The loopback URL belongs to the hosted runner and disappears after teardown.
The GitHub deployment record's **Active** label does not mean Docker remains
online.

#### Step F — Make the acceptance decision

| Result | Decision |
|---|---|
| ✅ All five runtime messages, same digest, green job and cleanup | **Accept Phase 2B.1** and proceed to Phase 2B.2. |
| ❌ A mandatory probe fails | Investigate the first failed probe. Do not advance to 2B.2. |
| ⚠️ A message or required result is missing, or target identity is uncertain | Mark validation **BLOCKED** until evidence is complete. |

Record the run URL, full commit SHA, image digest, Compose project and outcome.
Example review entry (replace placeholders with actual data):

```text
Milestone: Phase 2B.1
Actions run and attempt: ...
Commit: ...
Candidate image (full digest reference): ...
Staging project: ...
Runtime probes: targets / database / REST / GraphQL / Playwright
Cleanup: PASS / FAIL
Decision: ACCEPTED / NOT ACCEPTED / BLOCKED
Next step: Phase 2B.2 only after acceptance
```

> [!IMPORTANT]
> Accepting Phase 2B.1 is not approving a Production release. No functional
> Staging release suites have been implemented in this increment.

---

### Local Phase 2B.1 validation (optional)

🔬 **Use this if you want to reproduce Codex's successful local rehearsal or
troubleshoot a remote failure.** You do not need to run the rehearsal again
just to accept unchanged code. Start Docker Desktop and run the commands
from the repository root in Git Bash.

**1. Activate the virtual environment and run the focused regression tests.**

```bash
source .venv/Scripts/activate

AUTO_ALLURE_REPORT=false python -m pytest -o addopts= -o log_cli=false -n 0 -q \
  tests/shared/unit_tests/staging/test_staging_validation.py \
  tests/shared/unit_tests/staging/test_staging_deployment.py \
  tests/shared/unit_tests/release/test_application_candidate.py
```

Codex reported **118 passed** with this selection after correcting a test
isolation issue. The count may increase as new tests are added. These unit
tests exercise invalid profiles, credentials, wrong targets, missing checks,
timeouts and failures without requiring a live shop.

**2. Pull the previously verified candidate by its immutable digest.**

The image below is the already accepted Phase 2A candidate from run #4 and
the one used in the Phase 2B.1 local rehearsal. For other candidates follow
the [manifest verification walkthrough](README_CONTINUOUS_DELIVERY.md#verify-a-candidate-in-git-bash).

```bash
image=ghcr.io/kwakic/testingwoocommerceapi-woocommerce-candidate@sha256:3eebc93af8e790287ba5ab5d96aa33c5fb5c208ee08b50f0edb9349403ae02a9

docker pull "$image"

docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}} {{index .Config.Labels "org.opencontainers.image.source"}}' "$image"
```

Expected revision: `1892342390c881f709fe8bcbe5616359d5cb2a33`. The source
label identifies the TestingWoocommerceAPI GitHub repository. If the
pull or identity check fails, stop and investigate.

**3. Run Phase 2B.1.**

```bash
python -m scripts.staging.deploy "$image" --validate
```

Expect the five runtime verification messages listed in Step D, teardown
and a successful exit. The temporary credentials are supplied through the
subprocess environment; do not dump that environment or print secrets.

See the [Staging runtime check](README_CONTINUOUS_DELIVERY.md#staging-runtime-check)
for setup prerequisites and troubleshooting. Use `--validate` for automated
runtime verification; use `--hold` only for the separate interactive exercise.

**4. Check cleanup independently.**

Copy the **new** project name printed after `Checking` into `project` below.
Do not reuse a project name from a previous rehearsal.

```bash
project='wc-staging-replace-with-the-project-name'
label="com.docker.compose.project=$project"

docker ps -aq --filter "label=$label"
docker volume ls -q --filter "label=$label"
docker network ls -q --filter "label=$label"
```

Expected: all three commands succeed without printing resource IDs. Your
ordinary local WordPress/MySQL environment should be unaffected. Never
clean up a different Compose project.

---

### 2A — Review a completed deployment

✅ **Phase 2A was accepted using PR #100 and run #4.** Use this section when
checking deployment evidence for future releases or diagnosing a deployment.

Reference run: [Build WooCommerce candidate #4](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/50158182227).
Its commit was `1892342390c881f709fe8bcbe5616359d5cb2a33`, publisher attempt 1.
The display number **4** is different from the numeric run ID in the URL.

| Done | Where to look | Expected evidence |
|---|---|---|
| ☐ | Actions → candidate | Build application image, verify readiness, publish verified candidate and save manifest pass. |
| ☐ | Actions → Artifacts | Download the manifest. Commit and successful publisher attempt match the artifact name. A Staging-only retry can have a later attempt number. |
| ☐ | Staging → Verify manifest and pull the published digest | `Verified Staging candidate` contains the exact manifest image. |
| ☐ | Prepare pinned MySQL and WP-CLI images | Supporting images are available; no application rebuild. |
| ☐ | Deploy, verify and clean up Staging | Dedicated `wc-staging-…` Compose project, application/database volumes and network are created. |
| ☐ | Same step, startup | WordPress and MySQL are healthy; expected plugins, theme, served files, REST and GraphQL are verified. |
| ☐ | Same step, after bootstrap | `Staging verified at http://127.0.0.1:…` for the expected digest, following authenticated WordPress administrator identity verification. |
| ☐ | End of deployment step | `Removed wc-staging-… and its volumes.` matches the project created above; the overall job succeeds. |
| ☐ | GHCR package and GitHub Deployments | Published tag/digest match the manifest; deployment record shows success for the merged commit on `main`. |

For additional detail, see [Phase 2A deployment foundation](README_CONTINUOUS_DELIVERY.md#phase-2a-deployment-foundation)
and [Validate deployment identity](#step-1--validate-deployment-identity).

**Keep evidence separate.** Unit tests validate the framework. Independent
post-merge API/UI suites use their own Docker environments. Neither proves
that tests ran against the candidate deployed in Staging.

### Optional hands-on inspection in Git Bash

Use the [local rehearsal with --hold](README_CONTINUOUS_DELIVERY.md#local-rehearsal-in-git-bash)
only if you want to inspect a live copy of the deployment. Set `image` to a
verified digest as described above, then run:

```bash
python -m scripts.staging.deploy "$image" --hold
```

Leave this terminal open. Copy the local project name printed after
`Checking`. In a second Git Bash terminal:

```bash
project='wc-staging-replace-with-the-local-project-name'
label="com.docker.compose.project=$project"

docker ps --filter "label=$label" --format 'table {{.Names}}\t{{.Status}}\t{{.Ports}}'
docker volume ls --filter "label=$label"
docker network ls --filter "label=$label"
```

Expect healthy WordPress and MySQL containers, loopback ports, project-owned
application/database volumes and a project network. WP-CLI runs short
commands and exits. For detailed inspection, follow Steps 1–3 below.

Press Enter in the first terminal. In the second, check for leftovers:

```bash
docker ps -aq --filter "label=$label"
docker volume ls -q --filter "label=$label"
docker network ls -q --filter "label=$label"
```

All three commands should succeed without resource IDs. Do not print a
container's full environment or credentials.

---

### Before Phase 3 — Validate the release evidence

🚧 **Future acceptance checklist.** Use after workflow consolidation.

- [ ] 2B — Link the candidate digest and deployment to the actual test target.
- [ ] 2B — Smoke executes first; if it fails, dependent suites are not run.
- [ ] 2B — Compare planned and executed test IDs: shared/entity Smoke, Contract,
      Integration, selected UI and E2E (particularly checkout). Account for
      duplicate selections, retries and every skip.
- [ ] 2B — Mandatory failures remain failures, even if later tests pass.
- [ ] 2C — Reconcile Staging JSON, Markdown, JUnit and job outcome against
      the same candidate, including teardown. Check operational Allure
      history separately against its own source commit and run.
- [ ] 2C — Controlled negative verification proves that wrong digests, failed
      readiness, empty mandatory selections, missing reports and failed
      assertions cannot pass silently.
- [ ] Existing PR Quality Gate, local/CI environments, independent workflows
      and reporting remain healthy.
- [ ] Document risks and recommendation using the [release review template](#copy-this-template-into-your-release-review).

Phase 3 will evaluate this evidence through a Release Quality Gate. Production
approval remains a separate decision.

---

## Your responsibilities as a Senior QA/SDET

📚 **Reference for full release assessment (future phases).**

When assessing a complete release, answer three questions: **Which build did
we test? Which customer journeys did we verify? What risk remains?** A green
dashboard is meaningful only if it can be tied to the exact candidate.

## Step 1 — Validate deployment identity

🔎 **Are we testing the correct application build?**

| Compare | What must match |
|---|---|
| Actions summary and `candidate.json` | Repository, full commit, run ID, attempt and image reference. Confirm candidate status and configured visibility. |
| Manifest and [version file](../../docker/dev/application/versions.env) at that commit | WordPress, theme and all three plugin versions |
| Downloaded image and manifest | Exact image in `RepoDigests`; revision and source labels identify the expected commit and repository. |
| Staging and release suites | Expected image is running and clients target the deployment's URL. |

For a running stack, use Git Bash on the same Docker host and identify the
WordPress container from the correct project. Set `image` to the verified
digest reference.

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
container='replace-with-the-running-wordpress-container-name'
docker inspect --type container --format '{{.Image}}' "$container"
docker image inspect --format '{{.Id}}' "${image:?Load the verified candidate first}"
```

The last two commands must print the same local image ID. A registry digest
identifies a different object, so do not compare a local image ID with the
registry digest. On a hosted runner, capture this evidence while the stack exists.

> [!WARNING]
> Stop on an image mismatch. Hundreds of passing tests against the wrong
> build say nothing about the intended candidate.

## Step 2 — Validate environment isolation

🛡️ **Are we testing the correct environment?**

- Confirm API and browser URLs, including any redirects, target this Staging
  deployment, never Production.
- Confirm the database and application volumes belong to the same Compose
  project; a common service name such as `db` alone is not sufficient.
- Confirm disposable Staging credentials and synthetic accounts are used.
- Verify payment, email and webhook integrations are disabled or restricted to
  approved test destinations.

Inspect mount ownership without dumping credentials:

```bash
docker inspect --type container --format '{{index .Config.Labels "com.docker.compose.project"}}' "$container"
docker inspect --type container --format '{{range .Mounts}}{{println .Type .Name .Destination}}{{end}}' "$container"
```

Repeat with the database container name. If ownership is uncertain, mark
validation **BLOCKED**. Never test isolation by deleting a record.

## Step 3 — Validate application readiness

🩺 **Can the application receive tests?**

| Check | Evidence |
|---|---|
| MySQL | Database health check passes; WordPress can initialize the site. |
| WordPress | Core version matches the candidate. |
| WooCommerce | Plugin is active at the expected version. |
| REST | The `wc/v3` namespace advertises the `/wc/v3/products` route. |
| GraphQL | Products query returns a list in `data.products.nodes` without GraphQL errors. HTTP 200 alone is insufficient. |
| Plugins/theme | WPGraphQL, its WooCommerce extension and Twenty Twenty-Four are active at their expected versions. |
| Application integrity | Served files pass packaged checksum verification. |

An empty product list can be valid on a blank site. Where checkout requires
a product, confirm the expected synthetic fixture exists before testing.
Record a missing fixture separately from a product defect.

## Step 4 — Execute release validation

🧪 **Can customers complete the required business journeys?** API suites
are part of Phase 2B.2. Selected browser journeys run in Phase 2B.3.

| Coverage | Example | Expected result |
|---|---|---|
| Smoke | Retrieve a known synthetic product. | Expected product ID/name. |
| Contract | Inspect the product response. | Required fields, types and error formats follow contract. |
| Integration | Create, retrieve and update a product. | Change persists and affects only that product. |
| UI | Open a product detail page. | Correct name, price and availability. |
| E2E | Browse, add to cart, check out with a test payment method. | Correct total; exactly one test order is created. |
| Negative | Submit invalid input. | Expected documented error; no unintended record. |
| Cleanup | Remove only resources created by the run. | No unintended leftovers, including on failure. |

Start with Smoke, then proceed only if dependent coverage is safe to run.
Preserve diagnostics, count each distinct scenario once, and distinguish
failed tests from tests that did not start.

## Step 5 — Assess release quality

📊 **What does the evidence justify?**

Compare the planned coverage and actual results in [Allure and CI artifacts](README_ALLURE.md).
Review failed tests, skipped mandatory cases, retries, incomplete reports and
cleanup before deciding. Green tests alone are insufficient.

### Worked example — checkout fails

Illustrative Staging results (not actual results from Phase 2B.1):

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Smoke | 20 | 0 | 0 |
| Contract | 85 | 0 | 0 |
| Integration | 210 | 0 | 0 |
| UI | 30 | 0 | 0 |
| E2E | 9 | 1 | 0 |
| **Total** | **354** | **1** | **0** |

Even with **354 of 355 (99.72%) passing**, a confirmed checkout failure
(Customer cannot complete checkout; submitting the order returns an error
and no order is created with valid synthetic data and a healthy payment
simulator) justifies **NO-GO**. Customers may be unable to purchase products.

| QA recommendation | When to use it | Next action |
|---|---|---|
| ✅ **GO** | Identity, isolation, mandatory checks and cleanup are confirmed; residual risk is acceptable. | Submit evidence for the next approval step. |
| 🛑 **NO-GO** | Confirmed defect or failed mandatory check makes promotion unacceptable. | Hold promotion; link defect and revalidation criteria. |
| ⚠️ **BLOCKED** | Wrong build, infrastructure failure, missing/skipped mandatory coverage or missing evidence. | Resolve blocker and collect missing evidence against the intended digest. |

If MySQL never starts, report “Infrastructure blocked execution; checkout was
not run,” not “Checkout failed.”

## Step 6 — Communicate the release recommendation

📝 **Could another engineer reproduce the decision?** Link the exact
workflow attempt, deployment, reports and defects. This is a future release
assessment example with fictional results and shortened identifiers.

```text
QA recommendation    NO-GO — hold promotion
Candidate            Example commit abc1234, digest sha256:7ee9…
Environment          Staging, example deployment 42
Deployment           Identity and isolation verified
Readiness            Passed
Validation           Smoke, Contract, Integration and UI passed
                     E2E failed — 9 passed, 1 failed
Critical defect      Checkout returns an error and creates no order
Business impact      Customers cannot complete a purchase
Evidence             Example run 42, checkout trace and defect SHOP-123
Required action      Fix checkout and publish a corrected candidate.
Revalidation         Verify new digest, repeat checkout and mandatory suites.
```

### Copy this template into your release review

```text
QA recommendation    <GO / NO-GO / BLOCKED and reason>
Candidate            <full commit, image@sha256:…, Actions run and attempt link>
Deployment           <environment, deployment link, identity and isolation result>
Readiness            <result, first failing check if any>
Coverage             <planned vs executed suites, passed / failed / skipped / not run>
Evidence             <Allure, JUnit, sanitized diagnostics and defect links>
Customer impact      <affected journey, severity, remaining uncertainty>
Cleanup              <result and any remaining resources>
Next action          <owner, required correction and revalidation scope>
```

QA recommends whether to proceed. The future automated Release Quality Gate
enforces mandatory technical checks; a designated approver makes the separate
Production deployment decision.

---

## 🔗 Related documentation

- [Continuous Delivery Guide](README_CONTINUOUS_DELIVERY.md) — publication,
  candidate manifest, Staging deployment and runtime checks.
- [CI Architecture](README_CI_ARCHITECTURE.md) — PR validation and GitHub Actions.
- [Docker Infrastructure](README_DOCKER_INFRASTRUCTURE.md) — images,
  environment ownership and Compose lifecycle.
- [Git Workflow Handbook](README_GIT_WORKFLOW_HANDBOOK.md) — branching and PRs.
- [Staging validation unit tests](../../tests/shared/unit_tests/staging/test_staging_validation.py) —
  runtime safety and failure-handling coverage.
