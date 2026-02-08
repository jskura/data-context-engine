#!/usr/bin/env bash
# Start the Graph Explorer UI dev server (port 5173).
#
# Usage:
#   ./scripts/start_ui.sh            # foreground
#   ./scripts/start_ui.sh --bg       # background (logs to logs/ui.log)
#   ./scripts/start_ui.sh --stop     # stop background process
#
# Requires: Graph API running (./scripts/start_api.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
UI_DIR="$PROJECT_DIR/ui"

PORT="${UI_PORT:-5173}"
PID_FILE="$PROJECT_DIR/.ui.pid"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/ui.log"

# --- helpers ---
log()  { echo "[ui] $*"; }
die()  { echo "[ui] ERROR: $*" >&2; exit 1; }

# --- handle --stop ---
if [[ "${1:-}" == "--stop" ]]; then
    if [[ -f "$PID_FILE" ]]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid"
            rm -f "$PID_FILE"
            log "Stopped UI (pid $pid)"
        else
            rm -f "$PID_FILE"
            log "PID file stale (process $pid not running), cleaned up"
        fi
    else
        log "No PID file found. UI not running in background."
    fi
    exit 0
fi

# --- preflight: check ui/ exists ---
[[ -d "$UI_DIR" ]] || die "ui/ directory not found at $UI_DIR"

# --- preflight: install deps if needed ---
if [[ ! -d "$UI_DIR/node_modules" ]]; then
    log "Installing dependencies..."
    cd "$UI_DIR" && npm install
fi

# --- preflight: check if already running ---
if [[ -f "$PID_FILE" ]]; then
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
        log "Already running (pid $pid)"
        log "  UI: http://localhost:$PORT"
        exit 0
    else
        rm -f "$PID_FILE"
    fi
fi

# --- preflight: warn if API not reachable ---
if ! curl -sf http://localhost:8000/api/docs > /dev/null 2>&1; then
    log "WARNING: Graph API not reachable on port 8000. UI will start but API calls will fail."
    log "  Start it with: ./scripts/start_api.sh --bg"
fi

# --- launch ---
cd "$UI_DIR"

if [[ "${1:-}" == "--bg" ]]; then
    mkdir -p "$LOG_DIR"
    log "Starting UI in background..."
    nohup npm run dev -- --host 0.0.0.0 --port "$PORT" \
        > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 3

    if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        log "UI started (pid $(cat "$PID_FILE"))"
        log "  UI:   http://localhost:$PORT"
        log "  Logs: $LOG_FILE"
        log "  Stop: ./scripts/start_ui.sh --stop"
    else
        rm -f "$PID_FILE"
        die "UI failed to start. Check $LOG_FILE"
    fi
else
    log "Starting UI in foreground (Ctrl+C to stop)..."
    log "  UI: http://localhost:$PORT"
    exec npm run dev -- --host 0.0.0.0 --port "$PORT"
fi
