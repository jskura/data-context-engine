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
from ..dependencies import get_bigquery_client, StageOperation
from ...config import get_config

router = APIRouter(prefix="/validate", tags=["validate"])


@router.post("", response_model=ValidateResponse)
async def validate_sql(
    request: ValidateRequest,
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

    # Get the BigQuery client
    bq_client = get_bigquery_client()

    # Perform dry-run validation
    dry_run_result = await bq_client.dry_run(request.sql, project_id)

    # Convert dry-run result to validation result
    if dry_run_result.valid:
        validation_result = ValidationResult(
            syntax_valid=True,
            tables_exist=True,  # If dry-run passes, tables exist
            columns_exist=True,  # If dry-run passes, columns exist
            permissions_ok=True,  # If dry-run passes, permissions are ok
            errors=[]
        )

        # Convert execution stages to response format
        stages = []
        for stage in dry_run_result.execution_stages:
            response_stage = ExecutionStage(
                stage=stage.stage_id,
                operation=stage.operation.value,
                table=None,
                predicate=None,
                tables=None,
                type=None,
                function=None,
                rows_estimated=stage.records_read or stage.records_written,
                bytes_estimated=stage.shuffle_output_bytes,
                rows_output=stage.records_written
            )
            stages.append(response_stage)

        execution_plan = ExecutionPlan(
            estimated_bytes_processed=dry_run_result.estimated_bytes_processed,
            estimated_bytes_billed=dry_run_result.estimated_bytes_billed,
            estimated_cost_usd=dry_run_result.estimated_cost_usd,
            stages=stages
        )

        # Generate suggestions based on analysis
        suggestions = _generate_suggestions(
            request.sql,
            dry_run_result.estimated_bytes_processed,
            dry_run_result.warnings
        )

        # Add mock indicator if applicable
        warnings = list(dry_run_result.warnings)
        if dry_run_result.is_mock:
            warnings.insert(0, "Note: BigQuery not available - using mock validation")

        return ValidateResponse(
            request_id=request.request_id,
            status=ResponseStatus.SUCCESS,
            validation=validation_result,
            execution_plan=execution_plan,
            warnings=warnings,
            suggestions=suggestions,
            processing_time_ms=int((time.time() - start_time) * 1000)
        )

    else:
        # Validation failed
        validation_result = ValidationResult(
            syntax_valid=False,
            tables_exist=_check_table_error(dry_run_result.errors),
            columns_exist=_check_column_error(dry_run_result.errors),
            permissions_ok=_check_permission_error(dry_run_result.errors),
            errors=dry_run_result.errors
        )

        suggestions = ["Fix the errors above before running the query"]

        # Add specific suggestions based on error type
        for error in dry_run_result.errors:
            if "must be qualified with a dataset" in error:
                suggestions.append(
                    "Use fully qualified table names: `project.dataset.table` "
                    "or at minimum `dataset.table`"
                )
            elif "not found" in error.lower():
                suggestions.append("Check that all referenced tables and columns exist")
            if "syntax" in error.lower():
                suggestions.append("Review SQL syntax, especially near the error location")
            if "permission" in error.lower():
                suggestions.append("Verify you have access to the referenced tables")

        return ValidateResponse(
            request_id=request.request_id,
            status=ResponseStatus.ERROR,
            validation=validation_result,
            execution_plan=None,
            warnings=[],
            suggestions=suggestions,
            processing_time_ms=int((time.time() - start_time) * 1000)
        )


def _check_table_error(errors: list[str]) -> bool:
    """Check if errors indicate table exists."""
    for error in errors:
        if "table" in error.lower() and "not found" in error.lower():
            return False
        if "must be qualified with a dataset" in error:
            return False
    return True


def _check_column_error(errors: list[str]) -> bool:
    """Check if errors indicate columns exist."""
    for error in errors:
        if "column" in error.lower() and "not found" in error.lower():
            return False
        if "unrecognized name" in error.lower():
            return False
    return True


def _check_permission_error(errors: list[str]) -> bool:
    """Check if errors indicate permission issue."""
    for error in errors:
        if "permission" in error.lower() or "access denied" in error.lower():
            return False
    return True


def _generate_suggestions(sql: str, bytes_processed: int, warnings: list[str]) -> list[str]:
    """
    Generate optimization suggestions based on query analysis.
    """
    suggestions = []
    sql_upper = sql.upper()

    # Cost-based suggestions
    if bytes_processed > 1e9:  # > 1 GB
        gb = bytes_processed / 1e9
        suggestions.append(f"Query will scan {gb:.2f} GB - consider adding partition filters to reduce cost")

    # SELECT * suggestion
    if "SELECT *" in sql_upper:
        suggestions.append("Replace SELECT * with specific columns to reduce data transfer")

    # LIMIT suggestion
    if "LIMIT" not in sql_upper:
        suggestions.append("Add LIMIT clause for interactive queries to prevent large result sets")

    # Partition filter suggestion
    if "WHERE" not in sql_upper:
        suggestions.append("Add WHERE clause with partition filter (e.g., date range) for better performance")
    elif "order_date" not in sql.lower() and "date" not in sql.lower():
        suggestions.append("Consider filtering on partition column (e.g., order_date) for optimal performance")

    # Complex query suggestions
    if sql_upper.count("JOIN") > 2:
        suggestions.append("Consider breaking down complex joins into CTEs for better readability")

    # Avoid CROSS JOIN
    if "CROSS JOIN" in sql_upper:
        suggestions.append("CROSS JOIN creates a Cartesian product - ensure this is intentional")

    return suggestions
