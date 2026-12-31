# Project scripts

Start here when deciding where a change belongs. Run Python modules from the
repository root with the project virtual environment active.

| Task | Where to work |
|---|---|
| Check downloaded evidence, build Allure history or assemble a site | [Reporting packages and commands](reporting/README.md) |
| Deploy, validate and clean up temporary Staging | [Staging runner](staging.py), [validation](staging_validation.py), `staging_api.py`, `staging_ui.py` and `staging_probe.py` |
| Record evidence and approve a release export | [Evidence](staging_evidence.py), [reporting worker](staging_reporting.py), [exporter](staging_allure.py), [credential check](check_allure_sanitization.py) and [upload checks](staging_upload.py) |
| Compare coverage or release rehearsals | [Offline analysis commands](analysis/README.md) |
| Manage stacks, bootstrap WordPress, update credentials or recover URLs | [Infrastructure scripts](infrastructure/README.md) |
| Seed baseline products, featured images and UI customers | [Test-data provisioning](data/README.md) |
| Verify the packaged application or change its disposable stack | [Application readiness](infrastructure/verify_application.py) |
| Change GitHub job selection or required checks | [CI architecture](../docs/ci/README_CI_ARCHITECTURE.md) and `.github/scripts/` |

## Where to change a stack

Edit the Bash implementations in [infrastructure/](infrastructure/). The five
original shell paths remain launchers for Make, CI and existing commands.
Use Make from the checkout root so ownership checks and cleanup stay in effect.

For a packaged image, use `python -m scripts.infrastructure.verify_application --help`.
The [original command](verify_application.py) forwards PR and delivery calls.
[Staging](staging.py) imports the shared lifecycle directly. See the
[readiness guide](infrastructure/README.md#packaged-application-readiness)
before changing how a temporary shop starts or shuts down.

## Where to change shared test data

Edit [product seeding](data/seed_test_products.sh) or [customer seeding](data/seed_test_users.sh)
in `data/`. Make and CI still call the original launchers. Keep the provisioning
of individual test resources with the [existing test-data framework](../docs/development/README_TEST_DATA_ARCHITECTURE.md).

## Where to change a comparison

Put offline comparisons in [analysis/](analysis/). Use
`python -m scripts.analysis.compare_selection` for coverage and
`python -m scripts.analysis.compare_staging_rehearsals` for saved evidence.
The two root `compare_*.py` launchers preserve existing commands. Import
the modules in `scripts.analysis` when calling or testing the implementation.

## Why some reporting files stay here

The Staging worker creates results while the temporary deployment exists.
Changing its imports can affect a release before any archive reaches the
publisher. Keep this path together until a separate Staging rehearsal can
verify deployment, evidence and teardown. See the [delivery guide](../docs/ci/README_CONTINUOUS_DELIVERY.md).

After upload, the [reporting code](reporting/README.md) checks those results
and builds reports. Put new post-run logic in the matching package.
Four older `python -m scripts.…` commands remain as small launchers for
existing runbooks. The hosted CI command also keeps its original path under
`.github/portal/`. Edit the implementation in `reporting/` when changing behavior.

## Find the matching offline checks

The [shared unit test guide](../tests/shared/unit_tests/README.md) groups checks
by the behavior they protect. For example, `compare_selection.py` compares
workflow and release coverage, so its tests live in `analysis/`. The
`staging/` tests cover evidence production and the `reporting/` tests
cover downloaded artifacts and site generation.

When moving Staging scripts, check direct file execution as well as package
imports. Keep the name
`allure_export.py` for the planned Staging exporter move to avoid shadowing
the installed `allure` library. The current exporter is still `staging_allure.py`.
