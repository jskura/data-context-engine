"""
BigQuery Usage Ingester.

Queries INFORMATION_SCHEMA.JOBS to extract table co-occurrence
patterns from query execution history.
"""

from datetime import datetime
from typing import Iterator, Optional

from ..discovery.models import UsageEvent
from ..utils.logging import get_logger

logger = get_logger(__name__)


# SQL query template for BigQuery INFORMATION_SCHEMA.JOBS
USAGE_QUERY = """
SELECT
    job_id,
    creation_time,
    user_email,
    referenced_tables,
    total_bytes_processed,
    total_slot_ms,
    statement_type
FROM `region-{location}`.INFORMATION_SCHEMA.JOBS
WHERE creation_time > TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {lookback_days} DAY)
  AND statement_type IN ('SELECT', 'INSERT', 'MERGE', 'CREATE_TABLE_AS_SELECT')
  AND state = 'DONE'
  AND error_result IS NULL
  AND ARRAY_LENGTH(referenced_tables) >= 2
ORDER BY creation_time DESC
"""


class BigQueryUsageIngester:
    """
    Ingests usage events from BigQuery INFORMATION_SCHEMA.JOBS.

    Queries for completed jobs that reference 2+ tables and converts
    them into UsageEvent objects for co-occurrence analysis.
    """

    def __init__(
        self,
        project_id: str,
        location: str = "us",
        lookback_days: int = 90,
        client=None,
    ):
        self._project_id = project_id
        self._location = location
        self._lookback_days = lookback_days
        self._client = client

    def _get_client(self):
        """Get or create BigQuery client."""
        if self._client is None:
            from google.cloud import bigquery
            self._client = bigquery.Client(project=self._project_id)
        return self._client

    def _build_query(self) -> str:
        """Build the INFORMATION_SCHEMA.JOBS query."""
        return USAGE_QUERY.format(
            location=self._location,
            lookback_days=self._lookback_days,
        )

    def ingest(self) -> Iterator[UsageEvent]:
        """
        Query BigQuery INFORMATION_SCHEMA.JOBS and yield UsageEvent objects.

        Each row with referenced_tables containing 2+ tables becomes
        a UsageEvent with entity_ids in canonical format.

        Yields:
            UsageEvent for each qualifying job
        """
        client = self._get_client()
        query = self._build_query()

        logger.info(
            f"Querying INFORMATION_SCHEMA.JOBS "
            f"(project={self._project_id}, location={self._location}, "
            f"lookback_days={self._lookback_days})",
        )

        query_job = client.query(query)
        event_count = 0

        for row in query_job:
            referenced_tables = row.get("referenced_tables", [])
            if not referenced_tables or len(referenced_tables) < 2:
                continue

            # Convert BigQuery struct to canonical entity IDs
            entity_ids = []
            for table_ref in referenced_tables:
                project = table_ref.get("project_id", "")
                dataset = table_ref.get("dataset_id", "")
                table = table_ref.get("table_id", "")
                if project and dataset and table:
                    entity_ids.append(f"bigquery:{project}.{dataset}.{table}")

            if len(entity_ids) < 2:
                continue

            creation_time = row.get("creation_time")
            if isinstance(creation_time, str):
                creation_time = datetime.fromisoformat(creation_time)
            elif creation_time is None:
                creation_time = datetime.utcnow()

            event = UsageEvent(
                event_id=row.get("job_id", f"job_{event_count}"),
                event_type="query",
                timestamp=creation_time,
                entity_ids=entity_ids,
                user_id=row.get("user_email"),
                metadata={
                    "statement_type": row.get("statement_type", ""),
                    "total_bytes_processed": row.get("total_bytes_processed"),
                    "total_slot_ms": row.get("total_slot_ms"),
                },
            )

            event_count += 1
            yield event

        logger.info(f"Ingested {event_count} usage events from BigQuery")
