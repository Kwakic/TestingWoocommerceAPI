# Local and CI infrastructure scripts

Work here when changing the shell code that prepares a WooCommerce environment,
protects a checkout or recovers its URLs. Use **Make from the checkout root**
for everyday operations. The [Docker infrastructure guide](../../docs/ci/README_DOCKER_INFRASTRUCTURE.md)
covers stack configuration, managed and reuse modes, and teardown.

## Choose the implementation

| Implementation | Normal caller | What it owns |
|---|---|---|
| [local_stack.sh](local_stack.sh) | Make lifecycle targets | Named stack configuration in a fresh checkout, port and ownership checks, execution lock, and named QA runner selection. |
| [setup.sh](setup.sh) | `make setup` and the [WooCommerce action](../../.github/actions/setup-woocommerce/action.yml) | WordPress, plugins, test policies and generated credentials. Reads the [application version manifest](../../docker/dev/application/versions.env). |
| [write_env_credentials.sh](write_env_credentials.sh) | Local setup pipeline | Merges generated values into the existing Docker `.env`. Leaves `.env.wamp` alone. |
| [wordpress_urls.sh](wordpress_urls.sh) | `make test-docker` and `make recover-urls` | Saves and restores separate home and site URLs under the owning lock using `.env.wp-url-recovery`. |
| [check_parallel_stacks.sh](check_parallel_stacks.sh) | Developer with two provisioned, idle checkouts | Checks different MySQL identities, runs real coupon tests concurrently in reuse mode and checks both identities again. |

Keep product and user provisioning in the existing `scripts/seed_test_*.sh`
scripts. [Packaged application readiness](../verify_application.py) has its own
deployment lifecycle. The ordinary setup script installs components and must
never repair a release candidate.

## Why the original paths still exist

Make, CI and existing runbooks can keep calling `bash scripts/<name>.sh`.
Each file launches its counterpart here with `exec` and `"$@"`. That preserves
the argument boundaries, working directory, standard streams and exit code.
Run these commands in Bash. Sourcing a launcher would replace your shell.

Locate fixed resources such as `versions.env` relative to the implementation.
Keep checkout state such as `.env`, the URL journal and Compose configuration
relative to the caller's checkout. Changing directories in a launcher could
make a second checkout operate on the wrong stack.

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

# Parse a launcher and its implementation without running setup
bash -n scripts/setup.sh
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
