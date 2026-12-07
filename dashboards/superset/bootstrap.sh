#!/usr/bin/env bash
# Prepare Superset and (re)import the market-monitor dashboard, then start the web server.
# Safe to run on every start: objects are matched by UUID and overwritten from dashboard.py.
set -euo pipefail

: "${SUPERSET_SECRET_KEY:?SUPERSET_SECRET_KEY is not set (see .env.example)}"
: "${SUPERSET_ADMIN_PASSWORD:?SUPERSET_ADMIN_PASSWORD is not set (see .env.example)}"
ADMIN_USER="${SUPERSET_ADMIN_USER:-admin}"
LAKE="${LAKEHOUSE_DUCKDB:-/data/lake.duckdb}"

if [ ! -f "$LAKE" ]; then
    echo "missing $LAKE: run 'uv run python -m analysis.export_duckdb' on the host first" >&2
    exit 1
fi

superset db upgrade
if ! superset fab list-users 2>/dev/null | grep -q "username:${ADMIN_USER} "; then
    superset fab create-admin --username "$ADMIN_USER" --firstname Lakehouse \
        --lastname Admin --email "${ADMIN_USER}@localhost" --password "$SUPERSET_ADMIN_PASSWORD"
fi
superset init

python /app/dashboards/dashboard.py --duckdb "$LAKE" --out /tmp/market_monitor.zip
python /app/dashboards/provision.py /tmp/market_monitor.zip "$ADMIN_USER"

exec /app/docker/entrypoints/run-server.sh
