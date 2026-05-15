#!/usr/bin/env bash
set -euo pipefail
PIDFILE="$HOME/hdnadb-prod/run/cloudflared.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  kill "$(cat "$PIDFILE")"
  rm -f "$PIDFILE"
  echo "cloudflared stopped"
else
  echo "cloudflared is not running"
fi
