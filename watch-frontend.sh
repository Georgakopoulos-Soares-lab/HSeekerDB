#!/usr/bin/env bash
# Watches app/frontend/src for changes and rebuilds dist/ automatically.
set -euo pipefail
export PATH="/home/kimopro/miniconda3/envs/tools/bin:$PATH"
FRONTEND_DIR="$HOME/hdnadb-prod/app/frontend"
cd "$FRONTEND_DIR"
exec npx vite build --watch
