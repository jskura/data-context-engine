"""
Query Log Reader for BigQuery INFORMATION_SCHEMA.

This module reads query logs from BigQuery's INFORMATION_SCHEMA views
to extract usage statistics. It handles different permission levels
gracefully and supports configurable time windows and filtering.
"""

from typing import Iterator, Optional, Dict, Any, List
import logging
import random

from .models import UsageExtractionConfig, PermissionTier

logger = logging.getLogger(__name__)


class QueryLogReader:
    """
    Reads query logs from BigQuery INFORMATION_SCHEMA.

    Supports multiple permission tiers and gracefully degrades
    functionality based on available access.
    """

    # Full access query (JOBS_BY_PROJECT with query text and user info)
    JOBS_FULL_QUERY = """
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
        AND statement_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'MERGE', 'CREATE_TABLE_AS_SELECT')
        {user_filter}
        {dataset_filter}
    ORDER BY
        creation_time DESC
    LIMIT {limit}
    """

    # Standard access query (JOBS_BY_PROJECT without user email)
    JOBS_STANDARD_QUERY = """
    SELECT
        job_id,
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
        AND statement_type IN ('SELECT', 'INSERT', 'UPDATE', 'DELETE', 'MERGE', 'CREATE_TABLE_AS_SELECT')
        {dataset_filter}
    ORDER BY
        creation_time DESC
    LIMIT {limit}
    """

    # Basic access query (JOBS_TIMELINE - table names only, no query text)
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

    # Quick summary query for table access counts
    TABLE_ACCESS_SUMMARY_QUERY = """
    SELECT
        CONCAT(ref.project_id, '.', ref.dataset_id, '.', ref.table_id) as table_fqn,
        COUNT(*) as access_count
    FROM
        `{project_id}.region-{region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`,
        UNNEST(referenced_tables) as ref
    WHERE
        creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {window_days} DAY)
        AND state = 'DONE'
        {dataset_filter}
    GROUP BY
        table_fqn
    HAVING
        access_count >= {min_query_count}
    ORDER BY
        access_count DESC
    """

    def __init__(
        self,
        project_id: str,
        regions: Optional[List[str]] = None,
        region: str = "us",
        config: Optional[UsageExtractionConfig] = None
    ):
        """
        Initialize the query log reader.

        Args:
            project_id: BigQuery project ID
            regions: List of BigQuery regions to read from
            region: Single BigQuery region (backward compat, default: "us")
            config: Extraction configuration
        """
        self.project_id = project_id
        self.regions = regions if regions else [region]
        self.region = self.regions[0]  # backward compat
        self.config = config or UsageExtractionConfig()
        self._client = None
        self._permission_tier: Optional[PermissionTier] = None

    @property
    def client(self):
        """Lazy-load BigQuery client."""
        if self._client is None:
            try:
                from google.cloud import bigquery
                self._client = bigquery.Client(project=self.project_id)
            except ImportError:
                raise ImportError(
                    "google-cloud-bigquery is required for BigQuery usage extraction. "
                    "Install with: pip install google-cloud-bigquery"
                )
        return self._client

    def detect_permission_tier(self) -> PermissionTier:
        """
        Detect what level of access we have to query logs.

        Tests permissions from most to least privileged and returns
        the highest tier that succeeds.

        Returns:
            PermissionTier: Detected permission level
        """
        if self._permission_tier is not None:
            return self._permission_tier

        # Try advanced access first (JOBS_BY_PROJECT with user_email)
        try:
            test_query = f"""
            SELECT query, user_email
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = PermissionTier.ADVANCED
            logger.info(f"Detected permission tier: ADVANCED")
            return self._permission_tier
        except Exception as e:
            logger.debug(f"No advanced access: {e}")

        # Try standard access (JOBS_BY_PROJECT without user_email)
        try:
            test_query = f"""
            SELECT query
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = PermissionTier.STANDARD
            logger.info(f"Detected permission tier: STANDARD")
            return self._permission_tier
        except Exception as e:
            logger.debug(f"No standard access: {e}")

        # Try basic access (JOBS_TIMELINE_BY_PROJECT)
        try:
            test_query = f"""
            SELECT job_id
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`
            LIMIT 1
            """
            list(self.client.query(test_query).result())
            self._permission_tier = PermissionTier.BASIC
            logger.info(f"Detected permission tier: BASIC")
            return self._permission_tier
        except Exception as e:
            logger.warning(f"No basic access: {e}")
            self._permission_tier = PermissionTier.NONE
            return self._permission_tier

    def _build_user_filter(self) -> str:
        """Build SQL filter clause for user types."""
        filters = []

        if not self.config.include_service_accounts:
            # Exclude service accounts by common patterns
            filters.append(
                "AND user_email NOT LIKE '%-compute@developer.gserviceaccount.com'"
            )
            filters.append(
                "AND user_email NOT LIKE '%@%.iam.gserviceaccount.com'"
            )

        return " ".join(filters)

    def _build_dataset_filter(self) -> str:
        """Build SQL filter clause for datasets."""
        filters = []

        # Exclude datasets
        for pattern in self.config.exclude_datasets:
            # Convert wildcard to SQL LIKE pattern
            sql_pattern = pattern.replace("*", "%")
            filters.append(
                f"AND NOT EXISTS (SELECT 1 FROM UNNEST(referenced_tables) ref "
                f"WHERE ref.dataset_id LIKE '{sql_pattern}')"
            )

        # Include datasets (if specified)
        if self.config.include_datasets:
            include_patterns = []
            for ds in self.config.include_datasets:
                sql_pattern = ds.replace("*", "%")
                include_patterns.append(f"ref.dataset_id LIKE '{sql_pattern}'")

            if include_patterns:
                filters.append(
                    f"AND EXISTS (SELECT 1 FROM UNNEST(referenced_tables) ref "
                    f"WHERE {' OR '.join(include_patterns)})"
                )

        return " ".join(filters)

    def read_query_logs(self) -> Iterator[Dict[str, Any]]:
        """
        Read query logs from all configured regions.

        Iterates over each region in self.regions and yields log entries.

        Yields:
            Dict containing query log entry fields
        """
        for region in self.regions:
            logger.info(f"Reading query logs from region: {region}")
            yield from self._read_region_logs(region)

    def _read_region_logs(self, region: str) -> Iterator[Dict[str, Any]]:
        """
        Read query logs from a single region based on detected permission tier.

        Args:
            region: BigQuery region to read from

        Yields:
            Dict containing query log entry fields
        """
        tier = self.detect_permission_tier()

        if tier == PermissionTier.NONE:
            logger.error("No permission to read query logs")
            return

        # Select appropriate query based on tier
        if tier == PermissionTier.ADVANCED:
            query_template = self.JOBS_FULL_QUERY
            user_filter = self._build_user_filter()
        elif tier == PermissionTier.STANDARD:
            query_template = self.JOBS_STANDARD_QUERY
            user_filter = ""
        else:
            query_template = self.JOBS_BASIC_QUERY
            user_filter = ""

        dataset_filter = self._build_dataset_filter()

        query = query_template.format(
            project_id=self.project_id,
            region=region,
            window_days=self.config.window_days,
            user_filter=user_filter,
            dataset_filter=dataset_filter,
            limit=self.config.max_queries
        )

        logger.info(
            f"Reading query logs with {tier.value} permission tier "
            f"(region: {region}, window: {self.config.window_days} days, max: {self.config.max_queries})"
        )

        # Execute query with streaming
        query_job = self.client.query(query)
        processed_count = 0

        for row in query_job.result():
            # Apply sampling
            if self.config.sample_rate < 1.0:
                if random.random() > self.config.sample_rate:
                    continue

            processed_count += 1

            # Convert row to dict
            entry = dict(row)

            # Log progress periodically
            if processed_count % 50000 == 0:
                logger.info(f"Read {processed_count} query log entries from {region}...")

            yield entry

        logger.info(f"Finished reading {processed_count} query log entries from {region}")

    def get_table_access_summary(self) -> Dict[str, int]:
        """
        Get quick summary of table access counts.

        This is an optimized query for getting table-level counts
        without processing individual query logs.

        Returns:
            Dict mapping table FQN to access count
        """
        dataset_filter = self._build_dataset_filter()

        query = self.TABLE_ACCESS_SUMMARY_QUERY.format(
            project_id=self.project_id,
            region=self.region,
            window_days=self.config.window_days,
            min_query_count=self.config.min_query_count,
            dataset_filter=dataset_filter
        )

        result = {}
        for row in self.client.query(query).result():
            result[row.table_fqn] = row.access_count

        logger.info(f"Found {len(result)} tables with >= {self.config.min_query_count} queries")
        return result

    def get_co_queried_tables(
        self,
        table_fqn: str,
        min_count: int = 10,
        limit: int = 50
    ) -> List[Dict[str, Any]]:
        """
        Find tables frequently queried together with a specific table.

        Args:
            table_fqn: Fully qualified table name
            min_count: Minimum co-occurrence count
            limit: Maximum results to return

        Returns:
            List of co-occurrence records
        """
        parts = table_fqn.split(".")
        if len(parts) != 3:
            raise ValueError(f"Invalid table FQN: {table_fqn}")

        project_id, dataset_id, table_id = parts

        query = f"""
        WITH table_queries AS (
            SELECT DISTINCT job_id
            FROM `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT`,
            UNNEST(referenced_tables) as ref
            WHERE ref.project_id = '{project_id}'
            AND ref.dataset_id = '{dataset_id}'
            AND ref.table_id = '{table_id}'
            AND creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {self.config.window_days} DAY)
        )
        SELECT
            CONCAT(ref.project_id, '.', ref.dataset_id, '.', ref.table_id) as co_table_fqn,
            COUNT(*) as co_occurrence_count
        FROM
            `{self.project_id}.region-{self.region}.INFORMATION_SCHEMA.JOBS_TIMELINE_BY_PROJECT` j,
            UNNEST(referenced_tables) as ref
        WHERE
            j.job_id IN (SELECT job_id FROM table_queries)
            AND CONCAT(ref.project_id, '.', ref.dataset_id, '.', ref.table_id) != '{table_fqn}'
        GROUP BY
            co_table_fqn
        HAVING
            co_occurrence_count >= {min_count}
        ORDER BY
            co_occurrence_count DESC
        LIMIT {limit}
        """

        results = []
        for row in self.client.query(query).result():
            results.append({
                "table_fqn": table_fqn,
                "co_table_fqn": row.co_table_fqn,
                "co_occurrence_count": row.co_occurrence_count
            })

        return results


class MockQueryLogReader(QueryLogReader):
    """
    Mock query log reader for testing and demo purposes.

    Generates synthetic query logs without requiring BigQuery access.
    """

    def __init__(
        self,
        project_id: str = "demo-project",
        regions: Optional[List[str]] = None,
        region: str = "us",
        config: Optional[UsageExtractionConfig] = None,
        mock_data: Optional[List[Dict[str, Any]]] = None
    ):
        super().__init__(project_id, regions=regions, region=region, config=config)
        self._mock_data = mock_data or []
        self._permission_tier = PermissionTier.ADVANCED

    def detect_permission_tier(self) -> PermissionTier:
        """Always return ADVANCED for mock reader."""
        return PermissionTier.ADVANCED

    def set_mock_data(self, data: List[Dict[str, Any]]) -> None:
        """Set mock query log data."""
        self._mock_data = data

    def read_query_logs(self) -> Iterator[Dict[str, Any]]:
        """Yield mock query log entries."""
        for entry in self._mock_data:
            yield entry

    def get_table_access_summary(self) -> Dict[str, int]:
        """Generate summary from mock data."""
        counts: Dict[str, int] = {}
        for entry in self._mock_data:
            for ref in entry.get("referenced_tables", []):
                fqn = f"{ref['project_id']}.{ref['dataset_id']}.{ref['table_id']}"
                counts[fqn] = counts.get(fqn, 0) + 1
        return counts
