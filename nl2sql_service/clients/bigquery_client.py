"""
BigQuery Client - SQL validation and dry-run execution

Uses GCP Application Default Credentials for authentication.
Implements dry-run for cost estimation and SQL validation.
"""

import time
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
from enum import Enum

from ..config import get_config, BigQueryConfig


class StageOperation(str, Enum):
    """Query execution stage operations."""
    READ = "READ"
    FILTER = "FILTER"
    JOIN = "JOIN"
    AGGREGATE = "AGGREGATE"
    SORT = "SORT"
    WRITE = "WRITE"
    COMPUTE = "COMPUTE"


@dataclass
class ExecutionStage:
    """A stage in the query execution plan."""
    stage_id: int
    operation: StageOperation
    name: str
    records_read: int = 0
    records_written: int = 0
    shuffle_output_bytes: int = 0
    compute_ms_avg: int = 0
    wait_ms_avg: int = 0
    read_ms_avg: int = 0
    write_ms_avg: int = 0
    input_stages: List[int] = field(default_factory=list)
    steps: List[str] = field(default_factory=list)


@dataclass
class QueryResult:
    """Result from BigQuery query execution."""
    columns: List[Dict[str, str]]   # [{"name": "col", "type": "STRING"}]
    rows: List[List[Any]]
    total_rows: int
    truncated: bool
    bytes_processed: int
    estimated_cost_usd: float
    execution_time_ms: int
    warnings: List[str]
    is_mock: bool = False
    error: Optional[str] = None
    error_type: Optional[str] = None


@dataclass
class DryRunResult:
    """Result from BigQuery dry-run."""
    valid: bool
    estimated_bytes_processed: int
    estimated_bytes_billed: int
    estimated_cost_usd: float
    tables_referenced: List[str]
    total_partitions_processed: Optional[int]
    execution_stages: List[ExecutionStage]
    errors: List[str]
    warnings: List[str]
    time_ms: int
    is_mock: bool = False


@dataclass
class ValidationError:
    """SQL validation error details."""
    message: str
    location: Optional[str] = None
    error_type: str = "SYNTAX"


class BigQueryClient:
    """
    Client for BigQuery dry-run validation.

    Uses GCP Application Default Credentials (no API key needed).
    """

    def __init__(self, config: Optional[BigQueryConfig] = None):
        self.config = config or get_config().bigquery
        self._client = None
        self._initialized = False
        self._initialization_error: Optional[str] = None

    async def initialize(self) -> bool:
        """
        Initialize BigQuery client using ADC.

        Returns:
            True if initialization successful, False otherwise.
        """
        try:
            from google.cloud import bigquery

            self._client = bigquery.Client(
                project=self.config.project_id,
                location=self.config.location
            )

            self._initialized = True
            print(f"BigQuery client initialized for project: {self.config.project_id}")
            return True

        except ImportError:
            self._initialization_error = "google-cloud-bigquery package not installed"
            print(f"Warning: {self._initialization_error}")
            return False

        except Exception as e:
            self._initialization_error = str(e)
            print(f"Warning: Failed to initialize BigQuery: {e}")
            return False

    @property
    def is_available(self) -> bool:
        """Check if BigQuery is available."""
        return self._initialized and self._client is not None

    async def dry_run(self, sql: str, project_id: Optional[str] = None) -> DryRunResult:
        """
        Perform dry-run validation of SQL query.

        Args:
            sql: The SQL query to validate.
            project_id: Optional project ID override.

        Returns:
            DryRunResult with validation status and execution plan.
        """
        if not self.is_available:
            return self._mock_dry_run(sql)

        start_time = time.time()
        project = project_id or self.config.project_id

        try:
            from google.cloud import bigquery

            job_config = bigquery.QueryJobConfig(
                dry_run=True,
                use_query_cache=False
            )

            # Run the dry-run query
            query_job = self._client.query(sql, job_config=job_config)

            # Extract execution statistics
            bytes_processed = query_job.total_bytes_processed or 0
            bytes_billed = query_job.total_bytes_billed or bytes_processed

            # BigQuery pricing: $5 per TB (on-demand)
            cost_per_tb = 5.0
            estimated_cost = (bytes_billed / 1e12) * cost_per_tb

            # Extract referenced tables
            tables_referenced = []
            if query_job.referenced_tables:
                for table_ref in query_job.referenced_tables:
                    tables_referenced.append(
                        f"{table_ref.project}.{table_ref.dataset_id}.{table_ref.table_id}"
                    )

            # Parse execution plan if available
            execution_stages = self._parse_execution_plan(query_job)

            # Generate warnings
            warnings = self._analyze_query_for_warnings(sql, bytes_processed)

            return DryRunResult(
                valid=True,
                estimated_bytes_processed=bytes_processed,
                estimated_bytes_billed=bytes_billed,
                estimated_cost_usd=round(estimated_cost, 6),
                tables_referenced=tables_referenced,
                total_partitions_processed=None,  # Not always available
                execution_stages=execution_stages,
                errors=[],
                warnings=warnings,
                time_ms=int((time.time() - start_time) * 1000),
                is_mock=False
            )

        except Exception as e:
            error_msg = str(e)

            # Parse BigQuery error for better feedback
            errors = [error_msg]
            error_type = "UNKNOWN"

            if "Syntax error" in error_msg:
                error_type = "SYNTAX"
            elif "not found" in error_msg.lower():
                error_type = "NOT_FOUND"
            elif "permission" in error_msg.lower():
                error_type = "PERMISSION"
            elif "quota" in error_msg.lower():
                error_type = "QUOTA"

            return DryRunResult(
                valid=False,
                estimated_bytes_processed=0,
                estimated_bytes_billed=0,
                estimated_cost_usd=0.0,
                tables_referenced=[],
                total_partitions_processed=None,
                execution_stages=[],
                errors=errors,
                warnings=[],
                time_ms=int((time.time() - start_time) * 1000),
                is_mock=False
            )

    async def execute(
        self,
        sql: str,
        max_rows: int = 100,
        timeout_seconds: int = 30,
        project_id: Optional[str] = None,
    ) -> QueryResult:
        """Execute a SELECT query against BigQuery and return results."""
        start_time = time.time()

        # Safety: only allow SELECT statements
        stripped = sql.strip().lstrip('(')
        first_keyword = stripped.split()[0].upper() if stripped.split() else ''
        if first_keyword not in ('SELECT', 'WITH'):
            return QueryResult(
                columns=[], rows=[], total_rows=0, truncated=False,
                bytes_processed=0, estimated_cost_usd=0.0,
                execution_time_ms=int((time.time() - start_time) * 1000),
                warnings=[], error="Only SELECT queries are allowed",
                error_type="FORBIDDEN",
            )

        if not self.is_available:
            return self._mock_execute(sql, max_rows)

        project = project_id or self.config.project_id

        try:
            from google.cloud import bigquery

            # Dry-run first to estimate cost
            dry_result = await self.dry_run(sql, project)

            # If dry-run used mock mode, skip real execution and use mock
            if dry_result.is_mock:
                return self._mock_execute(sql, max_rows)

            if not dry_result.valid:
                # Check if this is a BQ infrastructure error vs. a SQL error.
                # Infrastructure errors (empty project, auth, network) should
                # fall back to mock rather than blocking the user.
                error_msg = dry_result.errors[0] if dry_result.errors else ""
                is_sql_error = any(
                    kw in error_msg for kw in
                    ["Syntax error", "Unrecognized name", "not found", "Column",
                     "Table", "Dataset", "ambiguous"]
                )
                if not is_sql_error:
                    # Infrastructure / config problem → fall back to mock
                    return self._mock_execute(sql, max_rows)

                return QueryResult(
                    columns=[], rows=[], total_rows=0, truncated=False,
                    bytes_processed=0, estimated_cost_usd=0.0,
                    execution_time_ms=int((time.time() - start_time) * 1000),
                    warnings=[], error=error_msg,
                    error_type="VALIDATION",
                )

            # Reject if cost > $1
            if dry_result.estimated_cost_usd > 1.0:
                return QueryResult(
                    columns=[], rows=[], total_rows=0, truncated=False,
                    bytes_processed=dry_result.estimated_bytes_processed,
                    estimated_cost_usd=dry_result.estimated_cost_usd,
                    execution_time_ms=int((time.time() - start_time) * 1000),
                    warnings=[],
                    error=f"Query estimated cost ${dry_result.estimated_cost_usd:.4f} exceeds $1.00 limit",
                    error_type="COST_LIMIT",
                )

            # Execute with row limit
            job_config = bigquery.QueryJobConfig(
                maximum_bytes_billed=10 * 1024 * 1024 * 1024,  # 10 GB cap
            )
            query_job = self._client.query(sql, job_config=job_config)
            result_iter = query_job.result(timeout=timeout_seconds)

            # Extract schema
            columns = [
                {"name": field.name, "type": field.field_type}
                for field in result_iter.schema
            ]

            # Fetch rows up to max_rows
            rows = []
            for row in result_iter:
                if len(rows) >= max_rows:
                    break
                rows.append([self._serialize_value(v) for v in row.values()])

            total = result_iter.total_rows or len(rows)
            truncated = total > max_rows

            warnings = self._analyze_query_for_warnings(
                sql, query_job.total_bytes_processed or 0
            )

            return QueryResult(
                columns=columns,
                rows=rows,
                total_rows=total,
                truncated=truncated,
                bytes_processed=query_job.total_bytes_processed or 0,
                estimated_cost_usd=round(
                    ((query_job.total_bytes_billed or 0) / 1e12) * 5.0, 6
                ),
                execution_time_ms=int((time.time() - start_time) * 1000),
                warnings=warnings,
            )

        except Exception as e:
            error_msg = str(e)
            error_type = "UNKNOWN"
            if "Syntax error" in error_msg:
                error_type = "SYNTAX"
            elif "not found" in error_msg.lower():
                error_type = "NOT_FOUND"
            elif "permission" in error_msg.lower():
                error_type = "PERMISSION"
            elif "timeout" in error_msg.lower() or "deadline" in error_msg.lower():
                error_type = "TIMEOUT"

            # For infrastructure errors, fall back to mock
            if error_type == "UNKNOWN":
                return self._mock_execute(sql, max_rows)

            return QueryResult(
                columns=[], rows=[], total_rows=0, truncated=False,
                bytes_processed=0, estimated_cost_usd=0.0,
                execution_time_ms=int((time.time() - start_time) * 1000),
                warnings=[], error=error_msg, error_type=error_type,
            )

    @staticmethod
    def _serialize_value(value: Any) -> Any:
        """Serialize BigQuery row values to JSON-safe types."""
        if value is None:
            return None
        if isinstance(value, (int, float, str, bool)):
            return value
        # datetime, date, bytes, Decimal, etc.
        return str(value)

    def _mock_execute(self, sql: str, max_rows: int) -> QueryResult:
        """Generate mock query results when BigQuery is not available."""
        import re
        import random
        start_time = time.time()

        sql_upper = sql.upper()

        # Basic validation
        if "SELECT" not in sql_upper:
            return QueryResult(
                columns=[], rows=[], total_rows=0, truncated=False,
                bytes_processed=0, estimated_cost_usd=0.0,
                execution_time_ms=int((time.time() - start_time) * 1000),
                warnings=[], error="Missing SELECT keyword", error_type="SYNTAX",
            )

        # Extract column names from SELECT clause
        select_match = re.search(r'SELECT\s+(.*?)\s+FROM', sql, re.IGNORECASE | re.DOTALL)
        if not select_match:
            columns = [{"name": "result", "type": "STRING"}]
            rows = [["sample_value"]]
        else:
            col_str = select_match.group(1)
            col_parts = [c.strip() for c in col_str.split(',')]
            columns = []
            for part in col_parts:
                # Handle aliases: "expr AS alias" or just "col"
                alias_match = re.search(r'\bAS\s+(\w+)\s*$', part, re.IGNORECASE)
                if alias_match:
                    name = alias_match.group(1)
                elif part.strip() == '*':
                    name = '*'
                else:
                    # Last word is the column name
                    words = part.strip().split('.')
                    name = words[-1].strip().rstrip(')')
                    name = re.sub(r'[^a-zA-Z0-9_]', '', name) or 'col'

                # Infer type from aggregation functions
                part_upper = part.upper()
                if any(fn in part_upper for fn in ['COUNT', 'SUM', 'AVG']):
                    col_type = "INT64" if 'COUNT' in part_upper else "FLOAT64"
                elif 'DATE' in name.upper() or 'CREATED' in name.upper():
                    col_type = "DATE"
                else:
                    col_type = "STRING"

                columns.append({"name": name, "type": col_type})

            # Handle SELECT *
            if len(columns) == 1 and columns[0]["name"] == '*':
                columns = [
                    {"name": "id", "type": "INT64"},
                    {"name": "name", "type": "STRING"},
                    {"name": "value", "type": "FLOAT64"},
                    {"name": "created_at", "type": "TIMESTAMP"},
                ]

            # Generate mock rows
            num_rows = min(random.randint(3, 25), max_rows)
            sample_values = {
                "STRING": ["Enterprise", "SMB", "Mid-Market", "Startup", "Growth",
                          "Premium", "Basic", "Pro", "Team", "Individual"],
                "INT64": list(range(1, 1000)),
                "FLOAT64": [round(random.uniform(10, 10000), 2) for _ in range(20)],
                "DATE": ["2026-01-15", "2026-02-01", "2026-03-10", "2025-12-01"],
                "TIMESTAMP": ["2026-03-31T10:00:00Z", "2026-03-30T15:30:00Z"],
            }
            rows = []
            for i in range(num_rows):
                row = []
                for col in columns:
                    pool = sample_values.get(col["type"], sample_values["STRING"])
                    row.append(random.choice(pool))
                rows.append(row)

        warnings = ["Note: BigQuery not available — using mock results"]
        if "WHERE" not in sql_upper:
            warnings.append("No WHERE clause — full table scan")

        return QueryResult(
            columns=columns,
            rows=rows,
            total_rows=len(rows),
            truncated=False,
            bytes_processed=50_000_000,
            estimated_cost_usd=0.00025,
            execution_time_ms=int((time.time() - start_time) * 1000) + random.randint(100, 500),
            warnings=warnings,
            is_mock=True,
        )

    def _parse_execution_plan(self, query_job) -> List[ExecutionStage]:
        """
        Parse execution plan from query job.

        BigQuery provides detailed query plan in job statistics.
        """
        stages = []

        try:
            # Check if query plan is available
            if not hasattr(query_job, 'query_plan') or not query_job.query_plan:
                return stages

            for i, stage in enumerate(query_job.query_plan):
                operation = StageOperation.COMPUTE
                name = stage.name if hasattr(stage, 'name') else f"Stage {i}"

                # Determine operation type from stage name
                name_lower = name.lower()
                if "read" in name_lower or "scan" in name_lower:
                    operation = StageOperation.READ
                elif "filter" in name_lower:
                    operation = StageOperation.FILTER
                elif "join" in name_lower:
                    operation = StageOperation.JOIN
                elif "aggregate" in name_lower or "group" in name_lower:
                    operation = StageOperation.AGGREGATE
                elif "sort" in name_lower or "order" in name_lower:
                    operation = StageOperation.SORT
                elif "write" in name_lower:
                    operation = StageOperation.WRITE

                stages.append(ExecutionStage(
                    stage_id=i,
                    operation=operation,
                    name=name,
                    records_read=getattr(stage, 'records_read', 0) or 0,
                    records_written=getattr(stage, 'records_written', 0) or 0,
                    shuffle_output_bytes=getattr(stage, 'shuffle_output_bytes', 0) or 0,
                    compute_ms_avg=getattr(stage, 'compute_ms_avg', 0) or 0,
                    wait_ms_avg=getattr(stage, 'wait_ms_avg', 0) or 0,
                    read_ms_avg=getattr(stage, 'read_ms_avg', 0) or 0,
                    write_ms_avg=getattr(stage, 'write_ms_avg', 0) or 0,
                    input_stages=[],  # Would need to parse from stage structure
                    steps=[]  # Would need to parse individual steps
                ))

        except Exception as e:
            print(f"Warning: Failed to parse execution plan: {e}")

        return stages

    def _analyze_query_for_warnings(self, sql: str, bytes_processed: int) -> List[str]:
        """
        Analyze query for potential issues and generate warnings.
        """
        warnings = []
        sql_upper = sql.upper()

        # Check for SELECT *
        if "SELECT *" in sql_upper or "SELECT\\n*" in sql_upper:
            warnings.append("SELECT * may return more columns than needed, increasing data transfer")

        # Check for missing LIMIT
        if "LIMIT" not in sql_upper:
            warnings.append("No LIMIT clause - query may return many rows")

        # Check for expensive operations
        if "CROSS JOIN" in sql_upper:
            warnings.append("CROSS JOIN can be very expensive and may cause large data explosion")

        # Check for multiple joins
        join_count = sql_upper.count("JOIN")
        if join_count > 3:
            warnings.append(f"Query has {join_count} joins - consider simplifying or using subqueries")

        # Check for large data scan
        if bytes_processed > 1e9:  # > 1 GB
            gb = bytes_processed / 1e9
            warnings.append(f"Query will scan {gb:.2f} GB of data - consider adding filters")

        # Check for partition filter
        if "WHERE" not in sql_upper:
            warnings.append("No WHERE clause - full table scan will occur")

        # Check for potential regex on large columns
        if "REGEXP" in sql_upper or "LIKE '%'" in sql_upper:
            warnings.append("Pattern matching operations can be expensive on large datasets")

        return warnings

    def _mock_dry_run(self, sql: str) -> DryRunResult:
        """
        Generate mock dry-run result when BigQuery is not available.
        """
        start_time = time.time()
        sql_upper = sql.upper()

        # Basic syntax validation
        errors = []
        if "SELECT" not in sql_upper:
            errors.append("Missing SELECT keyword")
        if "FROM" not in sql_upper:
            errors.append("Missing FROM keyword")
        if sql.count("'") % 2 != 0:
            errors.append("Unclosed single quote")
        if sql.count('"') % 2 != 0:
            errors.append("Unclosed double quote")
        if sql.count("(") != sql.count(")"):
            errors.append("Mismatched parentheses")

        valid = len(errors) == 0

        # Estimate bytes based on SQL structure
        estimated_bytes = 100_000_000  # 100 MB base
        if "JOIN" in sql_upper:
            estimated_bytes *= 2
        if "WHERE" in sql_upper:
            estimated_bytes //= 3
        if "LIMIT" in sql_upper:
            estimated_bytes //= 10

        estimated_cost = (estimated_bytes / 1e12) * 5.0

        # Generate mock execution stages
        stages = []
        stage_num = 0

        if "FROM" in sql_upper:
            stages.append(ExecutionStage(
                stage_id=stage_num,
                operation=StageOperation.READ,
                name="Table Scan",
                records_read=10000000
            ))
            stage_num += 1

        if "WHERE" in sql_upper:
            stages.append(ExecutionStage(
                stage_id=stage_num,
                operation=StageOperation.FILTER,
                name="Filter Rows",
                records_read=10000000,
                records_written=3000000
            ))
            stage_num += 1

        if "JOIN" in sql_upper:
            stages.append(ExecutionStage(
                stage_id=stage_num,
                operation=StageOperation.JOIN,
                name="Hash Join",
                records_read=3000000,
                records_written=3000000
            ))
            stage_num += 1

        if "GROUP BY" in sql_upper:
            stages.append(ExecutionStage(
                stage_id=stage_num,
                operation=StageOperation.AGGREGATE,
                name="Aggregate",
                records_read=3000000,
                records_written=100000
            ))
            stage_num += 1

        if "ORDER BY" in sql_upper:
            stages.append(ExecutionStage(
                stage_id=stage_num,
                operation=StageOperation.SORT,
                name="Sort",
                records_read=100000,
                records_written=100000
            ))

        # Generate warnings
        warnings = self._analyze_query_for_warnings(sql, estimated_bytes) if valid else []

        return DryRunResult(
            valid=valid,
            estimated_bytes_processed=estimated_bytes,
            estimated_bytes_billed=estimated_bytes,
            estimated_cost_usd=round(estimated_cost, 6),
            tables_referenced=["project.analytics.fct_orders"],  # Mock
            total_partitions_processed=None,
            execution_stages=stages,
            errors=errors,
            warnings=warnings,
            time_ms=int((time.time() - start_time) * 1000),
            is_mock=True
        )


# Singleton instance
_bigquery_client: Optional[BigQueryClient] = None


def get_bigquery_client() -> BigQueryClient:
    """Get or create BigQuery client singleton."""
    global _bigquery_client
    if _bigquery_client is None:
        _bigquery_client = BigQueryClient()
    return _bigquery_client


async def initialize_bigquery() -> bool:
    """Initialize the BigQuery client."""
    client = get_bigquery_client()
    return await client.initialize()
