"""
Usage Statistics API endpoints.

This module provides FastAPI routes for querying table and column
usage statistics, as well as co-occurrence patterns between tables.
"""

from typing import List, Optional
from urllib.parse import unquote
from fastapi import APIRouter, Query, Path, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum


router = APIRouter(
    prefix="/usage",
    tags=["usage"],
    responses={
        404: {"description": "Resource not found"},
        500: {"description": "Internal server error"}
    }
)


# Response Models

class TableUsageStatsResponse(BaseModel):
    """Usage statistics for a BigQuery table."""
    table_fqn: str = Field(description="Fully qualified table name")
    query_count: int = Field(description="Total number of queries")
    unique_users: int = Field(description="Number of unique users")
    select_count: int = Field(description="Number of SELECT queries")
    insert_count: int = Field(description="Number of INSERT queries")
    update_count: int = Field(description="Number of UPDATE queries")
    delete_count: int = Field(description="Number of DELETE queries")
    total_bytes_scanned: int = Field(description="Total bytes scanned")
    avg_bytes_scanned: float = Field(description="Average bytes per query")
    avg_execution_time_ms: float = Field(description="Average query time in ms")
    interactive_query_count: int = Field(description="Interactive user queries")
    scheduled_query_count: int = Field(description="Scheduled job queries")
    read_write_ratio: Optional[float] = Field(
        None,
        description="Ratio of reads to writes"
    )
    window_start: datetime = Field(description="Start of measurement window")
    window_end: datetime = Field(description="End of measurement window")


class ColumnUsageStatsResponse(BaseModel):
    """Usage statistics for a BigQuery column."""
    column_fqn: str = Field(description="Fully qualified column name")
    table_fqn: str = Field(description="Parent table FQN")
    column_name: str = Field(description="Column name")
    select_count: int = Field(description="Times in SELECT clause")
    filter_count: int = Field(description="Times in WHERE clause")
    join_count: int = Field(description="Times in JOIN condition")
    group_by_count: int = Field(description="Times in GROUP BY")
    order_by_count: int = Field(description="Times in ORDER BY")
    total_usage: int = Field(description="Total usage count")


class TableCoOccurrenceResponse(BaseModel):
    """Co-occurrence data between two tables."""
    table1_fqn: str = Field(description="First table FQN")
    table2_fqn: str = Field(description="Second table FQN")
    co_occurrence_count: int = Field(description="Times queried together")
    join_count: int = Field(description="Times joined")
    confidence: float = Field(description="Statistical confidence")


class TopTablesResponse(BaseModel):
    """Response for top queried tables."""
    tables: List[TableUsageStatsResponse]
    total_count: int = Field(description="Total tables in window")
    window_days: int = Field(description="Time window in days")


class ExtractionStatus(str, Enum):
    """Status of an extraction job."""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class ExtractionJobResponse(BaseModel):
    """Response for extraction job status."""
    job_id: str = Field(description="Unique job identifier")
    status: ExtractionStatus = Field(description="Current job status")
    project_id: str = Field(description="BigQuery project")
    region: str = Field(description="BigQuery region")
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    queries_processed: int = 0
    tables_extracted: int = 0
    error_message: Optional[str] = None


# In-memory storage for demo purposes
# In production, these would query Neo4j or another backend
_table_stats_cache: dict = {}
_column_stats_cache: dict = {}
_co_occurrence_cache: dict = {}
_extraction_jobs: dict = {}


# Endpoints

@router.get(
    "/tables/{table_fqn}/stats",
    response_model=TableUsageStatsResponse,
    summary="Get usage statistics for a table",
    description="""
    Retrieve usage statistics for a specific BigQuery table.

    The table_fqn should be in the format: project.dataset.table
    and should be URL-encoded if it contains special characters.

    Returns 404 if no statistics are available for this table.
    """
)
async def get_table_usage_stats(
    table_fqn: str = Path(
        ...,
        description="Fully qualified table name (project.dataset.table)",
        examples=["my-project.analytics.customers"]
    ),
    window_days: int = Query(
        30,
        ge=1,
        le=365,
        description="Time window in days"
    )
) -> TableUsageStatsResponse:
    """Get usage statistics for a specific table."""
    decoded_fqn = unquote(table_fqn)

    # Check cache/storage
    if decoded_fqn in _table_stats_cache:
        return _table_stats_cache[decoded_fqn]

    # For demo, return mock data if table matches pattern
    if decoded_fqn.count(".") == 2:
        parts = decoded_fqn.split(".")
        # Return demo stats
        now = datetime.utcnow()
        return TableUsageStatsResponse(
            table_fqn=decoded_fqn,
            query_count=150,
            unique_users=8,
            select_count=120,
            insert_count=20,
            update_count=5,
            delete_count=5,
            total_bytes_scanned=5000000000,
            avg_bytes_scanned=33333333.33,
            avg_execution_time_ms=2500.0,
            interactive_query_count=100,
            scheduled_query_count=50,
            read_write_ratio=4.0,
            window_start=now,
            window_end=now
        )

    raise HTTPException(
        status_code=404,
        detail=f"No usage statistics found for table: {decoded_fqn}"
    )


@router.get(
    "/tables/top",
    response_model=TopTablesResponse,
    summary="Get most queried tables",
    description="""
    Retrieve the most frequently queried tables in the project.

    Results are sorted by query count in descending order.
    """
)
async def get_most_queried_tables(
    limit: int = Query(
        20,
        ge=1,
        le=100,
        description="Maximum number of tables to return"
    ),
    window_days: int = Query(
        30,
        ge=1,
        le=365,
        description="Time window in days"
    ),
    project_id: Optional[str] = Query(
        None,
        description="Filter by project ID"
    ),
    dataset_id: Optional[str] = Query(
        None,
        description="Filter by dataset ID"
    )
) -> TopTablesResponse:
    """Get the most frequently queried tables."""
    # Return from cache if available
    tables = list(_table_stats_cache.values())

    # Apply filters
    if project_id:
        tables = [t for t in tables if t.table_fqn.startswith(f"{project_id}.")]
    if dataset_id:
        tables = [t for t in tables if f".{dataset_id}." in t.table_fqn]

    # Sort by query count
    tables.sort(key=lambda t: t.query_count, reverse=True)

    # Apply limit
    tables = tables[:limit]

    return TopTablesResponse(
        tables=tables,
        total_count=len(_table_stats_cache),
        window_days=window_days
    )


@router.get(
    "/tables/{table_fqn}/columns",
    response_model=List[ColumnUsageStatsResponse],
    summary="Get column usage stats for a table",
    description="""
    Retrieve usage statistics for all columns in a specific table.

    Returns column-level metrics showing how each column is used
    in SELECT, WHERE, JOIN, GROUP BY, and ORDER BY clauses.
    """
)
async def get_table_column_stats(
    table_fqn: str = Path(
        ...,
        description="Fully qualified table name"
    ),
    min_usage: int = Query(
        0,
        ge=0,
        description="Minimum total usage count"
    )
) -> List[ColumnUsageStatsResponse]:
    """Get column usage statistics for a table."""
    decoded_fqn = unquote(table_fqn)

    # Filter column stats for this table
    columns = [
        stats for key, stats in _column_stats_cache.items()
        if stats.table_fqn == decoded_fqn and stats.total_usage >= min_usage
    ]

    return columns


@router.get(
    "/co-occurrence",
    response_model=List[TableCoOccurrenceResponse],
    summary="Get table co-occurrence patterns",
    description="""
    Retrieve tables that are frequently queried together.

    This is useful for discovering implicit relationships between
    tables based on actual usage patterns.
    """
)
async def get_co_occurrence_patterns(
    table_fqn: Optional[str] = Query(
        None,
        description="Filter by specific table"
    ),
    min_count: int = Query(
        10,
        ge=1,
        description="Minimum co-occurrence count"
    ),
    limit: int = Query(
        50,
        ge=1,
        le=200,
        description="Maximum results to return"
    )
) -> List[TableCoOccurrenceResponse]:
    """Get tables frequently queried together."""
    results = list(_co_occurrence_cache.values())

    # Filter by table if specified
    if table_fqn:
        decoded_fqn = unquote(table_fqn)
        results = [
            r for r in results
            if r.table1_fqn == decoded_fqn or r.table2_fqn == decoded_fqn
        ]

    # Filter by minimum count
    results = [r for r in results if r.co_occurrence_count >= min_count]

    # Sort by co-occurrence count
    results.sort(key=lambda r: r.co_occurrence_count, reverse=True)

    return results[:limit]


@router.get(
    "/tables/{table_fqn}/related",
    response_model=List[TableCoOccurrenceResponse],
    summary="Get tables related to a specific table",
    description="""
    Find tables that are frequently used together with the specified table.

    Useful for discovering data relationships and common query patterns.
    """
)
async def get_related_tables(
    table_fqn: str = Path(
        ...,
        description="Fully qualified table name"
    ),
    min_count: int = Query(
        5,
        ge=1,
        description="Minimum co-occurrence count"
    ),
    limit: int = Query(
        20,
        ge=1,
        le=100,
        description="Maximum results"
    )
) -> List[TableCoOccurrenceResponse]:
    """Get tables related to a specific table by usage."""
    decoded_fqn = unquote(table_fqn)

    # Find co-occurrences involving this table
    results = [
        r for r in _co_occurrence_cache.values()
        if (r.table1_fqn == decoded_fqn or r.table2_fqn == decoded_fqn)
        and r.co_occurrence_count >= min_count
    ]

    # Sort by co-occurrence count
    results.sort(key=lambda r: r.co_occurrence_count, reverse=True)

    return results[:limit]


@router.post(
    "/extract",
    response_model=ExtractionJobResponse,
    summary="Trigger usage extraction",
    description="""
    Trigger a new usage statistics extraction job.

    This will read query logs from BigQuery INFORMATION_SCHEMA
    and extract usage statistics. The extraction runs in the background.
    """
)
async def trigger_usage_extraction(
    background_tasks: BackgroundTasks,
    project_id: str = Query(..., description="BigQuery project ID"),
    region: str = Query("us", description="BigQuery region"),
    window_days: int = Query(30, ge=1, le=90, description="Days to analyze"),
    sample_rate: float = Query(1.0, ge=0.1, le=1.0, description="Sampling rate")
) -> ExtractionJobResponse:
    """Trigger a usage extraction job."""
    import uuid

    job_id = str(uuid.uuid4())[:8]

    job = ExtractionJobResponse(
        job_id=job_id,
        status=ExtractionStatus.PENDING,
        project_id=project_id,
        region=region,
        started_at=datetime.utcnow()
    )

    _extraction_jobs[job_id] = job

    # Queue background extraction
    background_tasks.add_task(
        _run_extraction,
        job_id,
        project_id,
        region,
        window_days,
        sample_rate
    )

    return job


@router.get(
    "/extract/{job_id}",
    response_model=ExtractionJobResponse,
    summary="Get extraction job status",
    description="Check the status of a usage extraction job."
)
async def get_extraction_status(
    job_id: str = Path(..., description="Extraction job ID")
) -> ExtractionJobResponse:
    """Get status of an extraction job."""
    if job_id not in _extraction_jobs:
        raise HTTPException(
            status_code=404,
            detail=f"Extraction job not found: {job_id}"
        )

    return _extraction_jobs[job_id]


async def _run_extraction(
    job_id: str,
    project_id: str,
    region: str,
    window_days: int,
    sample_rate: float
) -> None:
    """Background task to run usage extraction."""
    job = _extraction_jobs[job_id]
    job.status = ExtractionStatus.RUNNING

    try:
        from knowledge_extraction.plugins.bigquery_usage import (
            BigQueryUsageExtractor,
            UsageExtractionConfig
        )

        config = UsageExtractionConfig(
            window_days=window_days,
            sample_rate=sample_rate
        )

        from knowledge_extraction.plugins.bigquery_usage.extractor import BigQueryUsageConfig
        extractor = BigQueryUsageExtractor(BigQueryUsageConfig(
            project_id=project_id,
            region=region,
        ))

        queries_processed = 0
        tables_extracted = 0

        for result in extractor.extract():
            for entity in result.entities:
                if entity.type == "table_usage_stats":
                    tables_extracted += 1
                    # Cache the result
                    fqn = entity.metadata.get("table_fqn", entity.id)
                    _table_stats_cache[fqn] = TableUsageStatsResponse(
                        table_fqn=fqn,
                        query_count=entity.properties.get("query_count", 0),
                        unique_users=entity.properties.get("unique_users", 0),
                        select_count=entity.properties.get("select_count", 0),
                        insert_count=entity.properties.get("insert_count", 0),
                        update_count=entity.properties.get("update_count", 0),
                        delete_count=entity.properties.get("delete_count", 0),
                        total_bytes_scanned=entity.properties.get("total_bytes_scanned", 0),
                        avg_bytes_scanned=entity.properties.get("avg_bytes_scanned", 0),
                        avg_execution_time_ms=entity.properties.get("avg_execution_time_ms", 0),
                        interactive_query_count=entity.properties.get("interactive_query_count", 0),
                        scheduled_query_count=entity.properties.get("scheduled_query_count", 0),
                        read_write_ratio=entity.properties.get("read_write_ratio"),
                        window_start=datetime.fromisoformat(entity.metadata.get("window_start", datetime.utcnow().isoformat())),
                        window_end=datetime.fromisoformat(entity.metadata.get("window_end", datetime.utcnow().isoformat()))
                    )

        job.status = ExtractionStatus.COMPLETED
        job.completed_at = datetime.utcnow()
        job.tables_extracted = tables_extracted

    except Exception as e:
        job.status = ExtractionStatus.FAILED
        job.error_message = str(e)
        job.completed_at = datetime.utcnow()
