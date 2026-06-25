#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8000}"
HOST="${HOST:-127.0.0.1}"
CONDA_EXE="${CONDA_EXE:-/opt/miniconda3/bin/conda}"
CONDA_ENV="${CONDA_ENV:-hdnadb}"

cd "$ROOT_DIR"

if [[ ! -x "$CONDA_EXE" ]]; then
  echo "Conda executable not found at $CONDA_EXE" >&2
  echo "Set CONDA_EXE=/path/to/conda and try again." >&2
  exit 1
fi

BUILD_FRONTEND="${BUILD_FRONTEND:-0}"

if [[ "$BUILD_FRONTEND" == "1" && -x "frontend/node_modules/.bin/vite" ]]; then
  (cd frontend && ./node_modules/.bin/tsc -b && ./node_modules/.bin/vite build)
elif [[ ! -f "frontend/dist/index.html" && -x "frontend/node_modules/.bin/vite" ]]; then
  (cd frontend && ./node_modules/.bin/tsc -b && ./node_modules/.bin/vite build)
elif [[ ! -f "frontend/dist/index.html" ]]; then
  echo "frontend/dist is missing and frontend/node_modules is unavailable." >&2
  echo "Build the frontend first, then rerun this script." >&2
  exit 1
else
  echo "Using existing frontend/dist build. Set BUILD_FRONTEND=1 to rebuild." >&2
fi

exec "$CONDA_EXE" run --no-capture-output -n "$CONDA_ENV" \
  python -m uvicorn backend.production:app --host "$HOST" --port "$PORT"
