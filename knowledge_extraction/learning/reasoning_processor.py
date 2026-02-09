"""
Reasoning Event Processor.

Processes reasoning events to update graph confidence, create preference edges,
learn synonyms, and track patterns. Runs as background tasks.

Phase 23.2: Real-Time Signal Processing.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from ..core.storage_adapter import GraphStorageAdapter
from ..personalization.preferences import UserPreferenceStore
from .confidence_adjuster import ConfidenceAdjuster
from .models import ReasoningConfig

logger = logging.getLogger(__name__)

# Signal weights -- user choices dominate over agent reasoning
SIGNAL_WEIGHTS = {
    "query_correction": 1.0,
    "disambiguation": 0.8,
    "outcome_positive": 0.5,
    "outcome_negative": 0.5,
    "agent_consensus": 0.3,
}

DEFAULT_AGENT_CONSENSUS_THRESHOLD = 5


class ReasoningEventProcessor:
    """
    Main processor for reasoning events.

    Dispatches events to specialized sub-processors based on event type
    and source (user vs agent).

    Processing is idempotent: re-processing an already-processed event
    has no additional effect (events are marked processed in Neo4j).
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[ReasoningConfig] = None,
    ):
        self._storage = storage
        self._config = config or ReasoningConfig()
        self._adjuster = ConfidenceAdjuster(storage)
        self._preference_store = UserPreferenceStore(storage)
        self._user_choice_processor = UserChoiceProcessor(storage, self._adjuster)
        self._agent_reasoning_processor = AgentReasoningProcessor(
            storage, self._adjuster, self._config.agent_consensus_threshold
        )
        self._outcome_processor = OutcomeProcessor(storage, self._adjuster)

    async def process_batch(self, batch_size: int = 100) -> Dict[str, Any]:
        """
        Process a batch of unprocessed reasoning events.

        Fetches unprocessed events, dispatches to appropriate processor,
        and marks events as processed.

        Args:
            batch_size: Maximum events to process

        Returns:
            Dict with processing statistics
        """
        stats = {
            "processed": 0,
            "user_choices_processed": 0,
            "agent_events_processed": 0,
            "outcomes_processed": 0,
            "preference_updates": 0,
            "confidence_adjustments": 0,
            "edges_created": 0,
            "errors": [],
        }

        # Fetch unprocessed events
        events = await self._fetch_unprocessed(batch_size)
        if not events:
            return stats

        processed_ids: List[str] = []

        for event in events:
            try:
                event_type = event.get("event_type", "")
                event_stats = await self._dispatch_event(event)

                # Merge sub-stats
                stats["confidence_adjustments"] += event_stats.get("confidence_adjustments", 0)
                stats["edges_created"] += event_stats.get("edges_created", 0)
                stats["preference_updates"] += event_stats.get("preference_updates", 0)

                if event_type in ("query_correction", "disambiguation"):
                    stats["user_choices_processed"] += 1
                elif event_type == "outcome":
                    stats["outcomes_processed"] += 1
                else:
                    stats["agent_events_processed"] += 1

                processed_ids.append(event["event_id"])
                stats["processed"] += 1

                # Update user preferences if user_id present
                user_id = event.get("user_id")
                chosen = event.get("chosen_entity_ids", [])
                if user_id and chosen:
                    try:
                        self._preference_store.get_or_create_user(
                            user_id, role=event.get("user_role")
                        )
                        self._preference_store.record_interaction(user_id, chosen)
                        stats["preference_updates"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to update preferences for {user_id}: {e}")

                # Update concept affinities if context contains query text
                context_snapshot = event.get("context_snapshot")
                if isinstance(context_snapshot, str):
                    try:
                        context_snapshot = json.loads(context_snapshot)
                    except (json.JSONDecodeError, TypeError):
                        context_snapshot = {}

                if user_id and chosen and context_snapshot:
                    query_text = context_snapshot.get("query", context_snapshot.get("question", ""))
                    if query_text:
                        concepts = [
                            w.strip(".,!?;:\"'()[]{}").lower()
                            for w in query_text.split()
                            if len(w.strip(".,!?;:\"'()[]{}")) > 3
                        ]
                        for concept in concepts[:10]:
                            for entity_id in chosen[:5]:
                                try:
                                    affinity_query = """
                                    MATCH (u:Entity {id: $user_id})
                                    MATCH (e:Entity)
                                    WHERE e.id = $entity_id OR e.canonical_id = $entity_id
                                    MERGE (u)-[r:CONCEPT_AFFINITY {concept: $concept}]->(e)
                                    ON CREATE SET
                                        r.weight = 0.5,
                                        r.occurrence_count = 1,
                                        r.created_at = datetime()
                                    ON MATCH SET
                                        r.occurrence_count = coalesce(r.occurrence_count, 0) + 1,
                                        r.weight = CASE
                                            WHEN r.occurrence_count > 10 THEN 0.95
                                            WHEN r.occurrence_count > 5 THEN 0.85
                                            ELSE 0.5 + (coalesce(r.occurrence_count, 0) * 0.05)
                                        END,
                                        r.updated_at = datetime()
                                    """
                                    self._storage.query(affinity_query, {
                                        "user_id": f"user:{user_id}",
                                        "entity_id": entity_id,
                                        "concept": concept,
                                    })
                                except Exception as e:
                                    logger.debug(f"Failed to update concept affinity: {e}")

            except Exception as e:
                error_msg = f"Error processing event {event.get('event_id', '?')}: {e}"
                logger.warning(error_msg)
                stats["errors"].append(error_msg)
                # Still mark as processed to avoid infinite retry
                processed_ids.append(event.get("event_id", ""))

        # Mark processed
        if processed_ids:
            await self._mark_processed(processed_ids)

        return stats

    async def _dispatch_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch event to appropriate sub-processor."""
        event_type = event.get("event_type", "")

        if event_type == "query_correction":
            return await self._user_choice_processor.process_correction(event)
        elif event_type == "disambiguation":
            return await self._user_choice_processor.process_disambiguation(event)
        elif event_type == "outcome":
            return await self._outcome_processor.process_outcome(event)
        elif event_type in (
            "table_selection", "join_path", "context_assembly",
            "metric_interpretation", "filter_application",
        ):
            return await self._agent_reasoning_processor.process_agent_event(event)
        elif event_type == "query_generation":
            # Query generation events are informational; no graph update
            return {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}
        else:
            logger.warning(f"Unknown event type: {event_type}")
            return {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

    async def _fetch_unprocessed(self, limit: int) -> List[Dict[str, Any]]:
        """Fetch unprocessed reasoning events from Neo4j."""
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.processed = false
        WITH re ORDER BY re.timestamp ASC
        LIMIT $limit
        RETURN re.event_id AS event_id,
               re.event_type AS event_type,
               re.agent_id AS agent_id,
               re.timestamp AS timestamp,
               re.session_id AS session_id,
               re.user_id AS user_id,
               re.user_role AS user_role,
               re.chosen_entity_ids AS chosen_entity_ids,
               re.rejected_entity_ids AS rejected_entity_ids,
               re.relationship_ids_used AS relationship_ids_used,
               re.rationale AS rationale,
               re.confidence AS confidence,
               re.context_snapshot AS context_snapshot,
               re.user_accepted AS user_accepted,
               re.user_correction AS user_correction
        """
        try:
            return self._storage.query(query, {"limit": limit})
        except Exception as e:
            logger.warning(f"Failed to fetch unprocessed reasoning events: {e}")
            return []

    async def _mark_processed(self, event_ids: List[str]) -> int:
        """Mark reasoning events as processed."""
        if not event_ids:
            return 0
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.event_id IN $ids
        SET re.processed = true,
            re.processed_at = datetime()
        RETURN count(re) AS updated
        """
        try:
            results = self._storage.query(query, {"ids": event_ids})
            return results[0].get("updated", 0) if results else 0
        except Exception as e:
            logger.warning(f"Failed to mark events as processed: {e}")
            return 0


class UserChoiceProcessor:
    """
    Processes user-driven events: query corrections and disambiguations.

    These are high-confidence signals (weight 0.8-1.0) that create
    immediate graph updates.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
    ):
        self._storage = storage
        self._adjuster = adjuster

    async def process_correction(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a query_correction event.

        Creates PREFERRED_OVER edges between chosen and rejected entities.
        Weight: 1.0 (strongest signal).
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])
        context_snapshot = event.get("context_snapshot")
        if isinstance(context_snapshot, str):
            try:
                context_snapshot = json.loads(context_snapshot)
            except (json.JSONDecodeError, TypeError):
                context_snapshot = {}

        query_text = ""
        if context_snapshot:
            query_text = context_snapshot.get("query", context_snapshot.get("question", ""))

        # Create PREFERRED_OVER edges for each chosen->rejected pair
        for chosen_id in chosen:
            for rejected_id in rejected:
                try:
                    create_query = """
                    MATCH (c:Entity)
                    WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                    MATCH (r:Entity)
                    WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                    MERGE (c)-[rel:PREFERRED_OVER]->(r)
                    ON CREATE SET
                        rel.confidence = 0.7,
                        rel.evidence_type = 'user_correction',
                        rel.occurrence_count = 1,
                        rel.context = $context,
                        rel.created_at = datetime(),
                        rel.source = 'reasoning_processor'
                    ON MATCH SET
                        rel.occurrence_count = coalesce(rel.occurrence_count, 0) + 1,
                        rel.confidence = CASE
                            WHEN rel.occurrence_count > 5 THEN 0.95
                            WHEN rel.occurrence_count > 3 THEN 0.85
                            ELSE 0.7 + (coalesce(rel.occurrence_count, 0) * 0.03)
                        END,
                        rel.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "chosen_id": chosen_id,
                        "rejected_id": rejected_id,
                        "context": query_text[:500] if query_text else None,
                    })
                    stats["edges_created"] += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create PREFERRED_OVER {chosen_id}->{rejected_id}: {e}"
                    )

        return stats

    async def process_disambiguation(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process a disambiguation event.

        Creates PREFERRED_OVER edges and learns synonyms from the
        disambiguation context. Weight: 0.8.
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])
        context_snapshot = event.get("context_snapshot")
        if isinstance(context_snapshot, str):
            try:
                context_snapshot = json.loads(context_snapshot)
            except (json.JSONDecodeError, TypeError):
                context_snapshot = {}

        # Create PREFERRED_OVER edges (lower starting confidence than corrections)
        for chosen_id in chosen:
            for rejected_id in rejected:
                try:
                    create_query = """
                    MATCH (c:Entity)
                    WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                    MATCH (r:Entity)
                    WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                    MERGE (c)-[rel:PREFERRED_OVER]->(r)
                    ON CREATE SET
                        rel.confidence = 0.6,
                        rel.evidence_type = 'user_disambiguation',
                        rel.occurrence_count = 1,
                        rel.created_at = datetime(),
                        rel.source = 'reasoning_processor'
                    ON MATCH SET
                        rel.occurrence_count = coalesce(rel.occurrence_count, 0) + 1,
                        rel.confidence = CASE
                            WHEN rel.occurrence_count > 5 THEN 0.90
                            WHEN rel.occurrence_count > 3 THEN 0.80
                            ELSE 0.6 + (coalesce(rel.occurrence_count, 0) * 0.04)
                        END,
                        rel.updated_at = datetime()
                    """
                    self._storage.query(create_query, {
                        "chosen_id": chosen_id,
                        "rejected_id": rejected_id,
                    })
                    stats["edges_created"] += 1
                except Exception as e:
                    logger.warning(
                        f"Failed to create PREFERRED_OVER (disambig) {chosen_id}->{rejected_id}: {e}"
                    )

        # Learn synonym if term is in context
        if context_snapshot:
            term = context_snapshot.get("term", context_snapshot.get("disambiguated_term"))
            if term and chosen:
                try:
                    synonym_query = """
                    MERGE (syn:LearnedSynonym {term: toLower($term)})
                    ON CREATE SET
                        syn.entity_id = $entity_id,
                        syn.occurrence_count = 1,
                        syn.confidence = 0.6,
                        syn.created_at = datetime(),
                        syn.source = 'reasoning_processor'
                    ON MATCH SET
                        syn.occurrence_count = coalesce(syn.occurrence_count, 0) + 1,
                        syn.confidence = CASE
                            WHEN syn.occurrence_count > 5 THEN 0.9
                            ELSE 0.6 + (coalesce(syn.occurrence_count, 0) * 0.05)
                        END,
                        syn.updated_at = datetime()
                    """
                    self._storage.query(synonym_query, {
                        "term": term,
                        "entity_id": chosen[0],
                    })
                except Exception as e:
                    logger.warning(f"Failed to learn synonym '{term}': {e}")

        return stats


class AgentReasoningProcessor:
    """
    Processes agent-driven events: table_selection, join_path, etc.

    Individual agent events: NO graph update.
    N consistent agent events (threshold): weight 0.3.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
        consensus_threshold: int = DEFAULT_AGENT_CONSENSUS_THRESHOLD,
    ):
        self._storage = storage
        self._adjuster = adjuster
        self._consensus_threshold = consensus_threshold

    async def process_agent_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process an agent reasoning event.

        Checks if this event creates consensus with prior events.
        If so, creates edges.
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        event_type = event.get("event_type")
        chosen = event.get("chosen_entity_ids", [])
        rejected = event.get("rejected_entity_ids", [])

        if not chosen:
            return stats

        # Check for consensus on chosen->rejected pairs
        for chosen_id in chosen:
            for rejected_id in rejected:
                consensus_count = await self._check_consensus(
                    chosen_id, rejected_id, event_type
                )
                if consensus_count >= self._consensus_threshold:
                    try:
                        create_query = """
                        MATCH (c:Entity)
                        WHERE c.id = $chosen_id OR c.canonical_id = $chosen_id
                        MATCH (r:Entity)
                        WHERE r.id = $rejected_id OR r.canonical_id = $rejected_id
                        MERGE (c)-[rel:PREFERRED_OVER]->(r)
                        ON CREATE SET
                            rel.confidence = 0.5,
                            rel.evidence_type = 'agent_consensus',
                            rel.occurrence_count = $count,
                            rel.created_at = datetime(),
                            rel.source = 'reasoning_processor'
                        ON MATCH SET
                            rel.occurrence_count = $count,
                            rel.confidence = CASE
                                WHEN $count > 20 THEN 0.85
                                WHEN $count > 10 THEN 0.75
                                ELSE 0.5 + ($count * 0.02)
                            END,
                            rel.updated_at = datetime()
                        """
                        self._storage.query(create_query, {
                            "chosen_id": chosen_id,
                            "rejected_id": rejected_id,
                            "count": consensus_count,
                        })
                        stats["edges_created"] += 1
                    except Exception as e:
                        logger.warning(
                            f"Failed to create agent consensus PREFERRED_OVER: {e}"
                        )

        # Check for USED_WITH consensus (entities chosen together)
        if len(chosen) >= 2:
            await self._check_cooccurrence_consensus(chosen, event_type, stats)

        return stats

    async def _check_consensus(
        self, chosen_id: str, rejected_id: str, event_type: str
    ) -> int:
        """
        Count how many times chosen_id was preferred over rejected_id
        in events of the same type.
        """
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.event_type = $event_type
          AND $chosen_id IN re.chosen_entity_ids
          AND $rejected_id IN re.rejected_entity_ids
        RETURN count(re) AS consensus_count
        """
        try:
            results = self._storage.query(query, {
                "event_type": event_type,
                "chosen_id": chosen_id,
                "rejected_id": rejected_id,
            })
            return results[0].get("consensus_count", 0) if results else 0
        except Exception as e:
            logger.warning(f"Failed to check consensus: {e}")
            return 0

    async def _check_cooccurrence_consensus(
        self,
        entity_ids: List[str],
        event_type: str,
        stats: Dict[str, Any],
    ) -> None:
        """
        Check if pairs of entities are consistently chosen together.
        Creates USED_WITH edges when threshold is met.
        """
        for i in range(len(entity_ids)):
            for j in range(i + 1, len(entity_ids)):
                eid_a, eid_b = entity_ids[i], entity_ids[j]

                query = """
                MATCH (re:ReasoningEvent)
                WHERE re.event_type = $event_type
                  AND $eid_a IN re.chosen_entity_ids
                  AND $eid_b IN re.chosen_entity_ids
                RETURN count(re) AS co_count
                """
                try:
                    results = self._storage.query(query, {
                        "event_type": event_type,
                        "eid_a": eid_a,
                        "eid_b": eid_b,
                    })
                    co_count = results[0].get("co_count", 0) if results else 0
                except Exception:
                    co_count = 0

                if co_count >= self._consensus_threshold:
                    try:
                        create_query = """
                        MATCH (a:Entity)
                        WHERE a.id = $eid_a OR a.canonical_id = $eid_a
                        MATCH (b:Entity)
                        WHERE b.id = $eid_b OR b.canonical_id = $eid_b
                        MERGE (a)-[rel:USED_WITH]-(b)
                        ON CREATE SET
                            rel.confidence = 0.5,
                            rel.evidence_type = 'agent_co_occurrence',
                            rel.occurrence_count = $count,
                            rel.created_at = datetime(),
                            rel.source = 'reasoning_processor'
                        ON MATCH SET
                            rel.occurrence_count = $count,
                            rel.confidence = CASE
                                WHEN $count > 20 THEN 0.85
                                WHEN $count > 10 THEN 0.75
                                ELSE 0.5 + ($count * 0.02)
                            END,
                            rel.updated_at = datetime()
                        """
                        self._storage.query(create_query, {
                            "eid_a": eid_a,
                            "eid_b": eid_b,
                            "count": co_count,
                        })
                        stats["edges_created"] += 1
                    except Exception as e:
                        logger.warning(f"Failed to create USED_WITH edge: {e}")


class OutcomeProcessor:
    """
    Processes outcome events (user_accepted = true/false).

    Retroactively boosts or reduces confidence on entities and
    relationships used in the session. Weight: 0.5.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        adjuster: ConfidenceAdjuster,
    ):
        self._storage = storage
        self._adjuster = adjuster

    async def process_outcome(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """
        Process an outcome event.

        Finds all relationships used in the same session and adjusts
        their confidence based on the outcome.
        """
        stats = {"confidence_adjustments": 0, "edges_created": 0, "preference_updates": 0}

        user_accepted = event.get("user_accepted")
        session_id = event.get("session_id")

        if user_accepted is None or not session_id:
            return stats

        signal = "positive" if user_accepted else "negative"

        # Find all relationships used in this session
        query = """
        MATCH (re:ReasoningEvent)
        WHERE re.session_id = $session_id
          AND re.relationship_ids_used IS NOT NULL
          AND size(re.relationship_ids_used) > 0
        UNWIND re.relationship_ids_used AS rel_id
        RETURN DISTINCT rel_id
        """
        try:
            results = self._storage.query(query, {"session_id": session_id})
        except Exception as e:
            logger.warning(f"Failed to find session relationships: {e}")
            return stats

        # For each relationship used in the session, adjust confidence
        for row in results:
            rel_id = row.get("rel_id")
            if not rel_id:
                continue

            # Parse relationship ID (format: "source_id->rel_type->target_id")
            parts = rel_id.split("->")
            if len(parts) == 3:
                source_id, rel_type, target_id = parts
                try:
                    await self._adjuster.adjust_relationship(
                        source_id=source_id,
                        target_id=target_id,
                        rel_type=rel_type,
                        signal=signal,
                        user_count=1,
                    )
                    stats["confidence_adjustments"] += 1
                except Exception as e:
                    logger.warning(f"Failed to adjust confidence for {rel_id}: {e}")

        return stats
