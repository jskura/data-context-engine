#!/usr/bin/env bash
# run_eval_loop.sh — Run the full eval-feedback-enrich-eval improvement cycle
#
# This script automates the improvement loop:
#   1. Run eval (75 questions x 6 roles = 450 pipeline calls)
#   2. Submit feedback to NL2SQL + Graph API
#   3. Run enrichment pipeline (resolve → discover → enrich → learn → snapshot)
#   4. Run eval again to measure improvement
#   5. Show score comparison
#
# Usage:
#   ./scripts/run_eval_loop.sh                    # 1 full cycle (baseline + post-enrichment)
#   ./scripts/run_eval_loop.sh --iterations 3     # 3 improvement cycles
#   ./scripts/run_eval_loop.sh --category revenue_disambiguation  # Single category
#   ./scripts/run_eval_loop.sh --skip-enrich      # Skip enrichment (eval+feedback only)
#   ./scripts/run_eval_loop.sh --baseline-only     # Just run baseline, no feedback/enrich
#   ./scripts/run_eval_loop.sh --concurrency 4    # Parallel pipeline calls
#
# Prerequisites:
#   - NL2SQL service running on port 8001
#   - Graph API running on port 8000
#   - Neo4j running (for enrichment)
#
# Output:
#   - JSON + Markdown reports in reports/eval/
#   - Score comparison printed to stdout after each iteration
#   - Full history available via: python3 scripts/eval_loop.py history

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# ─── Defaults ───
ITERATIONS=1
CATEGORY=""
ROLE=""
QUESTION=""
CONCURRENCY=1
SKIP_ENRICH=false
BASELINE_ONLY=false
VERBOSE=""
NL2SQL_URL="http://localhost:8001/api/v1"
GRAPH_URL="http://localhost:8000/api/v1"
OUTPUT_DIR="reports/eval"
TIMEOUT=30

# ─── Parse args ───
while [[ $# -gt 0 ]]; do
    case $1 in
        --iterations)     ITERATIONS="$2"; shift 2 ;;
        --category)       CATEGORY="$2"; shift 2 ;;
        --role)           ROLE="$2"; shift 2 ;;
        --question)       QUESTION="$2"; shift 2 ;;
        --concurrency)    CONCURRENCY="$2"; shift 2 ;;
        --skip-enrich)    SKIP_ENRICH=true; shift ;;
        --baseline-only)  BASELINE_ONLY=true; shift ;;
        --verbose|-v)     VERBOSE="-v"; shift ;;
        --nl2sql-url)     NL2SQL_URL="$2"; shift 2 ;;
        --graph-url)      GRAPH_URL="$2"; shift 2 ;;
        --output-dir)     OUTPUT_DIR="$2"; shift 2 ;;
        --timeout)        TIMEOUT="$2"; shift 2 ;;
        --help|-h)
            head -30 "$0" | grep "^#" | sed 's/^# \?//'
            exit 0
            ;;
        *) echo "Unknown option: $1"; exit 1 ;;
    esac
done

# ─── Helpers ───
timestamp() { date +"%Y-%m-%d %H:%M:%S"; }
banner() {
    echo ""
    echo "$(printf '=%.0s' {1..60})"
    echo "  $1"
    echo "$(printf '=%.0s' {1..60})"
}

build_eval_cmd() {
    local skip_fb="${1:-false}"
    local cmd="python3 scripts/eval_loop.py run"
    cmd+=" --nl2sql-url $NL2SQL_URL"
    cmd+=" --graph-url $GRAPH_URL"
    cmd+=" --output-dir $OUTPUT_DIR"
    cmd+=" --timeout $TIMEOUT"
    cmd+=" --concurrency $CONCURRENCY"
    [[ -n "$CATEGORY" ]] && cmd+=" --category $CATEGORY"
    [[ -n "$ROLE" ]] && cmd+=" --role $ROLE"
    [[ -n "$QUESTION" ]] && cmd+=" --question $QUESTION"
    [[ -n "$VERBOSE" ]] && cmd+=" $VERBOSE"
    [[ "$skip_fb" == "true" ]] && cmd+=" --skip-feedback"
    echo "$cmd"
}

# ─── Pre-flight checks ───
banner "Pre-flight checks"

echo "[$(timestamp)] Checking NL2SQL service at $NL2SQL_URL..."
NL2SQL_BASE="${NL2SQL_URL%/api/v1}"
NL2SQL_BASE="${NL2SQL_BASE%/}"
if ! curl -sf "${NL2SQL_BASE}/health" > /dev/null 2>&1; then
    echo "ERROR: NL2SQL service not reachable at $NL2SQL_URL"
    echo "Start it with: ./scripts/start_nl2sql.sh --bg"
    exit 1
fi
echo "  NL2SQL service: OK"

echo "[$(timestamp)] Checking Graph API at $GRAPH_URL..."
if ! curl -sf "${GRAPH_URL%/api/v1}/health" > /dev/null 2>&1 && \
   ! curl -sf "${GRAPH_URL}/graph/health" > /dev/null 2>&1; then
    echo "WARNING: Graph API not reachable at $GRAPH_URL (feedback will fail)"
fi
echo "  Graph API: checked"

mkdir -p "$OUTPUT_DIR"

# ─── Baseline-only mode ───
if [[ "$BASELINE_ONLY" == "true" ]]; then
    banner "Baseline Eval (no feedback, no enrichment)"
    echo "[$(timestamp)] Running baseline evaluation..."
    eval "$(build_eval_cmd true)"
    echo ""
    echo "[$(timestamp)] Baseline complete. View scores:"
    echo "  python3 scripts/eval_loop.py scores"
    echo "  python3 scripts/eval_loop.py history"
    exit 0
fi

# ─── Iteration loop ───
for i in $(seq 1 "$ITERATIONS"); do
    banner "Iteration $i of $ITERATIONS"

    # Step 1: Run eval + submit feedback
    echo "[$(timestamp)] Step 1: Running evaluation with feedback..."
    eval "$(build_eval_cmd false)"

    # Step 2: Enrichment
    if [[ "$SKIP_ENRICH" == "false" ]]; then
        echo ""
        echo "[$(timestamp)] Step 2: Running enrichment pipeline..."
        if bash scripts/daily_intelligence.sh 2>&1; then
            echo "[$(timestamp)] Enrichment completed."
        else
            echo "[$(timestamp)] WARNING: Enrichment failed (continuing anyway)."
        fi
    else
        echo "[$(timestamp)] Step 2: Skipping enrichment (--skip-enrich)"
    fi

    # Step 3: Re-evaluate to measure improvement (skip feedback on final measurement)
    echo ""
    echo "[$(timestamp)] Step 3: Re-evaluating to measure improvement..."
    eval "$(build_eval_cmd true)"

    # Step 4: Show scores
    echo ""
    python3 scripts/eval_loop.py scores --output-dir "$OUTPUT_DIR"

done

# ─── Final summary ───
banner "Loop Complete ($ITERATIONS iterations)"
echo ""
python3 scripts/eval_loop.py history --output-dir "$OUTPUT_DIR"
echo ""
echo "Reports saved to: $OUTPUT_DIR/"
echo "View scores:   python3 scripts/eval_loop.py scores"
echo "View history:  python3 scripts/eval_loop.py history"
echo "Compare runs:  python3 scripts/eval_loop.py diff <report_a.json> <report_b.json>"
