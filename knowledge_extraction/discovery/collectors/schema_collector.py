"""
Schema Collector for relationship discovery.

Collects entity data including schema information from the graph database.
"""

from typing import Dict, Any, List, Optional, AsyncIterator, TYPE_CHECKING
from datetime import datetime
import logging

from .base import DataCollector
from ..models import UsageEvent

if TYPE_CHECKING:
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

logger = logging.getLogger(__name__)


class SchemaCollector(DataCollector):
    """
    Collect schema information from existing graph entities.

    This collector gathers entity data including column information
    from the Neo4j graph, which is needed for structural similarity
    and other discovery strategies.

    Example:
        ```python
        collector = SchemaCollector(storage=neo4j_adapter)

        # Collect entity data
        entity_data = await collector.collect_entity_data(
            entity_types=["table", "view", "dbt_model"]
        )

        # Now use for discovery
        for eid, data in entity_data.items():
            print(f"{eid}: {len(data.get('columns', []))} columns")
        ```
    """

    def __init__(self, storage: "Neo4jAdapter"):
        """
        Initialize schema collector.

        Args:
            storage: Neo4j storage adapter for database queries
        """
        self.storage = storage

    @property
    def name(self) -> str:
        """Return collector name."""
        return "schema_collector"

    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> AsyncIterator[UsageEvent]:
        """
        Collect usage events.

        The schema collector doesn't collect usage events directly.
        This is a no-op that yields nothing.

        Args:
            start_time: Not used
            end_time: Not used
            entity_filter: Not used

        Yields:
            Nothing - schema collector doesn't collect usage events
        """
        # Schema collector doesn't collect usage events
        return
        yield  # Make this a generator

    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Collect entity data with schema information from the graph.

        Queries the Neo4j graph to get entities with their columns
        and other properties needed for discovery.

        Args:
            entity_types: Entity types to collect (None = default types)

        Returns:
            Dictionary mapping canonical_id to entity properties
        """
        # Default entity types if not specified
        if entity_types is None:
            entity_types = ["table", "view", "dbt_model", "dataform_table"]

        logger.info(f"Collecting entity data for types: {entity_types}")

        # Build query to get entities with their columns
        # Note: Uses the storage adapter's execute_query method
        query = """
        MATCH (e:Entity)
        WHERE e.entity_type IN $entity_types
        OPTIONAL MATCH (e)-[:HAS_COLUMN]->(c:Entity)
        WITH e, collect({name: c.name, data_type: c.data_type}) as columns
        RETURN
            coalesce(e.canonical_id, e.id) as canonical_id,
            e.name as name,
            e.entity_type as entity_type,
            e.source_system as source_system,
            e.project_id as project_id,
            e.dataset_id as dataset_id,
            columns,
            e as full_node
        """

        try:
            results = self.storage.execute_query(query, {"entity_types": entity_types})
        except Exception as e:
            logger.error(f"Error collecting entity data: {e}")
            return {}

        # Process results into entity_data dictionary
        entity_data: Dict[str, Dict[str, Any]] = {}

        for record in results:
            canonical_id = record.get("canonical_id")
            if not canonical_id:
                continue

            # Extract columns
            columns = record.get("columns", [])
            # Filter out None columns (from entities without HAS_COLUMN relationships)
            columns = [c for c in columns if c.get("name")]

            # If no columns from relationships, try to get from properties
            if not columns:
                full_node = record.get("full_node", {})
                if isinstance(full_node, dict):
                    prop_columns = full_node.get("columns") or full_node.get("properties", {}).get("columns", [])
                    if prop_columns:
                        if isinstance(prop_columns, str):
                            # Try to parse JSON
                            import json
                            try:
                                prop_columns = json.loads(prop_columns)
                            except (json.JSONDecodeError, TypeError):
                                prop_columns = []
                        columns = prop_columns

            entity_data[canonical_id] = {
                "name": record.get("name", ""),
                "entity_type": record.get("entity_type", "unknown"),
                "source_system": record.get("source_system", "unknown"),
                "project_id": record.get("project_id"),
                "dataset_id": record.get("dataset_id"),
                "columns": columns,
            }

        logger.info(f"Collected {len(entity_data)} entities")
        return entity_data


class InMemorySchemaCollector(DataCollector):
    """
    In-memory schema collector for testing.

    Allows pre-populating entity data without a database connection.

    Example:
        ```python
        collector = InMemorySchemaCollector()
        collector.add_entity("table:users", {
            "name": "users",
            "entity_type": "table",
            "columns": [{"name": "id"}, {"name": "email"}]
        })

        entity_data = await collector.collect_entity_data()
        ```
    """

    def __init__(self):
        """Initialize in-memory collector."""
        self._entity_data: Dict[str, Dict[str, Any]] = {}
        self._usage_events: List[UsageEvent] = []

    @property
    def name(self) -> str:
        """Return collector name."""
        return "in_memory_schema_collector"

    def add_entity(self, entity_id: str, data: Dict[str, Any]) -> None:
        """
        Add an entity to the collector.

        Args:
            entity_id: Entity identifier
            data: Entity properties
        """
        self._entity_data[entity_id] = data

    def add_usage_event(self, event: UsageEvent) -> None:
        """
        Add a usage event to the collector.

        Args:
            event: Usage event to add
        """
        self._usage_events.append(event)

    async def collect(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        entity_filter: Optional[List[str]] = None,
    ) -> AsyncIterator[UsageEvent]:
        """
        Yield stored usage events.

        Args:
            start_time: Filter events after this time
            end_time: Filter events before this time
            entity_filter: Filter to these entity IDs

        Yields:
            UsageEvent instances
        """
        for event in self._usage_events:
            # Apply time filter
            if start_time and event.timestamp < start_time:
                continue
            if end_time and event.timestamp >= end_time:
                continue

            # Apply entity filter
            if entity_filter:
                if not any(eid in entity_filter for eid in event.entity_ids):
                    continue

            yield event

    async def collect_entity_data(
        self,
        entity_types: Optional[List[str]] = None,
    ) -> Dict[str, Dict[str, Any]]:
        """
        Return stored entity data.

        Args:
            entity_types: Filter to these entity types

        Returns:
            Dictionary of entity data
        """
        if entity_types is None:
            return dict(self._entity_data)

        return {
            eid: data for eid, data in self._entity_data.items()
            if data.get("entity_type") in entity_types
        }
