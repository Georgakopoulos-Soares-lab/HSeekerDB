#!/bin/sh
# ──────────────────────────────────────────────────────────────────────────────
# Boot script.
#
# CRITICAL: uvicorn starts FIRST so /health answers immediately. The slow,
# DB-dependent work (~26GB DB download + taxonomy migration) runs in the
# BACKGROUND and is non-fatal — otherwise Railway's healthcheck times out
# while the migration grinds (it never reaches `exec uvicorn`).
#
# /health and SPA static routes need no DB. API DB connections open lazily on
# the first /api/* request, so during the deploy/healthcheck window the
# migration's read-write handle wins the DuckDB single-writer file lock.
# Idempotent: download skipped if file exists; migration skipped if the
# 'domain' column is already present.
# ──────────────────────────────────────────────────────────────────────────────
set -u

DB_PATH="${DUCKDB_PATH:-/data/hdnadb_extractions.duckdb}"
PORT="${PORT:-8000}"
TAXDUMP_DIR="$(dirname "$DB_PATH")/taxdump"

mkdir -p "$(dirname "$DB_PATH")"

# ── Background: DB download + taxonomy migration (non-fatal) ──────────────────
prepare_db() {
  if [ ! -f "$DB_PATH" ]; then
    if [ -n "${DB_DOWNLOAD_URL:-}" ]; then
      echo "[prep] DB missing — downloading from DB_DOWNLOAD_URL ..."
      case "$DB_DOWNLOAD_URL" in
        *.gz)
          curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.gz.partial" "$DB_DOWNLOAD_URL" \
            && mv "$DB_PATH.gz.partial" "$DB_PATH.gz" \
            && echo "[prep] decompressing ..." \
            && gunzip -f "$DB_PATH.gz"
          ;;
        *)
          curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.partial" "$DB_DOWNLOAD_URL" \
            && mv "$DB_PATH.partial" "$DB_PATH"
          ;;
      esac
      if [ -f "$DB_PATH" ]; then
        echo "[prep] DB ready: $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
      else
        echo "[prep] ERROR: DB download failed — skipping migration." >&2
        return 0
      fi
    else
      echo "[prep] WARNING: $DB_PATH not found and DB_DOWNLOAD_URL not set." >&2
      echo "[prep] API will start but DB queries fail until the file is present." >&2
      return 0
    fi
  else
    echo "[prep] Reusing existing DB at $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
  fi

  # Taxonomy migration — only if the 'domain' column is absent.
  if python -c "
import duckdb, sys
try:
    c = duckdb.connect(sys.argv[1], read_only=True)
    c.execute('SELECT domain FROM assembly_metadata LIMIT 1')
    sys.exit(0)
except Exception:
    sys.exit(1)
" "$DB_PATH" 2>/dev/null; then
    echo "[prep] taxonomy columns already present — skipping migration"
    return 0
  fi

  echo "[prep] taxonomy columns absent — downloading taxdump (~400 MB) ..."
  mkdir -p "$TAXDUMP_DIR"
  if ! python -m pipeline.migrations.add_assembly_taxonomy --download-taxdump "$TAXDUMP_DIR"; then
    echo "[prep] ERROR: taxdump download failed — skipping migration." >&2
    return 0
  fi
  echo "[prep] running offline taxonomy migration ..."
  python -m pipeline.migrations.add_assembly_taxonomy \
    --db "$DB_PATH" --taxdump "$TAXDUMP_DIR" --apply \
    || echo "[prep] ERROR: offline migration failed (non-fatal)." >&2
  echo "[prep] running online fill-missing pass ..."
  python -m pipeline.migrations.add_assembly_taxonomy \
    --db "$DB_PATH" --taxdump "$TAXDUMP_DIR" --fill-missing --apply \
    || echo "[prep] WARNING: fill-missing pass failed (non-fatal)." >&2
  echo "[prep] taxonomy migration complete"
}

prepare_db &

echo "[entrypoint] starting uvicorn on 0.0.0.0:$PORT (DB prep running in background)"
exec uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
