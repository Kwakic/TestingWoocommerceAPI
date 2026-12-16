# Continuous Delivery guide

## What Phase 1 delivers

Continuous integration (CI) checks whether a proposed change can be merged.
Continuous delivery (CD) prepares software for release and, in later phases,
will verify it in deployment environments. This project packages a configured
distribution of WordPress and WooCommerce as a **release candidate**.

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
    M --> B[Build a candidate from the merged commit]
    B --> R[Check files, versions, REST and GraphQL]
    R -->|Pass| P[Push to private GHCR and pull by digest]
    P -->|Identity verified| A[Save candidate.json in Actions]
```

The [CI Architecture Guide](README_CI_ARCHITECTURE.md) explains the mandatory
PR suites, code reviews, entity discovery and Allure history. Packaging adds
no test runs to the operational dashboard.

## What goes into the image?

Think of a shop and the tools used to inspect it. A change to a checkout test
changes the tools. A WooCommerce upgrade changes the shop.

| Item | Purpose | Where it lives |
|---|---|---|
| Application image | Apache, PHP, WordPress, bundled themes including Twenty Twenty-Four, WooCommerce, WPGraphQL and GraphQL for eCommerce | [Application Dockerfile](../../docker/application/Dockerfile) |
| Optional QA image | Python, pytest, HTTPX, Playwright and framework code | [Root Dockerfile](../../Dockerfile) |
| Database and WP-CLI | Store temporary state and initialize the site | Separate Compose services |
| PR image | Prove packaging works before merge | Temporary runner-local tag `wc-pr:<merge-sha>` |
| Main candidate | Identify a verified application build for later use | Private GitHub Container Registry (GHCR) |
| Candidate manifest | Small JSON file linking the commit, run, component versions and exact image | GitHub Actions run artifact |

The application build context is the [application directory](../../docker/application/).
The context is the set of files Docker may use during the build. Its
[allowlist](../../docker/application/.dockerignore) admits just the packaging
script and public version file as copy inputs. The build receives no checkout
credentials, database, local `wp-data`, reports, synthetic customers or QA code.

### How versions are locked

1. The base image digest fixes the upstream distribution, including PHP,
   Apache, the WordPress core and bundled themes. The build checks the
   WordPress and Twenty Twenty-Four versions against [versions.env](../../docker/application/versions.env).
2. [package.sh](../../docker/application/package.sh) downloads each named
   plugin version over HTTPS and verifies its SHA-256 checksum **before**
   extraction. A checksum is a fingerprint of a file's contents. A changed
   archive fails the build even if the filename stays the same.
3. The build records checksums for the packaged WordPress tree. The startup
   check verifies the files that Apache actually serves against that list.

The ordinary [local and CI bootstrap](../../scripts/setup.sh) reads the same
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

[Change-impact analysis](../../.github/scripts/pr_impact.py) emits an application
decision alongside the existing entity matrix. Moves include both old and new
paths. A single packaging input selects the check for the whole PR.

| Example change | Build the shop? | Why |
|---|---|---|
| `docker/application/versions.env` or the application Dockerfile | Yes | May change the delivered files |
| Compose, bootstrap, verification scripts or workflow YAML | Yes | Can change how packaging runs |
| Unknown top-level input or empty diff | Yes | Coverage stays conservative |
| Ordinary files under `EcommerceAPI/` or `tests/`, root QA Dockerfile, `pytest.ini` or root `conftest.py` | No, if these are the only changes | QA-only inputs stay outside the application build |
| Recognized documentation only | No | The mandatory shared CI checks still run |

Open **Actions → Pull Request Validation → Analyze PR change impact**.
When selected, **Application image** runs after the early checks, alongside
the ordinary Smoke path. The [PR gate](../../.github/scripts/pr_quality_gate.py)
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
docker build --platform linux/amd64 --tag wc-local:check docker/application
docker image inspect wc-local:check --format '{{.Id}} {{.Os}}/{{.Architecture}}'
docker run --rm --network none --entrypoint cat wc-local:check /opt/application/versions.env
python scripts/verify_application.py wc-local:check
```

The first inspection prints a **local image ID**. The second shows the packaged
version declarations. The last command checks a working installation and should
end with `Verified served files, WooCommerce REST and GraphQL readiness.`

### What the startup check does

[verify_application.py](../../scripts/verify_application.py) combines the
[existing Compose stack](../../docker-compose.wp.yml) with a
[check-only overlay](../../docker/application/compose.yml).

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

1. In **Settings → Rules → Rulesets** or the existing branch protection rule,
   keep **PR Quality Gate** required for `main`. The conditional application
   job is covered by this gate. Do not require the conditional job separately.
2. Allow GitHub Actions to create a private container package under the account
   or organization that owns the repository. The [candidate workflow](../../.github/workflows/continuous-delivery.yml)
   requests only `contents: read` and `packages: write` for its main-branch job.
   It uses the built-in `GITHUB_TOKEN`. No personal token or repository-wide
   write default is needed for publishing.
3. If the package already exists, open **Packages → the package → Package settings**.
   Confirm **Private** visibility and grant this repository **Write** under
   **Manage Actions access** where needed. Keep visibility private after creation.
   Review the [GHCR permissions guide](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry).

[The publisher](../../.github/scripts/publish_candidate.py) rejects a known
public or internal package before pushing. For a first publication it accepts
a missing package (HTTP 404) and relies on GHCR's private creation default.
It requires a positive private visibility check after pushing. A failed
post-push check can leave a package version without a verified manifest.
Investigate the run before using that version. The workflow never deletes packages.

## Find the exact candidate after a push to main

1. Open **Actions → Build WooCommerce candidate → the run for your commit**.
   Inspect **Verify application readiness**, then the job summary.
2. Download and extract **woocommerce-candidate-…** from **Artifacts**.
   Its `candidate.json` is retained for 30 days subject to repository limits.
   The image itself lives under **Packages → <repository>-woocommerce**.
3. Compare `commit`, `run_id` and `attempt` against the Actions run. Check
   `status` is `candidate`. The tag follows `sha-<full-commit>-<run-id>-<attempt>`.
   Owner and repository names in the GHCR path are lowercase.
4. Use the complete `image` field, for example
   `ghcr.io/example/shop-woocommerce@sha256:<64-hex-digits>`. A tag can move.
   A digest identifies a particular registry manifest. The publishing job pulls
   by digest and compares its local identity with the image it checked.

With Docker already authenticated for private GHCR reads, place the extracted
manifest in your Downloads folder. In PowerShell, from the checkout matching
the candidate commit, run the following.

```powershell
$candidate = Get-Content -Raw "$HOME/Downloads/candidate.json" | ConvertFrom-Json
$candidate | Format-List status, commit, tag, image
docker pull $candidate.image
docker image inspect $candidate.image --format '{{json .Config.Labels}}'
python scripts/verify_application.py $candidate.image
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
- [ ] The candidate workflow is allowed to publish private GHCR packages.

### After merging to main

Open **Actions → Build WooCommerce candidate** for the merged commit.

| Step | Expected evidence |
|---|---|
| Build application image | A successful build tagged `wc-candidate:<main-commit-sha>`. |
| Verify application readiness | Successful versions, REST, GraphQL and served-file checks. |
| Publish verified private candidate | Successful push, private visibility confirmation, pull by digest and matching image IDs. |
| Save candidate manifest | A downloadable `woocommerce-candidate-…` artifact containing `candidate.json`. |

- [ ] The complete candidate workflow succeeds for the intended `main` commit.
- [ ] The package `<repository>-woocommerce` exists under the repository owner's Packages and its visibility is Private.
- [ ] The manifest has `status: candidate`, the correct commit, run ID and attempt, the expected component versions and a complete `sha256` digest.
- [ ] Its `image` field uses the GHCR reference with `@sha256:…`, not just a tag.
- [ ] The existing post-merge Smoke, Integration, Contract and UI workflows remain operational; investigate any failures before progressing.
- [ ] From the matching checkout, pull the exact candidate by digest, compare its revision label with the manifest, and repeat the isolated startup verification using the commands above.

Do not rebuild the image for this last check: the purpose is to prove that the
published candidate can be retrieved and started. Authenticate Docker for
private GHCR reads first. Do not copy tokens into the repository or logs.

If publication or digest verification fails, inspect the failing step and
package permissions/visibility. Do not use an image version without a verified
manifest. If local verification fails, first check the matching checkout,
Docker availability and registry authentication, then investigate the error.

Phase 1 is complete when this evidence is available. The image is a release
candidate, not an approved Production release. No persistent Staging or
Production environment has been deployed. Staging will consume this exact
image reference in Phase 2. Keep the existing automatic post-merge coverage
until the Staging replacement has been implemented and verified.

## What remains future work?

The current workflow finishes after packaging. Staging validation, a Release
Quality Gate, manual deployment approval, promotion of the same digest,
Production-safe checks, monitoring and rollback are future phases. No GitHub
deployment environments are required for these Phase 1 checks.
