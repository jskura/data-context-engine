#!/usr/bin/env bash
# Start Neo4j container for local development.
#
# Usage:
#   ./scripts/start_neo4j.sh            # start (idempotent)
#   ./scripts/start_neo4j.sh --stop     # stop container (preserves data)
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

CONTAINER="knowledge-graph-neo4j"
BOLT_PORT=7687
HTTP_PORT=7474
PASSWORD="knowledge_graph_password"
MAX_WAIT=60  # seconds

# --- helpers ---
log()  { echo "[neo4j] $*"; }
die()  { echo "[neo4j] ERROR: $*" >&2; exit 1; }

need() {
    command -v "$1" >/dev/null 2>&1 || die "'$1' not found. Install Docker first."
}

# --- preflight ---
need docker

# Use sudo if current user isn't in the docker group
DOCKER="docker"
if ! docker info >/dev/null 2>&1; then
    DOCKER="sudo docker"
    if ! $DOCKER info >/dev/null 2>&1; then
        die "Cannot connect to Docker daemon. Is Docker running?"
    fi
fi
COMPOSE="$DOCKER compose"

# --- handle --stop ---
if [[ "${1:-}" == "--stop" ]]; then
    if $DOCKER inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null | grep -q running; then
        log "Stopping Neo4j container..."
        $COMPOSE -f "$PROJECT_DIR/docker-compose.yml" down 2>&1 | grep -v "^time=" || true
        log "Stopped. Data preserved in neo4j_data volume."
    else
        log "Neo4j container not running."
    fi
    exit 0
fi

# --- check if already running ---
if $DOCKER inspect -f '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null | grep -q healthy; then
    log "Already running and healthy."
    log "  Bolt:    bolt://localhost:$BOLT_PORT"
    log "  Browser: http://localhost:$HTTP_PORT"
    exit 0
fi

# --- start ---
log "Starting Neo4j container..."
$COMPOSE -f "$PROJECT_DIR/docker-compose.yml" up -d neo4j 2>&1 | grep -v "^time=" || true

# --- wait for healthy ---
log "Waiting for Neo4j to become healthy (up to ${MAX_WAIT}s)..."
elapsed=0
while [ $elapsed -lt $MAX_WAIT ]; do
    status=$($DOCKER inspect -f '{{.State.Health.Status}}' "$CONTAINER" 2>/dev/null || echo "missing")
    if [ "$status" = "healthy" ]; then
        log "Neo4j is ready. (${elapsed}s)"
        log "  Bolt:    bolt://localhost:$BOLT_PORT"
        log "  Browser: http://localhost:$HTTP_PORT  (neo4j / $PASSWORD)"
        exit 0
    fi
    sleep 2
    elapsed=$((elapsed + 2))
done

# --- timeout: show logs ---
log "Timed out after ${MAX_WAIT}s. Container status: $status"
log "Last 20 log lines:"
$DOCKER logs --tail 20 "$CONTAINER" 2>&1
exit 1
