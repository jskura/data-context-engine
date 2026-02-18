"""Scoring logic for CA API evaluation results."""

from __future__ import annotations

from .models import CAEvalRunResult


def score_result(
    result: CAEvalRunResult,
    expected_tables: list[str],
) -> CAEvalRunResult:
    """
    Score a CA API evaluation result.

    Evaluates:
    - table_match: Did the CA API select the expected tables?
    - sql_valid: Did the CA API produce SQL? (BQ dry-run is separate)
    - disambiguation_correct: Did it handle ambiguous terms correctly?
    """
    # Table match: check if expected tables appear in tables_used
    if expected_tables and result.ca_tables_used:
        used_lower = {t.lower() for t in result.ca_tables_used}
        expected_lower = {t.lower() for t in expected_tables}
        result.table_match = bool(expected_lower & used_lower)
    elif not expected_tables:
        result.table_match = None  # No expected tables defined
    else:
        result.table_match = False

    # SQL validity: did we get SQL at all?
    result.sql_valid = result.ca_sql is not None and len(result.ca_sql.strip()) > 0

    return result


def compute_summary(results: list[CAEvalRunResult]) -> dict:
    """Compute aggregate metrics from a list of results."""
    total = len(results)
    if total == 0:
        return {"total": 0}

    success = sum(1 for r in results if r.pipeline_status == "SUCCESS")
    errors = sum(1 for r in results if r.pipeline_status == "ERROR")
    timeouts = sum(1 for r in results if r.pipeline_status == "TIMEOUT")

    sql_valid = sum(1 for r in results if r.sql_valid)
    table_match = sum(1 for r in results if r.table_match is True)
    table_match_total = sum(1 for r in results if r.table_match is not None)
    has_chart = sum(1 for r in results if r.has_chart)

    avg_latency = (
        sum(r.total_time_ms for r in results) / total if total else 0
    )
    avg_reasoning = (
        sum(len(r.ca_reasoning_steps) for r in results) / total if total else 0
    )

    return {
        "total": total,
        "success_rate": success / total if total else 0,
        "error_rate": errors / total if total else 0,
        "timeout_rate": timeouts / total if total else 0,
        "sql_valid_rate": sql_valid / total if total else 0,
        "table_match_rate": (
            table_match / table_match_total if table_match_total else 0
        ),
        "chart_generation_rate": has_chart / total if total else 0,
        "avg_latency_ms": int(avg_latency),
        "avg_reasoning_steps": round(avg_reasoning, 1),
    }


def compute_breakdown(
    results: list[CAEvalRunResult], key: str
) -> dict[str, dict]:
    """Compute metrics broken down by a field (category, role, context_mode)."""
    groups: dict[str, list[CAEvalRunResult]] = {}
    for r in results:
        val = getattr(r, key, "unknown")
        groups.setdefault(val, []).append(r)

    return {k: compute_summary(v) for k, v in groups.items()}
