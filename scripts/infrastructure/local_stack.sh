#!/usr/bin/env bash
# Called by Make from the checkout root. Use 'make configure-stack' to assign a
# new worktree its own project and ports. 'make guard-test-lock' checks whether
# that project is busy. Lifecycle targets such as 'make up' and 'make test-docker'
# hold the lock while the requested Make recipe operates on the selected stack.
set -euo pipefail
default_project=wc-testing-woocommerce-api

fail() { echo "[ERROR] $*" >&2; exit 2; }
valid_port() { [[ $1 =~ ^[1-9][0-9]{0,4}$ ]] && (( $1 <= 65535 )); }

if [[ $1 == configure ]]; then
    [[ ${STACK_ID:-} =~ ^[a-z0-9][a-z0-9_-]{0,39}$ ]] || fail "Use STACK_ID with 1-40 lowercase letters, digits, underscores or hyphens."
    valid_port "${WP_PORT:-}" && valid_port "${MYSQL_HOST_PORT:-}" && [[ $WP_PORT != "$MYSQL_HOST_PORT" ]] ||
        fail "Set distinct WP_PORT and MYSQL_HOST_PORT values between 1 and 65535."
    [[ ! -e .env && ! -d wp-data ]] || fail "Configure a fresh checkout before make up or ensure-env. Its existing files have been preserved."
    # Build the new checkout's .env privately, including the host-facing MySQL
    # port that direct pytest will use. Configuration starts no containers.
    umask 077
    settings=$(mktemp .env.stack.XXXXXX)
    trap 'rm -f "$settings"' EXIT
    sed "s/^DB_PORT=.*/DB_PORT=$MYSQL_HOST_PORT/" .env.example > "$settings"
    printf '\nCOMPOSE_PROJECT_NAME=%s-%s\nWP_PORT=%s\nMYSQL_HOST_PORT=%s\nSTACK_BIND_PREFIX=127.0.0.1:\n' "$default_project" "$STACK_ID" "$WP_PORT" "$MYSQL_HOST_PORT" >> "$settings"
    # An exclusive link publishes the complete file only if .env is still absent.
    ln "$settings" .env
    echo "[OK] Configured $default_project-$STACK_ID (WordPress $WP_PORT, MySQL $MYSQL_HOST_PORT)."
    exit 0
fi

# Read only the three public infrastructure settings. Never evaluate .env as code.
setting() { if [[ -f .env ]]; then sed -n "s/^$1=//p" .env | tr -d '\r'; fi; }
project=$(setting COMPOSE_PROJECT_NAME)
project=${project:-$default_project}
if [[ ${COMPOSE_PROJECT_NAME+x} && $COMPOSE_PROJECT_NAME != "$project" ]]; then
    fail "COMPOSE_PROJECT_NAME disagrees with this checkout's .env."
fi
export COMPOSE_PROJECT_NAME=$project
[[ $COMPOSE_PROJECT_NAME =~ ^[a-z0-9][a-z0-9_-]{0,100}$ ]] || fail "Invalid Compose project in .env."
configured_wp=$(setting WP_PORT)
configured_mysql=$(setting MYSQL_HOST_PORT)
if [[ -n ${STACK_ID:-} && $COMPOSE_PROJECT_NAME != "$default_project-$STACK_ID" ]] ||
   [[ -n ${WP_PORT:-} && $WP_PORT != "${configured_wp:-8080}" ]] ||
   [[ -n ${MYSQL_HOST_PORT:-} && $MYSQL_HOST_PORT != "${configured_mysql:-3306}" ]]; then
    fail "Use make configure-stack in a fresh checkout to persist its identity and ports."
fi
export WP_PORT=${configured_wp:-8080} MYSQL_HOST_PORT=${configured_mysql:-3306}
valid_port "$WP_PORT" && valid_port "$MYSQL_HOST_PORT" && [[ $WP_PORT != "$MYSQL_HOST_PORT" ]] || fail "Invalid published ports in .env."

if [[ $project != "$default_project" ]]; then
    [[ -n $configured_wp && -n $configured_mysql ]] || fail "Named stacks require two persisted published ports."
    [[ ${STACK_BIND_PREFIX-127.0.0.1:} == 127.0.0.1: && $(setting STACK_BIND_PREFIX) == 127.0.0.1: ]] ||
        fail "Named stacks require STACK_BIND_PREFIX=127.0.0.1: in the checkout and shell."
    export STACK_BIND_PREFIX=127.0.0.1:
elif [[ $WP_PORT != 8080 || $MYSQL_HOST_PORT != 3306 ]]; then
    fail "Custom published ports require a configured named stack."
fi

# Windows' Public directory is shared by Git Bash and native Python. /tmp is
# shared by local checkouts on POSIX. Every process uses the same project key.
shared=/tmp
if [[ -n ${PUBLIC:-} ]]; then shared=$(cygpath -u "$PUBLIC"); fi
parent="$shared/ecommerceapi-$COMPOSE_PROJECT_NAME"
lock="$parent/.test-execution.lock"
# Status is a snapshot for diagnostics. A lifecycle command must still acquire
# the lock itself. Atomic mkdir allows only one contender to proceed.
if [[ $1 == status ]]; then
    [[ ! -d .test-execution.lock && ! -d $lock ]] || fail "An execution owns $lock."
    exit 0
fi
if ! (umask 000; mkdir -m 1777 "$parent") 2>/dev/null && [[ ! -d $parent ]]; then
    fail "Cannot create the shared lock directory $parent."
fi
if [[ -d .test-execution.lock ]] || ! mkdir "$lock" 2>/dev/null; then
    echo "[ERROR] Another execution owns the environment lock ($lock)." >&2
    if [[ -f "$lock/owner.txt" ]]; then cat "$lock/owner.txt" >&2; fi
    exit 2
fi
token="make-$$-$RANDOM"
# Release only our token and preserve the Make/pytest exit code. Report a
# release failure as an error even when the wrapped command succeeded.
release() {
    result=$?
    trap - EXIT INT TERM
    if ! { grep -Fqx "token=$token" "$lock/owner.txt" &&
           rm -f "$lock/owner.txt" "$lock/runner.iid" && rmdir "$lock"; }; then
        echo "[ERROR] Could not safely release $lock." >&2
        if [[ $result == 0 ]]; then result=2; fi
    fi
    exit "$result"
}
printf 'token=%s\npid=%s\ncheckout=%s\n' "$token" "$$" "$PWD" > "$lock/owner.txt" || { rmdir "$lock"; exit 2; }
trap release EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

export WC_STACK_LOCK_TOKEN=$token WC_STACK_LOCK_OWNER="$lock/owner.txt"
if [[ -e .env.wp-url-recovery && $1 != recover-urls ]]; then
    fail "Unresolved WordPress URLs in this checkout. Follow the recovery guide and run make recover-urls."
fi

# Compose also labels stacks created before configure-stack was introduced.
# Check all project containers before provisioning, reusing or removing them.
compose=(docker compose -f docker-compose.wp.yml)
if [[ $project != "$default_project" ]]; then
    # Compose itself compares the effective service models. Replacing exactly
    # the two port lists must leave every service hash unchanged.
    actual_model=$("${compose[@]}" config --hash '*') || fail "Invalid Compose configuration."
    loopback_model=$("${compose[@]}" -f - config --hash '*' <<EOF
services:
  wordpress:
    ports: !override ["127.0.0.1:$WP_PORT:80"]
  db:
    ports: !override ["127.0.0.1:$MYSQL_HOST_PORT:3306"]
EOF
    ) || fail "Cannot verify named bindings (Docker Compose 2.24.4+ required)."
    [[ $(sort <<< "$actual_model") == "$(sort <<< "$loopback_model")" ]] ||
        fail "Rendered Compose ports differ from the required loopback bindings."
fi
ids=$("${compose[@]}" ps --all --quiet)
checkout=$(pwd -P)
normalize_dir() {
    if [[ -n ${MSYSTEM:-} || ${OS:-} == Windows_NT ]]; then
        cygpath -am "$1" | tr '[:upper:]' '[:lower:]'
    else
        printf '%s\n' "$1"
    fi
}
# Check ownership in both directions. A checkout with a running or stopped
# WordPress container may have lost its original .env. Conversely, a second
# checkout may have copied the first one's project name. In either case, stop
# before provisioning or tearing down someone else's stack.
origin_dir=$(normalize_dir "$checkout")
sites=$(docker ps -a --filter label=com.docker.compose.service=wordpress \
    --format '{{.Label "com.docker.compose.project"}}\t{{.Label "com.docker.compose.project.working_dir"}}')
while IFS=$'\t' read -r other_project other_dir; do
    if [[ -n $other_dir && $other_project != "$COMPOSE_PROJECT_NAME" && $(normalize_dir "$other_dir") == "$origin_dir" ]]; then
        fail "This checkout already hosts $other_project. Restore its .env before changing its WordPress files."
    fi
done <<< "$sites"
for id in $ids; do
    owner=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$id")
    [[ $(normalize_dir "$owner") == "$origin_dir" ]] ||
        fail "Compose project $COMPOSE_PROJECT_NAME already belongs to $owner. Use its checkout or configure a different project."
done
# A live run needs matching published ports. Teardown can still remove an
# owned stack with stale port settings after the checkout checks above pass.
if [[ $1 != down && $1 != clean ]]; then
    for binding in "wordpress:80:$WP_PORT" "db:3306:$MYSQL_HOST_PORT"; do
        IFS=: read -r service internal published <<< "$binding"
        service_id=$("${compose[@]}" ps -q "$service")
        if [[ -n $service_id && $project != "$default_project" ]]; then
            bindings=$(docker inspect -f '{{range $p,$v := .NetworkSettings.Ports}}{{range $v}}{{println $p .HostIp .HostPort}}{{end}}{{end}}' "$service_id")
            [[ $bindings == "$internal/tcp 127.0.0.1 $published" ]] ||
                fail "$service does not exclusively publish the required loopback binding."
        elif [[ -n $service_id ]]; then
            actual=$("${compose[@]}" port "$service" "$internal")
            [[ ${actual##*:} == "$published" ]] || fail "$service publishes $actual, expected port $published. Check this checkout's .env."
        fi
    done
fi

if [[ $COMPOSE_PROJECT_NAME != "$default_project" ]]; then
    export WC_NAMED_LOCAL_STACK=1
fi
if [[ $1 == recover-urls ]]; then
    bash "$(dirname "${BASH_SOURCE[0]}")/wordpress_urls.sh" restore
    exit
fi
export TEST_EXECUTION_LOCK_HELD_BY_MAKE=1
export STACK_RUNNER_IMAGE=ecommerceapi-test-runner
# The default stack uses the developer's prebuilt image. Named stacks build
# from this checkout and run by image ID so concurrent builds use their own code.
if [[ $1 == test-docker && $COMPOSE_PROJECT_NAME != "$default_project" ]]; then
    docker build -f docker/qa/Dockerfile --iidfile "$lock/runner.iid" -t "ecommerceapi-test-runner:$COMPOSE_PROJECT_NAME" .
    STACK_RUNNER_IMAGE=$(cat "$lock/runner.iid")
fi
shift
# Command-line Make variables propagate through MAKEFLAGS. Pin the verified
# selection on the recursive invocation as well as in its shell environment.
"$@" COMPOSE_PROJECT_NAME="$COMPOSE_PROJECT_NAME" WP_PORT="$WP_PORT" \
    MYSQL_HOST_PORT="$MYSQL_HOST_PORT" STACK_RUNNER_IMAGE="$STACK_RUNNER_IMAGE" \
    TEST_EXECUTION_LOCK_HELD_BY_MAKE=1
