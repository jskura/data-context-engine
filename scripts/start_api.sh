#!/usr/bin/env bash
# Start the Graph Exploration API (port 8000).
#
# Usage:
#   ./scripts/start_api.sh            # foreground with auto-reload
#   ./scripts/start_api.sh --bg       # background (logs to logs/api.log)
#   ./scripts/start_api.sh --stop     # stop background process
#
# Requires: Neo4j running (./scripts/start_neo4j.sh)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

HOST="${API_HOST:-0.0.0.0}"
PORT="${API_PORT:-8000}"
PID_FILE="$PROJECT_DIR/.api.pid"
LOG_DIR="$PROJECT_DIR/logs"
LOG_FILE="$LOG_DIR/api.log"

# --- helpers ---
log()  { echo "[api] $*"; }
die()  { echo "[api] ERROR: $*" >&2; exit 1; }

# --- export Neo4j credentials so the API picks them up ---
export API_NEO4J_URI="${NEO4J_URI:-bolt://localhost:7687}"
export API_NEO4J_USERNAME="${NEO4J_USER:-neo4j}"
export API_NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"
export API_NEO4J_DATABASE="${NEO4J_DATABASE:-neo4j}"
export API_NEO4J_ENCRYPTED="${NEO4J_ENCRYPTED:-false}"

# --- export GCP project for Vertex AI embeddings (ADC) ---
if [[ -z "${GOOGLE_CLOUD_PROJECT:-}" ]]; then
    GOOGLE_CLOUD_PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
    export GOOGLE_CLOUD_PROJECT
fi

# --- Vertex AI for ADK (Context Search agent) ---
export GOOGLE_GENAI_USE_VERTEXAI="${GOOGLE_GENAI_USE_VERTEXAI:-TRUE}"
export GOOGLE_CLOUD_LOCATION="${GOOGLE_CLOUD_LOCATION:-us-central1}"

# --- handle --stop ---
if [[ "${1:-}" == "--stop" ]]; then
    if [[ -f "$PID_FILE" ]]; then
        pid=$(cat "$PID_FILE")
        if kill -0 "$pid" 2>/dev/null; then
            kill "$pid"
            rm -f "$PID_FILE"
            log "Stopped API (pid $pid)"
        else
            rm -f "$PID_FILE"
            log "PID file stale (process $pid not running), cleaned up"
        fi
    else
        log "No PID file found. API not running in background."
    fi
    exit 0
fi

# --- preflight: check Neo4j ---
log "Checking Neo4j connectivity..."
if python3 -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(2)
try:
    s.connect(('127.0.0.1', 7687))
    s.close()
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    log "Neo4j reachable on port 7687"
else
    die "Neo4j not reachable on port 7687. Run: ./scripts/start_neo4j.sh"
fi

# --- preflight: check if already running ---
if [[ -f "$PID_FILE" ]]; then
    pid=$(cat "$PID_FILE")
    if kill -0 "$pid" 2>/dev/null; then
        log "Already running (pid $pid)"
        log "  API:  http://localhost:$PORT"
        log "  Docs: http://localhost:$PORT/api/docs"
        exit 0
    else
        rm -f "$PID_FILE"
    fi
fi

# --- launch ---
cd "$PROJECT_DIR"

if [[ "${1:-}" == "--bg" ]]; then
    mkdir -p "$LOG_DIR"
    log "Starting API in background..."
    nohup python3 -m uvicorn knowledge_extraction.api.main:app \
        --host "$HOST" --port "$PORT" --reload \
        > "$LOG_FILE" 2>&1 &
    echo $! > "$PID_FILE"
    sleep 2

    if kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
        log "API started (pid $(cat "$PID_FILE"))"
        log "  API:  http://localhost:$PORT"
        log "  Docs: http://localhost:$PORT/api/docs"
        log "  Logs: $LOG_FILE"
        log "  Stop: ./scripts/start_api.sh --stop"
    else
        rm -f "$PID_FILE"
        die "API failed to start. Check $LOG_FILE"
    fi
else
    log "Starting API in foreground (Ctrl+C to stop)..."
    log "  API:  http://localhost:$PORT"
    log "  Docs: http://localhost:$PORT/api/docs"
    exec python3 -m uvicorn knowledge_extraction.api.main:app \
        --host "$HOST" --port "$PORT" --reload
fi
