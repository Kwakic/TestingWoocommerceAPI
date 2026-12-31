#!/usr/bin/env bash
# Keep existing Bash callers on the same working directory and streams.
exec "$BASH" "$(dirname "${BASH_SOURCE[0]}")/infrastructure/check_parallel_stacks.sh" "$@"
