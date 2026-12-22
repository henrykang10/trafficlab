#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
test -s output/hourly.csv || python3 traffic.py
export LC_ALL=C
case "${1:-local}" in
local) awk -f mapper.awk output/stream.csv | sort | awk -f reducer.awk > output/local.csv ;;
hadoop) docker compose run --rm -T hadoop > output/hadoop.csv ;;
*) echo 'Use local or hadoop' >&2; exit 2 ;;
esac
tail -n +2 output/hourly.csv | diff -u - "output/${1:-local}.csv"
echo "PASS: all road/hour totals agree with SQLite"
