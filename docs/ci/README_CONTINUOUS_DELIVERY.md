# Continuous Delivery guide

## CI vs Continuous Delivery vs Continuous Deployment

### CI — Continuous Integration

**Is the proposed change sufficiently validated to merge?**

Developers integrate changes frequently with automated builds and checks. The
PR Quality Gate enforces mandatory validation and GitHub separately enforces
the configured human reviews.

### CD — Continuous Delivery

**The integrated application is validated and ready for Production whenever we
approve its release.**

Build, test and deployment steps can be automated, while humans retain the
decision to release to Production. This is the target architecture for this
project.

### CD — Continuous Deployment

**The validated application is automatically deployed to Production.**

Once all automated release checks pass, deployment proceeds without a separate
manual Production approval. PR code review can still be required.

---

## What Phase 1 delivers

This project implements the packaging and candidate-publication foundation of
Continuous Delivery. It packages a configured distribution of WordPress and
WooCommerce as a **release candidate**. No Staging or Production release
approval is implemented yet.

A candidate is an image that passed its packaging checks. The workflow can
publish one while an independent Integration test is still running or has
failed. Publication alone gives nobody permission to deploy it.

```mermaid
flowchart TD
    PR[PR targeting main] --> S[Change impact and early checks]
    S --> T[Existing shared and selected tests]
    S -->|Packaging selected| V[Build and start temporary PR image]
    S -->|Packaging unselected| G[PR Quality Gate]
    V -->|Build and readiness results| G
    T --> G
    G -->|Pass plus required reviews| M[Merge to main]
    M --> C[Existing Smoke, Contract, Integration and UI workflows]
    M --> B[CD Phase 1 - build and verify release candidate]
    B --> P[Publish under configured GHCR policy]
    P --> A[Save candidate.json in Actions]
    A --> D[Phase 2A - deploy and verify temporary Staging]
    D --> V2[Phase 2B.1 - check QA client access]
    V2 --> API[Phase 2B.2 - Smoke, Contract and Integration]
    API -->|Pass| UI[Phase 2B.3 - selected Chromium journeys]
    UI --> X[Clean up Staging]
    X --> Y[Phase 2B.4 - save Staging evidence]
    API -->|Fail| X
```

### Candidate publication flow

[`continuous-delivery.yml`](../../.github/workflows/continuous-delivery.yml)
runs the **Build WooCommerce candidate** workflow on every push to `main`.
It serializes runs so that concurrent changes do not cancel an in-progress
publication. The following diagram expands the candidate path above.

```mermaid
flowchart TD
    A["Push to main (including PR merge)"] --> B["Build WooCommerce application image"]
    B --> C["Start isolated stack and verify application readiness"]
    C --> D{"Configured GHCR visibility?"}
    D -->|Public| E["Verify public source, image contents and metadata"]
    D -->|Private| F{"Existing GHCR package matches policy?"}
    D -->|Invalid| X["Block publication"]
    E -->|Verified| F
    E -->|Failed| X
    F -->|Mismatch or unavailable| X
    F -->|Match| G["Authenticate Docker to GHCR and push candidate"]
    G --> H{"Recheck package visibility"}
    H -->|Mismatch or unavailable| Y["Fail and investigate uploaded image"]
    H -->|Match| I["Read push digest and pull immutable image"]
    I --> J{"Registry and local image IDs match?"}
    J -->|No| Z["Fail verification; no candidate manifest"]
    J -->|Yes| K["Generate candidate.json"]
    K --> L["Upload candidate.json to Actions artifacts"]
```

The arrows represent successful completion of each operation unless a failure
path is shown. Any build, readiness, authentication, push, digest readback or
manifest upload error also fails the job. A failure after pushing may leave an
image in GHCR; it is not an accepted candidate without successful verification
and a manifest from that run. The checks run in **one** job, not separate GitHub
checks for every node.

| Actions step | What actually happens |
|---|---|
| Checkout | Obtain the exact integrated source revision from `main`. |
| Build application image | Fetch the pinned base from Docker Hub using the shared helper and build `wc-candidate:$GITHUB_SHA`. |
| Verify application readiness | Start a temporary Compose environment; check versions, REST, GraphQL and served files; attempt cleanup. |
| Publish verified candidate | Run `publish_candidate.py`: resolve the destination and visibility, verify reviewed public content if required, compare GHCR visibility before and after the push, retrieve the registry digest, pull by digest, compare IDs and write `candidate.json`. |
| Save candidate manifest | Upload `candidate.json` as a 30-day Actions artifact. The application image itself remains in GHCR. |

The initial marker from the earlier failed run is not a deployable WooCommerce
candidate. Automatic package initialization has been removed; the publishing
job requires a provisioned, accessible package. A release approval is separate
from the decision to store an image.

The [CI Architecture Guide](README_CI_ARCHITECTURE.md) explains the mandatory
PR suites, code reviews, entity discovery and Allure history. Packaging adds
no test runs to the operational dashboard.

## What goes into the image?

Think of a shop and the tools used to inspect it. A change to a checkout test
changes the tools. A WooCommerce upgrade changes the shop.

| Item | Purpose | Where it lives |
|---|---|---|
| Application image | Apache, PHP, WordPress, bundled themes including Twenty Twenty-Four, WooCommerce, WPGraphQL and GraphQL for eCommerce | [Application Dockerfile](../../docker/dev/application/Dockerfile) |
| Optional QA image | Python, pytest, HTTPX, Playwright and framework code | [QA Dockerfile](../../docker/qa/Dockerfile) |
| Database and WP-CLI | Store temporary state and initialize the site | Separate Compose services |
| PR image | Prove packaging works before merge | Temporary runner-local tag `wc-pr:<merge-sha>` |
| Main candidate | Identify a verified application build for later use | GitHub Container Registry (GHCR), public for this portfolio |
| Candidate manifest | Small JSON file linking the commit, run, component versions and exact image | GitHub Actions run artifact |

The application build context is the [application directory](../../docker/dev/application/).
The context is the set of files Docker may use during the build. Its
[allowlist](../../docker/dev/application/.dockerignore) admits just the packaging
script and public version file as copy inputs. The build receives no checkout
credentials, database, local `wp-data`, reports, synthetic customers or QA code.

### How versions are locked

1. The base image digest fixes the upstream distribution, including PHP,
   Apache, the WordPress core and bundled themes. The build checks the
   WordPress and Twenty Twenty-Four versions against [versions.env](../../docker/dev/application/versions.env).
2. [package.sh](../../docker/dev/application/package.sh) downloads each named
   plugin version over HTTPS and verifies its SHA-256 checksum **before**
   extraction. A checksum is a fingerprint of a file's contents. A changed
   archive fails the build even if the filename stays the same.
3. The build records checksums for the packaged WordPress tree. The startup
   check verifies the files that Apache actually serves against that list.

The ordinary [local and CI bootstrap](../../scripts/infrastructure/setup.sh) reads the same
plugin versions and retains its existing installation and credential setup.
The isolated package check only activates what the image already contains.
MySQL and WP-CLI have their own digest pins in the check overlay.

For an upgrade, review the upstream release and verify the download against
trusted publisher information. For example, `Get-FileHash -Algorithm SHA256
.\plugin.zip` shows the archive fingerprint in PowerShell. Update the version
and reviewed checksum together. Never replace a checksum merely to silence
a failure. A WordPress upgrade also requires reviewing the base digest and
bundled theme version. Changes go through the normal PR review.

## Which PRs build the application?

[Change-impact analysis](../../.github/scripts/ci/pr_impact.py) emits an application
decision alongside the existing entity matrix. Moves include both old and new
paths. A single packaging input selects the check for the whole PR.

| Example change | Build the shop? | Why |
|---|---|---|
| `docker/dev/application/versions.env` or the application Dockerfile | Yes | May change the delivered files |
| Compose, bootstrap, verification scripts or workflow YAML | Yes | Can change how packaging runs |
| Unknown top-level input or empty diff | Yes | Coverage stays conservative |
| Ordinary files under `EcommerceAPI/` or `tests/`, QA Dockerfile, `pytest.ini` or root `conftest.py` | No, if these are the only changes | QA-only inputs stay outside the application build |
| Recognized documentation only | No | The mandatory shared CI checks still run |

Open **Actions → Pull Request Validation → Analyze PR change impact**.
When selected, **Application image** runs after the early checks, alongside
the ordinary Smoke path. The [PR gate](../../.github/scripts/ci/pr_quality_gate.py)
checks actual build and readiness step conclusions. A missing decision,
failed build, cancelled check or skipped required step blocks the gate.
The PR job has read-only repository access and never logs in to GHCR.
For the exact workflow commands, job dependencies and gate behavior, see
[What is Application image?](README_CI_ARCHITECTURE.md#what-is-application-image).

## Build and inspect a local example

Use Docker with Linux containers, recent Docker Compose with `up --wait`, and
Python 3 from the repository root. The workflow builds for Linux AMD64.
The first build needs access to Docker Hub, WordPress.org and GitHub releases.

```powershell
docker build --platform linux/amd64 --tag wc-local:check docker/dev/application
docker image inspect wc-local:check --format '{{.Id}} {{.Os}}/{{.Architecture}}'
docker run --rm --network none --entrypoint cat wc-local:check /opt/application/versions.env
python -m scripts.infrastructure.verify_application wc-local:check
```

The first inspection prints a **local image ID**. The second shows the packaged
version declarations. The last command checks a working installation. Expect
`Verified served files, WooCommerce REST and GraphQL readiness.` followed by
confirmation that the temporary project and its volumes were removed.

### What the startup check does

The PR and candidate workflows use the same [verifier](../../scripts/infrastructure/verify_application.py).
[Staging](../../scripts/staging/deploy.py) imports its `packaged_store()` helper
directly so the shop remains available until release validation finishes.
The verifier combines the
[existing Compose stack](../../docker-compose.wp.yml) with a
[check-only overlay](../../docker/shared/compose.application.yml).

- **Provisioning** creates a randomly named project, an internal Docker network,
  fresh MySQL state and a project-owned WordPress volume. The check bypasses
  the checkout's `.env` and requests ephemeral loopback ports. Probes run inside
  the container. No public shop is required.
- **Startup** uses the locally built image. Both WordPress and WP-CLI must see
  the same new volume. The script rejects a local bind mount before startup.
  The official entrypoint copies the packaged tree from `/usr/src/wordpress`
  to the empty `/var/www/html` volume. Reusing an old directory could hide
  new code and produce a false pass.
- **Initialization** creates a disposable store with temporary passwords,
  selects the theme, enables permalinks and activates the packaged plugins.
  There are no plugin downloads during startup.
- **Readiness** checks versions and activation, the WooCommerce REST product
  route and an actual GraphQL products query. An empty product list is valid
  for a fresh store. A response containing GraphQL errors fails even with
  HTTP status 200. The served file checksums must also match.
- **Cleanup** removes this project's containers, network and volumes on success
  or ordinary failure. The built image remains local. The script prints the
  project name for diagnosis if Docker itself becomes unavailable.

A hosted job receives a temporary runner. Its database and running containers
disappear with the runner. The registry preserves the candidate independently
of that machine. There is no persistent deployment in Phase 1.

## Configure GitHub once

**Build inputs and candidate storage use different registries.** The PR and
candidate builds fetch the WordPress base and readiness helpers from Docker
Hub. See [Docker Hub access in CI](README_DOCKER_INFRASTRUCTURE.md#docker-hub-access-in-ci)
for optional read-only credentials, retry behaviour and login lockouts.
An OAuth error in **Build application image** happens before readiness and
GHCR publication. Changing GitHub package write access cannot fix that pull.

1. In **Settings → Rules → Rulesets** or the existing branch protection rule,
   keep **PR Quality Gate** required for `main`. The conditional application
   job is covered by this gate. Do not require the conditional job separately.
2. Keep the **repository public** and the default **Settings → Actions → General
   → Workflow permissions** read-only. GitHub applies the
   [job permissions](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#how-permissions-are-calculated-for-a-workflow-job)
   after the defaults. The [candidate job](../../.github/workflows/continuous-delivery.yml)
   requests `contents: read` and `packages: write`. Only its publishing step
   receives the built-in `github.token` as `GH_TOKEN`. No personal token is needed.
3. Open **Kwakic → Packages → testingwoocommerceapi-woocommerce-candidate →
   Package settings**. Confirm **Public**. Under **Manage Actions access**,
   grant **Write** to `Kwakic/TestingWoocommerceAPI` if missing. Public reads
   do not grant writes. No change to repository defaults or new secret is needed.

### Choose the visibility policy

A registry stores images. GHCR lets each package have its own audience.
This portfolio makes the application downloadable so reviewers can reproduce a
build without credentials. A private package limits downloads to authorized
readers. In both cases the immutable digest identifies exactly what was built.
Deployment approval is a separate decision. Anyone can pull the public image,
but pulling it gives no permission to publish or approve a release.

Edit the workflow-level `env` in [continuous-delivery.yml](../../.github/workflows/continuous-delivery.yml)
through code review. These are ordinary configuration values.

```yaml
GHCR_CANDIDATE_PACKAGE: testingwoocommerceapi-woocommerce-candidate
GHCR_CANDIDATE_VISIBILITY: public
```

The [publisher](../../.github/scripts/release/publish_candidate.py) supplies `ghcr.io/<repository-owner>/`.
Use a lowercase package name without a path, tag or digest. If omitted, the name
defaults to `<lowercase-repository>-woocommerce-candidate` and visibility defaults
to **private**. Empty or invalid values fail. Only an explicit `public` setting
and a public source repository allow public publication.

| Configured policy | Observed package visibility | Outcome |
|---|---|---|
| `public` | `public` | Continue only if public source and image review checks pass. |
| `private` | `private` | Continue with authorized publication. |
| Either | Different, internal, missing or unverifiable | Block; do not switch to a weaker policy. |

The publication job uses the same visibility policy before and after uploading.
The post-push check is not an atomic guarantee that settings cannot change:
administrators must restrict who can change the package's visibility.

### Provision a private enterprise package

1. Ask the package administrator to reserve a separate name under the same owner.
   Use an existing private GHCR package or publish a harmless empty image once
   from an authorized provisioning workflow. For example, with an authenticated
   Docker session and a new approved name, use the following in Bash.

   ```bash
   image=ghcr.io/example-org/shop-rc:bootstrap
   printf 'FROM scratch\nLABEL purpose=bootstrap\n' | docker build --provenance=false -t "$image" -
   docker push "$image"
   ```

2. Check **Packages → shop-rc → Package settings**. Confirm **Private**, restrict
   readers and give only the authorized publishing repository **Write** under
   **Manage Actions access**. Review inherited permissions and fork access.
   GitHub warns that forks of a public repository may gain access to private
   packages. Use a trusted private publishing repository for confidential code.
   A public personal package cannot be converted back to private.
   See [GitHub package access and visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).
3. Set the following values together. The publisher uses the same built-in
   token and checks for both policies. This implementation uses GHCR's metadata
   API. Other registry providers require their own authentication and visibility checks.

   ```yaml
   GHCR_CANDIDATE_PACKAGE: shop-rc
   GHCR_CANDIDATE_VISIBILITY: private
   ```

The workflow never creates packages intentionally, changes visibility or retries
with weaker rules. It requires a matching GitHub API response before and after
the push. A missing package or inaccessible metadata blocks the upload.
A mismatch after upload blocks the manifest but cannot undo the upload.
Limit who can change package settings and investigate any such incident immediately.

### Review a public image

The [public image check](../../.github/scripts/release/public_image.py) reads a temporary
Docker archive before registry login. It compares SHA-256 fingerprints of the
base layer identities, configuration (including environment and command history)
and file paths and bytes in each of the two added layers. Only the expected
GitHub source URL, commit and fixed description labels are accepted. Timestamps can vary.
The candidate build explicitly sets `--provenance=false --sbom=false` for both
visibility policies so unreviewed provenance or software inventory documents
do not accompany the image. This is a current limitation: reviewed build
provenance, an SBOM (software bill of materials), vulnerability scanning and
artifact signing/verification are useful future supply-chain controls.
Matching fingerprints and image IDs do not substitute for those controls.
Packaging removes a dependency README containing a sample RSA key in the same
build step that extracts it. Runtime passwords and database contents stay outside
the image.

For dependency changes, inspect the upstream sources, checksums, Dockerfile,
packaging script, resulting files and metadata in a trusted local environment.
Build from the matching revision using the candidate build options (PowerShell,
from the repository root, with Docker running). Then compare the fingerprints
with the reviewed values in the script.

```powershell
$sha = git rev-parse HEAD
docker build --provenance=false --sbom=false --platform linux/amd64 --tag wc-local:check `
  --label "org.opencontainers.image.source=https://github.com/Kwakic/TestingWoocommerceAPI" `
  --label "org.opencontainers.image.description=WooCommerce release candidate with WordPress, WPGraphQL and WooGraphQL for automated Staging validation. Production approval is separate." `
  --label "org.opencontainers.image.revision=$sha" docker/dev/application
python .github/scripts/release/public_image.py wc-local:check
```

This local inspection command checks fingerprints and returns a nonzero exit
code on mismatch; it does not update the allowlist. CI additionally validates
the three exact labels and requires a public source repository for a public upload.
Review differences before updating any allowlist entry in a PR. Never approve
an unexplained difference. The check detects changes against a trusted build.
It cannot determine whether arbitrary new business data is safe to publish.
The workflow sets `org.opencontainers.image.description` when it builds
the application. Open the **new** GHCR version to see its purpose. Older
versions retain their original labels. Changing a description creates a
different image digest. The description carries no approval status.

Keep secrets out of build arguments, labels, archives, logs and Actions artifacts.

### Troubleshoot a failed publication

Open **Actions → Build WooCommerce candidate → candidate → Set up job →
GITHUB_TOKEN Permissions** to check the effective grant. Then inspect
**Publish verified candidate** and match the last stage to this table.

| Evidence | Meaning and next check |
|---|---|
| Authentication failed or HTTP 401 | Check the built-in token mapping and the actor used for Docker login. Never print the token. |
| Authorization denied, HTTP 403 or `denied` during push | Login can succeed without write access to this package. Check the effective Packages grant, and Manage Actions access for this package. |
| Public image verification failed | Review the public build fingerprints, labels and Docker availability. Keep the upload blocked until the change is understood. |
| Visibility mismatch or unknown | Check the configured package and expected visibility. Internal packages are unsupported. If already pushed, investigate access immediately. |
| HTTP 404 | Verify that the package exists and that the job has access. No automatic bootstrap runs. |
| Docker failed during push | Check Docker availability and registry status. A partial push can leave untagged metadata. |
| Missing digest receipt, failed pull or different image IDs | There is no verified candidate. Check the exact tag and run attempt, digest and package read access. Never substitute a mutable tag. |
| Save candidate manifest skipped | Look at the first failing step. An image or marker in Packages alone does not meet the acceptance criteria. |

For historical context, the [first Phase 1 run](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/49889295435/job/153745630068)
passed readiness. GHCR retained only a [build attestation](https://docs.docker.com/build/metadata/attestations/attestation-storage/)
for that commit, a record describing the build. The push ended before the
candidate tag was accepted. This explains how a package can exist with no
tagged version. A subsequent run successfully pushed a harmless bootstrap
marker but stopped because its package was public while the old policy required
private. The current policy deliberately uses that public package. The marker
is not a release candidate. Rerunning an original failed commit uses its old
publication code; validate changes with a new push to `main` containing the fix.

## Find the exact candidate after a push to main

1. Open **Actions → Build WooCommerce candidate → the run for your commit**.
   Inspect **Verify application readiness**, then the job summary.
2. Download and extract **woocommerce-candidate-…** from **Artifacts**.
   Its `candidate.json` is retained for 30 days subject to repository limits.
   The image itself lives under **Packages → testingwoocommerceapi-woocommerce-candidate**.
3. Compare `commit`, `run_id` and `attempt` against the Actions run. Check
   `status` is `candidate` and `visibility` matches the configured policy. The tag follows `sha-<full-commit>-<run-id>-<attempt>`.
   Owner and repository names in the GHCR path are lowercase.
4. Use the complete `image` field, for example
   `ghcr.io/kwakic/testingwoocommerceapi-woocommerce-candidate@sha256:<64-hex-digits>`. A tag can move.
   A digest identifies a particular registry manifest. The publishing job pulls
   by digest and compares its local identity with the image it checked.

Public downloads need no login. Authenticate with package read access for private downloads.

## Verify a candidate in Git Bash

Use Docker Desktop with Linux containers. Run the steps in the same **Git Bash**
window. Stop on any error or mismatch. PowerShell's `ConvertFrom-Json` and
`$candidate.image` do not work in Bash. Bash reads the latter as the variable
`$candidate` followed by the literal text `.image`. Use `name=value` without
spaces and quote variables when passing them to Docker.

### 1. Locate your tools and the downloaded manifest

```bash
cd ~/TestEcommerceAPI
source .venv/Scripts/activate
python -c 'import sys, pytest; print(sys.executable, pytest.__version__)'
docker image ls --digests | grep -E 'woocommerce-candidate|mysql|wordpress'
find "$HOME/Downloads" -maxdepth 2 -name candidate.json
```

If the search is empty, download and extract the artifact from the successful
Actions run [described above](#find-the-exact-candidate-after-a-push-to-main).
For this example, put the extracted file directly in Downloads or change
`manifest` to the exact path printed above. Choose the run you intend to verify.

### 2. Compare the manifest with the trusted Actions summary

```bash
manifest="$HOME/Downloads/candidate.json"
python -m json.tool "$manifest"
git rev-parse HEAD
grep '_VERSION=' docker/dev/application/versions.env
```

Check the full commit against the checkout and merged commit. Check the
repository, status, visibility, run ID, attempt, tag and all five versions.
Compare the complete `image` reference with the job summary. The checksum beside
the downloadable Actions archive identifies a different file.

### 3. Pull by digest and verify the image identity

Python reads the JSON without requiring `jq`. Writing without a newline avoids
an extra carriage return from Windows Python inside Bash command substitution.

```bash
image=$(python -c 'import json,sys; sys.stdout.write(json.load(open(sys.argv[1]))["image"])' "$manifest")
printf '%s\n' "$image"
docker pull "${image:?Missing candidate image}"
docker image inspect "$image" --format '{{json .RepoDigests}}'
docker image inspect "$image" --format '{{json .Config.Labels}}'
```

Expect the exact `repository@sha256:…` in `RepoDigests`. Check the source URL
and full revision label against the repository and commit. “Image is up to date”
is a successful pull. A local **TAG** of **`<none>`** is normal after pulling by
digest. A tag is a movable name such as `sha-…-1`. The registry can have that
tag even when your local copy has only a digest. No retagging or rebuild is needed.
Ignore download counters when assessing identity or readiness.

### 4. Start the retrieved image in isolation

Run the module from the root of the checkout matching the candidate.
For older candidates use the command documented at their source revision.

```bash
python -m scripts.infrastructure.verify_application "${image:?Missing candidate image}"
```

Expect exit code zero and `Verified served files, WooCommerce REST and GraphQL readiness.`
The [startup check](#what-the-startup-check-does) runs from local Python. It
starts a temporary MySQL database and WordPress container. WP-CLI runs short
setup commands in separate containers. To watch from another Git Bash window,
run `docker ps --filter name=wc-check-` during startup. After cleanup, check
`docker ps -a --filter name=wc-check-` for the printed project name.
The images remain available. Database state and application volumes are temporary.
This script finishes before you can run a separate pytest suite against the site.

### PowerShell alternative

Place the extracted
manifest in your Downloads folder. In PowerShell, from the checkout matching
the candidate commit, run the following.

```powershell
$candidate = Get-Content -Raw "$HOME/Downloads/candidate.json" | ConvertFrom-Json
$candidate | Format-List status, visibility, commit, run_id, attempt, tag, digest, image
docker pull $candidate.image
docker image inspect $candidate.image --format '{{json .Config.Labels}}'
python -m scripts.infrastructure.verify_application $candidate.image
```

Compare the `org.opencontainers.image.revision` label with `commit`. Use a
checkout of that same revision because the readiness script reads its expected
versions locally. Rebuilding the source may produce different image metadata.
Always use the recorded digest to retrieve the exact bytes that passed.

## Phase 1 acceptance checklist

Use this checklist before starting Phase 2 (Staging). A successful PR image
check is not evidence that registry publication has succeeded.

### Before merging

- [ ] The packaging changes select `Application image` in the PR workflow.
- [ ] Both `Build application image` and `Verify application readiness` succeed.
- [ ] The central `PR Quality Gate` passes and the required status check remains configured.
- [ ] Required human/code-owner approvals and other branch rules are satisfied.
- [ ] The candidate workflow is authorized to write to the existing package and both policy values have been reviewed.
- [ ] Public build inputs and fingerprints have been reviewed for secrets and private files. Both visibility policies and mismatch tests pass.
- [ ] The explicitly configured destination exists; the bootstrap marker (if present) is not treated as a candidate.

### After merging to main

Open **Actions → Build WooCommerce candidate** for the merged commit.

| Step | Expected evidence |
|---|---|
| Build application image | A successful build tagged `wc-candidate:<main-commit-sha>`. |
| Verify application readiness | Successful versions, REST, GraphQL and served-file checks. |
| Publish verified candidate | For public uploads, approved files, labels and metadata. Matching visibility before the application push and again after it, a successful tagged push, pull by digest and matching image IDs. |
| Save candidate manifest | A downloadable `woocommerce-candidate-…` artifact containing `candidate.json`. |

- [ ] The complete candidate workflow succeeds for the intended `main` commit.
- [ ] The repository is still public. The portfolio package `testingwoocommerceapi-woocommerce-candidate` is **Public** and contains the exact `sha-…` tag from the manifest.
- [ ] The candidate job used the built-in token with Contents read and Packages write. No repository-wide permission increase or change to the original public package was needed.
- [ ] The manifest has `status: candidate`, the configured `visibility`, the correct commit, run ID and attempt, the expected component versions and a complete `sha256` digest.
- [ ] Its `image` field uses the GHCR reference with `@sha256:…`, not just a tag.
- [ ] The existing post-merge Smoke, Integration, Contract and UI workflows remain operational; investigate any failures before progressing.
- [ ] From the matching checkout, pull the exact candidate by digest, compare its revision label with the manifest, and repeat the isolated startup verification using the commands above.

Do not rebuild the image for this last check: the purpose is to prove that the
published candidate can be retrieved and started. For private GHCR reads, authenticate Docker first. Do not copy tokens into the repository or logs.

If publication or digest verification fails, inspect the failing step and
package permissions/visibility. Do not use an image version without a verified
manifest. If local verification fails, first check the matching checkout,
Docker availability and registry authentication, then investigate the error.

Phase 1 is complete when this evidence is available. The image is a release
candidate, not an approved Production release. Phase 2A now consumes the
exact image reference in a temporary Staging environment; no persistent
Staging or Production shop is deployed. Keep the existing automatic post-merge
coverage until its Staging replacement has been implemented and verified.

## Phase 2A deployment foundation

Before merging, configure the GitHub deployment environment:

1. Open the repository's **Settings → Environments → New environment**.
2. Enter `staging` and select **Configure environment**.
3. In **Deployment branches and tags**, choose **Selected branches and tags**.
4. Add a deployment rule of type **Branch**, with the exact pattern `main` (not a tag or wildcard).
5. Confirm that `main` is the only permitted ref. Leave required reviewers and wait timers unset for automatic Staging, and do not add store passwords or a persistent URL.

The workflow's `environment: staging` references this GitHub policy; it is
not the WooCommerce server itself. The workflow provisions the shop on a fresh
runner and generates temporary store credentials. Creating the environment
first avoids GitHub implicitly creating it without branch protection. See
[GitHub environment settings](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments).

1. **Retrieve.** After a successful candidate job, a fresh runner downloads
   the named artifact from this run using the producer's attempt number.
   The [validator](../../.github/scripts/release/validate_candidate.py) compares the
   manifest to the workflow policy, commit, locked versions and publisher's
   digest. Missing or inconsistent evidence stops deployment. A Staging-only
   retry must still reference the successful publisher attempt.
2. **Pull.** The job has Contents read and Packages read. It checks GHCR
   visibility with the built-in token, authenticates private pulls only and
   verifies the digest and source labels. Docker Hub supplies pinned helpers.
3. **Deploy.** The [Staging overlay](../../docker/devops/environments/staging/compose.yml)
   adds a fresh database volume and project bridge to the shared stack.
   QA reaches the shop and database on random loopback ports. Unlike the
   internal Phase 1 bridge this permits outbound networking. WordPress blocks
   external HTTP requests through its HTTP API. Use synthetic data only.
4. **Verify.** [The lifecycle script](../../scripts/staging/deploy.py) checks the
   running image ID, served files, plugins, REST and GraphQL. WP-CLI creates
   checkout pages, cash on delivery, Spanish flat-rate shipping and fresh
   credentials. A host request confirms the temporary administrator's identity.
   Runtime settings stay in memory. The Staging profile skips checkout dotenv
   files and requires the deployment's project name and port.
5. **Validate.** The hosted job uses `--release` to run the [runtime check](#staging-runtime-check),
   [API suites](#staging-api-validation) and [browser journeys](#staging-browser-validation) before releasing the shop.
6. **Remove.** On completion or ordinary failure, the job attempts to remove
   only its own containers, volumes and network. Check the removal message.
   The GitHub deployment record remains. The shop does not stay online.

### Local rehearsal in Git Bash

First [verify and pull the candidate](#verify-a-candidate-in-git-bash) through
step 3. Use the same shell and matching checkout. Local mode trusts the digest
you verified manually. The workflow adds automatic manifest checks.

```bash
python -m scripts.infrastructure.docker_hub helpers &&
python -m scripts.staging.deploy "${image:?Load the verified candidate first}" --hold
```

Open the printed loopback URL. Inspect the running project from another
terminal with `docker ps --filter name=wc-staging-`. Press Enter in the
original terminal to clean up. Omit `--hold` for automatic teardown.
The deployment context remains available for future suites within this job.
Do not run ordinary local bootstrap or cleanup against this project.

## Phase 2A acceptance checklist

Use the [Phase 2 QA checklist](README_QA_RELEASE_ASSESSMENT.md#phase-2-acceptance-checklist)
to review a completed hosted run and distinguish deployment evidence from
the release results required before Phase 3.

- [ ] Review the affected shared unit and regression results for the current revision. Investigate failures and explain skips.
- [ ] Create GitHub environment `staging` with only the `main` branch permitted.
- [ ] Open/update the PR to `main`; confirm PR Quality Gate and required review pass.
- [ ] Merge the PR. In **Actions → Build WooCommerce candidate**, open the run for the merged commit.
- [ ] The `candidate` job succeeds, publishes the verified image, and uploads its `candidate.json` manifest.
- [ ] **Deploy temporary Staging** passes: it retrieves the successful candidate attempt, validates the manifest, verifies the published digest, prepares pinned helper images, starts the isolated stack and checks application identity, access and readiness.
- [ ] Confirm the cleanup message in the deployment logs and the successful deployment record under `staging`.
- [ ] Check that the existing independent post-merge workflows still run. Investigate failures separately; candidate publication does not establish release approval.

If deployment fails, inspect the first failing step and the cleanup message.
A Staging-only retry must consume the successful publisher attempt rather than
a different tag or a newly rebuilt image. Do not treat Phase 2A as accepted
until the hosted run provides the required evidence. Phase 2B release suites
and Production promotion remain outside this phase.

## Staging runtime check

Phase 2B.1 answers one question. **Can the QA framework use the shop we just
deployed?** For example, an HTTP 200 from another local WordPress site could
look healthy. The probe checks the actual MySQL database and compares its
stored WordPress site URL with the temporary shop's exact loopback port.

The Staging job installs the existing Python project and Chromium. It passes
the verified image digest to [the deployment module](../../scripts/staging/deploy.py) once.
Inside the deployment context, the [QA runner](../../scripts/staging/validation.py)
starts a fresh pytest process with the generated settings. This avoids
cached client settings and leaves the application and database running.
The [probe](../../scripts/staging/probe.py) loads the framework's database
and UI URL fixtures explicitly. It uses the existing HTTPX clients and
authentication logic. It does not collect the business suites.

### Rehearse Phase 2B.1 in Git Bash

From the repository root, use the [candidate walkthrough](#verify-a-candidate-in-git-bash)
through step 3 to verify and pull the image. Keep the same shell so `image`
contains the full digest reference. Start Docker Desktop with Linux containers.
Use the project's virtual environment with its development dependencies.

```bash
source .venv/Scripts/activate
# First setup only, if the Python dependencies or Chromium are missing
python -m pip install -e "./EcommerceAPI[dev]"
python -m playwright install chromium
```

For each rehearsal, ensure the pinned helpers are available. If they are
already on this Docker host, you can run just the second command.

```bash
python -m scripts.infrastructure.docker_hub helpers &&
python -m scripts.staging.deploy "${image:?Load the verified candidate first}" --validate
```

The default command still performs the Phase 2A deployment check. Use
`--hold` separately for manual inspection. Never run the probe directly
or supply a local dotenv file. The deployment owns all temporary credentials.
The runner passes them in the child environment, disables automatic plugin
loading, cache and report generation for this check, and only prints fixed
completion messages. It removes service credentials before starting Chromium.
No new GitHub secrets, reports or persistent environment are required.

Use the [QA acceptance checklist](README_QA_RELEASE_ASSESSMENT.md#runtime-acceptance)
to interpret the five messages. A missing message, pytest failure or
180-second probe timeout fails the job. The deployment still attempts
cleanup. If a check fails, start with the first missing message. Check the
environment and dependency setup before investigating application behavior.
Never paste environment dumps, database URLs with credentials or HTTP
authorization headers into logs or issue reports.

## Staging API validation

Phase 2B.2 runs three serial pytest sessions inside one deployment. Each
session receives the same generated credentials, WordPress port and MySQL
port. The application stays running between suites. The existing fixtures
own synthetic test data and clean it up. Compose owns the final teardown.

| Order | Scope and example | Time limit |
|---|---|---|
| Smoke | Shared authentication and Smoke cases in every discovered entity. Check that the shop can handle critical requests. | 5 minutes |
| Contract | Shared REST and GraphQL contracts, plus any entity contract without an Integration marker. Check the response structure. | 10 minutes |
| Integration | Remaining Integration cases across all discovered entities. Check operations and persistence, including existing API lifecycle cases. | 25 minutes |

The [Staging pytest selector](../../scripts/staging/suites.py) reads the existing
entity registry and markers. Smoke takes precedence. A shared response-format
test marked both Contract and Integration runs in Contract. An order lifecycle
test carrying both markers runs in Integration. A single case can check both
behaviors without repeating a write. The normal PR and standalone workflows
keep their existing selection rules.

**Rehearse in Git Bash.** Follow the [runtime setup](#rehearse-phase-2b1-in-git-bash)
to verify and pull a candidate and prepare its pinned helpers. Run the following
command instead of `--validate`. It includes the five runtime checks. These
suites create and delete synthetic records, so always use this deployment
entry point. Do not pass a running shop URL or reuse a developer database.

```bash
python -m scripts.staging.deploy "${image:?Load the verified candidate first}" --release-api
```

### Staging failure handling

An assertion checks application behavior. A fixture prepares or cleans up
test data. When setup or cleanup breaks, later results may be unreliable.

| Scenario | Runner behavior |
|---|---|
| Smoke fails | Block Contract, Integration and browser journeys. |
| Contract assertion fails | Continue with Integration if execution is safe. Retain the failure even if Integration passes. |
| Integration fails | Fail Staging validation. Browser validation requires successful API validation. |
| Mandatory coverage is missing | Fail validation. An empty selection or missing summary cannot pass. |
| An entire required scope is skipped | Fail validation even if pytest exits successfully. Review individual API skips separately. |
| Fixture or infrastructure error | Stop dependent execution. Investigate the environment before attributing the failure to application behavior. |
| Resource deletion failure is recorded | Fail validation and stop subsequent suites. |
| Suite times out | Fail validation and attempt to remove the temporary deployment. |
| A required browser journey fails or is skipped | Fail validation. A successful storefront load cannot substitute for checkout. |

The deployment context attempts teardown on success and ordinary failure.
Check the removal message separately. Abrupt runner termination can prevent
that message. A successful teardown never clears a failed validation.

Use the [API acceptance checklist](README_QA_RELEASE_ASSESSMENT.md#api-release-acceptance)
to review the job log. Routine reporting hooks that clear local Allure results
are disabled for this run. See [Staging release evidence](#staging-release-evidence) for the retained results.

## Staging browser validation

Phase 2B.3 runs five existing Playwright tests in headless Chromium after all
three API suites pass. A fresh browser context gives each test its own cookies
and cart. The application container, database and verified digest stay the same.

| Required journey | Evidence |
|---|---|
| Storefront | The guest sees the home page. |
| Product discovery | A guest opens a freshly created product and verifies price, SKU and related products. |
| Cart | Adding a product shows its name and expected euro price. |
| Login | A disposable customer signs in and reaches My Account. |
| Checkout | A customer buys a new product using the synthetic store's cash-on-delivery option. The confirmation shows the product and order note. |

The [Staging UI selector](../../scripts/staging/ui.py) names each required
test explicitly. This includes checkout even though its markers are shared
with PR Smoke. Missing, skipped or duplicate cases fail validation. The
standalone UI workflow keeps its own browser matrix. Test fixtures generate
the customers and products, and the checkout case registers its own order
for cleanup. No real payment details or seeded customer secrets are needed.

The browser checks the temporary storefront only. The runner verifies the
site URL against the Staging database, removes service credentials from
the browser's launch environment and restricts requests to the shop's
loopback port. For example, a €15.00 product must show €15.00 on the product
page and in the cart. The ordinary CI store still expects $15.00.

For a complete local rehearsal, follow the [runtime setup](#rehearse-phase-2b1-in-git-bash)
through image verification and helper preparation. Run this one command in
Git Bash. It includes the earlier phases and removes the shop on exit.

```bash
python -m scripts.staging.deploy "${image:?Load the verified candidate first}" --release
```

Keep `--validate` for runtime diagnostics and `--release-api` for API-only
checks. Browser validation has a ten-minute timeout. Traces, screenshots
and videos are off. See the [browser acceptance checklist](README_QA_RELEASE_ASSESSMENT.md#browser-release-acceptance)
and [failure handling table](#staging-failure-handling).

## Staging release evidence

Phase 2B.4 answers **Which candidate did we test, what ran and what prevented completion?**
Open the **Build WooCommerce candidate** run. The candidate summary identifies
the published image. The **Staging validation** summary records what happened
on that image. Check the commit, full digest and run attempt before comparing
counts. A Staging retry can use the original publisher attempt.

The [evidence writer](../../scripts/staging/evidence.py) combines sanitized
pytest results in memory and writes the following files after the teardown
attempt. Download `staging-evidence-<commit>-<run ID>-<attempt>` under
**Artifacts**. The workflow requests 30 days of retention.

| File | How QA uses it |
|---|---|
| `summary.md` | Read the same table as the Actions summary. Check deployment, runtime, suite counts, durations, skipped or failed cases and teardown. |
| `staging.json` | Trace this attempt to the image and inspect the complete recorded case list. Use the overall status when assessing incomplete runs. |
| `junit.xml` | Import case results into a JUnit reader. Each case uses a static module and test name with a sequence number to distinguish parameter sets. |

**Example.** A Contract assertion fails and Integration passes. Contract stays
`FAIL`, UI shows `NOT_RUN` and the overall result is `FAIL`. An interrupted
suite can show `INCOMPLETE` or `TIMEOUT`. A dash means no count was reported.
A test cleanup failure or unconfirmed infrastructure teardown can fail the
run even with green JUnit cases. Check both the summary and job outcome.

Only numeric counts, fixed states, validated identifiers and static test names
are retained. Raw parameters, traces, exception messages and application
responses stay out of these files. Existing Allure trends remain independent.
A failure before the deployment step starts, runner termination or upload
failure may leave no artifact. Treat missing evidence as incomplete and
inspect the first failing step.

The separate [Staging Allure artifact](README_ALLURE.md#phase-2c33-secure-staging-allure-upload)
has seven-day retention. Read **Deploy temporary Staging** for the release
verdict and **Staging reporting** for the upload result. A complete report
can include failing cases. A partial report is diagnostic only.

For a **local** Git Bash rehearsal, prepare the verified image and helpers as
in [runtime setup](#rehearse-phase-2b1-in-git-bash). Use a new directory each time.

```bash
out="reports/staging-$(date +%Y%m%d-%H%M%S)"
python -m scripts.staging.deploy "${image:?Load the verified candidate first}" --release --evidence-dir "$out"
cat "$out/summary.md"
```

Local runs without GitHub metadata show `local` in the summary and null
identifiers in JSON. The digest still identifies the image. Use the
[QA checklist](README_QA_RELEASE_ASSESSMENT.md#release-evidence-acceptance)
to review hosted evidence.

## How the components will interact in Staging

The deployment foundation (GHCR application, Docker Hub helpers, Compose,
temporary Staging and startup verification) is implemented in Phase 2A.
Phase 2B.1 checks QA access, 2B.2 executes API tests and 2B.3 checks browser journeys. Ordinary CI jobs
continue running independently.
The [QA Dockerfile](../../docker/qa/Dockerfile) offers a separate, optional
way to package QA tools.

```mermaid
flowchart TD
    subgraph Registry[Container registries]
        A[GHCR - WooCommerce candidate]
        B[Docker Hub - MySQL]
        C[Docker Hub - WP-CLI]
    end
    subgraph Repository[GitHub repository]
        D[QA automation framework]
        E[Independent QA Dockerfile]
        F[Docker Compose configuration]
    end
    subgraph Staging[Temporary Staging environment]
        G[WooCommerce application container]
        H[(Staging database)]
        I[WP-CLI initialization]
        J[QA runtime probe, API and browser suites]
    end
    A -->|Pull by digest| G
    B --> H
    C --> I
    F --> G
    F --> H
    F --> I
    D --> J
    E -. Optional containerized execution .-> J
    I --> G
    G --> H
    J -->|REST, GraphQL and Chromium| G
    J -->|Read site URL| H
    style A fill:#d4edda,color:#000
    style G fill:#d4edda,color:#000
    style J fill:#cce5ff,color:#000
    style H fill:#fff3cd,color:#000
```

## Phase 2 architecture

This is the full target sequence. Phase 2A implements deployment, startup
verification and teardown. Phase 2B.1 checks client access. Phase 2B.2
executes Smoke, Contract and Integration. Phase 2B.3 runs selected Chromium journeys. Phase 2B.4 retains the results.
A fresh runner must retrieve the manifest from
the successful candidate job and pull its exact image. Keep the stack alive
through validation. Suites run sequentially on one isolated database.

```mermaid
flowchart TD
    A[Merge to main] --> B[Build and verify WooCommerce candidate]
    B --> C[Publish to GHCR]
    C -->|Verify digest and identity| D[Save candidate.json]
    subgraph Phase2[Phase 2 - Staging]
        E[Fresh GitHub-hosted runner]
        F[Retrieve candidate manifest]
        G[Validate commit and digest]
        H[Prepare pinned MySQL and WP-CLI helpers]
        I[Pull application by digest]
        J[Deploy WooCommerce]
        K[Bootstrap synthetic test data]
        L[Readiness checks]
        V[Phase 2B.1 - QA runtime check]
        M[Phase 2B - Smoke validation]
        N[Phase 2B - Contract validation]
        O[Phase 2B - Integration validation]
        P[Phase 2B - Selected UI and E2E]
        Q[Phase 2B - Collect validation reports]
        R[Clean up temporary infrastructure]
    end
    C --> I
    D --> E
    E --> F --> G --> I --> H --> J --> K --> L
    L --> V --> M --> N --> O
    O -->|All API suites passed| P
    P --> R
    R --> Q
    style B fill:#d4edda,color:#000
    style C fill:#d4edda,color:#000
    style D fill:#d4edda,color:#000
    style J fill:#fff3cd,color:#000
```

### QA release assessment in Staging

Use the [six-step QA release assessment](README_QA_RELEASE_ASSESSMENT.md)
to verify the running build, check isolation and readiness, review test coverage
and assess customer impact. The guide includes a worked checkout failure and a
[reusable recommendation template](README_QA_RELEASE_ASSESSMENT.md#copy-this-template-into-your-release-review).
Use the local rehearsal above to practise identity and isolation checks.

## Phase 2C.1 coverage equivalence

**Decision for this phase — keep all triggers and reporting unchanged.**
The [target delivery flow](README_CI_ARCHITECTURE.md#target-delivery-flow)
separates PR, release and operational responsibilities. Before removing a
post-merge run, check both the tests it selects and the system it exercises.

### Compare the two targets

| Dimension | Standalone post-merge workflows | Staging release validation |
|---|---|---|
| Application | Fresh CI stack provisioned from the merged checkout for each job | Published WooCommerce image pulled by the digest in `candidate.json` |
| State | Separate setup, database and fixtures per job | One isolated application and database shared across the release sequence |
| API selection | Per-entity and shared Smoke, shared Contract and per-entity Integration. A case may run twice. | Full release API selection. Each case belongs to one suite. |
| UI selection | Full UI on Chromium, Firefox and WebKit | Critical only. Five Chromium journeys from [the release list](../../scripts/staging/ui.py) |
| Evidence | Job results, diagnostics and eligible operational Allure reports | Candidate identity, deployment, runtime, cases and teardown in [Staging evidence](#staging-release-evidence) |

Equal test IDs demonstrate selection overlap. The fresh setup path, packaged
plugins, seed data, state shared between suites and failure handling can all
change the result. A successful Staging run cannot establish fresh-stack
equivalence. Record whether losing that independent check is acceptable.

### Reproduce the comparison

From the repository root in Git Bash, activate the environment with the
project's development dependencies. Docker and browser binaries are unnecessary.

```bash
source .venv/Scripts/activate
python -m scripts.analysis.compare_selection
# Optional list of differences within each suite
python -m scripts.analysis.compare_selection --details
```

The [comparison](../../scripts/analysis/compare_selection.py) checks the modeled
workflow inputs, then uses pytest collection hooks to read items after
directory markers and parameters have been applied. It collects the test tree
once with the three Playwright browser options. It runs no test bodies.
Temporary output stays separate from developer traces and Allure results.

- Standalone uses `smoke and pr` for shared and discovered entities,
  `contract` under shared, `integration` under each entity and `ui` across
  the test tree. These are the push choices. PR filtering is different.
- Staging reuses [API assignment](../../scripts/staging/suites.py) and the
  [browser selection checks](../../scripts/staging/ui.py). Each API key uses
  the complete pytest node ID, including any parameter suffix. UI keys use
  `(nodeid, browser)` even when the browser is supplied only by the CLI.
  Printed names omit parameter values, so multiple rows can look alike.
- Read **Only CI** and **Only Staging** within each row. **Unique API**
  compares the union across suites. A difference in one row may be covered
  by another suite. Review both directions when selectors change.

### Baseline for commit `41cc82c7f`

These are offline selections, not pass counts or fixed limits for future PRs.

| Scope | Standalone fresh CI | Staging by digest | Common in this row | Standalone only in this row | Staging only |
|---|---:|---:|---:|---:|---:|
| Smoke | 19 | 19 | 19 | 0 | 0 |
| Contract | 66 | 66 | 66 | 0 | 0 |
| Integration | 110 | 95 | 95 | 15 | 0 |
| **Unique API** | **180** | **180** | **180** | **0** | **0** |
| UI Chromium | 39 | 5 | 5 | 34 | 0 |
| UI Firefox | 39 | 0 | 0 | 39 | 0 |
| UI WebKit | 39 | 0 | 0 | 39 | 0 |

All 15 additional standalone Integration cases also run in Smoke. For
example, `test_get_product_by_id` runs in both standalone jobs and once in
Staging Smoke. All 180 unique API cases have a release suite. The five
critical Chromium journeys cover home, product discovery, cart, My Account
and checkout. **112 of 117 browser-specific selections remain exclusive to
standalone UI.** Keep its push trigger.

For comparison, [hosted run #8](https://github.com/Kwakic/TestingWoocommerceAPI/actions/runs/50500100609)
selected 185 Staging cases and executed 182 with three Integration skips.
Inspect skips and the deployment digest in the retained evidence. Offline
collection cannot prove execution, authentication, cleanup or a release pass.

### Permanent guard and review

The [shared unit tests](../../tests/shared/unit_tests/analysis/test_selection_equivalence.py)
carry `unit` and `pr`, so the existing PR job runs the guard without a new
workflow. They also check matrix discovery and the critical journey policy.

```bash
python -m pytest tests/shared/unit_tests/analysis/test_selection_equivalence.py -n 0 -q
```

To reproduce the PR job's lock behavior in Git Bash, run the guard with
the CI profile and two workers. The parent pytest session owns the checkout
lock. Only the isolated `--collect-only` child omits the stack lock plugin.
Real test executions still require the normal lock.

```bash
API_ENV=ci python -m pytest tests/shared/unit_tests/analysis/test_selection_equivalence.py::test_mandatory_post_merge_coverage -n 2 -q
```

| Comparison exit | Meaning and QA action |
|---|---|
| 0 | Mandatory selection is covered. Review browser differences and target risks separately. |
| 1 | A standalone API case has no release suite, a required scope is empty or browser coverage is inconsistent. Inspect the named scope and markers. |
| 2 | The comparison is invalid. Review changed workflow inputs, imports, skipped modules, duplicates or incomplete critical journeys before trusting counts. |

New registered entities need Smoke and Integration coverage. Shared Smoke
and Contract remain mandatory. Review deletions and marker changes in the PR
as well. A test removed from both inventories cannot be detected by comparing
them alone.

### Before changing any trigger

1. Compare actual hosted outcomes at the same commit, including skips,
   failures, setup differences and cleanup. Decide which fresh-stack checks
   must survive. Keep the existing Staging sequence and failure rules.
2. Verify each report consumer, artifact, owner and history path. Preserve
   operational Allure history separately from Staging JSON, Markdown and
   JUnit. Check publisher eligibility per workflow, including shared Contract.
3. Measure total runner minutes across browser jobs and merge frequency
   before proposing a full UI schedule. Require explicit acceptance of
   delayed feedback and the lost per-merge attribution before changing UI.
4. For any proposed schedule, record the tested commit SHA, run ID and attempt
   in every report. [GitHub scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
   use the default branch and can be delayed or dropped. Define a deadline
   and grace period. Route failures to the QA suite owner and have DevOps
   monitor missing or stale reports independently of the scheduled job.
   A job that never starts cannot send its own alert.
5. Once coverage and reporting are accepted, change one trigger per
   reversible PR. Verify the next merge and publication. Restore that
   trigger if coverage, feedback or reporting regresses. Preserve manual
   diagnostics and the existing PR Quality Gate throughout.

## Phase 2C.2 operational reporting equivalence

**Keep every existing trigger.** The same tests can produce different
evidence. Staging answers whether one image passed release validation.
The existing QA Portal shows quality over time on freshly provisioned CI
stacks. The [reporting inventory and migration boundary](README_ALLURE.md#phase-2c2-operational-reporting-review)
describe what would be lost if a producer stopped today.

The hybrid target keeps broader operational testing independent. The
Staging exporter reuses the release execution for a separate artifact.
The [controlled publisher](README_ALLURE.md#hosted-rollout-contract)
keeps Staging trends independent of CI history. Contract
is included in the export and has no separate public dashboard.

```mermaid
flowchart TD
    A[Staging validation on one digest] --> B[Attempt teardown and finalize release evidence]
    B --> C[Required release result and evidence upload]
    B --> D[Check private Allure files with live credential values]
    D -->|Rejected| E[Block upload]
    D -->|Accepted| F[Recheck approval on same runner]
    F -->|Mismatch| E
    F -->|Verified| G[Upload checked results for seven days]
    E --> J[Staging reporting job checks outcomes and artifact ID]
    G --> J
    J -->|Delivery completed| P[Scan all eligible runs and verify evidence]
    H[Eligible standalone CI jobs] --> P
    P --> W{Verified changes and writes enabled?}
    W -->|Yes| I[One Pages commit with independent CI and Staging histories and receipts]
    W -->|No| K[Leave Pages unchanged]
```

### Two independent outcomes

Dashboard publication must never determine the release verdict. Keep
mandatory evidence generation and upload in the release path. The runner
isolates optional export errors and signals them to a separate reporting
job. That job can fail visibly without becoming a
dependency of release approval. A failed release must stay failed even if
its diagnostic report publishes successfully.

| Scenario | Release decision | Operational reporting action |
|---|---|---|
| Mandatory checks, teardown and required evidence succeed | Staging passes. Production approval remains separate. | Publish only complete, verified exports to the Staging series. |
| Assertion or cleanup failure | Fail validation. Preserve mandatory evidence. | Report the actual failure when complete and safe. Never convert a blocked suite to a pass. |
| Missing mandatory evidence, deployment failure or cancellation | Block promotion. Treat missing results as incomplete. | Identify the affected run. Never substitute a previous report or a zero-test success. |
| Optional Allure generation, credential check or identity check fails | Keep the independently established release outcome. | Reject the optional export before upload, record a reporting failure and preserve the last good dashboard. |
| Rendering or Pages publication fails | Keep the independently established release outcome. | Fail the reporting job, alert DevOps and retry publication from verified artifacts without rerunning business tests. |

### Freshness and ownership

Today the [portal](../../scripts/reporting/portal/generate_portal.py) marks Regression
and Performance stale after the next expected slot plus two hours. Regression
runs daily at 02:00 UTC and Performance on Sundays at 04:00 UTC. A stale
badge requires someone to look. It does not open an issue.

**Proposed alerting, pending implementation.** DevOps owns an independent
hourly check of expected runs and publication records. Compare each expected
destination's source SHA, run and attempt with the latest eligible execution.
Use the existing two-hour schedule grace period. For push-driven reports,
start the two-hour deadline at the eligible run's completion. A quiet branch
alone is no reason to alert. Track missing scheduled runs independently of
the workflow they monitor. For artifact-only suites check the expected
workflow and artifacts instead of a Pages URL.

Open or update one GitHub issue per environment, suite and affected scope
or browser. Include the deadline, last good source, current SHA and run link
when available. Route failed tests to the QA owner from entity metadata
or the shared QA maintainer. Route missing runs, blocked exports and
publication failures to DevOps. Report known failures immediately. Close
the issue after verifying a fresh replacement. Never attach rejected files.

### Consolidation roadmap

| Phase | Deliverable and exit condition |
|---|---|
| 2C.1 | Compare test selection, deployment targets and browsers. Keep the offline guard. |
| 2C.2 | Review the reporting inventory, history boundary, failure policy, offline credential guard and [QA acceptance criteria](README_QA_RELEASE_ASSESSMENT.md#operational-reporting-review). No runtime changes. |
| 2C.3.1 | [Build and test the isolated Allure exporter](README_ALLURE.md#phase-2c31-isolated-staging-allure-export) offline. Use the [QA checklist](README_QA_RELEASE_ASSESSMENT.md#isolated-export-acceptance). |
| 2C.3.2 | [Connect the isolated reporting worker and rehearse it against the same candidate](README_ALLURE.md#phase-2c32-offline-contracts). |
| 2C.3.3 | [Upload only approved results](README_ALLURE.md#phase-2c33-secure-staging-allure-upload) with seven-day retention. Verify the [separate reporting verdict](README_QA_RELEASE_ASSESSMENT.md#isolated-export-acceptance) on GitHub. |
| 2C.4.1 | [Verify the three hosted archives and compare run #11 with CI](README_QA_RELEASE_ASSESSMENT.md#verify-hosted-staging-evidence). See [CI/CD at a glance](README_CI_ARCHITECTURE.md#cicd-at-a-glance) for current triggers. |
| 2C.4.2 | [Build isolated Staging history locally](README_ALLURE.md#isolated-staging-history). [Check retry handling and CI isolation](README_QA_RELEASE_ASSESSMENT.md#local-history-acceptance). |
| 2C.4.3.1 | [Verify Staging sources and rehearse a read-only site preview](README_ALLURE.md#verify-the-staging-publisher-source). Check the [offline acceptance criteria](README_QA_RELEASE_ASSESSMENT.md#publisher-source-acceptance). |
| 2C.4.3.2 | [Rehearse the combined site](README_ALLURE.md#rehearse-the-combined-site) locally. Validate isolated histories, per-producer receipts and the Pages base revision. See [acceptance checks](README_QA_RELEASE_ASSESSMENT.md#combined-site-acceptance). |
| 2C.4.3.3a | [Group post-run reporting code](../../scripts/reporting/README.md) and [check command compatibility](README_QA_RELEASE_ASSESSMENT.md#reporting-layout-acceptance). Keep the release runner and workflows unchanged. |
| 2C.4.3.3b | [Read-only hosted preview](README_ALLURE.md#hosted-rollout-contract). Compare CI with the existing publisher, rehearse importing CI records and [review the Staging ZIP](README_QA_RELEASE_ASSESSMENT.md#hosted-preview-acceptance). Preview mode skips the writer. |
| 2C.4.3.3c | The [controlled Pages writer](README_ALLURE.md#hosted-rollout-contract) rechecks the generated site and publishes reports and receipts in one commit. |
| 2C.4.3.3d | Activate automatic writes on `main` and [verify the first publication](README_QA_RELEASE_ASSESSMENT.md#controlled-pages-acceptance). Staging eligibility starts at delivery #25. The first complete, verified release starts history. |
| 2C.4.4 | [Read the Staging release card](README_ALLURE.md#staging-release-in-the-qa-portal) separately from CI and [verify the portal](README_QA_RELEASE_ASSESSMENT.md#staging-portal-acceptance) after publication. |
| 2C.4.5 | Verify rejected exports, history isolation, timings, attribution, alerts and rollback. Record the migration boundary. |
| 2C.5 | Consider one approved trigger removal per reversible PR. Verify fresh-stack coverage, reporting and the next merge. Restore that trigger if any required signal is lost. |
| 2C.6 | Evaluate broader regression and UI frequency using measured runner minutes. Keep full UI on push until delayed feedback is explicitly accepted. |

The future Release Quality Gate must read the release job outcome and
mandatory evidence. A failed **Staging reporting** job can make the workflow
red while the release job still passes. Investigate both outcomes separately.

## What remains future work?

The current workflow finishes with the **Staging reporting** check.
Post-merge trigger changes, a Release
Quality Gate, manual deployment approval, promotion of the same digest,
Production-safe checks, monitoring and rollback are future phases.
