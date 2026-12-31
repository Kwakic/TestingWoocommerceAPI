# 🤖 GitHub Production Branch Protection & CI Quality Gates

A practical guide for configuring a GitHub repository so that the
default branch (`main`) is protected, pull requests are validated by CI,
and failed tests cannot be merged accidentally.

This guide is written for developers, QA engineers, SDETs, and juniors
who may already know similar concepts from GitLab, Bitbucket, Jenkins,
or another CI/CD platform but are new to GitHub Actions.

> **Project CI policy:** The target required CI check for this repository is
> **PR Quality Gate**, aggregating impact analysis, static checks, Unit, Preflight, Smoke, focused shared Contract and the
> curated Integration PR subset. The standalone Contract and UI workflows remain informational. If migrating
> from legacy required Smoke and Integration checks, retain them until the new gate
> has been verified. Examples below that name `Smoke Quality
> Gate` or `Integration Quality Gate` illustrate the general per-suite pattern;
> they are not this repository's target branch-protection policy unless a
> section explicitly says otherwise.

> **Enterprise governance target:** Require at least one independent approval,
> applicable code-owner approval, and the `PR Quality Gate` before merging to
> `main`. See Section 22 for the
> recommended baseline and stronger risk-based controls. Section 23 records
> the latest repository settings and explains the optional solo-maintainer
> alternative.

------------------------------------------------------------------------

## 1. 🎯 The Goal

A production-style repository should make this workflow difficult to
bypass accidentally:

``` text
Developer
   │
   │  create feature branch
   ▼
feature/my-change
   │
   │  push
   ▼
GitHub Pull Request → main
   ├── Impact + static ────┐
   ├── Unit ───────────────┤
   ├── Shared Contract ────┤
   ├── Preflight ──────────┤
   ├── Smoke ──────────────┼── PR Quality Gate
   └── Curated Integration┘          │
                                      ├── FAIL → Block PR
                                      └── PASS → CI requirement satisfied

The standalone Contract and UI workflows run separately as informational checks.
```

The important distinction is:

-   **CI workflow** = performs the tests.
-   **Quality Gate** = gives GitHub one stable result representing a test
    suite or the repository's required PR validation set.
-   **Required status check** = tells GitHub that the Quality Gate must
    pass before `main` can be merged.

These are three different concepts.

------------------------------------------------------------------------

# 2. 🆚 GitHub Terminology vs Other CI Platforms

If you already know GitLab, Bitbucket, or Jenkins, the concepts are
familiar even though the names differ.

| Concept | GitHub | GitLab | Jenkins / Bitbucket equivalent |
|---|---|---|---|
| CI pipeline definition | GitHub Actions workflow | `.gitlab-ci.yml` pipeline | Jenkinsfile / Bitbucket Pipelines |
| CI execution unit | Job | Job | Stage / step |
| CI configuration | `.github/workflows/*.yml` | `.gitlab-ci.yml` | Jenkinsfile / `bitbucket-pipelines.yml` |
| Pull request | Pull Request | Merge Request | PR / Pull Request |
| Protected default branch | Branch protection / Ruleset | Protected branch | Branch permissions |
| CI result used to block merge | Required status check | Required pipeline/check | Build status / merge check |
| Quality Gate | A job such as `Suite Quality Gate` | Job/check used as gate | Quality gate / build gate |
| Matrix execution | Matrix strategy | Parallel/matrix-style jobs | Parallel stages |
| Scheduled CI | `schedule` | `schedule` | Jenkins cron |
| Manual CI | `workflow_dispatch` | Manual job/pipeline | Build manually |
| Reusable CI | Reusable workflow | Includes/templates | Shared libraries |

The underlying principle is the same:

> **Code should not enter the protected branch until the repository's
> required quality conditions are satisfied.**

------------------------------------------------------------------------

# 3.🛡️️ GitHub's Two Protection Mechanisms

GitHub currently provides two related approaches:

1.  **Branch protection rules**
2.  **Repository rulesets**

For a new production repository, **Rulesets are the preferred modern
approach** because they can be layered and have explicit Active/Disabled
enforcement states.

Classic branch protection rules are still valid and widely used. This
project currently uses that interface, so the settings below describe it
first.

* GitHub documentation: - Branch protection:
https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches -

* Rulesets:
https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets

------------------------------------------------------------------------

# 4. ⚔️ Protect `main`

Navigate to:

``` text
Repository
  → Settings
  → Branches
  → Branch protection rules
```

or, for the newer approach:

``` text
Repository
  → Settings
  → Rules
  → Rulesets
```

Target:

``` text
main
```

The default branch should normally be protected.

------------------------------------------------------------------------

# 5. ⭐ Recommended Production Settings

The following is a good baseline for a professional repository.

## 5.1 Require a pull request before merging

### Recommended: YES

``` text
[x] Require a pull request before merging
```

This prevents normal direct changes from entering `main`.

The normal flow becomes:

``` text
feature/my-change
       │
       ▼
      PR
       │
       ▼
     main
```

This is one of the most important protections.

### Why?

Without it, someone can accidentally do:

``` bash
git switch main
git commit
git push origin main
```

and bypass the normal review/CI workflow.

------------------------------------------------------------------------

# 6. 🔎 Pull Request Reviews

## I. Require approvals

### Production team: YES

A common starting point is:

``` text
[x] Require approvals
Required approvals: 1
```

This means the PR needs at least one approving review from an eligible person other than its author before merging (unless a configured bypass applies). A reviewer with write access can satisfy the count without being a code owner, unless the separate code-owner requirement below is enabled.

A review request, a comment and an approving review are different things. Required approvals block merging, not opening the PR.

### Solo portfolio repository

If you are the only person maintaining the repository, requiring one
approval can create an artificial deadlock:

``` text
You open PR
   ↓
CI passes
   ↓
GitHub says: "1 approval required"
   ↓
Nobody else exists to approve it
```

For a personal portfolio project, it is reasonable to leave this
disabled.

For a mature multi-team repository, require at least one approval by default, together with the applicable code-owner approval. A selective code-owner-only policy is an alternative where the organization deliberately accepts unowned changes without a general human review (see Section III).

------------------------------------------------------------------------

## II. Dismiss stale approvals

### Recommended: YES for team repositories

``` text
[x] Dismiss stale pull request approvals when new commits are pushed
```

Why?

Suppose:

``` text
Developer pushes code
        ↓
Reviewer approves
        ↓
Developer pushes another commit
        ↓
The code has changed
```

The old approval should generally not be treated as approval of the new
code.

------------------------------------------------------------------------

## III. Require review from Code Owners

### Recommended: YES for a multi-team repository with enforceable ownership

The `CODEOWNERS` file assigns review responsibility to individuals or teams. GitHub automatically requests reviews for covered changes in ready PRs, using the file from the PR's base branch. It does not make approval mandatory by itself. Email notifications depend on the reviewer's notification preferences.

**Require approvals** controls the number of approvals. **Require review from Code Owners** adds a requirement for approval from an applicable owner. These settings complement CODEOWNERS; neither replaces it.

Example: a PR changes Customers tests owned by the Commerce team. Assume one required approval where enabled, a passing `PR Quality Gate`, and no other blockers or bypasses.

| Require approvals | Require review from Code Owners | Customers PR (owned files) | PR changing only unowned files | Recommended usage |
|---|---|---|---|---|
| No (0) | No | No mandatory approval | No mandatory approval | Solo-maintainer exception or prototype |
| Yes (1) | No | Any eligible reviewer | Any eligible reviewer | Team without mandatory domain ownership |
| No (0) | Yes | Applicable code owner | No mandatory approval | Selective path-based review policy |
| **Yes (1+)** | **Yes** | Applicable code owner; general count must also be met | Required number of eligible reviewers | **Recommended enterprise baseline** |

**🔥Choose the fourth row for this framework's enterprise target.** The other rows explain valid alternatives, not equally recommended policies.

An applicable owner's approval counts toward the general approval count. With a minimum of one, a single eligible code-owner approval can satisfy both requirements. Owners listed on the same matching rule are alternatives; changes across differently owned areas must satisfy all applicable ownership requirements.

### Code-owner-only approval (selective policy)

It is valid to set **Require approvals = No (0)** and **Require review from Code Owners = Yes**. This requires specialist approval for covered files without imposing a general review count on unowned files. In classic branch protection, leave the general approval checkbox off while enabling code-owner review; in a ruleset, keep the pull request rule enabled, set the required approval count to `0`, and enable code-owner review. The separate [GitHub rules API](https://docs.github.com/en/rest/repos/rules) fields `required_approving_review_count` and `require_code_owner_review` represent these two controls.

For example, a company could assign owners only to `/tests/customers/`, `/tests/orders/` and `/.github/`. A change limited to an unowned `README.md` would not require approval under this policy. This assumes no other review rule (including latest-push approval), blocking review or merge requirement applies, and CI still passes.

**Important for this framework:** the generated CODEOWNERS starts with `* @Kwakic`. In an enterprise mapping, that catch-all would typically point to the QA platform team. Every file is therefore covered by an owner unless explicitly excluded by a later rule. With this full-coverage model, code-owner-only approval still requires human approval for every PR. Do not mistake disabling the general approval count for disabling all reviews.

---

### What does this mean in practice?

Suppose a developer modifies Customers tests in a multi-team organization.

The repository has the following branch protection settings:

- **Require approvals:** YES (1 approval)
- **Require review from Code Owners:** YES
- **Require status checks to pass:** YES
- **Required status check:** PR Quality Gate

The Commerce team is the designated code owner for Customers.

| Commerce team approves | Unrelated team approves | CI passes | Merge permitted |
|---|---|---|---|
| No | No | Yes | ❌ No |
| No | Yes | Yes | ❌ No |
| Yes | No | Yes | ✅ Yes |
| Yes | Yes | Yes | ✅ Yes |
| Yes | Yes | No | ❌ No |
| Yes | No | No | ❌ No |
| No | Yes | No | ❌ No |
| No | No | No | ❌ No |

**Key principles:**

- **Require approvals:** Determines how many eligible reviewers must approve.
- **Require review from Code Owners:** Determines whose approval is mandatory.
- **PR Quality Gate:** Determines whether the required automated validation has passed.

A single approval from an eligible Commerce team member satisfies both
the general approval count and the code-owner approval requirement.

An approval from an unrelated team does not replace the required
code-owner approval.

Similarly, successful CI execution does not replace human approval,
and human approval does not override a failing PR Quality Gate.

> **Enterprise best practice:** Both human code review and automated
> quality validation must succeed before changes can enter the
> protected branch.

This example assumes that all other configured merge requirements
are satisfied and no bypass permissions are exercised.

---
### Recommended mature enterprise policy

For a shared, production-grade QA automation framework, use **at least one general approval plus required code-owner approval**, with full ownership coverage and a required `PR Quality Gate`. This is the recommended baseline, not a universal rule followed by every enterprise. The general minimum protects against ownership gaps; specialist review ensures the appropriate domain or platform team evaluates the change.

For example, if a developer changes Customers tests and only a Catalog reviewer approves, the owner requirement remains unsatisfied. If an eligible Commerce reviewer approves and CI passes, one approval can satisfy both review controls when the minimum is one. If the minimum is two, a second eligible approving reviewer is needed. For changes spanning multiple ownership areas, satisfy the applicable owner requirements as well.

**Higher-assurance policy:** Require two or more distinct eligible approvals when the repository's risk classification warrants it, alongside mandatory code-owner review. For sensitive changes (e.g. CI permissions, secrets handling, ownership rules or release automation), require separate security/platform approval where policy demands it. Simply raising the approval count does not ensure the second reviewer belongs to a particular team; enforce that responsibility separately.

As an external benchmark, the [OpenSSF Scorecard branch-protection rubric](https://github.com/ossf/scorecard/blob/main/docs/faq.md#branch-protection-how-to-setup-a-1010-branch-protection-on-github) includes two or more approvals and required code-owner review in its stronger protection tier, along with other controls. Its rubric is a security benchmark, not a universal enterprise requirement or a compliance certification.

Maintain multiple eligible reviewers per team to avoid a single-person dependency, protect CODEOWNERS and its generator/registry alongside CI configuration, and use centrally managed rulesets where available. Restrict routine bypasses; any emergency exception should be authorized, documented and audited. Reviewers must be independent of the PR author; revalidate changed code before merge. For high-volume repositories, consider a merge queue rather than weakening required CI.

For the framework's logical ownership model, path examples and review workflow, see [Code ownership and reviews](../framework/README_ENTITY_DISCOVER_ARCHITECTURE_GUIDE.md#code-ownership-and-reviews).

---

### Configure a multi-team repository

1. Give the actual domain and platform teams explicit **Write** access and make the teams visible. Map their verified GitHub handles to the logical teams in the framework registry and regenerate `.github/CODEOWNERS`. Include ownership for `.github/` to protect governance and CI changes.
2. Merge the CODEOWNERS file into the intended base branch. Check GitHub for invalid owners or patterns. Open a ready PR from another contributor to verify automatic review routing before enforcing owner approval.
3. In **Settings → Branches**, edit the classic branch protection rule for `main`. Alternatively, use **Settings → Rules → Rulesets** and edit an active branch ruleset targeting `main`.
4. Configure the following settings for the **recommended enterprise baseline**:

   ```text
   [x] Require a pull request before merging
       [x] Require approvals
           Required approvals: 1
       [x] Require review from Code Owners
       [x] Dismiss stale pull request approvals when new commits are pushed

   [x] Require status checks to pass before merging
       Required check: PR Quality Gate
   ```

   In a ruleset, set the required approval count to `1` (or more according to risk) and enable the code-owner option under the pull request rule. Review the bypass configuration separately. For the selective alternative, use count `0` with code-owner approval enabled. Do not enable an independent latest-push approval requirement if unowned PRs are intended to merge without a review.
5. Save the rule and verify it with a test PR. First confirm that a passing CI gate without the necessary approval does not allow a merge. Then obtain approval from an eligible code owner other than the author and confirm the requirements are satisfied. Also verify that an owner approval cannot replace a failing required CI check. Test an unrelated reviewer, a multi-domain change, and (if using selective reviews) a change limited to an unowned path.

### Optional solo-maintainer policy

A repository with only one eligible reviewer may deliberately choose not to
require human approvals while retaining CODEOWNERS and the required automated
`PR Quality Gate`. This is an alternative operating policy, not the current
configuration described in Section 23 and not the enterprise baseline.

A PR author cannot approve their own PR. With mandatory owner reviews enabled,
ensure that another eligible code owner is available for every affected area.

Official references: [GitHub CODEOWNERS](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners) · [Classic branch protection](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/managing-a-branch-protection-rule) · [Rulesets](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets)

------------------------------------------------------------------------

## IV. Require approval of the most recent reviewable push

### Recommended: YES for stronger team governance

This ensures the latest changes are reviewed by somebody other than the
person who pushed them.

For a solo portfolio project, this can again become unnecessarily
restrictive.

------------------------------------------------------------------------

# 7.📌 Required Status Checks

This is where CI becomes an actual merge gate.

Enable:

``` text
[x] Require status checks to pass before merging
```

GitHub then allows you to select individual status checks.

The key point is:

> **Do not select every individual test job.**

Instead, create stable **Quality Gate** jobs and make those required.

------------------------------------------------------------------------

# 8.💡 Why Quality Gates Are Useful

The following is a **generic per-suite example**. This repository's target
branch-protection policy uses the central `PR Quality Gate` described in
section 10.

Imagine Smoke uses a matrix:

``` text
Smoke Tests
├── Test • customers
├── Test • orders
├── Test • products
└── Test • coupons
```

If you make all four jobs required, your GitHub branch protection
becomes coupled to the current entity list.

Tomorrow you add:

``` text
Test • subscriptions
```

Now the protection configuration may need to change.

Instead, create:

``` text
Smoke Quality Gate
```

which depends on all Smoke test jobs.

Conceptually:

``` text
Smoke Tests
├── customers ──┐
├── orders ─────┤
├── products ───┤
└── coupons ────┤
                ▼
        Smoke Quality Gate
```

GitHub only needs to know about:

``` text
Smoke Quality Gate
```

This is a much more stable interface between your CI implementation and
your repository protection.

------------------------------------------------------------------------

# 9. ⛩️ The Quality Gate Pattern

A Quality Gate is simply a GitHub Actions job that aggregates the result
of another job or group of jobs.

Generic example only: this shows a gate for one suite, not this repository's
target PR check.

Example:

``` yaml
smoke-gate:

  name: Smoke Quality Gate

  needs:
    - test

  if: always()

  runs-on: ubuntu-latest

  steps:

    - name: Validate smoke results
      run: |
        if [ "${{ needs.test.result }}" != "success" ]; then
          echo "Smoke tests failed."
          exit 1
        fi

        echo "Smoke tests passed."
```

The important parts are:

### `needs`

``` yaml
needs:
  - test
```

The gate waits for the test job.

### `if: always()`

``` yaml
if: always()
```

This allows the gate itself to run even when the test job fails.

That is important because we want:

``` text
Tests fail
   ↓
Quality Gate runs
   ↓
Quality Gate fails
```

rather than:

``` text
Tests fail
   ↓
Quality Gate is skipped
```

A skipped gate is much less useful as a required status check.

------------------------------------------------------------------------

# 10.🎯 One Stable PR Quality Gate

A central PR workflow can run the mandatory suites and expose one stable
status check for branch protection:

``` text
Pull Request Validation
   ├── Impact + static ────┐
   ├── Unit ───────────────┤
   ├── Shared Contract ────┤
   ├── Preflight ──────────┤
   ├── Smoke matrix ───────┤
   ├── Shared Smoke ───────┼── PR Quality Gate (required after migration)
   └── Curated Integration┘

The standalone Contract and UI workflows remain informational.
```

The gate does not run tests itself. It checks that every mandatory test job
completed successfully. Test markers still determine which tests execute.
Unit and Preflight run independently so a Unit failure does not suppress
Preflight diagnostics. Allure reports run separately and do not affect the
gate result.

Keep `PR Quality Gate` as the required check. Its summary verifies each selected
entity's Smoke and curated Integration jobs. Documentation-only PRs can skip
both entity matrices once impact analysis confirms the selection. Static checks, Unit,
Preflight, Shared Smoke and focused shared Contract must still succeed. [PR change-impact selection](README_CI_ARCHITECTURE.md#pr-change-impact-selection)

### How the automated gate produces the required status

The `PR Quality Gate` job executes `.github/scripts/ci/pr_quality_gate.py`.
It compares mandatory dependency results (`needs`) and the current run's
GitHub Actions job records, verifying exact execution steps as well as job
conclusions. The selection is checked against the entity registry; only a
valid docs-only selection can skip the entity matrices.

The static lane executes `.github/scripts/ci/ci_static_checks.py`, which reuses
the local hook configuration with CI-specific flags. It is required even if
a developer skipped local hooks. Missing or failed mandatory checks fail the
gate. The script prints a Markdown expected/actual table to the job summary
and exits with 0 (PASS) or 1 (FAIL).

The script itself does not change branch protection or approve/merge PRs.
GitHub enforces the named required status check and any reviewer requirements
separately. For team governance, protect changes to workflow definitions,
CI scripts and hook configuration through appropriate code-owner review and
branch rules; the gate policy is code in the repository, not an independent
security boundary. See [the gate implementation and examples](README_CI_ARCHITECTURE.md#how-pr_quality_gatepy-works).

### Why Shared Smoke is a separate job

Shared Smoke is not a duplicate run of every entity's Smoke tests. It
collects framework-level tests from `tests/shared/` and runs them once.
The current example, `test_authentication_success.py`, discovers the
supported entities and verifies that authenticated collection GET requests
return HTTP 200 with a JSON list.

Entity Smoke and Shared Smoke therefore provide complementary coverage:
entity Smoke validates critical entity behavior; Shared Smoke validates a
common framework/application path across the discovered entities.

The Shared Smoke job is a direct input to `PR Quality Gate`, just like the
entity Smoke matrix. Allure report generation is separate and does not
determine whether the gate passes.

That gives you an important choice:

``` text
Workflow contains Quality Gate
              │
              ├── Required status check
              │       → blocks merge
              │
              └── Not required
                      → informational only
```

This is why it is useful to keep the Quality Gate in the workflow even
when you are still experimenting.

------------------------------------------------------------------------

# 11.🔥 Required Check Policy for This Project

The target pull-request policy is:

``` text
[x] Require status checks to pass before merging

Required:
    ✓ PR Quality Gate

Informational PR workflows:
    • Full shared Contract workflow
    • UI
```

The PR Quality Gate requires impact analysis, static checks, Unit, Preflight, Smoke, focused shared Contract and the curated Integration
subset. Local `pre-commit` checks provide fast developer feedback, but local
hooks can be bypassed and depend on the developer's environment. They are not a
replacement for CI validation.

The PR Quality Gate includes the curated, explicitly `pr`-marked integration
slice on pull requests. The full integration suite continues to run after
pushes to `main` and on manual runs, keeping broad API/database coverage while
limiting PR wait time.

The central workflow requires `contract and pr` from `tests/shared`. The broader `contract.yml` also runs on PRs, but its Contract Quality Gate is not
a required branch-protection check in the current policy.

The standalone Contract and UI workflows continue to run for diagnostics but are not included in the
required gate. The gate is a stable branch-protection interface; suite jobs
remain visible to show which validation failed.

# 12.⚠️ Important: Select the Job Name, Not the Workflow Name

This causes a lot of confusion for newcomers.

Suppose the workflow says:

``` yaml
name: Integration Tests
```

and the job says:

``` yaml
integration-gate:

  name: Integration Quality Gate
```

The following names illustrate a per-suite gate. For this repository, the
target required job is `PR Quality Gate` (see section 10).

GitHub may display:

``` text
Integration Tests / Integration Quality Gate
```

The important status check is the **job/check name**:

``` text
Integration Quality Gate
```

not the workflow title:

``` text
Integration Tests
```

For reusable workflows, GitHub may display a hierarchical name such as:

``` text
Integration Tests / Test • products
```

GitHub's status-check documentation describes the naming behavior for
normal and reusable workflow jobs.

**Best practice:**

Use stable, unique job names for checks that will become required.

------------------------------------------------------------------------

# 13.🌿 Require Branches to Be Up to Date

GitHub provides:

``` text
[x] Require branches to be up to date before merging
```

This is the stricter status-check mode.

Example:

``` text
main
 │
 ├── commit A
 └── commit B

feature branch
 └── based on A
```

Someone merges another PR:

``` text
main
 │
 ├── A
 ├── B
 └── C
```

Your feature branch is now behind `main`.

With the strict setting enabled, you may need to update your branch and
run CI again before merging.

### Production recommendation

``` text
[x] Require branches to be up to date before merging
```

This gives stronger confidence that the tested code includes the latest
`main`.

### Trade-off

It can cause more CI runs.

For a busy repository, teams may consider a merge queue or a less strict
configuration.

For a small QA/SDET portfolio project, the strict option is perfectly
reasonable.

------------------------------------------------------------------------

# 14.💬 Require Conversation Resolution

### Recommended: YES

``` text
[x] Require conversation resolution before merging
```

This means review conversations must be resolved before the PR can
merge.

Example:

``` text
Reviewer:
"This test should use the shared fixture."

Developer:
"Fixed."

→ conversation resolved
```

It prevents review comments from silently remaining unresolved.

------------------------------------------------------------------------

# 15. ✍️ Signed Commits

``` text
[ ] Require signed commits
```

### Recommendation for a small project

Optional.

Signed commits are valuable in security-sensitive or highly governed
environments, but they introduce additional setup for contributors.

Consider enabling them when the project requires strong commit
provenance.

------------------------------------------------------------------------

# 16. 📜 Linear History

``` text
[ ] Require linear history
```

This is a style and history-management decision.

If your repository consistently uses:

``` text
Squash and merge
```

you may not need this protection.

For many application repositories, a clean history is useful, but this
should not be enabled simply because it sounds "more professional."

Choose a merge strategy first, then decide whether linear history is
needed.

------------------------------------------------------------------------

# 17. 💪 Force Pushes

### Production recommendation: NO

Do not enable:

``` text
[ ] Allow force pushes
```

For a protected `main`, force pushes should normally be blocked.

You don't want:

``` bash
git push --force origin main
```

rewriting the shared production history.

------------------------------------------------------------------------

# 18.🗑️ Branch Deletion

### Production recommendation: NO

Do not enable:

``` text
[ ] Allow deletions
```

`main` should remain available.

Feature branches can safely be deleted after their PRs are merged.

------------------------------------------------------------------------

# 19. 🚧 Bypass Protection

GitHub provides:

``` text
[x] Do not allow bypassing the above settings
```

This is a strong protection.

### Team / production repository

Recommended:

``` text
[x] Do not allow bypassing the above settings
```

This means administrators are also subject to the protection.

### Personal portfolio repository

Think carefully before enabling it.

As you discovered during setup, you can accidentally lock yourself into
a situation where:

``` text
PR
 ↓
CI passes
 ↓
GitHub requires approval
 ↓
You are the only maintainer
 ↓
Cannot merge
```

The setting is not broken. It is doing exactly what you asked.

------------------------------------------------------------------------

# 20. 🔒 Deployment Protection

If your repository deploys to an actual environment, GitHub can also
require:

``` text
Require deployments to succeed before merging
```

For example:

``` text
PR
 ↓
CI
 ↓
Deploy to staging
 ↓
Staging validation
 ↓
Merge
```

For this project, this is currently unnecessary because the repository
is primarily a test framework and CI validation project.

Use it when an actual deployment environment becomes part of the release
process. The public QA Portal is a reporting deployment, not an application release gate. Its serialized publisher and GitHub-managed Pages deployment remain separate from the required `PR Quality Gate`. The publisher's `queue: max` is workflow concurrency control, not a merge queue or branch-protection setting. See [Allure publication and recovery](README_ALLURE.md#publication-order-and-retention).

------------------------------------------------------------------------

# 21.🚦 Merge Queue

For a busy team repository, consider:

``` text
Require merge queue
```

A merge queue is useful when many PRs are being merged concurrently and
you want GitHub to validate changes in an orderly queue.

For a small personal repository:

``` text
Not necessary
```

------------------------------------------------------------------------

# 22. ⚙️ Recommended Production Configuration

For a mature enterprise team maintaining a shared QA framework, the following is the **recommended enterprise baseline (fourth approval scenario in Section 6)**. Keep a valid `.github/CODEOWNERS` file on the protected base branch with complete domain and platform coverage. Ensure each area has multiple eligible reviewers. Use organization-level rulesets where available to apply consistent protections across repositories.

``` text
Branch:
    main

Pull requests:
    [x] Require a pull request before merging
    [x] Require approvals
        → 1 approval
    [x] Dismiss stale approvals
    [x] Require review from Code Owners
        → when valid code owners and eligible reviewers are configured
    [x] Require conversation resolution

CI:
    [x] Require status checks to pass
    [x] Require branches to be up to date

Required checks:
    ✓ PR Quality Gate

Informational PR checks:
    • Contract tests / Contract Quality Gate
    • UI Tests

History/security:
    [ ] Require signed commits
        → optional
    [ ] Require linear history
        → depends on merge strategy

Branch safety:
    [ ] Allow force pushes
    [ ] Allow deletions

Administration:
    [x] Do not allow bypassing
        → recommended for team repositories

Deployment:
    [ ] Require deployments
        → enable when real deployment environments exist

Merge queue:
    [ ] Require merge queue
        → enable for busy repositories
```

**Higher-assurance enterprise profile:** retain the baseline settings above, increase the required approval count to at least two, and consider mandatory latest-push approval, additional independent security reviews, and required security checks according to risk. The [OpenSSF Scorecard branch-protection rubric](https://github.com/ossf/scorecard/blob/main/docs/faq.md#branch-protection-how-to-setup-a-1010-branch-protection-on-github) also recognizes stronger approval and review-freshness controls. Do not claim that the baseline alone satisfies the full rubric.

**Enterprise operating guidance:** enforce protections for normal administrators as well as contributors, restrict and audit emergency bypasses, and verify that reviews and the CI gate apply to the code actually being merged. Consider latest-push approval or stale-review dismissal according to risk and review workload; apply additional security checks or independent approvals when required. A merge queue can be useful for high PR throughput. The selective code-owner-only policy from Section 6 is valid but is not the default recommendation for this fully owned framework.

------------------------------------------------------------------------

# 23. 🔥 Current Repository Configuration and Solo-Maintainer Considerations

The repository follows the enterprise baseline in Section 22. The following
snapshot reflects the GitHub classic branch-protection settings shown on
**2026-11-29** for `main`. The maintainer reported changing the settings;
verify that they have been saved and are active in GitHub before relying on them.

## Current settings

| GitHub branch protection setting | Latest configured value | Purpose |
|---|---|---|
| Require a pull request before merging | Enabled | Changes go through a PR |
| Require approvals | Enabled — 1 | At least one eligible independent approval |
| Dismiss stale pull request approvals when new commits are pushed | Enabled | Review the updated changes |
| Require review from Code Owners | Enabled | Require applicable domain/platform owner approval |
| Require approval of the most recent reviewable push | Disabled | Optional additional review-freshness control |
| Require status checks to pass before merging | Enabled | Enforce automated validation |
| Required status check | `PR Quality Gate` (GitHub Actions) | Stable required CI check |
| Require branches to be up to date before merging | Enabled | Validate against the latest base branch |
| Require conversation resolution before merging | Enabled | Resolve review discussions |
| Require signed commits | Disabled | Optional commit provenance control |
| Require linear history | Disabled | Leave merge strategy flexible |
| Require deployments to succeed before merging | Disabled | No required deployment gate |
| Lock branch | Disabled | Permit compliant merges |
| Do not allow bypassing the above settings | Enabled | Apply protections to administrators too |
| Allow force pushes | Disabled | Protect shared history |
| Allow deletions | Disabled | Protect `main` from deletion |

The standalone Contract and UI workflows remain informational checks. The review requirements do not
replace the PR Quality Gate. See Section 6 for approval scenarios and
[Domain ownership and code reviews](README_CI_ARCHITECTURE.md#domain-ownership-and-code-reviews)
for the logical teams and CODEOWNERS architecture.

## What happens when you open your own PR?

```mermaid
flowchart TD
    A[Open PR against main] --> B[CI runs required tests]
    A --> C[Independent code-owner review]
    B --> D{PR Quality Gate passed?}
    C --> E{Required approvals satisfied?}
    D -->|No| F[Merge blocked]
    E -->|No| F
    D -->|Yes| G{All merge requirements met?}
    E -->|Yes| G
    G -->|Yes| H[Ready to merge]
    G -->|No| F
```

All logical teams currently map to `@Kwakic`. If that account authors a PR
and no other eligible code owner is configured, the independent approval
requirement cannot be satisfied. Even a green CI gate will not make the PR
mergeable through the normal protected workflow. With bypass disabled for
administrators as well, ordinary administrative merging cannot replace review.

To operate with this policy, configure actual eligible independent reviewers
with the appropriate repository access and ownership for the affected paths.
One eligible owner approval can satisfy both the one-approval minimum and the
owner requirement. Verify the policy with a real independent review; merely
enabling the checkboxes does not demonstrate a completed human review.

## Optional solo-maintainer alternative (not the current policy)

If a repository is intentionally operated by one person without any eligible
independent reviewer, it may choose to disable mandatory general approvals and
code-owner reviews while retaining CODEOWNERS, the required PR Quality Gate,
up-to-date branches, conversation resolution and branch safety protections.
This is a deliberate exception to the enterprise review baseline, not a way
to simulate independent approval. Do not use routine bypasses or self-approval
as substitutes for review.

------------------------------------------------------------------------

# 24.📟 Why You Should Not Require Every Matrix Job

Generic example only: a repository that chooses a separate Smoke gate could
have:

Suppose you currently have:

``` text
Smoke Tests
├── customers
├── orders
├── products
└── coupons
```

It is tempting to add all four to branch protection.

Avoid doing that.

Instead:

``` text
Smoke Tests
├── customers ──┐
├── orders ─────┤
├── products ───┤
└── coupons ────┤
                ▼
        Smoke Quality Gate
```

Then branch protection only knows:

``` text
Smoke Quality Gate
```

This is more maintainable.

If you later add:

``` text
subscriptions
refunds
payments
```

the protection rule does not need to change.

The workflow changes; the external contract stays stable.

------------------------------------------------------------------------

# 25.💡 Why Quality Gates Should Be in the Workflow Even If They Are Not Required

This is an important design choice. The example below is generic; this
repository's target required status is `PR Quality Gate`.

You can have:

``` yaml
smoke-gate:
  name: Smoke Quality Gate
```

without immediately making it a required GitHub status check.

That gives you:

``` text
                    Workflow
                       │
             ┌─────────┴─────────┐
             │                   │
       Quality Gate         GitHub rule
             │                   │
       always available      optional
             │                   │
             └─────────┬─────────┘
                       │
                later → required
```

This is useful when introducing CI protection gradually.

You can:

1.  Add the Quality Gate.
2.  Push a PR.
3.  Intentionally break a test.
4.  Verify the gate fails.
5.  Fix the test.
6.  Verify the gate passes.
7.  Add the gate to required status checks.

This separates **testing the CI implementation** from **changing
repository governance**.

------------------------------------------------------------------------

# 26. ❌ What Happens When a Test Fails?

Correct behavior:

``` text
Test job
   │
   ▼
❌ Test fails
   │
   ▼
Quality Gate runs
   │
   ▼
❌ Quality Gate fails
   │
   ▼
GitHub PR
   │
   ▼
🚫 Merge blocked
```

The workflow should still collect diagnostics.

For example:

``` yaml
- name: Upload artifacts
  if: always()
  uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
```

Do not hide test failures with:

``` yaml
continue-on-error: true
```

unless you have a very deliberate reason.

The desired behavior is:

``` text
Tests fail
   ↓
Artifacts still collected
   ↓
Report still generated when appropriate
   ↓
Workflow remains FAILED
   ↓
Quality Gate remains FAILED
   ↓
PR remains BLOCKED
```

Failure visibility is more important than making the CI page look green.

------------------------------------------------------------------------

# 27. 📊 Status Check Naming Is Part of Your CI Design

Treat required check names as an API.

Bad:

``` text
test
build
run
```

For a design with separate per-suite gates, descriptive names might be:

``` text
Smoke Quality Gate
Integration Quality Gate
```

These names communicate exactly what each check means. This repository's
target policy uses one required `PR Quality Gate` instead.

They also create a stable interface between:

``` text
GitHub Actions implementation
             ↓
       Quality Gate
             ↓
    GitHub repository rules
```

Do not casually rename a required Quality Gate without updating the
repository rule.

------------------------------------------------------------------------

# 28. 🤝 Keep CI Workflow Names and Quality Gate Names Different

Generic example only: this illustrates how one suite's workflow and gate can
have distinct names. This repository's target required check is `PR Quality
Gate`.

For example:

``` yaml
name: Smoke Tests 🔥
```

and:

``` yaml
smoke-gate:
  name: Smoke Quality Gate
```

This gives GitHub a clear hierarchy:

``` text
Smoke Tests 🔥
    ├── Discover framework entities
    ├── Test • customers
    ├── Test • orders
    ├── Test • products
    ├── Test • coupons
    └── Smoke Quality Gate
```

The workflow describes **what is running**.

The Quality Gate describes **what must be true before merging**.

------------------------------------------------------------------------

# 29. 🆚 PR CI vs Post-Merge CI

Do not confuse these two purposes.

## Pull request

``` text
PR → main

Impact, static, Unit and Preflight (required inputs)
Smoke           (required gate)
Contract        (focused shared subset required, full suite informational)
Integration     (required, curated `pr` slice)

        ↓

Can this change safely enter main?
```

## After merge

``` text
main

Smoke
Integration (full suite)
Regression
Performance
Security
```

These answer different questions.

PR:

> "Should this change be allowed into main?"

Post-merge:

> "Is the current main branch healthy?"

------------------------------------------------------------------------

# 30. 🏋🏻 Heavy Tests Should Not Automatically Become PR Gates

For this project:

``` text
Required PR gates

Preflight       Unit + framework checks
Smoke           Critical business paths
Integration     Curated API + DB cases marked `pr`
```

Broader validation after merge or on demand:

``` text
Integration     Full API + DB suite
Regression      Broad functional coverage
```

Informational PR workflows:

``` text
Contract        Shared API compatibility
UI              Browser validation
```

While:

``` text
Regression      Nightly
Performance     Weekly
Security        Scheduled
```

This keeps PR feedback useful instead of turning every pull request into
a 60-minute pipeline.

Your project documentation already follows this segmentation philosophy.
fileciteturn6file0L21-L30

------------------------------------------------------------------------

# 31. ✅ A Practical GitHub Settings Checklist

Before calling `main` production-protected, verify:

``` text
MAIN BRANCH
────────────────────────────────────────

[x] Pull request required
[x] Status checks required
[x] Conversation resolution
[x] Branch up-to-date requirement

REVIEWS
────────────────────────────────────────

[x] At least 1 general approval for the enterprise baseline and current policy
    → 2 or more for a higher-assurance policy, depending on risk
[ ] 0 general approvals for a deliberately selective owner-only policy (alternative)
[x] Dismiss stale approvals for team repository
[x] CODEOWNERS file present and valid on the base branch
[x] Require code-owner approval (current policy; independent eligible owners needed)
[x] Verify full ownership coverage and independent reviewer availability
[x] Protect ownership rules and their generation/configuration paths

QUALITY GATES / PR CI
────────────────────────────────────────

[x] PR Quality Gate
[ ] Contract Quality Gate (informational)

SAFETY
────────────────────────────────────────

[ ] Force pushes
[ ] Branch deletion

OPTIONAL SECURITY
────────────────────────────────────────

[ ] Signed commits
[ ] Deployment protection
[ ] Merge queue

ADMINISTRATIVE
────────────────────────────────────────

[x] No bypass
    → team/production repository
```

------------------------------------------------------------------------

# 32.🥇 The Golden Rule

## Workflow security baseline

The workflows in this repository use these safeguards:

- Each test workflow grants `GITHUB_TOKEN` only `contents: read`; the Pages
  publisher starts with no token permissions and grants `actions: read` to
  validate/download a source run, then grants `contents: write` only to its
  deploy job.
- All external actions are pinned to full commit SHAs. Dependabot checks the
  GitHub Actions ecosystem weekly so those pins receive reviewed update PRs.
- Checkout steps disable persisted Git credentials, so test code cannot reuse
  the checkout token through `.git/config`.
- The privileged `workflow_run` publisher validates the source repository,
  default branch, event and workflow before downloading its artifacts. Manual
  republishing requires a source workflow run ID and must start from the
  default branch.

Workflow YAML cannot verify repository settings. In **Settings → Actions →
General**, set the default `GITHUB_TOKEN` permissions to read-only and keep the
option that lets Actions create/approve pull requests disabled. In **Rules →
Rulesets** (or **Settings → Branches**), confirm that `main` requires the
intended stable checks and blocks force pushes/deletion.

The GitHub settings screen and branch rules were not part of this repository
change, so their live values still need to be checked in GitHub.

### Action pinning example

Use a complete commit SHA and keep the release tag in a comment for readability:

```yaml
- uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
```

The tag comment helps reviewers identify the release; the SHA makes the
reference immutable. Dependabot keeps the pinned commit current.

The most important principle is:

> **Protect `main`, but do not make the protection dependent on the
> internal implementation of your CI.**

Therefore:

``` text
                    GitHub
                       │
                Required checks
                       │
                       ▼
              Quality Gate
                       │
                       ▼
                CI test jobs
                       │
          ┌────────────┼────────────┐
          ▼            ▼            ▼
       entity       entity       entity
       tests        tests        tests
```

The Quality Gate is the boundary between:

``` text
CI implementation
```

and:

``` text
repository governance
```

That is why keeping Quality Gates in the workflows---even when they are
currently optional---is a useful production practice.

------------------------------------------------------------------------

# 33. 🏆 Final Recommended Setup for This Repository

For this project, the target PR validation state is:

``` text
Pull Request → main
  ├── Impact + static checks ──────┐
  ├── Unit + Preflight ────────────┤
  ├── Shared Contract subset ──────┤
  ├── Smoke (entity + shared) ─────┼── PR Quality Gate → fail or satisfy CI requirement
  └── Curated Integration subset ──┘
  ├── Contract Quality Gate            Informational
  └── UI Tests                         Informational
```

After the migration is verified, GitHub branch protection/rulesets should
require only this stable check:

``` text
PR Quality Gate
```

The standalone Contract and UI workflows remain informational CI workflows. During the migration,
retain the currently required Smoke and Integration checks until the new gate
has passed and branch protection has been updated. The new gate is not
automatically required merely because it exists in the workflow.

not:

``` text
products
customers
orders
coupons
test
discover-entities
publish-report
```

The latter are implementation details of the CI pipeline.

------------------------------------------------------------------------

## 34. ✨ Useful GitHub Documentation

-   GitHub protected branches:
    https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches

-   GitHub rulesets:
    https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets

-   GitHub code owners:
    https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners

-   GitHub status checks:
    https://docs.github.com/en/pull-requests/reference/status-checks

-   GitHub required status-check troubleshooting:
    https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks

-   GitHub Actions secure use:
    https://docs.github.com/en/actions/reference/security/secure-use

-   GitHub Actions workflow dependency lockfiles:
    https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles

------------------------------------------------------------------------

**Document purpose:** Practical GitHub branch protection and CI Quality
Gate guide\
**Audience:** Developers, QA Engineers, SDETs, juniors, and engineers
migrating from other CI/CD platforms\
**Last updated:** 2026-11-29 (repository branch-protection settings and independent review requirements clarified)
