# BigQuery Usage Statistics Extractor - Technical Design Document

**Status**: Ready for Implementation
**Created**: 2026-01-11
**Phase**: 2.3
**Estimated Effort**: 30-35 hours
**Dependencies**: BigQuery Extractor (existing), Graph storage
**Critical Analysis**: See `PHASE_2_REAL_DATA_CRITICAL_ANALYSIS.md`

---

## 1. Overview

### 1.1 Purpose
Extract usage statistics from BigQuery INFORMATION_SCHEMA to understand:
- Which tables are queried most frequently
- Which columns are selected in queries
- Common join patterns between tables
- User access patterns and query behaviors
- Query performance characteristics

### 1.2 Current State
- BigQuery Extractor extracts schema metadata (tables, columns, views)
- No query log analysis
- No usage statistics extraction
- Lineage strength is uniform (no usage weighting)

### 1.3 Target State
- Extract comprehensive usage statistics from INFORMATION_SCHEMA
- Create `TableUsageStats` and `ColumnUsageStats` entities
- Store usage patterns as graph relationships
- Enable usage-based scoring for path recommendations

### 1.4 Objectives
1. Extract table-level usage statistics from JOBS_TIMELINE
2. Extract column-level usage from query parsing
3. Discover co-occurrence patterns (tables queried together)
4. Track query performance metrics
5. Support multiple permission tiers for different access levels

---

## 2. Requirements

### 2.1 Functional Requirements

| ID | Requirement | Priority |
|----|-------------|----------|
| FR1 | Extract table access counts from JOBS_TIMELINE_BY_PROJECT | P1 |
| FR2 | Extract unique user counts per table | P1 |
| FR3 | Parse queries to extract column usage | P1 |
| FR4 | Identify tables frequently queried together | P1 |
| FR5 | Track bytes scanned per table | P2 |
| FR6 | Support configurable time windows (7d, 30d, 90d) | P1 |
| FR7 | Filter by query type (interactive vs scheduled) | P2 |
| FR8 | Handle permission errors gracefully | P1 |
| FR9 | Support sampling for large query logs | P1 |
| FR10 | Create QUERIED_TOGETHER relationships | P1 |

### 2.2 Non-Functional Requirements

| ID | Requirement | Target |
|----|-------------|--------|
| NFR1 | Extraction time (30d window, 1M queries) | < 10 minutes |
| NFR2 | Memory usage | < 2GB |
| NFR3 | Query cost per extraction | < $5 |
| NFR4 | Permission error handling | Graceful degradation |
| NFR5 | Incremental update support | Yes |

### 2.3 Permission Tiers

| Tier | Access | Requirements |
|------|--------|--------------|
| Basic | Table names only | JOBS_TIMELINE_BY_PROJECT read |
| Standard | Tables + columns | + Query text parsing |
| Advanced | Full patterns | + JOBS_BY_USER, user identity |

---

## 3. Architecture

### 3.1 Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     BigQuery Usage Stats Extractor                           │
│                                                                              │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐          │
│  │ Query Log Reader │  │ Query Parser     │  │ Pattern Analyzer │          │
│  │ (INFORMATION_    │──│ (sqlglot)        │──│ (co-occurrence)  │          │
│  │  SCHEMA)         │  │                  │  │                  │          │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘          │
│           │                     │                     │                     │
│           ▼                     ▼                     ▼                     │
│  ┌──────────────────────────────────────────────────────────────┐          │
│  │                    Stats Aggregator                           │          │
│  │  - Table stats    - Column stats    - Co-occurrence stats    │          │
│  └──────────────────────────────────────────────────────────────┘          │
│           │                                                                 │
└───────────┼─────────────────────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          Entity/Relationship Output                          │
│                                                                              │
│  Entities:                           Relationships:                          │
│  - TableUsageStats                   - QUERIED_TOGETHER (table↔table)       │
│  - ColumnUsageStats                  - COLUMN_SELECTED (query pattern)       │
│                                      - HAS_USAGE_STATS (table→stats)         │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 3.2 Data Flow

```
BigQuery INFORMATION_SCHEMA
        │
        ▼
┌───────────────────────┐
│ JOBS_TIMELINE_BY_     │
│ PROJECT               │
│ (job metadata)        │
└───────────┬───────────┘
            │
            ▼
┌───────────────────────┐     ┌───────────────────────┐
│ Query Text            │────▶│ sqlglot Parser        │
│ (SELECT statements)   │     │ (extract tables/cols) │
└───────────────────────┘     └───────────────────────┘
            │                           │
            ▼                           ▼
┌───────────────────────┐     ┌───────────────────────┐
│ Job Statistics        │     │ Parsed Queries        │
│ (bytes, slots, time)  │     │ (tables, columns)     │
└───────────────────────┘     └───────────────────────┘
            │                           │
            └─────────────┬─────────────┘
                          ▼
              ┌───────────────────────┐
              │ Aggregated Statistics │
              │ per Table/Column      │
              └───────────────────────┘
                          │
                          ▼
              ┌───────────────────────┐
              │ Graph Entities &      │
              │ Relationships         │
              └───────────────────────┘
```

---

## 4. Detailed Design

### 4.1 Data Models

```python
# knowledge_extraction/plugins/bigquery_usage/models.py

from pydantic import BaseModel, Field
from typing import Optional, List, Dict
from datetime import datetime
from enum import Enum

class QueryType(str, Enum):
    SELECT = "SELECT"
    INSERT = "INSERT"
    UPDATE = "UPDATE"
    DELETE = "DELETE"
    CREATE = "CREATE"
    OTHER = "OTHER"

class UserType(str, Enum):
    INTERACTIVE = "interactive"  # Human users
    SCHEDULED = "scheduled"      # Scheduled queries
    SERVICE = "service"          # Service accounts

class TableUsageStats(BaseModel):
    """Usage statistics for a single table."""
    project_id: str
    dataset_id: str
    table_id: str

    # Core metrics
    query_count: int = Field(description="Total queries referencing this table")
    unique_users: int = Field(description="Unique users who queried this table")
    select_count: int = Field(description="SELECT queries")
    insert_count: int = Field(description="INSERT queries")
    update_count: int = Field(description="UPDATE queries")
    delete_count: int = Field(description="DELETE queries")

    # Performance metrics
    total_bytes_scanned: int = Field(description="Total bytes scanned")
    avg_bytes_scanned: float = Field(description="Average bytes per query")
    total_slot_ms: int = Field(description="Total slot milliseconds")
    avg_execution_time_ms: float = Field(description="Average execution time")

    # Time patterns
    queries_by_hour: Dict[int, int] = Field(default_factory=dict)  # hour -> count
    queries_by_day_of_week: Dict[int, int] = Field(default_factory=dict)  # 0-6 -> count

    # User patterns
    interactive_query_count: int = 0
    scheduled_query_count: int = 0
    service_query_count: int = 0

    # Time window
    window_start: datetime
    window_end: datetime

    # Metadata
    extracted_at: datetime = Field(default_factory=datetime.utcnow)

class ColumnUsageStats(BaseModel):
    """Usage statistics for a single column."""
    project_id: str
    dataset_id: str
    table_id: str
    column_name: str

    # Usage counts
    select_count: int = Field(description="Times selected in SELECT clause")
    filter_count: int = Field(description="Times used in WHERE clause")
    join_count: int = Field(description="Times used in JOIN condition")
    group_by_count: int = Field(description="Times used in GROUP BY")
    order_by_count: int = Field(description="Times used in ORDER BY")

    # Time window
    window_start: datetime
    window_end: datetime

class TableCoOccurrence(BaseModel):
    """Co-occurrence statistics between two tables."""
    table1_fqn: str  # project.dataset.table
    table2_fqn: str

    co_occurrence_count: int = Field(description="Queries containing both tables")
    join_count: int = Field(description="Queries where tables are joined")

    # Common join conditions
    common_join_columns: List[Dict[str, str]] = Field(
        default_factory=list,
        description="List of {table1_col, table2_col} pairs"
    )

    # Confidence score
    confidence: float = Field(ge=0, le=1, description="Statistical confidence")

    # Time window
    window_start: datetime
    window_end: datetime

class UsageExtractionConfig(BaseModel):
    """Configuration for usage extraction."""
    # Time window
    window_days: int = 30

    # Filtering
    include_scheduled_queries: bool = True
    include_service_accounts: bool = False
    min_query_count: int = 5  # Minimum queries to include table

    # Sampling
    sample_rate: float = 1.0  # 1.0 = no sampling
    max_queries: int = 1000000  # Maximum queries to process

    # Query parsing
    parse_query_text: bool = True
    extract_column_usage: bool = True

    # Output
    create_co_occurrence_relationships: bool = True
    min_co_occurrence: int = 10  # Minimum co-occurrences for relationship
```

### 4.2 Query Log Reader

```python
# knowledge_extraction/plugins/bigquery_usage/query_reader.py

from google.cloud import bigquery
from typing import Iterator, Optional
from datetime import datetime, timedelta
import logging

logger = logging.getLogger(__name__)

class QueryLogReader:
    """Reads query logs from BigQuery INFORMATION_SCHEMA."""

    # SQL for extracting job information
    JOBS_QUERY = """
    SELECT
        job_id,
        user_email,
        query,
        statement_type,
        creation_time,
        end_time,
        total_bytes_processed,
        total_slot_ms,
        state,
        error_result,
        referenced_tables
    FROM
        `{project_id}.region-{region}.INFORMATION_SCHEMA.JOBS_BY_PROJECT`
    WHERE
        creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {window_days} DAY)
        AND state = 'DONE'
        AND error_result IS NULL
        AND statement_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'CREATE_TABLE_AS_SELECT')
        {user_filter}
    ORDER BY
        creation_time DESC
    LIMIT {limit}
    """

    # Alternative query for limited permissions (no query text)
    JOBS_BASIC_QUERY = """
    SELECT
        job_id,
        creation_time,
        total_bytes_processed,
        total_slot_ms,
        referenced_tables
    FROM
        `{project_id}.region-{region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`
    WHERE
        creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {window_days} DAY)
        AND state = 'DONE'
    ORDER BY
        creation_time DESC
    LIMIT {limit}
    """

    def __init__(
        self,
        project_id: str,
        region: str = "us",
        config: Optional[UsageExtractionConfig] = None
    ):
        self.project_id = project_id
        self.region = region
        self.config = config or UsageExtractionConfig()
        self.client = bigquery.Client(project=project_id)
        self._permission_tier = None

    def detect_permission_tier(self) -> str:
        """Detect what level of access we have."""
        # Try full access first
        try:
            test_query = f"""
            SELECT query, user_email
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = "advanced"
            return "advanced"
        except Exception as e:
            logger.warning(f"No advanced access: {e}")

        # Try standard access
        try:
            test_query = f"""
            SELECT query
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = "standard"
            return "standard"
        except Exception as e:
            logger.warning(f"No standard access: {e}")

        # Try basic access
        try:
            test_query = f"""
            SELECT job_id
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = "basic"
            return "basic"
        except Exception as e:
            logger.warning(f"No basic access: {e}")
            self._permission_tier = "none"
            return "none"

    def read_query_logs(self) -> Iterator[dict]:
        """Read query logs based on detected permission tier."""
        if self._permission_tier is None:
            self.detect_permission_tier()

        if self._permission_tier == "none":
            logger.error("No permission to read query logs")
            return

        # Build user filter
        user_filter = ""
        if not self.config.include_service_accounts:
            user_filter = "AND user_email NOT LIKE '%-compute@%'"

        # Select appropriate query
        if self._permission_tier in ("advanced", "standard"):
            query = self.JOBS_QUERY.format(
                project_id=self.project_id,
                region=self.region,
                window_days=self.config.window_days,
                user_filter=user_filter,
                limit=self.config.max_queries
            )
        else:
            query = self.JOBS_BASIC_QUERY.format(
                project_id=self.project_id,
                region=self.region,
                window_days=self.config.window_days,
                limit=self.config.max_queries
            )

        logger.info(f"Reading query logs with {self._permission_tier} permission tier")

        # Execute with streaming
        query_job = self.client.query(query)

        for row in query_job.result():
            # Apply sampling
            if self.config.sample_rate < 1.0:
                import random
                if random.random() > self.config.sample_rate:
                    continue

            yield dict(row)

    def get_table_access_summary(self) -> dict[str, int]:
        """Get quick summary of table access counts (optimized query)."""
        query = f"""
        SELECT
            CONCAT(ref.project_id, '.', ref.dataset_id, '.', ref.table_id) as table_fqn,
            COUNT(*) as access_count
        FROM
            `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`,
            UNNEST(referenced_tables) as ref
        WHERE
            creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {self.config.window_days} DAY)
            AND state = 'DONE'
        GROUP BY
            table_fqn
        HAVING
            access_count >= {self.config.min_query_count}
        ORDER BY
            access_count DESC
        """

        result = {}
        for row in self.client.query(query).result():
            result[row.table_fqn] = row.access_count

        return result
```

### 4.3 Query Parser

```python
# knowledge_extraction/plugins/bigquery_usage/query_parser.py

import sqlglot
from sqlglot import exp
from typing import Optional, Set, Dict, List, Tuple
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)

@dataclass
class ParsedQuery:
    """Parsed information from a SQL query."""
    tables: Set[str]  # Fully qualified table names
    columns_selected: Dict[str, Set[str]]  # table -> columns in SELECT
    columns_filtered: Dict[str, Set[str]]  # table -> columns in WHERE
    columns_joined: List[Tuple[str, str, str, str]]  # (t1, c1, t2, c2) join pairs
    columns_grouped: Dict[str, Set[str]]  # table -> columns in GROUP BY
    columns_ordered: Dict[str, Set[str]]  # table -> columns in ORDER BY
    is_valid: bool
    error: Optional[str] = None

class QueryParser:
    """Parse SQL queries to extract table and column usage."""

    def __init__(self, dialect: str = "bigquery"):
        self.dialect = dialect

    def parse(self, query_text: str) -> ParsedQuery:
        """Parse a SQL query and extract usage information."""
        try:
            ast = sqlglot.parse_one(query_text, dialect=self.dialect)
        except Exception as e:
            return ParsedQuery(
                tables=set(),
                columns_selected={},
                columns_filtered={},
                columns_joined=[],
                columns_grouped={},
                columns_ordered={},
                is_valid=False,
                error=str(e)
            )

        tables = self._extract_tables(ast)
        columns_selected = self._extract_select_columns(ast)
        columns_filtered = self._extract_where_columns(ast)
        columns_joined = self._extract_join_columns(ast)
        columns_grouped = self._extract_group_by_columns(ast)
        columns_ordered = self._extract_order_by_columns(ast)

        return ParsedQuery(
            tables=tables,
            columns_selected=columns_selected,
            columns_filtered=columns_filtered,
            columns_joined=columns_joined,
            columns_grouped=columns_grouped,
            columns_ordered=columns_ordered,
            is_valid=True
        )

    def _extract_tables(self, ast) -> Set[str]:
        """Extract all table references."""
        tables = set()
        for table in ast.find_all(exp.Table):
            # Build fully qualified name
            parts = []
            if table.catalog:
                parts.append(table.catalog)
            if table.db:
                parts.append(table.db)
            if table.name:
                parts.append(table.name)

            if parts:
                tables.add(".".join(parts))

        return tables

    def _extract_select_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in SELECT clause."""
        columns = {}

        select = ast.find(exp.Select)
        if not select:
            return columns

        for col in select.find_all(exp.Column):
            table_name = col.table or "_unknown_"
            col_name = col.name

            if table_name not in columns:
                columns[table_name] = set()
            columns[table_name].add(col_name)

        return columns

    def _extract_where_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in WHERE clause."""
        columns = {}

        where = ast.find(exp.Where)
        if not where:
            return columns

        for col in where.find_all(exp.Column):
            table_name = col.table or "_unknown_"
            col_name = col.name

            if table_name not in columns:
                columns[table_name] = set()
            columns[table_name].add(col_name)

        return columns

    def _extract_join_columns(self, ast) -> List[Tuple[str, str, str, str]]:
        """Extract column pairs used in JOIN conditions."""
        join_pairs = []

        for join in ast.find_all(exp.Join):
            on_clause = join.args.get("on")
            if not on_clause:
                continue

            # Find equality conditions
            for eq in on_clause.find_all(exp.EQ):
                left = eq.left
                right = eq.right

                if isinstance(left, exp.Column) and isinstance(right, exp.Column):
                    join_pairs.append((
                        left.table or "_unknown_",
                        left.name,
                        right.table or "_unknown_",
                        right.name
                    ))

        return join_pairs

    def _extract_group_by_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in GROUP BY."""
        columns = {}

        group = ast.find(exp.Group)
        if not group:
            return columns

        for col in group.find_all(exp.Column):
            table_name = col.table or "_unknown_"
            col_name = col.name

            if table_name not in columns:
                columns[table_name] = set()
            columns[table_name].add(col_name)

        return columns

    def _extract_order_by_columns(self, ast) -> Dict[str, Set[str]]:
        """Extract columns used in ORDER BY."""
        columns = {}

        order = ast.find(exp.Order)
        if not order:
            return columns

        for col in order.find_all(exp.Column):
            table_name = col.table or "_unknown_"
            col_name = col.name

            if table_name not in columns:
                columns[table_name] = set()
            columns[table_name].add(col_name)

        return columns
```

### 4.4 Stats Aggregator

```python
# knowledge_extraction/plugins/bigquery_usage/aggregator.py

from collections import defaultdict
from typing import Dict, List, Iterator
from datetime import datetime
from .models import (
    TableUsageStats, ColumnUsageStats, TableCoOccurrence,
    QueryType, UserType, UsageExtractionConfig
)
from .query_parser import QueryParser, ParsedQuery
import logging

logger = logging.getLogger(__name__)

class StatsAggregator:
    """Aggregate usage statistics from query logs."""

    def __init__(self, config: UsageExtractionConfig):
        self.config = config
        self.parser = QueryParser() if config.parse_query_text else None

        # Aggregation storage
        self._table_stats: Dict[str, dict] = defaultdict(lambda: {
            "query_count": 0,
            "users": set(),
            "select_count": 0,
            "insert_count": 0,
            "update_count": 0,
            "delete_count": 0,
            "total_bytes": 0,
            "total_slot_ms": 0,
            "total_execution_time_ms": 0,
            "queries_by_hour": defaultdict(int),
            "queries_by_dow": defaultdict(int),
            "interactive_count": 0,
            "scheduled_count": 0,
            "service_count": 0
        })

        self._column_stats: Dict[str, dict] = defaultdict(lambda: {
            "select_count": 0,
            "filter_count": 0,
            "join_count": 0,
            "group_by_count": 0,
            "order_by_count": 0
        })

        self._co_occurrence: Dict[tuple, dict] = defaultdict(lambda: {
            "count": 0,
            "join_count": 0,
            "join_columns": defaultdict(int)
        })

        self._query_count = 0
        self._window_start = None
        self._window_end = None

    def process_query_log(self, log_entry: dict):
        """Process a single query log entry."""
        self._query_count += 1

        # Track time window
        creation_time = log_entry.get("creation_time")
        if creation_time:
            if self._window_start is None or creation_time < self._window_start:
                self._window_start = creation_time
            if self._window_end is None or creation_time > self._window_end:
                self._window_end = creation_time

        # Extract tables from referenced_tables (always available)
        tables_in_query = set()
        referenced_tables = log_entry.get("referenced_tables", [])
        for ref in referenced_tables:
            if ref:
                fqn = f"{ref.get('project_id', '')}.{ref.get('dataset_id', '')}.{ref.get('table_id', '')}"
                tables_in_query.add(fqn)
                self._update_table_stats(fqn, log_entry)

        # Parse query text if available and configured
        parsed = None
        query_text = log_entry.get("query")
        if query_text and self.parser and self.config.parse_query_text:
            parsed = self.parser.parse(query_text)
            if parsed.is_valid:
                self._update_column_stats(parsed)

        # Update co-occurrence (any two tables in same query)
        if self.config.create_co_occurrence_relationships:
            tables_list = sorted(tables_in_query)
            for i, t1 in enumerate(tables_list):
                for t2 in tables_list[i+1:]:
                    key = (t1, t2)
                    self._co_occurrence[key]["count"] += 1

                    # Check if they're joined
                    if parsed and parsed.is_valid:
                        for join in parsed.columns_joined:
                            # Simplified join detection
                            self._co_occurrence[key]["join_count"] += 1

    def _update_table_stats(self, table_fqn: str, log_entry: dict):
        """Update statistics for a single table."""
        stats = self._table_stats[table_fqn]

        stats["query_count"] += 1

        # User tracking
        user_email = log_entry.get("user_email")
        if user_email:
            stats["users"].add(user_email)

            # Classify user type
            if "@developer.gserviceaccount.com" in user_email:
                stats["service_count"] += 1
            elif "scheduled" in user_email.lower():
                stats["scheduled_count"] += 1
            else:
                stats["interactive_count"] += 1

        # Statement type
        statement_type = log_entry.get("statement_type", "").upper()
        if statement_type == "SELECT":
            stats["select_count"] += 1
        elif statement_type == "INSERT":
            stats["insert_count"] += 1
        elif statement_type == "UPDATE":
            stats["update_count"] += 1
        elif statement_type == "DELETE":
            stats["delete_count"] += 1

        # Performance metrics
        stats["total_bytes"] += log_entry.get("total_bytes_processed", 0) or 0
        stats["total_slot_ms"] += log_entry.get("total_slot_ms", 0) or 0

        creation_time = log_entry.get("creation_time")
        end_time = log_entry.get("end_time")
        if creation_time and end_time:
            duration_ms = (end_time - creation_time).total_seconds() * 1000
            stats["total_execution_time_ms"] += duration_ms

        # Time patterns
        if creation_time:
            stats["queries_by_hour"][creation_time.hour] += 1
            stats["queries_by_dow"][creation_time.weekday()] += 1

    def _update_column_stats(self, parsed: ParsedQuery):
        """Update column statistics from parsed query."""
        # SELECT columns
        for table, columns in parsed.columns_selected.items():
            for col in columns:
                key = f"{table}.{col}"
                self._column_stats[key]["select_count"] += 1

        # WHERE columns
        for table, columns in parsed.columns_filtered.items():
            for col in columns:
                key = f"{table}.{col}"
                self._column_stats[key]["filter_count"] += 1

        # JOIN columns
        for t1, c1, t2, c2 in parsed.columns_joined:
            self._column_stats[f"{t1}.{c1}"]["join_count"] += 1
            self._column_stats[f"{t2}.{c2}"]["join_count"] += 1

        # GROUP BY columns
        for table, columns in parsed.columns_grouped.items():
            for col in columns:
                key = f"{table}.{col}"
                self._column_stats[key]["group_by_count"] += 1

        # ORDER BY columns
        for table, columns in parsed.columns_ordered.items():
            for col in columns:
                key = f"{table}.{col}"
                self._column_stats[key]["order_by_count"] += 1

    def get_table_stats(self) -> Iterator[TableUsageStats]:
        """Generate TableUsageStats entities."""
        for table_fqn, stats in self._table_stats.items():
            if stats["query_count"] < self.config.min_query_count:
                continue

            parts = table_fqn.split(".")
            if len(parts) != 3:
                continue

            project_id, dataset_id, table_id = parts

            yield TableUsageStats(
                project_id=project_id,
                dataset_id=dataset_id,
                table_id=table_id,
                query_count=stats["query_count"],
                unique_users=len(stats["users"]),
                select_count=stats["select_count"],
                insert_count=stats["insert_count"],
                update_count=stats["update_count"],
                delete_count=stats["delete_count"],
                total_bytes_scanned=stats["total_bytes"],
                avg_bytes_scanned=stats["total_bytes"] / stats["query_count"] if stats["query_count"] > 0 else 0,
                total_slot_ms=stats["total_slot_ms"],
                avg_execution_time_ms=stats["total_execution_time_ms"] / stats["query_count"] if stats["query_count"] > 0 else 0,
                queries_by_hour=dict(stats["queries_by_hour"]),
                queries_by_day_of_week=dict(stats["queries_by_dow"]),
                interactive_query_count=stats["interactive_count"],
                scheduled_query_count=stats["scheduled_count"],
                service_query_count=stats["service_count"],
                window_start=self._window_start or datetime.utcnow(),
                window_end=self._window_end or datetime.utcnow()
            )

    def get_column_stats(self) -> Iterator[ColumnUsageStats]:
        """Generate ColumnUsageStats entities."""
        for col_key, stats in self._column_stats.items():
            parts = col_key.rsplit(".", 1)
            if len(parts) != 2:
                continue

            table_fqn, column_name = parts
            table_parts = table_fqn.split(".")

            if len(table_parts) == 3:
                project_id, dataset_id, table_id = table_parts
            elif len(table_parts) == 1:
                # Alias without full qualification
                continue
            else:
                continue

            yield ColumnUsageStats(
                project_id=project_id,
                dataset_id=dataset_id,
                table_id=table_id,
                column_name=column_name,
                select_count=stats["select_count"],
                filter_count=stats["filter_count"],
                join_count=stats["join_count"],
                group_by_count=stats["group_by_count"],
                order_by_count=stats["order_by_count"],
                window_start=self._window_start or datetime.utcnow(),
                window_end=self._window_end or datetime.utcnow()
            )

    def get_co_occurrences(self) -> Iterator[TableCoOccurrence]:
        """Generate TableCoOccurrence relationships."""
        for (t1, t2), stats in self._co_occurrence.items():
            if stats["count"] < self.config.min_co_occurrence:
                continue

            # Calculate confidence based on statistical significance
            # Higher co-occurrence relative to individual frequencies = higher confidence
            t1_count = self._table_stats[t1]["query_count"]
            t2_count = self._table_stats[t2]["query_count"]

            if t1_count > 0 and t2_count > 0:
                # Jaccard-like confidence
                union = t1_count + t2_count - stats["count"]
                confidence = stats["count"] / union if union > 0 else 0
            else:
                confidence = 0

            yield TableCoOccurrence(
                table1_fqn=t1,
                table2_fqn=t2,
                co_occurrence_count=stats["count"],
                join_count=stats["join_count"],
                common_join_columns=[],  # Would need more detailed parsing
                confidence=min(confidence, 1.0),
                window_start=self._window_start or datetime.utcnow(),
                window_end=self._window_end or datetime.utcnow()
            )
```

### 4.5 Usage Extractor Plugin

```python
# knowledge_extraction/plugins/bigquery_usage/extractor.py

from typing import Iterator, Dict, Any
from datetime import datetime
import logging

from knowledge_extraction.core.plugin_interface import KnowledgeExtractorPlugin
from knowledge_extraction.core.models import (
    ExtractedEntity, ExtractedRelationship, EntityType, RelationshipType
)
from .query_reader import QueryLogReader
from .aggregator import StatsAggregator
from .models import UsageExtractionConfig

logger = logging.getLogger(__name__)

class BigQueryUsageExtractor(KnowledgeExtractorPlugin):
    """Extract usage statistics from BigQuery query logs."""

    plugin_name = "bigquery_usage"
    plugin_version = "1.0.0"

    def __init__(
        self,
        project_id: str,
        region: str = "us",
        config: UsageExtractionConfig = None
    ):
        self.project_id = project_id
        self.region = region
        self.config = config or UsageExtractionConfig()
        self.reader = QueryLogReader(project_id, region, self.config)
        self.aggregator = StatsAggregator(self.config)
        self._extraction_metadata = {}

    def validate_connection(self) -> bool:
        """Validate we can access query logs."""
        tier = self.reader.detect_permission_tier()
        if tier == "none":
            logger.error("No permission to access BigQuery query logs")
            return False

        logger.info(f"Permission tier detected: {tier}")
        self._extraction_metadata["permission_tier"] = tier
        return True

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract usage statistics as entities."""
        logger.info("Starting usage statistics extraction...")

        # Process all query logs
        query_count = 0
        for log_entry in self.reader.read_query_logs():
            self.aggregator.process_query_log(log_entry)
            query_count += 1

            if query_count % 10000 == 0:
                logger.info(f"Processed {query_count} queries...")

        logger.info(f"Finished processing {query_count} queries")
        self._extraction_metadata["queries_processed"] = query_count

        # Generate TableUsageStats entities
        table_count = 0
        for stats in self.aggregator.get_table_stats():
            table_count += 1

            entity_id = f"usage:{stats.project_id}.{stats.dataset_id}.{stats.table_id}"

            yield ExtractedEntity(
                entity_id=entity_id,
                entity_type=EntityType.TABLE_USAGE_STATS,
                name=f"{stats.table_id}_usage",
                source_system=self.plugin_name,
                properties={
                    "query_count": stats.query_count,
                    "unique_users": stats.unique_users,
                    "select_count": stats.select_count,
                    "insert_count": stats.insert_count,
                    "update_count": stats.update_count,
                    "delete_count": stats.delete_count,
                    "total_bytes_scanned": stats.total_bytes_scanned,
                    "avg_bytes_scanned": stats.avg_bytes_scanned,
                    "avg_execution_time_ms": stats.avg_execution_time_ms,
                    "interactive_query_count": stats.interactive_query_count,
                    "scheduled_query_count": stats.scheduled_query_count,
                    "window_days": self.config.window_days
                },
                confidence_score=1.0,
                metadata={
                    "table_fqn": f"{stats.project_id}.{stats.dataset_id}.{stats.table_id}",
                    "window_start": stats.window_start.isoformat(),
                    "window_end": stats.window_end.isoformat()
                }
            )

        logger.info(f"Generated {table_count} table usage stats entities")
        self._extraction_metadata["table_stats_count"] = table_count

        # Generate ColumnUsageStats entities (if configured)
        if self.config.extract_column_usage:
            column_count = 0
            for stats in self.aggregator.get_column_stats():
                column_count += 1

                entity_id = f"usage:{stats.project_id}.{stats.dataset_id}.{stats.table_id}.{stats.column_name}"

                yield ExtractedEntity(
                    entity_id=entity_id,
                    entity_type=EntityType.COLUMN_USAGE_STATS,
                    name=f"{stats.column_name}_usage",
                    source_system=self.plugin_name,
                    properties={
                        "select_count": stats.select_count,
                        "filter_count": stats.filter_count,
                        "join_count": stats.join_count,
                        "group_by_count": stats.group_by_count,
                        "order_by_count": stats.order_by_count
                    },
                    confidence_score=1.0,
                    metadata={
                        "column_fqn": f"{stats.project_id}.{stats.dataset_id}.{stats.table_id}.{stats.column_name}"
                    }
                )

            logger.info(f"Generated {column_count} column usage stats entities")
            self._extraction_metadata["column_stats_count"] = column_count

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        """Extract relationships from usage patterns."""

        # HAS_USAGE_STATS: Link tables to their usage stats
        for stats in self.aggregator.get_table_stats():
            table_fqn = f"{stats.project_id}.{stats.dataset_id}.{stats.table_id}"
            table_entity_id = f"bq:{table_fqn}"
            usage_entity_id = f"usage:{table_fqn}"

            yield ExtractedRelationship(
                source_entity_id=table_entity_id,
                target_entity_id=usage_entity_id,
                relationship_type=RelationshipType.HAS_USAGE_STATS,
                source_system=self.plugin_name,
                properties={
                    "query_count": stats.query_count,
                    "unique_users": stats.unique_users
                },
                confidence_score=1.0
            )

        # QUERIED_TOGETHER: Tables frequently co-occurring
        if self.config.create_co_occurrence_relationships:
            co_occurrence_count = 0
            for co_occ in self.aggregator.get_co_occurrences():
                co_occurrence_count += 1

                yield ExtractedRelationship(
                    source_entity_id=f"bq:{co_occ.table1_fqn}",
                    target_entity_id=f"bq:{co_occ.table2_fqn}",
                    relationship_type=RelationshipType.QUERIED_TOGETHER,
                    source_system=self.plugin_name,
                    properties={
                        "co_occurrence_count": co_occ.co_occurrence_count,
                        "join_count": co_occ.join_count,
                        "confidence": co_occ.confidence
                    },
                    confidence_score=co_occ.confidence
                )

            logger.info(f"Generated {co_occurrence_count} QUERIED_TOGETHER relationships")
            self._extraction_metadata["co_occurrence_count"] = co_occurrence_count

    def get_extraction_metadata(self) -> Dict[str, Any]:
        """Return extraction metadata."""
        return {
            "plugin_name": self.plugin_name,
            "plugin_version": self.plugin_version,
            "project_id": self.project_id,
            "region": self.region,
            "config": self.config.model_dump(),
            "extraction_time": datetime.utcnow().isoformat(),
            **self._extraction_metadata
        }
```

---

## 5. Entity Types

Add to `knowledge_extraction/core/models.py`:

```python
class EntityType(str, Enum):
    # ... existing types ...

    # Usage statistics (new)
    TABLE_USAGE_STATS = "TableUsageStats"
    COLUMN_USAGE_STATS = "ColumnUsageStats"

class RelationshipType(str, Enum):
    # ... existing types ...

    # Usage-based (new)
    HAS_USAGE_STATS = "HAS_USAGE_STATS"
    QUERIED_TOGETHER = "QUERIED_TOGETHER"
```

---

## 6. API Endpoints

```python
# knowledge_extraction/api/routers/usage.py

from fastapi import APIRouter, Query, HTTPException
from typing import Optional, List
from datetime import datetime

router = APIRouter(prefix="/usage", tags=["usage"])

@router.get("/tables/{table_fqn}/stats")
async def get_table_usage_stats(
    table_fqn: str,
    window_days: int = Query(30, ge=1, le=365)
) -> dict:
    """Get usage statistics for a specific table."""
    # Implementation
    pass

@router.get("/tables/top")
async def get_most_queried_tables(
    limit: int = Query(20, ge=1, le=100),
    window_days: int = Query(30, ge=1, le=365)
) -> List[dict]:
    """Get the most frequently queried tables."""
    # Implementation
    pass

@router.get("/co-occurrence")
async def get_co_occurrence_patterns(
    table_fqn: Optional[str] = None,
    min_count: int = Query(10, ge=1),
    limit: int = Query(50, ge=1, le=200)
) -> List[dict]:
    """Get tables frequently queried together."""
    # Implementation
    pass

@router.post("/extract")
async def trigger_usage_extraction(
    project_id: str,
    region: str = "us",
    window_days: int = 30,
    sample_rate: float = 1.0
) -> dict:
    """Trigger usage statistics extraction."""
    # Implementation
    pass
```

---

## 7. Testing Strategy

### 7.1 Unit Tests

```python
# tests/unit/test_bigquery_usage.py

import pytest
from knowledge_extraction.plugins.bigquery_usage.query_parser import QueryParser
from knowledge_extraction.plugins.bigquery_usage.aggregator import StatsAggregator
from knowledge_extraction.plugins.bigquery_usage.models import UsageExtractionConfig

class TestQueryParser:
    """Test SQL query parsing."""

    def test_parse_simple_select(self):
        parser = QueryParser()
        result = parser.parse("SELECT id, name FROM project.dataset.customers")

        assert result.is_valid
        assert "project.dataset.customers" in result.tables

    def test_parse_join(self):
        parser = QueryParser()
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM project.dataset.customers c
            JOIN project.dataset.orders o ON c.id = o.customer_id
        """)

        assert result.is_valid
        assert len(result.tables) == 2
        assert len(result.columns_joined) >= 1

    def test_parse_complex_query(self):
        parser = QueryParser()
        result = parser.parse("""
            SELECT
                c.name,
                SUM(o.amount) as total
            FROM project.dataset.customers c
            JOIN project.dataset.orders o ON c.id = o.customer_id
            WHERE c.country = 'US'
            GROUP BY c.name
            ORDER BY total DESC
        """)

        assert result.is_valid
        assert "c" in result.columns_selected
        assert "c" in result.columns_filtered
        assert "c" in result.columns_grouped

    def test_parse_invalid_sql(self):
        parser = QueryParser()
        result = parser.parse("SELECT * FROM")

        assert not result.is_valid
        assert result.error is not None

class TestStatsAggregator:
    """Test statistics aggregation."""

    def test_aggregate_single_query(self):
        config = UsageExtractionConfig(min_query_count=1)
        aggregator = StatsAggregator(config)

        aggregator.process_query_log({
            "referenced_tables": [
                {"project_id": "proj", "dataset_id": "ds", "table_id": "tbl"}
            ],
            "user_email": "user@example.com",
            "statement_type": "SELECT",
            "total_bytes_processed": 1000,
            "creation_time": datetime.utcnow()
        })

        stats = list(aggregator.get_table_stats())
        assert len(stats) == 1
        assert stats[0].query_count == 1
        assert stats[0].unique_users == 1

    def test_aggregate_co_occurrence(self):
        config = UsageExtractionConfig(
            min_query_count=1,
            min_co_occurrence=1,
            create_co_occurrence_relationships=True
        )
        aggregator = StatsAggregator(config)

        # Query with two tables
        aggregator.process_query_log({
            "referenced_tables": [
                {"project_id": "p", "dataset_id": "d", "table_id": "t1"},
                {"project_id": "p", "dataset_id": "d", "table_id": "t2"}
            ],
            "creation_time": datetime.utcnow()
        })

        co_occs = list(aggregator.get_co_occurrences())
        assert len(co_occs) == 1
        assert co_occs[0].co_occurrence_count == 1
```

### 7.2 Integration Tests

```python
# tests/integration/test_bigquery_usage_integration.py

import pytest
from unittest.mock import Mock, patch

@pytest.mark.integration
class TestBigQueryUsageIntegration:
    """Integration tests for BigQuery usage extraction."""

    @pytest.fixture
    def mock_bigquery_client(self):
        """Mock BigQuery client for testing."""
        with patch("google.cloud.bigquery.Client") as mock:
            yield mock

    async def test_permission_detection(self, mock_bigquery_client):
        """Test permission tier detection."""
        from knowledge_extraction.plugins.bigquery_usage.query_reader import QueryLogReader

        # Configure mock to fail on advanced, succeed on standard
        mock_bigquery_client.return_value.query.side_effect = [
            Exception("Access denied"),  # Advanced
            Mock(result=lambda: []),      # Standard
        ]

        reader = QueryLogReader("test-project")
        tier = reader.detect_permission_tier()

        assert tier == "standard"
```

---

## 8. File Structure

```
knowledge_extraction/
├── plugins/
│   └── bigquery_usage/           # NEW: Usage stats extractor
│       ├── __init__.py
│       ├── models.py             # Pydantic models
│       ├── query_reader.py       # Query log reader
│       ├── query_parser.py       # SQL parser
│       ├── aggregator.py         # Statistics aggregator
│       └── extractor.py          # Main plugin
├── api/
│   └── routers/
│       └── usage.py              # Usage API endpoints
└── core/
    └── models.py                 # Updated with new entity types

tests/
├── unit/
│   └── test_bigquery_usage.py
└── integration/
    └── test_bigquery_usage_integration.py
```

---

## 9. Success Criteria

| Metric | Target |
|--------|--------|
| Permission tier detection | 100% accurate |
| Query parsing accuracy | > 90% |
| Extraction time (1M queries) | < 10 minutes |
| Memory usage | < 2GB |
| Co-occurrence detection | > 95% |
| Unit test coverage | > 90% |

---

## 10. Implementation Plan

### Phase 1: Core Infrastructure (12 hours)
- [ ] Create plugin structure
- [ ] Implement query log reader
- [ ] Add permission tier detection
- [ ] Implement query parser

### Phase 2: Aggregation (10 hours)
- [ ] Implement stats aggregator
- [ ] Add co-occurrence detection
- [ ] Implement column usage tracking

### Phase 3: Plugin Integration (6 hours)
- [ ] Implement main extractor plugin
- [ ] Add to plugin registry
- [ ] Create API endpoints

### Phase 4: Testing (6 hours)
- [ ] Unit tests
- [ ] Integration tests
- [ ] Performance testing

---

## 11. Enhancement: JOINED_ON Relationship Materialization

**Status**: Ready for Implementation
**Added**: 2026-03-04
**Depends on**: All Phase 1-4 above (completed)

### 11.1 Problem Statement

The query parser already extracts join column pairs `(table1, col1, table2, col2)` from SQL ASTs, but this data is only used to increment a `join_count` counter on `QUERIED_TOGETHER` edges. The actual join conditions — which specific columns are used to join which tables — are discarded.

This means:
- `common_join_columns` on `TableCoOccurrence` is always empty (initialized but never populated)
- There are no column-to-column join relationships in the graph
- The pathfinder cannot recommend **proven join paths** based on real query history
- Context assembly has no way to distinguish "these tables appear together" from "these tables are joined on customer_id"

### 11.2 Requirements

| ID | Requirement | Priority | Level |
|----|-------------|----------|-------|
| FR11 | Materialize `JOINED_ON` relationships between column entities from parsed SQL join conditions | P1 | Level 2 |
| FR12 | Populate `common_join_columns` on `TableCoOccurrence` / `QUERIED_TOGETHER` edges | P1 | Level 1 |
| FR13 | Capture join type (INNER/LEFT/RIGHT/FULL/CROSS) from sqlglot AST | P2 | Level 2 |
| FR14 | Aggregate join frequency per column pair across all queries | P1 | Level 2 |
| FR15 | Resolve table aliases to FQNs before storing join paths | P1 | Both |

### 11.3 Target Graph Shape

```
Before (current):
  table:customers  --[QUERIED_TOGETHER {join_count: 480}]--> table:orders

After (enhanced):
  table:customers  --[QUERIED_TOGETHER {join_count: 480, common_join_columns: [...]}]--> table:orders
  column:customers.id  --[JOINED_ON {frequency: 480, join_types: ["INNER","LEFT"], confidence: 0.92}]--> column:orders.customer_id
```

### 11.4 Data Model Changes

#### 11.4.1 New: `JoinInfo` (enriched parser output)

```python
@dataclass
class JoinInfo:
    """Enriched join information from SQL parsing."""
    left_table: str       # Table name or alias
    left_column: str      # Column name
    right_table: str      # Table name or alias
    right_column: str     # Column name
    join_type: str        # INNER, LEFT, RIGHT, FULL, CROSS
```

Replaces the bare `Tuple[str, str, str, str]` in `ParsedQuery.columns_joined`.

#### 11.4.2 New: `JoinPathStats` model

```python
class JoinPathStats(BaseModel):
    """Aggregated statistics for a specific column-to-column join path."""
    source_column_fqn: str    # project.dataset.table.column
    target_column_fqn: str    # project.dataset.table.column
    frequency: int            # Total queries using this join
    join_types: Dict[str, int]  # {"INNER": 400, "LEFT": 80}
    first_seen: datetime
    last_seen: datetime
    confidence: float         # frequency / max(source_table_queries, target_table_queries)
```

#### 11.4.3 New: `JOINED_ON` relationship type

Added to `RelationshipType` enum in `core/models.py`:

```python
JOINED_ON = "JOINED_ON"  # Column → Column (observed join condition from query history)
# Example: customers.id JOINED_ON orders.customer_id
```

Properties stored on the edge:
- `frequency` (int): Number of queries using this join
- `join_types` (str, JSON): `{"INNER": 400, "LEFT": 80}`
- `confidence` (float): Normalized score 0-1
- `first_seen` / `last_seen` (str, ISO): Temporal window
- `discovery_source` (str): `"query_history"`

### 11.5 Component Changes

#### 11.5.1 `query_parser.py`

- `_extract_join_columns()` returns `List[JoinInfo]` instead of `List[Tuple[str, str, str, str]]`
- New: Extract join type from sqlglot `Join` node via `join.kind` or `join.side`
- `ParsedQuery.columns_joined` type changes to `List[JoinInfo]`
- Backward-compatible: `JoinInfo` is iterable as `(table, col, table, col)` via `__iter__`

#### 11.5.2 `aggregator.py`

- `_init_co_occurrence()`: `join_columns` becomes `defaultdict(lambda: {"count": 0, "join_types": defaultdict(int)})` keyed by `(resolved_col1_fqn, resolved_col2_fqn)`
- `process_query_log()`: After parsing joins, resolve aliases to FQNs and accumulate into `join_columns`
- `get_co_occurrences()`: Populate `common_join_columns` from aggregated data (top-N by frequency)
- New: `get_join_paths()` → `Iterator[JoinPathStats]` yields all column pairs above minimum threshold

#### 11.5.3 `extractor.py`

- After yielding `QUERIED_TOGETHER` relationships, iterate `aggregator.get_join_paths()`
- For each `JoinPathStats`, yield an `ExtractedRelationship` with type `JOINED_ON`
- Source/target IDs reference column entities: `bigquery:{project}.{dataset}.{table}.{column}`

#### 11.5.4 `models.py`

- Add `JoinPathStats` model
- Add `min_join_frequency: int = 3` to `UsageExtractionConfig`
- Add `create_join_path_relationships: bool = True` to `UsageExtractionConfig`

### 11.6 Architecture Diagram (Updated)

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                     BigQuery Usage Stats Extractor                           │
│                                                                              │
│  ┌──────────────────┐  ┌──────────────────┐  ┌──────────────────┐          │
│  │ Query Log Reader │  │ Query Parser     │  │ Pattern Analyzer │          │
│  │ (INFORMATION_    │──│ (sqlglot)        │──│ (co-occurrence)  │          │
│  │  SCHEMA)         │  │ + join type      │  │ + join paths     │          │
│  └────────┬─────────┘  └────────┬─────────┘  └────────┬─────────┘          │
│           │                     │                     │                     │
│           ▼                     ▼                     ▼                     │
│  ┌──────────────────────────────────────────────────────────────┐          │
│  │                    Stats Aggregator                           │          │
│  │  - Table stats    - Column stats    - Co-occurrence stats    │          │
│  │  - Join path accumulation (FQN-resolved column pairs)        │          │
│  └──────────────────────────────────────────────────────────────┘          │
│           │                                                                 │
└───────────┼─────────────────────────────────────────────────────────────────┘
            │
            ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                          Entity/Relationship Output                          │
│                                                                              │
│  Entities:                           Relationships:                          │
│  - TableUsageStats                   - QUERIED_TOGETHER (table↔table)       │
│  - ColumnUsageStats                  - HAS_USAGE_STATS (table→stats)         │
│                                      - JOINED_ON (column→column) ← NEW      │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 11.7 Test Plan

| Test | Description | File |
|------|-------------|------|
| `test_extract_join_type_inner` | Parser extracts INNER join type from AST | `test_bigquery_usage.py` |
| `test_extract_join_type_left` | Parser extracts LEFT join type | `test_bigquery_usage.py` |
| `test_extract_join_type_default` | Missing join kind defaults to INNER | `test_bigquery_usage.py` |
| `test_join_info_backward_compat` | JoinInfo unpacks as tuple | `test_bigquery_usage.py` |
| `test_aggregator_accumulates_join_pairs` | Aggregator tracks resolved column pairs | `test_bigquery_usage.py` |
| `test_aggregator_populates_common_join_columns` | get_co_occurrences includes join columns | `test_bigquery_usage.py` |
| `test_aggregator_get_join_paths` | get_join_paths yields JoinPathStats above threshold | `test_bigquery_usage.py` |
| `test_extractor_yields_joined_on` | Extractor yields JOINED_ON relationships | `test_bigquery_usage.py` |
| `test_alias_resolution_in_joins` | Aliases resolved to FQN before accumulation | `test_bigquery_usage.py` |
| `test_multi_query_join_aggregation` | Same join across N queries → frequency=N | `test_bigquery_usage.py` |

### 11.8 Success Criteria

| Metric | Target |
|--------|--------|
| Join type extraction accuracy | > 95% (sqlglot handles this) |
| Alias-to-FQN resolution rate | > 85% (some aliases unresolvable) |
| Join path deduplication | 100% (canonical ordering) |
| No regression on existing tests | 0 failures |
| `common_join_columns` populated | For all co-occurrence pairs with joins |

### 11.9 Storage-Time Filtering

JOINED_ON relationships are filtered at **storage time**, not extraction time. The extractor yields all discovered join paths regardless of whether the endpoint column nodes exist in the graph. The Neo4j storage adapter (`neo4j_adapter.py`) uses `MATCH` (not `MERGE`/`CREATE`) for both source and target nodes:

```cypher
UNWIND $relationships AS rel
MATCH (source:Entity {id: rel.source_id})
MATCH (target:Entity {id: rel.target_id})
MERGE (source)-[r:`JOINED_ON`]->(target)
SET r += rel.properties
```

If either column node doesn't exist, the `MATCH` produces no rows and the relationship is silently skipped. This means:
- Extraction discovers all join paths from query history (complete picture)
- Only relationships between columns already in the graph are materialized
- As new columns are added to the graph, re-running extraction will create previously-skipped edges
- The storage adapter logs skipped relationships at DEBUG level

### 11.10 Implementation Sequence

1. Add `JOINED_ON` to `RelationshipType` enum ✅
2. Create `JoinInfo` dataclass and update parser to extract join type ✅
3. Update `ParsedQuery.columns_joined` type (backward-compatible) ✅
4. Add `JoinPathStats` model and config fields ✅
5. Update `aggregator.py` to accumulate resolved join pairs ✅
6. Add `get_join_paths()` to aggregator ✅
7. Update `extractor.py` to yield `JOINED_ON` relationships ✅
8. Populate `common_join_columns` on `QUERIED_TOGETHER` edges ✅
9. Storage-time filtering via MATCH semantics (built-in) ✅
10. Accurate statistics counting for skipped relationships ✅
11. Write tests ✅ (47/47 passing)
12. Verify existing tests still pass ✅

---

**Document Status**: Implemented ✅
**Author**: Claude Code
**Created**: 2026-01-11
**Updated**: 2026-03-05 (Section 11 fully implemented: JOINED_ON Materialization + storage-time filtering)
