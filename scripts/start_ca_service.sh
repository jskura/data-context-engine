#!/usr/bin/env bash
# Start the CA Context Service (port 8002).
#
# Usage:
#   ./scripts/start_ca_service.sh            # foreground with auto-reload
#   ./scripts/start_ca_service.sh --bg       # background (logs to logs/ca_service.log)
#   ./scripts/start_ca_service.sh --stop     # stop background process
#
# Requires: Graph API running (./scripts/start_api.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

HOST="${CACS_HOST:-0.0.0.0}"
PORT="${CACS_PORT:-8002}"
PID_FILE="$PROJECT_DIR/.ca_service.pid"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/ca_service.log"

# --- helpers ---
log()  { echo "[ca-service] $*"; }
die()  { echo "[ca-service] ERROR: $*" >&2; exit 1; }

# --- export GCP project ---
if [[ -z "${GOOGLE_CLOUD_PROJECT:-}" ]]; then
    GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
    export GOOGLE_CLOUD_PROJECT
fi

# --- handle --stop ---
if [[ "${1:-}" == "--stop" ]]; then
    if [[ -f "$PID_FILE" ]]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid"
            rm -f "$PID_FILE"
            log "Stopped CA Service (pid $pid)"
        else
            rm -f "$PID_FILE"
            log "PID file stale (process $pid not running), cleaned up"
        fi
    else
        log "No PID file found. CA Service not running in background."
    fi
    exit 0
fi

# --- preflight: check Graph API ---
log "Checking Graph API connectivity..."
if python3 -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(2)
try:
    s.connect(('127.0.0.1', 8000))
    s.close()
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    log "Graph API reachable on port 8000"
else
    log "Warning: Graph API not reachable on port 8000"
    log "  Service will start but context assembly will fail"
    log "  Run: ./scripts/start_api.sh"
fi

# --- preflight: check if already running ---
if [[ -f "$PID_FILE" ]]; then
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
        log "Already running (pid $pid)"
        log "  API:  http://localhost:$PORT"
        log "  Docs: http://localhost:$PORT/docs"
        exit 0
    else
        rm -f "$PID_FILE"
    fi
fi

# --- launch ---
cd "$PROJECT_DIR"

if [[ "${1:-}" == "--bg" ]]; then
    mkdir -p "$LOG_DIR"
    log "Starting CA Service in background..."
    nohup python3 -m uvicorn ca_service.main:app \
        --host "$HOST" --port "$PORT" --reload \
        > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 2

    if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        log "CA Service started (pid $(cat "$PID_FILE"))"
        log "  API:  http://localhost:$PORT"
        log "  Docs: http://localhost:$PORT/docs"
        log "  Logs: $LOG_FILE"
        log "  Stop: ./scripts/start_ca_service.sh --stop"
    else
        rm -f "$PID_FILE"
        die "CA Service failed to start. Check $LOG_FILE"
    fi
else
    log "Starting CA Service in foreground (Ctrl+C to stop)..."
    log "  API:  http://localhost:$PORT"
    log "  Docs: http://localhost:$PORT/docs"
    exec python3 -m uvicorn ca_service.main:app \
        --host "$HOST" --port "$PORT" --reload
fi
