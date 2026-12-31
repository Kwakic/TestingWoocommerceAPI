# Baseline test data

Put setup scripts here when several tests need the same records before pytest
starts. These records belong to the environment. For data that a single test
creates and removes, use the existing [factories, provisioners and cleanup
fixtures](../../docs/development/README_TEST_DATA_ARCHITECTURE.md). Never register
a shared seed ID for test cleanup.

## Who runs the seeders?

| Caller | Products | UI customers |
|---|---|---|
| Local `make setup` | Always, after WordPress setup succeeds | Always, with values exported from the checkout's Docker `.env` |
| [WooCommerce setup action](../../.github/actions/setup-woocommerce/action.yml) | Always when the action runs | Only with `seed_ui_users: true`, requested by [the UI workflow](../../.github/workflows/ui.yml) |
| Temporary Staging | Uses a [separate bootstrap](../../docker/devops/environments/staging/bootstrap.php) | Uses its own disposable credentials |

Make and CI invoke the original `scripts/seed_test_*.sh` files. Those launchers
forward to the implementations here. The launcher finds its implementation
relative to itself, while Docker Compose looks for `docker-compose.wp.yml`
in the calling directory. Run from the checkout root.

## What a repeat run changes

[Product seeding](seed_test_products.sh) looks up each product by SKU, its
stable catalogue identifier. These are the defaults for a **new** product.

| Product | SKU | Initial price | Featured image |
|---|---|---:|---|
| UI Seed - Album | `ui-seed-album` | 15.00 | `ui-seed-album.jpg` |
| UI Seed - Beanie | `ui-seed-beanie` | 18.00 | `ui-seed-beanie.jpg` |
| UI Seed - Hoodie | `ui-seed-hoodie` | 45.00 | `ui-seed-hoodie.jpg` |

An existing SKU keeps its ID and price. The script refreshes both descriptions
and checks the featured image, attachment metadata and physical file. It
imports a replacement if any of these are missing. The [repository images](../../tests/ui/data/images/)
are mounted read-only at `/seed-images` during import.

[Customer seeding](seed_test_users.sh) requires all nine values below before
it contacts WordPress. Supply dedicated test accounts only. It looks up each
username, creates missing accounts and **updates the email, password and
display name of existing accounts**. Use distinct usernames for each role.

| Customer | Username | Email | Password |
|---|---|---|---|
| A, checkout | `UI_CUSTOMER_USERNAME` | `UI_CUSTOMER_EMAIL` | `UI_CUSTOMER_PASSWORD` |
| B, address entry | `UI_CUSTOMER_NO_ADDRESS_USERNAME` | `UI_CUSTOMER_NO_ADDRESS_EMAIL` | `UI_CUSTOMER_NO_ADDRESS_PASSWORD` |
| C, mutable profile | `UI_CUSTOMER_PROFILE_USERNAME` | `UI_CUSTOMER_PROFILE_EMAIL` | `UI_CUSTOMER_PROFILE_PASSWORD` |

Each run restores A's baseline billing and shipping fields so checkout tests
can run independently. B starts without an address on creation. Reseeding
leaves existing addresses on B and C in place. A test that needs an empty
address must establish that precondition in its own setup.

## Run and troubleshoot

Use the [local Docker setup procedure](../../docs/ci/README_DOCKER_INFRASTRUCTURE.md)
for normal provisioning. To repair only one part of an already bootstrapped,
idle test shop, first confirm the checkout, Compose project and `WP_PORT`.
Run the appropriate command in Bash with the same environment as setup.
The customer command requires the nine variables already exported.

```bash
bash scripts/data/seed_test_products.sh
bash scripts/data/seed_test_users.sh
```

These commands change the selected test database. Neither script writes
`.env`. Avoid shell tracing because WP-CLI receives password arguments.

| Symptom | First check |
|---|---|
| Missing UI image fixture | Verify all three JPEGs in `tests/ui/data/images/` before retrying. |
| Product has a broken thumbnail | Check the WordPress uploads directory and the read-only fixture mount. On Git Bash, the script converts the host path with `cygpath`. |
| Required customer value missing | Check the named variable in the setup environment without printing the secret. |
| Login fails after a rerun | Confirm the UI job and setup use the same test account and password source. |

## Extend the baseline

Choose a unique, stable lookup key and define which fields a rerun may
overwrite. Keep product images in the existing fixture directory. Cover both
creation and reuse in [the offline tests](../../tests/shared/unit_tests/test_data_infrastructure/).
Run them from the repository root with the development environment active.

```bash
python -m pytest tests/shared/unit_tests/test_data_infrastructure -q
```

The seeding tests use temporary checkouts, synthetic accounts and a simulated
Docker command. They exercise the Bash files without connecting to a shop.
