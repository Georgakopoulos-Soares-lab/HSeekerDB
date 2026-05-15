#!/usr/bin/env bash
set -euo pipefail
APP_DIR="$HOME/hdnadb-prod/app"
VENV="$HOME/hdnadb-prod/.venv"
PORT="${PORT:-8000}"
cd "$APP_DIR"
export DUCKDB_PATH="${DUCKDB_PATH:-$APP_DIR/data/db/hdnadb.duckdb}"
exec "$VENV/bin/uvicorn" backend.production:app --host 0.0.0.0 --port "$PORT" --proxy-headers --forwarded-allow-ips='*' --reload --reload-dir backend
