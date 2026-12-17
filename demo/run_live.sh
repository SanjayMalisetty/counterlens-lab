#!/bin/sh
# Run from anywhere in this checkout. Never replace the recorded demo.
set -eu
cd "$(dirname "$0")/.."
export PYTHONPATH=src
out="private/postgres-$(date +%Y%m%d-%H%M%S)-$$"
for tool in postgres pg_ctl initdb; do
    command -v "$tool" >/dev/null || { echo "Missing PostgreSQL tool: $tool" >&2; exit 1; }
done
.venv/bin/python experiments/live_postgres.py "$out"
.venv/bin/python demo/build.py --run "$out"
printf 'Open %s/%s/CounterLens.html\n' "$PWD" "$out"
