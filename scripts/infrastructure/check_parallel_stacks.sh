#!/usr/bin/env bash
# From checkout A run: bash scripts/infrastructure/check_parallel_stacks.sh ../checkout-b
# Run 'make up && make setup' in each checkout first. Use two idle, separately
# configured stacks with distinct published ports and a working Docker daemon.
# This runs real coupon tests against both sites at once. Each checkout keeps its
# own test reports and running services. Use 'make down' in each owner when done.
set -euo pipefail
second=$(cd "${1:?Usage: bash scripts/infrastructure/check_parallel_stacks.sh ../second-checkout}" && pwd -P)
first=$(pwd -P)
[[ $first != "$second" ]] || { echo "Choose two different checkouts." >&2; exit 2; }
# Check that each stack is idle and rejects an attempt to target another project.
for checkout in "$first" "$second"; do
    (cd "$checkout" && make guard-test-lock)
    if (cd "$checkout" && make guard-test-lock COMPOSE_PROJECT_NAME=invalid-project-override) >/dev/null 2>&1; then
        echo "A conflicting command-line project override was accepted in $checkout." >&2
        exit 1
    fi
done

# A MySQL server UUID identifies the database behind each checkout even when
# both installations have the same database name and similar seeded records.
database_id() (
    cd "$1"
    docker compose -f docker-compose.wp.yml exec -T db sh -ec \
        'MYSQL_PWD="$MYSQL_PASSWORD" mysql -u "$MYSQL_USER" -Nse "SELECT @@server_uuid"'
)
a=$(database_id "$first")
b=$(database_id "$second")
[[ -n $a && -n $b && $a != "$b" ]] || { echo "Expected two different MySQL servers." >&2; exit 1; }

run_suite() (
    cd "$1"
    make test-docker DOCKER_INFRA=reuse PYTEST_ARGS='tests/coupons/api/test_get_coupon.py -n 2'
)
run_suite "$first" & first_pid=$!
run_suite "$second" & second_pid=$!
# Wait for both suites even if the first fails, then confirm each checkout
# still reaches its original server. A failing suite or identity check fails this script.
result=0
wait "$first_pid" || result=$?
wait "$second_pid" || result=$?
[[ $(database_id "$first") == "$a" && $(database_id "$second") == "$b" ]]
exit "$result"
