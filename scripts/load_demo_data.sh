#!/bin/bash
# Load all demo data into Neo4j (idempotent — clears and reloads).
#
# Pipeline:
#   1. (Optional) Setup BQ tables + run BigQueryExtractor
#   2. Load dbt data (models, sources, columns, semantic layer metrics)
#      + Dataplex demo data (glossary, catalog)
#   3. Daily intelligence: entity resolution, column resolution, usage ingestion,
#      relationship discovery, tag enrichment, learning, health snapshot
#
# Step 2 is handled by load_dataplex_demo.py (extraction only).
# Step 3 is handled by daily_intelligence.sh (full intelligence pipeline).
# Step 1 requires GCP credentials and is skipped if unavailable.
#
# Usage:
#   ./scripts/load_demo_data.sh
#
# Prerequisites:
#   - Neo4j running (./scripts/start_neo4j.sh)
#   - Python deps installed (pip install -r requirements.txt)
#   - (Optional) GCP auth for BigQuery: gcloud auth application-default login

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

export GCP_PROJECT_ID="${GCP_PROJECT_ID:-jsk-dataplex-demo-380508}"
export NEO4J_PASSWORD="${NEO4J_PASSWORD:-knowledge_graph_password}"

# Step 1 (optional): BigQuery extraction — requires GCP credentials
if [ "${SKIP_BQ:-}" != "1" ] && command -v gcloud &>/dev/null; then
    echo "=== Step 1a: Setup BigQuery tables ==="
    python3 scripts/setup_bigquery_tables.py || echo "  (skipped — setup_bigquery_tables.py failed)"

    echo ""
    echo "=== Step 1a-2: Generate and load SaaS source data ==="
    python3 demo/scripts/demo_data/create_saas_sources.py \
        --project-id "$GCP_PROJECT_ID" \
        --seed 42 || echo "  (skipped — run with --dry-run for local testing)"

    echo ""
    echo "=== Step 1b: Run BigQueryExtractor ==="
    python3 -m knowledge_extraction.cli run --plugin BigQueryExtractor || echo "  (skipped — BigQueryExtractor failed)"
    echo ""
else
    echo "=== Step 1: BigQuery extraction skipped (no GCP credentials or SKIP_BQ=1) ==="
    echo ""
fi

# Step 1.5: Patch manifest.json with descriptions from _schema.yml and _sources.yml
# (Since we don't run `dbt parse`, descriptions must be patched into the manifest)
echo "=== Step 1.5: Patch manifest with YAML descriptions ==="
python3 scripts/update_manifest_descriptions.py

echo ""

# Step 2: dbt + Dataplex extraction (no enrichment — daily_intelligence handles that)
echo "=== Step 2: Load demo data ==="
python3 scripts/load_dataplex_demo.py --skip-enrich

echo ""

# Step 3: Full intelligence pipeline (resolution, discovery, tags, learning, health)
echo "=== Step 3: Run daily intelligence pipeline ==="
"$SCRIPT_DIR/daily_intelligence.sh"

echo ""
echo "=== Done ==="
echo "Verify: curl -s http://localhost:8000/api/v1/statistics/ | python3 -m json.tool"
