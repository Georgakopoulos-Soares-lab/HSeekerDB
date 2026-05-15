#!/usr/bin/env bash
set -euo pipefail
PIDFILE="$HOME/hdnadb-prod/run/hdnadb.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "HDNAdb running: pid $(cat "$PIDFILE")"
else
  echo "HDNAdb is not running"
fi
ss -ltnp 2>/dev/null | grep -E ':(8000|8001)\b' || true
