# Reporting after a test run

This package holds reporting code shared by the CI publisher, local
rehearsals and controlled publication. The [root scripts guide](../README.md) covers the release
worker that produces the archives. The [Allure guide](../../docs/ci/README_ALLURE.md)
owns operating instructions, retention, history rules and recovery.

## Find the right module

| Package | Responsibility |
|---|---|
| `verification/` | [Verify the three Staging ZIPs](verification/verify_staging_artifacts.py) against the run record, checksums and individual case outcomes. [Report health](verification/report_health.py) evaluates deadlines, job outcomes and publication identity for the [operational monitor](../../docs/ci/README_ALLURE.md#operational-monitor). |
| `allure/` | [Read CI results and render reports](allure/allure_results.py). [Staging history rules](allure/staging_history.py) govern ordering, retries and restored state. The [builder](allure/build_staging_history.py) applies those rules and replaces a validated report. |
| `publisher/` | [Select CI attempts](publisher/source_attempts.py) and [publish CI reports](publisher/publish_reports.py). For the combined site, [check source runs](publisher/publisher_sources.py), [assemble the site](publisher/publisher_site.py) and [validate receipts](publisher/publication_receipts.py). A receipt records which source attempt produced the files and their hashes. |
| `portal/` | [Generate the QA index](portal/generate_portal.py) using the [adjacent stylesheet](portal/style.css) and the entity registry. The [Staging card](portal/staging_release.py) reads verified release state and keeps incomplete attempts separate from complete results. |
| `preview/` | Rehearse a [single Staging source](preview/preview_staging_source.py) or a [combined site](preview/preview_publisher_site.py) locally. The [hosted preview](preview/hosted_publisher.py) checks the source inventory, Pages revision and changed paths around the same batch engine. |

Keep GitHub job inputs, summaries and exit handling in the
[Actions command](../../.github/scripts/ci/dashboard_publisher.py). The
[GitHub reader](publisher/github_sources.py) supplies source data to the
publisher. The [CI migration check](publisher/ci_migration.py) imports
existing records and rebuilds overlapping CI reports for comparison.
The [Pages writer](publisher/pages_writer.py) checks the transferred site against
a fresh base, rechecks upload metadata and makes one fast-forward push.
The [transaction tests](../../tests/shared/unit_tests/reporting/test_pages_writer.py)
use local Git remotes to exercise conflicts without changing Pages.
The [rollout policy](../../.github/scripts/ci/publisher-rollout.json) controls
automatic writes and the first eligible run per producer. The
[workflow tests](../../tests/shared/unit_tests/reporting/test_hosted_publisher.py)
exercise the actual policy through preparation and writer validation.
See the [hosted runbook](../../docs/ci/README_ALLURE.md#hosted-rollout-contract)
to verify the first publication or pause writes.

```mermaid
flowchart LR
    Hosted[Read-only preparation] --> Pub[CI publisher]
    Pub --> Render[Shared Allure renderer]
    Pub --> Portal[QA index and CSS]
    Local[Local preview] --> Check[Verify Staging evidence]
    Hosted --> Check
    Hosted --> Compare[Compare existing CI reports]
    Compare --> Site
    Check --> Build[Isolated Staging history]
    Build --> Render
    Build --> Site[Check site and receipts]
    Base[Private Pages snapshot] --> Site
    Pub --> Site
    Site --> Zip[Generated site ZIP]
    Zip -->|When enabled| Write[Recheck against Pages and push one commit]
```

The [current workflow](../../.github/workflows/dashboard-publisher.yml) prepares
CI and Staging reports together. The [combined preview](../../docs/ci/README_ALLURE.md#rehearse-the-combined-site)
keeps Staging under `staging/release/`. A local preview never marks a hosted run as published.

## Commands

Use `-m` from the repository root. CI and local callers use the same modules.

| Task | Command |
|---|---|
| Verify evidence | `python -m scripts.reporting.verification.verify_staging_artifacts` |
| Build local history | `python -m scripts.reporting.allure.build_staging_history` |
| Preview a site | `python -m scripts.reporting.preview.preview_publisher_site` |
| Preview a Staging source | `python -m scripts.reporting.preview.preview_staging_source` |
| Publish CI reports | `python -m scripts.reporting.publisher.publish_reports` |
| Generate the index | `python -m scripts.reporting.portal.generate_portal` |

For example, import `from scripts.reporting.publisher import publisher_site`.

## Verify the layout

From the repository root, with the project virtual environment active, run

```bash
python -m scripts.reporting.publisher.publish_reports --help
python -m scripts.reporting.preview.preview_publisher_site --help
python -m pytest -p no:EcommerceAPI.plugins.allure_autogen -o addopts= tests/shared/unit_tests/reporting -m "unit and pr" -q -rs
```

Both help commands should list their options and exit successfully.
The [command tests](../../tests/shared/unit_tests/reporting/test_reporting_layout.py)
start fresh interpreters and check valid, incomplete and corrupt inputs.
The other tests cover source selection, receipt integrity, isolation and history.
[Shared fixtures](../../tests/shared/unit_tests/reporting/conftest.py) build synthetic
inputs in temporary directories. Cases that use the real Allure CLI require
the [pinned version](../../docs/ci/README_ALLURE.md#open-the-report).
See the [QA checklist](../../docs/ci/README_QA_RELEASE_ASSESSMENT.md#reporting-layout-acceptance)
for the scope of this change.
