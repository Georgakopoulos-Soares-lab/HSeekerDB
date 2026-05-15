#!/usr/bin/env bash
set -euo pipefail
ROOT="$HOME/hdnadb-prod"
TOKEN_FILE="$ROOT/cloudflare/tunnel-token"
PIDFILE="$ROOT/run/cloudflared.pid"
LOGFILE="$ROOT/logs/cloudflared.log"
CLOUDFLARED="$HOME/bin/cloudflared"
mkdir -p "$ROOT/run" "$ROOT/logs" "$ROOT/cloudflare"
if [[ ! -x "$CLOUDFLARED" ]]; then
  echo "cloudflared not found at $CLOUDFLARED" >&2
  exit 1
fi
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "cloudflared already running: pid $(cat "$PIDFILE")"
  exit 0
fi
if [[ ! -s "$TOKEN_FILE" ]]; then
  echo "Missing tunnel token file: $TOKEN_FILE" >&2
  echo "Create a Cloudflare Tunnel for http://localhost:8000 and save its token there." >&2
  exit 2
fi
TOKEN="$(tr -d '\n\r' < "$TOKEN_FILE")"
nohup "$CLOUDFLARED" tunnel --no-autoupdate run --token "$TOKEN" >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
sleep 2
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "cloudflared started: pid $(cat "$PIDFILE")"
else
  echo "cloudflared failed to start; see $LOGFILE" >&2
  exit 1
fi
