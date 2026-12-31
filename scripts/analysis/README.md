# Offline analysis

Use these commands to compare test coverage or check evidence saved by
earlier Staging runs. Both work offline with the project's development
dependencies. Run them from the repository root with the virtual environment
active. They do not start a shop, run business tests or publish a report.

## Compare CI and Staging coverage

```bash
python -m scripts.analysis.compare_selection
python -m scripts.analysis.compare_selection --details
```

[Selection comparison](compare_selection.py) reads the workflow definitions
under `.github/workflows/` and collects `tests/` for Chromium, Firefox and
WebKit. Both paths are relative to the working directory. Run the command
in its own process because it configures pytest for isolated collection.

Read **Unique API** before investigating differences between suites. A test
can belong to both Smoke and Integration in CI. Staging assigns it once.
For example, 15 cases in the Integration **Only CI** column can all be covered
by Staging Smoke. Use `--details` to see the file and test names. Parameter
values stay out of the output. The [delivery guide](../../docs/ci/README_CONTINUOUS_DELIVERY.md#reproduce-the-comparison)
explains the selection policy and the smaller Staging UI suite.

## Compare Staging rehearsals

Use three separate saved evidence files for the same candidate. A is the
baseline. B and C each have their own checked export directory containing
`safe-status.json`. Supply the directory above the results for each export.

```bash
python -m scripts.analysis.compare_staging_rehearsals reports/A/staging.json reports/B/staging.json reports/B-allure reports/C/staging.json reports/C-allure
```

Replace those example paths with your saved inputs. Relative paths resolve
from the working directory. [Rehearsal comparison](compare_staging_rehearsals.py)
checks equivalent passing evidence, complete approvals and stable Allure
history IDs. Success prints the number of matching IDs. See the [Allure
guide](../../docs/ci/README_ALLURE.md) for the rehearsal procedure.

## Interpret the exit code

| Code | Selection | Rehearsals |
|---|---|---|
| 0 | Mandatory coverage checks passed. | Evidence and history IDs matched. |
| 1 | Review missing cases, required scopes and unstable parameter IDs. | Check the input order, distinct paths, evidence, approval and IDs locally. |
| 2 | Check arguments, working directory, workflow definitions and pytest collection. | Check that all five positional arguments are present and in the expected format. |

## Maintain the commands

Add offline comparisons here and put their [unit tests](../../tests/shared/unit_tests/analysis/)
in the matching analysis directory. Import and patch the implementation,
for example `from scripts.analysis import compare_selection`. Keep release
execution with Staging and report generation in [reporting](../reporting/README.md).

The original commands `python -m scripts.compare_selection` and
`python -m scripts.compare_staging_rehearsals` still work. The original
file paths under `scripts/` also support direct Python execution. Those
files only forward commands. Use the package paths above for new callers.
