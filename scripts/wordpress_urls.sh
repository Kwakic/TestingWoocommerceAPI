#!/usr/bin/env bash
# Save or restore two independent WordPress options while Make owns this stack.
# No credentials go into the checkout-local journal. Never source its contents.
set -euo pipefail
fail() { echo "[ERROR] $*" >&2; exit 2; }
record=.env.wp-url-recovery
[[ -n ${WC_STACK_LOCK_TOKEN:-} && -f ${WC_STACK_LOCK_OWNER:-} ]] &&
    grep -Fqx "token=$WC_STACK_LOCK_TOKEN" "$WC_STACK_LOCK_OWNER" &&
    grep -Fqx "checkout=$PWD" "$WC_STACK_LOCK_OWNER" || fail "Use the lock-owning Make target."

compose=(docker compose -f docker-compose.wp.yml)
db=$("${compose[@]}" ps -q db)
site=$("${compose[@]}" ps -q wordpress)
[[ -n $db && -n $site ]] || fail "Recovery requires the original running database and WordPress containers."
wp() { MSYS_NO_PATHCONV=1 "${compose[@]}" run --rm --no-deps -T wpcli wp option "$@" --allow-root; }
read_url() {
    local value
    value=$(wp get "$1") || return 1
    value=${value%$'\r'}
    [[ $value == http://* || $value == https://* ]] && [[ $value != *[$'\r\n']* ]] || return 1
    printf '%s' "$value"
}

case "$1" in
    save)
        [[ ! -e $record ]] || fail "Resolve the previous WordPress URL record first."
        home=$(read_url home) && siteurl=$(read_url siteurl) || fail "Cannot read both original site URLs."
        umask 077
        tmp=$(mktemp "$record.tmp.XXXXXX")
        trap 'rm -f "$tmp"' EXIT
        printf '%s\n' "$COMPOSE_PROJECT_NAME" "$db" "$site" "$home" "$siteurl" > "$tmp"
        ln "$tmp" "$record" || fail "Could not exclusively publish the recovery record."
        ;;
    restore)
        [[ -f $record && ! -L $record ]] || fail "Missing or invalid recovery record."
        mapfile -t saved < "$record"
        [[ ${#saved[@]} == 5 && ${saved[0]} == "$COMPOSE_PROJECT_NAME" &&
           ${saved[1]} == "$db" && ${saved[2]} == "$site" ]] || fail "Recovery belongs to a different stack or container generation."
        for value in "${saved[@]:3}"; do
            [[ $value == http://* || $value == https://* ]] || fail "Invalid saved WordPress URL."
        done
        network=$(docker network ls -q --filter "label=com.docker.compose.project=$COMPOSE_PROJECT_NAME" --filter label=com.docker.compose.network=default)
        [[ -n $network && $network != *$'\n'* ]] || fail "Cannot identify the project network."
        peers=$(docker network inspect -f '{{range $id,$c := .Containers}}{{println $id}}{{end}}' "$network")
        while read -r peer; do
            [[ -z $peer || $peer == "$db" || $peer == "$site" ]] ||
                fail "Another container is attached to the stack. Inspect its owner before recovery."
        done <<< "$peers"
        wp update home "${saved[3]}" >/dev/null
        wp update siteurl "${saved[4]}" >/dev/null
        [[ $(read_url home) == "${saved[3]}" && $(read_url siteurl) == "${saved[4]}" ]] ||
            fail "WordPress URL readback failed. The recovery record has been retained."
        rm -- "$record"
        ;;
    *) fail "Expected save or restore." ;;
esac
