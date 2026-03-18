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
#   7. Generate embeddings (Gemini semantic + structural fallback) for all entities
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

EMBEDDING_BATCH_SIZE="${EMBEDDING_BATCH_SIZE:-50}"

log "=== Daily Intelligence Run ==="
log "Config:  $CONFIG"
log "Project: ${PROJECT_ID:-<none — usage ingestion will be skipped>}"
log "Location: $BQ_LOCATION"

# --- Step 1: Entity Resolution ---
log "Step 1/7: Running entity resolution..."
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
    log "Step 2/7: Ingesting BigQuery usage data..."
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
    log "Step 2/7: Skipped (no GCP project ID — pass as 2nd arg to enable)"
fi

# --- Step 3: Discovery ---
log "Step 3/7: Running relationship discovery..."
knowledge-extract -c "$CONFIG" discover \
    --strategy co_occurrence \
    2>&1 | tee -a "$LOG_FILE"
log "Step 3 complete: Discovery finished"

# --- Step 4: Tag enrichment ---
log "Step 4/7: Running tag seeding and propagation..."
knowledge-extract -c "$CONFIG" enrich \
    --strategy tags \
    2>&1 | tee -a "$LOG_FILE"
log "Step 4 complete: Tags enriched"

# --- Step 4b: Schema vocabulary enrichment ---
log "Step 4b: Running vocabulary enrichment (LLM-based alias generation)..."
python3 -c "
import asyncio, os
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
from knowledge_extraction.llm.providers.google import GoogleClient
from knowledge_extraction.llm.models import LLMModel

cfg = StorageConfig(
    uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
    username=os.getenv('NEO4J_USER', 'neo4j'),
    password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
    database=os.getenv('NEO4J_DATABASE', 'neo4j'),
    encrypted=False,
)
adapter = Neo4jAdapter(cfg)
adapter.connect()
llm_client = GoogleClient()
enricher = VocabularyEnricher(adapter, llm_client, model=LLMModel.GEMINI_FLASH_LITE)

async def run():
    result = await enricher.enrich_all()
    print(f'  Enriched {result.tables_enriched} tables, {result.columns_enriched} columns')
    print(f'  Generated {result.total_aliases_generated} aliases, {result.total_questions_generated} questions')
    print(f'  Skipped: {result.tables_skipped}, Failed: {result.tables_failed}')
    print(f'  Duration: {result.duration_seconds:.1f}s')

asyncio.run(run())
adapter.close()
" 2>&1 | tee -a "$LOG_FILE"
log "Step 4b complete: Vocabulary enriched"

# --- Step 5: Learning ---
log "Step 5/7: Processing feedback and detecting patterns..."
knowledge-extract -c "$CONFIG" learn \
    --all \
    2>&1 | tee -a "$LOG_FILE"
log "Step 5 complete: Learning finished"

# --- Step 6: Health snapshot ---
log "Step 6/7: Taking health snapshot..."
knowledge-extract -c "$CONFIG" snapshot \
    2>&1 | tee -a "$LOG_FILE"
log "Step 6 complete: Snapshot recorded"

# --- Step 6b: Ensure semantic vector index exists (Community-compatible ANN search) ---
log "Step 6b: Ensuring semantic vector index..."
python3 -c "
from neo4j import GraphDatabase
import time

driver = GraphDatabase.driver(
    'bolt://localhost:7687',
    auth=('neo4j', __import__('os').getenv('NEO4J_PASSWORD', 'knowledge_graph_password'))
)
with driver.session() as s:
    existing = s.run(\"SHOW INDEXES WHERE name = 'semantic_embedding_index'\").data()
    if existing and existing[0].get('state') == 'ONLINE':
        print('  Vector index already ONLINE')
    else:
        s.run(\"CALL db.index.vector.createNodeIndex('semantic_embedding_index', 'Entity', 'semantic_embedding', 768, 'cosine')\")
        for _ in range(30):
            r = s.run(\"SHOW INDEXES WHERE name = 'semantic_embedding_index'\").data()
            state = r[0].get('state') if r else 'unknown'
            if state == 'ONLINE':
                print(f'  Vector index ONLINE')
                break
            time.sleep(2)
driver.close()
" 2>&1 | tee -a "$LOG_FILE"
log "Step 6b complete"

# --- Step 7: Generate embeddings (requires GCP ADC for Gemini) ---
log "Step 7/7: Generating embeddings for all entities..."
if python3 -c "
import asyncio, os, sys
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.embeddings.dual_engine import DualEmbeddingEngine
from knowledge_extraction.embeddings.models import EmbeddingConfig

BATCH_SIZE = int(os.getenv('EMBEDDING_BATCH_SIZE', '50'))

async def main():
    cfg = StorageConfig(
        uri=os.getenv('NEO4J_URI', 'bolt://localhost:7687'),
        username=os.getenv('NEO4J_USER', 'neo4j'),
        password=os.getenv('NEO4J_PASSWORD', 'knowledge_graph_password'),
        database=os.getenv('NEO4J_DATABASE', 'neo4j'),
        encrypted=False,
    )
    adapter = Neo4jAdapter(cfg)
    adapter.connect()

    # Get all entity IDs that are missing semantic embeddings
    results = adapter.query('''
        MATCH (e:Entity)
        WHERE e.semantic_embedding IS NULL
        RETURN e.id AS id
    ''')
    entity_ids = [r['id'] for r in results if r.get('id')]

    if not entity_ids:
        print('  All entities already have embeddings — nothing to do')
        adapter.close()
        return

    print(f'  Generating embeddings for {len(entity_ids)} entities (batch size {BATCH_SIZE})...')

    engine = DualEmbeddingEngine(adapter, EmbeddingConfig(), use_mock_gemini=False)

    generated = 0
    failed = 0
    for i in range(0, len(entity_ids), BATCH_SIZE):
        batch = entity_ids[i:i + BATCH_SIZE]
        try:
            await engine.generate_embeddings(batch, store=True)
            generated += len(batch)
            print(f'  Progress: {generated}/{len(entity_ids)} entities')
        except Exception as e:
            failed += len(batch)
            print(f'  WARNING: Batch {i//BATCH_SIZE + 1} failed: {e}', file=sys.stderr)

    print(f'  Done: {generated} generated, {failed} failed')
    adapter.close()

asyncio.run(main())
" 2>&1 | tee -a "$LOG_FILE"; then
    log "Step 7 complete: Embeddings generated"
else
    log "WARNING: Step 7 failed (embedding generation) — continuing without embeddings"
fi

log "=== Daily Intelligence Run Complete ==="
log "Log file: $LOG_FILE"
