"""
Performance Analyzer Service for detecting query performance issues.

Analyzes SQL queries for potential performance problems including
large table scans, missing partition filters, and expensive operations.
"""

from typing import List, Optional, Dict, Any

from ...models.sql_assistant.requests import SqlAssistantOptions
from ...models.sql_assistant.common import SecuritySeverity, PerformanceWarningType
from ...models.sql_assistant.responses import (
    DetectedTable,
    PerformanceWarning,
    PerformanceSuggestion,
    EstimatedCost,
)


# BigQuery pricing: $5 per TB processed
BIGQUERY_PRICE_PER_BYTE = 5.0 / (1024**4)

# Default thresholds
DEFAULT_ROW_THRESHOLD = 100_000
LARGE_TABLE_THRESHOLD = 1_000_000


class PerfAnalyzerService:
    """Service for analyzing query performance implications."""

    def __init__(self, graph_client=None, logger=None):
        """
        Initialize the performance analyzer service.

        Args:
            graph_client: Client for Knowledge Graph API
            logger: Optional logger instance
        """
        self._graph_client = graph_client
        self._logger = logger

    async def analyze(
        self,
        sql: str,
        tables: List[DetectedTable],
        options: SqlAssistantOptions,
    ) -> List[PerformanceWarning]:
        """
        Analyze query for performance issues.

        Checks:
        1. Large table scans without filters
        2. Missing partition filters
        3. SELECT * usage
        4. Expensive join patterns

        Args:
            sql: The SQL query to analyze
            tables: List of tables referenced in the query
            options: Configuration options including thresholds

        Returns:
            List of performance warnings
        """
        warnings = []
        sql_upper = sql.upper()

        # Get table statistics
        table_stats = await self._get_table_stats([t.name for t in tables])

        for table in tables:
            stats = table_stats.get(table.name, {})
            row_count = stats.get("row_count", 0)

            # Check 1: Large table without WHERE clause
            if row_count > options.perf_warning_row_threshold:
                if not self._has_filter_for_table(sql, table):
                    warnings.append(
                        self._create_large_scan_warning(table, row_count, stats)
                    )

            # Check 2: Missing partition filter
            partition_column = stats.get("partition_column")
            if partition_column:
                if not self._has_partition_filter(sql, table, partition_column):
                    warnings.append(
                        self._create_partition_warning(table, partition_column)
                    )

        # Check 3: SELECT *
        if "SELECT *" in sql_upper or "SELECT  *" in sql_upper:
            total_columns = sum(
                len(table_stats.get(t.name, {}).get("columns", []))
                for t in tables
            )
            if total_columns > 20 or total_columns == 0:
                warnings.append(
                    PerformanceWarning(
                        type=PerformanceWarningType.SELECT_STAR,
                        severity=SecuritySeverity.LOW,
                        message=f"SELECT * retrieves all columns{f' ({total_columns} columns)' if total_columns > 0 else ''}",
                        suggestions=[
                            PerformanceSuggestion(
                                description="Select only needed columns to reduce data transfer",
                                example_sql="SELECT col1, col2, col3 FROM ...",
                            )
                        ],
                    )
                )

        # Check 4: No LIMIT on large result sets
        if "LIMIT" not in sql_upper:
            total_rows = sum(
                table_stats.get(t.name, {}).get("row_count", 0)
                for t in tables
            )
            if total_rows > LARGE_TABLE_THRESHOLD:
                warnings.append(
                    PerformanceWarning(
                        type=PerformanceWarningType.FULL_SCAN,
                        severity=SecuritySeverity.LOW,
                        estimated_rows=total_rows,
                        message="Query has no LIMIT clause and may return many rows",
                        suggestions=[
                            PerformanceSuggestion(
                                description="Add LIMIT to restrict result size",
                                example_sql="... LIMIT 1000",
                            )
                        ],
                    )
                )

        # Check 5: Cartesian joins (multiple tables without JOIN conditions)
        if len(tables) > 1 and "JOIN" not in sql_upper and "WHERE" not in sql_upper:
            warnings.append(
                PerformanceWarning(
                    type=PerformanceWarningType.EXPENSIVE_JOIN,
                    severity=SecuritySeverity.HIGH,
                    message="Possible Cartesian product: multiple tables without explicit JOIN or WHERE",
                    suggestions=[
                        PerformanceSuggestion(
                            description="Add JOIN conditions between tables",
                            example_sql="SELECT ... FROM t1 JOIN t2 ON t1.id = t2.t1_id",
                        )
                    ],
                )
            )

        return warnings

    async def _get_table_stats(
        self, table_names: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Get table statistics from graph."""
        stats: Dict[str, Dict[str, Any]] = {}

        if not self._graph_client:
            # Return default stats for demo purposes
            return self._get_default_stats(table_names)

        for name in table_names:
            try:
                table_stats = await self._graph_client.get_table_stats(name)
                if table_stats:
                    stats[name] = table_stats
            except Exception as e:
                if self._logger:
                    self._logger.warning(f"Failed to get stats for {name}: {e}")

        # Fill in defaults for tables without stats
        for name in table_names:
            if name not in stats:
                stats[name] = self._get_default_stats([name])[name]

        return stats

    def _get_default_stats(
        self, table_names: List[str]
    ) -> Dict[str, Dict[str, Any]]:
        """Return default statistics for demo/fallback purposes."""
        default_stats = {
            "orders": {
                "row_count": 1_250_000,
                "size_bytes": 125_000_000,
                "partition_column": "order_date",
                "columns": ["order_id", "customer_id", "revenue", "order_date"],
            },
            "customers": {
                "row_count": 50_000,
                "size_bytes": 5_000_000,
                "partition_column": None,
                "columns": ["customer_id", "name", "email", "created_at"],
            },
            "products": {
                "row_count": 10_000,
                "size_bytes": 1_000_000,
                "partition_column": None,
                "columns": ["product_id", "name", "price", "category"],
            },
            "events": {
                "row_count": 10_000_000,
                "size_bytes": 1_000_000_000,
                "partition_column": "event_date",
                "columns": ["event_id", "user_id", "event_type", "event_date"],
            },
        }

        result = {}
        for name in table_names:
            name_lower = name.lower()
            if name_lower in default_stats:
                result[name] = default_stats[name_lower]
            else:
                # Generic default
                result[name] = {
                    "row_count": 100_000,
                    "size_bytes": 10_000_000,
                    "partition_column": None,
                    "columns": [],
                }

        return result

    def _has_filter_for_table(self, sql: str, table: DetectedTable) -> bool:
        """Check if query has WHERE clause filtering the table."""
        sql_upper = sql.upper()

        if "WHERE" not in sql_upper:
            return False

        # Simple heuristic: check if table alias or name appears after WHERE
        where_pos = sql_upper.find("WHERE")
        after_where = sql[where_pos:].lower()

        table_ref = (table.alias or table.name).lower()
        return f"{table_ref}." in after_where or f" {table_ref}" in after_where

    def _has_partition_filter(
        self,
        sql: str,
        table: DetectedTable,
        partition_column: str,
    ) -> bool:
        """Check if query filters on partition column."""
        sql_lower = sql.lower()
        table_ref = (table.alias or table.name).lower()
        partition_lower = partition_column.lower()

        # Check for partition column in WHERE clause
        patterns = [
            f"{table_ref}.{partition_lower}",
            f" {partition_lower} ",
            f"_{partition_lower}",  # For _PARTITIONDATE etc.
            f"_partitiondate",  # BigQuery specific
            f"_partitiontime",  # BigQuery specific
        ]

        return any(p in sql_lower for p in patterns)

    def _create_large_scan_warning(
        self,
        table: DetectedTable,
        row_count: int,
        stats: Dict[str, Any],
    ) -> PerformanceWarning:
        """Create warning for large table scan."""
        size_bytes = stats.get("size_bytes", 0)
        cost_usd = size_bytes * BIGQUERY_PRICE_PER_BYTE if size_bytes else 0

        table_ref = table.alias or table.name

        suggestions = [
            PerformanceSuggestion(
                description="Add a date filter to reduce scan",
                example_sql=f"WHERE {table_ref}.created_at >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)",
            )
        ]

        partition_column = stats.get("partition_column")
        if partition_column:
            suggestions.insert(
                0,
                PerformanceSuggestion(
                    description=f"Filter on partition column '{partition_column}'",
                    example_sql=f"WHERE {table_ref}.{partition_column} >= '2026-01-01'",
                ),
            )

        # Determine severity based on row count
        if row_count >= LARGE_TABLE_THRESHOLD:
            severity = SecuritySeverity.HIGH
        elif row_count >= DEFAULT_ROW_THRESHOLD:
            severity = SecuritySeverity.MEDIUM
        else:
            severity = SecuritySeverity.LOW

        estimated_cost = None
        if size_bytes:
            estimated_cost = EstimatedCost(
                bytes_processed=size_bytes,
                cost_usd=round(cost_usd, 2),
            )

        return PerformanceWarning(
            type=PerformanceWarningType.LARGE_TABLE_SCAN,
            severity=severity,
            table=table.name,
            estimated_rows=row_count,
            message=f"Query may scan {row_count:,} rows without filtering",
            suggestions=suggestions,
            estimated_cost=estimated_cost,
        )

    def _create_partition_warning(
        self,
        table: DetectedTable,
        partition_column: str,
    ) -> PerformanceWarning:
        """Create warning for missing partition filter."""
        table_ref = table.alias or table.name

        return PerformanceWarning(
            type=PerformanceWarningType.MISSING_PARTITION_FILTER,
            severity=SecuritySeverity.MEDIUM,
            table=table.name,
            message=f"Table '{table.name}' is partitioned but query doesn't filter on '{partition_column}'",
            suggestions=[
                PerformanceSuggestion(
                    description=f"Add filter on partition column",
                    example_sql=f"WHERE {table_ref}.{partition_column} >= '2026-01-01'",
                )
            ],
        )
