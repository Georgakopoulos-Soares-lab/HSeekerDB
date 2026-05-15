#!/usr/bin/env bash
set -euo pipefail
PIDFILE="$HOME/hdnadb-prod/run/cloudflared-quick.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  kill "$(cat "$PIDFILE")"
  rm -f "$PIDFILE"
  echo "quick cloudflared stopped"
else
  echo "quick cloudflared is not running"
fi
