#!/usr/bin/env bash
# daily_intelligence.sh - Orchestrate graph intelligence pipeline
#
# Usage:
#   ./scripts/daily_intelligence.sh <config-path> <gcp-project-id> [bigquery-location]
#
# Example:
#   ./scripts/daily_intelligence.sh config/extraction.yaml my-gcp-project us
#
# Steps:
#   1. Run entity resolution (cross-system SAME_AS relationships)
#   2. Ingest usage data from BigQuery INFORMATION_SCHEMA.JOBS
#   3. Run relationship discovery (all strategies)
#   4. Enrich: seed tags from column patterns + propagate along lineage
#   5. Process feedback and detect patterns
#   6. Take health snapshot for trend tracking
#
# Each step logs to $LOG_DIR with timestamps. The script continues on
# non-critical failures (usage ingestion) but aborts on critical ones.

set -euo pipefail

# --- Configuration ---
CONFIG="${1:?Usage: $0 <config-path> <gcp-project-id> [bigquery-location]}"
PROJECT_ID="${2:?Usage: $0 <config-path> <gcp-project-id> [bigquery-location]}"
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
log "Config: $CONFIG"
log "Project: $PROJECT_ID"
log "Location: $BQ_LOCATION"

# --- Step 1: Entity Resolution ---
log "Step 1/6: Running entity resolution..."
knowledge-extract resolve \
    --config "$CONFIG" \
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

# --- Step 2: Ingest usage data ---
log "Step 2/6: Ingesting BigQuery usage data..."
if knowledge-extract ingest-usage \
    --config "$CONFIG" \
    --project-id "$PROJECT_ID" \
    --location "$BQ_LOCATION" \
    --lookback-days "$LOOKBACK_DAYS" \
    --min-co-occurrences "$MIN_CO_OCCURRENCES" \
    2>&1 | tee -a "$LOG_FILE"; then
    log "Step 2 complete: Usage data ingested"
else
    log "WARNING: Step 2 failed (usage ingestion) - continuing with existing data"
fi

# --- Step 3: Discovery ---
log "Step 3/6: Running relationship discovery..."
knowledge-extract discover \
    --config "$CONFIG" \
    --strategy all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 3 complete: Discovery finished"

# --- Step 4: Tag enrichment ---
log "Step 4/6: Running tag seeding and propagation..."
knowledge-extract enrich \
    --config "$CONFIG" \
    --strategy tags \
    2>&1 | tee -a "$LOG_FILE"
log "Step 4 complete: Tags enriched"

# --- Step 5: Learning ---
log "Step 5/6: Processing feedback and detecting patterns..."
knowledge-extract learn \
    --config "$CONFIG" \
    --all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 5 complete: Learning finished"

# --- Step 6: Health snapshot ---
log "Step 6/6: Taking health snapshot..."
knowledge-extract snapshot \
    --config "$CONFIG" \
    2>&1 | tee -a "$LOG_FILE"
log "Step 6 complete: Snapshot recorded"

log "=== Daily Intelligence Run Complete ==="
log "Log file: $LOG_FILE"
