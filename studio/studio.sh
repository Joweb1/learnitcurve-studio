#!/usr/bin/env bash
set -euo pipefail
STUDIO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$STUDIO_DIR")"
PID_FILE="$STUDIO_DIR/.studio.pid"
LOG_FILE="$STUDIO_DIR/studio.log"
HOST="${JOVIBE_STUDIO_HOST:-127.0.0.1}"
PORT="${JOVIBE_STUDIO_PORT:-8765}"

case "${1:-status}" in
  start)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "Jovibe Video Studio already running (PID $(cat "$PID_FILE")) at http://$HOST:$PORT"
      exit 0
    fi
    nohup python3 "$STUDIO_DIR/server.py" --host "$HOST" --port "$PORT" >"$LOG_FILE" 2>&1 &
    echo $! >"$PID_FILE"
    sleep 1
    echo "Started Jovibe Video Studio (PID $(cat "$PID_FILE")) at http://$HOST:$PORT"
    ;;
  stop)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      kill "$(cat "$PID_FILE")"
      rm -f "$PID_FILE"
      echo "Stopped Jovibe Video Studio."
    else
      rm -f "$PID_FILE"
      echo "Jovibe Video Studio is not running."
    fi
    ;;
  status)
    if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
      echo "RUNNING (PID $(cat "$PID_FILE")) -> http://$HOST:$PORT"
    else
      echo "STOPPED"
    fi
    ;;
  logs)
    [ -f "$LOG_FILE" ] && tail -n 50 "$LOG_FILE" || echo "No logs yet."
    ;;
  *)
    echo "Usage: $0 {start|stop|status|logs}"
    exit 1
    ;;
esac
