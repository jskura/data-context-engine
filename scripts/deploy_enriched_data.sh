#!/usr/bin/env bash
# deploy_enriched_data.sh - Deploy enriched (described) data into Neo4j
#
# Full pipeline that ensures descriptions from _schema.yml, _sources.yml, and
# Dataplex catalog entries are deployed into the knowledge graph.
#
# Pipeline:
#   0. Patch manifest.json with descriptions from YAML files
#   1. (Optional) Setup BQ tables + generate/load ~180K rows of SaaS data
#   2. (Optional) Extract BigQuery metadata into Neo4j
#   3. Load dbt fixtures (now WITH descriptions) + Dataplex glossary/catalog
#   4. Run graph intelligence pipeline (resolution, discovery, tags, embeddings, health)
#   5. Verify descriptions are populated in the graph
#
# Without --full, skips BQ steps (stages 1-2) and runs extraction-only.
# This is the common case: deploying description changes without touching BQ.
#
# Usage:
#   ./scripts/deploy_enriched_data.sh              # Deploy descriptions only (no BQ)
#   ./scripts/deploy_enriched_data.sh --full       # Full deploy including BQ data gen
#   ./scripts/deploy_enriched_data.sh --verify     # Just run verification
#   ./scripts/deploy_enriched_data.sh --skip-intel  # Skip intelligence pipeline
#
# Prerequisites:
#   - Neo4j running (./scripts/start_neo4j.sh)
#   - Python deps installed (pip install -r requirements.txt)
#   - (--full only) GCP auth: gcloud auth application-default login

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# --- Configuration ---
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"
export GCP_PROJECT_ID="${GCP_PROJECT_ID:-$(gcloud config get-value project 2>/dev/null || echo '')}"
CONFIG="config/plugins.yaml"
FULL_DEPLOY=false
VERIFY_ONLY=false
SKIP_INTEL=false

for arg in "$@"; do
    case "$arg" in
        --full) FULL_DEPLOY=true ;;
        --verify) VERIFY_ONLY=true ;;
        --skip-intel) SKIP_INTEL=true ;;
    esac
done

# --- Logging ---
LOG_DIR="logs/deploy"
mkdir -p "$LOG_DIR"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
LOG_FILE="${LOG_DIR}/enriched_deploy_${TIMESTAMP}.log"
STAGE=0
TOTAL_STAGES=5
if [[ "$FULL_DEPLOY" == "true" ]]; then
    TOTAL_STAGES=7
fi

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "$LOG_FILE"
}

fail() {
    log "FATAL: $*"
    log "Deploy failed at Stage $STAGE. Log: $LOG_FILE"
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
log "  Data Context Engine - Enriched Data Deployment"
log "================================================================"
log "Mode:      $(if [[ "$FULL_DEPLOY" == "true" ]]; then echo 'Full (BQ + Neo4j)'; else echo 'Neo4j only'; fi)"
log "Project:   ${GCP_PROJECT_ID:-<not set>}"
log "Config:    $CONFIG"
log "Neo4j:     bolt://localhost:7687"
log "Timestamp: $TIMESTAMP"
log "Log file:  $LOG_FILE"

# --- Verify-only mode ---
if [[ "$VERIFY_ONLY" == "true" ]]; then
    log ""
    log "Running verification only..."
    STAGE=99
    # Jump to verification section
    exec bash -c "
        cd '$PROJECT_DIR'
        source <(sed -n '/^# === VERIFICATION ===/,\$p' '$0')
    " -- "$0" 2>&1 | tee -a "$LOG_FILE"
fi

# =====================================================================
# Stage 0: Preflight Checks
# =====================================================================
STAGE=$((STAGE + 1))
log ""
log "================================================================"
log "  Stage $STAGE: Preflight Checks"
log "================================================================"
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

# Check Python packages
log "Checking Python packages..."
python3 -c "import yaml; import neo4j" 2>/dev/null \
    || fail "Missing Python packages. Run: pip install --break-system-packages pyyaml neo4j"
log "  Python packages: OK"

# Check dbt fixture exists
MANIFEST="tests/fixtures/dbt/modern_saas_analytics/target/manifest.json"
if [[ ! -f "$MANIFEST" ]]; then
    fail "manifest.json not found at $MANIFEST"
fi
log "  Manifest: found"

# Check _schema.yml files
SCHEMA_COUNT=$(find tests/fixtures/dbt/modern_saas_analytics/models -name "_schema.yml" | wc -l | tr -d ' ')
log "  Schema YAML files: $SCHEMA_COUNT"
if [[ "$SCHEMA_COUNT" -lt 10 ]]; then
    warn "Expected 14+ _schema.yml files, found $SCHEMA_COUNT"
fi

if [[ "$FULL_DEPLOY" == "true" ]]; then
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
fi

log "Preflight complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 1: Patch manifest.json with descriptions from YAML
# =====================================================================
STAGE=$((STAGE + 1))
log ""
log "================================================================"
log "  Stage $STAGE: Patch manifest.json with YAML descriptions"
log "================================================================"
STAGE_START=$(date +%s)

log "Running update_manifest_descriptions.py..."
python3 scripts/update_manifest_descriptions.py \
    2>&1 | tee -a "$LOG_FILE" \
    || fail "Manifest patching failed"

# Quick validation: count models with descriptions
DESCRIBED_MODELS=$(python3 -c "
import json
m = json.load(open('$MANIFEST'))
models = {k: v for k, v in m['nodes'].items() if v['resource_type'] == 'model'}
described = sum(1 for v in models.values() if v.get('description'))
total_cols = sum(len(v.get('columns', {})) for v in models.values())
print(f'{described}/{len(models)} models with descriptions, {total_cols} columns')
" 2>/dev/null || echo "unknown")
log "  Manifest state: $DESCRIBED_MODELS"

log "Stage complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage 2-3 (--full only): BigQuery setup + data generation + extraction
# =====================================================================
if [[ "$FULL_DEPLOY" == "true" ]]; then
    STAGE=$((STAGE + 1))
    log ""
    log "================================================================"
    log "  Stage $STAGE: Generate & Load SaaS Source Data to BigQuery"
    log "================================================================"
    STAGE_START=$(date +%s)

    log "Creating BQ datasets and tables..."
    python3 scripts/setup_bigquery_tables.py \
        2>&1 | tee -a "$LOG_FILE" \
        || fail "BQ table setup failed"

    log "Generating ~180K rows of synthetic data..."
    python3 demo/scripts/demo_data/create_saas_sources.py \
        --project-id "$GCP_PROJECT_ID" \
        --verify \
        2>&1 | tee -a "$LOG_FILE" \
        || fail "SaaS data generation failed"

    log "Stage complete ($(elapsed $STAGE_START))"

    STAGE=$((STAGE + 1))
    log ""
    log "================================================================"
    log "  Stage $STAGE: Extract BigQuery Metadata"
    log "================================================================"
    STAGE_START=$(date +%s)

    log "Running BigQueryExtractor..."
    knowledge-extract -c "$CONFIG" run --plugin BigQueryExtractor \
        2>&1 | tee -a "$LOG_FILE" \
        || fail "BigQuery extraction failed"

    log "Stage complete ($(elapsed $STAGE_START))"
fi

# =====================================================================
# Stage N: Load dbt + Dataplex data into Neo4j
# =====================================================================
STAGE=$((STAGE + 1))
log ""
log "================================================================"
log "  Stage $STAGE: Load dbt + Dataplex Data into Neo4j"
log "================================================================"
STAGE_START=$(date +%s)

log "Running load_dataplex_demo.py (dbt extraction + glossary + catalog)..."
log "  dbt extractor reads from patched manifest.json (descriptions included)"
log "  Dataplex catalog reads from enriched demo_catalog_entries.json"
python3 scripts/load_dataplex_demo.py --skip-enrich \
    2>&1 | tee -a "$LOG_FILE" \
    || fail "dbt + Dataplex loading failed"

log "Stage complete ($(elapsed $STAGE_START))"

# =====================================================================
# Stage N+1: Graph Intelligence Pipeline
# =====================================================================
if [[ "$SKIP_INTEL" == "true" ]]; then
    log ""
    log "Skipping intelligence pipeline (--skip-intel)"
else
    STAGE=$((STAGE + 1))
    log ""
    log "================================================================"
    log "  Stage $STAGE: Graph Intelligence Pipeline"
    log "================================================================"
    STAGE_START=$(date +%s)

    log "Running entity resolution, column resolution, discovery, tags, health..."
    bash scripts/daily_intelligence.sh "$CONFIG" "${GCP_PROJECT_ID:-}" us \
        2>&1 | tee -a "$LOG_FILE" \
        || warn "Intelligence pipeline had non-zero exit (some steps may have failed)"

    log "Stage complete ($(elapsed $STAGE_START))"
fi

# =====================================================================
# Stage N+2: Verification
# =====================================================================
# === VERIFICATION ===
STAGE=$((STAGE + 1))
log ""
log "================================================================"
log "  Stage $STAGE: Verification — Descriptions in Graph"
log "================================================================"
STAGE_START=$(date +%s)

ISSUES=0

# Check: entities total
log "Checking Neo4j entity counts..."
python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os, json

cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
adapter = Neo4jAdapter(cfg)
adapter.connect()

# Total entities
total = adapter.query('MATCH (n:Entity) RETURN count(n) AS c')[0]['c']
print(f'  Total entities: {total}')

# Entity type breakdown
types = adapter.query('MATCH (n:Entity) RETURN n.entity_type AS t, count(n) AS c ORDER BY c DESC')
for row in types:
    print(f'    {row[\"t\"]}: {row[\"c\"]}')

# Total relationships
rels = adapter.query('MATCH ()-[r]->() RETURN count(r) AS c')[0]['c']
print(f'  Total relationships: {rels}')

# SAME_AS count
same_as = adapter.query(\"MATCH ()-[r]->() WHERE type(r) CONTAINS 'SAME_AS' RETURN count(r) AS c\")[0]['c']
print(f'  SAME_AS links: {same_as}')

adapter.close()
" 2>&1 | tee -a "$LOG_FILE" || warn "Entity count check failed"

# Check: dbt models with descriptions in graph
log ""
log "Checking dbt model descriptions in graph..."
DESCRIBED_IN_GRAPH=$(python3 -c "
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
import os, json

cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
adapter = Neo4jAdapter(cfg)
adapter.connect()

# dbt models with descriptions
result = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'dbt_model'
    RETURN
        count(n) AS total,
        count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS described
''')
total = result[0]['total']
described = result[0]['described']
print(f'{described}/{total}')

# Show sample described models
samples = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'dbt_model'
      AND n.description IS NOT NULL
      AND n.description <> ''
    RETURN n.name AS name, substring(n.description, 0, 80) AS desc_preview
    ORDER BY n.name
    LIMIT 5
''')
for s in samples:
    print(f'    {s[\"name\"]}: {s[\"desc_preview\"]}...')

# Show undescribed models (wizard targets)
undescribed = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'dbt_model'
      AND (n.description IS NULL OR n.description = '')
    RETURN n.name AS name
    ORDER BY n.name
''')
if undescribed:
    names = [r['name'] for r in undescribed]
    joined = ', '.join(names)
    print(f'  Undescribed (wizard targets): {joined}')

adapter.close()
" 2>&1 | tee -a "$LOG_FILE" || echo "0/0")

log "  dbt models with descriptions: $DESCRIBED_IN_GRAPH"
# Parse the count
DESCRIBED_COUNT=$(echo "$DESCRIBED_IN_GRAPH" | head -1 | cut -d'/' -f1)
TOTAL_MODELS=$(echo "$DESCRIBED_IN_GRAPH" | head -1 | cut -d'/' -f2)
if [[ "${DESCRIBED_COUNT:-0}" -lt 40 ]]; then
    warn "Expected 45+ described models, found $DESCRIBED_COUNT"
    ISSUES=$((ISSUES + 1))
fi

# Check: dbt columns with descriptions in graph
log ""
log "Checking dbt column descriptions in graph..."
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
adapter = Neo4jAdapter(cfg)
adapter.connect()

# Column entities with descriptions (entity_type is 'column', not 'dbt_column')
result = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'column' AND n.source_plugin = 'DbtExtractor'
    RETURN
        count(n) AS total,
        count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS described
''')
total = result[0]['total']
described = result[0]['described']
print(f'  dbt columns: {described}/{total} with descriptions')

# BQ columns with descriptions
result_bq = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'column' AND n.source_plugin = 'BigQueryExtractor'
    RETURN
        count(n) AS total,
        count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS described
''')
total_bq = result_bq[0]['total']
described_bq = result_bq[0]['described']
print(f'  BQ columns: {described_bq}/{total_bq} with descriptions')

# Source entities with descriptions
result2 = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'dbt_source'
    RETURN
        count(n) AS total,
        count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS described
''')
total2 = result2[0]['total']
described2 = result2[0]['described']
print(f'  dbt sources: {described2}/{total2} with descriptions')

# Catalog entries with descriptions
result3 = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'catalog_entry'
    RETURN
        count(n) AS total,
        count(CASE WHEN n.description IS NOT NULL AND n.description <> '' THEN 1 END) AS described
''')
total3 = result3[0]['total']
described3 = result3[0]['described']
print(f'  Catalog entries: {described3}/{total3} with descriptions')

# Glossary terms
result4 = adapter.query('''
    MATCH (n:Entity)
    WHERE n.entity_type = 'glossary_term'
    RETURN count(n) AS total
''')
print(f'  Glossary terms: {result4[0][\"total\"]}')

# DEFINES relationships (glossary → entity)
result5 = adapter.query(\"\"\"
    MATCH ()-[r]->()
    WHERE type(r) CONTAINS 'DEFINES'
    RETURN count(r) AS total
\"\"\")
print(f'  DEFINES relationships: {result5[0][\"total\"]}')

adapter.close()
" 2>&1 | tee -a "$LOG_FILE" || warn "Column description check failed"

log ""
log "Verification complete ($(elapsed $STAGE_START))"

# =====================================================================
# Summary
# =====================================================================
TOTAL_TIME=$(elapsed $DEPLOY_START)
log ""
log "================================================================"
log "  Enriched Data Deployment Complete"
log "================================================================"
log "  Total time:    $TOTAL_TIME"
log "  Issues:        $ISSUES"
log "  Log file:      $LOG_FILE"
log ""
log "  What was deployed:"
log "    - manifest.json patched with descriptions from 14 _schema.yml files"
log "    - dbt models + columns + sources loaded into Neo4j (with descriptions)"
log "    - Dataplex glossary (54 terms, 5 categories) loaded"
log "    - Dataplex catalog (15 entries with enriched column descriptions) loaded"
if [[ "$SKIP_INTEL" != "true" ]]; then
    log "    - Entity resolution (SAME_AS cross-system links)"
    log "    - Column resolution, tag propagation, health snapshot"
fi
if [[ "$FULL_DEPLOY" == "true" ]]; then
    log "    - BigQuery tables created and loaded with ~180K rows"
    log "    - BigQuery metadata extracted into Neo4j"
fi
log ""
log "  Next steps:"
log "    ./scripts/start_api.sh --bg     # Start Graph API (port 8000)"
log "    ./scripts/start_ui.sh --bg      # Start Graph Explorer UI (port 5173)"
log "================================================================"

if [[ "$ISSUES" -gt 0 ]]; then
    log "WARNING: $ISSUES verification issues found. Check log for details."
    exit 1
fi
