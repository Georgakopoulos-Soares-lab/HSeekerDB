#!/usr/bin/env bash
set -euo pipefail
ROOT="$HOME/hdnadb-prod"
PORT="${PORT:-8000}"
PIDFILE="$ROOT/run/hdnadb.pid"
LOGFILE="$ROOT/logs/hdnadb.log"
mkdir -p "$ROOT/run" "$ROOT/logs"
if [[ -s "$PIDFILE" ]] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "HDNAdb already running: pid $(cat "$PIDFILE")"
  exit 0
fi
nohup env PORT="$PORT" "$ROOT/start.sh" >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
sleep 1
if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
  echo "HDNAdb started on port $PORT: pid $(cat "$PIDFILE")"
else
  echo "HDNAdb failed to start; see $LOGFILE" >&2
  exit 1
fi

# Frontend watcher
FE_PIDFILE="$ROOT/run/frontend-watch.pid"
FE_LOGFILE="$ROOT/logs/frontend-watch.log"
if [[ -s "$FE_PIDFILE" ]] && kill -0 "$(cat "$FE_PIDFILE")" 2>/dev/null; then
  echo "Frontend watcher already running: pid $(cat "$FE_PIDFILE")"
else
  nohup "$ROOT/watch-frontend.sh" >> "$FE_LOGFILE" 2>&1 &
  echo $! > "$FE_PIDFILE"
  echo "Frontend watcher started: pid $(cat "$FE_PIDFILE")"
fi
