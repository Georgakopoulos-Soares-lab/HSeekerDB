#!/usr/bin/env bash
set -euo pipefail
PIDFILE="$HOME/hdnadb-prod/run/cloudflared.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "cloudflared running: pid $(cat "$PIDFILE")"
  ps -fp "$(cat "$PIDFILE")"
else
  echo "cloudflared is not running"
fi
tail -n 20 "$HOME/hdnadb-prod/logs/cloudflared.log" 2>/dev/null || true
