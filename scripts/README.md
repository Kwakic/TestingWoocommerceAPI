# Project scripts

Start here when deciding where a change belongs. Run Python modules from the
repository root with the project virtual environment active.

| Task | Where to work |
|---|---|
| Check downloaded evidence, build Allure history or assemble a site | [Reporting packages and commands](reporting/README.md) |
| Deploy, validate, collect release evidence and check uploads | [Staging modules](staging/README.md) |
| Compare coverage or release rehearsals | [Offline analysis commands](analysis/README.md) |
| Prepare Docker images, manage stacks, bootstrap WordPress, update credentials or recover URLs | [Infrastructure scripts](infrastructure/README.md) |
| Seed baseline products, featured images and UI customers | [Test-data provisioning](data/README.md) |
| Verify the packaged application or change its disposable stack | [Application readiness](infrastructure/verify_application.py) |
| Change GitHub job selection or required checks | [CI architecture](../docs/ci/README_CI_ARCHITECTURE.md) and the [GitHub scripts guide](../.github/scripts/README.md) |

## How commands are organized

Keep one implementation in the directory that owns the work. Run Python
commands as `python -m scripts.<area>.<module>` from the repository root.
Call Bash scripts by their full repository path. The old top-level commands
and GitHub portal forwarding files have been removed. Update any external
shortcuts or scheduled tasks that called them.

| Task | Command from the repository root |
|---|---|
| Inspect packaged image verification | `python -m scripts.infrastructure.verify_application --help` |
| Inspect temporary deployment options | `python -m scripts.staging.deploy --help` |
| Compare selection without starting a shop | `python -m scripts.analysis.compare_selection --details` |
| Compare release evidence | `python -m scripts.analysis.compare_staging_rehearsals --help` |
| Inspect the CI publisher | `python -m scripts.reporting.publisher.publish_reports --help` |

Use Make for ordinary stack operations so ownership checks and cleanup
stay in effect. The [infrastructure scripts](infrastructure/README.md) manage
the environment. The [seeders](data/README.md) provide shared baseline data.
Keep per-test resources with the [test-data framework](../docs/development/README_TEST_DATA_ARCHITECTURE.md).

The [Staging package](staging/README.md) owns live validation and prepares
release evidence. After upload, [reporting](reporting/README.md) verifies
the archives and builds reports. Keep offline comparisons in [analysis](analysis/README.md).

## Find the matching offline checks

The [shared unit test guide](../tests/shared/unit_tests/README.md) groups checks
by the behavior they protect. For example, `compare_selection.py` compares
workflow and release coverage, so its tests live in `analysis/`. The
`staging/` tests cover evidence production and the `reporting/` tests
cover downloaded artifacts and site generation.
