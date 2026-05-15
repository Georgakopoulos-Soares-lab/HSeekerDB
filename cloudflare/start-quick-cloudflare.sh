#!/usr/bin/env bash
set -euo pipefail
ROOT="$HOME/hdnadb-prod"
PIDFILE="$ROOT/run/cloudflared-quick.pid"
LOGFILE="$ROOT/logs/cloudflared-quick.log"
CLOUDFLARED="$HOME/bin/cloudflared"
mkdir -p "$ROOT/run" "$ROOT/logs"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "quick cloudflared already running: pid $(cat "$PIDFILE")"
  exit 0
fi
: > "$LOGFILE"
nohup "$CLOUDFLARED" tunnel --no-autoupdate --url http://localhost:8000 >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
sleep 6
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "quick cloudflared started: pid $(cat "$PIDFILE")"
  grep -Eo 'https://[-a-zA-Z0-9.]+\.trycloudflare\.com' "$LOGFILE" | tail -1 || true
else
  echo "quick cloudflared failed; see $LOGFILE" >&2
  exit 1
fi
