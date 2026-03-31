#!/usr/bin/env bash
# run_context_eval.sh — Run the context package evaluation loop
#
# This script automates the context eval + feedback + enrichment cycle:
#   1. Run context eval (40 questions x 6 roles = 240 pipeline calls)
#   2. Submit feedback to Graph API
#   3. Run enrichment pipeline (resolve → discover → enrich → snapshot)
#   4. Re-evaluate to measure improvement
#   5. Show score comparison
#
# Usage:
#   ./scripts/run_context_eval.sh                          # Full cycle
#   ./scripts/run_context_eval.sh --iterations 3           # 3 improvement cycles
#   ./scripts/run_context_eval.sh --category single_metric_lookup
#   ./scripts/run_context_eval.sh --strategy embedding     # Single strategy
#   ./scripts/run_context_eval.sh --compare-strategies     # Compare all 3 strategies
#   ./scripts/run_context_eval.sh --baseline-only          # Eval only, no feedback
#   ./scripts/run_context_eval.sh --skip-llm-judge         # Skip LLM judge
#
# Prerequisites:
#   - Graph API running on port 8000
#   - Neo4j running (for enrichment)
#
# Output:
#   - JSON + Markdown reports in reports/context_eval/
#   - Score history via: python3 scripts/context_eval.py history

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

# ─── Defaults ───
ITERATIONS=1
CATEGORY=""
DIFFICULTY=""
ROLE=""
QUESTION=""
STRATEGY=""
CONCURRENCY=1
SKIP_ENRICH=false
SKIP_LLM_JUDGE=false
SKIP_E2E=false
BASELINE_ONLY=false
COMPARE_STRATEGIES=false
VERBOSE=""
GRAPH_URL="http://localhost:8000/api/v1"
OUTPUT_DIR="reports/context_eval"
TIMEOUT=15

# ─── Parse args ───
while [[ $# -gt 0 ]]; do
    case $1 in
        --iterations)          ITERATIONS="$2"; shift 2 ;;
        --category)            CATEGORY="$2"; shift 2 ;;
        --difficulty)          DIFFICULTY="$2"; shift 2 ;;
        --role)                ROLE="$2"; shift 2 ;;
        --question)            QUESTION="$2"; shift 2 ;;
        --strategy)            STRATEGY="$2"; shift 2 ;;
        --concurrency)         CONCURRENCY="$2"; shift 2 ;;
        --skip-enrich)         SKIP_ENRICH=true; shift ;;
        --skip-llm-judge)      SKIP_LLM_JUDGE=true; shift ;;
        --skip-e2e)            SKIP_E2E=true; shift ;;
        --baseline-only)       BASELINE_ONLY=true; shift ;;
        --compare-strategies)  COMPARE_STRATEGIES=true; shift ;;
        --verbose|-v)          VERBOSE="-v"; shift ;;
        --graph-url)           GRAPH_URL="$2"; shift 2 ;;
        --output-dir)          OUTPUT_DIR="$2"; shift 2 ;;
        --timeout)             TIMEOUT="$2"; shift 2 ;;
        --help|-h)
            head -25 "$0" | grep "^#" | sed 's/^# \?//'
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
    local cmd="python3 scripts/context_eval.py run"
    cmd+=" --graph-url $GRAPH_URL"
    cmd+=" --output-dir $OUTPUT_DIR"
    cmd+=" --timeout $TIMEOUT"
    cmd+=" --concurrency $CONCURRENCY"
    [[ -n "$CATEGORY" ]] && cmd+=" --category $CATEGORY"
    [[ -n "$DIFFICULTY" ]] && cmd+=" --difficulty $DIFFICULTY"
    [[ -n "$ROLE" ]] && cmd+=" --role $ROLE"
    [[ -n "$QUESTION" ]] && cmd+=" --question $QUESTION"
    [[ -n "$STRATEGY" ]] && cmd+=" --strategy $STRATEGY"
    [[ -n "$VERBOSE" ]] && cmd+=" $VERBOSE"
    [[ "$SKIP_LLM_JUDGE" == "true" ]] && cmd+=" --skip-llm-judge"
    [[ "$SKIP_E2E" == "true" ]] && cmd+=" --skip-e2e"
    [[ "$skip_fb" == "true" ]] && cmd+=" --skip-feedback"
    echo "$cmd"
}

# ─── Pre-flight checks ───
banner "Pre-flight checks"

echo "[$(timestamp)] Checking Graph API at $GRAPH_URL..."
if ! curl -sf "${GRAPH_URL%/}" > /dev/null 2>&1 && ! curl -sf "${GRAPH_URL%/api/v1}" > /dev/null 2>&1; then
    echo "ERROR: Graph API not reachable at $GRAPH_URL"
    echo "Start it with: ./scripts/start_api.sh --bg"
    exit 1
fi
echo "  Graph API: OK"

mkdir -p "$OUTPUT_DIR"

# ─── Compare strategies mode ───
if [[ "$COMPARE_STRATEGIES" == "true" ]]; then
    banner "Strategy Comparison"
    cmd="python3 scripts/context_eval.py compare-strategies"
    cmd+=" --graph-url $GRAPH_URL"
    cmd+=" --output-dir $OUTPUT_DIR"
    [[ "$SKIP_LLM_JUDGE" == "true" ]] && cmd+=" --skip-llm-judge"
    [[ "$SKIP_E2E" == "true" ]] && cmd+=" --skip-e2e"
    [[ -n "$VERBOSE" ]] && cmd+=" $VERBOSE"
    eval "$cmd"
    exit 0
fi

# ─── Baseline-only mode ───
if [[ "$BASELINE_ONLY" == "true" ]]; then
    banner "Baseline Eval (no feedback, no enrichment)"
    echo "[$(timestamp)] Running baseline evaluation..."
    eval "$(build_eval_cmd true)"
    echo ""
    echo "[$(timestamp)] Baseline complete. View scores:"
    echo "  python3 scripts/context_eval.py scores"
    echo "  python3 scripts/context_eval.py history"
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

    # Step 3: Re-evaluate (skip feedback on measurement run)
    echo ""
    echo "[$(timestamp)] Step 3: Re-evaluating to measure improvement..."
    eval "$(build_eval_cmd true)"

    # Step 4: Show scores
    echo ""
    python3 scripts/context_eval.py scores --output-dir "$OUTPUT_DIR"

done

# ─── Final summary ───
banner "Loop Complete ($ITERATIONS iterations)"
echo ""
python3 scripts/context_eval.py history --output-dir "$OUTPUT_DIR"
echo ""
echo "Reports saved to: $OUTPUT_DIR/"
echo "View scores:   python3 scripts/context_eval.py scores"
echo "View history:  python3 scripts/context_eval.py history"
echo "Compare runs:  python3 scripts/context_eval.py diff <report_a.json> <report_b.json>"
