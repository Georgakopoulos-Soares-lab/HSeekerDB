#!/usr/bin/env bash
set -euo pipefail
ROOT="$HOME/hdnadb-prod"

PIDFILE="$ROOT/run/hdnadb.pid"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  kill "$(cat "$PIDFILE")"
  echo "Stopped HDNAdb pid $(cat "$PIDFILE")"
  rm -f "$PIDFILE"
else
  echo "HDNAdb is not running"
fi

FE_PIDFILE="$ROOT/run/frontend-watch.pid"
if [[ -s "$FE_PIDFILE" ]] && kill -0 "$(cat "$FE_PIDFILE")" 2>/dev/null; then
  kill "$(cat "$FE_PIDFILE")"
  echo "Stopped frontend watcher pid $(cat "$FE_PIDFILE")"
  rm -f "$FE_PIDFILE"
else
  echo "Frontend watcher is not running"
fi
