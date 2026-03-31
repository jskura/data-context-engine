#!/usr/bin/env bash
# deploy_platform.sh - Full platform deployment
#
# Deploys the entire Data Context Engine platform:
#   1. Preflight checks (Neo4j, GCP, Python packages)
#   2. Generate & load SaaS source data to BigQuery (15 tables, ~180K rows)
#   3. Extract BigQuery metadata into Neo4j
#   4. Load dbt + Dataplex data into Neo4j
#   5. Run graph intelligence pipeline (resolution, discovery, tags, health)
#   6. Verification
#
# Usage:
#   ./scripts/deploy_platform.sh                    # full deployment
#   ./scripts/deploy_platform.sh --skip-bigquery    # skip BQ data generation (use existing)
#   ./scripts/deploy_platform.sh --verify-only      # just run verification
#
# Prerequisites:
#   - Neo4j running (./scripts/start_neo4j.sh)
#   - GCP ADC configured (gcloud auth application-default login)
#   - Python packages: pandas, faker, google-cloud-bigquery

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# --- Configuration ---
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"
export GCP_PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo '')}"
CONFIG="config/plugins.yaml"
SKIP_BIGQUERY=false
VERIFY_ONLY=false

# --- Parse args ---
for arg in "$@"; do
    case "$arg" in
        --skip-bigquery) SKIP_BIGQUERY=true ;;
        --verify-only) VERIFY_ONLY=true ;;
    esac
done

# --- Logging ---
LOG_DIR="logs/deploy"
mkdir -p "$LOG_DIR"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="${LOG_DIR}/deploy_${TIMESTAMP}.log"
STAGE=0
TOTAL_STAGES=6

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

stage() {
    STAGE=$((STAGE + 1))
    log ""
    log "================================================================"
    log "  Stage $STAGE/$TOTAL_STAGES: $1"
    log "================================================================"
}

fail() {
    log "FATAL: $*"
    log "Deployment failed at Stage $STAGE. Log: $LOG_FILE"
    exit 1
}

warn() {
    log "WARNING: $*"
}

elapsed() {
    local start=$1
    local end=$(date +%s)
    echo "$((end - start))s"
}

DEPLOY_START=$(date +%s)
log "================================================================"
log "  Data Context Engine - Platform Deployment"
log "================================================================"
log "Project:   ${GCP_PROJECT_ID:-<not set>}"
log "Config:    $CONFIG"
log "Neo4j:     bolt://localhost:7687"
log "Timestamp: $TIMESTAMP"
log "Log file:  $LOG_FILE"

# --- Verify-only mode ---
if [[ "$VERIFY_ONLY" == "true" ]]; then
    STAGE=5
    TOTAL_STAGES=6
    stage "Verification (--verify-only mode)"
    # Jump to verification
    exec bash -c "
        cd '$PROJECT_DIR'
        source '$SCRIPT_DIR/deploy_platform.sh' --internal-verify
    " 2>&1 | tee -a "$LOG_FILE"
fi

# =====================================================================
# Stage 1: Preflight Checks
# =====================================================================
stage "Preflight Checks"
STAGE_START=$(date +%s)

# Check Neo4j
log "Checking Neo4j..."
if python3 -c "
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
s.settimeout(3)
try:
    s.connect(('127.0.0.1', 7687))
    s.close()
except Exception:
    sys.exit(1)
" 2>/dev/null; then
    log "  Neo4j: reachable on port 7687"
else
    fail "Neo4j not reachable. Run: ./scripts/start_neo4j.sh"
fi

# Check GCP
log "Checking GCP credentials..."
if gcloud auth print-access-token >/dev/null 2>&1; then
    log "  GCP ADC: valid"
else
    fail "GCP credentials not valid. Run: gcloud auth application-default login"
fi

if [[ -z "${GCP_PROJECT_ID:-}" ]]; then
    fail "GCP_PROJECT_ID not set. Run: gcloud config set project <project-id>"
fi
log "  GCP Project: $GCP_PROJECT_ID"

# Check Python packages
log "Checking Python packages..."
python3 -c "import pandas; import faker; import yaml" 2>/dev/null \
    || fail "Missing Python packages. Run: pip install --break-system-packages pandas faker pyyaml"
log "  Python packages: OK"

# Check BigQuery package
python3 -c "from google.cloud import bigquery" 2>/dev/null \
    || fail "Missing google-cloud-bigquery. Run: pip install --break-system-packages google-cloud-bigquery"
log "  google-cloud-bigquery: OK"

# Check knowledge-extract CLI
command -v knowledge-extract >/dev/null 2>&1 \
    || fail "knowledge-extract CLI not found. Run: pip install --break-system-packages -e ."
log "  knowledge-extract CLI: OK"

log "Preflight complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 2: Generate & Load SaaS Source Data
# =====================================================================
stage "Generate & Load SaaS Source Data"
STAGE_START=$(date +%s)

if [[ "$SKIP_BIGQUERY" == "true" ]]; then
    log "Skipped (--skip-bigquery)"
else
    log "Generating 15 tables across 4 datasets (~180K rows)..."
    python3 demo/scripts/demo_data/create_saas_sources.py \
        --project-id "$GCP_PROJECT_ID" \
        --verify \
        2>&1 | tee -a "$LOG_FILE" \
        || fail "SaaS source data generation failed"
    log "Stage 2 complete ($(elapsed $STAGE_START))"
fi

# =====================================================================
# Stage 3: Extract BigQuery Metadata
# =====================================================================
stage "Extract BigQuery Metadata"
STAGE_START=$(date +%s)

log "Running BigQueryExtractor against datasets: salesforce, stripe, segment, zendesk..."
knowledge-extract -c "$CONFIG" run --plugin BigQueryExtractor \
    2>&1 | tee -a "$LOG_FILE" \
    || fail "BigQuery extraction failed"

log "Stage 3 complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 4: Load dbt + Dataplex Data
# =====================================================================
stage "Load dbt + Dataplex Data"
STAGE_START=$(date +%s)

# Patch manifest.json with descriptions from _schema.yml and _sources.yml
# (Since we don't run `dbt parse`, descriptions must be patched into the manifest)
log "Patching manifest.json with YAML descriptions..."
python3 scripts/update_manifest_descriptions.py \
    2>&1 | tee -a "$LOG_FILE" \
    || fail "Manifest patching failed"

log "Running DbtExtractor + Dataplex glossary/catalog loader..."
python3 scripts/load_dataplex_demo.py --skip-enrich \
    2>&1 | tee -a "$LOG_FILE" \
    || fail "dbt + Dataplex loading failed"

log "Stage 4 complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 5: Graph Intelligence Pipeline
# =====================================================================
stage "Graph Intelligence Pipeline"
STAGE_START=$(date +%s)

log "Running entity resolution, discovery, tags, health..."
bash scripts/daily_intelligence.sh "$CONFIG" "$GCP_PROJECT_ID" us \
    2>&1 | tee -a "$LOG_FILE" \
    || warn "Intelligence pipeline had non-zero exit (some steps may have failed)"

log "Stage 5 complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 6: Verification
# =====================================================================
stage "Verification"
STAGE_START=$(date +%s)

ISSUES=0

# Check BigQuery datasets
log "Checking BigQuery datasets..."
for ds in salesforce stripe segment zendesk; do
    TABLE_COUNT=$(bq ls --project_id "$GCP_PROJECT_ID" "$ds" 2>/dev/null | tail -n +3 | wc -l | tr -d ' ')
    if [[ "$TABLE_COUNT" -gt 0 ]]; then
        log "  $ds: $TABLE_COUNT tables"
    else
        warn "  $ds: no tables found"
        ISSUES=$((ISSUES + 1))
    fi
done

# Check Neo4j entity count
log "Checking Neo4j entities..."
ENTITY_COUNT=$(python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os
cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
a = Neo4jAdapter(cfg)
a.connect()
r = a.query('MATCH (n:Entity) RETURN count(n) AS c')
print(r[0]['c'])
a.close()
" 2>/dev/null || echo "0")
log "  Entities: $ENTITY_COUNT"
if [[ "$ENTITY_COUNT" -lt 400 ]]; then
    warn "Entity count ($ENTITY_COUNT) below expected (400+)"
    ISSUES=$((ISSUES + 1))
fi

# Check Neo4j relationship count
log "Checking Neo4j relationships..."
REL_COUNT=$(python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os
cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
a = Neo4jAdapter(cfg)
a.connect()
r = a.query('MATCH ()-[r]->() RETURN count(r) AS c')
print(r[0]['c'])
a.close()
" 2>/dev/null || echo "0")
log "  Relationships: $REL_COUNT"
if [[ "$REL_COUNT" -lt 800 ]]; then
    warn "Relationship count ($REL_COUNT) below expected (800+)"
    ISSUES=$((ISSUES + 1))
fi

# Check SAME_AS links
log "Checking SAME_AS cross-system links..."
SAME_AS_COUNT=$(python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os
cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
a = Neo4jAdapter(cfg)
a.connect()
r = a.query(\"MATCH ()-[r]->() WHERE type(r) CONTAINS 'SAME_AS' RETURN count(r) AS c\")
print(r[0]['c'])
a.close()
" 2>/dev/null || echo "0")
log "  SAME_AS links: $SAME_AS_COUNT"

# Entity type breakdown
log "Entity type breakdown:"
python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os
cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
a = Neo4jAdapter(cfg)
a.connect()
r = a.query('MATCH (n:Entity) RETURN n.entity_type AS t, count(n) AS c ORDER BY c DESC')
for row in r:
    print(f'  {row[\"t\"]}: {row[\"c\"]}')
a.close()
" 2>&1 | tee -a "$LOG_FILE" || true

log "Verification complete ($(elapsed $STAGE_START))"

# =====================================================================
# Summary
# =====================================================================
TOTAL_TIME=$(elapsed $DEPLOY_START)
log ""
log "================================================================"
log "  Deployment Complete"
log "================================================================"
log "  Total time:      $TOTAL_TIME"
log "  Entities:        $ENTITY_COUNT"
log "  Relationships:   $REL_COUNT"
log "  SAME_AS links:   $SAME_AS_COUNT"
log "  Issues:          $ISSUES"
log "  Log file:        $LOG_FILE"
log ""
log "  Next steps:"
log "    ./scripts/start_api.sh --bg     # Start Graph API (port 8000)"
log "    ./scripts/start_ui.sh --bg      # Start Graph Explorer UI (port 5173)"
log "================================================================"

if [[ "$ISSUES" -gt 0 ]]; then
    log "WARNING: $ISSUES verification issues found. Check log for details."
fi
