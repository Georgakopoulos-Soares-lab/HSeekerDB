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
  if [ -z "${DB_DOWNLOAD_URL:-}" ]; then
    echo "FATAL: $DB_PATH not found and DB_DOWNLOAD_URL is not set." >&2
    echo "       Set DB_DOWNLOAD_URL to the object-storage URL of the .duckdb (or .duckdb.gz)." >&2
    exit 1
  fi

  echo "[entrypoint] DB missing — downloading from DB_DOWNLOAD_URL ..."
  case "$DB_DOWNLOAD_URL" in
    *.gz)
      # Stream-decompress to avoid holding both the .gz and the raw file? No —
      # write .gz then gunzip so a partial/interrupted download is never mistaken
      # for a complete DB. Volume must fit (gz + raw) transiently.
      curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.gz.partial" "$DB_DOWNLOAD_URL"
      mv "$DB_PATH.gz.partial" "$DB_PATH.gz"
      echo "[entrypoint] decompressing ..."
      gunzip -f "$DB_PATH.gz"   # produces $DB_PATH, removes the .gz
      ;;
    *)
      curl -fSL --retry 5 --retry-delay 10 -o "$DB_PATH.partial" "$DB_DOWNLOAD_URL"
      mv "$DB_PATH.partial" "$DB_PATH"
      ;;
  esac
  echo "[entrypoint] DB ready: $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
else
  echo "[entrypoint] Reusing existing DB at $DB_PATH ($(du -h "$DB_PATH" | cut -f1))"
fi

echo "[entrypoint] starting uvicorn on 0.0.0.0:$PORT"
exec uvicorn backend.main:app --host 0.0.0.0 --port "$PORT"
