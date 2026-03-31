#!/usr/bin/env bash
# Start all platform services in the background:
#   Neo4j (Docker), Graph API (8000), NL2SQL (8001), CA Service (8002), UI (5173)
#
# Usage:
#   ./scripts/start_all.sh          # start everything
#   ./scripts/start_all.sh --stop   # stop all background services
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() { echo "[start-all] $*"; }
die() { echo "[start-all] ERROR: $*" >&2; exit 1; }

# --- handle --stop ---
if [[ "${1:-}" == "--stop" ]]; then
    log "Stopping all services..."
    "$SCRIPT_DIR/start_ui.sh"         --stop
    "$SCRIPT_DIR/start_ca_service.sh" --stop
    "$SCRIPT_DIR/start_nl2sql.sh"     --stop
    "$SCRIPT_DIR/start_api.sh"        --stop
    "$SCRIPT_DIR/start_neo4j.sh"      --stop
    log "All services stopped."
    exit 0
fi

# --- 1. Neo4j (blocks until healthy) ---
log "==> Starting Neo4j..."
"$SCRIPT_DIR/start_neo4j.sh"

# --- 2. Graph API ---
log "==> Starting Graph API (port 8000)..."
"$SCRIPT_DIR/start_api.sh" --bg

# --- wait for Graph API to bind its port ---
log "Waiting for Graph API to be ready on port 8000..."
for i in $(seq 1 15); do
    if python3 -c "import socket,sys; s=socket.socket(); s.settimeout(1); s.connect(('127.0.0.1',8000)); s.close()" 2>/dev/null; then
        log "Graph API ready."
        break
    fi
    sleep 1
done

# --- 3. NL2SQL Service ---
log "==> Starting NL2SQL Service (port 8001)..."
"$SCRIPT_DIR/start_nl2sql.sh" --bg

# --- 4. CA Context Service ---
log "==> Starting CA Service (port 8002)..."
"$SCRIPT_DIR/start_ca_service.sh" --bg

# --- 5. UI ---
log "==> Starting UI (port 5173)..."
"$SCRIPT_DIR/start_ui.sh" --bg

log ""
log "All services running:"
log "  Neo4j browser:  http://localhost:7474"
log "  Graph API:      http://localhost:8000/api/docs"
log "  NL2SQL:         http://localhost:8001/docs"
log "  CA Service:     http://localhost:8002/docs"
log "  UI:             http://localhost:5173"
log ""
log "Stop everything: ./scripts/start_all.sh --stop"
