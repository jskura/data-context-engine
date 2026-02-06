"""
Pattern Detector for the Learning Loop.

Detects usage patterns from feedback data and creates new relationship edges:
- FOLLOWED_BY: Sequential entity access patterns (within same session)
- IMPLICIT_FILTER: Recurring filter expressions across feedback events

Part of Phase 21.6: Usage-Based Learning Loop.
"""

import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from ..core.storage_adapter import GraphStorageAdapter

logger = logging.getLogger(__name__)

DEFAULT_CONFIDENCE = 0.6


@dataclass
class PatternDetectionResult:
    """Result of a pattern detection run."""

    followed_by_created: int = 0
    implicit_filters_created: int = 0
    patterns_examined: int = 0


class PatternDetector:
    """
    Detects usage patterns from feedback data and creates relationship edges.

    Analyzes Feedback nodes to find:
    1. Sequential access patterns (FOLLOWED_BY) — entities accessed
       in sequence within the same session within a 30-minute window.
    2. Implicit filter patterns (IMPLICIT_FILTER) — recurring filter
       expressions that users consistently apply to certain entities.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        min_occurrences: int = 5,
        min_users: int = 2,
    ):
        self._storage = storage
        self._min_occurrences = min_occurrences
        self._min_users = min_users

    async def detect_and_create_patterns(self) -> PatternDetectionResult:
        """
        Run all pattern detectors and create edges.

        Returns:
            PatternDetectionResult with creation counts
        """
        result = PatternDetectionResult()

        followed_by = await self.detect_followed_by_patterns()
        result.followed_by_created = followed_by
        result.patterns_examined += followed_by

        implicit_filters = await self.detect_implicit_filter_patterns()
        result.implicit_filters_created = implicit_filters
        result.patterns_examined += implicit_filters

        return result

    async def detect_followed_by_patterns(self) -> int:
        """
        Detect sequential entity access patterns.

        Finds pairs of entities that are accessed in sequence within the
        same session (within 30 minutes). Creates FOLLOWED_BY edges when
        the pattern meets the minimum occurrence and user thresholds.

        Returns:
            Number of FOLLOWED_BY edges created
        """
        # Find sequential feedback in same session within 30 min
        # Use Python-side aggregation since APOC may not be available
        query = """
        MATCH (f1:Feedback)-[:ABOUT]->(e1:Entity)
        WHERE f1.session_id IS NOT NULL
        WITH f1, e1
        MATCH (f2:Feedback)-[:ABOUT]->(e2:Entity)
        WHERE f2.session_id = f1.session_id
          AND f2.created_at > f1.created_at
          AND duration.between(f1.created_at, f2.created_at).minutes <= 30
          AND e1.id <> e2.id
        RETURN e1.id AS from_id, e2.id AS to_id,
               f1.user_id AS user_id,
               count(*) AS pair_count
        """
        try:
            results = self._storage.query(query, {})
        except Exception as e:
            logger.warning(f"Failed to query sequential patterns: {e}")
            return 0

        if not results:
            return 0

        # Aggregate by entity pair
        pair_stats: Dict[Tuple[str, str], Dict] = defaultdict(
            lambda: {"count": 0, "users": set()}
        )

        for row in results:
            from_id = row.get("from_id")
            to_id = row.get("to_id")
            user_id = row.get("user_id")
            count = row.get("pair_count", 1)

            if from_id and to_id:
                key = (from_id, to_id)
                pair_stats[key]["count"] += count
                if user_id:
                    pair_stats[key]["users"].add(user_id)

        # Create FOLLOWED_BY edges for pairs meeting thresholds
        created = 0
        for (from_id, to_id), stats in pair_stats.items():
            if (
                stats["count"] >= self._min_occurrences
                and len(stats["users"]) >= self._min_users
            ):
                try:
                    create_query = """
                    MATCH (e1:Entity {id: $from_id})
                    MATCH (e2:Entity {id: $to_id})
                    MERGE (e1)-[r:FOLLOWED_BY]->(e2)
                    ON CREATE SET
                        r.confidence = $confidence,
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.created_at = datetime(),
                        r.source = 'pattern_detector'
                    ON MATCH SET
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "from_id": from_id,
                        "to_id": to_id,
                        "confidence": DEFAULT_CONFIDENCE,
                        "count": stats["count"],
                        "user_count": len(stats["users"]),
                    })
                    created += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create FOLLOWED_BY {from_id}->{to_id}: {e}"
                    )

        return created

    async def detect_implicit_filter_patterns(self) -> int:
        """
        Detect recurring filter expression patterns.

        Finds filter expressions that are consistently applied to certain
        entities across multiple feedback events and users. Creates
        IMPLICIT_FILTER edges.

        Returns:
            Number of IMPLICIT_FILTER edges created
        """
        # Fetch feedback with context that may contain filter expressions
        # APOC's fromJsonMap may not be available, so parse JSON in Python
        query = """
        MATCH (f:Feedback)-[:ABOUT]->(e:Entity)
        WHERE f.context IS NOT NULL
        RETURN e.id AS entity_id,
               f.context AS context_json,
               f.user_id AS user_id
        """
        try:
            results = self._storage.query(query, {})
        except Exception as e:
            logger.warning(f"Failed to query filter patterns: {e}")
            return 0

        if not results:
            return 0

        # Parse contexts and extract filter expressions
        filter_stats: Dict[Tuple[str, str], Dict] = defaultdict(
            lambda: {"count": 0, "users": set()}
        )

        for row in results:
            entity_id = row.get("entity_id")
            context_json = row.get("context_json")
            user_id = row.get("user_id")

            if not entity_id or not context_json:
                continue

            # Parse context JSON
            try:
                if isinstance(context_json, str):
                    context = json.loads(context_json)
                elif isinstance(context_json, dict):
                    context = context_json
                else:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue

            # Look for filter_expression in context
            filter_expr = context.get("filter_expression")
            if not filter_expr:
                continue

            key = (entity_id, str(filter_expr))
            filter_stats[key]["count"] += 1
            if user_id:
                filter_stats[key]["users"].add(user_id)

        # Create IMPLICIT_FILTER edges for patterns meeting thresholds
        created = 0
        for (entity_id, filter_expr), stats in filter_stats.items():
            if (
                stats["count"] >= self._min_occurrences
                and len(stats["users"]) >= self._min_users
            ):
                try:
                    create_query = """
                    MATCH (e:Entity {id: $entity_id})
                    MERGE (filt:FilterExpression {expression: $filter_expr})
                    MERGE (e)-[r:IMPLICIT_FILTER]->(filt)
                    ON CREATE SET
                        r.confidence = $confidence,
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.created_at = datetime(),
                        r.source = 'pattern_detector'
                    ON MATCH SET
                        r.occurrence_count = $count,
                        r.distinct_users = $user_count,
                        r.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "entity_id": entity_id,
                        "filter_expr": filter_expr,
                        "confidence": DEFAULT_CONFIDENCE,
                        "count": stats["count"],
                        "user_count": len(stats["users"]),
                    })
                    created += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create IMPLICIT_FILTER for {entity_id}: {e}"
                    )

        return created
