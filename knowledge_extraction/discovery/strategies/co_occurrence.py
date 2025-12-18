"""
Co-Occurrence Strategy for relationship discovery.

Discovers USED_WITH relationships based on query co-occurrence patterns.
This strategy is OPTIONAL - it gracefully degrades if no query logs available.
"""

from collections import defaultdict
from itertools import combinations
from typing import Dict, Any, List, AsyncIterator, Tuple
from datetime import datetime, timedelta

from ..models import (
    DiscoveredRelationship,
    DiscoveredRelationshipType,
    DiscoveryEvidence,
    UsageEvent,
)
from ..config import DiscoveryConfig
from .base import DiscoveryStrategy


class CoOccurrenceStrategy(DiscoveryStrategy):
    """
    Discover USED_WITH relationships based on query co-occurrence.

    Analyzes usage events (queries) to find entities that are frequently
    used together. Uses time decay to weight recent usage higher.

    OPTIONAL STRATEGY: This strategy requires usage event data. If no
    usage events are provided, it will yield no results but won't fail.

    Key Features:
        - Analyzes query co-occurrence patterns
        - Time decay for recent events
        - Configurable minimum support and confidence
        - Graceful degradation when no data available

    Example:
        ```python
        strategy = CoOccurrenceStrategy(
            min_support=5,
            min_confidence=0.3,
            time_decay_days=30
        )

        async for rel in strategy.discover(usage_events, entity_data, config):
            print(f"{rel.source_entity_id} used with {rel.target_entity_id}")
        ```
    """

    def __init__(
        self,
        min_support: int = 5,
        min_confidence: float = 0.3,
        time_decay_days: int = 30,
    ):
        """
        Initialize co-occurrence strategy.

        Args:
            min_support: Minimum co-occurrence count to create relationship
            min_confidence: Minimum confidence ratio (co_occur / max_individual)
            time_decay_days: Half-life for time decay weighting
        """
        self.min_support = min_support
        self.min_confidence = min_confidence
        self.time_decay_days = time_decay_days

    @property
    def name(self) -> str:
        """Return strategy name."""
        return "co_occurrence"

    @property
    def relationship_types(self) -> List[DiscoveredRelationshipType]:
        """Return discoverable relationship types."""
        return [DiscoveredRelationshipType.USED_WITH]

    @property
    def requires_usage_data(self) -> bool:
        """This strategy requires usage events."""
        return True

    async def discover(
        self,
        usage_events: List[UsageEvent],
        entity_data: Dict[str, Dict[str, Any]],
        config: DiscoveryConfig,
    ) -> AsyncIterator[DiscoveredRelationship]:
        """
        Discover co-occurrence relationships from usage events.

        Args:
            usage_events: List of usage events (queries)
            entity_data: Dictionary mapping entity_id to properties
            config: Discovery configuration

        Yields:
            USED_WITH relationships between co-occurring entities
        """
        # Graceful degradation: no events = no results
        if not usage_events:
            return

        # Filter to query events
        query_events = [e for e in usage_events if e.event_type == "query"]
        if not query_events:
            return

        # Count occurrences
        entity_counts: Dict[str, float] = defaultdict(float)
        pair_counts: Dict[Tuple[str, str], float] = defaultdict(float)

        # Entity types to consider
        table_types = {"table", "view", "dbt_model", "dataform_table"}

        for event in query_events:
            # Apply time decay
            weight = self._calculate_time_weight(event.timestamp)

            # Get table-like entities from event
            tables = []
            for eid in event.entity_ids:
                entity_type = entity_data.get(eid, {}).get("entity_type", "")
                if entity_type in table_types:
                    if config.is_entity_type_included(entity_type):
                        tables.append(eid)

            # Count individual occurrences
            for table in tables:
                entity_counts[table] += weight

            # Count pair co-occurrences
            for t1, t2 in combinations(sorted(tables), 2):
                pair_counts[(t1, t2)] += weight

        # Get thresholds from config or instance defaults
        min_support = config.co_occurrence_min_support or self.min_support
        min_confidence = config.co_occurrence_min_confidence or self.min_confidence

        # Generate relationships
        for (t1, t2), count in pair_counts.items():
            if count < min_support:
                continue

            # Calculate confidence
            max_individual = max(entity_counts[t1], entity_counts[t2])
            if max_individual == 0:
                continue

            confidence = count / max_individual

            if confidence < min_confidence:
                continue

            # Cap confidence at 1.0
            confidence = min(confidence, 1.0)

            yield DiscoveredRelationship(
                source_entity_id=t1,
                target_entity_id=t2,
                relationship_type=DiscoveredRelationshipType.USED_WITH,
                confidence=confidence,
                evidence=[DiscoveryEvidence(
                    evidence_type="co_occurrence",
                    score=confidence,
                    details=f"Co-occurred in {count:.0f} queries (weighted)",
                    raw_data={
                        "co_occurrence_count": count,
                        "entity1_count": entity_counts[t1],
                        "entity2_count": entity_counts[t2],
                        "time_window_days": self.time_decay_days,
                        "entity1_name": entity_data.get(t1, {}).get("name", "unknown"),
                        "entity2_name": entity_data.get(t2, {}).get("name", "unknown"),
                    }
                )],
                metadata={
                    "discovery_strategy": self.name,
                },
                is_directed=False,
            )

    def _calculate_time_weight(self, timestamp: datetime) -> float:
        """
        Apply exponential time decay to weight recent events higher.

        Uses half-life decay: weight = 0.5^(days_ago / half_life_days)

        Args:
            timestamp: Event timestamp

        Returns:
            Weight between 0.0 and 1.0 (1.0 for current, decaying for older)
        """
        now = datetime.utcnow()

        # Handle timezone-naive and timezone-aware timestamps
        if timestamp.tzinfo is not None:
            timestamp = timestamp.replace(tzinfo=None)

        days_ago = (now - timestamp).days

        if days_ago <= 0:
            return 1.0

        # Exponential decay with configurable half-life
        return 0.5 ** (days_ago / self.time_decay_days)
