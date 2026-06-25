# syntax=docker/dockerfile:1
# ──────────────────────────────────────────────────────────────────────────────
# HDNAdb — production image for Railway.
#
# Multi-stage:
#   1) node  → compile the Vite/React frontend to static assets
#   2) python → install runtime deps, copy backend + built frontend, serve
#
# The 42GB DuckDB file is NOT in this image. It is fetched at first boot by
# entrypoint.sh from $DB_DOWNLOAD_URL onto a mounted Railway Volume.
# ──────────────────────────────────────────────────────────────────────────────

# ── Stage 1: build frontend ─────────────────────────────────────────────────
FROM node:20-bookworm-slim AS frontend
WORKDIR /build/frontend

# Install deps first (cached unless package*.json change).
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

# Build the SPA → /build/frontend/dist
COPY frontend/ ./
RUN npm run build


# ── Stage 2: python runtime ──────────────────────────────────────────────────
FROM python:3.11-slim-bookworm AS runtime

# curl: download the DB at boot. ca-certificates: TLS. gzip: optional .gz DBs.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates gzip rsync \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Python deps (pinned — duckdb==0.10.3 must match the DB storage format).
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Backend source.
COPY backend/ ./backend/

# Built frontend → exactly where backend/main.py expects it (repo-root/frontend/dist).
COPY --from=frontend /build/frontend/dist ./frontend/dist

# Entrypoint downloads the DB (if absent) then launches uvicorn.
COPY entrypoint.sh ./entrypoint.sh
RUN chmod +x ./entrypoint.sh

# Defaults — overridden by Railway env vars.
#   DUCKDB_PATH points at the mounted volume; DB_DOWNLOAD_URL must be set in Railway.
ENV DUCKDB_PATH=/data/hdnadb_extractions.duckdb \
    PYTHONUNBUFFERED=1 \
    PORT=8000

ENTRYPOINT ["./entrypoint.sh"]
