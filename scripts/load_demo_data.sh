#!/bin/bash
# Load all demo data into Neo4j (idempotent — clears and reloads).
#
# Pipeline:
#   1. (Optional) Setup BQ tables + run BigQueryExtractor
#   2. Load dbt + Dataplex demo data
#   3. Entity resolution (SAME_AS cross-system links)
#   4. Relationship discovery (structural similarity, patterns)
#   5. Health snapshot
#
# Steps 2-5 are handled by load_dataplex_demo.py in a single run.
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

# Steps 2-5: dbt + Dataplex extraction, entity resolution, discovery, health
echo "=== Steps 2-5: Load demo data + enrich graph ==="
python3 scripts/load_dataplex_demo.py

echo ""
echo "=== Done ==="
echo "Verify: curl -s http://localhost:8000/api/v1/statistics/ | python3 -m json.tool"
