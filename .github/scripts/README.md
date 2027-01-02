# GitHub automation

Start with the [workflow](../workflows/) to see when a job runs and what
permissions it receives. Use the table to find the script that decides the
outcome. Keep reusable GitHub steps in [actions](../actions/). Place tools
that also serve local operations in the [project scripts](../../scripts/README.md).

| Job or task | Implementation | What to check |
|---|---|---|
| Static checks | [ci_static_checks](ci/ci_static_checks.py) | Runs the repository hooks with clean-checkout flags. Hooks can reformat files. |
| Ownership | [generate_codeowners](ci/generate_codeowners.py) | Generates [CODEOWNERS](../CODEOWNERS) from [entity metadata](../../EcommerceAPI/src/metadata/entity_metadata.py). |
| Suite and manual selection | [generate_matrix](ci/generate_matrix.py) | Returns the registered entities or a single requested entry. |
| PR impact | [pr_impact](ci/pr_impact.py) | Uses the merge-base diff to select entities and decide whether application verification is required. |
| PR Quality Gate | [pr_quality_gate](ci/pr_quality_gate.py) | Checks selected jobs and the steps that actually ran using Actions job records. |
| Runner summary | [summarize_execution](ci/summarize_execution.py) | Combines pytest, JUnit and upload results into the job summary. |
| Hosted report publisher | [dashboard_publisher](ci/dashboard_publisher.py) and [rollout policy](ci/publisher-rollout.json) | Connect read-only preparation to the separate Pages writer. Manual runs default to preview. [Check activation and recovery](../../docs/ci/README_ALLURE.md#hosted-rollout-contract) before changing write permissions. The first successful publication fixes the run boundaries. |
| QA reporting monitor | [Read Actions and Pages](ci/reporting_monitor.py) and [manage opt-in issues](ci/reporting_issues.py) | Keep GitHub I/O here and [health decisions](../../scripts/reporting/verification/report_health.py) in the reporting package. Follow the [operational runbook](../../docs/ci/README_ALLURE.md#operational-monitor) before enabling writes. |
| Public candidate review | [public_image](release/public_image.py) | Checks image contents and labels before a public upload. |
| Publish candidate | [publish_candidate](release/publish_candidate.py) | Verifies registry visibility and records the published digest and candidate identity. |
| Consume candidate | [validate_candidate](release/validate_candidate.py) | Checks the manifest against the current workflow run and verifies the pulled image before Staging starts. |

## Check a change locally

From the checkout root with the project environment active, inspect the
matrix and check ownership without writing files.

```bash
python .github/scripts/ci/generate_matrix.py --entity customers
python .github/scripts/ci/generate_codeowners.py
python -m pytest tests/shared/unit_tests/ci tests/shared/unit_tests/release -q
```

After an approved ownership change, run the generator with `--write` and
review the diff. Follow the [ownership guide](../../docs/framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md)
for the registry and reviewer rules.

Use offline tests for publication and gate behavior. Running the live
publisher requires a verified candidate and registry access. The Docker Hub
[infrastructure helper](../../scripts/infrastructure/README.md#prepare-docker-images)
prepares build inputs and local rehearsal images. It does not publish candidates.

## When moving a command

Update the calling workflow and its tests in the same change. The manual
workflow runs [a specific test file](../../tests/shared/unit_tests/ci/test_manual_entity_selection.py).
The [reusable runner](../workflows/reusable-test-runner.yml) checks the summary
file's existence before invoking it. After a successful hosted test run, open
the job summary and look for the owning team, pytest result, reported counts
and artifact section. A short “Detailed reporting unavailable” message means
the fallback ran even if the job is green.

Keep application delivery separate from report publication. See the
[CI guide](../../docs/ci/README_CI_ARCHITECTURE.md), [delivery guide](../../docs/ci/README_CONTINUOUS_DELIVERY.md)
and [reporting guide](../../scripts/reporting/README.md) for the full flows.
