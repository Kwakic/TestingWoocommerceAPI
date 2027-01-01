# Temporary Staging

Start with [deploy.py](deploy.py) to follow one candidate from a previously
pulled GHCR digest to teardown. This package runs the release checks and
prepares evidence. [Reporting](../reporting/README.md) consumes evidence
after upload. The two stages share the validation rules for approved results.

```mermaid
flowchart TD
    Deploy[deploy] --> Store[Infrastructure packaged_store]
    Store --> Probe[validation runs the runtime probe]
    Probe --> Suites[Smoke, Contract and Integration]
    Suites --> UI[Selected Chromium journeys]
    UI --> Close[Close disposable shop]
    Close --> Evidence[Save mandatory evidence]
    Evidence --> Optional[Optional private Allure export]
    Optional --> Approval[Separate workflow step rechecks approval]
```

The diagram shows the successful path. An error after startup still triggers
teardown. If evidence was requested, the parent saves the recorded outcomes
even on failure. Optional reporting cannot turn a failed release green.

| Change | Module |
|---|---|
| Command arguments, digest guard, bootstrap and authentication | [deploy](deploy.py) using [packaged_store](../infrastructure/verify_application.py) |
| Environment allowlist, timeouts, child processes and completion checks | [validation](validation.py) |
| Read-only database, REST, GraphQL and browser checks | [probe](probe.py), an explicit pytest target outside normal discovery |
| API assignment, serial pytest execution and case counts | [suites](suites.py) |
| Required Chromium journeys and browser isolation | [ui](ui.py) |
| Release JSON, Markdown and JUnit | [evidence](evidence.py) |
| Private observations, worker process and approval checksum | [reporting](reporting.py) |
| Checked Allure projection, history IDs and verification | [allure_export](allure_export.py) |
| Credential detection | [sanitization](sanitization.py) |
| Recheck workflow identity, approval and file hashes | [upload](upload.py) |

## Run from the repository root

Inspect the arguments without starting Docker, then run offline tests with
the project environment active.

```bash
python -m scripts.staging.deploy --help
python -m scripts.staging.sanitization --help
python -m pytest tests/shared/unit_tests/staging -q
```

For a live rehearsal, follow the [delivery guide](../../docs/ci/README_CONTINUOUS_DELIVERY.md)
to verify and pull the candidate and pinned helper images first. The example
below requires Bash, a verified digest in `IMAGE` and a new output directory.

```bash
python -m scripts.staging.deploy "${IMAGE:?Load the verified candidate first}" \
  --release --evidence-dir reports/staging-run/evidence \
  --allure-export-dir reports/staging-run/export
```

Read `evidence/staging.json` for the release result and teardown status.
An export has its own approval in `export/safe-status.json`. Follow the
[Allure guide](../../docs/ci/README_ALLURE.md) before sharing any output.
Keep approval files private. The workflow invokes `scripts.staging.upload`
with its own step outputs. Running that module without them rejects the export.

Keep the package initializer free of runtime imports. Offline verification
must be able to read evidence without starting Docker, pytest or a browser.
Use `allure_export.py` to avoid shadowing the installed `allure` library.
For Allure team and criticality labels, import `reporting_labels` directly
from the [entity registry](../../EcommerceAPI/src/metadata/entity_metadata.py).
The hosted verifier reconstructs each result without loading pytest plugins.
