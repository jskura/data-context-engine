"""
Query Log Collector for relationship discovery.

Collects usage events from query logs (BigQuery INFORMATION_SCHEMA.JOBS
or stored query history).
"""

from typing import Dict, Any, List, Optional, AsyncIterator, TYPE_CHECKING
from datetime import datetime, timedelta
import logging
import re

from .base import DataCollector
from ..models import UsageEvent

if TYPE_CHECKING:
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

logger = logging.getLogger(__name__)


class QueryLogCollector(DataCollector):
    """
    Collect query events from query logs.

    Supports multiple sources:
    - BigQuery INFORMATION_SCHEMA.JOBS (if BigQuery client provided)
    - Neo4j stored query history

    Example:
        ```python
        collector = QueryLogCollector(storage=neo4j_adapter)

        # Collect query events
        async for event in collector.collect(
            start_time=datetime.utcnow() - timedelta(days=30)
        ):
            print(f"Query touched: {event.entity_ids}")
        ```
    """

    # Regex patterns for extracting table references from SQL
    TABLE_PATTERN = re.compile(
        r'(?:FROM|JOIN|INTO|UPDATE|TABLE)\s+`?([a-zA-Z0-9_-]+\.?[a-zA-Z0-9_-]+\.?[a-zA-Z0-9_-]+)`?',
        re.IGNORECASE
    )

    def __init__(
        self,
        storage: "Neo4jAdapter",
        bigquery_client: Optional[Any] = None,
    ):
        """
        Initialize query log collector.

        Args:
            storage: Neo4j storage adapter
            bigquery_client: Optional BigQuery client for INFORMATION_SCHEMA
        """
        self.storage = storage
        self.bigquery_client = bigquery_client

    @property
    def name(self) -> str:
        """Return collector name."""
        return "query_log_collector"

    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> AsyncIterator[UsageEvent]:
        """
        Collect query events from available sources.

        Args:
            start_time: Collect events after this time
            end_time: Collect events before this time
            entity_filter: Only collect for these entity IDs

        Yields:
            UsageEvent instances
        """
        # Set defaults
        if end_time is None:
            end_time = datetime.utcnow()
        if start_time is None:
            start_time = end_time - timedelta(days=30)

        # Try BigQuery if client available
        if self.bigquery_client:
            async for event in self._collect_from_bigquery(start_time, end_time, entity_filter):
                yield event

        # Also collect from graph stored history
        async for event in self._collect_from_graph(start_time, end_time, entity_filter):
            yield event

    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Query log collector doesn't collect entity data.

        Returns:
            Empty dictionary
        """
        return {}

    async def _collect_from_bigquery(
        self,
        start_time: datetime,
        end_time: datetime,
        entity_filter: Optional[List[str]],
    ) -> AsyncIterator[UsageEvent]:
        """
        Collect from BigQuery INFORMATION_SCHEMA.JOBS.

        Note: This is a placeholder - actual implementation would need
        proper BigQuery client integration.
        """
        # Placeholder - would query INFORMATION_SCHEMA.JOBS
        logger.info("BigQuery INFORMATION_SCHEMA collection not yet implemented")
        return
        yield  # Make this a generator

    async def _collect_from_graph(
        self,
        start_time: datetime,
        end_time: datetime,
        entity_filter: Optional[List[str]],
    ) -> AsyncIterator[UsageEvent]:
        """
        Collect from stored query history in the graph.

        Args:
            start_time: Collect events after this time
            end_time: Collect events before this time
            entity_filter: Only collect for these entity IDs

        Yields:
            UsageEvent instances
        """
        # Query for stored query logs
        query = """
        MATCH (q:QueryLog)
        WHERE q.timestamp >= $start_time
          AND q.timestamp < $end_time
        RETURN
            q.query_id as query_id,
            q.timestamp as timestamp,
            q.user_id as user_id,
            q.query_text as query_text,
            q.referenced_tables as referenced_tables
        ORDER BY q.timestamp DESC
        LIMIT 10000
        """

        try:
            results = self.storage.execute_query(query, {
                "start_time": start_time.isoformat(),
                "end_time": end_time.isoformat(),
            })
        except Exception as e:
            logger.warning(f"Error collecting from graph: {e}")
            return

        for record in results:
            # Get referenced tables
            tables = record.get("referenced_tables", [])
            if isinstance(tables, str):
                # Try to parse from query text
                query_text = record.get("query_text", "")
                tables = self._extract_tables_from_sql(query_text)

            # Convert table names to entity IDs
            entity_ids = [self._table_to_entity_id(t) for t in tables if t]

            # Apply entity filter
            if entity_filter:
                entity_ids = [eid for eid in entity_ids if eid in entity_filter]

            if not entity_ids:
                continue

            # Parse timestamp
            timestamp = record.get("timestamp")
            if isinstance(timestamp, str):
                timestamp = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))

            yield UsageEvent(
                event_id=record.get("query_id", f"query_{hash(str(record))}"),
                event_type="query",
                timestamp=timestamp or datetime.utcnow(),
                entity_ids=entity_ids,
                user_id=record.get("user_id"),
                metadata={
                    "query_text": record.get("query_text", "")[:500],  # Truncate long queries
                }
            )

    def _extract_tables_from_sql(self, sql: str) -> List[str]:
        """
        Extract table references from SQL query.

        Args:
            sql: SQL query text

        Returns:
            List of table names found
        """
        if not sql:
            return []

        matches = self.TABLE_PATTERN.findall(sql)
        return list(set(matches))

    def _table_to_entity_id(self, table_name: str) -> str:
        """
        Convert a table name to entity ID format.

        Args:
            table_name: Table name (possibly fully qualified)

        Returns:
            Entity ID in canonical format
        """
        # Clean up the name
        table_name = table_name.strip('`"')

        # If already looks like an entity ID, return as-is
        if ":" in table_name:
            return table_name

        # Otherwise, prefix with bigquery:
        return f"bigquery:{table_name}"


class MockQueryLogCollector(DataCollector):
    """
    Mock query log collector for testing.

    Allows pre-populating query events for testing discovery strategies.

    Example:
        ```python
        collector = MockQueryLogCollector()
        collector.add_query_event(
            query_id="q1",
            tables=["table:orders", "table:customers"],
            user_id="user@example.com"
        )

        async for event in collector.collect():
            print(f"Mock event: {event.entity_ids}")
        ```
    """

    def __init__(self):
        """Initialize mock collector."""
        self._events: List[UsageEvent] = []

    @property
    def name(self) -> str:
        """Return collector name."""
        return "mock_query_log_collector"

    def add_query_event(
        self,
        query_id: str,
        tables: List[str],
        user_id: Optional[str] = None,
        timestamp: Optional[datetime] = None,
        query_text: Optional[str] = None,
    ) -> None:
        """
        Add a mock query event.

        Args:
            query_id: Unique query identifier
            tables: List of table entity IDs
            user_id: Optional user identifier
            timestamp: Event timestamp (defaults to now)
            query_text: Optional SQL text
        """
        self._events.append(UsageEvent(
            event_id=query_id,
            event_type="query",
            timestamp=timestamp or datetime.utcnow(),
            entity_ids=tables,
            user_id=user_id,
            metadata={"query_text": query_text or ""},
        ))

    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> AsyncIterator[UsageEvent]:
        """
        Yield stored mock events.

        Args:
            start_time: Filter events after this time
            end_time: Filter events before this time
            entity_filter: Filter to these entity IDs

        Yields:
            UsageEvent instances
        """
        for event in self._events:
            # Apply time filter
            if start_time and event.timestamp < start_time:
                continue
            if end_time and event.timestamp >= end_time:
                continue

            # Apply entity filter
            if entity_filter:
                filtered_ids = [eid for eid in event.entity_ids if eid in entity_filter]
                if not filtered_ids:
                    continue

            yield event

    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Mock collector doesn't collect entity data.

        Returns:
            Empty dictionary
        """
        return {}
