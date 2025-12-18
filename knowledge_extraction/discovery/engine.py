"""
Relationship Discovery Engine.

The main orchestration component that coordinates data collection,
strategy execution, and relationship creation in the graph.
"""

from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional, TYPE_CHECKING
from datetime import datetime, timedelta
import logging
import json
import asyncio

from .config import DiscoveryConfig, DiscoveryScope
from .models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    UsageEvent,
)
from .strategies.base import DiscoveryStrategy
from .collectors.base import DataCollector

if TYPE_CHECKING:
    from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter

logger = logging.getLogger(__name__)


@dataclass
class DiscoveryResult:
    """
    Result of a relationship discovery run.

    Captures statistics and details about the discovery process.

    Attributes:
        relationships_discovered: Total relationships found
        relationships_created: New relationships created
        relationships_updated: Existing relationships updated
        relationships_skipped: Relationships skipped (duplicates, below threshold)
        entities_analyzed: Number of entities processed
        events_processed: Number of usage events processed
        execution_time_ms: Total execution time in milliseconds
        discoveries_by_type: Count per relationship type
        discoveries_by_strategy: Count per strategy
        errors: List of errors encountered
    """

    relationships_discovered: int = 0
    relationships_created: int = 0
    relationships_updated: int = 0
    relationships_skipped: int = 0
    entities_analyzed: int = 0
    events_processed: int = 0
    execution_time_ms: float = 0.0
    discoveries_by_type: Dict[str, int] = field(default_factory=dict)
    discoveries_by_strategy: Dict[str, int] = field(default_factory=dict)
    errors: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "relationships_discovered": self.relationships_discovered,
            "relationships_created": self.relationships_created,
            "relationships_updated": self.relationships_updated,
            "relationships_skipped": self.relationships_skipped,
            "entities_analyzed": self.entities_analyzed,
            "events_processed": self.events_processed,
            "execution_time_ms": self.execution_time_ms,
            "discoveries_by_type": self.discoveries_by_type,
            "discoveries_by_strategy": self.discoveries_by_strategy,
            "error_count": len(self.errors),
        }

    def __repr__(self) -> str:
        """String representation of result."""
        return (
            f"DiscoveryResult(discovered={self.relationships_discovered}, "
            f"created={self.relationships_created}, "
            f"updated={self.relationships_updated}, "
            f"time={self.execution_time_ms:.0f}ms)"
        )


class RelationshipDiscoveryEngine:
    """
    Main engine for relationship discovery.

    Orchestrates the discovery process:
    1. Collect entity data and usage events from collectors
    2. Run discovery strategies on collected data
    3. Deduplicate and filter discovered relationships
    4. Store relationships in the graph with evidence

    Attributes:
        storage: Storage adapter for Neo4j operations
        config: Discovery configuration
        collectors: List of data collectors
        strategies: List of discovery strategies

    Example:
        ```python
        engine = RelationshipDiscoveryEngine(
            storage=neo4j_adapter,
            config=DiscoveryConfig(min_confidence=0.7)
        )

        # Add collectors
        engine.add_collector(SchemaCollector(neo4j_adapter))

        # Add strategies
        engine.add_strategy(StructuralSimilarityStrategy())
        engine.add_strategy(PatternMatchingStrategy())

        # Run discovery
        result = await engine.discover(
            entity_types=["table", "view", "dbt_model"],
            dry_run=False
        )

        print(f"Discovered {result.relationships_discovered} relationships")
        ```
    """

    def __init__(
        self,
        storage: "Neo4jAdapter",
        config: Optional[DiscoveryConfig] = None,
    ):
        """
        Initialize the relationship discovery engine.

        Args:
            storage: Storage adapter for database operations
            config: Discovery configuration (uses defaults if None)
        """
        self.storage = storage
        self.config = config or DiscoveryConfig()
        self.collectors: List[DataCollector] = []
        self.strategies: List[DiscoveryStrategy] = []

    def add_collector(self, collector: DataCollector) -> None:
        """
        Add a data collector to the engine.

        Args:
            collector: Data collector to add
        """
        self.collectors.append(collector)
        logger.info(f"Added collector: {collector.name}")

    def add_strategy(self, strategy: DiscoveryStrategy) -> None:
        """
        Add a discovery strategy to the engine.

        Args:
            strategy: Discovery strategy to add
        """
        self.strategies.append(strategy)
        logger.info(f"Added strategy: {strategy.name}")

    async def discover(
        self,
        entity_types: Optional[List[str]] = None,
        time_window_days: Optional[int] = None,
        dry_run: Optional[bool] = None,
    ) -> DiscoveryResult:
        """
        Run relationship discovery.

        Args:
            entity_types: Entity types to analyze (None = use config)
            time_window_days: Days to look back for usage events (None = use config)
            dry_run: If True, don't create relationships (None = use config)

        Returns:
            DiscoveryResult with statistics
        """
        start_time = datetime.utcnow()
        result = DiscoveryResult()

        # Use config defaults if not specified
        entity_types = entity_types or self.config.entity_types
        time_window_days = time_window_days if time_window_days is not None else self.config.time_window_days
        dry_run = dry_run if dry_run is not None else self.config.dry_run

        try:
            # Step 1: Collect entity data
            logger.info("Step 1: Collecting entity data...")
            entity_data = await self._collect_entity_data(entity_types)
            result.entities_analyzed = len(entity_data)
            logger.info(f"Collected {len(entity_data)} entities")

            if not entity_data:
                logger.warning("No entities found for discovery")
                return result

            # Step 2: Collect usage events
            logger.info("Step 2: Collecting usage events...")
            usage_events = await self._collect_usage_events(time_window_days)
            result.events_processed = len(usage_events)
            logger.info(f"Collected {len(usage_events)} usage events")

            # Step 3: Run discovery strategies
            logger.info("Step 3: Running discovery strategies...")
            discovered = await self._run_strategies(usage_events, entity_data, result)
            logger.info(f"Discovered {len(discovered)} potential relationships")

            # Step 4: Deduplicate and filter
            logger.info("Step 4: Filtering and deduplicating...")
            filtered = self._filter_relationships(discovered, result)
            result.relationships_discovered = len(filtered)
            logger.info(f"After filtering: {len(filtered)} relationships")

            # Step 5: Store relationships
            if not dry_run:
                logger.info("Step 5: Storing relationships...")
                await self._store_relationships(filtered, result)
                logger.info(
                    f"Created {result.relationships_created}, "
                    f"updated {result.relationships_updated}"
                )
            else:
                logger.info("Step 5: Dry run - skipping storage")

        except Exception as e:
            error_msg = f"Discovery error: {str(e)}"
            logger.error(error_msg, exc_info=True)
            result.errors.append(error_msg)

        # Calculate execution time
        end_time = datetime.utcnow()
        result.execution_time_ms = (end_time - start_time).total_seconds() * 1000

        logger.info(
            f"Discovery complete: {result.relationships_discovered} discovered, "
            f"{result.relationships_created} created, "
            f"{result.execution_time_ms:.0f}ms"
        )

        return result

    async def discover_incremental(
        self,
        since: datetime,
        dry_run: bool = False,
    ) -> DiscoveryResult:
        """
        Run incremental discovery for events since last run.

        Args:
            since: Only process events after this time
            dry_run: If True, don't create relationships

        Returns:
            DiscoveryResult with statistics
        """
        # Calculate time window from 'since' to now
        time_window_days = (datetime.utcnow() - since).days + 1

        return await self.discover(
            time_window_days=time_window_days,
            dry_run=dry_run,
        )

    async def _collect_entity_data(
        self,
        entity_types: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        """
        Collect entity data from all collectors.

        Args:
            entity_types: Entity types to collect

        Returns:
            Merged entity data from all collectors
        """
        all_entity_data: Dict[str, Dict[str, Any]] = {}

        for collector in self.collectors:
            try:
                data = await collector.collect_entity_data(entity_types)
                all_entity_data.update(data)
                logger.debug(f"Collector {collector.name}: {len(data)} entities")
            except Exception as e:
                logger.warning(f"Collector {collector.name} failed: {e}")

        return all_entity_data

    async def _collect_usage_events(
        self,
        time_window_days: int,
    ) -> List[UsageEvent]:
        """
        Collect usage events from all collectors.

        Args:
            time_window_days: Days to look back

        Returns:
            List of usage events from all collectors
        """
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=time_window_days)

        all_events: List[UsageEvent] = []

        for collector in self.collectors:
            try:
                async for event in collector.collect(start_time, end_time):
                    all_events.append(event)
            except Exception as e:
                logger.warning(f"Collector {collector.name} events failed: {e}")

        return all_events

    async def _run_strategies(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict[str, Any]],
        result: DiscoveryResult,
    ) -> List[DiscoveredRelationship]:
        """
        Run all discovery strategies.

        Args:
            usage_events: Usage events from collectors
            entity_data: Entity data from collectors
            result: Result object to update with statistics

        Returns:
            List of discovered relationships from all strategies
        """
        all_discovered: List[DiscoveredRelationship] = []

        for strategy in self.strategies:
            # Check if strategy is enabled
            if not self.config.is_strategy_enabled(strategy.name):
                logger.debug(f"Strategy {strategy.name} is disabled, skipping")
                continue

            # Check if strategy requires usage data
            if strategy.requires_usage_data and not usage_events:
                logger.info(
                    f"Strategy {strategy.name} requires usage data but none available, skipping"
                )
                continue

            try:
                count = 0
                async for relationship in strategy.discover(
                    usage_events, entity_data, self.config
                ):
                    all_discovered.append(relationship)
                    count += 1

                    # Update per-strategy count
                    if strategy.name not in result.discoveries_by_strategy:
                        result.discoveries_by_strategy[strategy.name] = 0
                    result.discoveries_by_strategy[strategy.name] += 1

                    # Update per-type count
                    rel_type = relationship.relationship_type.value
                    if rel_type not in result.discoveries_by_type:
                        result.discoveries_by_type[rel_type] = 0
                    result.discoveries_by_type[rel_type] += 1

                logger.info(f"Strategy {strategy.name}: {count} relationships")

            except Exception as e:
                error_msg = f"Strategy {strategy.name} failed: {e}"
                logger.error(error_msg, exc_info=True)
                result.errors.append(error_msg)

        return all_discovered

    def _filter_relationships(
        self,
        discovered: List[DiscoveredRelationship],
        result: DiscoveryResult,
    ) -> List[DiscoveredRelationship]:
        """
        Filter and deduplicate discovered relationships.

        Args:
            discovered: Raw discovered relationships
            result: Result object to update

        Returns:
            Filtered list of unique relationships
        """
        # Filter by minimum confidence
        filtered = [
            rel for rel in discovered
            if rel.confidence >= self.config.min_confidence
        ]
        skipped = len(discovered) - len(filtered)
        if skipped > 0:
            logger.debug(f"Filtered {skipped} relationships below confidence threshold")

        # Filter by enabled relationship types
        filtered = [
            rel for rel in filtered
            if self.config.is_relationship_type_enabled(rel.relationship_type.value)
        ]

        # Deduplicate by canonical pair and type
        seen: Dict[tuple, DiscoveredRelationship] = {}
        for rel in filtered:
            key = (*rel.get_canonical_pair(), rel.relationship_type)
            if key in seen:
                # Keep higher confidence
                if rel.confidence > seen[key].confidence:
                    seen[key] = rel
                result.relationships_skipped += 1
            else:
                seen[key] = rel

        return list(seen.values())

    async def _store_relationships(
        self,
        relationships: List[DiscoveredRelationship],
        result: DiscoveryResult,
    ) -> None:
        """
        Store discovered relationships in the graph.

        Handles deduplication with existing relationships and updates.

        Args:
            relationships: Relationships to store
            result: Result object to update
        """
        for relationship in relationships:
            try:
                stored = await self._store_relationship(relationship)
                if stored == "created":
                    result.relationships_created += 1
                elif stored == "updated":
                    result.relationships_updated += 1
                else:
                    result.relationships_skipped += 1
            except Exception as e:
                error_msg = f"Failed to store relationship: {e}"
                logger.warning(error_msg)
                result.errors.append(error_msg)

    async def _store_relationship(
        self,
        relationship: DiscoveredRelationship,
    ) -> str:
        """
        Store a single relationship with deduplication.

        Args:
            relationship: Relationship to store

        Returns:
            "created", "updated", or "skipped"
        """
        # Check for existing relationship
        existing = await self._get_existing_relationship(
            relationship.source_entity_id,
            relationship.target_entity_id,
            relationship.relationship_type,
        )

        if existing:
            # Update if new confidence is higher
            if relationship.confidence > existing.get("confidence", 0):
                await self._update_relationship(
                    relationship,
                    existing_version=existing.get("version", 1)
                )
                return "updated"
            else:
                # Just validate (increment validation count)
                await self._validate_relationship(existing)
                return "skipped"
        else:
            # Create new
            await self._create_relationship(relationship)
            return "created"

    async def _get_existing_relationship(
        self,
        source_id: str,
        target_id: str,
        rel_type: DiscoveredRelationshipType,
    ) -> Optional[Dict[str, Any]]:
        """
        Check if a discovered relationship already exists.

        Args:
            source_id: Source entity ID
            target_id: Target entity ID
            rel_type: Relationship type

        Returns:
            Existing relationship properties or None
        """
        # Normalize IDs for undirected relationships
        id1, id2 = sorted([source_id, target_id])

        rel_type_upper = rel_type.value.upper()

        query = f"""
        MATCH (a:Entity)-[r:{rel_type_upper}]-(b:Entity)
        WHERE (a.canonical_id = $id1 OR a.id = $id1)
          AND (b.canonical_id = $id2 OR b.id = $id2)
          AND r.discovery_strategy IS NOT NULL
        RETURN r.confidence as confidence,
               r.version as version,
               r.validated_count as validated_count,
               id(r) as rel_id
        LIMIT 1
        """

        try:
            results = self.storage.execute_query(query, {
                "id1": id1,
                "id2": id2,
            })
            return results[0] if results else None
        except Exception as e:
            logger.warning(f"Error checking existing relationship: {e}")
            return None

    async def _create_relationship(
        self,
        relationship: DiscoveredRelationship,
    ) -> None:
        """
        Create a new discovered relationship in the graph.

        Args:
            relationship: Relationship to create
        """
        rel_type_upper = relationship.relationship_type.value.upper()

        # Serialize evidence
        evidence_json = json.dumps([e.to_dict() for e in relationship.evidence])

        query = f"""
        MATCH (a:Entity)
        WHERE a.canonical_id = $source_id OR a.id = $source_id
        MATCH (b:Entity)
        WHERE b.canonical_id = $target_id OR b.id = $target_id
        MERGE (a)-[r:{rel_type_upper}]-(b)
        SET r.confidence = $confidence,
            r.discovery_strategy = $strategy,
            r.evidence = $evidence,
            r.created_at = datetime(),
            r.updated_at = datetime(),
            r.validated_count = 1,
            r.last_validated_at = datetime(),
            r.is_active = true,
            r.version = 1
        """

        self.storage.execute_query(query, {
            "source_id": relationship.source_entity_id,
            "target_id": relationship.target_entity_id,
            "confidence": relationship.confidence,
            "strategy": relationship.metadata.get("discovery_strategy", "unknown"),
            "evidence": evidence_json,
        })

    async def _update_relationship(
        self,
        relationship: DiscoveredRelationship,
        existing_version: int,
    ) -> None:
        """
        Update an existing relationship with higher confidence.

        Args:
            relationship: New relationship data
            existing_version: Current version number
        """
        rel_type_upper = relationship.relationship_type.value.upper()
        evidence_json = json.dumps([e.to_dict() for e in relationship.evidence])

        # Normalize IDs
        id1, id2 = sorted([relationship.source_entity_id, relationship.target_entity_id])

        query = f"""
        MATCH (a:Entity)-[r:{rel_type_upper}]-(b:Entity)
        WHERE (a.canonical_id = $id1 OR a.id = $id1)
          AND (b.canonical_id = $id2 OR b.id = $id2)
          AND r.discovery_strategy IS NOT NULL
        SET r.confidence = $confidence,
            r.evidence = $evidence,
            r.updated_at = datetime(),
            r.validated_count = coalesce(r.validated_count, 0) + 1,
            r.last_validated_at = datetime(),
            r.version = $new_version
        """

        self.storage.execute_query(query, {
            "id1": id1,
            "id2": id2,
            "confidence": relationship.confidence,
            "evidence": evidence_json,
            "new_version": existing_version + 1,
        })

    async def _validate_relationship(
        self,
        existing: Dict[str, Any],
    ) -> None:
        """
        Increment validation count for a confirmed relationship.

        Args:
            existing: Existing relationship data with rel_id
        """
        rel_id = existing.get("rel_id")
        if rel_id is None:
            return

        query = """
        MATCH ()-[r]->()
        WHERE id(r) = $rel_id
        SET r.validated_count = coalesce(r.validated_count, 0) + 1,
            r.last_validated_at = datetime()
        """

        self.storage.execute_query(query, {"rel_id": rel_id})
