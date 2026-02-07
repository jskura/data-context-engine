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
#   1. Ingest usage data from BigQuery INFORMATION_SCHEMA.JOBS
#   2. Run relationship discovery (all strategies)
#   3. Enrich: seed tags from column patterns + propagate along lineage
#   4. Process feedback and detect patterns
#   5. Take health snapshot for trend tracking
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

# --- Step 1: Ingest usage data ---
log "Step 1/5: Ingesting BigQuery usage data..."
if knowledge-extract ingest-usage \
    --config "$CONFIG" \
    --project-id "$PROJECT_ID" \
    --location "$BQ_LOCATION" \
    --lookback-days "$LOOKBACK_DAYS" \
    --min-co-occurrences "$MIN_CO_OCCURRENCES" \
    2>&1 | tee -a "$LOG_FILE"; then
    log "Step 1 complete: Usage data ingested"
else
    log "WARNING: Step 1 failed (usage ingestion) - continuing with existing data"
fi

# --- Step 2: Discovery ---
log "Step 2/5: Running relationship discovery..."
knowledge-extract discover \
    --config "$CONFIG" \
    --strategy all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 2 complete: Discovery finished"

# --- Step 3: Tag enrichment ---
log "Step 3/5: Running tag seeding and propagation..."
knowledge-extract enrich \
    --config "$CONFIG" \
    --strategy tags \
    2>&1 | tee -a "$LOG_FILE"
log "Step 3 complete: Tags enriched"

# --- Step 4: Learning ---
log "Step 4/5: Processing feedback and detecting patterns..."
knowledge-extract learn \
    --config "$CONFIG" \
    --all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 4 complete: Learning finished"

# --- Step 5: Health snapshot ---
log "Step 5/5: Taking health snapshot..."
knowledge-extract snapshot \
    --config "$CONFIG" \
    2>&1 | tee -a "$LOG_FILE"
log "Step 5 complete: Snapshot recorded"

log "=== Daily Intelligence Run Complete ==="
log "Log file: $LOG_FILE"
