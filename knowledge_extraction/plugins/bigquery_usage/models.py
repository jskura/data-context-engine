"""
Pydantic models for BigQuery Usage Statistics.

This module defines the data models for usage statistics extraction,
including table/column usage metrics, co-occurrence patterns, and
configuration options.
"""

from pydantic import BaseModel, Field, ConfigDict
from typing import Optional, List, Dict
from datetime import datetime
from enum import Enum


class QueryType(str, Enum):
    """Type of SQL query."""
    SELECT = "SELECT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    CREATE = "CREATE"
    CREATE_TABLE_AS_SELECT = "CREATE_TABLE_AS_SELECT"
    MERGE = "MERGE"
    OTHER = "OTHER"


class UserType(str, Enum):
    """Type of user who executed the query."""
    INTERACTIVE = "interactive"  # Human users via UI/CLI
    SCHEDULED = "scheduled"      # Scheduled queries
    SERVICE = "service"          # Service accounts


class PermissionTier(str, Enum):
    """Level of access to query log data."""
    NONE = "none"        # No access to query logs
    BASIC = "basic"      # Table names only (JOBS_TIMELINE)
    STANDARD = "standard"  # Tables + query text (JOBS_BY_PROJECT)
    ADVANCED = "advanced"  # Full access including user info


class TableUsageStats(BaseModel):
    """
    Usage statistics for a single BigQuery table.

    Captures comprehensive metrics about how a table is used,
    including query patterns, performance metrics, and user behavior.
    """
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "project_id": "my-project",
            "dataset_id": "analytics",
            "table_id": "customers",
            "query_count": 1500,
            "unique_users": 12,
            "select_count": 1200,
            "total_bytes_scanned": 50000000000,
            "avg_bytes_scanned": 33333333.33,
            "avg_execution_time_ms": 2500.0
        }
    })

    # Identity
    project_id: str = Field(description="BigQuery project ID")
    dataset_id: str = Field(description="BigQuery dataset ID")
    table_id: str = Field(description="BigQuery table ID")

    # Core metrics
    query_count: int = Field(
        default=0,
        ge=0,
        description="Total queries referencing this table"
    )
    unique_users: int = Field(
        default=0,
        ge=0,
        description="Unique users who queried this table"
    )

    # Query type breakdown
    select_count: int = Field(default=0, ge=0, description="SELECT queries")
    insert_count: int = Field(default=0, ge=0, description="INSERT queries")
    update_count: int = Field(default=0, ge=0, description="UPDATE queries")
    delete_count: int = Field(default=0, ge=0, description="DELETE queries")
    merge_count: int = Field(default=0, ge=0, description="MERGE queries")

    # Performance metrics
    total_bytes_scanned: int = Field(
        default=0,
        ge=0,
        description="Total bytes scanned across all queries"
    )
    avg_bytes_scanned: float = Field(
        default=0.0,
        ge=0,
        description="Average bytes per query"
    )
    total_slot_ms: int = Field(
        default=0,
        ge=0,
        description="Total slot milliseconds consumed"
    )
    avg_execution_time_ms: float = Field(
        default=0.0,
        ge=0,
        description="Average execution time in milliseconds"
    )

    # Time patterns (hour of day -> count)
    queries_by_hour: Dict[int, int] = Field(
        default_factory=dict,
        description="Query counts by hour of day (0-23)"
    )
    # Day of week patterns (0=Monday, 6=Sunday -> count)
    queries_by_day_of_week: Dict[int, int] = Field(
        default_factory=dict,
        description="Query counts by day of week (0-6)"
    )

    # User type breakdown
    interactive_query_count: int = Field(
        default=0,
        ge=0,
        description="Queries by interactive users"
    )
    scheduled_query_count: int = Field(
        default=0,
        ge=0,
        description="Queries by scheduled jobs"
    )
    service_query_count: int = Field(
        default=0,
        ge=0,
        description="Queries by service accounts"
    )

    # Time window
    window_start: datetime = Field(description="Start of measurement window")
    window_end: datetime = Field(description="End of measurement window")

    # Metadata
    extracted_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="When these stats were extracted"
    )

    @property
    def fqn(self) -> str:
        """Fully qualified table name."""
        return f"{self.project_id}.{self.dataset_id}.{self.table_id}"

    @property
    def read_write_ratio(self) -> float:
        """Ratio of reads to writes (SELECT vs INSERT/UPDATE/DELETE)."""
        writes = self.insert_count + self.update_count + self.delete_count + self.merge_count
        if writes == 0:
            return float('inf') if self.select_count > 0 else 0.0
        return self.select_count / writes


class ColumnUsageStats(BaseModel):
    """
    Usage statistics for a single BigQuery column.

    Captures how a column is used across queries, including
    selection, filtering, joining, grouping, and ordering patterns.
    """
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "project_id": "my-project",
            "dataset_id": "analytics",
            "table_id": "customers",
            "column_name": "customer_id",
            "select_count": 800,
            "filter_count": 450,
            "join_count": 200
        }
    })

    # Identity
    project_id: str = Field(description="BigQuery project ID")
    dataset_id: str = Field(description="BigQuery dataset ID")
    table_id: str = Field(description="BigQuery table ID")
    column_name: str = Field(description="Column name")

    # Usage counts
    select_count: int = Field(
        default=0,
        ge=0,
        description="Times selected in SELECT clause"
    )
    filter_count: int = Field(
        default=0,
        ge=0,
        description="Times used in WHERE clause"
    )
    join_count: int = Field(
        default=0,
        ge=0,
        description="Times used in JOIN condition"
    )
    group_by_count: int = Field(
        default=0,
        ge=0,
        description="Times used in GROUP BY clause"
    )
    order_by_count: int = Field(
        default=0,
        ge=0,
        description="Times used in ORDER BY clause"
    )

    # Time window
    window_start: datetime = Field(description="Start of measurement window")
    window_end: datetime = Field(description="End of measurement window")

    @property
    def fqn(self) -> str:
        """Fully qualified column name."""
        return f"{self.project_id}.{self.dataset_id}.{self.table_id}.{self.column_name}"

    @property
    def total_usage(self) -> int:
        """Total usage count across all contexts."""
        return (
            self.select_count +
            self.filter_count +
            self.join_count +
            self.group_by_count +
            self.order_by_count
        )


class TableCoOccurrence(BaseModel):
    """
    Co-occurrence statistics between two tables.

    Tracks how often two tables appear together in queries,
    which is a strong signal for join paths and related data.
    """
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "table1_fqn": "project.dataset.customers",
            "table2_fqn": "project.dataset.orders",
            "co_occurrence_count": 500,
            "join_count": 480,
            "confidence": 0.75
        }
    })

    # Table identifiers (stored in sorted order for consistency)
    table1_fqn: str = Field(description="First table fully qualified name")
    table2_fqn: str = Field(description="Second table fully qualified name")

    # Co-occurrence metrics
    co_occurrence_count: int = Field(
        default=0,
        ge=0,
        description="Total queries containing both tables"
    )
    join_count: int = Field(
        default=0,
        ge=0,
        description="Queries where tables are joined"
    )

    # Common join patterns discovered
    common_join_columns: List[Dict[str, str]] = Field(
        default_factory=list,
        description="List of {table1_col, table2_col} join pairs"
    )

    # Statistical confidence
    confidence: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description="Statistical confidence of co-occurrence relationship"
    )

    # Time window
    window_start: datetime = Field(description="Start of measurement window")
    window_end: datetime = Field(description="End of measurement window")

    @property
    def join_ratio(self) -> float:
        """Ratio of joins to total co-occurrences."""
        if self.co_occurrence_count == 0:
            return 0.0
        return self.join_count / self.co_occurrence_count


class JoinPathStats(BaseModel):
    """
    Aggregated statistics for a specific column-to-column join path.

    Represents an observed join condition between two columns,
    discovered from query history analysis.
    """
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "source_column_fqn": "project.dataset.customers.id",
            "target_column_fqn": "project.dataset.orders.customer_id",
            "frequency": 480,
            "join_types": {"INNER": 400, "LEFT": 80},
            "confidence": 0.92
        }
    })

    # Column identifiers (stored in canonical order: source < target)
    source_column_fqn: str = Field(description="Source column fully qualified name (project.dataset.table.column)")
    target_column_fqn: str = Field(description="Target column fully qualified name")

    # Usage metrics
    frequency: int = Field(default=0, ge=0, description="Total queries using this join")
    join_types: Dict[str, int] = Field(
        default_factory=dict,
        description="Join type counts, e.g. {'INNER': 400, 'LEFT': 80}"
    )

    # Temporal window
    first_seen: datetime = Field(description="First query using this join")
    last_seen: datetime = Field(description="Most recent query using this join")

    # Statistical confidence
    confidence: float = Field(
        default=0.0,
        ge=0,
        le=1,
        description="Confidence score based on frequency relative to table query counts"
    )

    @property
    def primary_join_type(self) -> str:
        """Most commonly observed join type."""
        if not self.join_types:
            return "INNER"
        return max(self.join_types, key=self.join_types.get)


class UsageExtractionConfig(BaseModel):
    """
    Configuration for usage statistics extraction.

    Controls the scope, filtering, and behavior of the extraction process.
    """
    model_config = ConfigDict(json_schema_extra={
        "example": {
            "window_days": 30,
            "include_scheduled_queries": True,
            "min_query_count": 5,
            "sample_rate": 1.0
        }
    })

    # Time window
    window_days: int = Field(
        default=30,
        ge=1,
        le=365,
        description="Number of days to look back for query logs"
    )

    # Filtering options
    include_scheduled_queries: bool = Field(
        default=True,
        description="Include scheduled query jobs"
    )
    include_service_accounts: bool = Field(
        default=False,
        description="Include queries by service accounts"
    )
    min_query_count: int = Field(
        default=5,
        ge=1,
        description="Minimum queries to include a table in results"
    )
    exclude_datasets: List[str] = Field(
        default_factory=list,
        description="Dataset patterns to exclude (supports wildcards)"
    )
    include_datasets: Optional[List[str]] = Field(
        default=None,
        description="If set, only include these datasets"
    )

    # Sampling (for large query logs)
    sample_rate: float = Field(
        default=1.0,
        ge=0.01,
        le=1.0,
        description="Sample rate for query logs (1.0 = no sampling)"
    )
    max_queries: int = Field(
        default=1000000,
        ge=1000,
        description="Maximum queries to process"
    )

    # Query parsing options
    parse_query_text: bool = Field(
        default=True,
        description="Parse SQL query text for column usage"
    )
    extract_column_usage: bool = Field(
        default=True,
        description="Extract column-level usage statistics"
    )

    # Co-occurrence options
    create_co_occurrence_relationships: bool = Field(
        default=True,
        description="Create QUERIED_TOGETHER relationships"
    )
    min_co_occurrence: int = Field(
        default=10,
        ge=1,
        description="Minimum co-occurrences for relationship"
    )

    # Join path options
    create_join_path_relationships: bool = Field(
        default=True,
        description="Create JOINED_ON relationships between columns"
    )
    min_join_frequency: int = Field(
        default=3,
        ge=1,
        description="Minimum times a join must be observed to create a relationship"
    )

    # Performance options
    batch_size: int = Field(
        default=10000,
        ge=100,
        description="Batch size for processing query logs"
    )


class UsageExtractionResult(BaseModel):
    """Summary of a usage extraction run."""

    # Extraction metadata
    project_id: str
    region: str
    permission_tier: PermissionTier

    # Configuration used
    config: UsageExtractionConfig

    # Timing
    started_at: datetime
    completed_at: datetime
    duration_seconds: float

    # Counts
    queries_processed: int = 0
    queries_skipped: int = 0
    table_stats_count: int = 0
    column_stats_count: int = 0
    co_occurrence_count: int = 0

    # Errors
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)

    @property
    def success(self) -> bool:
        """Whether extraction completed without errors."""
        return len(self.errors) == 0
