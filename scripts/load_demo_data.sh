#!/bin/bash
# Load all demo data into Neo4j (idempotent -- clears and reloads).
#
# Usage:
#   ./scripts/load_demo_data.sh
#
# Prerequisites:
#   - Neo4j running (./scripts/start_neo4j.sh)
#   - Python deps installed (pip install -r requirements.txt)

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR"

echo "=== Loading Dataplex demo data ==="
python3 scripts/load_dataplex_demo.py

echo ""
echo "=== Running entity resolution ==="
python3 -m knowledge_extraction.cli resolve --all 2>/dev/null || echo "  (skipped -- CLI resolve not available or no matches)"

echo ""
echo "=== Running relationship discovery ==="
python3 -m knowledge_extraction.cli discover --strategy all 2>/dev/null || echo "  (skipped -- CLI discover not available or no matches)"

echo ""
echo "=== Taking health snapshot ==="
python3 -m knowledge_extraction.cli snapshot 2>/dev/null || echo "  (skipped -- CLI snapshot not available)"

echo ""
echo "=== Done ==="
echo "Verify: curl -s http://localhost:8000/api/v1/statistics/ | python3 -m json.tool"
