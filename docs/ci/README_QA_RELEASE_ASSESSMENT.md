# Your responsibilities as a Senior QA/SDET

Before recommending a release, answer three questions. **Which build did we
test? Which customer journeys did we verify? What risk remains?** A green
dashboard is useful only when you can connect the results to the application
that customers would receive.

**What you can practise today.** Phase 1 publishes a WooCommerce application
image and a small file called `candidate.json` that identifies it. Follow the
[Git Bash walkthrough](README_CONTINUOUS_DELIVERY.md#verify-a-candidate-in-git-bash)
to retrieve the image and start a disposable shop. The verifier removes that
shop when it finishes. Existing post-merge suites run independently.

**What comes later.** The [planned Staging workflow](README_CONTINUOUS_DELIVERY.md#phase-2-architecture)
will deploy the candidate and run release tests against it. The Staging checks
and example results below describe how to assess that deployment. There is
no live Staging target or Staging pytest command in Phase 1.

## Step 1 — Validate deployment identity

**Are we testing the correct application build?**

Start with the merged commit in GitHub. Open **Actions → Build WooCommerce
candidate** for that commit and download the manifest from **Artifacts**.
Record the run link. A digest is a fingerprint of a specific image manifest.
A tag can move to another image.

| Compare | What must match |
|---|---|
| Actions summary and `candidate.json` | Repository, full commit, run ID, attempt and complete image reference. Check `status` is `candidate` and visibility matches policy. |
| Manifest and [version file](../../docker/application/versions.env) at that commit | WordPress, theme and all three plugin versions |
| Downloaded image and manifest | The exact `image` appears in `RepoDigests`. The source and revision labels identify the expected repository and commit. |
| Future Staging deployment and test run | The running application uses the expected image and the tests target that deployment's URL. Record the deployment ID and environment. |

For a running Compose stack, use Git Bash on the Docker host. Choose the
WordPress container from the **correct project**. Use the same shell in which
the Git Bash walkthrough set `image` to the verified digest reference.

```bash
docker ps --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
container='replace-with-the-running-wordpress-container-name'
docker inspect --type container --format '{{.Image}}' "$container"
docker image inspect --format '{{.Id}}' "${image:?Load the verified candidate first}"
```

The last two commands must print the same local image ID. Compare those IDs
on the same Docker host. The registry digest identifies a different object.
On a hosted runner, capture this evidence in the job while the stack exists.

**Stop on a mismatch.** If the runner pulled build B but the container still
runs build A, even 355 passing tests leave build B unverified.

## Step 2 — Validate environment isolation

**Are we testing in the correct environment?** Do this before creating,
changing or deleting any records.

1. Compare the deployment URL with the API client and browser base URLs.
   Check the final host after redirects. A Staging login that redirects to
   Production is a reason to stop.
2. Confirm the application points to the database allocated to this run.
   Compare the Compose project, service and storage identifiers. A hostname
   such as `db` alone cannot distinguish two Compose projects.
3. Check that the job uses Staging credentials and synthetic accounts. Review
   the credential source and account role without printing passwords or tokens.
4. Confirm the WordPress volume belongs to this run. An old document root
   could hide the newly packaged files. Check that payment, email and webhook
   integrations are disabled or point to approved test destinations.

To see project and mount ownership without dumping container environment
variables, inspect the WordPress and database containers separately.

```bash
docker inspect --type container --format '{{index .Config.Labels "com.docker.compose.project"}}' "$container"
docker inspect --type container --format '{{range .Mounts}}{{println .Type .Name .Destination}}{{end}}' "$container"
```

Repeat with `container` set to the database container name. Compare the output
with the deployment record. If the target or ownership is uncertain, mark
validation **BLOCKED** and ask the deployment owner to resolve it. Never test
isolation by deleting a record.

## Step 3 — Validate application readiness

**Can the application receive tests?** Use the [startup verifier](../../scripts/verify_application.py)
for the Phase 1 exercise. For Staging, collect equivalent evidence from the
running deployment before starting dependent suites.

| Check | Evidence of readiness |
|---|---|
| MySQL | Database health check passes and WordPress can initialize the site. |
| WordPress | The site starts and the installed core version matches the candidate. |
| WooCommerce | The plugin is active at the expected version. |
| REST API | The `wc/v3` namespace advertises the `/wc/v3/products` route. Smoke will exercise a product request. |
| GraphQL | The products query returns a list in `data.products.nodes` without GraphQL errors. HTTP 200 alone is insufficient. |
| Plugins and theme | WPGraphQL, its WooCommerce extension and Twenty Twenty-Four are active at their expected versions. |
| Application files | Served files pass the packaged checksum verification. |

An empty product list can be valid on a blank site. If Staging expects a
seeded catalogue, verify the expected synthetic product exists before testing
checkout. Record a missing fixture separately from a checkout defect.

## Step 4 — Execute release validation

**Can customers complete the journeys affected by this release?** List the
mandatory suites and selected scenarios before execution. Start with Smoke.
If it fails, preserve diagnostics and mark dependent suites that never started
as **not run**. The following are examples for Staging.

| Coverage | Example action | What to verify |
|---|---|---|
| Smoke | Retrieve a known synthetic product. | The expected product ID and name are returned. |
| Contract | Inspect the product response. | Required fields, types and error formats follow the API contract. |
| Integration | Create a product, read it back, update its price and fetch it again. | The change persists and affects only that product. |
| UI | Open the product detail page. | The customer sees the correct name, price and availability. |
| End-to-end (E2E) | Browse → add to cart → check out using a test payment method. | The total is correct and exactly one test order is created. |
| Negative | Submit invalid input. | The documented error is returned and no unintended record exists. |
| Cleanup | Remove only resources created by this run. | Verify removal and record any leftovers, even after a failed test. |

Negative cases can belong to several suites. Cleanup is a responsibility
throughout the run. Count each test once. Preserve sanitized diagnostics before
tearing down the stack, including when setup or an assertion fails.

## Step 5 — Assess release quality

**What does the evidence justify?** Compare planned coverage with actual
results in [Allure and the CI artifacts](README_ALLURE.md). Check for missing
jobs, skipped mandatory cases, retries, incomplete reports and cleanup failures.
Read the first failure and its evidence before assigning a cause.

### Worked example — checkout fails

These are illustrative Staging results. Each row counts distinct tests.

| Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Smoke | 20 | 0 | 0 |
| Contract | 85 | 0 | 0 |
| Integration | 210 | 0 | 0 |
| UI | 30 | 0 | 0 |
| E2E | 9 | 1 | 0 |
| **Total** | **354** | **1** | **0** |

**354 of 355 tests passed (99.72%).** The failed case is “Customer cannot
complete checkout.” The cart displayed the correct total, but submitting the
order returned an error. No order appeared in the store. A reviewer confirmed
the failure with valid synthetic data and a healthy payment simulator.

Recommend **NO-GO**. Customers could lose the ability to purchase products.
The other 354 tests provide no workaround for a broken checkout.

| QA recommendation | When to use it | Next action |
|---|---|---|
| **BLOCKED** | The wrong build ran, MySQL never started, a required suite was skipped or evidence is missing. | Hold promotion. Resolve the blocker and collect the missing evidence against the intended digest. |
| **NO-GO** | A confirmed defect or failed mandatory check makes promotion unacceptable. | Hold promotion. Link the defect and specify what must pass after correction. |
| **GO** | Identity and isolation are confirmed, mandatory checks and cleanup passed, and residual risks are documented and acceptable. | Submit the evidence for the next approval step. |

If MySQL never starts, say “Infrastructure blocked execution. Checkout was
not run.” Reporting a failed checkout test would send developers to debug
the wrong problem.

## Step 6 — Communicate the release recommendation

**Can another engineer reproduce the decision?** Link to the exact workflow
attempt, deployment, report and defect. Use full identifiers in a real record.
The example below uses fictional results and shortened identifiers.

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
Revalidation         Verify the new digest, repeat checkout and run mandatory suites.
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

QA recommends whether to proceed. The planned automated Release Quality Gate
will enforce mandatory technical checks. A designated approver will make the
separate Production deployment decision. A QA recommendation alone grants no
deployment permission.
