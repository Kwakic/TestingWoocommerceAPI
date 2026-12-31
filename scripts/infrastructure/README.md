# Local and CI infrastructure scripts

Work here when changing how a WooCommerce environment starts, how a checkout
is protected or how a packaged image is verified. Use **Make from the checkout root**
for everyday operations. The [Docker infrastructure guide](../../docs/ci/README_DOCKER_INFRASTRUCTURE.md)
covers stack configuration, managed and reuse modes, and teardown.

## Choose the implementation

| Implementation | Normal caller | What it owns |
|---|---|---|
| [docker_hub.py](docker_hub.py) | CI, release builds and local rehearsals | Uses an isolated Docker configuration to prepare images with bounded retries. |
| [verify_application.py](verify_application.py) | PR, candidate build and temporary Staging | Starts a disposable shop from an existing image, checks readiness and removes the project. |
| [local_stack.sh](local_stack.sh) | Make lifecycle targets | Named stack configuration in a fresh checkout, port and ownership checks, execution lock, and named QA runner selection. |
| [setup.sh](setup.sh) | `make setup` and the [WooCommerce action](../../.github/actions/setup-woocommerce/action.yml) | WordPress, plugins, test policies and generated credentials. Reads the [application version manifest](../../docker/dev/application/versions.env). |
| [write_env_credentials.sh](write_env_credentials.sh) | Local setup pipeline | Merges generated values into the existing Docker `.env`. Leaves `.env.wamp` alone. |
| [wordpress_urls.sh](wordpress_urls.sh) | `make test-docker` and `make recover-urls` | Saves and restores separate home and site URLs under the owning lock using `.env.wp-url-recovery`. |
| [check_parallel_stacks.sh](check_parallel_stacks.sh) | Developer with two provisioned, idle checkouts | Checks different MySQL identities, runs real coupon tests concurrently in reuse mode and checks both identities again. |

Keep product and customer provisioning in [scripts/data/](../data/README.md).
The ordinary setup script installs components and must never repair
a release candidate.

## Prepare Docker images

Run from the checkout root so Python can find the module and Docker Compose
can read the project definitions. Both commands can download missing images.
Use the first for the ordinary stack or the second for a candidate rehearsal.

```bash
python -m scripts.infrastructure.docker_hub compose
python -m scripts.infrastructure.docker_hub helpers
```

The build workflows also pass `docker build` and its arguments to this module.
Keep registry credentials in the caller's environment. See the [Docker guide](../../docs/ci/README_DOCKER_INFRASTRUCTURE.md)
for authentication and the [GitHub script map](../../.github/scripts/README.md)
for the separate candidate publication checks.

## Packaged application readiness

From the checkout root, use the first command to inspect the arguments.
The second requires Docker Compose and an [already built image](../../docs/ci/README_CONTINUOUS_DELIVERY.md#what-the-startup-check-does).

```bash
python -m scripts.infrastructure.verify_application --help
python -m scripts.infrastructure.verify_application wc-local:check
```

The PR and candidate workflows invoke this module directly. Import Python
helpers from `scripts.infrastructure.verify_application`. It locates
`versions.env` and Compose files from its own location.

| Caller | How it uses `packaged_store()` |
|---|---|
| Local check, PR or candidate build | `verify()` opens a temporary `wc-check-*` shop, checks the packaged files, active components, REST and GraphQL, then exits. |
| [Staging](../staging/deploy.py) | `deploy()` passes a previously pulled image digest with `staging=True`. The `wc-staging-*` shop stays open for bootstrap, authentication and validation. |

Each invocation requests temporary loopback ports and fresh storage. The
verifier checks the Compose configuration before starting services. Once it
attempts startup, it runs `down --volumes` for that project even if validation
fails. Only successful teardown calls the optional `on_removed` callback used
by Staging evidence. A failed check or teardown makes the command fail.
If cleanup fails, match the printed project name against `docker compose ls -a`
before investigating. Leave other checkouts and their volumes alone.

## Working directory

Make and CI invoke the Bash files here directly. Keep fixed resources such as
`versions.env` relative to the script. Keep checkout state such as `.env`, the
URL journal and Compose configuration relative to the caller's checkout.
Changing directories could make a second checkout operate on the wrong stack.

## Bootstrap and credentials

```mermaid
flowchart LR
    M[make setup] --> L[Stack ownership and lock]
    L --> B[Bootstrap]
    A[CI setup action] --> B
    B -->|Local stdout| W[Credential writer]
    W --> E[Docker .env]
    B -->|CI stdout| G[Action captures credentials]
    B -->|stderr| D[Progress and diagnostics]
```

Local Make uses Bash with `pipefail` so either side of the pipeline can stop
setup before seeding. Standard output carries only `WC_KEY`, `WC_SECRET` and
`WP_ADMIN_APP_PASSWORD` assignments. Keep progress on standard error and never
log the credential stream. The writer merges recognized lines as it reads them.
A failed pipeline does not roll back values already written.

## Check or troubleshoot a change

Run from the checkout root with the development environment active.

```bash
# Check the lock without starting the stack
make guard-test-lock

# Parse the bootstrap script without running setup
bash -n scripts/infrastructure/setup.sh

# Exercise fake checkouts, lock ownership, credentials and recovery offline
python -m pytest tests/shared/unit_tests/infrastructure -q
```

If the lock check fails, identify the owning checkout and wait for its work
to finish. If a URL recovery record remains after an interruption, follow
[the recovery procedure](../../docs/ci/README_DOCKER_INFRASTRUCTURE.md#recover-an-interrupted-docker-run)
from the owning checkout. Keep that record until restoration succeeds.

For a **live** parallel check only, provision two independent stacks with
different ports, then run `bash scripts/infrastructure/check_parallel_stacks.sh ../checkout-b`
from checkout A. The check leaves both stacks running. The offline unit tests
use stand-ins for Docker and Make and never require those environments.
