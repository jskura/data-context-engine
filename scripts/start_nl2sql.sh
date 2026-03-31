#!/usr/bin/env bash
# Start the NL2SQL Service (port 8001).
#
# Usage:
#   ./scripts/start_nl2sql.sh            # foreground with auto-reload
#   ./scripts/start_nl2sql.sh --bg       # background (logs to logs/nl2sql.log)
#   ./scripts/start_nl2sql.sh --stop     # stop background process
#
# Requires: Graph API running (./scripts/start_api.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

HOST="${NL2SQL_HOST:-0.0.0.0}"
PORT="${NL2SQL_PORT:-8001}"
PID_FILE="$PROJECT_DIR/.nl2sql.pid"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/nl2sql.log"

# --- helpers ---
log()  { echo "[nl2sql] $*"; }
die()  { echo "[nl2sql] ERROR: $*" >&2; exit 1; }

# --- export Graph API URL so the NL2SQL service can reach it ---
export GRAPH_API_URL="${GRAPH_API_URL:-http://localhost:8000}"

# --- export Neo4j credentials for behavioral store ---
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"

# --- export GCP project for Vertex AI / Gemini ---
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
            log "Stopped NL2SQL service (pid $pid)"
        else
            rm -f "$PID_FILE"
            log "PID file stale (process $pid not running), cleaned up"
        fi
    else
        log "No PID file found. NL2SQL service not running in background."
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
    die "Graph API not reachable on port 8000. Run: ./scripts/start_api.sh"
fi

# --- preflight: check if already running ---
if [[ -f "$PID_FILE" ]]; then
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
        log "Already running (pid $pid)"
        log "  NL2SQL: http://localhost:$PORT"
        log "  Docs:   http://localhost:$PORT/docs"
        exit 0
    else
        rm -f "$PID_FILE"
    fi
fi

# --- launch ---
cd "$PROJECT_DIR"

if [[ "${1:-}" == "--bg" ]]; then
    mkdir -p "$LOG_DIR"
    log "Starting NL2SQL service in background..."
    PYTHONUNBUFFERED=1 nohup python3 -m uvicorn nl2sql_service.main:app \
        --host "$HOST" --port "$PORT" --reload \
        > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 2

    if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        log "NL2SQL service started (pid $(cat "$PID_FILE"))"
        log "  NL2SQL: http://localhost:$PORT"
        log "  Docs:   http://localhost:$PORT/docs"
        log "  Logs:   $LOG_FILE"
        log "  Stop:   ./scripts/start_nl2sql.sh --stop"
    else
        rm -f "$PID_FILE"
        die "NL2SQL service failed to start. Check $LOG_FILE"
    fi
else
    log "Starting NL2SQL service in foreground (Ctrl+C to stop)..."
    log "  NL2SQL: http://localhost:$PORT"
    log "  Docs:   http://localhost:$PORT/docs"
    exec python3 -m uvicorn nl2sql_service.main:app \
        --host "$HOST" --port "$PORT" --reload
fi
