#!/usr/bin/env bash
# daily_intelligence.sh - Orchestrate graph intelligence pipeline
#
# Usage:
#   ./scripts/daily_intelligence.sh                                    # local (no GCP)
#   ./scripts/daily_intelligence.sh config/plugins.yaml                # explicit config
#   ./scripts/daily_intelligence.sh config/plugins.yaml my-gcp-project # with GCP usage ingestion
#   ./scripts/daily_intelligence.sh config/plugins.yaml my-gcp-project us
#
# Steps:
#   1. Entity resolution (cross-system SAME_AS relationships)
#   1b. Column-level resolution (dbt_source→BQ + column matching)
#   2. Ingest usage data from BigQuery INFORMATION_SCHEMA.JOBS (requires GCP)
#   3. Relationship discovery (all strategies)
#   4. Tag enrichment: seed tags from column patterns + propagate along lineage
#   5. Learning: process feedback and detect patterns
#   6. Health snapshot for trend tracking
#
# Each step logs to $LOG_DIR with timestamps. The script continues on
# non-critical failures (usage ingestion, learning) but aborts on critical ones.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# --- Environment (auto-detect GCP project if not set) ---
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"
export GCP_PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null)}"

# --- Configuration (all optional with defaults) ---
CONFIG="${1:-config/plugins.yaml}"
PROJECT_ID="${2:-$GCP_PROJECT_ID}"
BQ_LOCATION="${3:-us}"
LOOKBACK_DAYS="${LOOKBACK_DAYS:-90}"
MIN_CO_OCCURRENCES="${MIN_CO_OCCURRENCES:-3}"

# --- Logging ---
LOG_DIR="logs/intelligence"
mkdir -p "$LOG_DIR"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="${LOG_DIR}/run_${TIMESTAMP}.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

log "=== Daily Intelligence Run ==="
log "Config:  $CONFIG"
log "Project: ${PROJECT_ID:-<none — usage ingestion will be skipped>}"
log "Location: $BQ_LOCATION"

# --- Step 1: Entity Resolution ---
log "Step 1/6: Running entity resolution..."
knowledge-extract -c "$CONFIG" resolve \
    --rule all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 1 complete: Entity resolution finished"

# --- Step 1b: Column-level resolution ---
log "Step 1b: Running column-level resolution (dbt_source→BQ + column matching)..."
python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.resolution.rules.column_resolution import run_column_resolution
import os
cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
adapter = Neo4jAdapter(cfg)
adapter.connect()
r = run_column_resolution(adapter)
print(f'  Source-table links: {r.source_table_links_created}')
print(f'  Column links:      {r.column_links_created}')
adapter.close()
" 2>&1 | tee -a "$LOG_FILE"
log "Step 1b complete: Column resolution finished"

# --- Step 2: Ingest usage data (requires GCP project ID) ---
if [[ -n "$PROJECT_ID" ]]; then
    log "Step 2/6: Ingesting BigQuery usage data..."
    if knowledge-extract -c "$CONFIG" ingest-usage \
        --project-id "$PROJECT_ID" \
        --location "$BQ_LOCATION" \
        --lookback-days "$LOOKBACK_DAYS" \
        --min-co-occurrences "$MIN_CO_OCCURRENCES" \
        2>&1 | tee -a "$LOG_FILE"; then
        log "Step 2 complete: Usage data ingested"
    else
        log "WARNING: Step 2 failed (usage ingestion) - continuing with existing data"
    fi
else
    log "Step 2/6: Skipped (no GCP project ID — pass as 2nd arg to enable)"
fi

# --- Step 3: Discovery ---
log "Step 3/6: Running relationship discovery..."
knowledge-extract -c "$CONFIG" discover \
    --strategy co_occurrence \
    2>&1 | tee -a "$LOG_FILE"
log "Step 3 complete: Discovery finished"

# --- Step 4: Tag enrichment ---
log "Step 4/6: Running tag seeding and propagation..."
knowledge-extract -c "$CONFIG" enrich \
    --strategy tags \
    2>&1 | tee -a "$LOG_FILE"
log "Step 4 complete: Tags enriched"

# --- Step 5: Learning ---
log "Step 5/6: Processing feedback and detecting patterns..."
knowledge-extract -c "$CONFIG" learn \
    --all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 5 complete: Learning finished"

# --- Step 6: Health snapshot ---
log "Step 6/6: Taking health snapshot..."
knowledge-extract -c "$CONFIG" snapshot \
    2>&1 | tee -a "$LOG_FILE"
log "Step 6 complete: Snapshot recorded"

log "=== Daily Intelligence Run Complete ==="
log "Log file: $LOG_FILE"
