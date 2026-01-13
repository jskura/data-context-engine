"""
Validate Endpoint - Dry-run SQL against BigQuery

Step 5 of the NL2SQL pipeline.
Validates SQL syntax and returns execution plan without running the query.
"""

import time
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from ..models.requests import ValidateRequest
from ..models.responses import (
    ValidateResponse,
    ResponseStatus,
    ValidationResult,
    ExecutionPlan,
    ExecutionStage,
)
from ..dependencies import get_bigquery_client
from ...config import get_config

router = APIRouter(prefix="/validate", tags=["validate"])


@router.post("", response_model=ValidateResponse)
async def validate_sql(
    request: ValidateRequest,
    # bq_client = Depends(get_bigquery_client),
) -> ValidateResponse:
    """
    Validate SQL using BigQuery dry-run.

    This is Step 5 of the NL2SQL pipeline:
    1. Parse SQL for syntax errors
    2. Check table and column existence
    3. Verify permissions
    4. Return execution plan with cost estimate

    The dry-run does NOT execute the query - it only validates and estimates.

    Returns:
        ValidateResponse with validation results and execution plan.
    """
    start_time = time.time()
    config = get_config()

    # Get project ID
    project_id = request.project_id or config.bigquery.project_id

    if not project_id:
        return ValidateResponse(
            request_id=request.request_id,
            status=ResponseStatus.ERROR,
            validation=ValidationResult(
                syntax_valid=False,
                tables_exist=False,
                columns_exist=False,
                permissions_ok=False,
                errors=["No GCP project ID configured. Set GOOGLE_CLOUD_PROJECT or provide project_id."]
            ),
            execution_plan=None,
            warnings=[],
            suggestions=["Configure GCP project ID to enable SQL validation"],
            processing_time_ms=int((time.time() - start_time) * 1000)
        )

    # TODO: Replace with actual BigQuery dry-run
    # For now, do basic validation and return mock execution plan

    validation_result, errors = _validate_sql_basic(request.sql)

    if not validation_result.syntax_valid:
        return ValidateResponse(
            request_id=request.request_id,
            status=ResponseStatus.ERROR,
            validation=validation_result,
            execution_plan=None,
            warnings=[],
            suggestions=["Fix syntax errors before validation"],
            processing_time_ms=int((time.time() - start_time) * 1000)
        )

    # Generate mock execution plan
    execution_plan = _generate_mock_execution_plan(request.sql)

    # Generate warnings and suggestions
    warnings, suggestions = _analyze_query(request.sql)

    processing_time = int((time.time() - start_time) * 1000)

    return ValidateResponse(
        request_id=request.request_id,
        status=ResponseStatus.SUCCESS,
        validation=validation_result,
        execution_plan=execution_plan,
        warnings=warnings,
        suggestions=suggestions,
        processing_time_ms=processing_time
    )


def _validate_sql_basic(sql: str) -> tuple[ValidationResult, list[str]]:
    """
    Basic SQL validation without BigQuery.

    TODO: Replace with actual BigQuery dry-run.
    """
    errors = []
    sql_upper = sql.upper()

    # Check for required keywords
    has_select = "SELECT" in sql_upper
    has_from = "FROM" in sql_upper

    if not has_select:
        errors.append("Missing SELECT keyword")
    if not has_from:
        errors.append("Missing FROM keyword")

    # Check for dangerous operations
    dangerous = ["DROP", "DELETE", "TRUNCATE", "INSERT", "UPDATE", "ALTER", "CREATE"]
    for keyword in dangerous:
        if keyword in sql_upper and "CREATE TABLE" not in sql_upper:
            errors.append(f"Query contains potentially dangerous operation: {keyword}")

    # Check for unclosed quotes/parentheses
    if sql.count("'") % 2 != 0:
        errors.append("Unclosed single quote")
    if sql.count('"') % 2 != 0:
        errors.append("Unclosed double quote")
    if sql.count("(") != sql.count(")"):
        errors.append("Mismatched parentheses")

    syntax_valid = len(errors) == 0 and has_select and has_from

    return ValidationResult(
        syntax_valid=syntax_valid,
        tables_exist=syntax_valid,  # Assume true for mock
        columns_exist=syntax_valid,  # Assume true for mock
        permissions_ok=syntax_valid,  # Assume true for mock
        errors=errors
    ), errors


def _generate_mock_execution_plan(sql: str) -> ExecutionPlan:
    """
    Generate a mock execution plan.

    TODO: Replace with actual BigQuery dry-run results.
    """
    stages = []
    sql_upper = sql.upper()

    # Estimate based on SQL structure
    stage_num = 1

    # Stage 1: Table scan
    if "FROM" in sql_upper:
        # Find table name
        from_idx = sql_upper.find("FROM")
        table_part = sql[from_idx + 5:].strip().split()[0]
        table_name = table_part.strip("`").split(".")[-1]

        stages.append(ExecutionStage(
            stage=stage_num,
            operation="READ",
            table=table_name,
            rows_estimated=10000000,
            bytes_estimated=100000000
        ))
        stage_num += 1

    # Stage 2: Filter (if WHERE)
    if "WHERE" in sql_upper:
        # Extract predicate
        where_idx = sql_upper.find("WHERE")
        predicate_end = min(
            sql_upper.find("GROUP", where_idx) if "GROUP" in sql_upper[where_idx:] else len(sql),
            sql_upper.find("ORDER", where_idx) if "ORDER" in sql_upper[where_idx:] else len(sql),
            sql_upper.find("LIMIT", where_idx) if "LIMIT" in sql_upper[where_idx:] else len(sql)
        )
        predicate = sql[where_idx + 6:predicate_end].strip()

        stages.append(ExecutionStage(
            stage=stage_num,
            operation="FILTER",
            predicate=predicate[:100],
            rows_estimated=3000000
        ))
        stage_num += 1

    # Stage 3: Join (if JOIN)
    if "JOIN" in sql_upper:
        stages.append(ExecutionStage(
            stage=stage_num,
            operation="JOIN",
            type="HASH",
            tables=["fact_table", "dimension_table"],
            rows_estimated=3000000
        ))
        stage_num += 1

    # Stage 4: Aggregate (if GROUP BY)
    if "GROUP BY" in sql_upper:
        stages.append(ExecutionStage(
            stage=stage_num,
            operation="AGGREGATE",
            function="SUM/COUNT",
            rows_estimated=100000
        ))
        stage_num += 1

    # Stage 5: Sort (if ORDER BY)
    if "ORDER BY" in sql_upper:
        limit = 1000
        if "LIMIT" in sql_upper:
            limit_idx = sql_upper.find("LIMIT")
            try:
                limit = int(sql[limit_idx + 6:].strip().split()[0])
            except (ValueError, IndexError):
                pass

        stages.append(ExecutionStage(
            stage=stage_num,
            operation="SORT + LIMIT",
            rows_output=limit
        ))

    # Calculate estimates
    estimated_bytes = 100000000  # 100 MB base
    if "JOIN" in sql_upper:
        estimated_bytes *= 2
    if "WHERE" in sql_upper:
        estimated_bytes //= 3

    # BigQuery pricing: $5 per TB
    estimated_cost = (estimated_bytes / 1e12) * 5

    return ExecutionPlan(
        estimated_bytes_processed=estimated_bytes,
        estimated_bytes_billed=estimated_bytes,
        estimated_cost_usd=round(estimated_cost, 4),
        stages=stages
    )


def _analyze_query(sql: str) -> tuple[list[str], list[str]]:
    """
    Analyze query for warnings and suggestions.
    """
    warnings = []
    suggestions = []
    sql_upper = sql.upper()

    # Check for SELECT *
    if "SELECT *" in sql_upper or "SELECT\n*" in sql_upper:
        warnings.append("SELECT * may return more columns than needed")
        suggestions.append("Specify only the columns you need to reduce data transfer")

    # Check for missing LIMIT
    if "LIMIT" not in sql_upper:
        warnings.append("No LIMIT clause - query may return many rows")
        suggestions.append("Add LIMIT clause for interactive queries")

    # Check for partition filter
    if "DATE" in sql_upper and "WHERE" in sql_upper:
        if "order_date" not in sql.lower():
            suggestions.append("Consider filtering on partition column (order_date) for better performance")

    # Check for expensive operations
    if "CROSS JOIN" in sql_upper:
        warnings.append("CROSS JOIN can be very expensive")

    if sql_upper.count("JOIN") > 3:
        warnings.append(f"Query has {sql_upper.count('JOIN')} joins - consider simplifying")

    return warnings, suggestions
