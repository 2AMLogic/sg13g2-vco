#!/usr/bin/env bash
# Print the report directory only after all four tuning requests finish their dry runs.
set -eu
cd "$(dirname "$0")"
pin=$(cat ../../../../.github/klt-version)
reports=$(mktemp -d)
for request in request-stage3-rail{2p970,3p630}-{tneg40p27,hot125}.json; do
  uvx --from "klayout-tools==$pin" klt sim "$request" --backend batch --dry-run \
    --max-units-per-job 55 --format json > "$reports/$request" || {
    result=$?
    echo "Dry run failed for $request (exit $result). See $reports/$request" >&2
    exit "$result"
  }
done
printf '%s\n' "$reports"
