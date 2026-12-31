# Shared unit tests

Use this suite for framework behavior that can be checked without a live
shop, database or external service. Some tests use loopback HTTP, Git, Bash,
OpenSSL or a local Allure CLI. See the [project map](../../../docs/project-structure/README_project_navigation.md)
for the repository layout and the [marker policy](../../README.md#pytest-marker-policy)
for PR selection.

## Where to add a test

Choose the component whose behavior would need fixing if the assertion failed.

| Directory | What belongs here |
|---|---|
| [clients](clients/) | Public API client behavior, such as whether a request may be retried. |
| [transports](transports/) | HTTPX, sync and async senders, signing, network settings and transport errors. |
| [configuration](configuration/) | Environment profiles, configuration precedence and credential destinations. |
| [execution](execution/) | Checkout locks, metadata and summaries produced by a test execution. |
| [ci](ci/) | Manual selection, PR impact analysis, workflow commands, required checks and ownership policy. |
| [analysis](analysis/) | [Offline comparisons](../../../scripts/analysis/README.md), browser and parameter identity, command arguments and exit codes. |
| [infrastructure](infrastructure/) | [Stack and readiness commands](../../../scripts/infrastructure/README.md), isolated startup and teardown, credential handling, stack protection, URL recovery, QA runner packaging and Docker Hub behavior. |
| [release](release/) | Application packaging, candidate publication and workflow requirements for readiness. |
| [staging](staging/) | Candidate consumption, deployment, validation, teardown and production of approved evidence. |
| [reporting](reporting/) | Verification of downloaded evidence, Allure history, previews and the published site. |
| [test_data_infrastructure](test_data_infrastructure/) | Baseline seeding, factories, resource ownership and cleanup. |
| [fixtures](fixtures/) | Static, sanitized inputs such as [the run 11 metadata snapshot](fixtures/staging-source-11.json). |

Keep new CI policy tests in `ci/`. The [manual workflow](../../../.github/workflows/manual-entity-tests.yml)
runs [manual entity selection](ci/test_manual_entity_selection.py) by its exact
path before building a matrix. Update both together if that path changes.
See the [GitHub scripts guide](../../../.github/scripts/README.md) for the corresponding commands.

## Add a case

1. Reuse an existing module for the component or add a descriptive `test_*.py`
   file in its directory. Keep business tests in their existing domain suites.
2. Apply `shared` and `unit`. Add `pr` when the case belongs in the mandatory
   fast checks. A folder name alone does not select a test for a PR.
3. Keep test data isolated with `tmp_path` and `monkeypatch`. Put reusable
   helpers in a sibling module, like the [HTTP peer](transports/helpers.py).
   Scope shared pytest fixtures to the smallest relevant `conftest.py`, as
   in [reporting](reporting/conftest.py).
4. For repository files, import [ROOT](paths.py). It finds `pytest.ini`
   above the helper, so changing the working directory or test depth is safe.
5. For analysis tests, patch the implementation in `scripts.analysis`.
   Exercise module commands in a fresh process, as in the
   [entry point tests](analysis/test_analysis_entrypoints.py).

```python
from tests.shared.unit_tests.paths import ROOT

workflow = ROOT / ".github/workflows/pr-validation.yml"
```

## Check a change

For [baseline data](../../../scripts/data/README.md), test Bash and CI
behavior in [test_data_entrypoints.py](test_data_infrastructure/test_data_entrypoints.py).
Add product and media scenarios in [test_seed_products.py](test_data_infrastructure/test_seed_products.py)
and account scenarios in [test_seed_users.py](test_data_infrastructure/test_seed_users.py).
Use [the simulated Docker helper](test_data_infrastructure/seeding.py) with
synthetic values only. It records WP-CLI arguments in a temporary directory.

For application readiness, put command arguments checks in
[test_readiness_entrypoints.py](infrastructure/test_readiness_entrypoints.py)
and Docker lifecycle cases in [test_application_readiness.py](infrastructure/test_application_readiness.py).
Test the digest handoff and evidence callback in
[test_staging_deployment.py](staging/test_staging_deployment.py).
Patch the name the caller uses. For example, patch `scripts.staging.deploy.packaged_store`
for deployment tests because Staging imports that function directly.

For Bash changes, use [the shell helpers](infrastructure/shell.py) to mirror
the implementation in a temporary checkout. Use synthetic credentials and stand-ins for external
commands. Never point a unit test at a developer's stack or credential files.

The [QA packaging tests](infrastructure/test_qa_runner_packaging.py) check
the runner recipe and exclusions without a Docker daemon. If you add an
import or open a repository file from a test, also [verify the built image
without a host mount](../../../docs/ci/README_DOCKER_INFRASTRUCTURE.md#verify-the-qa-runner-without-a-stack).
Collection catches missing imports. Execution catches missing files read
inside a fixture or test.

From the repository root with the project environment active, choose the
smallest command that covers your change.

```bash
# One component
python -m pytest tests/shared/unit_tests/transports -q

# All shared unit tests, including cases outside the PR selection
python -m pytest tests/shared/unit_tests -m unit -q -rs

# The two independent shared fast checks on a PR
python -m pytest tests/shared -m "unit and pr" -q -rs
python -m pytest tests/shared -m "preflight and pr" -q -rs
```

When moving tests, capture `--collect-only -q` before and after the move.
Compare each full pytest ID, including the class, function and parameter
suffix, using only the explicit old-to-new file mapping. Check the full
unit and PR selections separately. A matching count can hide a lost case
and a duplicate. Run changed modules independently to catch import-order
or fixture dependencies.
