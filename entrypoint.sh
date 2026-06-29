#!/bin/sh
# ──────────────────────────────────────────────────────────────────────────────
# Boot script: ensure the DuckDB file is present on the mounted volume, then
# launch the API/SPA server. Idempotent — the download only runs when the file
# is missing, so restarts and redeploys reuse the existing volume copy.
# ──────────────────────────────────────────────────────────────────────────────
set -eu

DB_PATH="${DUCKDB_PATH:-/data/hdnadb_extractions.duckdb}"
PORT="${PORT:-8000}"

mkdir -p "$(dirname "$DB_PATH")"

if [ ! -f "$DB_PATH" ]; then
  if [ -n "${DB_DOWNLOAD_URL:-}" ]; then
    echo "[entrypoint] DB missing — downloading from DB_DOWNLOAD_URL ..."
    case "$DB_DOWNLOAD_URL" in
      *.gz)
        curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.gz.partial" "$DB_DOWNLOAD_URL"
        mv "$DB_PATH.gz.partial" "$DB_PATH.gz"
        echo "[entrypoint] decompressing ..."
        gunzip -f "$DB_PATH.gz"
        ;;
      *)
        curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.partial" "$DB_DOWNLOAD_URL"
        mv "$DB_PATH.partial" "$DB_PATH"
        ;;
    esac
    echo "[entrypoint] DB ready: $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
  else
    echo "[entrypoint] WARNING: $DB_PATH not found and DB_DOWNLOAD_URL not set." >&2
    echo "[entrypoint] API will start but DB queries will fail until the file is present." >&2
  fi
else
  echo "[entrypoint] Reusing existing DB at $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
fi

# ── Taxonomy migration (idempotent — only runs if 'domain' column is absent) ──
TAXDUMP_DIR="$(dirname "$DB_PATH")/taxdump"
if python -c "
import duckdb, sys
try:
    c = duckdb.connect(sys.argv[1], read_only=True)
    c.execute('SELECT domain FROM assembly_metadata LIMIT 1')
    sys.exit(0)
except Exception:
    sys.exit(1)
" "$DB_PATH" 2>/dev/null; then
  echo "[entrypoint] taxonomy columns already present — skipping migration"
else
  echo "[entrypoint] taxonomy columns absent — downloading taxdump (~400 MB) ..."
  mkdir -p "$TAXDUMP_DIR"
  python -m pipeline.migrations.add_assembly_taxonomy --download-taxdump "$TAXDUMP_DIR"
  echo "[entrypoint] running offline taxonomy migration ..."
  python -m pipeline.migrations.add_assembly_taxonomy \
    --db "$DB_PATH" --taxdump "$TAXDUMP_DIR" --apply
  echo "[entrypoint] offline migration done — running online fill-missing pass ..."
  python -m pipeline.migrations.add_assembly_taxonomy \
    --db "$DB_PATH" --taxdump "$TAXDUMP_DIR" --fill-missing --apply || true
  echo "[entrypoint] taxonomy migration complete"
fi

echo "[entrypoint] starting uvicorn on 0.0.0.0:$PORT"
exec uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
