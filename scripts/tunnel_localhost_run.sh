#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PORT:-8000}"
KNOWN_HOSTS_FILE="${KNOWN_HOSTS_FILE:-$ROOT_DIR/.localhost_run_known_hosts}"

cat <<MSG
Opening a public tunnel to http://127.0.0.1:${PORT}

Keep this terminal open while collaborators use the link.
The public HTTPS URL will appear below after localhost.run connects.
MSG

exec ssh \
  -o ExitOnForwardFailure=yes \
  -o ServerAliveInterval=60 \
  -o ServerAliveCountMax=3 \
  -o StrictHostKeyChecking=accept-new \
  -o "UserKnownHostsFile=${KNOWN_HOSTS_FILE}" \
  -R "80:127.0.0.1:${PORT}" \
  nokey@localhost.run
