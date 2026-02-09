"""
Co-occurrence Analyzer.

Counts table pair co-occurrences from usage events, applies
time-decay weighting, and creates QUERIED_TOGETHER relationships
in Neo4j for pairs above the minimum threshold.
"""

import math
from collections import defaultdict
from datetime import datetime
from itertools import combinations
from typing import Any, Dict, List, Tuple, TYPE_CHECKING

from ..core.models import ExtractedRelationship, RelationshipType
from ..discovery.models import UsageEvent
from ..utils.logging import get_logger

if TYPE_CHECKING:
    from ..storage.neo4j_adapter import Neo4jAdapter

logger = get_logger(__name__)


class CoOccurrenceAnalyzer:
    """
    Analyzes usage events for table co-occurrence patterns and
    creates QUERIED_TOGETHER relationships.
    """

    def __init__(
        self,
        storage: "Neo4jAdapter",
        min_co_occurrences: int = 3,
        half_life_days: float = 30,
    ):
        self._storage = storage
        self._min_co_occurrences = min_co_occurrences
        self._half_life_days = half_life_days

    def analyze_and_create(
        self,
        events: List[UsageEvent],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Main entry point: count co-occurrences, filter, and create edges.

        Args:
            events: List of usage events to analyze
            dry_run: If True, compute stats without Neo4j writes

        Returns:
            Dict with analysis results
        """
        pairs, raw_counts, last_seen, first_seen = self._count_co_occurrences(events)

        if not pairs:
            return {
                "events_processed": len(events),
                "total_pairs": 0,
                "qualifying_pairs": 0,
                "edges_created": 0,
                "dry_run": dry_run,
            }

        max_weighted = max(pairs.values()) if pairs else 1.0

        # Count qualifying pairs (above threshold)
        qualifying = sum(
            1 for (t1, t2), _ in pairs.items()
            if raw_counts[(t1, t2)] >= self._min_co_occurrences
        )

        edges_created = 0
        if not dry_run:
            edges_created = self._create_edges(
                pairs, raw_counts, last_seen, first_seen, max_weighted,
            )

        return {
            "events_processed": len(events),
            "total_pairs": len(pairs),
            "qualifying_pairs": qualifying,
            "edges_created": edges_created,
            "dry_run": dry_run,
        }

    def _count_co_occurrences(
        self,
        events: List[UsageEvent],
    ) -> Tuple[
        Dict[Tuple[str, str], float],
        Dict[Tuple[str, str], int],
        Dict[Tuple[str, str], datetime],
        Dict[Tuple[str, str], datetime],
    ]:
        """
        Count co-occurrence pairs from usage events with time-decay weighting.

        For each event, generates all 2-combinations of entity_ids
        and increments the pair count with a time-decay weight.

        Returns four dicts keyed by canonically-ordered (min_id, max_id) pairs.
        """
        pair_weighted: Dict[Tuple[str, str], float] = defaultdict(float)
        pair_raw: Dict[Tuple[str, str], int] = defaultdict(int)
        pair_last_seen: Dict[Tuple[str, str], datetime] = {}
        pair_first_seen: Dict[Tuple[str, str], datetime] = {}

        for event in events:
            weight = self._calculate_time_weight(event.timestamp)
            tables = sorted(event.entity_ids)

            for a, b in combinations(tables, 2):
                pair = (a, b)  # Already sorted (canonical order)
                pair_weighted[pair] += weight
                pair_raw[pair] += 1

                # Track timestamps
                if pair not in pair_last_seen or event.timestamp > pair_last_seen[pair]:
                    pair_last_seen[pair] = event.timestamp
                if pair not in pair_first_seen or event.timestamp < pair_first_seen[pair]:
                    pair_first_seen[pair] = event.timestamp

        return dict(pair_weighted), dict(pair_raw), pair_last_seen, pair_first_seen

    def _calculate_time_weight(self, timestamp: datetime) -> float:
        """
        Calculate time decay weight using half-life formula.

        weight = 0.5^(days_ago / half_life_days)
        """
        from datetime import timezone
        now = datetime.now(timezone.utc)
        # Strip tzinfo from timestamp if naive, or ensure both are aware
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        days_ago = max(0, (now - timestamp).total_seconds() / 86400)
        return math.pow(0.5, days_ago / self._half_life_days)

    def _create_edges(
        self,
        pairs: Dict[Tuple[str, str], float],
        raw_counts: Dict[Tuple[str, str], int],
        last_seen: Dict[Tuple[str, str], datetime],
        first_seen: Dict[Tuple[str, str], datetime],
        max_weighted: float,
    ) -> int:
        """
        Create QUERIED_TOGETHER edges in Neo4j for qualifying pairs.

        Uses batch_create_relationships with MERGE semantics to avoid duplicates.

        Returns:
            Number of edges created/updated
        """
        batch: List[ExtractedRelationship] = []

        for (t1, t2), weighted_count in pairs.items():
            raw_count = raw_counts[(t1, t2)]

            # Skip below minimum threshold
            if raw_count < self._min_co_occurrences:
                continue

            # Normalize confidence
            confidence = min(1.0, weighted_count / max_weighted) if max_weighted > 0 else 0.5

            batch.append(ExtractedRelationship(
                source_id=t1,
                target_id=t2,
                type=RelationshipType.QUERIED_TOGETHER,
                properties={
                    "frequency": raw_count,
                    "weighted_frequency": round(weighted_count, 2),
                    "last_seen": last_seen[(t1, t2)].isoformat(),
                    "first_seen": first_seen[(t1, t2)].isoformat(),
                    "discovery_strategy": "co_occurrence",
                },
                confidence=confidence,
            ))

        if batch:
            self._storage.batch_create_relationships(batch)
            logger.info(f"Created {len(batch)} QUERIED_TOGETHER edges")

        return len(batch)
