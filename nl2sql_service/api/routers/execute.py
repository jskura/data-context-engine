"""
Execute Endpoint — Run SQL queries against BigQuery

Executes SELECT queries with safety guards:
- Only SELECT/WITH statements allowed
- Cost limit: $1.00
- Row limit: 1000
- Timeout: 30 seconds
"""

import time
from typing import Any, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from ..dependencies import get_bigquery_client

router = APIRouter(prefix="/execute", tags=["execute"])


class ExecuteRequest(BaseModel):
    """Request to execute a SQL query."""
    sql: str
    project_id: Optional[str] = None
    max_rows: int = Field(default=100, le=1000, ge=1)
    timeout_seconds: int = Field(default=30, le=60, ge=1)


class ColumnInfo(BaseModel):
    """Column metadata from query results."""
    name: str
    type: str


class ExecuteResponse(BaseModel):
    """Response from SQL execution."""
    status: str  # "success" | "error"
    columns: List[ColumnInfo] = []
    rows: List[List[Any]] = []
    total_rows: int = 0
    truncated: bool = False
    bytes_processed: int = 0
    estimated_cost_usd: float = 0.0
    execution_time_ms: int = 0
    warnings: List[str] = []
    error: Optional[str] = None
    error_type: Optional[str] = None


@router.post("", response_model=ExecuteResponse)
async def execute_sql(request: ExecuteRequest) -> ExecuteResponse:
    """
    Execute a SQL query against BigQuery and return results.

    Safety guards:
    - Only SELECT/WITH statements allowed (no DML/DDL)
    - Dry-run cost check: rejects queries estimated > $1.00
    - Row limit enforced server-side (max 1000)
    - Timeout enforced (max 60 seconds)

    When BigQuery is not available, returns mock results for demo purposes.
    """
    start_time = time.time()

    bq_client = get_bigquery_client()
    result = await bq_client.execute(
        sql=request.sql,
        max_rows=request.max_rows,
        timeout_seconds=request.timeout_seconds,
        project_id=request.project_id,
    )

    if result.error:
        return ExecuteResponse(
            status="error",
            error=result.error,
            error_type=result.error_type,
            bytes_processed=result.bytes_processed,
            estimated_cost_usd=result.estimated_cost_usd,
            execution_time_ms=result.execution_time_ms,
            warnings=result.warnings,
        )

    return ExecuteResponse(
        status="success",
        columns=[ColumnInfo(name=c["name"], type=c["type"]) for c in result.columns],
        rows=result.rows,
        total_rows=result.total_rows,
        truncated=result.truncated,
        bytes_processed=result.bytes_processed,
        estimated_cost_usd=result.estimated_cost_usd,
        execution_time_ms=result.execution_time_ms,
        warnings=result.warnings,
    )
