# Reporting after a test run

This package holds the reporting code shared by the CI publisher and local
Staging rehearsals. The [root scripts guide](../README.md) covers the release
worker that produces the archives. The [Allure guide](../../docs/ci/README_ALLURE.md)
owns operating instructions, retention, history rules and recovery.

## Find the right module

| Package | Responsibility |
|---|---|
| `verification/` | [Verify the three Staging ZIPs](verification/verify_staging_artifacts.py) against the run record, checksums and individual case outcomes. |
| `allure/` | [Read CI results and render reports](allure/allure_results.py). [Staging history rules](allure/staging_history.py) govern ordering, retries and restored state. The [builder](allure/build_staging_history.py) applies those rules and replaces a validated report. |
| `publisher/` | [Select CI attempts](publisher/source_attempts.py) and [publish CI reports](publisher/publish_reports.py). For the combined preview, [check source runs](publisher/publisher_sources.py), [assemble the site](publisher/publisher_site.py) and [validate receipts](publisher/publication_receipts.py). A receipt records which source attempt produced the files and their hashes. |
| `portal/` | [Generate the QA index](portal/generate_portal.py) using the [adjacent stylesheet](portal/style.css) and the existing entity registry. |
| `preview/` | Rehearse a [single Staging source](preview/preview_staging_source.py) or a [combined site](preview/preview_publisher_site.py) locally. Neither command pushes a branch. |

```mermaid
flowchart LR
    CI[Existing CI workflow] --> Entry[.github/portal launcher]
    Entry --> Pub[CI publisher]
    Pub --> Render[Shared Allure renderer]
    Pub --> Portal[QA index and CSS]
    Local[Local preview] --> Check[Verify Staging evidence]
    Check --> Build[Isolated Staging history]
    Build --> Render
    Build --> Site[Check site and receipts]
    Base[Local Pages snapshot] --> Site
    Site --> Zip[Local preview ZIP]
```

The [current workflow](../../.github/workflows/dashboard-publisher.yml) publishes
CI reports. The [combined preview](../../docs/ci/README_ALLURE.md#rehearse-the-combined-site)
keeps Staging under `staging/release/`. A local preview never marks a hosted run as published.

## Command compatibility

The left column still works. Use the right column for new examples and import
the corresponding package module in Python. The launchers forward arguments
and exit codes. They do not re-export internal helper functions.

| Existing command | Implementation command |
|---|---|
| `python -m scripts.verify_staging_artifacts` | `python -m scripts.reporting.verification.verify_staging_artifacts` |
| `python -m scripts.build_staging_history` | `python -m scripts.reporting.allure.build_staging_history` |
| `python -m scripts.preview_staging_source` | `python -m scripts.reporting.preview.preview_staging_source` |
| `python -m scripts.preview_publisher_site` | `python -m scripts.reporting.preview.preview_publisher_site` |
| `python .github/portal/publish_reports.py` | `python -m scripts.reporting.publisher.publish_reports` |
| `python .github/portal/generate_portal.py` | `python -m scripts.reporting.portal.generate_portal` |

For example, import `from scripts.reporting.publisher import publisher_site`.
Only the direct file launchers locate the checkout on the Python import path.
Use `-m` for package commands so imports resolve from the repository root.

## Verify the layout

From the repository root, with the project virtual environment active, run

```bash
python .github/portal/publish_reports.py --help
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
