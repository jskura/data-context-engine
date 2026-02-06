"""
Feedback Processor for Adaptive Learning.

This module processes user feedback to improve path selection:
1. Disambiguation choices - Learn preferred interpretations
2. Query corrections - Learn from user edits
3. Explicit feedback - Direct ratings and preferences
"""

import json
import logging
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set, Tuple

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    DisambiguationChoice,
    FeedbackConfig,
    FeedbackRecord,
    FeedbackSummary,
    FeedbackType,
    QueryCorrection,
)

logger = logging.getLogger(__name__)


class FeedbackProcessor:
    """
    Processes user feedback to improve path selection.

    Learns from:
    - Disambiguation choices (when users pick between options)
    - Query corrections (when users modify generated queries)
    - Explicit feedback (ratings, thumbs up/down)

    Updates path weights and user preferences based on feedback.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[FeedbackConfig] = None,
    ):
        """
        Initialize the feedback processor.

        Args:
            storage: Graph storage adapter
            config: Feedback configuration
        """
        self._storage = storage
        self._config = config or FeedbackConfig()

        # In-memory feedback storage
        self._feedback_records: List[FeedbackRecord] = []

        # Aggregated preferences
        # entity_id -> (positive_count, negative_count, total_weight)
        self._entity_preferences: Dict[str, Tuple[int, int, float]] = {}

        # User-specific preferences
        # user_id -> term -> preferred_entity_id
        self._user_term_preferences: Dict[str, Dict[str, str]] = defaultdict(dict)

        # Role-based preferences
        # role -> term -> preferred_entity_id
        self._role_term_preferences: Dict[str, Dict[str, str]] = defaultdict(dict)

    async def record_disambiguation_choice(
        self,
        user_id: Optional[str],
        term: str,
        chosen_entity_id: str,
        rejected_entity_ids: List[str],
        user_role: Optional[str] = None,
        query_text: Optional[str] = None,
    ) -> DisambiguationChoice:
        """
        Record when a user chooses between disambiguation options.

        Args:
            user_id: User identifier
            term: The term that was disambiguated
            chosen_entity_id: ID of the entity the user chose
            rejected_entity_ids: IDs of options the user didn't choose
            user_role: User's role (for role-based learning)
            query_text: Original query context

        Returns:
            DisambiguationChoice record
        """
        choice = DisambiguationChoice(
            feedback_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            user_id=user_id,
            term=term,
            options=[chosen_entity_id] + rejected_entity_ids,
            chosen_entity_id=chosen_entity_id,
            rejected_entity_ids=rejected_entity_ids,
            user_role=user_role,
            query_text=query_text,
        )

        # Record as feedback
        self._feedback_records.append(choice.to_feedback_record())

        # Update preferences
        await self._update_disambiguation_preferences(choice)

        # Persist to Neo4j
        await self._persist_disambiguation_choice(choice)

        return choice

    async def record_query_correction(
        self,
        user_id: Optional[str],
        original_query: str,
        original_tables: List[str],
        original_joins: List[Tuple[str, str]],
        corrected_query: str,
        corrected_tables: List[str],
        corrected_joins: List[Tuple[str, str]],
        question: Optional[str] = None,
    ) -> QueryCorrection:
        """
        Record when a user corrects a generated query.

        Args:
            user_id: User identifier
            original_query: Original generated SQL
            original_tables: Tables in original query
            original_joins: Joins in original query
            corrected_query: User's corrected SQL
            corrected_tables: Tables in corrected query
            corrected_joins: Joins in corrected query
            question: Original natural language question

        Returns:
            QueryCorrection record
        """
        correction = QueryCorrection(
            feedback_id=str(uuid.uuid4()),
            timestamp=datetime.utcnow(),
            user_id=user_id,
            original_query=original_query,
            original_tables=original_tables,
            original_joins=original_joins,
            corrected_query=corrected_query,
            corrected_tables=corrected_tables,
            corrected_joins=corrected_joins,
            question=question,
        )

        # Compute what changed
        correction.compute_corrections()

        # Record as feedback
        feedback = FeedbackRecord(
            feedback_id=correction.feedback_id,
            feedback_type=FeedbackType.QUERY_CORRECTION,
            timestamp=correction.timestamp,
            user_id=user_id,
            session_id=None,
            context={
                "question": question,
                "original_tables": original_tables,
                "corrected_tables": corrected_tables,
            },
            value={
                "tables_added": correction.tables_added,
                "tables_removed": correction.tables_removed,
                "joins_added": correction.joins_added,
                "joins_removed": correction.joins_removed,
            },
        )
        self._feedback_records.append(feedback)

        # Update preferences based on corrections
        await self._update_correction_preferences(correction)

        # Persist to Neo4j
        await self._persist_query_correction(correction)

        return correction

    async def record_explicit_feedback(
        self,
        user_id: Optional[str],
        entity_id: str,
        rating: float,  # -1.0 to 1.0
        feedback_text: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
    ) -> FeedbackRecord:
        """
        Record explicit user feedback on an entity or path.

        Args:
            user_id: User identifier
            entity_id: Entity being rated
            rating: Rating from -1.0 (bad) to 1.0 (good)
            feedback_text: Optional text feedback
            context: Additional context

        Returns:
            FeedbackRecord
        """
        feedback = FeedbackRecord(
            feedback_id=str(uuid.uuid4()),
            feedback_type=FeedbackType.EXPLICIT_FEEDBACK,
            timestamp=datetime.utcnow(),
            user_id=user_id,
            session_id=None,
            context=context or {},
            value={"entity_id": entity_id, "rating": rating},
            notes=feedback_text,
        )

        self._feedback_records.append(feedback)

        # Update entity preferences
        await self._update_explicit_preference(entity_id, rating)

        # Persist to Neo4j
        await self._persist_feedback_record(feedback)

        return feedback

    async def get_preferred_entity(
        self,
        term: str,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None,
    ) -> Optional[str]:
        """
        Get the preferred entity for a term based on learned preferences.

        Priority:
        1. User-specific preference
        2. Role-based preference
        3. Global preference

        Args:
            term: The term to look up
            user_id: Optional user identifier
            user_role: Optional user role

        Returns:
            Preferred entity ID or None
        """
        term_lower = term.lower()

        # Check user-specific preference
        if user_id and user_id in self._user_term_preferences:
            if term_lower in self._user_term_preferences[user_id]:
                return self._user_term_preferences[user_id][term_lower]

        # Check role-based preference
        if user_role and user_role in self._role_term_preferences:
            if term_lower in self._role_term_preferences[user_role]:
                return self._role_term_preferences[user_role][term_lower]

        # Check global preference (from stored data)
        return await self._get_global_preference(term)

    async def get_feedback_summary(
        self,
        entity_id: Optional[str] = None,
        path_signature: Optional[str] = None,
    ) -> FeedbackSummary:
        """
        Get feedback summary for an entity or path.

        Args:
            entity_id: Entity to get summary for
            path_signature: Path signature to get summary for

        Returns:
            FeedbackSummary with aggregated feedback
        """
        # Filter relevant feedback
        relevant_feedback = []

        for record in self._feedback_records:
            if entity_id:
                value = record.value
                if isinstance(value, dict) and value.get("entity_id") == entity_id:
                    relevant_feedback.append(record)
                if record.feedback_type == FeedbackType.DISAMBIGUATION_CHOICE:
                    if value.get("chosen") == entity_id:
                        relevant_feedback.append(record)

        # Count by type
        positive = 0
        negative = 0
        neutral = 0
        disambiguation_count = 0
        correction_count = 0
        explicit_count = 0

        for record in relevant_feedback:
            if record.feedback_type == FeedbackType.DISAMBIGUATION_CHOICE:
                disambiguation_count += 1
                if isinstance(record.value, dict):
                    if record.value.get("chosen") == entity_id:
                        positive += 1
                    elif entity_id in record.value.get("rejected", []):
                        negative += 1
            elif record.feedback_type == FeedbackType.QUERY_CORRECTION:
                correction_count += 1
            elif record.feedback_type == FeedbackType.EXPLICIT_FEEDBACK:
                explicit_count += 1
                rating = record.value.get("rating", 0) if isinstance(record.value, dict) else 0
                if rating > 0.3:
                    positive += 1
                elif rating < -0.3:
                    negative += 1
                else:
                    neutral += 1

        # Calculate preference score
        total = positive + negative + neutral
        if total > 0:
            preference_score = (positive - negative) / total
        else:
            preference_score = 0.0

        # Calculate confidence based on sample size
        confidence = min(1.0, total / self._config.min_feedback_for_confidence)

        return FeedbackSummary(
            entity_id=entity_id,
            path_signature=path_signature,
            total_feedback=total,
            positive_count=positive,
            negative_count=negative,
            neutral_count=neutral,
            disambiguation_choices=disambiguation_count,
            query_corrections=correction_count,
            explicit_ratings=explicit_count,
            preference_score=preference_score,
            confidence=confidence,
        )

    async def get_correction_patterns(
        self,
        min_occurrences: int = 3,
    ) -> List[Dict[str, Any]]:
        """
        Get common correction patterns from user feedback.

        Returns patterns like "Users often add table X when Y is present"
        or "Users often use join A->B instead of A->C".

        Args:
            min_occurrences: Minimum times pattern must occur

        Returns:
            List of correction patterns with counts
        """
        # Aggregate tables added/removed
        tables_added: Dict[str, int] = defaultdict(int)
        tables_removed: Dict[str, int] = defaultdict(int)
        joins_added: Dict[Tuple[str, str], int] = defaultdict(int)
        joins_removed: Dict[Tuple[str, str], int] = defaultdict(int)

        for record in self._feedback_records:
            if record.feedback_type != FeedbackType.QUERY_CORRECTION:
                continue

            value = record.value
            if not isinstance(value, dict):
                continue

            for table in value.get("tables_added", []):
                tables_added[table] += 1
            for table in value.get("tables_removed", []):
                tables_removed[table] += 1
            for join in value.get("joins_added", []):
                joins_added[tuple(join)] += 1
            for join in value.get("joins_removed", []):
                joins_removed[tuple(join)] += 1

        patterns = []

        # Tables frequently added
        for table, count in tables_added.items():
            if count >= min_occurrences:
                patterns.append({
                    "type": "table_frequently_added",
                    "table": table,
                    "count": count,
                    "recommendation": f"Consider including {table} in default suggestions",
                })

        # Tables frequently removed
        for table, count in tables_removed.items():
            if count >= min_occurrences:
                patterns.append({
                    "type": "table_frequently_removed",
                    "table": table,
                    "count": count,
                    "recommendation": f"Consider deprioritizing {table} in suggestions",
                })

        # Joins frequently added
        for join, count in joins_added.items():
            if count >= min_occurrences:
                patterns.append({
                    "type": "join_frequently_added",
                    "join": list(join),
                    "count": count,
                    "recommendation": f"Consider suggesting join {join[0]} -> {join[1]}",
                })

        return patterns

    async def apply_learning(self) -> Dict[str, Any]:
        """
        Apply learned preferences to path scoring weights.

        Updates Neo4j relationships with learned weights.

        Returns:
            Dictionary with applied changes
        """
        results = {
            "entities_updated": 0,
            "relationships_updated": 0,
            "errors": [],
        }

        # Update entity preference scores
        for entity_id, (positive, negative, weight) in self._entity_preferences.items():
            try:
                preference_score = (positive - negative) / (positive + negative) if (positive + negative) > 0 else 0

                query = """
                MATCH (n)
                WHERE n.canonical_id = $entity_id
                SET n.learned_preference_score = $preference_score,
                    n.positive_feedback_count = $positive,
                    n.negative_feedback_count = $negative,
                    n.preference_updated = datetime()
                """
                self._storage.query(query, {
                    "entity_id": entity_id,
                    "preference_score": preference_score,
                    "positive": positive,
                    "negative": negative,
                })
                results["entities_updated"] += 1

            except Exception as e:
                results["errors"].append(f"Entity {entity_id}: {str(e)}")

        # Apply correction patterns to relationship weights
        correction_patterns = await self.get_correction_patterns()

        for pattern in correction_patterns:
            try:
                if pattern["type"] == "join_frequently_added":
                    join = pattern["join"]
                    # Boost this join relationship
                    query = """
                    MATCH (a)-[r]-(b)
                    WHERE a.canonical_id = $table_a AND b.canonical_id = $table_b
                    SET r.learned_weight_boost = $boost
                    """
                    self._storage.query(query, {
                        "table_a": join[0],
                        "table_b": join[1],
                        "boost": 0.1 * pattern["count"],  # Small boost per occurrence
                    })
                    results["relationships_updated"] += 1

            except Exception as e:
                results["errors"].append(f"Pattern {pattern}: {str(e)}")

        return results

    async def _update_disambiguation_preferences(
        self,
        choice: DisambiguationChoice,
    ) -> None:
        """Update preferences based on disambiguation choice."""
        term_lower = choice.term.lower()

        # Update user preference
        if choice.user_id:
            self._user_term_preferences[choice.user_id][term_lower] = choice.chosen_entity_id

        # Update role preference
        if choice.user_role:
            self._role_term_preferences[choice.user_role][term_lower] = choice.chosen_entity_id

        # Update entity preferences
        # Positive for chosen
        self._update_entity_preference(choice.chosen_entity_id, positive=True)

        # Negative for rejected
        for rejected_id in choice.rejected_entity_ids:
            self._update_entity_preference(rejected_id, positive=False)

    async def _update_correction_preferences(
        self,
        correction: QueryCorrection,
    ) -> None:
        """Update preferences based on query correction."""
        # Boost added tables
        for table in correction.tables_added:
            self._update_entity_preference(table, positive=True, weight=0.5)

        # Reduce removed tables
        for table in correction.tables_removed:
            self._update_entity_preference(table, positive=False, weight=0.5)

    async def _update_explicit_preference(
        self,
        entity_id: str,
        rating: float,
    ) -> None:
        """Update preference from explicit rating."""
        positive = rating > 0
        weight = abs(rating)
        self._update_entity_preference(entity_id, positive=positive, weight=weight)

    def _update_entity_preference(
        self,
        entity_id: str,
        positive: bool,
        weight: float = 1.0,
    ) -> None:
        """Update entity preference score."""
        if entity_id not in self._entity_preferences:
            self._entity_preferences[entity_id] = (0, 0, 0.0)

        pos, neg, total_weight = self._entity_preferences[entity_id]

        if positive:
            pos += 1
        else:
            neg += 1
        total_weight += weight

        self._entity_preferences[entity_id] = (pos, neg, total_weight)

    async def _get_global_preference(self, term: str) -> Optional[str]:
        """Get global preference for a term from stored feedback."""
        query = """
        MATCH (f:DisambiguationFeedback)
        WHERE toLower(f.term) = toLower($term)
        WITH f.chosen_entity_id as entity_id, count(*) as cnt
        ORDER BY cnt DESC
        LIMIT 1
        RETURN entity_id
        """
        results = self._storage.query(query, {"term": term})

        if results:
            return results[0].get("entity_id")
        return None

    async def _persist_disambiguation_choice(
        self,
        choice: DisambiguationChoice,
    ) -> None:
        """Persist disambiguation choice to Neo4j."""
        query = """
        CREATE (f:DisambiguationFeedback {
            feedback_id: $feedback_id,
            timestamp: datetime($timestamp),
            user_id: $user_id,
            term: $term,
            chosen_entity_id: $chosen_entity_id,
            rejected_entity_ids: $rejected_entity_ids,
            user_role: $user_role
        })
        """
        try:
            self._storage.query(query, {
                "feedback_id": choice.feedback_id,
                "timestamp": choice.timestamp.isoformat(),
                "user_id": choice.user_id,
                "term": choice.term,
                "chosen_entity_id": choice.chosen_entity_id,
                "rejected_entity_ids": choice.rejected_entity_ids,
                "user_role": choice.user_role,
            })
        except Exception as e:
            logger.warning(f"Failed to persist disambiguation choice: {e}")

    async def _persist_query_correction(
        self,
        correction: QueryCorrection,
    ) -> None:
        """Persist query correction to Neo4j."""
        query = """
        CREATE (f:QueryCorrectionFeedback {
            feedback_id: $feedback_id,
            timestamp: datetime($timestamp),
            user_id: $user_id,
            tables_added: $tables_added,
            tables_removed: $tables_removed,
            question: $question
        })
        """
        try:
            self._storage.query(query, {
                "feedback_id": correction.feedback_id,
                "timestamp": correction.timestamp.isoformat(),
                "user_id": correction.user_id,
                "tables_added": correction.tables_added,
                "tables_removed": correction.tables_removed,
                "question": correction.question,
            })
        except Exception as e:
            logger.warning(f"Failed to persist query correction: {e}")

    async def _persist_feedback_record(
        self,
        record: FeedbackRecord,
    ) -> None:
        """Persist generic feedback record to Neo4j."""
        query = """
        CREATE (f:FeedbackRecord {
            feedback_id: $feedback_id,
            feedback_type: $feedback_type,
            timestamp: datetime($timestamp),
            user_id: $user_id,
            value: $value,
            notes: $notes
        })
        """
        try:
            self._storage.query(query, {
                "feedback_id": record.feedback_id,
                "feedback_type": record.feedback_type.value,
                "timestamp": record.timestamp.isoformat(),
                "user_id": record.user_id,
                "value": json.dumps(record.value) if record.value else None,
                "notes": record.notes,
            })
        except Exception as e:
            logger.warning(f"Failed to persist feedback record: {e}")

    # =========================================================================
    # Phase 21.6: API Feedback Methods
    # =========================================================================

    async def record_api_feedback(self, feedback_event: dict) -> str:
        """
        Record feedback from API consumers (NL2SQL, chat agents).

        Creates a :Feedback node via MERGE with UUID, links to entities via :ABOUT.

        Args:
            feedback_event: Dict with keys: feedback_type, signal, entity_ids,
                user_id, source_service, session_id, context, relationship

        Returns:
            feedback_id (UUID string)
        """
        feedback_id = str(uuid.uuid4())
        now = datetime.utcnow()

        entity_ids = feedback_event.get("entity_ids", [])
        context_data = feedback_event.get("context", {})
        relationship = feedback_event.get("relationship")

        # Create the Feedback node
        query = """
        MERGE (f:Feedback {feedback_id: $feedback_id})
        ON CREATE SET
            f.feedback_type = $feedback_type,
            f.signal = $signal,
            f.user_id = $user_id,
            f.source_service = $source_service,
            f.session_id = $session_id,
            f.context = $context,
            f.created_at = datetime($created_at),
            f.processed = false
        """
        try:
            self._storage.query(query, {
                "feedback_id": feedback_id,
                "feedback_type": feedback_event.get("feedback_type", "general"),
                "signal": feedback_event.get("signal", "positive"),
                "user_id": feedback_event.get("user_id"),
                "source_service": feedback_event.get("source_service"),
                "session_id": feedback_event.get("session_id"),
                "context": json.dumps(context_data) if context_data else None,
                "created_at": now.isoformat(),
            })
        except Exception as e:
            logger.warning(f"Failed to create Feedback node: {e}")
            raise

        # Link to entities via :ABOUT
        if entity_ids:
            about_query = """
            MATCH (f:Feedback {feedback_id: $feedback_id})
            UNWIND $entity_ids AS eid
            MATCH (e:Entity {id: eid})
            MERGE (f)-[:ABOUT]->(e)
            """
            try:
                self._storage.query(about_query, {
                    "feedback_id": feedback_id,
                    "entity_ids": entity_ids,
                })
            except Exception as e:
                logger.warning(f"Failed to link Feedback to entities: {e}")

        # Link to relationship if provided
        if relationship:
            rel_query = """
            MATCH (f:Feedback {feedback_id: $feedback_id})
            MATCH (src:Entity {id: $source_id})-[r]->(tgt:Entity {id: $target_id})
            WHERE type(r) = $rel_type
            MERGE (f)-[:ABOUT_RELATIONSHIP]->(src)
            SET f.about_source_id = $source_id,
                f.about_target_id = $target_id,
                f.about_rel_type = $rel_type
            """
            try:
                self._storage.query(rel_query, {
                    "feedback_id": feedback_id,
                    "source_id": relationship.get("source_id"),
                    "target_id": relationship.get("target_id"),
                    "rel_type": relationship.get("relationship_type"),
                })
            except Exception as e:
                logger.warning(f"Failed to link Feedback to relationship: {e}")

        return feedback_id

    async def get_feedback_stats(self, days: int = 30) -> Dict[str, Any]:
        """
        Get aggregated feedback statistics.

        Args:
            days: Number of days to look back (default 30)

        Returns:
            Dict with counts by type, signal, source_service, and distinct users
        """
        query = """
        MATCH (f:Feedback)
        WHERE f.created_at > datetime() - duration({days: $days})
        WITH f
        RETURN
            count(f) AS total,
            collect(DISTINCT f.feedback_type) AS types,
            collect(DISTINCT f.signal) AS signals,
            collect(DISTINCT f.source_service) AS sources,
            count(DISTINCT f.user_id) AS unique_users
        """
        try:
            results = self._storage.query(query, {"days": days})
            if not results:
                return {
                    "total": 0,
                    "by_type": {},
                    "by_signal": {},
                    "by_source": {},
                    "unique_users": 0,
                }

            row = results[0]

            # Get detailed breakdowns
            breakdown_query = """
            MATCH (f:Feedback)
            WHERE f.created_at > datetime() - duration({days: $days})
            RETURN
                f.feedback_type AS feedback_type,
                f.signal AS signal,
                f.source_service AS source_service,
                count(*) AS cnt
            """
            breakdown = self._storage.query(breakdown_query, {"days": days})

            by_type: Dict[str, int] = {}
            by_signal: Dict[str, int] = {}
            by_source: Dict[str, int] = {}

            for b in breakdown:
                ft = b.get("feedback_type", "unknown")
                sig = b.get("signal", "unknown")
                src = b.get("source_service", "unknown")
                cnt = b.get("cnt", 0)

                by_type[ft] = by_type.get(ft, 0) + cnt
                by_signal[sig] = by_signal.get(sig, 0) + cnt
                by_source[src] = by_source.get(src, 0) + cnt

            return {
                "total": row.get("total", 0),
                "by_type": by_type,
                "by_signal": by_signal,
                "by_source": by_source,
                "unique_users": row.get("unique_users", 0),
            }
        except Exception as e:
            logger.warning(f"Failed to get feedback stats: {e}")
            return {
                "total": 0,
                "by_type": {},
                "by_signal": {},
                "by_source": {},
                "unique_users": 0,
            }

    async def get_unprocessed_feedback(self, limit: int = 100) -> List[Dict]:
        """
        Get unprocessed feedback events.

        Args:
            limit: Maximum number of events to return

        Returns:
            List of feedback event dicts
        """
        query = """
        MATCH (f:Feedback)
        WHERE f.processed = false
        RETURN f.feedback_id AS feedback_id,
               f.feedback_type AS feedback_type,
               f.signal AS signal,
               f.user_id AS user_id,
               f.source_service AS source_service,
               f.session_id AS session_id,
               f.context AS context,
               f.about_source_id AS about_source_id,
               f.about_target_id AS about_target_id,
               f.about_rel_type AS about_rel_type,
               f.created_at AS created_at
        ORDER BY f.created_at
        LIMIT $limit
        """
        try:
            results = self._storage.query(query, {"limit": limit})
            return results
        except Exception as e:
            logger.warning(f"Failed to get unprocessed feedback: {e}")
            return []

    async def mark_processed(self, feedback_ids: List[str]) -> int:
        """
        Mark feedback events as processed.

        Args:
            feedback_ids: List of feedback IDs to mark

        Returns:
            Number of feedback events marked
        """
        if not feedback_ids:
            return 0

        query = """
        MATCH (f:Feedback)
        WHERE f.feedback_id IN $ids
        SET f.processed = true,
            f.processed_at = datetime()
        RETURN count(f) AS updated
        """
        try:
            results = self._storage.query(query, {"ids": feedback_ids})
            if results:
                return results[0].get("updated", 0)
            return 0
        except Exception as e:
            logger.warning(f"Failed to mark feedback as processed: {e}")
            return 0
