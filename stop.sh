#!/usr/bin/env bash
set -euo pipefail
PIDFILE="$HOME/hdnadb-prod/run/hdnadb.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  kill "$(cat "$PIDFILE")"
  echo "Stopped HDNAdb pid $(cat "$PIDFILE")"
  rm -f "$PIDFILE"
else
  echo "HDNAdb is not running"
fi
