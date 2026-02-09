"""
Session Analyzer for Reasoning Events.

Groups reasoning events by session, detects sequential patterns
(FOLLOWED_BY), topical clusters (TOPICALLY_RELATED), and extracts
query patterns.

Phase 23.3: Session-Level Pattern Discovery.
"""

import json
import logging
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Set, Tuple

from ..core.storage_adapter import GraphStorageAdapter

logger = logging.getLogger(__name__)

DEFAULT_CONFIDENCE = 0.6


@dataclass
class SessionAnalysisResult:
    """Result of session-level pattern analysis."""

    sessions_analyzed: int = 0
    followed_by_created: int = 0
    topically_related_created: int = 0
    query_patterns_extracted: int = 0
    errors: List[str] = field(default_factory=list)


class SessionAnalyzer:
    """
    Analyzes reasoning event sessions to discover patterns.

    Works alongside the existing PatternDetector (which analyzes Feedback
    nodes). This class analyzes ReasoningEvent nodes.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        min_occurrences: int = 5,
        min_users: int = 2,
        session_window_minutes: int = 30,
    ):
        self._storage = storage
        self._min_occurrences = min_occurrences
        self._min_users = min_users
        self._session_window_minutes = session_window_minutes

    async def analyze_sessions(self) -> SessionAnalysisResult:
        """
        Run all session-level pattern detectors.

        Returns:
            SessionAnalysisResult with creation counts
        """
        result = SessionAnalysisResult()

        # Detect FOLLOWED_BY from reasoning event sequences
        followed_by = await self.detect_followed_by_from_reasoning()
        result.followed_by_created = followed_by

        # Detect TOPICALLY_RELATED clusters
        topically_related = await self.detect_topically_related()
        result.topically_related_created = topically_related

        # Extract query patterns
        query_patterns = await self.extract_query_patterns()
        result.query_patterns_extracted = query_patterns

        return result

    async def detect_followed_by_from_reasoning(self) -> int:
        """
        Detect FOLLOWED_BY patterns from reasoning event sessions.

        Finds entity pairs that are referenced in sequence within the
        same session (ordered by timestamp, within the session window).

        Returns:
            Number of FOLLOWED_BY edges created
        """
        query = """
        MATCH (re1:ReasoningEvent)-[:ABOUT]->(e1:Entity)
        WHERE re1.session_id IS NOT NULL
        WITH re1, e1
        MATCH (re2:ReasoningEvent)-[:ABOUT]->(e2:Entity)
        WHERE re2.session_id = re1.session_id
          AND re2.timestamp > re1.timestamp
          AND duration.between(re1.timestamp, re2.timestamp).minutes <= $window
          AND e1.id <> e2.id
        RETURN e1.id AS from_id, e2.id AS to_id,
               re1.user_id AS user_id,
               count(*) AS pair_count
        """
        try:
            results = self._storage.query(
                query, {"window": self._session_window_minutes}
            )
        except Exception as e:
            logger.warning(f"Failed to query reasoning sequential patterns: {e}")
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
                        r.source = 'session_analyzer'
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

    async def detect_topically_related(self) -> int:
        """
        Detect TOPICALLY_RELATED clusters from session co-occurrence.

        Entities that repeatedly appear in the same session (across
        multiple sessions and users) are topically related.

        Returns:
            Number of TOPICALLY_RELATED edges created
        """
        query = """
        MATCH (re1:ReasoningEvent)-[:ABOUT]->(e1:Entity)
        WHERE re1.session_id IS NOT NULL
        WITH re1.session_id AS sid, e1
        MATCH (re2:ReasoningEvent)-[:ABOUT]->(e2:Entity)
        WHERE re2.session_id = sid
          AND e1.id < e2.id
        WITH e1.id AS id_a, e2.id AS id_b,
             collect(DISTINCT sid) AS sessions,
             count(DISTINCT re2.user_id) AS user_count
        WHERE size(sessions) >= $min_occurrences
          AND user_count >= $min_users
        RETURN id_a, id_b, size(sessions) AS session_count, user_count
        """
        try:
            results = self._storage.query(query, {
                "min_occurrences": self._min_occurrences,
                "min_users": self._min_users,
            })
        except Exception as e:
            logger.warning(f"Failed to query topical clusters: {e}")
            return 0

        if not results:
            return 0

        created = 0
        for row in results:
            id_a = row.get("id_a")
            id_b = row.get("id_b")
            session_count = row.get("session_count", 0)
            user_count = row.get("user_count", 0)

            if not id_a or not id_b:
                continue

            # Confidence scales with evidence
            confidence = min(0.95, DEFAULT_CONFIDENCE + 0.05 * (session_count - self._min_occurrences))

            try:
                create_query = """
                MATCH (a:Entity {id: $id_a})
                MATCH (b:Entity {id: $id_b})
                MERGE (a)-[r:TOPICALLY_RELATED]-(b)
                ON CREATE SET
                    r.confidence = $confidence,
                    r.session_count = $session_count,
                    r.distinct_users = $user_count,
                    r.evidence_type = 'session_co_occurrence',
                    r.created_at = datetime(),
                    r.source = 'session_analyzer'
                ON MATCH SET
                    r.session_count = $session_count,
                    r.distinct_users = $user_count,
                    r.confidence = $confidence,
                    r.updated_at = datetime()
                """
                self._storage.query(create_query, {
                    "id_a": id_a,
                    "id_b": id_b,
                    "confidence": confidence,
                    "session_count": session_count,
                    "user_count": user_count,
                })
                created += 1
            except Exception as e:
                logger.warning(
                    f"Failed to create TOPICALLY_RELATED {id_a}<->{id_b}: {e}"
                )

        return created

    async def extract_query_patterns(self) -> int:
        """
        Extract keyword-to-entity mappings from reasoning event context snapshots.

        Returns:
            Number of query patterns extracted
        """
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.context_snapshot IS NOT NULL
          AND re.chosen_entity_ids IS NOT NULL
          AND size(re.chosen_entity_ids) > 0
        RETURN re.context_snapshot AS context_snapshot,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.user_role AS user_role,
               re.event_type AS event_type
        LIMIT 1000
        """
        try:
            results = self._storage.query(query, {})
        except Exception as e:
            logger.warning(f"Failed to query for pattern extraction: {e}")
            return 0

        if not results:
            return 0

        # Aggregate keyword -> entity mappings
        keyword_entity_counts: Dict[Tuple[str, str], int] = defaultdict(int)

        for row in results:
            ctx_raw = row.get("context_snapshot")
            if not ctx_raw:
                continue

            try:
                if isinstance(ctx_raw, str):
                    ctx = json.loads(ctx_raw)
                elif isinstance(ctx_raw, dict):
                    ctx = ctx_raw
                else:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue

            query_text = ctx.get("query", ctx.get("question", ""))
            if not query_text:
                continue

            chosen = row.get("chosen_entity_ids", [])

            # Extract simple keywords (words > 3 chars, lowercase)
            words = [
                w.strip(".,!?;:\"'()[]{}").lower()
                for w in query_text.split()
                if len(w.strip(".,!?;:\"'()[]{}")) > 3
            ]

            for word in words:
                for entity_id in chosen:
                    keyword_entity_counts[(word, entity_id)] += 1

        # Store patterns that meet threshold
        extracted = 0
        for (keyword, entity_id), count in keyword_entity_counts.items():
            if count >= self._min_occurrences:
                try:
                    store_query = """
                    MERGE (qp:QueryPattern {keyword: $keyword, entity_id: $entity_id})
                    ON CREATE SET
                        qp.occurrence_count = $count,
                        qp.created_at = datetime(),
                        qp.source = 'session_analyzer'
                    ON MATCH SET
                        qp.occurrence_count = $count,
                        qp.updated_at = datetime()
                    """
                    self._storage.query(store_query, {
                        "keyword": keyword,
                        "entity_id": entity_id,
                        "count": count,
                    })
                    extracted += 1
                except Exception as e:
                    logger.warning(f"Failed to store query pattern: {e}")

        return extracted
